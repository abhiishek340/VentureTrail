# A product manager weighs interviews

Three conversations, two in favor and one against. What do they show? Copied from a real run by `tools/build_examples.py`. The data is made up. `vt` stands for `python3 ~/VentureTrail/vt.py`.

`notes.txt`:

```text
P1: I called four people last Friday to find our projector. It took all morning.
P2: Two weeks ago I wrote a reminder by hand for each late loan.
P3: We lost nothing this year. I would not pay for this.
```

```console
$ vt init 'Lending desk' --path question
Created Lending desk in .venturetrail/project.db

First say what you want to reach, what limits you and what you do not know. For example:
  python3 ~/VentureTrail/vt.py onboard --goal "Decide on the new price before March" --limit "Keep current customers on their plan" --unknown "How many would leave"
Then ask for what you need:
  python3 ~/VentureTrail/vt.py ask "your question or goal"
To see it in the browser:
  python3 ~/VentureTrail/vt.py serve
```

```console
$ vt import notes.txt --observed 2026-12-24 --quality firsthand
Recorded SRC-1 in change 1
```

```console
$ vt add interview participant=P1 observed=2026-12-23 segment='Small library' basis=firsthand past_behavior='Called four people to find a projector'
Recorded INT-1 in change 2
```

```console
$ vt add interview participant=P2 observed=2026-12-16 segment='Small library' basis=firsthand past_behavior='Wrote a reminder by hand for each late loan'
Recorded INT-2 in change 3
```

```console
$ vt add interview participant=P3 observed=2026-12-24 segment='Small library' basis=firsthand past_behavior='Lost nothing this year and would not pay'
Recorded INT-3 in change 4
```

```console
$ vt add claim statement='Coordinators lose hours finding equipment' kind=belief --link supports:INT-1 --link supports:INT-2 --link contradicts:INT-3
Recorded CLM-1 in change 5
```

```console
$ vt evidence
Coordinators lose hours finding equipment (CLM-1)
  contested, from 2 independent origin(s). For: INT-1, INT-2. Against: INT-3
```

```console
$ vt research 'Do small libraries pay for loan reminders?'
Already recorded:
- P2 (INT-2, Statement by a person)
- notes (SRC-1, From an outside source)
- P3 (INT-3, Statement by a person)
- P1 (INT-1, Statement by a person)

Plan:
  1. known: Collect what is already recorded about the question (worked out here)
  2. support: Find the best sources that answer the question. Prefer the original over reports about it (Research Analyst, with deep-research)
  2. oppose: Search for the opposite answer, without looking at the other search (Research Analyst)
  3. verify: Open each source and check that it says what is claimed. Two reports of one study are one source (Evidence Verifier)
  4. challenge: Say how the answer could still be wrong (Critical Challenger)
  5. answer: Answer the question, give dates and name what stays unknown (Chief of Staff)
  6. learn: Pick out the facts worth keeping, each with its source (Knowledge Curator)

Nothing has started. To start: add --start
```

```console
$ vt ask 'Turn what we heard into a short product requirements document'
Plan (put together from skills):
  1. known: Collect what is already recorded about the goal (worked out here)
  2. prd-writer: Writes a short product requirements document with problem, users, value, scope and release plan. (Product Manager, with prd-writer)
prd-writer matched requirements, short, Turn, document, product
It would help to know: problem or feature idea
You get: eight-section PRD
Effort: 1 step(s) of thinking. Nothing has started. To start: add --start
```
