#!/usr/bin/env python3
"""Unit tests for the Sweeper-Bot Detector (offline; RPC mocked)."""
import base64
import hashlib
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from sweepercheck import check, demos, inputs, render, scan  # noqa: E402
from sweepercheck.addresses import is_solana_address  # noqa: E402

ALPH = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
S = 1_000_000_000


def addr(tag):
    n = int.from_bytes(hashlib.sha256(("unit-" + tag).encode()).digest(), "big")
    out = ""
    while n:
        n, r = divmod(n, 58)
        out = ALPH[r] + out
    return out


W = addr("wallet")
THIEF = addr("thief")
A, B, C = addr("a"), addr("b"), addr("c")
MINT = addr("mint")


def raw_tx(wallet, slot, t, pre, post, transfers=(), fee_payer=None, token=None, failed=False, delegate_ix=False):
    """Build a jsonParsed getTransaction result. transfers: list of (src, dst, lamports)."""
    fp = fee_payer or wallet
    keys = [fp]
    for k in [wallet] + [x for tr in transfers for x in tr[:2]]:
        if k not in keys:
            keys.append(k)
    pre_b = {k: 5 * S for k in keys}
    post_b = dict(pre_b)
    wi = keys.index(wallet)
    pre_b[wallet], post_b[wallet] = pre, post
    for src, _dst, _lam in transfers:
        if src != wallet:
            pre_b[src] = pre_b.get(src, 5 * S)
    ins = [{"program": "system", "programId": scan.SYSTEM_PROGRAM, "parsed": {
        "type": "transfer", "info": {"source": s_, "destination": d_, "lamports": l_}}} for s_, d_, l_ in transfers]
    meta = {"err": {"InstructionError": [0, "x"]} if failed else None, "fee": 5000,
            "preBalances": [pre_b[k] for k in keys], "postBalances": [post_b[k] for k in keys],
            "preTokenBalances": [], "postTokenBalances": [], "innerInstructions": []}
    if token:
        mint, owner_delta_pre, owner_delta_post = token
        meta["preTokenBalances"] = [{"accountIndex": wi, "mint": mint, "owner": wallet,
                                     "uiTokenAmount": {"uiAmountString": str(owner_delta_pre)}}]
        meta["postTokenBalances"] = [{"accountIndex": wi, "mint": mint, "owner": wallet,
                                      "uiTokenAmount": {"uiAmountString": str(owner_delta_post)}}]
    if delegate_ix:
        ins.append({"program": "spl-token", "programId": scan.SPL_TOKEN_PROGRAM, "parsed": {"type": "approve"}})
    return {"slot": slot, "blockTime": t, "meta": meta,
            "transaction": {"message": {"accountKeys": [{"pubkey": k, "signer": k == fp or k == wallet}
                                                        for k in keys], "instructions": ins}}}


class FakeRpc:
    def __init__(self, wallet=W, kind="wallet", txs=None, token_accounts=None, fail=False, balance=900_000):
        self.wallet, self.kind, self.fail, self.balance = wallet, kind, fail, balance
        self.txs = txs or {}
        self.token_accounts = token_accounts or {}
        self.calls = []

    def __call__(self, method, params):
        self.calls.append(method)
        if self.fail:
            raise scan.net.RpcError("all endpoints failed", True)
        if method == "getAccountInfo":
            if self.kind == "missing":
                return {"value": None}
            if self.kind == "mint":
                return {"value": {"owner": scan.SPL_TOKEN_PROGRAM, "lamports": 1, "data": {"parsed": {"type": "mint"}}}}
            if self.kind == "program":
                return {"value": {"owner": "BPFLoader111", "lamports": 1, "executable": True, "data": ["", "base64"]}}
            return {"value": {"owner": scan.SYSTEM_PROGRAM, "lamports": self.balance, "executable": False,
                              "data": ["", "base64"]}}
        if method == "getSignaturesForAddress":
            rows = [{"signature": s, "slot": r["slot"], "blockTime": r["blockTime"], "err": None}
                    for s, r in self.txs.items()]
            return sorted(rows, key=lambda r: -r["slot"])
        if method == "getTransaction":
            return self.txs.get(params[0])
        if method == "getTokenAccountsByOwner":
            return {"value": self.token_accounts.get(params[1]["programId"], [])}
        raise scan.net.RpcError("unexpected " + method)


