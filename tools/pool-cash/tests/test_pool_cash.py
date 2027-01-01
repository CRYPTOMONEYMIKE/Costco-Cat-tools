#!/usr/bin/env python3
"""Unit tests for Pool Cash Check (offline; network replaced by fakes)."""
import base64
import hashlib
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from poolcash import check, demos, inputs, render, scan  # noqa: E402
from poolcash.ata import SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM  # noqa: E402
from poolcash.base58 import encode_base58  # noqa: E402

SOL = 60.0


def addr(tag):
    return encode_base58(hashlib.sha256(("poolcash-" + tag).encode()).digest())


MINT = addr("mint")
POOL = addr("pool")
POOL2 = addr("pool2")
VAULT_COIN = addr("vaultcoin")
VAULT_QUOTE = addr("vaultquote")
ZEC = addr("zec")
CURVE = addr("curve")
SYS = scan.SYSTEM


def tok_acct(mint, amount, owner, program=SPL_TOKEN_PROGRAM):
    return {"owner": program, "executable": False, "lamports": 2039280,
            "data": {"parsed": {"type": "account", "info": {
                "mint": mint, "owner": owner, "tokenAmount": {"uiAmount": amount, "uiAmountString": str(amount),
                                                              "decimals": 6, "amount": "0"}}},
                     "program": "spl-token"}}


class FakeRpc:
    def __init__(self):
        self.accounts = {}
        self.owned = {}
        self.calls = []
        self.fail_owned = False

    def add_mint(self, mint, program="spl"):
        self.accounts[mint] = {"owner": SPL_TOKEN_PROGRAM if program == "spl" else TOKEN_2022_PROGRAM,
                               "executable": False,
                               "data": {"parsed": {"type": "mint", "info": {"decimals": 6}}, "program": "spl-token"}}

    def add_wallet(self, a):
        self.accounts[a] = {"owner": SYS, "executable": False, "lamports": 1, "data": ["", "base64"]}

    def add_pool(self, a, program="pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA"):
        self.accounts[a] = {"owner": program, "executable": False, "lamports": 1, "data": ["", "base64"]}

    def add_curve(self, a, lamports, size=206):
        self.accounts[a] = {"owner": scan.PUMP_CURVE_PROGRAM, "executable": False, "lamports": lamports,
                            "data": [base64.b64encode(bytes(size)).decode(), "base64"]}

    def add_vault(self, a, mint, amount, owner):
        self.accounts[a] = tok_acct(mint, amount, owner)

    def own(self, pool, entries):
        self.owned[pool] = entries

    def __call__(self, method, params):
        self.calls.append(method)
        if method == "getAccountInfo":
            return {"value": self.accounts.get(params[0])}
        if method == "getTokenAccountsByOwner":
            if self.fail_owned:
                raise scan.net.RpcError("HTTP 429", True, 429)
            prog = params[1]["programId"]
            vals = []
            for a, mint, amount in self.owned.get(params[0], []):
                acc = tok_acct(mint, amount, params[0])
                if acc["owner"] == prog:
                    vals.append({"pubkey": a, "account": acc})
            return {"value": vals}
        if method == "getMultipleAccounts":
            return {"value": [self.accounts.get(a) for a in params[0]]}
        raise AssertionError("unexpected rpc " + method)


def pair(pool, base, quote, liq, dex="pumpswap", labels=None, price=0.0015, qsym="SOL", base_is_coin=True,
         symbol="TEST", name="Test Coin"):
    b = {"address": base, "symbol": symbol if base_is_coin else qsym, "name": name if base_is_coin else qsym}
    q = {"address": quote, "symbol": qsym if base_is_coin else symbol}
    return {"chainId": "solana", "pairAddress": pool, "dexId": dex, "labels": labels or [], "priceUsd": str(price),
            "baseToken": b, "quoteToken": q, "liquidity": {"usd": liq}, "marketCap": 1_000_000}


