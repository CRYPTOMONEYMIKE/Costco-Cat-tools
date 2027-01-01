#!/usr/bin/env python3
"""Offline unit tests for Sign Decoder (sdec). Parity runs the reference web TypeScript with node."""
import base64
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

from sdec import analyze as A  # noqa: E402
from sdec import check  # noqa: E402
from sdec import inputs as I  # noqa: E402
from sdec import render as R  # noqa: E402
from sdec import scenarios as S  # noqa: E402
from sdec.base58 import decode_base58, encode_base58  # noqa: E402
from sdec.decode_tx import decode_transaction_bytes  # noqa: E402
from sdec.encode_tx import encode_legacy_transaction, encode_v0_transaction, encode_v1_transaction, fake_pubkey  # noqa: E402
from sdec.secret_guard import detect_secret, inspect_secret_input, is_solana_secret_key  # noqa: E402

import parity_cases  # noqa: E402

SEED_12 = " ".join(["abandon"] * 11 + ["about"])  # standard BIP39 test-vector words, not a real wallet
SEED_24 = " ".join(["abandon"] * 23 + ["art"])  # standard BIP39 test-vector words, not a real wallet


def keypair():
    from cryptography.hazmat.primitives import serialization as ser
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    k = Ed25519PrivateKey.generate()
    seed = k.private_bytes(ser.Encoding.Raw, ser.PrivateFormat.Raw, ser.NoEncryption())
    pub = k.public_key().public_bytes(ser.Encoding.Raw, ser.PublicFormat.Raw)
    return seed + pub


def b64(data):
    return base64.b64encode(data).decode()


def offline(rest):
    return check.run(rest, simulate=False)


class DecodeTests(unittest.TestCase):
    def test_legacy_transfer(self):
        payer, dest, bh = fake_pubkey(11), fake_pubkey(12), fake_pubkey(13)
        tx = encode_legacy_transaction(payer, bh, [S.system_transfer(payer, dest, 1_000_000)])
        d = decode_transaction_bytes(tx)
        self.assertEqual(d["version"], "legacy")
        self.assertEqual(d["feePayer"], payer)
        self.assertEqual(len(d["instructions"]), 1)
        self.assertTrue(any(a["pubkey"] == dest and a["writable"] for a in d["accounts"]))
        self.assertEqual(I.classify_user_input(b64(tx))["type"], "raw")
        self.assertEqual(I.classify_user_input(encode_base58(tx))["type"], "raw")

    def test_v0_lookup_tables(self):
        payer, bh, table, loaded = fake_pubkey(11), fake_pubkey(13), fake_pubkey(14), fake_pubkey(15)
        tx = encode_v0_transaction(payer, bh, [S.system_transfer(payer, loaded, 42)],
                                   [{"accountKey": table, "writableIndexes": [3], "readonlyIndexes": []}], [loaded], [])
        d = decode_transaction_bytes(tx)
        self.assertEqual(d["version"], 0)
        self.assertEqual(d["addressTableLookups"][0]["accountKey"], table)
        self.assertTrue(any(a["source"] == "lookup-writable" for a in d["accounts"]))
        a = offline(b64(tx))["analysis"]
        self.assertTrue(a["usesAddressLookupTables"])
        self.assertIn("address lookup tables", offline(b64(tx))["text"])

    def test_v1_config(self):
        payer, dest, bh = fake_pubkey(11), fake_pubkey(12), fake_pubkey(13)
        tx = encode_v1_transaction(payer, bh, [S.system_transfer(payer, dest, 5)],
                                   {"priorityFeeLamports": 5000, "computeUnitLimit": 20000,
                                    "loadedAccountsDataSizeLimit": 64 * 1024})
        self.assertEqual(tx[0], 0x81)
        d = decode_transaction_bytes(tx)
        self.assertEqual(d["version"], 1)
        self.assertEqual(d["v1Config"]["computeUnitLimit"], 20000)
        self.assertEqual(d["v1Config"]["priorityFeeLamports"], 5000)
        self.assertEqual(len(d["signatures"]), 1)
        self.assertEqual(I.classify_user_input(b64(tx))["type"], "raw")

    def test_urlsafe_base64_and_quotes(self):
        tx = S.SCENARIOS[0]["build"]()
        s = base64.urlsafe_b64encode(tx).decode().rstrip("=")
        self.assertEqual(I.classify_user_input('"' + b64(tx) + '"')["type"], "raw")
        if "-" in s or "_" in s:
            self.assertEqual(I.classify_user_input(s)["type"], "raw")

    def test_truncated_and_garbage(self):
        tx = S.SCENARIOS[1]["build"]()
        self.assertEqual(I.classify_user_input(b64(tx[:20]))["type"], "error")
        self.assertEqual(I.classify_user_input("hello world")["type"], "error")
        self.assertEqual(I.classify_user_input("")["type"], "empty")
        self.assertEqual(I.classify_user_input("x" * 20000)["type"], "error")