def compromised_world():
    txs, bal, t, slot = {}, 900_000, 1_798_200_000, 390_000_000
    for i, amt in enumerate((1.2, 0.5, 2.0, 0.8)):
        lam = int(amt * S)
        txs["in%d" % i] = raw_tx(W, slot, t, bal, bal + lam, [(A, W, lam)], fee_payer=A)
        after = 890_880
        txs["out%d" % i] = raw_tx(W, slot + 10, t + 5, bal + lam, after, [(W, THIEF, bal + lam - after - 5000)])
        bal = after
        t += 7200
        slot += 18000
    return txs


def clean_world():
    return {
        "c0": raw_tx(W, 100, 1000, 2 * S, 3 * S, [(A, W, S)], fee_payer=A),
        "c1": raw_tx(W, 50000, 20000, 3 * S, 2 * S, [(W, B, S)]),
        "c2": raw_tx(W, 90000, 40000, 2 * S, 3 * S, [(C, W, S)], fee_payer=C),
        "c3": raw_tx(W, 150000, 70000, 3 * S, 2 * S, [(W, A, S)]),
    }


class TestInputs(unittest.TestCase):
    def test_empty_and_help(self):
        self.assertEqual(inputs.parse_input("")["kind"], "empty")
        self.assertEqual(inputs.parse_input("help")["kind"], "empty")

    def test_wallet_and_links(self):
        self.assertEqual(inputs.parse_input(W), {"kind": "address", "address": W})
        for link in ("https://solscan.io/account/" + W, "https://explorer.solana.com/address/" + W,
                     "solscan.io/account/%s?cluster=mainnet" % W, "https://solana.fm/address/" + W,
                     "<https://solscan.io/account/%s>" % W):
            p = inputs.parse_input(link)
            self.assertEqual((p["kind"], p.get("address")), ("address", W), link)

    def test_invalid(self):
        for bad in ("hello world", "https://example.com/claim", "0x1234", W + " extra"):
            self.assertEqual(inputs.parse_input(bad)["kind"], "invalid", bad)

    def test_demos(self):
        self.assertEqual(inputs.parse_input("demo")["kind"], "demo_list")
        for word, want in (("compromised", "compromised"), ("swept", "compromised"), ("clean", "clean"),
                           ("watch", "watch"), ("delegate", "watch")):
            self.assertEqual(inputs.parse_input("demo " + word), {"kind": "demo", "demo": want})
        self.assertEqual(inputs.parse_input("demo zzz")["kind"], "demo_unknown")

    def test_secrets_refused(self):
        seed = " ".join(["abandon"] * 11 + ["about"])
        kp = base64.b64encode(bytes(range(64))).decode()
        plus = next(c for c in (base64.b64encode(bytes([(i * 7 + j * 13) % 256 for j in range(64)])).decode()
                                for i in range(2000)) if "+" in c and "/" in c)
        for s in (seed, ",".join(seed.split()), kp, "a3" * 32, "https://solscan.io/account/" + kp.replace("+", "%2B"),
                  "https://solscan.io/account/" + plus, "https://solscan.io/account/" + plus.replace("/", "%2F"),
                  "https://solscan.io/account/" + plus.replace("+", "%2B")):
            self.assertEqual(inputs.parse_input(s)["kind"], "secret", s[:20])

    def test_public_not_secret(self):
        for s in (W, "https://solscan.io/account/" + W, "https://explorer.solana.com/address/" + W):
            self.assertNotEqual(inputs.parse_input(s)["kind"], "secret", s)

    def test_secret_guard_identical_to_entry_map(self):
        em = "/workspace/tools/entry-map/entrymap"
        for f in ("secret_guard.py", "web_secrets.py"):
            with open(os.path.join(os.path.dirname(HERE), "sweepercheck", f), "rb") as fh:
                h1 = hashlib.sha256(fh.read()).hexdigest()
            with open(os.path.join(em, f), "rb") as fh:
                h2 = hashlib.sha256(fh.read()).hexdigest()
            self.assertEqual(h1, h2, f)

        def block(path, start, end):
            with open(path, encoding="utf-8") as fh:
                s = fh.read()
            return s[s.index(start):s.index(end)]
        a = block(os.path.join(os.path.dirname(HERE), "sweepercheck", "inputs.py"), "_LINK_PART_RE", "def parse_input")
        b = block(os.path.join(em, "inputs.py"), "_LINK_PART_RE", "def parse_input")
        self.assertEqual(a, b)


