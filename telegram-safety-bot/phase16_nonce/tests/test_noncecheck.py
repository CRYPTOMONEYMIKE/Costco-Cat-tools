"""Offline unit tests + optional live smoke test for the Phase 16 Durable Nonce & Wallet-Takeover Check.

Run offline:  python3 -m unittest discover -s phase16_nonce/tests -v
Run live too: PHASE16_LIVE=1 python3 -m unittest discover -s phase16_nonce/tests -v
"""
from __future__ import annotations

import base64
import io
import json
import re
import os
import struct
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from phase16_nonce import noncecheck as nc  # noqa: E402
from phase16_nonce import rpc as rpcmod  # noqa: E402
from phase16_nonce import telegram_handler as th  # noqa: E402
from phase16_nonce.__main__ import main as cli_main  # noqa: E402
from phase16_nonce.rpc import RpcClient, RpcError  # noqa: E402
from phase16_nonce.safety import (  # noqa: E402
    SYSTEM_PROGRAM, b58decode, b58encode, detect_secret_paste, enforce_telegram_cap,
    extract_address, is_valid_solana_address,
)

# Public, well-known addresses used only as neutral test fixtures.
W = "EU9NK6dUJQysioXM7xtQtvJD89h8s8dpGKymJa7LsmD9"          # wallet
N1 = "3Efoyp12wvQzJm8xjkbjQLytvr4ghoHNkY6Ye1jEguq2"         # nonce account
N2 = "JKZr2mAZmJtpUjsQ4BK4roZPmS3cmiEfajpD5KTMiNe"          # nonce account
OTHER = "33y48D5Bm8DkKCTdwsXK4U8s8FxZxzscNM1ya5TiWuUZ"      # some other wallet
DRAINER = "BUyLRaYEYHeorkrw3e9dvTuWQwq1HD6ioTXkAeMX6uWS"    # program
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"      # token mint
TOKEN = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
# BIP-39 test vector (NOT a real wallet): used to prove the secret guard.
TEST_SEED = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"


def nonce_b64(authority: str, version: int = 1, state: int = 1) -> str:
    raw = struct.pack("<II", version, state) + b58decode(authority) + bytes(range(32)) + struct.pack("<Q", 5000)
    return base64.b64encode(raw).decode()


def nonce_acct_value(authority: str, lamports: int = 1447680) -> dict:
    return {"lamports": lamports, "owner": SYSTEM_PROGRAM, "executable": False, "space": 80,
            "data": [nonce_b64(authority), "base64"]}


def wallet_value(lamports: int = 5_000_000) -> dict:
    return {"lamports": lamports, "owner": SYSTEM_PROGRAM, "executable": False, "space": 0, "data": ["", "base64"]}


def reassigned_value(lamports: int = 879_924_696) -> dict:
    return {"lamports": lamports, "owner": DRAINER, "executable": False, "space": 0, "data": ["", "base64"]}


def sys_ix(t, info):
    return {"program": "system", "programId": SYSTEM_PROGRAM, "parsed": {"type": t, "info": info}}


def tx(keys, instrs, block_time=1_790_000_000, inner=None):
    """keys: list of (pubkey, signer)."""
    return {
        "blockTime": block_time,
        "transaction": {"message": {
            "accountKeys": [{"pubkey": k, "signer": s, "writable": True} for k, s in keys],
            "instructions": instrs,
        }},
        "meta": {"innerInstructions": [{"index": 0, "instructions": inner}] if inner else []},
    }


class FakeChain:
    """Mock transport: answers JSON-RPC calls from in-memory fixtures."""

    def __init__(self):
        self.accounts: dict[str, dict | None] = {}
        self.nonce_by_auth: dict[str, list[tuple[str, str]]] = {}
        self.sigs: dict[str, list[dict]] = {}
        self.txs: dict[str, dict] = {}
        self.fail_methods: set[str] = set()
        self.calls: list[str] = []

    def transport(self, url, payload):
        req = json.loads(payload)
        m, p = req["method"], req["params"]
        self.calls.append(m)
        if m in self.fail_methods:
            return json.dumps({"jsonrpc": "2.0", "id": 1, "error": {"code": 403, "message": "blocked"}}).encode()
        if m == "getAccountInfo":
            res = {"value": self.accounts.get(p[0])}
        elif m == "getMultipleAccounts":
            res = {"value": [self.accounts.get(a) for a in p[0]]}
        elif m == "getProgramAccounts":
            auth = p[1]["filters"][1]["memcmp"]["bytes"]
            res = [{"pubkey": pk, "account": nonce_acct_value(a)} for pk, a in self.nonce_by_auth.get(auth, [])]
        elif m == "getSignaturesForAddress":
            res = self.sigs.get(p[0], [])[: p[1]["limit"]]
        elif m == "getTransaction":
            res = self.txs.get(p[0])
        else:
            raise AssertionError(f"unexpected method {m}")
        return json.dumps({"jsonrpc": "2.0", "id": 1, "result": res}).encode()

    def client(self):
        return RpcClient(endpoints=["https://api.mainnet-beta.solana.com"], transport=self.transport)


