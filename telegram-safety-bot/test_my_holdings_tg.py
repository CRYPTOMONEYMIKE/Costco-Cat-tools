#!/usr/bin/env python3
"""Saved Holdings (/myholdings) tests. Offline except live CoinGecko when available."""
import os
import tempfile
_BW = tempfile.mkdtemp(prefix="bwtest_")
os.environ["BAG_WATCH_DB"] = os.path.join(_BW, "bw.sqlite")
os.environ["MY_HOLDINGS_PATH"] = os.path.join(_BW, "my_holdings.json")
import sys
import time
import unittest
from unittest import mock

os.environ.pop("TELEGRAM_BOT_TOKEN", None)
os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.chdir(HERE)
import bot  # noqa: E402
import atexit, shutil  # noqa: E402
import my_holdings_tg as C  # noqa: E402

_TEST_DIR = tempfile.mkdtemp(prefix="my_holdings_")
atexit.register(shutil.rmtree, _TEST_DIR, True)
atexit.register(shutil.rmtree, _BW, True)
for _name in ("RECENT_PATH", "MOD_PATH", "LOG_PATH", "STATE_PATH", "LOCK_PATH", "QUEUE_PATH", "LADDER_PATH"):
    setattr(bot, _name, os.path.join(_TEST_DIR, os.path.basename(getattr(bot, _name))))
import features  # noqa: E402
features.POINTS_PATH = os.path.join(_TEST_DIR, "points.json")
C.STORE_PATH = os.environ["MY_HOLDINGS_PATH"]

def fake_prices(ids):
    from decimal import Decimal
    prices = {"bitcoin": Decimal("48000"), "ethereum": Decimal("1500"), "solana": Decimal("60")}
    return {i: prices[i] for i in ids if i in prices}

C.fetch_prices = fake_prices

_uid = [995000]


def send_msg(text, private=False, privileged=False, user_id=None):
    _uid[0] += 1
    uid = user_id or _uid[0]
    acts, sent, logs = [], [], []
    m = {"message_id": _uid[0], "from": {"id": uid, "first_name": "t"},
         "chat": {"id": uid if private else bot.CHAT_ID, "type": "private" if private else "supergroup"},
         "text": text, "date": int(time.time())}
    if text.startswith("/"):
        m["entities"] = [{"type": "bot_command", "offset": 0, "length": len(text.split()[0])}]
    real_log = bot.log
    def _log(action, **kw):
        logs.append((action, kw))
        return real_log(action, **kw)
    with mock.patch.object(bot, "is_privileged", return_value=privileged), \
            mock.patch.object(bot, "send", side_effect=lambda t_, why, **k: sent.append((why, t_)) or {"ok": True}), \
            mock.patch.object(bot, "act", side_effect=lambda meth, why, **k: acts.append((meth, why)) or {"ok": True}), \
            mock.patch.object(bot, "api", side_effect=lambda meth, *a, **k: acts.append((meth, "api")) or {"ok": True, "result": {}}), \
            mock.patch.object(bot, "log", side_effect=_log):
        bot.process({}, {"update_id": _uid[0], "message": m})
        deadline = time.time() + 8
        while time.time() < deadline and not sent:
            time.sleep(0.05)
        time.sleep(0.3)
    return acts, sent, logs


class Unit(unittest.TestCase):
    def setUp(self):
        try:
            os.remove(C.STORE_PATH)
        except FileNotFoundError:
            pass

    def test_usage_when_empty(self):
        self.assertIn("My Holdings", C.apply_command(11, ""))

    def test_add_comma_decimal_and_live_value(self):
        self.assertIn("Saved 0.5 BTC", C.apply_command(11, "add btc 0,5"))
        text = C.apply_command(11, "")
        self.assertIn("BTC", text)
        self.assertIn("Total live value", text)

    def test_users_are_separate(self):
        C.apply_command(11, "add eth 2")
        self.assertNotIn("ETH", C.apply_command(12, ""))

    def test_update_remove_clear(self):
        C.apply_command(11, "add sol 1")
        self.assertIn("Updated", C.apply_command(11, "add sol 3"))
        self.assertIn("SOL (solana): 3", C.apply_command(11, ""))
        self.assertIn("Removed", C.apply_command(11, "remove sol"))
        C.apply_command(11, "add sol 1")
        self.assertIn("cleared", C.apply_command(11, "clear"))
        self.assertIn("/myholdings add", C.apply_command(11, ""))

    def test_bad_amount(self):
        self.assertIn("amount", C.apply_command(11, "add btc -1").lower())
        self.assertIn("couldn't read", C.apply_command(11, "add btc 1,23,456"))

    def test_redaction_only_own_command(self):
        import guided_tools
        self.assertIsNone(C.redact_for_log("hello everyone"))
        self.assertEqual(C.redact_for_log("/myholdings add btc 1"), "/myholdings [input not logged]")
        self.assertNotEqual(guided_tools.redact_for_log("hello everyone"), "/myholdings [input not logged]")

    def test_mode_admins(self):
        self.assertIn(C.mode(), ("admins", "public"))  # admins until review fixes, public after
        self.assertFalse(C.mod_input_ok("add btc 1"))


class Integration(unittest.TestCase):
    def setUp(self):
        C.COOL.clear()
        try:
            os.remove(C.STORE_PATH)
        except FileNotFoundError:
            pass

    def test_admin_command_answers(self):
        acts, sent, logs = send_msg("/myholdings", privileged=True, private=True)
        self.assertTrue(any("My Holdings" in t for _, t in sent), sent)

    def test_non_admin_gets_nothing_in_admins_mode(self):
        if C.mode() != "admins":
            self.skipTest("tool is public now")
        acts, sent, logs = send_msg("/myholdings", private=True)
        self.assertFalse(any("My Holdings" in t for _, t in sent), sent)

    def test_admin_can_save(self):
        acts, sent, logs = send_msg("/myholdings add btc 0.25", privileged=True, private=True, user_id=77)
        self.assertTrue(any("Saved" in t and "BTC" in t for _, t in sent), sent)
        acts, sent, logs = send_msg("/myholdings", privileged=True, private=True, user_id=77)
        self.assertTrue(any("BTC" in t and "Total live value" in t for _, t in sent), sent)

    def test_menu_button_admins_only(self):
        import free_tools_menu as M
        if C.mode() != "admins":
            self.skipTest("tool is public now")
        self.assertIn(C.mode(), ("admins", "public"))  # admins until review fixes, public after
        for v in ({"private": False, "admin": True}, {"private": True, "admin": False}, {"private": False, "admin": False}):
            self.assertNotIn("myholdings:open", [b.get("callback_data") for _c, _l, btns in M.grouped(v) for b in btns], v)
        texts = [b.get("text") for _c, _l, btns in M.grouped({"private": True, "admin": True}) for b in btns
                 if b.get("callback_data") == "myholdings:open"]
        self.assertEqual(texts, ["\U0001F4BC My Holdings"], texts)


if __name__ == "__main__":
    unittest.main(verbosity=2)
