"""Phase 12B tests — /sweeper (EIP-7702) and /approvals (EVM approvals). Offline mocks + 2 live smoke tests."""

import hashlib
import json
import os
import sys
import unittest
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from phase12b import approvals_reply, evm_wallet_safety_reply, sweeper_reply  # noqa: E402
from phase12b import approvals as A  # noqa: E402
from phase12b import net  # noqa: E402
from phase12b import sweeper as S  # noqa: E402
from phase12b.safety import (  # noqa: E402
    SECRET_WARNING, count_emojis, find_banned_words, keccak256, looks_like_secret,
    parse_wallet_input, sanitize_untrusted_text, to_checksum_address,
)

VITALIK = "0xd8dA6BF26964aF9D7eEd9e03E53415D37aA96045"
CLEAN = "0x000000000000000000000000000000000000dEaD"
DELEGATE = "0x5a7fc11397e9a8ad41bf10bf13f22b0a63f96f6d"
BAD_DELEGATE = "0x4444444444444444444444444444444444444444"
DESIGNATOR = "0xef0100" + DELEGATE[2:]
BAD_DESIGNATOR = "0xef0100" + BAD_DELEGATE[2:]
CONTRACT_CODE = "0x608060405234801561001057600080fd5b50"

PK64 = "a1b2c3d4e5f60718293a4b5c6d7e8f90a1b2c3d4e5f60718293a4b5c6d7e8f90"
SEED12 = "witch collapse practice feed shame open despair creek road again ice least"
SEED24 = SEED12 + " " + "legal winner thank year wave sausage worth useful legal winner thank yellow"

HOST_CHAIN = {
    "ethereum-rpc.publicnode.com": "1", "1rpc.io/eth": "1", "rpc.flashbots.net": "1",
    "base-rpc.publicnode.com": "8453", "mainnet.base.org": "8453", "1rpc.io/base": "8453",
    "bsc-rpc.publicnode.com": "56", "bsc-dataseed.bnbchain.org": "56", "1rpc.io/bnb": "56",
    "arbitrum-one-rpc.publicnode.com": "42161", "arb1.arbitrum.io/rpc": "42161", "1rpc.io/arb": "42161",
}


def chain_of(url):
    u = urllib.parse.urlsplit(url)
    return HOST_CHAIN.get(u.hostname + u.path.rstrip("/")) or HOST_CHAIN.get(u.hostname)


class FakeRpc:
    """codes: {chain_id: code or Exception or list per-attempt}"""

    def __init__(self, codes, fail_hosts=()):
        self.codes = codes
        self.fail_hosts = set(fail_hosts)
        self.calls = []

    def __call__(self, url, method, params, timeout=None, allowed_hosts=None):
        assert method == "eth_getCode"
        assert params[0].lower().startswith("0x") and len(params[0]) == 42
        c = chain_of(url)
        self.calls.append((c, url, timeout))
        host = urllib.parse.urlsplit(url).hostname
        if host in self.fail_hosts:
            raise net.HttpError("timeout", "Timed out.")
        v = self.codes.get(c, "0x")
        if isinstance(v, Exception):
            raise v
        return v


class FakeGoPlus:
    def __init__(self, routes):
        self.routes = routes  # substring -> dict or Exception or callable
        self.urls = []

    def __call__(self, url, payload=None, timeout=None, allowed_hosts=None, max_bytes=None):
        self.urls.append(url)
        for key, val in sorted(self.routes.items(), key=lambda kv: -len(kv[0])):
            if key in url:
                if isinstance(val, Exception):
                    raise val
                return val(url) if callable(val) else val
        raise AssertionError("unexpected url " + url)


def gp_addr(flags=None, contract="1"):
    r = {k: "0" for k in S.GOPLUS_FLAG_LABELS}
    r.update(flags or {})
    r["contract_address"] = contract
    r["number_of_malicious_contracts_created"] = "0"
    return {"code": 1, "message": "ok", "result": r}


