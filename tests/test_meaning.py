import contextlib
import io
import json
import os
import re
import sqlite3
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

from support import Clock, TempCase
from vtlib import cli, embed, meaning, memory
from vtlib.engine import Project
from vtlib.store import Ledger

FAKE = ("ollama", "fake")
SENSE = [{"refund", "money", "back", "reimburse"}, {"train", "teach", "lesson", "course"}, {"phone", "mobile", "call"}, {"price", "cost", "fee"}, {"staff", "team", "people", "worker"},
         {"night", "evening", "dark"}, {"server", "hosting", "cloud"}, {"farm", "orchard", "field"}]


def fake(texts, model):
    """Words of one sense share a direction, any other word gets one of its own. No model, same answer every time."""
    out = []
    for text in texts:
        vector = [0.0]*264
        for word in re.findall(r"[a-z]+", text.casefold()):
            word = word.rstrip("s")
            sense = next((n for n, group in enumerate(SENSE) if word in group), None)
            if sense is None and word not in memory.FILLER:
                vector[8+sum(ord(c)*31**i for i, c in enumerate(word)) % 256] += .4
            elif sense is not None:
                vector[sense] += 1
        out.append(vector if any(vector) else [1e-9]*264)
    return out


class MeaningCase(TempCase):
    def setUp(self):
        super().setUp()
        self.path = self.dir/"p.db"
        self.ledger = Ledger(self.path, clock=Clock())
        self.addCleanup(lambda: self.ledger.close())
        self.p = Project(self.ledger)
        self.asked = []

    def claim(self, text, **more):
        return self.p.add("claim", dict(dict(statement=text, kind="belief"), **more)).record

    def ask(self, texts, model):
        self.asked += texts
        return fake(texts, model)

    def find(self, words, **more):
        return meaning.find(self.ledger, self.p.rows(), self.p.states(), words, FAKE, ask=self.ask, **more)

    def stored(self, where="1=1"):
        db = sqlite3.connect(str(meaning.beside(self.path)))
        try:
            return [r[0] for r in db.execute(f"SELECT record FROM vectors WHERE record<>'' AND {where} ORDER BY record")]
        finally:
            db.close()


class SearchTests(MeaningCase):
    def test_other_words_are_found_and_an_unrelated_question_is_not(self):
        self.claim("Reimburse quickly")
        self.claim("Beekeepers like honey")
        rows, states = self.p.rows(), self.p.states()
        self.assertEqual(memory.find(rows, states, "money back"), [])
        found = self.find("money back")
        self.assertEqual([(h["record"], h["matched"]) for h in found], [("CLM-1", ["meaning"])])
        self.assertEqual(self.find("zebra crossing"), [])

    def test_a_record_must_be_nearer_than_unrelated_questions_come(self):
        self.claim("Reimburse quickly")
        with mock.patch.object(meaning, "_level", return_value=.99):
            self.assertEqual(self.find("money back"), [])
        near, far = [1.0, 0.0], [0.0, 1.0]
        self.assertEqual(meaning._level([near]*4+[far]*12, dict(a=[near])), 0)  # Four of sixteen may touch the subject,
        self.assertEqual(meaning._level([near]*5+[far]*11, dict(a=[near])), 1)  # five may not.

    def test_found_by_both_comes_before_found_by_one(self):
        self.claim("Reimburse everybody")
        self.claim("A refund takes a week")
        found = self.find("refund")
        self.assertEqual([h["record"] for h in found], ["CLM-2", "CLM-1"])
        self.assertEqual(found[0]["matched"], ["words", "meaning"])

    def test_the_value_in_force_comes_first(self):
        for value, since in (("10", "2025-01-01"), ("12", "2026-01-01")):
            self.p.add("fact", dict(subject="Acme", attribute="monthly fee", value=value, since=since, origin="stated"))
        self.assertEqual([h["record"] for h in self.find("cost")], ["FCT-2", "FCT-1"])

    def test_a_repeat_steps_back_but_a_contradiction_does_not(self):
        self.claim("Every farm has good mobile coverage today")
        self.claim("Every farm has good mobile coverage today, mostly")
        self.claim("Every farm has no good mobile coverage today")
        self.claim("The farm shop has a phone")
        self.assertEqual(meaning.varied(self.p.rows(), ["CLM-1", "CLM-2", "CLM-3", "CLM-4"]), ["CLM-1", "CLM-3", "CLM-4", "CLM-2"])

    def test_a_linked_record_is_lifted_only_when_asked_and_only_if_found(self):
        self.claim("Refund")
        self.claim("Money")
        self.claim("Money again")
        self.claim("Honey")
        self.p.update("CLM-3", {}, "why", links=[{"from": "CLM-1", "role": "supports"}])
        self.p.update("CLM-4", {}, "why", links=[{"from": "CLM-1", "role": "supports"}])
        plain = {h["record"]: h["matched"] for h in self.find("refund")}
        lifted = {h["record"]: h["matched"] for h in self.find("refund", links=True)}
        self.assertNotIn("linked", plain["CLM-3"])
        self.assertIn("linked", lifted["CLM-3"])
        self.assertNotIn("linked", lifted["CLM-2"])
        self.assertNotIn("CLM-4", lifted)

    def test_withdrawn_records_and_other_projects_are_never_sent(self):
        self.claim("Refund this")
        self.claim("Refund that")
        self.p.retract("CLM-2", "wrong")
        self.ledger.create_project("Other")
        other = Project(Ledger(self.path, "other", self.ledger.clock))
        self.addCleanup(other.ledger.close)
        other.add("claim", dict(statement="Refund secret", kind="belief"))
        mine = Project(Ledger(self.path, self.ledger.projects()[0]["slug"], self.ledger.clock))
        self.addCleanup(mine.ledger.close)
        meaning.find(mine.ledger, mine.rows(), mine.states(), "refund", FAKE, ask=self.ask)
        self.assertIn("Refund this", self.asked)
        self.assertFalse([t for t in self.asked if "secret" in t or "that" in t])

    def test_credentials_and_contact_details_stay_out(self):
        self.p.add("person", dict(name="Ann Lee", handles=["ann@example.org"], role="Buyer"))
        self.claim("The password: "+"hunter2hunter2 works")
        self.find("buyer")
        sent = " ".join(self.asked)
        self.assertIn("Ann Lee", sent)
        self.assertNotIn("example.org", sent)
        self.assertNotIn("hunter2", sent)

    def test_the_end_of_a_long_text_is_found(self):
        filler = "Nothing much happened here. "*200
        self.p.add("source", dict(title="Notes", kind="document", ref="n.txt", observed="2026-01-01", quality="reported", text=filler+"Reimburse the farmer."))
        self.assertEqual([h["record"] for h in self.find("money back refund")], ["SRC-1"])
        self.assertTrue(all(len(t) <= meaning.PART for t in self.asked))


