#!/usr/bin/env python3
"""Offline unit tests for lend-health (Python port of the approved v2 web app). Uses saved live samples, no network."""
import copy
import glob
import json
import math
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from lh import check as C  # noqa: E402
from lh import fmt as FMT  # noqa: E402
from lh import guard as G  # noqa: E402
from lh import health as H  # noqa: E402
from lh import mathx as M  # noqa: E402
from lh import net as NET  # noqa: E402
from lh.vault import is_correlated_vault  # noqa: E402

SAMPLES = os.path.join(ROOT, "samples")
W_SOL = "HQYw7QyYPgx89KpQCPQpMqxacJbMfyyekx6hcTLsR91T"
W_LOOP = "7FjhNkeoyDy9oVT56oMYFZMJniPfHEmk1G36wiCQtsQp"


def load(w):
    with open(os.path.join(SAMPLES, "pos_%s.json" % w), encoding="utf-8") as f:
        return json.load(f)


def fake(data):
    def f(wallet):
        return copy.deepcopy(data)
    return f


class GuardTests(unittest.TestCase):
    def test_valid_wallet(self):
        self.assertEqual(G.inspect_wallet_input("  %s " % W_SOL), {"ok": True, "wallet": W_SOL})

    def test_empty(self):
        r = G.inspect_wallet_input("   ")
        self.assertFalse(r["ok"])
        self.assertFalse(r["refused_private"])

    def test_seed_phrase_blocked(self):
        seed = " ".join(["abandon"] * 11 + ["about"])
        r = G.inspect_wallet_input(seed)
        self.assertFalse(r["ok"])
        self.assertTrue(r["refused_private"])
        self.assertNotIn("abandon", r["reason"])

    def test_numbered_seed_phrase_blocked(self):
        seed = " ".join("%d. %s" % (i + 1, w) for i, w in enumerate(["legal"] * 12))
        self.assertTrue(G.inspect_wallet_input(seed)["refused_private"])

    def test_base58_private_key_blocked(self):
        r = G.inspect_wallet_input("1" * 0 + "5" * 88)
        self.assertTrue(r["refused_private"])

    def test_hex_private_key_blocked(self):
        self.assertTrue(G.inspect_wallet_input("a" * 64)["refused_private"])
        self.assertTrue(G.inspect_wallet_input("0x" + "b" * 128)["refused_private"])

    def test_json_keypair_blocked(self):
        self.assertTrue(G.inspect_wallet_input(json.dumps(list(range(64))))["refused_private"])
        self.assertTrue(G.inspect_wallet_input(json.dumps({"secretKey": list(range(64))}))["refused_private"])

    def test_invalid_address(self):
        for bad in ("hello", "0OIl" * 10, W_SOL + "111111"):
            r = G.inspect_wallet_input(bad)
            self.assertFalse(r["ok"], bad)
            self.assertFalse(r["refused_private"], bad)

    def test_blocked_secret_never_calls_network(self):
        calls = []
        res = C.check(" ".join(["abandon"] * 12), fetcher=lambda w: calls.append(w) or [])
        self.assertEqual(res["status"], "bad_input")
        self.assertEqual(calls, [])


class MathTests(unittest.TestCase):
    def test_scales(self):
        self.assertAlmostEqual(M.param_to_percent("850"), 85.0)
        self.assertAlmostEqual(M.bps_to_percent("100"), 1.0)
        self.assertAlmostEqual(M.bps_to_percent("10"), 0.1)
        self.assertAlmostEqual(M.bps_to_percent("300"), 3.0)
        self.assertAlmostEqual(M.bps_to_percent("500"), 5.0)

    def test_drop_buffer_edges(self):
        self.assertEqual(M.drop_buffer(0, 0.85), 1)
        self.assertEqual(M.drop_buffer(math.inf, 0.85), 0)
        self.assertEqual(M.drop_buffer(0.5, 0), 0)

    def test_bands(self):
        self.assertEqual(M.classify_health(0.5, 0.85, False)["band"], "safe")
        self.assertEqual(M.classify_health(0.65, 0.85, False)["band"], "watch")
        self.assertEqual(M.classify_health(0.80, 0.85, False)["band"], "danger")
        self.assertEqual(M.classify_health(0.86, 0.85, False)["band"], "liquidatable")
        self.assertEqual(M.classify_health(0.10, 0.85, True)["label"], "Liquidated")

    def test_ltv_infinite_when_no_collateral(self):
        self.assertEqual(M.loan_to_value(0, 5, 1.0), math.inf)
        self.assertEqual(M.loan_to_value(5, 0, 1.0), 0)

    def test_formatting(self):
        self.assertEqual(M.format_usd(1747.7), "$1,747.70")
        self.assertEqual(M.format_amount(1320.5657), "1,320.57")
        self.assertEqual(M.format_amount(0), "0")
        self.assertEqual(M.format_pct(56.429), "56.43%")

    def test_worst_band(self):
        self.assertEqual(M.worst_band(["safe", "danger", "watch"]), "danger")
        self.assertIsNone(M.worst_band([]))


