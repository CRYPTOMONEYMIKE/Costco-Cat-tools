#!/usr/bin/env python3
"""Solana Momentum Board + $CCAT Pool Pulse (/momentum) tests. Offline fixtures, dry-run, temp state, no network."""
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
import json  # noqa: E402
import momentum_board_tg as C  # noqa: E402

_TEST_DIR = tempfile.mkdtemp(prefix="momentum_board_")
atexit.register(shutil.rmtree, _TEST_DIR, True)
atexit.register(shutil.rmtree, _BW, True)
for _name in ("RECENT_PATH", "MOD_PATH", "LOG_PATH", "STATE_PATH", "LOCK_PATH", "QUEUE_PATH", "LADDER_PATH"):
    if not hasattr(bot, _name):
        raise SystemExit("test setup: bot.%s is missing, refusing to run against live files" % _name)
    setattr(bot, _name, os.path.join(_TEST_DIR, os.path.basename(getattr(bot, _name))))
import features  # noqa: E402
features.POINTS_PATH = os.path.join(_TEST_DIR, "points.json")
C.HIST_DIR = os.path.join(_TEST_DIR, "momentum_board")
C.HIST_PATH = os.path.join(C.HIST_DIR, "ccat_pulse.json")
_LIVE_HIST = os.path.join(HERE, "data", "momentum_board", "ccat_pulse.json")

C.SYNC = True
NOW = 1798665000.0           # 2026-12-30 ~13:50 PT
C.NOW_FN = lambda: NOW
CALLS = []
CCAT = C.CCAT_MINT
COST = C.COST_MINT
CCAT_POOL = "3i9HGe74b5UBWBrgJSvVuJj2xL446EBTAwUGoLMNgELW"


def iso(ts):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts))


def mint(i):
    base = "So1anaMint%dxxxxxxxxxxxxxxxxxxxxxxxxxxxx" % i
    return base[:40].replace("0", "1").replace("l", "L").replace("I", "J").replace("O", "P")


def pool_addr(i):
    return ("Poo1Addr%dzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz" % i)[:43].replace("0", "2").replace("l", "L").replace("O", "P").replace("I", "J")


def pool(i, sym="TOK", base=None, quote="SOL", liq=100000, fdv=500000, v1=20000, v6=60000, v24=200000, c1=5, c6=10,
         c24=20, b1=60, s1=40, tr1=120, b24=1000, s24=900, tr24=800, age_h=30, dex="pumpswap", price=0.001, price_q=None,
         quote_usd=None, addr=None):
    base = base or mint(i)
    return {"id": "solana_" + (addr or pool_addr(i)), "type": "pool",
            "attributes": {"address": addr or pool_addr(i), "name": "%s / %s" % (sym, quote),
                           "pool_created_at": iso(NOW - age_h * 3600), "reserve_in_usd": None if liq is None else str(liq),
                           "fdv_usd": str(fdv), "market_cap_usd": None, "base_token_price_usd": str(price),
                           "base_token_price_quote_token": None if price_q is None else str(price_q),
                           "quote_token_price_usd": None if quote_usd is None else str(quote_usd),
                           "volume_usd": {"h1": str(v1), "h6": str(v6), "h24": str(v24)},
                           "price_change_percentage": {"h1": str(c1), "h6": str(c6), "h24": str(c24)},
                           "transactions": {"h1": {"buys": b1, "sells": s1, "buyers": b1, "sellers": s1, "unique_traders": tr1},
                                            "h24": {"buys": b24, "sells": s24, "buyers": b24, "sellers": s24, "unique_traders": tr24}}},
            "relationships": {"base_token": {"data": {"id": "solana_" + base, "type": "token"}},
                              "dex": {"data": {"id": dex, "type": "dex"}}}}


def listing(pools, syms=None):
    inc = []
    for p in pools:
        bid = p["relationships"]["base_token"]["data"]["id"]
        inc.append({"id": bid, "type": "token", "attributes": {"symbol": (syms or {}).get(bid, p["attributes"]["name"].split(" / ")[0])}})
    return {"data": pools, "included": inc}


def trades(rows):
    return {"data": [{"type": "trade", "attributes": {"kind": k, "volume_in_usd": str(u), "block_timestamp": iso(NOW - ago),
                                                      "tx_from_address": "WALLETSHOULDNEVERSHOW1111111111111111111", "is_anomalous": False}}
                     for k, u, ago in rows]}


def ohlcv(rows):
    return {"data": {"attributes": {"ohlcv_list": [[ts, c, c, c, c, v] for ts, c, v in rows]}}}


R = {}


def default_routes():
    R.clear()
    R[C.URL_TRENDING % 1] = listing([pool(1, "AAA", v1=50000, v6=60000, b1=80, s1=20, tr1=400, c1=12, liq=300000),
                                     pool(2, "BBB", v1=100, v6=6000, b1=5, s1=30, tr1=20, c1=-8, liq=5000, age_h=2),
                                     pool(3, "CCC", age_h=200)])
    R[C.URL_TRENDING % 2] = listing([pool(4, "DDD", age_h=10, liq=20000), pool(12, "EEE", age_h=5, liq=4000)])
    R[C.URL_TOPVOL] = listing([pool(5, "JUNK", liq=0.03, v24=5e8, b24=5000, s24=5000),
                               pool(6, "SOL", liq=15e6, fdv=9e10, v24=5e7, b24=40000, s24=40000),
                               pool(7, "MID", liq=200000, v24=1e6, b24=500, s24=400),
                               pool(8, "DEAD", liq=200000, v1=0, v24=1e6, b24=9000, s24=9000)])
    R[C.URL_TOKEN_POOLS % CCAT] = listing([pool(9, "CCAT", base=CCAT, quote="COST", addr=CCAT_POOL, liq=7138.86, fdv=7048,
                                                v1=0, v6=0, v24=0, c1=0, c6=0, c24=0, b1=0, s1=0, tr1=0, b24=0, s24=0, tr24=0,
                                                price=7.048e-06, price_q=6.5336e-09, quote_usd=1078.74, dex="meteora-dbc")])
    R[C.URL_TOKEN_POOLS % COST] = listing([pool(10, "COST", base=COST, quote="USDC", liq=75558, c24=-0.72),
                                           pool(11, "COST", base=COST, quote="SOL", liq=9502, c24=-1.69)])
    R[C.URL_TRADES % CCAT_POOL] = trades([])
    R[C.URL_OHLCV % CCAT_POOL] = ohlcv([(NOW - 86400 * 3, 7.1e-06, 43.1), (NOW - 86400 * 20, 7.2e-06, 135.9)])


