#!/usr/bin/env python3
"""Tests for Ape Checklist (/apecheck). Network is mocked."""
import os
import tempfile
os.environ.setdefault("BAG_WATCH_DB", os.path.join(tempfile.mkdtemp(prefix="bwtest_"), "bw.sqlite"))   # never the live DB
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ape_check_tg as A  # noqa: E402
import dm_waiting  # noqa: E402
import guided_tools as G  # noqa: E402
from apecheck import core as C  # noqa: E402
from apecheck import render as R  # noqa: E402
from test_wallet_age_tg import SEED, FakeB, dm  # noqa: E402

NOW = 1798531325.0
MINT = "717ydTUNUsCTjksiLBdFS7G28ibtx2QqdcKSNUsJpump"
POOL = "7cRktf2DMBVGNTutKFfRW8EeVu8TnHWpiN7x9i5wjJWE"
SUP = 1_000_000_000 * 10 ** 6


def report(mint_auth=None, freeze=None, lp_locked=100.0, curve=False, top=(5, 4, 3), dev=0.01, ins=0.02, rugged=False):
    mk = {"marketType": "pump_fun" if curve else "raydium_cpmm", "pubkey": POOL,
          "lp": {"lpLockedPct": lp_locked, "quoteUSD": 20000, "baseUSD": 20000}}
    holders = [{"address": "acct%d" % i, "owner": "own%d" % i, "pct": p} for i, p in enumerate(top)]
    holders.insert(0, {"address": "curveacct", "owner": POOL, "pct": 60.0})
    return {"token": {"mintAuthority": mint_auth, "freezeAuthority": freeze, "supply": SUP, "decimals": 6},
            "markets": [mk], "topHolders": holders, "creatorBalance": dev * SUP,
            "insiderNetworks": [{"currentHolding": ins * SUP}], "rugged": rugged, "totalHolders": 900,
            "tokenMeta": {"symbol": "TEST"}}


def pair(liq=50000, mcap=400000, age_min=120):
    return {"chainId": "solana", "dexId": "raydium", "baseToken": {"address": MINT, "symbol": "TEST"},
            "liquidity": {"usd": liq}, "marketCap": mcap, "pairCreatedAt": (NOW - age_min * 60) * 1000}


def transport(rep=None, pairs=None, pool_to_mint=False):
    def t(url):
        if "rugcheck" in url:
            if MINT in url:
                return rep if rep is not None else report()
            return {"error": "not found"}
        if "/dex/tokens/" in url:
            return {"pairs": [pair()] if pairs is None else pairs}
        if "/dex/pairs/solana/" in url:
            return {"pairs": [dict(pair(), pairAddress=url.rsplit("/", 1)[1])]} if pool_to_mint else {"pairs": []}
        raise AssertionError(url)
    return t


