<div align="center">

# VentureTrail

**Know which decisions still stand when a fact changes.**

<a href="https://github.com/abhiishek340/VentureTrail/blob/main/media/venturetrail-film.mp4">
<picture>
<source media="(prefers-reduced-motion: reduce)" srcset="https://github.com/abhiishek340/VentureTrail/raw/main/docs/images/film.png">
<img src="https://github.com/abhiishek340/VentureTrail/raw/main/media/venturetrail-film.webp" width="100%" alt="The film, with captions: a glowing trail climbs a mountain, one point for each step of a project. A fact changes, the trail breaks, and the app shows which decisions need another look.">
</picture>
</a>

[Watch with sound](https://github.com/abhiishek340/VentureTrail/blob/main/media/venturetrail-film.mp4) · [Try it](#try-it) · [Everything inside](docs/Features.md) · [Changes](CHANGELOG.md)

</div>

VentureTrail is a workspace for founders, engineers, product managers and operators who work with an AI assistant.

- **Ask in your own words.** A request becomes steps with roles, checks and your approval.
- **See what a change affects.** When a fact turns out wrong, the decisions that used it are marked. The rest stays as it was.
- **Keep it on your computer.** One file holds your goals, evidence, decisions and lessons. No account, no telemetry. It uses the internet only when you run something that needs it.

## Try it

You need Python 3.9 or newer, the version macOS includes. There are no packages to install.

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

`ask` answers from what is recorded, or shows a plan: which steps, which role, which method, and where you approve. Nothing starts until you add `--start`. `serve` opens the same project in the browser.

| You are | Start with | Example from a real run |
|---|---|---|
| Founder | `vt ask "Is my idea worth building?"` | [Go on or wait](examples/founder.md) |
| Engineer | `vt ask "Fix the crash when the cart is empty"` | [A bug fixed in checked steps](examples/engineer.md) |
| Product manager | `vt fields interview`, `vt add interview ...`, then `vt evidence` | [What three interviews show](examples/product.md) |
| Operator | `vt onboard`, then `vt weekly` | [A week in order](examples/operator.md) |

## Use it with your AI assistant

```bash
vt install --to ~/.claude/skills     # Claude Code
vt install --to ~/.agents/skills     # Codex
```

Start a new session and ask in your own words. The assistant does the steps, VentureTrail checks and records them. No second subscription is needed. [Other ways to connect](docs/Features.md#other-ways-to-install-and-connect)

## A closer look

![Leaving out a duplicate order: before anything is saved, you see the count fall from 3 to 2, the result change from met to missed, and five conclusions that need another look.](docs/images/preview.png)

*Before a correction is saved, you see what it changes.*

![A question worked through in steps. What is already recorded was collected first, and two steps can start.](docs/images/run.png)

*A question becomes steps, and waits for you where it matters.*

Inside are 234 written methods from open-source projects, 15 plans, 19 roles and 161 calculators. [See everything](docs/Features.md) or [more pictures](docs/visual-qa.md).

## Good to know

- **It is not shown to give better answers.** In our comparison a plain model did equally well when all facts were in the question. [Evaluation](docs/Evaluation.md)
- **It cannot tell whether a source is true**, and it only follows links that somebody recorded.
- **It never sends, publishes, deploys or pays by itself.** Drafts wait for you.
- **It is for one person on one computer.** The file is not encrypted.
- **Not every connection was tried with a real account.** Jira, Gmail, Slack and others were only checked in form. [What really works](docs/Features.md#what-really-works)

## More

[How it works](docs/Architecture.md) · [All commands](docs/Commands.md) · [Privacy and security](docs/Privacy.md) · [Backup and recovery](docs/Recovery.md) · [Accessibility](docs/accessibility.md) · [What comes next](docs/ROADMAP.md) · [Contributing](CONTRIBUTING.md) · [Report a security problem](SECURITY.md)

Check your copy with `python3 tools/verify.py`.

## License

The code is [MIT](LICENSE). The skills and guides are adapted from other open-source projects under MIT and Apache-2.0, all named in [THIRD_PARTY.md](THIRD_PARTY.md). Keep the license files with any copy.
