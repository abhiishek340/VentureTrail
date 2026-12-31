import contextlib
import io
import unittest

import support
from vtlib import cmd_maker, cli, evidence  # noqa: F401  pylint: disable=unused-import
from vtlib.maker import markup, paste

LONG = "aB3dE5fG7hJ9kL1mN3pQ5rS7tU9v"
# Joined here so that no scanner takes this file for a leak. All of them are made up.
MADE_UP = {
    "AWS access key": "AKIA"+"ABCDEFGHIJKLMNOP", "GitHub token": "ghp_"+LONG+"abcdefgh", "Anthropic key": "sk-"+"ant-"+LONG, "OpenAI key": "sk-"+LONG,
    "Stripe key": "sk_"+"test_"+LONG, "Slack token": "xoxb-"+"1234567890-abc", "Slack webhook": "https://hooks.slack."+"com/services/T000/B000/XXXX", "Bearer token": "Bearer "+LONG,
    "JWT": "eyJ"+"hbGciOiJI.eyJzdWIiOiIx.c2lnbmF0dXJl", "private key": "-----BEGIN RSA "+"PRIVATE KEY-----\nabc\n-----END RSA PRIVATE KEY-----", "address with a password": "postgres://{}@db.test/x".format("me:hunter22"),
    "Linear key": "lin_"+"api_"+LONG*2, "Notion key": "secret_"+(LONG*2)[:43], "Google key": "AIza"+(LONG*2)[:35], "npm token": "npm_"+(LONG*2)[:36], "password": "password = "+"correcthorse",
}


def kinds(text):
    return [f["kind"] for f in paste.find(text)]


class SecretTests(unittest.TestCase):
    def test_each_shape_is_found_masked_and_removed(self):
        for kind, value in MADE_UP.items():
            text = f"first line\nhere: {value} end\n"
            found = paste.find(text)
            self.assertEqual([f["kind"] for f in found], [kind])
            self.assertEqual(found[0]["line"], 2)
            self.assertNotIn(value, found[0]["shown"])
            self.assertNotIn(value[-12:], paste.redact(text, found))

    def test_everything_the_evidence_guard_stops_is_found_here_too(self):
        for value in MADE_UP.values():
            if evidence.find_secrets(value):
                self.assertTrue(paste.find(value))

    def test_harmless_long_values_pass(self):
        for text in ("commit 9f86d081884c7d659a2feaa0c55ad015a3bf4f1b", '"integrity": "sha512-'+LONG*3+'=="', "pk_"+"test_"+LONG, "id 123e4567-e89b-12d3-a456-426614174000", "the key point about authentication-and-authorisation"):
            self.assertEqual(kinds(text), [], text)

    def test_a_random_value_beside_a_telling_word_is_asked_about(self):
        self.assertEqual([f["level"] for f in paste.find("SERVICE_TOKEN "+LONG)], ["maybe"])

    def test_private_data(self):
        text = "Call +44 20 7946 0958 or mail jo@firm.co.uk, card 4111 1111 1111 1111, IBAN GB82 WEST 1234 5698 7654 32, /Users/jo/x"
        self.assertEqual(kinds(text), ["phone number", "e-mail address", "payment card", "bank account (IBAN)", "home folder name"])
        self.assertEqual(kinds("order 4111 1111 1111 1112, 2026-03-01, me@example.com, version 1.2.3, 192.0.2.1"), [])


class ShapeTests(unittest.TestCase):
    TEXT = "# Plan\n\nWe **ship** on *Monday* & see [docs](https://x.test/a).\n\n- one\n  - two <b>\n\n| Who | What |\n|---|---|\n| Jo | tests |\n\n```\na < b\n```\n"

    def test_slack(self):
        self.assertEqual(paste.prepare(self.TEXT, "slack")["text"], "*Plan*\n\nWe *ship* on _Monday_ &amp; see <https://x.test/a|docs>.\n\n\u2022 one\n    \u2022 two &lt;b&gt;\n\n\u2022 Jo - tests\n\n```\na &lt; b\n```\n")

    def test_plain_and_html(self):
        plain = paste.prepare(self.TEXT, "plain")["text"]
        self.assertIn("We ship on Monday & see docs (https://x.test/a).", plain)
        self.assertIn("Who  What\nJo   tests", plain)
        page = paste.prepare(self.TEXT, "email-html")["text"]
        self.assertIn('<a href="https://x.test/a">docs</a>', page)
        self.assertIn("two &lt;b&gt;</li></ul></li></ul>", page)
        self.assertIn('<h1 style="', page)
        self.assertNotIn("style=", paste.prepare(self.TEXT, "html")["text"])

    def test_a_script_address_never_becomes_a_link(self):
        self.assertEqual(markup.to_html("[x](javascript:alert) <script>"), "x &lt;script&gt;")

    def test_short_posts_lose_links_and_say_when_too_long(self):
        made = paste.prepare("Look at https://x.test/a now. "+"word "*70, "x")
        self.assertNotIn("http", made["text"])
        self.assertEqual(made["links"], ["https://x.test/a"])
        self.assertTrue(any("shorten it by" in n for n in made["notes"]))

    def test_terminal_output_is_cleaned_and_fenced(self):
        raw = "\x1b[32mok\x1b[0m   \n\u2500\u2500\u2500\u2500\u2500\n\u2502 cell \u2502\nLoad 10%\rLoad 100%\n\n\n\n\n\nend"
        self.assertEqual(paste.prepare(raw, "github")["text"], "```\nok\ncell\nLoad 100%\n\n\nend\n```\n")

    def test_nothing_secret_leaves_unless_removed_or_allowed(self):
        text = "key "+MADE_UP["AWS access key"]+" for jo@firm.co.uk"
        with self.assertRaisesRegex(ValueError, "AKIA...MNOP"):
            paste.prepare(text)
        self.assertEqual(paste.prepare(text, remove=True)["text"], "key [REDACTED] for [e-mail address]\n")
        self.assertIn("AKIA", paste.prepare(text, allow=["AWS access key"])["text"])


class CommandTests(support.TempCase):
    def test_check_and_for(self):
        file = self.dir/"a.txt"
        file.write_text("token "+MADE_UP["GitHub token"])
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(cli.main(["paste", "check", str(file)]), 1)
            self.assertEqual(cli.main(["paste", "for", str(file), "--to", "slack"]), 1)
            self.assertFalse(cli.main(["paste", "for", str(file), "--to", "slack", "--redact"]))
        self.assertNotIn(MADE_UP["GitHub token"], out.getvalue()+err.getvalue())
        self.assertIn("[REDACTED]", out.getvalue())


if __name__ == "__main__":
    unittest.main()
