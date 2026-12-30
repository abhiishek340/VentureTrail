# Candidate matrix

Cutoff: 30 December 2026. This extends [Research.md](Research.md) with implementation files rather than prose guides. Each entry was read at the commit in the [source manifest](../skills/venture-trail/sources.json), or at the commit shown. None of the upstream code was executed. "Reimplement" means the idea was used and the code was written independently. **No upstream code was added in this round**, so the attribution list is unchanged.

## What was rechecked

- All 11 pinned archives were downloaded again over HTTPS **with certificate validation on** and passed `tools/verify_sources.py` byte for byte. Research.md discloses that the first download had validation turned off. That gap is closed. Signed commits were still not checked.
- Nine projects had no commits after the pin. gbrain and gstack each had two. None of those commits changes a file distributed here.

## Candidates

| Candidate | Task: input → output | Sample failure or limit found | Evidence it works | Cost to adopt | Decision |
|---|---|---|---|---|---|
| claude-skills `cfo-advisor/unit_economics_analyzer.py` | Cohort revenue → LTV, CAC payback | If month-12 revenue is **zero**, churn falls back to a default of 2% a month, so a cohort that left entirely gets a healthy LTV. Churn is also clamped to 0.1–30% without saying so. | None found for this script | Low, stdlib | **Reject the code.** Reimplement: a missing or zero denominator returns no number and the reason. |
| claude-skills `decision-logger/decision_tracker.py` | Markdown log → overdue and conflicting decisions | Supersession is a text field. Nothing links a decision to the evidence under it. | None found | Low | **Reimplement** due reviews. Reject free-text parsing. |
| lool `financial-model-review/runway.py` | Balance, burn, growth → scenarios | Keeps static and projected runway separate and labels cash that never runs out within the horizon. Applies a fixed 3% growth decay. | Large test suite, replayed runs | Medium: broad input schema | **Reimplement** the split. Reject the built-in decay, which is an unstated assumption for our users. |
| lool `market-sizing/sensitivity.py` | Assumption ranges → ranked sensitivity | An estimate may not call itself "sourced" to escape a wider range. | Tests | Medium | **Reimplement** low, base and high ranges with a stated basis. |
| lool deck-review [issue 8](https://github.com/lool-ventures/founder-skills/issues/8) | Printed figure against recorded figure | A tolerance based on significant digits accepted "10" recorded as 14. | Reported with a reproduction, closed | None | **Lesson:** compare recorded numbers exactly. |
| gstack `bin/gstack-evidence` | Test command → receipt bound to content | Separates "ran zero tests" from "count unknown". Freshness follows the content of the working tree, not the clock alone. [Issue 5900](https://github.com/garrytan/gstack/issues/5900): SHA-256 repositories always read as stale. | Many targeted tests | High: Bun, wraps commands | **Reimplement** as a file importer. We never execute a command. Accept 40- and 64-digit revisions. |
| LifeOS `WORKFLOWS/engine/runner.ts` | Workflow definition → resumable run | Claims an occurrence before running so a duplicate is refused. Human steps park on disk. | Tests | High: Bun, daemon, model executor | **Reimplement** idempotency keys. Reject the runner. |
| gbrain `correction-pipeline` | User correction → root cause and edits | A prose procedure. Its own text says routing is "a harness convention, not a mechanical guarantee". | Published retrieval benchmark, none for corrections | High: Postgres or bundled engine | **Reimplement** as a deterministic preview. Keep the excerpt already used. |
| gaios `tools/experiment_log.py` | Runs → best metric | "best" picks from any row marked *keep*. No threshold, sample or deadline is recorded, so success can be defined afterwards. | None found | Low | **Reject.** Our experiment records fix the rule first and label retrospective tests. |
| gaios `tools/open_loops.py` | Commitments → overdue list | Works. Separate file, no link to a decision. | None found | Low | **Reimplement** as tasks linked to records. |
| pm-skills `summarize-interview` | Transcript → summary | Template asks for participants' full names. | Packaging tests only | None | **Reimplement** with participant codes and past behaviour. |
| marketingskills `evals/triggers` | Prompts → which skill fired | Identical crowded runs scored 80–88%, so a few points mean nothing. Descriptions that omit the user's question lost advice-style prompts. | Raw results published, held-out sets | About $0.05 a prompt | **Adopt the lesson:** short description that names the questions it answers. |
| superpowers brainstorm server | Local browser companion | A loopback server is reachable by any tab. A per-session key guards every endpoint, reads included. | Security tests | Node | **Reimplement** in the local interface. |
| makerskills `decide`, `radar` | Decision → log entry; topic → signals | Good questions. No later check of whether inputs still hold. `radar` needs network access. | None found | Low | Keep the excerpts already used. **Reject** monitoring: it would add hidden network requests. |
| startup-founder-skills | Prompts for 50 founder jobs | Text only, no executable checks. | None found | Low | Keep the excerpts already used. |

## Closest alternatives

| Project · commit | What it does well | Gap relevant to us |
|---|---|---|
| [ARCAS FounderOS · 42cbd1b](https://github.com/ARCASSystems/FounderOS/tree/42cbd1be825029272593f39e7a3218e433510c7c) (MIT) | The most active competitor, with a push the day before the cutoff. Its buyer record separates receipts, refunds and repeat orders. Decay dates. Honest `verify.py` that lists what it did not check. Undo. | We found no computed link from a corrected receipt to the decision and launch that used it. |
| [Impact Brussels FounderOS · 8306722](https://github.com/impactbrussels/FounderOS/tree/83067222c3d99b5afed2cb90c4c3dc301a4b0729) (code Apache-2.0, content CC BY 4.0) | Clear guided journey. A `customer-proxy` agent plays a buyer and says it is not a substitute for one. | The distinction is prose. Here a record marked AI-generated cannot count as customer evidence. |
| [claude-founder-os · 127bc8d](https://github.com/tkhribech/claude-founder-os/tree/127bc8d6f8864e389d415ca3efbcd93b50f1bfb3) (MIT) | Concise verification rules, tiny footprint. | Instructions only. |
| [adrkit · 6df0774](https://github.com/mbeacom/adrkit/tree/6df07742914734ee353858607505f60b1ef931da) (engineering decisions) | Typed records with an `affects` field and a review queue in CI. | Links decisions to code paths, not to measurements. |

A web search also surfaced [forgeplan](https://forgeplan.pages.dev/blog/decisions-not-prompts), [decisis](https://pypi.org/project/decisis/), [evolving](https://docs.rs/crate/evolving/0.1.9/source/README.md) and [a paper on expiry of architectural decisions](https://arxiv.org/html/2601.21116). They were read only as search summaries, not inspected. They target engineering decisions. **Evidence-aware decision records are not a new idea**, and we do not claim they are. The narrower claim to test is whether field-level correction reopens the right founder decisions and leaves the rest alone.

## Gaps that remain

- No founder used any of these tools for this review.
- Popularity was not used as evidence. Most entries publish no outcome data, and neither do we.
- Commercial products were not evaluated.
