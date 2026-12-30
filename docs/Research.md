# VentureTrail · What to combine and what to leave out

**Source review • 30 December 2026 • Founder workflows for AI assistants**

> This is the review that led to the first version. Where it says "today" or "the prototype", it means that version. [How it works](Architecture.md) describes the current one.

## The recommendation

Build around one question a founder cannot answer easily with a folder of prompts. **When an observation changes, which decisions are still supported?**

For example, a pilot needs three paying customers. A fourth founder interview says the product is wonderful. It adds context but cannot replace a sale. If the third payment turns out to be a duplicate, the team should reopen the decision and any proposed release that relied on it. A separately derived market estimate can stay. The prototype demonstrates this distinction.

Use MakerSkills as the starting point for founder judgment, PM Skills for product design, Lool for diligence, and LifeOS for how to connect steps. Use GBrain's correction discipline before adopting a database designed for a far larger corpus. Borrow the habit of publishing losing evaluations from gstack. A single installed entry point keeps the other methods available on demand.

## What was actually examined

I inventoried regular files in 11 GitHub ZIP snapshots, read their root licenses and inspected targeted skill bodies, references, scripts, tests, product documentation and selected upstream notices. The inventory covers **37,389 files**, about **604 MiB**, and **1,109 regular files named SKILL.md**. These include test fixtures, copies for different hosts and nested packages. They are not 1,109 distinct capabilities. I did not read every line, execute third-party installers or benchmark all agents.

I extracted the first top-level name field by a text pattern, normalized case and quotes, and counted names in more than one repository. **33 names overlapped.** This is a screening result. A repeated name is worth investigating and does not establish identical behavior. Examples include decide in three projects, skillify in three and code-review in two. A naive merge could route the same request to three different procedures. I selected 27 documents or marked excerpts, retaining only one active skill entry point.

Links to files are not counted here, so [the later matrix](research/REPOSITORY_MATRIX.md) shows 67 more for claude-skills. The links below open the reviewed revisions. CI counts are YAML files in .github/workflows. They indicate automation surface only. The last column counts the reference guides shipped with VentureTrail.

