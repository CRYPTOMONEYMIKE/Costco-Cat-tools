#!/usr/bin/env python3
"""Unit tests for Graduation Health Check (offline; network replaced by fakes)."""
import base64
import hashlib
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from gradcheck import check, demos, inputs, render, scan  # noqa: E402

ALPH = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def b58(b):
    n = int.from_bytes(b, "big")
    s = ""
    while n:
        n, r = divmod(n, 58)
        s = ALPH[r] + s
    return s


def addr(tag):
    return b58(hashlib.sha256(("grad-" + tag).encode()).digest())


MINT, POOL, CURVE = addr("mint"), addr("pool"), addr("curve")
NOW = 1798200000


def iso(ts):
    import datetime
    return datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def pair(dex, pool, price, liq, mcap=50000, created=None, base=None):
    return {"chainId": "solana", "dexId": dex, "pairAddress": pool,
            "baseToken": {"address": base or MINT, "symbol": "TST"},
            "quoteToken": {"address": scan.WSOL, "symbol": "SOL"}, "priceUsd": str(price),
            "liquidity": {"usd": liq} if liq is not None else None, "marketCap": mcap,
            "pairCreatedAt": int((created or NOW - 86400) * 1000)}


def candles(start, rows):
    """rows: list of (offset_seconds, open, high, close)."""
    return {"data": {"attributes": {"ohlcv_list": [[start + o, o_, h, min(o_, c), c, 100.0] for o, o_, h, c in rows]}}}


class FakeNet:
    def __init__(self, kind="mint", gecko=None, dex=None, jup=None, rug=None, ohlcv=None):
        self.kind, self.gecko, self.dex, self.jup, self.rug, self.ohlcv = kind, gecko, dex, jup, rug, ohlcv
        self.urls = []

    def rpc(self, method, params):
        if method == "getAccountInfo":
            if self.kind == "mint":
                return {"value": {"owner": "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
                                  "data": {"parsed": {"type": "mint", "info": {}}}}}
            if self.kind == "wallet":
                return {"value": {"owner": "11111111111111111111111111111111", "data": ["", "base64"]}}
            if self.kind == "pool":
                return {"value": {"owner": "pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA", "data": ["", "base64"]}}
            return {"value": None}
        raise AssertionError(method)

    def get(self, url):
        self.urls.append(url)
        if "/ohlcv/" in url:
            return self.ohlcv
        if "geckoterminal" in url and url.endswith("/info"):
            return self.gecko
        if "dexscreener.com/latest/dex/tokens" in url:
            return self.dex
        if "dexscreener.com/latest/dex/pairs" in url:
            return {"pairs": [{"pairAddress": POOL, "baseToken": {"address": MINT},
                               "quoteToken": {"address": scan.WSOL}}]}
        if "jup.ag" in url:
            return self.jup
        if "rugcheck" in url:
            return self.rug
        return None


def gecko_info(pct=None, completed=False, completed_at=None, migrated=None, dev="1.5", present=True):
    lp = None if not present else {"graduation_percentage": pct, "completed": completed,
                                   "completed_at": completed_at, "migrated_destination_pool_address": migrated}
    return {"data": {"attributes": {"symbol": "TST", "launchpad_details": lp,
                                    "developer_holding_percentage": dev, "holders": {"count": 120}}}}


def run_fake(fake, rest=MINT):
    orig_rpc = scan.net.try_endpoints
    scan.net.try_endpoints = lambda m, p, t=None: fake.rpc(m, p)
    try:
        return scan.scan_token(rest, None, None, fake.get, now=NOW, use_cache=False)
    finally:
        scan.net.try_endpoints = orig_rpc


def text_fake(fake, rest=MINT):
    orig_rpc = scan.net.try_endpoints
    scan.net.try_endpoints = lambda m, p, t=None: fake.rpc(m, p)
    try:
        return check.run(rest, None, fake.get)
    finally:
        scan.net.try_endpoints = orig_rpc


