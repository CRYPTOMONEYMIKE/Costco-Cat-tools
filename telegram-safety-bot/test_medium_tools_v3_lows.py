#!/usr/bin/env python3
"""Tests for Kepler #2 medium tools round v2 LOW notes N2-N9, N11-N13 (Dec 30 2026). Offline."""
import glob
import io
import json
import os
import tempfile
import threading
import time
import unittest
import urllib.error
from decimal import Decimal
from unittest import mock

_BW = tempfile.mkdtemp(prefix="bwtest_")
os.environ["BAG_WATCH_DB"] = os.path.join(_BW, "bw.sqlite")
_DIR = tempfile.mkdtemp(prefix="medium_v3_")
for env, name in (
    ("BUY_JOURNAL_PATH", "buy_journal.json"), ("ADDRESS_BOOK_PATH", "address_book.json"),
    ("PRICE_TARGETS_PATH", "price_targets.json"), ("MY_COINS_PATH", "my_coins.json"),
    ("DCA_PLAN_PATH", "dca_plan.json"), ("REBALANCE_PATH", "rebalance.json"),
    ("SAVINGS_GOAL_PATH", "savings_goal.json"), ("SELL_JOURNAL_PATH", "sell_journal.json"),
    ("TRADE_PLAN_PATH", "trade_plan.json"), ("COIN_NOTES_PATH", "coin_notes.json"),
    ("MY_HOLDINGS_PATH", "my_holdings.json"),
):
    os.environ[env] = os.path.join(_DIR, name)

import sys
os.environ.pop("TELEGRAM_BOT_TOKEN", None)
os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.chdir(HERE)

import buy_journal_tg as BJ  # noqa: E402
import address_book_tg as AB  # noqa: E402
import price_targets_tg as PT  # noqa: E402
import my_coins_tg as MC  # noqa: E402
import portfolio_mix_tg as PM  # noqa: E402
import dca_plan_tg as DCA  # noqa: E402
import rebalance_tg as RB  # noqa: E402
import savings_goal_tg as SGOL  # noqa: E402
import sell_journal_tg as SJ  # noqa: E402
import trade_plan_tg as TP  # noqa: E402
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
    if hasattr(mod, "STORE_PATH") and not os.path.basename(os.path.dirname(mod.STORE_PATH)).startswith(
            ("bwtest_", "medium_fixes_", "medium_v3_")):
        mod.STORE_PATH = os.environ[env]
    elif hasattr(mod, "STORE_PATH") and os.path.dirname(mod.STORE_PATH) == HERE:
        mod.STORE_PATH = os.environ[env]

PERSONAL = [BJ, AB, PT, MC, PM, DCA, RB, SGOL, SJ, TP, CN, RG]


