"""Unit tests for Excess Rent Finder (offline; network mocked)."""
import base64
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from xrent import check, demos, excess, net, render, scan  # noqa: E402
from xrent.constants import SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM  # noqa: E402
from xrent.phishing import check_excess_url  # noqa: E402
from xrent.secret_guard import is_secret  # noqa: E402

OWNER = "39HzkK84tjWpv82YSz4j68toZcUwLArd87aBnxFFUEPw"
MINS = {165: 754_475, 170: 767_350, 182: 798_250, 191: 821_425}
OLD = 2_039_280


def row(pk, lamports, amount, space=165, program=SPL_TOKEN_PROGRAM, native=False, state="initialized",
        top_space=True, mint="Mint111111111111111111111111111111111111111"):
    info = {"mint": mint, "owner": OWNER, "state": state,
            "tokenAmount": {"amount": str(amount), "decimals": 6, "uiAmount": amount / 1e6}}
    if native:
        info["isNative"] = True
    e = {"pubkey": pk, "account": {"lamports": lamports, "owner": program, "space": space,
                                   "data": {"program": "spl-token", "parsed": {"info": info, "type": "account"}}}}
    if top_space:
        e["space"] = space
    return e


class MathTests(unittest.TestCase):
    def test_excess_basic(self):
        self.assertEqual(excess.excess_lamports(OLD, 754_475), OLD - 754_475)
        self.assertEqual(excess.excess_lamports(754_475, 754_475), 0)

    def test_excess_never_negative(self):
        self.assertEqual(excess.excess_lamports(100, 754_475), 0)
        self.assertEqual(excess.excess_lamports(None, 5), 0)
        self.assertEqual(excess.excess_lamports(5, None), 0)

    def test_split_held_vs_empty(self):
        accts = excess.parse_accounts([
            row("A1", OLD, 0),                 # empty, old deposit
            row("A2", OLD, 500),               # held, old deposit
            row("A3", 754_475, 0),             # empty, new minimum
            row("A4", 1_488_440, 900),         # held, partial excess
        ], SPL_TOKEN_PROGRAM)
        r = excess.build_excess_report(accts, MINS, 60.0)
        self.assertEqual(r["emptyExcessLamports"], OLD - 754_475)
        self.assertEqual(r["heldExcessLamports"], (OLD - 754_475) + (1_488_440 - 754_475))
        self.assertEqual(r["totalExcessLamports"], r["emptyExcessLamports"] + r["heldExcessLamports"])
        self.assertEqual(r["heldExcessCount"], 2)
        self.assertEqual(r["emptyExcessCount"], 1)
        self.assertEqual(r["emptyCount"], 2)
        # full closeable deposit of empty accounts includes the excess: never added to excess
        self.assertEqual(r["emptyFullLamports"], OLD + 754_475)
        self.assertGreater(r["emptyFullLamports"], r["emptyExcessLamports"])

    def test_usd(self):
        accts = excess.parse_accounts([row("A1", OLD, 5)], SPL_TOKEN_PROGRAM)
        r = excess.build_excess_report(accts, MINS, 50.0)
        self.assertAlmostEqual(r["totalExcessUsd"], (OLD - 754_475) / 1e9 * 50.0)
        r2 = excess.build_excess_report(accts, MINS, float("nan"))
        self.assertEqual(r2["totalExcessUsd"], 0)

    def test_token2022_sizes_use_actual_bytes(self):
        accts = excess.parse_accounts([
            row("T1", 1_513_840, 10, space=170, program=TOKEN_2022_PROGRAM),
            row("T2", 1_574_800, 10, space=182, program=TOKEN_2022_PROGRAM),
            row("T3", 767_350, 0, space=170, program=TOKEN_2022_PROGRAM),
        ], TOKEN_2022_PROGRAM)
        r = excess.build_excess_report(accts, MINS, 60.0)
        self.assertEqual(r["heldExcessLamports"], (1_513_840 - 767_350) + (1_574_800 - 798_250))
        self.assertEqual(r["token2022Count"], 3)
        self.assertEqual(r["splCount"], 0)
        self.assertEqual(r["sizes"], [170, 182])

    def test_space_fallbacks(self):
        e = row("S1", OLD, 0, top_space=False)
        self.assertEqual(excess.account_space(e, SPL_TOKEN_PROGRAM), 165)
        raw = base64.b64encode(bytes(182)).decode()
        e2 = {"pubkey": "S2", "account": {"lamports": 5, "data": [raw, "base64"]}}
        self.assertEqual(excess.account_space(e2, TOKEN_2022_PROGRAM), 182)
        e3 = {"pubkey": "S3", "account": {"lamports": 5, "data": ["!!", "base64"]}}
        self.assertEqual(excess.account_space(e3, TOKEN_2022_PROGRAM), 170)
        self.assertEqual(excess.account_space({"pubkey": "S4"}, SPL_TOKEN_PROGRAM), 165)

    def test_wrapped_sol_not_counted(self):
        accts = excess.parse_accounts([row("W1", 5_000_000_000, 4_997_960_720, native=True)], SPL_TOKEN_PROGRAM)
        r = excess.build_excess_report(accts, MINS, 60.0)
        self.assertEqual(r["totalExcessLamports"], 0)
        self.assertEqual(len(r["wrapped"]), 1)
        self.assertEqual(r["checkedCount"], 0)

    def test_unknown_minimum_skipped(self):
        accts = excess.parse_accounts([row("U1", OLD, 0, space=999), row("U2", OLD, 0)], SPL_TOKEN_PROGRAM)
        r = excess.build_excess_report(accts, MINS, 60.0)
        self.assertEqual(len(r["unknown"]), 1)
        self.assertEqual(r["totalExcessLamports"], OLD - 754_475)

    def test_frozen_counted(self):
        accts = excess.parse_accounts([row("F1", OLD, 7, state="frozen")], SPL_TOKEN_PROGRAM)
        r = excess.build_excess_report(accts, MINS, 60.0)
        self.assertEqual(r["frozenCount"], 1)
        self.assertEqual(r["heldExcessLamports"], OLD - 754_475)

    def test_top_sorted(self):
        accts = excess.parse_accounts([row("B", OLD, 1), row("A", OLD + 10, 1), row("C", 754_475, 1)],
                                      SPL_TOKEN_PROGRAM)
        r = excess.build_excess_report(accts, MINS, 60.0)
        self.assertEqual([x["pubkey"] for x in r["top"]], ["A", "B"])

    def test_parse_ignores_junk(self):
        self.assertEqual(excess.parse_accounts(None, SPL_TOKEN_PROGRAM), [])
        self.assertEqual(excess.parse_accounts([None, 3, {"pubkey": "x"}], SPL_TOKEN_PROGRAM), [])

    def test_amount_parsing(self):
        self.assertEqual(excess.raw_amount("0"), 0)
        self.assertEqual(excess.raw_amount("123"), 123)
        self.assertEqual(excess.raw_amount(None), 0)
        self.assertEqual(excess.raw_amount("abc"), 0)