class World:
    """Fake HTTP sources."""

    def __init__(self, pairs=None, rc=None, jup=None, gecko=None, prices=None, pair_lookup=None):
        self.pairs = pairs
        self.rc = rc
        self.jup = jup
        self.gecko = gecko
        self.prices = prices or {}
        self.pair_lookup = pair_lookup or {}
        self.urls = []

    def __call__(self, url):
        self.urls.append(url)
        if "/pairs/solana/" in url:
            a = url.rsplit("/", 1)[1]
            p = self.pair_lookup.get(a)
            return {"pairs": [p] if p else []}
        if "rugcheck" in url:
            return self.rc
        if "price/v3" in url:
            ids = url.split("ids=")[1].split(",")
            out = {}
            for i in ids:
                if i == scan.WSOL:
                    out[i] = {"usdPrice": SOL}
                elif i in self.prices:
                    out[i] = {"usdPrice": self.prices[i]}
            return out
        if "tokens/v2/search" in url:
            q = url.split("query=")[1]
            if q == MINT:
                return self.jup if self.jup is not None else []
            if q.upper() == "TEST":
                return [{"id": MINT, "symbol": "TEST", "liquidity": 500000}]
            if q.upper() == "AMBI":
                return [{"id": MINT, "symbol": "AMBI", "liquidity": 1000},
                        {"id": addr("other"), "symbol": "AMBI", "liquidity": 900}]
            return []
        if "geckoterminal" in url:
            return self.gecko
        if "dexscreener" in url:
            return {"pairs": self.pairs} if self.pairs is not None else None
        return None


def rc_report(markets=None, total=None, price=0.0015):
    return {"markets": markets or [], "totalMarketLiquidity": total, "price": price,
            "tokenMeta": {"name": "Test Coin", "symbol": "TEST"}}


def healthy_setup(coin_amt=29590845.0, sol_amt=734.9, liq=89572.0, rc_total=110497.0, jup_liq=77374.0,
                  labels=None, dex="pumpswap", quote=None, qsym="SOL"):
    quote = quote or scan.WSOL
    rpc = FakeRpc()
    rpc.add_mint(MINT)
    rpc.add_pool(POOL)
    rpc.own(POOL, [(VAULT_COIN, MINT, coin_amt), (VAULT_QUOTE, quote, sol_amt)])
    world = World(pairs=[pair(POOL, MINT, quote, liq, dex=dex, labels=labels, qsym=qsym)],
                  rc=rc_report(total=rc_total),
                  jup=[{"id": MINT, "symbol": "TEST", "name": "Test Coin", "liquidity": jup_liq, "mcap": 1_500_000,
                        "usdPrice": 0.0015}],
                  prices={ZEC: 500.0})
    return rpc, world


def run(rpc, world, a=MINT):
    return scan.scan_token(a, None, rpc, world, use_cache=False)


