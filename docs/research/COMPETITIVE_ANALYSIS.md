# How VentureTrail compares

30 December 2026. We wrote this about our own project, so read it with that in mind. It rests on reading source code, on the projects' own claims, and on our own measurements in [Evaluation.md](../Evaluation.md).

## In one paragraph

VentureTrail is useful when decisions rest on facts that change, for one person who wants the record on their own computer. It is the wrong choice for a team that needs a shared server, for searching thousands of documents by meaning, or for an agent that acts by itself across mail and calendar.

## Where it is ahead

- **Correcting a fact.** Leaving out one order shows, before saving, which results, decisions, plans and drafts used it. We found no other project in the list that computes this from field to field. ARCAS FounderOS comes closest, with receipts and decay dates.
- **Nothing to install and nothing sent.** Python from macOS is enough. A model is optional.
- **Origins.** Each of the 234 skills names its source, commit, license, hashes and changes.

## Where others are ahead

| Need | Better choice today | Why |
|---|---|---|
| Search by meaning over a large archive | gbrain, mem0, graphiti | We match words, names and spelling. A question in other words than the record can fail |
| Large knowledge bases | gbrain | With 100,000 records our start page takes about five seconds and 1.6 GB of memory at the peak |
| Agents that write code or act alone | LangGraph, Hermes, or a coding assistant itself | We hand out steps and check results. We do not run tools |
| A founder journey with less to learn | Impact Brussels FounderOS | Fewer concepts |
| Breadth of skills | claude-skills | About twice as many files. We kept one per capability |
| Proof that parts help | gstack | It runs paired tests on its own skills and deletes losers. We tested one small comparison |
| Finding a skill offline | claude-skills, gstack | Our router without a model stays silent on most reworded requests. See below |

## What our own measurements say

- **Answers: a draw.** On 13 questions whose facts were in the prompt, a plain model, a skill and VentureTrail did equally well (Haiku 20, 19 and 20 of 20; Sonnet 20 of 20 for each). VentureTrail is not shown to give better answers.
- **Offline routing is weak on new wording.** On 129 reworded requests that a skill fits, it found the right one first in 5%, a wrong one in 16% and nothing in 80%. With a small model choosing from the short list it was 86%, for about $0.007 in total. Use an assistant to choose.
- **Memory search** found the right record first for 20 of 23 questions that have an answer, against 8 in version 1.0.0. These are our own questions on 22 made-up records.

## What would change this page

People using it on real decisions, a comparison run by someone else, and tests in which the facts are spread over months instead of fitting in one prompt. The last is where VentureTrail should help and where it is still unproven.