class T(unittest.TestCase):
    def setUp(self):
        A.SYNC = True
        C.RETRY_SLEEP = 0
        A.cfg = lambda: {"mode": "public", "user_cooldown_seconds": 0}
        A.COOL.clear()
        G.TOOL_MODULES = ("ape_check_tg",)
        G._mods.clear()
        G._mods["ape_check_tg"] = A
        dm_waiting._state.clear()

    def statuses(self, r):
        return {x["key"]: x["status"] for x in r["rows"]}

    def test_all_pass(self):
        r = C.check(MINT, transport(), now=NOW)
        s = self.statuses(r)
        for k in ("lp", "mint", "freeze", "age", "liq", "mcap", "top10", "dev", "insiders"):
            self.assertEqual(s[k], "pass", k)
        self.assertEqual(s["smart"], "skip")
        out = R.render(r)
        self.assertIn("passes 9 of 9", out)
        self.assertIn("not a buy signal", out)

    def test_pools_excluded_from_top10(self):
        r = C.check(MINT, transport(), now=NOW)
        row = [x for x in r["rows"] if x["key"] == "top10"][0]
        self.assertIn("12.0%", row["detail"])

    def test_fails(self):
        rep = report(mint_auth="Auth1111", freeze="Frz1111", lp_locked=0, top=(20, 15, 10), dev=0.08, ins=0.2)
        r = C.check(MINT, transport(rep=rep, pairs=[pair(liq=5000, mcap=30000, age_min=5)]), now=NOW)
        s = self.statuses(r)
        for k in ("lp", "mint", "freeze", "age", "liq", "mcap", "top10", "dev", "insiders"):
            self.assertEqual(s[k], "fail", k)
        out = R.render(r)
        self.assertIn("passes only 0 of 9", out)
        self.assertIn("block your sells", out)
        self.assertIn("(too early)", out)

    def test_big_mcap_not_early(self):
        r = C.check(MINT, transport(pairs=[pair(mcap=5_000_000)]), now=NOW)
        self.assertIn("not early anymore", R.render(r))

    def test_curve_is_na(self):
        r = C.check(MINT, transport(rep=report(curve=True)), now=NOW)
        self.assertEqual(self.statuses(r)["lp"], "na")

    def test_rugged(self):
        r = C.check(MINT, transport(rep=report(rugged=True)), now=NOW)
        self.assertIn("RUGGED", R.render(r))

    def test_pool_address_resolves(self):
        r = C.check("4PQ6do9VJsezttTJzxHM2JRbzy3Bwo9p9kuXzs7wLJWZ", transport(pool_to_mint=True), now=NOW)
        self.assertEqual(r["mint"], MINT)
        self.assertTrue(r["ok"])

    def test_not_found(self):
        r = C.check("4PQ6do9VJsezttTJzxHM2JRbzy3Bwo9p9kuXzs7wLJWZ", transport(pairs=[]), now=NOW)
        self.assertFalse(r["ok"])
        self.assertIn("couldn't find", R.render(r))

    def test_custom_rules(self):
        r = C.check(MINT, transport(pairs=[pair(liq=15000)]), now=NOW, rules={"min_liquidity_usd": 10000})
        self.assertEqual(self.statuses(r)["liq"], "pass")

    def test_parse(self):
        self.assertEqual(C.parse(SEED)[0], "secret")
        self.assertEqual(C.parse(MINT), ("address", MINT))
        self.assertEqual(C.parse("https://pump.fun/coin/" + MINT), ("address", MINT))
        self.assertEqual(C.parse("bonk")[0], "ticker")
        self.assertEqual(C.parse("")[0], "empty")

    def test_ticker_refused(self):
        A.TRANSPORT = transport()
        text, sec = A.build("$BONK")
        self.assertIn("contract address", text)
        self.assertFalse(sec)

    def test_group_secret(self):
        B = FakeB()
        A.run(B, {"message_id": 3, "from": {"id": 4}, "chat": {"id": -100}}, SEED, False)
        self.assertIn("STOP", B.sent[-1]["text"])
        self.assertTrue(any(a[0] == "deleteMessage" and a[2]["chat_id"] == -100 for a in B.acts))
        self.assertEqual(A.redact_for_log("/apecheck " + SEED), "/apecheck [redacted potential secret]")
        self.assertEqual(A.redact_for_log("/apecheck " + MINT), "/apecheck " + MINT)
        self.assertIsNone(A.redact_for_log("/checklist " + MINT))

    def test_guided_flow(self):
        A.TRANSPORT = transport()
        B = FakeB()
        self.assertTrue(G.handle_private(B, dm("/start apecheck")))
        self.assertIn("contract address", B.sent[-1]["text"])
        self.assertTrue(G.handle_private(B, dm(MINT)))
        self.assertIn("passes 9 of 9", B.sent[-1]["text"])

    def test_group_command(self):
        A.TRANSPORT = transport()
        B = FakeB()
        self.assertTrue(G.handles("apecheck"))
        self.assertFalse(G.handles("checklist"))
        G.on_command(B, {}, {"message_id": 3, "from": {"id": 4}, "chat": {"id": -100}, "message_thread_id": 8}, "apecheck", MINT)
        self.assertEqual(B.sent[-1]["thread"], 8)

    def test_menu_button(self):
        self.assertEqual(G.menu_rows(), [[A.MENU_BUTTON]])
        self.assertTrue(G.owns_callback("apecheck:open"))

    def test_off(self):
        A.cfg = lambda: {"mode": "off"}
        self.assertFalse(G.handles("apecheck"))
        self.assertEqual(G.menu_rows(), [])


def rl_transport(rug=None, dex=None, base=None):
    """rug / dex: an exception to raise for that provider (None = normal answer)."""
    base = base or transport()
    calls = []

    def t(url):
        calls.append(url)
        if "rugcheck" in url and rug is not None:
            raise rug
        if "dexscreener" in url and dex is not None:
            raise dex
        return base(url)
    t.calls = calls
    return t


def e429():
    return C.net.RpcError("HTTP 429", True, 429)


