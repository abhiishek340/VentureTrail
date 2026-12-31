# What works, and how it was checked

State at 1.3.0, which is not released yet. *Journey* means `tools/journey.py`, which walks through the product as a new user. *Ten journeys* means `tools/journeys.py`. *Tests* names the file in `tests/`. `python3 tools/verify.py` runs both, here and in a clean copy taken from the release archive.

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
| Do all of it in a browser that only this computer can reach | `test_server`, `test_api`, `test_api_work`, `test_web`; `tools/browser_check.js` in Chromium and WebKit |
| Ask in plain words and get a plan, an answer or an honest "not sure" | `test_router`, `test_runs`, `evaluation/routing.py` |
| Work through a plan with checked answers, objections and approval | Ten journeys: startup, engineering, approval; `test_runs` |
| Prepare a launch that cannot be sent before approval | Ten journeys: marketing |
| Carry on after a crash without losing or repeating anything | Ten journeys: recovery; `test_runs` |
| Keep facts over time, settle contradictions, erase for good | Ten journeys: memory, isolation; `test_memory` |
| Keep goals, tasks and regular pages | Ten journeys: operations; `test_work` |
| Add a skill, have it checked and found | Ten journeys: extension |
| Let a model answer steps within limits | `test_runs` with stand-ins; once live with the `claude` program |
| Read issues from GitHub, serve an assistant over MCP | `test_work` with recorded replies; both once live |
| Run the calculators and checkers of the skills | `test_tooling`, `test_abilities`; 598 cases with `tools test` |
| See for every part whether it was used for real, tested or only checked in form | `test_abilities`, `test_tooling`; the page *What works* |
| Find a skill in everyday words, or let a model choose | `test_choose`, `evaluation/routing_heldout.py`; live with Claude Haiku |
| Search by meaning, see links, contradictions and origins | `test_meaning`, `test_insight`; measured with two real models |
| Let a run go on in the background, cancel it, copy it | `test_background`, `test_runs` with real processes and stand-in models |
| Ask several models and keep the disagreement | `test_council`, `test_castmate`; one council live with Claude |
| Follow public sources | `test_watch`; live for six kinds of source |
| Use outside services with a code for every change | `test_connect` with a server made for the test; live for a browser, files and time |
| Helpers for money, slides, recordings, notes and more | `test_maker_*`; [status of each](Makerskills-parity.md) |
| Install the skill for an assistant and remove it cleanly | `test_install`; discovery seen in Codex 0.180.0 |

## Not verified

- **Whether people decide better.** The comparison in [Evaluation.md](Evaluation.md) covers short questions to a model, and it was a draw.
- **Whether the skills help.** Their scripts were checked on made-up cases. The advice in the texts was read by AI reviewers and not measured.
- Jira, Confluence, Gmail, Calendar, Drive, Slack, Notion, Stripe, Linear and GitHub through `connect` with a real account.
- Live calls to codex, anthropic, openai, gemini and ollama. Their commands and requests are tested against stand-ins.
- A live session with the installed skill in Claude Code or Codex.
- Windows, Linux desktop browsers, Firefox, Safari itself (only its engine was tested), real phones and screen readers.

## Next, in this order

1. **Five people use it on a decision they recently reversed.** Look for links they expected and did not get, because a missing link is the most harmful failure.
2. **Test where it should help:** facts recorded over weeks, some later corrected, more than fits in one question.
3. **Measure the twenty most used skills** against a plain request. Remove those that do not earn their cost.
4. Point out likely missing links when a conclusion quotes a number that no input holds.
5. Test with people who use a screen reader, and in Firefox.
6. Keep states in the file, once someone has a project that needs it.
7. Trying the connections for a calendar and a mailbox with an account, read-only and one at a time, by someone who wants them.

Left out on purpose: accounts, sync, sending or publishing, and a bundled model.
