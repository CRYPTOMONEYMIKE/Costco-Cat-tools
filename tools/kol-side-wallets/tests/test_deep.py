#!/usr/bin/env python3
"""Offline tests for the deeper cached scan."""
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from kolside import check, deep, labels, render  # noqa: E402
from kolside.net import RpcReadError  # noqa: E402
from test_kol_side_wallets import BINANCE, CALLER, OTHER, POOL, SIDE, sig, sol_tx, token_tx  # noqa: E402


class Transport:
    def __init__(self, transactions, older=None):
        self.txs = dict(transactions)
        self.sigs = []
        for i, s in enumerate(transactions):
            self.sigs.append({"signature": s, "err": None, "slot": 10000 - i,
                              "blockTime": 1798500000 - i})
        self.calls = []
        self.lock = threading.Lock()
        self.rate_limit_once = False
        self.block = None

    def __call__(self, url, payload, timeout):
        with self.lock:
            self.calls.append((url, payload["method"], payload["params"]))
            if self.rate_limit_once and payload["method"] == "getTransaction":
                self.rate_limit_once = False
                e = RpcReadError("HTTP 429")
                e.status = 429
                raise e
        method, params = payload["method"], payload["params"]
        if method == "getSignaturesForAddress":
            opts = params[1]
            start = 0
            if opts.get("before"):
                start = next(i + 1 for i, s in enumerate(self.sigs) if s["signature"] == opts["before"])
            return {"result": self.sigs[start:start + opts["limit"]]}
        if method == "getTransaction":
            if self.block is not None:
                self.block.wait(5)
            return {"result": self.txs.get(params[0])}
        if method == "getMultipleAccounts":
            return {"result": {"value": [
                {"owner": "675kPX9MM", "executable": False} if a == POOL
                else {"owner": labels.SYSTEM_PROGRAM, "executable": False}
                for a in params[0]]}}
        raise AssertionError("unexpected method " + method)

    def fetched(self):
        return [p[0] for _, m, p in self.calls if m == "getTransaction"]


def name(i):
    return sig(i)["signature"]


def swap():
    return sol_tx(CALLER, OTHER, 2_000_000_000, [CALLER],
                  extra_programs=["JUP6LkbZbjS1jKKwapdHNy74zcZ3tLUZoi5QNyVTaV4"])


class DeepTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cache = deep.Cache(self.tmp.name)

    def scan(self, t, **kw):
        c = deep.DeepRPC(transport=t, deadline=kw.pop("deadline", 5))
        return deep.find_links(CALLER, c, cache=self.cache, exchanges={BINANCE: "Binance"}, **kw)

    def test_reads_past_sixty_and_reuses_cache(self):
        txs = {name(i): swap() for i in range(80)}
        txs[name(80)] = sol_tx(CALLER, SIDE, 2_000_000_000, [CALLER])
        t = Transport(txs)
        first = self.scan(t)
        self.assertEqual(first["stats"]["transactions_read"], 81)
        self.assertEqual([l["wallet"] for l in first["leads"]], [SIDE])

        t2 = Transport(txs)
        second = self.scan(t2)
        self.assertEqual(t2.fetched(), [])
        self.assertEqual(second["stats"]["cached_transactions"], 81)
        self.assertEqual(second["leads"], first["leads"])

        # A pruned node no longer returns the history; cached evidence remains.
        t3 = Transport({})
        third = self.scan(t3)
        self.assertEqual([l["wallet"] for l in third["leads"]], [SIDE])

    def test_repeat_lookup_continues_further_back_and_fetches_new(self):
        txs = {name(i): swap() for i in range(1, 11)}
        self.scan(Transport(txs), max_transactions=5)
        new = {name(0): sol_tx(CALLER, SIDE, 2_000_000_000, [CALLER])}
        new.update(txs)
        t = Transport(new)
        r = self.scan(t, max_transactions=6)
        self.assertEqual(len(t.fetched()), 6)
        self.assertIn(name(0), t.fetched())
        self.assertEqual(r["stats"]["transactions_read"], 11)
        self.assertEqual(len(r["leads"]), 1)

    def test_pending_signatures_survive_pruned_repeat(self):
        txs = {name(i): swap() for i in range(4)}
        txs[name(4)] = sol_tx(CALLER, SIDE, 2_000_000_000, [CALLER])
        self.scan(Transport(txs), max_transactions=1)
        self.assertEqual(len(self.cache.load_pending(CALLER)), 4)
        pruned = Transport(txs)
        pruned.sigs = []
        r = self.scan(pruned, max_transactions=4)
        self.assertEqual([l["wallet"] for l in r["leads"]], [SIDE])
        self.assertEqual(self.cache.load_pending(CALLER), [])

    def test_selection_samples_older_history(self):
        selected = deep.select_transactions(list(range(1000)), 300)
        self.assertEqual(len(selected), 300)
        self.assertEqual(len(set(selected)), 300)
        self.assertTrue(set(range(60)).issubset(selected))
        self.assertGreater(max(selected), 900)

    def test_unsolicited_tokens_hidden_and_optional(self):
        txs = {
            name(1): token_tx(OTHER, [CALLER], 100, [OTHER]),
            name(2): sol_tx(CALLER, SIDE, 2_000_000_000, [CALLER]),
            name(3): token_tx(SIDE, [CALLER], 50, [SIDE]),
            name(4): sol_tx(CALLER, BINANCE, 2_000_000_000, [CALLER]),
            name(5): sol_tx(CALLER, POOL, 2_000_000_000, [CALLER]),
        }
        r = self.scan(Transport(txs))
        self.assertEqual([l["wallet"] for l in r["leads"]], [SIDE])
        self.assertEqual(r["leads"][0]["strength"], "stronger lead")
        self.assertEqual(r["stats"]["hidden_unsolicited_transfers"], 1)
        self.assertEqual(r["hidden_unsolicited"][0]["wallet"], OTHER)
        text = render.render({"ok": True, "results": [{"wallet": CALLER, **r}]})
        self.assertIn("Hidden: 1 incoming token transfer", text)
        self.assertIn("not proof of ownership", text)

        shown = self.scan(Transport(txs), show_spam=True)
        self.assertEqual([l["wallet"] for l in shown["leads"]], [SIDE, OTHER])
        self.assertEqual(shown["leads"][-1]["strength"], "possible spam")
        self.assertEqual(shown["stats"]["hidden_unsolicited_transfers"], 0)

    def test_rate_limit_switches_host(self):
        t = Transport({name(1): sol_tx(CALLER, SIDE, 2_000_000_000, [CALLER])})
        t.rate_limit_once = True
        r = self.scan(t)
        self.assertEqual(len(r["leads"]), 1)
        self.assertEqual(r["stats"]["rpc_retries"], 1)
        hosts = [u for u, m, _ in t.calls if m == "getTransaction"]
        self.assertEqual(len(hosts), 2)
        self.assertNotEqual(hosts[0], hosts[1])

    def test_hard_deadline_returns_cached_data(self):
        initial = {name(1): sol_tx(CALLER, SIDE, 2_000_000_000, [CALLER])}
        self.scan(Transport(initial))
        txs = {name(0): swap()}
        txs.update(initial)
        t = Transport(txs)
        block = threading.Event()

        def hung(url, payload, timeout):
            block.wait(5)
            return t(url, payload, timeout)

        c = deep.DeepRPC(transport=hung, deadline=1.0)
        start = time.monotonic()
        try:
            r = check.run(CALLER, client=c, reg={"wallets": []}, cache_dir=self.tmp.name)
        finally:
            elapsed = time.monotonic() - start
            block.set()
        self.assertLess(elapsed, 1.8)
        self.assertTrue(c.cancelled.is_set())
        stats = r["results"][0]["stats"]
        self.assertTrue(stats["partial"])
        self.assertEqual(stats["cached_transactions"], 1)

    def test_corrupt_cache_and_read_only_methods(self):
        path = Path(self.tmp.name) / (CALLER + ".json")
        path.write_text("not json")
        self.assertEqual(self.cache.load(CALLER), {})
        path.write_text(json.dumps({"version": 1, "wallet": CALLER,
                                    "entries": {name(1): {"transfers": [{"bad": 1}], "skip": None}}}))
        self.assertEqual(self.cache.load(CALLER), {})
        t = Transport({name(1): swap()})
        self.scan(t)
        self.assertTrue(all(m in {"getSignaturesForAddress", "getTransaction", "getMultipleAccounts"}
                            for _, m, _ in t.calls))
        with self.assertRaises(RpcReadError):
            deep.DeepRPC(transport=t).on("solana-rpc.publicnode.com", "sendTransaction", [])

    def test_call_cap(self):
        t = Transport({name(i): swap() for i in range(40)})
        c = deep.DeepRPC(transport=t, deadline=5, max_calls=20)
        r = deep.find_links(CALLER, c, cache=self.cache, exchanges={})
        self.assertLessEqual(c.calls, 20)
        self.assertTrue(r["stats"]["partial"])


if __name__ == "__main__":
    unittest.main()
