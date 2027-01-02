"""Offline unit tests for the Sandwich Check Python port (approved web v2 logic + Telegram hardening)."""
import gzip
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

import parity_py  # noqa: E402
from swc import check, demos, detector, fixtures as FX, render  # noqa: E402
from swc import loss_estimate as L  # noqa: E402
from swc import parse_block as P  # noqa: E402
from swc import report_format as RF  # noqa: E402
from swc import rpc, scan  # noqa: E402
from swc.base58 import encode_base58  # noqa: E402
from swc.constants import UNCHECKED_MESSAGE, WSOL_MINT  # noqa: E402
from swc.secret_guard import guard_input, inspect_secret_input, validate_public_input  # noqa: E402
from cryptography.hazmat.primitives import serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: E402

SEED = " ".join(["abandon"] * 11 + ["about"])  # fixture words, not a real wallet


def keypair(seed_byte):
    k = Ed25519PrivateKey.from_private_bytes(bytes([seed_byte]) * 32)
    pub = k.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return encode_base58(bytes([seed_byte]) * 32 + pub), encode_base58(pub)


class DetectorTests(unittest.TestCase):
    def test_flags_same_block_sandwich_by_index(self):
        r = detector.find_sandwich_in_block(FX.make_sandwich_block(), FX.SIG_VICTIM, 150)
        self.assertEqual(r["status"], "sandwiched")
        self.assertEqual((r["hit"]["frontRunIndex"], r["hit"]["victimIndex"], r["hit"]["backRunIndex"]), (491, 495, 647))
        self.assertTrue(0.1 < r["hit"]["botProfitSol"] < 0.11)

    def test_clean_swap(self):
        r = detector.find_sandwich_in_block(FX.make_clean_block(), FX.SIG_CLEAN, 150)
        self.assertEqual(r["status"], "clean")
        self.assertIsNone(r["hit"])

    def test_rejects_arb_and_quote_routing(self):
        r = detector.find_sandwich_in_block(FX.make_arb_noise_block(), FX.SIG_VICTIM, 150)
        self.assertEqual(r["status"], "clean")

    def test_rejects_out_of_order(self):
        r = detector.find_sandwich_in_block(FX.make_out_of_order_block(), FX.SIG_VICTIM, 150)
        self.assertEqual(r["status"], "clean")

    def test_missing_or_incomplete_is_unchecked(self):
        m = detector.check_victim_against_block(None, 1, FX.SIG_VICTIM, True)
        self.assertEqual((m["status"], m["message"]), ("unchecked", UNCHECKED_MESSAGE))
        i = detector.find_sandwich_in_block(FX.make_incomplete_block(), FX.SIG_VICTIM)
        self.assertEqual((i["status"], i["message"]), ("unchecked", UNCHECKED_MESSAGE))

    def test_loss_is_labelled_estimate(self):
        e = L.estimate_mev_loss(0.103, 150)
        self.assertEqual(e["label"], "Estimated MEV loss")
        self.assertAlmostEqual(e["estimatedUsd"], 15.45, places=6)
        self.assertIn("estimate", e["note"].lower())


