> Changed by VentureTrail from the original in obra/superpowers. What and why: catalog/edits.jsonl and tools/build_catalog.py in the VentureTrail repository.

# "Cannot Verify From Diff" Items

Part of plan-execution-with-subagents.

The task reviewer may report "⚠️ Cannot verify from diff" items — requirements
that live in unchanged code or span tasks. These do not block the rest of the
review, but you must resolve each one yourself before marking the task
complete: you hold the plan and cross-task context the reviewer
lacks. If you confirm an item is a real gap, treat it as a failed spec
review — it enters the fix loop with the other findings.