class TestParse(unittest.TestCase):
    def test_inflow_and_outflow(self):
        p = scan.parse_tx("s", raw_tx(W, 10, 100, S, 2 * S, [(A, W, S)], fee_payer=A), W)
        self.assertEqual(p["sol_flow"], S)
        self.assertEqual(p["sol_from"], {A: S})
        q = scan.parse_tx("t", raw_tx(W, 11, 104, 2 * S, 1000, [(W, THIEF, 2 * S - 6000)]), W)
        self.assertEqual(q["sol_to"], {THIEF: 2 * S - 6000})
        self.assertLess(q["sol_flow"], -S)

    def test_wallet_not_in_tx(self):
        self.assertIsNone(scan.parse_tx("s", raw_tx(A, 10, 100, S, 2 * S), W))
        self.assertIsNone(scan.parse_tx("s", None, W))

    def test_versioned_loaded_addresses(self):
        raw = raw_tx(W, 10, 100, S, 2 * S, [(A, W, S)], fee_payer=A)
        keys = raw["transaction"]["message"]["accountKeys"]
        raw["transaction"]["message"]["accountKeys"] = keys[:1]
        raw["meta"]["loadedAddresses"] = {"writable": [k["pubkey"] for k in keys[1:]], "readonly": []}
        # balances stay aligned with static + loaded keys
        p = scan.parse_tx("s", raw, W)
        self.assertIsNotNone(p)
        self.assertEqual(p["sol_flow"], S)


