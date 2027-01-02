#!/usr/bin/env python3
"""Offline tests for KOL Side-Wallet Finder (mocked RPC, no network)."""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from kolside import analyze, check, inputs, labels, registry, render  # noqa: E402
from kolside.addresses import is_solana_address  # noqa: E402
from kolside.net import BudgetExceeded, RpcClient, RpcReadError  # noqa: E402

CALLER = "C5FuhpiezHH6b1bR7eSF5fT4dNsEMzwNcEVvpKggXJq1"
SIDE = "HMZ5Ub9YHxCyUQYfJXvayoPu7V97X7Buk3cyy8LC8Ka4"
OTHER = "14jGsdc5m9ShFyebBZggUsybRfx2RY1goX8mM5NkCPxf"
POOL = "5mLSs34VsmXLLLFaqFhsWTZK8KMBaDTrdsP4iCTCtb5G"
BINANCE = "5tzFkiKscXHK5ZXCGbXZxdw7gTjjD1mBwuoFbhUvuAi9"
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
SEED = " ".join(["abandon"] * 11 + ["about"])  # standard BIP39 test-vector words, not a real wallet


def sig(n, err=None, t=1798500000):
    return {"signature": "Sig%03d" % n + "1" * 60, "err": err, "blockTime": t - n}


def sol_tx(src, dst, lamports, signers, t=1798500000, extra_programs=()):
    keys = []
    for k in [src, dst] + list(signers):
        if k not in [x["pubkey"] for x in keys]:
            keys.append({"pubkey": k, "signer": k in signers})
    ixs = [{"program": "system", "programId": labels.SYSTEM_PROGRAM,
            "parsed": {"type": "transfer", "info": {"source": src, "destination": dst, "lamports": lamports}}}]
    for p in extra_programs:
        ixs.append({"programId": p})
    return {"blockTime": t, "transaction": {"message": {"accountKeys": keys, "instructions": ixs}},
            "meta": {"err": None, "innerInstructions": [], "preTokenBalances": [], "postTokenBalances": [],
                     "logMessages": []}}


def token_tx(src_owner, dst_owners, amount, signers, mint=USDC, t=1798500000):
    tas = ["SrcTA111111111111111111111111111111111111111"]
    keys = [{"pubkey": tas[0], "signer": False}]
    post = [{"accountIndex": 0, "owner": src_owner, "mint": mint}]
    ixs = []
    for i, d in enumerate(dst_owners):
        ta = "DstTA%039d" % i
        keys.append({"pubkey": ta, "signer": False})
        post.append({"accountIndex": len(keys) - 1, "owner": d, "mint": mint})
        ixs.append({"program": "spl-token", "programId": labels.TOKEN_PROGRAM,
                    "parsed": {"type": "transferChecked",
                               "info": {"source": tas[0], "destination": ta, "mint": mint,
                                        "authority": src_owner,
                                        "tokenAmount": {"uiAmountString": str(amount)}}}})
    for s in signers:
        keys.append({"pubkey": s, "signer": True})
    return {"blockTime": t, "transaction": {"message": {"accountKeys": keys, "instructions": ixs}},
            "meta": {"err": None, "innerInstructions": [], "preTokenBalances": [], "postTokenBalances": post,
                     "logMessages": []}}


class FakeClient:
    def __init__(self, sigs, txs, accounts=None, fail=False):
        self.sigs = sigs
        self.txs = txs
        self.accts = accounts or {}
        self.calls = 0
        self.retries = 0
        self.max_calls = 90
        self.deadline = 45
        self.fail = fail

    def budget_ok(self):
        return True

    def time_left(self):
        return 40

    def signatures(self, address, limit=100, before=None):
        self.calls += 1
        if self.fail:
            raise RpcReadError("HTTP 503")
        if before:
            return []
        return self.sigs[:limit]

    def transaction(self, signature):
        self.calls += 1
        return self.txs.get(signature)

    def accounts(self, addresses):
        self.calls += 1
        return [self.accts.get(a, {"owner": labels.SYSTEM_PROGRAM, "executable": False}) for a in addresses]


