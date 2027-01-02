#!/usr/bin/env python3
"""KEP-553: fixes from the fresh-eyes review of the 12 personal tools. Offline, dry-run, temp stores."""
import os
import tempfile
_BW = tempfile.mkdtemp(prefix="bwtest_")
os.environ["BAG_WATCH_DB"] = os.path.join(_BW, "bw.sqlite")
for _k, _f in (("ADDRESS_BOOK_PATH", "address_book.json"), ("BUY_JOURNAL_PATH", "buy_journal.json"),
               ("SELL_JOURNAL_PATH", "sell_journal.json"), ("PRICE_TARGETS_PATH", "price_targets.json"),
               ("MY_HOLDINGS_PATH", "my_holdings.json")):
    os.environ[_k] = os.path.join(_BW, _f)
import sys
import time
import unittest
from decimal import Decimal
from unittest import mock

os.environ.pop("TELEGRAM_BOT_TOKEN", None)
os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.chdir(HERE)
import bot  # noqa: E402
import atexit, shutil  # noqa: E402
import guided_tools  # noqa: E402
import address_book_tg as AB  # noqa: E402
import buy_journal_tg as BJ  # noqa: E402
import sell_journal_tg as SJ  # noqa: E402
import realized_gain_tg as RG  # noqa: E402
import price_targets_tg as PT  # noqa: E402
import savings_goal_tg as SG  # noqa: E402
import my_holdings_tg as MH  # noqa: E402

_TEST_DIR = tempfile.mkdtemp(prefix="kep553_")
atexit.register(shutil.rmtree, _TEST_DIR, True)
atexit.register(shutil.rmtree, _BW, True)
for _name in ("RECENT_PATH", "MOD_PATH", "LOG_PATH", "STATE_PATH", "LOCK_PATH", "QUEUE_PATH", "LADDER_PATH"):
    setattr(bot, _name, os.path.join(_TEST_DIR, os.path.basename(getattr(bot, _name))))
import features  # noqa: E402
features.POINTS_PATH = os.path.join(_TEST_DIR, "points.json")
AB.STORE_PATH = os.environ["ADDRESS_BOOK_PATH"]
BJ.STORE_PATH = os.environ["BUY_JOURNAL_PATH"]
SJ.STORE_PATH = os.environ["SELL_JOURNAL_PATH"]
PT.STORE_PATH = os.environ["PRICE_TARGETS_PATH"]
MH.STORE_PATH = os.environ["MY_HOLDINGS_PATH"]

BTC_ADDR = "1BoatSLRHtKNngkdXEeobR76b53LETtpyT"
_uid = [553000]


def group_msg(text, **extra):
    _uid[0] += 1
    m = {"message_id": _uid[0], "from": {"id": _uid[0], "first_name": "t", "username": "tt"},
         "chat": {"id": bot.CHAT_ID, "type": "supergroup"}, "text": text, "date": int(time.time())}
    if text.startswith("/"):
        m["entities"] = [{"type": "bot_command", "offset": 0, "length": len(text.split()[0])}]
    m.update(extra)
    return m


def send_group(text, mode="public", **extra):
    acts, sent, logs, markups = [], [], [], []
    m = group_msg(text, **extra)
    with mock.patch.object(bot, "is_privileged", return_value=False), \
            mock.patch.object(AB, "mode", return_value=mode), \
            mock.patch.object(bot, "send", side_effect=lambda t_, why, **k: sent.append((why, t_)) or {"ok": True}), \
            mock.patch.object(bot, "act", side_effect=lambda meth, why, **k: acts.append((meth, why)) or {"ok": True}), \
            mock.patch.object(bot, "api", side_effect=lambda meth, *a, **k: acts.append((meth, "api")) or {"ok": True, "result": {}}), \
            mock.patch.object(bot, "log", side_effect=lambda action, **kw: logs.append((action, kw))):
        bot.process({}, {"update_id": m["message_id"], "message": m})
    return acts, sent, logs, markups