class TestAnalysis(unittest.TestCase):
    def run_world(self, txs, token_accounts=None, balance=900_000):
        rpc = FakeRpc(txs=txs, token_accounts=token_accounts, balance=balance)
        return scan.scan_wallet(W, rpc), rpc

    def test_compromised(self):
        rep, rpc = self.run_world(compromised_world())
        self.assertEqual(rep["verdict"], "compromised")
        self.assertEqual(len(rep["sweeps"]), 4)
        self.assertEqual(rep["top_dest"], THIEF)
        self.assertEqual(rep["top_dest_n"], 4)
        self.assertEqual(rep["near_empty"], 4)
        self.assertTrue(all(s["seconds"] == 5 for s in rep["sweeps"]))
        text = render.render_report(rep)
        self.assertIn("LIKELY COMPROMISED", text)
        self.assertIn("DO NOT send more SOL", text)
        self.assertIn("brand-new wallet on a clean device", text)
        self.assertIn("Never share your seed phrase", text)
        self.assertLessEqual(len(text.encode("utf-16-le")) // 2, 4096)

    def test_clean(self):
        rep, _ = self.run_world(clean_world(), balance=2 * S)
        self.assertEqual(rep["verdict"], "clean")
        self.assertEqual(rep["sweeps"], [])
        self.assertIn("NO SWEEPER SIGNS", render.render_report(rep))

    def test_single_fast_forward_is_watch(self):
        txs = {"a": raw_tx(W, 100, 1000, S, 2 * S, [(A, W, S)], fee_payer=A),
               "b": raw_tx(W, 150, 1020, 2 * S, 100_000, [(W, B, 2 * S - 105_000)])}
        rep, _ = self.run_world(txs, balance=100_000)
        self.assertEqual(rep["verdict"], "watch")
        self.assertEqual(len(rep["sweeps"]), 1)

    def test_slow_forward_not_sweep(self):
        txs = {"a": raw_tx(W, 100, 1000, S, 2 * S, [(A, W, S)], fee_payer=A),
               "b": raw_tx(W, 5000, 3000, 2 * S, S, [(W, B, S)])}
        rep, _ = self.run_world(txs, balance=S)
        self.assertEqual(rep["sweeps"], [])
        self.assertEqual(rep["verdict"], "clean")

    def test_delegate_flag_watch(self):
        ta = {scan.SPL_TOKEN_PROGRAM: [{"pubkey": addr("ta"), "account": {"data": {"parsed": {"info": {
            "mint": MINT, "delegate": THIEF, "tokenAmount": {"uiAmountString": "50"}}}}}}]}
        rep, _ = self.run_world(clean_world(), token_accounts=ta, balance=2 * S)
        self.assertEqual(rep["verdict"], "watch")
        self.assertEqual(rep["delegates"][0]["kind"], "delegate")
        self.assertIn("delegate", render.render_report(rep))

    def test_own_delegate_not_flagged(self):
        accs = [{"pubkey": addr("ta"), "account": {"data": {"parsed": {"info": {
            "mint": MINT, "delegate": W, "closeAuthority": W, "tokenAmount": {"uiAmountString": "1"}}}}}},
            {"pubkey": addr("tb"), "account": {"data": {"parsed": {"info": {
                "mint": MINT, "closeAuthority": THIEF, "tokenAmount": {"uiAmountString": "1"}}}}}}]
        flags = scan.delegate_flags(accs, W)
        self.assertEqual([f["kind"] for f in flags], ["close_authority"])

    def test_other_paid_fee_outflows(self):
        txs = {}
        for i in range(3):
            txs["o%d" % i] = raw_tx(W, 100 + i, 1000 + i, 2 * S, S, [(W, THIEF, S)], fee_payer=THIEF)
        rep, _ = self.run_world(txs, balance=S)
        self.assertEqual(rep["other_paid"], 3)
        self.assertIn(rep["verdict"], ("watch", "compromised"))
        self.assertIn("another wallet paid the fee", render.render_report(rep))

    def test_failed_txs_ignored(self):
        txs = compromised_world()
        for k in list(txs):
            txs[k]["meta"]["err"] = {"x": 1}
        rep, _ = self.run_world(txs)
        self.assertEqual(rep["sweeps"], [])
        self.assertEqual(rep["failed_txs"], 8)

    def test_swap_out_not_counted_as_sweep(self):
        txs = {"a": raw_tx(W, 100, 1000, 2 * S, 3 * S, [(A, W, S)], fee_payer=A),
               "b": raw_tx(W, 104, 1002, 3 * S, 2 * S, [(W, B, S)], token=(MINT, 0, 1000))}
        rep, _ = self.run_world(txs, balance=2 * S)
        self.assertEqual(rep["sweeps"], [])

    def test_token_sweeps(self):
        txs = {"a": raw_tx(W, 100, 1000, S, S, token=(MINT, 0, 500)),
               "b": raw_tx(W, 200, 1060, S, S, token=(MINT, 500, 0)),
               "c": raw_tx(W, 300, 2000, S, S, token=(MINT, 0, 700)),
               "d": raw_tx(W, 400, 2090, S, S, token=(MINT, 700, 0))}
        rep, _ = self.run_world(txs, balance=S)
        self.assertEqual(len(rep["token_sweeps"]), 2)
        self.assertEqual(rep["verdict"], "clean")  # token moves alone are shown as evidence, not a verdict
        self.assertIn("Tokens that arrived", render.render_report(rep))


    def test_partial_forward_keeping_balance_not_sweep(self):
        txs = {"a": raw_tx(W, 100, 1000, S, 2 * S, [(A, W, S)], fee_payer=A),
               "b": raw_tx(W, 150, 1020, 2 * S, S, [(W, B, S)])}
        rep, _ = self.run_world(txs, balance=S)
        self.assertEqual(rep["sweeps"], [])

    def test_close_authority_alone_not_watch(self):
        ta = {scan.SPL_TOKEN_PROGRAM: [{"pubkey": addr("ta"), "account": {"data": {"parsed": {"info": {
            "mint": MINT, "closeAuthority": THIEF, "tokenAmount": {"uiAmountString": "50"}}}}}}]}
        rep, _ = self.run_world(clean_world(), token_accounts=ta, balance=2 * S)
        self.assertEqual(rep["verdict"], "clean")
        self.assertIn("close authority", render.render_report(rep))

    def test_empty_account_delegate_ignored(self):
        accs = [{"pubkey": addr("ta"), "account": {"data": {"parsed": {"info": {
            "mint": MINT, "closeAuthority": THIEF, "tokenAmount": {"uiAmountString": "0"}}}}}},
            {"pubkey": addr("tb"), "account": {"data": {"parsed": {"info": {
                "mint": MINT, "delegate": THIEF, "tokenAmount": {"uiAmountString": "0"}}}}}}]
        self.assertEqual(scan.delegate_flags(accs, W), [])

    def test_stablecoin_moves_not_token_sweeps(self):
        usdc = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
        txs = {"a": raw_tx(W, 100, 1000, S, S, token=(usdc, 0, 500)),
               "b": raw_tx(W, 200, 1060, S, S, token=(usdc, 500, 0)),
               "c": raw_tx(W, 300, 2000, S, S, token=(usdc, 0, 700)),
               "d": raw_tx(W, 400, 2090, S, S, token=(usdc, 700, 0))}
        rep, _ = self.run_world(txs, balance=S)
        self.assertEqual(rep["token_sweeps"], [])
        self.assertEqual(rep["verdict"], "clean")

    def test_no_history(self):
        rep, _ = self.run_world({})
        self.assertEqual(rep["verdict"], "clean")
        self.assertIn("No recent successful transactions", render.render_report(rep))

    def test_missing_account(self):
        rpc = FakeRpc(kind="missing")
        rep = scan.scan_wallet(W, rpc)
        self.assertTrue(rep["account_missing"])
        self.assertIn("no account on Solana", render.render_report(rep))

    def test_mint_and_program(self):
        for kind, word in (("mint", "token mint"), ("program", "a program")):
            text, sec = check.run(W, FakeRpc(kind=kind))
            self.assertIn(word, text)
            self.assertFalse(sec)

    def test_only_readonly_methods(self):
        _, rpc = self.run_world(compromised_world())
        self.assertLessEqual(set(rpc.calls), set(scan.net.ALLOWED_RPC_METHODS))
        self.assertEqual(scan.net.PUBLIC_RPCS[0], "https://api.mainnet-beta.solana.com")
        self.assertIn("helius", scan.net.rpc_endpoints()[-1] if len(scan.net.rpc_endpoints()) > 3 else "helius")

    def test_network_failure_friendly(self):
        text, sec = check.run(W, FakeRpc(fail=True))
        self.assertIn("did not answer", text)
        self.assertFalse(sec)


class TestDemosAndRender(unittest.TestCase):
    def test_demo_verdicts(self):
        for d, word in (("compromised", "LIKELY COMPROMISED"), ("watch", "WATCH"), ("clean", "NO SWEEPER SIGNS")):
            text, sec = check.run("demo " + d)
            self.assertIn(word, text, d)
            self.assertIn("DEMO", text)
            self.assertFalse(sec)
            self.assertTrue(is_solana_address(demos.demo_wallet(d)))
            self.assertNotRegex(text, r"@[A-Za-z0-9_]")
            self.assertNotIn("http", text)
            self.assertIn("NFA", text)

    def test_usage_and_secret(self):
        self.assertIn("/sweepcheck <public wallet address>", check.run("")[0])
        self.assertIn("demo compromised", check.run("demo")[0])
        text, sec = check.run(" ".join(["abandon"] * 11 + ["about"]))
        self.assertTrue(sec)
        self.assertIn("STOP", text)
        self.assertNotIn("abandon", text)

    def test_short_addresses(self):
        text = check.run("demo compromised")[0]
        self.assertNotIn(THIEF, text)
        self.assertIn("\u2026", text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
