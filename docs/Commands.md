# Commands

<!-- Written by tools/build_docs.py. Change the source, then run it again. -->

205 commands. Run them as `python3 vt.py COMMAND`, or `vt COMMAND` after installing. Options such as `--db`, `--project`, `--json` and `--request` go before the command. `--help` after a command explains its options.

**Writes** says whether a command can change your project file. Commands that change earlier records show the effect first and ask for a code.

## Single commands

| Command | What it does | Writes |
|---|---|---|
| `check` | Check the packaged guides against their recorded hashes |  |
| `list` | List the stages |  |
| `guide STAGE` | Print guidance for one question. Saves nothing |  |
| `plan STAGE` | Show the stages needed to reach a goal |  |
| `status` | Show the state of every stage |  |
| `next STAGE` | Say what to do next for a goal |  |
| `template STAGE` | Print an empty record for a stage |  |
| `prompt STAGE` | Print the prompt for a stage with its inputs and guides |  |
| `save FILE` | Save a completed stage record | yes |
| `report` | Print the stage-by-stage report |  |
| `history` | Print every revision as JSON |  |
| `new NAME [--path new-idea\|existing\|question]` | Start a project | yes |
| `projects` | List the projects in this file |  |
| `today` | Show what needs a decision now |  |
| `fields [TYPE]` | Show record types, or the fields of one type |  |
| `add TYPE [field=value ...] [--link LINK]` | Add a record, such as a source, claim, task or decision | yes |
| `show RECORD` | Show one record, why it needs review and its evidence |  |
| `trace RECORD` | Follow a conclusion down to its evidence |  |
| `search WORDS ... [--as-of DATE] [--everywhere] [--meaning PROVIDER] [--send]` | Search all recorded text |  |
| `correct RECORD [field=value ...] [--link LINK] [--unlink RECORD] [--wording] [--confirm CODE] --reason REASON` | Correct fields or evidence of a record. Shows the effect first | yes |
| `exclude RECORD ROW [--confirm CODE] --reason REASON` | Stop counting one dataset row, such as a duplicate order | yes |
| `include RECORD ROW [--confirm CODE] --reason REASON` | Count an excluded dataset row again | yes |
| `withdraw RECORD [--confirm CODE] --reason REASON` | Withdraw a record. It stays in the history | yes |
| `undo CHANGE [--confirm CODE] --reason REASON` | Put back what one change replaced | yes |
| `timeline` | Show every change with its reason |  |
| `import FILE --observed DATE [--kind KIND] [--quality firsthand\|reported\|inferred\|synthetic] [--key KEY] [--set field=value] [--redact]` | Import a .txt, .md or .csv file as evidence | yes |
| `refresh RECORD [--file FILE] [--wording] [--redact] [--vanished excluded\|counted] [--confirm CODE] --reason REASON` | Bring a changed evidence file up to date | yes |
| `receipt FILE --revision REVISION [--suite NAME]` | Import a JUnit XML or Jest/Vitest JSON test report | yes |
| `review RECORD [--code CODE] [--by NAME] [--note NOTE] [--reject]` | Read a record in full, then approve or reject exactly that version | yes |
| `ready` | Check whether the launch is supported by its evidence |  |
| `document record\|plan\|weekly\|board [--since DATE]` | Draft a decision record, build plan, weekly review or board update |  |
| `export FILE [--with-text]` | Write the project to a JSON file that others can check |  |
| `check-export FILE` | Recompute every number in an export |  |
| `backup FILE` | Copy the database and check the copy |  |
| `restore FILE` | Replace the database with a checked backup. Keeps the old one |  |
| `verify-data` | Check the database for damage or outside edits |  |
| `calc [FORMULA] [FILE]` | List formulas, or calculate one without saving |  |
| `serve [--no-open] [--port PORT]` | Open the browser interface for this folder |  |
| `demo [--no-open] [--port PORT]` | Open a guided five-minute demo with fictional data. Leaves nothing behind |  |
| `install --to FOLDER [--update]` | Copy the skill into a skills folder that you name. Changes nothing else |  |
| `remove --from FOLDER` | Remove an installed copy. Files you edited are kept |  |
| `ingest FILE [--me ME]` | Find candidate decisions, promises, wishes, questions and facts in a call or message |  |
| `unstuck [WALL ...] [--kind KIND] [--ideas FILE]` | Name the kind of wall you face and the ways of thinking that fit it |  |
| `idea [QUESTION=MARK ...]` | Nine questions about a business idea and a verdict by fixed rules |  |
| `board` | Sort open tasks by weight and date, and say when too much is going on at once |  |
| `remember TEXT ... [--kind fact\|lesson\|preference\|event\|constraint\|goal] [--applies-to TEXT] [--since DATE] [--origin stated\|observed\|external\|inferred\|predicted] [--link LINK]` | Keep a fact, lesson, preference, goal, limit or event | yes |
| `recall QUESTION ...` | Ask what was decided, why, what changed, what depends on something, or what was learned |  |
| `facts` | Show what is known, since when, and what has been replaced |  |
| `conflicts` | List facts that cannot both hold and records that may be duplicates |  |
| `same RECORD OTHER` | Treat two people, companies or products as one. Can be undone | yes |
| `different RECORD OTHER` | Remember that two similar records are not the same | yes |
| `share RECORD --reason REASON` | Let the other projects in this file read one record | yes |
| `unshare RECORD --reason REASON` | Stop sharing a record | yes |
| `erase RECORD [--confirm CODE]` | Remove a record's content for good. `withdraw` keeps it in the history | yes |
| `ask REQUEST ... [--skill SKILL] [--workflow WORKFLOW] [--with claude\|codex\|anthropic\|openai\|gemini\|ollama] [--model MODEL] [--offline] [--start] [--calls CALLS] [--minutes MINUTES] [--usd USD] [--tokens TOKENS] [--max-steps MAX_STEPS] [--attempts ATTEMPTS] [--at-once AT_ONCE]` | Say what you want. Answers from memory, or shows a plan with the skills it would use | yes |
| `init NAME [--path new-idea\|existing\|question]` | Create a project in this folder and say what to do first | yes |
| `onboard [--goal TEXT] [--limit TEXT] [--unknown TEXT]` | Record goals, limits and open questions, or see what is still missing | yes |
| `doctor` | Check this installation, the project file and which connections are set up |  |
| `update` | Say how to get a newer version. Changes nothing by itself |  |
| `weekly [--since DATE]` | What changed in the last seven days, what is stuck and what comes next |  |
| `monthly` | Goals against numbers, decisions, lessons and open questions of the last month |  |
| `explain RECORD` | Say in plain words what a record rests on, what rests on it and whether it still holds |  |
| `decide QUESTION --option OPTION --choose OPTION [--verdict go\|wait\|stop] --because TEXT --worst TEXT --gives-up TEXT [--owner OWNER] [--link LINK] --revisit DATE` | Record a decision with its alternatives, its price and a day to look again | yes |
| `compare --criteria "cost=3, speed=1" --option "NAME: cost=4, speed=2"` | Compare options by weighted criteria and see what would change the winner |  |
| `evidence [RECORD] [--sources]` | How well each claim is supported, how independent its sources are and what is missing |  |
| `research QUESTION ... [--start]` | Plan research on a question: what is known, what to look for and who checks it | yes |
| `verify --report REPORT [--suite SUITE] -- COMMAND ...` | Run your own test command and record its report for the exact revision | yes |
| `evaluate` | Measure this copy: routing, memory and correction checks. Needs the full download |  |
| `mcp [--write]` | Serve this project to an assistant over the Model Context Protocol | yes |

