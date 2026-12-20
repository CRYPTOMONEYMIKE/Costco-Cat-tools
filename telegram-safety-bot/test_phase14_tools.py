#!/usr/bin/env python3
"""Phase 13C (/repocheck, /locks) + Phase 14A (/hlwallet, /copytrap, /polycheck)
wiring and integration test suite.

Covers:
  - safety_tools reply dispatchers, secret-paste Stop! with zero echo (even on padded inputs),
    and safe argument bounding
  - features.py NET_CMDS, TOOL_CMDS, Contract Scans routing & outside-scans redirect
  - watch_bot.py DM routing + USAGE (/help, /tools)
  - bot.py CMD_SHAPE regex
  - phase9a_tools.py log redaction (zero echo of secrets)
  - config.json /help text
  - Packaged Phase 13C (test_phase13c) and Phase 14A (test_phase14a) unit test suites
"""

import json
import os
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import bot
import features
import phase9a_tools
import safety_tools
import watch_bot

ALL_5 = ("repocheck", "locks", "hlwallet", "copytrap", "polycheck")
P13C_CMDS = ("repocheck", "locks")
P14A_CMDS = ("hlwallet", "copytrap", "polycheck")

TEST_SEED_12 = "abandon ability able about above absent absorb abstract absurd abuse access accident"
TEST_HEX_KEY = "0x" + "ab" * 32
TEST_KEYPAIR_64 = "[" + ",".join(str((i * 7 + 3) % 256) for i in range(64)) + "]"


class _FakeBot:
    DRY_RUN = True
    CFG = {"warning_delete_after_seconds": 30, "chat_id": -1001234567890, "topics": {"scans": 77}}

    def __init__(self, in_scans=True, forum_on=True, privileged=False):
        self._in_scans = in_scans
        self._forum_on = forum_on
        self._privileged = privileged
        self.sent = []
        self.logs = []

    def sender(self, msg):
        u = msg.get("from") or {}
        return {"user_id": u.get("id", 0), "username": u.get("username", ""), "first_name": u.get("first_name", "")}

    def forum_on(self):
        return self._forum_on

    def in_scans(self, msg):
        return self._in_scans

    def is_privileged(self, msg):
        return self._privileged

    def topic_link(self, name):
        return "https://t.me/c/1234567890/77"

    def send(self, text, tag="", reply_to=None, chat_id=None, **kw):
        self.sent.append({"text": text, "tag": tag, "reply_to": reply_to, "chat_id": chat_id})
        return {"ok": True, "result": {"message_id": 1000 + len(self.sent)}}

    def schedule_delete(self, mid, secs):
        pass

    def log(self, ev, **kw):
        self.logs.append((ev, kw))

    def redact(self, s):
        return bot.redact(s)