def tok(sym, spender, amount, ai=None, dec=18, mal_token=0):
    return {"token_address": "0x" + "11" * 20, "chain_id": "1", "token_symbol": sym, "decimals": dec,
            "malicious_address": mal_token, "approved_list": [{
                "approved_contract": spender, "approved_amount": amount, "approved_time": 1700000000,
                "address_info": ai if ai is not None else {}}]}


def nft(name, spender, ai=None, for_all=1, token_id=None, key="nft_address"):
    return {key: "0x" + "22" * 20, "chain_id": "1", "nft_name": name, "approved_list": [{
        "approved_contract": spender, "approved_for_all": for_all, "approved_token_id": token_id,
        "approved_time": 1700000000, "address_info": ai if ai is not None else {}}]}


SP_A = "0x" + "aa" * 20
SP_B = "0x" + "bb" * 20
SP_C = "0x" + "cc" * 20
TRUSTED = {"contract_name": "UniswapV2Router02", "tag": "UniswapV2", "is_contract": 1, "is_open_source": 1,
           "trust_list": 1, "doubt_list": 0, "malicious_behavior": []}
UNVERIFIED = {"contract_name": None, "tag": None, "is_contract": 1, "is_open_source": 0, "trust_list": 0,
              "doubt_list": 0, "malicious_behavior": []}
MAL = {"contract_name": None, "tag": None, "is_contract": 0, "is_open_source": 0, "trust_list": 0,
       "doubt_list": 1, "malicious_behavior": ["honeypot_related_address"]}
OK_EMPTY = {"code": 1, "message": "ok", "result": []}


def all_ok_routes(extra=None):
    r = {"token_approval_security": OK_EMPTY, "nft721_approval_security": OK_EMPTY, "nft1155_approval_security": OK_EMPTY}
    r.update(extra or {})
    return r


def assert_clean_text(tc, text):
    tc.assertEqual(find_banned_words(text), [], text)
    tc.assertGreaterEqual(count_emojis(text), 3)


