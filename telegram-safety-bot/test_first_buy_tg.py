#!/usr/bin/env python3
"""Safe First Buy of $CCAT (/firstbuy) tests. Offline, dry-run, no network.

Unit tests use a fake bot object and fake market / RPC replies shaped like the real GeckoTerminal, EmberCurve,
Jupiter and public Solana RPC answers. Integration tests drive the real bot.process() with Telegram calls mocked."""
import os
import tempfile
_BW = tempfile.mkdtemp(prefix="bwtest_")
os.environ["BAG_WATCH_DB"] = os.path.join(_BW, "bw.sqlite")
import copy  # noqa: E402
import json  # noqa: E402
import sys  # noqa: E402
import time  # noqa: E402
import unittest  # noqa: E402
from unittest import mock  # noqa: E402

os.environ.pop("TELEGRAM_BOT_TOKEN", None)
os.environ["DRY_RUN"] = "1"
HERE = "/workspace/telegram"   # live bot folder (tests redirect bot state files to temp dirs)
STAGE = os.environ.get("FIRSTBUY_STAGE")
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

import first_buy_tg as F  # noqa: E402

atexit.register(shutil.rmtree, _BW, True)
F.SLEEP = lambda s: None
F.SYNC = True
F.CFG_PATH = os.path.join(HERE, "config.json")
with open(F.CFG_PATH, encoding="utf-8") as _f:
    LIVE_CFG = json.load(_f)
CCAT = LIVE_CFG["contract_address"]
COST = "CZEB3WNZuF2Yz1z2H81RcCk8T7fsw82KB33zqamASVsg"
POOL = "3i9HGe74b5UBWBrgJSvVuJj2xL446EBTAwUGoLMNgELW"
W1 = "6MgFGfbSxnceexXPv7Gm2jXamQgXZ3rZrXGwLZE8W3Mb"
EMPTY = "HAX3Ae5DzDWPp45xidt8p2Lv6BDtLMkqNHSW5J9hR3yc"
SEED = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"  # well-known test phrase, not a real wallet
_uid = [940000000]


def new_uid():
    _uid[0] += 1
    return _uid[0]


def fake_get(url, price="0.000007048039566", liq="7138.8558", quote="COST", fee=200, paused=False, fail=()):
    if any(f in url for f in fail):
        return None
    if "geckoterminal" in url and "/pools?page=1" in url:
        return {"data": [
            {"attributes": {"address": "SidePool111", "name": "CCAT / SOL", "base_token_price_usd": "0.0000071",
                            "reserve_in_usd": "100", "price_change_percentage": {"h24": "0"}},
             "relationships": {"base_token": {"data": {"id": "solana_" + CCAT}},
                               "quote_token": {"data": {"id": "solana_" + F.WSOL}}}},
            {"attributes": {"address": POOL, "name": "CCAT / COST", "base_token_price_usd": price,
                            "reserve_in_usd": liq, "price_change_percentage": {"h24": "0"}},
             "relationships": {"base_token": {"data": {"id": "solana_" + CCAT}},
                               "quote_token": {"data": {"id": "solana_" + COST}}}},
        ]}
    if "embercurve.fun" in url:
        return {"market": {"mint": CCAT, "quoteTicker": quote, "quoteMint": COST, "feeBps": fee, "paused": paused}}
    if "jup.ag/price" in url:
        return {F.WSOL: {"usdPrice": 58.68}, COST: {"usdPrice": 1047.92}}
    return None


def fake_rpc(accounts=None, fail=False):
    """accounts: address -> ('wallet', lamports, ccat_raw) | ('mint',) | None"""
    accounts = accounts or {}

    def impl(url, payload):
        if fail:
            raise RuntimeError("rpc down")
        m, p = payload["method"], payload["params"]
        if m == "getAccountInfo":
            a = accounts.get(p[0])
            if a is None:
                return {"result": {"value": None}}
            if a[0] == "mint":
                return {"result": {"value": {"owner": a[1] if len(a) > 1 else "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
                                             "lamports": 1, "data": {"parsed": {"type": "mint", "info": {}}}}}}
            if a[0] == "program":
                return {"result": {"value": {"owner": "BPFLoaderUpgradeab1e11111111111111111111111", "lamports": 5,
                                             "executable": True, "data": ["", "base64"]}}}
            if a[0] == "tokacct":
                # ('tokacct', mint, owner wallet, raw amount)
                return {"result": {"value": {"owner": "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA", "lamports": 2039280,
                                             "data": {"parsed": {"type": "account", "info": {
                                                 "mint": a[1], "owner": a[2],
                                                 "tokenAmount": {"amount": str(a[3]), "decimals": 6,
                                                                  "uiAmountString": str(a[3] / 1e6)}}}}}}}
            if a[0] == "tokraw":
                return {"result": {"value": {"owner": "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb", "lamports": 1,
                                             "data": ["", "base64"]}}}
            return {"result": {"value": {"owner": "11111111111111111111111111111111", "lamports": a[1],
                                         "data": ["", "base64"]}}}
        if m == "getTokenAccountsByOwner":
            a = accounts.get(p[0])
            if a and a[0] == "tokacct":
                a = accounts.get(a[2])
            vals = []
            if a and a[0] == "wallet" and a[2]:
                vals.append({"account": {"data": {"parsed": {"info": {"mint": CCAT, "tokenAmount": {
                    "amount": str(a[2]), "decimals": 6, "uiAmountString": str(a[2] / 1e6)}}}}}})
            return {"result": {"value": vals}}
        raise AssertionError("unexpected rpc " + m)
    return impl


ACCTS = {W1: ("wallet", 29110845, 14126602206042), EMPTY: ("wallet", 1000000, 0),
         COST: ("mint", "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"),
         POOL: ("program",)}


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


def dm(uid, text="/firstbuy"):
    return {"message_id": 1, "from": {"id": uid, "first_name": "t"}, "chat": {"id": uid, "type": "private"}, "text": text}


def grp(uid, text="/firstbuy"):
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


class Base(unittest.TestCase):
    mode = "admins"

    def setUp(self):
        self.p = mock.patch.object(F, "cfg", return_value={"mode": self.mode, "user_cooldown_seconds": 0})
        self.p.start()
        self.addCleanup(self.p.stop)
        F._STATE.clear()
        F._TAP.clear()
        F.COOL.clear()
        F._CACHE["market"] = None
        F._FAIL["t"] = -1e18   # Dec 31 2026 fix check M4: failure backoff is per test
        F._NAV.clear()
        for name, impl in (("GET_IMPL", fake_get), ("RPC_IMPL", fake_rpc(ACCTS))):
            g = mock.patch.object(F, name, impl)
            g.start()
            self.addCleanup(g.stop)


