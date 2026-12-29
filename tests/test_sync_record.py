"""The per-file sync record against a real temporary Chroma collection.

The rest of the suite mocks Chroma and returns one fixed document from every
query, so it cannot prove what the index does or does not hold after a write
or a deletion. These tests use the real PersistentClient on tmp_path with
deterministic bag-of-words embeddings and count every embedding call.
"""
import hashlib
import os

import pytest

from ctxvault import core
from ctxvault.core import vault_router
from ctxvault.storage import chroma_store
from ctxvault.utils.config import set_sync_on_query

DIM = 64


def _vector(text: str) -> list[float]:
    values = [0.0] * DIM
    for word in text.lower().split():
        digest = hashlib.sha256(word.encode("utf-8")).digest()
        values[int.from_bytes(digest[:2], "big") % DIM] += 1.0
    norm = sum(value * value for value in values) ** 0.5
    return [value / norm for value in values] if norm else values


class CountingEmbedder:
    """Deterministic embeddings that record each call's input chunks."""

    def __init__(self):
        self.calls: list[list[str]] = []

    def __call__(self, chunks, model_name=None):
        self.calls.append(list(chunks))
        return [_vector(chunk) for chunk in chunks]


@pytest.fixture
def real_chroma(monkeypatch, mock_chroma):
    # mock_chroma is requested first so this fixture's patches win over the
    # suite-wide Chroma mock. token_budget stays word-based from conftest.
    import chromadb

    monkeypatch.setattr(chroma_store, "PersistentClient", chromadb.PersistentClient)
    monkeypatch.setattr(chroma_store, "_clients", {})
    monkeypatch.setattr(chroma_store, "_collections", {})
    embedder = CountingEmbedder()
    monkeypatch.setattr(core.embedding, "embed_list", embedder)
    yield embedder
    for db_path in list(chroma_store._clients):
        try:
            chroma_store.close_client({"db_path": db_path})
        except Exception:
            pass


def _start_with_a_recorded_query(vault_path):
    """One indexed file and one query: the sync record exists and holds it."""
    (vault_path / "seed.txt").write_text("alpha apple")
    result = vault_router.query(text="alpha apple", vault_name="test_vault")
    assert result.sync is not None
    assert result.sync.indexed == [str(vault_path / "seed.txt")]


def test_write_doc_then_query_does_not_embed_the_document_twice(mock_vault_config, real_chroma):
    """write_doc indexes the file itself, so the query after it must not
    embed that file a second time: only the query text is embedded."""
    set_sync_on_query("test_vault", True)
    vault_path = mock_vault_config
    _start_with_a_recorded_query(vault_path)
    real_chroma.calls.clear()

    vault_router.write_doc(vault_name="test_vault", file_path="written.txt", content="delta durian")
    assert real_chroma.calls == [["delta durian"]]          # indexed once by write_doc
    real_chroma.calls.clear()

    result = vault_router.query(text="delta durian", vault_name="test_vault")

    assert len(real_chroma.calls) == 1, real_chroma.calls
    assert real_chroma.calls == [["delta durian"]]          # the query only, no re-embed
    assert result.sync is None
    assert result.results and result.results[0].text == "delta durian"


@pytest.mark.parametrize("operation", ["write_doc", "index"])
def test_a_file_deleted_by_hand_before_the_next_query_no_longer_answers(
        mock_vault_config, real_chroma, operation):
    """A file the vault indexed itself is in the record; deleting it from
    disk before the next query must drop its chunks instead of answering
    from them. Checked for both write_doc and index."""
    set_sync_on_query("test_vault", True)
    vault_path = mock_vault_config
    _start_with_a_recorded_query(vault_path)
    target = vault_path / "ephemeral.txt"

    if operation == "write_doc":
        vault_router.write_doc(vault_name="test_vault", file_path="ephemeral.txt", content="zulu zebra")
    else:
        target.write_text("zulu zebra")
        indexed, skipped = vault_router.index_files(vault_name="test_vault", path=str(target))
        assert indexed == [str(target)] and skipped == []

    target.unlink()                                          # deleted by hand, not through delete
    result = vault_router.query(text="zulu zebra", vault_name="test_vault")

    answered = [hit.text for hit in result.results]
    assert all("zulu zebra" not in text for text in answered), answered
    assert result.sync is not None and result.sync.dropped == [str(target)]


def test_a_failed_write_doc_does_not_mark_the_file_synced(mock_vault_config, real_chroma, monkeypatch):
    """If indexing the new document fails, the record must still not contain
    it; the next query finds it on disk and indexes it then."""
    set_sync_on_query("test_vault", True)
    vault_path = mock_vault_config
    _start_with_a_recorded_query(vault_path)
    vault = vault_router.open_vault("test_vault")
    before = vault._read_sync_state()

    def explode(chunks, model_name=None):
        if any("omega" in chunk for chunk in chunks):
            raise RuntimeError("embedding failed")
        return real_chroma(chunks, model_name)

    monkeypatch.setattr(core.embedding, "embed_list", explode)
    with pytest.raises(RuntimeError, match="embedding failed"):
        vault_router.write_doc(vault_name="test_vault", file_path="broken.txt", content="omega orchard")

    assert vault._read_sync_state() == before
    broken = str(vault_path / "broken.txt")
    assert broken not in vault._read_sync_state()["files"]

    monkeypatch.setattr(core.embedding, "embed_list", real_chroma)
    result = vault_router.query(text="omega orchard", vault_name="test_vault")

    assert result.sync is not None and result.sync.indexed == [broken]
    assert result.results and "omega orchard" in result.results[0].text


