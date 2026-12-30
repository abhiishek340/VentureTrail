# How it works

```mermaid
flowchart LR
  you([You]) --> ask["ask"]
  ask -->|a question about the past| memory[(Records in one file)]
  ask -->|something to do| plan["Plan: ready-made or put together from skills"]
  plan --> step["Step: role, inputs, method"]
  step -->|a model, your assistant or you| result["Answer"]
  result --> check{"Complete and backed?"}
  check -->|no, with reasons| step
  check -->|yes| memory
  memory --> gate{"Your approval of this exact text"}
  gate --> out["You act on it"]
  change["A fact is corrected"] --> memory
  memory -->|"figures again, judgements reopen"| step
```

Everything is a record, also plans, steps and approvals. So a corrected fact reopens the step that used it in the same way as it reopens a decision.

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

A project has 13 **stages** (`vt list`) and any number of typed **records**. `vt fields` lists the types: evidence such as sources, datasets and interviews, conclusions such as claims and decisions, memory such as facts, people and lessons, and plans such as goals and tasks. Runs, steps, receipts and approvals cannot be typed in. They come from the commands that do that work.

| Part of a record | Meaning |
|---|---|
| `data` | What a person entered or imported |
| `computed` | What the engine worked out from `data` and its inputs |
| `inputs` | One entry per field it read: source record, field, fingerprint, the value then, and a role such as *supports* |
| `stable` | Fingerprints kept across a spelling fix, so that it reopens nothing |

Records also become stale without an edit: when a source passes its expiry date, or when an imported file no longer matches its recorded hash.

A spelling fix is accepted only when the words stay nearly the same. Changed numbers, units and opposites such as *likely* and *unlikely* are refused and must be recorded as corrections.

## Memory

A **fact** says that a subject has an attribute with a value, since a day and until a day. A later value ends the earlier one. That end is worked out when reading, so undoing the later value brings the earlier one back. Two values at the same time are a contradiction: both are shown and a person settles it. When someone enters what they concluded or expect, the record says so, and it does not count as support for a claim.

`same` joins two names of one person or company and can be undone. `different` stops the question from coming back. `share` lets other projects in the file read one record. `withdraw` keeps a record in the history, while `erase` removes its content from every revision and leaves an empty marker, so that the chain of hashes still adds up.

## Runs

A **run** is a plan at work. Each step names a role, what it needs and, if there is one, a skill. `run next` prints the packet for a step: goal, limits, matching records, results of the steps before it and the form of the answer. `run done` checks the answer. Fields must be there, cited records and files must exist, sums must be right, and test numbers must match an imported report.

```mermaid
stateDiagram-v2
  [*] --> waiting
  waiting --> ready: what it needs is done
  ready --> started: handed out
  started --> failed: refused or no answer
  failed --> started: again, within the limit
  started --> done: answer accepted
  started --> approve: a person has to decide
  approve --> done: approved
  approve --> rejected: turned down
  rejected --> started
  started --> unknown: an outside action was interrupted
  unknown --> done: it happened
  unknown --> failed: it did not
  done --> ready: something it used has changed
```

- A step that acts outside must come after an approval, and plans that break this rule are refused. VentureTrail does not perform it. It hands it to you or your assistant and records what you say happened.
- An objection from a challenger has to be answered in the final step. It cannot be left out.
- A reviewer that says nothing has not approved. When the same model wrote and reviewed something, the report says so.
- `run auto` calls a model only for steps that need no files or commands. Limits are checked before each call, and a call whose cost is unknown counts with its full share.

## Choosing skills

`ask` compares the words of a request with the names, uses and examples of skills and plans. It explains the choice, shows two when two fit, and says when nothing fits. An assistant does this better: `skills list --brief` gives it a short list, and `ask --skill ID` takes its choice.

A skill is a folder with `SKILL.md` and `skill.json`. Yours live in `.venturetrail/skills` and are treated the same way.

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
| `research.py` | How well each claim is supported and what is missing |
| `catalog.py`, `router.py` | The skill catalog, choosing skills from a request |
| `workflows.py`, `roles.py`, `runs.py` | Plans, what each role sees and owes, work in steps |
| `auto_run.py`, `runners.py` | Letting a model answer steps, within limits |
| `github.py`, `mcp.py`, `routines.py` | Reading from GitHub, serving an assistant, regular pages |
| `evidence.py`, `receipts.py`, `finance.py` | Files, test reports, formulas |
| `views.py`, `release.py`, `reports.py` | What to show, readiness, drafts |
| `portable.py`, `keep.py`, `install.py` | Export, backup and upgrade, the skill folder |
| `cli.py`, `cmd_*.py`, `commands.py` | Terminal |
| `api.py`, `api_work.py`, `server.py` | Local interface |

The terminal and the browser call the same functions. `web/` is plain HTML, CSS and JavaScript without a build step. [How the interface is built](ui-architecture.md) describes it, and [Design system](design-system.md) how it looks.

## Rules that hold everywhere

- Reading never creates a file.
- A missing or zero denominator gives no number and the reason, never a default.
- An experiment measured before its method was fixed is labelled retrospective. A changed method is a new protocol version, and results name the version that judged them.
- A stage saved before a dependency was tracked gets it when read, as it stood when the stage was saved. The file is not rewritten.
- Simulated conversations never count as customers.
- Repeated orders found by their key are left out visibly. Lookalikes are pointed out and still counted, because only a person knows.
- Text from files is data. It is never run, and text that addresses an assistant is flagged.

| Records | Read all states | Save a correction | Search | Start page | File |
|---:|---:|---:|---:|---:|---:|
| 1,000 | 12 ms | 39 ms | 6 ms | 0.14 s | 1.5 MB |
| 10,000 | 0.18 s | 0.43 s | 53 ms | 0.38 s | 16 MB |
| 100,000 | 4.0 s | 7.2 s | 0.84 s | 5.1 s | 173 MB |

Measured once on an Apple silicon Mac with Python 3.9 by `python3 benchmarks/scale.py`. At 100,000 records the peak was 1.6 GB of memory. Such a project works, but not comfortably.
