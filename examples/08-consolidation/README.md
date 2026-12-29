# 08 · Consolidation

Turn conversations into episodes with a local model. Three short chats on
different days, a later one changes something an earlier one said. When the
model sees that, the vault records the change instead of overwriting the fact.

Examples 06 and 07 write episodes by hand. This one lets a model read the
turns and decide what to write, through `ctxvault.consolidation`.

---

## Scenario

Giulia talks to an assistant on three different days.

- March 2: she lives in Lisbon, works at Brightline and is vegetarian.
- April 14: she moved to Porto. She still works at Brightline.
- June 20: she left Brightline and is freelancing.

A fourth conversation (July 5) is only previewed with `dry_run=True`.

---

## What this demonstrates

- `consolidate(...)` with `OpenAICompatibleModel` pointed at Ollama
- Replaying past conversations with `at=`, so each write is dated to the day it happened
- The operations of each run (`write_episode`, `confirm_episode`, `supersede_episode`, ...) printed as they are decided
- The resulting memory, what held on an earlier date, and `history()` of a fact that changed
- `dry_run=True`: the same operations come back, nothing is written

---

## Setup

You need [Ollama](https://ollama.com) running on this machine and a model:

```bash
ollama pull qwen2.5:7b
```

Then:

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

To use another model, set `MODEL`:

```bash
MODEL=llama3.2:3b python app.py
```

No API key is involved. The conversations stay on this machine: the model
class refuses a remote endpoint unless you pass `allow_remote=True`.

---

## Notes

- Small models make mistakes here. A 3B model can miss a claim, pick the
  wrong relation (`new` where `replaces` was right) or give a date that was
  never said. The layer validates what comes back and never lets the model
  call a verb, but it cannot make a weak extraction good. The output can
  differ from one model or machine to another.
- A small model on CPU is slow. `app.py` sets `timeout=600` per call
  because the default of two minutes can be too short.
- Nothing a run does is destructive. A wrong supersede can be undone with
  `reopen_episode`, and `history()` shows both versions.
- Every write carries the `run_id`, the model and the prompt version, so a
  run can be found again:
  ```python
  facts.query_episodes(metadata_filters={"run_id": result.run_id}, include_closed=True)
  ```

See [docs/consolidation.md](../../docs/consolidation.md) for how the
relation labels map to verbs.

---

## Observed

One run with the default model: `qwen2.5:7b` on Ollama 0.40.26, prompts
`en-3`, ctxvault 0.10.2 from `dev`, Windows 11. It takes about a minute, and
a second run gave the same output.

```text
Conversation on 2026-03-02
────────────────────────────────────────────────────────────────────
  model qwen2.5:7b, prompts en-3, 3 claims extracted, 0 dropped
  write_episode      new        I live in Lisbon.  [applied]
  write_episode      new        I work at Brightline as a product designer.  [applied]
  write_episode      new        I am vegetarian, so no meat in the restaurant booking please.  [applied]

Conversation on 2026-04-14
────────────────────────────────────────────────────────────────────
  model qwen2.5:7b, prompts en-3, 2 claims extracted, 0 dropped
  write_episode      new        Giulia moved to Porto last week.  [applied]
  supersede_episode  replaces   Giulia still works at Brightline.  [applied]

Conversation on 2026-06-20
────────────────────────────────────────────────────────────────────
  model qwen2.5:7b, prompts en-3, 1 claims extracted, 0 dropped
  supersede_episode  replaces   I left Brightline on Friday and I am freelancing now.  [applied]

What holds today
────────────────────────────────────────────────────────────────────
  I left Brightline on Friday and I am freelancing now.
  Giulia moved to Porto last week.
  I live in Lisbon.
  I am vegetarian, so no meat in the restaurant booking please.

What held on 2026-03-15
────────────────────────────────────────────────────────────────────
  I live in Lisbon.
  I work at Brightline as a product designer.
  I am vegetarian, so no meat in the restaurant booking please.

History of a changed fact
────────────────────────────────────────────────────────────────────
  I work at Brightline as a product designer.
    valid from 2026-03-02T18:00:00+00:00 to 2026-04-14T09:30:00+00:00
  Giulia still works at Brightline.
    valid from 2026-04-14T09:30:00+00:00 to 2026-06-16T00:00:00+00:00
  I left Brightline on Friday and I am freelancing now.
    valid from 2026-06-16T00:00:00+00:00 to open

Dry run: conversation on 2026-07-05
────────────────────────────────────────────────────────────────────
  model qwen2.5:7b, prompts en-3, 1 claims extracted, 0 dropped
  confirm_episode    confirms   I am vegetarian, still.  [planned]
  episodes in the vault: 6 before, 6 after
```

What the model got right:

- The job is one chain: works at Brightline, still works there, left and
  freelancing. `history()` shows the three versions with their dates, and
  the read as of March 15 answers from the first.
- Nothing was dropped by validation, and the dry run wrote nothing.

Where it got things wrong:

- **Porto did not replace Lisbon.** "I moved to Porto" was labelled `new`,
  so both hold today.
- **"Still at Brightline" was labelled `replaces`** where `confirms` was
  right. The chain is still true, with one version more than needed.
- **An invented date.** "On Friday", said on Saturday June 20, became June 16,
  a Tuesday. The Friday was June 19.
- **A missed claim.** "I have started learning Portuguese" was not extracted
  in the dry run.
- With the first two facts in one sentence ("I live in Lisbon and I work at
  Brightline..."), the model kept them as one claim, then replaced the Porto
  episode with "still works at Brightline": Porto was gone from today's
  memory and Lisbon and Brightline still held. That is why the script says
  them in two turns.

A smaller model does worse: `llama3.2:1b` (CPU only, prompts `en-2`,
ctxvault 0.10.0) extracted the claims but labelled every one `new`, so
nothing was superseded.

---

## Project structure
```
08-consolidation/
├── app.py
├── README.md
└── requirements.txt
```

No pre-written documents. The episodic vault is created in `.ctxvault/`
on first run and recreated each time the script starts.

---

## Next

Example 06 recorded the same kind of timeline by calling the verbs
directly. Here the verbs are chosen from the text. If you already have an
extractor you trust, keep using the core alone.