class Unit(Base):
    def test_modes(self):
        for m, on in (("off", False), ("admins", False), ("public", True), ("weird", False)):
            with mock.patch.object(F, "cfg", return_value={"mode": m}):
                self.assertEqual(F.is_on(), on)
                self.assertEqual(F.handles("firstbuy"), m in ("admins", "public"))
        self.assertTrue(F.handles("buyccat") or F.mode() == "off")

    def test_official_ca_and_buy_url_from_config(self):
        self.assertEqual(F.official_ca(), CCAT)
        self.assertTrue(F.official_buy_url().startswith("https://embercurve.fun/"))
        self.assertTrue(F.official_buy_url().endswith(CCAT))

    def test_amount_parsing(self):
        for s, v in (("25", 25.0), ("$25", 25.0), ("25 usd", 25.0), ("$ 12.50", 12.5), ("1,000", 1000.0),
                     ("25 dollars", 25.0), ("7,5", 7.5)):
            self.assertEqual(F.parse_amount(s), v, s)
        for s in ("0", "-5", "abc", "25 30", "2000000", "", "nan", "inf", W1):
            self.assertIsNone(F.parse_amount(s), s)

    def test_address_parsing(self):
        self.assertEqual(F.parse_address(W1), W1)
        self.assertEqual(F.parse_address("https://solscan.io/account/" + W1), W1)
        self.assertEqual(F.parse_address("https://solscan.io/token/" + CCAT), CCAT)
        self.assertEqual(F.parse_address("https://explorer.solana.com/address/%s?cluster=mainnet" % W1), W1)
        self.assertIsNone(F.parse_address("hello"))
        self.assertIsNone(F.parse_address("0" * 40))
        self.assertIsNone(F.parse_address(W1 + " " + EMPTY))

    def test_market_live_shape(self):
        mk = F.market()
        self.assertAlmostEqual(mk["price_usd"], 7.048039566e-06)
        self.assertAlmostEqual(mk["liquidity_usd"], 7138.8558)   # picks the most liquid pool where CCAT is base
        self.assertEqual(mk["quote_symbol"], "COST")
        self.assertEqual(mk["quote_mint"], COST)
        self.assertEqual(mk["fee_pct"], 2.0)
        self.assertAlmostEqual(mk["sol_price_usd"], 58.68)
        self.assertAlmostEqual(mk["quote_price_usd"], 1047.92)

    def test_market_sources_down_shows_unavailable(self):
        with mock.patch.object(F, "GET_IMPL", lambda u: fake_get(u, fail=("geckoterminal", "embercurve", "jup.ag"))):
            mk = F.market(refresh=True)
        self.assertIsNone(mk["price_usd"])
        t = F.estimate_screen(25, mk)[0]
        self.assertIn("unavailable", t)
        self.assertNotIn("About ", t)
        self.assertIn("unavailable", F.step3(mk)[0])

    def test_market_cache(self):
        calls = []

        def counting(u):
            calls.append(u)
            return fake_get(u)
        with mock.patch.object(F, "GET_IMPL", counting):
            F.market(refresh=True)
            n = len(calls)
            F.market()
            self.assertEqual(len(calls), n)

    def test_estimate_math(self):
        mk = {"price_usd": 0.0000070, "fee_pct": 2.0, "liquidity_usd": 7000.0}
        e = F.estimate(25, mk)
        self.assertAlmostEqual(e["fee_usd"], 0.5)
        spend = 24.5
        impact = spend / (3500 + spend) * 100
        self.assertAlmostEqual(e["impact_pct"], impact)
        self.assertAlmostEqual(e["tokens"], spend / 0.0000070 * (1 - impact / 100))
        big = F.estimate(1000, mk)
        self.assertGreater(big["share_pct"], 5)
        self.assertIn("moves the price", F.estimate_screen(1000, mk)[0])

    def test_check_wallet_with_ccat(self):
        res = F.check_address(W1)
        self.assertEqual(res["kind"], "wallet")
        self.assertAlmostEqual(res["ccat"], 14126602.206042)
        t = F.result_screen(res, F.market())[0]
        self.assertIn("holds 14,126,602 of the OFFICIAL $CCAT", t)
        self.assertIn("Worth about", t)

    def test_check_wallet_without_ccat(self):
        res = F.check_address(EMPTY)
        self.assertEqual(res["ccat"], 0.0)
        t = F.result_screen(res, None)[0]
        self.assertIn("no OFFICIAL $CCAT", t)
        self.assertIn(CCAT, t)
        self.assertIn("very little SOL", t)

    def test_check_mints(self):
        self.assertEqual(F.check_address(CCAT)["kind"], "official_mint")
        self.assertEqual(F.check_address(COST)["kind"], "other_mint")
        self.assertIn("NOT the official", F.result_screen(F.check_address(COST), None)[0])
        self.assertEqual(F.check_address(POOL)["kind"], "not_wallet")   # M2: program account is not a wallet

    def test_rpc_failure_is_not_reported_as_empty(self):
        B = FakeB()
        uid = new_uid()
        with mock.patch.object(F, "RPC_IMPL", fake_rpc(fail=True)):
            F.run(B, dm(uid, "/firstbuy " + W1), W1, True)
        t = B.sent[-1]["text"]
        self.assertIn("couldn't read Solana", t)
        self.assertNotIn("no OFFICIAL", t)

    def test_home_and_steps_navigation(self):
        B = FakeB()
        uid = new_uid()
        self.assertTrue(F.run(B, dm(uid), "", True))
        self.assertIn("6 short steps", B.sent[-1]["text"])
        seen = {}
        for n in range(1, 7):
            F._TAP.clear()
            F.on_callback(B, cb(uid, "fbuy:s%d" % n))
            t, kb = last_screen(B)
            seen[n] = t
            self.assertIn("Step %d of 6" % n, t)
            self.assertLess(len(t), 4096)
            btns = buttons(kb)
            if n > 1:
                self.assertIn("fbuy:s%d" % (n - 1), btns)
            if n < 6:
                self.assertIn("fbuy:s%d" % (n + 1), btns)
        self.assertIn(CCAT, seen[1])
        self.assertIn("embercurve.fun/t/" + CCAT, seen[2])
        self.assertIn("paired with COST", seen[3])
        self.assertIn("Pick an amount", seen[4])
        self.assertIn("every character", seen[5])
        self.assertIn("PUBLIC wallet address", seen[6])

    def test_copy_buttons(self):
        _t, kb = F.step1()
        copies = [b for row in kb["inline_keyboard"] for b in row if "copy_text" in b]
        self.assertEqual(copies[0]["copy_text"]["text"], CCAT)

    def test_amount_buttons(self):
        B = FakeB()
        uid = new_uid()
        for a in (10, 25, 50, 100):
            F._TAP.clear()
            F.on_callback(B, cb(uid, "fbuy:a%d" % a))
            t, kb = last_screen(B)
            self.assertIn("Rough estimate for $%d.00" % a, t)
            self.assertIn("fbuy:s5", buttons(kb))

    def test_typed_amount_and_address(self):
        B = FakeB()
        uid = new_uid()
        F.run(B, dm(uid), "", True)
        F.run(B, dm(uid, "$40"), "$40", True)
        self.assertIn("Rough estimate for $40.00", B.sent[-1]["text"])
        F.run(B, dm(uid, W1), W1, True)
        self.assertIn("holds 14,126,602", B.sent[-1]["text"])
        F.run(B, dm(uid, "https://solscan.io/token/" + COST), "https://solscan.io/token/" + COST, True)
        self.assertIn("NOT the official", B.sent[-1]["text"])

    def test_bad_input_hint_depends_on_expectation(self):
        B = FakeB()
        uid = new_uid()
        F.on_callback(B, cb(uid, "fbuy:custom"))
        F.run(B, dm(uid, "lots"), "lots", True)
        self.assertIn("dollar amount", B.sent[-1]["text"])
        F.run(B, dm(uid, "hello there"), "hello there", True)
        self.assertIn("dollar amount", B.sent[-1]["text"])   # still waiting for the amount
        F.set_state(uid, expect=None)
        F.run(B, dm(uid, "hello there"), "hello there", True)
        self.assertIn("PUBLIC wallet", B.sent[-1]["text"])

    def test_secret_refused_deleted_not_echoed(self):
        for text in (SEED, "[1,2,3]", "x" * 5):
            pass
        B = FakeB()
        uid = new_uid()
        self.assertTrue(F._pasted_secret(SEED))
        F.run(B, dm(uid, SEED), SEED, True)
        self.assertIn("STOP", B.sent[-1]["text"])
        self.assertNotIn("abandon", all_text(B))
        self.assertTrue(any(a[0] == "deleteMessage" for a in B.acts), B.acts)
        self.assertNotIn("abandon", json.dumps(B.logs))

    def test_normal_inputs_not_treated_as_secret(self):
        for s in (W1, CCAT, "25", "$25", "https://solscan.io/account/" + W1):
            self.assertFalse(F._pasted_secret(s), s)

    def test_group_gets_dm_button_only(self):
        B = FakeB()
        F.run(B, grp(new_uid(), "/firstbuy " + W1), W1, False)
        self.assertEqual(len(B.sent), 1)
        self.assertTrue(B.sent[0]["markup"]["inline_keyboard"][0][0]["url"].endswith("start=firstbuy"))
        self.assertNotIn(W1, B.sent[0]["text"])

    def test_admins_mode_blocks_non_admin(self):
        B = FakeB(admin=False)
        self.assertFalse(F.run(B, dm(new_uid()), "", True))
        self.assertEqual(B.sent, [])
        B2 = FakeB(admin=False)
        F.on_callback(B2, cb(new_uid(), "fbuy:s1"))
        self.assertFalse(any(a[0] == "editMessageText" for a in B2.acts))

    def test_public_mode_allows_non_admin(self):
        B = FakeB(admin=False)
        with mock.patch.object(F, "cfg", return_value={"mode": "public", "user_cooldown_seconds": 0}):
            self.assertTrue(F.run(B, dm(new_uid()), "", True))
        self.assertIn("6 short steps", B.sent[-1]["text"])

    def test_callback_in_group_opens_private(self):
        B = FakeB()
        F.on_callback(B, cb(new_uid(), "fbuy:s1", private=False))
        self.assertTrue(any(a[0] == "answerCallbackQuery" and a[2].get("url", "").endswith("start=firstbuy") for a in B.acts))

    def test_bad_callback_data(self):
        B = FakeB()
        for d in ("fbuy:s7", "fbuy:a999", "fbuy:", "fbuy:s1;drop", "fbuy:admin"):
            F.on_callback(B, cb(new_uid(), d))
        self.assertFalse(any(a[0] == "editMessageText" for a in B.acts))

    def test_tap_rate_limit(self):
        B = FakeB()
        uid = new_uid()
        F.on_callback(B, cb(uid, "fbuy:s1"))
        F.on_callback(B, cb(uid, "fbuy:s2"))
        edits = [a for a in B.acts if a[0] == "editMessageText"]
        self.assertEqual(len(edits), 1)

    def test_cooldown_non_admin_public(self):
        B = FakeB(admin=False)
        uid = new_uid()
        with mock.patch.object(F, "cfg", return_value={"mode": "public", "user_cooldown_seconds": 60}):
            F.run(B, dm(uid, "25"), "25", True)
            F.run(B, dm(uid, "30"), "30", True)
        self.assertIn("One moment", B.sent[-1]["text"])

    def test_log_redaction(self):
        self.assertEqual(F.redact_for_log("/firstbuy " + W1), "/firstbuy [input not logged]")
        self.assertEqual(F.redact_for_log("/buyccat@CostcopussycatCCAT_bot " + SEED), "/buyccat [input not logged]")
        self.assertIsNone(F.redact_for_log("/firstbuy"))
        self.assertIsNone(F.redact_for_log("hello"))
        self.assertFalse(F.mod_input_ok(W1))

    def test_redirect_guard(self):
        h = F._SameHostRedirects()
        req = urllib.request.Request("https://api.geckoterminal.com/x")
        with self.assertRaises(urllib.error.URLError):
            h.redirect_request(req, None, 302, "Found", {}, "https://evil.example/x")
        with self.assertRaises(urllib.error.URLError):
            h.redirect_request(req, None, 302, "Found", {}, "http://api.geckoterminal.com/x")
        self.assertIsNone(F.get_json("https://evil.example/x"))

    def test_paused_market_warning(self):
        with mock.patch.object(F, "GET_IMPL", lambda u: fake_get(u, paused=True)):
            mk = F.market(refresh=True)
        self.assertIn("paused", F.step3(mk)[0])

    def test_no_seed_request_in_any_screen(self):
        mk = F.market()
        screens = [F.home_screen(), F.step1(), F.step2(), F.step3(mk), F.amount_screen(), F.estimate_screen(25, mk),
                   F.step5(), F.step6(), F.result_screen(F.check_address(W1), mk)]
        for t, kb in screens:
            low = t.lower()
            self.assertNotIn("enter your seed", low)
            self.assertNotIn("paste your seed", low)
            self.assertLess(len(t), 4096)
            for row in kb["inline_keyboard"]:
                for b in row:
                    if "callback_data" in b:
                        self.assertLessEqual(len(b["callback_data"].encode()), 64)


