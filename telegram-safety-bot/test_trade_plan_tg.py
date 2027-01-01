#!/usr/bin/env python3
"""Trade Plan (/tradeplan) tests. Offline."""
import os
import tempfile
_BW = tempfile.mkdtemp(prefix="bwtest_")
os.environ["BAG_WATCH_DB"] = os.path.join(_BW, "bw.sqlite")
os.environ["TRADE_PLAN_PATH"] = os.path.join(_BW, "trade_plan.json")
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
import trade_plan_tg as C  # noqa: E402

_TEST_DIR = tempfile.mkdtemp(prefix="portfolio_mix_")
atexit.register(shutil.rmtree, _TEST_DIR, True)
atexit.register(shutil.rmtree, _BW, True)
for _name in ("RECENT_PATH", "MOD_PATH", "LOG_PATH", "STATE_PATH", "LOCK_PATH", "QUEUE_PATH", "LADDER_PATH"):
    setattr(bot, _name, os.path.join(_TEST_DIR, os.path.basename(getattr(bot, _name))))
import features  # noqa: E402
features.POINTS_PATH = os.path.join(_TEST_DIR, "points.json")
C.STORE_PATH = os.environ["TRADE_PLAN_PATH"]


def fake_prices(ids):
    from decimal import Decimal
    prices = {"bitcoin": Decimal("50000"), "ethereum": Decimal("2000"), "solana": Decimal("100")}
    return {i: prices[i] for i in ids if i in prices}


C.fetch_prices = fake_prices
_uid = [999000]


def send_msg(text, private=False, privileged=False, user_id=None):
    _uid[0] += 1
    uid = user_id or _uid[0]
    sent = []
    m = {"message_id": _uid[0], "from": {"id": uid, "first_name": "t"},
         "chat": {"id": uid if private else bot.CHAT_ID, "type": "private" if private else "supergroup"},
         "text": text, "date": int(time.time())}
    if text.startswith("/"):
        m["entities"] = [{"type": "bot_command", "offset": 0, "length": len(text.split()[0])}]
    with mock.patch.object(bot, "is_privileged", return_value=privileged), \
            mock.patch.object(bot, "send", side_effect=lambda t_, why, **k: sent.append((why, t_)) or {"ok": True}), \
            mock.patch.object(bot, "act", side_effect=lambda meth, why, **k: {"ok": True}), \
            mock.patch.object(bot, "api", side_effect=lambda meth, *a, **k: {"ok": True, "result": {}}):
        bot.process({}, {"update_id": _uid[0], "message": m})
        deadline = time.time() + 8
        while time.time() < deadline and not sent:
            time.sleep(0.05)
        time.sleep(0.3)
    return sent


class Unit(unittest.TestCase):
    def setUp(self):
        try:
            os.remove(C.STORE_PATH)
        except FileNotFoundError:
            pass

    def test_usage_when_empty(self):
        self.assertIn("/tradeplan set btc 45000 42000 52000", C.apply_command(11, ""))

    def test_between_entry_and_target(self):
        self.assertIn("Saved the BTC trade plan", C.apply_command(11, "set btc 45000 42000 52000"))
        text = C.apply_command(11, "")
        self.assertIn("Live price $50,000.00", text)
        self.assertIn("between the entry and the target", text)

    def test_below_stop(self):
        C.apply_command(11, "set eth 3000 2500 4000")
        self.assertIn("at or below the stop", C.apply_command(11, ""))

    def test_above_target(self):
        C.apply_command(11, "set sol 50 40 80")
        self.assertIn("at or above the target", C.apply_command(11, ""))

    def test_bad_order_rejected(self):
        self.assertIn("stop must be below", C.apply_command(11, "set btc 45000 46000 52000"))
        self.assertEqual(C._user_rows(11), [])

    def test_comma_decimal(self):
        C.apply_command(11, "set sol 1,5 1 2")
        self.assertIn("entry $1.50", C.apply_command(11, ""))

    def test_update_plan(self):
        C.apply_command(11, "set btc 45000 42000 52000")
        self.assertIn("Updated", C.apply_command(11, "set btc 46000 42000 52000"))
        self.assertEqual(len(C._user_rows(11)), 1)

    def test_users_are_separate(self):
        C.apply_command(11, "set sol 50 40 80")
        self.assertNotIn("SOL", C.apply_command(12, ""))

    def test_remove_and_clear(self):
        C.apply_command(11, "set sol 50 40 80")
        self.assertIn("Removed", C.apply_command(11, "remove sol"))
        C.apply_command(11, "set sol 50 40 80")
        self.assertIn("cleared", C.apply_command(11, "clear confirm"))

    def test_redaction_only_own_command(self):
        self.assertIsNone(C.redact_for_log("hello everyone"))
        self.assertIsNone(C.redact_for_log("/selljournal add btc 1 2"))
        self.assertEqual(C.redact_for_log("/tradeplan set btc 1 2 3"), "/tradeplan [input not logged]")

    def test_mode_public(self):
        # KEP-553 Dec 30 2026: opened to everyone after the fresh-eyes review fixes passed.
        self.assertEqual(C.mode(), "public")


class Integration(unittest.TestCase):
    def setUp(self):
        C.COOL.clear()
        try:
            os.remove(C.STORE_PATH)
        except FileNotFoundError:
            pass

    def test_admin_command_answers(self):
        sent = send_msg("/tradeplan", privileged=True, private=True)
        self.assertTrue(any("Trade Plan" in t for _, t in sent), sent)

    def test_non_admin_gets_answer_in_public_mode(self):
        # KEP-553 Dec 30 2026: public, so a non-admin gets the tool in a private chat.
        sent = send_msg("/tradeplan", private=True)
        self.assertTrue(any("Trade Plan" in t for _, t in sent), sent)

    def test_admin_can_save(self):
        sent = send_msg("/tradeplan set btc 45000 42000 52000", privileged=True, private=True, user_id=77)
        self.assertTrue(any("Saved the BTC trade plan" in t for _, t in sent), sent)

    def test_menu_button_public_for_everyone(self):
        # KEP-553 Dec 30 2026: public, so the button shows once for every viewer, in the "Your Wallet & Bags" section.
        import free_tools_menu as M
        self.assertEqual(C.mode(), "public")
        for v in ({"private": False, "admin": True}, {"private": True, "admin": False}, {"private": False, "admin": False}, {"private": True, "admin": True}):
            groups = M.grouped(v)
            texts = [b.get("text") for _c, _l, btns in groups for b in btns if b.get("callback_data") == "tradeplan:open"]
            self.assertEqual(texts, ["\U0001F5FA\uFE0F Trade Plan"], (v, texts))
            self.assertTrue(any(cid == "wallet" and any(b.get("callback_data") == "tradeplan:open" for b in btns) for cid, _l, btns in groups), v)


if __name__ == "__main__":
    unittest.main(verbosity=2)
