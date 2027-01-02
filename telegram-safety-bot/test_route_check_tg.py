#!/usr/bin/env python3
"""Safe Swap Route Checker (/routecheck) tests. Offline, dry-run, no network.

Unit tests use a fake bot object and fake replies shaped like the real Jupiter, GeckoTerminal, EmberCurve and public
Solana RPC answers (including the real Meteora DBC pool account bytes read on Dec 30 2026). Integration tests drive the
real bot.process() with Telegram calls mocked."""
import os
import tempfile
_BW = tempfile.mkdtemp(prefix="bwtest_")
os.environ["BAG_WATCH_DB"] = os.path.join(_BW, "bw.sqlite")
import base64  # noqa: E402
import json  # noqa: E402
import sys  # noqa: E402
import time  # noqa: E402
import unittest  # noqa: E402
from unittest import mock  # noqa: E402

os.environ.pop("TELEGRAM_BOT_TOKEN", None)
os.environ["DRY_RUN"] = "1"
HERE = "/workspace/telegram"   # live bot folder (tests redirect bot state files to temp dirs)
STAGE = os.environ.get("ROUTECHECK_STAGE")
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

import route_check_tg as R  # noqa: E402

atexit.register(shutil.rmtree, _BW, True)
R.SLEEP = lambda s: None
R.SYNC = True
R.CFG_PATH = os.path.join(HERE, "config.json")
with open(R.CFG_PATH, encoding="utf-8") as _f:
    LIVE_CFG = json.load(_f)
CCAT = LIVE_CFG["contract_address"]
COST = "CZEB3WNZuF2Yz1z2H81RcCk8T7fsw82KB33zqamASVsg"
POOL = "3i9HGe74b5UBWBrgJSvVuJj2xL446EBTAwUGoLMNgELW"
QUOTE_VAULT = "F6NjJLzBLJrV16Lsi2wLUbQthJ3kJSRJhpXqgyCdzqQg"
CONFIG = "89YZF7sRGFhcoz8uuXQs7cadVkdCBoF1zbHGfbzatkJk"
# Real PoolConfig account bytes of the official pool, read Dec 30 2026 (curve: L 1.2186e30 up to sqrt 3.6612e15).
CFG_HEX = "1a6c0e7b74e6812babb2097a0b2cd6a9441c0f820b405027c1701a2a8f491a2bc8bc562c0c7541a3e741ff1d7dc672c71e709aa349b9d37ebaa515761a4fb6dc64e5aed085b92a53e741ff1d7dc672c71e709aa349b9d37ebaa515761a4fb6dc64e5aed085b92a538017b42c000000003c0000000000000079060000000000001400010000000000010000000000000060a4dc007907000001000a00780088130000000000000000cb10c7bab88d06000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000101060000013c002800060100010a0000000000000000bc895879ba500200f16c840000000000e932a56457b40000b3bd9ac5cf010d0000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000080c6a47e8d03000080c6a47e8d03000000c80000010000000000000000000000000000000000000000000000000000f7d13ff6ae6504000000000000000000b3bd9ac5cf010d000000000000000000dabbe01c25c90038f0cc72610f0000009b57694ea91a5c84b1c4feff00000000ff7125d505310dffe36a020000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000"
FAKE_CCAT = "5NXzbLD9bU61gjW7DLCsFcMWATRd93W4LS3vAUH17f7u"   # "Classic Cat", symbol CCAT, not official
BONK = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"
WALLET = "6MgFGfbSxnceexXPv7Gm2jXamQgXZ3rZrXGwLZE8W3Mb"
SEED = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"  # well-known test phrase
PRIV_B58 = "5" * 30 + "1" * 58   # 88 base58 chars, key-shaped, not a real key
POOL_HEX = ("d5e005d16245775ca9141c6b00000000000000000000000049eccf1f614c0500000000000000000060ea000000000000"
            "0000000000000000000000000000000000000000000000006a3222a658e349f364c945bd0f5cabeca60e460bee73adaf"
            "c0f2b5f4fd8ab139e49f3a6d37ca4bec006c3b745a5420c242f860920111c979b4707873632ca2e4c9567d2ae5e2dd51"
            "c660b51ae0ba5fccaa876467340f980cafa58a373cbe732a14835ff3f5e44b809b7739f36d4a55242e1dffef784b234b"
            "0bbe5d1577f6be12d1641724cbdbca63792430a0c35dbf426c648d1f4f63eee91aee6c1860a8d2a51ef0bc6375f50200"
            "24d50d0000000000000000000000000081540100000000000000000000000000a002000000000000994f704de64b0500"
            "0000000000000000f356b16a000000000000000000000000000000000000000081540100000000000000000000000000"
            "455405000000000000000000000000000000000000000000000000000000000000000100000000001400000000000000"
            "00000000000000000000000000000000000000000000000000000000000000000000000000000000")
_uid = [950000000]


def new_uid():
    _uid[0] += 1
    return _uid[0]


CALLS = []


def fake_get(url, fail=(), paused=False, direct_ok=False, no_route_for=(), jup_down=False):
    CALLS.append(url)
    if any(f in url for f in fail):
        return None
    if "geckoterminal" in url and "/tokens/" in url:
        mint = url.split("/tokens/")[1].split("/")[0]
        if mint == CCAT:
            return {"data": [
                {"attributes": {"address": "SidePool111", "name": "CCAT / SOL", "base_token_price_usd": "0.0000071",
                                "reserve_in_usd": "100"},
                 "relationships": {"base_token": {"data": {"id": "solana_" + CCAT}},
                                   "quote_token": {"data": {"id": "solana_" + R.WSOL}},
                                   "dex": {"data": {"id": "raydium"}}}},
                {"attributes": {"address": POOL, "name": "CCAT / COST", "base_token_price_usd": "0.000007048039566",
                                "reserve_in_usd": "7138.8558"},
                 "relationships": {"base_token": {"data": {"id": "solana_" + CCAT}},
                                   "quote_token": {"data": {"id": "solana_" + COST}},
                                   "dex": {"data": {"id": "meteora-dbc"}}}},
            ]}
        return {"data": [{"attributes": {"address": "P", "name": "CCAT / SOL", "reserve_in_usd": "1234"},
                          "relationships": {"base_token": {"data": {"id": "solana_" + mint}},
                                            "quote_token": {"data": {"id": "solana_" + R.WSOL}},
                                            "dex": {"data": {"id": "pumpswap"}}}}]}
    if "embercurve.fun" in url:
        return {"market": {"mint": CCAT, "quoteTicker": "COST", "quoteMint": COST, "feeBps": 200, "paused": paused,
                           "pool": POOL}}
    if "jup.ag/price" in url:
        return {R.WSOL: {"usdPrice": 58.9}, COST: {"usdPrice": 1048.11}, CCAT: {"usdPrice": 0.000007048},
                FAKE_CCAT: {"usdPrice": 0.00002}, BONK: {"usdPrice": 0.00003}}
    if "tokens/v2/search" in url:
        mint = url.split("query=")[1]
        table = {FAKE_CCAT: {"id": FAKE_CCAT, "symbol": "CCAT", "name": "Classic Cat", "decimals": 6,
                             "audit": {"mintAuthorityDisabled": True, "freezeAuthorityDisabled": False,
                                       "topHoldersPercentage": 60.0}},
                 BONK: {"id": BONK, "symbol": "Bonk", "name": "Bonk", "decimals": 5,
                        "audit": {"mintAuthorityDisabled": True, "freezeAuthorityDisabled": True}},
                 CCAT: {"id": CCAT, "symbol": "CCAT", "name": "Costco Pussy Cat", "decimals": 6}}
        return [table[mint]] if mint in table else []
    if "swap/v1/quote" in url:
        if jup_down:
            return 503, None
        q = dict(p.split("=", 1) for p in url.split("?", 1)[1].split("&"))
        i, o, amt = q["inputMint"], q["outputMint"], int(q["amount"])
        if o == CCAT or i == CCAT:
            if direct_ok and o == CCAT:
                return {"outAmount": "123", "otherAmountThreshold": "120", "routePlan": []}
            return 400, {"error": "The token %s is not tradable" % CCAT, "errorCode": "TOKEN_NOT_TRADABLE"}
        if o in no_route_for or i in no_route_for:
            return 400, {"error": "No routes found", "errorCode": "NO_ROUTES_FOUND"}
        hops = [{"swapInfo": {"label": "Whirlpool"}, "percent": 100}, {"swapInfo": {"label": "BisonFi"}, "percent": 100}]
        if i == R.WSOL and o == COST:
            out = int(amt / 1e9 * 0.0549 * 1e6)
        elif i == COST and o == R.WSOL:
            out = int(amt / 1e6 / 0.0555 * 1e9)
        elif i == R.WSOL:
            out = amt * 40
        else:
            out = amt // 50
        return {"outAmount": str(out), "otherAmountThreshold": str(int(out * 0.99)), "priceImpactPct": "0.0035",
                "swapUsdValue": "29.4", "routePlan": hops}
    return None