def test_a_failed_index_does_not_mark_the_file_synced(mock_vault_config, real_chroma, monkeypatch):
    """index_files reports a failed file as skipped; its record entry must
    not be added early, so the next query picks the file up."""
    set_sync_on_query("test_vault", True)
    vault_path = mock_vault_config
    _start_with_a_recorded_query(vault_path)
    target = vault_path / "broken.txt"
    target.write_text("omega orchard")

    def explode(chunks, model_name=None):
        if any("omega" in chunk for chunk in chunks):
            raise RuntimeError("embedding failed")
        return real_chroma(chunks, model_name)

    monkeypatch.setattr(core.embedding, "embed_list", explode)
    indexed, skipped = vault_router.index_files(vault_name="test_vault")

    assert any("broken.txt" in entry for entry in skipped)
    assert str(target) not in vault_router.open_vault("test_vault")._read_sync_state()["files"]

    monkeypatch.setattr(core.embedding, "embed_list", real_chroma)
    result = vault_router.query(text="omega orchard", vault_name="test_vault")

    assert result.sync is not None and result.sync.indexed == [str(target)]
    assert result.results and "omega orchard" in result.results[0].text


def test_indexing_one_file_does_not_mark_another_file_synced(mock_vault_config, real_chroma):
    """The record is updated per file, not from a whole snapshot: a file in
    the vault that this index call did not cover must still be indexed by
    the next query."""
    set_sync_on_query("test_vault", True)
    vault_path = mock_vault_config
    _start_with_a_recorded_query(vault_path)
    first, second = vault_path / "a.txt", vault_path / "b.txt"
    first.write_text("bravo banana")
    second.write_text("charlie cherry")

    indexed, skipped = vault_router.index_files(vault_name="test_vault", path=str(first))
    assert indexed == [str(first)] and skipped == []
    files = vault_router.open_vault("test_vault")._read_sync_state()["files"]
    assert str(first) in files and str(second) not in files

    result = vault_router.query(text="charlie cherry", vault_name="test_vault")

    assert result.sync is not None and result.sync.indexed == [str(second)]
    assert result.results and "charlie cherry" in result.results[0].text


def test_write_doc_does_not_mark_another_unindexed_file_synced(mock_vault_config, real_chroma):
    """Recording the written file must not record a second file that is on
    disk but has not been indexed yet; the next query still indexes it."""
    set_sync_on_query("test_vault", True)
    vault_path = mock_vault_config
    _start_with_a_recorded_query(vault_path)
    other = vault_path / "other.txt"
    other.write_text("echo eclipse")

    vault_router.write_doc(vault_name="test_vault", file_path="written.txt", content="foxtrot fig")
    files = vault_router.open_vault("test_vault")._read_sync_state()["files"]
    assert str(other) not in files

    result = vault_router.query(text="echo eclipse", vault_name="test_vault")

    assert result.sync is not None and result.sync.indexed == [str(other)]
    assert result.results and "echo eclipse" in result.results[0].text


def test_an_edit_in_the_same_second_as_a_recorded_write_is_reindexed(mock_vault_config, real_chroma):
    """write_doc records the file's mtime_ns before indexing. A rewrite in
    the same whole second has a different mtime_ns, so the next query must
    see the change even though indexed_at is stored to the second."""
    set_sync_on_query("test_vault", True)
    vault_path = mock_vault_config
    _start_with_a_recorded_query(vault_path)
    vault_router.write_doc(vault_name="test_vault", file_path="note.txt", content="gamma grape")
    note = vault_path / "note.txt"
    recorded_ns = vault_router.open_vault("test_vault")._read_sync_state()["files"][str(note)]

    note.write_text("delta durian")
    # pin the edit inside the same wall-clock second as the recorded mtime,
    # with a different nanosecond value: what an editor's quick save looks like
    same_second_ns = (recorded_ns // 1_000_000_000) * 1_000_000_000 + (
        (recorded_ns % 1_000_000_000) + 53_000) % 1_000_000_000
    os.utime(note, ns=(same_second_ns, same_second_ns))
    assert same_second_ns // 1_000_000_000 == recorded_ns // 1_000_000_000
    assert same_second_ns != recorded_ns

    result = vault_router.query(text="delta durian", vault_name="test_vault")

    assert result.sync is not None and result.sync.reindexed == [str(note)]
    assert result.results and "delta durian" in result.results[0].text


def test_delete_files_forgets_the_file_in_the_sync_record(mock_vault_config, real_chroma):
    """After a successful delete the record must no longer list the file, or
    the next query would try to drop it again."""
    set_sync_on_query("test_vault", True)
    vault_path = mock_vault_config
    seed = vault_path / "seed.txt"
    _start_with_a_recorded_query(vault_path)

    deleted, skipped = vault_router.delete_files(vault_name="test_vault", path=str(seed))

    assert deleted == [str(seed)] and skipped == []
    assert str(seed) not in vault_router.open_vault("test_vault")._read_sync_state()["files"]
    result = vault_router.query(text="alpha apple", vault_name="test_vault")
    assert result.sync is None