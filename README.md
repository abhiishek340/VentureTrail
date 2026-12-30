# VentureTrail

**When your evidence changes, which decisions need a second look?**

A founder gets three paid pilots and authorizes a small build. One sale turns out to be a duplicate. VentureTrail flags the decision, product spec, test review, launch draft, retrospective and board update. The market and cash estimates stay available because their declared inputs did not change.

This is a local Python workflow engine and one portable agent skill. It combines 27 selected reference guides from 11 repositories. You supply observations. Your AI assistant can use the guides to interpret them. Python tracks revisions and checks the numbers. No API keys, dependencies or background processes.

## Try it in one minute

From this directory with Python 3.9 or newer (the version macOS ships), run

```bash
python3 vt.py check
python3 demo.py
python3 vt.py guide decide
```

The demo uses fictional records and an in-memory database. See [its transcript](examples/demo.md) or [the research](docs/Research.md). The guide command returns a prompt to use with an assistant. It never calls a model.

## Use an AI assistant

Open this repository in Claude Code or Codex and paste the following.

> Read skills/venture-trail/SKILL.md. Use VentureTrail to test whether a paid pilot is worth building. Start with my customer and the problem, then look for contrary evidence. Track the work locally. Give me one actionable question at a time. Stop at any missing measurement. Leave the decision to me.

For other projects copy the entire `skills/venture-trail` directory into a skill directory your host discovers. Keep licenses and sources.json with it. You can also point your agent directly at the file. No host-specific hooks are required. Host integrations have not been live-tested.

## Choose your goal

| Goal | How it works |
|---|---|
| A quick answer | `python3 vt.py guide market` works without saved data. Replace market with any stage from `list`. |
| Decide whether to proceed | Brief → research → experiment → result → decide |
| Test the business model | Brief → research → market → pricing → finance |
| Draft a release | A go decision unlocks the spec. A clean verification on the same revision and a finance scenario enable the draft. |
| Review a decision | A decision of any kind enables review. Finance and review feed the board draft. |

## Work manually

```bash
python3 vt.py list
python3 vt.py plan launch
python3 vt.py next launch
python3 vt.py prompt brief
mkdir -p .venturetrail
python3 vt.py template brief > .venturetrail/input.json
```

Fill the data fields in the JSON, including a dated source such as a founder interview note with the exact claim it supports. Leave the other keys intact. Then run

```bash
python3 vt.py save .venturetrail/input.json
python3 vt.py status
python3 vt.py next launch
python3 vt.py report
```

Generate a fresh template for each subsequent stage. For a correction, regenerate a template for the earlier stage, review `history` and submit the corrected full record. Saving a changed record reopens all dependent stages. A stale draft will be rejected. To start a separate initiative use `python3 vt.py --db .venturetrail/project-two.db status` and keep that option for its other commands. Plans show one valid order. Independent branches may run in either order.

## Interpret results carefully

- **Current** means the inputs match the recorded revisions. Actual evidence quality is a human judgment. **Stale** means an input changed. **Ready** means inputs are available. **Blocked** means a prerequisite is missing or failed.
- A result is inconclusive with too few observations or a late measurement. The operator declares the metric, units, direction and threshold. The CLI cannot verify a source's truth, cohort selection, actual approval or advance registration. It cannot detect an edited external document until someone records the change.
- Use one currency per case. Reachable annual revenue is accounts times price before costs. Cash runway uses constant flows, a receipts haircut and no financing. A null value means net burn is zero or negative. Use these as rough scenarios.
- Verification accepts self-reported counts. A draft requires a positive pass count and no failed or skipped tests. There is no deployment or bank integration. A corrected plan does not undo actions taken elsewhere.
- The local SQLite database retains the full history without encryption or user authentication. Keep it private. Use redacted records. Host models may see any material you send them. Do not publish project files. A snapshot checks consistency, not authenticity.

## Maintain the repository

```bash
python3 -m unittest discover -s tests -v
python3 demo.py | diff - examples/demo.md
```

See [source attribution](THIRD_PARTY.md), [the source manifest](skills/venture-trail/sources.json), and [evaluation plan](docs/Evaluation.md). The MIT license covers original work. Upstream material retains its own terms.

### Recheck the upstream material

For each source listed in `skills/venture-trail/sources.json`, obtain the GitHub repository ZIP at its recorded commit. Save it outside the project as `<source-key>.zip`, preserving case. Run `python3 tools/verify_sources.py /path/to/archives`. The verifier reads archives without running their code. It checks commit comments, inventory counts, source hashes, copied bytes, marked line selections and the name-overlap inventory. Allow roughly 300 MB of downloads. This step is optional. The packaged integrity check runs offline without archives.

When changing reference material, check the upstream license, file headers, third-party credits and source dependencies again. Update the manifest, card list, notices, change markers, inventory and tests. Rerun archive verification and review the diff before accepting a new snapshot.
