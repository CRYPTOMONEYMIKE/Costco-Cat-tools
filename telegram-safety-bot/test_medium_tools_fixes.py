#!/usr/bin/env python3
"""Regression tests for Kepler #2 medium tools round review fixes (Dec 30 2026). Offline."""
import os
import tempfile
import threading
import time
import unittest
from decimal import Decimal
from unittest import mock

_BW = tempfile.mkdtemp(prefix="bwtest_")
os.environ["BAG_WATCH_DB"] = os.path.join(_BW, "bw.sqlite")
_DIR = tempfile.mkdtemp(prefix="medium_fixes_")
for env, name in (
    ("BUY_JOURNAL_PATH", "buy_journal.json"),
    ("ADDRESS_BOOK_PATH", "address_book.json"),
    ("PRICE_TARGETS_PATH", "price_targets.json"),
    ("MY_COINS_PATH", "my_coins.json"),
    ("DCA_PLAN_PATH", "dca_plan.json"),
    ("REBALANCE_PATH", "rebalance.json"),
    ("SAVINGS_GOAL_PATH", "savings_goal.json"),
    ("SELL_JOURNAL_PATH", "sell_journal.json"),
    ("TRADE_PLAN_PATH", "trade_plan.json"),
    ("COIN_NOTES_PATH", "coin_notes.json"),
    ("MY_HOLDINGS_PATH", "my_holdings.json"),
):
    os.environ[env] = os.path.join(_DIR, name)

import sys
os.environ.pop("TELEGRAM_BOT_TOKEN", None)
os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.chdir(HERE)

import bot  # noqa: E402
import buy_journal_tg as BJ  # noqa: E402
import address_book_tg as AB  # noqa: E402
import price_targets_tg as PT  # noqa: E402
import my_coins_tg as MC  # noqa: E402
import portfolio_mix_tg as PM  # noqa: E402
import dca_plan_tg as DCA  # noqa: E402
import rebalance_tg as RB  # noqa: E402
import savings_goal_tg as SGOL  # noqa: E402
import coin_convert_tg as CC  # noqa: E402
import sell_journal_tg as SJ  # noqa: E402
import trade_plan_tg as TP  # noqa: E402
import coin_compare_tg as CMP  # noqa: E402
import coin_notes_tg as CN  # noqa: E402
import realized_gain_tg as RG  # noqa: E402
import my_holdings_tg as MH  # noqa: E402
import saved_store_guard as SG  # noqa: E402
import coingecko_cache as CGC  # noqa: E402
import reply_split as RS  # noqa: E402

for mod, env in (
    (BJ, "BUY_JOURNAL_PATH"), (AB, "ADDRESS_BOOK_PATH"), (PT, "PRICE_TARGETS_PATH"),
    (MC, "MY_COINS_PATH"), (DCA, "DCA_PLAN_PATH"), (RB, "REBALANCE_PATH"),
    (SGOL, "SAVINGS_GOAL_PATH"), (SJ, "SELL_JOURNAL_PATH"), (TP, "TRADE_PLAN_PATH"),
    (CN, "COIN_NOTES_PATH"), (MH, "MY_HOLDINGS_PATH"),
):
    mod.STORE_PATH = os.environ[env]

PERSONAL = [
    (BJ, "/buyjournal", "buyjournal"),
    (AB, "/addressbook", "addressbook"),
    (PT, "/pricetarget", "pricetarget"),
    (MC, "/mycoins", "mycoins"),
    (PM, "/portfoliomix", "portfoliomix"),
    (DCA, "/dcaplan", "dcaplan"),
    (RB, "/rebalance", "rebalance"),
    (SGOL, "/savingsgoal", "savingsgoal"),
    (SJ, "/selljournal", "selljournal"),
    (TP, "/tradeplan", "tradeplan"),
    (CN, "/coinnotes", "coinnotes"),
    (RG, "/realizedgain", "realizedgain"),
]

_uid = [880000]


def send_msg(text, private=True, privileged=True, user_id=77, sender_chat=False):
    _uid[0] += 1
    uid = user_id
    sent = []
    m = {"message_id": _uid[0], "from": {"id": uid, "first_name": "t"},
         "chat": {"id": uid if private else bot.CHAT_ID, "type": "private" if private else "supergroup"},
         "text": text, "date": int(time.time())}
    if sender_chat:
        m["sender_chat"] = {"id": -100, "title": "channel"}
    if text.startswith("/"):
        m["entities"] = [{"type": "bot_command", "offset": 0, "length": len(text.split()[0])}]

    def capture(t_, why, **k):
        sent.append((why, t_, k.get("reply_markup")))
        return {"ok": True}

    with mock.patch.object(bot, "is_privileged", return_value=privileged), \
            mock.patch.object(bot, "send", side_effect=capture), \
            mock.patch.object(bot, "act", side_effect=lambda meth, why, **k: {"ok": True}), \
            mock.patch.object(bot, "api", side_effect=lambda meth, *a, **k: {"ok": True, "result": {}}):
        bot.process({}, {"update_id": _uid[0], "message": m})
        deadline = time.time() + 8
        while time.time() < deadline and not sent:
            time.sleep(0.05)
        time.sleep(0.25)
    return sent