def _registered():
    try:
        import guided_tools
        return "first_buy_tg" in guided_tools.TOOL_MODULES
    except Exception:  # noqa: BLE001
        return False


@unittest.skipUnless(_registered(), "not registered in guided_tools yet")
class Integration(Base):
    """Through the real bot.process(): commands, /start deep link, pasted input, menu and step buttons."""

    @classmethod
    def setUpClass(cls):
        import bot
        cls.bot = bot
        cls.tmp = tempfile.mkdtemp(prefix="firstbuybot_")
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
                mock.patch.object(F, "cfg", return_value={"mode": mode, "user_cooldown_seconds": 0}), \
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

    def test_admin_dm_command_and_start_link(self):
        for text in ("/firstbuy", "/buyccat", "/start firstbuy"):
            acts, sent, uid = self.msg(text)
            self.assertTrue(any("6 short steps" in t for _w, t, _k in sent), (text, sent))

    def test_admin_dm_with_amount(self):
        acts, sent, uid = self.msg("/firstbuy 25")
        self.assertTrue(any("Rough estimate for $25.00" in t for _w, t, _k in sent), sent)

    def test_pasted_wallet_after_prompt(self):
        acts, sent, uid = self.msg("/firstbuy")
        m = {"message_id": 5, "from": {"id": uid, "first_name": "t"}, "chat": {"id": uid, "type": "private"},
             "text": W1, "date": int(time.time())}
        acts, sent = self.drive({"update_id": uid + 1, "message": m}, True)
        self.assertTrue(any("holds 14,126,602" in t for _w, t, _k in sent), sent)

    def test_pasted_amount_after_custom_button(self):
        acts, sent, uid = self.msg("/firstbuy")
        self.drive({"update_id": uid + 1, "callback_query": cb(uid, "fbuy:custom")}, True)
        m = {"message_id": 6, "from": {"id": uid, "first_name": "t"}, "chat": {"id": uid, "type": "private"},
             "text": "$35", "date": int(time.time())}
        acts, sent = self.drive({"update_id": uid + 2, "message": m}, True)
        self.assertTrue(any("Rough estimate for $35.00" in t for _w, t, _k in sent), sent)

    def test_non_admin_gets_nothing(self):
        acts, sent, uid = self.msg("/firstbuy", privileged=False)
        self.assertFalse(any("Safe First Buy" in t for _w, t, _k in sent), sent)

    def test_public_non_admin_can_use(self):
        acts, sent, uid = self.msg("/firstbuy", privileged=False, mode="public")
        self.assertTrue(any("6 short steps" in t for _w, t, _k in sent), sent)

    def test_group_command_gives_dm_button(self):
        acts, sent, uid = self.msg("/firstbuy " + W1, private=False)
        hits = [(t, k) for _w, t, k in sent if "Safe First Buy of $CCAT guide in a private chat" in t]
        self.assertEqual(len(hits), 1, sent)
        self.assertTrue(hits[0][1]["reply_markup"]["inline_keyboard"][0][0]["url"].endswith("start=firstbuy"))

    def test_step_buttons_route_through_bot(self):
        acts, sent, uid = self.msg("/firstbuy")
        acts, sent = self.drive({"update_id": uid + 1, "callback_query": cb(uid, "fbuy:s3")}, True)
        edits = [a for a in acts if a[0] == "editMessageText"]
        self.assertTrue(edits and "Step 3 of 6" in edits[-1][2]["text"], acts)

    def test_menu_open_button_deep_links(self):
        uid = new_uid()
        acts, sent = self.drive({"update_id": uid, "callback_query": cb(uid, "firstbuy:open")}, True)
        self.assertTrue(any(a[0] == "answerCallbackQuery" and a[2].get("url", "").endswith("start=firstbuy") for a in acts), acts)

    def test_menu_button_admins_only_private(self):
        import free_tools_menu as M
        with mock.patch.object(F, "cfg", return_value={"mode": "admins"}):
            for v in ({"private": False, "admin": True}, {"private": True, "admin": False}, {"private": False, "admin": False}):
                self.assertNotIn("firstbuy:open", [b.get("callback_data") for _c, _l, btns in M.grouped(v) for b in btns], v)
            found = [(c, b.get("text")) for c, _l, btns in M.grouped({"private": True, "admin": True}) for b in btns
                     if b.get("callback_data") == "firstbuy:open"]
        self.assertEqual(len(found), 1, found)
        self.assertEqual(found[0][1], "\U0001F6D2 Safe First Buy of $CCAT")

    def test_other_tools_still_registered(self):
        import guided_tools
        for name in ("wallet_pnl_tg", "holder_tracker_tg", "onboarding_wizard_tg", "tx_explainer_tg", "token_scanner_tg"):
            self.assertIn(name, guided_tools.TOOL_MODULES)

    def test_input_not_in_logs(self):
        import guided_tools
        self.assertEqual(guided_tools.redact_for_log("/firstbuy " + W1), "/firstbuy [input not logged]")


