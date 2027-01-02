#!/usr/bin/env python3
"""Unit tests for Ask Costco Cat. Reads the live ledger read-only."""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from askcc import engine as E  # noqa: E402
from rledger import db as RD  # noqa: E402


def safe(t):
    return not re.search(r"@[A-Za-z0-9_]", t) and "http" not in t and "NFA" in t


class AskTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.conn = RD.connect(E.DB_PATH, readonly=True)

    @classmethod
    def tearDownClass(cls):
        cls.conn.close()

    def intent(self, q):
        return E.parse(q, self.conn)["intent"]

    def test_empty_is_help(self):
        self.assertEqual(self.intent(""), "help")
        self.assertIn("ASK COSTCO CAT", E.answer(""))

    def test_caller_by_name(self):
        self.assertEqual(self.intent("is belemradio reliable?"), "caller")
        t = E.answer("is belemradio reliable?")
        self.assertIn("CALLER LEDGER: belemradio", t)
        self.assertIn("risk score", t)
        self.assertTrue(safe(t), t)

    def test_caller_by_at_and_url(self):
        self.assertEqual(self.intent("is @belemradio legit"), "caller")
        self.assertEqual(self.intent("track record of https://x.com/belemradio"), "caller")
        t = E.answer("is @belemradio legit")
        self.assertNotIn("@", t)

    def test_token_dollar(self):
        self.assertEqual(self.intent("what happened to $PQC"), "token")
        t = E.answer("who called $PQC")
        self.assertIn("RECEIPTS: $PQC", t)
        self.assertTrue(safe(t))

    def test_bare_ticker_caps_or_single(self):
        self.assertEqual(self.intent("PQC"), "token")
        self.assertEqual(self.intent("what happened to vague"), "token")

    def test_ordinary_word_is_not_ticker(self):
        self.assertEqual(self.intent("tell me about something vague"), "unknown")
        t = E.answer("tell me about something vague")
        self.assertIn("couldn't tell", t)

    def test_risk_board(self):
        self.assertEqual(self.intent("who are the riskiest callers?"), "board")
        t = E.answer("who are the riskiest callers?")
        self.assertIn("Highest-risk callers", t)
        self.assertIn("belemradio", t)

    def test_crash_board(self):
        t = E.answer("worst crash rates")
        self.assertIn("Worst crash rates", t)

    def test_day(self):
        self.assertEqual(self.intent("receipts of the day"), "day")
        self.assertIn("RECEIPTS OF THE DAY", E.answer("receipts of the day"))

    def test_stats(self):
        self.assertEqual(self.intent("how many calls are logged?"), "stats")
        t = E.answer("how many calls are logged?")
        self.assertIn("Logged calls:", t)
        self.assertIn("10278", t.replace(",", ""))

    def test_seed_refused_and_not_echoed(self):
        seed = " ".join(["abandon"] * 11 + ["about"])
        self.assertEqual(self.intent(seed), "secret")
        t = E.answer(seed)
        self.assertIn("seed phrase", t)
        self.assertNotIn("abandon", t)

    def test_hex_key_refused(self):
        t = E.answer("a" * 64)
        self.assertIn("private key", t)
        self.assertNotIn("a" * 64, t)

    def test_unknown_caller_says_no_record(self):
        t = E.answer("is @zz_not_a_saved_caller_zz reliable?")
        self.assertIn("No logged calls", t)
        self.assertIn("does not mean safe", t)

    def test_mint_lookup(self):
        row = self.conn.execute("SELECT mint FROM calls WHERE ticker = 'PQC' COLLATE NOCASE LIMIT 1").fetchone()
        self.assertTrue(row)
        t = E.answer("what happened to " + row[0])
        self.assertIn("RECEIPTS:", t)
        self.assertNotIn(row[0], t)  # full CA truncated

    def test_no_at_or_links_in_answers(self):
        for q in ("is @belemradio reliable?", "who called $PQC", "receipts of the day", "who are the riskiest callers?"):
            t = E.answer(q)
            self.assertTrue(safe(t), q + " :: " + t[:200])
            self.assertLessEqual(len(t), 4096)


if __name__ == "__main__":
    unittest.main(verbosity=2)
