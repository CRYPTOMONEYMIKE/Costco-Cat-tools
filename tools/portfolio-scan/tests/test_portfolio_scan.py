"""Unit tests for the Portfolio Rug-Exposure Scan Python port (incl. parity with the v3 web TypeScript)."""
import base64
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

import parity_py  # noqa: E402
from pscan import check, inputs, presets, render, secret_guard, stop_guard  # noqa: E402
from pscan.base58 import is_solana_public_key  # noqa: E402
from pscan.dexscreener import map_dexscreener_single  # noqa: E402
from pscan.errors import ScanHttpError  # noqa: E402
from pscan.market_load import retry_unresolved_markets  # noqa: E402
from pscan.risk import classify_holding  # noqa: E402
from pscan.rugcheck import map_rugcheck_report  # noqa: E402

OWNER = "4ob5vsWSvoA8CVJX7V5TjZXT9HeHyTeBVTCgtnjVQQrS"
SEED = " ".join(["abandon"] * 11 + ["about"])
DEAD = "DeadMint1111111111111111111111111111111"


class Parity(unittest.TestCase):
    def test_parity_with_web_typescript(self):
        self.assertEqual(parity_py.main(), 0)


class Demos(unittest.TestCase):
    def test_expected_grades(self):
        for p in presets.DEMO_PRESETS:
            r = presets.scan_demo_preset(p["id"])
            self.assertEqual((r["livesLeft"], r["grade"]), (p["expectedLives"], p["expectedGrade"]), p["id"])

    def test_unknown_demo(self):
        with self.assertRaises(ValueError):
            presets.scan_demo_preset("nope")


class DeadAndUnpriced(unittest.TestCase):
    def test_empty_single_response_is_dead(self):
        m = map_dexscreener_single(DEAD, [])
        self.assertTrue(m["resolved"])
        h = {"mint": DEAD, "symbol": "T", "name": "T", "amount": 100, "decimals": 6, "program": "spl"}
        c = classify_holding(h, m, map_rugcheck_report(DEAD, {"risks": [], "markets": [], "totalMarketLiquidity": 3000}))
        ids = {f["id"] for f in c["flags"]}
        self.assertIn("dead", ids)
        self.assertNotIn("unpriced", ids)

    def test_429_is_unpriced_not_dead(self):
        markets = {}

        def lookup(_):
            raise ScanHttpError("rate", 429)
        res = retry_unresolved_markets([DEAD], markets, lookup)
        self.assertTrue(res["rateLimited"])
        h = {"mint": DEAD, "symbol": "T", "name": "T", "amount": 100, "decimals": 6, "program": "spl"}
        c = classify_holding(h, markets[DEAD], map_rugcheck_report(DEAD, {"risks": [], "markets": []}))
        ids = {f["id"] for f in c["flags"]}
        self.assertIn("unpriced", ids)
        self.assertNotIn("dead", ids)


class Inputs(unittest.TestCase):
    def test_inputs(self):
        self.assertEqual(inputs.parse_input("")["kind"], "empty")
        self.assertEqual(inputs.parse_input(OWNER), {"kind": "wallet", "wallet": OWNER})
        self.assertEqual(inputs.parse_input("https://solscan.io/account/%s?cluster=mainnet" % OWNER)["wallet"], OWNER)
        self.assertEqual(inputs.parse_input("demo")["kind"], "demo_list")
        self.assertEqual(inputs.parse_input("demo risky")["demo"], "high-risk-red-flag")
        self.assertEqual(inputs.parse_input("demo nope")["kind"], "demo_unknown")
        self.assertEqual(inputs.parse_input("hello world")["kind"], "invalid")
        self.assertEqual(inputs.parse_input("0x52908400098527886E0F7030069857D2E4169EE7")["kind"], "invalid")
        self.assertEqual(inputs.parse_input(SEED)["kind"], "secret")

    def test_all_ones_matches_web(self):
        self.assertFalse(is_solana_public_key("1" * 32))


class Secrets(unittest.TestCase):
    def test_secrets_refused(self):
        kp = list(range(64))
        for s in [SEED, SEED.replace(" ", ","), "my seed: " + SEED, "ab" * 32, "0x" + "cd" * 32,
                  ":".join(["ab"] * 32), "2" * 88, json.dumps(kp), json.dumps({"secretKey": kp}),
                  base64.b64encode(bytes(kp)).decode(), "xprv" + "9" * 103,
                  "5HueCGU8rMjxEXxiPuD5BDku4MkFqeZyd4dZ1jvhTVqvbTLvyTJ"]:
            self.assertTrue(secret_guard.is_secret(s), s[:20])
            text, refused = check.run(s)
            self.assertTrue(refused)
            self.assertIn("STOP", text)
            self.assertNotIn(s[:16], text)

    def test_public_addresses_not_secrets(self):
        for s in [OWNER, "https://solscan.io/account/" + OWNER, "BP6yjffUDcZJv3HDZwZFxprvgG27oiDEXEXCyzyW3KaN",
                  "demo clean",
                  "xpub6CUGRUonZSQ4TWtTMmzXdrXDtypWKiKrhko4egpiMZbpiaQL2jkwSB1icqYh2cfDfVxdx4df189oLKnC5fSwqPfgyP3hooxujYzAu3fDVmz"]:
            self.assertFalse(secret_guard.is_secret(s), s)

    def test_web_guard_subset(self):
        # Anything the web STOP guard blocks, the Telegram guard blocks too.
        for s in [SEED, "ab" * 32, "2" * 88, json.dumps(list(range(64)))]:
            self.assertTrue(stop_guard.inspect_secret_input(s)["blocked"])
            self.assertTrue(secret_guard.is_secret(s))


class Rendering(unittest.TestCase):
    def test_label_safe(self):
        texts = [render.usage(), render.demo_list(), render.blocked(), render.invalid()]
        texts += [render.render_result(presets.scan_demo_preset(p["id"]), demo=True) for p in presets.DEMO_PRESETS]
        for t in texts:
            self.assertNotRegex(t, r"@[A-Za-z0-9_]")
            self.assertNotIn("http", t)
            self.assertLessEqual(len(t.encode("utf-16-le")) // 2, 4096)

    def test_spam_symbol_cleaned(self):
        self.assertNotIn("http", render.clean_label("CLAIM https://evil.example @admin"))
        self.assertNotIn("@", render.clean_label("@admin"))

    def test_network_failure_friendly(self):
        def boom(*a, **k):
            raise OSError("down")
        text, refused = check.run(OWNER, boom, boom, boom)
        self.assertFalse(refused)
        self.assertIn("try again", text)


class CopyRules(unittest.TestCase):
    def test_no_banned_copy(self):
        banned = ["doxxed", "doxed", "zero minimum"]
        for base in (os.path.join(ROOT, "pscan"), os.path.join(ROOT, "telegram_integration")):
            for fn in os.listdir(base):
                if fn.endswith((".py",)):
                    with open(os.path.join(base, fn), encoding="utf-8") as fh:
                        txt = fh.read().lower()
                    for b in banned:
                        self.assertNotIn(b, txt, fn)


if __name__ == "__main__":
    unittest.main()
