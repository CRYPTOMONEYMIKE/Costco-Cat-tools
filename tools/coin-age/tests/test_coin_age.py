#!/usr/bin/env python3
"""Unit tests for Coin Age Check (offline, fake transports, no network)."""
import base64
import datetime
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from coinage import check as C  # noqa: E402
from coinage import demos, inputs as I, render as R, scan as S  # noqa: E402
from coinage.ata import SPL_TOKEN_PROGRAM  # noqa: E402

MINT = "5gXkGQd3oEagc7gkRi2m19gpn9zNnkJyxqu5k2w6pump"
POOL = "6RNuG2Pzfr5qHA5JUzXBqLn5m2MdfKHdJLCdnrpGFKN"
CURVE = "5tCKvs1111111111111111111111111111111111111"
OLDPOOL = "3ne4mWqdYuNiYrYZC9TrA3FcfuFdErghH97vNPbjicr1"
WALLET = "Wa11et1111111111111111111111111111111111111"
WSOL = S.WSOL
NOW = 1798300000.0
H = 3600.0
D = 86400.0


def iso(ts):
    return datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).isoformat().replace("+00:00", "Z")


def mint_acc():
    return {"owner": SPL_TOKEN_PROGRAM, "executable": False,
            "data": {"parsed": {"type": "mint", "info": {"supply": "1000000000000000", "decimals": 6}}}}


class World:
    """Fake RPC + HTTP world."""

    def __init__(self, jup=None, rug=None, gecko=None, dex=None, kind="mint", pair_coin=None, ticker_hits=None,
                 down=()):
        self.jup = jup
        self.rug = rug
        self.gecko = gecko
        self.dex = dex
        self.kind = kind
        self.pair_coin = pair_coin
        self.ticker_hits = ticker_hits
        self.down = set(down)
        self.calls = []

    def rpc(self, method, params):
        self.calls.append(method)
        addr = params[0][0] if method == "getMultipleAccounts" else params[0]
        if addr == POOL and self.pair_coin:
            return {"value": [{"owner": "pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA", "executable": False,
                               "data": ["", "base64"]}]}
        if self.kind == "mint":
            return {"value": [mint_acc()]}
        if self.kind == "wallet":
            return {"value": [{"owner": S.SYSTEM, "executable": False, "data": ["", "base64"], "lamports": 5}]}
        if self.kind == "missing":
            return {"value": [None]}
        return {"value": [mint_acc()]}

    def get(self, url):
        self.calls.append(url)
        if "latest/dex/pairs" in url:
            if not self.pair_coin:
                return {"pairs": []}
            return {"pairs": [{"pairAddress": POOL, "baseToken": {"address": self.pair_coin, "symbol": "JESUS"},
                               "quoteToken": {"address": WSOL, "symbol": "SOL"}}]}
        if "jup.ag" in url:
            if "jup" in self.down:
                raise RuntimeError("down")
            q = url.split("query=", 1)[1]
            if q != MINT and self.ticker_hits is not None:
                return self.ticker_hits
            return self.jup
        if "rugcheck" in url:
            if "rug" in self.down:
                raise RuntimeError("down")
            return self.rug
        if "geckoterminal" in url:
            if "gecko" in self.down:
                raise RuntimeError("down")
            return self.gecko
        if "dexscreener" in url:
            if "dex" in self.down:
                raise RuntimeError("down")
            return self.dex
        return None


def jup_token(created=None, first=None, grad=None, lp=None, symbol="JESUS", mint=MINT, **kw):
    t = {"id": mint, "symbol": symbol, "name": symbol, "holderCount": 210}
    if created is not None:
        t["createdAt"] = iso(created)
    if first is not None:
        t["firstPool"] = {"id": CURVE, "createdAt": iso(first)}
    if grad is not None:
        t["graduatedAt"] = iso(grad)
    if lp:
        t["launchpad"] = lp
    t.update(kw)
    return [t]


def gecko(pools):
    """pools: list of (address, created, dex, liq, base_mint)."""
    return {"data": [{"attributes": {"address": a, "pool_created_at": iso(c) if c else None, "reserve_in_usd": str(l)},
                      "relationships": {"base_token": {"data": {"id": "solana_" + b}},
                                        "quote_token": {"data": {"id": "solana_" + WSOL}},
                                        "dex": {"data": {"id": dx}}}} for a, c, dx, l, b in pools]}


