# State at the start of the expansion

Commit `781bc3d`, 30 December 2026. This describes what existed before any change. Later work is in the [changelog](../../CHANGELOG.md).

| Area | What was there | Evidence |
|---|---|---|
| Decision engine | 13 stages, 15 record types, append-only SQLite ledger with hash-chained revisions, field-level dependencies, preview, undo | `vtlib/engine.py`, `store.py`, `graph.py` |
| Evidence | Import of text, Markdown, CSV, JUnit and Jest reports; credentials refused; claims with evidence on both sides | `evidence.py`, `receipts.py` |
| Finance | 10 or so formulas, constant-flow cash scenario | `finance.py` |
| Interface | One local page with 7 views, a guided demo | `web/` |
| Skill | One portable skill, 27 reference cards from 11 repositories, install and remove | `skills/venture-trail/` |
| Tests | 293 tests, a 12-step new-user journey, a reproducible archive | `tools/verify.py` |
| Evaluation | Replay against the starter engine. No model comparison | `evaluation/replay.py` |

**Keep:** the ledger and its revisions, the rule that arithmetic recomputes and judgements only reopen, previews with a code, the loopback-only server, no dependencies, one verify command, provenance with hashes.

**Improve:** one place that judges state, speed beyond 1,000 records, search across projects, the interface once more than decisions are stored.

**Replace:** nothing wholesale. The separate ways of judging state were removed.

**Add:** the list in [FEATURE_GAPS.md](FEATURE_GAPS.md).