## skills: Find, check, switch, copy and write skills

| Command | What it does | Writes |
|---|---|---|
| `skills list [CATEGORY] [--all] [--brief]` | List categories, or the skills of one |  |
| `skills search WORDS ...` | Find skills by words |  |
| `skills inspect SKILL [--full]` | Show what a skill needs, does and produces, and where it came from |  |
| `skills recommend REQUEST ... [--with claude\|codex\|anthropic\|openai\|gemini\|ollama] [--model MODEL] [--embed PROVIDER] [--offline]` | Choose skills for a request in plain words, and say why |  |
| `skills feedback [REQUEST ...] [--right SKILL] [--wrong SKILL] [--list] [--erase NUMBER]` | Say which skill was right or wrong for a request. Kept only in this folder, and used for similar requests |  |
| `skills validate [SKILL ...]` | Check skills for missing parts, broken links, clashes and changed files |  |
| `skills enable SKILL_OR_CATEGORY ...` | Offer a skill or category again in this folder |  |
| `skills disable SKILL_OR_CATEGORY ...` | Stop offering a skill or category in this folder |  |
| `skills test [SKILL ...]` | Check that example requests lead to each skill, and that its files are sound |  |
| `skills create SKILL --category CATEGORY --summary SUMMARY` | Start a skill of your own in this folder |  |
| `skills add SKILL_OR_CATEGORY ... --to FOLDER` | Copy skills, or one whole category, into an assistant's skills folder |  |
| `skills update --in FOLDER` | Bring copied skills up to date with this catalog. Edited ones are left alone |  |
| `skills drop [SKILL ...] --from FOLDER` | Remove copied skills from an assistant's folder. Edited ones stay |  |
| `skills propose [RUN] [--name ID] [--category CATEGORY] [--least LEAST]` | Find work that keeps coming back, or draft a skill from a run that worked |  |
| `skills similar WORDS ...` | See whether a skill for this exists before you write one |  |
| `skills licence PLACE` | See whether you may adapt someone's text or code |  |
| `skills score FOLDER` | Ten checks on the text of a skill, with the reason for each miss |  |