def dex(pairs):
    """pairs: list of (address, created, dex, liq, base_mint)."""
    return [{"chainId": "solana", "pairAddress": a, "dexId": dx, "pairCreatedAt": int(c * 1000) if c else None,
             "liquidity": {"usd": l}, "baseToken": {"address": b, "symbol": "JESUS"},
             "quoteToken": {"address": WSOL, "symbol": "SOL"}} for a, c, dx, l, b in pairs]


def scan(world, arg=MINT):
    kind = I.parse_input(arg)
    if kind["kind"] == "ticker":
        return S.scan_token(None, "token", world.rpc, world.get, now=NOW, use_cache=False, ticker=kind["ticker"])
    return S.scan_token(kind["address"], kind.get("hint"), world.rpc, world.get, now=NOW, use_cache=False)


def text_of(world, arg=MINT):
    return C.run(arg, world.rpc, world.get)[0]


def young_world(age, **kw):
    c = NOW - age
    return World(jup=jup_token(created=c, first=c, lp="pump.fun"),
                 rug={"detectedAt": iso(c + 1), "launchpad": {"name": "Pump.Fun"}},
                 gecko=gecko([(CURVE, c, "pump-fun", 5000, MINT)]),
                 dex=dex([(CURVE, c, "pumpfun", 5000, MINT)]), **kw)


class TimeTests(unittest.TestCase):
    def test_parse_iso(self):
        self.assertAlmostEqual(S.parse_time("2026-12-26T17:33:03Z"), 1798306383.0, delta=1)

    def test_parse_ms(self):
        self.assertEqual(S.parse_time(1798306383000), 1798306383.0)

    def test_parse_bad(self):
        for v in (None, "", "nope", True, "1999-01-01T00:00:00Z", 12):
            self.assertIsNone(S.parse_time(v), v)

    def test_parse_future_rejected(self):
        self.assertIsNone(S.parse_time(iso(NOW + 3 * D), NOW))
        self.assertIsNotNone(S.parse_time(iso(NOW + 60), NOW))

    def test_fmt_pt_has_year_and_pt(self):
        s = S.fmt_pt(NOW)
        self.assertIn("2026", s)
        self.assertTrue(s.endswith(" PT"), s)

    def test_plain_age_words(self):
        cases = [(30, "under 1 minute"), (60, "about 1 minute"), (14 * 60, "about 14 minutes"),
                 (H, "about 1 hour"), (5 * H, "about 5 hours"), (D, "about 1 day"), (6 * D, "about 6 days"),
                 (20 * D, "about 2 weeks"), (90 * D, "about 3 months"), (220 * D, "about 7 months"),
                 (4 * 365.25 * D, "about 4 years")]
        for secs, want in cases:
            self.assertEqual(S.plain_age(secs), want, secs)

    def test_plain_gap(self):
        self.assertEqual(S.plain_gap(20), "under a minute")
        self.assertEqual(S.plain_gap(11 * 60), "11 minutes")

    def test_tiers(self):
        self.assertEqual(S.tier_for(59 * 60), "brand_new")
        self.assertEqual(S.tier_for(H), "new")
        self.assertEqual(S.tier_for(23 * H), "new")
        self.assertEqual(S.tier_for(D), "recent")
        self.assertEqual(S.tier_for(29 * D), "recent")
        self.assertEqual(S.tier_for(30 * D), "older")


