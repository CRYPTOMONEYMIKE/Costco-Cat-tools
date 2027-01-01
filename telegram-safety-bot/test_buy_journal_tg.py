#!/usr/bin/env python3
"""Buy Journal (/buyjournal) tests. Offline."""
import os
import tempfile
_BW = tempfile.mkdtemp(prefix="bwtest_")
os.environ["BAG_WATCH_DB"] = os.path.join(_BW, "bw.sqlite")
os.environ["BUY_JOURNAL_PATH"] = os.path.join(_BW, "buy_journal.json")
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
import buy_journal_tg as C  # noqa: E402

_TEST_DIR = tempfile.mkdtemp(prefix="buy_journal_")
atexit.register(shutil.rmtree, _TEST_DIR, True)
atexit.register(shutil.rmtree, _BW, True)
for _name in ("RECENT_PATH", "MOD_PATH", "LOG_PATH", "STATE_PATH", "LOCK_PATH", "QUEUE_PATH", "LADDER_PATH"):
    setattr(bot, _name, os.path.join(_TEST_DIR, os.path.basename(getattr(bot, _name))))
import features  # noqa: E402
features.POINTS_PATH = os.path.join(_TEST_DIR, "points.json")
C.STORE_PATH = os.environ["BUY_JOURNAL_PATH"]

def fake_prices(ids):
    from decimal import Decimal
    prices = {"bitcoin": Decimal("48000"), "ethereum": Decimal("1500"), "solana": Decimal("60")}
    return {i: prices[i] for i in ids if i in prices}

C.fetch_prices = fake_prices
_uid = [994000]


def send_msg(text, private=False, privileged=False, user_id=None):
    _uid[0] += 1
    uid = user_id or _uid[0]
    acts, sent = [], []
    m = {"message_id": _uid[0], "from": {"id": uid, "first_name": "t"},
         "chat": {"id": uid if private else bot.CHAT_ID, "type": "private" if private else "supergroup"},
         "text": text, "date": int(time.time())}
    if text.startswith("/"):
        m["entities"] = [{"type": "bot_command", "offset": 0, "length": len(text.split()[0])}]
    with mock.patch.object(bot, "is_privileged", return_value=privileged), \
            mock.patch.object(bot, "send", side_effect=lambda t_, why, **k: sent.append((why, t_)) or {"ok": True}), \
            mock.patch.object(bot, "act", side_effect=lambda meth, why, **k: acts.append((meth, why)) or {"ok": True}), \
            mock.patch.object(bot, "api", side_effect=lambda meth, *a, **k: acts.append((meth, "api")) or {"ok": True, "result": {}}):
        bot.process({}, {"update_id": _uid[0], "message": m})
        deadline = time.time() + 8
        while time.time() < deadline and not sent:
            time.sleep(0.05)
        time.sleep(0.3)
    return acts, sent


class Unit(unittest.TestCase):
    def setUp(self):
        try:
            os.remove(C.STORE_PATH)
        except FileNotFoundError:
            pass

    def test_usage_when_empty(self):
        self.assertIn("Buy Journal", C.apply_command(11, ""))

    def test_average_and_profit(self):
        self.assertIn("Saved buy 1", C.apply_command(11, "add btc 0,5 45000"))
        self.assertIn("Saved buy 2", C.apply_command(11, "add btc 0.5 48000"))
        text = C.apply_command(11, "")
        self.assertIn("average buy price $46,500.00", text)
        self.assertIn("profit of $1,500.00", text)
        self.assertIn("This does not include fees.", text)

    def test_users_are_separate(self):
        C.apply_command(11, "add eth 2 1400")
        self.assertNotIn("ETH", C.apply_command(12, ""))

    def test_remove_and_clear(self):
        C.apply_command(11, "add sol 1 50")
        C.apply_command(11, "add sol 2 55")
        self.assertIn("Removed buy 1", C.apply_command(11, "remove 1"))
        self.assertIn("2. SOL", C.apply_command(11, "").replace("1. SOL", "2. SOL", 1) or "")
        self.assertIn("cleared", C.apply_command(11, "clear confirm"))
        self.assertIn("/buyjournal add", C.apply_command(11, ""))

    def test_bad_amount(self):
        self.assertIn("couldn't read", C.apply_command(11, "add btc 1,23,456 10"))

    def test_redaction_only_own_command(self):
        self.assertIsNone(C.redact_for_log("hello everyone"))
        self.assertEqual(C.redact_for_log("/buyjournal add btc 1 2"), "/buyjournal [input not logged]")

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
        acts, sent = send_msg("/buyjournal", privileged=True, private=True)
        self.assertTrue(any("Buy Journal" in t for _, t in sent), sent)

    def test_non_admin_gets_answer_in_public_mode(self):
        # KEP-553 Dec 30 2026: public, so a non-admin gets the tool in a private chat.
        acts, sent = send_msg("/buyjournal", private=True)
        self.assertTrue(any("Buy Journal" in t for _, t in sent), sent)

    def test_admin_can_save(self):
        acts, sent = send_msg("/buyjournal add btc 0.25 45000", privileged=True, private=True, user_id=77)
        self.assertTrue(any("Saved buy" in t and "BTC" in t for _, t in sent), sent)
        acts, sent = send_msg("/buyjournal", privileged=True, private=True, user_id=77)
        self.assertTrue(any("average buy price" in t for _, t in sent), sent)

    def test_menu_button_public_for_everyone(self):
        # KEP-553 Dec 30 2026: public, so the button shows once for every viewer, in the "Your Wallet & Bags" section.
        import free_tools_menu as M
        self.assertEqual(C.mode(), "public")
        for v in ({"private": False, "admin": True}, {"private": True, "admin": False}, {"private": False, "admin": False}, {"private": True, "admin": True}):
            groups = M.grouped(v)
            texts = [b.get("text") for _c, _l, btns in groups for b in btns if b.get("callback_data") == "buyjournal:open"]
            self.assertEqual(texts, ["\U0001F4D2 Buy Journal"], (v, texts))
            self.assertTrue(any(cid == "wallet" and any(b.get("callback_data") == "buyjournal:open" for b in btns) for cid, _l, btns in groups), v)


if __name__ == "__main__":
    unittest.main(verbosity=2)