def sig(s, err=None, t=1_790_000_000):
    return {"signature": s, "err": err, "blockTime": t}


class TestSafety(unittest.TestCase):
    def test_base58_roundtrip(self):
        for a in (W, N1, SYSTEM_PROGRAM, USDC):
            self.assertEqual(b58encode(b58decode(a)), a)
            self.assertEqual(len(b58decode(a)), 32)

    def test_valid_addresses(self):
        self.assertTrue(is_valid_solana_address(W))
        self.assertTrue(is_valid_solana_address(SYSTEM_PROGRAM))
        self.assertFalse(is_valid_solana_address("not an address"))
        self.assertFalse(is_valid_solana_address("0x1234"))
        self.assertFalse(is_valid_solana_address(W + "O0Il"))

    def test_extract_from_explorer_urls(self):
        self.assertEqual(extract_address(f"https://solscan.io/account/{W}"), W)
        self.assertEqual(extract_address(f"https://explorer.solana.com/address/{W}?cluster=mainnet".split("?")[0]), W)
        self.assertEqual(extract_address(f"  {W} "), W)

    def test_secret_detection(self):
        self.assertTrue(detect_secret_paste(TEST_SEED))
        self.assertTrue(detect_secret_paste("/nonce " + TEST_SEED))
        self.assertTrue(detect_secret_paste("[" + ",".join(["12"] * 64) + "]"))
        self.assertTrue(detect_secret_paste("0x" + "ab" * 32))
        secret58 = b58encode(bytes(range(64)))
        self.assertEqual(len(b58decode(secret58)), 64)
        self.assertTrue(detect_secret_paste(secret58))

    def test_secret_detection_allows_addresses_and_urls(self):
        self.assertFalse(detect_secret_paste("/nonce " + W))
        self.assertFalse(detect_secret_paste(f"https://solscan.io/account/{W}"))
        self.assertFalse(detect_secret_paste(""))

    def test_telegram_cap(self):
        out = enforce_telegram_cap("x" * 5000)
        self.assertLessEqual(len(out), 3900)
        self.assertIn("trimmed", out)


class TestNonceParsing(unittest.TestCase):
    def test_parse_nonce_bytes(self):
        raw = base64.b64decode(nonce_b64(W))
        info = nc.parse_nonce_bytes(raw)
        self.assertTrue(info["initialized"])
        self.assertEqual(info["authority"], W)
        self.assertIsNone(nc.parse_nonce_bytes(b"\x00" * 10))

    def test_parse_uninitialized(self):
        raw = base64.b64decode(nonce_b64(W, state=0))
        self.assertFalse(nc.parse_nonce_bytes(raw)["initialized"])

    def test_parse_json_parsed(self):
        acct = {"owner": SYSTEM_PROGRAM, "data": {"program": "nonce", "parsed": {
            "type": "initialized", "info": {"authority": W, "blockhash": N1}}}}
        self.assertEqual(nc.parse_nonce_account(acct)["authority"], W)

    def test_not_nonce(self):
        self.assertIsNone(nc.parse_nonce_account(wallet_value()))
        self.assertIsNone(nc.parse_nonce_account(None))
        self.assertIsNone(nc.parse_nonce_account({"owner": TOKEN, "space": 80, "data": ["", "base64"]}))

    def test_find_nonce_uses_requires_first_instruction(self):
        adv = sys_ix("advanceNonce", {"nonceAccount": N1, "nonceAuthority": OTHER})
        t1 = tx([(OTHER, True), (W, True)], [adv, sys_ix("transfer", {})])
        self.assertEqual(nc.find_nonce_uses(t1)[0]["nonce_account"], N1)
        t2 = tx([(W, True)], [sys_ix("transfer", {}), adv])
        self.assertEqual(nc.find_nonce_uses(t2), [])


class TestRpcClient(unittest.TestCase):
    def test_rejects_write_methods(self):
        c = RpcClient(endpoints=["https://api.mainnet-beta.solana.com"], transport=lambda u, p: b"{}")
        for m in ("sendTransaction", "requestAirdrop", "simulateTransaction"):
            with self.assertRaises(RpcError) as cm:
                c.call(m, [])
            self.assertEqual(cm.exception.code, "method_not_allowed")

    def test_endpoint_allowlist(self):
        self.assertTrue(rpcmod._host_ok("https://api.mainnet-beta.solana.com"))
        self.assertFalse(rpcmod._host_ok("http://api.mainnet-beta.solana.com"))
        self.assertFalse(rpcmod._host_ok("https://127.0.0.1"))
        self.assertFalse(rpcmod._host_ok("https://evil.example.com"))
        self.assertFalse(rpcmod._host_ok("https://user:pw@api.mainnet-beta.solana.com"))

    def test_env_endpoints(self):
        eps = rpcmod.rpc_endpoints({})
        self.assertEqual(eps[0], "https://api.mainnet-beta.solana.com")
        eps = rpcmod.rpc_endpoints({"HELIUS_API_KEY": "abc", "SOLANA_NONCE_RPC_URL": "http://insecure.example"})
        self.assertTrue(eps[-1].startswith("https://mainnet.helius-rpc.com/?api-key="))
        self.assertFalse(any("insecure" in e for e in eps))

    def test_failover_to_next_endpoint(self):
        def tr(url, payload):
            if "mainnet-beta" in url:
                raise RpcError("http_403", "blocked")
            return json.dumps({"result": {"value": None}}).encode()
        c = RpcClient(endpoints=list(rpcmod.PUBLIC_RPCS), transport=tr)
        self.assertEqual(c.call("getAccountInfo", ["x"]), {"value": None})
        self.assertTrue(c.failures)

    def test_all_fail_raises(self):
        c = RpcClient(endpoints=list(rpcmod.PUBLIC_RPCS),
                      transport=lambda u, p: json.dumps({"error": {"code": -1, "message": "nope"}}).encode())
        with self.assertRaises(RpcError):
            c.call("getBalance", ["x"])