ERR = {}


def fake_fetch(url):
    CALLS.append(url)
    if url in ERR:
        raise ERR[url]
    if url not in R:
        raise RuntimeError("no fixture for " + url)
    return json.dumps(R[url])


class FakeB:
    def __init__(self, admin=True):
        self.admin = admin
        self.acts, self.sent, self.logs = [], [], []
        self.CHAT_ID = -100

    def act(self, method, why, **p):
        self.acts.append((method, why, p))
        return {"ok": True, "result": {"message_id": 5}}

    def send(self, text, why, reply_to=None, thread=None, chat_id=None, reply_markup=None):
        self.sent.append({"text": text, "why": why, "chat_id": chat_id, "markup": reply_markup})
        return {"ok": True, "result": {"message_id": 6}}

    def msg_thread(self, msg):
        return None

    def is_privileged(self, msg):
        return self.admin

    def log(self, action, **kw):
        self.logs.append((action, kw))


def dm(uid, text=""):
    return {"message_id": 1, "from": {"id": uid, "first_name": "t"}, "chat": {"id": uid, "type": "private"}, "text": text}


def gmsg(uid, chat=-100):
    return {"message_id": 2, "from": {"id": uid, "first_name": "t"}, "chat": {"id": chat, "type": "supergroup"}, "text": "/momentum"}


def cb(uid, data, private=True):
    return {"id": "c%d" % uid, "from": {"id": uid, "first_name": "t"}, "data": data,
            "message": {"message_id": 77, "chat": {"id": uid if private else -100, "type": "private" if private else "supergroup"}}}


class Base(unittest.TestCase):
    def setUp(self):
        C.FETCH_FN = fake_fetch
        C.clear_cache()
        C.COOL.clear()
        C.GROUP_COOL.clear()
        C._TAP.clear()
        CALLS.clear()
        ERR.clear()
        default_routes()
        shutil.rmtree(C.HIST_DIR, ignore_errors=True)
        self._mode = mock.patch.object(C, "mode", return_value="admins")
        self._mode.start()
        self.addCleanup(self._mode.stop)


class Parsing(Base):
    def test_parse_pool_fields(self):
        p = C.parse_pool(pool(1, "AAA"), {}, NOW)
        self.assertEqual(p["symbol"], "AAA")
        self.assertEqual(p["mint"], mint(1))
        self.assertAlmostEqual(p["age_h"], 30, places=3)
        self.assertEqual((p["b1"], p["s1"], p["tr1"]), (60, 40, 120))
        self.assertEqual(p["dex"], "pumpswap")

    def test_symbol_cleaned_no_links_or_markup(self):
        x = pool(1, "AAA")
        lst = listing([x], {"solana_" + mint(1): "<b>t.me/scam</b>\nhttps://evil"})
        p = C.parse_pool_list(lst, NOW)[0]
        self.assertNotIn("<", p["symbol"])
        self.assertNotIn("/", p["symbol"])
        self.assertNotIn(":", p["symbol"])
        self.assertLessEqual(len(p["symbol"]), 12)

    def test_bad_numbers_unknown(self):
        x = pool(1)
        x["attributes"]["reserve_in_usd"] = "NaN"
        x["attributes"]["volume_usd"]["h1"] = "-5"
        x["attributes"]["price_change_percentage"]["h24"] = "-500"
        x["attributes"]["transactions"]["h1"]["buys"] = True
        p = C.parse_pool(x, {}, NOW)
        self.assertIsNone(p["liq"])
        self.assertIsNone(p["v1"])
        self.assertIsNone(p["c24"])
        self.assertIsNone(p["b1"])
        self.assertIn("pool cash unknown", C.flags(p))
        self.assertIn("unknown", C.row_text(1, p))

    def test_bad_pool_address_dropped(self):
        x = pool(1)
        x["attributes"]["address"] = "not a pool"
        self.assertIsNone(C.parse_pool(x, {}, NOW))
        self.assertIsNone(C.parse_pool("junk", {}, NOW))
        with self.assertRaises(C.InvalidData):
            C.parse_pool_list({"nope": 1})

    def test_duplicate_pools_dropped_in_list(self):
        self.assertEqual(len(C.parse_pool_list(listing([pool(1), pool(1)]), NOW)), 1)


