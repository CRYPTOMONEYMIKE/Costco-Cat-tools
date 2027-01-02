"""Unit tests for the Rug-Check Scorecard Python port (incl. parity with the web TypeScript)."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

import parity_cases  # noqa: E402
from rscore import base58 as B58, demos, inputs, lookup, render, scoring, secret_guard, summary  # noqa: E402

USDC = B58.USDC_MINT
JUP = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"
WSOL = "So11111111111111111111111111111111111111112"
PHRASE = "abandon ability able about above absent absorb abstract absurd abuse access accident"
WIF = "5HueCGU8rMjxEXxiPuD5BDku4MkFqeZyd4dZ1jvhTVqvbTLvyTJ"
NOW = 1797994800000


def usdc_fetch(calls, rug_status=200):
    def f(url, timeout_ms):
        calls.append(url)
        if "/report/summary" in url:
            return {"status": 200, "body": {"score_normalised": 1, "lpLockedPct": 0, "risks": []}}
        if "rugcheck" in url:
            if rug_status != 200:
                return {"status": rug_status, "body": None, "bad_json": True}
            return {"status": 200, "body": {
                "token": {"mintAuthority": "BJE5MMbqXjVwjAF7oxwPYXnTXDyspzZyt4vwenNw5ruG",
                          "freezeAuthority": "7dGbd2QZcCKcTndnHcTL8q7SMVXAkp688NTQYwrRCrar", "supply": 100},
                "tokenMeta": {"name": "USD Coin", "symbol": "USDC", "mutable": True},
                "risks": [], "score_normalised": 1, "verification": {"jup_verified": True, "jup_strict": True}}}
        return {"status": 200, "body": {"pairs": [{
            "chainId": "solana", "baseToken": {"address": USDC, "name": "USD Coin", "symbol": "USDC"},
            "quoteToken": {"address": WSOL, "symbol": "SOL"}, "liquidity": {"usd": 2_000_000},
            "marketCap": 69_000_000_000, "pairCreatedAt": NOW - 700 * 86_400_000,
            "volume": {"h24": 5_000_000}, "txns": {"h24": {"buys": 2000, "sells": 1900}}}]}}
    return f


class Parity(unittest.TestCase):
    def test_parity_with_web_typescript(self):
        self.assertEqual(parity_cases.main(), 0)


class WebBehaviour(unittest.TestCase):
    def test_demo_grades(self):
        self.assertEqual(demos.demo_scorecard("high", NOW)["grade"], "F")
        self.assertIn(demos.demo_scorecard("mid", NOW)["grade"], ("C", "D"))
        self.assertEqual(demos.demo_scorecard("mid", NOW)["symbol"], "PAPER")

    def test_grade_bands(self):
        self.assertEqual([scoring.grade_from_score(s) for s in (95, 80, 66, 50, 12)], ["A", "B", "C", "D", "F"])

    def test_web_secret_guard(self):
        self.assertTrue(B58.looks_like_wallet_secret(PHRASE))
        self.assertFalse(B58.looks_like_wallet_secret(JUP))
        self.assertFalse(B58.looks_like_wallet_secret(USDC))

    def test_demo_mint_no_network(self):
        calls = []
        r = lookup.lookup_token(demos.HIGH_RISK_DEMO_MINT, fetch_impl=usdc_fetch(calls), now=NOW)
        self.assertTrue(r["ok"])
        self.assertEqual(calls, [])

    def test_live_usdc_grade_a(self):
        calls = []
        r = lookup.lookup_token(USDC, fetch_impl=usdc_fetch(calls), now=NOW)
        self.assertEqual(r["card"]["grade"], "A")
        self.assertEqual(len(calls), 3)

    def test_partial_when_rugcheck_fails(self):
        r = lookup.lookup_token(USDC, fetch_impl=usdc_fetch([], rug_status=503), now=NOW)
        self.assertEqual(r["card"]["source"], "partial")

    def test_summary_has_disclaimer(self):
        s = summary.build_share_summary(demos.demo_scorecard("high", NOW))
        self.assertIn(summary.DISCLAIMER, s)
        self.assertIn("costcocat.com", s)


class TelegramInputs(unittest.TestCase):
    def test_links(self):
        self.assertEqual(inputs.parse_input("https://rugcheck.xyz/tokens/" + JUP)["mint"], JUP)
        self.assertEqual(inputs.parse_input("https://solscan.io/token/" + JUP)["mint"], JUP)
        self.assertEqual(inputs.parse_input("https://dexscreener.com/solana/" + JUP)["mint"], JUP)
        self.assertEqual(inputs.parse_input("https://explorer.solana.com/address/" + USDC)["mint"], USDC)
        self.assertEqual(inputs.parse_input("https://birdeye.so/token/" + JUP)["mint"], JUP)
        self.assertEqual(inputs.parse_input("https://evil.example/x/" + JUP)["kind"], "invalid")

    def test_demos(self):
        self.assertEqual(inputs.parse_input("demo")["kind"], "demo_list")
        self.assertEqual(inputs.parse_input("demo high")["demo"], "high")
        self.assertEqual(inputs.parse_input("demo USDC")["demo"], "usdc")
        self.assertEqual(inputs.parse_input("demo nope")["kind"], "demo_unknown")

    def test_secrets(self):
        for s in (PHRASE, " ".join(["abandon"] * 24), WIF, "[" + ",".join(["1"] * 64) + "]",
                  "0x" + "a" * 64, "https://solscan.io/token/" + WIF,
                  '{"secretKey":[' + ",".join(["9"] * 64) + "]}", ",".join(PHRASE.split())):
            self.assertEqual(inputs.parse_input(s)["kind"], "secret", s[:20])
            self.assertTrue(secret_guard.is_secret(s) or inputs.is_secret(s), s[:20])

    def test_public_not_secret(self):
        for s in (USDC, JUP, "https://rugcheck.xyz/tokens/" + USDC, "https://explorer.solana.com/address/" + USDC,
                  "https://solscan.io/token/" + JUP):
            self.assertFalse(inputs.is_secret(s), s)
            self.assertEqual(inputs.parse_input(s)["kind"], "mint", s)


class Rendering(unittest.TestCase):
    def test_render_label_safe(self):
        t, secret = render.run("demo high", now=NOW)
        self.assertFalse(secret)
        self.assertIn("Grade F", t)
        self.assertNotIn("https://", t)
        self.assertNotIn("@", t)
        self.assertLessEqual(len(t.encode("utf-16-le")) // 2, 4096)

    def test_secret_blocked(self):
        t, secret = render.run(PHRASE)
        self.assertTrue(secret)
        self.assertIn("STOP", t)
        self.assertNotIn("abandon", t)

    def test_live_render(self):
        t, _ = render.run(USDC, fetch_impl=usdc_fetch([]), now=NOW)
        self.assertIn("Grade A", t)
        self.assertIn("USD Coin", t)


if __name__ == "__main__":
    unittest.main()