class TestRegistry(unittest.TestCase):
    def setUp(self):
        self.reg = registry.load_registry()

    def test_every_wallet_has_source_and_valid_address(self):
        ws = self.reg["wallets"]
        self.assertEqual(len(ws), 301)
        for e in ws:
            self.assertTrue(e["sources"], e)
            self.assertTrue(is_solana_address(e["wallet"]), e["wallet"])
            self.assertTrue(e["case_source"]["url"].startswith("https://dethective.com/tailers/"))

    def test_handle_lookup(self):
        self.assertEqual(registry.find_by_handle(self.reg, "@GAKE")[0]["wallet"], CALLER)
        self.assertEqual(registry.find_by_handle(self.reg, "nobody_here_xyz"), [])

    def test_shared_wallet_two_handles(self):
        a = registry.find_by_handle(self.reg, "JeanPhill")
        b = registry.find_by_handle(self.reg, "JeanPhilDev")
        self.assertEqual(a[0]["wallet"], b[0]["wallet"])


class TestInputs(unittest.TestCase):
    def test_secret_refused(self):
        self.assertEqual(inputs.parse_input(SEED)["kind"], "secret")
        res = check.run(SEED, client=FakeClient([], {}))
        self.assertFalse(res["ok"])
        self.assertIn("STOP", res["message"])
        self.assertNotIn("abandon", json.dumps(res))

    def test_handle_wallet_links(self):
        self.assertEqual(inputs.parse_input("gake"), {"kind": "handle", "value": "gake"})
        self.assertEqual(inputs.parse_input(CALLER)["value"], CALLER)
        self.assertEqual(inputs.parse_input("https://solscan.io/account/" + CALLER)["value"], CALLER)
        self.assertEqual(inputs.parse_input("https://x.com/Ga__ke")["value"], "Ga__ke")
        self.assertEqual(inputs.parse_input("")["kind"], "empty")

    def test_unknown_handle(self):
        res = check.run("orangie", client=FakeClient([], {}))
        self.assertEqual(res["kind"], "unknown_handle")


