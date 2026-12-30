# Plans and roles

<!-- Written by tools/build_docs.py. Change the source, then run it again. -->

15 ready-made plans and 19 roles. When no plan fits, `ask` puts one together from skills. A role is a contract: what it gets to see, what it may do and what it must hand over. The result is refused when something is missing. Roles are instructions for a model or a person. They are not people, and nobody is imitated.

Steps marked **approval** wait for you. Nothing is sent, published or paid by VentureTrail itself.

## Plans

### Review cash and unit economics

`cash-review` · Recalculate runway and customer economics and say what to change.

| Step | Who | Does | Skill | After |
|---|---|---|---|---|
| known | calculated | Collect what is already recorded about the goal |  |  |
| numbers | Financial Analyst | Calculate runway and unit economics with a weaker case | company-cash-review | known |
| choices | Business Strategist | Compare what could be changed and what each costs |  | numbers |
| challenge | Critical Challenger | Attack the assumptions behind the numbers |  | numbers, choices |
| answer **approval** | Chief of Staff | Say what to do and at which number to act |  | numbers, choices, challenge |

### Decide between options

`decide` · Compare real options with evidence, hear the case against and record when to look again.

| Step | Who | Does | Skill | After |
|---|---|---|---|---|
| known | calculated | Collect what is already recorded about the goal |  |  |
| options | Business Strategist | Describe each option fairly, including waiting | decision-brief | known |
| evidence | Research Analyst | Find what speaks for and against each option |  | known |
| challenge | Critical Challenger | Argue against the option that looks best |  | options, evidence |
| answer **approval** | Chief of Staff | Recommend one option and say what would change your mind |  | options, evidence, challenge |

### Take a feature from request to a reviewed pull request

`feature-to-review` · Specify, design, build, test and review one feature, stopping for approval before anything is pushed.

| Step | Who | Does | Skill | After |
|---|---|---|---|---|
| known | calculated | Collect what is already recorded about the goal |  |  |
| spec | Product Manager | Write what changes for the person, how to tell it works and what is left out | spec-first-development | known |
| design **approval** | Software Architect | Choose the smallest design that fits the existing code and can be undone | implementation-plan | spec |
| build | Backend Engineer | Write the failing test first, then the code | test-driven-development | design |
| test | QA Engineer | Run the whole test suite and try to break the change | verify-before-done | build |
| review | Independent Reviewer | Judge the change against the request |  | spec, build, test |
| answer **approval** | Chief of Staff | Say whether it is ready, answer the review and write the pull request text |  | build, test, review |
| publish | DevOps Engineer | Push the branch and open the pull request |  | answer |

### Find and fix a bug

`fix-bug` · Reproduce the failure, find the cause, fix it and prove it with a test that failed before.

| Step | Who | Does | Skill | After |
|---|---|---|---|---|
| known | calculated | Collect what is already recorded about the goal |  |  |
| cause | Data Analyst | Reproduce it and narrow it down until one cause explains every symptom | systematic-debugging | known |
| fix | Backend Engineer | Write a test that fails for this cause, then fix it | proven-regression-test | cause |
| check | QA Engineer | Run the full suite and look for the same mistake elsewhere | verify-before-done | fix |
| review | Independent Reviewer | Judge whether the cause is fixed or only the symptom |  | cause, fix, check |

### Handle an outage

`handle-incident` · Limit the damage first, then find the cause and write down what to change.

| Step | Who | Does | Skill | After |
|---|---|---|---|---|
| limit **approval** | DevOps Engineer | Prepare the safest action that limits the damage, with the way back | outage-command |  |
| act | DevOps Engineer | Carry out the approved action and watch |  | limit |
| cause | Data Analyst | Build the timeline and find what made it possible | root-cause-postmortem | act |
| tasks | Project Manager | Turn the lessons into owned tasks |  | cause |
| learn | Knowledge Curator | Pick out what is worth remembering |  | cause |

### Hire for a role

`hire-someone` · Decide whether to hire, describe the work and prepare fair interviews.

| Step | Who | Does | Skill | After |
|---|---|---|---|---|
| known | calculated | Collect what is already recorded about the goal |  |  |
| need | Business Strategist | Compare hiring with a contractor, automation and waiting | people-planning | known |
| cost | Financial Analyst | Calculate what the role does to runway |  | known |
| role **approval** | Project Manager | Write the job description and first tasks | job-description | need, cost |
| interview | Project Manager | Prepare the same questions and scorecard for everyone | interview-kit | role |

### Learn from customer interviews

`learn-from-interviews` · Turn conversations into problems, evidence for and against, and what to ask next.