# ---------------- Dec 30 2026: Kepler #2 v1 review fixes ----------------
TA_CCAT = "7xKXtg2CW87d97TXJSDpbD5jBkheTqA83TZRuJosgAsU"     # a $CCAT token account owned by W1
TA_COST = "9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM"     # a COST token account owned by W1
TA_EMPTY = "4Nd1mYQkq7hWqJqJqJqJqJqJqJqJqJqJqJqJqJqJqJq"
TOKRAW = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"


def fake_rpc2(extra=None, fail=False):
    accts = dict(ACCTS)
    accts.update({TA_CCAT: ("tokacct", CCAT, W1, 5000000000), TA_COST: ("tokacct", COST, W1, 2000000),
                  TOKRAW: ("tokraw",)})
    accts.update(extra or {})
    return fake_rpc(accts, fail=fail)


class ReviewFixes(Base):
    def setUp(self):
        super().setUp()
        F._REFRESH["t"] = -1e18
        g = mock.patch.object(F, "RPC_IMPL", fake_rpc2())
        g.start()
        self.addCleanup(g.stop)

    # ---- M1
    def test_m1_market_tap_does_not_block_update_thread(self):
        import threading
        release = threading.Event()
        started = threading.Event()

        def slow(u):
            started.set()
            release.wait(5)
            return fake_get(u)
        B = FakeB()
        uid = new_uid()
        with mock.patch.object(F, "SYNC", False), mock.patch.object(F, "GET_IMPL", slow):
            t0 = time.monotonic()
            F.on_callback(B, cb(uid, "fbuy:s3"))
            dt = time.monotonic() - t0
            self.assertLess(dt, 1.0, dt)
            self.assertTrue(started.wait(2))
            first = [a for a in B.acts if a[0] == "editMessageText"][-1][2]["text"]
            self.assertIn("Loading live numbers", first)
            release.set()
            for _ in range(100):
                if "paired with COST" in [a for a in B.acts if a[0] == "editMessageText"][-1][2]["text"]:
                    break
                time.sleep(0.05)
        last = [a for a in B.acts if a[0] == "editMessageText"][-1][2]["text"]
        self.assertIn("Step 3 of 6", last)
        self.assertIn("paired with COST", last)

    def test_m1_fresh_cache_served_without_fetch(self):
        F.market()
        calls = []

        def counting(u):
            calls.append(u)
            return fake_get(u)
        B = FakeB()
        with mock.patch.object(F, "GET_IMPL", counting):
            for d in ("fbuy:s3", "fbuy:a25"):
                F._TAP.clear()
                F.on_callback(B, cb(new_uid(), d))
        self.assertEqual(calls, [])

    def test_m1_stale_cache_shown_while_refreshing(self):
        F.market()
        F._CACHE["t"] = F.CLOCK() - 1000   # older than the 120 s TTL, younger than 30 min
        B = FakeB()
        F.on_callback(B, cb(new_uid(), "fbuy:s3"))
        edits = [a[2]["text"] for a in B.acts if a[0] == "editMessageText"]
        self.assertIn("paired with COST", edits[0])
        self.assertNotIn("Loading", edits[0])

    def test_m1_failed_refresh_falls_back_to_cached_numbers(self):
        good = F.market()
        F._CACHE["t"] = F.CLOCK() - 600
        with mock.patch.object(F, "GET_IMPL", lambda u: fake_get(u, fail=("geckoterminal", "embercurve"))):
            mk = F.market(refresh=True)
        self.assertTrue(mk.get("stale"))
        self.assertEqual(mk["price_usd"], good["price_usd"])
        self.assertIn("last numbers I loaded", F.step3(mk)[0])
        self.assertIn("last numbers I loaded", F.estimate_screen(25, mk)[0])
        self.assertIsNotNone(F._CACHE["market"]["price_usd"])   # good cache not overwritten by the failure

    def test_m1_refresh_gap_limits_live_refetches(self):
        calls = []

        def counting(u):
            calls.append(u)
            return fake_get(u)
        B = FakeB()
        with mock.patch.object(F, "GET_IMPL", counting):
            F.on_callback(B, cb(new_uid(), "fbuy:refresh"))
            n = len(calls)
            self.assertGreater(n, 0)
            for _ in range(5):
                F.on_callback(B, cb(new_uid(), "fbuy:refresh"))
            self.assertEqual(len(calls), n)
        t = [a[2]["text"] for a in B.acts if a[0] == "editMessageText"][-1]
        self.assertIn("less than 30 seconds ago", t)
        F._REFRESH["t"] = F.CLOCK() - 31
        F._CACHE["t"] = F.CLOCK() - 31   # fix check M3: the gap is based on the last successful fetch too
        with mock.patch.object(F, "GET_IMPL", counting):
            F.on_callback(B, cb(new_uid(), "fbuy:refresh"))
        self.assertGreater(len(calls), n)

    def test_m1_non_admin_tap_cooldown_uses_cache(self):
        F.market()
        F._CACHE["t"] = F.CLOCK() - 1000
        calls = []

        def counting(u):
            calls.append(u)
            return fake_get(u)
        B = FakeB(admin=False)
        uid = new_uid()
        with mock.patch.object(F, "cfg", return_value={"mode": "public", "user_cooldown_seconds": 60}), \
                mock.patch.object(F, "GET_IMPL", counting):
            F.on_callback(B, cb(uid, "fbuy:s3"))
            n = len(calls)
            self.assertGreater(n, 0)
            F._CACHE["t"] = F.CLOCK() - 1000
            F._TAP.clear()
            F.on_callback(B, cb(uid, "fbuy:s3"))
            self.assertEqual(len(calls), n)

    def test_m1_timeouts_and_budget(self):
        self.assertLessEqual(F.GET_TIMEOUT, 8.0)
        self.assertLessEqual(F.MARKET_BUDGET, 15.0)
        seen = []

        class Op:
            def open(self, req, timeout=None):
                seen.append(timeout)
                raise OSError("down")
        with mock.patch.object(F, "GET_IMPL", None), mock.patch.object(F, "_OPENER", Op()):
            self.assertIsNone(F.get_json("https://api.geckoterminal.com/x"))
            self.assertIsNone(F.get_json("https://api.geckoterminal.com/x", deadline=time.monotonic() - 1))
        self.assertTrue(seen and all(t <= F.GET_TIMEOUT for t in seen), seen)
        self.assertEqual(len(seen), 2)   # past the deadline, no request is made

    def test_m1_single_flight(self):
        import threading
        calls = []
        gate = threading.Event()

        def slow(u):
            calls.append(u)
            gate.wait(2)
            return fake_get(u)
        out = []
        with mock.patch.object(F, "GET_IMPL", slow):
            ts = [threading.Thread(target=lambda: out.append(F.market(refresh=True))) for _ in range(3)]
            for t in ts:
                t.start()
            time.sleep(0.2)
            gate.set()
            for t in ts:
                t.join(5)
        self.assertEqual(len(calls), 3, calls)   # one fetch = GeckoTerminal + EmberCurve + Jupiter
        self.assertEqual(len(out), 3)

    def test_m1_busy_jobs_reports_busy(self):
        B = FakeB()
        with mock.patch.object(F.JOBS, "try_start", return_value=False):
            F.on_callback(B, cb(new_uid(), "fbuy:s3"))
        t = [a[2]["text"] for a in B.acts if a[0] == "editMessageText"][-1]
        self.assertIn("busy", t)

    # ---- M2
    def test_m2_official_ccat_token_account(self):
        res = F.check_address(TA_CCAT)
        self.assertEqual(res["kind"], "token_account")
        self.assertTrue(res["official"])
        self.assertAlmostEqual(res["amount"], 5000.0)
        self.assertEqual(res["owner"], W1)
        t = F.result_screen(res, F.market())[0]
        self.assertIn("TOKEN ACCOUNT, not a wallet", t)
        self.assertIn("holds 5,000 of the OFFICIAL $CCAT", t)
        self.assertIn(W1, t)
        self.assertNotIn("no OFFICIAL", t)
        self.assertNotIn("copycat", t)

    def test_m2_other_token_account_resolves_owner_wallet(self):
        res = F.check_address(TA_COST)
        self.assertEqual(res["kind"], "token_account")
        self.assertFalse(res["official"])
        self.assertEqual(res["owner"], W1)
        self.assertAlmostEqual(res["owner_ccat"], 14126602.206042)
        t = F.result_screen(res, None)[0]
        self.assertIn("different token", t)
        self.assertIn("That wallet holds 14,126,602 of the OFFICIAL $CCAT", t)

    def test_m2_program_account_is_not_a_wallet(self):
        res = F.check_address(POOL)
        self.assertEqual(res["kind"], "not_wallet")
        t = F.result_screen(res, None)[0]
        self.assertIn("not a wallet address", t)
        self.assertNotIn("no OFFICIAL", t)
        self.assertEqual(F.check_address(TOKRAW)["kind"], "not_wallet")

    def test_m2_real_wallet_still_works(self):
        self.assertEqual(F.check_address(W1)["kind"], "wallet")
        self.assertEqual(F.check_address(EMPTY)["kind"], "wallet")
        missing = "Vote111111111111111111111111111111111111111"
        self.assertTrue(F.valid_address(missing))
        self.assertEqual(F.check_address(missing)["kind"], "wallet")   # unused address = empty wallet

    def test_m2_token_account_through_run(self):
        B = FakeB()
        uid = new_uid()
        F.run(B, dm(uid, TA_CCAT), TA_CCAT, True)
        self.assertIn("TOKEN ACCOUNT", B.sent[-1]["text"])
        self.assertIn("Worth about", B.sent[-1]["text"])

    # ---- L1
    def test_l1_official_ca_answered_when_rpc_down(self):
        with mock.patch.object(F, "RPC_IMPL", fake_rpc(fail=True)):
            self.assertEqual(F.check_address(CCAT)["kind"], "official_mint")
            B = FakeB()
            F.run(B, dm(new_uid(), CCAT), CCAT, True)
        self.assertIn("OFFICIAL $CCAT contract address", B.sent[-1]["text"])
        self.assertNotIn("couldn't read Solana", B.sent[-1]["text"])

    # ---- L2
    def test_l2_pool_without_base_or_with_ccat_as_quote_skipped(self):
        def pools(u):
            if "geckoterminal" in u:
                return {"data": [
                    {"attributes": {"address": "NoBase", "name": "X / Y", "base_token_price_usd": "99",
                                    "reserve_in_usd": "999999"}, "relationships": {}},
                    {"attributes": {"address": POOL, "name": "CCAT / COST", "base_token_price_usd": "0.0000070",
                                    "reserve_in_usd": "7000"},
                     "relationships": {"base_token": {"data": {"id": "solana_" + CCAT}},
                                       "quote_token": {"data": {"id": "solana_" + COST}}}},
                ]}
            return fake_get(u)
        with mock.patch.object(F, "GET_IMPL", pools):
            mk = F.market(refresh=True)
        self.assertEqual(mk["pool"], POOL)
        self.assertAlmostEqual(mk["price_usd"], 0.0000070)

    def test_l2_bad_quote_mint_not_sent_to_jupiter(self):
        urls = []

        def bad(u):
            urls.append(u)
            if "geckoterminal" in u:
                return {"data": [{"attributes": {"address": POOL, "name": "CCAT / ???", "base_token_price_usd": "1",
                                                "reserve_in_usd": "5"},
                                 "relationships": {"base_token": {"data": {"id": "solana_" + CCAT}},
                                                   "quote_token": {"data": {"id": "solana_../../evil?x=1"}}}}]}
            if "embercurve" in u:
                return None
            return {F.WSOL: {"usdPrice": 58.0}}
        with mock.patch.object(F, "GET_IMPL", bad):
            mk = F.market(refresh=True)
        self.assertIsNone(mk["quote_mint"])
        jup = [u for u in urls if "jup.ag" in u]
        self.assertEqual(jup, [F.JUP_PRICE + F.WSOL])

    # ---- L3
    def test_l3_pay_in_quote_wording(self):
        def ember(piq):
            def g(u):
                d = fake_get(u)
                if "embercurve" in u and piq is not None:
                    d = {"market": dict(d["market"], payInQuote=piq)}
                return d
            return g
        with mock.patch.object(F, "GET_IMPL", ember(True)):
            t = F.step3(F.market(refresh=True))[0]
        self.assertIn("asks you to pay with COST", t)
        self.assertNotIn("may ask", t)
        with mock.patch.object(F, "GET_IMPL", ember(None)):
            t = F.step3(F.market(refresh=True))[0]
        self.assertIn("may ask you to pay with COST", t)

    # ---- L5
    def test_l5_estimate_docstring_and_tap_lock(self):
        self.assertNotIn("min_tokens", F.estimate.__doc__)
        import inspect
        self.assertIn("with _LOCK", inspect.getsource(F._too_fast))

    def test_h1_retired_notice_shown_without_reward_claims(self):
        # H1 (owner-approved safe fix, Dec 31 2026): Step 2 says EmberCurve has retired $CCAT; no rewards claims anywhere
        mk = F.market()
        screens = (F.home_screen(), F.step1(), F.step2(), F.step3(mk), F.amount_screen(), F.estimate_screen(25, mk),
                   F.step5(), F.step6())
        allt = chr(10).join(x[0] for x in screens)
        s2, kb2 = F.step2()
        self.assertIn("EmberCurve has retired $CCAT", s2)
        self.assertIn("still trade on chain", s2)
        self.assertNotIn("official place to trade", allt)
        self.assertNotIn("Official EmberCurve", allt + json.dumps(kb2))
        self.assertIn("retired $CCAT", F.step5()[0])
        self.assertNotIn("reward", allt.lower())
        self.assertNotIn("owed", allt.lower())

    def test_h1_public_mode_lets_non_admin_use_firstbuy(self):
        with mock.patch.object(F, "cfg", return_value={"mode": "public"}):
            self.assertTrue(F.allowed(None, {"id": 424242}))
            self.assertTrue(F.is_on())


