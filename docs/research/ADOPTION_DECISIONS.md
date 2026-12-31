# What was taken, rewritten and left out

*Adapt*: files copied under their license, changed and marked. *Reimplement*: the idea was used, the code is ours. *Reject*: nothing used.

| Project | Decision | Reason |
|---|---|---|
| coreyhaines31/makerskills | Adapt | Skills with checkable questions, small footprint |
| danielmiessler/LifeOS | Adapt 3 skills, reimplement ideas | Runner needs a daemon. Origin tags and stored-text screening were rewritten |
| garrytan/gbrain | Adapt 2 skills, reimplement ideas | Best rules for duplicates, contradictions and forgetting. Too heavy as a dependency |
| alirezarezvani/claude-skills | Adapt | Largest source of the catalog. Calculators were not used in the engine |
| phuryn/pm-skills | Adapt | Clear, short, complete procedures |
| lool-ventures/founder-skills | Excerpts kept, skills rejected | Skills need its runtime. Three guides from it stay in use |
| garrytan/gstack | Adapt 2 skills, reimplement ideas | Approval binding, budget and honest deletion rule are the best seen |
| shawnpang/startup-founder-skills | Adapt | Covers fundraising, hiring and board work |
| alirezarezvani/gaios | Excerpts kept | Two guides stay in use |
| coreyhaines31/marketingskills | Adapt, one rejected | Best marketing set found. Cold e-mail was left out |
| obra/superpowers | Adapt | Debugging, planning and review procedures |
| anthropics/skills | Adapt 3 | Interface design, MCP servers, writing skills |
| openai/skills | Adapt 4 | Threat model, secure coding, failing checks, ASP.NET Core |
| vercel-labs/skills | Reject | Installing from the network at run time is what we avoid |
| impactbrussels/FounderOS | Reject for copying | Content licence differs from MIT/Apache; ideas were known |
| ARCASSystems/FounderOS | Adapt 2 skills | Most others need its folder layout |
| tkhribech/claude-founder-os | Reject | Everything in it is covered by a deeper source |
| danielmiessler/Fabric | Reject | Prompts, not procedures |
| mem0ai/mem0 | Reject, learn | Conflicting memories sit side by side; needs a paid model |
| getzep/graphiti | Reimplement idea | Separating when a fact held from when it was recorded |
| langchain-ai/langgraph | Reimplement idea | Finished steps keep their results |
| crewAIInc/crewAI | Reject, learn | The counterexample for our approval rule |
| microsoft/autogen | Reject, learn | Limits on cycles were a useful idea |
| NousResearch/hermes-agent | Adapt 14 skills, reimplement ideas | Engineering skills; checks for stored text that gives orders |

## Ideas that became code

| Idea | Learned from | Here |
|---|---|---|
| Keep when a fact held apart from when it was recorded | graphiti, gbrain | `memory.py`: facts with a start and an end, history, `search --as-of` |
| Different values for the same thing are shown, never settled silently | gbrain | `conflicts` |
| Same person under two names: propose, remember "not the same", allow undo | gbrain | `same`, `different` |
| Withdrawing and erasing are different actions | gbrain; mem0 as the counterexample | `withdraw` keeps history, `erase` removes the content and keeps the hash chain valid |
| Finished steps are reused only while their inputs are unchanged | LangGraph, CrewAI (names only) | `runs.py`: a step depends on the exact results it read |
| Record the intent before an outside effect; never repeat it after a crash | gbrain | Steps marked as acting outside end as *outcome unknown* and wait for a person |
| An approval covers exactly one text | gstack; CrewAI as the counterexample | `run approve` needs the code of the shown content |
| Reserve money before spending; unknown cost is not zero | gstack | `--usd` and `--calls` limits on a run; a call of unknown cost keeps its full share |
| A reviewer that did not answer has not approved | gstack, superpowers | Verdicts *pass*, *fail* or *unverified*; an empty answer is refused |
| Rankings of different kinds are merged by place | graphiti (`rrf`, adapted code) | `router.py`, search by meaning |
| One text to several model programs, read-only | makerskills (adapted code) | `castmate.py` |
| Named sources, only what is new, one digest, promote | makerskills radar (method only) | `watch.py` |
| A router that can say "nothing fits" | gstack, claude-skills | `router.py`, tested on unrelated requests |
| Roles that differ in what they see, may do and must hand over | none; no project showed that personas think differently | `roles.py`; a test fails when two roles are the same |
| Text that gives orders is stored as data and labelled | LifeOS, Hermes | `evidence.py`, packets |

## Rejected on purpose

- **Vector search, a graph database or a model inside the core.** They need downloads or paid calls. Since 1.3.0 search by meaning is an option beside the word search, because on our own questions it found clearly more. It also answers more often when there is no answer, so it stays off until someone turns it on. Following links between records did not help and is off.
- **Merging or replacing memories by similarity.** gbrain measured that its best threshold missed 47% of corrections.
- **Free conversation between agents**, and agents that start agents. No evidence of better answers, and no brake. `council` has fixed rounds and a limit, and new steps join a run only when a person accepts them.
- **Skills that imitate real people**, advise on avoiding spam filters or detection, or need their project's own service. Where makerskills lets famous people speak, `council` has labelled points of view with their questions.
- **Merging upstream Git histories.** Files are recorded by commit and hash instead.
- **Running imported scripts freely.** Up to 1.2.0 they were only read. Since 1.3.0 a reviewed script runs in a fence, and only while it is unchanged.
