#!/usr/bin/env python3
"""Offline unit tests for Program Guard (Telegram v1). No network: RPC is faked."""
import base64
import os
import sys
import threading
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pg import fmt  # noqa: E402
from pg.analyze import analyze_program  # noqa: E402
from pg.base58 import decode_base58, encode_base58, is_base58_secret_key, is_solana_pubkey  # noqa: E402
from pg.classify import (BPF_LOADER_1, BPF_LOADER_2, BPF_LOADER_UPGRADEABLE, NATIVE_LOADER, SPL_GOVERNANCE,  # noqa: E402
                         SQUADS_V3, SQUADS_V4, SYSTEM_PROGRAM, classify_authority_account, classify_loader,
                         describe_non_program, extract_program_data_address, extract_program_data_header,
                         is_non_upgradeable_loader)
from pg.ed25519 import is_on_curve, is_on_curve_address  # noqa: E402
from pg.guard import inspect_program_input  # noqa: E402
from pg.rpc import RpcUnavailableError, SolanaRpcClient  # noqa: E402

PROGRAM_ID = "SQDS4ep65T869zMMBKyuUq6aD6EgTu8psMjkvj52pCf"
PROGRAM_DATA = "Fy3YMJCvwbAXUgUM5b91ucUVA3jYzwWLHL3MwBqKsh8n"
ON_CURVE_WALLET = "9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM"
JUPITER_LOCK = "LocpQgucEQHbqNABEYvBvwoxCPsSbG91A1QaQhQQqjn"
JUPITER_LOCK_PDA = "JADaUV8kvDpDbJr55wxXJHVaBS3VCj8thZZHjfeuCVLd"
MARINADE_NULL_PDA = "551FBXSXdhcRDDkdcb3ThDRg84Mwe5Zs6YjJ1EEoyzBp"
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
dash = "-" * 5
SEED_12 = " ".join("abandon ability able about above absent absorb abstract absurd abuse access accident".split())
BASE58_KEYPAIR_SAMPLE = "1GMkH3brNXiNNs1tiFZHu4yZSRrzJwxi5wB9bHFtMinfCXNnR1adh8Vo8NTheK4evneedH4qmvjeqcBBNAefgS"


def acct(owner, executable=False, data=None):
    return {"executable": executable, "owner": owner, "lamports": 1, "data": data}


class FakeRpc:
    """accounts: pubkey -> snapshot or None. records every call."""
    def __init__(self, accounts, block_time=1710000000, fail=False):
        self.accounts = accounts
        self.block_time = block_time
        self.fail = fail
        self.calls = []

    def get_account_info(self, pubkey, data_slice=None):
        self.calls.append(("getAccountInfo", pubkey, data_slice))
        if self.fail:
            raise RpcUnavailableError("RPC HTTP 503")
        return self.accounts.get(pubkey)

    def get_block_time(self, slot):
        self.calls.append(("getBlockTime", slot, None))
        return self.block_time


def upgradeable_program(authority, authority_account, pd_data=None):
    return {
        PROGRAM_ID: acct(BPF_LOADER_UPGRADEABLE, True,
                         {"parsed": {"type": "program", "info": {"programData": PROGRAM_DATA}}}),
        PROGRAM_DATA: acct(BPF_LOADER_UPGRADEABLE, False, pd_data or
                           {"parsed": {"type": "programData", "info": {"slot": 10, "authority": authority}}}),
        authority: authority_account,
    }


class Base58Tests(unittest.TestCase):
    def test_pubkeys(self):
        for k in (PROGRAM_ID, SYSTEM_PROGRAM, "MarBmsSgKXdrN1egZf5sqe1TMai9K1rChYNDJgjq7aD"):
            self.assertTrue(is_solana_pubkey(k), k)
        for k in ("", "not-a-key", "0OIl111111111111111111111111111111", "abc"):
            self.assertFalse(is_solana_pubkey(k), k)

    def test_roundtrip(self):
        b = bytes(range(1, 33))
        self.assertEqual(decode_base58(encode_base58(b)), b)
        self.assertEqual(encode_base58(bytes(32)), SYSTEM_PROGRAM)
        self.assertEqual(decode_base58(SYSTEM_PROGRAM), bytes(32))

    def test_secret_key(self):
        self.assertTrue(is_base58_secret_key(BASE58_KEYPAIR_SAMPLE))
        self.assertFalse(is_base58_secret_key(PROGRAM_ID))