# ============================================================ input / secrets
class TestInputAndSecrets(unittest.TestCase):
    def test_01_valid_address_checksummed(self):
        p = parse_wallet_input("/sweeper " + VITALIK.lower())
        self.assertEqual(p["status"], "ok")
        self.assertEqual(p["wallet"], VITALIK)

    def test_02_keccak_and_eip55_vectors(self):
        self.assertEqual(keccak256(b"").hex(), "c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470")
        self.assertEqual(to_checksum_address("0x5aaeb6053f3e94c9b9a09f33669435e7ef1beaed"),
                         "0x5aAeb6053F3E94C9b9A09f33669435E7Ef1BeAed")

    def test_03_bad_mixed_case_checksum_warns(self):
        bad = "0xd8dA6BF26964aF9D7eEd9e03E53415D37aA96046"
        p = parse_wallet_input(bad)
        self.assertEqual(p["status"], "ok")
        self.assertTrue(any("checksum" in n for n in p["notes"]))

    def test_04_secret_64hex_private_key_no_echo(self):
        for cmd in (sweeper_reply, approvals_reply, evm_wallet_safety_reply):
            out = cmd(PK64)
            self.assertEqual(out, SECRET_WARNING)
            self.assertNotIn(PK64[:12], out)
            self.assertIn("Delete", out)

    def test_05_secret_0x_64hex_key_no_echo(self):
        for cmd in (sweeper_reply, approvals_reply):
            out = cmd("/sweeper 0x" + PK64.upper())
            self.assertEqual(out, SECRET_WARNING)
            self.assertNotIn(PK64[:12], out.lower())

    def test_06_secret_seed_12_and_24_words_no_echo(self):
        for seed in (SEED12, SEED24, SEED12.replace(" ", ", ")):
            for cmd in (sweeper_reply, approvals_reply, evm_wallet_safety_reply):
                out = cmd(seed)
                self.assertEqual(out, SECRET_WARNING)
                self.assertNotIn("collapse", out)

    def test_07_secret_after_valid_wallet_or_with_label(self):
        self.assertTrue(looks_like_secret(f"{VITALIK} {PK64}"))
        self.assertTrue(looks_like_secret("private key: " + PK64))
        self.assertTrue(looks_like_secret("[1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,32]"))
        out = sweeper_reply(f"{VITALIK} 0x{PK64}")
        self.assertEqual(out, SECRET_WARNING)
        self.assertNotIn(VITALIK, out)

    def test_08_huge_input_with_secret_still_stop(self):
        out = approvals_reply(PK64 + " " + "x" * 1000)
        self.assertEqual(out, SECRET_WARNING)

    def test_09_address_is_not_flagged_as_secret(self):
        self.assertFalse(looks_like_secret("/sweeper " + VITALIK))
        self.assertFalse(looks_like_secret("/approvals " + VITALIK + " base"))

    def test_10_invalid_address(self):
        for bad in ("0x1234", "0x" + "zz" * 20, "hello", "0x" + "a" * 41):
            out = sweeper_reply(bad)
            self.assertIn("doesn't look like", out, bad)
            assert_clean_text(self, out)

    def test_11_solana_hint(self):
        out = approvals_reply("EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH")
        self.assertIn("Solana", out)
        self.assertIn("/wallet", out)

    def test_12_empty_shows_usage(self):
        self.assertIn("/sweeper", sweeper_reply("/sweeper"))
        self.assertIn("/approvals", approvals_reply(""))

    def test_13_chain_filter_parsing(self):
        self.assertEqual(parse_wallet_input(f"{VITALIK} base", True)["chain"], "8453")
        self.assertEqual(parse_wallet_input(f"{VITALIK} ETH", True)["chain"], "1")
        self.assertEqual(parse_wallet_input(f"{VITALIK} bnb", True)["chain"], "56")
        self.assertEqual(parse_wallet_input(f"{VITALIK} Arbitrum", True)["chain"], "42161")
        self.assertEqual(parse_wallet_input(f"{VITALIK}", True)["chain"], "all")
        self.assertEqual(parse_wallet_input(f"{VITALIK} polygon", True)["status"], "bad_chain")
        out = approvals_reply(f"{VITALIK} <script>")
        self.assertIn("don't know that chain", out)
        self.assertNotIn("<script>", out)

    def test_14_missing_0x_prefix_accepted_and_explorer_link(self):
        self.assertEqual(parse_wallet_input(VITALIK[2:])["wallet"], VITALIK)
        p = parse_wallet_input("https://etherscan.io/address/" + VITALIK)
        self.assertEqual(p["wallet"], VITALIK)

    def test_15_sweeper_ignores_chain_word_with_note(self):
        p = parse_wallet_input(f"/sweeper {VITALIK} base")
        self.assertEqual(p["status"], "ok")
        self.assertTrue(any("all four" in n for n in p["notes"]))