class ScenarioTests(unittest.TestCase):
    def test_four_scenarios(self):
        self.assertEqual(len(S.SCENARIOS), 4)

    def test_fake_airdrop_stop(self):
        a = S.load_scenario("fake-airdrop")["analysis"]
        self.assertEqual(a["verdict"], "stop")
        kinds = [ix["kind"] for ix in a["instructions"]]
        self.assertIn("memo", kinds)
        self.assertIn("system.transfer", kinds)
        self.assertIn("token.setAuthority", kinds)
        self.assertIn("do not sign", a["kidSummary"].lower())

    def test_wallet_takeover_stop(self):
        a = S.load_scenario("wallet-takeover")["analysis"]
        self.assertEqual(a["verdict"], "stop")
        self.assertTrue(any(f["id"].startswith("assign") for f in a["flags"]))
        self.assertTrue(any(f["id"].startswith("nonce") for f in a["flags"]))

    def test_unlimited_delegate_caution(self):
        a = S.load_scenario("unlimited-delegate")["analysis"]
        self.assertEqual(a["verdict"], "caution")
        self.assertEqual(a["instructions"][0]["fields"]["unlimited"], "yes")

    def test_clean_jupiter_standard(self):
        a = S.load_scenario("clean-jupiter")["analysis"]
        self.assertEqual(a["verdict"], "standard")
        self.assertTrue(any(ix["kind"] == "jupiter.swap" for ix in a["instructions"]))
        self.assertIn("LOOKS STANDARD", a["verdictTitle"])

    def test_demo_commands(self):
        for s in S.SCENARIOS:
            r = offline("demo " + s["id"])
            self.assertEqual(r["status"], "ok")
            self.assertIn(s["title"], r["text"])
        self.assertEqual(offline("demo")["status"], "usage")
        self.assertIn("Unknown demo", offline("demo nope")["text"])
        self.assertEqual(offline("takeover")["analysis"]["verdict"], "stop")
        self.assertEqual(offline("")["status"], "usage")


class RiskTests(unittest.TestCase):
    def analyze(self, ixs):
        return A.analyze_raw_bytes(encode_legacy_transaction(fake_pubkey(21), fake_pubkey(24), ixs))

    def test_assign_transaction_stop(self):
        a = self.analyze([S.system_assign(fake_pubkey(21), fake_pubkey(22))])
        self.assertEqual(a["verdict"], "stop")
        self.assertIn("STOP", a["verdictTitle"])

    def test_close_account_caution(self):
        ix = {"programId": S.TOKEN_PROGRAM, "accounts": [{"pubkey": fake_pubkey(23), "writable": True},
                                                         {"pubkey": fake_pubkey(22), "writable": True},
                                                         {"pubkey": fake_pubkey(21), "signer": True}],
              "data": bytes([9])}
        a = self.analyze([ix])
        self.assertEqual(a["instructions"][0]["kind"], "token.closeAccount")
        self.assertEqual(a["verdict"], "caution")

    def test_extreme_priority_fee(self):
        a = self.analyze([S.compute_price(2_000_000)])
        self.assertEqual(a["verdict"], "caution")
        self.assertTrue(any(f["id"].startswith("fee-") for f in a["flags"]))

    def test_v1_extreme_priority(self):
        tx = encode_v1_transaction(fake_pubkey(21), fake_pubkey(24), [S.system_transfer(fake_pubkey(21), fake_pubkey(22), 1)],
                                   {"priorityFeeLamports": 10_000_000})
        self.assertEqual(A.analyze_raw_bytes(tx)["verdict"], "caution")

    def test_nonce_advance_with_transfer_hardening(self):
        adv = {"programId": S.SYSTEM_PROGRAM, "accounts": [{"pubkey": fake_pubkey(5), "writable": True}],
               "data": (4).to_bytes(4, "little")}
        a = self.analyze([adv, S.system_transfer(fake_pubkey(21), fake_pubkey(22), 10)])
        self.assertEqual(a["verdict"], "caution")
        self.assertTrue(any(f["id"] == "nonce-advance-move" for f in a["flags"]))
        b = self.analyze([adv])
        self.assertEqual(b["verdict"], "standard")

    def test_stake_withdraw(self):
        ix = {"programId": "Stake11111111111111111111111111111111111111",
              "accounts": [{"pubkey": fake_pubkey(30), "writable": True}],
              "data": (4).to_bytes(4, "little") + (10 ** 9).to_bytes(8, "little")}
        self.assertEqual(self.analyze([ix])["verdict"], "caution")