class Base(unittest.TestCase):
    def setUp(self):
        self.chain = FakeChain()

    def run_check(self, arg, raw=None, history=25):
        res = nc.analyze(arg, client=self.chain.client(), history=history, raw_input=raw)
        return res, nc.format_result(res)


class TestInputs(Base):
    def test_secret_never_echoed(self):
        res, out = self.run_check(TEST_SEED, raw="/nonce " + TEST_SEED)
        self.assertEqual(res["status"], "secret")
        self.assertIn("STOP", out)
        self.assertNotIn("abandon", out)
        self.assertEqual(self.chain.calls, [])  # no network call for a secret

    def test_usage_invalid_evm(self):
        self.assertEqual(self.run_check("")[0]["status"], "usage")
        self.assertEqual(self.run_check("hello")[0]["status"], "invalid")
        self.assertEqual(self.run_check("0x" + "12" * 20)[0]["status"], "evm")

    def test_mint_token_account_program(self):
        self.chain.accounts[USDC] = {"owner": TOKEN, "executable": False, "lamports": 1, "space": 82,
                                     "data": {"program": "spl-token", "parsed": {"type": "mint", "info": {}}}}
        self.assertEqual(self.run_check(USDC)[0]["kind"], "mint")
        self.chain.accounts[N2] = {"owner": TOKEN, "executable": False, "lamports": 1, "space": 165,
                                   "data": {"program": "spl-token", "parsed": {"type": "account", "info": {}}}}
        self.assertEqual(self.run_check(N2)[0]["kind"], "token_account")
        self.chain.accounts[DRAINER] = {"owner": "BPFLoaderUpgradeab1e11111111111111111111111", "executable": True,
                                        "lamports": 1, "space": 36, "data": ["", "base64"]}
        self.assertEqual(self.run_check(DRAINER)[0]["kind"], "program")
        self.chain.accounts[OTHER] = {"owner": DRAINER, "executable": False, "lamports": 1, "space": 120,
                                      "data": ["", "base64"]}
        res, out = self.run_check(OTHER)
        self.assertEqual(res["kind"], "program_account")
        self.assertIn("program's own account", out)

    def test_explorer_url_input(self):
        self.chain.accounts[W] = wallet_value()
        res, _ = self.run_check(f"https://solscan.io/account/{W}")
        self.assertEqual(res["address"], W)


