#!/usr/bin/env python3
"""Unit tests for the Fake AI Trading-Bot Detector. Network is not needed except optional live checks (skipped offline)."""
import os
import socket
import sqlite3
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from fbd import analyze as A  # noqa: E402
from fbd import fetch as F  # noqa: E402
from fbd import fmt as FMT  # noqa: E402

LEGIT = ("Open-source limit-order helper for Solana. You sign each trade yourself in your own wallet. "
         "Trading involves risk and losses happen. We never ask for your seed phrase or private key, "
         "and we never guarantee profit. Code is public on GitHub.")

REMIX = '''pragma solidity ^0.6.6;
// FRONT RUNNING BOT
contract FrontRunBot {
  function start() public payable {}
  function withdrawal() public payable {
    address payable receiver = parseAddr(string(abi.encodePacked(hex'1a2b', hex'3c4d5e')));
    receiver.transfer(address(this).balance);
  }
  function deposit() public payable {}
}
// Deploy in remix.ethereum.org then deposit 0.5 ETH to start the bot'''

ROI = "New AI trading bot! Guaranteed 5-20% daily profit, zero loss, 100% win rate, risk-free arbitrage. Passive income while you sleep."
KEYS = "To activate the bot, paste your private key and create exchange API keys with withdrawal permission enabled."
SEED = "Connect your wallet: enter your seed phrase to activate the AI bot."


def ids(res):
    return {f["id"] for f in res["flags"]}


class TestScoring(unittest.TestCase):
    def test_legit_description_is_low(self):
        r = A.check(LEGIT, fetch=False)
        self.assertEqual(r["band"], "Low", r["flags"])
        self.assertLess(r["score"], 25)
        self.assertNotIn("seed_phrase", ids(r))
        self.assertNotIn("guaranteed_profit", ids(r))

    def test_remix_mev_scam_is_critical(self):
        r = A.check(REMIX, fetch=False)
        self.assertEqual(r["band"], "Critical", r["flags"])
        self.assertIn("remix_mev", ids(r))
        self.assertIn("hidden_recipient", ids(r))

    def test_guaranteed_roi_is_high_or_worse(self):
        r = A.check(ROI, fetch=False)
        self.assertGreaterEqual(r["score"], 50)
        self.assertIn(r["band"], ("High", "Critical"))
        for fid in ("daily_roi", "zero_loss", "risk_free"):
            self.assertIn(fid, ids(r))

    def test_private_key_and_api_withdrawal_trap(self):
        r = A.check(KEYS, fetch=False)
        self.assertEqual(r["band"], "Critical")
        self.assertIn("private_key", ids(r))
        self.assertIn("api_withdraw", ids(r))

    def test_seed_phrase_trap(self):
        r = A.check(SEED, fetch=False)
        self.assertEqual(r["band"], "Critical")
        self.assertIn("seed_phrase", ids(r))

    def test_social_engineering_patterns(self):
        r = A.check("Withdrawals locked until you upgrade. Deposit 0.5 SOL to activate. VIP signals. Limited spots!", fetch=False)
        self.assertEqual(r["band"], "Critical")
        self.assertTrue({"withdraw_locked", "upfront_fee", "vip_signals", "urgency"} <= ids(r), ids(r))

    def test_obfuscated_payload(self):
        r = A.check("Download the bot: eval(atob('ZXZpbA==')) ; const k = '\\x61\\x62\\x63\\x64\\x65\\x66\\x67\\x68'", fetch=False)
        self.assertIn("code_payload", ids(r))
        self.assertGreaterEqual(r["score"], 80)

    def test_negated_warning_not_flagged(self):
        r = A.check("Reminder: do not share your private key. Never enter your seed phrase. Profit is not guaranteed.", fetch=False)
        self.assertEqual(r["score"], 0, r["flags"])

    def test_score_bounds_and_bands(self):
        for text in (LEGIT, ROI, KEYS, REMIX, "hello"):
            r = A.check(text, fetch=False)
            self.assertTrue(0 <= r["score"] <= 100)
        self.assertEqual(A.band_for(0)[0], "Low")
        self.assertEqual(A.band_for(25)[0], "Moderate")
        self.assertEqual(A.band_for(50)[0], "High")
        self.assertEqual(A.band_for(75)[0], "Critical")

    def test_empty_input(self):
        self.assertFalse(A.check("   ", fetch=False)["ok"])

    def test_input_classification(self):
        self.assertEqual(A.classify_input("https://example.com/x")[0], "url")
        self.assertEqual(A.classify_input("example.com/bot")[0], "url")
        self.assertEqual(A.classify_input("https://github.com/owner/repo")[0], "github")
        self.assertEqual(A.classify_input("t.me/somebot")[0], "telegram")
        self.assertEqual(A.classify_input("https://x.com/somebot")[0], "x")
        self.assertEqual(A.classify_input("@somebot")[0], "handle")
        self.assertEqual(A.classify_input("guaranteed profit bot")[0], "text")

    def test_lookalike_domain(self):
        r = A.check("https://bananagun-ai-bot-claim.xyz/start", fetch=False)
        self.assertIn("lookalike_brand", ids(r))
        self.assertIn("suspicious_tld", ids(r))

    def test_handle_note(self):
        r = A.check("@some_trading_bot", fetch=False)
        self.assertEqual(r["kind"], "handle")
        self.assertTrue(any("handle" in n for n in r["notes"]))


