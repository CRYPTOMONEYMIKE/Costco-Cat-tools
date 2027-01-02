#!/usr/bin/env python3
"""Offline unit tests for the Nonce Guard Telegram port (mirrors the approved web v2 vitest suites)."""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from ng import render  # noqa: E402
from ng.base58 import decode_base58, encode_base58  # noqa: E402
from ng.check import run_check  # noqa: E402
from ng.constants import SYSTEM_PROGRAM_ID  # noqa: E402
from ng.demos import load_demo  # noqa: E402
from ng.nonce_parse import parse_nonce_instruction, parse_nonce_transaction  # noqa: E402
from ng.owner_check import classify_owner, is_takeover, owner_headline  # noqa: E402
from ng.rpc import NonceGuardClient, RpcError, needs_higher_transaction_version, snapshot_from_account_info  # noqa: E402
from ng.scan import scan_wallet  # noqa: E402
from ng.secret_guard import detect_secret, extract_candidate_address, guard_wallet_input, is_valid_public_key  # noqa: E402
from ng.verdict import can_show_safe, decide_verdict, verdict_summary  # noqa: E402

VALID = "GDSgESGNYEJFmYpRecA1yuG8t1rcyJnuwUpMqMztGsk9"
TAKEOVER_OWNER = "563aTZEbHpc6JNLfzyT69c9C2qGYGtc7jXAXa9uEReHB"
NONCE_ACCT = "HgddiNb3Se6hVUWY2geEcNPfHRfS5mJg5MUKuovJh8TL"
EXTERNAL = "FBzupAuWEF8tEQn8skjLHvu5BSUmWFTf9QdFfpedRBNe"
PRIMARY = "https://solana-rpc.publicnode.com"
POCKET = "https://solana.api.pocket.network"
SEED12 = " ".join(["abandon", "ability", "able", "about", "above", "absent", "absorb", "abstract",
                      "absurd", "abuse", "access", "accident"])  # test fixture words, not a real wallet
BASE_WORDS = ["abandon", "ability", "able", "about", "above", "absent", "absorb", "abstract", "absurd", "abuse",
              "access", "accident", "account", "accuse", "achieve", "acid", "acoustic", "acquire", "across", "act",
              "action", "actor", "actress", "actual"]


def snap(owner, lamports=1000):
    if owner is None:
        return None
    return {"owner": owner, "lamports": lamports, "executable": False, "space": 0, "dataPreview": "",
            "parsedProgram": None}


def system_ix(kind, info):
    return {"program": "system", "programId": SYSTEM_PROGRAM_ID, "parsed": {"type": kind, "info": info}}


class FakeDeps:
    def __init__(self, account=None, account_error=False, sigs=(), sig_endpoint=PRIMARY, sig_error=False,
                 txs=None, tx_error=False, nonce_accounts=None, nonce_error=False):
        self.account = account
        self.account_error = account_error
        self.sigs = list(sigs)
        self.sig_endpoint = sig_endpoint
        self.sig_error = sig_error
        self.txs = txs or {}
        self.tx_error = tx_error
        self.nonce_accounts = nonce_accounts or {}
        self.nonce_error = nonce_error
        self.sleeps = []

    def sleep(self, s):
        self.sleeps.append(s)

    def get_account_info(self, address, signal=None):
        if address != VALID and address in self.nonce_accounts or (address != VALID and self.nonce_error):
            if self.nonce_error:
                raise RpcError("nonce down")
            return self.nonce_accounts[address]
        if self.account_error:
            raise RpcError("rpc down")
        return {"snapshot": self.account, "raw": {"value": None if self.account is None else {"owner": self.account["owner"]}},
                "endpoint": PRIMARY}

    def get_signatures_for_address(self, address, limit, signal=None):
        if self.sig_error:
            raise RpcError("history down")
        return {"signatures": self.sigs[:limit], "endpoint": self.sig_endpoint}

    def get_transaction(self, signature, signal=None):
        if self.tx_error:
            raise RpcError("tx down")
        return self.txs.get(signature, {"transaction": {"message": {"instructions": []}}})