class TestVerdicts(unittest.TestCase):
    def test_real_cash(self):
        rpc, w = healthy_setup()
        rep = run(rpc, w)
        self.assertEqual(rep["verdict"], "real_cash")
        self.assertAlmostEqual(rep["main"]["quote_usd"], 734.9 * SOL, places=3)
        self.assertAlmostEqual(rep["cash_share"], 44094 / (44094 + 29590845 * 0.0015), places=3)
        text = render.render_report(rep)
        self.assertIn("REAL CASH IN THE POOL", text)
        self.assertIn("$44.1K of real SOL", text)
        self.assertIn("$89.6K liquidity number", text)

    def test_thin(self):
        rpc, w = healthy_setup(sol_amt=52.0, coin_amt=2_200_000, liq=6420, rc_total=6500, jup_liq=3300)
        rep = run(rpc, w)
        self.assertEqual(rep["verdict"], "thin")
        self.assertIn("THIN CASH", render.render_report(rep))

    def test_drained(self):
        rpc, w = healthy_setup(sol_amt=0.42, coin_amt=20000, liq=56, rc_total=55, jup_liq=30)
        rep = run(rpc, w)
        self.assertEqual(rep["verdict"], "no_cash")
        self.assertIn("ALMOST NO CASH", render.render_report(rep))

    def test_empty_vaults(self):
        rpc, w = healthy_setup(sol_amt=0.0, coin_amt=0.0, liq=0, rc_total=0, jup_liq=0)
        rep = run(rpc, w)
        self.assertEqual(rep["verdict"], "no_cash")

    def test_low_cash_share_constant_product(self):
        # $12k of SOL but the coin side is worth $100k: most "liquidity" is the coin.
        rpc, w = healthy_setup(sol_amt=200.0, coin_amt=66_000_000, liq=112000, rc_total=112000, jup_liq=60000)
        rep = run(rpc, w)
        self.assertLess(rep["cash_share"], 0.30)
        self.assertEqual(rep["verdict"], "thin")
        self.assertIn("is cash; the rest is the coin itself", render.render_report(rep))

    def test_low_cash_share_ok_for_concentrated(self):
        rpc, w = healthy_setup(sol_amt=200.0, coin_amt=66_000_000, liq=112000, rc_total=112000, jup_liq=60000,
                               labels=["CLMM"], dex="raydium")
        rep = run(rpc, w)
        self.assertTrue(rep["main"]["concentrated"])
        self.assertEqual(rep["verdict"], "real_cash")
        self.assertIn("Concentrated pool", render.render_report(rep))

    def test_dlmm_pro_label_is_concentrated(self):
        self.assertTrue(scan.is_concentrated("meteora", ["DLMM PRO"]))
        self.assertTrue(scan.is_concentrated("orca", ["wp"]))
        self.assertFalse(scan.is_concentrated("raydium", ["CPMM"]))
        self.assertFalse(scan.is_concentrated("pumpswap", []))

    def test_site_mismatch(self):
        rpc, w = healthy_setup(sol_amt=0, coin_amt=0)
        rpc.owned[POOL] = [(VAULT_COIN, MINT, 4579580.97), (VAULT_QUOTE, scan.USDC, 1267157.689),
                           (addr("fee"), scan.USDC, 0.01)]
        w.pairs = [pair(POOL, MINT, scan.USDC, 1734576.0, dex="raydium", labels=["CLMM"], price=0.1017, qsym="USDC")]
        w.rc = rc_report(total=15404.0)
        rep = run(rpc, w)
        self.assertEqual(rep["verdict"], "thin")
        self.assertEqual(rep.get("thin_reason"), "site")
        self.assertAlmostEqual(rep["main"]["quote_amount"], 1267157.699, places=3)
        text = render.render_report(rep)
        self.assertIn("LIQUIDITY NUMBERS DON'T MATCH", text)
        self.assertIn("RugCheck says $15.4K", text)
        self.assertIn("too low", text)

    def test_quote_other(self):
        rpc, w = healthy_setup(sol_amt=38.6, coin_amt=3_781_333, liq=24972, rc_total=26785, jup_liq=12336,
                               quote=ZEC, qsym="ZEC")
        rep = run(rpc, w)
        self.assertEqual(rep["main"]["quote_symbol"], "ZEC")
        self.assertAlmostEqual(rep["main"]["quote_usd"], 19300.0, places=3)
        self.assertEqual(rep["verdict"], "real_cash")
        self.assertIn("paired with ZEC, not SOL or USDC", render.render_report(rep))

    def test_unpriced_quote_is_not_green(self):
        other = addr("unknownquote")
        rpc, w = healthy_setup(sol_amt=1000.0, quote=other, qsym="XYZ")
        rep = run(rpc, w)
        self.assertEqual(rep["verdict"], "could_not_check")
        self.assertIn("COULD NOT CHECK", render.render_report(rep))

    def test_cash_vs_mcap(self):
        rpc, w = healthy_setup()
        rep = run(rpc, w)
        self.assertAlmostEqual(rep["cash_vs_mcap"], 734.9 * SOL / 1_500_000, places=6)
        self.assertIn("of the market cap", render.render_report(rep))