class RealizedGainOversold(unittest.TestCase):
    """Medium 1: sold more than saved as buys -> coin left out of the total, clear note."""

    def setUp(self):
        for p in (BJ.STORE_PATH, SJ.STORE_PATH):
            try:
                os.remove(p)
            except FileNotFoundError:
                pass

    def test_oversold_coin_left_out_and_note(self):
        BJ.apply_command(21, "add btc 2 40000")
        SJ.apply_command(21, "add btc 3 45000")
        text = RG.show_realized(21)
        self.assertIn("Add your buys to see this gain", text)
        self.assertIn("left out of the total", text)
        self.assertNotIn("estimated gain", text)
        self.assertNotIn("Estimated total", text)
        self.assertNotIn("$15,000", text)

    def test_oversold_coin_does_not_change_other_totals(self):
        BJ.apply_command(22, "add btc 2 40000")
        SJ.apply_command(22, "add btc 3 45000")
        BJ.apply_command(22, "add eth 2 2000")
        SJ.apply_command(22, "add eth 1 1500")
        text = RG.show_realized(22)
        self.assertIn("Add your buys to see this gain", text)
        self.assertIn("estimated loss $500.00", text)
        self.assertIn("Estimated total loss: $500.00", text)
        self.assertNotIn("Estimated total gain", text)

    def test_equal_sold_and_bought_still_counted(self):
        BJ.apply_command(23, "add btc 2 40000")
        SJ.apply_command(23, "add btc 2 45000")
        text = RG.show_realized(23)
        self.assertIn("estimated gain $10,000.00", text)
        self.assertIn("Estimated total gain: $10,000.00", text)
        self.assertNotIn("Add your buys", text)


class AddressBookGroupExempt(unittest.TestCase):
    """Medium 2: a member's group /addressbook with a wallet gets the private-chat redirect, no moderation."""

    def test_member_group_addressbook_gets_redirect_no_strike(self):
        acts, sent, logs, _ = send_group("/addressbook add cold " + BTC_ADDR, mode="public")
        body = " ".join(t for _, t in sent)
        self.assertIn("ONLY in a private chat", body, (sent, acts, logs))
        self.assertFalse(any(w.startswith("scan_redirect") or w.startswith("offtopic") for _, w in acts), acts)
        names = [a for a, _ in logs]
        self.assertNotIn("SCAN_REDIRECT", names, logs)
        self.assertFalse(any("WARN" in a or "STRIKE" in a or "BAN" in a for a in names), logs)
        self.assertTrue(any(a == "WOULD_deleteMessage" or a == "deleteMessage" for a, _ in acts) or
                        any("delete" in a.lower() for a in names), (acts, logs))

    def test_classify_exempts_plain_group_addressbook(self):
        m = group_msg("/addressbook add cold " + BTC_ADDR)
        with mock.patch.object(bot, "is_privileged", return_value=False), mock.patch.object(AB, "mode", return_value="public"):
            self.assertTrue(guided_tools.moderation_exempt(bot, m))
            self.assertEqual(bot.classify(m), (None, None))

    def test_bare_address_still_moderated(self):
        m = group_msg(BTC_ADDR)
        with mock.patch.object(bot, "is_privileged", return_value=False), mock.patch.object(AB, "mode", return_value="public"):
            self.assertFalse(guided_tools.moderation_exempt(bot, m))
            self.assertEqual(bot.classify(m)[0], "offtopic_addr")

    def test_channel_post_not_exempt(self):
        m = group_msg("/addressbook add cold " + BTC_ADDR, sender_chat={"id": -100123, "type": "channel"})
        with mock.patch.object(bot, "is_privileged", return_value=False), mock.patch.object(AB, "mode", return_value="public"):
            self.assertFalse(guided_tools.moderation_exempt(bot, m))

    def test_admins_mode_member_not_exempt(self):
        m = group_msg("/addressbook add cold " + BTC_ADDR)
        with mock.patch.object(bot, "is_privileged", return_value=False), mock.patch.object(AB, "mode", return_value="admins"):
            self.assertFalse(guided_tools.moderation_exempt(bot, m))


