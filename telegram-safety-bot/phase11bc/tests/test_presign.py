"""Comprehensive unit & adversarial tests for Phase 11B (/presign)."""

import base64
import io
import json
import unittest
from unittest.mock import patch
import urllib.error

from phase11bc.presign import (
    COMPUTE_BUDGET,
    MAX_INPUT_BYTES,
    MEMO_V2,
    SYSTEM_PROGRAM,
    TOKEN_2022,
    TOKEN_CLASSIC,
    analyze_presign,
    format_presign_report,
    presign_reply,
)
from phase11bc.rpc import RpcError, check_url
from phase11bc.safety import b58encode, count_emojis, find_banned_words

from tests.tx_fixtures import (
    build_tx_bytes,
    ix_compute_unit_limit,
    ix_compute_unit_price,
    ix_spl_approve,
    ix_spl_approve_checked,
    ix_spl_burn,
    ix_spl_close_account,
    ix_spl_revoke,
    ix_spl_set_authority,
    ix_spl_transfer,
    ix_spl_transfer_checked,
    ix_system_allocate,
    ix_system_assign,
    ix_system_assign_with_seed,
    ix_system_create_account,
    ix_system_transfer,
    make_on_curve_pubkey,
    to_b58,
    to_b64,
)

FEE_PAYER = make_on_curve_pubkey(1001)
DEST_WALLET = make_on_curve_pubkey(2002)
ATTACKER = make_on_curve_pubkey(3003)
TOKEN_ACCT = make_on_curve_pubkey(4004)
UNKNOWN_PROG = make_on_curve_pubkey(5005)
ALT_TABLE = make_on_curve_pubkey(6006)
USDC_MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"


