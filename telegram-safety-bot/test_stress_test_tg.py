#!/usr/bin/env python3
"""Portfolio Stress Test (/stresstest) tests. Offline, dry-run, no network.

Fake CoinGecko, GeckoTerminal and saved-holdings data shaped like the real answers. Integration tests drive the real
bot.process() with Telegram calls mocked."""
import os
import tempfile
_BW = tempfile.mkdtemp(prefix="bwtest_")
os.environ["BAG_WATCH_DB"] = os.path.join(_BW, "bw.sqlite")
os.environ["MY_HOLDINGS_PATH"] = os.path.join(_BW, "my_holdings.json")
import json  # noqa: E402
import sys  # noqa: E402
import time  # noqa: E402
import unittest  # noqa: E402
from unittest import mock  # noqa: E402

os.environ.pop("TELEGRAM_BOT_TOKEN", None)
os.environ["DRY_RUN"] = "1"
HERE = "/workspace/telegram"
STAGE = os.environ.get("STRESS_STAGE")
sys.path.insert(0, HERE)
if STAGE:
    sys.path.insert(0, STAGE)
os.chdir(HERE)
import requests  # noqa: E402


def _blocked(*a, **k):
    raise RuntimeError("network blocked in test")


requests.sessions.Session.request = _blocked
import urllib.request  # noqa: E402
urllib.request.urlopen = _blocked
import atexit  # noqa: E402
import shutil  # noqa: E402

import stress_test_tg as S  # noqa: E402
import my_holdings_tg as MH  # noqa: E402

atexit.register(shutil.rmtree, _BW, True)
MH.STORE_PATH = os.environ["MY_HOLDINGS_PATH"]
S.SYNC = True
S.CFG_PATH = os.path.join(HERE, "config.json")
with open(S.CFG_PATH, encoding="utf-8") as _f:
    LIVE_CFG = json.load(_f)
CCAT = LIVE_CFG["contract_address"]
POOL = "3i9HGe74b5UBWBrgJSvVuJj2xL446EBTAwUGoLMNgELW"
SEED = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"  # test phrase
DAY = 86400
TODAY = int(time.time()) // DAY
_uid = [960000000]


def new_uid():
    _uid[0] += 1
    return _uid[0]


PRICES = {"solana": 60.0, "bitcoin": 48000.0, "usd-coin": 1.0, "ethereum": 2500.0}
CALLS = []


def series(n, start, fn, end_day=TODAY, step=1):
    return [(d, fn(i)) for i, d in enumerate(range(end_day - (n - 1) * step, end_day + 1, step))]


def sol_price(i):
    # rises to day 30, falls 50% by day 60, recovers a bit
    if i <= 30:
        return 100 + i
    if i <= 60:
        return 130 - (i - 30) * (65 / 30.0)
    return 65 + (i - 60)


def fake_get(url, fail=(), ccat_end=TODAY, ccat_step=1):
    CALLS.append(url)
    if any(f in url for f in fail):
        return None
    if "market_chart" in url:
        cid = url.split("/coins/")[1].split("/")[0]
        if cid == "solana":
            pts = series(90, 0, sol_price)
        elif cid == "bitcoin":
            pts = series(90, 0, lambda i: 50000 - i * 20)
        elif cid == "usd-coin":
            pts = series(90, 0, lambda i: 1.0)
        else:
            return None
        return {"prices": [[d * DAY * 1000, p] for d, p in pts]}
    if "geckoterminal" in url and "/tokens/" in url:
        return {"data": [{"attributes": {"address": POOL, "reserve_in_usd": "7000"},
                          "relationships": {"base_token": {"data": {"id": "solana_" + CCAT}}}}]}
    if "ohlcv" in url:
        pts = series(24, 0, lambda i: 0.0000070 + i * 1e-8, end_day=ccat_end, step=ccat_step)
        return {"data": {"attributes": {"ohlcv_list": [[d * DAY, p, p, p, p, 1.0] for d, p in reversed(pts)]}}}
    return None


def fake_prices(ids):
    from decimal import Decimal
    return {i: Decimal(str(PRICES[i])) for i in ids if i in PRICES}


def fake_resolve(name):
    key = name.strip().lower().lstrip("$")
    table = {"sol": "solana", "solana": "solana", "btc": "bitcoin", "bitcoin": "bitcoin", "usdc": "usd-coin",
             "eth": "ethereum"}
    if key in table:
        return {"id": table[key], "symbol": key.upper(), "name": table[key]}
    return None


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


def cb(uid, data, private=True):
    return {"id": "c%d" % uid, "from": {"id": uid, "first_name": "t"}, "data": data,
            "message": {"message_id": 77, "chat": {"id": uid if private else -100, "type": "private" if private else "supergroup"}}}


def dm(uid, text="/stresstest"):
    return {"message_id": 1, "from": {"id": uid, "first_name": "t"}, "chat": {"id": uid, "type": "private"}, "text": text}


def grp(uid, text="/stresstest"):
    return {"message_id": 1, "from": {"id": uid, "first_name": "t"}, "chat": {"id": -100, "type": "supergroup"}, "text": text}


def last_screen(B):
    edits = [a for a in B.acts if a[0] == "editMessageText"]
    if edits:
        return edits[-1][2]["text"], edits[-1][2]["reply_markup"]
    return B.sent[-1]["text"], B.sent[-1]["markup"]


def buttons(markup):
    return [b.get("callback_data") or b.get("url") for row in (markup or {}).get("inline_keyboard", []) for b in row]


def all_text(B):
    return "\n".join([s["text"] for s in B.sent] + [a[2].get("text", "") for a in B.acts])


def save_holdings(uid, rows):
    data = {}
    if os.path.exists(MH.STORE_PATH):
        with open(MH.STORE_PATH) as f:
            data = json.load(f)
    data[str(uid)] = rows
    with open(MH.STORE_PATH, "w") as f:
        json.dump(data, f)