# ============================================================ sweeper
class TestSweeper(unittest.TestCase):
    def test_16_classify_code(self):
        self.assertEqual(S.classify_code("0x")[0], "eoa")
        k, d, n = S.classify_code(DESIGNATOR)
        self.assertEqual((k, d.lower(), n), ("delegated", DELEGATE, 23))
        self.assertEqual(S.classify_code(CONTRACT_CODE)[0], "contract")
        self.assertEqual(S.classify_code("0xef0100abcd")[0], "delegated_odd")
        with self.assertRaises(ValueError):
            S.classify_code("not hex")

    def test_17_delegated_unknown_delegate(self):
        rpc = FakeRpc({"1": DESIGNATOR})
        gp = FakeGoPlus({"address_security": gp_addr()})
        out = sweeper_reply(VITALIK, rpc_call=rpc, fetch=gp)
        self.assertIn("DELEGATED", out)
        self.assertIn(to_checksum_address(DELEGATE), out)
        self.assertIn("not flagged by GoPlus", out)
        self.assertIn("DON'T send more", out)
        self.assertIn("Rabby", out)
        self.assertEqual({c for c, _, _ in rpc.calls}, {"1", "8453", "56", "42161"})
        assert_clean_text(self, out)

    def test_18_delegated_flagged_malicious_delegate(self):
        rpc = FakeRpc({"8453": BAD_DESIGNATOR, "56": BAD_DESIGNATOR})
        gp = FakeGoPlus({"address_security": gp_addr({"phishing_activities": "1", "stealing_attack": "1"})})
        out = sweeper_reply(CLEAN, rpc_call=rpc, fetch=gp)
        self.assertIn("DANGER", out)
        self.assertIn("FLAGGED", out)
        self.assertIn("phishing activity", out)
        self.assertIn("stealing attacks", out)
        self.assertIn(to_checksum_address(BAD_DELEGATE), out)
        self.assertEqual(len([u for u in gp.urls]), 1)  # same delegate queried once
        self.assertIn("chain_id=8453", gp.urls[0])

    def test_19_clean_all_chains(self):
        out = sweeper_reply(CLEAN, rpc_call=FakeRpc({}), fetch=FakeGoPlus({}))
        self.assertIn("No EIP-7702 delegation detected", out)
        self.assertIn("/approvals", out)
        self.assertNotIn("PARTIAL", out)
        assert_clean_text(self, out)

    def test_20_regular_contract_bytecode(self):
        out = sweeper_reply(CLEAN, rpc_call=FakeRpc({"1": CONTRACT_CODE}), fetch=FakeGoPlus({}))
        self.assertIn("smart-contract code", out)
        self.assertIn("No EIP-7702 delegation detected", out)
        self.assertNotIn("DELEGATED →", out)

    def test_21_partial_rpc_failure_never_clean(self):
        rpc = FakeRpc({"42161": net.HttpError("rate_limited", "429")})
        out = sweeper_reply(CLEAN, rpc_call=rpc, fetch=FakeGoPlus({}))
        self.assertIn("PARTIAL", out)
        self.assertIn("NOT a clean result", out)
        self.assertIn("Arbitrum: ⚪ COULDN'T CHECK", out)
        self.assertNotIn("No EIP-7702 delegation detected", out)

    def test_22_all_rpcs_fail(self):
        rpc = FakeRpc({c: net.HttpError("network", "x") for c in ("1", "8453", "56", "42161")})
        out = sweeper_reply(CLEAN, rpc_call=rpc, fetch=FakeGoPlus({}))
        self.assertIn("COULDN'T CHECK: none", out)
        self.assertNotIn("✅", out.split("Technical")[0])

    def test_23_fallback_rpc_used_after_primary_fails(self):
        rpc = FakeRpc({"1": DESIGNATOR}, fail_hosts={"ethereum-rpc.publicnode.com"})
        res = S.check_sweeper(VITALIK, rpc_call=rpc, fetch=FakeGoPlus({"address_security": gp_addr()}))
        eth = res["chains"][0]
        self.assertEqual(eth.status, "ok")
        self.assertEqual(eth.kind, "delegated")
        self.assertEqual(eth.attempts, 2)

    def test_24_malformed_rpc_code_falls_back_then_errors(self):
        rpc = FakeRpc({"1": "<html>oops</html>"})
        res = S.check_sweeper(VITALIK, rpc_call=rpc)
        self.assertEqual(res["chains"][0].status, "error")
        self.assertEqual(res["chains"][0].attempts, 3)

    def test_25_goplus_delegate_lookup_error_is_honest(self):
        rpc = FakeRpc({"1": DESIGNATOR})
        gp = FakeGoPlus({"address_security": net.HttpError("rate_limited", "429")})
        out = sweeper_reply(VITALIK, rpc_call=rpc, fetch=gp)
        self.assertIn("GoPlus lookup unavailable", out)
        self.assertIn("HEADS UP", out)

    def test_26_goplus_rate_code_4029(self):
        gp = FakeGoPlus({"address_security": {"code": 4029, "message": "too many", "result": None}})
        info = S.fetch_delegate_info(DELEGATE, "1", fetch=gp)
        self.assertEqual((info.goplus_status, info.error), ("error", "rate_limited"))

    def test_27_odd_designator_length(self):
        out = sweeper_reply(VITALIK, rpc_call=FakeRpc({"1": "0xef0100abcd"}), fetch=FakeGoPlus({}))
        self.assertIn("odd length", out)
        self.assertIn("DELEGATED", out)

    def test_28_timeouts_are_bounded(self):
        rpc = FakeRpc({})
        sweeper_reply(CLEAN, rpc_call=rpc)
        self.assertTrue(all(t is not None and t <= S.RPC_TIMEOUT for _, _, t in rpc.calls))


