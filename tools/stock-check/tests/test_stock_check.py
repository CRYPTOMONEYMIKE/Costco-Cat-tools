#!/usr/bin/env python3
"""Offline unit tests for stock-check, using saved live samples (samples/, Dec 25 2026). No network."""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from sc import check as C  # noqa: E402
from sc import fmt as F  # noqa: E402
from sc import net as NET  # noqa: E402
from sc.guard import inspect_input  # noqa: E402

S = os.path.join(ROOT, "samples")
TSLAX = "XsDoVfqeBukxuZHWhdvWHBhgEHjGNst4MLodqsJHzoB"
NVDA_COPY = "CcbcfCwriT3xXuVi6y71t8e6fKt7trshEYqwH6Cmpump"
CCAT = "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH"


def search_fixture(q):
    path = os.path.join(S, "search_%s.json" % q)
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def mint_fixture(m):
    with open(os.path.join(S, "mint_%s.json" % m), encoding="utf-8") as f:
        d = json.load(f)
    v = d["result"]["value"]
    if v is None:
        return None
    parsed = v["data"]["parsed"]
    if parsed.get("type") != "mint":
        raise ValueError("not a mint")
    return {"owner": v["owner"], "info": parsed["info"]}


def down(*a, **k):
    raise NET.NetError("down")


class Guard(unittest.TestCase):
    def test_ticker(self):
        self.assertEqual(inspect_input("TSLAx"), {"ok": True, "kind": "ticker", "value": "TSLAx"})
        self.assertEqual(inspect_input("$NVDAx")["value"], "NVDAx")
        self.assertEqual(inspect_input("$ TSLAx")["value"], "TSLAx")

    def test_mint(self):
        self.assertEqual(inspect_input(TSLAX)["kind"], "mint")

    def test_empty_is_usage(self):
        g = inspect_input("")
        self.assertFalse(g["ok"])
        self.assertEqual(g["reason"], "usage")

    def test_seed_refused(self):
        g = inspect_input("abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about")
        self.assertTrue(g["refused_private"])
        self.assertNotIn("abandon", g["reason"])

    def test_hex_key_refused(self):
        self.assertTrue(inspect_input("a" * 64)["refused_private"])

    def test_base58_key_refused(self):
        self.assertTrue(inspect_input("5" * 88)["refused_private"])

    def test_json_keypair_refused(self):
        self.assertTrue(inspect_input(json.dumps(list(range(64))))["refused_private"])

    def test_bad_chars(self):
        self.assertFalse(inspect_input("TSLA/x")["ok"])
        self.assertFalse(inspect_input("one two three")["ok"])

    def test_bad_address(self):
        g = inspect_input("1" * 40)
        self.assertFalse(g["ok"])
        self.assertIn("not a valid", g["reason"])

    def test_too_long(self):
        self.assertFalse(inspect_input("x" * 500)["ok"])


class Skeleton(unittest.TestCase):
    def test_case(self):
        self.assertEqual(C.skeleton("TSLAX"), C.skeleton("TSLAx"))

    def test_hidden_chars(self):
        self.assertEqual(C.skeleton("TSLA\u200bx"), "tslax")
        self.assertTrue(C.has_odd_chars("TSLA\u200bx"))
        self.assertFalse(C.has_odd_chars("TSLAx"))

    def test_cyrillic(self):
        self.assertEqual(C.skeleton("TSL\u0410x"), "tslax")
        self.assertEqual(C.skeleton("TSLA\u0445"), "tslax")


class Ticker(unittest.TestCase):
    def test_tslax(self):
        r = C.check("TSLAx", fetch_search=search_fixture)
        self.assertEqual([v["mint"] for v in r["verified"]], [TSLAX])
        self.assertEqual(len(r["copies"]), 6)
        self.assertNotIn(TSLAX, [c["mint"] for c in r["copies"]])
        text = F.render(r)
        self.assertIn("REAL issuer token", text)
        self.assertIn(TSLAX, text)
        self.assertIn("NOT verified", text)

    def test_nvdax_many_copies(self):
        r = C.check("$NVDAx", fetch_search=search_fixture)
        self.assertEqual(r["verified"][0]["mint"], "Xsc9qvGR1efVDFGLrVsmkzv3qi45LTBjeUKSPmx9qEh")
        self.assertGreaterEqual(len(r["copies"]), 10)
        self.assertIn("more.", F.render(r))

    def test_bare_ticker_uses_x_version(self):
        r = C.check("TSLA", fetch_search=search_fixture)
        mints = [v["mint"] for v in r["verified"]]
        self.assertIn(TSLAX, mints)
        self.assertTrue(all(C.skeleton(c["symbol"]) == "tslax" for c in r["copies"]))
        self.assertNotIn("[name hidden]", "")  # sanity

    def test_similar_verified_not_copies(self):
        r = C.check("SPYx", fetch_search=search_fixture)
        self.assertEqual([v["symbol"] for v in r["verified"]], ["SPYx"])
        self.assertNotIn("pbSPYx", [c["symbol"] for c in r["copies"]])
        self.assertIn("SPRYx", [s["symbol"] for s in r["similar"]])
        self.assertNotIn("SPRYx", [v["symbol"] for v in r["verified"]])

    def test_lookalike_unicode_copy(self):
        base = search_fixture("TSLAx")
        fake = dict(base[1])
        fake["id"] = "FakeLookalike1111111111111111111111111111111"
        fake["symbol"] = "TSLA\u200b\u0445"
        r = C.check_ticker("TSLAx", fetch_search=lambda q: base + [fake])
        hit = [c for c in r["copies"] if c["mint"] == fake["id"]]
        self.assertEqual(len(hit), 1)
        self.assertTrue(hit[0]["odd_symbol"])
        self.assertIn("odd/hidden", F.render(r))

    def test_unknown_ticker(self):
        r = C.check("ZZZZx", fetch_search=lambda q: [])
        self.assertEqual(r["verified"], [])
        self.assertIn("No verified issuer token", F.render(r))

    def test_api_down_uses_known_list(self):
        r = C.check("TSLAx", fetch_search=down)
        self.assertTrue(r["unavailable"])
        self.assertEqual(r["verified"][0]["mint"], TSLAX)
        self.assertIn("unavailable", F.render(r))

    def test_api_down_unknown(self):
        r = C.check("ZZZZx", fetch_search=down)
        self.assertIn("Couldn't check", F.render(r))

    def test_known_list_fallback_when_missing(self):
        base = [t for t in search_fixture("TSLAx") if t["id"] != TSLAX]
        r = C.check_ticker("TSLAx", fetch_search=lambda q: base)
        self.assertEqual(r["verified"][0]["mint"], TSLAX)
        self.assertTrue(r["verified"][0].get("from_list"))