class Base(unittest.TestCase):
    mode = "admins"

    def setUp(self):
        self.p = mock.patch.object(S, "cfg", return_value={"mode": self.mode, "user_cooldown_seconds": 0})
        self.p.start()
        self.addCleanup(self.p.stop)
        for tgt, name, impl in ((S, "GET_IMPL", fake_get), (MH, "fetch_prices", fake_prices),
                                (MH, "resolve_coin", fake_resolve)):
            g = mock.patch.object(tgt, name, impl)
            g.start()
            self.addCleanup(g.stop)
        S._STATE.clear()
        S._TAP.clear()
        S._CACHE.clear()
        S.COOL.clear()
        CALLS.clear()
        if os.path.exists(MH.STORE_PATH):
            os.remove(MH.STORE_PATH)

    def portfolio(self, text="2 SOL, 0.1 BTC, 100 USDC"):
        coins, unk = S.resolve_typed(S.parse_list(text))
        return S.price_portfolio(coins), unk


class Unit(Base):
    def test_modes(self):
        for m in ("off", "admins", "public", "weird"):
            with mock.patch.object(S, "cfg", return_value={"mode": m}):
                self.assertEqual(S.is_on(), m == "public")
                self.assertEqual(S.handles("stresstest"), m in ("admins", "public"))
        self.assertEqual(S.COMMANDS, ("stresstest", "whatif"))

    def test_parse_list_formats(self):
        self.assertEqual(S.parse_list("2 SOL, 0.1 BTC, 5000000 CCAT"), [(2.0, "SOL"), (0.1, "BTC"), (5000000.0, "CCAT")])
        self.assertEqual(S.parse_list("1,000 USDC, SOL 2"), [(1000.0, "USDC"), (2.0, "SOL")])
        self.assertEqual(S.parse_list("sol 2 and 3 eth"), [(2.0, "sol"), (3.0, "eth")])
        self.assertEqual(S.parse_list("$50 BTC"), [(50.0, "BTC")])
        self.assertEqual(S.parse_list("0.5 x SOL"), [(0.5, "SOL")])
        self.assertEqual(S.parse_list("BTC: 0.2\nETH 1"), [(0.2, "BTC"), (1.0, "ETH")])

    def test_parse_list_rejects_bad(self):
        for s in ("", "hello", "SOL", "-1 SOL", "0 SOL", "2", "1e20 SOL", ", ".join(["1 SOL"] * 16)):
            self.assertIsNone(S.parse_list(s), s)

    def test_resolve_typed_merges_and_unknown(self):
        coins, unk = S.resolve_typed(S.parse_list("1 SOL, 2 sol, 5 CCAT, 3 fakecoinzz"))
        self.assertEqual([(c["symbol"], c["amount"]) for c in coins], [("SOL", 3.0), ("CCAT", 5.0)])
        self.assertEqual(unk, ["fakecoinzz"])

    def test_price_portfolio(self):
        pf, _ = self.portfolio("2 SOL, 0.1 BTC, 100 USDC, 1000000 CCAT")
        vals = {r["symbol"]: r["value"] for r in pf["rows"]}
        self.assertAlmostEqual(vals["SOL"], 120.0)
        self.assertAlmostEqual(vals["BTC"], 4800.0)
        self.assertAlmostEqual(vals["USDC"], 100.0)
        self.assertGreater(vals["CCAT"], 0)
        self.assertAlmostEqual(pf["total"], sum(vals.values()))

    def test_missing_price_left_out(self):
        coins = [{"id": "dogecoin", "symbol": "DOGE", "amount": 1, "ccat": False}]
        pf = S.price_portfolio(coins)
        text = S.overview_screen(pf, "typed")[0]
        self.assertIn("couldn't get live prices", text)

    def test_allocation_and_spread(self):
        pf, _ = self.portfolio("2 SOL, 0.1 BTC, 100 USDC")
        alloc = S.allocation(pf)
        self.assertEqual(alloc[0][0], "BTC")
        self.assertAlmostEqual(sum(a[2] for a in alloc), 100.0, places=6)
        self.assertIn("very concentrated", S.spread_label(alloc))
        pf, _ = self.portfolio("10 SOL, 0.01 BTC, 500 USDC")
        self.assertIn("spread out", S.spread_label(S.allocation(pf)))
        pf, _ = self.portfolio("1 SOL")
        self.assertIn("one coin only", S.spread_label(S.allocation(pf)))

    def test_drop_math(self):
        s = S.drop_scenario(1000, 50)
        self.assertEqual((s["loss"], s["left"], s["need_pct"]), (500, 500, 100.0))
        self.assertAlmostEqual(S.drop_scenario(1000, 20)["need_pct"], 25.0)
        self.assertAlmostEqual(S.drop_scenario(1000, 30)["need_pct"], 42.857, places=3)

    def test_drop_screen(self):
        pf, _ = self.portfolio()
        text = S.drop_screen(pf, 50)[0]
        self.assertIn("rise about 100%", text)
        self.assertIn("Left: %s" % S.fmt_usd(pf["total"] / 2), text)

    def test_zero_scenarios(self):
        pf, _ = self.portfolio()
        z = S.zero_scenarios(pf)
        self.assertEqual(z[0][0], "BTC")
        self.assertAlmostEqual(z[0][3], pf["total"] - 4800.0)
        self.assertIn("losing it would take most", S.zero_screen(pf)[0])

    def test_history_replay_drawdown(self):
        pf, _ = self.portfolio("1 SOL")
        S.load_histories(pf)
        h = S.history_replay(pf)
        self.assertEqual(h["days"], 90)
        self.assertAlmostEqual(h["mdd"], 50.0, places=6)   # 130 -> 65
        self.assertLess(h["worst_day_pct"], 0)
        text = S.hist_screen(pf, h)[0]
        self.assertIn("Worst fall from a high: \u221250.0%", text)

    def test_history_mixed_portfolio(self):
        pf, _ = self.portfolio("1 SOL, 0.01 BTC, 100 USDC")
        S.load_histories(pf)
        h = S.history_replay(pf)
        self.assertEqual(sorted(h["used"]), ["BTC", "SOL", "USDC"])
        self.assertGreater(h["mdd"], 0)

    def test_stale_ccat_history_left_out_when_mixed(self):
        with mock.patch.object(S, "GET_IMPL", lambda u: fake_get(u, ccat_end=TODAY - 19, ccat_step=2)):
            pf, _ = self.portfolio("1 SOL, 1000000 CCAT")
            S.load_histories(pf)
            h = S.history_replay(pf)
        self.assertEqual(h["skipped"], ["CCAT"])
        self.assertEqual(h["days"], 90)
        self.assertIn("out of date or too short, left out: CCAT", S.hist_screen(pf, h)[0])

    def test_only_ccat_stale_notes_end_date(self):
        with mock.patch.object(S, "GET_IMPL", lambda u: fake_get(u, ccat_end=TODAY - 19, ccat_step=2)):
            pf, _ = self.portfolio("1000000 CCAT")
            S.load_histories(pf)
            h = S.history_replay(pf)
        self.assertEqual(h["used"], ["CCAT"])
        self.assertIn("this replay ends there", S.hist_screen(pf, h)[0])

    def test_history_unavailable(self):
        with mock.patch.object(S, "GET_IMPL", lambda u: None):
            pf, _ = self.portfolio("1 SOL")
            S.load_histories(pf)
            self.assertIsNone(S.history_replay(pf))
            self.assertIn("Not enough price history", S.hist_screen(pf, None)[0])

    def test_history_cached(self):
        S.history_cg("solana")
        n = len(CALLS)
        S.history_cg("solana")
        self.assertEqual(len(CALLS), n)

    def test_history_failure_not_cached(self):
        with mock.patch.object(S, "GET_IMPL", lambda u: None):
            self.assertEqual(S.history_cg("solana"), {})
        self.assertTrue(S.history_cg("solana"))

    def test_quiz_scoring(self):
        score, label, tips = S.quiz_result([0, 0, 0, 0, 0])
        self.assertEqual(score, 0)
        self.assertIn("Lower risk", label)
        score, label, tips = S.quiz_result([2, 2, 2, 2, 2])
        self.assertEqual(score, 10)
        self.assertIn("Higher risk", label)
        self.assertEqual(len(tips), 5)
        _s, _l, tips = S.quiz_result([0, 0, 0, 0, 0], top_share=80)
        self.assertTrue(any("one coin" in t for t in tips))

    def test_quiz_flow_buttons(self):
        B = FakeB()
        uid = new_uid()
        S.run(B, dm(uid), "1 SOL, 0.1 BTC", True)
        S.on_callback(B, cb(uid, "strs:quiz"))
        S._TAP.clear()
        S.on_callback(B, cb(uid, "strs:q1a"))
        S._TAP.clear()
        S.on_callback(B, cb(uid, "strs:q2b"))
        S._TAP.clear()
        S.on_callback(B, cb(uid, "strs:q3c"))
        S._TAP.clear()
        S.on_callback(B, cb(uid, "strs:q4c"))
        self.assertIn("question 5 of 5", last_screen(B)[0])
        S._TAP.clear()
        S.on_callback(B, cb(uid, "strs:q5a"))
        self.assertIn("Risk check result", last_screen(B)[0])
        self.assertIn("biggest coin", last_screen(B)[0])

    def test_quiz_back_and_out_of_order(self):
        B = FakeB()
        uid = new_uid()
        S.on_callback(B, cb(uid, "strs:quiz"))
        S._TAP.clear()
        S.on_callback(B, cb(uid, "strs:q3a"))   # skipping ahead is ignored
        self.assertIn("question 1 of 5", last_screen(B)[0])
        S._TAP.clear()
        S.on_callback(B, cb(uid, "strs:q1b"))
        self.assertIn("question 2 of 5", last_screen(B)[0])
        S._TAP.clear()
        S.on_callback(B, cb(uid, "strs:qback"))
        self.assertIn("question 1 of 5", last_screen(B)[0])

    def test_home_saved_button_only_with_saved(self):
        B = FakeB()
        uid = new_uid()
        S.run(B, dm(uid), "", True)
        self.assertNotIn("strs:saved", buttons(B.sent[-1]["markup"]))
        save_holdings(uid, [{"id": "solana", "symbol": "SOL", "name": "solana", "amount": "2"}])
        S.run(B, dm(uid), "", True)
        self.assertIn("strs:saved", buttons(B.sent[-1]["markup"]))

    def test_saved_holdings_read_only(self):
        B = FakeB()
        uid = new_uid()
        save_holdings(uid, [{"id": "solana", "symbol": "SOL", "name": "solana", "amount": "2"},
                            {"id": "bitcoin", "symbol": "BTC", "name": "bitcoin", "amount": "0.1"}])
        with open(MH.STORE_PATH) as f:
            before = f.read()
        S.run(B, dm(uid), "saved", True)
        self.assertIn("(saved holdings)", B.sent[-1]["text"])
        self.assertIn("Total live value: $4,920.00", B.sent[-1]["text"])
        with open(MH.STORE_PATH) as f:
            self.assertEqual(f.read(), before)

    def test_saved_button(self):
        B = FakeB()
        uid = new_uid()
        save_holdings(uid, [{"id": "solana", "symbol": "SOL", "name": "solana", "amount": "2"}])
        S.on_callback(B, cb(uid, "strs:saved"))
        self.assertIn("Total live value: $120.00", B.sent[-1]["text"])

    def test_saved_empty(self):
        B = FakeB()
        S.run(B, dm(new_uid()), "saved", True)
        self.assertIn("no saved holdings", B.sent[-1]["text"])

    def test_typed_list_and_menu_buttons(self):
        B = FakeB()
        uid = new_uid()
        S.run(B, dm(uid), "2 SOL, 0.1 BTC", True)
        self.assertIn("Your portfolio", B.sent[-1]["text"])
        self.assertEqual(buttons(B.sent[-1]["markup"])[:4], ["strs:drop", "strs:zero", "strs:hist", "strs:quiz"])
        for action, want in (("strs:drop", "Pick how far"), ("strs:d30", "falls 30%"), ("strs:zero", "goes to zero"),
                             ("strs:hist", "Past 90 days"), ("strs:menu", "Your portfolio")):
            S._TAP.clear()
            S.on_callback(B, cb(uid, action))
            self.assertIn(want, last_screen(B)[0], action)

    def test_unknown_coin_note(self):
        B = FakeB()
        S.run(B, dm(new_uid()), "2 SOL, 4 fakecoinzz", True)
        self.assertIn("Not recognised, left out: fakecoinzz", B.sent[-1]["text"])
        S.run(B, dm(new_uid()), "4 fakecoinzz", True)
        self.assertIn("couldn't recognise", B.sent[-1]["text"])

    def test_bad_input_hint(self):
        B = FakeB()
        S.run(B, dm(new_uid()), "what is this", True)
        self.assertIn("Please send a list", B.sent[-1]["text"])

    def test_buttons_without_portfolio(self):
        B = FakeB()
        S.on_callback(B, cb(new_uid(), "strs:d50"))
        self.assertIn("Portfolio Stress Test", last_screen(B)[0])

    def test_secret_refused_deleted_not_echoed(self):
        for s in (SEED, "1. " + SEED, "0x" + "ab" * 32,
                  "[12, 44, 9, 200, 3, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62, 63, 64]"):
            self.assertTrue(S._pasted_secret(s), s[:20])
        B = FakeB()
        S.run(B, dm(new_uid(), SEED), SEED, True)
        self.assertIn("STOP", B.sent[-1]["text"])
        self.assertNotIn("abandon", all_text(B))
        self.assertTrue(any(a[0] == "deleteMessage" for a in B.acts), B.acts)
        self.assertNotIn("abandon", json.dumps(B.logs))
        self.assertEqual(CALLS, [])

    def test_normal_inputs_not_treated_as_secret(self):
        for s in ("2 SOL, 0.1 BTC", "saved", "please check my coins for me today because I am worried about a crash"):
            self.assertFalse(S._pasted_secret(s), s)

    def test_group_gets_dm_button_only(self):
        B = FakeB()
        S.run(B, grp(new_uid()), "2 SOL, 0.1 BTC", False)
        self.assertEqual(len(B.sent), 1)
        self.assertNotIn("SOL", B.sent[0]["text"].replace("Portfolio", ""))
        self.assertTrue(B.sent[0]["markup"]["inline_keyboard"][0][0]["url"].endswith("start=stresstest"))
        self.assertEqual(CALLS, [])

    def test_admins_mode_blocks_non_admin(self):
        B = FakeB(admin=False)
        self.assertFalse(S.run(B, dm(new_uid()), "", True))
        self.assertEqual(B.sent, [])

    def test_public_mode_allows_non_admin(self):
        B = FakeB(admin=False)
        with mock.patch.object(S, "cfg", return_value={"mode": "public", "user_cooldown_seconds": 0}):
            self.assertTrue(S.run(B, dm(new_uid()), "", True))

    def test_off_mode_blocks_admin(self):
        B = FakeB()
        with mock.patch.object(S, "cfg", return_value={"mode": "off"}):
            self.assertFalse(S.run(B, dm(new_uid()), "", True))

    def test_callback_in_group_opens_private(self):
        B = FakeB()
        S.on_callback(B, cb(new_uid(), "strs:drop", private=False))
        self.assertTrue(any(a[0] == "answerCallbackQuery" and a[2].get("url", "").endswith("start=stresstest") for a in B.acts))
        self.assertFalse(any(a[0] == "editMessageText" for a in B.acts))

    def test_callback_non_admin_blocked(self):
        B = FakeB(admin=False)
        self.assertTrue(S.on_callback(B, cb(new_uid(), "strs:quiz")))
        self.assertFalse(any(a[0] == "editMessageText" for a in B.acts))

    def test_bad_callback_data(self):
        B = FakeB()
        self.assertTrue(S.on_callback(B, cb(new_uid(), "strs:../x")))
        self.assertFalse(any(a[0] == "editMessageText" for a in B.acts))
        self.assertFalse(S.on_callback(B, cb(new_uid(), "other:x")))

    def test_tap_rate_limit(self):
        B = FakeB()
        uid = new_uid()
        S.on_callback(B, cb(uid, "strs:how"))
        S.on_callback(B, cb(uid, "strs:type"))
        self.assertEqual(len([a for a in B.acts if a[0] == "editMessageText"]), 1)

    def test_cooldown_non_admin_public(self):
        B = FakeB(admin=False)
        uid = new_uid()
        with mock.patch.object(S, "cfg", return_value={"mode": "public", "user_cooldown_seconds": 30}):
            S.run(B, dm(uid), "1 SOL", True)
            S.run(B, dm(uid), "1 SOL", True)
        self.assertIn("One moment", B.sent[-1]["text"])

    def test_log_redaction(self):
        self.assertEqual(S.redact_for_log("/stresstest 2 SOL"), "/stresstest [input not logged]")
        self.assertEqual(S.redact_for_log("/whatif@CostcopussycatCCAT_bot " + SEED), "/whatif [input not logged]")
        self.assertIsNone(S.redact_for_log("/stresstest"))
        self.assertIsNone(S.redact_for_log("/stresstestx 1"))

    def test_holdings_not_logged(self):
        B = FakeB()
        S.run(B, dm(new_uid()), "2 SOL, 0.1 BTC", True)
        self.assertNotIn("SOL", json.dumps(B.logs))

    def test_redirect_guard(self):
        h = S._SameHostRedirects()
        import urllib.error
        with self.assertRaises(urllib.error.URLError):
            h.redirect_request(None, None, 302, "", {}, "https://evil.example/x")
        with self.assertRaises(urllib.error.URLError):
            h.redirect_request(None, None, 302, "", {}, "http://api.coingecko.com/x")
        self.assertIsNone(S.get_json("https://evil.example/x"))

    def test_screens_safe_and_buttons_valid(self):
        pf, _ = self.portfolio("1 SOL, 0.1 BTC")
        S.load_histories(pf)
        screens = [S.home_screen(True), S.home_screen(False), S.how_screen(), S.type_screen(),
                   S.overview_screen(pf, "typed"), S.drop_menu_screen(), S.drop_screen(pf, 20), S.zero_screen(pf),
                   S.hist_screen(pf, S.history_replay(pf))] + [S.quiz_screen(i) for i in range(5)] + \
                  [S.quiz_result_screen([1, 1, 1, 1, 1], 50)]
        for text, kb in screens:
            low = text.lower()
            for bad in ("enter your seed", "send your seed", "paste your seed", "connect your wallet"):
                self.assertNotIn(bad, low)
            self.assertLess(len(text), 4096)
            for b in buttons(kb):
                if b and b.startswith("strs:"):
                    self.assertTrue(S._CB_RE.match(b), b)

    def test_state_expires(self):
        uid = new_uid()
        S.set_state(uid, screen="menu")
        with mock.patch.object(S, "CLOCK", lambda: time.time() + S.STATE_TTL + 5):
            self.assertEqual(S.state(uid)["screen"], "home")

    def test_nothing_written_to_disk(self):
        before = set(os.listdir(_BW))
        S.run(FakeB(), dm(new_uid()), "2 SOL, 0.1 BTC", True)
        self.assertEqual(set(os.listdir(_BW)) - before, set())