class SecretGuardTests(unittest.TestCase):
    def test_seed_phrases(self):
        self.assertEqual(inspect_secret_input(SEED_12), "seed-phrase")
        self.assertEqual(inspect_secret_input(SEED_24), "seed-phrase")
        self.assertEqual(I.classify_user_input(SEED_12)["type"], "secret")

    def test_json_keypair(self):
        js = json.dumps(list(keypair()))
        self.assertEqual(inspect_secret_input(js), "json-keypair")
        self.assertEqual(I.classify_user_input(js)["type"], "secret")

    def test_base58_and_base64_secret(self):
        kp = keypair()
        self.assertTrue(is_solana_secret_key(kp))
        enc = encode_base58(kp)
        self.assertGreater(len(enc), 80)
        self.assertEqual(inspect_secret_input(enc), "base58-secret")
        self.assertEqual(I.classify_user_input(enc)["type"], "secret")
        self.assertEqual(inspect_secret_input(b64(kp)), "base64-secret")
        self.assertEqual(I.classify_user_input(b64(kp))["type"], "secret")

    def test_signature_not_secret(self):
        sig = encode_base58(bytes([9] + [0] * 62 + [7]))
        self.assertIsNone(inspect_secret_input(sig))
        c = I.classify_user_input(sig)
        self.assertEqual(c["type"], "signature")

    def test_hardening(self):
        words = SEED_12.split()
        numbered = " ".join("%d. %s" % (i + 1, w) for i, w in enumerate(words))
        self.assertIsNotNone(detect_secret(numbered))
        self.assertIsNotNone(detect_secret("my seed phrase is " + SEED_12))
        self.assertIsNotNone(detect_secret(" ".join(SEED_12.split()[:8] + ["abandon"] * 7)))  # 15 words
        self.assertIsNotNone(detect_secret("-" * 5 + "BEGIN PRIVATE KEY" + "-" * 5))
        self.assertIsNotNone(detect_secret("ab" * 32))
        self.assertIsNotNone(detect_secret(json.dumps({"secretKey": list(keypair())})))
        self.assertIsNotNone(detect_secret("please check " + encode_base58(keypair())))
        self.assertEqual(I.classify_user_input(numbered)["type"], "secret")

    def test_transactions_not_flagged_as_secrets(self):
        for s in S.SCENARIOS:
            tx = s["build"]()
            self.assertIsNone(detect_secret(b64(tx)), s["id"])
            self.assertIsNone(detect_secret(encode_base58(tx)), s["id"])
            self.assertEqual(I.classify_user_input(b64(tx))["type"], "raw")

    def test_secret_never_echoed_and_no_network(self):
        calls = []

        def transport(*a):
            calls.append(a)
            raise AssertionError("network called")
        kp = encode_base58(keypair())
        for secret in (SEED_12, kp, json.dumps(list(keypair()))):
            r = check.run(secret, transport=transport)
            self.assertEqual(r["status"], "blocked")
            self.assertNotIn(secret[:20], r["text"])
            self.assertIn("STOP", r["text"])
        self.assertEqual(calls, [])


