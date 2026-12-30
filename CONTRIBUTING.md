# Contributing

You need Python 3.9 or newer and Git. There is nothing to install.

```bash
python3 tools/verify.py --here     # everything, about ten seconds
python3 -m unittest discover -s tests -k correction     # one topic
python3 vt.py demo     # look at a change to the interface
```

[docs/Architecture.md](docs/Architecture.md) says where things are and which rules hold everywhere.

## What a change needs

- **A test that failed before.** Fixes to stored data also need a test that opens a file written by the older version.
- **One purpose per commit**, with a subject that says what changed for the user, and the reason in the body when it is not obvious.
- **No new dependencies, network requests or background processes.** Say so in an issue first if a feature cannot work without one.
- **Made-up data only.** Never real customers, results or keys, in tests, issues or screenshots. Build fake keys in tests from two pieces, because the release tool refuses files that seem to contain one.
- **Plain words** in messages: what happened, and what to do now.

If you change which fields a stage reads (`stages.py`), run `python3 evaluation/replay.py`. When its totals move, update the table in [docs/Evaluation.md](docs/Evaluation.md) and explain why, including when it got worse.

If the demo transcript changes on purpose, write it again with `python3 demo.py > examples/demo.md` and read the difference.

## Guides from other projects

Files in `skills/venture-trail/references` belong to other authors. Do not edit them. To add or update one, read its license, headers and credits, record the source commit, path, lines and hashes in `skills/venture-trail/sources.json`, add the license text and update [THIRD_PARTY.md](THIRD_PARTY.md). Then check it against the upstream archives:

```bash
python3 tools/verify_sources.py FOLDER_WITH_ARCHIVES
```

The folder needs one GitHub ZIP per source at its recorded commit, named `<source>.zip`. That is about 300 MB. Nothing in the archives is run.

## Releases

Set `__version__` in `skills/venture-trail/scripts/vtlib/__init__.py`, describe the release in [CHANGELOG.md](CHANGELOG.md), run `python3 tools/verify.py`, then `python3 tools/build_archive.py`. The archive and its checksum land in `dist/`, which Git ignores.