class ApeReview(T):
    """Kepler #2 Ape Checklist review (Dec 29 2026)."""

    def test_h2_pumpswap_is_amm_not_curve(self):
        rep = report()
        rep["markets"] = [{"marketType": "pump_fun_amm", "pubkey": POOL, "lp": {"lpLockedPct": 100, "quoteUSD": 13000, "baseUSD": 13000}}]
        r = C.check(MINT, transport(rep=rep), now=NOW)
        self.assertEqual(self.statuses(r)["lp"], "pass")
        rep["markets"][0]["lp"]["lpLockedPct"] = 0
        self.assertEqual(self.statuses(C.check(MINT, transport(rep=rep), now=NOW))["lp"], "fail")

    def test_h2_pumpswap_beside_small_pool(self):
        rep = report()
        rep["markets"] = [{"marketType": "pump_fun_amm", "pubkey": POOL, "lp": {"lpLockedPct": 100, "quoteUSD": 13000, "baseUSD": 13000}},
                          {"marketType": "meteoraDlmm", "pubkey": "x", "lp": {"lpLockedPct": 0, "quoteUSD": 50, "baseUSD": 50}},
                          {"marketType": "pump_fun", "pubkey": "y", "lp": {}}]
        self.assertEqual(C.lp_status(rep), ("amm", 100.0))
        rep["markets"] = [{"marketType": "pump_fun", "pubkey": "y", "lp": {}}]
        self.assertEqual(C.lp_status(rep)[0], "curve")

    def test_m3_missing_insider_holding_unknown(self):
        rep = report()
        rep["insiderNetworks"] = [{"currentHolding": None}, {"id": 2}]
        r = C.check(MINT, transport(rep=rep), now=NOW)
        self.assertEqual(self.statuses(r)["insiders"], "unknown")

    def test_m3_holder_without_pct_unknown(self):
        rep = report()
        rep["topHolders"].append({"address": "z", "owner": "zz", "pct": None})
        r = C.check(MINT, transport(rep=rep), now=NOW)
        self.assertEqual(self.statuses(r)["top10"], "unknown")
        self.assertIn("holder data not shown", R.render(r))

    def test_m3_missing_authority_fields_unknown(self):
        rep = report()
        del rep["token"]["mintAuthority"]
        del rep["token"]["freezeAuthority"]
        s = self.statuses(C.check(MINT, transport(rep=rep), now=NOW))
        self.assertEqual((s["mint"], s["freeze"]), ("unknown", "unknown"))
        rep["token"]["mintAuthority"] = None   # present and null = revoked
        self.assertEqual(self.statuses(C.check(MINT, transport(rep=rep), now=NOW))["mint"], "pass")

    def test_m4_rate_limited_everywhere_says_so(self):
        t = rl_transport(rug=e429(), dex=e429())
        r = C.check(MINT, t, now=NOW)
        out = R.render(r)
        self.assertIn("rate-limiting", out)
        self.assertNotIn("Check the address", out)
        self.assertEqual(sum(1 for u in t.calls if "rugcheck" in u), 2 + 0)   # one short retry for the mint report

    def test_m4_rugcheck_429_not_green(self):
        r = C.check(MINT, rl_transport(rug=e429()), now=NOW)
        out = R.render(r)
        self.assertNotIn("\U0001F7E2", out)
        self.assertIn("3 of 3 available checks passed; 6 couldn't be checked", out)
        self.assertIn("RugCheck was rate-limited", out)

    def test_m4_retry_then_success(self):
        base = transport()
        n = {"rug": 0}

        def t(url):
            if "rugcheck" in url and n["rug"] == 0:
                n["rug"] += 1
                raise C.net.RpcError("HTTP 503", True, 503)
            return base(url)
        self.assertIn("passes 9 of 9", R.render(C.check(MINT, t, now=NOW)))

    def test_l6_redaction_any_separator(self):
        for sep in (" ", ",", ":", "\n", "-"):
            self.assertEqual(A.redact_for_log("/apecheck" + sep + SEED), "/apecheck [redacted potential secret]")
        self.assertEqual(A.redact_for_log("/apecheck " + MINT), "/apecheck " + MINT)
        self.assertIsNone(A.redact_for_log("/apecheckx " + SEED))

    def test_l7_burn_and_locker_excluded(self):
        rep = report()
        rep["topHolders"].append({"address": "burnacct", "owner": "1nc1nerator11111111111111111111111111111111", "pct": 40.0})
        rep["topHolders"].append({"address": "lockacct", "owner": "lockowner", "pct": 20.0})
        rep["lockers"] = {"L1": {"tokenAccount": "lockacct", "owner": "lockowner"}}
        rep["topHolders"].append({"address": "labelled", "owner": "someone", "pct": 15.0})
        rep["knownAccounts"] = {"labelled": {"type": "BURN"}}
        self.assertAlmostEqual(C.top10_pct(rep), 12.0)

    def test_l8_fdv_marked(self):
        p = pair()
        del p["marketCap"]
        p["fdv"] = 400000
        self.assertIn("FDV estimate", R.render(C.check(MINT, transport(pairs=[p]), now=NOW)))

    def test_l9_time_zones_and_future(self):
        self.assertAlmostEqual(C.parse_time("2026-12-29T00:00:00-07:00", NOW + 1e9), C.parse_time("2026-12-29T07:00:00Z", NOW + 1e9))
        self.assertIsNotNone(C.parse_time("2026-10-11T02:22:00.665587788Z", NOW))
        self.assertIsNone(C.parse_time("2099-01-01T00:00:00Z", NOW))
        rep = report()
        rep["detectedAt"] = "2099-01-01T00:00:00Z"
        r = C.check(MINT, transport(rep=rep, pairs=[dict(pair(), pairCreatedAt=(NOW + 3600) * 1000)]), now=NOW)
        self.assertEqual(self.statuses(r)["age"], "unknown")

    def test_l10_rules_validated_and_labels_follow(self):
        bad = []
        r = C.check(MINT, transport(), now=NOW, rules={"max_dev_pct": 2.5, "min_liquidity_usd": None, "typo": 3,
                                                       "min_mcap_usd": 5e6}, log=lambda k, why: bad.append(k))
        self.assertEqual(sorted(bad), ["min_liquidity_usd", "min_mcap_usd", "typo"])
        out = R.render(r)
        self.assertIn("Dev holds under 2.5%", out)
        self.assertIn("Market cap $100.0K-$1.00M", out)
        self.assertIn("dev under 2.5%", R.usage({"max_dev_pct": 2.5}))

    def test_l11_pool_lookup_exact_pair_and_usdc_base(self):
        pool = "4PQ6do9VJsezttTJzxHM2JRbzy3Bwo9p9kuXzs7wLJWZ"

        def t(url):
            if "/dex/pairs/solana/" in url:
                return {"pairs": [{"chainId": "solana", "pairAddress": pool, "baseToken": {"address": C.USDC},
                                   "quoteToken": {"address": MINT}}]}
            return transport()(url)
        ctx = C._Ctx(t, 10)
        self.assertEqual(C.resolve_mint(pool, ctx), MINT)

        def t2(url):
            return {"pairs": [{"chainId": "solana", "pairAddress": "other", "baseToken": {"address": MINT}}]}
        self.assertIsNone(C.resolve_mint(pool, C._Ctx(t2, 10)))

    def test_l12_zero_width_removed(self):
        self.assertEqual(C.parse(MINT[:10] + "\u200b" + MINT[10:]), ("address", MINT))

    def test_l13_cooldown_keeps_prompt(self):
        B = FakeB()
        A.TRANSPORT = transport()
        A.cfg = lambda: {"mode": "public", "user_cooldown_seconds": 600}
        G.handle_private(B, dm("/apecheck " + MINT))
        G.handle_private(B, dm("/apecheck"))
        self.assertTrue(G.handle_private(B, dm(MINT)))
        self.assertIn("One check at a time", B.sent[-1]["text"])
        self.assertEqual(dm_waiting.current(11), "apecheck")

    def test_l14_admins_mode(self):
        A.cfg = lambda: {"mode": "admins", "user_cooldown_seconds": 0}
        A.TRANSPORT = transport()
        B = FakeB()
        self.assertFalse(G.handle_private(B, dm("/apecheck " + MINT)))
        B.PRIV = True
        self.assertTrue(G.handle_private(B, dm("/apecheck " + MINT)))
        self.assertIn("passes 9 of 9", B.sent[-1]["text"])

    def test_l14_secret_still_refused_after_tool_off(self):
        B = FakeB()
        G.handle_private(B, dm("/start apecheck"))
        A.cfg = lambda: {"mode": "off"}
        self.assertTrue(G.handle_private(B, dm(SEED)))
        self.assertTrue(any(x[0] == "deleteMessage" for x in B.acts))

    def test_nit15_no_rounding_across_limits(self):
        rep = report(top=(29.99,))
        r = C.check(MINT, transport(rep=rep), now=NOW)
        self.assertEqual(self.statuses(r)["top10"], "pass")
        self.assertIn("29.99%", R.render(r))
        rep = report(lp_locked=89.99)
        r = C.check(MINT, transport(rep=rep), now=NOW)
        self.assertEqual(self.statuses(r)["lp"], "fail")
        self.assertIn("89.99%", R.render(r))
        rep = report(dev=0.04994)
        r = C.check(MINT, transport(rep=rep), now=NOW)
        self.assertEqual(self.statuses(r)["dev"], "pass")
        self.assertNotIn("5.0%", [x["detail"] for x in r["rows"] if x["key"] == "dev"][0])
        rep = report(lp_locked=-5)
        self.assertEqual(self.statuses(C.check(MINT, transport(rep=rep), now=NOW))["lp"], "unknown")

    def test_m5_latest_prompt_wins_over_bagwatch(self):
        import bag_watch_tg as BW
        BW._db_ready.clear()
        BW.set_awaiting(11)
        B = FakeB()
        A.TRANSPORT = transport()
        G.handle_private(B, dm("/start apecheck"))
        self.assertFalse((BW.user_state(11) or {}).get("awaiting_until"))
        self.assertTrue(G.handle_private(B, dm(MINT)))
        self.assertIn("passes 9 of 9", B.sent[-1]["text"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
