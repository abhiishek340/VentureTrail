# How it works

## The idea

Every record remembers the exact fields it relied on, with a fingerprint of each. A record is **current** while those fingerprints still match and everything it rests on is current. When one no longer matches it is **stale**: someone should look at it again, and the reason names the field with its old and new value.

Two rules follow from this.

- **Arithmetic is worked out again. Judgements only reopen.** If a sale is left out, the count, the result and its verdict change by themselves. The decision keeps its text and is marked for review.
- **Nothing is overwritten.** A correction, a withdrawal and an undo each add a revision with a reason. Putting a value back makes its readers current again without retyping.

```text
orders (DAT-1) ─ rows ─▶ count (CAL-1) ─ value ─▶ result ─ value, verdict ─▶ decide ─▶ spec ─▶ verify ─▶ launch
brief ─▶ research ─▶ market ─▶ pricing ─▶ finance ─────────────────────────────────────────────────────▶ launch
```

In words: leaving out an order reaches the launch through the count, the result and the decision. It does not reach the market, price or cash work, because none of them reads the count.

## Records

A project has 13 **stages** (`vt list`) and any number of typed **records** (`vt fields`): source, dataset, interview, claim, assumption, competitor, experiment, measurement, decision, calculation, task, risk, outcome, receipt and approval. The last two cannot be typed in. A receipt comes from a test report that was read, an approval from the review command.

| Part of a record | Meaning |
|---|---|
| `data` | What a person entered or imported |
| `computed` | What the engine worked out from `data` and its inputs |
| `inputs` | One entry per field it read: source record, field, fingerprint, the value then, and a role such as *supports* |
| `stable` | Fingerprints kept across a spelling fix, so that it reopens nothing |

Records also become stale without an edit: when a source passes its expiry date, or when an imported file no longer matches its recorded hash.

A spelling fix is accepted only when the words stay nearly the same. Changed numbers, units and opposites such as *likely* and *unlikely* are refused and must be recorded as corrections.

## Storage

One SQLite file, `.venturetrail/project.db`, holds several isolated projects.

| Table | Holds |
|---|---|
| `projects` | Name and starting point |
| `changes` | When, who, what kind and why. One change can touch several records |
| `revisions` | The full content of a record at one revision, its hash and the hash before it |

Triggers refuse updates and deletions. Each write is one transaction: everything in a change is saved, or none of it. A write can carry a request key, so repeating it after a lost reply saves nothing twice. A **preview** runs the real change, reports the effect and rolls back. Its code covers the state of the project, so a preview that is out of date cannot be applied.

## Code

Standard library only, in `skills/venture-trail/scripts/vtlib`:

| File | Job |
|---|---|
| `values.py`, `store.py` | Checks and fingerprints; the ledger |
| `graph.py` | Which records are current and why. Pure functions |
| `stages.py`, `model.py` | Stages with the fields each one reads; record types |
| `state.py` | Whether a record is still good. The only module that decides it |
| `engine.py` | Adding, correcting, undoing, previewing |
| `memory.py` | Facts over time, names, search, questions about the past, sharing, erasing |
| `catalog.py`, `router.py` | The skill catalog, choosing skills from a request |
| `evidence.py`, `receipts.py`, `finance.py` | Files, test reports, formulas |
| `views.py`, `release.py`, `reports.py` | What to show, readiness, drafts |
| `portable.py`, `keep.py`, `install.py` | Export, backup and upgrade, the skill folder |
| `cli.py`, `api.py`, `server.py` | Terminal, local interface |

The terminal and the browser call the same functions. `web/` is plain HTML, CSS and JavaScript without a build step.

## Rules that hold everywhere

- Reading never creates a file.
- A missing or zero denominator gives no number and the reason, never a default.
- An experiment measured before its method was fixed is labelled retrospective. A changed method is a new protocol version, and results name the version that judged them.
- A stage saved before a dependency was tracked gets it when read, as it stood when the stage was saved. The file is not rewritten.
- Simulated conversations never count as customers.
- Repeated orders found by their key are left out visibly. Lookalikes are pointed out and still counted, because only a person knows.
- Text from files is data. It is never run, and text that addresses an assistant is flagged.

Saving takes about 3 ms in a small project, 33 ms with 1,000 records and 0.4 s with 10,000, on an Apple silicon Mac. `python3 benchmarks/scale.py` measures it.