def _fresh(name):
    """Other suites replace fetch_prices with stubs at import; load a private copy to test the real function."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(name + "_v3fresh", os.path.join(HERE, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


MH_REAL = _fresh("my_holdings_tg")
BJ_REAL = _fresh("buy_journal_tg")
RB_REAL = _fresh("rebalance_tg")


class FakeBot:
    def __init__(self, delete_ok=True):
        self.sent = []
        self.delete_ok = delete_ok
        self.DRY_RUN = False
        self.CHAT_ID = -100

    def is_privileged(self, msg):
        return False

    def log(self, *a, **k):
        pass

    def act(self, method, why, **k):
        return {"ok": self.delete_ok}

    def send(self, text, why, **k):
        self.sent.append(text)
        return {"ok": True}

    def msg_thread(self, msg):
        return None


def group_msg(text, uid=555):
    return {"message_id": 9, "text": text, "chat": {"id": -100, "type": "supergroup"},
            "from": {"id": uid, "is_bot": False}}


class StoreNotes(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="sg_")
        self.path = os.path.join(self.d, "store.json")
        self.lock = threading.Lock()

    def test_n2_wrong_type_entry_is_not_replaced(self):
        original = {"11": {"oops": "dict where list expected"}, "12": [{"id": "bitcoin"}]}
        with open(self.path, "w") as f:
            json.dump(original, f)
        with self.assertRaises(SG.StoreError):
            SG.read_user(self.path, self.lock, "t", 11, list)
        with self.assertRaises(SG.StoreError):
            SG.update_user(self.path, self.lock, "t", "t_", 11, lambda old: (old + [{"id": "x"}], None), list)
        with open(self.path) as f:
            self.assertEqual(json.load(f), original)
        # other users and missing users are unaffected
        self.assertEqual(SG.read_user(self.path, self.lock, "t", 12, list), [{"id": "bitcoin"}])
        self.assertEqual(SG.read_user(self.path, self.lock, "t", 13, list), [])

    def test_n2_wrong_type_dict_entry(self):
        with open(self.path, "w") as f:
            json.dump({"11": ["list where dict expected"]}, f)
        with self.assertRaises(SG.StoreError):
            SG.read_user(self.path, self.lock, "t", 11, dict)

    def test_n3_corrupt_copies_limited_and_content_based(self):
        with open(self.path, "w") as f:
            f.write("{not json")
        for i in range(5):
            with mock.patch.object(SG.time, "time", return_value=1000 + i):
                with self.assertRaises(SG.StoreError):
                    SG.load(self.path, "t")
        self.assertEqual(len(glob.glob(self.path + ".corrupt-*")), 1)
        for i in range(5):
            with open(self.path, "w") as f:
                f.write("{not json %d" % i)
            with self.assertRaises(SG.StoreError):
                SG.load(self.path, "t")
        self.assertLessEqual(len(glob.glob(self.path + ".corrupt-*")), SG.MAX_CORRUPT_COPIES)

    def test_n3_failed_copy_is_logged_as_not_kept(self):
        with open(self.path, "w") as f:
            f.write("{not json")
        buf = io.StringIO()
        with mock.patch.object(SG.shutil, "copy2", side_effect=OSError("disk")), mock.patch.object(SG.sys, "stderr", buf):
            with self.assertRaises(SG.StoreError):
                SG.load(self.path, "t")
        self.assertIn("NO copy kept", buf.getvalue())
        self.assertNotIn("writes refused, copy kept", buf.getvalue())

    def test_n4_cap_measures_written_file_and_allows_shrink(self):
        with mock.patch.object(SG, "MAX_STORE_BYTES", 300):
            SG.write_user(self.path, self.lock, "t", "t_", 1, [{"a": "x" * 20}] * 2)
            size = os.path.getsize(self.path)
            self.assertLessEqual(size, 300)
            # grow past the cap is refused
            with self.assertRaises(SG.StoreFull):
                SG.write_user(self.path, self.lock, "t", "t_", 1, [{"a": "x" * 20}] * 40)
            self.assertEqual(os.path.getsize(self.path), size)
        # make the store oversized, then a removal that shrinks it is allowed
        SG.write_user(self.path, self.lock, "t", "t_", 1, [{"a": "x" * 20}] * 30)
        SG.write_user(self.path, self.lock, "t", "t_", 2, [{"a": "y" * 20}] * 30)
        big = os.path.getsize(self.path)
        with mock.patch.object(SG, "MAX_STORE_BYTES", big - 10):
            with self.assertRaises(SG.StoreFull):
                SG.write_user(self.path, self.lock, "t", "t_", 3, [{"a": "z"}])
            SG.write_user(self.path, self.lock, "t", "t_", 1, [{"a": "x" * 20}] * 29)
            self.assertLess(os.path.getsize(self.path), big)
            SG.write_user(self.path, self.lock, "t", "t_", 2, [])
        with open(self.path) as f:
            self.assertNotIn("2", json.load(f))

    def test_n4_written_text_matches_serialize(self):
        SG.write_user(self.path, self.lock, "t", "t_", 1, [{"b": 1, "a": 2}])
        with open(self.path, encoding="utf-8") as f:
            text = f.read()
        self.assertEqual(text, SG.serialize(json.loads(text)))


class CacheNotes(unittest.TestCase):
    def setUp(self):
        CGC.clear()

    def tearDown(self):
        CGC.clear()

    def test_n5_identical_concurrent_requests_fetch_once(self):
        calls = []

        def fetch(url):
            calls.append(url)
            time.sleep(0.2)
            return {"ok": 1}
        out = []
        threads = [threading.Thread(target=lambda: out.append(CGC.cached("u1", fetch))) for _ in range(5)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(len(calls), 1)
        self.assertEqual(out, [{"ok": 1}] * 5)
        self.assertEqual(CGC._URL_LOCKS, {})

    def test_n5_waiting_request_rechecks_backoff(self):
        calls = []

        def fetch(url):
            calls.append(url)
            return {}
        CGC.cached("a", fetch)
        # next request for b must wait for pacing; meanwhile a 429 backoff starts
        result = {}

        def run():
            try:
                CGC.cached("b", fetch)
                result["ok"] = True
            except Exception as e:  # noqa: BLE001
                result["err"] = e
        t = threading.Thread(target=run)
        t.start()
        time.sleep(0.05)
        with CGC._LOCK:
            CGC._STATE["blocked_until"] = time.monotonic() + 50
        t.join()
        self.assertIn("err", result)
        self.assertEqual(calls, ["a"])

    def test_n5_overlapping_429_keeps_longer_backoff(self):
        started = threading.Event()
        release = threading.Event()

        def slow_short(url):
            started.set()
            release.wait(2)
            raise urllib.error.HTTPError("u", 429, "slow", {"Retry-After": "1"}, None)

        def fast_long(url):
            raise urllib.error.HTTPError("u", 429, "slow", {"Retry-After": "100"}, None)
        t = threading.Thread(target=lambda: self._swallow(lambda: CGC.cached("s", slow_short)))
        t.start()
        started.wait(2)
        self._swallow(lambda: CGC.cached("l", fast_long))
        with CGC._LOCK:
            long_until = CGC._STATE["blocked_until"]
        release.set()
        t.join()
        with CGC._LOCK:
            self.assertGreaterEqual(CGC._STATE["blocked_until"], long_until - 0.001)
            self.assertGreater(CGC._STATE["blocked_until"] - time.monotonic(), 50)

    @staticmethod
    def _swallow(fn):
        try:
            fn()
        except Exception:  # noqa: BLE001
            pass


class HoldingsNotes(unittest.TestCase):
    def setUp(self):
        MH_REAL.clear_caches()
        CGC.clear()

    def test_n6_old_price_not_returned_when_limited(self):
        MH_REAL._PRICE_CACHE["bitcoin"] = (time.monotonic() - 86400, Decimal("48000"))
        with mock.patch.object(MH_REAL, "_global_request_ok", return_value=False), \
                mock.patch.object(CGC, "peek", return_value=(False, None)):
            out = MH_REAL.fetch_prices(["bitcoin"])
        self.assertNotIn("bitcoin", out)

    def test_n6_recent_price_still_served_when_limited(self):
        MH_REAL._PRICE_CACHE["bitcoin"] = (time.monotonic() - 90, Decimal("48000"))
        with mock.patch.object(MH_REAL, "_global_request_ok", return_value=False), \
                mock.patch.object(CGC, "peek", return_value=(False, None)):
            out = MH_REAL.fetch_prices(["bitcoin"])
        self.assertEqual(out.get("bitcoin"), Decimal("48000"))

    def test_n6_shared_cache_hit_does_not_count_toward_limit(self):
        data = {"bitcoin": {"usd": 48000}}
        with mock.patch.object(CGC, "peek", return_value=(True, data)), \
                mock.patch.object(MH_REAL, "_get_json", return_value=data), \
                mock.patch.object(MH_REAL, "_global_request_ok", side_effect=AssertionError("counted")):
            out = MH_REAL.fetch_prices(["bitcoin"])
        self.assertEqual(out.get("bitcoin"), Decimal("48000"))

    def test_n7_zero_price_from_holdings_is_unavailable(self):
        CGC.clear()
        MH_REAL.clear_caches()
        with mock.patch.object(MH_REAL, "_get_json", return_value={"bitcoin": {"usd": 0}}):
            self.assertNotIn("bitcoin", MH_REAL.fetch_prices(["bitcoin"]))


class RebalanceNotes(unittest.TestCase):
    def test_n7_zero_price_is_unavailable_and_partial_total_labelled(self):
        CGC.clear()
        with mock.patch.object(RB_REAL, "_get_json", return_value={"bitcoin": {"usd": 50000}, "ethereum": {"usd": 0}}):
            prices = RB_REAL.fetch_prices(["bitcoin", "ethereum"])
        self.assertIn("bitcoin", prices)
        self.assertNotIn("ethereum", prices)
        with mock.patch.object(RB_REAL.MH, "_user_rows", return_value=[
                {"id": "bitcoin", "symbol": "BTC", "name": "bitcoin", "amount": "1"},
                {"id": "ethereum", "symbol": "ETH", "name": "ethereum", "amount": "5"}]), \
                mock.patch.object(RB_REAL, "_user_rows", return_value=[
                {"id": "bitcoin", "symbol": "BTC", "percent": "50"},
                {"id": "ethereum", "symbol": "ETH", "percent": "50"}]), \
                mock.patch.object(RB_REAL, "fetch_prices", return_value={"bitcoin": Decimal("50000")}):
            text = RB_REAL.show_check(11, True)
        self.assertIn("incomplete", text)
        self.assertIn("Partial live value", text)
        self.assertNotIn("Total live value of saved holdings", text)

    def test_n7_buy_journal_zero_price_unavailable(self):
        CGC.clear()
        with mock.patch.object(BJ_REAL, "_get_json", return_value={"bitcoin": {"usd": 0}}):
            self.assertNotIn("bitcoin", BJ_REAL.fetch_prices(["bitcoin"]))

    def test_n9_clear_works_when_holdings_off(self):
        for mod, cmd in ((RB, "/rebalance"), (SGOL, "/savingsgoal")):
            B = FakeBot()
            msg = {"message_id": 3, "text": cmd + " clear confirm", "chat": {"id": 77, "type": "private"},
                   "from": {"id": 77, "is_bot": False}}
            mod.SYNC = True
            with mock.patch.object(mod, "mode", return_value="public"), \
                    mock.patch.object(MH, "mode", return_value="off"), \
                    mock.patch.object(mod.COOL, "hit", return_value=False):
                mod.run(B, msg, "clear confirm", True)
            joined = "\n".join(B.sent)
            self.assertNotIn("My Holdings is unavailable", joined, mod.__name__)
            self.assertIn("cleared", joined, mod.__name__)
            B2 = FakeBot()
            with mock.patch.object(mod, "mode", return_value="public"), \
                    mock.patch.object(MH, "mode", return_value="off"), \
                    mock.patch.object(mod.COOL, "hit", return_value=False):
                mod.run(B2, dict(msg, text=cmd), "", True)
            self.assertIn("My Holdings is unavailable", "\n".join(B2.sent), mod.__name__)


class SplitNotes(unittest.TestCase):
    def test_n8_oversized_line_after_header_is_chunked(self):
        text = "Header\n" + "😀" * 2100
        parts = RS.split_reply(text)
        for p in parts:
            self.assertLessEqual(RS.utf16_len(p), RS.LIMIT)
        self.assertEqual("".join(parts).replace("\n", ""), text.replace("\n", ""))

    def test_n8_normal_split_unchanged(self):
        text = "\n".join(["line %d" % i for i in range(2000)])
        parts = RS.split_reply(text)
        self.assertEqual("\n".join(parts), text)
        for p in parts:
            self.assertLessEqual(RS.utf16_len(p), RS.LIMIT)


class RemovalNotes(unittest.TestCase):
    ROWS = [{"id": "ethereum", "symbol": "ETH", "name": "Ethereum"},
            {"id": "eth-fake", "symbol": "EFK", "name": "ETH"}]

    def test_n11_name_collision_removes_only_symbol_match(self):
        for mod in (MC, PT, RB, TP):
            mod._set_user_rows(11, [dict(r) for r in self.ROWS])
            with mock.patch.object(mod, "resolve_coin", side_effect=AssertionError("network")):
                text = mod.apply_command(11, "remove eth")
            left = [r["id"] for r in mod._user_rows(11)]
            self.assertEqual(left, ["eth-fake"], mod.__name__ + " " + text)

    def test_n11_ambiguous_match_asks_for_id(self):
        rows = [{"id": "aaa", "symbol": "AAA", "name": "Same"}, {"id": "bbb", "symbol": "BBB", "name": "Same"}]
        for mod in (MC, PT, RB, TP):
            mod._set_user_rows(11, [dict(r) for r in rows])
            text = mod.apply_command(11, "remove same")
            self.assertIn("More than one", text, mod.__name__)
            self.assertIn("aaa", text)
            self.assertEqual(len(mod._user_rows(11)), 2, mod.__name__)
            mod.apply_command(11, "remove bbb")
            self.assertEqual([r["id"] for r in mod._user_rows(11)], ["aaa"], mod.__name__)

    def test_n11_coin_notes(self):
        CN._set_user_rows(11, [dict(r, note="n") for r in self.ROWS])
        with mock.patch.object(CN, "resolve_coin", side_effect=AssertionError("network")):
            CN.apply_command(11, "remove eth")
        self.assertEqual([r["id"] for r in CN._user_rows(11)], ["eth-fake"])


class JournalNotes(unittest.TestCase):
    def test_n12_non_dict_row_does_not_break_view_and_can_be_removed(self):
        BJ._set_user_rows(11, [{"id": "bitcoin", "symbol": "BTC", "name": "Bitcoin", "amount": "1", "price": "10"},
                               "bad row"])
        seen = []

        def prices(ids):
            seen.append(list(ids))
            return {"bitcoin": Decimal("20")}
        with mock.patch.object(BJ, "fetch_prices", side_effect=prices):
            text = BJ.apply_command(11, "")
        self.assertEqual(seen, [["bitcoin"]])
        self.assertIn("could not be read", text)
        self.assertIn("Bitcoin", text)
        self.assertIn("Removed buy 2", BJ.apply_command(11, "remove 2"))
        self.assertEqual(len(BJ._user_rows(11)), 1)


class RedirectNotes(unittest.TestCase):
    def test_n13_failed_delete_tells_user(self):
        for mod in PERSONAL:
            mod.COOL.clear()
            B = FakeBot(delete_ok=False)
            mod.group_redirect(B, group_msg("/x", uid=1000 + PERSONAL.index(mod)))
            self.assertTrue(B.sent, mod.__name__)
            self.assertIn("please delete it yourself", B.sent[0], mod.__name__)

    def test_n13_successful_delete_has_no_note(self):
        for mod in PERSONAL:
            mod.COOL.clear()
            B = FakeBot(delete_ok=True)
            mod.group_redirect(B, group_msg("/x", uid=2000 + PERSONAL.index(mod)))
            self.assertTrue(B.sent, mod.__name__)
            self.assertNotIn("please delete it yourself", B.sent[0], mod.__name__)

    def test_n13_reply_limits_kept(self):
        for mod in PERSONAL:
            mod.COOL.clear()
            B = FakeBot(delete_ok=False)
            uid = 3000 + PERSONAL.index(mod)
            for _ in range(6):
                mod.group_redirect(B, group_msg("/x", uid=uid))
            self.assertLessEqual(len(B.sent), 3, mod.__name__)


if __name__ == "__main__":
    unittest.main(verbosity=2)
