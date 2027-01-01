"""Unit tests for the Launch Radar Python port (incl. parity with the web TypeScript v2)."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

import parity_cases  # noqa: E402
from lradar import demos, dexscreener as DX, inputs, render, secret_guard, web_secrets  # noqa: E402

USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
JUP = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"
PHRASE = "abandon ability able about above absent absorb abstract absurd abuse access accident"
B58_KEY = "5HueCGU8rMjxEXxiPuD5BDku4MkFqeZyd4dZ1jvhTVqvbTLvyTJ"
NOW = 1798200000000


class Parity(unittest.TestCase):
    def test_parity_with_web_typescript(self):
        self.assertEqual(parity_cases.main(), 0)


class WebBehaviour(unittest.TestCase):
    def test_demo_scores(self):
        self.assertEqual(demos.demo_card("healthy", NOW)["score"], 98)
        self.assertEqual(demos.demo_card("thin", NOW)["verdict"], "CAUTION")
        self.assertEqual(demos.demo_card("high", NOW)["verdict"], "HIGH RISK")
        self.assertEqual(demos.demo_card("high", NOW)["score"], 14)

    def test_web_secret_guard(self):
        self.assertTrue(web_secrets.looks_like_wallet_secret(PHRASE))
        self.assertFalse(web_secrets.looks_like_wallet_secret(JUP))
        self.assertFalse(web_secrets.looks_like_wallet_secret(USDC))

    def test_demo_mint_no_network(self):
        calls = []

        def f(url):
            calls.append(url)
            return {"pairs": []}
        r = DX.scan_contract(demos.THIN_DEMO_MINT, NOW, fetch_impl=f)
        self.assertTrue(r["ok"])
        self.assertEqual(calls, [])


class TelegramInputs(unittest.TestCase):
    def test_links(self):
        self.assertEqual(inputs.parse_input("https://solscan.io/token/" + JUP)["address"], JUP)
        self.assertTrue(inputs.parse_input("https://dexscreener.com/solana/" + JUP + "?maker=x")["dexscreener"])
        self.assertEqual(inputs.parse_input("solscan.io/token/" + JUP)["address"], JUP)
        self.assertEqual(inputs.parse_input("https://explorer.solana.com/address/" + USDC)["address"], USDC)
        self.assertEqual(inputs.parse_input("https://solana.fm/address/" + USDC)["address"], USDC)
        self.assertEqual(inputs.parse_input("https://dexscreener.com/bsc/" + JUP)["kind"], "bad_link")

    def test_demos(self):
        self.assertEqual(inputs.parse_input("demo")["kind"], "demo_list")
        self.assertEqual(inputs.parse_input("demo high")["demo"], "high")
        self.assertEqual(inputs.parse_input("demo pond")["demo"], "thin")
        self.assertEqual(inputs.parse_input("demo harbor")["demo"], "healthy")
        self.assertEqual(inputs.parse_input("demo nope")["kind"], "demo_unknown")
        self.assertEqual(inputs.parse_input("")["kind"], "empty")
        self.assertEqual(inputs.parse_input(JUP)["kind"], "mint")
        self.assertEqual(inputs.parse_input("mint: " + JUP)["mint"], JUP)

    def test_secrets_refused(self):
        for s in (PHRASE, B58_KEY, "0x" + "a" * 64, "[" + ",".join(["1"] * 64) + "]", ",".join(PHRASE.split()),
                  "https://solscan.io/token/" + B58_KEY, "https://explorer.solana.com/address/" + B58_KEY,
                  "https://explorer.solana.com/address/" + USDC + " " + PHRASE,
                  "https://explorer.solana.com/address/" + USDC + " " + B58_KEY,
                  "private key: " + "a" * 64, "-----" + "BEGIN PRIVATE KEY" + "-----"):
            self.assertEqual(inputs.parse_input(s)["kind"], "secret", s[:30])

    def test_public_addresses_not_secrets(self):
        for s in (JUP, USDC, "https://solscan.io/token/" + USDC, "https://explorer.solana.com/address/" + USDC,
                  "https://dexscreener.com/solana/" + USDC):
            self.assertNotEqual(inputs.parse_input(s)["kind"], "secret", s)


class Rendering(unittest.TestCase):
    def test_label_safe_and_short(self):
        for a in ("", "demo", "demo high", "demo thin", "demo healthy", "hello"):
            text, secret = render.run(a, now=NOW)
            self.assertFalse(secret)
            self.assertNotIn("https://", text)
            self.assertNotRegex(text, r"@[A-Za-z0-9_]")
            self.assertLessEqual(len(text.encode("utf-16-le")) // 2, 4096)
            self.assertIn("NFA", text)

    def test_token_name_sanitised(self):
        def f(url):
            return {"pairs": [{"chainId": "solana", "dexId": "raydium", "pairAddress": "P",
                               "baseToken": {"address": JUP, "name": "@evil https://scam.io", "symbol": "X"},
                               "quoteToken": {"symbol": "SOL"}, "liquidity": {"usd": 100000}}]}
        text, _ = render.run(JUP, fetch_impl=f, now=NOW)
        self.assertNotIn("https://", text)
        self.assertNotIn("@evil", text)

    def test_pair_resolution(self):
        pair = "58oQChx4yWmvKdwLLZzBi4ChoCc2fqCUWBkwMihLYQo2"

        def f(url):
            if "/pairs/solana/" in url:
                return {"pairs": [{"baseToken": {"address": JUP}}]}
            mint = url.rsplit("/", 1)[1]
            if mint == JUP:
                return {"pairs": [{"chainId": "solana", "dexId": "orca", "baseToken": {"address": JUP, "name": "Jupiter",
                                   "symbol": "JUP"}, "quoteToken": {"symbol": "SOL"}, "liquidity": {"usd": 500000}}]}
            return {"pairs": []}
        text, _ = render.run("https://dexscreener.com/solana/" + pair, fetch_impl=f, now=NOW)
        self.assertIn("Jupiter", text)
        self.assertIn("resolved to this token", text)

    def test_secret_blocked_text(self):
        text, secret = render.run(PHRASE, now=NOW)
        self.assertTrue(secret)
        self.assertIn("STOP", text)
        self.assertNotIn("abandon", text)
        self.assertTrue(secret_guard.is_secret(PHRASE))


if __name__ == "__main__":
    unittest.main()