## tools: Run the calculators and checkers that came with the skills

| Command | What it does | Writes |
|---|---|---|
| `tools list [WORDS ...]` | List them with what is known about each |  |
| `tools show TOOL` | What one tool needs and gives, with an example to try |  |
| `tools try TOOL [--case N]` | Run one tool on its made-up example |  |
| `tools run [--keep FOLDER] [--save] TOOL ...` | Run one tool on your own files. Options for `run` go before the tool's name |  |
| `tools test [TOOLS ...]` | Run every made-up example and compare the results |  |

## connect: Read from GitHub, a browser, Jira, mail, notes and more, through servers that others maintain

| Command | What it does | Writes |
|---|---|---|
| `connect presets [PRESET]` | List the services that are ready to be added. Contacts nothing |  |
| `connect add NAME [--preset PRESET] [--env NAME[=VALUE]] [--header 'NAME: VALUE'] [--variable OLD=NEW] [--folder FOLDER] [--url URL] [--program PROGRAM]` | Write down a connection. Contacts nothing |  |
| `connect list` | Show every connection and how it stands. Contacts nothing |  |
| `connect test NAME [--timeout TIMEOUT]` | Start or contact one server and say whether it works |  |
| `connect tools NAME [--full] [--timeout TIMEOUT]` | List what a server offers and what may be called |  |
| `connect accept NAME [--code CODE] [--timeout TIMEOUT]` | Read the tools of a server and accept them as they are. Without --code it only shows them |  |
| `connect allow NAME TOOL [--stop]` | Permit one tool that may change something. Every call still needs its own code |  |
| `connect call NAME TOOL [--input JSON] [--then 'TOOL {JSON}'] [--code CODE] [--save] [--redact] [--timeout TIMEOUT] [--hold SECONDS]` | Call a tool and print what comes back | yes |
| `connect remove NAME` | Forget a connection and what was accepted for it |  |

## ci: Find wasted minutes and risks in GitHub Actions

| Command | What it does | Writes |
|---|---|---|
| `ci check [FOLDER]` | Check the workflow files of a local repository, without the network |  |
| `ci audit REPOSITORY [--days DAYS] [--runs RUNS]` | Measure build minutes of a GitHub repository. Reads api.github.com through the signed-in gh program |  |
| `ci steps REPOSITORY RUN` | Show how long each step of one run took. Reads api.github.com through gh |  |
| `ci repos OWNER [--days DAYS]` | Show which public repositories of an owner use build minutes. Reads api.github.com through gh |  |

## paste: Check and prepare text before you share it

| Command | What it does | Writes |
|---|---|---|
| `paste check FILE` | Find secrets and private data in a text |  |
| `paste for FILE [--to TO] [--redact] [--allow KIND]` | Tidy a text and write it for Slack, GitHub, mail and other places. Only prints it |  |

## domain: Look for a free domain name

