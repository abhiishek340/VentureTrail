# Privacy and security

## What is stored and where

- Your records: `.venturetrail/project.db` in the folder where you run the command, readable only by your user account. **It is not encrypted.** Do not commit it. The `.gitignore` here covers it, yours may not.
- Imported text and table rows are copied into that file. The original stays where it is.
- Leaving out, withdrawing or undoing something keeps it in the history. **To remove personal data for good, delete the database and its backups.** There is no command that erases a single record.
- The browser keeps the session key and the chosen project in the tab, until you close it.

VentureTrail makes no network requests and has no telemetry. If you use it through an AI assistant, that assistant's provider receives what the assistant reads.

Interviews ask for a participant code instead of a name. Files with something that looks like a password, key or token are refused, or cleaned if you ask for `--redact`. The search knows common formats only, so look for yourself too.

An export leaves out the full text of imported files unless you add `--with-text`. It does contain claims, table rows, names of owners and reasons. Read it before you share it.

## What is defended

| Risk | Defence | Limit |
|---|---|---|
| Another website reads or changes your project while the interface is open | Listens on 127.0.0.1 only. Every data request needs a random key. Requests from other sites or host names are refused | Another program running as you can read the file itself |
| Imported text contains HTML or script | All text is inserted as text. The page allows no inline code and loads nothing from elsewhere | |
| Imported text gives orders to an assistant | It is flagged, kept as data, and the skill says to ignore it. No command sends or publishes anything | A model can still be fooled. Read what it proposes |
| Someone types in a passing test run or an approval | Readiness needs a report that was read, for the same revision, and an approval of the exact version by someone other than the owner | The report could be forged, and names are not checked |
| The file is damaged or edited outside | `verify-data` recomputes a chain of hashes | Someone who rewrites the whole file can rewrite the hashes |
| A saved change is lost or half written | One transaction for each change, checked backups, an upgrade that keeps the original | A lost disk loses everything without a backup elsewhere |
| A receipt or export contains malicious structure | XML with document types or entities is refused, sizes are limited, exports are recomputed and never loaded into a project | |

The threat model is one person on their own computer. It is not a multi-user server. Do not expose the port through a tunnel.

To report a problem, open an issue without private data. If the details themselves would put people at risk, ask in the issue for a private channel first.
