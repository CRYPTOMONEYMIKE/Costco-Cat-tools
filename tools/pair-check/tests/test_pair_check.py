#!/usr/bin/env python3
"""Unit tests for Real Pool / Side-Pool Check (offline; network replaced by fakes)."""
import base64
import hashlib
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from paircheck import check, demos, inputs, render, scan  # noqa: E402

ALPH = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def b58(b):
    n = int.from_bytes(b, "big")
    s = ""
    while n:
        n, r = divmod(n, 58)
        s = ALPH[r] + s
    return s


def addr(tag):
    return b58(hashlib.sha256(("pair-" + tag).encode()).digest())


MINT = addr("mint")
MAIN = addr("main")
SIDE = addr("side")
THIN = addr("thin")
QUOTEPOOL = addr("quotepool")
OTHER = addr("other")
WALLET = addr("wallet")
USDC = scan.USDC
WSOL = scan.WSOL


def dex_pair(pair, base, quote, base_sym, quote_sym, price, native, liq, vol, tx=20, base_amt=None, quote_amt=None, dex="pumpswap"):
    liq_obj = {"usd": liq}
    if base_amt is not None:
        liq_obj["base"] = base_amt
    if quote_amt is not None:
        liq_obj["quote"] = quote_amt
    return {
        "chainId": "solana", "dexId": dex, "pairAddress": pair,
        "baseToken": {"address": base, "symbol": base_sym},
        "quoteToken": {"address": quote, "symbol": quote_sym},
        "priceUsd": None if price is None else str(price),
        "priceNative": None if native is None else str(native),
        "liquidity": liq_obj,
        "volume": {"h24": vol, "h6": vol / 4},
        "txns": {"h24": {"buys": tx, "sells": tx}, "h6": {"buys": tx // 2, "sells": tx // 2}},
    }


class FakeNet:
    def __init__(self, kind="mint", pairs=None, pair_lookup=None, gecko=None, owner=None):
        self.kind = kind
        self.pairs = pairs or []
        self.pair_lookup = pair_lookup or {}
        self.gecko = gecko
        self.owner = owner
        self.urls = []

    def rpc(self, method, params):
        if method != "getAccountInfo":
            raise AssertionError(method)
        if self.kind == "mint":
            return {"value": {"owner": "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
                              "data": {"parsed": {"type": "mint", "info": {}}}}}
        if self.kind == "wallet":
            return {"value": {"owner": "11111111111111111111111111111111", "data": ["", "base64"]}}
        if self.kind == "pool":
            return {"value": {"owner": "pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA", "data": ["", "base64"]}}
        if self.kind == "program":
            return {"value": {"owner": self.owner or "dPro1D5wiqnGMH8vMDG23jh35btTHoWdyqXjqkqxe8n", "data": ["", "base64"]}}
        return {"value": None}

    def get(self, url):
        self.urls.append(url)
        if "/latest/dex/pairs/solana/" in url:
            pair = url.rsplit("/", 1)[-1]
            hit = self.pair_lookup.get(pair)
            if hit is None:
                return {"pairs": []}
            return {"pairs": [hit]}
        if "/latest/dex/tokens/" in url:
            mint = url.rsplit("/", 1)[-1]
            if isinstance(self.pairs, dict):
                return {"pairs": self.pairs.get(mint, [])}
            return {"pairs": self.pairs}
        if "geckoterminal" in url:
            if self.gecko is None:
                return {"data": []}
            if isinstance(self.gecko, dict) and "data" not in self.gecko:
                mint = url.split("/tokens/")[1].split("/")[0]
                return {"data": self.gecko.get(mint, [])}
            return self.gecko
        return None


def run_scan(fake, addr_, hint=None):
    return scan.scan_token(addr_, hint, fake.rpc, fake.get, use_cache=False)


class InputTests(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(inputs.parse_input("")["kind"], "empty")
        self.assertEqual(inputs.parse_input("help")["kind"], "empty")

    def test_mint(self):
        p = inputs.parse_input(MINT)
        self.assertEqual(p["kind"], "address")
        self.assertEqual(p["address"], MINT)

    def test_dex_link(self):
        p = inputs.parse_input("https://dexscreener.com/solana/" + MAIN)
        self.assertEqual(p["kind"], "address")
        self.assertEqual(p["hint"], "dexpair")

    def test_solscan(self):
        p = inputs.parse_input("https://solscan.io/token/" + MINT)
        self.assertEqual(p["address"], MINT)

    def test_demos(self):
        self.assertEqual(inputs.parse_input("demo")["kind"], "demo_list")
        for name in ("single", "multi", "quote-side", "pair-link-sidepool"):
            p = inputs.parse_input("demo " + name)
            self.assertEqual(p["kind"], "demo", name)
            self.assertEqual(p["demo"], name)

    def test_secret_seed(self):
        seed = " ".join(["abandon"] * 11 + ["about"])
        self.assertEqual(inputs.parse_input(seed)["kind"], "secret")

    def test_secret_base64_in_link(self):
        raw = base64.b64encode(bytes(range(64))).decode()
        self.assertIn("+", raw + "/")  # alphabet may include + or /
        text = "https://solscan.io/account/" + raw
        # If this particular encoding has no + or /, still a long key; guard should catch key-like blobs or link check.
        kind = inputs.parse_input(text)["kind"]
        self.assertIn(kind, ("secret", "invalid"))

    def test_plus_slash_base64_link(self):
        blob = None
        for i in range(200):
            cand = base64.b64encode(hashlib.sha512(str(i).encode()).digest() + hashlib.sha512(b"x" + str(i).encode()).digest()).decode()
            if "+" in cand and "/" in cand and len(cand) >= 86:
                blob = cand
                break
        self.assertIsNotNone(blob)
        self.assertEqual(inputs.parse_input("https://solscan.io/account/" + blob)["kind"], "secret")


class ScanTests(unittest.TestCase):
    def test_single_pool(self):
        fake = FakeNet(pairs=[
            dex_pair(MAIN, MINT, WSOL, "SOLO", "SOL", 0.002, 0.00003, 40000, 100000, base_amt=100, quote_amt=330),
        ])
        rep = run_scan(fake, MINT)
        self.assertEqual(rep["verdict"], "single")
        self.assertEqual(rep["main"]["pair"], MAIN)

    def test_dust_side_stays_single(self):
        fake = FakeNet(pairs=[
            dex_pair(MAIN, MINT, WSOL, "SOLO", "SOL", 0.002, 0.00003, 40000, 100000, base_amt=1, quote_amt=330),
            dex_pair(THIN, MINT, WSOL, "SOLO", "SOL", 0.006, 0.00009, 40, 10, tx=2, base_amt=1, quote_amt=0.3, dex="meteora"),
        ])
        rep = run_scan(fake, MINT)
        self.assertEqual(rep["verdict"], "single")

    def test_several_healthy_pools(self):
        fake = FakeNet(pairs=[
            dex_pair(MAIN, MINT, WSOL, "MANY", "SOL", 0.12, 0.002, 800000, 400000, base_amt=1, quote_amt=6600),
            dex_pair(SIDE, MINT, WSOL, "MANY", "SOL", 0.121, 0.00202, 180000, 90000, base_amt=1, quote_amt=1500, dex="orca"),
        ])
        rep = run_scan(fake, MINT)
        self.assertEqual(rep["verdict"], "several")

    def test_quote_side_listed(self):
        fake = FakeNet(pairs=[
            dex_pair(MAIN, MINT, WSOL, "HELPY", "SOL", 0.0015, 0.000025, 90000, 1000000, base_amt=1, quote_amt=750),
            dex_pair(QUOTEPOOL, OTHER, MINT, "OTHER", "HELPY", 0.000006, 0.004, 3700, 80000, base_amt=1, quote_amt=1),
        ])
        rep = run_scan(fake, MINT)
        self.assertEqual(rep["quote_count"], 1)
        self.assertIn(rep["verdict"], ("several", "single"))
        self.assertEqual(rep["quote_pools"][0]["role"], "quote")

    def test_pasted_side_pool(self):
        side = dex_pair(SIDE, MINT, WSOL, "LINKY", "SOL", 0.006, 0.0001, 180, 90, tx=4, base_amt=1, quote_amt=1, dex="meteora")
        fake = FakeNet(kind="pool", pairs=[
            dex_pair(MAIN, MINT, WSOL, "LINKY", "SOL", 0.004, 0.00007, 55000, 300000, base_amt=1, quote_amt=450),
            side,
        ], pair_lookup={SIDE: side})
        rep = run_scan(fake, SIDE)
        self.assertEqual(rep["verdict"], "bad_link")
        self.assertEqual(rep["pasted"]["kind"], "side")
        text = render.render_report(rep)
        self.assertIn("LINK POINTS AT A SIDE OR QUOTE POOL", text)
        self.assertNotIn("http", text)

    def test_dlmm_program_pool_resolves(self):
        side = dex_pair(SIDE, MINT, USDC, "HELP", "USDC", 0.0015, 0.0015, 3000, 20000, base_amt=1, quote_amt=1500, dex="meteora")
        fake = FakeNet(kind="program", pairs=[
            dex_pair(MAIN, MINT, WSOL, "HELP", "SOL", 0.0015, 0.000025, 80000, 300000, base_amt=1, quote_amt=660),
            side,
        ], pair_lookup={SIDE: side})
        rep = run_scan(fake, SIDE)
        self.assertEqual(rep["mint"], MINT)
        self.assertEqual(rep["pasted"]["kind"], "side")
        self.assertEqual(rep["verdict"], "bad_link")

    def test_pasted_main_pool(self):
        main = dex_pair(MAIN, MINT, WSOL, "SOLO", "SOL", 0.002, 0.00003, 40000, 100000, base_amt=1, quote_amt=330)
        fake = FakeNet(kind="pool", pairs=[main], pair_lookup={MAIN: main})
        rep = run_scan(fake, MAIN)
        self.assertEqual(rep["pasted"]["kind"], "main")
        self.assertEqual(rep["verdict"], "single")

    def test_price_gap_on_deep_side_pool(self):
        fake = FakeNet(pairs=[
            dex_pair(MAIN, MINT, WSOL, "GAP", "SOL", 0.001, 0.000016, 50000, 100000, base_amt=1, quote_amt=410),
            dex_pair(SIDE, MINT, WSOL, "GAP", "SOL", 0.002, 0.000033, 20000, 30000, base_amt=1, quote_amt=160, dex="meteora"),
        ])
        rep = run_scan(fake, MINT)
        self.assertEqual(rep["verdict"], "bad_link")
        self.assertIn("price_gap", rep["reasons"])

    def test_thin_price_gap_not_red(self):
        fake = FakeNet(pairs=[
            dex_pair(MAIN, MINT, WSOL, "GAP", "SOL", 0.001, 0.000016, 50000, 100000, base_amt=1, quote_amt=410),
            dex_pair(THIN, MINT, WSOL, "GAP", "SOL", 0.004, 0.000066, 20, 8000, base_amt=1, quote_amt=0.1, dex="meteora"),
        ])
        rep = run_scan(fake, MINT)
        self.assertNotEqual(rep["verdict"], "bad_link")

    def test_gecko_corrects_bad_dex_price(self):
        odd = dex_pair(SIDE, MINT, WSOL, "HELP", "SOL", 0.00000063, 0.0000000106, 15000, 400000, base_amt=1600000, quote_amt=250, dex="meteora")
        gecko = {"data": [{
            "attributes": {"address": SIDE, "name": "HELP / SOL", "base_token_price_usd": "0.00" + "155",
                           "quote_token_price_usd": "6" + "0", "reserve_in_usd": "15000",
                           "volume_usd": {"h24": "400000"}, "transactions": {"h24": {"buys": 10, "sells": 10}}},
            "relationships": {
                "base_token": {"data": {"id": "solana_" + MINT}},
                "quote_token": {"data": {"id": "solana_" + WSOL}},
                "dex": {"data": {"id": "meteora"}},
            },
        }]}
        fake = FakeNet(pairs=[
            dex_pair(MAIN, MINT, WSOL, "HELP", "SOL", 0.00155, 0.000026, 90000, 1000000, base_amt=1, quote_amt=750),
            odd,
        ], gecko=gecko)
        rep = run_scan(fake, MINT)
        side = next(p for p in rep["base_pools"] if p["pair"] == SIDE)
        self.assertTrue(side.get("price_fixed"))
        self.assertLess(side["gap"], 0.05)
        self.assertNotIn("price_gap", rep["reasons"])

    def test_wallet_rejected(self):
        fake = FakeNet(kind="wallet")
        with self.assertRaises(scan.NotToken):
            run_scan(fake, WALLET)

    def test_quote_price_derived(self):
        px = scan.coin_price_usd(0.000006917, 0.004355, False)
        self.assertAlmostEqual(px, 0.000006917 / 0.004355, places=8)


class RenderTests(unittest.TestCase):
    def test_demos_render(self):
        wants = {
            "single": "ONE CLEAR MAIN POOL",
            "multi": "SEVERAL POOLS",
            "quote-side": "SEVERAL POOLS",
            "pair-link-sidepool": "LINK POINTS AT A SIDE OR QUOTE POOL",
        }
        for name, want in wants.items():
            text = render.render_report(demos.demo_report(name), demo=True)
            self.assertIn(want, text)
            self.assertIn("NFA", text)
            self.assertNotIn("http", text)
            self.assertNotRegex(text, r"@[A-Za-z0-9_]")
            self.assertLessEqual(len(text.encode("utf-16-le")) // 2, 4096)

    def test_usage_and_secret(self):
        self.assertIn("/paircheck", render.usage())
        self.assertIn("/sidepools", render.usage())
        text, secret = check.run("abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about")
        self.assertTrue(secret)
        self.assertIn("STOP", text)

    def test_demo_command(self):
        text, secret = check.run("demo single")
        self.assertFalse(secret)
        self.assertIn("ONE CLEAR MAIN POOL", text)


if __name__ == "__main__":
    unittest.main()
