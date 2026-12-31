# Contributing

You need Python 3.9 or newer and Git. There is nothing to install.

```bash
python3 tools/verify.py --here     # everything in this folder, about 40 seconds
python3 -m unittest discover -s tests -k correction     # one topic
python3 vt.py demo     # look at a change to the interface
```

For a change to the interface, also run the browser check in [docs/visual-qa.md](docs/visual-qa.md). It needs Node and two packages, in a folder of your choice.

[docs/Architecture.md](docs/Architecture.md) says where things are and which rules hold everywhere.

## What a change needs

- **A test that failed before.** Fixes to stored data also need a test that opens a file written by the older version.
- **One purpose per commit**, with a subject that says what changed for the user, and the reason in the body when it is not obvious.
- **The core stays free of dependencies, and no network request or background process starts that a person did not start.** Something optional may use a program or package that is already installed, must say what is missing, and must leave the rest working. Say so in an issue first if a feature cannot work without one.
- **Made-up data only.** Never real customers, results or keys, in tests, issues or screenshots. Build fake keys in tests from two pieces, because the release tool refuses files that seem to contain one.
- **Plain words** in messages: what happened, and what to do now.

If you change which fields a stage reads (`stages.py`), run `python3 evaluation/replay.py`. When its totals move, update the table in [docs/Evaluation.md](docs/Evaluation.md) and explain why, including when it got worse.

If you add or change a command, skill, plan or role, run `python3 tools/build_docs.py`. If the output of a command changes, run `python3 tools/build_examples.py` and read the difference.

If the demo transcript changes on purpose, write it again with `python3 demo.py > examples/demo.md` and read the difference.

## Add a skill

For yourself, `vt skills create my-skill --category productivity --summary "..."` starts one in your project, and `vt skills validate my-skill` says what is missing.

For everyone:

1. It must do something no skill here does. If one is close, improve that one.
2. Your own work goes in as `origin: "local"`. For someone else's, the license must be MIT, Apache-2.0 or BSD **for that folder**, also when the repository says so.
3. Add a line to `catalog/selection.jsonl` with source, path, uses and three example requests in everyday words. Changes to the original go to `catalog/edits.jsonl` with a reason each.
4. Run `python3 tools/build_catalog.py`, which copies the files from your checkout, adds the source note and records the hashes. Then `vt skills validate` and `vt skills test`.
5. Read every file you add in full. Never run a script from another project outside the fence. After reading it, add cases with results you worked out yourself to `catalog/samples`, run `vt tools test`, then `python3 tools/build_inventory.py`. A case that only repeats what the script printed proves nothing.

Skills that imitate real people, get around spam filters or detection, collect data about private persons, or need a paid service without saying so are not accepted.

## Guides from other projects

Files in `skills/venture-trail/references` belong to other authors. Do not edit them. To add or update one, read its license, headers and credits, record the source commit, path, lines and hashes in `skills/venture-trail/sources.json`, add the license text and update [THIRD_PARTY.md](THIRD_PARTY.md). Then check it against the upstream archives:

```bash
python3 tools/verify_sources.py FOLDER_WITH_ARCHIVES
```

The folder needs one GitHub ZIP per source at its recorded commit, named `<source>.zip`. That is about 300 MB. Nothing in the archives is run.

## Releases

Set `__version__` in `skills/venture-trail/scripts/vtlib/__init__.py`, describe the release in [CHANGELOG.md](CHANGELOG.md), run `python3 tools/verify.py`, then `python3 tools/build_archive.py`. The archive and its checksum land in `dist/`, which Git ignores.