class VerdictTests(unittest.TestCase):
    def test_brand_new(self):
        rep = scan(young_world(14 * 60))
        self.assertEqual(rep["verdict"], "brand_new")
        self.assertEqual(rep["basis"], "jupiter_created")
        t = R.render_report(rep)
        self.assertIn("BRAND NEW", t)
        self.assertIn("about 14 minutes old", t)
        self.assertIn("very little history", t)

    def test_new_hours(self):
        rep = scan(young_world(5 * H))
        self.assertEqual(rep["verdict"], "new")
        self.assertIn("about 5 hours old", R.render_report(rep))

    def test_recent_days(self):
        rep = scan(young_world(6 * D))
        self.assertEqual(rep["verdict"], "recent")

    def test_older(self):
        rep = scan(young_world(200 * D))
        self.assertEqual(rep["verdict"], "older")
        self.assertIn("OLDER COIN", R.render_report(rep))

    def test_launchpad_from_rugcheck_normalised(self):
        rep = scan(young_world(5 * H))
        self.assertEqual(rep["launchpad"], "pump.fun")
        self.assertIn("Launched on pump.fun.", R.render_report(rep))

    def test_on_curve_note(self):
        t = R.render_report(scan(young_world(14 * 60)))
        self.assertIn("still trading on its launchpad curve pool", t)

    def test_graduation_after_launch(self):
        c = NOW - 2 * D
        w = World(jup=jup_token(created=c, first=c, grad=c + 11 * 60, lp="pump.fun"),
                  rug={"detectedAt": iso(c)},
                  gecko=gecko([(CURVE, c, "pump-fun", 0, MINT), (POOL, c + 11 * 60, "pumpswap", 40000, MINT)]),
                  dex=dex([(POOL, c + 11 * 60, "pumpswap", 40000, MINT)]))
        rep = scan(w)
        self.assertAlmostEqual(rep["grad_after_s"], 11 * 60, delta=1)
        self.assertTrue(rep["main_newer"])
        t = R.render_report(rep)
        self.assertIn("Graduated 11 minutes after launch.", t)
        self.assertIn("main pool is newer than the coin", t)
        self.assertIn("moved to a new pool", t)

    def test_graduation_before_creation_noted(self):
        c = NOW - 2 * D
        w = World(jup=jup_token(created=c, grad=c - 5 * D), gecko=gecko([]), dex=dex([]), rug={})
        rep = scan(w)
        self.assertEqual(rep["grad_note"], "graduation_before_creation")
        self.assertIsNone(rep["grad_after_s"])


class BasisTests(unittest.TestCase):
    def bonk_world(self):
        created = NOW - 4 * 365 * D
        listed = NOW - 2.5 * 365 * D
        return World(jup=jup_token(created=listed, first=created + 140 * D, symbol="Bonk"),
                     rug={"detectedAt": iso(listed + 6 * D)},
                     gecko=gecko([(OLDPOOL, created + 190 * D, "orca", 46000, MINT)]),
                     dex=dex([(OLDPOOL, created, "orca", 1900, MINT), (POOL, created + 5 * D, "raydium", 900000, MINT)]))

    def test_jupiter_listing_date_later_uses_earliest_pool(self):
        rep = scan(self.bonk_world())
        self.assertEqual(rep["basis"], "earliest_pool")
        self.assertAlmostEqual(rep["created"], NOW - 4 * 365 * D, delta=1)
        self.assertEqual(rep["verdict"], "older")
        t = R.render_report(rep)
        self.assertIn("earliest pool", t)
        self.assertIn("Jupiter listed it after it was already trading", t)

    def test_small_pool_lead_does_not_override_jupiter(self):
        c = NOW - 3 * H
        w = World(jup=jup_token(created=c), dex=dex([(POOL, c - 2 * H, "raydium", 100, MINT)]), gecko=gecko([]),
                  rug={})
        rep = scan(w)
        self.assertEqual(rep["basis"], "jupiter_created")

    def test_no_jupiter_created_uses_pool_age(self):
        c = NOW - 10 * D
        w = World(jup=jup_token(symbol="X"), gecko=gecko([(POOL, c + D, "raydium", 100, MINT)]),
                  dex=dex([(OLDPOOL, c, "orca", 100, MINT)]), rug={})
        rep = scan(w)
        self.assertEqual(rep["basis"], "pool_age")
        self.assertAlmostEqual(rep["created"], c, delta=1)
        self.assertIn("age of its oldest pool", R.render_report(rep))

    def test_only_rugcheck_detected(self):
        c = NOW - 3 * D
        w = World(jup=jup_token(), rug={"detectedAt": iso(c)}, gecko=gecko([]), dex=dex([]))
        rep = scan(w)
        self.assertEqual(rep["basis"], "rugcheck_detected")
        self.assertIn("RugCheck first saw", R.render_report(rep))

    def test_no_dates_could_not_check(self):
        w = World(jup=jup_token(), rug={}, gecko=gecko([]), dex=dex([]))
        rep = scan(w)
        self.assertEqual(rep["verdict"], "unknown")
        t = R.render_report(rep)
        self.assertIn("COULD NOT CHECK", t)
        self.assertNotIn("BRAND NEW", t)

    def test_jupiter_down_other_sources_work(self):
        c = NOW - 3 * H
        w = World(jup=None, rug={}, gecko=gecko([(POOL, c, "raydium", 100, MINT)]), dex=dex([]), down=("jup",))
        rep = scan(w)
        self.assertEqual(rep["basis"], "pool_age")
        self.assertEqual(rep["verdict"], "new")

    def test_all_sources_down(self):
        w = World(down=("jup", "rug", "gecko", "dex"))
        t = text_of(w)
        self.assertIn("COULD NOT CHECK", t)

    def test_pools_of_other_coins_ignored(self):
        c = NOW - 3 * H
        other = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"
        w = World(jup=jup_token(created=c), gecko=gecko([(OLDPOOL, c - 900 * D, "orca", 5, other)]),
                  dex=dex([(OLDPOOL, c - 900 * D, "orca", 5, other)]), rug={})
        rep = scan(w)
        self.assertEqual(rep["basis"], "jupiter_created")
        self.assertEqual(rep["pools_seen"], 0)

    def test_checks_listed(self):
        rep = scan(young_world(5 * H))
        labels = [c["label"] for c in rep["checks"]]
        self.assertEqual(labels, ["Jupiter createdAt", "Jupiter first pool", "GeckoTerminal oldest pool",
                                  "DexScreener oldest pair", "RugCheck first detected"])