class TestPhase14Wiring(unittest.TestCase):
    def test_net_and_tool_cmds(self):
        for cmd in ALL_5:
            self.assertIn(cmd, features.NET_CMDS, f"/{cmd} missing from features.NET_CMDS")
            self.assertIn(cmd, features.TOOL_CMDS, f"/{cmd} missing from features.TOOL_CMDS")

    def test_cmd_shape_matches_all_five(self):
        samples = [
            "/repocheck https://github.com/owner/repo",
            "/repocheck@CostcoCatBot npm:@solana/web3.js",
            "/locks JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN",
            "/locks@CostcoCatBot",
            "/hlwallet 0x1111111111111111111111111111111111111111",
            "/copytrap 11111111111111111111111111111111",
            "/polycheck https://polymarket.com/event/test-market",
            "/polycheck@CostcoCatBot test-market",
        ]
        for s in samples:
            self.assertIsNotNone(bot.CMD_SHAPE.match(s), f"CMD_SHAPE failed to match: {s}")

    def test_usage_and_config_help(self):
        cfg = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
        help_txt = cfg["text"]["help"]
        for cmd in ALL_5:
            self.assertIn(f"/{cmd}", watch_bot.USAGE, f"/{cmd} missing from watch_bot.USAGE")
            self.assertIn(f"/{cmd}", help_txt, f"/{cmd} missing from config.json text.help")

    def test_secret_paste_stop_zero_echo_all_five(self):
        for cmd in ALL_5:
            fn = getattr(safety_tools, f"{cmd}_reply")
            for secret in (TEST_SEED_12, TEST_HEX_KEY, TEST_KEYPAIR_64):
                reply = fn(secret)
                self.assertIn("STOP", reply.upper(), f"/{cmd} did not trigger STOP on secret")
                self.assertNotIn("abandon ability able", reply, f"/{cmd} echoed seed phrase")
                self.assertNotIn(TEST_HEX_KEY, reply, f"/{cmd} echoed hex key")
                self.assertNotIn(TEST_KEYPAIR_64, reply, f"/{cmd} echoed keypair")
                self.assertLessEqual(len(reply), 3900)

    def test_padded_secret_never_truncated_before_stop(self):
        pad = "normal benign filler text " * 200  # ~5,200 chars (> 4,000, > 2,000, > 400)
        for cmd in P13C_CMDS:
            padded = pad + TEST_SEED_12
            bounded = safety_tools.phase13c_bound_arg(cmd, padded)
            self.assertIn(TEST_SEED_12, bounded, f"phase13c_bound_arg truncated secret for /{cmd}")
            reply = getattr(safety_tools, f"{cmd}_reply")(bounded)
            self.assertIn("STOP", reply.upper())
            self.assertNotIn("abandon ability able", reply)
        for cmd in P14A_CMDS:
            padded = pad + TEST_SEED_12
            bounded = safety_tools.phase14a_bound_arg(cmd, padded)
            self.assertIn(TEST_SEED_12, bounded, f"phase14a_bound_arg truncated secret for /{cmd}")
            reply = getattr(safety_tools, f"{cmd}_reply")(bounded)
            self.assertIn("STOP", reply.upper())
            self.assertNotIn("abandon ability able", reply)

    def test_oversized_non_secret_bounded_safely(self):
        for cmd in ("locks", "hlwallet", "copytrap"):
            big = "x" * 600
            reply = getattr(safety_tools, f"{cmd}_reply")(big)
            self.assertIn("too long", reply.lower(), f"/{cmd} did not reject oversized non-secret cleanly")
            self.assertLessEqual(len(reply), 3900)

    def test_log_redaction_all_five(self):
        for cmd in ALL_5:
            for secret in (TEST_SEED_12, TEST_HEX_KEY, TEST_KEYPAIR_64):
                line = f"/{cmd} {secret}"
                red = phase9a_tools.redact_secrets_for_log(line)
                self.assertEqual(red, f"/{cmd} [redacted potential secret]", f"Log redaction mismatch for /{cmd}: {red!r}")
                self.assertNotIn("abandon ability able", red)
                self.assertNotIn(TEST_HEX_KEY, red)
                self.assertNotIn(TEST_KEYPAIR_64, red)

    def test_group_outside_scans_redirect_all_five(self):
        orig_bot = features.bot
        orig_cool = dict(features._redirect_tool_cool)
        try:
            fb = _FakeBot(in_scans=False, forum_on=True, privileged=False)
            features.bot = lambda: fb
            features._redirect_tool_cool.clear()
            for idx, cmd in enumerate(ALL_5, start=1):
                msg = {
                    "message_id": 500 + idx,
                    "from": {"id": 9000 + idx, "first_name": "Tester"},
                    "chat": {"id": -1001234567890, "type": "supergroup"},
                    "text": f"/{cmd}",
                }
                features.handle(cmd, "", msg)
            tags = [s["tag"] for s in fb.sent]
            for cmd in ALL_5:
                self.assertIn(f"tool_redirect:/{cmd}", tags, f"Missing outside-scans redirect for /{cmd}")
                matching = [s["text"] for s in fb.sent if s["tag"] == f"tool_redirect:/{cmd}"][0]
                self.assertIn("Contract Scans", matching)
                self.assertIn("No strike", matching)
        finally:
            features.bot = orig_bot
            features._redirect_tool_cool.clear()
            features._redirect_tool_cool.update(orig_cool)

    def test_group_in_scans_dispatch_all_five(self):
        orig_bot = features.bot
        orig_submit = features.submit
        try:
            fb = _FakeBot(in_scans=True, forum_on=True, privileged=False)
            features.bot = lambda: fb
            features.submit = lambda job, name="": job()
            for idx, cmd in enumerate(ALL_5, start=1):
                msg = {
                    "message_id": 600 + idx,
                    "from": {"id": 9100 + idx, "first_name": "Tester"},
                    "chat": {"id": -1001234567890, "type": "supergroup"},
                    "text": f"/{cmd}",
                }
                features.handle(cmd, "", msg)
            tags = [s["tag"] for s in fb.sent]
            for cmd in ALL_5:
                self.assertIn(f"command:/{cmd}", tags, f"Missing in-scans dispatch for /{cmd}")
        finally:
            features.bot = orig_bot
            features.submit = orig_submit

    def test_dm_routing_all_five(self):
        orig_rate = watch_bot._rate_ok
        orig_mark = watch_bot.mark_dm
        try:
            fb = _FakeBot(in_scans=False, forum_on=False)
            watch_bot._rate_ok = lambda uid, lim=5: True
            watch_bot.mark_dm = lambda uid, flag=True: None
            for idx, cmd in enumerate(ALL_5, start=1):
                msg = {
                    "message_id": 700 + idx,
                    "from": {"id": 9200 + idx, "first_name": "DMTester"},
                    "chat": {"id": 9200 + idx, "type": "private"},
                    "text": f"/{cmd}",
                }
                handled = watch_bot.handle_private(fb, msg)
                self.assertTrue(handled, f"watch_bot.handle_private returned False for /{cmd}")
            tags = [s["tag"] for s in fb.sent]
            for cmd in ALL_5:
                self.assertIn(f"private:/{cmd}", tags, f"Missing DM dispatch for /{cmd}")
        finally:
            watch_bot._rate_ok = orig_rate
            watch_bot.mark_dm = orig_mark

if __name__ == "__main__":
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()
    suite.addTests(loader.loadTestsFromTestCase(TestPhase14Wiring))
    suite.addTests(loader.discover(str(HERE / "phase13c" / "tests"), pattern="test_*.py", top_level_dir=str(HERE)))
    suite.addTests(loader.discover(str(HERE / "phase14a" / "tests"), pattern="test_*.py", top_level_dir=str(HERE)))
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    fails = len(result.failures) + len(result.errors)
    passed = result.testsRun - fails
    print(f"Phase 14 tests: {passed}/{result.testsRun} passed  FAILS: {fails}")
    sys.exit(0 if result.wasSuccessful() else 1)