class Mint(unittest.TestCase):
    def test_real(self):
        r = C.check(TSLAX, fetch_search=search_fixture, fetch_mint=mint_fixture)
        self.assertEqual(r["verdict"], "verified")
        c = r["controls"]
        self.assertEqual(c["program"], "token-2022")
        self.assertTrue(c["mint_authority"] and c["freeze_authority"] and c["permanent_delegate"] and c["pausable"])
        text = F.render(r)
        self.assertIn("REAL", text)
        self.assertIn("expected", text)

    def test_copy(self):
        r = C.check(NVDA_COPY, fetch_search=search_fixture, fetch_mint=mint_fixture)
        self.assertEqual(r["verdict"], "copy")
        self.assertEqual(r["real"][0]["mint"], "Xsc9qvGR1efVDFGLrVsmkzv3qi45LTBjeUKSPmx9qEh")
        text = F.render(r)
        self.assertIn("NOT THE REAL ONE", text)
        self.assertIn("Xsc9qvGR1efVDFGLrVsmkzv3qi45LTBjeUKSPmx9qEh", text)

    def test_ccat_not_stock(self):
        r = C.check(CCAT, fetch_search=search_fixture, fetch_mint=mint_fixture)
        self.assertEqual(r["verdict"], "not_stock")
        self.assertEqual(r["controls"]["program"], "spl-token")

    def test_not_found(self):
        r = C.check_mint(NVDA_COPY, fetch_search=lambda q: [], fetch_mint=lambda m: None)
        self.assertEqual(r["verdict"], "not_found")

    def test_not_mint(self):
        def nm(m):
            raise ValueError("not a mint")
        r = C.check_mint(NVDA_COPY, fetch_search=lambda q: [], fetch_mint=nm)
        self.assertEqual(r["verdict"], "not_mint")

    def test_all_down(self):
        r = C.check_mint(NVDA_COPY, fetch_search=down, fetch_mint=down)
        self.assertEqual(r["verdict"], "could_not_verify")

    def test_known_real_even_if_down(self):
        r = C.check_mint(TSLAX, fetch_search=down, fetch_mint=down)
        self.assertEqual(r["verdict"], "verified")

    def test_copy_with_controls_warns(self):
        def acct(m):
            return {"owner": C.T22_OWNER, "info": {"mintAuthority": "Abc", "freezeAuthority": None,
                    "extensions": [{"extension": "tokenMetadata", "state": {"name": "NVIDIA xStock", "symbol": "NVDAx"}}]}}
        r = C.check_mint(NVDA_COPY, fetch_search=lambda q: [], fetch_mint=acct)
        self.assertEqual(r["verdict"], "copy")
        self.assertIn("issuer-style controls", F.render(r))


class Output(unittest.TestCase):
    def test_usage(self):
        self.assertIn("/stock TSLAx", F.render(C.check("")))

    def test_secret_not_echoed(self):
        words = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
        text = F.render(C.check(words))
        self.assertNotIn("abandon", text)
        self.assertIn("NOT checked", text)

    def test_label_safe(self):
        tok = {"id": "X" * 43, "symbol": "@TSLAx.fun", "name": "https://evil.example www t.me", "liquidity": 1}
        line = "\n".join(F._tok_line(F.C.summarize(tok) if hasattr(F, "C") else C.summarize(tok)))
        self.assertNotIn("@", line)
        self.assertNotIn("https://", line)
        self.assertNotIn(".fun", line)

    def test_crude_hidden(self):
        self.assertEqual(F.safe_name("Tight Slut Loves Anal"), "[name hidden]")
        self.assertEqual(F.safe_name("Analysis Coin"), "Analysis Coin")

    def test_length(self):
        for q in ("TSLAx", "NVDAx", "TSLA", "NVDA", "SPYx"):
            self.assertLess(len(F.render(C.check(q, fetch_search=search_fixture))), 4000)


class Net(unittest.TestCase):
    def test_allowlist(self):
        for url in ("http://lite-api.jup.ag/x", "https://evil.example/", "https://lite-api.jup.ag:8443/x",
                    "https://u:p@lite-api.jup.ag/"):
            with self.assertRaises(NET.NetError):
                NET._check_url(url)
        NET._check_url("https://lite-api.jup.ag/tokens/v2/search?query=TSLAx")

    def test_bad_query_rejected_before_network(self):
        with self.assertRaises(NET.NetError):
            NET.jup_search("a b/c?d")


if __name__ == "__main__":
    unittest.main(verbosity=2)