def wipe():
    for mod in (BJ, AB, PT, MC, DCA, RB, SGOL, SJ, TP, CN, MH):
        try:
            os.remove(mod.STORE_PATH)
        except FileNotFoundError:
            pass


class GroupPrivacy(unittest.TestCase):
    def setUp(self):
        wipe()
        for mod, _, _ in PERSONAL:
            mod.COOL.clear()

    def test_group_commands_only_offer_private_chat(self):
        BJ.apply_command(77, "add btc 0.25 45000")
        before = open(BJ.STORE_PATH, encoding="utf-8").read()
        for mod, cmd, key in PERSONAL:
            mod.COOL.clear()
            sent = send_msg(cmd, private=False, privileged=True, user_id=77)
            texts = " ".join(t for _, t, _ in sent)
            self.assertNotIn("0.25", texts, (cmd, sent))
            self.assertNotIn("45000", texts, (cmd, sent))
            self.assertTrue(any("private chat" in t for _, t, _ in sent), (cmd, sent))
            marks = [mk for _, _, mk in sent if mk]
            self.assertTrue(marks, (cmd, sent))
            url = marks[0]["inline_keyboard"][0][0]["url"]
            self.assertEqual(url, "https://t.me/CostcopussycatCCAT_bot?start=%s" % key)
        after = open(BJ.STORE_PATH, encoding="utf-8").read()
        self.assertEqual(before, after)

    def test_group_clear_does_not_delete(self):
        BJ.apply_command(77, "add btc 1 40000")
        BJ.COOL.clear()
        send_msg("/buyjournal clear confirm", private=False, privileged=True, user_id=77)
        rows = BJ._user_rows(77)
        self.assertEqual(len(rows), 1)

    def test_sender_chat_private_is_ignored(self):
        BJ.apply_command(77, "add eth 2 1000")
        BJ.COOL.clear()
        sent = send_msg("/buyjournal", private=True, privileged=True, user_id=77, sender_chat=True)
        texts = " ".join(t for _, t, _ in sent)
        self.assertNotIn("ETH", texts)
        self.assertNotIn("2", texts)


class StoreSafety(unittest.TestCase):
    def setUp(self):
        wipe()

    def test_corrupt_store_is_not_overwritten(self):
        path = BJ.STORE_PATH
        with open(path, "w", encoding="utf-8") as f:
            f.write("{not json")
        with self.assertRaises(SG.StoreError):
            BJ.apply_command(202, "add btc 1 10")
        self.assertEqual(open(path, encoding="utf-8").read(), "{not json")
        copies = [n for n in os.listdir(os.path.dirname(path)) if n.startswith("buy_journal.json.corrupt-")]
        self.assertTrue(copies)

    def test_missing_store_is_empty(self):
        self.assertEqual(SG.load(os.path.join(_DIR, "nope.json"), "x"), {})

    def test_concurrent_adds_keep_both(self):
        errors = []

        def add(amount):
            try:
                BJ.apply_command(5, "add btc %s 100" % amount)
            except Exception as e:  # noqa: BLE001
                errors.append(e)

        threads = [threading.Thread(target=add, args=(n,)) for n in ("1", "2")]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(errors, [])
        self.assertEqual(len(BJ._user_rows(5)), 2)

    def test_user_cap(self):
        path = os.path.join(_DIR, "cap.json")
        data = {str(i): [{"id": "bitcoin"}] for i in range(SG.MAX_USERS)}
        SG.save(path, data, "cap_")
        with self.assertRaises(SG.StoreFull):
            SG.write_user(path, threading.Lock(), "cap", "cap_", 999999, [{"id": "bitcoin"}])


