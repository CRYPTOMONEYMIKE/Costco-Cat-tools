"""Offline unit tests for the SPL Approval & Drain Checker (delegate parsing, drain patterns, input guard)."""
import os
import sys
import unittest
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from spldrain import check, scan  # noqa: E402
from spldrain.inputs import parse_input  # noqa: E402

W = "DmxEUYwgTX2qYnsf29LXBBScxYkKp1yn1Doodqf95SP7"
OTHER = "FimJtU53DNEmmwCZ3qW9fEZtQfJWa28mEnbYb4LnSPav"
DELEG = "3KFg9S9xEsHqtiS4b5tLNX7GP5D1rswP6sZijT6HoWd3"
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
BONK = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"
SPL = scan.SPL_TOKEN_PROGRAM
T22 = scan.TOKEN_2022_PROGRAM


def tok_acct(pubkey, mint, owner, delegate=None, delegated="0", ui=None, close=None, program="spl-token", bal="100"):
    info = {"mint": mint, "owner": owner, "tokenAmount": {"amount": "1", "decimals": 6, "uiAmountString": bal},
            "state": "initialized"}
    if delegate:
        info["delegate"] = delegate
        info["delegatedAmount"] = {"amount": delegated, "decimals": 6, "uiAmountString": ui or delegated}
    if close:
        info["closeAuthority"] = close
    return {"pubkey": pubkey, "account": {"data": {"program": program, "parsed": {"type": "account", "info": info}}}}


class DelegateTests(unittest.TestCase):
    def test_active_delegate_flagged(self):
        res = {"value": [tok_acct("A1", USDC, W, DELEG, "480500000", "480.5"),
                         tok_acct("A2", BONK, W)]}
        accts = scan.parse_token_accounts(res, W, SPL)
        active, zero, close = scan.find_delegates(accts, W)
        self.assertEqual(len(active), 1)
        self.assertEqual(active[0]["delegate"], DELEG)
        self.assertEqual(active[0]["mint"], USDC)
        self.assertEqual(active[0]["delegated"], "480.5")
        self.assertEqual(zero, [])

    def test_zero_delegate_is_not_active(self):
        res = {"value": [tok_acct("A1", USDC, W, DELEG, "0", "0")]}
        active, zero, _ = scan.find_delegates(scan.parse_token_accounts(res, W, SPL), W)
        self.assertEqual(active, [])
        self.assertEqual(len(zero), 1)

    def test_unlimited_raw(self):
        res = {"value": [tok_acct("A1", USDC, W, DELEG, "18446744073709551615", "18446744073709.551615")]}
        active, _, _ = scan.find_delegates(scan.parse_token_accounts(res, W, SPL), W)
        self.assertTrue(active[0]["unlimited"])

    def test_foreign_close_authority(self):
        res = {"value": [tok_acct("A1", USDC, W, close=OTHER), tok_acct("A2", BONK, W, close=W)]}
        _, _, close = scan.find_delegates(scan.parse_token_accounts(res, W, T22), W)
        self.assertEqual(len(close), 1)
        self.assertEqual(close[0]["close_authority"], OTHER)
        self.assertEqual(close[0]["program"], "token-2022")

    def test_accounts_not_owned_by_wallet_ignored(self):
        res = {"value": [tok_acct("A1", USDC, OTHER, DELEG, "5", "5")]}
        active, _, _ = scan.find_delegates(scan.parse_token_accounts(res, W, SPL), W)
        self.assertEqual(active, [])

    def test_permanent_delegate_extension(self):
        v = {"data": {"parsed": {"info": {"extensions": [
            {"extension": "permanentDelegate", "state": {"delegate": OTHER}}]}}}}
        self.assertEqual(scan.parse_mint_extensions(v)["permanent_delegate"], OTHER)