class TestInputs(unittest.TestCase):
    def test_mint(self):
        p = inputs.parse_input(MINT)
        self.assertEqual((p["kind"], p["address"]), ("address", MINT))

    def test_links(self):
        for link in ("https://dexscreener.com/solana/" + POOL, "https://solscan.io/token/" + MINT,
                     "https://pump.fun/coin/" + MINT, "solscan.io/token/" + MINT,
                     "https://birdeye.so/token/" + MINT):
            self.assertEqual(inputs.parse_input(link)["kind"], "address", link)

    def test_demos(self):
        for d in demos.DEMO_ORDER:
            self.assertEqual(inputs.parse_input("demo " + d), {"kind": "demo", "demo": d})
            self.assertEqual(inputs.parse_input("demo-" + d), {"kind": "demo", "demo": d})
        self.assertEqual(inputs.parse_input("demo")["kind"], "demo_list")
        self.assertEqual(inputs.parse_input("")["kind"], "empty")
        self.assertEqual(inputs.parse_input("demo nope")["kind"], "demo_unknown")

    def test_invalid(self):
        self.assertEqual(inputs.parse_input("hello world")["kind"], "invalid")
        self.assertEqual(inputs.parse_input("https://example.com/x")["kind"], "invalid")
        self.assertIn("/gradcheck", inputs.INVALID_MESSAGE)

    def test_seed_phrase_refused(self):
        seed = " ".join(["abandon"] * 11 + ["about"])
        self.assertEqual(inputs.parse_input(seed)["kind"], "secret")
        text, secret = check.run(seed)
        self.assertTrue(secret)
        self.assertIn("STOP", text)
        self.assertNotIn("abandon", text)

    def test_base64_keypair_with_plus_and_slash_in_link(self):
        key = base64.b64encode(bytes(range(64))).decode()
        plus = None
        for i in range(2000):
            cand = base64.b64encode(bytes([(i * 7 + j * 13) % 256 for j in range(64)])).decode()
            if "+" in cand and "/" in cand:
                plus = cand
                break
        self.assertIsNotNone(plus)
        for k in (key, plus):
            for link in ("https://solscan.io/token/" + k,
                         "https://solscan.io/account/" + k.replace("+", "%2B").replace("/", "%2F"),
                         "https://pump.fun/coin/" + k):
                self.assertEqual(inputs.parse_input(link)["kind"], "secret", link)

    def test_hex_private_key_refused(self):
        self.assertEqual(inputs.parse_input("a" * 64 + "b" * 64)["kind"], "secret")

    def test_secret_never_hits_network(self):
        def boom(*a, **k):
            raise AssertionError("network called for a secret")
        orig_rpc, orig_get = scan.net.try_endpoints, scan.net.http_get_json
        scan.net.try_endpoints, scan.net.http_get_json = boom, boom
        try:
            text, secret = check.run("abandon abandon abandon abandon abandon abandon abandon abandon abandon "
                                     "abandon abandon about")
        finally:
            scan.net.try_endpoints, scan.net.http_get_json = orig_rpc, orig_get
        self.assertTrue(secret)


