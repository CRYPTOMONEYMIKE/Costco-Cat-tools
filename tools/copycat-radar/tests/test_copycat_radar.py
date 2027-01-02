"""Unit tests for the Copycat & Serial-Rugger Radar Python port (incl. parity with the web TypeScript)."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

import parity_cases  # noqa: E402
from ccradar import classify, demo, inputs, render, secret_guard, secrets, signals  # noqa: E402

BONK = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"
PHRASE = "abandon ability able about above absent absorb abstract absurd abuse access accident"
B58_KEY = "5HueCGU8rMjxEXxiPuD5BDku4MkFqeZyd4dZ1jvhTVqvbTLvyTJ"


class Parity(unittest.TestCase):
    def test_parity_with_web_typescript(self):
        self.assertEqual(parity_cases.main(), 0)


class WebBehaviour(unittest.TestCase):
    def test_classify(self):
        self.assertEqual(classify.classify_query("   ")["kind"], "empty")
        self.assertEqual(classify.classify_query("$BONK")["normalized"], "BONK")
        self.assertEqual(classify.classify_query(BONK)["kind"], "mint")
        self.assertEqual(classify.classify_query(BONK[:-1] + "O")["kind"], "invalid")
        self.assertEqual(classify.classify_query(PHRASE)["kind"], "blocked")

    def test_web_secret_guard(self):
        self.assertTrue(secrets.looks_like_secret_paste(PHRASE))
        self.assertTrue(secrets.looks_like_secret_paste(B58_KEY))
        self.assertFalse(secrets.looks_like_secret_paste(BONK))

    def test_demo_share_label(self):
        d = demo.build_serial_rugger_demo(parity_cases.NOW)
        s = signals.summarize_for_share(d)
        self.assertIn("Oldest mint in cluster", s)
        self.assertTrue(any(g["serial"] for g in d["creatorGroups"]))

    def test_seed_never_fetched(self):
        calls = []

        def f(url, timeout_ms=12000):
            calls.append(url)
            return {}
        from ccradar import scan
        r = scan.run_scan(PHRASE, fetch_impl=f, now=1)
        self.assertEqual(calls, [])
        self.assertEqual(r["headline"], "STOP")
        self.assertNotIn("abandon", str(r))


class TelegramInputs(unittest.TestCase):
    def test_links(self):
        self.assertEqual(inputs.parse_input("https://solscan.io/token/" + BONK), {"kind": "link", "address": BONK, "dexscreener": False})
        self.assertEqual(inputs.parse_input("https://dexscreener.com/solana/" + BONK + "?maker=x")["address"], BONK)
        self.assertEqual(inputs.parse_input("solscan.io/token/" + BONK)["address"], BONK)
        self.assertEqual(inputs.parse_input("https://explorer.solana.com/address/" + BONK)["address"], BONK)
        self.assertEqual(inputs.parse_input("https://dexscreener.com/bsc/" + BONK)["kind"], "bad_link")
        self.assertEqual(inputs.parse_input("https://solscan.io/token/")["kind"], "bad_link")

    def test_demos(self):
        self.assertEqual(inputs.parse_input("demo")["kind"], "demo_list")
        self.assertEqual(inputs.parse_input("demo serial")["demo"], "serial")
        self.assertEqual(inputs.parse_input("demo rugger")["demo"], "serial")
        self.assertEqual(inputs.parse_input("demo BONK")["demo"], "bonk")
        self.assertEqual(inputs.parse_input("demo clean")["demo"], "usdc")
        self.assertEqual(inputs.parse_input("demo zzz")["kind"], "demo_unknown")
        self.assertEqual(inputs.parse_input("")["kind"], "empty")
        self.assertEqual(inputs.parse_input("BONK"), {"kind": "query", "query": "BONK"})

    def test_secrets(self):
        for s in (PHRASE, B58_KEY, "0x" + "a" * 64, "[" + ",".join(["3"] * 64) + "]",
                  ",".join(PHRASE.split()), "https://solscan.io/token/" + B58_KEY,
                  "https://dexscreener.com/solana/" + "a" * 64):
            self.assertEqual(inputs.parse_input(s)["kind"], "secret", s[:20])
        for s in (BONK, "https://solscan.io/token/" + BONK, "BONK", "costco cat", "demo serial", "USDC"):
            self.assertNotEqual(inputs.parse_input(s)["kind"], "secret", s)
        self.assertIsNone(secret_guard.detect(BONK))

    def test_render_label_safe(self):
        text, secret = render.run("demo serial")
        self.assertFalse(secret)
        self.assertNotIn("http", text)
        self.assertNotIn("@", text)
        self.assertIn("Shared creator wallets", text)
        text, secret = render.run(PHRASE)
        self.assertTrue(secret)
        self.assertNotIn("abandon", text)


if __name__ == "__main__":
    unittest.main()
