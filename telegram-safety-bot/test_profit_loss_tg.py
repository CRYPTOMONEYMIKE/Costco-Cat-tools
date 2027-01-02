#!/usr/bin/env python3
"""Profit or Loss Check (/profitloss) tests. Offline, dry-run, temp state, no network."""
import os
import tempfile
_BW = tempfile.mkdtemp(prefix="bwtest_")
os.environ["BAG_WATCH_DB"] = os.path.join(_BW, "bw.sqlite")
import sys
import time
import unittest
from unittest import mock

os.environ.pop("TELEGRAM_BOT_TOKEN", None)
os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.chdir(HERE)
import requests  # noqa: E402


def _blocked(*a, **k):
    raise RuntimeError("network blocked in test")


requests.sessions.Session.request = _blocked
import urllib.request  # noqa: E402
urllib.request.urlopen = _blocked
import bot  # noqa: E402
import atexit  # noqa: E402
import shutil  # noqa: E402
import profit_loss_tg as C  # noqa: E402

_TEST_DIR = tempfile.mkdtemp(prefix="profit_loss_")
atexit.register(shutil.rmtree, _TEST_DIR, True)
atexit.register(shutil.rmtree, _BW, True)
for _name in ("RECENT_PATH", "MOD_PATH", "LOG_PATH", "STATE_PATH", "LOCK_PATH", "QUEUE_PATH", "LADDER_PATH"):
    if not hasattr(bot, _name):
        raise SystemExit("test setup: bot.%s is missing, refusing to run against live files" % _name)
    setattr(bot, _name, os.path.join(_TEST_DIR, os.path.basename(getattr(bot, _name))))
import features  # noqa: E402
features.POINTS_PATH = os.path.join(_TEST_DIR, "points.json")

C.SYNC = True






class Unit(unittest.TestCase):
    def setUp(self):
        C.COOL.clear()

    def test_usage_when_empty(self):
        self.assertIn("buy price", C.answer(""))

    def test_loss(self):
        t = C.answer("150 0.002 0.0015")
        for bit in ("Cost: $0.3", "Value now: $0.225", "loss of $0.075", "-25.00%"):
            self.assertIn(bit, t)

    def test_profit(self):
        t = C.answer("10 2 3")
        self.assertIn("profit of $10", t)
        self.assertIn("+50.00%", t)

    def test_bad_input(self):
        self.assertIn("three numbers", C.answer("150 0.002"))
        self.assertIn("numbers only", C.answer("abc 1 2"))
        self.assertIn("more than 0", C.answer("0 1 2"))

    def test_live_mode_admins_and_never_exempt(self):
        self.assertIn(C.mode(), ("admins", "public"))  # admins until review fixes, public after
        self.assertFalse(C.MOD_EXEMPT)
        self.assertFalse(C.mod_input_ok("1 2"))


_uid = [996000]


def send_msg(text, private=False, privileged=False):
    _uid[0] += 1
    uid = _uid[0]
    acts, sent = [], []
    m = {"message_id": uid, "from": {"id": uid, "first_name": "t"},
         "chat": {"id": uid if private else bot.CHAT_ID, "type": "private" if private else "supergroup"},
         "text": text, "date": int(time.time())}
    if text.startswith("/"):
        m["entities"] = [{"type": "bot_command", "offset": 0, "length": len(text.split()[0])}]
    with mock.patch.object(bot, "is_privileged", return_value=privileged), \
            mock.patch.object(bot, "send", side_effect=lambda t_, why, **k: sent.append((why, t_)) or {"ok": True}), \
            mock.patch.object(bot, "act", side_effect=lambda meth, why, **k: acts.append((meth, why)) or {"ok": True}), \
            mock.patch.object(bot, "api", side_effect=lambda meth, *a, **k: acts.append((meth, "api")) or {"ok": True, "result": {}}):
        bot.process({}, {"update_id": uid, "message": m})
    return acts, sent


class Integration(unittest.TestCase):
    def setUp(self):
        C.COOL.clear()

    def test_admin_command_answers(self):
        acts, sent = send_msg("/profitloss 150 0.002 0.0015", privileged=True, private=True)
        self.assertTrue(any("Profit or Loss Check" in t for _, t in sent), sent)

    def test_non_admin_gets_nothing_in_admins_mode(self):
        if C.mode() != "admins":
            self.skipTest("tool is public now")
        acts, sent = send_msg("/profitloss 150 0.002 0.0015", private=True)
        self.assertFalse(any("Profit or Loss Check" in t for _, t in sent), sent)

    def test_pasted_secret_deleted_not_echoed(self):
        seed = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
        for priv in (True, False):
            acts, sent = send_msg("/profitloss " + seed, privileged=priv, private=True)
            self.assertTrue(any("STOP" in t for _, t in sent), (priv, sent))
            self.assertFalse(any("abandon" in t for _, t in sent), sent)

    def test_menu_button_admins_only(self):
        import free_tools_menu as M
        if C.mode() != "admins":
            self.skipTest("tool is public now")
        self.assertIn(C.mode(), ("admins", "public"))  # admins until review fixes, public after
        for v in ({"private": False, "admin": True}, {"private": True, "admin": False}, {"private": False, "admin": False}):
            self.assertNotIn("profitloss:open", [b.get("callback_data") for _c, _l, btns in M.grouped(v) for b in btns], v)
        texts = [b.get("text") for _c, _l, btns in M.grouped({"private": True, "admin": True}) for b in btns
                 if b.get("callback_data") == "profitloss:open"]
        self.assertEqual(texts, ["\U0001F4B5 Profit or Loss Check"], texts)


if __name__ == "__main__":
    unittest.main(verbosity=2)