class SampleTests(unittest.TestCase):
    def test_samples_exist(self):
        self.assertGreaterEqual(len(glob.glob(os.path.join(SAMPLES, "pos_*.json"))), 4)

    def test_sol_usdc_sample(self):
        res = C.check(W_SOL, fetcher=fake(load(W_SOL)))
        self.assertEqual(res["status"], "ok")
        self.assertEqual(len(res["positions"]), 1)  # supply-only rows ignored
        h = res["positions"][0]
        self.assertEqual(h["verdict"]["band"], "safe")
        self.assertAlmostEqual(h["ltv_pct"], 56.429371, places=4)
        self.assertAlmostEqual(h["liquidation_penalty_pct"], 1.0)
        self.assertFalse(h["correlated"])
        self.assertIn("SOL would have to fall about 33.61%", h["summary"])

    def test_loop_sample_danger_correlated(self):
        res = C.check(W_LOOP, fetcher=fake(load(W_LOOP)))
        h = res["positions"][0]
        self.assertEqual(h["verdict"]["band"], "danger")
        self.assertTrue(h["correlated"])
        self.assertAlmostEqual(h["liquidation_penalty_pct"], 0.1)
        self.assertEqual([s["crosses"] for s in h["stress"]], [False, True, True])
        text = FMT.render(res)
        self.assertIn("Danger Zone", text)
        self.assertIn("Liquidation ratio", text)

    def test_supply_only_wallet_is_no_borrows(self):
        data = [p for p in load(W_SOL) if p.get("isSupplyPosition")]
        res = C.check(W_SOL, fetcher=fake(data))
        self.assertEqual(res["status"], "no_borrows")
        self.assertIn(H.NO_ACTIVE_BORROWS, FMT.render(res))

    def test_liquidated_flag(self):
        data = load(W_SOL)
        for p in data:
            if not p.get("isSupplyPosition"):
                p["isLiquidated"] = True
        res = C.check(W_SOL, fetcher=fake(data))
        self.assertEqual(res["overall"], "liquidatable")
        self.assertIn("marks this position as liquidated", FMT.render(res))

    def test_past_threshold(self):
        data = load(W_SOL)
        for p in data:
            if not p.get("isSupplyPosition"):
                p["borrow"] = str(int(p["supply"]) * 2)
        res = C.check(W_SOL, fetcher=fake(data))
        self.assertEqual(res["overall"], "liquidatable")

    def test_upstream_error(self):
        def boom(w):
            raise NET.NetError("down")
        res = C.check(W_SOL, fetcher=boom)
        self.assertEqual(res["status"], "upstream_error")
        self.assertIn("Couldn't read Jupiter Lend", FMT.render(res))

    def test_bad_shape(self):
        res = C.check(W_SOL, fetcher=lambda w: {"oops": 1})
        self.assertEqual(res["status"], "upstream_error")

    def test_multiple_positions_sorted_worst_first(self):
        a = [p for p in load(W_SOL) if not p.get("isSupplyPosition")]
        b = load(W_LOOP)
        res = C.check(W_SOL, fetcher=fake(a + b))
        self.assertEqual([h["verdict"]["band"] for h in res["positions"]], ["danger", "safe"])
        self.assertEqual(res["overall"], "danger")


class OutputSafetyTests(unittest.TestCase):
    def test_render_label_safe(self):
        for w in (W_SOL, W_LOOP):
            text = FMT.render(C.check(w, fetcher=fake(load(w))))
            self.assertNotIn("@", text)
            self.assertNotIn("http", text)
            self.assertLessEqual(len(text), 4096)
            self.assertIn(FMT.NFA, text)

    def test_malicious_symbol_sanitized(self):
        data = load(W_SOL)
        for p in data:
            p["vault"]["supplyToken"]["uiSymbol"] = "@evil.site SOL"
        text = FMT.render(C.check(W_SOL, fetcher=fake(data)))
        self.assertNotIn("@", text)
        self.assertNotIn("evil.site", text)

    def test_usage(self):
        self.assertIn("/lendhealth", FMT.usage())
        self.assertIn("PUBLIC", FMT.usage())

    def test_correlated_detection(self):
        self.assertTrue(is_correlated_vault(load(W_LOOP)[0]["vault"]))
        self.assertFalse(is_correlated_vault([p for p in load(W_SOL) if not p.get("isSupplyPosition")][0]["vault"]))


class NetTests(unittest.TestCase):
    def test_rejects_non_allowlisted(self):
        for url in ("http://lite-api.jup.ag/x", "https://evil.example/x", "https://lite-api.jup.ag:444/x",
                    "https://u:p@lite-api.jup.ag/x"):
            with self.assertRaises(NET.NetError):
                NET.get_json(url)

    def test_rejects_bad_wallet_before_request(self):
        with self.assertRaises(NET.NetError):
            NET.fetch_positions("../etc")


if __name__ == "__main__":
    unittest.main(verbosity=2)
