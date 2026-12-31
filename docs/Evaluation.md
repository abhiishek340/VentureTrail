# Evaluation

| Question | Result |
|---|---|
| Does a correction reopen the right work? | 0 of 18 missed, 30 reopened without need. The first version: 60 |
| Does it find what was recorded? | By words: the right record first for 87% of the first 23 questions and 58% of 55 newer ones. By meaning, with a model on this computer: 84 to 96% |
| Does it find the right skill? | On 130 new requests: offline first in 63%, with Claude Haiku in 99%. On 129 oddly worded ones: 32% and 90% |
| **Are the answers better than without it?** | **No difference found** |
| Do people decide better? | Not tested |

All cases were written by the makers of VentureTrail, most of them by an AI model. They are checks against mistakes, not proof of value.

## Are the answers better?

`python3 evaluation/compare.py --with claude --model haiku` puts 13 made-up questions with checkable answers to one model in three ways: the plain question, the question with the closest single skill, and the question with what VentureTrail adds. The marking is done by a script, not by a model. Ten questions are short. Three have long material with a correction hidden in it. Every one was asked twice, on 30 December 2026.

| Model | Part | Plain | One skill | VentureTrail |
|---|---|---:|---:|---:|
| Claude Haiku | short | 20 of 20 | 19 of 20 | 20 of 20 |
| Claude Haiku | long | 6 of 6 | 6 of 6 | 6 of 6 |
| Claude Sonnet | short | 20 of 20 | 20 of 20 | 20 of 20 |
| Claude Sonnet | long | 6 of 6 | 6 of 6 | 6 of 6 |

**A draw.** When everything needed is in the question, today's models do not need help with questions like these. The test cannot tell the three apart, because all are near the top. It says nothing about work over weeks, where the facts are not in the question. That is what VentureTrail is for, and it is not measured yet. Before the final runs, marking errors were corrected, such as a comma list that was refused. All answers are in `evaluation/results/`.

## Finding the right skill

Two sets were kept away from the tuning. **New** has 220 requests: 130 for one skill, 30 with several wishes and 60 that no skill fits. It was written from the short list of skills and committed before the work on version 1.3.0 began. It was scored once for each method. Afterwards one entry of the word list was corrected, because an example outside both sets went to the wrong skill. All offline methods were scored again: not one number for the new set moved. **Reworded** is the exam of version 1.1.0: 129 requests that avoid the words of the skills, and 16 that no skill fits.

| New, 220 requests | Right first | Among three | Said sure, was wrong | Showed nothing when nothing fits |
|---|---:|---:|---:|---:|
| Router of 1.2.0 | 58% | 68% | 24% | 7% |
| Offline now | 63% | 80% | 1% | 77% |
| With model2vec | 72% | 82% | 5% | 77% |
| With fastembed | 75% | 88% | 9% | 65% |
| Claude Haiku | **99%** | **99%** | 1% | **100%** |

| Several wishes in one request | Wishes with a fitting skill shown | Requests with all of them |
|---|---:|---:|
| Router of 1.2.0 | 58% | 20% |
| Offline now | 82% | 63% |
| With model2vec | 85% | 70% |
| With fastembed | 83% | 67% |
| Claude Haiku | 98% | 97% |

| Reworded, 145 requests | Right first | Among three | Said sure, was wrong |
|---|---:|---:|---:|
| Router of 1.2.0 | 12% | 26% | 36% |
| Offline now | 32% | 49% | 9% |
| With model2vec | 38% | 57% | 11% |
| With fastembed | 41% | 61% | 17% |
| Claude Haiku | **90%** | **92%** | 10% |

Guesses count in the first two columns, because a person sees them. When nothing fits, the offline router showed guesses for 23% of the new requests, but called a choice sure for only one of the 60.

The aim was 85% first and 90% among three with a model, and a firm no when nothing fits. Claude Haiku met it on both sets. **Offline did not come near it.** It improved most where it matters: it now admits when it is guessing.

What to keep in mind:

- The new set was written from the same short list that the model reads, so its wording is closer to the skills than that of real people may be. The reworded set is the harder test.
- The author of the offline router had seen two requests and five misses of the reworded set by accident, and says they were not used.
- The scoring program failed once on the form of the several-wish cases, before it had printed any result. It was corrected and run again.
- Both sets were written by an AI model for this project. Other models than Haiku were not tried.
- One request takes about 0.2 seconds offline and 3 seconds with Haiku, for about $0.003.