class Scoring(Base):
    def p(self, **kw):
        return C.parse_pool(pool(1, **kw), {}, NOW)

    def test_hot_pool_scores_high(self):
        sc, parts = C.momentum(self.p(v1=50000, v6=60000, b1=50, s1=50, tr1=400, c1=12, liq=300000))
        self.assertEqual(parts, {"speed": 35, "traders": 30, "two_sided": 20, "pool": 15})
        self.assertEqual(sc, 100)
        self.assertIn("Very busy", C.label(sc))
        self.assertNotIn("\U0001F525", C.label(sc))

    def test_quiet_pool_scores_low(self):
        sc, parts = C.momentum(self.p(v1=0, v6=0, b1=0, s1=0, tr1=0, c1=-30, liq=500))
        self.assertEqual(sc, 0)
        self.assertIn("Quiet", C.label(sc))

    def test_speed_capped_on_tiny_volume(self):
        _sc, parts = C.momentum(self.p(v1=400, v6=600))
        self.assertLessEqual(parts["speed"], 9)

    def test_buy_share_needs_5_trades(self):
        _sc, parts = C.momentum(self.p(b1=3, s1=0))
        self.assertEqual(parts["two_sided"], 0)

    def test_labels(self):
        self.assertIn("Busy", C.label(45))
        self.assertIn("Slowing", C.label(25))
        for sc in (0, 25, 45, 70, 100):
            self.assertNotIn("Hot", C.label(sc))
        self.assertIn("Quiet", C.label(24))

    def test_flags(self):
        f = C.flags(self.p(liq=5000, fdv=500000, age_h=2, b1=10, s1=40, c24=900, c6=-60, v24=400000, dex="pump-fun"))
        joined = "; ".join(f)
        for s in ("thin pool", "FDV 100x pool cash", "under 6 hours old", "sellers outnumber buyers", "already up",
                  "down -60.0% in 6h", "24h volume 80x pool cash", "launch curve"):
            self.assertIn(s, joined)

    def test_fdv_flag_skipped_for_deep_pools(self):
        self.assertFalse(any("FDV" in f for f in C.flags(self.p(liq=15e6, fdv=9e10))))

    def test_one_sided_flag(self):
        self.assertTrue(any("one-sided" in f for f in C.flags(self.p(b1=95, s1=3))))
        self.assertFalse(any("one-sided" in f for f in C.flags(self.p(b1=60, s1=40))))

    def test_fake_ccat_flagged_official_not(self):
        fake = C.parse_pool(pool(1, "CCAT"), {}, NOW)
        self.assertTrue(any("NOT official" in f for f in C.flags(fake)))
        real = C.parse_pool(pool(2, "CCAT", base=CCAT), {}, NOW)
        self.assertFalse(any("NOT official" in f for f in C.flags(real)))

    def test_split_move(self):
        self.assertAlmostEqual(C.split_move(10.0, 10.0), 0.0, places=6)
        self.assertAlmostEqual(C.split_move(0.0, -0.72), 0.7252, places=3)
        self.assertIsNone(C.split_move(None, 1))
        self.assertIsNone(C.split_move(1, -100))

    def test_pct_big_numbers(self):
        self.assertEqual(C._pct(1929.4), "+1,929%")
        self.assertEqual(C._pct(-5.04), "-5.0%")
        self.assertEqual(C._pct(None), "unknown")


class Boards(Base):
    def test_hot_board_ranked_and_flagged(self):
        t = C.board("hot")
        self.assertIn("Busy now on Solana", t)
        self.assertLess(t.index("$AAA"), t.index("$CCC"))
        self.assertLess(t.index("$CCC"), t.index("$BBB"))
        self.assertIn("NOT a safety check and NOT a buy signal", t)
        self.assertIn("/rugscore", t)
        self.assertIn("Source: GeckoTerminal", t)
        self.assertIn("PT", t)
        self.assertNotIn("http", t)

    def test_fresh_board_filters_age_and_cash(self):
        t = C.board("fresh")
        self.assertIn("$AAA", t)       # 30h, $300K
        self.assertIn("$DDD", t)       # page 2, 10h, $20K
        self.assertNotIn("$CCC", t)    # 200h old
        self.assertIn("$BBB", t)       # exactly $5K: kept (>= FRESH_MIN_LIQ)
        self.assertNotIn("$EEE", t)    # page 2, $4K: under FRESH_MIN_LIQ
        self.assertIn(C.URL_TRENDING % 2, CALLS)

    def test_fresh_board_survives_page2_failure(self):
        ERR[C.URL_TRENDING % 2] = RuntimeError("429")
        t = C.board("fresh")
        self.assertIn("$AAA", t)

    def test_most_traded_drops_junk(self):
        t = C.board("top")
        self.assertIn("$SOL", t)
        self.assertIn("$MID", t)
        self.assertNotIn("$JUNK", t)
        self.assertNotIn("$DEAD", t)
        self.assertLess(t.index("$SOL"), t.index("$MID"))

    def test_dedupe_by_token_keeps_deepest(self):
        a = C.parse_pool(pool(1, liq=1000), {}, NOW)
        b = C.parse_pool(pool(2, base=mint(1), liq=9000), {}, NOW)
        out = C.dedupe_by_token([a, b])
        self.assertEqual([x["pool"] for x in out], [b["pool"]])

    def test_board_rows_capped(self):
        R[C.URL_TRENDING % 1] = listing([pool(i, "T%d" % i) for i in range(1, 20)])
        t = C.board("hot")
        self.assertEqual(t.count(" old \u00B7 CA "), C.BOARD_ROWS)

    def test_empty_board(self):
        R[C.URL_TRENDING % 1] = listing([])
        self.assertIn("Nothing matches", C.board("hot"))

    def test_cache_reused(self):
        C.board("hot")
        n = len(CALLS)
        C.board("hot")
        self.assertEqual(len(CALLS), n)

    def test_failure_unknown_then_failure_cached(self):
        ERR[C.URL_TRENDING % 1] = RuntimeError("down")
        self.assertEqual(C.screen("hot"), C.UNKNOWN)
        n = len(CALLS)
        self.assertEqual(C.screen("hot"), C.UNKNOWN)
        self.assertEqual(len(CALLS), n)   # failed URL not retried inside PART_FAIL_TTL

    def test_stale_copy_labelled(self):
        global NOW
        C.board("hot")
        old = NOW
        try:
            NOW = old + 600
            ERR[C.URL_TRENDING % 1] = RuntimeError("429")
            t = C.board("hot")
            self.assertIn("showing data from 10 min ago", t)
            NOW = old + C.STALE_MAX + 5
            C._fail.clear()
            with self.assertRaises(RuntimeError):
                C.board("hot")
        finally:
            NOW = old

    def test_group_text_names_no_coins(self):   # v2 H1
        t = C.group_text()
        self.assertTrue(t.splitlines()[2].startswith("\u26A0\uFE0F Activity only, NOT a buy list"))
        for sym in ("$AAA", "$BBB", "$CCC", "Very busy", "/100", "Hot"):
            self.assertNotIn(sym, t)
        self.assertEqual(CALLS, [])

    def test_how(self):
        self.assertIn("NOT", C.screen("how").upper())
        self.assertEqual(CALLS, [])