class CurveTests(unittest.TestCase):
    def test_on_curve(self):
        for a in (ON_CURVE_WALLET, "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA", SYSTEM_PROGRAM):
            self.assertTrue(is_on_curve_address(a), a)
        self.assertTrue(is_on_curve(decode_base58(ON_CURVE_WALLET)))

    def test_off_curve_pdas(self):
        for a in (JUPITER_LOCK_PDA, "FytDrVzDybM1TwFQPGb8qaxZR7dBCzNeqT3vtQsceZQK",
                  "5u7o2WGgHckh18opTfPsqKb8E3nhDKcReBrbzUeXg2n7", MARINADE_NULL_PDA,
                  "dPpFfahSWhm5M2RB3nVaHsXfnh9ooz5bWtR3WeUguDH"):
            self.assertFalse(is_on_curve_address(a), a)

    def test_wrong_length(self):
        self.assertFalse(is_on_curve(bytes(31)))
        self.assertFalse(is_on_curve_address("0OIl"))


class GuardTests(unittest.TestCase):
    def refused(self, text):
        g = inspect_program_input(text)
        self.assertFalse(g["ok"], text[:20])
        self.assertTrue(g["refused_private"], text[:20])
        self.assertNotIn(text.strip()[:12], g["reason"])

    def test_secrets_refused(self):
        numbered = " ".join("%d. %s" % (i + 1, w) for i, w in enumerate(SEED_12.split()))
        for s in (SEED_12, SEED_12 + " " + SEED_12, numbered, "11" * 32, "0x" + "ab" * 32, "0X" + "AB" * 32,
                  "11" * 64, "[" + ",".join(str(i) for i in range(64)) + "]",
                  '{"secretKey": [' + ",".join(["1"] * 64) + "]}",
                  dash + "BEGIN OPENSSH PRIVATE KEY" + dash + "\nabc", dash + "BEGIN RSA PRIVATE KEY" + dash,
                  "xprv9s21ZrQH143K3QTDL4LXw2F7HEK3wJUD2nW2nRk4stbPy6cq3jPPqjiChkVvvNKmPGJxWUtg6LnF5kejMRNNU3TGtRBeJgk33yuGBxrMPHi",
                  "nsec1vl029mgpspedva04g90vltkh6fvh240zqtv9k0t9af8935ke9laqsnlfe5", BASE58_KEYPAIR_SAMPLE):
            self.refused(s)

    def test_public_inputs_ok(self):
        g = inspect_program_input(PROGRAM_ID)
        self.assertTrue(g["ok"])
        self.assertEqual(g["label"], "Squads v4")
        self.assertEqual(inspect_program_input("squads v4")["program_id"], PROGRAM_ID)
        self.assertEqual(inspect_program_input("Jupiter Lock")["program_id"], JUPITER_LOCK)
        self.assertEqual(inspect_program_input("https://solscan.io/account/" + JUPITER_LOCK)["program_id"], JUPITER_LOCK)
        self.assertEqual(inspect_program_input("solscan.io/account/%s?cluster=mainnet" % JUPITER_LOCK)["program_id"],
                         JUPITER_LOCK)

    def test_invalid(self):
        for s in ("hello", "definitely-not-base58", "abc"):
            g = inspect_program_input(s)
            self.assertFalse(g["ok"])
            self.assertFalse(g["refused_private"])
        self.assertTrue(inspect_program_input("")["usage"])