class _FakeHttpResp:
    def __init__(self, body_bytes: bytes):
        self._buf = io.BytesIO(body_bytes)

    def read(self, n=-1):
        return self._buf.read(n)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class TestPresignDecoder(unittest.TestCase):
    def _assert_clean_report(self, text: str):
        self.assertEqual(find_banned_words(text), [], f"Banned words found in: {text}")
        self.assertGreaterEqual(count_emojis(text), 3, f"Expected >=3 emojis in: {text}")
        self.assertIn("Not financial advice", text)

    def test_legacy_system_transfer_base64_and_base58(self):
        raw = build_tx_bytes(
            version="legacy",
            account_keys=[FEE_PAYER, DEST_WALLET, SYSTEM_PROGRAM],
            num_req_sigs=1,
            num_ro_signed=0,
            num_ro_unsigned=1,
            instructions=[(2, [0, 1], ix_system_transfer(1_500_000_000))],
        )
        for enc_name, payload in [("base64", to_b64(raw)), ("base58", to_b58(raw))]:
            res = analyze_presign(f"/presign {payload}")
            self.assertEqual(res.verdict, "routine", msg=enc_name)
            self.assertEqual(res.tx.tx_version, "legacy")
            self.assertEqual(res.tx.fee_payer, FEE_PAYER)
            self.assertEqual(res.tx.signers, [FEE_PAYER])
            self.assertEqual(len(res.tx.instructions), 1)
            self.assertEqual(res.tx.instructions[0].action, "Transfer")
            rep = format_presign_report(res)
            self.assertIn("1.5 SOL", rep)
            self.assertIn("LOOKS ROUTINE", rep)
            self._assert_clean_report(rep)

    def test_system_assign_drainer_high_risk(self):
        raw = build_tx_bytes(
            version="legacy",
            account_keys=[FEE_PAYER, SYSTEM_PROGRAM],
            num_req_sigs=1,
            num_ro_signed=0,
            num_ro_unsigned=1,
            instructions=[(1, [0], ix_system_assign(ATTACKER))],
        )
        res = analyze_presign(to_b64(raw))
        self.assertEqual(res.verdict, "high_risk")
        self.assertEqual(res.tx.instructions[0].action, "Assign")
        rep = format_presign_report(res)
        self.assertIn("HIGH-RISK", rep)
        self.assertIn("HANDS FULL OWNERSHIP", rep)
        self._assert_clean_report(rep)

    def test_system_assign_with_seed_high_risk(self):
        raw = build_tx_bytes(
            version="legacy",
            account_keys=[FEE_PAYER, SYSTEM_PROGRAM],
            num_req_sigs=1,
            num_ro_signed=0,
            num_ro_unsigned=1,
            instructions=[(1, [0], ix_system_assign_with_seed(FEE_PAYER, "vault", ATTACKER))],
        )
        res = analyze_presign(to_b64(raw))
        self.assertEqual(res.verdict, "high_risk")
        self.assertEqual(res.tx.instructions[0].action, "AssignWithSeed")

    def test_system_create_account_and_allocate(self):
        raw = build_tx_bytes(
            version="legacy",
            account_keys=[FEE_PAYER, DEST_WALLET, SYSTEM_PROGRAM],
            num_req_sigs=1,
            num_ro_signed=0,
            num_ro_unsigned=1,
            instructions=[
                (2, [0, 1], ix_system_create_account(2_039_280, 165, TOKEN_CLASSIC)),
                (2, [1], ix_system_allocate(128)),
            ],
        )
        res = analyze_presign(to_b64(raw))
        self.assertEqual(res.verdict, "routine")
        self.assertEqual([ix.action for ix in res.tx.instructions], ["CreateAccount", "Allocate"])

    def test_spl_approve_unlimited_high_risk(self):
        raw = build_tx_bytes(
            version="legacy",
            account_keys=[FEE_PAYER, TOKEN_ACCT, ATTACKER, TOKEN_CLASSIC],
            num_req_sigs=1,
            num_ro_signed=0,
            num_ro_unsigned=1,
            instructions=[(3, [1, 2, 0], ix_spl_approve((1 << 64) - 1))],
        )
        res = analyze_presign(to_b64(raw))
        self.assertEqual(res.verdict, "high_risk")
        self.assertEqual(res.tx.instructions[0].action, "Approve")
        rep = format_presign_report(res)
        self.assertIn("UNLIMITED", rep)
        self._assert_clean_report(rep)

    def test_token2022_approve_checked_high_risk(self):
        raw = build_tx_bytes(
            version="legacy",
            account_keys=[FEE_PAYER, TOKEN_ACCT, USDC_MINT, ATTACKER, TOKEN_2022],
            num_req_sigs=1,
            num_ro_signed=0,
            num_ro_unsigned=2,
            instructions=[(4, [1, 2, 3, 0], ix_spl_approve_checked(500_000_000, 6))],
        )
        res = analyze_presign(to_b64(raw))
        self.assertEqual(res.verdict, "high_risk")
        self.assertEqual(res.tx.instructions[0].program_name, "Token-2022")
        self.assertEqual(res.tx.instructions[0].action, "ApproveChecked")
        rep = format_presign_report(res)
        self.assertIn("500 USDC", rep)
        self._assert_clean_report(rep)

    def test_spl_set_authority_account_owner_high_risk(self):
        raw = build_tx_bytes(
            version="legacy",
            account_keys=[FEE_PAYER, TOKEN_ACCT, TOKEN_CLASSIC],
            num_req_sigs=1,
            num_ro_signed=0,
            num_ro_unsigned=1,
            instructions=[(2, [1, 0], ix_spl_set_authority(2, ATTACKER))],
        )
        res = analyze_presign(to_b64(raw))
        self.assertEqual(res.verdict, "high_risk")
        self.assertEqual(res.tx.instructions[0].action, "SetAuthority(AccountOwner)")
        rep = format_presign_report(res)
        self.assertIn("CHANGES AccountOwner AUTHORITY", rep)
        self._assert_clean_report(rep)

    def test_spl_set_authority_close_account_and_none(self):
        raw_close_auth = build_tx_bytes(
            version="legacy",
            account_keys=[FEE_PAYER, TOKEN_ACCT, TOKEN_CLASSIC],
            num_req_sigs=1,
            num_ro_signed=0,
            num_ro_unsigned=1,
            instructions=[(2, [1, 0], ix_spl_set_authority(3, ATTACKER))],
        )
        self.assertEqual(analyze_presign(to_b64(raw_close_auth)).verdict, "high_risk")

        raw_revoke_mint = build_tx_bytes(
            version="legacy",
            account_keys=[FEE_PAYER, TOKEN_ACCT, TOKEN_CLASSIC],
            num_req_sigs=1,
            num_ro_signed=0,
            num_ro_unsigned=1,
            instructions=[(2, [1, 0], ix_spl_set_authority(0, None))],
        )
        self.assertEqual(analyze_presign(to_b64(raw_revoke_mint)).verdict, "caution")

    def test_spl_close_account_other_dest_vs_self(self):
        raw_other = build_tx_bytes(
            version="legacy",
            account_keys=[FEE_PAYER, TOKEN_ACCT, ATTACKER, TOKEN_CLASSIC],
            num_req_sigs=1,
            num_ro_signed=0,
            num_ro_unsigned=1,
            instructions=[(3, [1, 2, 0], ix_spl_close_account())],
        )
        self.assertEqual(analyze_presign(to_b64(raw_other)).verdict, "high_risk")

        raw_self = build_tx_bytes(
            version="legacy",
            account_keys=[FEE_PAYER, TOKEN_ACCT, TOKEN_CLASSIC],
            num_req_sigs=1,
            num_ro_signed=0,
            num_ro_unsigned=1,
            instructions=[(2, [1, 0, 0], ix_spl_close_account())],
        )
        self.assertEqual(analyze_presign(to_b64(raw_self)).verdict, "caution")

    def test_spl_transfer_burn_revoke_and_compute_budget(self):
        raw = build_tx_bytes(
            version="legacy",
            account_keys=[FEE_PAYER, TOKEN_ACCT, USDC_MINT, DEST_WALLET, COMPUTE_BUDGET, TOKEN_CLASSIC],
            num_req_sigs=1,
            num_ro_signed=0,
            num_ro_unsigned=2,
            instructions=[
                (4, [], ix_compute_unit_limit(200_000)),
                (4, [], ix_compute_unit_price(5_000)),
                (5, [1, 3, 0], ix_spl_transfer(1000)),
                (5, [1, 2, 3, 0], ix_spl_transfer_checked(25_000_000, 6)),
                (5, [1, 0], ix_spl_revoke()),
            ],
        )
        res = analyze_presign(to_b64(raw))
        self.assertEqual(res.verdict, "routine")
        self.assertEqual(len(res.tx.instructions), 5)

        raw_burn = build_tx_bytes(
            version="legacy",
            account_keys=[FEE_PAYER, TOKEN_ACCT, COMPUTE_BUDGET, TOKEN_CLASSIC],
            num_req_sigs=1,
            num_ro_signed=0,
            num_ro_unsigned=2,
            instructions=[
                (2, [], ix_compute_unit_price(25_000_000)),
                (3, [1, 0], ix_spl_burn(500)),
            ],
        )
        res_b = analyze_presign(to_b64(raw_burn))
        self.assertEqual(res_b.verdict, "caution")

    def test_v0_with_alt_never_claims_complete_visibility(self):
        raw = build_tx_bytes(
            version="v0",
            account_keys=[FEE_PAYER, DEST_WALLET, SYSTEM_PROGRAM],
            num_req_sigs=1,
            num_ro_signed=0,
            num_ro_unsigned=1,
            instructions=[(2, [0, 1], ix_system_transfer(100_000_000))],
            alts=[(ALT_TABLE, [0, 1], [2])],
        )
        res = analyze_presign(to_b64(raw))
        self.assertEqual(res.tx.tx_version, "v0")
        self.assertEqual(len(res.tx.address_table_lookups), 1)
        self.assertEqual(res.verdict, "caution")
        rep = format_presign_report(res)
        self.assertIn("Address Lookup Table", rep)
        self.assertNotIn("LOOKS ROUTINE", rep)
        self._assert_clean_report(rep)

    def test_unknown_program_never_labeled_safe(self):
        raw = build_tx_bytes(
            version="legacy",
            account_keys=[FEE_PAYER, UNKNOWN_PROG],
            num_req_sigs=1,
            num_ro_signed=0,
            num_ro_unsigned=1,
            instructions=[(1, [0], b"\xde\xad\xbe\xef")],
        )
        res = analyze_presign(to_b64(raw))
        self.assertEqual(res.verdict, "caution")
        rep = format_presign_report(res)
        self.assertIn("Unverified program", rep)
        self.assertNotIn("LOOKS ROUTINE", rep)
        self._assert_clean_report(rep)

    def test_memo_attacker_controlled_banned_words_sanitized(self):
        evil_memo = b"Free airdrop scam rugpull avoid https://evil.example @drainer"
        raw = build_tx_bytes(
            version="legacy",
            account_keys=[FEE_PAYER, MEMO_V2],
            num_req_sigs=1,
            num_ro_signed=0,
            num_ro_unsigned=1,
            instructions=[(1, [0], evil_memo)],
        )
        rep = presign_reply(to_b64(raw))
        self.assertNotIn("https://evil.example", rep)
        self.assertNotIn("@drainer", rep)
        self._assert_clean_report(rep)

    def test_oversized_and_malformed_inputs(self):
        huge = "A" * (MAX_INPUT_BYTES + 100)
        res_huge = analyze_presign(huge)
        self.assertEqual(res_huge.verdict, "error")
        self.assertIn("16 KB", res_huge.error_message)

        raw = build_tx_bytes(
            version="legacy",
            account_keys=[FEE_PAYER, DEST_WALLET, SYSTEM_PROGRAM],
            num_req_sigs=1,
            num_ro_signed=0,
            num_ro_unsigned=1,
            instructions=[(2, [0, 1], ix_system_transfer(1000))],
        )
        self.assertEqual(analyze_presign(to_b64(raw[:80])).verdict, "error")
        self.assertEqual(analyze_presign(to_b64(raw + b"\x01\x02")).verdict, "error")

        bad_v1 = bytearray(raw)
        bad_v1.insert(65, 0x81)
        self.assertEqual(analyze_presign(to_b64(bytes(bad_v1))).verdict, "error")

        rep_empty = presign_reply("/presign")
        self.assertIn("/presign", rep_empty)
        self._assert_clean_report(rep_empty)

    def test_secret_paste_attacks_stop_and_zero_echo(self):
        secret_samples = [
            "abandon ability able about above absent absorb abstract absurd abuse access accident",
            "abandon, ability, able, about, above, absent, absorb, abstract, absurd, abuse, access, accident",
            "my private key is 0x" + ("ab" * 32),
            "ef" * 64,
            json.dumps(list(range(1, 65))),
            b58encode(bytes(range(1, 65))),
            base64.b64encode(bytes(range(1, 65))).decode("ascii"),
        ]
        for secret in secret_samples:
            rep = presign_reply(f"/presign {secret}")
            self.assertIn("Stop!", rep, msg=f"Failed to catch secret: {secret[:20]}")
            self.assertNotIn(secret[:12], rep, msg="Echoed secret material!")
            self.assertEqual(find_banned_words(rep), [])

    def test_simulation_success_429_and_ssrf(self):
        raw = build_tx_bytes(
            version="legacy",
            account_keys=[FEE_PAYER, DEST_WALLET, SYSTEM_PROGRAM],
            num_req_sigs=1,
            num_ro_signed=0,
            num_ro_unsigned=1,
            instructions=[(2, [0, 1], ix_system_transfer(500_000))],
        )
        tx_b64 = to_b64(raw)

        ok_body = json.dumps({"jsonrpc": "2.0", "id": 1, "result": {"value": {"err": None, "unitsConsumed": 450, "logs": ["ok"]}}}).encode()
        with patch("urllib.request.urlopen", return_value=_FakeHttpResp(ok_body)):
            res_ok = analyze_presign(tx_b64, simulate=True)
            self.assertEqual(res_ok.verdict, "routine")
            self.assertIn("450 compute units", res_ok.simulation_note)

        err_429 = urllib.error.HTTPError("https://api.mainnet-beta.solana.com", 429, "Too Many Requests", {}, None)
        with patch("urllib.request.urlopen", side_effect=err_429):
            res_429 = analyze_presign(tx_b64, simulate=True)
            self.assertEqual(res_429.verdict, "caution")
            self.assertIn("rate_limited", res_429.simulation_note)
            rep_429 = format_presign_report(res_429)
            self._assert_clean_report(rep_429)

        for bad_url in [
            "http://api.mainnet-beta.solana.com",
            "https://localhost/rpc",
            "https://127.0.0.1/rpc",
            "https://169.254.169.254/latest/meta-data",
            "https://10.0.0.5/rpc",
            "https://[::1]/rpc",
            "https://user:pass@api.mainnet-beta.solana.com",
            "https://internal.local/rpc",
        ]:
            with self.assertRaises(RpcError) as ctx:
                check_url(bad_url)
            self.assertEqual(ctx.exception.kind, "blocked_url", msg=bad_url)

        res_ssrf = analyze_presign(tx_b64, simulate=True, rpc_url="https://169.254.169.254/meta")
        self.assertEqual(res_ssrf.verdict, "caution")
        self.assertIn("blocked_url", res_ssrf.simulation_note)

    def test_non_canonical_compact_u16_and_cli(self):
        bad_c16 = bytes([0x81, 0x00]) + (b"\x00" * 80)
        self.assertEqual(analyze_presign(to_b64(bad_c16)).verdict, "error")

        from phase11bc.__main__ import main as cli_main
        raw = build_tx_bytes(
            version="legacy",
            account_keys=[FEE_PAYER, SYSTEM_PROGRAM],
            num_req_sigs=1,
            num_ro_signed=0,
            num_ro_unsigned=1,
            instructions=[(1, [0], ix_system_assign(ATTACKER))],
        )
        buf = io.StringIO()
        with patch("sys.stdout", buf):
            rc = cli_main(["presign", to_b64(raw)])
        self.assertEqual(rc, 0)
        out = buf.getvalue()
        self.assertIn("HIGH-RISK", out)
        self._assert_clean_report(out)


if __name__ == "__main__":
    unittest.main()