| Command | What it does | Writes |
|---|---|---|
| `domain check NAMES ...` | Ask the registries whether names are taken. Contacts data.iana.org and the registry of each ending |  |
| `domain ideas WORDS ... [--ending ENDING] [--with WORD] [--check]` | Make name variants from one or two words. No network unless you add --check |  |

## money: Work out loans, a home, a large purchase and savings

| Command | What it does | Writes |
|---|---|---|
| `money loan --amount AMOUNT --rate RATE --years YEARS [--extra EXTRA]` | Monthly payment, interest and yearly schedule of a loan |  |
| `money refinance --owed OWED --rate RATE --months-left MONTHS_LEFT --new-rate NEW_RATE --new-years NEW_YEARS --costs COSTS` | Compare a new loan with the one you have |  |
| `money saving [--start START] [--monthly MONTHLY] --rate RATE --years YEARS [--goal GOAL]` | What regular saving grows to |  |
| `money purchase --price PRICE --years YEARS [--resale RESALE] [--other-return OTHER_RETURN] [--loan-down LOAN_DOWN] [--loan-rate LOAN_RATE] [--lease-month LEASE_MONTH] [--lease-upfront LEASE_UPFRONT]` | Pay at once, borrow or lease: compare the cost |  |
| `money home FILE` | Costs, returns and stress cases of buying a home, from a JSON file |  |

## cash: Close a month from bank exports and forecast company cash

| Command | What it does | Writes |
|---|---|---|
| `cash close FILE [--month MONTH] [--balance ACCOUNT=AMOUNT] [--opening ACCOUNT=AMOUNT] [--card ACCOUNT] [--column FIELD=NAME] [--dates mdy\|dmy] [--rules RULES] [--partners PARTNERS]` | Month ends that agree with the bank to the cent, with categories and usual mistakes |  |
| `cash forecast FILE` | Project company cash month by month, with scenarios, against a floor |  |

## deck: Turn a Markdown outline into slides

| Command | What it does | Writes |
|---|---|---|
| `deck check FILE` | Check an outline for full slides, numbers without a source and empty phrases |  |
| `deck build FILE [--out OUT] [--pdf] [--replace]` | Make one HTML file with all slides, keyboard control, notes and two themes |  |

## media: Transcripts, important moments and pictures from recordings

| Command | What it does | Writes |
|---|---|---|
| `media transcript [--chapters CHAPTERS] [--language LANGUAGE] SOURCE [--out OUT] [--replace]` | Turn captions into a readable transcript with times |  |
| `media moments [--chapters CHAPTERS] [--language LANGUAGE] SOURCE [--word WORD]` | Find the moments where something is broken, confusing or should change, and an outline by words |  |
| `media frames VIDEO FOLDER [--at TIMES] [--every SECONDS] [--scenes] [--most MOST]` | Take pictures from a video file. Needs ffmpeg |  |
| `media keep [--chapters CHAPTERS] [--language LANGUAGE] SOURCE --observed DATE [--redact]` | File a transcript as evidence in the project | yes |

## book: Read an EPUB, text or PDF book by chapter

| Command | What it does | Writes |
|---|---|---|
| `book list FILE` | List the chapters of a book and how long each takes to read |  |
| `book chapter FILE CHAPTER` | Print one chapter |  |
| `book quote FILE WORDS ...` | Check that a quote is really in the book, and where |  |
| `book keep FILE CHAPTER --observed DATE [--redact]` | File one chapter as evidence in the project | yes |

## post: Read one public post from Bluesky, Mastodon or Hacker News

| Command | What it does | Writes |
|---|---|---|
| `post read URL` | Read one public post. Contacts public.api.bsky.app, hn.algolia.com or the Mastodon server in the address |  |
| `post keep URL [--redact]` | Read one public post, from the same places as `post read`, and file it as evidence | yes |

## notes: Exchange project knowledge with a folder of Markdown notes, such as an Obsidian vault

| Command | What it does | Writes |
|---|---|---|
| `notes export FOLDER` | Write every record as a linked note under FOLDER/VentureTrail. Edited notes are left alone |  |
| `notes import FOLDER [--yes] [--reason REASON] [--only NOTE] [--observed DATE]` | Bring edited notes back as corrections, and new notes as evidence. Shows the effect first | yes |
| `notes check FOLDER` | Find broken links, orphans, old and unreviewed notes in any folder of Markdown |  |