def advance_tx(authority=EXTERNAL):
    return {"transaction": {"message": {"instructions": [
        system_ix("advanceNonce", {"nonceAccount": NONCE_ACCT, "nonceAuthority": authority}),
        system_ix("transfer", {"source": VALID})]}}, "meta": {"innerInstructions": []}}


def nonce_account(authority):
    return {"snapshot": {"owner": SYSTEM_PROGRAM_ID, "lamports": 1_500_000, "executable": False, "space": 80,
                         "dataPreview": "", "parsedProgram": "nonce"},
            "raw": {"value": {"data": {"parsed": {"type": "initialized", "info": {
                "authority": authority, "blockhash": "DemoBlockhash1111111111111111111111111111111"}}}}},
            "endpoint": PRIMARY}


class Base58Tests(unittest.TestCase):
    def test_round_trip(self):
        d = decode_base58(VALID)
        self.assertEqual(len(d), 32)
        self.assertEqual(encode_base58(d), VALID)
        self.assertTrue(is_valid_public_key(VALID))

    def test_rejects(self):
        for bad in ("not a key", "0OIl", "abc"):
            self.assertFalse(is_valid_public_key(bad), bad)
        self.assertTrue(is_valid_public_key("1" * 32))

    def test_all_zero_encode(self):
        zeros = bytes(32)
        self.assertEqual(encode_base58(zeros), "1" * 32)
        self.assertEqual(decode_base58(encode_base58(zeros)), zeros)
        self.assertEqual(encode_base58(b""), "")


class AddressTests(unittest.TestCase):
    def test_solscan_url(self):
        self.assertEqual(extract_candidate_address("https://solscan.io/account/" + VALID), VALID)
        self.assertEqual(guard_wallet_input("https://solscan.io/account/" + VALID), {"ok": True, "address": VALID})

    def test_solscan_www_query(self):
        url = "https://www.solscan.io/account/%s?cluster=mainnet" % VALID
        self.assertEqual(extract_candidate_address(url), VALID)
        self.assertTrue(guard_wallet_input(url)["ok"])

    def test_solscan_tx_url_not_wallet(self):
        r = guard_wallet_input("https://solscan.io/tx/67CGCYKTsfz7RHwixLAPS8uTuEKoGpnuR8eCYih6a6bmwA42uDAdVKeXHAfbqt6X4b"
                               "HKHB8v9VbQtLKFPBHxZYpV")
        self.assertFalse(r["ok"])
        self.assertEqual(r["kind"], "invalid")

    def test_empty(self):
        r = guard_wallet_input("   ")
        self.assertFalse(r["ok"])
        self.assertEqual(r["kind"], "invalid")