class ResolveTests(unittest.TestCase):
    def test_pool_address_resolves_coin(self):
        w = young_world(5 * H, pair_coin=MINT)
        rep = scan(w, POOL)
        self.assertEqual(rep["mint"], MINT)
        self.assertEqual(rep["pasted_pair"], POOL)
        self.assertIn("You pasted pool", R.render_report(rep))

    def test_wallet_is_not_a_coin(self):
        t = text_of(World(kind="wallet"), WALLET)
        self.assertIn("looks like a wallet", t)

    def test_missing_address(self):
        t = text_of(World(kind="missing"), WALLET)
        self.assertIn("was not found on Solana", t)

    def test_stablecoin_refused(self):
        t = text_of(World(), S.USDC)
        self.assertIn("stablecoin", t)

    def test_ticker(self):
        w = young_world(5 * H)
        w.ticker_hits = [dict(jup_token(symbol="JESUS")[0], liquidity=50000)]
        t = text_of(w, "$JESUS")
        self.assertIn("Ticker $JESUS matched", t)
        self.assertIn("NEW", t)

    def test_ticker_not_found(self):
        w = young_world(5 * H)
        w.ticker_hits = []
        self.assertIn("could not find a Solana coin", text_of(w, "$ZZZZQ"))

    def test_ticker_ambiguous(self):
        w = young_world(5 * H)
        w.ticker_hits = [{"id": MINT, "symbol": "ABC", "liquidity": 5000},
                         {"id": OLDPOOL, "symbol": "ABC", "liquidity": 4000}]
        self.assertIn("more than one coin uses the ticker", text_of(w, "$ABC"))

    def test_only_read_only_rpc(self):
        w = young_world(5 * H)
        scan(w)
        self.assertTrue(all(c == "getMultipleAccounts" for c in w.calls if not c.startswith("http")), w.calls)


