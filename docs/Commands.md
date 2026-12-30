# Commands

<!-- Written by tools/build_docs.py. Change the source, then run it again. -->

103 commands. Run them as `python3 vt.py COMMAND`, or `vt COMMAND` after installing. Options such as `--db`, `--project`, `--json` and `--request` go before the command. `--help` after a command explains its options.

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
| `search WORDS ... [--as-of DATE] [--everywhere]` | Search all recorded text |  |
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
| `remember TEXT ... [--kind fact\|lesson\|preference\|event\|constraint\|goal] [--applies-to TEXT] [--since DATE] [--origin stated\|observed\|external\|inferred\|predicted] [--link LINK]` | Keep a fact, lesson, preference, goal, limit or event | yes |
| `recall QUESTION ...` | Ask what was decided, why, what changed, what depends on something, or what was learned |  |
| `facts` | Show what is known, since when, and what has been replaced |  |
| `conflicts` | List facts that cannot both hold and records that may be duplicates |  |
| `same RECORD OTHER` | Treat two people, companies or products as one. Can be undone | yes |
| `different RECORD OTHER` | Remember that two similar records are not the same | yes |
| `share RECORD --reason REASON` | Let the other projects in this file read one record | yes |
| `unshare RECORD --reason REASON` | Stop sharing a record | yes |
| `erase RECORD [--confirm CODE]` | Remove a record's content for good. `withdraw` keeps it in the history | yes |
| `ask REQUEST ... [--skill SKILL] [--workflow WORKFLOW] [--start] [--calls CALLS] [--minutes MINUTES] [--usd USD] [--attempts ATTEMPTS] [--at-once AT_ONCE]` | Say what you want. Answers from memory, or shows a plan with the skills it would use | yes |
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
| `run auto RUN --with claude\|codex\|anthropic\|openai\|gemini\|ollama [--model MODEL] [--timeout TIMEOUT] [--yes]` | Let a model work through the thinking steps. Sends project text to the provider you name | yes |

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

## skills: Find, check, switch, copy and write skills

| Command | What it does | Writes |
|---|---|---|
| `skills list [CATEGORY] [--all] [--brief]` | List categories, or the skills of one |  |
| `skills search WORDS ...` | Find skills by words |  |
| `skills inspect SKILL [--full]` | Show what a skill needs, does and produces, and where it came from |  |
| `skills recommend REQUEST ...` | Choose skills for a request in plain words, and say why |  |
| `skills validate [SKILL ...]` | Check skills for missing parts, broken links, clashes and changed files |  |
| `skills enable SKILL_OR_CATEGORY ...` | Offer a skill or category again in this folder |  |
| `skills disable SKILL_OR_CATEGORY ...` | Stop offering a skill or category in this folder |  |
| `skills test [SKILL ...]` | Check that example requests lead to each skill, and that its files are sound |  |
| `skills create SKILL --category CATEGORY --summary SUMMARY` | Start a skill of your own in this folder |  |
| `skills add SKILL_OR_CATEGORY ... --to FOLDER` | Copy skills, or one whole category, into an assistant's skills folder |  |
| `skills update --in FOLDER` | Bring copied skills up to date with this catalog. Edited ones are left alone |  |
| `skills drop [SKILL ...] --from FOLDER` | Remove copied skills from an assistant's folder. Edited ones stay |  |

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
