"""Unit tests for Wallet Radar (wradar). Offline: network is replaced by fakes."""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

from wradar import check, demos, net, render, scan, score, solana_parse  # noqa: E402
from wradar.secret_guard import detect_secret, guard_wallet_input  # noqa: E402
from parity_py import FakeTransport  # noqa: E402

SOL = "BF89zRH4MsVxuiagUFMHwxPiMzUn2qqwAqMGaS3a1iHE"
OWNER = "7PREhUk7AUXP2FKKkr4hkiBJYZHKNQfQu8bCAyGnyBML"
EVM = "0xD8dA6BF26964aF9D7eEd9e03E53415D37aA96045"
SEED = " ".join(["abandon", "ability", "able", "about", "above", "absent", "absorb", "abstract", "absurd", "abuse", "access", "accident"])  # fixture words, not a real wallet
SEED24 = SEED + " account accuse achieve acid acoustic acquire across act action actor actress actual"


class TestGuard(unittest.TestCase):
    def test_solana_address(self):
        g = guard_wallet_input(SOL)
        self.assertTrue(g["ok"])
        self.assertEqual(g["kind"], "solana")

    def test_evm_address_lowercased(self):
        g = guard_wallet_input(EVM)
        self.assertEqual((g["kind"], g["address"], g["chainId"]), ("evm", EVM.lower(), "1"))

    def test_evm_chain_word(self):
        for word, cid in (("base", "8453"), ("Arbitrum", "42161"), ("bsc", "56"), ("polygon", "137"), ("eth", "1")):
            self.assertEqual(guard_wallet_input(EVM + " " + word)["chainId"], cid, word)

    def test_explorer_links(self):
        g = guard_wallet_input("https://basescan.org/address/" + EVM)
        self.assertEqual((g["kind"], g["chainId"]), ("evm", "8453"))
        g = guard_wallet_input("https://solscan.io/account/" + SOL)
        self.assertEqual((g["ok"], g["address"]), (True, SOL))

    def test_invalid(self):
        for bad in ("not-a-wallet", "0x1234", "hello world"):
            g = guard_wallet_input(bad)
            self.assertFalse(g["ok"])
            self.assertEqual(g["kind"], "invalid")
            self.assertNotIn(bad, g["message"])

    def test_empty(self):
        self.assertEqual(guard_wallet_input("  ")["kind"], "empty")

    def test_secrets_blocked(self):
        secrets = {
            "12-word": SEED,
            "24-word": SEED24,
            "numbered": " ".join("%d. %s" % (i + 1, w) for i, w in enumerate(SEED.split())),
            "numbered-dash": "\n".join("%d- %s" % (i + 1, w) for i, w in enumerate(SEED.split())),
            "prose": "my seed phrase is " + SEED,
            "hex64": "a" * 64,
            "0xhex64": "0x" + "b" * 64,
            "hex128": "cd" * 64,
            "b58": "1" * 8 + "2" * 80,
            "json64": json.dumps(list(range(64))),
            "json-obj": json.dumps({"secretKey": [7] * 64}),
            "pem": "-" * 5 + "BEGIN PRIVATE KEY" + "-" * 5,
            "xprv": "xprv9s21ZrQH143K3QTDL4LXw2F7HEK3wJUD2nW2nRk4stbPy6cq3jPPqjiChkVvvNKmPGJxWUtg6LnF5kejMRNNU3TGtRBeJgk33yuGBxrMPHi",
            "nsec": "nsec1" + "q" * 58,
            "bytes-spaces": " ".join(str(i) for i in range(64)),
            "seed-then-chain": SEED + " base",
            "key-in-link": "https://solscan.io/account/" + "2" * 88,
        }
        for label, s in secrets.items():
            g = guard_wallet_input(s)
            self.assertFalse(g["ok"], label)
            self.assertNotIn(g["kind"], ("invalid", "empty"), label)
            self.assertIn("STOP", g["message"], label)
            self.assertNotIn(SEED.split()[3], g["message"])

    def test_detect_secret_none_for_public(self):
        self.assertIsNone(detect_secret(SOL))
        self.assertIsNone(detect_secret(EVM))