| Repository and commit | Root terms | Skill files | CI files | Guides |
|---|---|---:|---:|---:|
| [coreyhaines31/makerskills · d1ca17e61](https://github.com/coreyhaines31/makerskills/tree/d1ca17e61d017b2c68570e7b5261546efcda88d2) | MIT | 26 | 1 | 3 |
| [danielmiessler/LifeOS · b0f3e2457](https://github.com/danielmiessler/LifeOS/tree/b0f3e2457e94c15e747c1f5bc0167ee46e916c66) | MIT | 98 | 2 | 2 |
| [garrytan/gbrain · 225a78fd1](https://github.com/garrytan/gbrain/tree/225a78fd1c51e2a1e54e3869538ebfab01190a5e) | MIT | 261 | 35 | 2 |
| [alirezarezvani/claude-skills · 40b19f35d](https://github.com/alirezarezvani/claude-skills/tree/40b19f35dbeb989f87fae219f700cbc7af635a61) | MIT | 435 | 18 | 2 |
| [phuryn/pm-skills · 9af7bfd0b](https://github.com/phuryn/pm-skills/tree/9af7bfd0bc47fdad43c2eaa7a43cd13918e7aaef) | MIT | 72 | 2 | 4 |
| [lool-ventures/founder-skills · 0c2153de5](https://github.com/lool-ventures/founder-skills/tree/0c2153de582d8b16382d705fe959c22c327b5c10) | Apache-2.0 | 7 | 4 | 3 |
| [garrytan/gstack · 6cca3837c](https://github.com/garrytan/gstack/tree/6cca3837c035eabdbe07eafc353605b8901e55f4) | MIT | 74 | 32 | 2 |
| [shawnpang/startup-founder-skills · 4ad31b43e](https://github.com/shawnpang/startup-founder-skills/tree/4ad31b43eef3ae3755cc57ec7e435dab4699ab44) | MIT | 50 | 0 | 2 |
| [alirezarezvani/gaios · 66e9e2582](https://github.com/alirezarezvani/gaios/tree/66e9e258212fa626fb3202e6ff1f2ad164820652) | MIT + credits | 18 | 10 | 2 |
| [coreyhaines31/marketingskills · 47035bbd8](https://github.com/coreyhaines31/marketingskills/tree/47035bbd89c1b472dc54c011189d234d68e9c234) | MIT | 53 | 9 | 3 |
| [obra/superpowers · 522986dab](https://github.com/obra/superpowers/tree/522986dabe61efd8bee711a6ffe30df679cf6195) | MIT | 15 | 0 | 2 |

## What each repository contributes

### 1. MakerSkills · Founder judgment

The business-brainstorm framework explicitly examines distribution, founder energy and what gets displaced by another project. These catch a common failure in AI idea evaluation. A large market says little about whether this founder can reach ten buyers. The decision procedure also asks what attractive alternative was rejected and what cost was accepted. Those are useful checkpoints for a review months later.

The standalone framework allows a favorable tally under one rule while a separate rule calls for research with three unknowns. The driving skill clarifies the priority. Copying the scorecard alone loses that behavior. VentureTrail uses the rubric to challenge a proposal, then requires an observed threshold before recording go. The original ingest skill can create issues after routing. Our first version omits shared writes. See [brainstorm](https://github.com/coreyhaines31/makerskills/blob/d1ca17e61d017b2c68570e7b5261546efcda88d2/skills/business-brainstorm/SKILL.md), [decision](https://github.com/coreyhaines31/makerskills/blob/d1ca17e61d017b2c68570e7b5261546efcda88d2/skills/decide/SKILL.md) and [ingest](https://github.com/coreyhaines31/makerskills/blob/d1ca17e61d017b2c68570e7b5261546efcda88d2/skills/ingest/SKILL.md).

### 2. LifeOS · Workflow structure

The [local runner](https://github.com/danielmiessler/LifeOS/blob/b0f3e2457e94c15e747c1f5bc0167ee46e916c66/LifeOS/install/LIFEOS/WORKFLOWS/engine/runner.ts) separates code, model, agent, human and nested workflow execution. Its occurrence claims, validation and resumable human steps address duplicate work and partial completion. The [science templates](https://github.com/danielmiessler/LifeOS/blob/b0f3e2457e94c15e747c1f5bc0167ee46e916c66/LifeOS/install/skills/Science/Templates.md) separate the hypothesis, planned test and observation.

VentureTrail keeps those three concepts and adds input revision checks inside a SQLite transaction. A second draft based on old inputs is rejected. It omits the daemon, voice stack, cloud runner and general-purpose model executor. For a founder who already uses a coding assistant, those dependencies would add substantial setup before the first useful question.

### 3. GBrain · Corrected memory

The [claim checklist](https://github.com/garrytan/gbrain/blob/225a78fd1c51e2a1e54e3869538ebfab01190a5e/skills/fact-check/SKILL.md) distinguishes a checkable assertion from analysis. Its [routing fixtures](https://github.com/garrytan/gbrain/blob/225a78fd1c51e2a1e54e3869538ebfab01190a5e/skills/fact-check/routing-eval.jsonl) separate factual verification from citation formatting. The [retrieval resolver](https://github.com/garrytan/gbrain/blob/225a78fd1c51e2a1e54e3869538ebfab01190a5e/src/core/contextual-retrieval-resolver.ts) checks whether a mounted source is trusted before allowing a page to change retrieval behavior. This is a useful boundary for imported content.

The project's [reported evaluation](https://github.com/garrytan/gbrain/blob/225a78fd1c51e2a1e54e3869538ebfab01190a5e/README.md) makes an important distinction. A research harness reached 34 of 36 on synthetic tasks. A released Postgres version with paid retrieval reached 25 of 36, versus 24 without the paid option. The authors also report a temporal-cutoff check failure. These numbers are from their benchmark. VentureTrail uses explicit revision links for known dependencies. It cannot discover undocumented dependencies, rank documents or replace general search.

### 4. Claude Skills · Specialist depth

The [SaaS references](https://github.com/alirezarezvani/claude-skills/blob/40b19f35dbeb989f87fae219f700cbc7af635a61/finance/skills/saas-metrics-coach/references/formulas.md) describe customer acquisition costs, revenue per account and margin-adjusted lifetime value. The collection also includes runnable utilities. Inspect the math before promoting a utility into a product. In the [simulator](https://github.com/alirezarezvani/claude-skills/blob/40b19f35dbeb989f87fae219f700cbc7af635a61/finance/skills/saas-metrics-coach/scripts/unit_economics_simulator.py), the monthly row stores opening MRR before advancing the state. Ending MRR reads the last stored row. For a one-month projection starting at 100 with 10% growth and no churn, that field reports 100 while the advanced value is 110. CAC is recorded but does not affect projected cash flows. This is a static trace of the code. An opening balance convention should be explicit.

We kept selected formulas and cash-flow concepts. Our own two-scenario calculation takes monthly receipts and payments directly. The result is sensitive to seasonality, timing and one-off expenses. It is a planning illustration.

### 5. PM Skills · Product discovery

[Prioritizing assumptions](https://github.com/phuryn/pm-skills/blob/9af7bfd0bc47fdad43c2eaa7a43cd13918e7aaef/pm-product-discovery/skills/prioritize-assumptions/SKILL.md) directs effort to a consequential uncertainty. The [PRD](https://github.com/phuryn/pm-skills/blob/9af7bfd0bc47fdad43c2eaa7a43cd13918e7aaef/pm-execution/skills/create-prd/SKILL.md) ties the first version to a segment and measurable benefit. The [pre-mortem](https://github.com/phuryn/pm-skills/blob/9af7bfd0bc47fdad43c2eaa7a43cd13918e7aaef/pm-execution/skills/pre-mortem/SKILL.md) distinguishes a launch blocker from a follow-up. Its [validator tests](https://github.com/phuryn/pm-skills/blob/9af7bfd0bc47fdad43c2eaa7a43cd13918e7aaef/tests/test_validator.py) demonstrate how to test packaging and metadata. These do not measure product success.

The implementation carries the selected hypothesis into a test and requires an explicit exclusion in the scope. That is especially useful for teams prone to expanding the first release. More elaborate roadmap and sprint capabilities can wait until multiple initiatives share a backlog.

### 6. Lool Ventures Founder Skills · Evidence quality

The [market-sizing checklist](https://github.com/lool-ventures/founder-skills/blob/0c2153de582d8b16382d705fe959c22c327b5c10/founder-skills/skills/market-sizing/references/pitfalls-checklist.md) asks whether cited numbers fit the segment, geography and time period. The [model checklist](https://github.com/lool-ventures/founder-skills/blob/0c2153de582d8b16382d705fe959c22c327b5c10/founder-skills/skills/financial-model-review/references/checklist-criteria.md) covers cash and operating assumptions. The project's [Cowork tests](https://github.com/lool-ventures/founder-skills/blob/0c2153de582d8b16382d705fe959c22c327b5c10/cowork-tests/README.md) replay recorded interactions without paying for a new live model call on each run. This is a strong example of separating regression checks from model evaluation.

We use the full market checklist and selected competition and cash criteria. The prototype calculates reachable accounts times annual price and checks that reachable accounts fit the declared population. It cannot validate the population, perform investor diligence or reproduce Lool's full scoring program. Lool uses Apache 2.0. The marked files remain under those terms.

### 7. gstack · Verification and honest evaluation

The [second review guide](https://github.com/garrytan/gstack/blob/6cca3837c035eabdbe07eafc353605b8901e55f4/review/second-look.md) identifies harms a code rollback cannot reverse. Its [task format](https://github.com/garrytan/gstack/blob/6cca3837c035eabdbe07eafc353605b8901e55f4/review/TODOS-format.md) requires enough context for someone else to pick up a follow-up. We reused those elements and independently implemented the positive-test-count and same-revision checks. The separate gate integrity catalog cites a precursor and was excluded from the copied material.

The [published comparison](https://github.com/garrytan/gstack/blob/6cca3837c035eabdbe07eafc353605b8901e55f4/README.md) reports 53 release checks passing and no clear general benefit on the tested model. One review comparison found 35 serious problems versus 25 for one plain review, yet four plain reviews found 44 at higher total cost. Budget changes the interpretation. A skill can follow every instruction and still fail to improve the outcome.

### 8. Startup Founder Skills · Shared business context

The [profile](https://github.com/shawnpang/startup-founder-skills/blob/4ad31b43eef3ae3755cc57ec7e435dab4699ab44/skills/startup-context/SKILL.md) gives different jobs a shared buyer, stage and goal. Its [board update](https://github.com/shawnpang/startup-founder-skills/blob/4ad31b43eef3ae3755cc57ec7e435dab4699ab44/skills/board-update/SKILL.md) connects a number to a management request. The upstream credits Alireza Rezvani for the underlying board format. We retained both sources' credits. The new brief deliberately collects only the details that affect the current decision. Sensitive fundraising and staffing data are unnecessary for most first tests.

### 9. gAIOS · Follow-through

The [weekly review](https://github.com/alirezarezvani/gaios/blob/66e9e258212fa626fb3202e6ff1f2ad164820652/.claude/skills/weekly/SKILL.md) asks what moved, what stalled and who owns the next action. The [experiment workflow](https://github.com/alirezarezvani/gaios/blob/66e9e258212fa626fb3202e6ff1f2ad164820652/.claude/skills/experiment/SKILL.md) separates measurable, reversible changes from tasks that require human involvement. Its [open-loop tool](https://github.com/alirezarezvani/gaios/blob/66e9e258212fa626fb3202e6ff1f2ad164820652/tools/open_loops.py) tracks outstanding tasks separately. We included two excerpts. A completed or abandoned project can still produce a useful retrospective. Automatic reminders and a task queue are outside this prototype.

### 10. Marketing Skills · Buyer signal and launch

[Customer research](https://github.com/coreyhaines31/marketingskills/blob/47035bbd89c1b472dc54c011189d234d68e9c234/skills/customer-research/references/interviews-and-surveys.md) helps distinguish reasons to buy from polite praise. [Pricing research](https://github.com/coreyhaines31/marketingskills/blob/47035bbd89c1b472dc54c011189d234d68e9c234/skills/pricing/references/research-methods.md) offers ways to test willingness to pay. The [launch guide](https://github.com/coreyhaines31/marketingskills/blob/47035bbd89c1b472dc54c011189d234d68e9c234/skills/launch/references/launch-week.md) connects the public promise to tested functionality and support coverage. We kept those three pieces. A paid pilot provides stronger evidence about purchase behavior than an interview alone. It still says little about repeat use, which is why a post-decision review matters.

### 11. Superpowers · Engineering evidence

The [test-driven development checklist](https://github.com/obra/superpowers/blob/522986dabe61efd8bee711a6ffe30df679cf6195/skills/test-driven-development/SKILL.md) makes the initial failure observable. [Verification before completion](https://github.com/obra/superpowers/blob/522986dabe61efd8bee711a6ffe30df679cf6195/skills/verification-before-completion/SKILL.md) asks for fresh output before declaring success. We use these as review prompts and reject a clean release claim when the supplied run has zero passes, any skips or any failures. This conservative rule can block a legitimate project with intentional skips. An explicit, revision-bound exception with an owner is a candidate improvement.

## Similar products already exist

I also inspected the public descriptions of three closer competitors. These were comparisons only. None of their content is included in the pack.

| Project | What it already offers | Where VentureTrail should compete |
|---|---|---|
| [Impact Brussels FounderOS](https://github.com/impactbrussels/FounderOS) | A guided founder journey with evidence requirements from validation through growth. | Demonstrate which outputs need revision after bad evidence is found. |
| [ARCAS Systems FounderOS](https://github.com/ARCASSystems/FounderOS) | Plain-file business context, role-based assistance, multiple ventures and review of changed assets. | Make evidence dependencies inspectable across a product experiment, launch and board report. |
| [Claude Founder OS](https://github.com/tkhribech/claude-founder-os) | Recency checks, verification and content review for solo founders. | Measure how many obsolete recommendations survive a correction and how much unaffected work is preserved. |

The opportunity is narrower than owning the founder workflow category. The differentiator to test is accurate correction across several outputs with low overhead. Existing tools may already solve it for some users. No search establishes worldwide uniqueness.

## A release plan tied to evidence

1. **Validate the workflow.** Recruit founders who have recently reversed a product decision. Give each the same missing-evidence and duplicate-order cases using a plain assistant, their preferred skill and this version. Measure correction accuracy, time to recovery, unrelated records reopened and cost. Preserve losing cases.
2. **Make source quality visible.** Add dated source snapshots, claim-level links, expiry rules and a review screen for changed evidence. Today a changed URL is invisible until a person enters a correction. Every dependent step is invalidated even if only an unrelated sentence changed.
3. **Verify the highest-risk inputs.** Start with read-only test receipts bound to a commit and signed-off measurement imports. Design explicit approval records before adding publishing, payments or write access. The current database is a local record and is editable by its owner.
4. **Expand only after comparative wins.** Consider a GBrain adapter for cross-project recall once lookup failures are measured. Consider a LifeOS runner for scheduling after repeat jobs justify it. Keep the small, offline engine available to people who need neither.
5. **Publish results with the code.** Report model and tool versions, costs, cases, raw anonymized results and errors. Avoid a superiority claim until the same tasks are compared against strong alternatives. Even a win applies only to those conditions.

## Licensing and reproducibility

Ten snapshots contain MIT grants at the root, including gAIOS with added attribution text. [Lool's license](https://github.com/lool-ventures/founder-skills/blob/0c2153de582d8b16382d705fe959c22c327b5c10/LICENSE) is Apache 2.0. MIT requires retention of the copyright and permission notice in copies or substantial portions. Apache redistribution has conditions including a copy of the license, marking modified files, preserving applicable notices and handling an upstream NOTICE if present. See [the Apache license, section 4](https://www.apache.org/licenses/LICENSE-2.0#redistribution) and [the MIT text](https://opensource.org/license/mit). The [gstack notices](https://github.com/garrytan/gstack/blob/6cca3837c035eabdbe07eafc353605b8901e55f4/NOTICE.md) show why the root license alone is insufficient. This review is scoped to selected material. It is not an exhaustive audit of every dependency or trademark.

The repository contains a source manifest with full revisions, source paths, original and distributed hashes, excerpt line ranges, license copies and an offline comparison tool. The archive downloads used a network proxy with certificate validation disabled for those fetches after a certificate-chain failure. *All 11 were later downloaded again with validation on and matched. See [the candidate matrix](Research-matrix.md).* ZIP comments and file hashes establish consistency with the downloaded snapshots. They do not authenticate the authors or verify signed commits. No upstream code is automatically executed. The assembled tool was tested with synthetic data locally, without a hosted AI session. Model quality remains unmeasured.