class LowFixes(unittest.TestCase):
    def test_zero_price_is_unavailable(self):
        # Other test modules replace fetch_prices with stubs, so load a fresh private copy of each module.
        import importlib.util
        for name in ("sell_journal_tg", "price_targets_tg", "trade_plan_tg", "coin_notes_tg", "dca_plan_tg", "my_coins_tg"):
            spec = importlib.util.spec_from_file_location("kep553_fresh_" + name, os.path.join(HERE, name + ".py"))
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            with mock.patch.object(mod, "_get_json", return_value={"bitcoin": {"usd": 0}}):
                self.assertNotIn("bitcoin", mod.fetch_prices(["bitcoin"]), name)
            with mock.patch.object(mod, "_get_json", return_value={"bitcoin": {"usd": 5}}):
                self.assertIn("bitcoin", mod.fetch_prices(["bitcoin"]), name)
        spec = importlib.util.spec_from_file_location("kep553_fresh_my_coins_m", os.path.join(HERE, "my_coins_tg.py"))
        mc = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mc)
        with mock.patch.object(mc, "_get_json", return_value=[{"id": "bitcoin", "current_price": 0}]):
            self.assertNotIn("bitcoin", mc.fetch_markets(["bitcoin"]))
        with mock.patch.object(mc, "_get_json", return_value=[{"id": "bitcoin", "current_price": 5}]):
            self.assertIn("bitcoin", mc.fetch_markets(["bitcoin"]))

    def test_price_target_direction_down(self):
        try:
            os.remove(PT.STORE_PATH)
        except FileNotFoundError:
            pass
        with mock.patch.object(PT, "fetch_prices", return_value={"bitcoin": Decimal("50000")}):
            PT.apply_command(31, "add btc 45000")
            rows = PT._user_rows(31)
            self.assertEqual(rows[0].get("direction"), "down")
            text = PT.show_targets(31)
        self.assertIn("above the target", text)
        self.assertNotIn("reached", text)
        with mock.patch.object(PT, "fetch_prices", return_value={"bitcoin": Decimal("44000")}):
            text = PT.show_targets(31)
        self.assertIn("reached or below the target", text)

    def test_price_target_direction_up(self):
        try:
            os.remove(PT.STORE_PATH)
        except FileNotFoundError:
            pass
        with mock.patch.object(PT, "fetch_prices", return_value={"bitcoin": Decimal("40000")}):
            PT.apply_command(32, "add btc 45000")
            self.assertEqual(PT._user_rows(32)[0].get("direction"), "up")
            self.assertIn("below the target", PT.show_targets(32))
        with mock.patch.object(PT, "fetch_prices", return_value={"bitcoin": Decimal("46000")}):
            self.assertIn("reached or above the target", PT.show_targets(32))

    def test_savings_goal_partial(self):
        MH.STORE_PATH = os.environ["MY_HOLDINGS_PATH"]
        try:
            os.remove(MH.STORE_PATH)
        except FileNotFoundError:
            pass
        MH.apply_command(41, "add btc 0.5")
        MH.apply_command(41, "add eth 1")
        SG_store = getattr(SG, "STORE_PATH", None)
        goal_path = os.path.join(_BW, "savings_goal.json")
        if SG_store is not None:
            SG.STORE_PATH = goal_path
        SG.apply_command(41, "set 100000")
        with mock.patch.object(MH, "fetch_prices", return_value={"bitcoin": Decimal("50000")}):
            text = SG.show_goal(41)
        self.assertIn("(partial)", text, text)
        with mock.patch.object(MH, "fetch_prices", return_value={"bitcoin": Decimal("50000"), "ethereum": Decimal("2000")}):
            text = SG.show_goal(41)
        self.assertNotIn("(partial)", text, text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
