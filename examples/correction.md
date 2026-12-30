# A correction in the terminal

Copied from a real run with made-up orders. Codes and times differ on every run.

```console
$ cat orders.csv
order,library,paid
1001,Alder Falls,240
1002,Birch Bay,240
1003,Birch Bay,240

$ python3 vt.py new "Library pilots"
Started Library pilots (library-pilots). Test demand before building anything.
Next: python3 vt.py today

$ python3 vt.py import orders.csv --observed 2026-12-20 --quality firsthand --key order
Check: Row 3 matches row 2 in everything except order. It is still counted. Exclude it if it is a duplicate.
Recorded DAT-1 in change 1

$ python3 vt.py add calculation title="Paid pilots" formula=count_rows inputs={} --link "uses:DAT-1.rows>inputs.rows"
Recorded CAL-1 in change 2

$ python3 vt.py add claim statement="Libraries pay for a pilot" kind=belief --link supports:CAL-1
Recorded CLM-1 in change 3

$ python3 vt.py exclude DAT-1 3 --reason "Birch Bay was billed twice"
DAT-1 · orders · changed
    rows: 3 counted of 3 rows → 2 counted of 3 rows
    counted: 3 → 2
    excluded: 0 → 1
CAL-1 · Paid pilots · recomputed
    value: 3 → 2
CLM-1 · Libraries pay for a pilot · current → stale
    because CAL-1 · inputs changed from rows: 3 counted of 3 rows to rows: 2 counted of 3 rows
    because CAL-1 · value changed from 3 to 2
Not affected: nothing else

Nothing is saved yet. To apply, repeat the command with --confirm ab3daf40b19d9210

$ python3 vt.py exclude DAT-1 3 --reason "Birch Bay was billed twice" --confirm ab3daf40b19d9210
Changed DAT-1, CAL-1 in change 4
Needs review now: CLM-1

$ python3 vt.py today
Library pilots · 2026-12-30

1. Libraries pay for a pilot (CLM-1)
   CAL-1 · inputs changed from rows: 3 counted of 3 rows to rows: 2 counted of 3 rows; CAL-1 · value changed from 3 to 2.
   → Review this record

Next step: brief. Describe one buyer, the last time the problem occurred, today's workaround, a measurable goal and a limit on time or spend. Separate founder beliefs from observations.

$ python3 vt.py trace CLM-1
CLM-1 · Libraries pay for a pilot [stale]
  for CAL-1 · Paid pilots
    from DAT-1 · orders — 2026-12-20 orders.csv

$ python3 vt.py timeline
   1  2026-12-30 11:28  Import orders.csv
      DAT-1
   2  2026-12-30 11:28  Add calculation
      CAL-1
   3  2026-12-30 11:28  Add claim
      CLM-1
   4  2026-12-30 11:28  Row 3: Birch Bay was billed twice
      DAT-1, CAL-1

```
