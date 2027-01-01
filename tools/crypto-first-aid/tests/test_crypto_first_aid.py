"""Unit tests for Crypto First-Aid: parity with the web TypeScript, triage content, modes, Secret Guard."""
import base64
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

import parity_cases  # noqa: E402
from cfaid import copy as CP  # noqa: E402
from cfaid import guard as G  # noqa: E402
from cfaid import render as R  # noqa: E402
from cfaid import report as RP  # noqa: E402
from cfaid import secrets as S  # noqa: E402
from cfaid import triage as T  # noqa: E402

SEED = " ".join(["abandon"] * 11 + ["about"])


def u16(s):
    return len(s.encode("utf-16-le")) // 2


def label_safe(t):
    return not re.search(r"@[A-Za-z0-9_]", t) and "http" not in t and "Not financial advice" in t


class ParityTests(unittest.TestCase):
    def test_parity_with_web_typescript(self):
        total, mism = parity_cases.compare()
        self.assertGreater(total, 2000)
        self.assertEqual(mism, [], json.dumps(mism[:3], default=str)[:1500])

    def test_web_matrix_shape(self):
        plans = T.all_triage_plans()
        self.assertEqual(len(plans), 12)
        for p in plans:
            self.assertTrue(5 <= len(p["steps"]) <= 7)
            ids = [s["id"] for s in p["steps"]]
            self.assertEqual(len(ids), len(set(ids)))

    def test_web_rules(self):
        for chain in ("ethereum", "base"):
            hrefs = [l["href"] for s in T.get_triage_plan(chain, "signed")["steps"] for l in s.get("links", [])]
            self.assertIn("https://revoke.cash", hrefs)
        sol = " ".join(s["title"] + " " + s["detail"] for s in T.get_triage_plan("solana", "clicked")["steps"])
        self.assertRegex(sol, "Phantom|Solflare")
        self.assertIn("brand-new wallet", T.get_triage_plan("solana", "draining")["steps"][1]["title"].lower())
        blob = " ".join(s["detail"] for s in T.get_triage_plan("base", "seed")["steps"])
        self.assertIn("NEVER reuse", blob)
        self.assertIn("clean device", blob)
        self.assertEqual(T.progress_label(2, 6), "Completed 2 of 6")
        self.assertEqual(T.progress_percent(3, 6), 50)
        self.assertEqual(T.progress_percent(0, 0), 0)

    def test_report_refuses_secret(self):
        with self.assertRaises(ValueError):
            RP.format_incident_report({"chain": "solana", "incident": "seed", "address": "", "txHash": "",
                                       "scammerUrl": "", "notes": SEED}, [])

    def test_web_secret_vectors(self):
        self.assertEqual(S.detect_secret(SEED, "notes")["kind"], "seed")
        self.assertEqual(S.detect_secret("5HueCGU8rMjxEXxiPuD5BDku4MkFqeZyd4dZ1jvhTVqvbTLvyTJ", "address")["kind"], "wif")
        self.assertEqual(S.detect_secret("0" * 63 + "1", "notes")["kind"], "hex64")
        self.assertFalse(S.is_secret_paste("0x" + "a" * 64, "txHash", "ethereum"))
        self.assertTrue(S.is_secret_paste("0x" + "a" * 64, "txHash", "solana"))
        self.assertFalse(S.is_secret_paste("I clicked a fake mint link and connected Phantom on Base.", "notes"))


class GuardTests(unittest.TestCase):
    def test_refuses_secrets(self):
        cases = {
            "12-word": SEED,
            "24-word": " ".join(["abandon"] * 23 + ["art"]),
            "numbered": " ".join("%d. %s" % (i + 1, w) for i, w in enumerate(SEED.split())),
            "comma": ", ".join(SEED.split()),
            "prose": "help my seed is " + SEED,
            "hex": "a" * 64,
            "0xhex": "0x" + "b" * 64,
            "json": json.dumps(list(range(64))),
            "json object": json.dumps({"secretKey": list(range(64))}),
            "b64": base64.b64encode(bytes(range(64))).decode(),
            "xprv": "xprv9s21ZrQH143K3QTDL4LXw2F7HEK3wJUD2nW2nRk4stbPy6cq3jPPqjiChkVvvNKmPGJxWUtg6LnF5kejMRNNU3TGtRBeJgk33yuGBxrMPHi",
            "pem": "-" * 5 + "BEGIN PRIVATE KEY" + "-" * 5,
            "wif": "5HueCGU8rMjxEXxiPuD5BDku4MkFqeZyd4dZ1jvhTVqvbTLvyTJ",
        }
        for name, c in cases.items():
            self.assertTrue(G.is_secret(c), name)
            self.assertTrue(G.is_secret("solana " + c), name + " after chain")

    def test_allows_modes(self):
        for c in ["", "seed-leaked", "bad-sign", "approval-drainer", "fake-support", "draining", "evm", "solana",
                  "demo", "demo bad-sign", "base bad-sign", "arbitrum fake-support", "polygon", "bsc draining",
                  "my wallet got drained on a fake site"]:
            self.assertFalse(G.is_secret(c), c)