class KeptTests(MeaningCase):
    def test_only_new_texts_are_worked_out_and_the_ledger_is_untouched(self):
        self.claim("Refund")
        self.find("money")
        before, self.asked = [c["id"] for c in self.ledger.changes()], []
        self.find("money")
        self.assertEqual(self.asked, ["money"])  # The question itself is not kept.
        self.p.update("CLM-1", dict(statement="Reimburse"), "better")
        self.asked = []
        self.find("money")
        self.assertEqual(self.asked, ["Reimburse", "money"])
        self.assertEqual(len(self.ledger.changes()), len(before)+1)
        self.assertEqual({r[0] for r in self.ledger.db.execute("SELECT name FROM sqlite_master WHERE type='table'")}, {"projects", "changes", "revisions"})

    def test_the_file_can_be_deleted_and_only_the_owner_can_read_it(self):
        self.claim("Refund")
        first = [h["record"] for h in self.find("money")]
        file = meaning.beside(self.path)
        if os.name == "posix":
            self.assertEqual(file.stat().st_mode & 0o777, 0o600)
        file.unlink()
        self.assertEqual([h["record"] for h in self.find("money")], first)

    def test_a_stopped_provider_keeps_what_it_answered(self):
        for n in range(embed.BATCH+5):
            self.claim(f"Refund number {chr(97+n % 26)}{chr(97+n//26)}")
        calls = []

        def once(texts, model):
            calls.append(len(texts))
            if len(calls) == 3:
                raise meaning.Failed("network", "gone")
            return fake(texts, model)
        with self.assertRaisesRegex(ValueError, "No vectors from ollama: gone"):
            meaning.index(self.ledger, self.p.rows(), FAKE, once)
        self.assertEqual(len(self.stored()), embed.BATCH)