class Pulse(Base):
    def test_no_trades_pulse(self):
        t = C.ccat_pulse()
        self.assertIn("$CCAT Pool Pulse", t)
        self.assertIn("Pool cash: $7.1K", t)
        self.assertIn("no $CCAT trades", t)
        self.assertIn("follows COST (-0.7%)", t)
        self.assertIn("no trades in the last 24 hours", t)
        self.assertIn(CCAT, t)
        self.assertIn("days with no trades are skipped", t)
        self.assertIn("$7.048e-06", t)   # 6.5336e-09 COST x $1078.74

    def test_pulse_with_trades_split_and_big_trades(self):
        R[C.URL_TOKEN_POOLS % CCAT]["data"][0]["attributes"].update(
            {"price_change_percentage": {"h1": "1", "h6": "2", "h24": "8.9"},
             "transactions": {"h1": {"buys": 1, "sells": 0, "unique_traders": 1},
                              "h24": {"buys": 3, "sells": 2, "unique_traders": 4}},
             "volume_usd": {"h1": "50", "h6": "50", "h24": "260"}})
        R[C.URL_TOKEN_POOLS % COST]["data"][0]["attributes"]["price_change_percentage"]["h24"] = "-1"
        R[C.URL_TRADES % CCAT_POOL] = trades([("buy", 120, 600), ("sell", 80, 7200), ("buy", 30, 3600 * 5),
                                              ("sell", 5, 90000), ("buy", 1, 60)])
        t = C.ccat_pulse()
        self.assertIn("24h move split: COST -1.0% \u00B7 $CCAT vs COST +10.0%", t)
        self.assertIn("$151 bought, $80 sold", t)
        self.assertIn("65% buying", t)
        self.assertIn("buy  $120 \u00B7 10m ago", t)
        self.assertIn("sell $80 \u00B7 2h ago", t)
        self.assertNotIn("$5 ", t)                       # older than 24h left out
        self.assertNotIn("WALLETSHOULDNEVERSHOW", t)
        self.assertIn("Turnover: 3.6%", t)

    def test_anomalous_trades_ignored(self):
        d = trades([("buy", 999999, 60)])
        d["data"][0]["attributes"]["is_anomalous"] = True
        self.assertEqual(C.parse_trades(d, NOW), ([], True, None))
        self.assertIsNone(C.parse_trades({"x": 1}, NOW))

    def test_cost_failure_still_shows_pulse(self):
        ERR[C.URL_TOKEN_POOLS % COST] = RuntimeError("down")
        ERR[C.URL_TRADES % CCAT_POOL] = RuntimeError("down")
        ERR[C.URL_OHLCV % CCAT_POOL] = RuntimeError("down")
        t = C.ccat_pulse()
        self.assertIn("24h move split: unknown", t)
        self.assertIn("Big trades: unknown", t)

    def test_no_official_pool_unknown(self):
        R[C.URL_TOKEN_POOLS % CCAT] = listing([pool(1, "CCAT")])   # copycat only
        self.assertEqual(C.screen("ccat"), C.UNKNOWN)

    def test_pick_pool_prefers_cost_quote(self):
        a = C.parse_pool(pool(1, "CCAT", base=CCAT, quote="SOL", liq=90000), {}, NOW)
        b = C.parse_pool(pool(2, "CCAT", base=CCAT, quote="COST", liq=7000), {}, NOW)
        self.assertEqual(C.pick_ccat_pool([a, b])["pool"], b["pool"])

    def test_snapshot_gap_prune_and_trend(self):
        global NOW
        old = NOW
        try:
            C.ccat_pulse()
            self.assertEqual(len(C.load_hist()), 1)
            C.clear_cache()
            NOW = old + 600
            C.ccat_pulse()
            self.assertEqual(len(C.load_hist()), 1)        # under HIST_MIN_GAP
            C.clear_cache()
            NOW = old + 86400
            R[C.URL_TOKEN_POOLS % CCAT]["data"][0]["attributes"]["reserve_in_usd"] = "7852.7"
            t = C.ccat_pulse()
            self.assertIn("Pool cash vs 24 hours ago: +10.0% ($7.1K then)", t)
            self.assertEqual(len(C.load_hist()), 2)
            rows = C.load_hist()
            self.assertEqual(set(rows[0]), {"t", "pool", "price", "liq", "v24"})   # pool-level only
            C.clear_cache()
            NOW = old + C.HIST_KEEP_SECONDS + 86400 * 2
            C.ccat_pulse()
            self.assertEqual(len(C.load_hist()), 1)        # old rows pruned
        finally:
            NOW = old

    def test_corrupt_history_ignored(self):
        os.makedirs(C.HIST_DIR, exist_ok=True)
        with open(C.HIST_PATH, "w") as f:
            f.write("{not json")
        self.assertIn("$CCAT Pool Pulse", C.ccat_pulse())

    def test_tests_never_touch_live_history(self):
        self.assertNotEqual(os.path.realpath(C.HIST_PATH), os.path.realpath(_LIVE_HIST))


