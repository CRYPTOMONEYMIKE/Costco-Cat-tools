"""Comprehensive unit & adversarial tests for Phase 11C (/drain)."""

import base64
import io
import json
import unittest
from unittest.mock import patch
import urllib.error

from phase11bc.drain import (
    KNOWN_EXCHANGE_LABELS,
    SYSTEM_PROGRAM,
    TOKEN_CLASSIC,
    drain_reply,
    format_drain_report,
    trace_drain,
)
from phase11bc.rpc import MAX_RESPONSE_BYTES, RpcError, SolanaRpcClient, check_url
from phase11bc.safety import b58decode, b58encode, count_emojis, find_banned_words, is_on_ed25519_curve

from tests.tx_fixtures import make_off_curve_pubkey, make_on_curve_pubkey

VICTIM = make_on_curve_pubkey(7001)
HOP1_DRAINER = make_on_curve_pubkey(7002)
HOP2_WALLET = make_on_curve_pubkey(7003)
BINANCE_HOT = "5tzFkiKscXHK5ZXCGbXZxdw7gTjjD1mBwuoFbhUvuAi9"
OFF_CURVE_PDA = make_off_curve_pubkey(9001)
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


class _MockRpcClient(SolanaRpcClient):
    """Deterministic in-memory mock RPC client that enforces real call budgets."""

    def __init__(self, responses: dict, max_calls: int = 20):
        super().__init__(max_calls=max_calls)
        self.responses = responses
        self.history = []

    def call(self, method, params=None):
        if self.calls_made >= self.max_calls:
            raise RpcError("budget_exceeded", "Reached the safe RPC lookup limit for this request.")
        self.calls_made += 1
        key = (method, params[0] if params else None)
        self.history.append(key)
        val = self.responses.get(key)
        if isinstance(val, Exception):
            raise val
        return val


def _make_tx_json(keys, pre_bal, post_bal, pre_tok=None, post_tok=None, fee=5000, err=None):
    return {
        "transaction": {"message": {"accountKeys": [{"pubkey": k} for k in keys]}},
        "meta": {
            "err": err,
            "fee": fee,
            "preBalances": pre_bal,
            "postBalances": post_bal,
            "preTokenBalances": pre_tok or [],
            "postTokenBalances": post_tok or [],
        },
    }