class SecretGuardTests(unittest.TestCase):
    def assertSecret(self, text, kind=None):
        r = guard_wallet_input(text)
        self.assertFalse(r["ok"], "should refuse")
        self.assertIn(r["kind"], ("seed", "private-key", "json-bytes"))
        if kind:
            self.assertEqual(r["kind"], kind)
        for w in text.split():
            if len(w) >= 6 and w.isalpha() and w.lower() in BASE_WORDS:
                self.assertNotIn(w, r["message"])

    def test_seed_12(self):
        self.assertSecret(SEED12, "seed")
        self.assertEqual(detect_secret(SEED12), "seed")

    def test_seed_24(self):
        self.assertSecret(" ".join(BASE_WORDS), "seed")

    def test_seed_15_18_21(self):
        for n in (15, 18, 21):
            self.assertSecret(" ".join(BASE_WORDS[:n]), "seed")

    def test_hex_pem_xprv_nsec(self):
        pem = "-" * 5 + "BEGIN PRIVATE KEY" + "-" * 5 + "\nMIIEvQIBADANBgkqhkiG9w0BAQEFAASC\n" + "-" * 5 + "END PRIVATE KEY" + "-" * 5
        for s in ("a" * 64, "0x" + "b" * 128, pem,
                  "xprv9s21ZrQH143K3QTDL4LXw2F7HEK3wJUD2nW2nRk4stbPy6cq3jPPqjiChkVvvNKmPGJxWUtg6LnF5kejMRNNU3TGtRBeJgk"
                  "33yuGBxrMPHi",
                  "nsec1vl029mgpspedva04g90vltkh6fvh240zqtv9k0t9af8935ke9laqsnlfe5"):
            self.assertSecret(s, "private-key")

    def test_json_bytes(self):
        self.assertSecret(json.dumps(list(range(64))), "json-bytes")

    def test_base58_64_byte_key(self):
        secret = bytes((i * 7 + 3) & 0xFF for i in range(64))
        enc = encode_base58(secret)
        self.assertTrue(87 <= len(enc) <= 88)
        self.assertSecret(enc, "private-key")

    def test_valid(self):
        self.assertEqual(guard_wallet_input(VALID), {"ok": True, "address": VALID})

    def test_hardened_extras(self):
        numbered = " ".join("%d. %s" % (i + 1, w) for i, w in enumerate(BASE_WORDS[:12]))
        self.assertSecret(numbered, "seed")
        self.assertSecret("my seed phrase is " + " ".join(BASE_WORDS[:8]), "seed")
        self.assertSecret("here it is: " + SEED12 + " thanks")
        self.assertSecret(json.dumps({"secretKey": list(range(64))}), "json-bytes")
        enc = encode_base58(bytes((i * 3 + 1) & 0xFF for i in range(64)))
        self.assertSecret("key=" + enc)
        self.assertSecret("yprv" + "A" * 100, "private-key")


class NonceParseTests(unittest.TestCase):
    def test_advance_first(self):
        hit = parse_nonce_transaction("sig-advance", advance_tx())
        self.assertIsNotNone(hit)
        self.assertIn("advanceNonce", hit["kinds"])
        self.assertTrue(hit["firstInstructionIsAdvanceNonce"])
        self.assertEqual(hit["nonceAccounts"], [NONCE_ACCT])

    def test_initialize_alias_not_first(self):
        tx = {"transaction": {"message": {"instructions": [
            system_ix("createAccount", {"newAccount": "abc"}),
            {"programId": SYSTEM_PROGRAM_ID, "parsed": {"type": "initializeNonceAccount", "info": {
                "nonceAccount": NONCE_ACCT, "nonceAuthority": VALID}}}]}}}
        hit = parse_nonce_transaction("sig-init", tx)
        self.assertIn("initializeNonce", hit["kinds"])
        self.assertFalse(hit["firstInstructionIsAdvanceNonce"])

    def test_authorize(self):
        p = parse_nonce_instruction(system_ix("authorizeNonceAccount", {
            "nonceAccount": NONCE_ACCT, "nonceAuthority": VALID, "newAuthorized": EXTERNAL}), False)
        self.assertEqual(p["kind"], "authorizeNonce")
        self.assertEqual(p["newAuthorized"], EXTERNAL)
        tx = {"transaction": {"message": {"instructions": [system_ix("authorizeNonce", {
            "nonceAccount": NONCE_ACCT, "nonceAuthority": VALID, "newAuthorized": EXTERNAL})]}}}
        self.assertIn(EXTERNAL, parse_nonce_transaction("sig-auth", tx)["authorities"])

    def test_inner_instruction(self):
        tx = {"transaction": {"message": {"instructions": [system_ix("transfer", {})]}},
              "meta": {"innerInstructions": [{"index": 0, "instructions": [
                  system_ix("advanceNonce", {"nonceAccount": NONCE_ACCT, "nonceAuthority": EXTERNAL})]}]}}
        hit = parse_nonce_transaction("sig-inner", tx)
        self.assertIn("advanceNonce", hit["kinds"])
        self.assertFalse(hit["firstInstructionIsAdvanceNonce"])

    def test_transfer_ignored(self):
        tx = {"transaction": {"message": {"instructions": [system_ix("transfer", {"source": VALID})]}}}
        self.assertIsNone(parse_nonce_transaction("sig-transfer", tx))
        self.assertIsNone(parse_nonce_transaction("x", None))