class TestVaultSources(unittest.TestCase):
    def test_cpmm_vaults_from_rugcheck(self):
        rpc, w = healthy_setup(dex="raydium", labels=["CPMM"])
        rpc.owned[POOL] = []   # CPMM vaults are owned by a pool authority
        rpc.add_vault(VAULT_COIN, MINT, 29590845.0, addr("authority"))
        rpc.add_vault(VAULT_QUOTE, scan.WSOL, 734.9, addr("authority"))
        w.rc = rc_report(markets=[{"pubkey": POOL, "marketType": "raydium_cpmm", "mintA": scan.WSOL, "mintB": MINT,
                                   "liquidityA": VAULT_QUOTE, "liquidityB": VAULT_COIN}], total=110497.0)
        rep = run(rpc, w)
        self.assertEqual(rep["main"]["how"], "rugcheck")
        self.assertEqual(rep["verdict"], "real_cash")
        self.assertIn("vaults listed by RugCheck", render.render_report(rep))

    def test_vaults_unreadable(self):
        rpc, w = healthy_setup()
        rpc.owned[POOL] = []
        rpc.fail_owned = True
        rep = run(rpc, w)
        self.assertEqual(rep["verdict"], "could_not_check")
        text = render.render_report(rep)
        self.assertIn("COULD NOT CHECK", text)
        self.assertNotIn("\U0001F7E2", text)

    def test_extra_tiny_accounts_summed_by_mint(self):
        rpc, w = healthy_setup()
        rpc.owned[POOL].append((addr("fee2"), scan.WSOL, 0.01))
        rep = run(rpc, w)
        self.assertAlmostEqual(rep["main"]["quote_amount"], 734.91, places=6)

    def test_token2022_vaults(self):
        rpc, w = healthy_setup()
        rpc.add_mint(MINT, "token2022")
        rep = run(rpc, w)
        self.assertEqual(rep["verdict"], "real_cash")
        self.assertIn("getTokenAccountsByOwner", rpc.calls)


class TestPools(unittest.TestCase):
    def test_main_pool_is_largest_base_pool(self):
        rpc, w = healthy_setup()
        rpc.add_pool(POOL2)
        rpc.own(POOL2, [(addr("v2c"), MINT, 100.0), (addr("v2q"), scan.WSOL, 1.0)])
        w.pairs.append(pair(POOL2, MINT, scan.WSOL, 100.0))
        # a pool where the coin is only the quote token, with huge liquidity, must not be picked
        big = addr("quotepool")
        w.pairs.append(pair(big, scan.WSOL, MINT, 9_000_000.0, base_is_coin=False))
        rep = run(rpc, w)
        self.assertEqual(rep["main"]["address"], POOL)
        self.assertEqual(rep["pool_count"], 3)

    def test_side_pools_cash_line(self):
        rpc, w = healthy_setup()
        rpc.add_pool(POOL2)
        rpc.own(POOL2, [(addr("v2c"), MINT, 100000.0), (addr("v2q"), scan.WSOL, 10.0)])
        w.pairs.append(pair(POOL2, MINT, scan.WSOL, 1000.0))
        rep = run(rpc, w)
        self.assertAlmostEqual(rep["all_quote_usd"], (734.9 + 10.0) * SOL, places=3)
        self.assertIn("Cash across all 2 pools", render.render_report(rep))

    def test_gecko_fallback_when_no_dexscreener(self):
        rpc, w = healthy_setup()
        w.pairs = None
        w.gecko = {"data": [{"attributes": {"address": POOL, "reserve_in_usd": "89572",
                                            "base_token_price_usd": "0.0015"},  # noqa: S105  # nosec B105 - fake GeckoTerminal price field
                             "relationships": {"base_token": {"data": {"id": "solana_" + MINT}},
                                               "quote_token": {"data": {"id": "solana_" + scan.WSOL}},
                                               "dex": {"data": {"id": "pumpswap"}}}}]}
        rep = run(rpc, w)
        self.assertEqual(rep["main"]["address"], POOL)
        self.assertEqual(rep["verdict"], "real_cash")

    def test_rugcheck_fallback_pools(self):
        rpc, w = healthy_setup()
        w.pairs = None
        w.gecko = None
        rpc.owned[POOL] = []
        rpc.add_vault(VAULT_COIN, MINT, 29590845.0, addr("authority"))
        rpc.add_vault(VAULT_QUOTE, scan.WSOL, 734.9, addr("authority"))
        w.rc = rc_report(markets=[{"pubkey": POOL, "marketType": "raydium", "mintA": MINT, "mintB": scan.WSOL,
                                   "liquidityA": VAULT_COIN, "liquidityB": VAULT_QUOTE,
                                   "lp": {"quoteUSD": 44094.0, "baseUSD": 44386.0}}], total=90000.0)
        rep = run(rpc, w)
        self.assertEqual(rep["main"]["address"], POOL)
        self.assertEqual(rep["verdict"], "real_cash")

    def test_no_pool_could_not_check(self):
        rpc, w = healthy_setup()
        w.pairs = []
        w.gecko = {"data": []}
        w.rc = rc_report()
        rep = run(rpc, w)
        self.assertEqual(rep["verdict"], "could_not_check")
        self.assertIn("could not find a trading pool", render.render_report(rep))

    def test_pasted_pool_address(self):
        rpc, w = healthy_setup()
        rpc.add_pool(POOL)
        w.pair_lookup[POOL] = pair(POOL, MINT, scan.WSOL, 89572.0)
        rep = scan.scan_token(POOL, None, rpc, w, use_cache=False)
        self.assertEqual(rep["mint"], MINT)
        self.assertEqual(rep["pasted_pair"], POOL)
        self.assertIn("You pasted a pool address", render.render_report(rep))


