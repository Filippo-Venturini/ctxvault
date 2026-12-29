---
title: "Python client for agent memory, in-process"
description: "Use CtxVault from Python with no server: open semantic, skill and episodic vaults from a script, a test or an agent and call them directly."
---

# From Python, in-process

For scripts, tests, pipelines and agents that own their memory: import the client and call the vaults directly, with no server to start.

```bash
pip install ctxvault
```

The same vaults, from code in the same process. Nothing to start: the client opens the vault the CLI registered and returns the same typed models the API serializes.

```python
from ctxvault import Client

memory = Client(agent="briefing-bot")

# Episodic memory: record, correct, ask as of any moment
facts = memory.episodic("account-memory")
contact = facts.write_episode("Sarah Klein is the main contact", entities=["Sarah Klein"], salience=0.9)
facts.supersede_episode(contact.id, "Marco Rossi is the main contact", entities=["Marco Rossi"])
facts.reopen_episode(contact.id)                                  # after the successor is itself closed
facts.query_episodes(entities=["Marco Rossi"]).results        # what holds now
facts.query_episodes(valid_at="2026-04-10T00:00:00+00:00")    # what held then
facts.history(contact.id).chain                               # how the belief changed

# Semantic and procedural memory, from the same client
memory.semantic("knowledge").query("transformer architecture", n_results=3).results
memory.skills("procedures").read_skill("Deploy Service").instructions

# The registry, as the CLI sees it
memory.init("notes", "episodic")
memory.vaults()

# Pruning a semantic vault: the report, a person's apply, the policy, the log
notes = memory.semantic("knowledge")
notes.prune().candidates                                      # what would go, and why; changes nothing
notes.prune(targets=["old/setup.md"], apply=True)             # archive what you name
memory.set_prune_policy("knowledge", enabled=True, rules={"stale": {"mode": "auto", "older_than_days": 365}})
notes.prune_log()                                             # archived, restored, purged
notes.restore("old/setup.md")
```

`write_doc` returns what the vault's prune policy archived because of the write, an older agent-written copy of the same text, usually nothing. The same list is `pruned` in the HTTP and MCP responses.

`init()` and `vaults()` return vault directory paths with `/` separators on all platforms.

`vault(name)` returns whatever type the name resolves to; `semantic`, `skills` and `episodic` insist on one type and fail before a wrong method call would. The `agent` plays the part of the `X-CtxVault-Agent` header: a restricted vault opens only for an agent attached to it.

The client is for the process that owns the vault. SQLite and Chroma are built for a single writer, so two processes that must share a vault (an agent writing while a consolidation job runs) go through one HTTP server instead.

The client methods mirror the CLI commands one to one: see the [CLI reference](../reference/cli.md) for what each operation does and returns.