class TestLinks(unittest.TestCase):
    def run_find(self, sigs, txs, accounts=None):
        return analyze.find_links(CALLER, FakeClient(sigs, txs, accounts), exchanges={BINANCE: "Binance"})

    def test_direct_sol_out_is_lead_with_tx(self):
        s = [sig(1)]
        txs = {s[0]["signature"]: sol_tx(CALLER, SIDE, 2_000_000_000, [CALLER])}
        r = self.run_find(s, txs)
        self.assertEqual(len(r["leads"]), 1)
        lead = r["leads"][0]
        self.assertEqual(lead["wallet"], SIDE)
        self.assertEqual(lead["strength"], "lead")
        self.assertIn("not proof of ownership", lead["label"])
        self.assertEqual(lead["transfers"][0]["signature"], s[0]["signature"])

    def test_both_ways_is_stronger(self):
        s = [sig(1), sig(2)]
        txs = {s[0]["signature"]: sol_tx(CALLER, SIDE, 2_000_000_000, [CALLER]),
               s[1]["signature"]: token_tx(SIDE, [CALLER], 50, [SIDE])}
        r = self.run_find(s, txs)
        self.assertEqual(r["leads"][0]["strength"], "stronger lead")

    def test_unsigned_incoming_is_weak(self):
        s = [sig(1)]
        txs = {s[0]["signature"]: sol_tx(OTHER, CALLER, 1_000_000_000, [OTHER])}
        r = self.run_find(s, txs)
        self.assertEqual(r["leads"][0]["strength"], "weak lead")

    def test_swap_skipped(self):
        s = [sig(1)]
        txs = {s[0]["signature"]: sol_tx(CALLER, SIDE, 2_000_000_000, [CALLER],
                                        extra_programs=["JUP6LkbZbjS1jKKwapdHNy74zcZ3tLUZoi5QNyVTaV4"])}
        r = self.run_find(s, txs)
        self.assertEqual(r["leads"], [])
        self.assertEqual(r["stats"]["swap_skipped"], 1)

    def test_unknown_program_skipped(self):
        s = [sig(1)]
        txs = {s[0]["signature"]: sol_tx(CALLER, SIDE, 2_000_000_000, [CALLER],
                                        extra_programs=["BGUMAp9Gq7iTEuizy4pqaxsTyUCBK68MDfK752saRPUY"])}
        r = self.run_find(s, txs)
        self.assertEqual(r["leads"], [])
        self.assertEqual(r["stats"]["other_program_skipped"], 1)

    def test_exchange_and_program_owned_filtered(self):
        s = [sig(1), sig(2)]
        txs = {s[0]["signature"]: sol_tx(CALLER, BINANCE, 2_000_000_000, [CALLER]),
               s[1]["signature"]: sol_tx(CALLER, POOL, 2_000_000_000, [CALLER])}
        r = self.run_find(s, txs, accounts={POOL: {"owner": "675kPX9MHTjS2zt1qfr1NYHuzeLXfQM9H24wFSUt1Mp8",
                                                    "executable": False}})
        self.assertEqual(r["leads"], [])
        exc = r["stats"]["excluded_counterparties"]
        self.assertEqual(exc.get("exchange: Binance"), 1)
        self.assertEqual(exc.get("program-owned account"), 1)

    def test_dust_skipped(self):
        s = [sig(1)]
        txs = {s[0]["signature"]: sol_tx(OTHER, CALLER, 1000, [OTHER])}
        r = self.run_find(s, txs)
        self.assertEqual(r["leads"], [])
        self.assertEqual(r["stats"]["dust_skipped"], 1)

    def test_mass_distribution_skipped(self):
        s = [sig(1)]
        dsts = [CALLER, OTHER, SIDE, POOL, BINANCE, "22WB9J89N8GQdcKJg5eXJxxy3sJRkD44pWroZ98GsmPe"]
        txs = {s[0]["signature"]: token_tx(OTHER, dsts, 100, [OTHER], mint="5Bca3oUBDCawrf5WCShW25d2jLJ6hVLXXTn9kpLspump")}
        r = self.run_find(s, txs)
        self.assertEqual(r["leads"], [])
        self.assertGreaterEqual(r["stats"]["mass_distribution_skipped"], 1)

    def test_failed_txs_skipped(self):
        s = [sig(1, err={"InstructionError": [0, 1]})]
        r = self.run_find(s, {})
        self.assertEqual(r["stats"]["failed_skipped"], 1)

    def test_render_never_claims_ownership(self):
        s = [sig(1)]
        txs = {s[0]["signature"]: sol_tx(CALLER, SIDE, 2_000_000_000, [CALLER])}
        found = self.run_find(s, txs)
        res = {"ok": True, "results": [{"wallet": CALLER, "entry": registry.find_by_wallet(registry.load_registry(), CALLER),
                                        "leads": found["leads"], "stats": found["stats"]}]}
        text = render.render(res)
        self.assertIn("not proof of ownership", text)
        self.assertIn(s[0]["signature"], text)
        self.assertNotIn("owned by", text.lower())
        self.assertNotIn("@", text)

    def test_rpc_failure_reported(self):
        res = check.run("gake", client=FakeClient([], {}, fail=True))
        self.assertIn("error", res["results"][0])


class TestNet(unittest.TestCase):
    def test_only_read_methods(self):
        c = RpcClient(transport=lambda *a: {"result": []})
        with self.assertRaises(RpcReadError):
            c.rpc("sendTransaction", [])

    def test_backoff_on_429_then_success(self):
        calls = {"n": 0}
        sleeps = []

        def transport(url, payload, timeout):
            calls["n"] += 1
            if calls["n"] == 1:
                e = RpcReadError("HTTP 429")
                e.status = 429
                raise e
            return {"result": [{"signature": "x"}]}
        c = RpcClient(transport=transport, sleep=sleeps.append)
        self.assertEqual(c.signatures("abc"), [{"signature": "x"}])
        self.assertEqual(sleeps, [0.5])

    def test_call_cap(self):
        c = RpcClient(transport=lambda *a: {"result": []}, max_calls=0)
        with self.assertRaises(BudgetExceeded):
            c.signatures("abc")

    def test_empty_first_page_rechecked_on_other_host(self):
        def transport(url, payload, timeout):
            if "publicnode" in url:
                return {"result": []}
            return {"result": [{"signature": "y", "err": None}]}
        c = RpcClient(transport=transport)
        self.assertEqual(c.signatures("abc")[0]["signature"], "y")
        self.assertIn("solana-rpc.publicnode.com", c.pruned)

    def test_version_1_supported(self):
        seen = {}

        def transport(url, payload, timeout):
            seen["v"] = payload["params"][1]["maxSupportedTransactionVersion"]
            return {"result": {"ok": 1}}
        c = RpcClient(transport=transport)
        c.transaction("sig")
        self.assertEqual(seen["v"], 1)


