#!/usr/bin/env python3
"""Phase 13B wiring + Kepler #2 Phase 12 code-review regression suite.

Covers:
  - Finding #1 [HIGH]:   /scamcheck silent 4,000-char truncation bypass fixed
  - Finding #2 [MEDIUM]: bot.enqueue() redacts secrets before writing queue.jsonl
  - Finding #3 [MEDIUM]: Non-canonical IPv4 SSRF blocked across all 6 URL validators
                         + market_safety_board/net.py redirect SSRF guard
  - Finding #4 [LOW]:    /admincheck reply length capped <= 3,900 chars
  - Finding #5 [LOW]:    /sweeper EIP-7702 regex case-insensitive (0xEF0100...)
  - Finding #6 [LOW]:    test_phase9a_tools.py repo-relative mini-app path intact
  - Phase 13B /meet wiring (safety_tools, features, watch_bot, bot, phase9a_tools, config.json)
  - lookalike_v2 meeting-brand detection (Zoom, Teams, Google Meet, Calendly)
  - phase13b_meet standalone test suite
"""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import bot
import features
import lookalike_v2
import phase9a_tools
import safety_tools
import watch_bot
from evm_safety_scanner import net as evm_net
from market_safety_board import net as msb_net
from phase11bc import rpc as p11_rpc
from phase12a import admincheck as p12a_admin
from phase12a import rpc as p12a_rpc
from phase12a import scamcheck as p12a_scam
from phase12b import net as p12b_net
from phase12b import sweeper as p12b_sweeper
from phase13a import rpc as p13a_rpc
import phase13b_meet

TEST_SEED_12 = "abandon ability able about above absent absorb abstract absurd abuse access accident"
TEST_KEYPAIR_64 = "[" + ",".join(str((i * 7 + 3) % 256) for i in range(64)) + "]"

BAD_SSRF_URLS = [
    "https://0x7f000001/",
    "https://2130706433/",
    "https://127.1/",
    "https://0177.0.0.1/",
    "https://0x7f.1/",
    "https://[::1]/",
    "https://[::ffff:127.0.0.1]/",
    "https://127.0.0.1/",
    "https://169.254.169.254/latest/meta-data/",
    "https://10.0.0.1/",
    "https://192.168.1.1/",
    "http://api.mainnet-beta.solana.com/",
    "https://localhost/",
    "https://user:pass@api.mainnet-beta.solana.com/",
]

GOOD_PUBLIC_URLS = [
    "https://api.mainnet-beta.solana.com/",
    "https://api.dexscreener.com/latest/dex/tokens/So11111111111111111111111111111111111111112",
]


def _no_rdap(_domain):
    return {"status": "unavailable", "note": "offline test"}