class Fetching(Base):
    def test_ok_url(self):
        self.assertTrue(C._ok_url(C.URL_TRENDING % 1))
        for u in ("http://api.geckoterminal.com/x", "https://evil.com/api", "https://api.geckoterminal.com.evil.com/",
                  "https://user@api.geckoterminal.com/", "https://api.geckoterminal.com:8443/"):
            self.assertFalse(C._ok_url(u), u)

    def test_real_fetch_refuses_bad_url(self):
        C.FETCH_FN = None
        with self.assertRaises(ValueError):
            C._fetch("https://evil.com/")

    def test_api_error_object_rejected(self):
        R[C.URL_TRENDING % 1] = {"errors": [{"status": "404"}]}
        self.assertEqual(C.screen("hot"), C.UNKNOWN)

    def test_pace_waits_between_calls(self):
        C._last_call[0] = time.monotonic()
        t0 = time.monotonic()
        C._pace()
        self.assertGreaterEqual(time.monotonic() - t0, C.MIN_CALL_GAP - 0.05)

    def test_config_limits(self):
        with mock.patch("builtins.open", mock.mock_open(read_data=json.dumps(
                {"momentum_board": {"mode": "public", "cache_seconds": 1, "group_cooldown_seconds": "x", "user_cooldown_seconds": float("inf")}}))):
            c = C.cfg()
        self.assertEqual(c["cache_seconds"], 30.0)
        self.assertEqual(c["group_cooldown_seconds"], 300.0)
        self.assertEqual(c["user_cooldown_seconds"], 10.0)


SEED = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
KEYLIKE = "4" + "Zx9" * 29


class RunAndButtons(Base):
    def test_admin_dm_default_hot_with_buttons(self):
        B = FakeB()
        self.assertTrue(C.run(B, dm(5, "/momentum"), "", True))
        self.assertIn("Busy now on Solana", B.sent[-1]["text"])
        datas = [b["callback_data"] for row in B.sent[-1]["markup"]["inline_keyboard"] for b in row]
        self.assertEqual(datas, ["mom:hot", "mom:fresh", "mom:top", "mom:ccat", "mom:how"])

    def test_dm_args(self):
        for arg, want in (("ccat", "$CCAT Pool Pulse"), ("fresh", "Fresh launches"), ("TOP", "Most traded"), ("how", "How to read")):
            B = FakeB()
            C.COOL.clear()
            C.run(B, dm(5), arg, True)
            self.assertIn(want, B.sent[-1]["text"], arg)

    def test_unknown_arg_usage_no_network(self):
        B = FakeB()
        C.run(B, dm(5), "pepe", True)
        self.assertIn("/momentum fresh", B.sent[-1]["text"])
        self.assertEqual(CALLS, [])

    def test_non_admin_ignored_in_admins_mode(self):
        B = FakeB(admin=False)
        self.assertFalse(C.run(B, dm(5), "", True))
        self.assertEqual(B.sent, [])
        self.assertEqual(CALLS, [])

    def test_off_mode_ignored(self):
        with mock.patch.object(C, "mode", return_value="off"):
            self.assertFalse(C.run(FakeB(), dm(5), "", True))
            self.assertFalse(C.handles("momentum"))

    def test_public_mode_member_allowed(self):
        with mock.patch.object(C, "mode", return_value="public"):
            B = FakeB(admin=False)
            self.assertTrue(C.run(B, dm(5), "", True))
            self.assertIn("Busy now", B.sent[-1]["text"])

    def test_member_cooldown(self):
        with mock.patch.object(C, "mode", return_value="public"):
            B = FakeB(admin=False)
            C.run(B, dm(5), "", True)
            C.run(B, dm(5), "", True)
            self.assertIn("One moment", B.sent[-1]["text"])
            C.run(B, dm(5), "", True)
            self.assertEqual(sum("One moment" in s["text"] for s in B.sent), 1)

    def test_group_compact_post_with_private_button_and_rate_limit(self):
        B = FakeB()
        C.run(B, gmsg(5), "", False)
        self.assertEqual(len(B.sent), 1)
        self.assertIn("NOT a buy list", B.sent[0]["text"])
        self.assertNotIn("$AAA", B.sent[0]["text"])
        self.assertEqual(CALLS, [])                          # v2 H1: group post needs no market data
        self.assertEqual(B.sent[0]["markup"]["inline_keyboard"][0][0]["url"], "https://t.me/CostcopussycatCCAT_bot?start=momentum")
        C.run(B, gmsg(6), "", False)
        C.run(B, gmsg(5), "ccat", False)
        self.assertEqual(len(B.sent), 1)                     # one group post per window, nothing else
        self.assertIn("momentum_group_rate_limited", [a for a, _ in B.logs])
        C.run(B, gmsg(5, chat=-200), "", False)
        self.assertEqual(len(B.sent), 2)                     # cooldown is per chat

    def test_secret_refused_dm_and_group(self):
        for private in (True, False):
            for secret in (SEED, KEYLIKE):
                B = FakeB()
                CALLS.clear()
                msg = dm(5) if private else gmsg(5)
                self.assertTrue(C.run(B, msg, secret, private))
                self.assertTrue(any(a[0] == "deleteMessage" for a in B.acts) or any(a == "WOULD_deleteMessage" for a, _ in B.logs))
                self.assertTrue(any("STOP" in s["text"] for s in B.sent))
                self.assertFalse(any(secret[:20] in repr(x) for x in (B.sent, B.acts, B.logs)))
                self.assertEqual(CALLS, [])

    def test_view_words_never_secret(self):
        for w in C.ARG_VIEWS:
            self.assertFalse(C._pasted_secret(w))

    def test_mod_hooks(self):
        self.assertFalse(C.mod_input_ok("anything"))
        self.assertIsNone(C.redact_for_log("x"))
        self.assertTrue(C.handles("hotboard"))

    def test_callback_edits_in_private(self):
        B = FakeB()
        self.assertTrue(C.on_callback(B, cb(5, "mom:ccat")))
        edits = [a for a in B.acts if a[0] == "editMessageText"]
        self.assertEqual(len(edits), 1)
        self.assertIn("$CCAT Pool Pulse", edits[0][2]["text"])
        self.assertEqual(edits[0][2]["message_id"], 77)

    def test_callback_fast_double_tap_edits_once(self):
        B = FakeB()
        t = [100.0]
        with mock.patch.object(C, "CLOCK", lambda: t[0]):
            C.on_callback(B, cb(5, "mom:hot"))
            t[0] += 0.2
            C.on_callback(B, cb(5, "mom:fresh"))
        self.assertEqual(len([a for a in B.acts if a[0] == "editMessageText"]), 1)

    def test_callback_in_group_opens_private(self):
        B = FakeB()
        C.on_callback(B, cb(5, "mom:hot", private=False))
        self.assertEqual(B.acts[0][2].get("url"), "https://t.me/CostcopussycatCCAT_bot?start=momentum")
        self.assertFalse(any(a[0] == "editMessageText" for a in B.acts))
        self.assertEqual(CALLS, [])

    def test_callback_non_admin_refused(self):
        B = FakeB(admin=False)
        C.on_callback(B, cb(5, "mom:hot"))
        self.assertIn("switched off", B.acts[0][2].get("text", ""))
        self.assertEqual(CALLS, [])

    def test_callback_unknown_data(self):
        B = FakeB()
        self.assertTrue(C.on_callback(B, cb(5, "mom:evil")))
        self.assertFalse(C.on_callback(B, cb(5, "other:x")))
        self.assertEqual(CALLS, [])

    def test_guided_tools_registration(self):
        import guided_tools
        self.assertIn("momentum_board_tg", guided_tools.TOOL_MODULES)
        self.assertEqual(guided_tools.KNOWN_COMMANDS["momentum_board_tg"], ("momentum", "hotboard"))
        self.assertTrue(guided_tools.owns_callback("mom:hot"))


