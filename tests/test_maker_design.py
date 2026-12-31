"""Skills from work, loop plans, thinking aids, the board and the page check."""
import contextlib
import datetime as dt
import io
import json
import os
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

import support
from vtlib import catalog, cmd_maker, cli, runs  # noqa: F401  pylint: disable=unused-import
from vtlib.engine import Project
from vtlib.maker import loops, page, skillwork, thinking
from vtlib.store import Ledger

DAY = dt.date(2026, 3, 1)
MIT = "MIT License\n\nCopyright (c) 2020 Jo\n\nPermission is hereby granted, free of charge, to any person\nobtaining a copy of this software"


def command(*args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = cli.main([str(a) for a in args])
    return code or 0, out.getvalue()


class ProjectCase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.clock = support.Clock("2026-03-01")
        self.ledger = Ledger(self.dir/"p.db", clock=self.clock)
        self.addCleanup(self.ledger.close)
        self.p = Project(self.ledger)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.dir)

    def task(self, title, **more):
        return self.p.add("task", dict(dict(title=title, acceptance="done", priority=3, status="open", owner="Jo"), **more)).record


class LicenceTests(support.TempCase):
    def of(self, text, name="LICENSE"):
        (self.dir/name).write_text(text)
        found = skillwork.license_of(self.dir/name)
        return found["license"], found["copy"]

    def test_known_texts(self):
        for text, want in ((MIT, ("MIT", "yes")), (MIT+"\nCommons Clause", ("MIT with a restriction", "no")), ("GNU GENERAL PUBLIC LICENSE\nVersion 3", ("GPL", "no")), ("GNU AFFERO GENERAL PUBLIC LICENSE\nGNU General Public License", ("AGPL", "no")),
                           ("Mozilla Public License Version 2.0", ("MPL-2.0", "ask")), ("Apache License\n   Version 2.0", ("Apache-2.0", "yes")), ("Creative Commons Attribution-NonCommercial 4.0", ("CC-BY-NC or ND", "no")), ("All rights reserved", ("not recognised", "no"))):
            self.assertEqual(self.of(text), want)

    def test_a_folder(self):
        self.assertEqual(skillwork.license_of(self.dir)["copy"], "no")
        (self.dir/"LICENSE").write_text(MIT)
        found = skillwork.license_of(self.dir)
        self.assertEqual((found["copy"], found["copyright"]), ("yes", ["Copyright (c) 2020 Jo"]))
        (self.dir/"LICENSE-docs").write_text("GNU GENERAL PUBLIC LICENSE")
        self.assertEqual(skillwork.license_of(self.dir)["copy"], "no")


class SkillTests(ProjectCase):
    def test_work_that_comes_back(self):
        for title in ("Count stock for March", "Count the stock for April", "Count stock for May 2026", "Call the bank"):
            self.task(title)
        found = skillwork.repeated(self.p.rows())
        self.assertEqual([(g["times"], g["records"]) for g in found], [(3, ["TSK-1", "TSK-2", "TSK-3"])])
        self.assertIn("3 times as a task", command("--db", self.dir/"p.db", "skills", "propose")[1])

    def test_an_existing_skill_is_found_first(self):
        entry = catalog.get("decision-brief")
        self.assertEqual(skillwork.similar(entry["asks"][0])[0]["id"], "decision-brief")

    def test_a_finished_run_becomes_a_draft_and_an_unfinished_one_does_not(self):
        steps = [dict(key="look", do="Read the stock list.", needs=[]), dict(key="tell", do="Send the count.", needs=["look"])]
        self.p._add("run", dict(goal="Count the stock", workflow="custom", steps=steps, limits=dict(attempts=3)), reason="x")  # pylint: disable=protected-access
        with self.assertRaisesRegex(ValueError, "No step"):
            skillwork.draft(self.p, "RUN-1", "stock-count", "operations", self.dir)
        for phase, problem in (("failed", "The list was old"), ("done", None)):
            self.p._add("step", dict(title="look", run="RUN-1", key="look", role="Clerk", phase=phase, attempt=1, by="Jo", result={}, **(dict(problem=problem) if problem else {})), reason="x")  # pylint: disable=protected-access
        made = skillwork.draft(self.p, "RUN-1", "stock-count", next(iter(catalog.CATEGORIES)), self.dir)
        text = (self.dir/catalog.LOCAL/"stock-count/SKILL.md").read_text()
        self.assertEqual((made["steps"], made["left_out"]), (1, ["tell"]))
        self.assertIn("1. Read the stock list.", text)
        self.assertNotIn("Send the count", text)
        self.assertIn("- The list was old", text)
        self.assertFalse(next(c for c in skillwork.score(made["folder"])["checks"] if c["check"] == "Gives steps to follow")["ok"])

    def test_the_score_quotes_what_is_wrong(self):
        good = "---\nname: a\ndescription: Counts the stock of a shop. Use when the shelves and the list differ.\n---\n# A\nNot for food.\n\n1. Read the list.\n2. Count each shelf twice.\n3. Write the report with the differences.\n\nAsk for the list if it is missing.\n\n## Check before finishing\n\n- Totals agree.\n"
        file = self.dir/"SKILL.md"
        file.write_text(good)
        self.assertEqual(skillwork.score(file)["points"], 10)
        file.write_text(good.replace("Count each shelf twice", "Be thorough").replace("Read the list", "Read [it](gone.md)"))
        wrong = {c["check"]: c["why"] for c in skillwork.score(file)["checks"] if not c["ok"]}
        self.assertEqual(wrong, {"Steps are concrete": "Too general: Be thorough.", "Stands on its own": "File is missing: gone.md"})


