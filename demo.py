"""Run the fictional example without touching real project data."""
import datetime as dt
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE/"skills/venture-trail/scripts"))
import vt

DATA = json.loads((HERE/"examples/pilot.json").read_text())


DAYS = dict(result="2025-03-26", decide="2025-03-26", spec="2025-03-26", verify="2025-03-26",
            launch="2025-03-26", review="2025-04-25", board="2025-04-25")


class Clock:
    """The story's own dates, so the transcript is the same on any day."""
    day = "2025-03-01"

    def __call__(self):
        return dt.datetime.fromisoformat(self.day+"T09:00:00+00:00")


def record(db, key, **override):
    values = DATA[key]
    item = vt.template(key, vt.current(db))
    fields = vt.STEPS[key]["fields"]
    vt.require(len(fields) == len(values)-1, f"Example data for {key} does not match its fields")
    data = dict(zip(fields, values[:-1]))
    data["sources"] = [dict(ref=values[-1],date=DAYS.get(key,"2025-03-01"),supports=f"Synthetic example for {key}")]
    data.update(override)
    item["data"] = data
    return item


def fill(db):
    for k in DATA:
        if isinstance(db.clock, Clock):
            db.clock.day = DAYS.get(k,"2025-03-01")
        vt.save(db,record(db,k))


if __name__ == "__main__":
    db = vt.connect(":memory:", clock=Clock())
    fill(db)
    print("FICTIONAL DEMO · No real experiments or deployments")
    print(vt.report(vt.current(db)))
    vt.save(db,record(db,"result",value=2,limitation="One order was a duplicate."))
    print("\n## Correction · One of three orders was a duplicate")
    print("Recomputed result:",vt.current(db)["result"]["computed"]["verdict"])
    states = vt.graph.evaluate(vt.current(db))
    for k,s in states.items():
        if s["state"] == "stale":
            print(f"Reopen {k}:","; ".join(r["text"] for r in s["reasons"]))
    print("Unaffected:",", ".join(k for k,s in states.items() if s["state"] == "current"))
    db.close()