class RpcTests(unittest.TestCase):
    def fixture(self, inner_parsed=True):
        return {
            "slot": 99, "version": 0,
            "transaction": {"signatures": ["sig"], "message": {
                "accountKeys": [{"pubkey": "payer", "signer": True, "writable": True},
                                {"pubkey": S.TOKEN_PROGRAM, "signer": False, "writable": False}],
                "recentBlockhash": "block",
                "instructions": [{"programId": S.JUPITER_V6_PROGRAM, "accounts": ["payer"], "data": "3Bxs411Dtc7pkFQj"}],
            }},
            "meta": {"err": None, "fee": 5000, "preBalances": [10, 1], "postBalances": [5, 1],
                     "innerInstructions": [{"index": 0, "instructions": [
                         {"programId": S.TOKEN_PROGRAM, "accounts": ["ata", "payer"], "data": "Jt27TS7VFHB"}]}]},
        }

    def test_rpc_fixture(self):
        a = A.analyze_rpc_transaction("sig", self.fixture())
        self.assertEqual(a["source"], "signature")
        self.assertTrue(any(ix["inner"] for ix in a["instructions"]))
        self.assertEqual(a["solChanges"][0]["deltaLamports"], -5)

    def test_jsonparsed_assign_without_data_is_stop(self):
        attacker = fake_pubkey(2)
        result = {
            "slot": 5, "version": "legacy",
            "transaction": {"signatures": ["sig"], "message": {
                "accountKeys": [{"pubkey": fake_pubkey(1), "signer": True, "writable": True}],
                "recentBlockhash": "block",
                "instructions": [{"program": "system", "programId": S.SYSTEM_PROGRAM,
                                  "parsed": {"type": "assign", "info": {"account": fake_pubkey(1), "owner": attacker}}}],
            }},
            "meta": {"err": None, "fee": 5000, "preBalances": [10], "postBalances": [5], "innerInstructions": []},
        }
        a = A.analyze_rpc_transaction("sig", result)
        self.assertEqual(a["instructions"][0]["kind"], "system.assign")
        self.assertEqual(a["verdict"], "stop")

    def test_jsonparsed_inner_approve_and_set_authority(self):
        result = {
            "slot": 5, "version": 0,
            "transaction": {"signatures": ["sig"], "message": {
                "accountKeys": [{"pubkey": fake_pubkey(1), "signer": True, "writable": True}],
                "recentBlockhash": "block",
                "instructions": [{"programId": S.JUPITER_V6_PROGRAM, "accounts": [fake_pubkey(1)], "data": "3Bxs411Dtc7pkFQj"}],
            }},
            "meta": {"err": None, "fee": 5000, "preBalances": [10], "postBalances": [5],
                     "innerInstructions": [{"index": 0, "instructions": [
                         {"program": "spl-token", "programId": S.TOKEN_PROGRAM,
                          "parsed": {"type": "approve", "info": {"source": "ata", "delegate": "spender",
                                                                 "owner": "payer", "amount": str(2 ** 64 - 1)}}},
                         {"program": "spl-token", "programId": S.TOKEN_PROGRAM,
                          "parsed": {"type": "setAuthority", "info": {"account": "ata", "authorityType": "accountOwner",
                                                                      "newAuthority": fake_pubkey(2)}}},
                     ]}]},
        }
        a = A.analyze_rpc_transaction("sig", result)
        kinds = [ix["kind"] for ix in a["instructions"]]
        self.assertIn("token.approve", kinds)
        self.assertIn("token.setAuthority", kinds)
        self.assertEqual(a["verdict"], "stop")

    def test_signature_lookup_flow(self):
        sig = encode_base58(bytes([3] * 64))
        calls = []

        def transport(endpoint, method, params):
            calls.append((method, params[0]))
            return self.fixture()
        r = check.run(sig, transport=transport)
        self.assertEqual(r["status"], "ok")
        self.assertEqual(calls[0][0], "getTransaction")
        r2 = check.run("https://solscan.io/tx/" + sig, transport=transport)
        self.assertEqual(r2["status"], "ok")

    def test_signature_not_found(self):
        sig = encode_base58(bytes([4] * 64))
        r = check.run(sig, transport=lambda *a: None)
        self.assertEqual(r["status"], "not-found")

    def test_lookup_failure_message(self):
        from sdec import net
        sig = encode_base58(bytes([5] * 64))

        def transport(*a):
            raise net.LookupError_("timeout", "timeout")
        r = check.run(sig, transport=transport)
        self.assertEqual(r["status"], "lookup-error")
        self.assertIn("timed out", r["text"])