# ============================================================ approvals
class TestApprovals(unittest.TestCase):
    def test_29_unlimited_approval_flagged(self):
        gp = FakeGoPlus(all_ok_routes({"token_approval_security/1": {"code": 1, "result": [
            tok("USDC", SP_A, "Unlimited", TRUSTED)]}}))
        out = approvals_reply(VITALIK + " eth", fetch=gp)
        self.assertIn("1 open approval(s): 1 unlimited", out)
        self.assertIn("UNLIMITED", out)
        self.assertIn("revoke.cash", out)
        self.assertIn("NEVER use a \"revoke\" link sent by DM", out)
        assert_clean_text(self, out)

    def test_30_huge_numeric_allowance_is_unlimited(self):
        self.assertTrue(A.is_unlimited("Unlimited"))
        self.assertTrue(A.is_unlimited(str(2**256 - 1)))
        self.assertTrue(A.is_unlimited("1.157920892373162e+59", 18))
        self.assertTrue(A.is_unlimited("0x" + "f" * 64))
        self.assertFalse(A.is_unlimited("1000000000", 9))
        self.assertFalse(A.is_unlimited("4000", 0))
        self.assertFalse(A.is_unlimited(None))

    def test_31_malicious_spender(self):
        gp = FakeGoPlus(all_ok_routes({"token_approval_security/1": {"code": 1, "result": [
            tok("PEPE", SP_B, "500", MAL, mal_token=1)]}}))
        out = approvals_reply(VITALIK + " eth", fetch=gp)
        self.assertIn("1 with a flagged spender", out)
        self.assertIn("🚩 flagged spender", out)
        self.assertIn("doubtful", out)
        self.assertIn("normal wallet address", out)

    def test_32_unverified_unknown_spender(self):
        gp = FakeGoPlus(all_ok_routes({"token_approval_security/1": {"code": 1, "result": [
            tok("USDT", SP_C, "Unlimited", UNVERIFIED)]}}))
        out = approvals_reply(VITALIK + " 1", fetch=gp)
        self.assertIn("unknown/unverified spender", out)

    def test_33_erc721_and_erc1155(self):
        gp = FakeGoPlus(all_ok_routes({
            "nft721_approval_security/1": {"code": 1, "result": [nft("Wolf Game", SP_A, UNVERIFIED, for_all=1)]},
            "nft1155_approval_security/1": {"code": 1, "result": [nft("RARI", SP_B, TRUSTED)]},
        }))
        out = approvals_reply(VITALIK + " eth", fetch=gp)
        self.assertIn("ERC-721 NFT: 1 open", out)
        self.assertIn("ERC-1155 NFT: 1 open", out)
        self.assertIn("approved for ALL", out)
        self.assertIn("2 unlimited/for-all", out)

    def test_34_erc721_single_token_not_for_all(self):
        res = A.parse_approval_result("1", "erc721", [nft("X", SP_A, TRUSTED, for_all=0, token_id="1234")])
        self.assertEqual(len(res), 1)
        self.assertFalse(res[0].unlimited)
        self.assertEqual(res[0].amount, "NFT #1234")

    def test_35_clean_wallet_all_chains(self):
        gp = FakeGoPlus(all_ok_routes())
        out = approvals_reply(CLEAN, fetch=gp)
        self.assertIn("No open token or NFT approvals found", out)
        self.assertEqual(len(gp.urls), 12)

    def test_36_single_chain_filter_only_queries_that_chain(self):
        gp = FakeGoPlus(all_ok_routes())
        approvals_reply(CLEAN + " base", fetch=gp)
        self.assertEqual(len(gp.urls), 3)
        self.assertTrue(all("/8453?" in u for u in gp.urls))

    def test_37_api_error_partial_never_clean(self):
        gp = FakeGoPlus(all_ok_routes({"token_approval_security/56": net.HttpError("timeout", "t")}))
        out = approvals_reply(CLEAN, fetch=gp)
        self.assertIn("PARTIAL", out)
        self.assertIn("BSC ERC-20 token: ⚪ COULDN'T CHECK (timeout)", out)
        self.assertNotIn("No open token or NFT approvals found", out)

    def test_38_goplus_code_2_partial_data(self):
        gp = FakeGoPlus(all_ok_routes({"nft1155_approval_security/42161": {"code": 2, "message": "partial data obtained", "result": []}}))
        out = approvals_reply(CLEAN, fetch=gp)
        self.assertIn("partial data", out)
        self.assertIn("PARTIAL", out)

    def test_39_unsupported_chain_reported(self):
        gp = FakeGoPlus(all_ok_routes({"nft721_approval_security/8453": {"code": 2018, "message": "Main chain does not exist!", "result": None}}))
        out = approvals_reply(CLEAN, fetch=gp)
        self.assertIn("not available from GoPlus", out)
        self.assertIn("NOT a clean", out)

    def test_40_all_api_fail(self):
        err = net.HttpError("network", "x")
        gp = FakeGoPlus({"gopluslabs": err})
        out = approvals_reply(CLEAN, fetch=gp)
        self.assertIn("COULDN'T CHECK: GoPlus didn't answer", out)

    def test_41_rate_limited_code(self):
        gp = FakeGoPlus(all_ok_routes({"token_approval_security/1": {"code": "4029", "result": None}}))
        out = approvals_reply(CLEAN + " eth", fetch=gp)
        self.assertIn("rate_limited", out)

    def test_42_malformed_api_shapes_do_not_crash(self):
        junk = {"code": 1, "result": [None, 5, {"token_address": "bad"}, {"token_address": SP_A, "approved_list": "x"},
                                      {"token_address": SP_A, "approved_list": [{"approved_contract": "nope"}]},
                                      {"token_address": SP_A, "token_symbol": {"x": 1}, "decimals": "zz",
                                       "approved_list": [{"approved_contract": SP_B, "approved_amount": None,
                                                          "approved_time": "abc", "address_info": "str"}]}]}
        gp = FakeGoPlus(all_ok_routes({"token_approval_security": junk, "nft721_approval_security": {"code": 1, "result": {}}}))
        out = approvals_reply(CLEAN, fetch=gp)
        self.assertIn("open approval", out)

    def test_43_attacker_token_names_sanitized(self):
        evil = tok("SCAM https://evil.tld @admin <b>", SP_A, "5", TRUSTED)
        evil2 = tok(PK64, SP_A, "5", TRUSTED)
        gp = FakeGoPlus(all_ok_routes({"token_approval_security/1": {"code": 1, "result": [evil, evil2]}}))
        out = approvals_reply(CLEAN + " eth", fetch=gp)
        self.assertNotIn("evil.tld", out)
        self.assertNotIn("@admin", out)
        self.assertNotIn(PK64[:16], out)
        self.assertEqual(find_banned_words(out), [])

    def test_44_bad_spender_addresses_from_api_dropped(self):
        res = A.parse_approval_result("1", "erc20", [tok("A", "javascript:alert(1)", "1")])
        self.assertEqual(res, [])