def _registered():
    import guided_tools
    return "stress_test_tg" in guided_tools.TOOL_MODULES


@unittest.skipUnless(_registered(), "not registered in guided_tools yet")
class Integration(Base):
    @classmethod
    def setUpClass(cls):
        import bot
        cls.bot = bot
        cls.tmp = tempfile.mkdtemp(prefix="stressbot_")
        for name in ("RECENT_PATH", "MOD_PATH", "LOG_PATH", "STATE_PATH", "LOCK_PATH", "QUEUE_PATH", "LADDER_PATH"):
            if not hasattr(bot, name):
                raise SystemExit("test setup: bot.%s is missing, refusing to run against live files" % name)
            setattr(bot, name, os.path.join(cls.tmp, os.path.basename(getattr(bot, name))))
        import features
        features.POINTS_PATH = os.path.join(cls.tmp, "points.json")

    def drive(self, upd, privileged, mode="admins"):
        bot = self.bot
        acts, sent = [], []
        with mock.patch.object(bot, "is_privileged", return_value=privileged), \
                mock.patch.object(S, "cfg", return_value={"mode": mode, "user_cooldown_seconds": 0}), \
                mock.patch.object(bot, "send", side_effect=lambda t_, why, **k: sent.append((why, t_, k)) or {"ok": True}), \
                mock.patch.object(bot, "act", side_effect=lambda meth, why, **k: acts.append((meth, why, k)) or {"ok": True}), \
                mock.patch.object(bot, "api", side_effect=lambda meth, *a, **k: acts.append((meth, "api", k)) or {"ok": True, "result": {}}):
            bot.process({}, upd)
        return acts, sent

    def msg(self, text, private=True, privileged=True, uid=None, mode="admins"):
        uid = uid or new_uid()
        m = {"message_id": uid % 1000000, "from": {"id": uid, "first_name": "t"},
             "chat": {"id": uid if private else self.bot.CHAT_ID, "type": "private" if private else "supergroup"},
             "text": text, "date": int(time.time()),
             "entities": [{"type": "bot_command", "offset": 0, "length": len(text.split()[0])}]}
        return self.drive({"update_id": uid, "message": m}, privileged, mode) + (uid,)

    def paste(self, uid, text, n=1):
        m = {"message_id": 500 + n, "from": {"id": uid, "first_name": "t"}, "chat": {"id": uid, "type": "private"},
             "text": text, "date": int(time.time())}
        return self.drive({"update_id": uid + n, "message": m}, True)

    def test_admin_dm_command_and_start_link(self):
        for text in ("/stresstest", "/whatif", "/start stresstest"):
            acts, sent, uid = self.msg(text)
            self.assertTrue(any("Portfolio Stress Test" in t for _w, t, _k in sent), (text, sent))

    def test_admin_dm_with_list(self):
        acts, sent, uid = self.msg("/stresstest 2 SOL, 0.1 BTC")
        self.assertTrue(any("Total live value: $4,920.00" in t for _w, t, _k in sent), sent)

    def test_pasted_list_after_type_button(self):
        acts, sent, uid = self.msg("/stresstest")
        self.drive({"update_id": uid + 1, "callback_query": cb(uid, "strs:type")}, True)
        acts, sent = self.paste(uid, "1 SOL, 100 USDC", 2)
        self.assertTrue(any("Total live value: $160.00" in t for _w, t, _k in sent), sent)

    def test_pasted_seed_deleted_in_dm(self):
        acts, sent, uid = self.msg("/stresstest")
        acts, sent = self.paste(uid, SEED, 2)
        self.assertTrue(any("STOP" in t for _w, t, _k in sent), sent)
        self.assertFalse(any("abandon" in t for _w, t, _k in sent))

    def test_non_admin_gets_nothing(self):
        acts, sent, uid = self.msg("/stresstest", privileged=False)
        self.assertFalse(any("Portfolio Stress Test" in t for _w, t, _k in sent), sent)

    def test_public_non_admin_can_use(self):
        acts, sent, uid = self.msg("/stresstest", privileged=False, mode="public")
        self.assertTrue(any("Portfolio Stress Test" in t for _w, t, _k in sent), sent)

    def test_group_command_gives_dm_button(self):
        acts, sent, uid = self.msg("/stresstest 2 SOL, 0.1 BTC", private=False)
        hits = [(t, k) for _w, t, k in sent if "Portfolio Stress Test in a private chat" in t]
        self.assertEqual(len(hits), 1, sent)
        self.assertNotIn("BTC", hits[0][0])
        self.assertTrue(hits[0][1]["reply_markup"]["inline_keyboard"][0][0]["url"].endswith("start=stresstest"))

    def test_buttons_route_through_bot(self):
        acts, sent, uid = self.msg("/stresstest 1 SOL")
        acts, sent = self.drive({"update_id": uid + 1, "callback_query": cb(uid, "strs:d50")}, True)
        edits = [a for a in acts if a[0] == "editMessageText"]
        self.assertTrue(edits and "falls 50%" in edits[-1][2]["text"], acts)
        S._TAP.clear()
        acts, sent = self.drive({"update_id": uid + 2, "callback_query": cb(uid, "strs:hist")}, True)
        edits = [a for a in acts if a[0] == "editMessageText"]
        self.assertTrue(edits and "Worst fall from a high" in edits[-1][2]["text"], acts)

    def test_menu_open_button_deep_links(self):
        uid = new_uid()
        acts, sent = self.drive({"update_id": uid, "callback_query": cb(uid, "stresstest:open")}, True)
        self.assertTrue(any(a[0] == "answerCallbackQuery" and a[2].get("url", "").endswith("start=stresstest") for a in acts)
                        or any("Portfolio Stress Test" in t for _w, t, _k in sent), (acts, sent))

    def test_menu_button_admins_only_private(self):
        import free_tools_menu as M
        with mock.patch.object(S, "cfg", return_value={"mode": "admins"}):
            for v in ({"private": False, "admin": True}, {"private": True, "admin": False}, {"private": False, "admin": False}):
                self.assertNotIn("stresstest:open", [b.get("callback_data") for _c, _l, btns in M.grouped(v) for b in btns], v)
            found = [(c, b.get("text")) for c, _l, btns in M.grouped({"private": True, "admin": True}) for b in btns
                     if b.get("callback_data") == "stresstest:open"]
        self.assertEqual(len(found), 1, found)
        self.assertEqual(found[0][0], "wallet")
        with mock.patch.object(S, "cfg", return_value={"mode": "public"}):
            pub = [c for c, _l, btns in M.grouped({"private": False, "admin": False}) for b in btns
                   if b.get("callback_data") == "stresstest:open"]
        self.assertEqual(pub, ["wallet"])

    def test_other_tools_still_registered(self):
        import guided_tools
        for name in ("route_check_tg", "first_buy_tg", "wallet_pnl_tg", "my_holdings_tg", "portfolio_mix_tg"):
            self.assertIn(name, guided_tools.TOOL_MODULES)

    def test_input_not_in_logs(self):
        import guided_tools
        self.assertEqual(guided_tools.redact_for_log("/stresstest 2 SOL"), "/stresstest [input not logged]")


    def test_h1_integration_numbered_seed_pasted_in_dm(self):
        for name in ("lines", "word_number"):
            text = numbered_forms(WORDS12)[name]
            acts, sent, uid = self.msg("/stresstest")
            self.drive({"update_id": uid + 1, "callback_query": cb(uid, "strs:type")}, True)
            CALLS.clear()
            acts, sent = self.paste(uid, text, 2)
            allt = "\n".join([t for _w, t, _k in sent] + [str(k.get("text", "")) for _m, _w, k in acts])
            self.assertNotIn("abandon", allt, name)
            self.assertNotIn("Not recognised", allt, name)
            self.assertEqual([u for u in CALLS if "search" in u or "coingecko" in u], [], name)