## posts: Keep and check drafts of posts in this folder. Never publishes

| Command | What it does | Writes |
|---|---|---|
| `posts add ask\|build\|teach ABOUT bluesky\|linkedin\|mastodon\|threads\|x TEXT [--day DATE]` | Keep a draft |  |
| `posts list` | Show drafts and posted ones |  |
| `posts check` | Check length, links, repeats, spacing and the share of posts that ask |  |
| `posts plan [--days DAYS]` | Suggest a kind and subject for each coming day |  |
| `posts posted POST DAY` | Note that you published a draft yourself |  |
| `posts drop POST` | Delete a draft from the list |  |

## dispute: Put together evidence for a disputed payment. Never submits

| Command | What it does | Writes |
|---|---|---|
| `dispute build FOLDER [--out OUT]` | Check the evidence in a folder, order events in time and write a packet for a person to send |  |

## loop: Design work that repeats, with an end and a budget

| Command | What it does | Writes |
|---|---|---|
| `loop plan NAME TASK [--every hour\|day\|weekday\|week\|month] --out OUT [--replace]` | Start a plan for repeated work. You fill in the open parts |  |
| `loop check FILE` | Check that repeated work ends, cannot do things twice, and what it costs a month |  |

## page: Check a web page

| Command | What it does | Writes |
|---|---|---|
| `page check PAGE` | Find faults in one page: labels, headings, zoom, dead links, focus and themes |  |

## memory: Connections, contradictions, origins, upkeep and context for a question

| Command | What it does | Writes |
|---|---|---|
| `memory vectors [--forget]` | Show which vectors are kept for search by meaning, or delete them |  |
| `memory path ONE OTHER [--steps STEPS] [--as-of DATE]` | How two records, people or companies are connected |  |
| `memory near RECORD [--steps STEPS] [--as-of DATE]` | What a record is connected to, within some steps |  |
| `memory suggest [--send] [--meaning PROVIDER]` | Connections that seem to be missing. Nothing is stored until you accept one |  |
| `memory link ONE OTHER --how TEXT [--since DATE] [--until DATE]` | Accept or add a connection between two records | yes |
| `memory refuse ONE OTHER [--contradiction]` | Remember that a suggested connection, or a suspected contradiction, is wrong | yes |
| `memory contradictions [--send] [--meaning PROVIDER] [--judge claude\|codex\|anthropic\|openai\|gemini\|ollama] [--model MODEL]` | Find statements that may not both hold, beyond equal facts. Decides nothing |  |
| `memory sources RECORD` | Follow a statement back to its first sources, and see which of them are really one |  |
| `memory upkeep [--send] [--meaning PROVIDER]` | What is stale, unsupported, repeated, unconnected, expired or contradictory, and how to repair it |  |
| `memory merge DROP KEEP [--confirm CODE]` | Join two records that say the same. Shows the effect first | yes |
| `memory close RECORD [--confirm CODE]` | End an expired fact on the day it expired. Shows the effect first | yes |
| `memory context QUESTION ... [--budget TOKENS] [--send] [--meaning PROVIDER]` | Quotes from the records that matter for a question, within a budget, with what was left out |  |
| `memory decisions QUESTION ... [--send] [--meaning PROVIDER]` | Earlier decisions like a new question: reasons, what came of them and what has changed since |  |

## run: Work on a goal in steps: hand out, check, approve, stop, resume

