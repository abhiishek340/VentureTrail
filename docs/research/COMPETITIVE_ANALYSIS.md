# How VentureTrail compares

30 December 2026. We wrote this about our own project, so read it with that in mind. It rests on reading source code, on the projects' own claims, and on our own measurements in [Evaluation.md](../Evaluation.md).

## In one paragraph

VentureTrail is useful when decisions rest on facts that change, for one person who wants the record on their own computer. It is the wrong choice for a team that needs a shared server, for searching thousands of documents, or for an agent that acts by itself across mail and calendar.

## Where it is ahead

- **Correcting a fact.** Leaving out one order shows, before saving, which results, decisions, plans and drafts used it. We found no other project in the list that computes this from field to field. ARCAS FounderOS comes closest, with receipts and decay dates.
- **Nothing to install and nothing sent.** Python from macOS is enough. A model is optional.
- **Origins.** Each of the 234 skills names its source, commit, license, hashes and changes, and each of its scripts what was tested and how.

## Where others are ahead

| Need | Better choice today | Why |
|---|---|---|
| Search by meaning over a large archive | gbrain, mem0, graphiti | Ours is optional and compares with every vector one by one. It was measured with 67 records and never with thousands |
| Large knowledge bases | gbrain | With 100,000 records our start page takes about five seconds and 1.6 GB of memory at the peak |
| Agents that write code or act alone | LangGraph, Hermes, or a coding assistant itself | We hand out steps and check results. Models we call get no tools. Outside actions need a code for each call |
| A founder journey with less to learn | Impact Brussels FounderOS | Fewer concepts |
| Breadth of skills | claude-skills | About twice as many files. We kept one per capability |
| Proof that parts help | gstack | It runs paired tests on its own skills and deletes losers. We tested one small comparison |
| Many connections that are used every day | Hermes, gbrain, LifeOS | We have a client and presets, but nobody has connected an account yet |

## What our own measurements say

- **Answers: a draw.** On 13 questions whose facts were in the prompt, a plain model, a skill and VentureTrail did equally well (Haiku 20, 19 and 20 of 20; Sonnet 20 of 20 for each). VentureTrail is not shown to give better answers.
- **Offline routing is better and still not good on odd wording.** On 220 new requests the right skill came first in 63% (58% before) and what was called sure was wrong in 1% (24% before). On 129 oddly worded requests it was 32% (12% before). Claude Haiku reached 99% and 90%.
- **Memory search** by words finds the right record first for 58% of 55 questions that have an answer, and by meaning for 71 or 84%, depending on the model. These are our own questions on made-up records, and no other program was run on them.

## What would change this page

People using it on real decisions, a comparison run by someone else, and tests in which the facts are spread over months instead of fitting in one prompt. The last is where VentureTrail should help and where it is still unproven.
