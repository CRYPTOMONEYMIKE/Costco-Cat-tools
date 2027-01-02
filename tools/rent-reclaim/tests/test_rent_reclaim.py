"""Unit tests for Rent Reclaim (Telegram v1), including parity against the web TypeScript."""
import os
import subprocess  # nosec B404 - runs the local parity script
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from rrec import check, demos, jsnum, net, phishing, rent, scan, secret_guard  # noqa: E402
from rrec.constants import SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM  # noqa: E402

OWNER = "4ob5vsWSvoA8CVJX7V5TjZXT9HeHyTeBVTCgtnjVQQrS"
OTHER = "EV7gjd3N4xNGZwhgZshWg88owoN6mT5UHh38NRMFqrVg"


def acct(pk, program, amount, **kw):
    a = {"pubkey": pk, "programId": program, "mint": kw.get("mint", "M"), "amount": amount, "decimals": 6,
         "uiAmount": kw.get("ui", 0 if amount == "0" else 1), "state": kw.get("state", "initialized"),
         "lamports": kw.get("lamports", 2039280), "isNative": kw.get("native", False)}
    return a


class RentMath(unittest.TestCase):
    def test_exact_lamports(self):
        rep = rent.build_rent_report([acct("A", SPL_TOKEN_PROGRAM, "0"),
                                      acct("B", TOKEN_2022_PROGRAM, "0", lamports=2074080)], 100)
        self.assertEqual(rep["recoverableLamports"], 2039280 + 2074080)
        self.assertEqual(rep["splEmptyCloseable"], 1)
        self.assertEqual(rep["token2022EmptyCloseable"], 1)

    def test_frozen_excluded(self):
        rep = rent.build_rent_report([acct("A", SPL_TOKEN_PROGRAM, "0", state="frozen"),
                                      acct("B", SPL_TOKEN_PROGRAM, "0")], 100)
        self.assertEqual(len(rep["frozenEmpty"]), 1)
        self.assertEqual(rep["recoverableLamports"], 2039280)

    def test_dust_separated(self):
        rep = rent.build_rent_report([acct("d", SPL_TOKEN_PROGRAM, "1000", ui=0.001, mint="D"),
                                      acct("h", SPL_TOKEN_PROGRAM, "5000000", ui=5, mint="H")], 100,
                                     {"D": 10, "H": 2})
        self.assertEqual([a["pubkey"] for a in rep["dust"]], ["d"])
        self.assertEqual([a["pubkey"] for a in rep["held"]], ["h"])

    def test_parser_keeps_zero_amount(self):
        row = {"pubkey": "Acc", "account": {"lamports": 2039280, "data": {"parsed": {"info": {
            "mint": "Mint", "owner": OWNER, "closeAuthority": OTHER, "state": "initialized",
            "tokenAmount": {"amount": "0", "decimals": 6, "uiAmount": 0}}}}}}
        parsed = rent.parse_rpc_token_accounts([row], SPL_TOKEN_PROGRAM)
        self.assertEqual(len(parsed), 1)
        self.assertEqual(parsed[0]["closeAuthority"], OTHER)

    def test_js_formatting(self):
        self.assertEqual(jsnum.format_usd(1.005), "$1.01")
        self.assertEqual(jsnum.format_usd(1234.5), "$1,234.50")
        self.assertEqual(jsnum.to_fixed(0.16722096, 4), "0.1672")


class Demos(unittest.TestCase):
    def test_trader(self):
        rep = demos.demo_report("trader", 100)
        self.assertEqual((rep["splEmptyCloseable"], rep["token2022EmptyCloseable"]), (64, 18))
        self.assertAlmostEqual(rep["recoverableSol"], 0.16722096, places=8)

    def test_clean(self):
        self.assertEqual(demos.demo_report("clean", 100)["recoverableLamports"], 0)

    def test_frozen(self):
        rep = demos.demo_report("frozen", 100)
        self.assertEqual(len(rep["frozenEmpty"]), 5)
        self.assertEqual(rep["recoverableLamports"], 7 * 2039280)


class CloseAuthority(unittest.TestCase):
    def test_other_close_authority_excluded(self):
        a = acct("A", SPL_TOKEN_PROGRAM, "0")
        b = acct("B", SPL_TOKEN_PROGRAM, "0")
        c = acct("C", SPL_TOKEN_PROGRAM, "0")
        rep = rent.build_rent_report([a, b, c], 100)
        rep["emptyCloseable"][0].update(owner=OWNER, closeAuthority=None)
        rep["emptyCloseable"][1].update(owner=OWNER, closeAuthority=OTHER)
        rep["emptyCloseable"][2].update(owner=OWNER, closeAuthority=OWNER)
        out, restricted = scan.split_close_authority(rep, OWNER)
        self.assertEqual([x["pubkey"] for x in restricted], ["B"])
        self.assertEqual([x["pubkey"] for x in out["emptyCloseable"]], ["A", "C"])
        self.assertEqual(out["recoverableLamports"], 2 * 2039280)
        self.assertAlmostEqual(out["recoverableUsd"], 2 * 2039280 / 1e9 * 100)


