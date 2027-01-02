#!/usr/bin/env python3
"""Unit tests for Paired-With Check (offline; network replaced by fakes)."""
import base64
import hashlib
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pairedwith import check, demos, inputs, render, scan  # noqa: E402
from pairedwith.ata import SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM  # noqa: E402
from pairedwith.base58 import encode_base58  # noqa: E402


def addr(tag):
    return encode_base58(hashlib.sha256(("pairedwith-" + tag).encode()).digest())


MINT = addr("mint")
POOL = addr("pool")
POOL2 = addr("pool2")
POOL3 = addr("pool3")
ZEC = addr("zec")
MEME = addr("meme")
STOCK = addr("stock")
USD1 = addr("usd1")
LST = addr("lst")
WALLET = addr("wallet")
SYS = scan.SYSTEM
WSOL, USDC, USDT = scan.WSOL, scan.USDC, scan.USDT


class FakeRpc:
    def __init__(self):
        self.accounts = {}
        self.fail = False

    def add_mint(self, mint, program="spl", decimals=6):
        self.accounts[mint] = {"owner": SPL_TOKEN_PROGRAM if program == "spl" else TOKEN_2022_PROGRAM,
                               "executable": False,
                               "data": {"parsed": {"type": "mint", "info": {"decimals": decimals}},
                                        "program": "spl-token"}}

    def add_wallet(self, a):
        self.accounts[a] = {"owner": SYS, "executable": False, "lamports": 1, "data": ["", "base64"]}

    def add_pool(self, a, program="pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA"):
        self.accounts[a] = {"owner": program, "executable": False, "lamports": 1, "data": ["", "base64"]}

    def add_token_account(self, a):
        self.accounts[a] = {"owner": SPL_TOKEN_PROGRAM, "executable": False,
                            "data": {"parsed": {"type": "account", "info": {"mint": MINT}}, "program": "spl-token"}}

    def __call__(self, method, params):
        if self.fail:
            raise scan.net.RpcError("network error", True)
        if method == "getAccountInfo":
            return {"value": self.accounts.get(params[0])}
        raise AssertionError("unexpected rpc " + method)


def pair(pool, base, quote, liq, dex="pumpswap", labels=None, price=0.0015, qsym="SOL", bsym="TEST",
         base_is_coin=True):
    if base_is_coin:
        b = {"address": base, "symbol": bsym, "name": "Test Coin"}
        q = {"address": quote, "symbol": qsym}
    else:
        b = {"address": base, "symbol": bsym, "name": bsym}
        q = {"address": quote, "symbol": "TEST"}
    p = {"chainId": "solana", "pairAddress": pool, "dexId": dex, "labels": labels or [], "priceUsd": str(price),
         "baseToken": b, "quoteToken": q, "marketCap": 1_000_000}
    if liq is not None:
        p["liquidity"] = {"usd": liq}
    return p


class World:
    """Fake HTTP sources."""

    def __init__(self, pairs=None, gecko=None, rc=None, tokens=None, quotes=None, pair_lookup=None):
        self.pairs = pairs
        self.gecko = gecko
        self.rc = rc or {}
        self.tokens = tokens or {}        # mint -> jupiter token dict
        self.quotes = quotes or {}        # mint -> jupiter swap quote dict
        self.pair_lookup = pair_lookup or {}
        self.urls = []

    def __call__(self, url):
        self.urls.append(url)
        if "/swap/v1/quote" in url:
            m = url.split("inputMint=")[1].split("&")[0]
            return self.quotes.get(m)
        if "/pairs/solana/" in url:
            a = url.rsplit("/", 1)[1]
            p = self.pair_lookup.get(a)
            return {"pairs": [p] if p else []}
        if "rugcheck" in url:
            m = url.split("/tokens/")[1].split("/")[0]
            return self.rc.get(m)
        if "price/v3" in url:
            return {WSOL: {"usdPrice": 100.0}}
        if "tokens/v2/search" in url:
            q = url.split("query=")[1]
            if q in self.tokens:
                return [self.tokens[q]]
            if q == MINT:
                return [{"id": MINT, "symbol": "TEST", "usdPrice": 0.001}]
            if q.upper() == "TEST":
                return [{"id": MINT, "symbol": "TEST", "liquidity": 500000}]
            if q.upper() == "AMBI":
                return [{"id": MINT, "symbol": "AMBI", "liquidity": 1000},
                        {"id": addr("other"), "symbol": "AMBI", "liquidity": 900}]
            return []
        if "geckoterminal" in url:
            return self.gecko
        if "dexscreener" in url:
            m = url.rsplit("/", 1)[1]
            if m == MINT:
                return {"pairs": self.pairs} if self.pairs is not None else None
            t = self.tokens.get(m) or {}
            if t.get("_ds_liq") is not None:
                return {"pairs": [pair(addr("qpool" + m[:4]), m, WSOL, t["_ds_liq"])]}
            return {"pairs": []}
        return None


