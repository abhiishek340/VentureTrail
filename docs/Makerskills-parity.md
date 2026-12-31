# What came over from makerskills

<!-- Written by tools/build_docs.py. Change the source, then run it again. -->

26 skills of [coreyhaines31/makerskills](https://github.com/coreyhaines31/makerskills/tree/d1ca17e61d017b2c68570e7b5261546efcda88d2), compared on 2026-12-30. Most of them are instructions for an assistant. Here the parts that can be worked out exactly are programs with tests. Commands are run as `python3 vt.py COMMAND`.

This is a comparison of what is there, not of how good the results are. Both were not tried side by side with the same people or tasks.

| Skill | There | Here | Checked | Limits |
|---|---|---|---|---|
| business-brainstorm | Scores an idea on nine questions and gives a verdict by fixed rules, with an archive | `idea` applies the questions and verdict rules; the skill business-brainstorm guides the talk | FIXTURE_TESTED. 2026-12-30: the named tests were run on made-up data and passed. | The marks are your own judgement. No archive of ideas: keep the result with `decide` or `add` |
| castmate | Hands one task to several model programs | `castmate list, test, run, keep`: the same text to several model programs at once, read-only | FIXTURE_TESTED. 2026-12-30: the adapted upstream tests passed. `castmate test haiku` asked the real Claude program once. Every other program was a stand-in. | No mode in which the programs may write. Gemini, Codex and the others were not called. Some programs can read your disk |
| ci-audit | Measures GitHub Actions minutes, waiting, setup and failures, counts schedules, and lists fixes | `ci audit`, `ci steps`, `ci repos`, and `ci check`, which checks workflow files without the network | LIVE_VERIFIED. 2026-12-30: `ci audit cli/cli --runs 6 --days 3` read api.github.com with GET only. `ci check` ran on the 18 workflow files of cli/cli and on this repository. 2026-12-30: the named tests were run on made-up data and passed. | `ci steps` and `ci repos` were not run live. `ci repos` sees public repositories only. Workflow files that use YAML anchors or lists over several lines are reported as not read. The minutes are counted by the usual rules, not taken from a bill |
| company-brain | A shared vault with schema, trust marks, checks and roll-out | `notes export`, `notes import`, `notes check` with trust, review queue and one-author checks; the skill team-knowledge-base guides the roll-out | FIXTURE_TESTED. 2026-12-30: the named tests were run on made-up data and passed. | No automatic collection from chat or mail, no access rights for each person. Not opened in Obsidian itself |
| company-cfo | Month-end cash from transactions, categories, usual mistakes, forecast with scenarios, weekly pulse | `cash close` and `cash forecast`; `calc runway` and other formulas existed | FIXTURE_TESTED. 2026-12-30: the named tests were run on made-up data and passed. | Works from CSV exports only, never from a bank. Not tried on a real bank's export. Payroll and card tools are not compared. No chart. WATCH starts 20% above the floor, which is a choice made here |
| decide | Picks questions, compares options and archives the decision with a date to look again | `decide`, `compare` and `explain` record options, reasons, evidence and a date; the skill decision-brief guides the talk | IMPLEMENTED. Read only. Existing code was not run again by this part of the work | The choice of questions stays with the skill text |
| deep-research | Many sources, cross-checks and a cited report | `research`, `verify`, `compare` and `watch`; the skill deep-research guides the work | IMPLEMENTED. Read only. Existing code was not run again by this part of the work | No search engine is built in here |
| dispute-evidence | Prepares an app to keep evidence for payment disputes, and an admin export | `dispute build` checks a folder of evidence by reason and writes a packet with a timeline in UTC | FIXTURE_TESTED. 2026-12-30: the named tests were run on made-up data and passed. | Does not change your app: the audit of sign-in, consent and webhook code stays guidance. The checklists for each reason and the size limit were written from general knowledge of Stripe, so check them against its page. Never submits |
| domain | Checks names, makes variants, looks at the trademark and shops | `domain check` and `domain ideas` | LIVE_VERIFIED. 2026-12-30: asked data.iana.org and the registries of .com and .io about example.com and nic.io (both registered) and one made-up name (appears free). 2026-12-30: the named tests were run on made-up data and passed. | "Appears free" is never certain. No prices, no trademark search, no purchase. Endings without RDAP give unknown |
| ingest | Takes decisions, tasks, requests, questions and facts out of calls and messages and routes them | `ingest` lists candidates with their words, line and speaker; `import` files the text | FIXTURE_TESTED. 2026-12-30: the named tests were run on made-up data and passed. | Fixed English wording only, so it misses what is said indirectly. Accuracy on real calls was not measured. Files no issues and writes no replies |
| jab-hook | Plans and drafts posts with a rhythm between giving and asking, and pushes drafts to Typefully | `posts add, list, check, plan, posted, drop` | FIXTURE_TESTED. 2026-12-30: the named tests were run on made-up data and passed. | No Typefully and no publishing. Length on X is worked out by its published rules, not checked against X. Does not write the text |
| loopify | Designs repeated work with a stop rule and sets it going | `loop plan` and `loop check` for the design. To run it: `run auto --background` with limits, `watch schedule`, and `routine` | FIXTURE_TESTED. 2026-12-30: the named tests were run on made-up data and passed. | A plan from `loop` is not started by itself. You start the run or install the schedule |
| maker-council | Several points of view on one question | `council ask, show, views`: several models or sides answer alone, then answer each other, then a summary that must keep the disputes | LIVE_VERIFIED. 2026-12-30: one council with Claude on made-up content: 5 calls, 21,532 tokens, $0.008. | The sides are ways of looking and no real people, on purpose. When one model takes every place, they share its mistakes, and the report says so |
| paste | Cleans text, stops secrets and formats for each place | `paste check` and `paste for`; the guard at import existed | FIXTURE_TESTED. 2026-12-30: the named tests were run on made-up data and passed. | Prints only: pipe it to pbcopy yourself. Finds known patterns, so a clean result is no proof. Not pasted into the real Slack, GitHub or mail programs |
| personal-cfo | Formulas for a home, rent, refinancing, large purchases, savings and stress cases | `money home, loan, refinance, saving, purchase` | FIXTURE_TESTED. 2026-12-30: the upstream example (680,000 at 6.5% for 30 years) gives the same 4,298. 2026-12-30: the named tests were run on made-up data and passed. | Arithmetic, not advice. No tax law: rates count only if you give them. Selling costs are not counted. Upstream's archive and profile are not copied |
| product-manager | Leads a product from idea to release with gates, and sweeps the interface | `ready` is the release gate, `page check` finds provable faults of a page; skills for product work guide the rest | FIXTURE_TESTED. 2026-12-30: the named tests were run on made-up data and passed. | Reads the text of one page. Contrast, looks, speed and pages drawn by scripts need a browser |
| project-manager | A board for each business with limits and weekly review, through several services | `board` sorts tasks and warns of overload; tasks, `today` and `weekly` existed | FIXTURE_TESTED. 2026-12-30: the named tests were run on made-up data and passed. | One project at a time. No connection to Linear, Notion or Plane here |
| radar | Watches sources and writes digests | `watch add, run, digest, promote, suggest, verify, freshness, doctor, schedule` | LIVE_VERIFIED. 2026-12-30: Hacker News, GitHub releases, a blog feed, arXiv, Bluesky and a page were read from the real services. | The method was followed, no code was taken. No X, LinkedIn or Reddit. YouTube, Mastodon, prices and search ran against a local server only. The schedule is shown, never installed |
| read-book | Reads a book by chapter and writes notes, a summary or quotes | `book list, chapter, quote, keep`; the skill book-notes guides the notes | FIXTURE_TESTED. 2026-12-30: the named tests were run on made-up data and passed. | PDF was not tried, because pdftotext is not part of the tests. Only made-up EPUB files were read. Protected books and scans are refused. Notes and summaries need an assistant |
| second-brain | A vault with raw material, a wiki, links, checks and outputs | `notes export`, `notes import`, `notes check`; memory and evidence existed | FIXTURE_TESTED. 2026-12-30: the named tests were run on made-up data and passed. | Links added by hand are not brought back as evidence links. Not opened in Obsidian itself. Writing wiki pages from raw material needs an assistant |
| skillify | Makes, adapts, updates and tests skills | `skills propose, similar, licence, score`; create, validate and test existed | FIXTURE_TESTED. 2026-12-30: `skills score` ran over all skills of the catalog without a failure. 2026-12-30: the named tests were run on made-up data and passed. | The score judges wording, not whether a skill helps. Upstream's test-rubric.md is under CC BY 4.0 and was not copied |
| slide-deck | Writes a deck as React code and exports pictures, PDF or a web address | `deck check` and `deck build`, with `--pdf` | LIVE_VERIFIED. 2026-12-30: a made-up deck of 4 slides became a PDF of 4 pages with the installed Google Chrome; one PDF page and one slide were looked at. 2026-12-30: the named tests were run on made-up data and passed. | The dark theme, keys and notes were not tried by hand. No PowerPoint in or out, no upload. Full slides are judged by counting, so look at the result |
| social-fetch | Reads posts from many networks, partly with logins, scrapers or paid services | `post read` and `post keep` for Bluesky, Mastodon and Hacker News | FIXTURE_TESTED. 2026-12-30: only against a local stand-in server. The real sites were not asked. | X, LinkedIn, Instagram, TikTok, Threads and Reddit are left out on purpose: they need an account, a scraper or a paid service. If a site changes its answers this breaks with a plain message |
| toolify | Connects an outside service: keys, client, webhooks, checks | `connect presets, add, test, tools, accept, allow, call`: outside services through MCP, with 19 presets | LIVE_VERIFIED. 2026-12-30: browser, files, an Obsidian folder and the time were used for real. Jira, Confluence and Google servers started and listed their tools without an account. | Does not write a client into your own app; that stays with the skill third-party-integration. No account was connected |
| unstuck | Names the kind of wall and leads through ways of thinking to one to three chosen ideas | `unstuck`, also with `--ideas` to check the list | FIXTURE_TESTED. 2026-12-30: the named tests were run on made-up data and passed. | The kind of wall is guessed from English words, and can be set by hand. Having the ideas is up to you |
| watch-video | Transcript, pictures and analysis of a video | `media transcript, moments, frames, keep` | FIXTURE_TESTED. 2026-12-30: pictures were taken with the real ffmpeg from a video made for the test. yt-dlp is not installed, so web addresses ran against a stand-in program only. 2026-12-30: the named tests were run on made-up data and passed. | No speech recognition: bring a .vtt or .srt file. Reading a real web address was never tried |

## What the words mean

| Status | Meaning |
|---|---|
| GUIDANCE_ONLY | Written instructions. An assistant or a person does the work |
| IMPLEMENTED | Code is there, nothing has checked its results |
| STRUCTURALLY_VALIDATED | The code was read and runs, its results were not compared with known ones |
| FIXTURE_TESTED | Gives the expected results for made-up cases, each time the tests run |
| INTEGRATION_TESTED | Also tested together with the rest of VentureTrail |
| LIVE_VERIFIED | Also used once against the real service or program |
| BLOCKED | Cannot be tested here. The reason is given |
| DEPRECATED | Kept for its text. Something better here replaces it |

## Files

Where a file holds code or tables from there, the notice stands at its top.

| Skill | Taken over from | Files here | Needs |
|---|---|---|---|
| business-brainstorm | skills/business-brainstorm/SKILL.md, skills/business-brainstorm/references/framework.md | maker/thinking.py | Nothing beyond Python |
| castmate | skills/castmate/scripts/castmate.py, skills/castmate/scripts/test_castmate.py, skills/castmate/references/tools.json, skills/castmate/references/gemini-readonly-policy.toml, skills/castmate/references/amp-readonly-settings.json | castmate.py, castmate_tools.json, tests/test_castmate.py | At least one model program, signed in. macOS or Linux |
| ci-audit | skills/ci-audit/scripts/ci_audit.py, skills/ci-audit/SKILL.md | maker/ci.py, maker/yaml_lite.py | ci audit, steps and repos need the gh program, signed in. ci check needs nothing |
| company-brain | skills/company-brain/SKILL.md, skills/company-brain/references/schema.md | maker/notes.py | Nothing beyond Python |
| company-cfo | skills/company-cfo/references/eom-cash-methodology.md, skills/company-cfo/references/traps.md, skills/company-cfo/references/categorization.md, skills/company-cfo/references/scenario-projector.md | maker/cash.py | Nothing beyond Python |
| decide | nothing | none | Nothing beyond Python |
| deep-research | nothing | none | An assistant or a person who searches |
| dispute-evidence | skills/dispute-evidence/SKILL.md, skills/dispute-evidence/references/checklist.md | maker/dispute.py | Nothing beyond Python |
| domain | skills/domain/SKILL.md | maker/domain.py | Network for `domain check` |
| ingest | skills/ingest/SKILL.md | maker/ingest.py | Nothing beyond Python |
| jab-hook | skills/jab-hook/SKILL.md, skills/jab-hook/references/content-types.md, skills/jab-hook/references/voice.md | maker/posts.py | Nothing beyond Python |
| loopify | skills/loopify/SKILL.md | maker/loops.py | Nothing beyond Python |
| maker-council | nothing | council.py, tests/test_council.py | A model program or key |
| paste | skills/paste/references/secret-patterns.md, skills/paste/references/destinations.md | maker/paste.py, maker/markup.py | Nothing beyond Python |
| personal-cfo | skills/personal-cfo/references/calculators.md | maker/money.py | Nothing beyond Python |
| product-manager | skills/product-manager/references/ui-quality.md, skills/product-manager/references/ui-sweep.md | maker/page.py | Nothing beyond Python |
| project-manager | skills/project-manager/SKILL.md | maker/thinking.py | Nothing beyond Python |
| radar | nothing | fetchers.py, watch.py, cmd_watch.py, api_live.py, tests/test_watch.py | Network. Search needs a key for Brave or Tavily |
| read-book | skills/read-book/SKILL.md | maker/books.py | pdftotext for PDF files only |
| second-brain | skills/second-brain/SKILL.md, skills/second-brain/references/schema.md | maker/notes.py | Nothing beyond Python |
| skillify | skills/skillify/SKILL.md, skills/skillify/references/adapt-license-check.md | maker/skillwork.py | Nothing beyond Python |
| slide-deck | skills/slide-deck/references/export.md, skills/slide-deck/references/narrative-and-voice.md | maker/deck.py, maker/deck.html, maker/markup.py | Chrome, Chromium or Edge for the PDF only |
| social-fetch | skills/social-fetch/references/strategies.md, skills/social-fetch/references/output-schema.md | maker/openpost.py | Network |
| toolify | nothing | mcp_client.py, connect.py, cmd_connect.py, integrations.json, tests/test_connect.py | An account and key for most services |
| unstuck | skills/unstuck/SKILL.md, skills/unstuck/references/techniques.md | maker/thinking.py | Nothing beyond Python |
| watch-video | skills/watch-video/SKILL.md | maker/media.py | yt-dlp for web addresses, ffmpeg for pictures. Caption files need nothing |
