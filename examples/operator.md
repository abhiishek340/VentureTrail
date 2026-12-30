# An operator keeps the week in order

Goals, facts that change, cash and a weekly page. Copied from a real run by `tools/build_examples.py`. The data is made up. `vt` stands for `python3 ~/VentureTrail/vt.py`.

```console
$ vt init 'Repair shop' --path existing
Created Repair shop in .venturetrail/project.db

First say what you want to reach, what limits you and what you do not know. For example:
  python3 ~/VentureTrail/vt.py onboard --goal "Bring support requests down by a third" --limit "No new hire this year" --unknown "Which requests come up most"
Then ask for what you need:
  python3 ~/VentureTrail/vt.py ask "your question or goal"
To see it in the browser:
  python3 ~/VentureTrail/vt.py serve
```

```console
$ vt onboard --goal 'Answer every quote within a day' --limit 'Two people, no new hires' --unknown 'Why do repeat customers leave?'
Recorded GOL-1, CON-1, QST-1.
Still useful to answer:
- What do you already know from real conversations or numbers?
```

```console
$ vt remember 'Northline | price per part | 14' --since 2026-01-01
Remembered as a fact: FCT-1 in change 4
```

```console
$ vt remember 'Northline | price per part | 17' --since 2026-10-01
Remembered as a fact: FCT-2 in change 5
```

```console
$ vt remember 'Quotes sent after two days are rarely accepted' --kind lesson --applies-to quotes
Remembered as a lesson: LES-1 in change 6
```

```console
$ vt facts
Northline · price per part
   14  2026-01-01 to 2026-10-01  past  FCT-1 statement by a person
   17  since 2026-10-01  now  FCT-2 statement by a person
```

```console
$ vt recall what does Northline charge
Northline · price per part: 14 (FCT-1, No longer true since 2026-10-01)
Northline · price per part: 17 (FCT-2, Statement by a person)
```

```console
$ vt calc runway - <<'END'
{
 "currency": "USD",
 "cash": 18000,
 "start": "2027-01",
 "receipts": [
  9000,
  9000,
  9500
 ],
 "payments": [
  11000,
  11000,
  11200
 ],
 "downside_pct": 30
}
END
{
  "currency": "USD",
  "base": {
    "first_negative_month": null,
    "average_net_burn": 1900,
    "simple_runway_months": 9.47,
    "months": [
      {
        "month": "2027-01",
        "closing_cash": 16000
      },
      {
        "month": "2027-02",
        "closing_cash": 14000
      },
      {
        "month": "2027-03",
        "closing_cash": 12300
      }
    ]
  },
  "downside": {
    "first_negative_month": null,
    "average_net_burn": 4650,
    "simple_runway_months": 3.87,
    "months": [
      {
        "month": "2027-01",
        "closing_cash": 13300
      },
      {
        "month": "2027-02",
        "closing_cash": 8600
      },
      {
        "month": "2027-03",
        "closing_cash": 4050
      }
    ]
  },
  "formula": "opening cash + receipts − payments, month by month; simple runway = opening cash ÷ average monthly net burn without one-time items",
  "notes": [
    "Cash stays at or above zero for the 3 months given. Nothing is known beyond them."
  ]
}
```

```console
$ vt routine add 'Monday review' --do weekly --every week
Added RTN-1. It is written when you call `routine run`. To see how to do that on a schedule: routine setup
```

```console
$ vt weekly
# Weekly review · 2026-12-23 to 2026-12-30

## Corrected

Nothing.

## Added or decided

- 2026-12-30 Add goal · GOL-1
- 2026-12-30 Add constraint · CON-1
- 2026-12-30 Add question · QST-1
- 2026-12-30 Remember a fact · FCT-1
- 2026-12-30 Remember a fact · FCT-2
- 2026-12-30 Remember a lesson · LES-1
- 2026-12-30 Add routine · RTN-1

## Needs a person

Nothing.

## Waiting on the above

Nothing.

## Next seven days

Nothing dated.
```

```console
$ vt ask 'write a procedure for answering quotes'
Plan (put together from skills):
  1. known: Collect what is already recorded about the goal (worked out here)
  2. sop-writer: Writes step-by-step procedures, runbooks and training playbooks with owners and failure steps. (Project Manager, with sop-writer)
sop-writer matched procedure, write
team-knowledge-base matched procedure, answering
ai-search-optimization matched quotes, answering
It would help to know: process description
You get: procedure with roles, steps and review date
Several skills match about equally. Choose by what you want to end up with.
Effort: 1 step(s) of thinking. Nothing has started. To start: add --start
```
