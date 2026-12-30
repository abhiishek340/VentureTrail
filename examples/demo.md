FICTIONAL DEMO · No real experiments or deployments
# VentureTrail decision record

Draft for review. Evidence is supplied by the operator.

## Brief · revision 1 · current

**Buyer**  Library coordinators at small towns

**Pain**  Manually chasing overdue equipment costs two hours a week

**Alternative**  Calendar reminders

**Objective**  Get three paid pilots from ten trials

**Constraint**  Two engineer days

- 2025-03-01 · Fictional kickoff memo — Synthetic example for brief

## Research · revision 2 · current

**Finding**  Six coordinators manually follow up

**Contrary**  Two use a free booking tool and would not switch

**Uncertainty**  Who controls the budget? Ask who signed the last software order.

- 2025-03-01 · Fictional interview log A1–A8 — Synthetic example for research

## Market · revision 3 · current

**Segment**  Fictional municipal libraries in Region A, USD

**Accounts**  200

**Annual Price**  240

**Reachable**  24

**Competitor**  Free calendar notifications

**Limitation**  Sales capacity capped at two onboardings per month

Computed

    {"accounts_annual": 48000, "reachable_annual": 5760}

- 2025-03-01 · Fictional directory and signed price list — Synthetic example for market

## Experiment · revision 4 · current

**Hypothesis**  At least three of ten trials will pay

**Rival**  They like free reminders but won't buy

**Method**  Offer the same annual paid pilot to ten libraries

**Metric**  Paid pilots in the ten-library cohort

**Direction**  >=

**Threshold**  3

**Min Sample**  10

**Deadline**  2025-03-30

Computed

    {"protocol": 1, "registered": "2025-03-01"}

- 2025-03-01 · Fictional study design v1 — Synthetic example for experiment

## Result · revision 5 · current

**Value**  3

**Sample**  10

**Observed**  2025-03-26

**Limitation**  All participants were referrals. Replicate with cold leads.

Computed

    {"protocol": 1, "timing": "pre-registered", "verdict": "met"}

- 2025-03-26 · Fictional pilot register rows 1–10 — Synthetic example for result

## Decide · revision 6 · current

**Verdict**  go

**Rationale**  Build only for the three pilot sites

**Rejected**  Full inventory system

**Downside**  No support for fines

**Owner**  Alex

**Revisit**  2025-04-25

- 2025-03-26 · Fictional founder review 3 — Synthetic example for decide

## Pricing · revision 7 · current

**Unit**  Library per year

**Offer**  USD 240 per site

**Evidence Gap**  Only warm referrals have paid

**Next Test**  Repeat with ten cold introductions

- 2025-03-01 · Fictional pricing notes — Synthetic example for pricing

## Finance · revision 8 · current

**Currency**  USD

**Cash**  18000

**Monthly In**  1000

**Monthly Out**  3000

**Downside Pct**  50

**Caveat**  Includes services revenue. Annual pilot fees arrive unevenly.

Computed

    {"base": {"monthly_net_burn": 2000, "months_to_zero": 9}, "downside": {"monthly_net_burn": 2500, "months_to_zero": 7.2}}

- 2025-03-01 · Fictional March cash ledger — Synthetic example for finance

## Spec · revision 9 · current

**Scope**  Show a draft reminder for one overdue loan

**Excluded**  Automatic sending

**Acceptance**  Returned equipment disappears on refresh

**Blocker**  A stale draft could reach a borrower

**Mitigation**  Sam checks loan status at preview time

- 2025-03-26 · Fictional pilot scope decision — Synthetic example for spec

## Verify · revision 10 · current

**Revision**  demo-42

**Command**  python3 -m unittest

**Passed**  12

**Failed**  0

**Skipped**  0

**Observation**  Returned item removed after refresh

**Rollback**  Disable preview flag

Computed

    {"basis": "operator assertion", "clean": true}

- 2025-03-26 · Synthetic test receipt for demo-42 — Synthetic example for verify

## Launch · revision 11 · current

**Revision**  demo-42

**Audience**  The three pilot libraries

**Channel**  Private preview

**Draft**  Check overdue gear and preview a reminder. Nothing is sent automatically.

**Stop Condition**  Pause on any returned item shown as overdue

**Owner**  Sam

- 2025-03-26 · Fictional readiness review — Synthetic example for launch

## Review · revision 12 · current

**Actual**  One pilot stopped after a week

**Comparison**  Two retained, below three expected

**Learning**  Offer setup assistance

**Owner**  Alex

**Next**  Observe one onboarding

- 2025-04-25 · Fictional April cohort report — Synthetic example for review

## Board · revision 13 · current

**Headline**  Two active pilots

**Progress**  Two libraries completed setup

**Risk**  Referral demand may not repeat

**Ask**  Introduce us to ten unrelated coordinators

- 2025-04-25 · Fictional quarterly recap — Synthetic example for board

## Correction · One of three orders was a duplicate
Recomputed result: missed
Reopen decide: result · value changed from 3 to 2; result · limitation changed from “All participants were referrals. Replicate with cold leads.” to “One order was a duplicate.”; result · verdict changed from met to missed
Reopen spec: decide needs review first
Reopen verify: spec needs review first
Reopen launch: verify needs review first; spec needs review first
Reopen review: decide needs review first
Reopen board: review needs review first
Unaffected: brief, research, market, experiment, result, pricing, finance