# ---------------- v2: Kepler #2 review fixes ----------------
WORDS12 = "abandon ability able about above absent absorb abstract absurd abuse access accident".split()


def numbered_forms(words):
    return {
        "lines": "\n".join("%d %s" % (i + 1, w) for i, w in enumerate(words)),
        "lines_dot": "\n".join("%d. %s" % (i + 1, w) for i, w in enumerate(words)),
        "lines_paren": "\n".join("%d) %s" % (i + 1, w) for i, w in enumerate(words)),
        "word_number": ", ".join("%s %d" % (w, i + 1) for i, w in enumerate(words)),
        "flat_dot": " ".join("%d. %s" % (i + 1, w) for i, w in enumerate(words)),
        "hash": "\n".join("#%d %s" % (i + 1, w) for i, w in enumerate(words)),
        "colon": "\n".join("%d: %s" % (i + 1, w) for i, w in enumerate(words)),
        "bracket": "\n".join("[%d] %s" % (i + 1, w) for i, w in enumerate(words)),
    }


def pool_with_price(price=0.0000071, ccat_end=TODAY, fail_price=False):
    def get(url):
        if "geckoterminal" in url and "/tokens/" in url and not fail_price:
            CALLS.append(url)
            return {"data": [{"attributes": {"address": POOL, "reserve_in_usd": "7000",
                                             "base_token_price_usd": str(price)},
                              "relationships": {"base_token": {"data": {"id": "solana_" + CCAT}}}}]}
        return fake_get(url, ccat_end=ccat_end)
    return get