def fake_rpc(pool_owner=R.DBC_PROGRAM, pool_hex=POOL_HEX, fail=False, kinds=None, cfg_hex=CFG_HEX, cfg_owner=R.DBC_PROGRAM):
    kinds = kinds or {}

    def impl(url, payload):
        if fail:
            raise RuntimeError("rpc down")
        m, p = payload["method"], payload["params"]
        if m != "getAccountInfo":
            raise AssertionError("unexpected rpc " + m)
        a = p[0]
        if a == POOL:
            return {"result": {"value": {"owner": pool_owner, "data": [base64.b64encode(bytes.fromhex(pool_hex)).decode(),
                                                                      "base64"]}}}
        if a == CONFIG and cfg_hex:
            return {"result": {"value": {"owner": cfg_owner, "data": [base64.b64encode(bytes.fromhex(cfg_hex)).decode(),
                                                                      "base64"]}}}
        if a == QUOTE_VAULT:
            return {"result": {"value": {"owner": "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb", "data": {"parsed": {
                "type": "account", "info": {"mint": COST, "tokenAmount": {"decimals": 6}}}}}}}
        if a in (CCAT, COST, FAKE_CCAT, BONK) or kinds.get(a) == "mint":
            return {"result": {"value": {"owner": "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA", "data": {"parsed": {
                "type": "mint", "info": {"decimals": 5 if a == BONK else 6}}}}}}
        if a == WALLET or kinds.get(a) == "wallet":
            return {"result": {"value": {"owner": "11111111111111111111111111111111", "lamports": 5, "data": ["", "base64"]}}}
        return {"result": {"value": None}}
    return impl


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


def dm(uid, text="/routecheck"):
    return {"message_id": 1, "from": {"id": uid, "first_name": "t"}, "chat": {"id": uid, "type": "private"}, "text": text}


def grp(uid, text="/routecheck"):
    return {"message_id": 1, "from": {"id": uid, "first_name": "t"}, "chat": {"id": -100, "type": "supergroup"}, "text": text}


def last_screen(B):
    edits = [a for a in B.acts if a[0] == "editMessageText"]
    if edits:
        return edits[-1][2]["text"], edits[-1][2]["reply_markup"]
    return B.sent[-1]["text"], B.sent[-1]["markup"]


def buttons(markup):
    return [b.get("callback_data") or b.get("url") or ("copy:" + b["copy_text"]["text"] if b.get("copy_text") else None)
            for row in (markup or {}).get("inline_keyboard", []) for b in row]


def all_text(B):
    return "\n".join([s["text"] for s in B.sent] + [a[2].get("text", "") for a in B.acts])


class Base(unittest.TestCase):
    mode = "admins"

    def setUp(self):
        self.p = mock.patch.object(R, "cfg", return_value={"mode": self.mode, "user_cooldown_seconds": 0})
        self.p.start()
        self.addCleanup(self.p.stop)
        R._STATE.clear()
        R._TAP.clear()
        R._CACHE.clear()
        R.COOL.clear()
        CALLS.clear()
        for name, impl in (("GET_IMPL", fake_get), ("RPC_IMPL", fake_rpc())):
            g = mock.patch.object(R, name, impl)
            g.start()
            self.addCleanup(g.stop)

    def use_get(self, **kw):
        p = mock.patch.object(R, "GET_IMPL", lambda url: fake_get(url, **kw))
        p.start()
        self.addCleanup(p.stop)