class V2Fixes(Base):
    """One or more tests per item of Kepler #2's v1 review (H1, M1-M4, L1-L9)."""

    def p(self, i=1, **kw):
        return C.parse_pool(pool(i, **kw), {}, NOW)

    # H1 -------------------------------------------------------------------------------------------------------
    def test_h1_group_post_any_args_no_coin_list(self):
        for arg in ("", "hot", "fresh", "ccat", "asdf"):
            C.GROUP_COOL.clear()
            B = FakeB()
            C.run(B, gmsg(5), arg, False)
            self.assertEqual(len(B.sent), 1, arg)
            t = B.sent[0]["text"]
            self.assertIn("NOT a buy list", t)
            self.assertNotIn("$", t.replace("$CCAT", ""))
            self.assertEqual(B.sent[0]["markup"]["inline_keyboard"][0][0]["url"], "https://t.me/CostcopussycatCCAT_bot?start=momentum")
        self.assertEqual(CALLS, [])

    def test_h1_boards_start_with_not_a_buy_list(self):
        for v in ("hot", "fresh", "top"):
            lines = C.board(v).splitlines()
            self.assertTrue(lines[1].startswith("\u26A0\uFE0F Activity only, NOT a buy list"), v)
            self.assertIn("check the CA", lines[1])
        self.assertIn("NOT a buy list", C.how_text().splitlines()[2])

    # M1 -------------------------------------------------------------------------------------------------------
    def test_m1_price_change_gives_no_points(self):
        a = C.momentum(self.p(c1=50))[0]
        b = C.momentum(self.p(c1=-3))[0]
        self.assertEqual(a, b)

    def test_m1_heavy_buying_scores_less_than_balanced(self):
        bal = C.momentum(self.p(b1=50, s1=50))[1]["two_sided"]
        heavy = C.momentum(self.p(b1=80, s1=20))[1]["two_sided"]
        self.assertEqual(bal, 20)
        self.assertLess(heavy, bal)

    def test_m1_one_sided_gets_zero(self):
        self.assertEqual(C.momentum(self.p(b1=95, s1=4))[1]["two_sided"], 0)
        self.assertEqual(C.momentum(self.p(b1=4, s1=95))[1]["two_sided"], 0)

    def test_m1_serious_flags_capped_and_sorted_last(self):
        hot_but_thin = self.p(1, liq=9000, v1=90000, v6=60000, tr1=900, b1=50, s1=50)
        clean = self.p(2, liq=20000, v1=100, v6=6000, tr1=5, b1=3, s1=3)
        self.assertTrue(C.has_serious(hot_but_thin))
        self.assertFalse(C.has_serious(clean))
        self.assertLessEqual(C.momentum(hot_but_thin)[0], C.SERIOUS_CAP)
        self.assertIn("capped: serious flag", C.row_text(1, hot_but_thin))
        self.assertEqual([x["pool"] for x in C.sort_rows([hot_but_thin, clean])], [clean["pool"], hot_but_thin["pool"]])
        for kw in ({"dex": "pump-fun"}, {"c24": 900}, {"v24": 100000 * 60}, {"b1": 95, "s1": 3}):
            self.assertTrue(C.has_serious(self.p(**kw)), kw)
        self.assertTrue(C.has_serious(C.parse_pool(pool(3, "CCAT"), {}, NOW)))

    # M2 -------------------------------------------------------------------------------------------------------
    def test_m2_fake_ccat_flag_first_never_cut(self):
        fake = C.parse_pool(pool(1, "CCAT", liq=3000, fdv=900000, age_h=1, dex="pump-fun", c24=900, b1=95, s1=3,
                                 v24=900000, c6=-70), {}, NOW)
        fl = C.flags(fake)
        self.assertGreater(len(fl), 4)
        self.assertTrue(fl[0].startswith("FAKE:"))
        self.assertIn("NOT official $CCAT", C.row_text(1, fake))

    # M3 -------------------------------------------------------------------------------------------------------
    def test_m3_unknown_arg_in_group_uses_cooldown_and_no_usage(self):
        B = FakeB()
        C.run(B, gmsg(5), "asdf", False)
        C.run(B, gmsg(5), "asdf", False)
        C.run(B, gmsg(6), "qwerty", False)
        self.assertEqual(len(B.sent), 1)
        self.assertNotIn("/momentum fresh", B.sent[0]["text"])
        self.assertEqual([a for a, _ in B.logs].count("momentum_group_rate_limited"), 2)

    def test_m3_unknown_arg_in_dm_still_gets_usage(self):
        B = FakeB()
        C.run(B, dm(5), "asdf", True)
        self.assertIn("/momentum fresh", B.sent[-1]["text"])

    # M4 -------------------------------------------------------------------------------------------------------
    def test_m4_full_trade_list_not_labelled_24h(self):
        rows = [("buy" if i % 2 else "sell", 10 + i, 60 + i * 30) for i in range(C.TRADES_CAP)]
        R[C.URL_TRADES % CCAT_POOL] = trades(rows)
        R[C.URL_TOKEN_POOLS % CCAT]["data"][0]["attributes"]["transactions"]["h24"].update({"buys": 900, "sells": 900})
        t = C.ccat_pulse()
        self.assertIn("Buy vs sell dollars (last %d trades, since " % C.TRADES_CAP, t)
        self.assertIn("Biggest trades (last %d trades, since " % C.TRADES_CAP, t)
        self.assertNotIn("dollars (24h)", t)

    def test_m4_short_trade_list_is_24h(self):
        R[C.URL_TRADES % CCAT_POOL] = trades([("buy", 50, 600), ("sell", 20, 1200)])
        R[C.URL_TOKEN_POOLS % CCAT]["data"][0]["attributes"]["transactions"]["h24"].update({"buys": 1, "sells": 1})
        t = C.ccat_pulse()
        self.assertIn("Buy vs sell dollars (24h)", t)
        tl, complete, oldest = C.parse_trades(R[C.URL_TRADES % CCAT_POOL], NOW)
        self.assertTrue(complete)
        self.assertEqual(oldest, NOW - 1200)

    # L1 -------------------------------------------------------------------------------------------------------
    def test_l1_redirect_handler(self):
        import urllib.error
        h = C._SameHostRedirect()

        class Req:
            full_url = C.URL_TRENDING % 1
        with self.assertRaises(urllib.error.HTTPError):
            h.redirect_request(Req(), None, 302, "x", {}, "https://evil.example/x")
        C._deadline.at = time.monotonic() - 1
        try:
            with self.assertRaises(C.DeadlineHit):
                h.redirect_request(Req(), None, 302, "x", {}, C.URL_TRENDING % 2)
        finally:
            C._deadline.at = None
        import inspect
        self.assertNotIn(".timeout =", inspect.getsource(C._SameHostRedirect))

    # L2 -------------------------------------------------------------------------------------------------------
    def test_l2_own_deadline_not_remembered_as_failure(self):
        ERR[C.URL_TRENDING % 1] = C.DeadlineHit("ours")
        with self.assertRaises(C.DeadlineHit):
            C.board("hot")
        self.assertNotIn(C.URL_TRENDING % 1, C._fail)
        ERR.clear()
        self.assertIn("Busy now", C.board("hot"))

    def test_l2_real_failure_remembered(self):
        ERR[C.URL_TRENDING % 1] = RuntimeError("HTTP 500")
        with self.assertRaises(RuntimeError):
            C.board("hot")
        self.assertIn(C.URL_TRENDING % 1, C._fail)

    # L3 -------------------------------------------------------------------------------------------------------
    def test_l3_pacing_gap(self):
        self.assertGreaterEqual(C.MIN_CALL_GAP, 2.0)

    # L4 -------------------------------------------------------------------------------------------------------
    def test_l4_shows_fetch_time_not_reply_time(self):
        global NOW
        old = NOW
        try:
            C.board("hot")
            NOW = old + 100          # still inside cache_seconds
            t = C.board("hot")
            self.assertIn("Data fetched %s" % C._when_pt(old), t)
            self.assertNotIn("Source is busy", t)
        finally:
            NOW = old

    # L5 -------------------------------------------------------------------------------------------------------
    def test_l5_text_time_in_history_ignored(self):
        os.makedirs(C.HIST_DIR, exist_ok=True)
        with open(C.HIST_PATH, "w") as f:
            json.dump([{"t": str(NOW - 100), "liq": 1}, {"t": True, "liq": 1}, {"t": NOW - 7200, "liq": 5000, "pool": CCAT_POOL},
                       "junk"], f)
        rows = C.load_hist()
        self.assertEqual(len(rows), 1)
        self.assertIsInstance(rows[0]["t"], float)
        self.assertIn("$CCAT Pool Pulse", C.ccat_pulse())

    def test_l5_trend_only_same_pool(self):
        rows = [{"t": NOW - 86400, "liq": 1000.0, "pool": "OtherPool"}, {"t": NOW - 86400, "liq": 5000.0, "pool": CCAT_POOL}]
        self.assertIn("($5.0K then)", C.liq_trend(rows, 5500.0, NOW, CCAT_POOL))
        self.assertIsNone(C.liq_trend(rows[:1], 5500.0, NOW, CCAT_POOL))

    # L6 -------------------------------------------------------------------------------------------------------
    def test_l6_fallback_pool_used(self):
        ERR[C.URL_TOKEN_POOLS % CCAT] = RuntimeError("HTTP 429")
        x = R[C.URL_TOKEN_POOLS % CCAT]["data"][0]
        R[C.URL_POOL % C.CCAT_POOL_FALLBACK] = {"data": x}
        t = C.ccat_pulse()
        self.assertIn("$CCAT Pool Pulse", t)
        self.assertIn(C.URL_POOL % C.CCAT_POOL_FALLBACK, CALLS)

    def test_l6_fallback_rejects_wrong_mint(self):
        ERR[C.URL_TOKEN_POOLS % CCAT] = RuntimeError("HTTP 429")
        R[C.URL_POOL % C.CCAT_POOL_FALLBACK] = {"data": pool(1, "CCAT", addr=CCAT_POOL)}
        self.assertEqual(C.screen("ccat"), C.UNKNOWN)

    # L7 -------------------------------------------------------------------------------------------------------
    def test_l7_formatting(self):
        self.assertEqual(C._price(1234.5), "$1,234.50")
        self.assertEqual(C._short_num(5000.4), "5000")
        self.assertEqual(C._short_num(12.6), "13")
        self.assertEqual(C._short_num(3.25), "3.2")
        R[C.URL_TRADES % CCAT_POOL] = trades([("buy", 50, 59.9 * 60), ("sell", 20, 119.9 * 60)])
        R[C.URL_TOKEN_POOLS % CCAT]["data"][0]["attributes"]["transactions"]["h24"].update({"buys": 1, "sells": 1})
        t = C.ccat_pulse()
        self.assertIn("$50 \u00B7 59m ago", t)
        self.assertIn("$20 \u00B7 1h ago", t)

    # L8 -------------------------------------------------------------------------------------------------------
    def test_l8_launch_curve_ids(self):
        for dex in ("pump-fun", "meteora-dbc", "raydium-launchlab", "moonshot", "moonit", "letsbonk-fun", "boop-fun", "bags-fm"):
            self.assertIn("still on a launch curve", C.flags(self.p(dex=dex)), dex)
        for dex in ("pumpswap", "raydium", "meteora", "orca"):
            self.assertNotIn("still on a launch curve", C.flags(self.p(dex=dex)), dex)
        self.assertNotIn("letsbonk", C.LAUNCH_CURVE_DEXES)

    # L9: the bot-wide secret test (Integration.test_pasted_secret_deleted_not_echoed) is kept unchanged.
    def test_l9_secret_test_kept(self):
        self.assertTrue(hasattr(Integration, "test_pasted_secret_deleted_not_echoed"))