class ReviewFixes(Base):
    # H1
    def test_h1_numbered_seed_forms_refused(self):
        for name, text in numbered_forms(WORDS12).items():
            self.assertTrue(S._pasted_secret(text), name)
        for n in (8, 9, 10, 11):
            for name, text in numbered_forms(WORDS12[:n]).items():
                if name in ("lines", "word_number"):
                    self.assertTrue(S._pasted_secret(text), (n, name))

    def test_h1_numbered_seed_command_deleted_not_echoed(self):
        for name, text in numbered_forms(WORDS12).items():
            B = FakeB()
            CALLS.clear()
            S.run(B, dm(new_uid(), "/stresstest " + text), text, True)
            self.assertIn("STOP", B.sent[-1]["text"], name)
            self.assertNotIn("abandon", all_text(B), name)
            self.assertNotIn("ability", all_text(B), name)
            self.assertTrue(any(a[0] == "deleteMessage" for a in B.acts), name)
            self.assertNotIn("abandon", json.dumps(B.logs), name)
            self.assertEqual(CALLS, [], name)

    def test_h1_numbered_seed_pasted_after_type_button(self):
        for name in ("lines", "word_number"):
            text = numbered_forms(WORDS12)[name]
            B = FakeB()
            uid = new_uid()
            S.on_callback(B, cb(uid, "strs:type"))
            CALLS.clear()
            S.run(B, dm(uid, text), text, True)
            self.assertIn("STOP", B.sent[-1]["text"], name)
            self.assertNotIn("abandon", all_text(B), name)
            self.assertEqual(CALLS, [], name)

    def test_h1_normal_numbered_coin_lists_still_accepted(self):
        for s in ("1 SOL\n2 BTC\n3 ETH", "1 SOL, 2 BTC, 3 ETH, 4 USDC, 5 SOL, 6 BTC, 7 ETH, 8 USDC, 9 SOL",
                  "SOL 1, BTC 2, ETH 3, USDC 4, SOL 5, BTC 6, ETH 7, USDC 8", "2 SOL, 0.1 BTC, 5000000 CCAT",
                  "1,000,000 CCAT", "2.5k SOL, 1m CCAT"):
            self.assertFalse(S._pasted_secret(s), s)
            self.assertIsNotNone(S.parse_list(s), s)

    def test_h1_shared_detection_flags_numbered_forms(self):
        import dm_secret_guard
        import bip39_ratio
        for name, text in numbered_forms(WORDS12).items():
            self.assertTrue(dm_secret_guard._strict_secret(text) or bip39_ratio.bip39_ratio_secret(text), name)

    # H2
    def test_h2_ccat_live_price_from_pool(self):
        with mock.patch.object(S, "GET_IMPL", pool_with_price(0.0000071, ccat_end=TODAY - 19)):
            pf, _ = self.portfolio("1000000 CCAT")
            text, kb = S.overview_screen(pf, "typed")
        self.assertAlmostEqual(pf["rows"][0]["price"], 0.0000071)
        self.assertIsNone(pf["rows"][0]["price_note"])
        self.assertIn("Total live value: $7.10", text)
        self.assertNotIn("last trade price", text)

    def test_h2_stale_ccat_fallback_is_dated_not_live(self):
        with mock.patch.object(S, "GET_IMPL", lambda u: fake_get(u, ccat_end=TODAY - 19)):
            pf, _ = self.portfolio("1 SOL, 1000000 CCAT")
            text, kb = S.overview_screen(pf, "typed")
        note_day = S.fmt_day(TODAY - 19 + 1)
        self.assertIn("last trade price from %s" % note_day, text)
        self.assertIn("not a live price", text)
        self.assertNotIn("Total live value", text)
        self.assertIn("Total value:", text)
        self.assertNotIn("Prices are live", S.how_screen()[0])

    def test_h2_recent_fallback_shows_date(self):
        with mock.patch.object(S, "GET_IMPL", lambda u: fake_get(u, ccat_end=TODAY - 1)):
            pf, _ = self.portfolio("1000000 CCAT")
            text = S.overview_screen(pf, "typed")[0]
        self.assertIn("latest daily price, %s" % S.fmt_day(TODAY), text)

    def test_h2_pool_price_ignores_other_base_tokens(self):
        def get(url):
            CALLS.append(url)
            return {"data": [{"attributes": {"address": POOL, "reserve_in_usd": "900000", "base_token_price_usd": "5"},
                              "relationships": {"base_token": {"data": {"id": "solana_SomeOtherMint111"}}}}]}
        with mock.patch.object(S, "GET_IMPL", get):
            self.assertIsNone(S.ccat_pool_price())

    # M1
    def test_m1_replay_dollars_use_covered_value(self):
        with mock.patch.object(S, "GET_IMPL", lambda u: fake_get(u, ccat_end=TODAY - 19, ccat_step=2)):
            pf, _ = self.portfolio("1 SOL, 1000000 CCAT")
            S.load_histories(pf)
            h = S.history_replay(pf)
            text = S.hist_screen(pf, h)[0]
        self.assertEqual(h["skipped"], ["CCAT"])
        self.assertAlmostEqual(h["covered_value"], 60.0)
        self.assertIn("about \u2212%s" % S.fmt_usd(h["covered_value"] * h["mdd"] / 100.0), text)
        self.assertNotIn("about \u2212%s." % S.fmt_usd(pf["total"] * h["mdd"] / 100.0), text)
        self.assertIn("Based on $60.00 of your %s (left out: CCAT)." % S.fmt_usd(pf["total"]), text)

    # M2
    def test_m2_failed_history_fetch_retried(self):
        state = {"fail": True}

        def get(url):
            if state["fail"] and "market_chart" in url:
                CALLS.append(url)
                return None
            return fake_get(url)
        with mock.patch.object(S, "GET_IMPL", get):
            pf, _ = self.portfolio("1 SOL")
            S.load_histories(pf)
            self.assertFalse(pf["rows"][0]["history"])
            state["fail"] = False
            S.load_histories(pf)
            self.assertTrue(pf["rows"][0]["history"])
            self.assertIsNotNone(S.history_replay(pf))

    # M3
    def test_m3_short_history_coin_left_out_and_named(self):
        def get(url):
            if "market_chart" in url and "/coins/bitcoin/" in url:
                CALLS.append(url)
                pts = series(30, 0, lambda i: 50000 - i * 20)
                return {"prices": [[d * DAY * 1000, p] for d, p in pts]}
            return fake_get(url)
        with mock.patch.object(S, "GET_IMPL", get):
            pf, _ = self.portfolio("1 SOL, 0.01 BTC")
            S.load_histories(pf)
            h = S.history_replay(pf)
            text = S.hist_screen(pf, h)[0]
        self.assertEqual(h["skipped"], ["BTC"])
        self.assertEqual(h["used"], ["SOL"])
        self.assertGreaterEqual(h["span"], 85)
        self.assertIn("too short, left out: BTC", text)
        self.assertIn("Replayed from", text)

    def test_m3_only_young_coin_shows_real_start(self):
        def get(url):
            if "market_chart" in url:
                CALLS.append(url)
                pts = series(30, 0, sol_price)
                return {"prices": [[d * DAY * 1000, p] for d, p in pts]}
            return fake_get(url)
        with mock.patch.object(S, "GET_IMPL", get):
            pf, _ = self.portfolio("1 SOL")
            S.load_histories(pf)
            h = S.history_replay(pf)
            text = S.hist_screen(pf, h)[0]
        self.assertEqual(h["used"], ["SOL"])
        self.assertIn("Replayed from %s" % S.fmt_day(TODAY - 29), text)

    # M4
    def test_m4_thousands_commas(self):
        self.assertEqual(S.parse_list("1,000,000 CCAT"), [(1000000.0, "CCAT")])
        self.assertEqual(S.parse_list("2 SOL, 1,234,567 CCAT"), [(2.0, "SOL"), (1234567.0, "CCAT")])
        self.assertEqual(S.parse_list("1,000 USDC, SOL 2"), [(1000.0, "USDC"), (2.0, "SOL")])
        self.assertEqual(S.parse_list("CCAT 12,345,678.5"), [(12345678.5, "CCAT")])

    # M5
    def test_m5_names_with_numbers_or_suffixes(self):
        for s in ("1 SOL 2 BTC", "2 SOL 3"):
            self.assertIsNone(S.parse_list(s), s)
        self.assertEqual(S.parse_list("2.5k SOL"), [(2500.0, "SOL")])
        self.assertEqual(S.parse_list("1.2M CCAT, SOL 3k"), [(1200000.0, "CCAT"), (3000.0, "SOL")])
        self.assertEqual(S.parse_list("2k SOL"), [(2000.0, "SOL")])

    def test_m5_overview_shows_resolved_name(self):
        pf, _ = self.portfolio("2 SOL, 1000000 CCAT")
        text = S.overview_screen(pf, "typed")[0]
        self.assertIn("SOL (solana)", text)
        self.assertIn("CCAT (Costco Pussy Cat)", text)

    def test_m5_bad_list_gets_hint_not_lookup(self):
        B = FakeB()
        S.run(B, dm(new_uid()), "1 SOL 2 BTC", True)
        self.assertIn("Please send a list", B.sent[-1]["text"])
        self.assertEqual(CALLS, [])

    # L1
    def test_l1_ccat_candle_close_mapped_to_next_day(self):
        S.history_ccat()
        h = S.history_ccat()
        self.assertEqual(max(h), TODAY + 1)
        self.assertNotIn(TODAY - 23, h)

    # L2
    def test_l2_unused_del_callback_removed(self):
        self.assertIsNone(S._CB_RE.match("strs:del"))
        B = FakeB()
        self.assertTrue(S.on_callback(B, cb(new_uid(), "strs:del")))
        self.assertFalse(any(a[0] == "editMessageText" for a in B.acts))

    # L3
    def test_l3_no_test_buttons_when_no_price(self):
        coins = [{"id": "dogecoin", "symbol": "DOGE", "amount": 1, "ccat": False}]
        pf = S.price_portfolio(coins)
        text, kb = S.overview_screen(pf, "typed")
        b = buttons(kb)
        for x in ("strs:drop", "strs:d20", "strs:zero", "strs:hist"):
            self.assertNotIn(x, b)
        self.assertIn("strs:type", b)
        B = FakeB()
        uid = new_uid()
        S.set_state(uid, screen="menu", pf=pf, source="typed")
        S.on_callback(B, cb(uid, "strs:d50"))
        self.assertIn("couldn't get live prices", last_screen(B)[0])
        self.assertNotIn("$0.00", last_screen(B)[0])

    # L4
    def test_l4_histories_reloaded_after_cache_ttl(self):
        clock = [time.time()]
        with mock.patch.object(S, "CLOCK", lambda: clock[0]):
            pf, _ = self.portfolio("1 SOL")
            S.load_histories(pf)
            n = len([u for u in CALLS if "market_chart" in u])
            S.load_histories(pf)
            self.assertEqual(len([u for u in CALLS if "market_chart" in u]), n)
            clock[0] += S._cache_ttl() + 5
            S.load_histories(pf)
            self.assertEqual(len([u for u in CALLS if "market_chart" in u]), n + 1)

    def test_l4_failed_reload_keeps_old_history(self):
        clock = [time.time()]
        state = {"fail": False}

        def get(url):
            if state["fail"] and "market_chart" in url:
                CALLS.append(url)
                return None
            return fake_get(url)
        with mock.patch.object(S, "CLOCK", lambda: clock[0]), mock.patch.object(S, "GET_IMPL", get):
            pf, _ = self.portfolio("1 SOL")
            S.load_histories(pf)
            clock[0] += S._cache_ttl() + 5
            state["fail"] = True
            S.load_histories(pf)
            self.assertTrue(pf["rows"][0]["history"])

if __name__ == "__main__":
    unittest.main(verbosity=2)