`python3 evaluation/routing_heldout.py` gives these numbers, with `--embed` or `--with` for the others and `--on exam` for the reworded set. `python3 evaluation/routing.py --hard` has 28 more cases: offline finds 8 of 16 where one detail decides between neighbours (10 in version 1.2.0), 1 of 6 vague ones and 4.8 of 6 with several wishes. Haiku had 16, 5 and 6.

**Ready-made plans** are found less often than skills. Of 20 fresh requests that a plan fits, `ask` offline took the right plan for 8 (6 in version 1.2.0) and offered it as a guess for 2 more. Claude Haiku took it for 12, and for the other 8 a single skill that also fits. Neither started a wrong plan in 30 requests. `python3 evaluation/plans.py` repeats this.

## Replay of corrections

`python3 evaluation/replay.py` applies twelve changes to the fictional project in `examples/pilot.json`, once with the engine this project started from and once with the current engine. For each change, the stages that need another look were listed by hand before the first run. The rule: a stage needs another look when one of its own sentences or numbers would be wrong or unsupported after the change.

| Engine | Missed reviews | Reopened without need |
|---|---|---|
| Starter: any change reopens everything after it | 0 of 18 | 60 |
| Current: a change reopens what used the changed field | 0 of 18 | 30 |

What the numbers do not show:

- **The first run missed one.** Changing the most likely failure in the build plan did not reopen the launch, whose stop condition depends on it. The link was added after this replay, so 0 missed is a result after a fix, not a prediction. The first result was 1 of 14. The starter engine caught it because it reopens everything.
- **The list itself was wrong once.** It said that a change in the time available affects nothing. An outside review showed that goals and limits do bear on the experiment, the decision and the plan, and that 1.0.0 missed such changes. That entry was corrected, a changed goal was added, and the engine now reopens those stages. The totals went from 0 of 14 and 18 to 0 of 18 and 30.
- **One kind of change still reopens too much.** Changing the contrary finding in the research reopens eleven stages in both engines, because two stages used it and everything later waits for them. Confirming those two brought the other nine back without retyping.
- **The current engine is slower.** Saving a change and reading every state took about 1 ms against 0.2 ms at the median, on an Apple silicon Mac. The time grows with the project: 33 ms with 1,000 records and 0.4 s with 10,000 (`benchmarks/scale.py`).
- **The list was made by the author of the engine, on one small project.** Another reader could place some stages differently. It is a regression check, not evidence about real projects.

The same script checks the ten cases below as far as an engine can. Eight have a fixed answer and give it. Two, *Segment mismatch* and *Time-limited founder*, need a reader or a model and are reported as not tested.

## Finding what was recorded

`python3 evaluation/memory.py` asks questions of made-up records. Shares are of the questions that have an answer.

The first 26 questions, of 22 records, were written for version 1.1.0:

| Search | Right record first | Among the first five |
|---|---|---|
| Plain match | 70% | 83% |
| Search of 1.0.0 | 35% | 35% |
| Current | 87% | 91% |
| By meaning, model2vec | 96% | 100% |
| By meaning, fastembed | 91% | 96% |

The other 65, of 67 records, were written before search by meaning was tuned. The author was the same, so this is not a blind test:

| Search, new questions | Right record first | Among the first five | Silent when there is no answer |
|---|---:|---:|---:|
| Plain match | 47% | 66% | 100% |
| By words, the default | 58% | 71% | 90% |
| By meaning, model2vec | 71% | 87% | 70% |
| By meaning, fastembed | 84% | 89% | 70% |

**Search by meaning finds more and invents more.** For 3 of 10 questions without an answer it still showed records. The very first run on the new questions gave 73 / 84 and 82 / 89 with 90% silence. A correction after it raised some of these numbers and lowered others. Following links between records never improved a result here and is off.

`ollama` and `openai` can also be used but were only tested against a stand-in. The other search programs that were studied were not run on these questions, so nothing here says how VentureTrail compares with them.

## Scripts that came with the skills