class OwnerTests(unittest.TestCase):
    def test_system(self):
        st = classify_owner(snap(SYSTEM_PROGRAM_ID))
        self.assertEqual(st, "system")
        self.assertFalse(is_takeover(st))
        self.assertEqual(decide_verdict(st, [], []), "safe")

    def test_reassigned(self):
        st = classify_owner(snap(TAKEOVER_OWNER))
        self.assertEqual(st, "reassigned")
        self.assertTrue(is_takeover(st))
        self.assertIn("reassigned", owner_headline(st, TAKEOVER_OWNER))
        self.assertEqual(decide_verdict(st, [], []), "compromised")

    def test_unfunded(self):
        st = classify_owner(None)
        self.assertEqual(st, "unfunded")
        self.assertEqual(owner_headline(st, None), "Unfunded / never used on-chain")
        self.assertEqual(decide_verdict(st, [], []), "unfunded")

    def test_caution_rules(self):
        self.assertEqual(decide_verdict("system", [{"x": 1}], []), "caution")
        self.assertEqual(decide_verdict("unfunded", [], [{"externalAuthority": True}]), "caution")


class ScanTests(unittest.TestCase):
    def test_version_message(self):
        self.assertTrue(needs_higher_transaction_version(
            'Transaction version (1) is not supported by the requesting client. Please try the request again with the '
            'following configuration parameter: "maxSupportedTransactionVersion": 1'))
        self.assertFalse(needs_higher_transaction_version("RPC timeout"))

    def test_account_fail_never_safe(self):
        r = scan_wallet(VALID, FakeDeps(account_error=True))
        self.assertFalse(r["ok"])
        self.assertEqual(r["message"], "Couldn't read this wallet right now, try again")
        self.assertFalse(can_show_safe(r))

    def test_history_fail_never_safe(self):
        r = scan_wallet(VALID, FakeDeps(account=snap(SYSTEM_PROGRAM_ID), sig_error=True))
        self.assertFalse(r["ok"])
        self.assertFalse(can_show_safe(r))

    def test_null_tx_never_safe(self):
        r = scan_wallet(VALID, FakeDeps(account=snap(SYSTEM_PROGRAM_ID), sigs=["abc"], txs={"abc": None}))
        self.assertFalse(r["ok"])
        self.assertFalse(can_show_safe(r))

    def test_safe_after_complete_read(self):
        r = scan_wallet(VALID, FakeDeps(account=snap(SYSTEM_PROGRAM_ID)))
        self.assertTrue(r["ok"])
        self.assertEqual(r["verdict"], "safe")
        self.assertEqual(r["nonceTxCount"], 0)

    def test_takeover_kept_when_history_fails(self):
        r = scan_wallet(VALID, FakeDeps(account=snap(TAKEOVER_OWNER), sig_error=True))
        self.assertTrue(r["ok"])
        self.assertEqual(r["verdict"], "compromised")
        self.assertEqual(r["ownerStatus"], "reassigned")
        self.assertTrue(r["historyIncomplete"])
        r2 = scan_wallet(VALID, FakeDeps(account=snap(TAKEOVER_OWNER), sigs=["abc"], tx_error=True))
        self.assertEqual(r2["verdict"], "compromised")
        self.assertTrue(r2["historyIncomplete"])
        self.assertFalse(can_show_safe(r2))
        self.assertIn("history was incomplete", verdict_summary(r2))

    def test_takeover_kept_when_null_tx_and_nonce_account_fails(self):
        r = scan_wallet(VALID, FakeDeps(account=snap(TAKEOVER_OWNER), sigs=["abc"], txs={"abc": None}))
        self.assertEqual(r["verdict"], "compromised")
        self.assertTrue(r["historyIncomplete"])
        r = scan_wallet(VALID, FakeDeps(account=snap(TAKEOVER_OWNER), sigs=["n1"], txs={"n1": advance_tx()},
                                        nonce_error=True))
        self.assertEqual(r["verdict"], "compromised")
        self.assertTrue(r["historyIncomplete"])

    def test_missing_account_unfunded(self):
        r = scan_wallet(VALID, FakeDeps(account=None))
        self.assertEqual(r["ownerStatus"], "unfunded")
        self.assertEqual(r["verdict"], "unfunded")

    def test_pocket_blank_history_funded_not_safe(self):
        r = scan_wallet(VALID, FakeDeps(account=snap(SYSTEM_PROGRAM_ID, 5000), sigs=[], sig_endpoint=POCKET))
        self.assertFalse(r["ok"])
        r = scan_wallet(VALID, FakeDeps(account=snap(TAKEOVER_OWNER, 5000), sigs=[], sig_endpoint=POCKET))
        self.assertEqual(r["verdict"], "compromised")
        self.assertTrue(r["historyIncomplete"])
        r = scan_wallet(VALID, FakeDeps(account=snap(SYSTEM_PROGRAM_ID, 5000), sigs=[], sig_endpoint=PRIMARY))
        self.assertEqual(r["verdict"], "safe")

    def test_nonce_external_authority_caution(self):
        deps = FakeDeps(account=snap(SYSTEM_PROGRAM_ID), sigs=["n1", "t2"], txs={"n1": advance_tx()},
                        nonce_accounts={NONCE_ACCT: nonce_account(EXTERNAL)})
        r = scan_wallet(VALID, deps)
        self.assertEqual(r["verdict"], "caution")
        self.assertEqual(r["nonceTxCount"], 1)
        self.assertTrue(r["nonceAccounts"][0]["externalAuthority"])
        self.assertEqual(len(deps.sleeps), 1)
        self.assertAlmostEqual(deps.sleeps[0], 0.22)
        self.assertIn("outside authority", verdict_summary(r))

    def test_nonce_own_authority_caution(self):
        deps = FakeDeps(account=snap(SYSTEM_PROGRAM_ID), sigs=["n1"], txs={"n1": advance_tx(VALID)},
                        nonce_accounts={NONCE_ACCT: nonce_account(VALID)})
        r = scan_wallet(VALID, deps)
        self.assertEqual(r["verdict"], "caution")
        self.assertTrue(r["nonceAccounts"][0]["authorityIsWallet"])
        self.assertIn("includes durable nonce", verdict_summary(r))

    def test_closed_nonce_account(self):
        deps = FakeDeps(account=snap(SYSTEM_PROGRAM_ID), sigs=["n1"], txs={"n1": advance_tx()},
                        nonce_accounts={NONCE_ACCT: {"snapshot": None, "raw": {"value": None}, "endpoint": PRIMARY}})
        r = scan_wallet(VALID, deps)
        self.assertFalse(r["nonceAccounts"][0]["exists"])
        self.assertEqual(r["verdict"], "caution")