def tx(keys, pre, post, pre_tok=(), post_tok=(), ixs=(), inner=(), logs=(), err=None, signers=None):
    signers = signers or [keys[0]]
    return {
        "blockTime": 1798300000,
        "transaction": {"message": {
            "accountKeys": [{"pubkey": k, "signer": k in signers} for k in keys],
            "instructions": list(ixs)}},
        "meta": {"err": err, "preBalances": pre, "postBalances": post,
                 "preTokenBalances": list(pre_tok), "postTokenBalances": list(post_tok),
                 "innerInstructions": [{"index": 0, "instructions": list(inner)}] if inner else [],
                 "logMessages": list(logs)},
    }


def tb(idx, mint, owner, ui):
    return {"accountIndex": idx, "mint": mint, "owner": owner,
            "uiTokenAmount": {"amount": "0", "decimals": 6, "uiAmountString": ui}}


def parsed(program, typ, **info):
    return {"program": program, "parsed": {"type": typ, "info": info}}


L = 1_000_000_000


class DrainTests(unittest.TestCase):
    def test_single_tx_sweep(self):
        t = tx([W, "WUsdc", "WBonk", OTHER], [5 * L, 0, 0, 0], [3 * L, 0, 0, 2 * L],
               pre_tok=[tb(1, USDC, W, "500"), tb(2, BONK, W, "9000")],
               post_tok=[tb(1, USDC, W, "0"), tb(2, BONK, W, "0")],
               ixs=[parsed("system", "transfer", source=W, destination=OTHER, lamports=2 * L),
                    parsed("spl-token", "transferChecked", source="WUsdc", destination="OUsdc", authority=W, mint=USDC)])
        rows, flags = scan.analyze_transactions(W, [{"signature": "S1", "blockTime": 100, "tx": t}])
        sweeps = [f for f in flags if f["kind"] == "sweep"]
        self.assertEqual(len(sweeps), 1)
        self.assertEqual(sorted(sweeps[0]["assets"]), sorted(["SOL", USDC, BONK]))
        self.assertIn(OTHER, sweeps[0]["receivers"])

    def test_swap_not_flagged(self):
        t = tx([W, "WUsdc", "WBonk"], [5 * L, 0, 0], [5 * L, 0, 0],
               pre_tok=[tb(1, USDC, W, "500"), tb(2, BONK, W, "0")],
               post_tok=[tb(1, USDC, W, "0"), tb(2, BONK, W, "9000")],
               logs=["Program log: Instruction: Route", "Program log: Instruction: Swap"])
        _, flags = scan.analyze_transactions(W, [{"signature": "S1", "blockTime": 100, "tx": t}])
        self.assertEqual(flags, [])

    def test_router_swap_output_elsewhere_not_flagged(self):
        # token leaves, nothing comes back to the signer, but the tx is a swap route
        t = tx([W, "WMeta"], [5 * L, 0], [5 * L - 12000, 0],
               pre_tok=[tb(1, BONK, W, "5")], post_tok=[tb(1, BONK, W, "0")],
               logs=["Program log: Instruction: SharedAccountsRouteV2"])
        _, flags = scan.analyze_transactions(W, [{"signature": "S1", "blockTime": 100, "tx": t}])
        self.assertEqual(flags, [])

    def test_rent_for_token_accounts_not_counted_as_sol_out(self):
        t = tx([W, "NewAta", "WUsdc", "WBonk"], [5 * L, 0, 0, 0], [5 * L - 2_039_280, 2_039_280, 0, 0],
               pre_tok=[tb(2, USDC, W, "10"), tb(3, BONK, W, "0")],
               post_tok=[tb(2, USDC, W, "0"), tb(3, BONK, W, "7")],
               inner=[parsed("system", "createAccount", source=W, newAccount="NewAta", lamports=2_039_280,
                             owner=SPL)])
        rows, flags = scan.analyze_transactions(W, [{"signature": "S1", "blockTime": 100, "tx": t}])
        self.assertGreater(rows[0]["deltas"]["SOL"], Decimal("-0.002"))
        self.assertEqual([f for f in flags if f["kind"] == "sweep"], [])

    def test_burst_across_transactions(self):
        items = []
        for i, mint in enumerate([USDC, BONK, "METAwkXcqyXKy1AtsSgJ8JiUHwGCafnZL38n3vYmeta"]):
            t = tx([W, "WT", OTHER], [5 * L, 0, 0], [5 * L - 5000, 0, 0],
                   pre_tok=[tb(1, mint, W, "100")], post_tok=[tb(1, mint, W, "0")],
                   ixs=[parsed("spl-token", "transfer", source="WT", destination="OT", authority=W)])
            items.append({"signature": "S%d" % i, "blockTime": 1000 + i * 60, "tx": t})
        _, flags = scan.analyze_transactions(W, items)
        bursts = [f for f in flags if f["kind"] == "burst"]
        self.assertEqual(len(bursts), 1)
        self.assertEqual(len(bursts[0]["assets"]), 3)

    def test_burst_needs_close_timing(self):
        items = []
        for i, mint in enumerate([USDC, BONK, "METAwkXcqyXKy1AtsSgJ8JiUHwGCafnZL38n3vYmeta"]):
            t = tx([W, "WT"], [5 * L, 0], [5 * L - 5000, 0],
                   pre_tok=[tb(1, mint, W, "0.5")], post_tok=[tb(1, mint, W, "0.4")])
            items.append({"signature": "S%d" % i, "blockTime": 1000 + i * 7200, "tx": t})
        _, flags = scan.analyze_transactions(W, items)
        self.assertEqual([f for f in flags if f["kind"] == "burst"], [])

    def test_approve_instruction(self):
        t = tx([W, "WUsdc", DELEG], [5 * L, 0, 0], [5 * L - 5000, 0, 0],
               pre_tok=[tb(1, USDC, W, "100")], post_tok=[tb(1, USDC, W, "100")],
               ixs=[parsed("spl-token", "approve", source="WUsdc", delegate=DELEG, owner=W, amount="100000000")])
        _, flags = scan.analyze_transactions(W, [{"signature": "S1", "blockTime": 100, "tx": t}])
        ap = [f for f in flags if f["kind"] == "approve"]
        self.assertEqual(len(ap), 1)
        self.assertEqual(ap[0]["event"]["delegate"], DELEG)
        self.assertEqual(ap[0]["event"]["mint"], USDC)

    def test_set_authority_instruction(self):
        t = tx([W, "WUsdc", OTHER], [5 * L, 0, 0], [5 * L - 5000, 0, 0],
               pre_tok=[tb(1, USDC, W, "100")], post_tok=[tb(1, USDC, W, "100")],
               ixs=[parsed("spl-token", "setAuthority", account="WUsdc", authority=W, authorityType="accountOwner",
                           newAuthority=OTHER)])
        _, flags = scan.analyze_transactions(W, [{"signature": "S1", "blockTime": 100, "tx": t}])
        sa = [f for f in flags if f["kind"] == "setAuthority"]
        self.assertEqual(len(sa), 1)
        self.assertEqual(sa[0]["event"]["new_authority"], OTHER)

    def test_large_sol_outbound(self):
        t = tx([W, OTHER], [5 * L, 0], [2 * L - 5000, 3 * L],
               ixs=[parsed("system", "transfer", source=W, destination=OTHER, lamports=3 * L)])
        _, flags = scan.analyze_transactions(W, [{"signature": "S1", "blockTime": 100, "tx": t}])
        out = [f for f in flags if f["kind"] == "outbound"]
        self.assertEqual(len(out), 1)
        self.assertTrue(out[0]["big"])
        self.assertEqual(out[0]["receivers"], [OTHER])

    def test_small_sol_send_not_big(self):
        t = tx([W, OTHER], [5 * L, 0], [5 * L - 10_000_000 - 5000, 10_000_000],
               ixs=[parsed("system", "transfer", source=W, destination=OTHER, lamports=10_000_000)])
        _, flags = scan.analyze_transactions(W, [{"signature": "S1", "blockTime": 100, "tx": t}])
        out = [f for f in flags if f["kind"] == "outbound"]
        self.assertEqual(len(out), 1)
        self.assertFalse(out[0]["big"])

    def test_failed_tx_ignored(self):
        t = tx([W, OTHER], [5 * L, 0], [2 * L, 3 * L], err={"InstructionError": [0, "x"]},
               ixs=[parsed("system", "transfer", source=W, destination=OTHER, lamports=3 * L)])
        rows, flags = scan.analyze_transactions(W, [{"signature": "S1", "blockTime": 100, "tx": t}])
        self.assertEqual(rows, [])
        self.assertEqual(flags, [])