class InputTests(unittest.TestCase):
    def test_empty(self):
        self.assertIn("How to use", C.run("")[0])
        self.assertIn("Alias: /howold", C.run("help")[0])

    def test_demos(self):
        self.assertEqual(I.parse_input("demo")["kind"], "demo_list")
        for d in demos.DEMO_ORDER:
            self.assertEqual(I.parse_input("demo " + d)["demo"], d)
            self.assertEqual(I.parse_input("demo-" + d)["demo"], d)
        self.assertEqual(I.parse_input("demo nope")["kind"], "demo_unknown")

    def test_address_and_links(self):
        self.assertEqual(I.parse_input(MINT)["address"], MINT)
        for link in ("https://solscan.io/token/" + MINT, "https://dexscreener.com/solana/" + MINT,
                     "https://pump.fun/coin/" + MINT, "https://birdeye.so/token/" + MINT,
                     "https://explorer.solana.com/address/" + MINT):
            self.assertEqual(I.parse_input(link)["address"], MINT, link)
        self.assertEqual(I.parse_input("$BONK")["kind"], "ticker")

    def test_invalid(self):
        for bad in ("not-an-address", "https://example.com/claim", "0xd8dA6BF26964aF9D7eEd9e03E53415D37aA96045"):
            t = C.run(bad)[0]
            self.assertIn("not a Solana token address", t)
            self.assertIn("/coinage", t)

    def test_secrets(self):
        seed = " ".join(["abandon"] * 11 + ["about"])
        kp = base64.b64encode(bytes(range(64))).decode()
        plus = next(c for c in (base64.b64encode(bytes([(i * 7 + j * 13) % 256 for j in range(64)])).decode()
                                for i in range(2000)) if "+" in c and "/" in c)
        for s in (seed, ",".join(seed.split()), kp, "a3" * 32, "https://solscan.io/token/" + plus,
                  "https://solscan.io/token/" + plus.replace("/", "%2F")):
            t, secret = C.run(s)
            self.assertTrue(secret, s[:12])
            self.assertIn("STOP", t)
            self.assertNotIn(s[:20], t)


class RenderTests(unittest.TestCase):
    EXPECT = {"minutes": "BRAND NEW", "hours": "NEW.", "days": "RECENT", "old": "OLDER COIN",
              "graduated": "Graduated 12 minutes after launch", "no-date": "COULD NOT CHECK"}

    def test_demo_verdicts(self):
        for d, want in self.EXPECT.items():
            t = R.render_report(demos.demo_report(d), demo=True)
            self.assertIn(want, t, d)
            self.assertIn("DEMO", t)

    def test_no_date_demo_never_young_or_old_label(self):
        t = R.render_report(demos.demo_report("no-date"), demo=True)
        for w in ("BRAND NEW", "NEW.", "RECENT", "OLDER COIN"):
            self.assertNotIn(w, t)

    def test_label_safe(self):
        import re
        for d in demos.DEMO_ORDER:
            t = R.render_report(demos.demo_report(d), demo=True)
            self.assertFalse(re.search(r"@[A-Za-z0-9_]", t), d)
            self.assertNotIn("http", t)
            self.assertIn("NFA", t)
            self.assertLessEqual(len(t.encode("utf-16-le")) // 2, 4096)

    def test_verdict_before_details(self):
        t = R.render_report(demos.demo_report("graduated"), demo=True)
        self.assertLess(t.index("RECENT"), t.index("Dates (PT):"))
        self.assertLess(t.index("Dates (PT):"), t.index("Details:"))

    def test_times_in_pt(self):
        t = R.render_report(demos.demo_report("days"), demo=True)
        self.assertIn(" PT", t)
        self.assertNotIn("UTC", t)

    def test_age_not_safety_always_said(self):
        for d in ("minutes", "old"):
            t = R.render_report(demos.demo_report(d), demo=True)
            self.assertIn("Age is not safety", t)
        for d in demos.DEMO_ORDER:
            t = R.render_report(demos.demo_report(d), demo=True).lower()
            for bad in ("is safe", "is a scam", "safe to buy", "risky"):
                self.assertNotIn(bad, t.replace("old does not mean safe", "").replace("not automatically safe", ""), d)

    def test_hostile_symbol_cleaned(self):
        rep = demos.demo_report("days")
        rep["symbol"] = "@evil https://x.y\u202e <b>"
        t = R.render_report(rep)
        self.assertNotIn("@evil", t)
        self.assertNotIn("https://", t)

    def test_usage_alias_and_button_icon(self):
        u = R.usage()
        self.assertIn("/howold", u)
        self.assertIn("demo no-date", u)
        self.assertTrue(u.startswith("\U0001F382"))


if __name__ == "__main__":
    unittest.main()