class FakeRpc:
    def __init__(self, spl=None, t22=None, fail=False, t22_fail=False, rent_bad=False, rate=False):
        self.spl = spl or []
        self.t22 = t22 or []
        self.fail = fail
        self.t22_fail = t22_fail
        self.rent_bad = rent_bad
        self.rate = rate
        self.calls = []

    def __call__(self, method, params):
        self.calls.append((method, params))
        if self.fail:
            raise net.RpcError("all endpoints failed", True)
        if self.rate:
            raise net.RpcError("429 Too many requests", True, 429)
        if method == "getTokenAccountsByOwner":
            if params[1]["programId"] == SPL_TOKEN_PROGRAM:
                return {"value": self.spl}
            if self.t22_fail:
                raise net.RpcError("token2022 down")
            return {"value": self.t22}
        if method == "getMinimumBalanceForRentExemption":
            if self.rent_bad:
                return "oops"
            return MINS.get(params[0], 700_000 + params[0] * 100)
        raise AssertionError("unexpected method " + method)


def price_ok(url):
    return {"pairs": [{"chainId": "solana", "dexId": "raydium", "priceUsd": "60", "liquidity": {"usd": 9e6},
                       "quoteToken": {"symbol": "USDC"}}]}


def price_fail(url):
    raise OSError("down")


