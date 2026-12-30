# VentureTrail

**When a fact turns out to be wrong, which of your decisions still stand?**

A team needs three paid pilots before it builds. Three come in, so it decides to go, writes a plan and drafts a launch. Then one payment turns out to be a duplicate. VentureTrail shows that the decision, plan, test run and launch need another look, says why, and leaves the market and cash work alone.

![A correction previewed before it is saved: paid pilots fall from 3 to 2, the result changes from met to missed, and five conclusions need another look.](docs/images/preview.png)

It runs on your computer with Python 3.9 or newer, the version macOS includes. No account, no installation, no network requests. Your records are one file in your project folder.

## Try it

```bash
git clone https://github.com/abhiishek340/VentureTrail.git
cd VentureTrail
python3 vt.py demo
```

A guided example opens in your browser. It takes about five minutes, uses made-up data and leaves nothing behind. To stay in the terminal, read [a correction from start to end](examples/correction.md).

## Use it for your own decision

In the folder of your project, with the path to where you cloned it:

```bash
python3 ~/VentureTrail/vt.py serve
```

That opens the interface. The same work in the terminal:

```bash
vt() { python3 ~/VentureTrail/vt.py "$@"; }
vt new "Library pilots"
vt import orders.csv --observed 2026-12-20 --quality firsthand --key order
vt add claim statement="Libraries pay for a pilot" kind=belief --link supports:DAT-1
vt today
```

`vt today` always says what needs a decision and what to do next. `vt --help` lists every command.

| You want to | Command |
|---|---|
| Ask one question without saving anything | `vt guide pricing` (or any stage from `vt list`) |
| Record a stage, such as an experiment or a decision | `vt template decide`, then `vt save -` |
| Leave out a wrong row and see the effect first | `vt exclude DAT-1 3 --reason "Billed twice"` |
| Follow a conclusion down to its evidence | `vt trace decide` |
| Take back any change | `vt timeline`, then `vt undo NUMBER --reason "..."` |
| Check cash, price or unit economics | `vt calc` lists the formulas |
| Bring in a test report and check a release | `vt receipt report.xml --revision COMMIT`, then `vt ready` |
| Draft a board update or decision record | `vt document board` |
| Give someone a file they can recompute | `vt export out.json`, then they run `check-export` |

![The landing page shows one decision to look at and the trail of steps behind it.](docs/images/today.png)

## Use it with Claude Code or Codex

Copy the skill into the folder your assistant reads. Name the folder yourself. Nothing else is written, and an existing copy is never replaced without asking.

```bash
python3 vt.py install --to ~/.claude/skills     # Claude Code
python3 vt.py install --to ~/.agents/skills     # Codex
```

Start a new session and ask, for example, "One of those orders was a duplicate. What does that change?" Remove it with `python3 vt.py remove --from FOLDER`. Files you edited stay.

For any other assistant, point it at [SKILL.md](skills/venture-trail/SKILL.md). Codex 0.180.0 was seen to find the installed skill. A live session has not been tested in either host. The assistant sees what you show it, so its own privacy terms apply.

## What it does not do

- **It cannot tell whether a source is true.** It records what you say, where it came from and what rests on it. A link nobody made is a change nobody hears about.
- **It does not decide.** Figures are worked out again. Judgements are only marked for review.
- **It is not shown to improve decisions.** The engine was compared with its own first version on eleven corrections: it reopened 18 stages without need instead of 52. Nobody has yet compared the answers people get. See [the evaluation](docs/Evaluation.md), including what went wrong.
- **It is for one person at a time on one computer.** Names on approvals are typed, not verified. The file is not encrypted.
- It never sends, publishes, deploys or pays for anything.

Similar tools exist, and [the research](docs/Research-matrix.md) says where they are ahead.

## More

- [How it works](docs/Architecture.md): records, links, storage and the code
- [Privacy and security](docs/Privacy.md): what is stored, who can read it and what is defended
- [Backup, recovery and upgrades](docs/Recovery.md)
- [What is verified](docs/ROADMAP.md) and [changes in each release](CHANGELOG.md)
- [Contributing](CONTRIBUTING.md)

Check your copy with `python3 tools/verify.py`. It takes under a minute, needs no network, and lists what it did not check.

## License

The code is [MIT](LICENSE). The 27 guides in `skills/venture-trail/references` are excerpts from 11 projects by other authors under their own terms (MIT and Apache-2.0). [THIRD_PARTY.md](THIRD_PARTY.md) names each author, source and change. Keep that folder's licenses with any copy.