class LoopTests(support.TempCase):
    PLAN = dict(name="count", task="Count the stock", pattern="schedule", cron="17 8 * * 1-5", zone="Europe/Berlin", stop=dict(failures=3, rounds=50), once="a marker file with the date", output="counts.csv", check="a new line for today", log="loop.log", cost_each=0.1, minutes_each=2)

    def faults(self, **more):
        return " ".join(loops.check({k: v for k, v in dict(self.PLAN, **more).items() if v is not None})[0])

    def test_a_full_plan_and_its_budget(self):
        bad, notes, figures = loops.check(self.PLAN)
        self.assertEqual((bad, notes), ([], []))
        self.assertEqual(figures, dict(rounds_a_month=22, minutes_a_month=44, cost_a_month=2.2))
        self.assertEqual(loops.check(dict(self.PLAN, cron="* * * * *"))[2]["rounds_a_month"], 50)

    def test_what_would_go_wrong(self):
        for change, want in ((dict(stop=dict(rounds=5)), "keeps failing"), (dict(stop=dict(failures=3)), "never ends"), (dict(once="none"), "same work twice"), (dict(cron="99 * * * *"), "cron:"), (dict(minutes_each=2000), "overlap"),
                             (dict(acts_outside=True), "who agrees"), (dict(pattern="until", wait_seconds=5), "60 or more"), (dict(pattern="until", wait_seconds=60), "stop.until"), (dict(colour=1), "Unknown: colour"), (dict(output=None), "Still open: output"), (dict(stop="x"), "stop may have")):
            self.assertIn(want, self.faults(**change), change)
        self.assertIn("270 seconds or at least 1200", loops.check(dict(self.PLAN, pattern="adaptive", wait_seconds=300))[1][0])

    def test_a_new_plan_is_not_ready_until_filled_in(self):
        file = self.dir/"l.json"
        self.assertEqual(command("loop", "plan", "count", "Count the stock", "--every", "day", "--out", file)[0], 0)
        self.assertEqual(command("loop", "check", file)[0], 1)
        plan = dict(json.loads(file.read_text()), once="a marker", output="a.csv", check="a line")
        file.write_text(json.dumps(plan))
        self.assertEqual(command("loop", "check", file)[0], 0)


class ThinkingTests(unittest.TestCase):
    def test_walls(self):
        found = thinking.wall("The bank rejected our request, their policy says no")
        self.assertEqual((found["kind"], [s["id"] for s in found["steps"]]), ("gatekeeper", ["T1", "T10"]))
        self.assertEqual(thinking.wall("It just sits there")["kind"], "unclear")
        self.assertEqual(thinking.wall("It just sits there", "resource")["steps"][1]["id"], "T7")

    def test_ideas(self):
        rows = [dict(text=t, sort="research") for t in ("Ask the founder", "Scrape nothing, phone them", "Buy a list", "Partner with a bank", "Pay students", "Use paper forms", "Drop the feature", "Open the data", "Sell the unit", "Wait a month")]
        rows[0].update(sort="now", chosen=True, next="Call at nine")
        self.assertTrue(thinking.angles(rows)["ok"])
        bad = " ".join(thinking.angles([dict(rows[0], next=None), dict(rows[0], text="Ask the founders", sort="dead", chosen=False)])["findings"])
        for want in ("2 ideas", "Idea 2 is idea 1", "dead without a reason", "without a next step"):
            self.assertIn(want, bad)
        self.assertIn("Change the goal", thinking.angles([dict(text="a", sort="dead", why="no")])["verdict"])

    def test_the_verdict_on_an_idea(self):
        def say(**marks):
            return thinking.verdict(dict(dict.fromkeys(thinking.ASKED, "ok"), **marks))["verdict"]
        five = dict.fromkeys(("problem", "audience", "offer", "money", "energy"), "strong")
        self.assertEqual(say(**five), "build")
        self.assertEqual(say(**dict(five, distribution="weak")), "sleep on it")
        self.assertEqual(say(**dict(five, energy="weak")), "pass")
        self.assertEqual(say(**dict(five, fit="weak")), "take one angle")
        self.assertEqual(say(**dict(five, moat="unknown", cost="unknown", fit="unknown")), "research first")
        self.assertEqual(say(), "pass")
        with self.assertRaisesRegex(ValueError, "energy"):
            thinking.verdict(dict(problem="strong"))


