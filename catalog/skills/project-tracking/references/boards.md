> Changed by VentureTrail from the original in coreyhaines31/makerskills. What and why: catalog/edits.jsonl and tools/build_catalog.py in the VentureTrail repository.

# Boards — per-business config (TEMPLATE)

This is the template. Copy the table below into your own `boards.md` and fill it in there.

One row per business. Filled in during setup and edited freely.

When the skill targets a business not listed in your local config, it falls back to `manual` mode and prompts setup.

| business | tool | board_id / URL / path | columns (if custom) | WIP override |
|---|---|---|---|---|
| _example_project_a_ | _notion_ | _<db-id>_ | _default_ | _default_ |

_No boards configured yet._

---

## Default columns

If a row doesn't list custom columns, the skill uses:

```
Backlog → Ready → In Progress → Review/Blocked → Done/Archived
```

## Default WIP

```
In Progress: 3
Review/Blocked: no cap (flag at 5+)
Ready: soft cap 10
```

## Cross-portfolio WIP

Max **5 In Progress** across all boards combined. Above that, the cross-board "next" mode recommends finishing something before pulling new work.
