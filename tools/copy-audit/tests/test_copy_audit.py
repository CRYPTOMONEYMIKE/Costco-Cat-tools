"""Unit tests for the Copy-Trader Wallet Audit Python port (incl. parity with the web TypeScript)."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

import parity_cases  # noqa: E402
from caudit import detectors, inputs, presets, render, secret_guard, stop_guard  # noqa: E402
from caudit.pnl import build_audit  # noqa: E402

USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
JUP = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"
PHRASE = "abandon ability able about above absent absorb abstract absurd abuse access accident"
B58_KEY = "5HueCGU8rMjxEXxiPuD5BDku4MkFqeZyd4dZ1jvhTVqvbTLvyTJ"
NOW = 1798200000


class Parity(unittest.TestCase):
    def test_parity_with_web_typescript(self):
        self.assertEqual(parity_cases.main(), 0)


class WebBehaviour(unittest.TestCase):
    def verdict(self, pid, window="all", delay="2b"):
        data = presets.load_preset(pid, NOW)
        return render.analyze(data, window, delay)

    def test_exit_trap_preset(self):
        audit, sim, v = self.verdict("exit-trap")
        self.assertIn("copiers a couple of blocks late lost money", v["headline"])
        self.assertLess(sim["medianCopierReturnPct"], 0)
        self.assertTrue(any(f["id"] == "ultra_short_hold" for f in audit["flags"]))

    def test_lottery_preset(self):
        audit, sim, v = self.verdict("lottery")
        self.assertIn("came from one trade", v["headline"])
        self.assertEqual(round(audit["stripOut"]["pnlWithoutBestUsd"]), -14000)
        self.assertEqual(presets.lottery_small_pnl_sum(), -14000)

    def test_transfer_dump_preset(self):
        audit, sim, v = self.verdict("transfer-dump")
        self.assertIn("never bought", v["headline"])
        self.assertEqual(len(detectors.detect_sold_without_buy(audit["trades"])), 8)

    def test_swing_preset(self):
        audit, sim, v = self.verdict("swing")
        self.assertIn("looks copyable", v["headline"])

    def test_unknown_preset_falls_back_to_first(self):
        self.assertEqual(presets.load_preset("nope", NOW)["meta"]["label"], presets.PRESETS[0]["name"])

    def test_window_filter(self):
        data = presets.load_preset("lottery", NOW)
        a_all = build_audit(data["trades"], "all", NOW, [])
        a_7 = build_audit(data["trades"], "7d", NOW, [])
        self.assertLessEqual(len(a_7["trades"]), len(a_all["trades"]))

    def test_web_secret_guard(self):
        self.assertEqual(stop_guard.detect_secret_material(PHRASE)["kind"], "seed")
        self.assertIsNone(stop_guard.detect_secret_material(JUP))
        self.assertIsNone(stop_guard.detect_secret_material(USDC))
        self.assertEqual(stop_guard.sanitize_public_input(PHRASE)["value"], "")


class TelegramInputs(unittest.TestCase):
    def test_links(self):
        self.assertEqual(inputs.parse_input("https://solscan.io/account/" + JUP)["address"], JUP)
        self.assertEqual(inputs.parse_input("solscan.io/account/" + JUP + "?cluster=mainnet")["address"], JUP)
        self.assertEqual(inputs.parse_input("https://explorer.solana.com/address/" + USDC)["address"], USDC)
        self.assertEqual(inputs.parse_input("https://solana.fm/address/" + USDC)["address"], USDC)
        self.assertEqual(inputs.parse_input("https://solanabeach.io/address/" + USDC)["address"], USDC)
        self.assertEqual(inputs.parse_input("https://solscan.io/tx/" + "3" * 86)["kind"], "secret")
        self.assertEqual(inputs.parse_input("https://etherscan.io/address/0x" + "1" * 40)["kind"], "bad_link")

    def test_options(self):
        p = inputs.parse_input(JUP + " 30d 5s")
        self.assertEqual((p["kind"], p["window"], p["delay"]), ("wallet", "30d", "5s"))
        p = inputs.parse_input("demo lottery 7d 1b")
        self.assertEqual((p["demo"], p["window"], p["delay"]), ("lottery", "7d", "1b"))

    def test_demos(self):
        self.assertEqual(inputs.parse_input("demo")["kind"], "demo_list")
        self.assertEqual(inputs.parse_input("demo trap")["demo"], "exit-trap")
        self.assertEqual(inputs.parse_input("demo lotto")["demo"], "lottery")
        self.assertEqual(inputs.parse_input("demo dump")["demo"], "transfer-dump")
        self.assertEqual(inputs.parse_input("demo swing")["demo"], "swing")
        self.assertEqual(inputs.parse_input("demo nope")["kind"], "demo_unknown")
        self.assertEqual(inputs.parse_input("")["kind"], "empty")
        self.assertEqual(inputs.parse_input(JUP)["kind"], "wallet")
        self.assertEqual(inputs.parse_input("wallet: " + JUP)["address"], JUP)
        self.assertEqual(inputs.parse_input(presets.PRESETS[1]["address"])["demo"], "lottery")

    def test_secrets_refused(self):
        for s in (PHRASE, B58_KEY, "0x" + "a" * 64, "[" + ",".join(["1"] * 64) + "]", ",".join(PHRASE.split()),
                  "https://solscan.io/account/" + B58_KEY, "https://explorer.solana.com/address/" + B58_KEY,
                  "https://explorer.solana.com/address/" + USDC + " " + PHRASE,
                  "https://explorer.solana.com/address/" + USDC + " " + B58_KEY,
                  "private key: " + "a" * 64, "-----" + "BEGIN PRIVATE KEY" + "-----",
                  '{"secretKey":[' + ",".join(["9"] * 64) + "]}"):
            self.assertEqual(inputs.parse_input(s)["kind"], "secret", s[:30])

    def test_public_addresses_not_secrets(self):
        for s in (JUP, USDC, "https://solscan.io/account/" + USDC, "https://explorer.solana.com/address/" + USDC,
                  "https://explorer.solana.com/address/" + JUP, JUP + " 30d 5s"):
            self.assertNotEqual(inputs.parse_input(s)["kind"], "secret", s)


class Rendering(unittest.TestCase):
    def test_label_safe_and_short(self):
        for a in ("", "demo", "demo trap", "demo lottery", "demo dump", "demo swing", "hello"):
            text, secret = render.run(a, now_sec=NOW)
            self.assertFalse(secret)
            self.assertNotIn("https://", text)
            self.assertNotRegex(text, r"@[A-Za-z0-9_]")
            self.assertLessEqual(len(text.encode("utf-16-le")) // 2, 4096)
            self.assertIn("NFA", text)

    def test_live_render_sanitises_symbols(self):
        data = presets.load_preset("swing", NOW)
        data["meta"] = dict(data["meta"], source="live", address=JUP, label="Live public scan")
        data["trades"] = [dict(t, symbol="@evil https://scam.io") for t in data["trades"]]
        text = render.render_audit(data, "all", "2b")
        self.assertNotIn("https://", text)
        self.assertNotIn("@evil", text)

    def test_scan_errors(self):
        from caudit import solana_scan as SS

        def boom(addr):
            raise SS.ScanError("rate_limit", "x")
        text, _ = render.run(JUP, scan_impl=boom)
        self.assertIn("rate-limited", text)

        def bad(addr):
            raise SS.ScanError("invalid", "That does not look like a public Solana wallet address.")
        text, _ = render.run("2" * 32, scan_impl=bad)
        self.assertIn("does not look like", text)

    def test_secret_blocked_text(self):
        text, secret = render.run(PHRASE, now_sec=NOW)
        self.assertTrue(secret)
        self.assertIn("STOP", text)
        self.assertNotIn("abandon", text)
        self.assertTrue(secret_guard.is_secret(PHRASE))


if __name__ == "__main__":
    unittest.main()