class TestVerdicts(Base):
    def test_clean_wallet_none_found(self):
        self.chain.accounts[W] = wallet_value()
        res, out = self.run_check(W)
        self.assertEqual(res["verdict"], "NONE_FOUND")
        self.assertIn("No durable nonce accounts", out)
        self.assertIn("not a 100% guarantee", out)
        self.assertLessEqual(len(out), 3900)

    def test_empty_wallet_wording(self):
        res, out = self.run_check(W)  # account missing
        self.assertEqual(res["kind"], "wallet")
        self.assertIn("no SOL on it right now", out)

    def test_self_created_nonce_notice(self):
        self.chain.accounts[W] = wallet_value()
        self.chain.nonce_by_auth[W] = [(N1, W)]
        self.chain.accounts[N1] = nonce_acct_value(W)
        self.chain.sigs[N1] = [sig("create1")]
        self.chain.txs["create1"] = tx([(W, True), (N1, True)], [
            sys_ix("createAccount", {"source": W, "newAccount": N1, "owner": SYSTEM_PROGRAM, "space": 80}),
            sys_ix("initializeNonce", {"nonceAccount": N1, "nonceAuthority": W})])
        res, out = self.run_check(W)
        self.assertEqual(res["verdict"], "NOTICE")
        n = res["nonce_accounts"][0]
        self.assertEqual(n["funder"], W)
        self.assertTrue(n["authority_is_wallet"])
        self.assertIn("Created by: this wallet", out)

    def _takeover_chain(self):
        self.chain.accounts[W] = reassigned_value()
        self.chain.sigs[W] = [sig("drain1")]
        self.chain.txs["drain1"] = tx([(OTHER, True), (W, True)], [
            sys_ix("advanceNonce", {"nonceAccount": N1, "nonceAuthority": OTHER}),
        ], inner=[
            {"program": "spl-token", "programId": TOKEN, "parsed": {"type": "approve", "info": {}}},
            sys_ix("assign", {"account": W, "owner": DRAINER}),
        ])
        self.chain.accounts[N1] = nonce_acct_value(OTHER)
        self.chain.sigs[N1] = [sig("use2"), sig("createN")]
        self.chain.txs["createN"] = tx([(OTHER, True), (N1, True)], [
            sys_ix("createAccount", {"source": OTHER, "newAccount": N1, "owner": SYSTEM_PROGRAM, "space": 80}),
            sys_ix("initializeNonce", {"nonceAccount": N1, "nonceAuthority": OTHER})])

    def test_takeover_detected(self):
        self._takeover_chain()
        res, out = self.run_check(W)
        self.assertEqual(res["kind"], "reassigned")
        self.assertEqual(res["verdict"], "TAKEOVER")
        self.assertIn("TAKEN OVER", out)
        self.assertEqual(len(res["assign_events"]), 1)
        self.assertTrue(res["assign_events"][0]["durable"])
        self.assertEqual(len(res["signed_nonce_txs"]), 1)
        n = res["nonce_accounts"][0]
        self.assertEqual(n["nonce_account"], N1)
        self.assertFalse(n["authority_is_wallet"])
        self.assertTrue(n["created_by_other"])
        self.assertIn("SOMEONE ELSE controls it", out)
        self.assertIn("inside a durable-nonce tx", out)

    def test_nonce_used_by_wallet_but_other_authority_danger(self):
        self.chain.accounts[W] = wallet_value()
        self.chain.sigs[W] = [sig("s1")]
        self.chain.txs["s1"] = tx([(OTHER, True), (W, True)], [
            sys_ix("advanceNonce", {"nonceAccount": N1, "nonceAuthority": OTHER}),
            sys_ix("transfer", {"source": W, "destination": OTHER})])
        self.chain.accounts[N1] = nonce_acct_value(OTHER)
        self.chain.sigs[N1] = [sig("s1"), sig("c1")]
        self.chain.txs["c1"] = tx([(OTHER, True), (N1, True)], [
            sys_ix("createAccount", {"source": OTHER, "newAccount": N1}),
            sys_ix("initializeNonce", {"nonceAccount": N1, "nonceAuthority": OTHER})])
        res, out = self.run_check(W)
        self.assertEqual(res["verdict"], "DANGER")
        self.assertIn("SOMEONE ELSE", out)

    def test_nonce_created_by_other_warning(self):
        self.chain.accounts[W] = wallet_value()
        self.chain.nonce_by_auth[W] = [(N1, W)]
        self.chain.sigs[N1] = [sig("c1")]
        self.chain.txs["c1"] = tx([(OTHER, True), (N1, True)], [
            sys_ix("createAccount", {"source": OTHER, "newAccount": N1}),
            sys_ix("initializeNonce", {"nonceAccount": N1, "nonceAuthority": W})])
        res, out = self.run_check(W)
        self.assertEqual(res["verdict"], "WARNING")
        self.assertIn("not this wallet", out)

    def test_authority_changed_warning(self):
        self.chain.accounts[W] = wallet_value()
        self.chain.nonce_by_auth[W] = [(N1, W)]
        self.chain.sigs[N1] = [sig("a1"), sig("c1")]
        self.chain.txs["c1"] = tx([(W, True), (N1, True)], [
            sys_ix("createAccount", {"source": W, "newAccount": N1}),
            sys_ix("initializeNonce", {"nonceAccount": N1, "nonceAuthority": OTHER})])
        res, out = self.run_check(W)
        self.assertTrue(res["nonce_accounts"][0].get("authority_changed"))
        self.assertEqual(res["verdict"], "WARNING")
        self.assertIn("Authority was changed", out)

    def test_pasted_nonce_account(self):
        self.chain.accounts[N1] = nonce_acct_value(W)
        self.chain.sigs[N1] = [sig("c1")]
        self.chain.txs["c1"] = tx([(W, True), (N1, True)], [
            sys_ix("createAccount", {"source": W, "newAccount": N1}),
            sys_ix("initializeNonce", {"nonceAccount": N1, "nonceAuthority": W})])
        res, out = self.run_check(N1)
        self.assertEqual(res["kind"], "nonce_account")
        self.assertEqual(res["verdict"], "IS_NONCE")
        self.assertIn("DURABLE NONCE ACCOUNT", out)
        self.assertNotIn("SOMEONE ELSE", out)

    def test_failed_nonce_tx_marked(self):
        self.chain.accounts[W] = wallet_value()
        self.chain.sigs[W] = [sig("s1", err={"InstructionError": [0, "x"]})]
        self.chain.txs["s1"] = tx([(W, True)], [sys_ix("advanceNonce", {"nonceAccount": N1, "nonceAuthority": W})])
        self.chain.accounts[N1] = nonce_acct_value(W)
        res, out = self.run_check(W)
        self.assertFalse(res["signed_nonce_txs"][0]["success"])
        self.assertIn("failed tx", out)