class V2FixTests(unittest.TestCase):
    def test_v0_loaded_addresses_appended_in_order(self):
        raw = {"meta": {"err": None, "fee": 5000, "preBalances": [2_000_000_000, 10, 20, 30],
                       "postBalances": [1_000_000_000, 10, 20, 40],
                       "loadedAddresses": {"writable": [FX.DEMO_VAULT_TOKEN, FX.DEMO_VAULT_QUOTE],
                                           "readonly": [FX.DEMO_POOL]},
                       "preTokenBalances": [
                           {"accountIndex": 1, "mint": FX.DEMO_TOKEN, "owner": FX.DEMO_VICTIM,
                            "uiTokenAmount": {"amount": "0", "decimals": 6, "uiAmount": 0}},
                           {"accountIndex": 2, "mint": WSOL_MINT, "owner": FX.DEMO_POOL,
                            "uiTokenAmount": {"amount": "0", "decimals": 9, "uiAmount": 0}}],
                       "postTokenBalances": [
                           {"accountIndex": 1, "mint": FX.DEMO_TOKEN, "owner": FX.DEMO_VICTIM,
                            "uiTokenAmount": {"amount": "1000000", "decimals": 6, "uiAmount": 1}},
                           {"accountIndex": 2, "mint": WSOL_MINT, "owner": FX.DEMO_POOL,
                            "uiTokenAmount": {"amount": "1000000000", "decimals": 9, "uiAmount": 1}}]},
               "transaction": {"signatures": ["LiveSig111111111111111111111111111111111111111111111111111111111111"],
                               "message": {"accountKeys": [FX.DEMO_VICTIM]}}}
        p = P.parse_rpc_transaction(raw, 9)
        self.assertEqual(p["accountKeys"], [FX.DEMO_VICTIM, FX.DEMO_VAULT_TOKEN, FX.DEMO_VAULT_QUOTE, FX.DEMO_POOL])
        self.assertTrue(any(d["account"] == FX.DEMO_VAULT_TOKEN for d in p["tokenDeltas"]))
        self.assertFalse(any(d["account"].startswith("idx:") for d in p["tokenDeltas"]))
        self.assertEqual(p["solDeltaLamports"][FX.DEMO_VICTIM], -1_000_000_000)
        self.assertEqual(p["solDeltaLamports"][FX.DEMO_POOL], 10)

    def test_partial_with_hits_keeps_sandwiched_headline(self):
        self.assertIn("sandwiches found", detector.coverage_headline("partial", 2))
        self.assertIn("couldn't be checked", detector.coverage_headline("partial", 2))
        self.assertIn("sandwich pattern", detector.coverage_summary("partial", 1, 4))
        row = RF.format_check_row({"status": "unchecked", "message": "x", "slot": None, "victimSignature": "",
                                   "victimIndex": None, "hit": None})
        self.assertNotIn("slot ?", row)

    def test_usdc_only_hero_without_leading_zero_sol(self):
        h = L.format_hero_loss([{"estimatedLossSol": 0, "estimatedLossUsd": 12.34}])
        self.assertFalse(h["amount"].startswith("0 SOL"))
        self.assertIn("12.34", h["amount"])

    def test_hero_sums_all_hits(self):
        h = L.format_hero_loss([{"estimatedLossSol": 0.1, "estimatedLossUsd": 15},
                                {"estimatedLossSol": 0.05, "estimatedLossUsd": 7.5}])
        self.assertIn("0.15 SOL", h["amount"])
        self.assertIn("$22.50", h["amount"])
        self.assertIn("Total across 2 sandwiches", h["detail"])

    def test_sub_cent_usd(self):
        self.assertEqual(L.format_usd(0.0004), "$0.0004")

    def test_sell_side_wording(self):
        r = detector.find_sandwich_in_block(FX.make_sell_sandwich_block(), FX.SIG_VICTIM, 150)
        self.assertEqual(r["status"], "sandwiched")
        self.assertEqual(r["hit"]["victimDirection"], "sell")
        self.assertIn("sold right before", r["message"])
        self.assertIn("sold before and bought back after", " ".join(r["hit"]["heuristics"]))
        self.assertEqual(r["hit"]["attacker"], FX.DEMO_ATTACKER)

    def test_pool_filter_without_symbol(self):
        self.assertEqual(scan.pool_scan_token_filter(FX.DEMO_TOKEN, "PoolResolved111111111111111111111111111111"),
                         FX.DEMO_TOKEN)
        self.assertIsNone(scan.pool_scan_token_filter(FX.DEMO_POOL, FX.DEMO_POOL))

    def test_pool_scan_prices_with_sol_usd(self):
        def gecko(url, payload=None, timeout=18):
            if "/pools/" in url:
                return 200, {"data": {"attributes": {"name": "Micro Cap", "address": "PoolResolved111111111111111111111111111111",
                                                    "base_token_price_usd": "0.0004"}}}  # nosec B105 - public price fixture
            return 200, {"data": {"attributes": {"price_usd": "150"}}}
        res = scan.load_pool_scan_inputs("TokenMint111111111111111111111111111111111", gecko)
        self.assertEqual(res["resolved"]["context"]["priceUsd"], 0.0004)
        self.assertEqual(res["solUsd"], 150)

    def test_no_swaps_status(self):
        self.assertEqual(detector.coverage_headline("no_swaps", 0), "No recent swaps found")
        self.assertNotIn("Couldn't check", detector.coverage_summary("no_swaps", 0, 0))

    def test_demo_ids_not_links(self):
        self.assertFalse(RF.should_link_explorer("demo"))
        self.assertTrue(RF.should_link_explorer("live"))