class ScanTests(unittest.TestCase):
    def test_live_scan_and_cache(self):
        rpc = FakeRpc(spl=[row("A1", OLD, 0), row("A2", OLD, 4), row("A3", OLD, 9)],
                      t22=[row("T1", 1_513_840, 3, space=170, program=TOKEN_2022_PROGRAM)])
        res = scan.live_scan(OWNER, rpc, price_ok)
        r = res["report"]
        self.assertEqual(r["emptyExcessLamports"], OLD - 754_475)
        self.assertEqual(r["heldExcessLamports"], 2 * (OLD - 754_475) + (1_513_840 - 767_350))
        self.assertEqual(res["price"]["usd"], 60.0)
        rent_calls = [c for c in rpc.calls if c[0] == "getMinimumBalanceForRentExemption"]
        self.assertEqual(sorted(c[1][0] for c in rent_calls), [165, 170])  # cached per byte length
        self.assertEqual({c[0] for c in rpc.calls}, {"getTokenAccountsByOwner", "getMinimumBalanceForRentExemption"})

    def test_token2022_failure_partial(self):
        rpc = FakeRpc(spl=[row("A1", OLD, 0)], t22_fail=True)
        text, _ = check.run(OWNER, rpc, price_ok)
        self.assertIn("Token-2022 lookup failed", text)
        self.assertIn("Empty (0 tokens): 0.001285 SOL excess in 1 account", text)

    def test_rpc_failure_friendly(self):
        text, secret = check.run(OWNER, FakeRpc(fail=True), price_ok)
        self.assertIn("could not finish", text)
        self.assertFalse(secret)

    def test_rate_limit_friendly(self):
        text, _ = check.run(OWNER, FakeRpc(rate=True), price_ok)
        self.assertIn("rate-limiting", text)

    def test_bad_rent_answer(self):
        text, _ = check.run(OWNER, FakeRpc(spl=[row("A1", OLD, 0)], rent_bad=True), price_ok)
        self.assertIn("could not finish", text)

    def test_price_fallback(self):
        text, _ = check.run(OWNER, FakeRpc(spl=[row("A1", OLD, 0)]), price_fail)
        self.assertIn("(fallback price)", text)

    def test_no_accounts(self):
        text, _ = check.run(OWNER, FakeRpc(), price_ok)
        self.assertIn("No excess rent found", text)

    def test_bad_owner_rejected_before_network(self):
        with self.assertRaises(net.RpcError):
            scan.live_scan("not-a-wallet", FakeRpc(), price_ok)

    def test_rpc_method_allowlist(self):
        with self.assertRaises(net.RpcError):
            net.rpc_post("https://api.mainnet-beta.solana.com", "sendTransaction", [])
        self.assertIn("getMinimumBalanceForRentExemption", net.ALLOWED_RPC_METHODS)


