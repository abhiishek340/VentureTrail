import unittest

from story import answer, build
from test_engine_records import CLAIM, SOURCE, RecordCase
from vtlib.stages import suggest


class PathTests(RecordCase):
    def next(self, path, p=None):
        p = p or self.p
        return suggest(path, p.rows(), p.states())[0]

    def test_new_idea_reaches_the_test_before_the_finances(self):
        answer(self.p, "brief", {k: "x y" for k in ("buyer", "pain", "alternative", "objective", "constraint")})
        answer(self.p, "research", {k: "x y" for k in ("finding", "contrary", "uncertainty")})
        self.assertEqual(self.next("new-idea"), "experiment")
        self.assertEqual(self.next("existing"), "market")

    def test_question_needs_no_stages(self):
        self.assertEqual(self.next("question"), "claim")
        self.p.add("claim", CLAIM)
        self.assertEqual(self.next("question"), "source")
        self.p.add("source", SOURCE)
        self.assertEqual(self.next("question"), "decision")

    def test_a_stopped_idea_goes_to_review_not_launch(self):
        p = build()
        self.addCleanup(p.ledger.close)
        self.assertEqual(self.next("new-idea", p), "review")
        p.exclude("DAT-1", 3, "Duplicate of 1002")
        self.assertEqual(self.next("new-idea", p), "decide")
        p.update("decide", {"verdict": "stop"}, "Two of three")
        self.assertEqual(self.next("new-idea", p), "review")

    def test_unknown_path(self):
        with self.assertRaisesRegex(ValueError, "new-idea, existing, question"):
            suggest("magic", {}, {})


if __name__ == "__main__":
    unittest.main()