class ClassifyTests(unittest.TestCase):
    def test_loaders(self):
        self.assertEqual(classify_loader(BPF_LOADER_UPGRADEABLE), "upgradeable")
        self.assertFalse(is_non_upgradeable_loader("upgradeable"))
        for o, k in ((BPF_LOADER_2, "bpf-loader-2"), (BPF_LOADER_1, "bpf-loader-1"), (NATIVE_LOADER, "native")):
            self.assertEqual(classify_loader(o), k)
            self.assertTrue(is_non_upgradeable_loader(k))

    def test_jsonparsed(self):
        p = acct(BPF_LOADER_UPGRADEABLE, True, {"parsed": {"type": "program", "info": {"programData": PROGRAM_DATA}}})
        self.assertEqual(extract_program_data_address(p), PROGRAM_DATA)
        self.assertEqual(extract_program_data_header(acct(BPF_LOADER_UPGRADEABLE, data={
            "parsed": {"type": "programData", "info": {"slot": 12, "authority": None}}})),
            {"slot": 12, "authority": None})
        self.assertEqual(extract_program_data_header(acct(BPF_LOADER_UPGRADEABLE, data={
            "parsed": {"type": "programData", "info": {"slot": 99, "authority": JUPITER_LOCK_PDA}}})),
            {"slot": 99, "authority": JUPITER_LOCK_PDA})

    def test_base64_headers(self):
        h = bytearray(45)
        h[0] = 3
        h[4] = 12
        h[12] = 1
        h[13:45] = decode_base58(JUPITER_LOCK_PDA)
        enc = base64.b64encode(bytes(h)).decode()
        self.assertEqual(extract_program_data_header(acct(BPF_LOADER_UPGRADEABLE, data=[enc, "base64"])),
                         {"slot": 12, "authority": JUPITER_LOCK_PDA})
        h[12] = 0
        enc = base64.b64encode(bytes(h[:13])).decode()
        self.assertEqual(extract_program_data_header(acct(BPF_LOADER_UPGRADEABLE, data=[enc, "base64"])),
                         {"slot": 12, "authority": None})
        prog = bytearray(36)
        prog[0] = 2
        prog[4:36] = decode_base58(PROGRAM_DATA)
        self.assertEqual(extract_program_data_address(acct(BPF_LOADER_UPGRADEABLE, True,
                                                           [base64.b64encode(bytes(prog)).decode(), "base64"])),
                         PROGRAM_DATA)

    def test_authority_kinds(self):
        self.assertEqual(classify_authority_account(ON_CURVE_WALLET, acct(SYSTEM_PROGRAM))["kind"], "single-wallet")
        missing = classify_authority_account(ON_CURVE_WALLET, None)
        self.assertEqual(missing["kind"], "single-wallet")
        self.assertFalse(missing["accountExists"])
        # K2 v1 BLOCKER: off-curve PDAs are program-controlled, not single wallets
        self.assertEqual(classify_authority_account(JUPITER_LOCK_PDA, acct(SYSTEM_PROGRAM))["kind"], "off-curve-pda")
        self.assertEqual(classify_authority_account(MARINADE_NULL_PDA, None)["kind"], "off-curve-pda")
        for owner, kind in ((SQUADS_V4, "recognized-squads-v4"), (SQUADS_V3, "recognized-squads-v3"),
                            (SPL_GOVERNANCE, "recognized-spl-governance")):
            self.assertEqual(classify_authority_account(ON_CURVE_WALLET, acct(owner))["kind"], kind)
        other = classify_authority_account(ON_CURVE_WALLET, acct(JUPITER_LOCK))
        self.assertEqual(other["kind"], "program-controlled")
        self.assertIn("not a single wallet", other["summary"])

    def test_non_program_text(self):
        self.assertIn("token mint", describe_non_program(acct("Tokenkeg", data={"parsed": {"type": "mint"}})))
        self.assertIn("token account", describe_non_program(acct("Tokenkeg", data={"parsed": {"type": "account"}})))
        self.assertIn("wallet", describe_non_program(acct(SYSTEM_PROGRAM)))


