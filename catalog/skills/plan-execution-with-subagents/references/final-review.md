> Changed by VentureTrail from the original in obra/superpowers. What and why: catalog/edits.jsonl and tools/build_catalog.py in the VentureTrail repository.

# Final Review and Finish

Part of plan-execution-with-subagents. Every task in the plan is
complete.

Before building the review package, finish the plan's own closing sections.
The last task's brief ends at the first plan-level heading after that task
(so check where that is), and nothing from that heading
to the end of the plan was in any task brief. Read those sections in the plan
and run every check they name, comparing each `Expected:` line (dispatching a
fix subagent if a check fails) before starting the final review. Notes the
author wrote about writing or handing off the plan (self-review, execution
handoff) are not steps.

The final whole-branch review gets a package too:
write `git log`, `git diff --stat` and `git diff -U10` for MERGE_BASE to HEAD
into one file in the workspace (MERGE_BASE = the commit the
branch started from, e.g. `git merge-base main HEAD`) and include the
file's path in the final review dispatch, so the final reviewer reads
one file instead of re-deriving the branch diff with git commands. Dispatch
on the most capable available model (see SKILL.md's Model Selection), using
[task-reviewer-prompt.md](../../plan-execution-with-subagents/task-reviewer-prompt.md) with the scope widened
to the whole branch and the whole plan. Point it at
the ledger's deferred-minor and parked lines so it can triage which must be
fixed before merge.

If the final whole-branch review returns findings, dispatch ONE fix subagent
with the complete findings list — not one fixer per finding.
Per-finding fixers each rebuild context and re-run suites; a real
session's final-review fix wave cost more than all its tasks combined.
Then run exactly one scoped re-review of the fix wave
(same kind of package file, over the fix range FIX_BASE to HEAD,
[re-review-prompt.md](../../plan-execution-with-subagents/re-review-prompt.md)).
Adjudicate any residual findings as in the fix loop's breaker
(references/fix-loop.md): park with rulings, or rule on the load-bearing
ones and ledger what you decided. Only the four things that stop a running
plan (top of SKILL.md) stop you here. There is no second fix wave —
residual load-bearing findings surface to your human partner when
finish-feature-branch presents the options.

### Finish

Before you delete anything, collect every ledger line containing `Ruling:` —
preflight rulings, parked findings, breaker adjudications, all of them — into
your final message under "Rulings I made", in the order you made them, each
with what it costs if wrong, and every `minor (deferred)` line under
"Deferred minors". Both lists are exhaustive: if the ledger holds a
ruling, the list holds it. That list is the only place the decisions you
took on your human partner's behalf reach them — they read it and rework
whatever you got wrong. A ruling that dies with the workspace was a decision
made in secret.

When the final whole-branch review is clean and its fixes are merged,
offer to delete this plan's workspace folder and do it only once the person
agrees — the git history is the record now. Sibling directories belong to other plans; leave them
alone.

Use finish-feature-branch.
