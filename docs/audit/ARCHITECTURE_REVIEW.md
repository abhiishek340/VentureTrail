# Architecture review

**Sound.** Records are data with revisions, writes go through one function, dependencies are recorded per field, and a preview is the real change rolled back. These carry over to memory, workflows and approvals without a second store.

**Weak points found, and what was decided**

| Finding | Consequence | Decision |
|---|---|---|
| Four modules judged state on their own | Commands disagreed | `state.py` is the only judge. A test fails if another module evaluates |
| Dependencies existed only from the version that introduced them | Old projects missed new links | Missing links are filled in on reading, from the revision in force at the time |
| Every read loaded every revision | Slow with long histories | Read the latest by query, history on demand |
| Search builds its index for every query | about 50 ms at 10,000 records | Acceptable. Revisit above that |
| One skill holds all guidance | Everything loads together | A catalog of separate skills with a small index |
| No notion of running work | Multi-step tasks live in someone's head | Workflows stored as records with checkpoints |

**Kept out on purpose.** A daemon, a web framework, a vector database, a message queue and an agent framework. Each would end the promise of running from a folder with the Python that macOS includes, and nothing measured so far needs them.