class EraseTests(MeaningCase):
    def test_vectors_of_every_revision_go_with_the_record(self):
        self.claim("Refund secret plan")
        self.claim("Honey")
        self.find("money")
        self.p.update("CLM-1", dict(statement="Reimburse secret plan"), "better")
        self.find("money")
        self.assertEqual(self.stored(), ["CLM-1", "CLM-1", "CLM-2"])
        memory.erase(self.ledger, "CLM-1", memory.erase_plan(self.ledger, "CLM-1")["code"])
        self.assertEqual(self.stored(), ["CLM-2"])

    def test_a_wrong_code_removes_nothing_and_no_file_is_no_problem(self):
        self.claim("Refund")
        with self.assertRaises(ValueError):
            memory.erase(self.ledger, "CLM-1", "wrong")
        self.find("money")
        with self.assertRaises(ValueError):
            memory.erase(self.ledger, "CLM-1", "wrong")
        self.assertEqual(self.stored(), ["CLM-1"])
        meaning.beside(self.path).unlink()
        memory.erase(self.ledger, "CLM-1", memory.erase_plan(self.ledger, "CLM-1")["code"])
        self.assertFalse(meaning.beside(self.path).exists())

    def test_a_file_in_use_stops_the_erasing_and_a_broken_one_is_removed(self):
        self.claim("Refund")
        self.find("money")
        code = memory.erase_plan(self.ledger, "CLM-1")["code"]
        lock = sqlite3.connect(str(meaning.beside(self.path)), isolation_level=None)
        lock.execute("BEGIN EXCLUSIVE")
        connect = sqlite3.connect
        with mock.patch.object(meaning.sqlite3, "connect", lambda *a, **k: connect(*a, **dict(k, timeout=.05))):
            with self.assertRaisesRegex(ValueError, "in use by another search. Nothing was erased"):
                memory.erase(self.ledger, "CLM-1", code)
        lock.close()
        self.assertEqual(self.p.rows()["CLM-1"]["data"]["statement"], "Refund")
        meaning.beside(self.path).write_bytes(b"not a database, but it could hold anything"*50)
        memory.erase(self.ledger, "CLM-1", code)
        self.assertFalse(meaning.beside(self.path).exists())

    def test_leftovers_of_an_erased_record_go_at_the_next_search(self):
        self.claim("Refund")
        self.claim("Money")
        self.find("money")
        copy = meaning.beside(self.path).read_bytes()
        memory.erase(self.ledger, "CLM-1", memory.erase_plan(self.ledger, "CLM-1")["code"])
        meaning.beside(self.path).write_bytes(copy)  # As if an older version had erased it.
        self.find("money")
        self.assertEqual(self.stored(), ["CLM-2"])


class ConsentTests(MeaningCase):
    """Through the terminal, with a provider that is not on this computer."""

    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(["--db", str(self.path), *args])
        return code, out.getvalue(), err.getvalue()

    def test_nothing_is_sent_before_someone_agrees(self):
        self.claim("Reimburse the farmer")
        with mock.patch.dict(os.environ, dict(OPENAI_BASE_URL="https://vectors.example/v1")), mock.patch.dict(embed.ASK, openai=self.ask):
            code, out, _ = self.run_cli("memory", "context", "money back", "--meaning", "openai")
            self.assertEqual((code, self.asked), (0, []))
            self.assertIn("the text of 1 record(s), about ", out)
            self.assertIn("to vectors.example", out)
            self.assertIn("Nothing was sent. To send it, add --send", out)
            _, out, _ = self.run_cli("memory", "context", "money back", "--meaning", "openai", "--send")
            self.assertIn("[CLM-1]", out)
            self.assertIn("money back", self.asked)
            self.assertIn("The text that was sent to vectors.example for search by meaning", memory.erase_plan(self.ledger, "CLM-1")["beyond"])
            _, out, _ = self.run_cli("memory", "vectors")
            self.assertIn("texts were sent to vectors.example", out)
        self.run_cli("memory", "vectors", "--forget")
        self.assertEqual(self.stored(), [])

    def test_without_a_provider_the_word_search_answers(self):
        self.claim("Refund the farmer")
        with mock.patch.dict(os.environ):
            os.environ.pop("VENTURETRAIL_EMBED", None)
            self.assertIn("[CLM-1]", self.run_cli("memory", "context", "refund")[1])
            self.assertFalse(meaning.beside(self.path).exists())
            code, _, err = self.run_cli("memory", "context", "refund", "--meaning")
            self.assertEqual(code, 1)
            self.assertIn("Name a provider", err)

    def test_a_server_on_this_computer_needs_no_consent(self):
        got = []

        class Answer(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                got.append(self.path)
                raw = json.dumps(dict(embeddings=fake(body["input"], ""))).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def log_message(self, *_):
                pass
        server = HTTPServer(("127.0.0.1", 0), Answer)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.claim("Reimburse the farmer")
        with mock.patch.dict(os.environ, dict(OLLAMA_HOST=f"http://127.0.0.1:{server.server_port}")):
            args = cli.parser().parse_args(["--db", str(self.path), "memory", "context", "x", "--meaning", "ollama"])
            ctx = cli.Context(args, self.ledger)
            from vtlib.cmd_memory import by_meaning
            self.assertEqual([h["record"] for h in by_meaning(ctx, "money back", "ollama")], ["CLM-1"])
        self.assertEqual(set(got), {"/api/embed"})
        self.assertEqual(memory.erase_plan(self.ledger, "CLM-1")["beyond"][0], "Backups, exports and copies of this file")


if __name__ == "__main__":
    import unittest
    unittest.main()
