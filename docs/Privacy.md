# Privacy and security

## What is stored and where

- Your records: `.venturetrail/project.db` in the folder where you run the command, readable only by your user account. **It is not encrypted.** Do not commit it. The `.gitignore` here covers it, yours may not.
- Imported text and table rows are copied into that file. The original stays where it is.
- Leaving out, withdrawing or undoing something keeps it in the history. **`erase RECORD` removes its content for good**, from every revision in the file and from what steps of a run said about it. It first names records that repeat its wording, and lists what it cannot reach: backups, exports, the original file, and other records that repeat the text.
- Regular pages go to `.venturetrail/reports`, your own skills to `.venturetrail/skills`.
- The browser keeps the session key and the chosen project in the tab, until you close it. If you choose light or dark, that one word is kept in a cookie for this computer only.

## What leaves your computer

There is no telemetry, no update check and no background process. Three things send something, and only when you start them:

| You run | What is sent | Where |
|---|---|---|
| `run auto RUN --with NAME` | The packet of each step: goal, limits, matching records, earlier results and the skill's text. It says how much and where, and asks first | The provider you name. `ollama` stays on this computer unless `OLLAMA_HOST` points elsewhere |
| `integrations github OWNER/NAME` | The name of the repository, and `GITHUB_TOKEN` if you set it | api.github.com. It reads titles, states and dates and leaves out who wrote them. Nothing is written there |
| Your AI assistant with the skill or `mcp` | Whatever the assistant reads | That assistant's provider, under its terms |

Keys are read from your environment when needed. They are never stored, printed or put on a command line.

Interviews ask for a participant code instead of a name. Files with something that looks like a password, key or token are refused, or cleaned if you ask for `--redact`. The search knows common formats only, so look for yourself too.

An export leaves out the full text of imported files unless you add `--with-text`. It does contain claims, table rows, names of owners and reasons. Read it before you share it.

## What is defended

| Risk | Defence | Limit |
|---|---|---|
| Another website reads or changes your project while the interface is open | Listens on 127.0.0.1 only. Every data request needs a random key. Requests from other sites or host names are refused | Another program running as you can read the file itself |
| Imported text contains HTML or script | All text is inserted as text. The page allows no inline code and loads nothing from elsewhere | |
| Imported text gives orders to an assistant | It is flagged, kept as data, and the skill says to ignore it. No command sends or publishes anything | A model can still be fooled. Read what it proposes |
| A skill or a stored text tells a model to do something else | Packets mark records and results as material, not orders. Models called by `run auto` get no tools and no files, except `codex`, which cannot change files but can read them. An answer is only accepted in the expected form | A misled model can still give a bad answer. That is why reviews and approvals exist |
| An outside action happens twice or without consent | It must follow an approval of the exact text. After an interruption a person says whether it happened | VentureTrail does not perform the action, so it relies on what you or your assistant report |
| An imported skill hides something | Every main file was read, and all files were checked for keys, hidden characters, broken links and risky calls in scripts. Hashes of originals and copies are recorded | The reading was done by AI reviewers. Scripts were never run. Look at a script before you run it |
| Someone types in a passing test run or an approval | Readiness needs a report that was read, for the same revision, and an approval of the exact version by someone other than the owner | The report could be forged, and names are not checked |
| The file is damaged or edited outside | `verify-data` recomputes a chain of hashes | Someone who rewrites the whole file can rewrite the hashes |
| A saved change is lost or half written | One transaction for each change, checked backups, an upgrade that keeps the original | A lost disk loses everything without a backup elsewhere |
| A receipt or export contains malicious structure | XML with document types or entities is refused, sizes are limited, exports are recomputed and never loaded into a project | |

The threat model is one person on their own computer. It is not a multi-user server. Do not expose the port through a tunnel.

To report a problem, see [SECURITY.md](../SECURITY.md).