class Unit(Base):
    def test_modes(self):
        for m, on in (("off", False), ("admins", False), ("public", True), ("weird", False)):
            with mock.patch.object(R, "cfg", return_value={"mode": m}):
                self.assertEqual(R.is_on(), on)
                self.assertEqual(R.handles("routecheck"), m in ("admins", "public"))
        self.assertTrue(R.handles.__name__)
        self.assertEqual(R.COMMANDS, ("routecheck", "swaproute"))

    def test_official_ca_from_config(self):
        self.assertEqual(R.official_ca(), CCAT)
        self.assertTrue(R.official_buy_url().endswith("/" + CCAT))

    def test_amount_parsing(self):
        cases = {"0.5": (0.5, None), "0,5": (0.5, None), "0.5 SOL": (0.5, "sol"), "$25": (25.0, "usd"),
                 "25 usd": (25.0, "usd"), "25$": (25.0, "usd"), "500,000 CCAT": (500000.0, "token"),
                 "1_000_000": (1000000.0, None), "1000 tokens": (1000.0, "token")}
        for s, want in cases.items():
            self.assertEqual(R.parse_amount(s), want, s)
        for s in ("", "abc", "-1", "0", "$0", "99999999999 SOL", "$2000000", "1.2.3", "1,2,3"):
            self.assertIsNone(R.parse_amount(s), s)

    def test_address_parsing(self):
        for s in (FAKE_CCAT, "https://solscan.io/token/" + FAKE_CCAT, "https://solscan.io/account/%s?x=1" % FAKE_CCAT,
                  "https://dexscreener.com/solana/" + FAKE_CCAT, "https://explorer.solana.com/address/" + FAKE_CCAT):
            self.assertEqual(R.parse_address(s), FAKE_CCAT, s)
        for s in ("hello", FAKE_CCAT[:-3], "https://evil.example/solana/" + FAKE_CCAT, "0" * 40):
            self.assertIsNone(R.parse_address(s), s)

    def test_side_split(self):
        self.assertEqual(R.split_side("sell 5"), ("sell", "5"))
        self.assertEqual(R.split_side("BUY 1 sol"), ("buy", "1 sol"))
        self.assertEqual(R.split_side("5"), (None, "5"))

    def test_pool_spot_price_from_real_bytes(self):
        p = R.pool_spot_price(POOL, CCAT)
        self.assertAlmostEqual(p, 6.531535408997876e-09, places=18)

    def test_pool_spot_price_rejects_wrong_owner_or_mint(self):
        with mock.patch.object(R, "RPC_IMPL", fake_rpc(pool_owner="11111111111111111111111111111111")):
            self.assertIsNone(R.pool_spot_price(POOL, CCAT))
        self.assertIsNone(R.pool_spot_price(POOL, BONK))

    def test_market_live_shape(self):
        mk = R.ccat_market()
        self.assertEqual(mk["pool"], POOL)
        self.assertEqual(mk["quote_mint"], COST)
        self.assertEqual(mk["quote_symbol"], "COST")
        self.assertEqual(mk["fee_pct"], 2.0)
        self.assertEqual(mk["price_source"], "on-chain pool price")
        self.assertEqual(mk["ccat_decimals"], 6)
        self.assertEqual(mk["quote_decimals"], 6)
        self.assertAlmostEqual(mk["liquidity_usd"], 7138.8558)

    def test_market_falls_back_to_gecko_price(self):
        with mock.patch.object(R, "RPC_IMPL", fake_rpc(fail=True)):
            mk = R.ccat_market()
        self.assertEqual(mk["price_source"], "GeckoTerminal price")
        self.assertAlmostEqual(mk["price_in_quote"], 0.000007048039566 / 1048.11, places=15)

    def test_market_all_sources_down(self):
        self.use_get(fail=("http",))
        with mock.patch.object(R, "RPC_IMPL", fake_rpc(fail=True)):
            mk = R.ccat_market()
            text, _kb = R.buy_result_screen(R.check_buy_ccat(0.5, "sol"))
        self.assertIsNone(mk["price_in_quote"])
        self.assertIn("unavailable", text)
        self.assertNotIn("None", text)

    def test_market_cache(self):
        R.ccat_market()
        n = len(CALLS)
        R.ccat_market()
        self.assertEqual(len(CALLS), n)
        R.ccat_market(refresh=True)   # younger than 20 s: reused
        self.assertEqual(len(CALLS), n)
        with mock.patch.object(R, "CLOCK", lambda: time.time() + R.MARKET_REFRESH_SECONDS + 1):
            R.ccat_market(refresh=True)
        self.assertGreater(len(CALLS), n)

    def test_direct_route_is_no_route(self):
        self.assertEqual(R.direct_ccat_route(), "no_route")

    def test_direct_route_ok_changes_wording(self):
        self.use_get(direct_ok=True)
        res = R.check_buy_ccat(0.5, "sol")
        self.assertEqual(res["direct"], "ok")
        self.assertIn("also shows a direct", R.buy_result_screen(res)[0])

    def test_jup_quote_parsing(self):
        q = R.jup_quote(R.WSOL, COST, 500_000_000)
        self.assertEqual(q["status"], "ok")
        self.assertEqual([h[0] for h in q["hops"]], ["Whirlpool", "BisonFi"])
        self.assertAlmostEqual(q["impact_pct"], 0.35)
        self.assertEqual(q["min_raw"], int(q["out_raw"] * 0.99))

    def test_jup_quote_down_is_unavailable(self):
        self.use_get(jup_down=True)
        self.assertEqual(R.jup_quote(R.WSOL, COST, 500_000_000)["status"], "unavailable")

    def test_buy_math(self):
        with mock.patch.object(R, "RPC_IMPL", fake_rpc(cfg_hex=None)):
            self._buy_math_fallback()

    def _buy_math_fallback(self):
        res = R.check_buy_ccat(0.5, "sol")
        self.assertEqual(res["leg2"]["model"], "rough")
        cost = 0.5 * 0.0549
        self.assertAlmostEqual(res["cost"], cost, places=6)
        mk = res["mk"]
        after = cost * 0.98
        imp = (after * 1048.11) / (7138.8558 / 2 + after * 1048.11) * 100
        want = after / mk["price_in_quote"] * (1 - imp / 100)
        self.assertAlmostEqual(res["leg2"]["out"], want, places=3)
        self.assertAlmostEqual(res["leg2"]["impact_pct"], imp, places=6)

    def test_buy_usd_amount(self):
        res = R.check_buy_ccat(29.45, "usd")
        self.assertAlmostEqual(res["sol"], 0.5, places=3)
        self.assertIn("Buy $CCAT with 0.5 SOL", R.buy_result_screen(res)[0])

    def test_sell_math(self):
        with mock.patch.object(R, "RPC_IMPL", fake_rpc(cfg_hex=None)):
            self._sell_math_fallback()

    def _sell_math_fallback(self):
        res = R.check_sell_ccat(1_000_000, "token")
        mk = res["mk"]
        gross = 1_000_000 * mk["price_in_quote"]
        imp = (gross * 1048.11) / (7138.8558 / 2 + gross * 1048.11) * 100   # pre-fee input value (L2)
        cost_out = gross * (1 - imp / 100) * 0.98
        self.assertAlmostEqual(res["leg1"]["out"], cost_out, places=12)
        self.assertAlmostEqual(res["sol"], int(cost_out * 1e6) / 1e6 / 0.0555, places=6)
        text = R.sell_result_screen(res)[0]
        self.assertIn("Sell 1,000,000 $CCAT", text)
        self.assertIn("Step 2 \u00B7 COST \u2192 SOL", text)

    def test_sell_usd_amount(self):
        res = R.check_sell_ccat(7.048, "usd")
        self.assertAlmostEqual(res["ccat"], 1_000_000, delta=100)

    def test_buy_screen_contents(self):
        text, kb = R.buy_result_screen(R.check_buy_ccat(0.5, "sol"))
        for s in ("Official $CCAT: " + CCAT, "no direct SOL", "Step 1 \u00B7 SOL \u2192 COST", "Whirlpool \u2192 BisonFi",
                  "Step 2 \u00B7 COST \u2192 $CCAT", "Pool fee: 2.00%", "Together: about", "NFA"):
            self.assertIn(s, text)
        b = buttons(kb)
        self.assertIn("copy:" + CCAT, b)
        self.assertIn(R.official_buy_url(), b)
        self.assertIn("rchk:refresh", b)
        self.assertLess(len(text), 4096)

    def test_paused_warning(self):
        self.use_get(paused=True)
        self.assertIn("PAUSED", R.buy_result_screen(R.check_buy_ccat(0.5, "sol"))[0])

    def test_other_token_copycat_warning(self):
        res = R.check_other(FAKE_CCAT, "buy", 0.5, "sol")
        self.assertTrue(res["copycat"])
        text = R.other_result_screen(res)[0]
        self.assertTrue(text.startswith("\U0001F6D1 COPYCAT WARNING"))
        self.assertIn("Official $CCAT: " + CCAT, text)
        self.assertIn("/safescan", text)

    def test_other_token_normal(self):
        res = R.check_other(BONK, "buy", 0.5, "sol")
        self.assertFalse(res["copycat"])
        text = R.other_result_screen(res)[0]
        self.assertIn("Buy Bonk with SOL", text)
        self.assertNotIn("COPYCAT", text)
        res = R.check_other(BONK, "sell", 1000, "token")
        self.assertIn("Sell Bonk for SOL", R.other_result_screen(res)[0])
        self.assertIn("SOL", R.other_result_screen(res)[0])

    def test_other_token_flags(self):
        text = R.other_result_screen(R.check_other(FAKE_CCAT, "buy", 0.5, "sol"))[0]
        self.assertIn("Freeze authority is still on", text)
        self.assertIn("Top holders own about 60%", text)

    def test_other_token_no_route_shows_pools(self):
        self.use_get(no_route_for=(BONK,))
        res = R.check_other(BONK, "buy", 0.5, "sol")
        self.assertEqual(res["quote"]["status"], "no_route")
        text = R.other_result_screen(res)[0]
        self.assertIn("no route", text)
        self.assertIn("Pools found on GeckoTerminal", text)
        self.assertIn("$1,234.00", text)

    def test_official_token_pasted_as_other(self):
        res = R.check_other(CCAT, "buy", 0.5, "sol")
        self.assertFalse(res["copycat"])
        self.assertIn("official $CCAT", R.other_result_screen(res)[0])

    def test_address_kind(self):
        self.assertEqual(R.address_kind(BONK)[0], "mint")
        self.assertEqual(R.address_kind(WALLET)[0], "other")

    def test_home_and_navigation_buttons(self):
        B = FakeB()
        uid = new_uid()
        R.run(B, dm(uid), "", True)
        self.assertIn("Safe Swap Route Checker", B.sent[-1]["text"])
        self.assertEqual(buttons(B.sent[-1]["markup"]), ["rchk:buy", "rchk:sell", "rchk:other", "rchk:how"])
        R._TAP.clear()
        R.on_callback(B, cb(uid, "rchk:buy"))
        self.assertIn("rchk:a05", buttons(last_screen(B)[1]))
        R._TAP.clear()
        R.on_callback(B, cb(uid, "rchk:sell"))
        self.assertIn("rchk:c1m", buttons(last_screen(B)[1]))
        R._TAP.clear()
        R.on_callback(B, cb(uid, "rchk:other"))
        self.assertIn("contract address", last_screen(B)[0])
        R._TAP.clear()
        R.on_callback(B, cb(uid, "rchk:how"))
        self.assertIn("Price impact", last_screen(B)[0])
        R._TAP.clear()
        R.on_callback(B, cb(uid, "rchk:home"))
        self.assertIn("Pick one below", last_screen(B)[0])

    def test_preset_buy_and_refresh(self):
        B = FakeB()
        uid = new_uid()
        R.on_callback(B, cb(uid, "rchk:buy"))
        R._TAP.clear()
        R.on_callback(B, cb(uid, "rchk:a025"))
        self.assertIn("Buy $CCAT with 0.25 SOL", B.sent[-1]["text"])
        R._TAP.clear()
        R.on_callback(B, cb(uid, "rchk:refresh"))
        self.assertIn("Buy $CCAT with 0.25 SOL", B.sent[-1]["text"])

    def test_preset_sell(self):
        B = FakeB()
        uid = new_uid()
        R.on_callback(B, cb(uid, "rchk:sell"))
        R._TAP.clear()
        R.on_callback(B, cb(uid, "rchk:c10m"))
        self.assertIn("Sell 10,000,000 $CCAT", B.sent[-1]["text"])

    def test_typed_amounts(self):
        B = FakeB()
        uid = new_uid()
        R.run(B, dm(uid), "0.5 SOL", True)
        self.assertIn("Buy $CCAT with 0.5 SOL", B.sent[-1]["text"])
        R.run(B, dm(uid), "sell 1,000,000 CCAT", True)
        self.assertIn("Sell 1,000,000 $CCAT", B.sent[-1]["text"])
        R.run(B, dm(uid), "$25", True)
        self.assertIn("Buy $CCAT with", B.sent[-1]["text"])
        R.on_callback(B, cb(uid, "rchk:sell"))
        R.run(B, dm(uid), "2000000", True)
        self.assertIn("Sell 2,000,000 $CCAT", B.sent[-1]["text"])

    def test_typed_token_address_flow(self):
        B = FakeB()
        uid = new_uid()
        R.run(B, dm(uid), FAKE_CCAT, True)
        self.assertIn("COPYCAT WARNING", B.sent[-1]["text"])
        self.assertEqual(buttons(B.sent[-1]["markup"])[:2], ["rchk:obuy", "rchk:osell"])
        R._TAP.clear()
        R.on_callback(B, cb(uid, "rchk:obuy"))
        self.assertIn("Buy CCAT with SOL", last_screen(B)[0])
        R.run(B, dm(uid), "0.5", True)
        self.assertIn("Buy CCAT with SOL", B.sent[-1]["text"])
        self.assertIn("Live Jupiter quote", B.sent[-1]["text"])
        R._TAP.clear()
        R.on_callback(B, cb(uid, "rchk:osell"))
        self.assertIn("Sell CCAT for SOL", B.sent[-1]["text"])

    def test_token_with_amount_and_side(self):
        B = FakeB()
        uid = new_uid()
        R.run(B, dm(uid), BONK + " 0.5 SOL", True)
        self.assertIn("Buy Bonk with SOL", B.sent[-1]["text"])
        R.run(B, dm(uid), "sell " + BONK + " 1000", True)
        self.assertIn("Sell Bonk for SOL", B.sent[-1]["text"])
        R.run(B, dm(uid), "sell " + BONK, True)
        self.assertIn("Sell Bonk for SOL", B.sent[-1]["text"])
        self.assertIn("How many", B.sent[-1]["text"])

    def test_official_ca_pasted(self):
        B = FakeB()
        uid = new_uid()
        R.run(B, dm(uid), CCAT + " 1 SOL", True)
        self.assertIn("Buy $CCAT with 1 SOL", B.sent[-1]["text"])
        R.run(B, dm(uid), CCAT, True)
        self.assertIn("Buy official $CCAT", B.sent[-1]["text"])

    def test_wallet_address_rejected(self):
        B = FakeB()
        uid = new_uid()
        R.run(B, dm(uid), WALLET, True)
        self.assertIn("not a token contract address", B.sent[-1]["text"])

    def test_rpc_down_on_address(self):
        B = FakeB()
        uid = new_uid()
        with mock.patch.object(R, "RPC_IMPL", fake_rpc(fail=True)):
            R.run(B, dm(uid), BONK, True)
        self.assertIn("couldn't read Solana", B.sent[-1]["text"])

    def test_bad_input_hint(self):
        B = FakeB()
        uid = new_uid()
        R.run(B, dm(uid), "hello there", True)
        self.assertIn("Please type an amount", B.sent[-1]["text"])
        R.on_callback(B, cb(uid, "rchk:other"))
        R.run(B, dm(uid), "what coin", True)
        self.assertIn("contract address", B.sent[-1]["text"])

    def test_secret_refused_deleted_not_echoed(self):
        for s in (SEED, "1. " + SEED, "[12, 44, 9, 200, 3, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62, 63, 64]",
                  "0x" + "ab" * 32):
            self.assertTrue(R._pasted_secret(s), s[:20])
        B = FakeB()
        uid = new_uid()
        R.run(B, dm(uid, SEED), SEED, True)
        self.assertIn("STOP", B.sent[-1]["text"])
        self.assertNotIn("abandon", all_text(B))
        self.assertTrue(any(a[0] == "deleteMessage" for a in B.acts), B.acts)
        self.assertNotIn("abandon", json.dumps(B.logs))
        self.assertEqual(CALLS, [])

    def test_normal_inputs_not_treated_as_secret(self):
        for s in (WALLET, CCAT, "0.5", "$25", "sell 1000 ccat", BONK + " 0.5 SOL", "https://solscan.io/token/" + BONK,
                  "please check this token for me before I buy it today thanks"):
            self.assertFalse(R._pasted_secret(s), s)

    def test_group_gets_dm_button_only(self):
        B = FakeB()
        uid = new_uid()
        R.run(B, grp(uid), BONK, False)
        self.assertEqual(len(B.sent), 1)
        self.assertNotIn(BONK, B.sent[0]["text"])
        self.assertTrue(B.sent[0]["markup"]["inline_keyboard"][0][0]["url"].endswith("start=routecheck"))
        self.assertEqual(CALLS, [])

    def test_admins_mode_blocks_non_admin(self):
        B = FakeB(admin=False)
        self.assertFalse(R.run(B, dm(new_uid()), "", True))
        self.assertEqual(B.sent, [])

    def test_public_mode_allows_non_admin(self):
        B = FakeB(admin=False)
        with mock.patch.object(R, "cfg", return_value={"mode": "public", "user_cooldown_seconds": 0}):
            self.assertTrue(R.run(B, dm(new_uid()), "", True))
        self.assertIn("Safe Swap Route Checker", B.sent[-1]["text"])

    def test_off_mode_blocks_admin(self):
        B = FakeB()
        with mock.patch.object(R, "cfg", return_value={"mode": "off"}):
            self.assertFalse(R.run(B, dm(new_uid()), "", True))

    def test_callback_in_group_opens_private(self):
        B = FakeB()
        R.on_callback(B, cb(new_uid(), "rchk:buy", private=False))
        self.assertTrue(any(a[0] == "answerCallbackQuery" and a[2].get("url", "").endswith("start=routecheck") for a in B.acts))
        self.assertFalse(any(a[0] == "editMessageText" for a in B.acts))

    def test_callback_non_admin_blocked(self):
        B = FakeB(admin=False)
        self.assertTrue(R.on_callback(B, cb(new_uid(), "rchk:buy")))
        self.assertFalse(any(a[0] == "editMessageText" for a in B.acts))

    def test_bad_callback_data(self):
        B = FakeB()
        self.assertTrue(R.on_callback(B, cb(new_uid(), "rchk:../../etc")))
        self.assertFalse(any(a[0] == "editMessageText" for a in B.acts))
        self.assertFalse(R.on_callback(B, cb(new_uid(), "other:thing")))

    def test_tap_rate_limit(self):
        B = FakeB()
        uid = new_uid()
        R.on_callback(B, cb(uid, "rchk:buy"))
        R.on_callback(B, cb(uid, "rchk:sell"))
        self.assertEqual(len([a for a in B.acts if a[0] == "editMessageText"]), 1)

    def test_cooldown_non_admin_public(self):
        B = FakeB(admin=False)
        uid = new_uid()
        with mock.patch.object(R, "cfg", return_value={"mode": "public", "user_cooldown_seconds": 30}):
            R.run(B, dm(uid), "0.5", True)
            R.run(B, dm(uid), "0.5", True)
        self.assertIn("One moment", B.sent[-1]["text"])

    def test_log_redaction(self):
        self.assertEqual(R.redact_for_log("/routecheck " + BONK), "/routecheck [input not logged]")
        self.assertEqual(R.redact_for_log("/swaproute@CostcopussycatCCAT_bot " + SEED), "/swaproute [input not logged]")
        self.assertIsNone(R.redact_for_log("/routecheck"))
        self.assertIsNone(R.redact_for_log("/routecheckx 1"))

    def test_redirect_guard(self):
        h = R._SameHostRedirects()
        import urllib.error
        with self.assertRaises(urllib.error.URLError):
            h.redirect_request(None, None, 302, "", {}, "https://evil.example/x")
        with self.assertRaises(urllib.error.URLError):
            h.redirect_request(None, None, 302, "", {}, "http://lite-api.jup.ag/x")
        self.assertEqual(R.get_json("https://evil.example/x"), (0, None))
        self.assertEqual(R.get_json("http://lite-api.jup.ag/x"), (0, None))

    def test_no_seed_request_in_any_screen(self):
        screens = [R.home_screen(), R.how_screen(), R.amount_screen("buy"), R.amount_screen("sell"),
                   R.other_mint_screen(), R.other_side_screen(FAKE_CCAT, R.token_info(FAKE_CCAT)),
                   R.other_amount_screen(BONK, "sell", {}), R.buy_result_screen(R.check_buy_ccat(1, "sol")),
                   R.sell_result_screen(R.check_sell_ccat(1000, "token")),
                   R.other_result_screen(R.check_other(BONK, "buy", 1, "sol"))]
        for text, kb in screens:
            low = text.lower()
            for bad in ("enter your seed", "send your seed", "paste your seed", "private key here", "connect your wallet to"):
                self.assertNotIn(bad, low)
            self.assertLess(len(text), 4096)
            for b in buttons(kb):
                if b and b.startswith("rchk:"):
                    self.assertTrue(R._CB_RE.match(b), b)
                    self.assertLessEqual(len(b.encode()), 64)

    def test_route_labels_sanitized(self):
        self.assertEqual(R.route_text([("<b>Evil</b>", 50), ("Orca", 100)]), "bEvil/b (50%) \u2192 Orca")

    def test_state_expires(self):
        uid = new_uid()
        R.set_state(uid, screen="sell")
        with mock.patch.object(R, "CLOCK", lambda: time.time() + R.STATE_TTL + 5):
            self.assertEqual(R.state(uid)["screen"], "home")