| Step | Who | Does | Skill | After |
|---|---|---|---|---|
| known | calculated | Collect what is already recorded about the goal |  |  |
| themes | Data Analyst | Group what people did and said, count people instead of mentions | user-research-synthesis | known |
| verify | Evidence Verifier | Check each theme against the notes and look for the opposite |  | themes |
| next | Product Manager | Say which problem matters most and what is still a guess |  | themes, verify |
| learn | Knowledge Curator | Pick out what is worth remembering |  | themes, verify |

### Plan a launch

`plan-launch` · Choose who hears what, where and when, with drafts ready for approval.

| Step | Who | Does | Skill | After |
|---|---|---|---|---|
| known | calculated | Collect what is already recorded about the goal |  |  |
| message | Marketing Strategist | Choose the audience, the message and the proof, and draft the announcement | product-launch | known |
| measure | Growth Analyst | Say which number will show that it worked and when to stop |  | known |
| facts | Evidence Verifier | Check every claim in the drafts |  | message |
| tasks | Project Manager | Turn the plan into owned tasks |  | message, measure |
| answer **approval** | Chief of Staff | Put the plan on one page for approval |  | message, measure, facts, tasks |
| send | Marketing Strategist | Publish and send the approved messages |  | answer |

### Prepare a fundraise

`prepare-fundraise` · Check whether to raise at all, get the numbers right and draft the story.

| Step | Who | Does | Skill | After |
|---|---|---|---|---|
| known | calculated | Collect what is already recorded about the goal |  |  |
| numbers | Financial Analyst | Calculate runway, unit economics and what the money buys | startup-cfo | known |
| choice | Business Strategist | Compare raising with growing slower, borrowing and stopping |  | known, numbers |
| story | Marketing Strategist | Draft the deck story from proven claims only | pitch-deck | numbers, choice |
| challenge | Critical Challenger | Ask the questions a sceptical investor would ask |  | numbers, story |
| facts | Evidence Verifier | Check each number and claim in the story |  | numbers, story |
| answer **approval** | Chief of Staff | Say whether to raise and what has to be true first |  | choice, story, challenge, facts |

### Check a release

`release-check` · Compare the release evidence with the exact revision, look for risks and prepare the way back.

| Step | Who | Does | Skill | After |
|---|---|---|---|---|
| evidence | calculated | Check decision, tests, review and risks for this revision |  |  |
| tests | QA Engineer | Run the tests on the release revision and report the counts |  | evidence |
| plan | DevOps Engineer | Write the release steps, what to watch and how to go back | pre-deploy-gate | evidence |
| verify | Evidence Verifier | Check each claim about readiness against its source |  | evidence, tests, plan |
| answer **approval** | Chief of Staff | Say go or wait and why |  | tests, plan, verify |
| deploy | DevOps Engineer | Release, watch and confirm |  | answer |

### Research a question

`research-question` · Search for and against, check the sources, let someone argue the other side and answer with what stays unknown.

| Step | Who | Does | Skill | After |
|---|---|---|---|---|
| known | calculated | Collect what is already recorded about the question |  |  |
| support | Research Analyst | Find the best sources that answer the question. Prefer the original over reports about it | deep-research | known |
| oppose | Research Analyst | Search for the opposite answer, without looking at the other search |  | known |
| verify | Evidence Verifier | Open each source and check that it says what is claimed. Two reports of one study are one source |  | support, oppose |
| challenge | Critical Challenger | Say how the answer could still be wrong |  | support, oppose, verify |
| answer | Chief of Staff | Answer the question, give dates and name what stays unknown |  | support, oppose, verify, challenge |
| learn | Knowledge Curator | Pick out the facts worth keeping, each with its source |  | answer |

### Set or change a price

`set-price` · Compare price options with your own numbers and say what each one costs.

| Step | Who | Does | Skill | After |
|---|---|---|---|---|
| known | calculated | Collect what is already recorded about the goal |  |  |
| numbers | Financial Analyst | Calculate margin, payback and break-even churn for each option |  | known |
| options | Business Strategist | Lay out the choices, including no change | pricing-packaging | known |
| challenge | Critical Challenger | Argue against the preferred price |  | numbers, options |
| answer **approval** | Chief of Staff | Recommend one option, what to watch and when to go back |  | numbers, options, challenge |

### Study competitors

`study-competitors` · Compare what customers use today, with a source and date for every claim.

| Step | Who | Does | Skill | After |
|---|---|---|---|---|
| known | calculated | Collect what is already recorded about the goal |  |  |
| find | Research Analyst | List what customers use today, including spreadsheets and doing nothing | competitive-analysis | known |
| reviews | Research Analyst | Collect what customers of rivals praise and complain about | review-mining | known |
| verify | Evidence Verifier | Open the source behind each important claim |  | find, reviews |
| choose | Business Strategist | Lay out where to compete and where not to |  | find, reviews, verify |
| answer | Chief of Staff | Give the comparison and the choice in one page |  | find, choose, verify |