| Command | What it does | Writes |
|---|---|---|
| `run list` | List the runs of this project |  |
| `run show RUN` | Show where each step of a run stands |  |
| `run report RUN` | Print the results of a run as a document, answer first |  |
| `run next RUN [STEP] [--by BY] [--all]` | Hand out the next step: prints what the role needs and marks it as started | yes |
| `run done RUN STEP FILE [--by BY]` | Check an answer against what the role has to deliver, and record it | yes |
| `run failed RUN STEP --why WHY [--by BY]` | Say that a step did not work, so it can be tried again | yes |
| `run release RUN STEP [--why WHY]` | Free a step that was handed out and never came back | yes |
| `run approve RUN STEP [--by BY] [--note NOTE] [--code CODE] [--reject]` | Read a result and decide on it. Without --code it only shows the result | yes |
| `run settle RUN STEP --happened yes\|no --note NOTE` | Say whether an interrupted outside action really happened | yes |
| `run skip RUN STEP --why WHY` | Leave a step out, with a reason | yes |
| `run stop RUN [--why WHY]` | Stop a run. A `run auto` in another window ends within a second or two | yes |
| `run keep RUN [--add]` | Turn suggested tasks and lessons of a run into records | yes |
| `run auto RUN --with RUNNER[:MODEL] [--model MODEL] [--timeout TIMEOUT] [--reviewer RUNNER[:MODEL]] [--step KEY=RUNNER[:MODEL]] [--fallback RUNNER[:MODEL]] [--planner RUNNER[:MODEL]] [--background] [--yes]` | Let a model work through the thinking steps. Sends project text to the provider you name | yes |
| `run watch RUN [--once]` | Follow the work on a run. Closing this does not end the work |  |
| `run cancel RUN` | End the work on a run, also in the background. The run can go on later | yes |
| `run saved RUN` | List the saved states of a run. Each finished step is one |  |
| `run fork RUN --at STEP` | Start a new run from a saved state of another. The original stays as it is | yes |
| `run extend RUN [--accept CODE] [--reject CODE] [--propose FILE] [--why WHY] [--with RUNNER[:MODEL]] [--yes] [--by BY]` | Read, make, accept or turn down proposals for more steps | yes |

## workflows: Ready-made plans for common goals

| Command | What it does | Writes |
|---|---|---|
| `workflows list` | List ready-made plans |  |
| `workflows show WORKFLOW` | Show the steps of a plan |  |
| `workflows check` | Check every plan for missing steps, loops and unsafe order |  |

## agents: The roles that steps are handed to

| Command | What it does | Writes |
|---|---|---|
| `agents list [ROLE]` | List the roles, or what one of them sees, may do and must deliver |  |
| `agents runners` | Show which models can be used from here |  |

## council: Put one question to several models and keep where they disagree

| Command | What it does | Writes |
|---|---|---|
| `council ask QUESTION ... --with MODELS [--as VIEWS] [--chair RUNNER[:MODEL]] [--fallback RUNNER[:MODEL]] [--timeout TIMEOUT] [--yes] [--calls CALLS] [--minutes MINUTES] [--usd USD] [--tokens TOKENS] [--max-steps MAX_STEPS] [--attempts ATTEMPTS] [--at-once AT_ONCE]` | Ask several models: alone first, then about each other's points, then a summary that keeps the disputes | yes |
| `council show RUN` | Print what a council agreed on, what stays disputed and the minority view |  |
| `council views` | List the sides a council can look from, with their questions |  |

## castmate: Hand one text to several model programs at once, read-only

| Command | What it does | Writes |
|---|---|---|
| `castmate list` | List the model programs and models that can be asked, and which are installed |  |
| `castmate test CASTMATE ...` | Ask each one for the word OK, to see whether it is installed and signed in |  |
| `castmate run --with CASTMATES --file FILE [--timeout TIMEOUT] [--cwd FOLDER] [--out FOLDER] [--yes]` | Hand one text to several model programs at once. They cannot change files |  |
| `castmate keep FOLDER --run RUN` | Record the answers as opinions of models and show them to the steps of a run | yes |

## watch: Follow public sources, see what is new and which records it may touch. Needs a network, and runs only when called