class SecretGuardTests(unittest.TestCase):
    def test_v2_seed_phrases(self):
        self.assertEqual(inspect_secret_input(SEED), "seed_phrase")
        self.assertTrue(inspect_secret_input(SEED + " " + SEED))

    def test_v2_json_keypair(self):
        self.assertEqual(inspect_secret_input(json.dumps(list(range(64)))), "json_keypair")

    def test_v2_base58_private_key_not_public(self):
        kp, addr = keypair(7)
        self.assertEqual(inspect_secret_input(kp), "private_key")
        v = validate_public_input(kp, "signature")
        self.assertFalse(v["ok"])
        self.assertEqual(v["reason"], "secret")
        self.assertIsNone(inspect_secret_input(addr))

    def test_public_signature_allowed(self):
        s = encode_base58(bytes([9]) * 64)
        g = guard_input(s)
        self.assertTrue(g["ok"], g)
        self.assertEqual(g["mode"], "transaction")
        g = guard_input("https://solscan.io/tx/" + s)
        self.assertTrue(g["ok"], g)
        self.assertEqual((g["mode"], g["value"]), ("transaction", s))

    def test_hardened_refusals(self):
        kp, _ = keypair(3)
        cases = {
            "numbered": " ".join("%d. %s" % (i + 1, w) for i, w in enumerate(SEED.split())),
            "numbered dash": " ".join("%d- %s" % (i + 1, w) for i, w in enumerate(SEED.split())),
            "prose": "my seed phrase is " + SEED,
            "hex": "a" * 64,
            "pem": "-" * 5 + "BEGIN PRIVATE KEY" + "-" * 5,
            "xprv": "xprv9s21ZrQH143K3QTDL4LXw2F7HEK3wJUD2nW2nRk4stbPy6cq3jPPqjiChkVvvNKmPGJxWUtg6LnF5kejMRNNU3TGtRBeJgk33yuGBxrMPHi",
            "json object": json.dumps({"secretKey": [7] * 64}),
            "keypair in link": "https://example.com/?k=" + kp,
            "keypair after mode word": "tx " + kp,
        }
        for label, text in cases.items():
            g = guard_input(text)
            self.assertFalse(g["ok"], label)
            self.assertNotEqual(g["kind"], "invalid", label)

    def test_modes_and_links(self):
        _, addr = keypair(5)
        self.assertEqual(guard_input(addr)["mode"], "wallet")
        self.assertEqual(guard_input("pool " + addr)["mode"], "pool")
        self.assertEqual(guard_input("token " + addr)["mode"], "pool")
        self.assertEqual(guard_input("wallet " + addr)["mode"], "wallet")
        self.assertEqual(guard_input("https://solscan.io/token/" + addr)["mode"], "pool")
        self.assertEqual(guard_input("https://solscan.io/account/" + addr)["mode"], "wallet")
        self.assertFalse(guard_input("tx " + addr)["ok"])