class RpcTests(unittest.TestCase):
    def test_encoding_with_dataslice(self):
        seen = []

        def poster(url, payload, timeout):
            seen.append(payload)
            return {"jsonrpc": "2.0", "id": 1, "result": {"value": None}}
        c = SolanaRpcClient(poster=poster)
        c.get_account_info(PROGRAM_DATA, {"offset": 0, "length": 45})
        c.get_account_info(PROGRAM_ID)
        # K2 v1 HIGH-IMPACT: base64 when dataSlice is set, so the RPC does not return the whole ELF
        self.assertEqual(seen[0]["params"][1]["encoding"], "base64")
        self.assertEqual(seen[0]["params"][1]["dataSlice"], {"offset": 0, "length": 45})
        self.assertEqual(seen[1]["params"][1]["encoding"], "jsonParsed")

    def test_fallback(self):
        hosts = []

        def poster(url, payload, timeout):
            hosts.append(url)
            if len(hosts) < 3:
                raise RpcUnavailableError("RPC HTTP 503")
            return {"result": {"value": acct(SYSTEM_PROGRAM)}}
        c = SolanaRpcClient(poster=poster)
        self.assertEqual(c.get_account_info(PROGRAM_ID)["owner"], SYSTEM_PROGRAM)
        self.assertEqual(len(hosts), 3)

    def test_all_fail(self):
        def poster(url, payload, timeout):
            return {"error": {"code": -32000, "message": "down"}}
        with self.assertRaises(RpcUnavailableError):
            SolanaRpcClient(poster=poster).get_account_info(PROGRAM_ID)

    def test_only_read_methods(self):
        with self.assertRaises(RpcUnavailableError):
            SolanaRpcClient(poster=lambda *a: {}).call("sendTransaction", [])

    def test_block_time_error_is_none(self):
        c = SolanaRpcClient(poster=lambda *a: {"error": {"code": -32001, "message": "cleaned up"}})
        self.assertIsNone(c.get_block_time(5))