class TestIncompleteData(unittest.TestCase):
    def test_short_pruned_history_is_merged(self):
        recent = {"signature": "recent", "slot": 30, "err": None}
        middle = {"signature": "middle", "slot": 20, "err": None}
        old = {"signature": "old", "slot": 10, "err": None}

        def transport(url, payload, timeout):
            if "publicnode" in url:
                return {"result": [recent]}
            if "pocket" in url:
                return {"result": [recent, middle, old]}
            return {"result": [recent, middle]}

        c = RpcClient(transport=transport, sleep=lambda _: None)
        self.assertEqual(c.signatures("abc", limit=1000), [recent, middle, old])
        self.assertIn("solana-rpc.publicnode.com", c.pruned)
        self.assertEqual(c.order()[0], "solana.api.pocket.network")

    def test_failed_history_crosscheck_marks_partial(self):
        def transport(url, payload, timeout):
            if "publicnode" in url:
                return {"result": []} if payload["method"] != "getSignaturesForAddress" else {
                    "result": [dict(sig(1), slot=10)]}
            e = RpcReadError("HTTP 429")
            e.status = 429
            raise e

        sleeps = []
        c = RpcClient(transport=transport, sleep=sleeps.append)
        # Transactions are unavailable, but a complete lookup still reports the missing history.
        r = analyze.find_links(CALLER, c, exchanges={})
        self.assertTrue(r["stats"]["partial"])
        self.assertIn("transaction history", r["stats"]["partial_reason"])
        self.assertTrue(sleeps)

    def test_batch_rate_limit_backs_off(self):
        s = [sig(1)["signature"], sig(2)["signature"]]

        def transport(url, payload, timeout):
            if isinstance(payload, list):
                e = RpcReadError("HTTP 429")
                e.status = 429
                raise e
            return {"result": sol_tx(CALLER, SIDE, 2_000_000_000, [CALLER])}

        sleeps = []
        c = RpcClient(transport=transport, sleep=sleeps.append)
        self.assertEqual(len(c.transactions(s)), 2)
        self.assertEqual(sleeps, [0.5])

    def test_unchecked_counterparty_is_not_reported(self):
        s = [sig(1)]
        txs = {s[0]["signature"]: sol_tx(CALLER, SIDE, 2_000_000_000, [CALLER])}
        for fail in (False, True):
            c = FakeClient(s, txs)

            def accounts(addresses, fail=fail):
                if fail:
                    raise RpcReadError("HTTP 503")
                return []
            c.accounts = accounts
            r = analyze.find_links(CALLER, c, exchanges={})
            self.assertEqual(r["leads"], [])
            self.assertTrue(r["stats"]["partial"])
            self.assertEqual(r["stats"]["unchecked_counterparties"], 1)

    def test_unavailable_transaction_marks_partial(self):
        r = analyze.find_links(CALLER, FakeClient([sig(1)], {}), exchanges={})
        self.assertEqual(r["stats"]["unavailable_transactions"], 1)
        self.assertTrue(r["stats"]["partial"])

    def test_multiple_wallets_share_one_budget(self):
        from unittest.mock import patch
        from kolside import deep
        reg = {"wallets": [
            {"wallet": CALLER, "handles": ["same"], "x_handles": [], "sources": [{"file": "x"}]},
            {"wallet": SIDE, "handles": ["same"], "x_handles": [], "sources": [{"file": "x"}]},
        ]}
        c = deep.DeepRPC(transport=lambda *args: {"result": []})
        with patch("kolside.check._new_client", return_value=c) as factory:
            r = check.run("same", reg=reg, use_cache=False)
        self.assertEqual(len(r["results"]), 2)
        self.assertEqual(factory.call_count, 1)


if __name__ == "__main__":
    unittest.main()