class RpcTests(unittest.TestCase):
    def test_fallback_to_second_rpc(self):
        calls = []

        def t(url, payload=None, timeout=18):
            calls.append(url)
            if "mainnet-beta" in url:  # health fix Dec 29 2026: mainnet-beta is now the primary
                return 503, {"error": "nope"}
            return 200, {"jsonrpc": "2.0", "id": 1, "result": "ok"}
        self.assertEqual(rpc.rpc_call("getBlock", [], transport=t), "ok")
        self.assertEqual(len(calls), 2)

    def test_rate_limit_after_both_fail(self):
        def t(url, payload=None, timeout=18):
            return 429, {"error": "slow down"}
        with self.assertRaises(rpc.RpcError) as cm:
            rpc.rpc_call("getBlock", [], transport=t)
        self.assertEqual(cm.exception.kind, "rate_limited")

    def test_write_methods_refused(self):
        with self.assertRaises(rpc.RpcError):
            rpc.rpc_call("sendTransaction", [])

    def test_host_allow_list(self):
        with self.assertRaises(rpc.RpcError):
            rpc.http_json("https://evil.example.com/", {})
        with self.assertRaises(rpc.RpcError):
            rpc.http_json("http://solana-rpc.publicnode.com/", {})


class CheckAndRenderTests(unittest.TestCase):
    def test_demos(self):
        for d, want in (("sandwich", "Yes \u2014 this swap was sandwiched"), ("clean", "No sandwich found"),
                        ("partial", "Couldn't check")):
            out = check.run_check("demo " + d)
            self.assertEqual(out["status"], "report")
            text = render.render(out)
            self.assertIn(want, text)
            self.assertIn("Example / Verified Replay Data", text)
            self.assertNotIn("http", text)
            self.assertIn("not financial advice", text)

    def test_usage_and_demo_list(self):
        self.assertEqual(check.run_check("")["status"], "usage")
        self.assertEqual(check.run_check("demo")["status"], "demo-list")
        self.assertIn("/sandwichcheck", render.render(check.run_check("")))

    def test_secret_blocked_before_network(self):
        def boom(*a, **k):
            raise AssertionError("network called")
        out = check.run_check(SEED, transport=boom, gecko=boom)
        self.assertEqual(out["status"], "blocked")
        self.assertNotIn("abandon", render.render(out))

    def test_invalid(self):
        self.assertEqual(check.run_check("hello")["status"], "invalid")

    def test_demo_reports_match_v2(self):
        self.assertEqual(demos.run_demo("sandwich")["hits"][0]["frontRunIndex"], 491)


class ParityTests(unittest.TestCase):
    def test_parity_with_approved_v2(self):
        with gzip.open(os.path.join(HERE, "parity_cases.json.gz"), "rt") as f:
            cases = json.load(f)
        with open(os.path.join(HERE, "parity_reference_output.json")) as f:
            ref = json.load(f)
        py = json.loads(json.dumps(parity_py.run(cases)))

        def norm(x):
            if isinstance(x, float) and x.is_integer():
                return int(x)
            if isinstance(x, dict):
                return {k: norm(v) for k, v in x.items()}
            if isinstance(x, list):
                return [norm(v) for v in x]
            return x
        total = bad = 0
        for k in ref:
            a, b = ref[k], py[k]
            items = list(a.items()) if isinstance(a, dict) else list(enumerate(a))
            for i, x in items:
                y = b[i]
                total += 1
                if k in ("secret", "validate"):
                    x = {kk: vv for kk, vv in x.items() if kk != "message"}
                    y = {kk: vv for kk, vv in y.items() if kk != "message"}
                if norm(x) != norm(y):
                    bad += 1
        print("parity checks: %d, mismatches: %d" % (total, bad))
        self.assertGreater(total, 1000)
        self.assertEqual(bad, 0)


if __name__ == "__main__":
    unittest.main(verbosity=1)