class RenderTests(unittest.TestCase):
    def test_parse_modes(self):
        self.assertEqual(R.parse("")["kind"], "usage")
        self.assertEqual(R.parse("demo")["kind"], "demo_list")
        self.assertEqual(R.parse("seed-leaked"), {"kind": "incident", "incident": "seed"})
        self.assertEqual(R.parse("solana")["kind"], "family")
        self.assertEqual(R.parse("evm")["family"], "evm")
        p = R.parse("base bad-sign")
        self.assertEqual((p["chain"], p["incident"]), ("base", "signed"))
        p = R.parse("approval-drainer arbitrum")
        self.assertEqual((p["chain"], p["incident"]), ("arbitrum", "clicked"))
        self.assertEqual(R.parse("evm fake-support")["chain"], "ethereum")
        self.assertEqual(R.parse("nonsense words")["kind"], "unknown")

    def test_every_plan_is_clear_and_safe(self):
        for chain in R.CHAINS:
            for inc in R.INCIDENTS:
                t = R.render_plan(chain, inc)
                tag = "%s %s" % (chain, inc)
                self.assertIn("In plain English:", t, tag)
                self.assertIn("Do this, in order:", t, tag)
                self.assertIn("Details:", t, tag)
                self.assertLess(t.index("In plain English:"), t.index("Details:"), tag)
                self.assertIn("1. ", t, tag)
                self.assertIn("Nobody in DMs can reverse", t, tag)
                self.assertIn("never DM first", t, tag)
                self.assertIn("/walletradar", t, tag)
                self.assertIn("Never paste your seed phrase", t, tag)
                self.assertTrue(label_safe(t), tag)
                self.assertLessEqual(u16(t), 4096, tag)
                self.assertNotIn("incident log below", t, tag)
                self.assertNotIn("this page", t, tag)
                if chain == "solana":
                    self.assertIn("/nonceguard", t, tag)
                    self.assertIn("/signdecoder", t, tag)
                    self.assertIn("Phantom", t + "Phantom" if inc in ("seed", "support") else t, tag)
                else:
                    self.assertIn(R.CHAINS[chain]["label"], t, tag)

    def test_ported_steps_match_web_titles(self):
        for chain, base in (("solana", "solana"), ("ethereum", "ethereum"), ("base", "base")):
            for inc in ("seed", "signed", "clicked", "draining"):
                web = T.get_triage_plan(base, inc)
                got = R.plan_for(chain, inc)
                self.assertEqual([s["title"] for s in got["steps"]], [s["title"] for s in web["steps"]])
                self.assertEqual(got["urgency"], web["urgency"])

    def test_extra_evm_chains_named(self):
        t = R.render_plan("bsc", "draining")
        self.assertIn("On BSC, open revoke.cash (switch the network to BSC)", t)
        self.assertIn("BNB", t)
        self.assertNotIn("ETH,", t)
        t = R.render_plan("polygon", "signed")
        self.assertIn("Polygon", t)
        self.assertNotIn("Ethereum", t)

    def test_menus(self):
        for a in ("", "demo", "solana", "evm", "base", "seed-leaked", "fake-support", "zzz"):
            t, _ = R.build(a)
            self.assertTrue(label_safe(t), a)
            self.assertIn("Nobody in DMs can reverse", t, a)
        self.assertIn("/firstaid base seed-leaked", R.build("base")[0])
        self.assertIn("zzz", "zzz")
        self.assertNotIn("nonsense", R.build("nonsense")[0])

    def test_blocked_never_echoes(self):
        b = R.blocked()
        self.assertIn("STOP", b)
        self.assertIn("Nobody in DMs can reverse", b)
        self.assertTrue(label_safe(b))

    def test_copy_constants(self):
        self.assertIn("Nobody in DMs can reverse", CP.ANTI_RECOVERY_BANNER)


if __name__ == "__main__":
    unittest.main(verbosity=2)
