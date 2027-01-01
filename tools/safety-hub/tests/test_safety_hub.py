"""Unit tests for the Safety Hub Python port (incl. parity with the web TypeScript)."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

import parity_cases  # noqa: E402
from shub import base58 as B58, demos, detect, inputs, quickcheck, render, secret_guard, urlcheck  # noqa: E402
from shub import web_secrets  # noqa: E402

USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
JUP = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"
CCAT = quickcheck.OFFICIAL_CCAT_CA
PHRASE = "abandon ability able about above absent absorb abstract absurd abuse access accident"
WIF = "5HueCGU8rMjxEXxiPuD5BDku4MkFqeZyd4dZ1jvhTVqvbTLvyTJ"
HEX_TX = "4c0883a69102937d6231471b5dbb6204fe5129617082792ae468d01a3f362318"


class Parity(unittest.TestCase):
    def test_parity_with_web_typescript(self):
        self.assertEqual(parity_cases.main(), 0)


class WebBehaviour(unittest.TestCase):
    def test_demo_detection(self):
        self.assertEqual(detect.detect_input(demos.DEMO_SOLANA_MINT)["kind"], "solana")
        self.assertEqual(detect.detect_input(demos.DEMO_EVM_WALLET)["kind"], "evm")
        self.assertEqual(detect.detect_input(demos.DEMO_PHISHING_URL)["kind"], "url")
        self.assertEqual(detect.detect_input("$CCAT")["normalized"], "CCAT")

    def test_demo_phishing_is_stop(self):
        r = quickcheck.run_quick_check(demos.DEMO_PHISHING_URL, True)
        self.assertEqual(r["verdict"], "STOP")
        self.assertIn("FICTIONAL DEMO", quickcheck.summarize_check(r))

    def test_official_ccat(self):
        r = quickcheck.run_quick_check(CCAT)
        self.assertEqual(r["tool"], "copycat")

    def test_web_secret_guard(self):
        self.assertIsNotNone(web_secrets.detect_secret(PHRASE))
        self.assertIsNone(web_secrets.detect_secret(JUP))
        self.assertIsNone(web_secrets.detect_secret(USDC))

    def test_typosquat(self):
        self.assertEqual(urlcheck.inspect_url("https://phanton.app/connect")["verdict"], "STOP")

    def test_base58_roundtrip(self):
        self.assertEqual(B58.encode_base58(B58.decode_base58(USDC)), USDC)


class TelegramInputs(unittest.TestCase):
    def test_kinds(self):
        self.assertEqual(inputs.parse_input("")["kind"], "empty")
        self.assertEqual(inputs.parse_input("demo")["kind"], "demo_list")
        self.assertEqual(inputs.parse_input("demo phishing")["demo"], "phishing")
        self.assertEqual(inputs.parse_input("demo SOL")["demo"], "solana")
        self.assertEqual(inputs.parse_input("demo evm")["demo"], "evm")
        self.assertEqual(inputs.parse_input("demo nope")["kind"], "demo_unknown")
        self.assertEqual(inputs.parse_input("checklist")["kind"], "checklist")
        self.assertEqual(inputs.parse_input("tools")["kind"], "tools")
        self.assertEqual(inputs.parse_input(JUP)["kind"], "input")
        self.assertEqual(inputs.parse_input("x" * 3000)["kind"], "too_long")

    def test_secrets(self):
        for s in (PHRASE, " ".join(["abandon"] * 24), WIF, "[" + ",".join(["1"] * 64) + "]",
                  "0x" + "a" * 64, "https://solscan.io/token/" + WIF,
                  '{"secretKey":[' + ",".join(["9"] * 64) + "]}", ",".join(PHRASE.split()),
                  "https://solscan.io/account/" + B58.encode_base58(bytes(range(64)))):
            self.assertEqual(inputs.parse_input(s)["kind"], "secret", s[:20])
            self.assertTrue(secret_guard.is_secret(s), s[:20])

    def test_public_not_secret(self):
        for s in (USDC, JUP, CCAT, demos.DEMO_EVM_WALLET, "https://solscan.io/token/" + USDC,
                  "https://explorer.solana.com/address/" + USDC, "https://etherscan.io/tx/0x" + HEX_TX,
                  "https://solscan.io/tx/" + HEX_TX, "https://phantom.app", "$CCAT", "demo phishing"):
            self.assertFalse(inputs.is_secret(s), s)
            self.assertNotEqual(inputs.parse_input(s)["kind"], "secret", s)


class Rendering(unittest.TestCase):
    def _safe(self, t):
        self.assertNotIn("https://", t)
        self.assertNotIn("http://", t)
        self.assertNotRegex(t, r"@[A-Za-z0-9_]")
        self.assertLessEqual(len(t.encode("utf-16-le")) // 2, 4096)

    def test_all_outputs_label_safe(self):
        for a in ("", "demo", "demo phishing", "demo solana", "demo evm", "tools", "checklist", USDC, "$CCAT",
                  demos.DEMO_EVM_WALLET, "https://phantom.app", "hello world", "https://user@evil.example/",
                  "@someone", PHRASE):
            t, _ = render.run(a)
            self._safe(t)

    def test_secret_blocked(self):
        t, secret = render.run(PHRASE)
        self.assertTrue(secret)
        self.assertIn("STOP", t)
        self.assertNotIn("abandon", t)

    def test_routes(self):
        self.assertIn("/rugscore", render.run(demos.DEMO_SOLANA_MINT)[0])
        self.assertIn("/walletradar", render.run(demos.DEMO_EVM_WALLET)[0])
        self.assertIn("/copycat", render.run("$BONK")[0])
        self.assertIn("STOP", render.run(demos.DEMO_PHISHING_URL)[0])


if __name__ == "__main__":
    unittest.main()
