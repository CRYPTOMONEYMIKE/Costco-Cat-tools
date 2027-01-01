#!/usr/bin/env python3
"""Unit tests for Holder Breadth Check (offline; network replaced by fakes)."""
import hashlib
import os
import sys
import time
import unittest
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from holderbreadth import check, demos, inputs, render, scan  # noqa: E402
from holderbreadth.ata import SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM  # noqa: E402
from holderbreadth.base58 import encode_base58  # noqa: E402


def addr(tag):
    return encode_base58(hashlib.sha256(("holderbreadth-" + tag).encode()).digest())


MINT = addr("mint")
POOL = addr("pool")
POOL_VAULT = addr("poolvault")
LOCKER = addr("locker")
SYS = scan.SYSTEM


def iso(ts):
    return datetime.fromtimestamp(ts, timezone.utc).isoformat().replace("+00:00", "Z")


class FakeRpc:
    def __init__(self):
        self.accounts = {}
        self.calls = []

    def add_mint(self, mint, program="spl", supply="1000000000000000", decimals=6):
        self.accounts[mint] = {"owner": SPL_TOKEN_PROGRAM if program == "spl" else TOKEN_2022_PROGRAM,
                               "executable": False,
                               "data": {"parsed": {"type": "mint", "info": {
                                   "decimals": decimals, "supply": supply, "mintAuthority": None,
                                   "freezeAuthority": None, "isInitialized": True}}, "program": "spl-token"}}

    def add_wallet(self, a):
        self.accounts[a] = {"owner": SYS, "executable": False, "lamports": 1, "data": ["", "base64"]}

    def add_pool(self, a):
        self.accounts[a] = {"owner": "pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA", "executable": False,
                            "data": ["", "base64"]}

    def __call__(self, method, params):
        self.calls.append(method)
        if method == "getAccountInfo":
            return {"value": self.accounts.get(params[0])}
        raise AssertionError("unexpected rpc " + method)


def holders(pcts, amounts=None, labels=None):
    out = []
    for i, p in enumerate(pcts):
        h = {"address": addr("ta%d" % i), "owner": addr("own%d" % i), "pct": p,
             "uiAmount": (amounts[i] if amounts else p * 1e7), "insider": False}
        out.append(h)
    return out


def sources(gt_count=None, dist=None, jup_count=None, rc_count=None, top=None, known=None, price=0.01,
            mcap=1_000_000.0, age_s=30 * 86400, markets=None, lockers=None, organic=("medium", 50.0),
            dex_price=None, name="Test Coin", symbol="TEST"):
    created = iso(time.time() - age_s) if age_s is not None else None

    def get(url):
        if "rugcheck" in url:
            if rc_count is None and top is None:
                return None
            return {"totalHolders": rc_count, "topHolders": top or [], "knownAccounts": known or {},
                    "markets": markets or [], "lockers": lockers or {}, "price": price,
                    "detectedAt": created, "tokenMeta": {"name": name, "symbol": symbol},
                    "token": {"supply": 1000000000000000, "decimals": 6}}
        if "jup.ag" in url:
            if "search?query=" in url and MINT not in url and POOL not in url:
                q = url.split("query=")[1]
                if q.upper() == "TEST":
                    return [{"id": MINT, "symbol": "TEST", "liquidity": 500000}]
                if q.upper() == "AMBI":
                    return [{"id": MINT, "symbol": "AMBI", "liquidity": 1000},
                            {"id": addr("other"), "symbol": "AMBI", "liquidity": 900}]
                return []
            if jup_count is None:
                return []
            return [{"id": MINT, "symbol": symbol, "name": name, "holderCount": jup_count, "mcap": mcap,
                     "usdPrice": price, "createdAt": created, "organicScore": organic[1],
                     "organicScoreLabel": organic[0]}]
        if "geckoterminal" in url:
            if gt_count is None and dist is None:
                return None
            h = {}
            if gt_count is not None:
                h["count"] = gt_count
            if dist is not None:
                h["distribution_percentage"] = dict(zip(("top_10", "11_20", "21_40", "rest"),
                                                        [str(x) for x in dist], strict=True))
            return {"data": {"attributes": {"name": name, "symbol": symbol, "holders": h}}}
        if "/pairs/solana/" in url:
            return {"pairs": [{"pairAddress": POOL, "baseToken": {"address": MINT, "symbol": symbol},
                               "quoteToken": {"address": scan.WSOL}}]}
        if "dexscreener" in url:
            px = dex_price if dex_price is not None else price
            return {"pairs": [{"pairAddress": POOL, "dexId": "pumpswap", "priceUsd": str(px) if px else None,
                               "baseToken": {"address": MINT, "symbol": symbol, "name": name},
                               "quoteToken": {"address": scan.WSOL},
                               "pairCreatedAt": int((time.time() - age_s) * 1000) if age_s is not None else None,
                               "liquidity": {"usd": 100000}}]}
        return None
    return get


