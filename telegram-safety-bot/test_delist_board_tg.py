#!/usr/bin/env python3
"""Exchange Delisting Board tests. Offline feeds; dry-run; bot state files redirected to a temp folder."""
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

os.environ["DRY_RUN"] = "1"
os.environ.pop("TELEGRAM_BOT_TOKEN", None)
os.environ.setdefault("BAG_WATCH_DB", os.path.join(tempfile.mkdtemp(prefix="bwtest_"), "bw.sqlite"))
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.chdir(HERE)
import delist_board_tg as D  # noqa: E402

# P8-L6: a moderation case can write points; keep that out of the live points.json.
import features as _features_for_points  # noqa: E402
if not hasattr(_features_for_points, "POINTS_PATH"):
    raise SystemExit("test setup: features.POINTS_PATH is missing, refusing to run against live files")
_features_for_points.POINTS_PATH = os.path.join(tempfile.mkdtemp(prefix="points_test_"), "points.json")


D.SYNC = True
CFG = dict(D.DEFAULTS, mode="public")
D.cfg = lambda: dict(CFG)
NOW_MS = int(time.time() * 1000)

FEEDS = {
    "Binance": {"data": {"catalogs": [{"articles": [
        {"code": "a" * 32, "title": "Binance Will Delist PNUT on 2026-12-16", "releaseDate": NOW_MS},
        {"code": "b" * 32, "title": "Binance Margin Will Delist INIT on 2026-12-22", "releaseDate": NOW_MS - 1000}]}]}},
    "OKX": {"data": [{"details": [
        {"title": "OKX to delist perpetual futures for INITUSDT", "url": "https://www.okx.com/help/x", "pTime": str(NOW_MS)},
        {"title": "OKX to delist ZENT spot trading pairs", "url": "https://evil.example/x", "pTime": str(NOW_MS)}]}]},
    "Bybit": {"result": {"list": [
        {"title": "Discontinuation of MOVR, INIT as Collateral and Lending Asset",
         "url": "https://announcements.bybit.com/en-US/article/x", "publishTime": NOW_MS}]}},
}


class FakeBot:
    DRY_RUN = True

    def __init__(self):
        self.sent = []

    def send(self, text, why, reply_to=None, thread=None, chat_id=None, reply_markup=None):
        self.sent.append(text)
        return {"ok": True}

    def log(self, *a, **k):
        pass

    def is_privileged(self, msg):
        return False

    def msg_thread(self, msg):
        return None


def dm(uid, text):
    return {"message_id": 5, "from": {"id": uid}, "chat": {"id": uid, "type": "private"}, "text": text}


class T(unittest.TestCase):
    def setUp(self):
        CFG["mode"] = "public"
        D.COOL.clear()
        D._cache.clear()
        D._fail.clear()
        D.FETCH_FN = lambda ex: FEEDS[ex]

    def tearDown(self):
        D.FETCH_FN = None

    def go(self, rest, uid):
        b = FakeBot()
        D.run(b, dm(uid, rest), rest, True)
        return b.sent[-1] if b.sent else ""

    def test_latest_labels_and_links(self):
        t = self.go("", 1)
        for s in ("Binance", "OKX", "Bybit", "spot", "margin", "futures", "collateral / lending",
                  "https://www.binance.com/en/support/announcement/" + "a" * 32):
            self.assertIn(s, t)
        self.assertNotIn("evil.example", t)
        self.assertLessEqual(D._u16(t), 4096)

    def test_coin_filter(self):
        t = self.go("INIT", 2)
        self.assertIn("INIT on", t)
        self.assertIn("INITUSDT", t)
        self.assertNotIn("PNUT", t)

    def test_one_exchange_down(self):
        def f(ex):
            if ex == "OKX":
                raise RuntimeError("down")
            return FEEDS[ex]
        D.FETCH_FN = f
        t = self.go("", 3)
        self.assertIn("couldn't check OKX", t)
        self.assertIn("PNUT", t)

    def test_all_down_unknown(self):
        def f(ex):
            raise RuntimeError("down")
        D.FETCH_FN = f
        t = self.go("", 4)
        self.assertIn("unknown", t)
        self.assertNotIn("No recent", t)

    def test_bad_query(self):
        self.assertIn("just a coin ticker", self.go("<b>x</b>", 5))

    def test_off(self):
        CFG["mode"] = "off"
        b = FakeBot()
        self.assertFalse(D.run(b, dm(6, ""), "", True))

    def test_start_shows_latest_and_grouped(self):
        import bot
        self.assertTrue(bot.DRY_RUN)
        td = tempfile.mkdtemp(prefix="delist_bot_")
        saved = {n: getattr(bot, n) for n in ("RECENT_PATH", "MOD_PATH", "LOG_PATH", "STATE_PATH", "LOCK_PATH") if hasattr(bot, n)}
        for n, v in saved.items():
            setattr(bot, n, os.path.join(td, os.path.basename(v)))
        sent = []
        try:
            with mock.patch.object(D, "mode", return_value="public"), mock.patch.object(D, "SYNC", True), \
                    mock.patch.object(D, "FETCH_FN", lambda ex: FEEDS[ex]), \
                    mock.patch.object(bot, "send", side_effect=lambda t_, why, **k: sent.append(t_) or {"ok": True}), \
                    mock.patch.object(bot, "act", return_value={"ok": True}), \
                    mock.patch.object(bot, "api", return_value={"ok": True, "result": {}}):
                bot.process({}, {"update_id": 95, "message": dm(959595, "/start delistboard")})
        finally:
            for n, v in saved.items():
                setattr(bot, n, v)
        self.assertTrue(any("Exchange Delisting Board" in s for s in sent), sent)
        import free_tools_menu
        keys = [free_tools_menu._button_key(b) for _, _, btns in free_tools_menu.grouped() for b in btns]
        if D.is_on():
            self.assertIn("delistboard", keys)