class NoNet:
    def rpc(self, *a):
        raise AssertionError("network call made")

    def goplus(self, *a):
        raise AssertionError("network call made")


class TestCheck(unittest.TestCase):
    def test_secret_never_calls_network(self):
        res = check.run_check(SEED, transport=NoNet())
        self.assertEqual(res["status"], "blocked")
        res = check.run_check("0x" + "b" * 64 + " base", transport=NoNet())
        self.assertEqual(res["status"], "blocked")

    def test_usage(self):
        self.assertEqual(check.run_check("")["status"], "usage")
        self.assertEqual(check.run_check("demo")["status"], "usage")

    def test_demos(self):
        for arg, grade, did in (("demo clean", "A", "clean-solana"), ("demo risky", "F", "risky-solana"),
                                ("demo evm", "D", "unlimited-evm")):
            res = check.run_check(arg, transport=NoNet())
            self.assertEqual(res["status"], "ok", arg)
            self.assertEqual(res["result"]["grade"], grade)
            self.assertEqual(res["result"], demos.get_demo(did)["result"])
        self.assertEqual(check.run_check("demo nope")["status"], "invalid")

    def test_demo_scores(self):
        self.assertEqual(demos.get_demo("risky-solana")["result"]["score"], 24)
        self.assertEqual(demos.get_demo("risky-solana")["result"]["riskyDelegateCount"], 3)
        self.assertEqual(demos.get_demo("unlimited-evm")["result"]["riskyApprovalCount"], 2)
        self.assertEqual(demos.get_demo("unlimited-evm")["result"]["score"], 56)

    def test_render_label_safe(self):
        for arg in ("", "demo clean", "demo risky", "demo evm", "junk", SEED):
            t = check.render(check.run_check(arg, transport=NoNet()))
            self.assertNotRegex(t, r"@[A-Za-z0-9_]", arg)
            self.assertNotIn("http", t, arg)
            self.assertIn("Not financial advice", t)
            self.assertLessEqual(len(t.encode("utf-16-le")) // 2, 4096)
        self.assertNotIn("abandon", check.render(check.run_check(SEED, transport=NoNet())))


def sol_routes(spl, t22, mints, t22_status=None, mint_status=None):
    routes = [{"method": "getTokenAccountsByOwner", "programId": solana_parse.SPL_TOKEN_PROGRAM,
               "body": {"result": {"value": spl}}}]
    if t22_status:
        routes.append({"method": "getTokenAccountsByOwner", "programId": solana_parse.TOKEN_2022_PROGRAM,
                       "status": t22_status})
    routes.append({"method": "getTokenAccountsByOwner", "programId": solana_parse.TOKEN_2022_PROGRAM,
                   "body": {"result": {"value": t22}}})
    if mint_status:
        routes.append({"method": "getMultipleAccounts", "status": mint_status})
    routes.append({"method": "getMultipleAccounts", "body": {"result": {"value": mints}}})
    return routes


def account(pubkey, mint, program="spl-token", amount="5", delegate=None, close=None):
    info = {"mint": mint, "owner": OWNER, "tokenAmount": {"amount": amount, "decimals": 0, "uiAmountString": amount}}
    if delegate:
        info["delegate"] = delegate
        info["delegatedAmount"] = {"amount": "5", "uiAmountString": "5"}
    if close:
        info["closeAuthority"] = close
    return {"pubkey": pubkey, "account": {"data": {"program": program, "parsed": {"info": info}}}}


OTHER = "H8UUeLE3Ycpdbb421Zo19nmC4oZ4vi1EkouQ22H6XDnz"
MINT = "4ViRHbA2wrcP2KWopYVjPCkN7p1SeSs2SRUR4E9TP6Kf"
ACC = "9t7pwyZcxysyehNah9MjH8rEoGhtpnubvnf78sBP8NYY"


class TestSolana(unittest.TestCase):
    def test_delegate_and_foreign_close(self):
        t = FakeTransport(sol_routes([account(ACC, MINT, delegate=OTHER, close=OTHER)], [], []))
        out = scan.scan_solana_wallet(OWNER, transport=t)
        r = out["result"]
        ids = [f["id"] for f in r["findings"]]
        self.assertIn("sol-delegate-" + ACC, ids)
        self.assertIn("sol-close-" + ACC, ids)
        self.assertEqual(r["score"], 56)

    def test_own_close_authority_not_flagged(self):
        t = FakeTransport(sol_routes([account(ACC, MINT, close=OWNER)], [], []))
        r = scan.scan_solana_wallet(OWNER, transport=t)["result"]
        self.assertEqual(r["findings"], [])
        self.assertEqual(r["grade"], "A")

    def test_permanent_delegate_and_own(self):
        t22 = [account(ACC, MINT, program="spl-token-2022")]
        mint = {"data": {"parsed": {"info": {"extensions": [
            {"extension": "permanentDelegate", "state": {"delegate": OTHER}},
            {"extension": "tokenMetadata", "state": {"symbol": "TRAP", "name": "Trap"}}]}}}}
        r = scan.scan_solana_wallet(OWNER, transport=FakeTransport(sol_routes([], t22, [mint])))["result"]
        self.assertEqual(r["findings"][0]["severity"], "danger")
        mint_own = {"data": {"parsed": {"info": {"extensions": [
            {"extension": "permanentDelegate", "state": {"delegate": OWNER}}]}}}}
        r = scan.scan_solana_wallet(OWNER, transport=FakeTransport(sol_routes([], t22, [mint_own])))["result"]
        self.assertEqual(r["findings"][0]["severity"], "info")
        self.assertEqual(r["score"], 99)

    def test_malicious_symbol_cleaned(self):
        t22 = [account(ACC, MINT, program="spl-token-2022")]
        mint = {"data": {"parsed": {"info": {"extensions": [
            {"extension": "permanentDelegate", "state": {"delegate": OTHER}},
            {"extension": "tokenMetadata", "state": {"symbol": "@evil https://drain.example", "name": "x"}}]}}}}
        r = scan.scan_solana_wallet(OWNER, transport=FakeTransport(sol_routes([], t22, [mint])))["result"]
        text = render.render_result(r)
        self.assertNotIn("@evil", text)
        self.assertNotIn("http", text)
        self.assertNotIn("drain.example/", text)

    def test_partial_when_t22_fails(self):
        routes = [{"method": "getTokenAccountsByOwner", "programId": solana_parse.SPL_TOKEN_PROGRAM,
                   "body": {"result": {"value": []}}},
                  {"method": "getTokenAccountsByOwner", "programId": solana_parse.TOKEN_2022_PROGRAM, "status": 500}]
        r = scan.scan_solana_wallet(OWNER, transport=FakeTransport(routes), endpoints=["https://rpc-a.example"])["result"]
        self.assertEqual(r["status"], "partial")
        self.assertIn("Partial result", render.render_result(r))

    def test_partial_when_mint_unparsed(self):
        t22 = [account(ACC, MINT, program="spl-token-2022")]
        r = scan.scan_solana_wallet(OWNER, transport=FakeTransport(sol_routes([], t22, [None])))["result"]
        self.assertEqual(r["status"], "partial")

    def test_all_rpc_fail_timeout(self):
        out = scan.scan_solana_wallet(OWNER, transport=FakeTransport([{"throw": "timeout"}]),
                                      endpoints=["https://rpc-a.example", "https://rpc-b.example"])
        self.assertFalse(out["ok"])
        self.assertEqual(out["status"], "timeout")

    def test_empty_accounts_note(self):
        t = FakeTransport(sol_routes([account(ACC, MINT, amount="0")], [], []))
        r = scan.scan_solana_wallet(OWNER, transport=t)["result"]
        self.assertEqual(r["emptyReclaimableCount"], 1)


def gp(amount, trust=0, doubt=0, behaviors=None, symbol="USDC"):
    return {"code": 1, "result": [{
        "token_address": "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48", "token_symbol": symbol,  # nosec B105 - public USDC token fixture, not a secret
        "token_name": "USD Coin", "malicious_address": 0, "malicious_behavior": [],  # nosec B105 - public USDC token fixture, not a secret
        "approved_list": [{"approved_contract": "0xf1c7100000000000000000000000000000000bad",
                           "approved_amount": amount,
                           "address_info": {"contract_name": "Spender", "doubt_list": doubt, "trust_list": trust,
                                            "malicious_behavior": behaviors or []}}]}]}


class TestEvm(unittest.TestCase):
    def test_unlimited(self):
        r = scan.scan_evm_wallet(EVM.lower(), "1", transport=FakeTransport([{"body": gp("Unlimited")}]))["result"]
        self.assertEqual(r["findings"][0]["severity"], "danger")
        self.assertEqual(r["riskyApprovalCount"], 1)
        self.assertEqual(r["score"], 78)

    def test_trusted_limited_skipped(self):
        r = scan.scan_evm_wallet(EVM.lower(), "1", transport=FakeTransport([{"body": gp("100", trust=1)}]))["result"]
        self.assertEqual(r["findings"], [])
        self.assertIn("none looked unlimited", " ".join(r["notes"]))

    def test_untrusted_limited_caution(self):
        r = scan.scan_evm_wallet(EVM.lower(), "8453", transport=FakeTransport([{"body": gp("100")}]))["result"]
        self.assertEqual(r["findings"][0]["severity"], "caution")
        self.assertEqual(r["chainLabel"], "Base")

    def test_max_uint(self):
        self.assertTrue(score.is_unlimited_amount(str((1 << 256) - 1)))
        self.assertFalse(score.is_unlimited_amount("1000"))

    def test_rate_limit_http(self):
        out = scan.scan_evm_wallet(EVM.lower(), "1", transport=FakeTransport([{"status": 429}]))
        self.assertEqual(out["status"], "rate_limit")

    def test_goplus_4029(self):
        out = scan.scan_evm_wallet(EVM.lower(), "1",
                                   transport=FakeTransport([{"body": {"code": 4029, "message": "Too Many Requests"}}]))
        self.assertEqual(out["status"], "rate_limit")

    def test_symbol_cleaned(self):
        r = scan.scan_evm_wallet(EVM.lower(), "1",
                                 transport=FakeTransport([{"body": gp("Unlimited", symbol="@x http://a.b")}]))["result"]
        text = render.render_result(r)
        self.assertNotIn("@x", text)
        self.assertNotIn("http", text)

    def test_scan_public_wallet_routes_by_chain(self):
        t = FakeTransport([{"body": gp("Unlimited")}])
        out = scan.scan_public_wallet(EVM + " base", transport=t)
        self.assertEqual(out["result"]["chainId"], "8453")
        self.assertEqual(t.calls, [("goplus", "8453")])


class TestNet(unittest.TestCase):
    def test_allowlist(self):
        for url in ("http://api.mainnet-beta.solana.com", "https://evil.example", "https://api.mainnet-beta.solana.com/x"):
            with self.assertRaises(net.LookupError_):
                net.rpc_post(url, "getTokenAccountsByOwner", [])

    def test_read_only_methods(self):
        with self.assertRaises(net.LookupError_):
            net.rpc_post(net.SOLANA_RPCS[0], "sendTransaction", [])

    def test_goplus_url(self):
        self.assertEqual(net.goplus_url("8453", "0xabc"),
                         "https://api.gopluslabs.io/api/v2/token_approval_security/8453?addresses=0xabc")


class TestParity(unittest.TestCase):
    def test_parity_with_web_typescript(self):
        from parity_py import main
        self.assertEqual(main(), 0)


if __name__ == "__main__":
    unittest.main()