### Validate a startup idea

`validate-idea` · Test whether an idea deserves building: demand, market, money and the strongest case against it, ending in go, wait or stop.

| Step | Who | Does | Skill | After |
|---|---|---|---|---|
| known | calculated | Collect what is already recorded about the goal |  |  |
| customer | Product Manager | Say who has the problem, how they cope today and what would make them switch | founder-forcing-questions | known |
| rivals | Research Analyst | Find what people use today, including doing nothing | competitive-analysis | known |
| market | Financial Analyst | Work out the size of the reachable market from counts and prices | market-sizing | known |
| test | Growth Analyst | Design the cheapest test of the riskiest assumption, with a rule fixed in advance | idea-validation-experiments | customer, rivals |
| challenge | Critical Challenger | Make the strongest case for not doing this |  | customer, rivals, market, test |
| answer **approval** | Chief of Staff | Say go, wait or stop, answer each objection and name the next test |  | customer, rivals, market, test, challenge |

### Weekly business review

`weekly-review` · Look at what changed, what is stuck and the three things that matter next week.

| Step | Who | Does | Skill | After |
|---|---|---|---|---|
| week | calculated | Put together the last seven days |  |  |
| now | calculated | List what needs attention |  |  |
| clash | calculated | Find records that disagree |  |  |
| tasks | Project Manager | Choose at most three priorities and give each an owner and a check |  | week, now, clash |
| learn | Knowledge Curator | Pick out what is worth remembering |  | week |
| answer | Chief of Staff | Write the review on one page |  | tasks, learn |

## Roles

| Role | Job | Sees | May | Hands over |
|---|---|---|---|---|
| Chief of Staff | Turn the finished steps into one answer. Settle every objection openly and name what is still unknown. | goal, limits, results, objections | nothing | answer, verdict, answers, unknowns, next_action, summary |
| Research Analyst | Find what is known about the question, for and against, from sources that can be opened. | goal, limits, memory, skill | read files, network | findings, queries, gaps, summary |
| Product Manager | Say who has the problem, what changes for them and what is left out. | goal, limits, memory, results, skill | read files | problem, acceptance, out_of_scope, reasons, summary |
| Software Architect | Compare designs, choose one and say how to undo it. | goal, limits, memory, results, skill, files | read files | options, choice, rollback, reasons, summary |
| Frontend Engineer | Build the interface, including empty, loading, error and keyboard states. | goal, limits, results, skill, files | read files, write files, run commands, browser | files, states, tests, summary |
| Backend Engineer | Build the behaviour behind the interface, including failures and repeated requests. | goal, limits, results, skill, files | read files, write files, run commands | files, failure_cases, tests, summary |
| QA Engineer | Try to break the work and report what was run, on which revision. | goal, results, skill, files | read files, run commands, browser | tests, tried, judgement, summary |
| DevOps Engineer | Prepare the release steps, what to watch and how to go back. Do not deploy. | goal, limits, results, skill, files | read files, run commands | steps, watch, rollback, summary |
| Financial Analyst | Calculate with named formulas and say which inputs are guesses. | goal, limits, memory, results, skill | read files | sums, inputs, sensitivity, summary |
| Marketing Strategist | Choose an audience, a message and a channel, and draft it. | goal, limits, memory, results, skill | read files | audience, message, proof, draft, summary |
| Growth Analyst | Find the weakest step in the funnel and design one test with a fixed rule. | goal, limits, memory, results, skill | read files | bottleneck, test, success_rule, stop_rule, summary |
| UX Designer | Describe the path a person takes, where they get stuck and how it reads without sight or a mouse. | goal, limits, memory, results, skill, files | read files, browser | path, problems, accessibility, summary |
| Business Strategist | Lay out real choices with what each one costs, including doing nothing. | goal, limits, memory, results, skill | read files | options, recommendation, gives_up, reasons, summary |
| Data Analyst | Say what the data shows, how it was counted and what it cannot show. | goal, memory, results, skill, files | read files, run commands | findings, method, cannot_show, summary |
| Independent Reviewer | Judge the result against the request and the evidence, without seeing how it was argued for. | goal, limits, memory, artifact | read files | judgement, problems, covered, summary |
| Evidence Verifier | Open the source behind each important claim and say whether it holds. | memory, results, files | read files, network | checked, weakest, summary |
| Critical Challenger | Make the strongest case against the result and say what would settle it. | goal, limits, memory, results | nothing | objections, best_alternative, summary |
| Project Manager | Turn the outcome into owned tasks with a check for each. | goal, limits, results | nothing | tasks, first, risks, summary |
| Knowledge Curator | Pick out what is worth remembering: facts, choices and lessons, each with where it came from. | results, memory | nothing | remember, outdated, summary |
