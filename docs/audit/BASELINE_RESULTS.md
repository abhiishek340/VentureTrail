# Baseline results

Commit `781bc3d` on an Apple silicon Mac with 16 GB, macOS 27.0.1, Python 3.9.6, 30 December 2026.

| Command | Result |
|---|---|
| `python3 tools/verify.py` | One failure when run as a background job of a script, passes otherwise. A background shell ignores Control-C and the demo test inherited that. The test was fixed, not the limit raised |
| `python3 evaluation/replay.py` | 0 of 14 missed, 18 reopened without need |
| `python3 vt.py check` | 13 stages, 27 cards, 11 sources, 39 hashes OK |
| `python3 vt.py list`, `python3 demo.py` | Work |

## Reported defects, reproduced before any fix

| Defect | What 1.0.0 did |
|---|---|
| Newer failing report | Release stayed ready |
| Goal and time changed | Experiment, decision, plan and launch stayed current |
| Refresh after excluding one of two identical sales | Both were excluded |
| Expired source | `status` said stale, `next` and `report` said current |
| Changed method after measuring | Kept the first registration date |

Found while fixing them: receipts were ordered as text (`RCP-10` before `RCP-2`); two edits of one record could not both be undone; an edit without effect returned a number that the next change reused. All are fixed with tests in `tests/test_reported_defects.py`, `test_correction.py` and `test_agreement.py`.

## Speed

| Records | Correction before | After | Adding all, before | After |
|---:|---:|---:|---:|---:|
| 100 | 8.5 ms | 2.9 ms | under 0.1 s | under 0.1 s |
| 1,000 | 93 ms | 33 ms | 1.5 s | 0.2 s |
| 10,000 | 727 ms (partly improved) | 361 ms | 39 s (partly improved) | 1.6 s |