SPREAD_PCTS = [3.1, 2.8, 2.5, 2.2, 2.0, 1.9, 1.7, 1.6, 1.5, 1.4, 1.3, 1.2, 1.1, 1.0, 1.0, 0.9, 0.9, 0.8]
HEAVY_PCTS = [14.0, 9.5, 8.0, 6.5, 5.5, 4.8, 4.2, 3.9, 3.5, 3.1, 2.6, 2.2, 1.9, 1.7, 1.5, 1.3, 1.1, 1.0, 0.9]


class ScanCase(unittest.TestCase):
    def setUp(self):
        self.rpc = FakeRpc()
        self.rpc.add_mint(MINT)

    def run_scan(self, get, addr_=MINT):
        return scan.scan_token(addr_, None, self.rpc, get, use_cache=False)


class TestVerdicts(ScanCase):
    def test_real_crowd(self):
        rep = self.run_scan(sources(12400, (21.5, 8.9, 11.2, 58.4), 12450, 30110, holders(SPREAD_PCTS),
                                    mcap=10_000_000))
        self.assertEqual(rep["verdict"], "real_crowd")
        self.assertIn("REAL CROWD", render.render_report(rep))

    def test_top_heavy(self):
        rep = self.run_scan(sources(1850, (63, 9.5, 10.5, 17), 1842, 6400, holders(HEAVY_PCTS), mcap=500_000))
        self.assertEqual(rep["verdict"], "top_heavy")
        self.assertIn("TOP-HEAVY", render.render_report(rep))

    def test_padded_by_tail_dust(self):
        pcts = [22, 15, 12, 9, 7.5, 6, 5, 4.5, 3.8, 3.2, 0.4, 0.3, 0.2, 0.1, 0.05]
        rep = self.run_scan(sources(9800, (88, 6, 4, 2), 9750, 41000, holders(pcts), mcap=20_000))
        self.assertEqual(rep["verdict"], "padded")
        self.assertIn("HOLDER COUNT LOOKS PADDED", render.render_report(rep))

    def test_padded_by_dust_top_holders(self):
        pcts = [2.0, 1.8, 1.5, 1.2, 1.0, 0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3]
        amounts = [100] * 12  # 100 tokens * $0.01 = $1 each -> dust
        rep = self.run_scan(sources(3000, (30, 10, 10, 50), 3000, 9000, holders(pcts, amounts), price=0.01,
                                    mcap=2_000_000))
        self.assertGreaterEqual(rep["dust_share"], 0.5)
        self.assertEqual(rep["verdict"], "padded")

    def test_pool_excluded_from_ranking(self):
        top = [{"address": POOL_VAULT, "owner": POOL, "pct": 64.0, "uiAmount": 6.4e8, "insider": False}]
        top += holders(SPREAD_PCTS)
        known = {POOL: {"name": "Pump Fun AMM", "type": "AMM"}}
        rep = self.run_scan(sources(5000, (80, 5, 5, 10), 5000, 15000, top, known, mcap=5_000_000))
        self.assertEqual(len(rep["excluded_holders"]), 1)
        self.assertAlmostEqual(rep["top10_real_pct"], sum(SPREAD_PCTS[:10]), places=3)
        self.assertEqual(rep["verdict"], "real_crowd")
        text = render.render_report(rep)
        self.assertIn("Pump Fun AMM", text)
        self.assertIn("not a person, left out", text)

    def test_pool_found_via_markets(self):
        top = [{"address": POOL_VAULT, "owner": POOL, "pct": 40.0, "uiAmount": 4e8}] + holders(SPREAD_PCTS)
        rep = self.run_scan(sources(5000, (60, 10, 10, 20), 5000, 15000, top,
                                    markets=[{"marketType": "raydium", "pubkey": POOL}]))
        self.assertEqual(len(rep["excluded_holders"]), 1)

    def test_locker_and_burn_excluded(self):
        top = [{"address": LOCKER, "owner": LOCKER, "pct": 20.0, "uiAmount": 2e8},
               {"address": addr("burn"), "owner": "1nc1nerator11111111111111111111111111111111", "pct": 5.0,
                "uiAmount": 5e7}] + holders(SPREAD_PCTS)
        rep = self.run_scan(sources(5000, (50, 10, 10, 30), 5000, 15000, top,
                                    known={LOCKER: {"name": "Streamflow Vault", "type": "LOCKER"}}))
        self.assertEqual(len(rep["excluded_holders"]), 2)

    def test_exchange_labelled_and_kept(self):
        top = [{"address": addr("bn"), "owner": "9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM", "pct": 9.0,
                "uiAmount": 9e7}] + holders(SPREAD_PCTS)
        rep = self.run_scan(sources(50000, (30, 10, 10, 50), 50000, 150000, top, mcap=50_000_000))
        self.assertEqual(len(rep["excluded_holders"]), 0)
        self.assertEqual(rep["exchanges"][0]["name"], "Binance")
        self.assertIn("Binance exchange wallet", render.render_report(rep))

    def test_brand_new_not_padded(self):
        pcts = [40, 20, 10, 8, 6, 5, 4, 3, 2, 1]
        rep = self.run_scan(sources(600, (97, 2, 0.8, 0.2), 600, 900, holders(pcts), age_s=600, mcap=5000))
        self.assertTrue(rep["brand_new"])
        self.assertNotEqual(rep["verdict"], "padded")
        self.assertIn("brand-new coins", render.render_report(rep).lower())

    def test_curve_held_dust_not_padded(self):
        top = [{"address": POOL_VAULT, "owner": POOL, "pct": 90.0, "uiAmount": 9e8}]
        top += holders([2, 1.5, 1, 0.5, 0.3, 0.2, 0.1, 0.1, 0.05, 0.05], [100] * 10)
        rep = self.run_scan(sources(160, (99, 0.6, 0.2, 0.1), 160, 500, top,
                                    {POOL: {"name": "Pump Fun AMM", "type": "AMM"}}, price=0.01, mcap=2200,
                                    age_s=30 * 3600))
        self.assertTrue(rep["curve_held"])
        self.assertNotEqual(rep["verdict"], "padded")
        self.assertIn("launch curve hold", render.render_report(rep))

    def test_few_holders(self):
        rep = self.run_scan(sources(30, None, 31, 40, holders([10, 8, 6, 5]), age_s=3 * 86400))
        self.assertEqual(rep["verdict"], "few_holders")

    def test_could_not_check(self):
        rep = self.run_scan(sources())
        self.assertEqual(rep["verdict"], "could_not_check")
        self.assertIn("COULD NOT CHECK", render.render_report(rep))

    def test_sources_disagree(self):
        rep = self.run_scan(sources(900, (44, 12, 14, 30), 3100, 5200, holders(HEAVY_PCTS)))
        self.assertTrue(rep["holder_summary"]["disagree"])
        self.assertIn("sources disagree", render.render_report(rep))

    def test_rugcheck_higher_is_not_disagreement(self):
        hs = scan.holder_summary({"GeckoTerminal": 12400, "Jupiter": 12450, "RugCheck": 30110})
        self.assertFalse(hs["disagree"])
        self.assertEqual(hs["headline"], 12425)

    def test_rugcheck_only_fallback(self):
        hs = scan.holder_summary({"RugCheck": 700})
        self.assertEqual(hs["headline"], 700)
        hs = scan.holder_summary({})
        self.assertIsNone(hs["headline"])

    def test_fallback_to_gecko_distribution(self):
        rep = self.run_scan(sources(5000, (20, 10, 10, 60), 5000, None, None, mcap=5_000_000))
        self.assertEqual(rep["conc_basis"], "GeckoTerminal distribution")
        self.assertEqual(rep["verdict"], "real_crowd")

    def test_hostile_names_sanitized(self):
        rep = self.run_scan(sources(5000, (20, 10, 10, 60), 5000, 15000, holders(SPREAD_PCTS),
                                    name="@evil https://scam.example \u202e", symbol="<b>"))
        text = render.render_report(rep)
        self.assertNotIn("https://", text)
        self.assertNotRegex(text, r"@[A-Za-z]")

    def test_token2022_mint(self):
        self.rpc.add_mint(MINT, program="token2022")
        rep = self.run_scan(sources(5000, (20, 10, 10, 60), 5000, 15000, holders(SPREAD_PCTS)))
        self.assertEqual(rep["program"], "token2022")