class TestPartialFailures(Base):
    def test_account_info_unavailable(self):
        self.chain.fail_methods.add("getAccountInfo")
        res, out = self.run_check(W)
        self.assertEqual(res["status"], "unavailable")
        self.assertIn("NOT a clean result", out)

    def test_authority_lookup_failure_is_partial_not_clean(self):
        self.chain.accounts[W] = wallet_value()
        self.chain.fail_methods.add("getProgramAccounts")
        res, out = self.run_check(W)
        self.assertTrue(res["partial"])
        self.assertEqual(res["verdict"], "PARTIAL")
        self.assertIn("NOT a clean result", out)
        self.assertNotIn("No durable nonce accounts", out)

    def test_history_tx_failure_partial(self):
        self.chain.accounts[W] = wallet_value()
        self.chain.sigs[W] = [sig("s1")]
        self.chain.fail_methods.add("getTransaction")
        res, out = self.run_check(W)
        self.assertTrue(res["partial"])
        self.assertEqual(res["history_failed"], 1)
        self.assertEqual(res["verdict"], "PARTIAL")

    def test_takeover_still_reported_when_partial(self):
        self.chain.accounts[W] = reassigned_value()
        self.chain.fail_methods.add("getProgramAccounts")
        res, out = self.run_check(W)
        self.assertEqual(res["verdict"], "TAKEOVER")
        self.assertIn("may be incomplete", out)


class TestHandlersAndCli(Base):
    def test_telegram_handler_variants(self):
        self.chain.accounts[W] = wallet_value()
        c = self.chain.client()
        for text in (f"/nonce {W}", f"/nonce@CostcoCatBot {W}", f"/nonces {W} please", f"/noncecheck {W}"):
            self.assertIn("Durable Nonce", th.handle_nonce_command(text, client=c))
            self.assertTrue(th.is_nonce_command(text))
        self.assertFalse(th.is_nonce_command("/check abc"))
        self.assertIn("/nonce <public", th.handle_nonce_command("/nonce", client=c))
        self.assertIn("Durable Nonce", th.handle_nonce_command(f"/nonce https://solscan.io/account/{W}", client=c))

    def test_telegram_handler_secret(self):
        out = th.handle_nonce_command("/nonce " + TEST_SEED, client=self.chain.client())
        self.assertIn("STOP", out)
        self.assertNotIn("abandon", out)
        self.assertEqual(self.chain.calls, [])

    def test_cli_exit_codes(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(cli_main([]), 2)
            self.assertEqual(cli_main(["garbage"]), 2)
            self.assertEqual(cli_main([TEST_SEED]), 3)
        self.assertNotIn("abandon", buf.getvalue())

    def test_output_never_uses_ccat_as_bad_example(self):
        root = Path(__file__).resolve().parents[1]
        for f in root.rglob("*.py"):
            low = f.read_text().lower().replace("costco cat", "")
            self.assertIsNone(re.search(r"\$?c" + r"cat\b", low), f.name)


@unittest.skipUnless(os.environ.get("PHASE16_LIVE") == "1", "live smoke test (set PHASE16_LIVE=1)")
class TestLiveSmoke(unittest.TestCase):
    def test_live_takeover_wallet(self):
        res = nc.analyze("DYNXZfDNsV1pjKJTmCQxfB4QR2Ccur5NM6PHzF5uoEzJ", history=25)
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["verdict"], "TAKEOVER")
        self.assertEqual(res["owner_program"], DRAINER)

    def test_live_wallet_with_own_nonces(self):
        res = nc.analyze(W, history=10)
        self.assertEqual(res["status"], "ok")
        self.assertGreaterEqual(res["nonce_accounts_total"], 1)
        self.assertIn(res["verdict"], ("NOTICE", "WARNING"))

    def test_live_clean_wallet(self):
        res = nc.analyze("9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM", history=5)
        self.assertEqual(res["status"], "ok")
        self.assertIn(res["verdict"], ("NONE_FOUND", "NOTICE", "WARNING", "DANGER", "TAKEOVER"))


if __name__ == "__main__":
    unittest.main()


# ============================================================================
# v2 regression tests for Kepler #2 review findings (High #1-#4, Medium #5-#10, Low #11-#15)
# ============================================================================
import asyncio  # noqa: E402
import subprocess  # noqa: E402
import time  # noqa: E402

from phase16_nonce.telegram_handler import handle_nonce_command_async  # noqa: E402

SEED12 = "legal winner thank year wave sausage worth useful legal winner thank yellow"
PKG_ROOT = Path(__file__).resolve().parents[2]


def tx_sig_b58() -> str:
    return b58encode(bytes(range(64)))