class TestCurve(unittest.TestCase):
    def curve_world(self):
        rpc = FakeRpc()
        rpc.add_mint(MINT)
        w = World(pairs=[pair(CURVE, MINT, scan.WSOL, 1500.0, dex="pumpfun")], rc=rc_report(total=1500.0), jup=[])
        return rpc, w

    def test_curve_with_sol(self):
        rpc, w = self.curve_world()
        rent = (128 + 206) * 6960
        rpc.add_curve(CURVE, rent + 12_400_000_000)
        rep = run(rpc, w)
        self.assertEqual(rep["verdict"], "curve")
        self.assertAlmostEqual(rep["main"]["quote_amount"], 12.4, places=6)
        text = render.render_report(rep)
        self.assertIn("STILL ON THE BONDING CURVE", text)
        self.assertIn("12.40 SOL", text)
        self.assertIn("/gradcheck", text)

    def test_curve_without_readable_sol(self):
        rpc, w = self.curve_world()
        rep = run(rpc, w)
        self.assertEqual(rep["verdict"], "curve")
        self.assertNotIn("curve account holds", render.render_report(rep))

    def test_graduated_prefers_amm(self):
        rpc, w = healthy_setup()
        w.pairs.append(pair(CURVE, MINT, scan.WSOL, 0.0, dex="pumpfun"))
        rep = run(rpc, w)
        self.assertEqual(rep["main"]["address"], POOL)
        self.assertEqual(rep["verdict"], "real_cash")