class TestInputs(ScanCase):
    def test_pool_address_resolves_to_coin(self):
        self.rpc.add_pool(POOL)
        rep = self.run_scan(sources(5000, (20, 10, 10, 60), 5000, 15000, holders(SPREAD_PCTS)), POOL)
        self.assertEqual(rep["mint"], MINT)
        self.assertEqual(rep["pasted_pair"], POOL)

    def test_wallet_rejected(self):
        w = addr("wallet")
        self.rpc.add_wallet(w)
        with self.assertRaises(scan.NotToken):
            self.run_scan(sources(), w)
        text, secret = check.run(w, self.rpc, sources())
        self.assertIn("wallet", text)
        self.assertFalse(secret)

    def test_ticker(self):
        text, _ = check.run("$TEST", self.rpc, sources(5000, (20, 10, 10, 60), 5000, 15000, holders(SPREAD_PCTS)))
        self.assertIn("Ticker $TEST matched", text)

    def test_ambiguous_ticker(self):
        text, _ = check.run("$AMBI", self.rpc, sources())
        self.assertIn("More than one coin", text)

    def test_link(self):
        p = inputs.parse_input("https://dexscreener.com/solana/" + MINT)
        self.assertEqual(p["kind"], "address")
        self.assertEqual(p["address"], MINT)