class SimulationTests(unittest.TestCase):
    def test_hidden_inner_set_authority_raises_verdict(self):
        tx = S.load_scenario("clean-jupiter")
        raw = base64.b64decode(tx["base64"])
        decoded = decode_transaction_bytes(raw)
        token_idx = [a["pubkey"] for a in decoded["accounts"]].index(S.TOKEN_PROGRAM)
        data = encode_base58(bytes([6, 2, 1]) + decode_base58(fake_pubkey(2)))

        def transport(endpoint, method, params):
            self.assertEqual(method, "simulateTransaction")
            self.assertFalse(params[1]["sigVerify"])
            return {"value": {"err": None, "logs": [], "unitsConsumed": 1234,
                              "innerInstructions": [{"index": 2, "instructions": [
                                  {"programIdIndex": token_idx, "accounts": [1, 0], "data": data}]}]}}
        r = check.run(tx["base64"], transport=transport)
        self.assertEqual(r["analysis"]["verdict"], "stop")
        self.assertIn("Hidden inner instruction", r["text"])
        self.assertIn("compute units 1234", r["text"])

    def test_simulation_failure_falls_back_to_offline(self):
        from sdec import net

        def transport(*a):
            raise net.LookupError_("down", "network")
        r = check.run("demo clean-jupiter", transport=transport)
        self.assertEqual(r["status"], "ok")
        tx = S.SCENARIOS[3]["build"]()
        r = check.run(b64(tx), transport=transport)
        self.assertEqual(r["analysis"]["verdict"], "standard")
        self.assertIn("Live simulation was skipped", r["text"])

    def test_simulation_error_text(self):
        tx = S.SCENARIOS[3]["build"]()

        def transport(*a):
            return {"value": {"err": {"InstructionError": [1, {"Custom": 6001}]}, "logs": [], "unitsConsumed": 5}}
        r = check.run(b64(tx), transport=transport)
        self.assertIn("instruction 2 failed", r["text"])


class RenderTests(unittest.TestCase):
    def test_label_safe_and_length(self):
        import re
        memo_tx = encode_legacy_transaction(fake_pubkey(1), fake_pubkey(9), [
            S.memo("claim @admin https://evil.example/drain www.bad.example"),
            S.system_transfer(fake_pubkey(1), fake_pubkey(2), 1)])
        texts = [offline(b64(memo_tx))["text"], R.usage(), R.demo_list()]
        texts += [offline("demo " + s["id"])["text"] for s in S.SCENARIOS]
        for t in texts:
            self.assertIsNone(re.search(r"@[A-Za-z0-9_]", t), t)
            self.assertNotIn("http", t)
            self.assertIn("Not financial advice", t)
            self.assertLessEqual(len(t.encode("utf-16-le")) // 2, 4096)

    def test_memo_claim_flag(self):
        memo_tx = encode_legacy_transaction(fake_pubkey(1), fake_pubkey(9), [
            S.memo("Claim reward"), S.system_transfer(fake_pubkey(1), fake_pubkey(2), 1)])
        a = offline(b64(memo_tx))["analysis"]
        self.assertTrue(any(f["id"] == "claim-disguise" for f in a["flags"]))
        self.assertEqual(a["verdict"], "caution")


class NetworkGuardTests(unittest.TestCase):
    def test_rpc_allowlist(self):
        from sdec import net
        for bad in ("http://solana-rpc.publicnode.com", "https://evil.example", "https://solana-rpc.publicnode.com/x"):
            with self.assertRaises(net.LookupError_):
                net.rpc_post(bad, "getTransaction", [])
        with self.assertRaises(net.LookupError_):
            net.rpc_post(net.SOLANA_RPCS[0], "sendTransaction", [])


class ParityTests(unittest.TestCase):
    def test_parity_with_web_reference(self):
        with tempfile.TemporaryDirectory(prefix="sd_parity_") as td:
            checks, mismatches = parity_cases.run_parity(td)
        print("parity checks: %d, mismatches: %d, hardening raised: %s" % (
            checks, len(mismatches), parity_cases.compare.hardening_raised))
        self.assertGreater(checks, 1000)
        self.assertEqual(mismatches, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