| Command | What it does | Writes |
|---|---|---|
| `watch add KIND TARGET [--focus TEXT] [--name NAME] [--every hour\|day\|week] [--what releases\|commits\|issues] [--least N] [--shorts] [--provider brave\|tavily] [--ignore TEXT] [--about RECORD]` | Add a source after reading it once. One that cannot be read is not added | yes |
| `watch focus [TEXT ...]` | Show or set what matters across all sources | yes |
| `watch list` | Show the watched sources |  |
| `watch pause SOURCE` | Leave a source out until you resume it | yes |
| `watch resume SOURCE` | Read a paused source again | yes |
| `watch remove SOURCE [--forget]` | Stop watching a source | yes |
| `watch run [SOURCE ...] [--all] [--dry-run] [--max-requests N] [--max-minutes N] [--max-items N] [--score-with NAME] [--model MODEL] [--usd N]` | Read the sources that are due and write one digest | yes |
| `watch digest [WHICH] [--list] [--find WORDS]` | Show a digest, or search the past ones |  |
| `watch promote NUMBER ... [--supports RECORD] [--contradicts RECORD] [--quote TEXT] [--offline]` | Keep items as source records. They count for or against a claim only if you say so | yes |
| `watch suggest [NUMBER ...] [--days DAYS]` | Which records recent items may touch, and which decisions may need another look. Changes nothing |  |
| `watch verify [RECORD ...] [--limit LIMIT]` | Check whether the quoted words of web sources still stand at their address | yes |
| `watch freshness [--all]` | How old the evidence is for its kind, and what is getting old |  |
| `watch doctor [--test]` | Show how each source is doing, its last success and its last error |  |
| `watch schedule [--at HH:MM] [--system launchd\|cron\|windows]` | Show the entry for your own scheduler. Installs nothing |  |

## routine: Reports that are due every day, week or month. You decide what calls them

| Command | What it does | Writes |
|---|---|---|
| `routine add TITLE --do today\|weekly\|monthly\|conflicts\|ready --every day\|week\|month [--on ON]` | Say which report is due and how often | yes |
| `routine list` | Show the routines, when they last ran and what is due |  |
| `routine run` | Write the reports that are due now | yes |
| `routine pause ROUTINE` | Stop a routine until you resume it | yes |
| `routine resume ROUTINE` | Let a paused routine run again | yes |
| `routine setup` | Show the line for your own scheduler. Installs nothing |  |

## integrations: Read from other places. Nothing is ever written there

| Command | What it does | Writes |
|---|---|---|
| `integrations list` | What can be connected, what each one reads and whether it is set up here |  |
| `integrations github OWNER/NAME [--yes]` | Read issues and pull requests into a dataset. Reads only, keeps no names | yes |

## Formulas

`calc FORMULA` prints a formula's inputs with an example.

| Formula | For | How |
|---|---|---|
| `count_rows` | Count rows that are not excluded | number of rows where excluded is empty and every filter matches |
| `sum_rows` | Add up a column | sum of a column over rows that are not excluded |
| `market_range` | Annual revenue range for one segment | accounts × reachable share × annual price, for each case |
| `runway` | Month-by-month cash | opening cash + receipts − payments, month by month; simple runway = opening cash ÷ average monthly net burn without one-time items |
| `retention` | Customers still active by age of cohort | active in month n ÷ customers in month 0; the overall figure weights cohorts by size and uses only cohorts old enough to have reached month n |
| `unit_economics` | Contribution, acquisition cost, payback and lifetime value | contribution = price − variable cost; acquisition cost = spend ÷ new customers; payback = acquisition cost ÷ contribution; lifetime value = contribution ÷ churn |
| `price_sensitivity` | Purchases at each tested price | conversion = bought ÷ offered; revenue per 100 offers = price × conversion × 100 |
| `net_revenue` | Recurring and one-time revenue after refunds | net = gross − refunds for each kind; annualised = net recurring × periods per year |
| `mrr_bridge` | Monthly recurring revenue from start to end, with retention | end = start + new + expansion − contraction − churned |
| `break_even` | Units and revenue at which costs are covered | units = fixed cost ÷ (price − variable cost), rounded up |
| `burn_multiple` | Money burned for each unit of new recurring revenue | net burn ÷ net new annual recurring revenue |
| `budget_variance` | Plan against actual, line by line | difference = actual − plan; percent of plan |
| `funnel` | How many people reach each step | step ÷ step before, and step ÷ first step |
| `ab_sample_size` | People needed per variant for a test of two rates | two-sided z test of proportions, normal approximation |
| `ab_result` | Did two variants really differ? | difference of two proportions with a confidence interval, normal approximation |
| `dilution` | Ownership after a funding round | new share = raise ÷ (pre-money + raise); a pool added before the round dilutes only the earlier holders |
| `pipeline` | What open deals are worth and whether they cover the target | weighted = Σ amount × chance; coverage = open ÷ target |
| `investment` | Is an investment worth it? | present value = Σ flow ÷ (1 + rate) ^ year; payback from undiscounted flows |