class BoardTests(ProjectCase):
    def test_groups_and_overload(self):
        self.task("Fix", priority=1, due="2026-03-03", status="doing")
        self.task("Plan", priority=2)
        self.task("Mail", due="2026-02-20", status="doing")
        self.task("Tidy", priority=5)
        self.task("Done", status="done")
        found = thinking.board(self.p.rows(), DAY, self.ledger.history())
        self.assertEqual({g: [t["title"] for t in v] for g, v in found["groups"].items()}, {"do": ["Fix"], "plan": ["Plan"], "hand on": ["Mail"], "drop?": ["Tidy"]})
        self.assertEqual(found["notes"], ["Late: TSK-3"])
        self.p.update("TSK-2", dict(status="doing"), "x")
        self.p.update("TSK-4", dict(status="doing"), "x")
        notes = " ".join(thinking.board(self.p.rows(), DAY+dt.timedelta(days=8), self.ledger.history())["notes"])
        self.assertIn("4 tasks are being done at once", notes)
        self.assertIn("TSK-1 has been in work for 8 days", notes)


FINE = """<!doctype html><html lang="en"><head><title>A</title><meta name="viewport" content="width=device-width"></head><body><main><h1>Stock</h1><h2 id="part">Part</h2>
<a href="#part">To the part</a><label>Name <input name="n"></label><label for="b">B</label><input id="b"><button><svg aria-label="Close"></svg></button><img src="a.png" alt=""></main></body></html>"""


class PageTests(support.TempCase):
    def rules(self, old="", new=""):
        self.assertIn(old, FINE)
        return {f["rule"] for f in page.check(FINE.replace(old, new, 1))["findings"]}

    def test_a_sound_page_has_no_findings_and_each_fault_has_its_own(self):
        self.assertEqual(self.rules(), set())
        for old, new, rule in ((' lang="en"', "", "language"), ("<title>A</title>", "", "title"), ("width=device-width", "width=device-width, user-scalable=no", "zoom"), ("<h1>Stock</h1>", "<h1>Stock</h1><h1>Two</h1>", "main heading"),
                               ("<h2 id=\"part\">", "<h3 id=\"part\">", "heading order"), (' alt=""', "", "picture"), ("<label>Name ", "<label></label><p>", "field name"), (' aria-label="Close"', "", "no name"), ('href="#part"', 'href="#gone"', "dead link"),
                               ("To the part", "click here", "vague link"), ("<main>", '<main><div onclick="x()">Go</div>', "mouse only"), ("<title>", "<style>a{outline:none}</style><title>", "focus"), ('id="b"', 'id="part"', "double id")):
            self.assertIn(rule, self.rules(old, new), new)

    def test_a_page_drawn_by_a_script_is_not_called_fine(self):
        self.assertIn("drawn by a script", page.check('<html lang="en"><body><div id="root"></div><script src="a.js"></script></body></html>')["not_judged"][0])

    def test_from_a_server_and_from_a_file(self):
        class Site(BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                self.send_response(200 if self.path == "/" else 404)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(FINE.encode())

            def log_message(self, *args):
                pass
        server = HTTPServer(("127.0.0.1", 0), Site)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.assertEqual(command("page", "check", f"http://127.0.0.1:{server.server_port}/")[0], 0)
        self.assertIn("answered 404", command("page", "check", f"http://127.0.0.1:{server.server_port}/x")[1])
        (self.dir/"a.html").write_text(FINE.replace(' lang="en"', ""))
        self.assertEqual(command("page", "check", self.dir/"a.html")[0], 1)


if __name__ == "__main__":
    unittest.main()