class AnalyzeTests(unittest.TestCase):
    def test_immutable_null_authority(self):
        rpc = FakeRpc(upgradeable_program(None, None))
        r = analyze_program(PROGRAM_ID, rpc)
        self.assertEqual(r["verdict"], "immutable")
        self.assertEqual(r["title"], "Immutable (Frozen Forever)")
        self.assertEqual(r["lastUpgradedUnix"], 1710000000)

    def test_non_upgradeable_loader(self):
        r = analyze_program(PROGRAM_ID, FakeRpc({PROGRAM_ID: acct(BPF_LOADER_2, True, ["", "base64"])}))
        self.assertEqual(r["verdict"], "immutable")

    def test_squads_owned(self):
        r = analyze_program(PROGRAM_ID, FakeRpc(upgradeable_program(ON_CURVE_WALLET, acct(SQUADS_V4))))
        self.assertEqual(r["verdict"], "upgradeable-program")
        self.assertEqual(r["authority"]["kind"], "recognized-squads-v4")

    def test_single_wallet(self):
        r = analyze_program(PROGRAM_ID, FakeRpc(upgradeable_program(ON_CURVE_WALLET, acct(SYSTEM_PROGRAM))))
        self.assertEqual(r["verdict"], "upgradeable-wallet")
        self.assertIn("Caution", r["title"])

    def test_off_curve_system_pda(self):
        r = analyze_program(PROGRAM_ID, FakeRpc(upgradeable_program(JUPITER_LOCK_PDA, acct(SYSTEM_PROGRAM))))
        self.assertEqual(r["verdict"], "upgradeable-program")
        self.assertEqual(r["title"], "Upgradeable (Program-Controlled Admin)")
        self.assertEqual(r["authority"]["kind"], "off-curve-pda")

    def test_off_curve_null_pda(self):
        r = analyze_program(PROGRAM_ID, FakeRpc(upgradeable_program(MARINADE_NULL_PDA, None)))
        self.assertEqual(r["verdict"], "upgradeable-program")
        self.assertEqual(r["authority"]["kind"], "off-curve-pda")

    def test_base64_programdata(self):
        h = bytearray(45)
        h[0] = 3
        h[4] = 7
        h[12] = 1
        h[13:45] = decode_base58(JUPITER_LOCK_PDA)
        accounts = upgradeable_program(None, acct(SYSTEM_PROGRAM),
                                       [base64.b64encode(bytes(h)).decode(), "base64"])
        accounts[JUPITER_LOCK_PDA] = acct(SYSTEM_PROGRAM)
        rpc = FakeRpc(accounts)
        r = analyze_program(PROGRAM_ID, rpc)
        self.assertEqual(r["verdict"], "upgradeable-program")
        self.assertEqual(r["lastUpgradedSlot"], 7)
        pd_calls = [c for c in rpc.calls if c[1] == PROGRAM_DATA]
        self.assertEqual(pd_calls[0][2], {"offset": 0, "length": 45})

    def test_mint_not_program(self):
        r = analyze_program(USDC, FakeRpc({USDC: acct("TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA", False,
                                                      {"parsed": {"type": "mint", "info": {}}})}))
        self.assertEqual(r["verdict"], "not-program")
        self.assertRegex(r["kidSummary"], "(?i)token mint")

    def test_not_found(self):
        r = analyze_program(USDC, FakeRpc({}))
        self.assertEqual(r["verdict"], "not-found")

    def test_rpc_failure_never_immutable(self):
        r = analyze_program(PROGRAM_ID, FakeRpc({}, fail=True))
        self.assertEqual(r["verdict"], "rpc-unavailable")
        self.assertNotIn("Frozen Forever", r["title"])
        self.assertIn("never treated as Immutable", r["kidSummary"])

    def test_missing_programdata_is_rpc_failure(self):
        r = analyze_program(PROGRAM_ID, FakeRpc({PROGRAM_ID: acct(BPF_LOADER_UPGRADEABLE, True,
                                                                  {"parsed": {"type": "program", "info": {}}})}))
        self.assertEqual(r["verdict"], "rpc-unavailable")

    def test_secret_and_invalid_make_no_calls(self):
        for s in (SEED_12, "ab" * 32, "0x" + "cd" * 32, "definitely-not-base58"):
            rpc = FakeRpc({})
            r = analyze_program(s, rpc)
            self.assertIn(r["verdict"], ("secret-blocked", "invalid-input"))
            self.assertEqual(rpc.calls, [])

    def test_concurrent_checks_do_not_mix(self):
        out = {}

        def run(key, pid, accounts):
            out[key] = analyze_program(pid, FakeRpc(accounts))["verdict"]
        threads = [threading.Thread(target=run, args=("a", PROGRAM_ID, upgradeable_program(None, None))),
                   threading.Thread(target=run, args=("b", PROGRAM_ID,
                                                      upgradeable_program(ON_CURVE_WALLET, acct(SYSTEM_PROGRAM)))),
                   threading.Thread(target=run, args=("c", USDC, {}))]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(out, {"a": "immutable", "b": "upgradeable-wallet", "c": "not-found"})


class FormatTests(unittest.TestCase):
    def test_utc(self):
        self.assertEqual(fmt.format_utc(1710000000), "2024-03-09 16:00:00 UTC")

    def test_render_label_safe(self):
        r = analyze_program(PROGRAM_ID, FakeRpc(upgradeable_program(JUPITER_LOCK_PDA, acct(SYSTEM_PROGRAM))))
        t = fmt.render(r)
        self.assertIn("Program-Controlled Admin", t)
        self.assertIn(JUPITER_LOCK_PDA, t)
        self.assertNotIn("@", t)
        self.assertNotIn("http", t)
        self.assertNotIn("Z UTC", t)
        self.assertLessEqual(len(t), 4096)

    def test_old_slot_time_note(self):
        r = analyze_program(PROGRAM_ID, FakeRpc(upgradeable_program(None, None), block_time=None))
        self.assertIn("slot number is still exact", fmt.render(r))

    def test_usage(self):
        t = fmt.usage()
        self.assertIn("/program SQDS", t)
        self.assertIn("Squads v4", t)
        self.assertLessEqual(len(t), 4096)


if __name__ == "__main__":
    unittest.main(verbosity=2)