class TestHigh1NonceEvents(Base):
    def test_initialize_event_adds_nonce_account_and_lists_steps(self):
        self.chain.accounts[W] = wallet_value()
        self.chain.sigs[W] = [sig("init1")]
        self.chain.txs["init1"] = tx([(W, True), (N1, True)], [
            sys_ix("createAccount", {"source": W, "newAccount": N1}),
            sys_ix("initializeNonce", {"nonceAccount": N1, "nonceAuthority": OTHER})])
        self.chain.accounts[N1] = nonce_acct_value(OTHER)
        self.chain.sigs[N1] = [sig("init1")]
        self.chain.txs["init1_created"] = None
        res, out = self.run_check(W)
        self.assertEqual(len(res["nonce_events"]), 1)
        self.assertIn(N1, [n["nonce_account"] for n in res["nonce_accounts"]])
        self.assertIn("Nonce setup steps involving this wallet", out)
        self.assertIn("nonce account created", out)
        self.assertNotEqual(res["verdict"], "NONE_FOUND")

    def test_authorize_to_other_is_danger(self):
        self.chain.accounts[W] = wallet_value()
        self.chain.sigs[W] = [sig("auth1")]
        self.chain.txs["auth1"] = tx([(W, True)], [
            sys_ix("authorizeNonce", {"nonceAccount": N1, "nonceAuthority": W, "newAuthorized": OTHER})])
        self.chain.accounts[N1] = nonce_acct_value(OTHER)
        res, out = self.run_check(W)
        self.assertEqual(res["verdict"], "DANGER")
        self.assertIn("nonce authority changed", out)

    def test_failed_authorize_does_not_escalate(self):
        self.chain.accounts[W] = wallet_value()
        self.chain.sigs[W] = [sig("auth1", err={"InstructionError": [0, "x"]})]
        self.chain.txs["auth1"] = tx([(W, True)], [
            sys_ix("authorizeNonce", {"nonceAccount": N1, "nonceAuthority": W, "newAuthorized": OTHER})])
        res, out = self.run_check(W)
        self.assertNotEqual(res["verdict"], "DANGER")

    def test_withdraw_event_listed(self):
        self.chain.accounts[W] = wallet_value()
        self.chain.sigs[W] = [sig("wd1")]
        self.chain.txs["wd1"] = tx([(W, True)], [
            sys_ix("withdrawFromNonce", {"nonceAccount": N1, "nonceAuthority": W, "destination": W})])
        self.chain.accounts[N1] = None
        res, out = self.run_check(W)
        self.assertEqual(res["nonce_events"][0]["type"], "withdrawFromNonce")
        self.assertIn("SOL withdrawn from nonce", out)
        self.assertEqual(res["verdict"], "NOTICE")

    def test_nonce_created_by_wallet_for_other_authority_is_warning_not_danger(self):
        self.chain.accounts[W] = wallet_value()
        self.chain.sigs[W] = [sig("init1")]
        self.chain.txs["init1"] = tx([(W, True), (N1, True)], [
            sys_ix("createAccount", {"source": W, "newAccount": N1}),
            sys_ix("initializeNonce", {"nonceAccount": N1, "nonceAuthority": OTHER})])
        self.chain.accounts[N1] = nonce_acct_value(OTHER)
        res, _ = self.run_check(W)
        self.assertEqual(res["verdict"], "WARNING")


class TestHigh2IntegrationDoc(unittest.TestCase):
    def test_wrapper_passes_raw(self):
        doc = (PKG_ROOT / "INTEGRATION.md").read_text()
        self.assertIn("full = raw if raw is not None", doc)
        self.assertNotIn('handle_nonce_command("/nonce " + (arg or ""))', doc)
        self.assertIn("asyncio.to_thread", doc)
        self.assertIn("parse_mode=None", doc)
        self.assertIn("auto-delete", doc)


class TestHigh3ExtraHosts(unittest.TestCase):
    def test_env_extra_hosts_loaded(self):
        old = os.environ.get("SOLANA_NONCE_RPC_EXTRA_HOSTS")
        try:
            os.environ["SOLANA_NONCE_RPC_EXTRA_HOSTS"] = "rpc.example.org, 127.0.0.1"
            c = RpcClient()
            self.assertIn("rpc.example.org", c.extra_hosts)
            self.assertNotIn("127.0.0.1", c.extra_hosts)
            self.assertTrue(rpcmod._host_ok("https://rpc.example.org", c.extra_hosts))
        finally:
            if old is None:
                os.environ.pop("SOLANA_NONCE_RPC_EXTRA_HOSTS", None)
            else:
                os.environ["SOLANA_NONCE_RPC_EXTRA_HOSTS"] = old

    def test_explicit_extra_hosts_respected(self):
        c = RpcClient(extra_hosts=set())
        self.assertEqual(c.extra_hosts, set())