class TestTime(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(scan.parse_time("2026-12-25T23:58:02.000Z"), scan.parse_time("2026-12-25T23:58:02Z"))
        self.assertIsNotNone(scan.parse_time("2026-12-24T16:31:37.690442345Z"))
        self.assertEqual(scan.parse_time(1798243082000), 1798243082)
        self.assertIsNone(scan.parse_time(None))
        self.assertIsNone(scan.parse_time("not a date"))


class TestStages(unittest.TestCase):
    def test_on_curve(self):
        fake = FakeNet(gecko=gecko_info(pct=37.2), dex={"pairs": [pair("pumpfun", CURVE, 0.00001, None)]},
                       jup=[{"id": MINT, "launchpad": "pump.fun", "createdAt": iso(NOW - 3600)}], rug={})
        r = run_fake(fake)
        self.assertEqual(r["verdict"], "curve")
        self.assertAlmostEqual(r["curve_pct"], 37.2)
        text = render.render_report(r)
        self.assertIn("STILL ON THE CURVE", text)
        self.assertIn("37.2%", text)

    def test_negative_curve_pct_clamped(self):
        fake = FakeNet(gecko=gecko_info(pct=-28.1), dex={"pairs": [pair("pumpfun", CURVE, 0.00001, None)]},
                       jup=[{"id": MINT, "launchpad": "pump.fun"}], rug={})
        r = run_fake(fake)
        self.assertEqual(r["verdict"], "curve")
        self.assertEqual(r["curve_pct"], 0.0)

    def graduated_fake(self, grad_ago, fill, price_now, liq, grad_open=0.00004, launchpad="pump.fun", tweak=None):
        g = NOW - grad_ago
        rows = [(0, grad_open, grad_open * 1.2, grad_open)]
        fake = FakeNet(
            gecko=gecko_info(pct=100.0, completed=True, completed_at=iso(g), migrated=POOL),
            dex={"pairs": [pair("pumpswap", POOL, price_now, liq), pair("pumpfun", CURVE, 0.00001, None)]},
            jup=[{"id": MINT, "launchpad": launchpad, "createdAt": iso(g - fill), "graduatedAt": iso(g),
                  "holderCount": 300}],
            rug={"markets": [{"pubkey": POOL, "lp": {"lpLockedPct": 100.0}}]},
            ohlcv=candles(g - (g % 60), rows))
        if tweak:
            tweak(fake)
        return fake

    def test_holding(self):
        r = run_fake(self.graduated_fake(5 * 3600, 1800, 0.00006, 30000))
        self.assertEqual(r["verdict"], "holding")
        self.assertAlmostEqual(r["change_pct"], 50.0, places=3)
        self.assertEqual(r["fill_s"], 1800)
        self.assertFalse(r["bundle_style"])
        self.assertIn("GRADUATED AND HOLDING UP", render.render_report(r))

    def test_dumped(self):
        r = run_fake(self.graduated_fake(5 * 3600, 1800, 0.000004, 3000))
        self.assertEqual(r["verdict"], "dumped")
        self.assertIn("GRADUATED AND DUMPED", render.render_report(r))

    def test_cooling(self):
        r = run_fake(self.graduated_fake(5 * 3600, 1800, 0.000016, 8000))
        self.assertEqual(r["verdict"], "cooling")
        self.assertIn("COOLING OFF", render.render_report(r))

    def test_thin_liquidity_is_cooling(self):
        r = run_fake(self.graduated_fake(5 * 3600, 1800, 0.00004, 3000))
        self.assertEqual(r["verdict"], "cooling")

    def test_just_graduated(self):
        r = run_fake(self.graduated_fake(600, 1200, 0.000041, 18000))
        self.assertEqual(r["verdict"], "just_graduated")
        self.assertIn("JUST GRADUATED", render.render_report(r))

    def test_just_graduated_but_dumped(self):
        r = run_fake(self.graduated_fake(600, 1200, 0.000005, 18000))
        self.assertEqual(r["verdict"], "dumped")

    def test_bundle_style_flag(self):
        r = run_fake(self.graduated_fake(5 * 3600, 40, 0.00005, 30000))
        self.assertTrue(r["bundle_style"])
        self.assertIn("bundle-style", render.render_report(r))

    def test_bundle_then_drop_is_dumped(self):
        r = run_fake(self.graduated_fake(5 * 3600, 40, 0.000018, 9000))
        self.assertEqual(r["verdict"], "dumped")
        self.assertIn("bundle", r["reasons"])

    def test_bundle_not_applied_to_other_launchpads(self):
        r = run_fake(self.graduated_fake(5 * 3600, 10, 0.00005, 30000, launchpad="met-dbc"))
        self.assertFalse(r["bundle_style"])
        self.assertEqual(r["launchpad"], "Meteora Dynamic Bonding Curve")
        self.assertIn("own graduation rules", render.render_report(r))

    def test_old_coin_judged_on_liquidity(self):
        r = run_fake(self.graduated_fake(30 * 86400, 600, 0.0000001, 80000))
        self.assertTrue(r["old"])
        self.assertEqual(r["verdict"], "holding")
        r = run_fake(self.graduated_fake(30 * 86400, 600, 0.0001, 3000))
        self.assertEqual(r["verdict"], "cooling")
        r = run_fake(self.graduated_fake(30 * 86400, 600, 0.0001, 200))
        self.assertEqual(r["verdict"], "dumped")

    def test_dead_liquidity_hides_price(self):
        r = run_fake(self.graduated_fake(600, 0, 0.04, 13, grad_open=0.0000017))
        self.assertEqual(r["verdict"], "dumped")
        self.assertIsNone(r["change_pct"])
        text = render.render_report(r)
        self.assertNotIn("Price right after graduation", text)
        self.assertIn("Market cap is not shown", text)

    def test_main_pool_is_most_liquid_not_drained_migrated(self):
        def tweak(fake):
            fake.dex["pairs"].append(pair("pumpswap", addr("side"), 0.00005, 25000))
            fake.dex["pairs"][0]["liquidity"] = {"usd": 5}
        r = run_fake(self.graduated_fake(5 * 3600, 600, 0.04, 5, tweak=tweak))
        self.assertEqual(r["liquidity_usd"], 25000)
        self.assertEqual(r["verdict"], "holding")

    def test_gecko_completed_false_but_jupiter_graduated(self):
        g = NOW - 5 * 3600
        fake = FakeNet(gecko=gecko_info(pct=None, completed=False),
                       dex={"pairs": [pair("pumpswap", POOL, 0.00006, 30000), pair("pumpfun", CURVE, 1, None)]},
                       jup=[{"id": MINT, "launchpad": "pump.fun", "createdAt": iso(g - 600), "graduatedAt": iso(g),
                             "graduatedPool": POOL}],
                       rug={}, ohlcv=candles(g - g % 60, [(0, 0.00004, 0.00005, 0.00004)]))
        r = run_fake(fake)
        self.assertTrue(r["graduated"])
        self.assertEqual(r["verdict"], "holding")

    def test_not_launchpad(self):
        fake = FakeNet(gecko=gecko_info(present=False), dex={"pairs": [pair("raydium", POOL, 1.0, 500000)]},
                       jup=[{"id": MINT}], rug={})
        r = run_fake(fake)
        self.assertEqual(r["verdict"], "not_launchpad")
        self.assertIn("NOT A LAUNCHPAD COIN", render.render_report(r))

    def test_pool_address_resolves_to_coin(self):
        fake = self.graduated_fake(5 * 3600, 1800, 0.00006, 30000)
        fake.kind = "pool"
        r = run_fake(fake, POOL)
        self.assertEqual(r["mint"], MINT)
        self.assertEqual(r["verdict"], "holding")

    def test_wallet_rejected(self):
        text, _ = text_fake(FakeNet(kind="wallet"))
        self.assertIn("looks like a wallet", text)

    def test_all_sources_down(self):
        text, _ = text_fake(FakeNet())
        self.assertIn("COULD NOT CHECK", text)

    def test_ohlcv_not_covering_graduation(self):
        g = NOW - 5 * 3600
        fake = self.graduated_fake(5 * 3600, 600, 0.00006, 30000)
        fake.ohlcv = candles(g + 7200, [(0, 0.00004, 0.00005, 0.00004)])
        r = run_fake(fake)
        self.assertIsNone(r["change_pct"])
        self.assertEqual(r["verdict"], "holding")

    def test_unconfirmed_graduation_is_not_dumped(self):
        fake = FakeNet(gecko=gecko_info(present=False), dex={"pairs": [pair("pumpswap", POOL, 0.001, 0, base=MINT[:-4] + "pump")]},
                       jup=[], rug={})
        r = run_fake(fake, MINT[:-4] + "pump")
        self.assertEqual(r["verdict"], "unknown")
        self.assertIn("unconfirmed_graduation", r["reasons"])
        self.assertIn("no public source records", render.render_report(r))

    def test_bogus_opening_print_uses_close(self):
        g = NOW - 5 * 3600
        fake = self.graduated_fake(5 * 3600, 600, 0.00007, 20000)
        fake.ohlcv = candles(g - g % 60, [(0, 0.0000012, 0.0000654, 0.0000654)])
        r = run_fake(fake)
        self.assertAlmostEqual(r["change_pct"], (0.00007 / 0.0000654 - 1) * 100, places=3)


class TestRenderExtra(unittest.TestCase):
    pass


class TestRender(unittest.TestCase):
    def test_demo_verdicts(self):
        want = {"curve": "STILL ON THE CURVE", "just-graduated": "JUST GRADUATED",
                "holding": "GRADUATED AND HOLDING UP", "dumped": "GRADUATED AND DUMPED",
                "not-launchpad": "NOT A LAUNCHPAD COIN"}
        for d, w in want.items():
            text = render.render_report(demos.demo_report(d), demo=True)
            self.assertIn(w, text, d)
            self.assertIn("DEMO", text)
            self.assertIn("NFA", text)
            self.assertIn("Read-only", text)
            self.assertNotIn("@", text)
            self.assertNotIn("http", text)
            self.assertLessEqual(len(text.encode("utf-16-le")) // 2, 4096)

    def test_usage_and_lists(self):
        self.assertIn("/aftergrad", render.usage())
        for d in demos.DEMO_ORDER:
            self.assertIn("demo " + d, render.demo_list())
        self.assertIn("Graduation Health Check", check.run("")[0])
        self.assertIn("demo curve", check.run("demo")[0])

    def test_verdict_is_first(self):
        text = render.render_report(demos.demo_report("dumped"))
        lines = [x for x in text.split("\n") if x.strip()]
        self.assertIn("GRADUATED AND DUMPED", lines[1])


class TestGuardCopies(unittest.TestCase):
    def test_secret_guard_identical_to_lp_watch(self):
        base = "/workspace/tools/lp-watch/lpwatch/"
        here = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "gradcheck")
        for f in ("secret_guard.py", "web_secrets.py", "addresses.py", "base58.py"):
            with open(base + f, "rb") as a, open(os.path.join(here, f), "rb") as b:
                self.assertEqual(a.read(), b.read(), f)


if __name__ == "__main__":
    unittest.main()
