# Privacy and security

## What is stored and where

- Your records: `.venturetrail/project.db` in the folder where you run the command, readable only by your user account. **It is not encrypted.** Do not commit it. The `.gitignore` here covers it, yours may not.
- Imported text and table rows are copied into that file. The original stays where it is.
- Leaving out, withdrawing or undoing something keeps it in the history. **`erase RECORD` removes its content for good**, from every revision in the file and from what steps of a run said about it. It first names records that repeat its wording, and lists what it cannot reach: backups, exports, the original file, and other records that repeat the text.
- Other parts keep files of their own beside the project file, and only once you use them: `watch.db` and the `watch` folder (sources and digests), a file with vectors for search by meaning, a folder ending in `.work` for runs in the background, `castmate` for answers of model programs, `connections.json` with names of keys but never the keys, `routing.jsonl` with the requests you gave feedback on. **`backup` and `export` hold the project file only**, so copy these yourself if you need them. `erase` removes the vectors of a record as well, and names the places it cannot reach.
- Regular pages go to `.venturetrail/reports`, your own skills to `.venturetrail/skills`.
- The browser keeps the session key and the chosen project in the tab, until you close it. If you choose light or dark, that one word is kept in a cookie for this computer only.

## What leaves your computer

There is no telemetry and no update check. Nothing runs in the background unless you start a run with `--background` or put a schedule into your computer yourself. These send something, and only when you start them:

| You run | What is sent | Where |
|---|---|---|
| `run auto RUN --with NAME` | The packet of each step: goal, limits, matching records, earlier results and the skill's text. It says how much and where, and asks first | The provider you name. `ollama` stays on this computer unless `OLLAMA_HOST` points elsewhere |
| `integrations github OWNER/NAME` | The name of the repository, and `GITHUB_TOKEN` if you set it | api.github.com. It reads titles, states and dates and leaves out who wrote them. Nothing is written there |
| `ask` or `skills recommend` with `--with NAME`, or after you set `VENTURETRAIL_ROUTER` | The request and the public list of skills. None of your records. A request with something like a password is not sent | The provider you name |
| `council ask`, `castmate run`, `memory contradictions --judge` | The question or text, and the records it names. Shown first | The providers you name. Some model programs can read files on your disk, and the command says which |
| `search ... --meaning PROVIDER` | With `model2vec` or `fastembed`: nothing, but the first use downloads the model from huggingface.co. With `openai`, or `ollama` on another computer: the text of your records, only after `--send` | The provider you name |
| `watch run`, `watch add`, `watch verify` | The address or search words, as any browser would | The sites you added. Addresses inside your own network are refused |
| `connect test`, `tools` and `call` | What the tool needs. Text that looks like a password or key is refused | The service, through a server made by others. Starting one may download it |
| `domain`, `post`, `ci audit`, `media` or `page` with an address | The name or address | Domain registries, the site, or GitHub |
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
| An imported skill hides something | Every main file was read, and all files were checked for keys, hidden characters, broken links and risky calls in scripts. Hashes of originals and copies are recorded. A script runs only while it matches the reviewed text, in an empty folder, without network, other programs or files you did not name | The reading was done by AI reviewers. The fence stops mistakes and surprises in reviewed code. It is not a prison for hostile code |
| An outside server offers a harmful tool, or changes one later | Only accepted tools can be called, and a changed tool has to be accepted again. A tool that changes something must be allowed by name, and every call is shown and confirmed with a code that works once. What comes back is data | The server itself is a program of others and can do what your user account can |
| A watched page gives orders or points into your network | Text is kept as data and flagged. Private addresses are refused, also after a redirect | |
| Someone types in a passing test run or an approval | Readiness needs a report that was read, for the same revision, and an approval of the exact version by someone other than the owner | The report could be forged, and names are not checked |
| The file is damaged or edited outside | `verify-data` recomputes a chain of hashes | Someone who rewrites the whole file can rewrite the hashes |
| A saved change is lost or half written | One transaction for each change, checked backups, an upgrade that keeps the original | A lost disk loses everything without a backup elsewhere |
| A receipt or export contains malicious structure | XML with document types or entities is refused, sizes are limited, exports are recomputed and never loaded into a project | |

The threat model is one person on their own computer. It is not a multi-user server. Do not expose the port through a tunnel.

To report a problem, see [SECURITY.md](../SECURITY.md).
