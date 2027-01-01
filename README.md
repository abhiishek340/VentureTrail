# VentureTrail

**Ask for what you need. Work through it in checked steps. Know which decisions still stand when a fact changes.**

VentureTrail is a workspace for founders, engineers, product managers and operators who work with an AI assistant. It keeps goals, evidence, decisions and lessons in one file on your computer, brings 234 written methods from open-source projects, and turns a request into steps with roles, checks and your approval.

[![Watch the film, 54 seconds with sound and captions: a glowing trail climbs a mountain, one point for each step of a project.](docs/images/film.png)](https://github.com/abhiishek340/VentureTrail/blob/main/media/venturetrail-film.mp4)

![Today, with the steps of a project as a trail on a map. An order turned out to be a duplicate, so the trail is broken from the decision on, while pricing and finances still stand. The decision comes first and has the main button.](docs/images/today.png)

It needs Python 3.9 or newer, the version macOS includes. No account, no packages, no telemetry. It connects to the internet only when you run something that needs it, such as watching a page or using a model. Extras such as search by meaning are off until you set them up.

## Try it

```bash
git clone https://github.com/abhiishek340/VentureTrail.git
cd VentureTrail
python3 vt.py demo
```

A guided example opens in your browser. It takes about five minutes, uses made-up data and leaves nothing behind.

## Use it for your own work

Give the program a short name first. This line assumes that you cloned into your home folder:

```bash
alias vt='python3 ~/VentureTrail/vt.py'     # add it to ~/.zshrc or ~/.bashrc to keep it
```

Then, in a folder of your own:

```bash
mkdir -p my-project && cd my-project
vt init "Library pilots"
vt ask "Should we raise the price?"
vt serve
```

`python3 -m pip install ~/VentureTrail` installs the same command without the alias. On a Mac's own Python, pip then says which folder to add to your PATH.

`ask` answers from what is recorded, or shows a plan: which steps, which role, which method, and where you approve. Nothing starts until you add `--start`. `serve` opens the same project in the browser.

| You are | Start with | Example from a real run |
|---|---|---|
| Founder | `vt ask "Is my idea worth building?"` | [Go on or wait](examples/founder.md) |
| Engineer | `vt ask "Fix the crash when the cart is empty"` | [A bug fixed in checked steps](examples/engineer.md) |
| Product manager | `vt fields interview`, `vt add interview ...`, then `vt evidence` | [What three interviews show](examples/product.md) |
| Operator | `vt onboard`, then `vt weekly` | [A week in order](examples/operator.md) |

## With Claude Code, Codex or another assistant

```bash
vt install --to ~/.claude/skills     # Claude Code
vt install --to ~/.agents/skills     # Codex
```

Start a new session and ask in your own words. The assistant chooses methods and does the steps, VentureTrail checks and records them. This is the best way to use it: an assistant finds the right method more often than the offline search does. Without a session, `vt ask "..." --with claude --model haiku` lets a model choose, and says first where your request goes. Assistants that speak the Model Context Protocol can use `vt mcp`. Remove the skill with `vt remove --from FOLDER`.

No second subscription is needed. If you want steps answered without a session, `vt run auto RUN-1 --with claude` uses a model you already have, within limits on calls, time and money. It says what will be sent and where, and asks first.

## What is inside

| | |
|---|---|
| **Memory** | Facts with a start and an end, people and companies under several names, lessons, contradictions, sharing between projects, erasing for good |
| **Evidence** | Files, tables, interviews and test reports. Claims with both sides, and how independent the sources are |
| **Corrections** | Figures are worked out again. Judgements that used the changed field are marked, everything else is left alone. Every change can be undone |
| **Work in steps** | [15 plans and 19 roles](docs/Workflows.md). Each role has its own inputs and must hand over certain things, or the result is refused |
| **Approval** | Tied to the exact text you read. An interrupted send or deploy is asked about, never repeated by itself |
| **Views** | `council` asks several models alone, then about each other's points, and keeps what stays disputed. `castmate` hands one text to several model programs |
| **Watching** | `watch` follows releases, blogs, papers and pages, shows only what is new and which records it may touch. It changes no conclusion |
| **Connections** | `connect` uses the servers of others for a browser, files, GitHub, Jira, mail and more. Reading needs your acceptance once, every change needs its own code |
| **Calculators** | `tools` runs [161 scripts](docs/Skills.md) that came with the skills (two only serve others), in a fence without network, and 598 made-up cases check their results |
| **Everyday helpers** | Loans, month-end, slides, transcripts, notes, domain names, checks before you share a text. [All of them](docs/Makerskills-parity.md) |
| **Skills** | [234 in 35 areas](docs/Skills.md), each with source, license and [exact revision](docs/provenance/CATALOG.md). Write your own with `vt skills create` |
| **Figures** | 18 formulas for cash, price, revenue, funnels, tests and dilution, with the way they are worked out |
| **Routine** | Today, weekly and monthly pages. Your own scheduler calls them, if you want that |

[All commands](docs/Commands.md)

![Leaving out a duplicate order: before anything is saved, you see the count fall from 3 to 2, the result change from met to missed, and five conclusions that need another look.](docs/images/preview.png)

![A question worked through in steps. What is already recorded was collected first, and two steps can start.](docs/images/run.png)

It works in light and dark, and on a phone-sized window. [More pictures](docs/visual-qa.md)

## What really works

Not everything here has been used against a real service. `vt tools list` and the page *What works* in the browser show it for every part, with the reason.

| | |
|---|---|
| **Used for real** | Claude for whole runs, councils and choosing skills. Watching Hacker News, GitHub releases, blogs, arXiv, Bluesky and pages. Browser, files and time servers. Search by meaning with model2vec and fastembed |
| **Tested with made-up data or stand-ins** | 158 of the 161 scripts. Codex, Anthropic, OpenAI, Gemini and Ollama. YouTube, Mastodon and prices. Most helpers |
| **Only checked in form** | Jira, Confluence, Gmail, Calendar, Drive, Slack, Notion, Stripe, Linear and GitHub through `connect`: no account was ever connected. 3 scripts |
| **Written instructions** | The other 167 skills have no program behind them. You or your assistant do the work |

## What it does not do

- **It is not shown to give better answers.** In our comparison a plain model, a single skill and VentureTrail did equally well when all facts were in the question. Its use should show when facts are spread over months and change, and that is not yet tested with real people. [Evaluation](docs/Evaluation.md)
- **It cannot tell whether a source is true.** A link nobody made is a change nobody hears about.
- **It does not act for you.** It never sends, publishes, deploys or pays. Drafts wait for you.
- **Offline, choosing a method is a help and not an answer.** On new requests the right skill came first in 63%, on oddly worded ones in 32%. It says when it is guessing. With a small model it was 99% and 90%.
- **It is for one person on one computer.** Names on approvals are typed, not checked. The file is not encrypted.
- **It gets slow with very large projects.** The start page takes 0.4 seconds with 10,000 records and about 5 with 100,000.
- The skills were read by AI reviewers and not by a person. Their scripts give the expected results for made-up cases, which does not make the advice around them right for you.

Where [other projects are ahead](docs/research/COMPETITIVE_ANALYSIS.md) is written down too.

## More

[How it works](docs/Architecture.md) · [The interface](docs/design-system.md) · [Accessibility](docs/accessibility.md) · [Privacy and security](docs/Privacy.md) · [Backup and recovery](docs/Recovery.md) · [What is verified, and what comes next](docs/ROADMAP.md) · [Research](docs/research/REPOSITORY_MATRIX.md) · [Changes](CHANGELOG.md) · [Contributing](CONTRIBUTING.md) · [Report a security problem](SECURITY.md)

Check your copy with `python3 tools/verify.py`. It takes about a minute and a half, needs no network, and lists what it did not check.

## License

The code is [MIT](LICENSE). The skills and guides are adapted from other open-source projects under MIT and Apache-2.0. [THIRD_PARTY.md](THIRD_PARTY.md) names every project. Keep the license files with any copy.
