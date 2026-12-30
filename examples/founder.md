# A founder decides whether to go on

Three orders came in and the rule was three. Is that enough to build? Copied from a real run by `tools/build_examples.py`. The data is made up. `vt` stands for `python3 ~/VentureTrail/vt.py`.

`orders.csv`:

```text
order,library,paid
1001,Alder Falls,240
1002,Birch Bay,240
1003,Birch Bay,240
```

```console
$ vt init 'Gear reminders' --path existing
Created Gear reminders in .venturetrail/project.db

First say what you want to reach, what limits you and what you do not know. For example:
  python3 ~/VentureTrail/vt.py onboard --goal "Bring support requests down by a third" --limit "No new hire this year" --unknown "Which requests come up most"
Then ask for what you need:
  python3 ~/VentureTrail/vt.py ask "your question or goal"
To see it in the browser:
  python3 ~/VentureTrail/vt.py serve
```

```console
$ vt import orders.csv --observed 2026-12-27 --quality firsthand --key order
Recorded DAT-1 in change 1
Check: Row 3 matches row 2 in everything except order. It is still counted. Exclude it if it is a duplicate.
```

```console
$ vt add calculation title='Paid pilots' formula=count_rows inputs='{}' --link 'uses:DAT-1.rows>inputs.rows'
Recorded CAL-1 in change 2
```

```console
$ vt add claim statement='Libraries pay for reminders' kind=belief --link supports:CAL-1
Recorded CLM-1 in change 3
```

```console
$ vt decide 'Do we build it now?' --option Build --option 'Wait until spring' --choose Build --verdict go --because 'Three libraries paid' --worst 'We lose eight weeks' --gives-up 'The school project' --link uses:CAL-1 --revisit 2027-02-28
Decided DEC-1 in change 4
```

One order is a duplicate. First look at the effect, without saving anything:

```console
$ vt exclude DAT-1 3 --reason 'Birch Bay was billed twice'
DAT-1 · orders · changed
    rows: 3 counted of 3 rows → 2 counted of 3 rows
    counted: 3 → 2
    excluded: 0 → 1
CAL-1 · Paid pilots · recomputed
    value: 3 → 2
CLM-1 · Libraries pay for reminders · current → stale
    because CAL-1 · inputs changed from rows: 3 counted of 3 rows to rows: 2 counted of 3 rows
    because CAL-1 · value changed from 3 to 2
DEC-1 · Do we build it now? · current → stale
    because CAL-1 · inputs changed from rows: 3 counted of 3 rows to rows: 2 counted of 3 rows
    because CAL-1 · value changed from 3 to 2
Not affected: nothing else

Nothing is saved yet. To apply, repeat the command with --confirm 7aa1716f51b46f03
```

```console
$ vt exclude DAT-1 3 --reason 'Birch Bay was billed twice' --confirm 7aa1716f51b46f03
Changed DAT-1, CAL-1 in change 5
Needs review now: CLM-1, DEC-1
```

The count is worked out again. The decision keeps its text and waits for a person:

```console
$ vt today
Gear reminders · 2026-12-30

1. Do we build it now? (DEC-1)
   CAL-1 · inputs changed from rows: 3 counted of 3 rows to rows: 2 counted of 3 rows; CAL-1 · value changed from 3 to 2.
   → Decide again with the corrected evidence
2. Libraries pay for reminders (CLM-1)
   CAL-1 · inputs changed from rows: 3 counted of 3 rows to rows: 2 counted of 3 rows; CAL-1 · value changed from 3 to 2.
   → Review this record

Next step: brief. Describe one buyer, the last time the problem occurred, today's workaround, a measurable goal and a limit on time or spend. Separate founder beliefs from observations.
To write it down: python3 ~/VentureTrail/vt.py template brief > brief.json, fill it in, then python3 ~/VentureTrail/vt.py save brief.json. Or use the form in the browser: python3 ~/VentureTrail/vt.py serve
```

```console
$ vt explain DEC-1
Do we build it now? (DEC-1, decision)
It needs another look: CAL-1 · inputs changed from rows: 3 counted of 3 rows to rows: 2 counted of 3 rows; CAL-1 · value changed from 3 to 2.
It rests on: Paid pilots (CAL-1); orders (DAT-1).
If it changes, look again at: nothing.
Last change on 2026-12-30: Add decision.
```