class BehaviorFixes(unittest.TestCase):
    def setUp(self):
        wipe()
        CGC.clear()

    def test_clear_needs_confirm(self):
        BJ.apply_command(11, "add btc 1 10")
        text = BJ.apply_command(11, "clear")
        self.assertIn("clear confirm", text)
        self.assertEqual(len(BJ._user_rows(11)), 1)
        self.assertIn("cleared", BJ.apply_command(11, "clear confirm"))
        self.assertEqual(BJ._user_rows(11), [])

    def test_address_save_shows_full_address(self):
        addr = "0x52908400098527886E0F7030069857D2E4169EE7"
        text = AB.apply_command(11, "add exchange " + addr)
        self.assertIn(addr, text)

    def test_bad_coin_characters_rejected(self):
        self.assertIsNone(BJ.resolve_coin("b?t!c"))
        self.assertIsNotNone(BJ.resolve_coin("$btc"))

    def test_superscript_remove_number_rejected(self):
        text = BJ.apply_command(11, "remove ²")
        self.assertIn("remove 2", text)

    def test_tiny_number_rejected(self):
        tiny = "0." + "0" * 30 + "1"
        self.assertIsNone(SGOL._parse_price(tiny) if hasattr(SGOL, "_parse_price") else SGOL._parse_amount(tiny))

    def test_redaction_covers_punctuation(self):
        self.assertEqual(CN.redact_for_log("/coinnotes:add btc my personal note"), "/coinnotes [input not logged]")

    def test_bad_buy_row_is_reported_and_removable(self):
        BJ.apply_command(11, "add btc 1 10")
        rows = BJ._user_rows(11)
        rows.append({"id": "ethereum", "symbol": "ETH", "amount": "nope", "price": "1"})
        BJ._set_user_rows(11, rows)
        text = BJ.apply_command(11, "")
        self.assertIn("could not be read", text)
        self.assertIn("Removed buy 2", BJ.apply_command(11, "remove 2"))
        self.assertEqual(len(BJ._user_rows(11)), 1)

    def test_split_counts_utf16(self):
        text = "\n".join(["😀" * 30] * 80)
        parts = RS.split_reply(text)
        self.assertGreater(len(parts), 1)
        for part in parts:
            self.assertLessEqual(RS.utf16_len(part), RS.LIMIT)

    def test_cache_reuses_response(self):
        calls = []

        def fetch(url):
            calls.append(url)
            return {"ok": True}

        url = "https://api.coingecko.com/api/v3/simple/price?ids=bitcoin&vs_currencies=usd"
        self.assertEqual(CGC.cached(url, fetch), {"ok": True})
        self.assertEqual(CGC.cached(url, fetch), {"ok": True})
        self.assertEqual(len(calls), 1)

    def test_market_rows_reject_bad_values(self):
        # Order-independent: test_my_coins_tg swaps MC.fetch_markets for a stub at import, so in a
        # combined run MC.fetch_markets may be that stub. Load a fresh copy of the real module.
        import importlib.util
        spec = importlib.util.spec_from_file_location("my_coins_tg_real_market_rows", MC.__file__)
        real_mc = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(real_mc)
        payload = [
            {"id": "bitcoin", "current_price": -5, "price_change_percentage_24h": 1},
            {"id": "ethereum", "current_price": float("nan"), "price_change_percentage_24h": 1},
            {"id": "solana", "current_price": 10, "price_change_percentage_24h": float("inf")},
            {"id": "dogecoin", "current_price": 1, "price_change_percentage_24h": 2},
        ]
        with mock.patch.object(real_mc, "_get_json", return_value=payload):
            out = real_mc.fetch_markets(["bitcoin", "ethereum", "solana"])
        self.assertNotIn("bitcoin", out)
        self.assertNotIn("ethereum", out)
        self.assertNotIn("dogecoin", out)
        self.assertIn("solana", out)
        self.assertIsNone(out["solana"]["change"])

    def test_rebalance_unpriced_holding_is_incomplete(self):
        MH_rows = [{"id": "bitcoin", "symbol": "BTC", "name": "bitcoin", "amount": "1"},
                   {"id": "ethereum", "symbol": "ETH", "name": "ethereum", "amount": "5"}]
        with mock.patch.object(MH, "_user_rows", return_value=MH_rows), \
                mock.patch.object(RB, "_user_rows", return_value=[
                    {"id": "bitcoin", "symbol": "BTC", "percent": "50"},
                    {"id": "ethereum", "symbol": "ETH", "percent": "50"}]), \
                mock.patch.object(RB, "fetch_prices", return_value={"bitcoin": Decimal("50000")}):
            text = RB.show_check(11, True)
        self.assertIn("incomplete", text)
        self.assertIn("price unavailable", text)
        self.assertNotIn("below the target", text)
        self.assertNotIn("$0.00", text)

    def test_portfolio_zero_total(self):
        rows = [{"id": "bitcoin", "symbol": "BTC", "amount": "1"},
                {"id": "ethereum", "symbol": "ETH", "amount": "1"}]
        with mock.patch.object(MH, "_user_rows", return_value=rows), \
                mock.patch.object(MH, "fetch_prices", return_value={"bitcoin": Decimal("0"), "ethereum": Decimal("0")}):
            text = PM.show_mix(11, True)
        self.assertIn("zero", text)

    def test_menu_buttons_only_while_admins(self):
        import free_tools_menu as M
        src = open(M.__file__, encoding="utf-8").read()
        for name in ("buy_journal", "address_book", "price_targets", "my_coins", "portfolio_mix",
                     "dca_plan", "rebalance", "savings_goal", "coin_convert", "sell_journal",
                     "trade_plan", "coin_compare", "coin_notes", "realized_gain"):
            self.assertIn('if %s_tg.mode() == "admins":' % name, src)
            self.assertNotIn('if %s_tg.mode() in ("admins", "public"):' % name, src)

    def test_unused_store_path_removed(self):
        for mod in (CC, CMP, RG):
            self.assertFalse(hasattr(mod, "STORE_PATH"), mod.__name__)

    def test_removal_matches_saved_symbol_without_network(self):
        PT._set_user_rows(11, [{"id": "bitcoin", "symbol": "BTC", "name": "bitcoin", "target": "1"}])
        with mock.patch.object(PT, "resolve_coin", side_effect=AssertionError("network")):
            text = PT.apply_command(11, "remove btc")
        self.assertIn("Removed", text)
        self.assertEqual(PT._user_rows(11), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
