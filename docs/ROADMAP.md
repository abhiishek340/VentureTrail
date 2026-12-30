# What works, and how it was checked

State at 1.0.0. *Journey* means `tools/journey.py`, which walks through the product as a new user. *Tests* names the file in `tests/`. `python3 tools/verify.py` runs both, here and in a clean copy taken from the release archive.

| What a person can do | Evidence |
|---|---|
| Run a guided demo that leaves nothing behind | `test_story`, `test_cli`; walked through in Chrome |
| Keep separate projects in one file | Journey 3, `test_store` |
| Capture evidence with its origin, and be stopped before saving a password | Journey 4, `test_evidence`, `test_import` |
| See evidence for and against a claim, never counting simulated customers | `test_views`, `test_discovery` |
| Fix a rule, measure, and get met, missed or inconclusive | Journey 5, `test_engine_records` |
| Decide among options with owner and review date | Journey 6, `test_today` |
| Work through cash, price, retention and unit economics | Journey 6, `test_finance` |
| Plan work and bring in JUnit, Jest or Vitest reports | Journey 7, `test_receipts` |
| Be told what is missing before a release, including a second person | Journey 8, `test_readiness`, `test_release_evidence` |
| Correct one fact and see exactly what else changes, before saving | Journey 9, `test_correction`, `evaluation/replay.py` |
| Trace a conclusion to its rows, and undo | Journey 10, `test_views`, `test_changes` |
| Back up, restore and check for damage | Journey 11, `test_keep` |
| Upgrade a file from the first release | `test_migrate` |
| Hand over an export that others can recompute | Journey 12, `test_portable` |
| Do all of it in a browser that only this computer can reach | `test_server`, `test_api`, `test_web`; by hand in Chrome |
| Install the skill for an assistant and remove it cleanly | `test_install`; discovery seen in Codex 0.180.0 |

## Not verified

- Whether people decide better, or get better answers than from a plain request. The method is in [Evaluation.md](Evaluation.md) and needs founders, reviewers and paid model runs.
- A live session in Claude Code or Codex.
- Windows, Linux desktop browsers, Firefox, Safari and screen readers.

## Next, in this order

1. Five founders who recently reversed a decision use it on that decision. Look for links they expected and did not get, because a missing link is the most harmful failure.
2. Run the paired comparison. Remove guides that do not earn their cost.
3. Point out likely missing links when a conclusion quotes a number that no input holds.
4. Test with a screen reader and in other browsers.

Left out on purpose: accounts, sync, automatic monitoring, integrations with write access and a bundled model.