def _registered():
    import guided_tools
    return "route_check_tg" in guided_tools.TOOL_MODULES


@unittest.skipUnless(_registered(), "not registered in guided_tools yet")
class Integration(Base):
    """Through the real bot.process(): commands, /start deep link, pasted input, menu and step buttons."""

    @classmethod
    def setUpClass(cls):
        import bot
        cls.bot = bot
        cls.tmp = tempfile.mkdtemp(prefix="routecheckbot_")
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
                mock.patch.object(R, "cfg", return_value={"mode": mode, "user_cooldown_seconds": 0}), \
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
        for text in ("/routecheck", "/swaproute", "/start routecheck"):
            acts, sent, uid = self.msg(text)
            self.assertTrue(any("Safe Swap Route Checker" in t and "Pick one below" in t for _w, t, _k in sent), (text, sent))

    def test_admin_dm_with_amount(self):
        acts, sent, uid = self.msg("/routecheck 0.5")
        self.assertTrue(any("Buy $CCAT with 0.5 SOL" in t for _w, t, _k in sent), sent)

    def test_pasted_amount_after_prompt(self):
        acts, sent, uid = self.msg("/routecheck")
        acts, sent = self.drive({"update_id": uid + 1, "callback_query": cb(uid, "rchk:sell")}, True)
        acts, sent = self.paste(uid, "1,000,000 CCAT", 2)
        self.assertTrue(any("Sell 1,000,000 $CCAT" in t for _w, t, _k in sent), sent)

    def test_pasted_token_after_other_button(self):
        acts, sent, uid = self.msg("/routecheck")
        self.drive({"update_id": uid + 1, "callback_query": cb(uid, "rchk:other")}, True)
        acts, sent = self.paste(uid, FAKE_CCAT, 2)
        self.assertTrue(any("COPYCAT WARNING" in t for _w, t, _k in sent), sent)

    def test_pasted_seed_deleted_in_dm(self):
        acts, sent, uid = self.msg("/routecheck")
        acts, sent = self.paste(uid, SEED, 2)
        self.assertTrue(any("STOP" in t for _w, t, _k in sent), sent)
        self.assertFalse(any("abandon" in t for _w, t, _k in sent))

    def test_non_admin_gets_nothing(self):
        acts, sent, uid = self.msg("/routecheck", privileged=False)
        self.assertFalse(any("Safe Swap Route Checker" in t for _w, t, _k in sent), sent)

    def test_public_non_admin_can_use(self):
        acts, sent, uid = self.msg("/routecheck", privileged=False, mode="public")
        self.assertTrue(any("Pick one below" in t for _w, t, _k in sent), sent)

    def test_group_command_gives_dm_button(self):
        acts, sent, uid = self.msg("/routecheck " + BONK, private=False)
        hits = [(t, k) for _w, t, k in sent if "Safe Swap Route Checker in a private chat" in t]
        self.assertEqual(len(hits), 1, sent)
        self.assertNotIn(BONK, hits[0][0])
        self.assertTrue(hits[0][1]["reply_markup"]["inline_keyboard"][0][0]["url"].endswith("start=routecheck"))

    def test_buttons_route_through_bot(self):
        acts, sent, uid = self.msg("/routecheck")
        acts, sent = self.drive({"update_id": uid + 1, "callback_query": cb(uid, "rchk:buy")}, True)
        edits = [a for a in acts if a[0] == "editMessageText"]
        self.assertTrue(edits and "Buy official $CCAT" in edits[-1][2]["text"], acts)
        R._TAP.clear()   # separate taps, not a fast double tap
        acts, sent = self.drive({"update_id": uid + 2, "callback_query": cb(uid, "rchk:a05")}, True)
        self.assertTrue(any("Buy $CCAT with 0.5 SOL" in t for _w, t, _k in sent), sent)

    def test_menu_open_button_deep_links(self):
        uid = new_uid()
        acts, sent = self.drive({"update_id": uid, "callback_query": cb(uid, "routecheck:open")}, True)
        self.assertTrue(any(a[0] == "answerCallbackQuery" and a[2].get("url", "").endswith("start=routecheck") for a in acts)
                        or any("Pick one below" in t for _w, t, _k in sent), (acts, sent))

    def test_menu_button_admins_only_private(self):
        import free_tools_menu as M
        with mock.patch.object(R, "cfg", return_value={"mode": "admins"}):
            for v in ({"private": False, "admin": True}, {"private": True, "admin": False}, {"private": False, "admin": False}):
                self.assertNotIn("routecheck:open", [b.get("callback_data") for _c, _l, btns in M.grouped(v) for b in btns], v)
            found = [(c, b.get("text")) for c, _l, btns in M.grouped({"private": True, "admin": True}) for b in btns
                     if b.get("callback_data") == "routecheck:open"]
        self.assertEqual(len(found), 1, found)
        self.assertEqual(found[0][0], "trade")
        with mock.patch.object(R, "cfg", return_value={"mode": "public"}):
            pub = [c for c, _l, btns in M.grouped({"private": False, "admin": False}) for b in btns
                   if b.get("callback_data") == "routecheck:open"]
        self.assertEqual(pub, ["trade"])

    def test_other_tools_still_registered(self):
        import guided_tools
        for name in ("first_buy_tg", "wallet_pnl_tg", "holder_tracker_tg", "onboarding_wizard_tg", "tx_explainer_tg",
                     "token_scanner_tg"):
            self.assertIn(name, guided_tools.TOOL_MODULES)

    def test_input_not_in_logs(self):
        import guided_tools
        self.assertEqual(guided_tools.redact_for_log("/routecheck " + BONK), "/routecheck [input not logged]")




