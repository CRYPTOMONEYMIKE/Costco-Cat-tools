"""Unit tests for the Holder Bubble Map & Bundle X-Ray Python port (incl. parity with the web TypeScript)."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

import parity_cases  # noqa: E402
from bxray import clusters, inputs, presets, render, scan, secret_guard, verdict, web_guard  # noqa: E402

JUP = presets.LIVE_JUP_MINT
USDC = presets.LIVE_USDC_MINT
PHRASE = "abandon ability able about above absent absorb abstract absurd abuse access accident"
B58_KEY = "5HueCGU8rMjxEXxiPuD5BDku4MkFqeZyd4dZ1jvhTVqvbTLvyTJ"


class Parity(unittest.TestCase):
    def test_parity_with_web_typescript(self):
        self.assertEqual(parity_cases.main(), 0)


class WebBehaviour(unittest.TestCase):
    def test_demo_clusters(self):
        d = presets.build_demo_scan("2026-12-23T07:00:00.000Z")
        a = d["analysis"]
        self.assertEqual(a["linkedClusterCount"], 2)
        self.assertEqual(a["linkedWalletCount"], 6)
        self.assertEqual(a["clusters"][0]["walletCount"], 4)
        self.assertLess(a["top10ExInfraPct"], a["top10RawPct"])
        v = verdict.build_verdict(a, {})
        self.assertTrue(v.startswith("2 linked clusters control 44.5% of supply across 6 wallets"))

    def test_pools_not_in_clusters(self):
        a = presets.build_demo_scan()["analysis"]
        pool = [n for n in a["nodes"] if (n.get("label") or {}).get("name") == "Raydium Pool"][0]
        self.assertEqual(pool["role"], "infra")
        self.assertIsNone(pool["clusterId"])

    def test_web_secret_guard(self):
        self.assertEqual(web_guard.detect_secret(PHRASE), "seed")
        self.assertIsNone(web_guard.detect_secret(JUP))
        self.assertIsNone(web_guard.detect_secret(USDC))

    def test_empty_graph(self):
        a = clusters.analyze_holders(presets.get_demo_report(), [])
        self.assertEqual(a["linkedClusterCount"], 0)


class TelegramInputs(unittest.TestCase):
    def test_links(self):
        self.assertEqual(inputs.parse_input("https://solscan.io/token/" + JUP)["address"], JUP)
        self.assertEqual(inputs.parse_input("https://dexscreener.com/solana/" + JUP + "?maker=x")["dexscreener"], True)
        self.assertEqual(inputs.parse_input("solscan.io/token/" + JUP)["address"], JUP)
        self.assertEqual(inputs.parse_input("https://explorer.solana.com/address/" + JUP)["address"], JUP)
        self.assertEqual(inputs.parse_input("https://app.bubblemaps.io/sol/token/" + JUP)["address"], JUP)
        self.assertEqual(inputs.parse_input("https://app.bubblemaps.io/eth/token/" + JUP)["kind"], "bad_link")
        self.assertEqual(inputs.parse_input("https://dexscreener.com/bsc/" + JUP)["kind"], "bad_link")
        self.assertEqual(inputs.parse_input("https://solscan.io/token/")["kind"], "bad_link")

    def test_demos(self):
        self.assertEqual(inputs.parse_input("demo")["kind"], "demo_list")
        self.assertEqual(inputs.parse_input("demo bundle")["demo"], "bundle")
        self.assertEqual(inputs.parse_input("demo bundled")["demo"], "bundle")
        self.assertEqual(inputs.parse_input("demo JUP")["demo"], "jup")
        self.assertEqual(inputs.parse_input("demo usdc")["demo"], "usdc")
        self.assertEqual(inputs.parse_input("demo zzz")["kind"], "demo_unknown")
        self.assertEqual(inputs.parse_input("")["kind"], "empty")
        self.assertEqual(inputs.parse_input(JUP), {"kind": "mint", "mint": JUP})
        self.assertEqual(inputs.parse_input("hello")["kind"], "invalid")

    def test_secrets(self):
        for s in (PHRASE, B58_KEY, "0x" + "a" * 64, "[" + ",".join(["3"] * 64) + "]",
                  ",".join(PHRASE.split()), "https://solscan.io/token/" + B58_KEY,
                  "https://dexscreener.com/solana/" + "a" * 64,
                  '{"secretKey":[' + ",".join(["9"] * 64) + "]}",
                  "xprv" + "9" * 107):
            self.assertEqual(inputs.parse_input(s)["kind"], "secret", s[:20])
        for s in (JUP, USDC, "https://solscan.io/token/" + JUP, "demo bundle", "11111111111111111111111111111111"):
            self.assertNotEqual(inputs.parse_input(s)["kind"], "secret", s)
        self.assertIsNone(secret_guard.detect(JUP))

    def test_secret_never_fetched(self):
        calls = []

        def f(url, timeout_s=12.0):
            calls.append(url)
            return {}
        text, secret = render.run(PHRASE, fetch_impl=f)
        self.assertEqual(calls, [])
        self.assertTrue(secret)
        self.assertIn("STOP", text)
        self.assertNotIn("abandon", text)


class Rendering(unittest.TestCase):
    def test_demo_render_label_safe(self):
        import re
        t, s = render.run("demo bundle")
        self.assertFalse(s)
        self.assertIn("(offline demo)", t)
        self.assertNotIn("https://", t)
        self.assertIsNone(re.search(r"@[A-Za-z0-9_]", t))
        self.assertLessEqual(len(t.encode("utf-16-le")) // 2, 4096)
        self.assertTrue(t.endswith(render.NFA))

    def test_hostile_token_name_sanitised(self):
        d = presets.build_demo_scan()
        d["name"] = "@evil https://scam.example"
        t = render.render_result(d)
        self.assertNotIn("@evil", t)
        self.assertNotIn("https://", t)

    def test_usage(self):
        self.assertIn("/bubblexray <mint>", render.run("")[0])
        self.assertIn("demo bundle", render.run("demo")[0])

    def test_fetch_failure(self):
        def f(url, timeout_s=12.0):
            raise scan.ScanFetchError("network")
        t, s = render.run(JUP, fetch_impl=f)
        self.assertIn("Live scan failed", t)

    def test_network_allowlist(self):
        with self.assertRaises(scan.ScanFetchError):
            scan.live_fetch("https://evil.example/x")
        with self.assertRaises(scan.ScanFetchError):
            scan.live_fetch("http://api.rugcheck.xyz/x")


if __name__ == "__main__":
    unittest.main()