class PublicMenuButton(Base):
    def test_l4_menu_button_shows_in_public_mode(self):
        import free_tools_menu as M
        with mock.patch.object(F, "cfg", return_value={"mode": "public"}):
            for v in ({"private": True, "admin": False}, {"private": False, "admin": False},
                      {"private": True, "admin": True}, None):
                found = [b for _c, _l, btns in M.grouped(v) for b in btns if b.get("callback_data") == "firstbuy:open"]
                self.assertEqual(len(found), 1, (v, found))
        with mock.patch.object(F, "cfg", return_value={"mode": "off"}):
            found = [b for _c, _l, btns in M.grouped({"private": True, "admin": True}) for b in btns
                     if b.get("callback_data") == "firstbuy:open"]
            self.assertEqual(found, [])


class FixCheckDec31(ReviewFixes):
    """Dec 31 2026 Claude fix check on the public /firstbuy build (M1-M5, L1-L4)."""

    def edits(self, B):
        return [a[2]["text"] for a in B.acts if a[0] == "editMessageText"]

    def test_fc_m1_rejected_refresh_never_leaves_loading(self):
        F.market()
        F._CACHE["t"] = F.CLOCK() - 600
        B = FakeB()
        with mock.patch.object(F.JOBS, "try_start", return_value=False):
            F.on_callback(B, cb(new_uid(), "fbuy:refresh"))
        t = self.edits(B)[-1]
        self.assertNotIn("Loading live numbers", t)
        self.assertIn("paired with COST", t)
        self.assertIn("last numbers I loaded", t)
        self.assertEqual(F._REFRESH["t"], -1e18)   # slot not used by a rejected job

    def test_fc_m1_rejected_refresh_without_cache_says_busy(self):
        B = FakeB()
        with mock.patch.object(F.JOBS, "try_start", return_value=False):
            F.on_callback(B, cb(new_uid(), "fbuy:refresh"))
        self.assertIn("busy", self.edits(B)[-1])

    def test_fc_m1_failed_refresh_not_reported_as_refreshed(self):
        F.market()
        F._CACHE["t"] = F.CLOCK() - 600
        B = FakeB()
        with mock.patch.object(F, "GET_IMPL", lambda u: fake_get(u, fail=("geckoterminal", "embercurve", "jup"))):
            F.on_callback(B, cb(new_uid(), "fbuy:refresh"))
            F._TAP.clear()
            F.on_callback(B, cb(new_uid(), "fbuy:refresh"))
        t = self.edits(B)[-1]
        self.assertNotIn("refreshed less than", t)

    def test_fc_m2_late_worker_does_not_overwrite_newer_screen(self):
        import threading
        release = threading.Event()

        def slow(u):
            release.wait(5)
            return fake_get(u)
        B = FakeB()
        uid = new_uid()
        with mock.patch.object(F, "SYNC", False), mock.patch.object(F, "GET_IMPL", slow):
            F.on_callback(B, cb(uid, "fbuy:s3"))
            F._TAP.clear()
            F.on_callback(B, cb(uid, "fbuy:s5"))   # user moves on to step 5
            release.set()
            time.sleep(0.6)
            for _ in range(40):
                if F.JOBS and not getattr(F.JOBS, "running", 0):
                    break
                time.sleep(0.05)
        t = self.edits(B)[-1]
        self.assertIn("Step 5 of 6", t)
        self.assertNotIn("Step 3 of 6", t)

    def test_fc_m2_token_changes_on_every_tap(self):
        a = F._nav_bump(1, 2)
        b = F._nav_bump(1, 2)
        self.assertNotEqual(a, b)
        self.assertFalse(F._nav_current(1, 2, a))
        self.assertTrue(F._nav_current(1, 2, b))

    def test_fc_m3_old_cache_marked_stale(self):
        F.market()
        F._CACHE["t"] = F.CLOCK() - 600   # past the 120 s TTL
        c = F.cached_market()
        self.assertTrue(c.get("stale"))
        self.assertIn("last numbers I loaded", F.step3(c)[0])
        F._CACHE["t"] = F.CLOCK() - 10
        self.assertFalse(F.cached_market().get("stale"))

    def test_fc_m3_cooldown_tap_shows_stale_note(self):
        F.market()
        B = FakeB(admin=False)
        uid = new_uid()
        with mock.patch.object(F, "cfg", return_value={"mode": "public", "user_cooldown_seconds": 60}):
            F.on_callback(B, cb(uid, "fbuy:s3"))
            F._CACHE["t"] = F.CLOCK() - 1000
            F._TAP.clear()
            F.on_callback(B, cb(uid, "fbuy:s3"))
        self.assertIn("last numbers I loaded", self.edits(B)[-1])

    def test_fc_m4_failed_fetch_backs_off(self):
        calls = []

        def down(u):
            calls.append(u)
            return None
        F.market()
        F._CACHE["t"] = F.CLOCK() - 600
        with mock.patch.object(F, "GET_IMPL", down):
            mk1 = F.market()
            n = len(calls)
            self.assertGreater(n, 0)
            for _ in range(5):
                mk = F.market()
            self.assertEqual(len(calls), n)   # no new 12 s fetches during the backoff
        self.assertTrue(mk1.get("stale") and mk.get("stale"))
        self.assertIsNotNone(mk["price_usd"])
        F._FAIL["t"] = F.CLOCK() - F.FAIL_BACKOFF - 1
        with mock.patch.object(F, "GET_IMPL", down):
            F.market()
        self.assertGreater(len(calls), n)

    def test_fc_m4_backoff_without_cache_is_fast_and_empty(self):
        F._FAIL["t"] = F.CLOCK()
        with mock.patch.object(F, "GET_IMPL", lambda u: self.fail("fetched during backoff")):
            mk = F.market()
        self.assertIsNone(mk["price_usd"])
        self.assertIn("unavailable", F.step3(mk)[0])

    def test_fc_m5_ember_other_market_not_mixed(self):
        other = "So11111111111111111111111111111111111111112"

        def g(u):
            if "embercurve.fun" in u:
                return {"market": {"mint": CCAT, "quoteTicker": "SOL", "quoteMint": other, "feeBps": 100, "paused": True}}
            return fake_get(u)
        with mock.patch.object(F, "GET_IMPL", g):
            mk = F.market(refresh=True)
        self.assertEqual(mk["quote_mint"], COST)
        self.assertEqual(mk["quote_symbol"], "COST")
        self.assertIsNone(mk["fee_pct"])
        self.assertIsNone(mk["paused"])
        self.assertEqual(mk["ember_other_market"], "SOL")
        self.assertIn("different market", F.step3(mk)[0])
        self.assertIn("different market", F.estimate_screen(25, mk)[0])

    def test_fc_m5_ember_same_market_still_merged(self):
        mk = F.market(refresh=True)
        self.assertEqual(mk["fee_pct"], 2.0)
        self.assertNotIn("ember_other_market", mk)

    def test_fc_l1_step3_no_official_or_reopen_wording(self):
        t = F.step3(F.market())[0]
        self.assertNotIn("official page", t)
        with mock.patch.object(F, "GET_IMPL", lambda u: fake_get(u, paused=True)):
            F._CACHE["market"] = None
            t2 = F.step3(F.market(refresh=True))[0]
        self.assertIn("paused", t2)
        self.assertNotIn("Wait until it is open again", t2)
        self.assertNotIn("official market", t2)

    def test_fc_l2_partial_failure_keeps_last_price(self):
        good = F.market()
        F._CACHE["t"] = F.CLOCK() - 600
        with mock.patch.object(F, "GET_IMPL", lambda u: fake_get(u, fail=("geckoterminal",))):
            mk = F.market(refresh=True)
        self.assertEqual(mk["price_usd"], good["price_usd"])
        self.assertTrue(mk.get("stale"))
        self.assertIsNotNone(F._CACHE["market"]["price_usd"])

    def test_fc_l3_fmt_tokens_zero_and_tiny(self):
        self.assertEqual(F.fmt_tokens(0), "0")
        self.assertEqual(F.fmt_tokens(0.0), "0")
        self.assertEqual(F.fmt_tokens(0.0000001), "<0.000001")
        self.assertEqual(F.fmt_tokens(0.5), "0.5")
        self.assertNotIn("0.", F.fmt_tokens(0) + " ")

    def test_fc_l4_wallet_check_has_overall_deadline(self):
        clock = [1000.0]
        calls = []

        def hang(url, payload):
            calls.append(payload["method"])
            clock[0] += F.RPC_TIMEOUT
            raise OSError("timeout")
        with mock.patch.object(F, "RPC_IMPL", hang), mock.patch.object(F.time, "monotonic", lambda: clock[0]):
            with self.assertRaises(RuntimeError):
                F.check_address(W1)
        self.assertLessEqual(len(calls), 3)
        self.assertLessEqual(F.RPC_TIMEOUT, 10.0)


