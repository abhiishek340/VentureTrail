"""Erasing has to reach every copy the program made, and must leave a project that still works."""
import contextlib
import io
import shutil

from support import Clock, TempCase
import story
from test_runs import RunCase, step
from vtlib import api, cli, evidence, keep, memory, model, runs, views
from vtlib.engine import Project
from vtlib.store import Ledger


def gone(project, record):
    return memory.erase(project.ledger, record, memory.erase_plan(project.ledger, record)["code"])


def sample(kind, name):
    kind = kind.rstrip("?")
    if "|" in kind or kind in (">=", "<="):
        return kind.split("|")[0]
    return dict(text=f"Some {name}", ref=None, date="2026-12-01", past="2026-02-01", list=["One", "Two"], json={}, count=20, score=3).get(kind, 5)


class ReachTests(RunCase):
    def bytes_of(self):
        self.ledger.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        return b"".join(f.read_bytes() for f in self.dir.glob("p.db*"))

    def test_copies_in_step_results_go_too(self):
        self.p.add("fact", dict(subject="Zed Quill", attribute="home address", value="14 Larch Lane", origin="stated"))
        run = runs.start(self.p, "Visit Zed Quill at the home address", PLAN, "test").record
        runs.work_out(self.p, run)
        self.finish(run, "choose", summary="Go to 14 Larch Lane on Monday")
        self.p.retract("FCT-1", "moved")
        runs.work_out(self.p, run)
        plan = memory.erase_plan(self.ledger, "FCT-1")
        self.assertEqual(plan["steps"], ["STP-1", "STP-2"])
        gone(self.p, "FCT-1")
        self.assertNotIn(b"Larch Lane", self.bytes_of())
        keep.verify(self.ledger)
        runs.report(self.p, run)

    def test_values_in_withdrawn_calculations_stop_it(self):
        evidence.import_csv(self.p, "s.csv", b"who,paid\nNadia Orlov,1\n", dict(observed="2026-02-01"))
        self.p.add("calculation", dict(title="n", formula="count_rows", inputs={}), [{"from": "DAT-1", "field": "rows", "to": "inputs.rows"}])
        self.p.retract("CAL-1", "not needed")
        with self.assertRaisesRegex(ValueError, "CAL-1 took values"):
            gone(self.p, "DAT-1")
        gone(self.p, "CAL-1")
        gone(self.p, "DAT-1")
        self.assertNotIn(b"Nadia", self.bytes_of())

    def test_wording_in_other_records_is_named(self):
        self.p.add("fact", dict(subject="Zed Quill", attribute="home address", value="14 Larch Lane", origin="stated"))
        self.p.add("event", dict(title="Walked to 14 Larch Lane", observed="2026-02-01", origin="stated"))
        self.p.retract("EVT-1", "private")
        self.assertEqual(memory.erase_plan(self.ledger, "FCT-1")["mentioned"], ["EVT-1"])

    def test_an_erased_step_still_counts_as_tried(self):
        run = runs.start(self.p, "Tell people", [step("ok", "project-manager", gate=True), step("send", "marketing-strategist", "ok", effect="sends mail")], "test").record
        record = self.finish(run, "ok")
        self.p.review(record, "Ann", "approved", "Fine", self.p.content(record))
        runs.begin(self.p, run, "send", "me", usage=dict(model="m"))
        gone(self.p, "STP-2")
        self.assertEqual(self.states(run)["send"], "unknown")
        self.assertEqual(runs.board(self.p, run)["used"]["calls"], 1)


PLAN = [dict(key="known", auto="recall", do="Collect", needs=[]), step("choose", "project-manager", "known")]


class EveryKindTests(TempCase):
    """Erase each kind of record and each stage once, then open everything."""

    def read_all(self, ledger, record):
        project = Project(ledger)
        for name, query in (("state", {}), ("record", dict(id=record)), ("types", {}), ("search", dict(q="some")), ("export", {}), ("memory", {}), ("runs", {}),
                            *(("document", dict(name=n)) for n in ("monthly", "record", "weekly", "board"))):
            if name in api.READS:
                api.READS[name](project, query)
        rows, states, day = project.rows(), project.states(), ledger.today()
        views.today(rows, states, day)
        for question in ("What changed last week?", "What did we decide about some?", "Which assumptions were wrong?", "some lessons"):
            memory.recall(project, question)
        for key in rows:
            api.record(project, dict(id=key))

    def erase_each(self, path, records):
        for record in records:
            copy = self.dir/f"{record}.db"
            shutil.copy(path, copy)
            ledger = Ledger(copy, clock=Clock("2026-03-20"))
            with self.subTest(record=record):
                try:
                    for first in memory.erase_plan(ledger, record)["copies"]:
                        for deeper in memory.erase_plan(ledger, first)["copies"]:
                            gone(Project(ledger), deeper)
                        gone(Project(ledger), first)
                    gone(Project(ledger), record)
                    self.read_all(ledger, record)
                finally:
                    ledger.close()
                for command in ("status", "today", "weekly", "facts", "conflicts", "ready", "evidence", "monthly", "report", "timeline", "next decide", "onboard",
                                "run list", "document board", "document weekly", f"show {record}", f"explain {record}", f"trace {record}"):
                    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                        try:  # A refusal in words is fine. An exception is not.
                            cli.main(["--db", str(copy), *command.split()])
                        except SystemExit:
                            pass

    def test_every_kind_of_record(self):
        path = self.dir/"kinds.db"
        ledger = Ledger(path, clock=Clock())
        p = Project(ledger)
        first = dict(about="DEC-1", experiment="EXP-1", target="CLM-1", record="LES-1")
        for name, spec in model.TYPES.items():
            data = {f: first.get(f, sample(k, f)) for f, k in spec["fields"].items() if not k.endswith("?")}
            data.update(dict(decision=dict(options=["One", "Two"], choice="One", verdict="stop", revisit="2026-12-01"),
                             dataset=dict(columns=["a"], rows=[dict(values=dict(a="1"), excluded=None)]),
                             calculation=dict(formula="count_rows", inputs=dict(rows=[])), receipt=dict(failures=[]),
                             run=dict(steps=[step("a", "project-manager")], limits=dict(runs.LIMITS)), step=dict(run="RUN-1", key="a", role="project-manager", result=dict(summary="x")),
                             halt=dict(run="RUN-1"), approval=dict(content=p.content("CLM-1") if "CLM-1" in p.rows() else "")).get(name, {}))
            p._add(name, data)  # pylint: disable=protected-access
        records = list(p.rows())
        self.assertEqual(len(records), len(model.TYPES))
        ledger.close()
        self.erase_each(path, records)

    def test_every_stage(self):
        path = self.dir/"story.db"
        p = story.build(path)
        p = p if isinstance(p, Project) else p[0]
        records = list(p.rows())
        p.ledger.close()
        self.erase_each(path, records)