class Inputs(unittest.TestCase):
    def test_inputs(self):
        cases = {
            "": "empty", "demo": "demo_list", "demo clean": "demo", "demo big-bag": "demo",
            "demo frozen": "demo", "demo nope": "demo_unknown", OWNER: "wallet",
            "https://solscan.io/account/%s?cluster=mainnet" % OWNER: "wallet",
            "https://sol-incinerator-claim.xyz/reclaim": "url", "url phantom.app": "url",
            "hello world": "invalid",
            "abandon ability able about above absent absorb abstract absurd abuse access accident": "secret",
            " ".join(["abandon"] * 11 + ["about"]): "secret",
        }
        for text, kind in cases.items():
            self.assertEqual(scan.parse_input(text)["kind"], kind, text)
        self.assertEqual(scan.parse_input("demo big-bag")["demo"], "trader")

    def test_public_addresses_not_secret(self):
        for a in (OWNER, OTHER, "Hvd3A47vNxV8c1bPaR3iwbaviQyXg2A71hoTqRq5qFV3",
                  "Vote111111111111111111111111111111111111111"):
            self.assertFalse(secret_guard.is_secret(a), a)

    def test_secret_shapes(self):
        seed = " ".join(["abandon", "ability", "able", "about", "above", "absent", "absorb", "abstract", "absurd",
                       "abuse", "access", "accident"])  # standard BIP39 test-vector words, not a real wallet
        for s in (seed, seed + " " + seed, ", ".join(seed.split()), json_kp(), "a" * 64,
                  "1GMkH3brNXiNNs1tiFZHu4yZSRrzJwxi5wB9bHFtMinfCXNnR1adh8Vo8NTheK4evneedH4qmvjeqcBBNAefgS"):
            self.assertTrue(secret_guard.is_secret(s), s[:20])


def json_kp():
    import json
    return json.dumps(list(range(64)))


class Urls(unittest.TestCase):
    def test_url_verdicts(self):
        self.assertEqual(phishing.check_reclaim_url("https://sol-incinerator-claim.xyz/reclaim")["verdict"], "STOP")
        self.assertEqual(phishing.check_reclaim_url("https://phantom.app")["verdict"], "OFFICIAL")
        self.assertEqual(phishing.check_reclaim_url("https://sol-incinerator.com")["verdict"], "CAUTION")
        self.assertEqual(phishing.check_reclaim_url("javascript:alert(1)")["verdict"], "STOP")


class Network(unittest.TestCase):
    def test_only_read_methods(self):
        with self.assertRaises(net.RpcError):
            net.rpc_post("https://api.mainnet-beta.solana.com", "sendTransaction", [])

    def test_endpoint_allowlist(self):
        for bad in ("http://api.mainnet-beta.solana.com", "https://evil.example.com", "https://user@api.mainnet-beta.solana.com"):
            with self.assertRaises(net.RpcError):
                net.rpc_post(bad, "getBalance", [OWNER])

    def test_live_scan_with_fake_transport(self):
        def row(pk, amount, state="initialized", close=None):
            info = {"mint": "M", "owner": OWNER, "state": state,
                    "tokenAmount": {"amount": amount, "decimals": 6, "uiAmount": 0}}
            if close:
                info["closeAuthority"] = close
            return {"pubkey": pk, "account": {"lamports": 2039280, "data": {"parsed": {"info": info}}}}

        def rpc(method, params):
            if method == "getBalance":
                return {"value": 5}
            if params[1]["programId"] == SPL_TOKEN_PROGRAM:
                return {"value": [row("A", "0"), row("B", "0", "frozen"), row("C", "0", close=OTHER)]}
            return {"value": [row("D", "0")]}

        res = scan.live_scan(OWNER, rpc, lambda url: {"pairs": []})
        self.assertEqual(len(res["report"]["emptyCloseable"]), 3)
        out, restricted = scan.split_close_authority(res["report"], OWNER)
        self.assertEqual(len(out["emptyCloseable"]), 2)
        self.assertEqual(len(restricted), 1)
        self.assertEqual(res["price"]["source"], "fallback")

    def test_token2022_failure_is_noted(self):
        def rpc(method, params):
            if method == "getBalance":
                return {"value": 5}
            if params[1]["programId"] == TOKEN_2022_PROGRAM:
                raise net.RpcError("Token-2022 down")
            return {"value": []}
        res = scan.live_scan(OWNER, rpc, lambda url: {"pairs": []})
        self.assertEqual(res["token2022Error"], "Token-2022 down")


class Rendering(unittest.TestCase):
    def test_render_label_safe(self):
        import re
        for arg in ("", "demo", "demo clean", "demo big-bag", "demo frozen", "url https://phantom.app",
                    "https://sol-incinerator-claim.xyz/x"):
            text, secret = check.run(arg, price_transport=lambda u: {"pairs": []})
            self.assertFalse(secret)
            self.assertNotIn("http", text, arg)
            self.assertIsNone(re.search(r"@[A-Za-z0-9_]", text), arg)
            self.assertLessEqual(len(text.encode("utf-16-le")) // 2, 4096)

    def test_secret_blocked(self):
        text, secret = check.run("abandon ability able about above absent absorb abstract absurd abuse access accident")
        self.assertTrue(secret)
        self.assertIn("STOP", text)
        self.assertNotIn("abandon", text)


class Parity(unittest.TestCase):
    def test_parity_with_web_typescript(self):
        proc = subprocess.run([sys.executable, os.path.join(HERE, "parity_py.py")], capture_output=True,  # nosec B603  # noqa: S603 - local parity script
                              text=True, timeout=600)
        print(proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else proc.stderr[-500:])
        self.assertEqual(proc.returncode, 0, proc.stdout[-3000:] + proc.stderr[-2000:])


if __name__ == "__main__":
    unittest.main(verbosity=1)