class FixCheckRound2(Base):
    """Jan 1 2027 Claude fix-check round 2 on /firstbuy."""

    def setUp(self):
        super().setUp()
        F._REFRESH["t"] = -1e18
        g = mock.patch.object(F, "RPC_IMPL", fake_rpc2())
        g.start()
        self.addCleanup(g.stop)

    def edits(self, B):
        return [a[2]["text"] for a in B.acts if a[0] == "editMessageText"]

    def test_r2_m1_instant_worker_result_not_overwritten(self):
        B = FakeB()
        with mock.patch.object(F, "SYNC", False):
            F.on_callback(B, cb(new_uid(), "fbuy:refresh"))
            for _ in range(100):
                if "paired with COST" in self.edits(B)[-1]:
                    break
                time.sleep(0.02)
            time.sleep(0.3)
        t = self.edits(B)[-1]
        self.assertIn("paired with COST", t)
        self.assertNotIn("Loading", t)
        self.assertIn("Loading", self.edits(B)[0])

    def test_r2_m1_backoff_instant_worker(self):
        F._FAIL["t"] = F.CLOCK()
        B = FakeB()
        with mock.patch.object(F, "SYNC", False):
            F.on_callback(B, cb(new_uid(), "fbuy:s3"))
            time.sleep(0.4)
        self.assertNotIn("Loading", self.edits(B)[-1])

    def test_r2_m2_gt_outage_does_not_mix_markets(self):
        F.market()
        F._CACHE["t"] = F.CLOCK() - 600

        def g(u):
            if "geckoterminal" in u:
                return None
            if "embercurve.fun" in u:
                return {"market": {"mint": CCAT, "quoteTicker": "SOL", "quoteMint": F.WSOL, "feeBps": 100, "paused": True}}
            return fake_get(u)
        with mock.patch.object(F, "GET_IMPL", g):
            mk = F.market(refresh=True)
        self.assertEqual(mk["quote_mint"], COST)
        self.assertEqual(mk["quote_symbol"], "COST")
        self.assertIsNone(mk["fee_pct"])
        self.assertIsNone(mk["paused"])
        self.assertTrue(mk.get("ember_other_market"))
        self.assertTrue(mk.get("stale"))
        self.assertIn("different market", F.step3(mk)[0])

    def test_r2_l1_pool_without_price_keeps_good_cache(self):
        good = F.market()
        F._CACHE["t"] = F.CLOCK() - 600
        with mock.patch.object(F, "GET_IMPL", lambda u: fake_get(u, price=None)):
            mk = F.market(refresh=True)
        self.assertEqual(mk["price_usd"], good["price_usd"])
        self.assertTrue(mk.get("stale"))
        self.assertEqual(F._CACHE["market"]["price_usd"], good["price_usd"])

    def test_r2_l2_failed_first_fetch_not_reported_refreshed(self):
        B = FakeB()
        with mock.patch.object(F, "GET_IMPL", lambda u: None):
            F.on_callback(B, cb(new_uid(), "fbuy:refresh"))
            F._TAP.clear()
            F._REFRESH["t"] = -1e18
            F.on_callback(B, cb(new_uid(), "fbuy:refresh"))
        self.assertIsNone(F._CACHE["market"])
        self.assertNotIn("refreshed less than", self.edits(B)[-1])

    def test_r2_l3_nav_tokens_never_reused(self):
        a = F._nav_bump(5, 6)
        for i in range(5100):
            F._nav_bump(1000 + i, 1)
        b = F._nav_bump(5, 6)
        self.assertGreater(b, a)
        self.assertFalse(F._nav_current(5, 6, a))
        self.assertTrue(F._nav_current(5, 6, b))


if __name__ == "__main__":
    unittest.main(verbosity=2)