# ============================================================ combined / net / misc
class TestCombinedAndNet(unittest.TestCase):
    def test_45_combined_helper(self):
        rpc = FakeRpc({"1": DESIGNATOR})
        gp = FakeGoPlus(dict(all_ok_routes({"token_approval_security/1": {"code": 1, "result": [
            tok("USDC", SP_A, "Unlimited", TRUSTED)]}}), address_security=gp_addr()))
        out = evm_wallet_safety_reply(VITALIK, rpc_call=rpc, fetch=gp)
        self.assertIn("EVM WALLET SAFETY CHECK", out)
        self.assertIn("DELEGATED", out)
        self.assertIn("open approval(s)", out)
        assert_clean_text(self, out)
        parts = evm_wallet_safety_reply(VITALIK, rpc_call=rpc, fetch=gp, split=True)
        self.assertIsInstance(parts, list)
        self.assertTrue(all(len(p) <= 4096 for p in parts))

    def test_46_combined_secret_guard(self):
        self.assertEqual(evm_wallet_safety_reply("0x" + PK64), SECRET_WARNING)
        self.assertEqual(evm_wallet_safety_reply(SEED24), SECRET_WARNING)

    def test_47_ssrf_guard(self):
        for bad in ("http://api.gopluslabs.io/x", "https://localhost/x", "https://127.0.0.1/", "https://10.0.0.1/",
                    "https://169.254.169.254/", "https://[::1]/", "https://user:pw@api.gopluslabs.io/",
                    "https://foo.internal/", "file:///etc/passwd"):
            with self.assertRaises(net.HttpError, msg=bad):
                net.check_url(bad)
        with self.assertRaises(net.HttpError):
            net.check_url("https://evil.example/", allowed_hosts={"api.gopluslabs.io"})
        net.check_url("https://api.gopluslabs.io/api/v1/x", allowed_hosts={"api.gopluslabs.io"})

    def test_48_timeout_clamp(self):
        self.assertEqual(net.clamp_timeout(999), net.MAX_TIMEOUT)
        self.assertEqual(net.clamp_timeout(-1), net.DEFAULT_TIMEOUT)
        self.assertEqual(net.clamp_timeout("abc"), net.DEFAULT_TIMEOUT)

    def test_49_sanitize_untrusted(self):
        self.assertEqual(sanitize_untrusted_text(None, fallback="?"), "?")
        self.assertNotIn("rug", sanitize_untrusted_text("rugpull").lower())


