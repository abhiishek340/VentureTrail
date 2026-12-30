# Changes

## Unreleased

Fixed:

- **A newer failing test report now blocks a release.** The newest report of each suite counts, and every suite must pass. A smaller rerun, a report without a time, or two reports from the same moment that disagree need a person. Use `receipt --suite NAME` when a rerun has another file name.
- **Changed goals and limits reopen the experiment, the decision and the plan.** Projects saved with 1.0.0 are covered without being rewritten.
- **Refreshing a table keeps the number of rows you left out.** Two identical sales with one excluded used to become two excluded. If a copy is gone and VentureTrail cannot tell which, it asks (`refresh --vanished`).
- **Every command, report and screen gives the same state.** `next`, `report`, `prompt` and `template` missed expired sources. A search with `--as-of` is judged by that day.
- **A changed method starts a new protocol.** Data measured before it is labelled retrospective, and data from the same day is no longer called pre-registered. Records that 1.0.0 labelled wrongly are pointed out.
- Several edits of one record can be undone one after the other.
- An edit that changes nothing no longer reports a change number.

## 1.0.0 · 30 December 2026

The first full release. It replaces the starter workflow and upgrades its files.

- **Corrections reopen only what used the changed fact**, with the old and new value as the reason. Before, any change reopened everything after it.
- **See the effect first.** Corrections, withdrawals and undo show what changes before anything is saved.
- **Evidence behind conclusions.** Sources, interviews, claims with evidence for and against, assumptions, alternatives, tables and calculations, each traceable down to its origin.
- **Figures follow their rows.** Counts, sums, market ranges, cash by month, retention, unit economics, price tests and net revenue.
- **Experiments with a rule fixed beforehand.** A rule that came later is labelled.
- **Test reports instead of typed counts**, from JUnit XML and Jest or Vitest JSON, and a release check that needs a second person.
- **A browser interface** that runs only on your computer, with a guided demo.
- **Several projects in one file, backup, restore, undo, a checkable export** and four kinds of draft.
- **Install and remove the skill** for Claude Code or Codex without touching other files.

Known limits: no live session with an assistant was tested, no comparison of answers was run, Windows and screen readers are untested, and projects beyond a few thousand records will be slow.

If you used the starter: typed test counts still work for a stage, but no longer pass the release check. The commands you know are unchanged.