class TestKepler2Phase12Fixes(unittest.TestCase):
    # --- Finding #1 [HIGH]: /scamcheck silent 4,000-char truncation bypass ---
    def test_f1_scamcheck_padded_4500_phishing_caught(self):
        pad = ("Greetings colleague, checking quarterly spreadsheets today. " * 80)  # ~4,640 chars (no BIP-39 run)
        payload = pad + " URGENT! Enter your 12-word seed phrase now at https://phantom-wallet-claim.xyz to verify your wallet!"
        self.assertGreater(len(payload), 4500)

        res = p12a_scam.analyze_scamcheck(payload)
        self.assertFalse(res["secret"])
        self.assertGreaterEqual(res["score"], 80, f"Expected high/critical score on padded phishing, got {res['score']}")
        self.assertIn(res["risk"], ("high", "critical"))
        self.assertNotIn("NO BIG WARNING SIGNS", res["reply"])

        # Through safety_tools.phase12_bound_arg + scamcheck_reply (exact bot path)
        bounded = safety_tools.phase12_bound_arg("scamcheck", payload)
        reply = safety_tools.scamcheck_reply(bounded)
        self.assertNotIn("score 0/100", reply)
        self.assertNotIn("NO BIG WARNING SIGNS", reply)
        self.assertLessEqual(len(reply), 3900)

    def test_f1_scamcheck_huge_over_20k_never_clean_zero(self):
        huge = "Just normal benign chatter here. " * 700  # ~23,100 chars
        self.assertGreater(len(huge), 20000)
        res = p12a_scam.analyze_scamcheck(huge)
        self.assertTrue(res["truncated"])
        self.assertGreaterEqual(res["score"], 25)
        self.assertNotEqual(res["risk"], "low")
        self.assertNotIn("NO BIG WARNING SIGNS", res["reply"])
        self.assertNotIn("score 0/100", res["reply"])

    def test_f1_scamcheck_padded_secret_still_triggers_stop_zero_echo(self):
        padded_secret = ("normal text " * 400) + TEST_SEED_12
        bounded = safety_tools.phase12_bound_arg("scamcheck", padded_secret)
        reply = safety_tools.scamcheck_reply(bounded)
        self.assertIn("STOP", reply.upper())
        self.assertNotIn("abandon ability able", reply)

    # --- Finding #2 [MEDIUM]: enqueue() redacts secrets in queue.jsonl ---
    def test_f2_enqueue_redacts_secrets_on_disk(self):
        orig_q = bot.QUEUE_PATH
        with tempfile.TemporaryDirectory() as td:
            qpath = Path(td) / "queue.jsonl"
            bot.QUEUE_PATH = qpath
            try:
                msg = {
                    "message_id": 9991,
                    "date": 1797750000,
                    "from": {"id": 42, "username": "tester", "first_name": "Test"},
                    "text": f"help me {TEST_SEED_12}",
                    "reply_to_message": {
                        "message_id": 9990,
                        "from": {"id": 43, "username": "other", "first_name": "Other"},
                        "text": f"my keypair is {TEST_KEYPAIR_64}",
                    },
                }
                bot.enqueue(msg, "question")
                raw = qpath.read_text(encoding="utf-8")
                self.assertNotIn("abandon ability able", raw)
                self.assertNotIn(TEST_KEYPAIR_64, raw)
                rec = json.loads(raw.strip().splitlines()[-1])
                self.assertIn("redacted", rec["text"].lower())
                self.assertIn("redacted", (rec["reply_to"] or "").lower())
            finally:
                bot.QUEUE_PATH = orig_q

    # --- Finding #3 [MEDIUM]: Non-canonical IPv4 SSRF across all 6 validators ---
    def test_f3_ssrf_all_six_validators(self):
        validators = [
            ("phase11bc.rpc.check_url", p11_rpc.check_url, p11_rpc.RpcError),
            ("phase12a.rpc.check_url", p12a_rpc.check_url, p12a_rpc.RpcError),
            ("phase12b.net.check_url", p12b_net.check_url, p12b_net.HttpError),
            ("evm_safety_scanner.net.check_url", evm_net.check_url, evm_net.FetchError),
            ("phase13a.rpc.check_public_url", lambda u: p13a_rpc.check_public_url(u, resolve_dns=False), p13a_rpc.RpcError),
            ("market_safety_board.net._check_url", msb_net._check_url, msb_net.FetchError),
        ]
        for name, fn, exc_cls in validators:
            for bad in BAD_SSRF_URLS:
                with self.subTest(validator=name, url=bad):
                    with self.assertRaises(exc_cls):
                        fn(bad)
            for good in GOOD_PUBLIC_URLS:
                with self.subTest(validator=name, url=good):
                    fn(good)

    def test_f3_market_safety_board_redirect_guard(self):
        handler = msb_net._SafeRedirectHandler()
        for bad in ("https://127.0.0.1/secret", "https://0x7f000001/secret", "https://127.1/secret", "http://example.com/"):
            with self.subTest(redirect_target=bad):
                with self.assertRaises(msb_net.FetchError):
                    handler.redirect_request(None, None, 302, "Found", {}, bad)

    # --- Finding #4 [LOW]: /admincheck reply length cap <= 3,900 chars ---
    def test_f4_admincheck_4000_char_reply_capped(self):
        long_input = "CostcoCatSupport " * 250  # 4,250 chars
        reply = safety_tools.admincheck_reply(long_input)
        self.assertLessEqual(len(reply), 3900, f"/admincheck reply too long: {len(reply)}")
        reply2 = p12a_admin.admincheck_reply("/admincheck " + "A" * 4000)
        self.assertLessEqual(len(reply2), 3900, f"p12a admincheck reply too long: {len(reply2)}")

    # --- Finding #5 [LOW]: /sweeper EIP-7702 regex case-insensitivity ---
    def test_f5_sweeper_uppercase_eip7702_designator(self):
        delegate_hex = "5A7FC11397E9A8AD41BF10BF13F22B0A63F96F6D"
        for prefix in ("0xef0100", "0xEF0100", "0XEF0100", "0xEf0100"):
            kind, delegate, nbytes = p12b_sweeper.classify_code(prefix + delegate_hex)
            self.assertEqual(kind, "delegated", f"Failed for prefix {prefix}")
            self.assertEqual(delegate.lower(), "0x" + delegate_hex.lower())
            self.assertEqual(nbytes, 23)

    # --- Finding #6 [LOW]: test_phase9a_tools.py repo-relative mini-app path ---
    def test_f6_phase9a_repo_relative_path_intact(self):
        src = (HERE / "test_phase9a_tools.py").read_text(encoding="utf-8")
        self.assertNotIn('Path("/workspace/website/mini_app")', src)