LAST_LOGS = []


def send_msg(text, private=False, privileged=False, uid=4242):
    sent, acts, logs = [], [], []

    def _log(action, **kw):
        logs.append((action, kw))
    chat = {"id": uid, "type": "private"} if private else {"id": bot.CHAT_ID, "type": "supergroup"}
    m = {"message_id": 10, "date": int(time.time()), "from": {"id": uid, "first_name": "T", "is_bot": False}, "chat": chat, "text": text}
    if text.startswith("/"):
        m["entities"] = [{"type": "bot_command", "offset": 0, "length": len(text.split()[0])}]
    with mock.patch.object(bot, "is_privileged", return_value=privileged), \
            mock.patch.object(bot, "send", side_effect=lambda t_, why, **k: sent.append((why, t_)) or {"ok": True}), \
            mock.patch.object(bot, "act", side_effect=lambda meth, why, **k: acts.append((meth, why, k)) or {"ok": True}), \
            mock.patch.object(bot, "api", side_effect=lambda meth, *a, **k: acts.append((meth, "api", k)) or {"ok": True, "result": {}}), \
            mock.patch.object(bot, "log", side_effect=_log):
        bot.process({}, {"update_id": uid, "message": m})
    LAST_LOGS[:] = logs
    return acts, sent


def _moderated(acts):
    return sorted(a[0] for a in acts if a[0] in ("deleteMessage", "banChatMember"))