class TestInputs(unittest.TestCase):
    def test_wallet_rejected(self):
        rpc, w = healthy_setup()
        wal = addr("wallet")
        rpc.add_wallet(wal)
        text, _ = check.run(wal, rpc, w)
        self.assertIn("looks like a wallet", text)

    def test_ticker(self):
        rpc, w = healthy_setup()
        text, _ = check.run("$TEST", rpc, w)
        self.assertIn("REAL CASH IN THE POOL", text)
        self.assertIn("Ticker $TEST", text)

    def test_ambiguous_ticker(self):
        rpc, w = healthy_setup()
        text, _ = check.run("$AMBI", rpc, w)
        self.assertIn("More than one coin", text)

    def test_unknown_ticker(self):
        rpc, w = healthy_setup()
        text, _ = check.run("$NOPE", rpc, w)
        self.assertIn("couldn't find a coin", text)

    def test_links(self):
        for link in ("https://dexscreener.com/solana/" + MINT, "https://solscan.io/token/" + MINT,
                     "https://pump.fun/coin/" + MINT, "https://birdeye.so/token/" + MINT):
            p = inputs.parse_input(link)
            self.assertEqual(p["kind"], "address", link)
            self.assertEqual(p["address"], MINT)

    def test_invalid(self):
        text, _ = check.run("not-an-address")
        self.assertIn("not a Solana token address", text)
        self.assertIn("/poolcash", text)

    def test_stable_rejected(self):
        rpc, w = healthy_setup()
        rpc.add_mint(scan.USDC)
        text, _ = check.run(scan.USDC, rpc, w)
        self.assertIn("stablecoin", text)


class TestDemosAndGuard(unittest.TestCase):
    def test_demo_verdicts(self):
        want = {"healthy": "real_cash", "thin": "thin", "drained": "no_cash", "site-mismatch": "thin",
                "curve": "curve", "quote-other": "real_cash"}
        for d, v in want.items():
            self.assertEqual(demos.demo_report(d)["verdict"], v, d)

    def test_demo_aliases(self):
        for word, d in (("demo healthy", "healthy"), ("demo-thin", "thin"), ("demo site-mismatch", "site-mismatch"),
                        ("demo curve", "curve"), ("demo quote-other", "quote-other"), ("demo drained", "drained")):
            p = inputs.parse_input(word)
            self.assertEqual((p["kind"], p.get("demo")), ("demo", d), word)

    def test_demo_text_label_safe(self):
        for d in demos.DEMO_ORDER:
            text, secret = check.run("demo " + d)
            self.assertFalse(secret)
            self.assertIn("DEMO", text)
            self.assertNotIn("http", text)
            self.assertNotRegex(text, r"@[A-Za-z0-9_]")
            self.assertIn("NFA", text)
            self.assertLess(len(text.encode("utf-16-le")) // 2, 4096)
            self.assertLess(text.index("Details:"), len(text))

    def test_usage_and_demo_list(self):
        self.assertIn("/poolcash demo healthy", check.run("")[0])
        self.assertIn("Alias: /cashinside", check.run("help")[0])
        self.assertIn("demo curve", check.run("demo")[0])

    def test_secrets_refused(self):
        seed = " ".join(["abandon"] * 11 + ["about"])
        kp = base64.b64encode(bytes(range(64))).decode()
        for s in (seed, ",".join(seed.split()), kp, "a3" * 32, "https://solscan.io/account/" + kp):
            text, secret = check.run(s)
            self.assertTrue(secret, s[:12])
            self.assertIn("STOP", text)
            self.assertNotIn(s[:20], text)

    def test_public_inputs_ok(self):
        self.assertNotEqual(inputs.parse_input(MINT)["kind"], "secret")
        self.assertNotEqual(inputs.parse_input("https://solscan.io/token/" + MINT)["kind"], "secret")

    def test_clean_text(self):
        self.assertEqual(scan.clean_text("@evil https://x.com"), "(at)evil hxxps://x.com")
        self.assertNotIn("\u200b", scan.clean_text("a\u200bb"))

    def test_hostile_names_sanitized(self):
        rpc, w = healthy_setup()
        w.pairs[0]["baseToken"]["name"] = "@scam https://evil.example"
        rep = run(rpc, w)
        text = render.render_report(rep)
        self.assertNotIn("@scam", text)
        self.assertNotIn("https://evil", text)

    def test_network_error_friendly(self):
        def bad_rpc(method, params):
            raise scan.net.RpcError("HTTP 429", True, 429)
        text, _ = check.run(MINT, bad_rpc, World())
        self.assertIn("COULD NOT CHECK", text)


if __name__ == "__main__":
    unittest.main()