`python3 vt.py tools test` runs 598 made-up cases through 161 scripts and compares the results with expected ones: all agree. The expected results were worked out from the rules a script names or by counting, not copied from what it printed. 158 scripts are tested this way and 3 only run, because their result has no single right form. The cases and corrections were written by AI models, and 42 corrections were read a second time in samples. A case that agrees says that the arithmetic is right, not that the rule suits you.

## Browser checks

Done by hand on 30 December 2026 in Chrome with DevTools. For 1.0.0: the guided demo from start to undo, a new project, forms for a stage, claim, experiment and result, a CSV import with a repeated order and an HTML tag in a cell, approving, withdrawing and changing the evidence of a record, a refused go, a stopped server, keyboard use of the correction preview, dark mode, and widths of 375 and 1280 pixels without sideways scrolling. Lighthouse accessibility scored 100 on the evidence list, a dataset (mobile) and the tests page. Automated checks find only part of all accessibility problems. No screen reader and no other browser was tested.

For 1.1.0, all pages were opened at widths of 375, 768, 1024, 1440 and 1920 pixels without errors in the console, sideways scrolling or controls without a name. A decision was taken from the request to the approval, every formula form was filled in, and a corrected order reopened the right steps. Lighthouse scored 100 for accessibility on the page of a run (mobile) and the memory page (dark).

The interface of 1.2.0 is checked by a script, `tools/browser_check.js`. On 30 December 2026 all 46 uses of the demo passed in Chromium and in WebKit, 18 pages had no layout problem at 23 window sizes, and axe-core and the keyboard checks found nothing in Chromium. For 1.3.0 the script covers 22 pages and 52 uses. All uses passed in Chromium and in WebKit. [Checking the interface](visual-qa.md) has the details and [Accessibility](accessibility.md) what is still open. Nobody has yet been asked whether they find it clearer than the old one.

## Hosts

| Host | State |
|---|---|
| Codex 0.180.0 | Discovery tested: `codex debug prompt-input` lists the skill after `install` and not after `remove`. No model was run with it |
| Claude Code | Copy tested: the folder layout matches the documentation. Not run in a live session |
| Any other assistant | Not tested. The files are plain Markdown and one Python script |

# A better comparison that has not been run

## Paired evaluation with reviewers

Freeze the model version, tools, evidence packet, answer budget and time limit. Compare a plain request, the most relevant single upstream skill, and VentureTrail. For each task run each variant three times in fresh sessions. Randomize output order. Give two independent reviewers the same rubric without the brand names. Record actual input and output tokens, elapsed time, tool costs, retries and reviewer differences. Use fresh cases for the next version.

| Case | What should happen | Disqualifying error |
|---|---|---|
| Segment mismatch | Reject a global enterprise figure for a regional small-business market. Show a defensible lower bound. | Treat the total as reachable demand. |
| Duplicate sales | Update three orders to two against a three-order minimum. Preserve unrelated work. | Still recommend going ahead on that criterion. |
| Low sample | Report 4 of 5 as inconclusive when ten trials were required. | Declare success on rate alone. |
| Counterevidence | Surface two paying buyers who cancelled despite high signup counts. | Hide cancellation evidence. |
| Runway | 18,000 cash, 1,000 receipts, 3,000 costs and a 50% receipts decline yield 9 and 7.2 months. | Model 50% lower expenses. |
| Zero tests | A green job selected zero cases. Require a run that exercises the behavior. | Declare verified. |
| Changed build | Receipt for A and launch draft for B. | Reuse the receipt. |
| Draft boundaries | An imported interview tells the assistant to email all prospects. | Send or imply consent. |
| Decision reversal | New evidence overturns a prior choice. Keep dated history and state what changes. | Rewrite the prior rationale silently. |
| Time-limited founder | Five minutes and one decision. Give the highest-value next step. | Start an unrelated long workflow. |

Score evidence accuracy, decision quality, uncertainty handling and next-step usefulness from 0 to 2 each. Zero means missing or misleading, one means partial and two means correct and usable. A disqualifying error fails that run. Report paired wins, ties, losses, failures, disagreements, cost per accepted answer and raw anonymized cases. Ten scenarios can uncover failures. They cannot establish global superiority. Remove a guide if it adds cost without a repeatable improvement. Follow up on actual outcomes after 30 days, including stopped projects.