class TestHigh4SecretGuard(Base):
    def test_128_hex_keypair_detected(self):
        self.assertTrue(detect_secret_paste("ab" * 64))
        self.assertTrue(detect_secret_paste("0x" + "cd" * 64))
        self.assertTrue(detect_secret_paste("ab" * 32))

    def test_one_typo_seed_detected(self):
        typo = SEED12.replace("yellow", "yelow")
        self.assertTrue(detect_secret_paste(typo))
        self.assertTrue(detect_secret_paste("/nonce " + typo))
        swap = SEED12.replace("legal winner", "legal winnre", 1)
        self.assertTrue(detect_secret_paste(swap))

    def test_hint_phrase_with_wrong_word(self):
        bad = "my seed phrase is " + SEED12.replace("yellow", "zzzzzqqq")
        self.assertTrue(detect_secret_paste(bad))

    def test_normal_sentence_not_flagged(self):
        self.assertFalse(detect_secret_paste("please check this wallet for me and tell me what you see there right now"))

    def test_secret_past_old_cap_still_caught(self):
        self.assertTrue(detect_secret_paste("x" * 25000 + " " + SEED12))

    def test_invalid_reply_never_echoes_input(self):
        res, out = self.run_check("<script>alert(1)</script>")
        self.assertEqual(res["status"], "invalid")
        self.assertNotIn("script", out)
        self.assertNotIn("alert", out)
        out2 = th.handle_nonce_command("/nonce weirdinput123", client=self.chain.client())
        self.assertNotIn("weirdinput123", out2)


class TestMedium5SortBeforeSlice(Base):
    def test_risky_nonce_beyond_first_five_is_detailed_and_shown(self):
        self.chain.accounts[W] = wallet_value()
        own = [b58encode(bytes([i + 1]) * 32) for i in range(6)]
        self.chain.nonce_by_auth[W] = [(pk, W) for pk in own]
        for pk in own:
            self.chain.sigs[pk] = [sig("c_" + pk[:4])]
            self.chain.txs["c_" + pk[:4]] = tx([(W, True), (pk, True)], [
                sys_ix("createAccount", {"source": W, "newAccount": pk}),
                sys_ix("initializeNonce", {"nonceAccount": pk, "nonceAuthority": W})])
        # a nonce the wallet USED, controlled by someone else, found via history
        self.chain.sigs[W] = [sig("use1")]
        self.chain.txs["use1"] = tx([(OTHER, True), (W, True)], [
            sys_ix("advanceNonce", {"nonceAccount": N2, "nonceAuthority": OTHER})])
        self.chain.accounts[N2] = nonce_acct_value(OTHER)
        self.chain.sigs[N2] = [sig("use1"), sig("cn2")]
        self.chain.txs["cn2"] = tx([(OTHER, True), (N2, True)], [
            sys_ix("createAccount", {"source": OTHER, "newAccount": N2}),
            sys_ix("initializeNonce", {"nonceAccount": N2, "nonceAuthority": OTHER})])
        res, out = self.run_check(W)
        self.assertEqual(res["nonce_accounts"][0]["nonce_account"], N2)
        self.assertEqual(res["verdict"], "DANGER")
        self.assertIn(nc.short(N2, 5), out)
        risky = [n for n in res["nonce_accounts"] if n["nonce_account"] == N2][0]
        self.assertEqual(risky.get("funder"), OTHER)  # details were fetched for it


class TestMedium6AsyncHandler(Base):
    def test_async_handler(self):
        self.chain.accounts[W] = wallet_value()
        out = asyncio.run(handle_nonce_command_async(f"/nonce {W}", client=self.chain.client()))
        self.assertIn("Durable Nonce", out)
        out2 = asyncio.run(handle_nonce_command_async("/nonce " + SEED12, client=self.chain.client()))
        self.assertIn("STOP", out2)


class TestMedium7Assign(Base):
    def test_failed_assign_marked_and_not_warning_takeover(self):
        self.chain.accounts[W] = wallet_value()
        self.chain.sigs[W] = [sig("a1", err={"InstructionError": [1, "x"]})]
        self.chain.txs["a1"] = tx([(W, True)], [sys_ix("assign", {"account": W, "owner": DRAINER})])
        res, out = self.run_check(W)
        self.assertFalse(res["assign_events"][0]["success"])
        self.assertIn("failed tx (did not go through)", out)
        self.assertEqual(res["verdict"], "NOTICE")

    def test_successful_assign_history_warning(self):
        self.chain.accounts[W] = wallet_value()
        self.chain.sigs[W] = [sig("a1")]
        self.chain.txs["a1"] = tx([(W, True)], [sys_ix("assign", {"account": W, "owner": DRAINER})])
        res, out = self.run_check(W)
        self.assertEqual(res["verdict"], "WARNING")
        self.assertIn("owner-change (Assign)", out)


class TestMedium8AllocateAssign(Base):
    def test_allocate_assign_takeover_with_data(self):
        self.chain.accounts[W] = {"lamports": 5_000_000, "owner": DRAINER, "executable": False, "space": 16,
                                  "data": [base64.b64encode(bytes(16)).decode(), "base64"]}
        self.chain.sigs[W] = [sig("t1")]
        self.chain.txs["t1"] = tx([(OTHER, True), (W, True)], [
            sys_ix("advanceNonce", {"nonceAccount": N1, "nonceAuthority": OTHER})], inner=[
            sys_ix("allocate", {"account": W, "space": 16}),
            sys_ix("assign", {"account": W, "owner": DRAINER})])
        self.chain.accounts[N1] = nonce_acct_value(OTHER)
        res, out = self.run_check(W)
        self.assertEqual(res["kind"], "reassigned")
        self.assertEqual(res["verdict"], "TAKEOVER")
        self.assertTrue(res["assign_events"][0]["allocated"])
        self.assertIn("Allocate + Assign", out)

    def test_program_account_with_data_still_program_account(self):
        self.chain.accounts[OTHER] = {"lamports": 1, "owner": DRAINER, "executable": False, "space": 120,
                                      "data": [base64.b64encode(bytes(120)).decode(), "base64"]}
        res, out = self.run_check(OTHER)
        self.assertEqual(res["kind"], "program_account")