class RpcClientTests(unittest.TestCase):
    def make(self, handler):
        calls = []

        def transport(endpoint, payload, timeout):
            calls.append((endpoint, payload["method"], payload["params"]))
            return handler(endpoint, payload)
        c = NonceGuardClient(transport=transport, sleep=lambda s: None)
        return c, calls

    def test_fallback_on_primary_failure(self):
        def h(ep, p):
            if ep == PRIMARY:
                raise RpcError("RPC HTTP 503")
            return {"result": {"value": {"owner": SYSTEM_PROGRAM_ID, "lamports": 5}}}
        c, calls = self.make(h)
        r = c.get_account_info(VALID)
        self.assertEqual(r["endpoint"], POCKET)
        self.assertEqual(r["snapshot"]["owner"], SYSTEM_PROGRAM_ID)
        self.assertEqual(sum(1 for x in calls if x[0] == PRIMARY), 3)  # first try + 2 retries

    def test_version_retry(self):
        def h(ep, p):
            if p["params"][1]["maxSupportedTransactionVersion"] == 0:
                return {"error": {"message": "Transaction version (1) is not supported ... maxSupportedTransactionVersion"}}
            return {"result": {"transaction": {"message": {"instructions": []}}}}
        c, calls = self.make(h)
        self.assertIsNotNone(c.get_transaction("sig"))
        self.assertEqual([x[2][1]["maxSupportedTransactionVersion"] for x in calls], [0, 1])

    def test_null_tx_does_not_retry_version_1(self):
        c, calls = self.make(lambda ep, p: {"result": None})
        with self.assertRaises(RpcError):
            c.get_transaction("sig")
        self.assertEqual([x[2][1]["maxSupportedTransactionVersion"] for x in calls], [0, 0])
        self.assertEqual([x[0] for x in calls], [PRIMARY, POCKET])

    def test_only_read_methods(self):
        c, _ = self.make(lambda ep, p: {"result": None})
        with self.assertRaises(RpcError):
            c._post(PRIMARY, "sendTransaction", [])

    def test_snapshot(self):
        self.assertIsNone(snapshot_from_account_info({"value": None}))
        s = snapshot_from_account_info({"value": {"owner": SYSTEM_PROGRAM_ID, "lamports": True, "executable": False}})
        self.assertIsNone(s["lamports"])
        self.assertFalse(s["executable"])

    def test_endpoint_allow_list(self):
        from ng.rpc import _check_url
        for bad in ("http://solana-rpc.publicnode.com", "https://evil.example/", "https://solana-rpc.publicnode.com/x"):
            with self.assertRaises(RpcError):
                _check_url(bad)
        _check_url(PRIMARY)