class InputTests(unittest.TestCase):
    def test_wallet(self):
        self.assertEqual(parse_input(W), {"kind": "address", "address": W})

    def test_solscan_link(self):
        self.assertEqual(parse_input("https://solscan.io/account/" + W)["address"], W)

    def test_seed_refused(self):
        words = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
        self.assertEqual(parse_input(words)["kind"], "secret")
        text, secret = check.run(words, transport=lambda m, p: self.fail("network called for a secret"))
        self.assertTrue(secret)
        self.assertIn("STOP", text)
        self.assertNotIn("abandon", text)

    def test_invalid(self):
        self.assertEqual(parse_input("hello there")["kind"], "invalid")
        self.assertEqual(parse_input("https://example.com/")["kind"], "invalid")

    def test_demos(self):
        for d in ("demo delegates", "demo drained", "demo clean"):
            text, secret = check.run(d)
            self.assertFalse(secret)
            self.assertIn("DEMO", text)
        self.assertIn("Sweep", check.run("demo drained")[0])
        self.assertIn("revoke", check.run("demo delegates")[0])


class ScanFlowTests(unittest.TestCase):
    def transport_factory(self, accounts_spl, accounts_t22, sigs, txs, kinds=None):
        def transport(method, params):
            if method == "getAccountInfo":
                if params[1].get("encoding") == "jsonParsed":
                    return {"value": None}
                return {"value": {"owner": scan.SYSTEM_PROGRAM, "executable": False}}
            if method == "getTokenAccountsByOwner":
                prog = params[1]["programId"]
                return {"value": accounts_spl if prog == SPL else accounts_t22}
            if method == "getSignaturesForAddress":
                if params[0] == W:
                    return sigs
                return [{"signature": "x"}] * 2
            if method == "getTransaction":
                return txs.get(params[0])
            raise AssertionError(method)
        return transport

    def test_scan_reports_active_delegate(self):
        tr = self.transport_factory([tok_acct("A1", USDC, W, DELEG, "480500000", "480.5")], [], [], {})
        rep = scan.scan_wallet(W, tr)
        self.assertEqual(rep["verdict"], "RISK FOUND")
        text = check.run(W, tr)[0]
        self.assertIn("Active token approvals (delegates): 1", text)
        self.assertIn(DELEG, text)
        self.assertIn("How to revoke", text)

    def test_scan_clean(self):
        tr = self.transport_factory([tok_acct("A1", USDC, W)], [], [], {})
        rep = scan.scan_wallet(W, tr)
        self.assertEqual(rep["verdict"], "NO APPROVALS OR DRAINS FOUND")

    def test_scan_sweep_marks_fresh_receiver(self):
        t = tx([W, "WUsdc", "WBonk", OTHER], [5 * L, 0, 0, 0], [3 * L, 0, 0, 2 * L],
               pre_tok=[tb(1, USDC, W, "500"), tb(2, BONK, W, "9000")],
               post_tok=[tb(1, USDC, W, "0"), tb(2, BONK, W, "0")],
               ixs=[parsed("system", "transfer", source=W, destination=OTHER, lamports=2 * L)])
        tr = self.transport_factory([], [], [{"signature": "S1", "blockTime": 100}], {"S1": t})
        rep = scan.scan_wallet(W, tr)
        self.assertEqual(rep["verdict"], "RISK FOUND")
        sweep = [f for f in rep["flags"] if f["kind"] == "sweep"][0]
        self.assertIn(OTHER, sweep["fresh"])
        text = check.run(W, tr)[0]
        self.assertIn("https://solscan.io/tx/S1", text)
        self.assertIn("looks new", text)


if __name__ == "__main__":
    unittest.main()