# ============================================================ live smoke
@unittest.skipIf(os.environ.get("PHASE12B_SKIP_LIVE") == "1", "live tests disabled")
class TestLiveSmoke(unittest.TestCase):
    def test_50_live_eth_getcode_and_sweeper(self):
        try:
            code = net.rpc_call("https://ethereum-rpc.publicnode.com", "eth_getCode", [VITALIK, "latest"], timeout=10)
        except net.HttpError as e:
            self.skipTest(f"network unavailable: {e.kind}")
        self.assertIsInstance(code, str)
        self.assertTrue(code.startswith("0x"))
        res = S.check_sweeper(VITALIK)
        self.assertEqual(res["status"], "ok")
        self.assertEqual(len(res["chains"]), 4)
        print("\nLIVE sweeper chain states:", [(c.chain_id, c.status, c.kind) for c in res["chains"]])

    def test_51_live_goplus_shapes(self):
        w = "0xd018e2b543a2669410537f96293590138cacedf3"
        try:
            data = net.fetch(f"https://api.gopluslabs.io/api/v2/token_approval_security/1?addresses={w}", timeout=15)
        except net.HttpError as e:
            self.skipTest(f"network unavailable: {e.kind}")
        if str(data.get("code")) in ("4029", "429"):
            self.skipTest("GoPlus rate-limited")
        self.assertIn("result", data)
        self.assertIsInstance(data["result"], list)
        for kind in ("erc721", "erc1155"):
            er = A.fetch_endpoint("1", kind, w)
            self.assertIn(er.status, ("ok", "partial", "error", "unsupported"))
            print(f"LIVE {kind}: {er.status} {len(er.approvals)} approvals")
        info = S.fetch_delegate_info(DELEGATE, "1")
        self.assertIn(info.goplus_status, ("ok", "partial", "error"))
        print("LIVE delegate goplus:", info.goplus_status, "contract:", info.is_contract)


if __name__ == "__main__":
    unittest.main(verbosity=2)