def quote_amounts():
    out = []
    for u in CALLS:
        if "swap/v1/quote" in u:
            q = dict(p.split("=", 1) for p in u.split("?", 1)[1].split("&"))
            out.append((q["inputMint"], q["outputMint"], int(q["amount"])))
    return out


class ReviewFixes(Base):
    """Kepler #2 review of /routecheck v1: M1-M4 and L1-L6."""

    # ---- M1: curve depth ----
    def test_m1_curve_read_from_real_config(self):
        c = R.read_curve(POOL, CCAT, COST)
        self.assertIsNotNone(c)
        self.assertEqual(c["config"], CONFIG)
        self.assertEqual(c["sqrt"], 1490827397320601)
        self.assertEqual(c["segments"][0], (1237702036935159, 3661166582349235, 1218581269004088132820654930906))
        self.assertAlmostEqual(R.curve_quote_depth(c) / 1e6, 5.3388, places=3)
        mk = R.ccat_market()
        self.assertIsNotNone(mk["curve"])
        self.assertAlmostEqual(mk["quote_depth"], 5.3388, places=3)

    def test_m1_curve_rejected_for_wrong_mint_or_owner(self):
        self.assertIsNone(R.read_curve(POOL, BONK, COST))
        self.assertIsNone(R.read_curve(POOL, CCAT, BONK))
        with mock.patch.object(R, "RPC_IMPL", fake_rpc(cfg_owner="11111111111111111111111111111111")):
            self.assertIsNone(R.read_curve(POOL, CCAT, COST))

    def test_m1_buy_impact_uses_tradable_depth(self):
        mk = R.ccat_market()
        for usd, want in ((100.0, 1.67), (1000.0, 14.54)):
            cost = usd / 1078.74
            leg = R.pool_leg_buy(cost, mk)
            self.assertEqual(leg["model"], "curve")
            self.assertAlmostEqual(leg["impact_pct"], want, delta=0.1)
        text = R.buy_result_screen(R.check_buy_ccat(0.5, "sol"))[0]
        self.assertIn("Pool depth (COST side, from the curve): 5.3388 COST", text)
        self.assertNotIn("Pool liquidity", text)
        self.assertNotIn("Rough price impact", text)

    def test_m1_segment_walk_and_caps(self):
        c = R.read_curve(POOL, CCAT, COST)
        out, nxt = R.curve_buy(c, int(5e6))
        self.assertLess(nxt, 3661166582349235)
        big, nxt = R.curve_buy(c, int(20e6))     # crosses into the next segment
        self.assertGreater(nxt, 3661166582349235)
        self.assertGreaterEqual(big, out)
        self.assertAlmostEqual(big / 1e6, 484547068, delta=5)
        huge, _ = R.curve_buy(c, int(1e12))
        self.assertAlmostEqual(huge / 1e6, big / 1e6, delta=5)
        sold, nxt = R.curve_sell(c, int(9e14))   # more than the curve holds
        self.assertEqual(nxt, 1237702036935159)
        self.assertAlmostEqual(sold / 1e6, 0.906464, places=5)

    def test_m1_fallback_when_config_unreadable_keeps_rough(self):
        with mock.patch.object(R, "RPC_IMPL", fake_rpc(cfg_hex=None)):
            mk = R.ccat_market()
            self.assertIsNone(mk["curve"])
            leg = R.pool_leg_buy(0.1, mk)
            text = R.buy_result_screen(R.check_buy_ccat(0.5, "sol"))[0]
        self.assertEqual(leg["model"], "rough")
        self.assertIn("Rough price impact", text)
        self.assertIn("Pool value (includes unsold tokens): $7,138.86", text)

    # ---- M2: units ----
    def test_m2_buy_token_amount_is_not_sol(self):
        for t in ("buy 500000 ccat", "buy 1,000,000 CCAT"):
            B = FakeB()
            uid = new_uid()
            CALLS.clear()
            R.run(B, dm(uid), t, True)
            self.assertIn("Buy $CCAT with 0.", B.sent[-1]["text"], t)
            self.assertIn("$CCAT at the live price", B.sent[-1]["text"])
            sol_legs = [a for i, o, a in quote_amounts() if i == R.WSOL and o == COST]
            self.assertTrue(sol_legs)
            self.assertLess(max(sol_legs), 1_000_000_000, t)   # under 1 SOL, not 500,000 SOL

    def test_m2_other_token_amount_on_buy(self):
        B = FakeB()
        uid = new_uid()
        CALLS.clear()
        R.run(B, dm(uid), BONK + " 1000000 ccat", True)
        self.assertIn("You pay: 0.509337861 SOL", B.sent[-1]["text"])
        legs = [a for i, o, a in quote_amounts() if i == R.WSOL and o == BONK]
        self.assertEqual(legs, [509337860])

    def test_m2_sell_then_switch_to_buy_carries_usd(self):
        B = FakeB()
        uid = new_uid()
        R.run(B, dm(uid), "sell " + BONK + " 1000000", True)
        self.assertIn("Sell Bonk for SOL", B.sent[-1]["text"])
        R._TAP.clear()
        CALLS.clear()
        R.on_callback(B, cb(uid, "rchk:obuy"))
        self.assertIn("Buy Bonk with SOL", B.sent[-1]["text"])
        self.assertIn("You pay: 0.509337861 SOL", B.sent[-1]["text"])
        self.assertEqual(R.state(uid)["last"][3], (30.0, "usd"))
        legs = [a for i, o, a in quote_amounts() if i == R.WSOL and o == BONK]
        self.assertEqual(legs, [509337860])
        R._TAP.clear()
        R.on_callback(B, cb(uid, "rchk:osell"))
        self.assertIn("You sell: 1,000,000 Bonk", B.sent[-1]["text"])

    def test_m2_buy_sol_then_switch_to_sell_carries_usd(self):
        B = FakeB()
        uid = new_uid()
        R.run(B, dm(uid), "buy " + BONK + " 0.5 SOL", True)
        R._TAP.clear()
        R.on_callback(B, cb(uid, "rchk:osell"))
        self.assertIn("You sell: 981,667 Bonk", B.sent[-1]["text"])
        self.assertNotIn("You sell: 0.5 ", B.sent[-1]["text"])

    def test_m2_switch_without_usd_asks_amount(self):
        B = FakeB()
        uid = new_uid()
        R.run(B, dm(uid), "sell " + BONK + " 1000000", True)
        R.set_state(uid, last_usd=None)
        R._TAP.clear()
        R.on_callback(B, cb(uid, "rchk:obuy"))
        self.assertIn("How much SOL", last_screen(B)[0])

    def test_m2_max_sol_applies_to_unitless_and_converted(self):
        res = R.check_buy_ccat(20_000, None)
        self.assertEqual(res["problem"], "too_big")
        self.assertIsNone(res["leg1"])
        self.assertIn("too large", R.buy_result_screen(res)[0])
        res = R.check_other(BONK, "buy", 1e14, "token")
        self.assertEqual(res["problem"], "too_big")
        self.assertIsNone(res["quote"])
        res = R.check_buy_ccat(0.5, None)
        self.assertIsNone(res["problem"])

    def test_m2_token_buy_without_price_says_use_sol(self):
        mk = dict(R.ccat_market())
        mk["price_usd"] = None
        with mock.patch.object(R, "ccat_market", return_value=mk):
            res = R.check_buy_ccat(500_000, "token")
        self.assertEqual(res["problem"], "convert")
        self.assertIsNone(res["leg1"])
        self.assertIn("type a SOL or $ amount", R.buy_result_screen(res)[0])

    # ---- M3: pinned pool ----
    def test_m3_padded_lookalike_pool_not_official(self):
        def get(url):
            if "geckoterminal" in url and "/tokens/" + CCAT in url:
                return {"data": [
                    {"attributes": {"address": "LookAlikePool111111111111111111111111111111", "name": "CCAT / SOL",
                                    "base_token_price_usd": "0.5", "reserve_in_usd": "9000000"},
                     "relationships": {"base_token": {"data": {"id": "solana_" + CCAT}},
                                       "quote_token": {"data": {"id": "solana_" + R.WSOL}},
                                       "dex": {"data": {"id": "raydium"}}}},
                    {"attributes": {"address": POOL, "name": "CCAT / COST", "base_token_price_usd": "0.000007048039566",
                                    "reserve_in_usd": "7138.8558"},
                     "relationships": {"base_token": {"data": {"id": "solana_" + CCAT}},
                                       "quote_token": {"data": {"id": "solana_" + COST}},
                                       "dex": {"data": {"id": "meteora-dbc"}}}},
                ]}
            if "embercurve.fun" in url:
                return {"market": {"mint": CCAT, "quoteTicker": "COST", "quoteMint": COST, "feeBps": 200,
                                   "paused": False, "pool": "LookAlikePool111111111111111111111111111111"}}
            return fake_get(url)
        with mock.patch.object(R, "GET_IMPL", get):
            mk = R.ccat_market()
        self.assertEqual(mk["pool"], POOL)
        self.assertEqual(mk["quote_mint"], COST)
        self.assertAlmostEqual(mk["liquidity_usd"], 7138.8558)
        self.assertEqual(mk["price_source"], "on-chain pool price")
        self.assertTrue(mk["pool_verified"])

    def test_m3_pinned_pool_with_wrong_base_mint_not_used(self):
        b = bytearray(bytes.fromhex(POOL_HEX))
        b[136:168] = b"\x07" * 32
        with mock.patch.object(R, "RPC_IMPL", fake_rpc(pool_hex=b.hex())):
            mk = R.ccat_market()
        self.assertEqual(mk["pool"], POOL)
        self.assertFalse(mk["pool_verified"])
        self.assertIsNone(mk["curve"])
        self.assertNotEqual(mk["price_source"], "on-chain pool price")

    def test_m3_embercurve_down_still_pinned(self):
        self.use_get(fail=("embercurve",))
        mk = R.ccat_market()
        self.assertEqual(mk["pool"], POOL)
        self.assertAlmostEqual(mk["liquidity_usd"], 7138.8558)

    # ---- M4: cooldown on buttons ----
    def _public_non_admin(self):
        p = mock.patch.object(R, "cfg", return_value={"mode": "public", "user_cooldown_seconds": 30})
        p.start()
        self.addCleanup(p.stop)

    def test_m4_preset_and_refresh_respect_cooldown(self):
        self._public_non_admin()
        B = FakeB(admin=False)
        uid = new_uid()
        R.run(B, dm(uid), "0.5", True)
        self.assertIn("Buy $CCAT with 0.5 SOL", B.sent[-1]["text"])
        R._TAP.clear()
        R.on_callback(B, cb(uid, "rchk:refresh"))
        self.assertIn("One moment", B.sent[-1]["text"])
        R._TAP.clear()
        R.on_callback(B, cb(uid, "rchk:sell"))
        R._TAP.clear()
        R.on_callback(B, cb(uid, "rchk:c1m"))
        self.assertIn("One moment", B.sent[-1]["text"])
        R.COOL.clear()
        R._TAP.clear()
        R.on_callback(B, cb(uid, "rchk:c1m"))
        self.assertIn("Sell 1,000,000 $CCAT", B.sent[-1]["text"])

    def test_m4_switch_respects_cooldown(self):
        self._public_non_admin()
        B = FakeB(admin=False)
        uid = new_uid()
        R.run(B, dm(uid), "sell " + BONK + " 1000", True)
        R._TAP.clear()
        R.on_callback(B, cb(uid, "rchk:obuy"))
        self.assertIn("One moment", B.sent[-1]["text"])

    def test_m4_refresh_requotes_jupiter_but_reuses_fresh_market(self):
        B = FakeB()
        uid = new_uid()
        R.run(B, dm(uid), "0.5", True)
        CALLS.clear()
        R._TAP.clear()
        R.on_callback(B, cb(uid, "rchk:refresh"))
        self.assertIn("Buy $CCAT with 0.5 SOL", B.sent[-1]["text"])
        self.assertFalse(any("geckoterminal" in u or "embercurve" in u for u in CALLS), CALLS)
        quotes = [u for u in CALLS if "swap/v1/quote" in u]
        self.assertTrue(quotes)

    # ---- L1 ----
    def test_l1_failures_not_cached(self):
        self.use_get(jup_down=True)
        self.assertEqual(R.jup_quote(R.WSOL, COST, 500_000_000)["status"], "unavailable")
        self.assertEqual(R.direct_ccat_route(), "unavailable")
        self.use_get()
        self.assertEqual(R.jup_quote(R.WSOL, COST, 500_000_000)["status"], "ok")
        self.assertEqual(R.direct_ccat_route(), "no_route")
        R._CACHE.clear()
        self.assertEqual(R.direct_ccat_route(), "no_route")
        n = len(CALLS)
        R.direct_ccat_route()
        self.assertEqual(len(CALLS), n)   # ok / no_route results are cached

    # ---- L2 ----
    def test_l2_sell_fee_taken_from_output(self):
        mk = R.ccat_market()
        leg = R.pool_leg_sell(1_000_000, mk)
        raw_in = 1_000_000 * 10 ** 6
        out_raw, _ = R.curve_sell(mk["curve"], raw_in)
        self.assertAlmostEqual(leg["out"], out_raw / 1e6 * 0.98, places=12)
        ideal = raw_in * mk["curve"]["sqrt"] ** 2 / R.Q128
        self.assertAlmostEqual(leg["impact_pct"], (1 - out_raw / ideal) * 100, places=9)
        R._CACHE.clear()
        with mock.patch.object(R, "RPC_IMPL", fake_rpc(cfg_hex=None)):
            mk2 = R.ccat_market()
            leg2 = R.pool_leg_sell(1_000_000, mk2)
        gross = 1_000_000 * mk2["price_in_quote"]
        imp = (gross * 1048.11) / (7138.8558 / 2 + gross * 1048.11) * 100
        self.assertAlmostEqual(leg2["impact_pct"], imp, places=9)

    # ---- L3 ----
    def test_l3_worst_case_lines(self):
        res = R.check_buy_ccat(0.5, "sol")
        text = R.buy_result_screen(res)[0]
        worst = R._worst_buy(res)
        self.assertIsNotNone(worst)
        self.assertLess(worst, res["leg2"]["out"])
        self.assertIn("Worst case with 1%% slippage: about %s $CCAT" % R.fmt_num(worst), text)
        mn = R._ui(res["leg1"]["min_raw"], res["mk"]["quote_decimals"])
        self.assertAlmostEqual(worst, R.pool_leg_buy(mn, res["mk"])["out"] * 0.99, places=6)
        res = R.check_sell_ccat(1_000_000, "token")
        text = R.sell_result_screen(res)[0]
        self.assertIn("Worst case with 1% slippage: about", text)
        self.assertLess(R._worst_sell(res), res["sol"])

    # ---- L4 ----
    def test_l4_missing_cost_price_marks_before_impact(self):
        R._CACHE.clear()
        with mock.patch.object(R, "RPC_IMPL", fake_rpc(cfg_hex=None)):
            mk = dict(R.ccat_market())
        mk["quote_price_usd"] = None
        leg = R.pool_leg_buy(0.1, mk)
        self.assertIsNone(leg["impact_pct"])
        self.assertTrue(leg["before_impact"])
        leg = R.pool_leg_sell(1_000_000, mk)
        self.assertTrue(leg["before_impact"])
        res = R.check_buy_ccat(0.5, "sol")
        res["leg2"] = dict(res["leg2"], before_impact=True)
        self.assertIn("(before price impact)", R.buy_result_screen(res)[0])
        # With the curve, impact does not need the COST USD price.
        R._CACHE.clear()
        mk = dict(R.ccat_market())
        mk["quote_price_usd"] = None
        leg = R.pool_leg_buy(0.1, mk)
        self.assertEqual(leg["model"], "curve")
        self.assertIsNotNone(leg["impact_pct"])

    # ---- L5 ----
    def test_l5_fee_labelled_base_fee(self):
        self.assertIn("Pool fee: 2.00% base fee (at least", R.buy_result_screen(R.check_buy_ccat(0.5, "sol"))[0])
        self.assertIn("Pool fee: 2.00% base fee (at least", R.sell_result_screen(R.check_sell_ccat(1000, "token"))[0])

    # ---- L6 ----
    def test_l6_redirect_wording(self):
        self.assertIn("allowlisted", R._SameHostRedirects.__doc__)
        src = open(R.__file__, encoding="utf-8").read()
        self.assertNotIn("same-host redirects only", src)

if __name__ == "__main__":
    unittest.main(verbosity=2)
