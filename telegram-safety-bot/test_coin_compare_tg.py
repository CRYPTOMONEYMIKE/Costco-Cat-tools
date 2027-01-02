#!/usr/bin/env python3
"""Coin Compare (/coincompare) tests. Offline."""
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
import bot  # noqa: E402
import atexit, shutil  # noqa: E402
import coin_compare_tg as C  # noqa: E402

_TEST_DIR = tempfile.mkdtemp(prefix="portfolio_mix_")
atexit.register(shutil.rmtree, _TEST_DIR, True)
atexit.register(shutil.rmtree, _BW, True)
for _name in ("RECENT_PATH", "MOD_PATH", "LOG_PATH", "STATE_PATH", "LOCK_PATH", "QUEUE_PATH", "LADDER_PATH"):
    setattr(bot, _name, os.path.join(_TEST_DIR, os.path.basename(getattr(bot, _name))))
import features  # noqa: E402
features.POINTS_PATH = os.path.join(_TEST_DIR, "points.json")


def fake_prices(ids):
    from decimal import Decimal
    prices = {"bitcoin": Decimal("50000"), "ethereum": Decimal("2000"), "solana": Decimal("100")}
    return {i: prices[i] for i in ids if i in prices}


def fake_prices(ids):
    from decimal import Decimal
    prices = {"bitcoin": Decimal("48000"), "ethereum": Decimal("1600"), "solana": Decimal("60")}
    return {i: prices[i] for i in ids if i in prices}


C.fetch_prices = fake_prices
_uid = [981000]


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


def fake_markets(ids):
    from decimal import Decimal
    data = {
        "bitcoin": {"price": Decimal("48000"), "change": Decimal("1.25"), "cap": Decimal("960000000000"), "volume": Decimal("22000000000")},
        "ethereum": {"price": Decimal("1600"), "change": Decimal("-2.5"), "cap": Decimal("190000000000"), "volume": Decimal("8000000000")},
    }
    return {i: data[i] for i in ids if i in data}


C.fetch_markets = fake_markets


class Unit(unittest.TestCase):
    def test_usage_when_empty(self):
        self.assertIn("/coincompare btc eth", C.apply_command(11, ""))

    def test_side_by_side(self):
        text = C.apply_command(11, "btc eth")
        self.assertIn("BTC vs ETH", text)
        self.assertIn("Price: $48,000.00 vs $1,600.00", text)
        self.assertIn("24-hour change: +1.25% vs -2.50%", text)
        self.assertIn("Market cap: $960.00 billion vs $190.00 billion", text)
        self.assertIn("1 BTC is worth about 30 ETH", text)

    def test_same_coin(self):
        self.assertIn("same coin", C.apply_command(11, "btc bitcoin"))

    def test_missing_data(self):
        old = C.fetch_markets
        C.fetch_markets = lambda ids: {}
        try:
            self.assertIn("unavailable", C.apply_command(11, "btc eth"))
        finally:
            C.fetch_markets = old

    def test_redaction_only_own_command(self):
        self.assertIsNone(C.redact_for_log("hello everyone"))
        self.assertIsNone(C.redact_for_log("/coinconvert 1 btc eth"))
        self.assertEqual(C.redact_for_log("/coincompare btc eth"), "/coincompare [input not logged]")

    def test_mode_public(self):
        # Dec 30 2026: Kepler #2 approved v2; Coin Converter and Coin Compare are public.
        self.assertEqual(C.mode(), "public")


class Integration(unittest.TestCase):
    def setUp(self):
        C.COOL.clear()

    def test_admin_command_answers(self):
        sent = send_msg("/coincompare btc eth", privileged=True, private=True)
        self.assertTrue(any("BTC vs ETH" in t for _, t in sent), sent)

    def test_open_shows_usage(self):
        sent = send_msg("/coincompare", privileged=True, private=True)
        self.assertTrue(any("Coin Compare" in t for _, t in sent), sent)

    def test_non_admin_can_use_in_public_mode(self):
        # Dec 30 2026: public, so a non-admin gets an answer in private and in the group.
        for private in (True, False):
            sent = send_msg("/coincompare btc eth", private=private)
            self.assertTrue(any("Coin Compare" in t for _, t in sent), (private, sent))

    def test_menu_button_shown_to_everyone_when_public(self):
        # Dec 30 2026: public, so every viewer sees the button exactly once.
        import free_tools_menu as M
        for v in ({"private": False, "admin": True}, {"private": True, "admin": False},
                  {"private": False, "admin": False}, {"private": True, "admin": True}):
            found = [b.get("callback_data") for _c, _l, btns in M.grouped(v) for b in btns]
            self.assertEqual(found.count("coincompare:open"), 1, v)
        texts = [b.get("text") for _c, _l, btns in M.grouped({"private": True, "admin": True}) for b in btns
                 if b.get("callback_data") == "coincompare:open"]
        self.assertEqual(texts, ["\U0001F50E Coin Compare"], texts)


if __name__ == "__main__":
    unittest.main(verbosity=2)