class TestPhase13BMeetWiring(unittest.TestCase):
    def test_lookalike_v2_catches_meeting_brands(self):
        fakes = [
            "https://zoom-meeting-update.com/join",
            "https://zoomus-meeting.live/call",
            "https://teams-meet-update.com/auth",
            "https://calendly-call.io/schedule",
        ]
        for url in fakes:
            with self.subTest(url=url):
                r = lookalike_v2.lookalike_v2(url)
                self.assertTrue(r.get("lookalike") or r.get("level") == "high", f"Expected lookalike for {url}, got {r}")

        officials = [
            "https://zoom.us/j/1234567890",
            "https://meet.google.com/abc-defg-hij",
            "https://teams.microsoft.com/l/meetup-join/123",
            "https://calendly.com/alice/30min",
        ]
        for url in officials:
            with self.subTest(url=url):
                r = lookalike_v2.lookalike_v2(url)
                self.assertTrue(r.get("official"), f"Expected official for {url}, got {r}")
                self.assertFalse(r.get("lookalike"), f"Official {url} should not be flagged lookalike: {r}")

    def test_meet_reply_fake_and_official_and_secret(self):
        r_fake = safety_tools.meet_reply("https://zoom-meeting-update.com/sdk.exe", rdap_fetcher=_no_rdap)
        self.assertLessEqual(len(r_fake), 3900)
        self.assertTrue(any(w in r_fake.lower() for w in ("danger", "high", "fake", "look-alike", "risk")), r_fake)

        r_ok = safety_tools.meet_reply("https://zoom.us/j/123456789", rdap_fetcher=_no_rdap)
        self.assertLessEqual(len(r_ok), 3900)
        self.assertIn("zoom", r_ok.lower())

        r_empty = safety_tools.meet_reply("", rdap_fetcher=_no_rdap)
        self.assertIn("/meet", r_empty.lower())

        r_secret = safety_tools.meet_reply(TEST_SEED_12, rdap_fetcher=_no_rdap)
        self.assertIn("STOP", r_secret.upper())
        self.assertNotIn("abandon ability able", r_secret)

        # Oversized secret is never truncated by phase13b_bound_arg
        big_secret = ("x" * 4500) + " " + TEST_SEED_12
        bounded = safety_tools.phase13b_bound_arg("meet", big_secret)
        self.assertIn(TEST_SEED_12, bounded)

    def test_bot_features_watchbot_config_wiring(self):
        self.assertIsNotNone(bot.CMD_SHAPE.match("/meet https://zoom-meeting-update.com"))
        self.assertIsNotNone(bot.CMD_SHAPE.match("/meet Join my call at https://zoomus-meeting.live please"))
        self.assertIn("meet", features.NET_CMDS)
        self.assertIn("meet", features.TOOL_CMDS)
        fsrc = (HERE / "features.py").read_text(encoding="utf-8")
        self.assertTrue('"nftcheck", "meet") and _outside_scans' in fsrc or '"nftcheck", "meet", "repocheck", "locks", "hlwallet", "copytrap", "polycheck") and _outside_scans' in fsrc or '"hlwallet", "copytrap", "polycheck", "airdrop", "bridge") and _outside_scans' in fsrc)
        self.assertIn("/meet", watch_bot.USAGE)
        cfg = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
        self.assertIn("/meet", cfg["text"]["help"])

    def test_phase9a_log_redaction_for_meet(self):
        red = phase9a_tools.redact_secrets_for_log(f"/meet {TEST_SEED_12}")
        self.assertNotIn("abandon ability able", red)
        self.assertIn("redacted", red.lower())
        long_line = "/meet " + ("a" * 350)
        red_long = phase9a_tools.redact_secrets_for_log(long_line)
        self.assertIn("truncated", red_long)
        self.assertLess(len(red_long), 260)

    def test_watch_bot_safe_text_preserves_meet_reply(self):
        r_fake = safety_tools.meet_reply("https://zoom-meeting-update.com/sdk.exe", rdap_fetcher=_no_rdap)
        filtered = watch_bot.safe_text(r_fake)
        self.assertIn("zoom", filtered.lower(), f"watch_bot.safe_text clobbered /meet reply: {filtered}")


if __name__ == "__main__":
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()
    suite.addTests(loader.loadTestsFromTestCase(TestKepler2Phase12Fixes))
    suite.addTests(loader.loadTestsFromTestCase(TestPhase13BMeetWiring))
    # Also include phase13b_meet standalone tests
    suite.addTests(loader.discover(str(HERE / "phase13b_meet" / "tests"), pattern="test_*.py"))
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    fails = len(result.failures) + len(result.errors)
    passed = result.testsRun - fails
    print(f"Phase 13B tests: {passed}/{result.testsRun} passed  FAILS: {fails}")
    sys.exit(0 if result.wasSuccessful() else 1)