class TestDrainTracer(unittest.TestCase):
    def _assert_clean_report(self, text: str):
        self.assertEqual(find_banned_words(text), [], f"Banned words found in: {text}")
        self.assertGreaterEqual(count_emojis(text), 3, f"Expected >=3 emojis in: {text}")
        self.assertIn("Not financial advice", text)
        self.assertIn("fake recovery", text.lower())
        self.assertIn("reverse confirmed Solana transactions", text)

    def test_secret_paste_attacks_stop_and_zero_echo(self):
        secret_samples = [
            "abandon ability able about above absent absorb abstract absurd abuse access accident",
            "seed phrase: abandon ability able about above absent",
            "0x" + ("12" * 32),
            "cd" * 64,
            json.dumps(list(range(10, 74))),
            b58encode(bytes(range(10, 74))),
            base64.b64encode(bytes(range(10, 74))).decode("ascii"),
        ]
        for secret in secret_samples:
            rep = drain_reply(f"/drain {secret}")
            self.assertIn("Stop!", rep, msg=f"Missed secret: {secret[:20]}")
            self.assertNotIn(secret[:12], rep, msg="Echoed secret material!")
            self.assertEqual(find_banned_words(rep), [])

    def test_rejects_invalid_and_off_curve_pda(self):
        self.assertFalse(is_on_ed25519_curve(b58decode(OFF_CURVE_PDA)))
        self.assertTrue(is_on_ed25519_curve(b58decode(VICTIM)))
        res_pda = trace_drain(f"/drain {OFF_CURVE_PDA}")
        self.assertEqual(res_pda.status, "non_wallet")
        self.assertEqual(res_pda.rpc_calls_used, 0)
        rep_pda = format_drain_report(res_pda)
        self.assertIn("PDA", rep_pda)
        self._assert_clean_report(rep_pda)

        res_bad = trace_drain("/drain not-a-wallet-123")
        self.assertEqual(res_bad.status, "invalid")
        self._assert_clean_report(format_drain_report(res_bad))

        rep_empty = drain_reply("/drain")
        self.assertIn("/drain", rep_empty)
        self._assert_clean_report(rep_empty)

    def test_rejects_program_and_token_owned_accounts(self):
        # Executable program
        rpc_exec = _MockRpcClient(
            {
                ("getAccountInfo", VICTIM): {
                    "value": {"owner": SYSTEM_PROGRAM, "executable": True, "lamports": 1_000_000}
                }
            }
        )
        res_exec = trace_drain(VICTIM, client=rpc_exec)
        self.assertEqual(res_exec.status, "non_wallet")
        self.assertIn("executable", res_exec.error_message)
        self._assert_clean_report(format_drain_report(res_exec))

        # Owned by SPL Token program (mint / token account)
        rpc_tok = _MockRpcClient(
            {
                ("getAccountInfo", VICTIM): {
                    "value": {"owner": TOKEN_CLASSIC, "executable": False, "lamports": 2_039_280}
                }
            }
        )
        res_tok = trace_drain(VICTIM, client=rpc_tok)
        self.assertEqual(res_tok.status, "non_wallet")
        self.assertIn("owned by program", res_tok.error_message)
        self._assert_clean_report(format_drain_report(res_tok))

    def test_full_two_hop_sol_and_spl_drain_trace(self):
        sig_h1 = "5" * 87
        sig_h2 = "4" * 87
        responses = {
            ("getAccountInfo", VICTIM): {
                "value": {"owner": SYSTEM_PROGRAM, "executable": False, "lamports": 1_000_000}
            },
            ("getSignaturesForAddress", VICTIM): [
                {"signature": sig_h1, "err": None, "blockTime": 1766180000},
            ],
            ("getTransaction", sig_h1): _make_tx_json(
                keys=[VICTIM, HOP1_DRAINER, SYSTEM_PROGRAM],
                pre_bal=[5_000_000_000, 100_000_000, 1],
                post_bal=[1_000_000, 5_098_995_000, 1],
                pre_tok=[
                    {"owner": VICTIM, "mint": USDC_MINT, "uiTokenAmount": {"uiAmountString": "1250.5"}},
                    {"owner": HOP1_DRAINER, "mint": USDC_MINT, "uiTokenAmount": {"uiAmountString": "0"}},
                ],
                post_tok=[
                    {"owner": VICTIM, "mint": USDC_MINT, "uiTokenAmount": {"uiAmountString": "0"}},
                    {"owner": HOP1_DRAINER, "mint": USDC_MINT, "uiTokenAmount": {"uiAmountString": "1250.5"}},
                ],
            ),
            ("getSignaturesForAddress", HOP1_DRAINER): [
                {"signature": sig_h2, "err": None, "blockTime": 1766180120},
                {"signature": sig_h1, "err": None, "blockTime": 1766180000},
            ],
            ("getTransaction", sig_h2): _make_tx_json(
                keys=[HOP1_DRAINER, BINANCE_HOT, SYSTEM_PROGRAM],
                pre_bal=[5_098_995_000, 10_000_000_000, 1],
                post_bal=[98_990_000, 15_000_000_000, 1],
            ),
        }
        rpc = _MockRpcClient(responses, max_calls=20)
        res = trace_drain(f"https://solscan.io/account/{VICTIM}", client=rpc)
        self.assertEqual(res.status, "traced")
        self.assertFalse(res.partial)
        self.assertEqual(len(res.destinations), 1)
        d0 = res.destinations[0]
        self.assertEqual(d0.address, HOP1_DRAINER)
        self.assertAlmostEqual(d0.sol_received, 4.998995, places=4)
        self.assertEqual(d0.token_moves, [("USDC", 1250.5)])
        self.assertEqual(len(d0.hop2_moves), 1)
        self.assertEqual(d0.hop2_moves[0].to_wallet, BINANCE_HOT)
        self.assertEqual(d0.hop2_moves[0].label, KNOWN_EXCHANGE_LABELS[BINANCE_HOT])

        rep = format_drain_report(res)
        self.assertIn("POST-DRAIN TRAIL FOUND", rep)
        self.assertIn("1,250", rep)
        self.assertIn("USDC", rep)
        self.assertIn("Binance Hot Wallet", rep)
        self.assertIn("Next-Step Checklist", rep)
        self.assertIn(f"https://solscan.io/account/{HOP1_DRAINER}", rep)
        self._assert_clean_report(rep)

    def test_no_outbound_transfers_clean_report(self):
        rpc = _MockRpcClient(
            {
                ("getAccountInfo", VICTIM): {
                    "value": {"owner": SYSTEM_PROGRAM, "executable": False, "lamports": 2_000_000_000}
                },
                ("getSignaturesForAddress", VICTIM): [],
            }
        )
        res = trace_drain(VICTIM, client=rpc)
        self.assertEqual(res.status, "no_outbound")
        rep = format_drain_report(res)
        self.assertIn("NO RECENT LARGE OUTBOUND TRANSFERS", rep)
        self.assertIn("Next-Step Checklist", rep)
        self._assert_clean_report(rep)

    def test_rpc_429_and_budget_cap_honest_caution_no_cache(self):
        # 1. 429 on getSignaturesForAddress -> yellow caution
        rpc_429 = _MockRpcClient(
            {
                ("getAccountInfo", VICTIM): {
                    "value": {"owner": SYSTEM_PROGRAM, "executable": False, "lamports": 0}
                },
                ("getSignaturesForAddress", VICTIM): RpcError("rate_limited", "HTTP 429", status=429),
            }
        )
        res_429 = trace_drain(VICTIM, client=rpc_429)
        self.assertEqual(res_429.status, "caution")
        self.assertTrue(res_429.partial)
        rep_429 = format_drain_report(res_429)
        self.assertIn("PARTIAL DRAIN TRACE", rep_429)
        self.assertIn("CAUTION", rep_429)
        self._assert_clean_report(rep_429)

        # 2. Second call is NOT cached — succeeds when RPC recovers
        rpc_ok = _MockRpcClient(
            {
                ("getAccountInfo", VICTIM): {
                    "value": {"owner": SYSTEM_PROGRAM, "executable": False, "lamports": 0}
                },
                ("getSignaturesForAddress", VICTIM): [],
            }
        )
        res_ok = trace_drain(VICTIM, client=rpc_ok)
        self.assertEqual(res_ok.status, "no_outbound")
        self.assertFalse(res_ok.partial)

        # 3. Tight call budget cap is strictly obeyed
        many_sigs = [{"signature": f"{i:087d}", "err": None, "blockTime": 1766180000 + i} for i in range(10)]
        responses = {
            ("getAccountInfo", VICTIM): {"value": {"owner": SYSTEM_PROGRAM, "executable": False, "lamports": 0}},
            ("getSignaturesForAddress", VICTIM): many_sigs,
        }
        for s in many_sigs:
            responses[("getTransaction", s["signature"])] = _make_tx_json(
                keys=[VICTIM, HOP2_WALLET, SYSTEM_PROGRAM],
                pre_bal=[2_000_000_000, 0, 1],
                post_bal=[1_000_000_000, 999_995_000, 1],
            )
        rpc_tight = _MockRpcClient(responses, max_calls=4)
        res_tight = trace_drain(VICTIM, client=rpc_tight)
        self.assertLessEqual(rpc_tight.calls_made, 4)
        self.assertTrue(res_tight.partial)
        self.assertEqual(res_tight.status, "caution")

    def test_ssrf_and_response_size_cap(self):
        # SSRF blocked URL
        res_ssrf = trace_drain(VICTIM, rpc_url="http://127.0.0.1:8899")
        self.assertEqual(res_ssrf.status, "caution")
        self.assertTrue(res_ssrf.partial)

        # Oversized HTTP response (> 8 MB) rejected cleanly
        huge_body = b"x" * (MAX_RESPONSE_BYTES + 10)
        with patch("urllib.request.urlopen", return_value=_FakeHttpResp(huge_body)):
            client = SolanaRpcClient(max_calls=2)
            with self.assertRaises(RpcError) as ctx:
                client.call("getAccountInfo", [VICTIM])
            self.assertEqual(ctx.exception.kind, "bad_json")

        # HTTP 429 via real urlopen path
        err_429 = urllib.error.HTTPError("https://api.mainnet-beta.solana.com", 429, "Too Many Requests", {}, None)
        with patch("urllib.request.urlopen", side_effect=err_429):
            res_http429 = trace_drain(VICTIM)
            self.assertEqual(res_http429.status, "caution")
            self.assertTrue(res_http429.partial)


if __name__ == "__main__":
    unittest.main()
