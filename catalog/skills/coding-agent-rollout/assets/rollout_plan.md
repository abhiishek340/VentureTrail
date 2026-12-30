> Changed by VentureTrail from the original in alirezarezvani/claude-skills. What and why: catalog/edits.jsonl and tools/build_catalog.py in the VentureTrail repository.

# Claude Code rollout plan

Fill in the blanks. Each phase has an exit criterion, so
"done" is not a matter of opinion.

| Field | Value |
|---|---|
| Rollout owner | |
| Security reviewer | |
| Seats in scope | |
| Launch date (pilot) | |
| Repos in scope | |

## Phase 1 — Guardrails (before the first seat)

- [ ] Managed settings drafted from `managed-settings.example.json` and shipped through MDM
- [ ] Secrets denied (`.env*`, keys, cloud credentials); destructive commands on `ask` or `deny`
- [ ] `disableBypassPermissionsMode: "disable"` in managed settings
- [ ] Decision recorded: telemetry (OpenTelemetry on / off) and transcript retention (`cleanupPeriodDays`)

**Exit:** the settings of each repo have been read against the managed file, with every exception accepted in writing.

## Phase 2 — Inventory (before pilot)

- [ ] `approved-components.json` lists every MCP server, plugin and marketplace you allow
- [ ] Each entry passed the six-question review in `mcp_and_plugin_governance.md` §5
- [ ] Servers and marketplaces pinned

**Exit:** every server, plugin and marketplace found in each repo is on the approved list.

## Phase 3 — Instructions (pilot, 2-4 weeks)

- [ ] One shared `CLAUDE.md` per repo, under 200 lines, scoped rules in `.claude/rules/`
- [ ] `CLAUDE.local.md` gitignored
- [ ] Pilot group (3-8 people) named; weekly 15-minute feedback slot booked

**Exit:** each repo's CLAUDE.md files hold no secrets and no broken imports.

## Phase 4 — Adoption (expand)

- [ ] Each member runs `adoption_tracker.py --output json` monthly and shares only the JSON
- [ ] Monthly read-out: stage, active share, skills and MCP servers actually used, CLI version spread
- [ ] For a STALLED read-out: interview three inactive seats before changing policy

**Exit:** `adoption_tracker.py --merge ... --seats N` reports SPREADING or EMBEDDED.

## Decisions log

| Date | Decision | Owner | Revisit by |
|---|---|---|---|
| | | | |