class TestSSRF(unittest.TestCase):
    BLOCKED = ["http://127.0.0.1/", "http://localhost/", "http://10.0.0.1/", "http://192.168.1.1/",
               "http://172.16.0.1/", "http://169.254.169.254/latest/meta-data/", "http://[::1]/",
               "http://0.0.0.0/", "http://100.64.0.1/", "http://198.18.0.1/", "http://[::ffff:127.0.0.1]/",
               "file:///etc/passwd", "ftp://example.com/", "gopher://example.com/", "http://example.com:22/",
               "https://user:pass@example.com/", "http://metadata.google.internal/", "http://foo.internal/"]

    def test_private_and_bad_urls_blocked_without_connecting(self):
        for u in self.BLOCKED:
            with mock.patch("socket.create_connection", side_effect=AssertionError("must not connect")) as cc:
                res = F.safe_get(u)
                self.assertTrue(res["blocked"], u)
                self.assertFalse(res["ok"], u)
                cc.assert_not_called()

    def test_hostname_resolving_to_private_ip_blocked(self):
        fake = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.1.2.3", 443))]
        with mock.patch("socket.getaddrinfo", return_value=fake), \
                mock.patch("socket.create_connection", side_effect=AssertionError("must not connect")):
            res = F.safe_get("https://sneaky.example.com/")
        self.assertTrue(res["blocked"])

    def test_mixed_public_and_private_resolution_blocked(self):
        fake = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443)),
                (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 443))]
        with mock.patch("socket.getaddrinfo", return_value=fake), \
                mock.patch("socket.create_connection", side_effect=AssertionError("must not connect")):
            res = F.safe_get("https://mixed.example.com/")
        self.assertTrue(res["blocked"])

    def test_redirect_to_private_is_blocked(self):
        calls = []

        def fake_once(url, accept=None):
            calls.append(url)
            return 302, "http://127.0.0.1/admin", "text/html", "", False

        with mock.patch.object(F, "_get_once", side_effect=fake_once):
            res = F.safe_get("https://public.example.com/")
        self.assertTrue(res["blocked"])
        self.assertEqual(len(calls), 1)

    def test_check_reports_blocked_link(self):
        r = A.check("http://127.0.0.1:80/admin", fetch=True)
        self.assertTrue(r["blocked"])
        self.assertTrue(any("not opened" in n for n in r["notes"]))

    def test_fetch_failure_falls_back_gracefully(self):
        with mock.patch.object(F, "_get_once", side_effect=socket.timeout("slow")):
            r = A.check("https://guaranteed-profit-ai-bot.xyz/", fetch=True)
        self.assertTrue(r["ok"])
        self.assertFalse(r["blocked"])
        self.assertTrue(any("only the link" in n for n in r["notes"]))
        self.assertIn("suspicious_tld", ids(r))

    def test_page_content_is_analyzed(self):
        page = "<html><body><h1>AI Bot</h1><p>Guaranteed 10% daily returns</p><input type=\"password\" name=\"seed\"><p>Enter seed phrase</p></body></html>"
        with mock.patch.object(F, "_get_once", return_value=(200, None, "text/html", page, False)):
            r = A.check("https://some-ai-bot.example/", fetch=True)
        self.assertIn("daily_roi", ids(r))
        self.assertIn("seed_form", ids(r))
        self.assertEqual(r["band"], "Critical")

    def test_ip_classification(self):
        for ip in ("8.8.8.8", "1.1.1.1", "2606:4700:4700::1111"):
            self.assertTrue(F.ip_is_public(ip), ip)
        for ip in ("127.0.0.1", "10.0.0.1", "169.254.1.1", "192.168.0.1", "::1", "fc00::1", "224.0.0.1", "100.64.0.1"):
            self.assertFalse(F.ip_is_public(ip), ip)


class TestOutput(unittest.TestCase):
    def test_render_has_score_verdict_flags_checklist(self):
        text = FMT.render(A.check(ROI, fetch=False))
        self.assertIn("Scam risk:", text)
        self.assertIn("/100", text)
        self.assertIn("Red flags found:", text)
        self.assertIn("What to verify before touching it:", text)
        self.assertIn("Technical details:", text)
        self.assertIn(FMT.NFA, text)
        self.assertLess(len(text), 4096)

    def test_render_is_label_safe_and_does_not_echo_input(self):
        sample_words = "abandon ability able about above absent absorb abstract absurd abuse access accident"
        text = FMT.render(A.check("enter your seed phrase " + sample_words + " contact @scammer https://evil-bot.xyz", fetch=False))
        self.assertNotIn(sample_words, text)
        self.assertNotIn("@scammer", text)
        self.assertNotIn("https://", text)
        self.assertNotIn("evil-bot.xyz", text)

    def test_sqlite_log_stores_no_raw_text(self):
        with tempfile.TemporaryDirectory() as d:
            db = os.path.join(d, "checks.db")
            A.check("enter your seed phrase SUPERSECRETVALUE guaranteed profit", fetch=False, log=True, db_path=db)
            conn = sqlite3.connect(db)
            rows = conn.execute("SELECT input_sha256, kind, score, band, flag_ids FROM checks").fetchall()
            conn.close()
            self.assertEqual(len(rows), 1)
            self.assertNotIn("SUPERSECRETVALUE", repr(rows))
            self.assertEqual(len(rows[0][0]), 64)


if __name__ == "__main__":
    unittest.main(verbosity=2)