class Integration(Base):
    def test_admin_command_answers_in_dm(self):
        acts, sent = send_msg("/momentum", private=True, privileged=True)
        self.assertEqual(_moderated(acts), [])
        self.assertTrue(any("Busy now on Solana" in t for _, t in sent), sent)

    def test_admin_command_in_group_no_coin_names(self):
        acts, sent = send_msg("/momentum", privileged=True)
        self.assertTrue(any("NOT a buy list" in t for _, t in sent), sent)
        self.assertFalse(any("$AAA" in t for _, t in sent), sent)

    def test_non_admin_gets_nothing_in_admins_mode(self):
        acts, sent = send_msg("/momentum")
        self.assertFalse(any("Busy now" in t or "Momentum Board" in t for _, t in sent), sent)
        self.assertEqual(CALLS, [])

    def test_command_never_shields_scam_phrases_or_links(self):
        for inp in ("dm me for support", "connect your wallet to claim", "https://claim-free-airdrop.example/connect"):
            alone, _ = send_msg(inp)
            acts, sent = send_msg("/momentum " + inp)
            self.assertEqual(_moderated(acts), _moderated(alone), (inp, acts, alone))

    def test_pasted_secret_deleted_not_echoed(self):
        for priv in (True, False):
            for private in (True, False):
                acts, sent = send_msg("/momentum " + SEED, private=private, privileged=priv)
                logs = list(LAST_LOGS)
                deleted = any(a[0] == "deleteMessage" for a in acts) or any(a == "WOULD_deleteMessage" for a, _ in logs)
                self.assertTrue(deleted, (priv, private, acts, logs))
                self.assertFalse(any("abandon" in t for _, t in sent), (priv, private, sent))
                self.assertFalse(any("abandon" in repr(a) for a in acts), (priv, private, acts))
                self.assertFalse(any("abandon" in repr(l) for l in logs), (priv, private, logs))
        self.assertEqual(CALLS, [])

    def test_menu_button_admins_only(self):
        import free_tools_menu as M
        with mock.patch("momentum_board_tg.mode", return_value="admins"):
            for v in ({"private": False, "admin": True}, {"private": True, "admin": False}, {"private": False, "admin": False}):
                self.assertNotIn("momentum:open", [b.get("callback_data") for _c, _l, btns in M.grouped(v) for b in btns], v)
            found = [(c, b.get("text")) for c, _l, btns in M.grouped({"private": True, "admin": True}) for b in btns
                     if b.get("callback_data") == "momentum:open"]
        self.assertEqual(found, [("trade", "\U0001F680 Momentum Board & $CCAT Pulse")], found)

    def test_live_config_is_public(self):
        # Dec 30 2026 3:21 PM PT: Mike made the fixed tools public.
        self._mode.stop()
        try:
            self.assertEqual(C.cfg()["mode"], "public")
        finally:
            self._mode.start()


if __name__ == "__main__":
    unittest.main(verbosity=2)