class TestDemosAndGuard(unittest.TestCase):
    def test_demo_verdicts(self):
        want = {"spread": "real_crowd", "topheavy": "top_heavy", "dust": "padded"}
        for d, v in want.items():
            self.assertEqual(demos.demo_report(d)["verdict"], v, d)
        self.assertTrue(demos.demo_report("disagree")["holder_summary"]["disagree"])

    def test_demo_aliases(self):
        for word, d in (("demo spread", "spread"), ("demo-topheavy", "topheavy"), ("demo dust", "dust"),
                        ("demo disagree", "disagree")):
            p = inputs.parse_input(word)
            self.assertEqual((p["kind"], p.get("demo")), ("demo", d), word)

    def test_demo_text_label_safe(self):
        for d in demos.DEMO_ORDER:
            text, _ = check.run("demo " + d)
            self.assertIn("DEMO", text)
            self.assertNotIn("http", text)
            self.assertNotRegex(text, r"@[A-Za-z0-9_]")
            self.assertIn("NFA", text)
            self.assertLessEqual(len(text.encode("utf-16-le")) // 2, 4096)

    def test_usage_and_demo_list(self):
        self.assertIn("/holderbreadth", check.run("")[0])
        self.assertIn("demo disagree", check.run("demo")[0])

    def test_secrets_refused(self):
        seed = " ".join(["abandon"] * 11 + ["about"])
        for s in (seed, ",".join(seed.split()), "a3" * 32):
            text, secret = check.run(s)
            self.assertTrue(secret, s[:10])
            self.assertIn("STOP", text)
            self.assertNotIn(s[:20], text)

    def test_public_inputs_ok(self):
        self.assertEqual(inputs.parse_input(MINT)["kind"], "address")
        self.assertEqual(inputs.parse_input("not an address!!")["kind"], "invalid")

    def test_clean_text(self):
        self.assertEqual(scan.clean_text("@bob"), "(at)bob")
        self.assertNotIn("\u200b", scan.clean_text("a\u200bb"))
        self.assertLessEqual(len(scan.clean_text("x" * 200, 10)), 10)

    def test_iso_nanoseconds(self):
        ts = scan._iso_ts("2025-05-10T14:20:56.725196103Z")
        self.assertIsNotNone(ts)
        self.assertIsNone(scan._iso_ts("garbage"))
        self.assertIsNone(scan._iso_ts(None))


if __name__ == "__main__":
    unittest.main()