class ReviewFixes(unittest.TestCase):
    """Kepler #2 review of the Delisting Board, using real feed fixtures (L3)."""
    def setUp(self):
        CFG["mode"] = "public"
        D.COOL.clear()
        D._cache.clear()
        D._fail.clear()
        fx = os.path.join(HERE, "delist_fixtures")
        self.data = {ex: json.load(open(os.path.join(fx, ex.lower() + ".json"))) for ex in ("Binance", "OKX", "Bybit")}
        D.FETCH_FN = lambda ex: self.data[ex]

    def tearDown(self):
        D.FETCH_FN = None

    def rows(self, ex):
        return D.parse(ex, self.data[ex])

    def test_pair_removals_not_spot(self):
        kinds = {r["title"]: r["kind"] for r in self.rows("Binance")}
        pairs = [k for t, k in kinds.items() if t.startswith("Notice of Removal of")]
        self.assertTrue(pairs)
        self.assertTrue(all(k.startswith("pair removal") for k in pairs), pairs)
        self.assertEqual(kinds["Binance Will Delist PNUT on 2026-12-16"], "spot")

    def test_okx_migrations_dropped(self):
        titles = " ".join(r["title"] for r in self.rows("OKX"))
        self.assertNotIn("migration", titles)
        self.assertNotIn("Repurchase", titles)

    def test_postponed_labelled(self):
        for ex in ("Binance", "OKX"):
            post = [r["kind"] for r in self.rows(ex) if "postpone" in r["title"].lower()]
            self.assertTrue(post, ex)
            self.assertTrue(all(k.startswith("update: postponed") for k in post), post)

    def test_long_title_coin_match_and_headline_wording(self):
        long_title = "Binance Alpha Will Remove " + ", ".join("TK%02d" % i for i in range(30)) + ", ZZEND"
        self.assertGreater(len(long_title), 160)
        rows = D.parse("Binance", {"data": {"catalogs": [{"articles": [
            {"code": "c" * 32, "title": long_title, "releaseDate": NOW_MS}]}]}})
        self.assertTrue(D._coin_match(rows[0]["full"], "ZZEND"))
        b = FakeBot()
        D.run(b, dm(77, "NOPE"), "NOPE", True)
        self.assertIn("headline mentions NOPE", b.sent[-1])
        self.assertIn("Not a safety all-clear", b.sent[-1])

    def test_over_limit_keeps_every_exchange(self):
        big = {}
        for ex in ("Binance", "OKX", "Bybit"):
            rows = [{"ex": ex, "title": ("T" * 150), "full": "T" * 150, "ts": 1798500000, "url": "https://www.okx.com/" + "u" * 120,
                     "kind": "spot"} for _ in range(6)]
            big[ex] = (rows, time.time())
        t = D.report("", big)
        self.assertLessEqual(D._u16(t), 4000)
        for ex in ("Binance", "OKX", "Bybit"):
            self.assertIn("\n" + ex + "\n", "\n" + t)

    def test_control_chars_stripped_from_url(self):
        self.assertEqual(D._safe_url("https://www.okx.com/help/\r\nx", {"www.okx.com"}), "https://www.okx.com/help/x")
        self.assertIsNone(D._safe_url("https://evil.example/x", {"www.okx.com"}))

    def test_failure_cached_briefly(self):
        calls = []
        def f(ex):
            calls.append(ex)
            raise RuntimeError("down")
        D.FETCH_FN = f
        for _ in range(2):
            with self.assertRaises(Exception):
                D.exchange_rows("OKX")
        self.assertEqual(calls, ["OKX"])


class Pass6Lows(unittest.TestCase):
    def test_long_urls_dropped_and_reply_within_limit(self):
        big = {}
        for ex in ("Binance", "OKX", "Bybit"):
            rows = [{"ex": ex, "title": "T" * 150, "full": "T" * 150, "ts": 1798500000,
                     "url": "https://www.okx.com/" + "u" * 1500, "kind": "spot"} for _ in range(6)]
            big[ex] = (rows, time.time())
        t = D.report("", big)
        self.assertLessEqual(D._u16(t), 4000)
        self.assertIsNone(D._safe_url("https://www.okx.com/" + "u" * 1500, {"www.okx.com"}))
        self.assertEqual(D._safe_url("https://www.okx.com/help/x", {"www.okx.com"}), "https://www.okx.com/help/x")

    def test_shared_deadline(self):
        D._cache.clear()
        D._fail.clear()
        gate = threading.Event()
        def slow(ex):
            gate.wait(10)
            raise RuntimeError("slow")
        D.FETCH_FN = slow
        old = D.TOTAL_DEADLINE
        D.TOTAL_DEADLINE = 3
        b = FakeBot()
        t0 = time.time()
        try:
            D._work(b, dm(91, "/delistboard"), "", True)
        finally:
            gate.set()   # let the slow fetch threads finish before the next test
            time.sleep(0.3)
            D.TOTAL_DEADLINE = old
            D.FETCH_FN = None
            D._fail.clear()
        self.assertLess(time.time() - t0, 5.5)
        self.assertIn("unknown", b.sent[-1])


if __name__ == "__main__":
    unittest.main(verbosity=2)