def jtok(mint, symbol, verified=False, liq=None, holders=None, mcap=None, price=1.0, tags=None, name=None):
    return {"id": mint, "symbol": symbol, "name": name or symbol, "isVerified": verified,
            "tags": tags if tags is not None else (["verified"] if verified else ["unknown"]),
            "liquidity": liq, "holderCount": holders, "mcap": mcap, "usdPrice": price}


def route(*hops):
    plan = []
    for label, i, o in hops:
        plan.append({"swapInfo": {"label": label, "inputMint": i, "outputMint": o}, "percent": 100})
    return {"routePlan": plan}


def rpc_for(mint=MINT):
    r = FakeRpc()
    r.add_mint(mint)
    return r


def run_scan(world, rpc=None, addr_=MINT, hint=None):
    return scan.scan_token(addr_, hint, rpc or rpc_for(), world, use_cache=False)


class TestDemos(unittest.TestCase):
    def test_demo_verdicts(self):
        want = {"sol": "PAIRED WITH SOL / USDC", "usdc": "PAIRED WITH SOL / USDC",
                "major-quote": "PAIRED WITH ANOTHER TOKEN", "risky-quote": "PAIRED WITH A RISKY TOKEN",
                "mixed": "SIDE POOLS USE OTHER TOKENS"}
        for d, w in want.items():
            text, secret = check.run("demo " + d)
            self.assertIn(w, text, d)
            self.assertIn("DEMO", text)
            self.assertFalse(secret)

    def test_demo_aliases(self):
        for a, d in (("demo-sol", "sol"), ("demo majorquote", "major-quote"), ("demo risky", "risky-quote"),
                     ("demo-mixed", "mixed"), ("demo usdc", "usdc")):
            self.assertEqual(inputs.parse_input(a)["demo"], d)

    def test_demo_list_and_unknown(self):
        self.assertIn("demo risky-quote", check.run("demo")[0])
        self.assertIn("demo sol", check.run("demo nope")[0])

    def test_usage(self):
        t = check.run("")[0]
        self.assertIn("/pairedwith", t)
        self.assertIn("Alias: /quotepair", t)

    def test_label_safe(self):
        import re
        for d in demos.DEMO_ORDER:
            t = check.run("demo " + d)[0]
            self.assertNotIn("http", t)
            self.assertIsNone(re.search(r"@[A-Za-z0-9_]", t))
            self.assertIn("NFA", t)
            self.assertLessEqual(len(t.encode("utf-16-le")) // 2, 4096)
            self.assertLess(t.index("Details:"), len(t))


class TestSecrets(unittest.TestCase):
    def test_seed_refused(self):
        seed = " ".join(["abandon"] * 11 + ["about"])
        t, s = check.run(seed)
        self.assertTrue(s)
        self.assertIn("STOP", t)
        self.assertNotIn("abandon", t)

    def test_comma_seed_refused(self):
        seed = ",".join(["abandon"] * 11 + ["about"])
        self.assertTrue(check.run(seed)[1])

    def test_base58_key_refused(self):
        from pairedwith.base58 import encode_base58
        key = encode_base58(bytes(range(64)))
        self.assertTrue(check.run(key)[1])

    def test_hex_key_refused(self):
        self.assertTrue(check.run("a3" * 32)[1])

    def test_base64_plus_slash_in_link_refused(self):
        plus = None
        for i in range(2000):
            cand = base64.b64encode(bytes([(i * 7 + j * 13) % 256 for j in range(64)])).decode()
            if "+" in cand and "/" in cand:
                plus = cand
                break
        self.assertIsNotNone(plus)
        for v in (plus, plus.replace("+", "%2B"), plus.replace("/", "%2F")):
            self.assertTrue(check.run("https://solscan.io/token/" + v)[1], v)

    def test_public_mint_not_secret(self):
        self.assertNotEqual(inputs.parse_input(MINT)["kind"], "secret")
        self.assertNotEqual(inputs.parse_input("https://dexscreener.com/solana/" + MINT)["kind"], "secret")

    def test_invalid(self):
        self.assertIn("not a Solana token address", check.run("not-an-address")[0])
        self.assertIn("not a Solana token address", check.run("https://example.com/claim")[0])


class TestClassification(unittest.TestCase):
    def test_normal_quotes(self):
        for q in (WSOL, USDC, USDT):
            self.assertEqual(scan.classify_quote(q, None), "normal")

    def test_verified_large_is_major(self):
        info = {"answered": True, "verified": True, "liquidity": 5_000_000.0, "mcap": 1.0, "holders": 10}
        self.assertEqual(scan.classify_quote(ZEC, info), "major")

    def test_verified_small_is_risky(self):
        info = {"answered": True, "verified": True, "liquidity": 20_000.0, "mcap": 100_000.0, "holders": 100}
        self.assertEqual(scan.classify_quote(MEME, info), "risky")

    def test_unverified_large_is_risky(self):
        info = {"answered": True, "verified": False, "liquidity": 5_000_000.0, "mcap": 90_000_000.0,
                "holders": 90_000}
        self.assertEqual(scan.classify_quote(MEME, info), "risky")

    def test_rugged_is_risky_even_if_verified(self):
        info = {"answered": True, "verified": True, "rugged": True, "liquidity": 5_000_000.0}
        self.assertEqual(scan.classify_quote(MEME, info), "risky")

    def test_known_major_mint_authority_not_risky(self):
        zec = "A7bdiYdS5GjqGFtxf17ppRHtDKPkkRqbKtR27dxvQXaS"
        self.assertEqual(scan.classify_quote(zec, {"answered": False}), "major")
        self.assertEqual(scan.classify_quote(zec, {"answered": True, "verified": False, "liquidity": 1.0,
                                                   "known_major": True}), "major")

    def test_unanswered_unknown(self):
        self.assertEqual(scan.classify_quote(MEME, None), "unknown")
        self.assertEqual(scan.classify_quote(MEME, {"answered": False}), "unknown")

    def test_big_holder_count_counts_as_large(self):
        info = {"answered": True, "verified": True, "liquidity": 100.0, "mcap": 100.0, "holders": 80_000}
        self.assertEqual(scan.classify_quote(STOCK, info), "major")


class TestScan(unittest.TestCase):
    def test_sol_main(self):
        w = World(pairs=[pair(POOL, MINT, WSOL, 100000), pair(POOL2, MINT, WSOL, 5000)],
                  quotes={MINT: route(("Pump.fun Amm", MINT, WSOL))})
        rep = run_scan(w)
        self.assertEqual(rep["verdict"], "normal")
        t = render.render_report(rep)
        self.assertIn("trades against SOL. Normal.", t)
        self.assertIn("TEST \u2192 SOL (Pump.fun Amm)", t)

    def test_usdc_main(self):
        w = World(pairs=[pair(POOL, MINT, USDC, 100000, qsym="USDC")],
                  quotes={MINT: route(("Raydium CLMM", MINT, USDC), ("Whirlpool", USDC, WSOL))})
        rep = run_scan(w)
        self.assertEqual(rep["verdict"], "normal")
        t = render.render_report(rep)
        self.assertIn("trades against USDC", t)
        self.assertIn("pays USDC first", t)

    def test_major_quote(self):
        w = World(pairs=[pair(POOL, MINT, ZEC, 27000, qsym="ZEC"), pair(POOL2, MINT, WSOL, 2000)],
                  tokens={ZEC: jtok(ZEC, "ZEC", True, 6_000_000, 160_000, 70_000_000, 800)},
                  rc={ZEC: {"rugged": False, "risks": [{"name": "Mint Authority still enabled"}]}},
                  quotes={MINT: route(("Pump.fun Amm", MINT, ZEC), ("Whirlpool", ZEC, WSOL))})
        rep = run_scan(w)
        self.assertEqual(rep["verdict"], "major")
        t = render.render_report(rep)
        self.assertIn("paired with ZEC, a large verified token", t)
        self.assertIn("pays ZEC first, then it is swapped to SOL", t)
        self.assertIn("normal for bridged tokens", t)
        self.assertIn("93%", t)

    def test_risky_quote(self):
        w = World(pairs=[pair(POOL, MINT, MEME, 800, qsym="IFHC ")],
                  tokens={MEME: jtok(MEME, "IFHC", False, 6000, 300, 30000, 0.00003)})
        rep = run_scan(w)
        self.assertEqual(rep["verdict"], "risky")
        t = render.render_report(rep)
        self.assertIn("PAIRED WITH A RISKY TOKEN", t)
        self.assertIn("paired with IFHC,", t)
        self.assertNotIn("IFHC ,", t)
        self.assertIn("you get IFHC first", t)

    def test_trailing_space_symbol_trimmed(self):
        w = World(pairs=[pair(POOL, MINT, MEME, 800, qsym="Fartcoin ")])
        rep = run_scan(w)
        self.assertEqual(rep["main"]["quote_symbol"], "Fartcoin")

    def test_mixed_side_pool(self):
        w = World(pairs=[pair(POOL, MINT, WSOL, 70000), pair(POOL2, MINT, MEME, 18000, qsym="MEME"),
                         pair(POOL3, MINT, WSOL, 12000)],
                  tokens={MEME: jtok(MEME, "MEME", True, 40_000_000, 200_000, 300_000_000, 0.3)})
        rep = run_scan(w)
        self.assertEqual(rep["verdict"], "mixed")
        t = render.render_report(rep)
        self.assertIn("side pools paired with MEME hold 18%", t)

    def test_small_side_pool_not_mixed(self):
        w = World(pairs=[pair(POOL, MINT, WSOL, 95000), pair(POOL2, MINT, MEME, 5000, qsym="MEME")])
        rep = run_scan(w)
        self.assertEqual(rep["verdict"], "normal")
        t = render.render_report(rep)
        self.assertIn("1 other paired token in tiny side pools", t)
        self.assertNotIn("Side pools paired with other tokens", t)

    def test_quote_side_pools_ignored(self):
        w = World(pairs=[pair(POOL, MINT, WSOL, 10000),
                         pair(POOL2, addr("othercoin"), MINT, 900000, base_is_coin=False, bsym="OTHER")])
        rep = run_scan(w)
        self.assertEqual(rep["verdict"], "normal")
        self.assertEqual(rep["main"]["address"], POOL)
        self.assertEqual(rep["quote_side_pools"], 1)
        self.assertIn("Left out: 1 pool", render.render_report(rep))

    def test_only_quote_side_pools(self):
        w = World(pairs=[pair(POOL2, addr("othercoin"), MINT, 900000, base_is_coin=False, bsym="OTHER")])
        rep = run_scan(w)
        self.assertEqual(rep["verdict"], "could_not_check")
        self.assertIn("/paircheck", render.render_report(rep))

    def test_no_pools(self):
        rep = run_scan(World(pairs=[]))
        self.assertEqual(rep["verdict"], "could_not_check")
        self.assertIn("could not find a trading pool", render.render_report(rep))

    def test_gecko_fallback(self):
        g = {"data": [{"attributes": {"address": POOL, "reserve_in_usd": "5000", "base_token_price_usd": "0.012"},  # noqa: S105  # nosec B105 - fake GeckoTerminal price field
                       "relationships": {"base_token": {"data": {"id": "solana_" + MINT}},
                                         "quote_token": {"data": {"id": "solana_" + ZEC}},
                                         "dex": {"data": {"id": "pumpswap"}}}}]}
        w = World(pairs=None, gecko=g, tokens={ZEC: jtok(ZEC, "ZEC", True, 6_000_000, 160_000)})
        rep = run_scan(w)
        self.assertEqual(rep["verdict"], "major")
        self.assertEqual(rep["main"]["quote_symbol"], "ZEC")

    def test_rugcheck_last_resort(self):
        rc = {MINT: {"markets": [{"pubkey": POOL, "mintA": MINT, "mintB": MEME, "marketType": "meteora_damm_v2",
                                  "lp": {"quoteUSD": 500, "baseUSD": 500}}], "tokenMeta": {"symbol": "TEST"}}}
        w = World(pairs=None, gecko=None, rc=rc, tokens={MEME: jtok(MEME, "MEME", False, 1000, 50)})
        rep = run_scan(w)
        self.assertEqual(rep["verdict"], "risky")

    def test_curve_sol(self):
        w = World(pairs=[pair(POOL, MINT, WSOL, None, dex="pumpfun")])
        rep = run_scan(w)
        self.assertEqual(rep["verdict"], "normal")
        self.assertIn("bonding curve, which is paired with SOL", render.render_report(rep))

    def test_curve_other_quote(self):
        w = World(pairs=[pair(POOL, MINT, STOCK, None, dex="pumpfun", qsym="MSTRx")],
                  tokens={STOCK: jtok(STOCK, "MSTRx", True, 1_300_000, 17000, 63_000_000, 65,
                                      tags=["verified", "stocks", "xstocks"])},
                  quotes={MINT: route(("Pump.fun", MINT, STOCK), ("Raydium CLMM", STOCK, WSOL))})
        rep = run_scan(w)
        self.assertEqual(rep["verdict"], "major")
        t = render.render_report(rep)
        self.assertIn("tokenized stock", t)
        self.assertIn("/stock", t)
        self.assertIn("Liquidity unknown", t)

    def test_stable_other_near_peg(self):
        w = World(pairs=[pair(POOL, MINT, USD1, 60000, qsym="USD1")],
                  tokens={USD1: jtok(USD1, "USD1", True, 21_000_000, 37000, 480_000_000, 0.9989,
                                     tags=["stable", "verified"])})
        rep = run_scan(w)
        self.assertEqual(rep["verdict"], "major")
        t = render.render_report(rep)
        self.assertIn("large verified stablecoin", t)
        self.assertIn("close to $1", t)

    def test_fake_stable_off_peg(self):
        w = World(pairs=[pair(POOL, MINT, MEME, 9000, qsym="DUSD")],
                  tokens={MEME: jtok(MEME, "DUSD", False, 28000, 1600, 116000, 0.00018, tags=["unknown"])},
                  rc={MEME: {"rugged": False, "risks": [{"name": "Copycat token"}]}})
        rep = run_scan(w)
        self.assertEqual(rep["verdict"], "risky")
        t = render.render_report(rep)
        self.assertIn("not holding its $1 peg", t)
        self.assertIn("Copycat token", t)

    def test_lst_quote(self):
        w = World(pairs=[pair(POOL, MINT, LST, 500000, qsym="JitoSOL"), pair(POOL2, MINT, WSOL, 150000)],
                  tokens={LST: jtok(LST, "JitoSOL", True, 500_000_000, 180000, 500_000_000, 79,
                                    tags=["verified", "lst"])},
                  quotes={MINT: route(("Whirlpool", MINT, USDC), ("BisonFi", USDC, WSOL))})
        rep = run_scan(w)
        self.assertEqual(rep["verdict"], "major")
        t = render.render_report(rep)
        self.assertIn("liquid staking token", t)
        self.assertIn("/lst", t)
        self.assertIn("pays USDC first", t)
        self.assertIn("Side pools paired with SOL: 1 pool", t)

    def test_quote_lookup_failed_unknown(self):
        w = World(pairs=[pair(POOL, MINT, MEME, 9000, qsym="MYST")])
        orig = w.__call__

        def down(url):
            if MEME in url:
                return None
            return orig(url)
        rep = run_scan(down)
        self.assertEqual(rep["verdict"], "unknown_quote")
        self.assertIn("could not check that token", render.render_report(rep))

    def test_quote_not_listed_anywhere_is_risky(self):
        w = World(pairs=[pair(POOL, MINT, MEME, 9000, qsym="MYST")])
        rep = run_scan(w)
        self.assertEqual(rep["verdict"], "risky")

    def test_rugged_quote(self):
        w = World(pairs=[pair(POOL, MINT, MEME, 9000, qsym="RUG")],
                  tokens={MEME: jtok(MEME, "RUG", True, 9_000_000, 90000)}, rc={MEME: {"rugged": True}})
        rep = run_scan(w)
        self.assertEqual(rep["verdict"], "risky")
        self.assertIn("flagged as rugged", render.render_report(rep))

    def test_route_split_follows_largest(self):
        q = {"routePlan": [
            {"swapInfo": {"label": "Small", "inputMint": MINT, "outputMint": MEME}, "percent": 20},
            {"swapInfo": {"label": "Big", "inputMint": MINT, "outputMint": ZEC}, "percent": 80},
            {"swapInfo": {"label": "Next", "inputMint": ZEC, "outputMint": WSOL}, "percent": 100}]}
        w = World(pairs=[pair(POOL, MINT, ZEC, 9000, qsym="ZEC")],
                  tokens={ZEC: jtok(ZEC, "ZEC", True, 9_000_000, 90000)}, quotes={MINT: q})
        rep = run_scan(w)
        self.assertEqual(rep["route"]["first_out"], ZEC)
        self.assertEqual([h["label"] for h in rep["route"]["hops"]], ["Big", "Next"])

    def test_route_missing(self):
        w = World(pairs=[pair(POOL, MINT, WSOL, 9000)])
        rep = run_scan(w)
        self.assertIsNone(rep["route"])
        self.assertIn("no route found", render.render_report(rep))

    def test_hostile_symbol_sanitized(self):
        w = World(pairs=[pair(POOL, MINT, MEME, 9000, qsym="@evil https://x.y", bsym="@bad")])
        t = render.render_report(run_scan(w))
        self.assertNotIn("@evil", t)
        self.assertNotIn("https://", t)
        self.assertNotIn("@bad", t)

    def test_wallet_rejected(self):
        r = FakeRpc()
        r.add_wallet(WALLET)
        t, _ = check.run(WALLET, r, World())
        self.assertIn("looks like a wallet", t)

    def test_token_account_rejected(self):
        r = FakeRpc()
        r.add_token_account(WALLET)
        t, _ = check.run(WALLET, r, World())
        self.assertIn("token account", t)

    def test_pool_address_input(self):
        r = FakeRpc()
        r.add_pool(POOL)
        r.add_mint(MINT)
        w = World(pairs=[pair(POOL, MINT, WSOL, 10000)], pair_lookup={POOL: pair(POOL, MINT, WSOL, 10000)})
        rep = scan.scan_token(POOL, None, r, w, use_cache=False)
        self.assertEqual(rep["mint"], MINT)
        self.assertIn("You pasted a pool address", render.render_report(rep))

    def test_pasted_quote_side_pool(self):
        r = FakeRpc()
        r.add_pool(POOL2)
        r.add_mint(MINT)
        qp = pair(POOL2, WSOL, MINT, 50, base_is_coin=False, bsym="SOL")
        w = World(pairs=[pair(POOL, MINT, WSOL, 10000), qp], pair_lookup={POOL2: qp})
        rep = scan.scan_token(POOL2, None, r, w, use_cache=False)
        self.assertEqual(rep["mint"], MINT)
        self.assertTrue(rep["pasted_quote_side"])
        self.assertIn("only the paired token", render.render_report(rep))

    def test_ticker(self):
        w = World(pairs=[pair(POOL, MINT, WSOL, 10000)])
        t, _ = check.run("$TEST", rpc_for(), w)
        self.assertIn("Ticker $TEST matched", t)

    def test_ticker_ambiguous(self):
        t, _ = check.run("AMBI", rpc_for(), World(pairs=[]))
        self.assertIn("More than one coin", t)

    def test_ticker_not_found(self):
        t, _ = check.run("ZZZZQ", rpc_for(), World(pairs=[]))
        self.assertIn("couldn't find", t)

    def test_rpc_failure_friendly(self):
        r = rpc_for()
        r.fail = True
        t, _ = check.run(MINT, r, World(pairs=[]))
        self.assertIn("COULD NOT CHECK", t)

    def test_stable_mint_rejected(self):
        r = FakeRpc()
        r.add_mint(USDC)
        t, _ = check.run(USDC, r, World())
        self.assertIn("stablecoin", t)

    def test_link_input(self):
        p = inputs.parse_input("https://pump.fun/coin/" + MINT)
        self.assertEqual(p["kind"], "address")
        self.assertEqual(p["address"], MINT)


if __name__ == "__main__":
    unittest.main(verbosity=1)