class DemoAndRenderTests(unittest.TestCase):
    def factory(self):
        raise AssertionError("network must not be used")

    def test_demos(self):
        self.assertEqual(load_demo("clean")["verdict"], "safe")
        self.assertEqual(load_demo("takeover")["verdict"], "compromised")
        self.assertEqual(load_demo("nonce")["verdict"], "caution")
        for d in ("clean", "takeover", "nonce"):
            out = run_check("demo " + d, self.factory)
            self.assertEqual(out["status"], "ok")
            self.assertTrue(out["result"]["demo"])
            text = render.render(out)
            self.assertIn("DEMO", text)
            self.assertIn("Not financial advice", text)
        self.assertEqual(run_check("demo", self.factory)["status"], "demo-list")
        self.assertEqual(run_check("demo nope", self.factory)["status"], "demo-list")
        self.assertEqual(run_check("", self.factory)["status"], "usage")

    def test_secret_never_network_never_echo(self):
        out = run_check(SEED12, self.factory)
        self.assertEqual(out["status"], "secret")
        text = render.render(out)
        self.assertIn("STOP", text)
        self.assertNotIn("abandon", text)
        self.assertNotIn("ability", text)

    def test_invalid(self):
        self.assertEqual(run_check("hello", self.factory)["status"], "invalid")

    def test_render_compromised_caution(self):
        t = render.render({"status": "ok", "result": load_demo("takeover")})
        self.assertIn("WALLET COMPROMISED", t)
        self.assertIn("Never send more SOL", t)
        t = render.render({"status": "ok", "result": load_demo("nonce")})
        self.assertIn("External third party is the nonce authority", t)
        self.assertIn("Stop signing prompts", t)
        t = render.render({"status": "error", "message": "Couldn't read this wallet right now, try again"})
        self.assertIn("No Safe verdict", t)
        for text in (render.usage(), t):
            self.assertNotIn("http", text)
            self.assertLessEqual(len(text.encode("utf-16-le")) // 2, 4096)


if __name__ == "__main__":
    unittest.main(verbosity=2)