class InputTests(unittest.TestCase):
    def test_kinds(self):
        self.assertEqual(scan.parse_input("")["kind"], "empty")
        self.assertEqual(scan.parse_input("help")["kind"], "empty")
        self.assertEqual(scan.parse_input(OWNER)["kind"], "wallet")
        self.assertEqual(scan.parse_input("https://solscan.io/account/" + OWNER)["wallet"], OWNER)
        self.assertEqual(scan.parse_input("https://explorer.solana.com/account/%s?cluster=mainnet" % OWNER)["kind"],
                         "wallet")
        self.assertEqual(scan.parse_input("demo")["kind"], "demo_list")
        for w, d in (("demo whale", "whale"), ("demo held", "held"), ("demo scamlink", "scamlink"),
                     ("demo scam", "scamlink")):
            self.assertEqual(scan.parse_input(w)["demo"], d)
        self.assertEqual(scan.parse_input("demo zzz")["kind"], "demo_unknown")
        self.assertEqual(scan.parse_input("url https://x.xyz")["kind"], "url")
        self.assertEqual(scan.parse_input("https://claim-excess.xyz")["kind"], "url")
        self.assertEqual(scan.parse_input("hello world")["kind"], "invalid")
        self.assertEqual(scan.parse_input("0x52908400098527886E0F7030069857D2E4169EE7")["kind"], "invalid")

    def test_secrets(self):
        seed = " ".join(["abandon"] * 11 + ["about"])
        for s in (seed, " ".join(["abandon"] * 23 + ["art"]), ", ".join(seed.split()), "a" * 64,
                  "5HueCGU8rMjxEXxiPuD5BDku4MkFqeZyd4dZ1jvhTVqvbTLvyTJ", json.dumps(list(range(64))),
                  json.dumps({"secretKey": list(range(64))}),
                  "https://solscan.io/account/" + "4" * 88):
            self.assertEqual(scan.parse_input(s)["kind"], "secret", s[:20])
            text, refused = check.run(s)
            self.assertTrue(refused)
            self.assertIn("STOP", text)
            self.assertNotIn("abandon abandon", text)

    def test_public_not_secret(self):
        for s in (OWNER, "https://solscan.io/account/" + OWNER, "demo whale", "https://phantom.app"):
            self.assertFalse(is_secret(s), s)


class LinkTests(unittest.TestCase):
    def test_verdicts(self):
        cases = {
            "https://claim-excess-sol.xyz": "STOP",
            "claimyourexcess.top/claim": "STOP",
            "https://rent-refund.app": "STOP",
            "https://example.com/excess-sol": "STOP",
            "https://sol-incinerator-claim.xyz": "STOP",
            "javascript:alert(1)": "STOP",
            "https://phantom.app": "OFFICIAL",
            "https://solana.com/news/how-to-reclaim-excess-sol-after-rent-reduction": "OFFICIAL",
            "https://solflare.com": "OFFICIAL",
            "https://randomsite.com": "CAUTION",
            "https://sol-incinerator.com": "CAUTION",
        }
        for url, want in cases.items():
            self.assertEqual(check_excess_url(url)["verdict"], want, url)

    def test_punycode_and_ip(self):
        self.assertEqual(check_excess_url("https://xn--sl-incinerator-vzl.com")["verdict"], "STOP")
        self.assertIn(check_excess_url("http://192.168.0.1/claim")["verdict"], ("STOP", "CAUTION"))

    def test_render_defanged(self):
        t = render.url_report("https://claim-excess-sol.xyz")
        self.assertIn("claim-excess-sol[.]xyz", t)
        self.assertNotIn("http", t)
        self.assertIn("STOP", t)


class DemoTests(unittest.TestCase):
    def test_whale(self):
        r = demos.demo_report("whale")
        self.assertEqual(r["heldExcessCount"], 60)
        self.assertEqual(r["emptyExcessCount"], 1570)
        self.assertAlmostEqual(r["totalExcessSol"], 2.094232, places=5)

    def test_held(self):
        r = demos.demo_report("held")
        self.assertEqual(r["heldExcessCount"], 117)
        self.assertGreater(r["heldExcessLamports"], 20 * r["emptyExcessLamports"])

    def test_demo_outputs(self):
        for arg, want in (("demo whale", "Old Power-Trader Wallet"), ("demo held", "Still-Holding Wallet"),
                          ("demo scamlink", "STOP"), ("demo", "demos"), ("demo nope", "demos")):
            text, refused = check.run(arg)
            self.assertIn(want, text, arg)
            self.assertFalse(refused)
            self.assertNotIn("http", text)
        self.assertIn("(demo)", check.run("demo scamlink")[0])

    def test_usage_and_invalid(self):
        self.assertIn("/excessrent <public wallet address>", check.run("")[0])
        self.assertIn("not a public Solana wallet", check.run("hello world")[0])

    def test_report_length(self):
        text = check.run("demo whale")[0]
        self.assertLessEqual(len(text.encode("utf-16-le")) // 2, 4096)
        self.assertIn("Do NOT add", text)


if __name__ == "__main__":
    unittest.main()