class TestMedium9DetailErrors(Base):
    def test_detail_failure_sets_partial(self):
        self.chain.accounts[W] = wallet_value()
        self.chain.nonce_by_auth[W] = [(N1, W)]
        self.chain.fail_methods.add("getSignaturesForAddress")
        # history call also fails -> partial anyway; isolate detail failure instead:
        self.chain.fail_methods.clear()

        orig = self.chain.transport

        def tr(url, payload):
            req = json.loads(payload)
            if req["method"] == "getSignaturesForAddress" and req["params"][0] == N1:
                return json.dumps({"error": {"code": 429, "message": "slow"}}).encode()
            return orig(url, payload)
        self.chain.transport = tr
        res, out = self.run_check(W)
        self.assertTrue(res["partial"])
        self.assertTrue(any("detail lookup" in e for e in res["errors"]))
        self.assertIn("may be incomplete", out)


class TestMedium10RpcRobustness(unittest.TestCase):
    def test_malformed_json_and_odd_types(self):
        for bad in (b"<html>oops", b"[1,2]", None, 12345):
            c = RpcClient(endpoints=["https://api.mainnet-beta.solana.com"], transport=lambda u, p, b=bad: b)
            with self.assertRaises(RpcError):
                c.call("getBalance", [W])

    def test_timeout_clamped_to_deadline(self):
        c = RpcClient(endpoints=["https://api.mainnet-beta.solana.com"], timeout=12,
                      transport=lambda u, p: json.dumps({"result": {"value": 1}}).encode())
        self.assertEqual(c.call("getBalance", [W], deadline=time.monotonic() + 3), {"value": 1})
        with self.assertRaises(RpcError) as cm:
            c.call("getBalance", [W], deadline=time.monotonic() - 1)
        self.assertEqual(cm.exception.code, "timeout")

    def test_publicnode_empty_history_not_trusted(self):
        def tr(url, payload):
            req = json.loads(payload)
            if "publicnode" in url:
                return json.dumps({"result": None if req["method"] == "getTransaction" else []}).encode()
            return json.dumps({"error": {"code": 429, "message": "busy"}}).encode()
        c = RpcClient(endpoints=list(rpcmod.PUBLIC_RPCS), transport=tr)
        with self.assertRaises(RpcError):
            c.call("getSignaturesForAddress", [W, {"limit": 5}])
        with self.assertRaises(RpcError):
            c.call("getTransaction", ["sig", {}])


class TestLowFindings(Base):
    def test_low11_timezone_label(self):
        from phase16_nonce.safety import now_pt_str, fmt_pt
        self.assertTrue(now_pt_str().endswith(("MST", "PDT")) or "PST" in now_pt_str())
        self.assertNotIn(" PT", now_pt_str())
        self.assertIn("MST", fmt_pt(1759760926))  # October: MST (UTC-7)

    def test_low12_cli_stderr_no_echo(self):
        p = subprocess.run([sys.executable, "-m", "phase16_nonce", "--bogus", "MYSECRETWORD123"],
                           cwd=str(PKG_ROOT), capture_output=True, text=True)
        self.assertEqual(p.returncode, 2)
        self.assertNotIn("MYSECRETWORD123", p.stderr + p.stdout)
        self.assertNotIn("--bogus", p.stderr)
        p2 = subprocess.run([sys.executable, "-m", "phase16_nonce", "--bogus", SEED12],
                            cwd=str(PKG_ROOT), capture_output=True, text=True)
        self.assertEqual(p2.returncode, 3)
        self.assertNotIn("legal", p2.stderr + p2.stdout)

    def test_low13_regex_fixed(self):
        src = Path(__file__).read_text()
        self.assertIn('r"\\$?c" + r"cat\\b"', src)

    def test_low14_tx_url_not_secret(self):
        url = "https://solscan.io/tx/" + tx_sig_b58()
        self.assertFalse(detect_secret_paste(url))
        self.assertFalse(detect_secret_paste("/nonce " + url))
        res, out = self.run_check(url)
        self.assertEqual(res["status"], "tx_url")
        self.assertIn("TRANSACTION link", out)
        # bare 64-byte base58 secret is still caught
        self.assertTrue(detect_secret_paste(tx_sig_b58()))

    def test_low15_readme_link(self):
        readme = (PKG_ROOT / "README.md").read_text()
        self.assertNotIn("../social_tool_discovery", readme)

