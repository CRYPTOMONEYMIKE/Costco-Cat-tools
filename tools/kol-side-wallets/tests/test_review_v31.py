#!/usr/bin/env python3
"""Regression tests for confirmed history and Vancouver time."""
import datetime
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from kolside import deep, render  # noqa: E402
from kolside.net import RPC_HOSTS, RpcReadError  # noqa: E402
from test_deep import Transport, name, swap  # noqa: E402
from test_kol_side_wallets import CALLER, SIDE, sol_tx  # noqa: E402

FAIL = object()


class ConfirmationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cache = deep.Cache(self.tmp.name)
        txs = {name(1): sol_tx(CALLER, SIDE, 2_000_000_000, [CALLER])}
        txs.update({name(i): swap() for i in range(2, 46)})
        self.t = Transport(txs)

    def scan(self, histories):
        def transport(url, payload, timeout):
            if payload["method"] == "getSignaturesForAddress":
                for host, history in zip(RPC_HOSTS, histories, strict=True):
                    if url == "https://%s/" % host:
                        if history is FAIL:
                            raise RpcReadError("request failed (TimeoutError)")
                        return {"result": history}
            return self.t(url, payload, timeout)
        client = deep.DeepRPC(transport=transport, deadline=20)
        client._penalize = lambda host, limited: None  # No waiting in offline simulations.
        return deep.find_links(CALLER, client, cache=self.cache, exchanges={})

    def assert_partial(self, r):
        self.assertTrue(r["stats"]["partial"])
        self.assertFalse(r["stats"]["history_exhausted"])
        self.assertIn("could not confirm", r["stats"]["partial_reason"])

    def assert_complete(self, r):
        self.assertFalse(r["stats"]["partial"])
        self.assertTrue(r["stats"]["history_exhausted"])
        self.assertEqual(len(r["leads"]), 1)

    def test_first_fails_second_short_third_fails_is_partial(self):
        r = self.scan([FAIL, self.t.sigs[:2], FAIL])
        self.assert_partial(r)
        self.assertEqual(r["stats"]["signatures_seen"], 2)
        self.assertEqual(len(r["leads"]), 1)
        text = render.render_telegram({"ok": True, "results": [dict(r, wallet=CALLER)]})
        self.assertIn("Partial result", text)

    def test_single_short_history_is_partial_for_every_host(self):
        for i in range(3):
            with self.subTest(host=RPC_HOSTS[i]):
                histories = [FAIL, FAIL, FAIL]
                histories[i] = self.t.sigs[:2]
                self.assert_partial(self.scan(histories))

    def test_confirmed_history_with_one_failed_host_is_complete(self):
        full = self.t.sigs
        for histories in (
            [full, full, FAIL],
            [full, full[:2], FAIL],
            [FAIL, full[:2], full],
            [full[:2], FAIL, full],
        ):
            with self.subTest(sizes=[0 if x is FAIL else len(x) for x in histories]):
                self.assert_complete(self.scan(histories))

    def test_empty_or_disjoint_crosschecks_do_not_confirm_history(self):
        for histories in (
            [self.t.sigs[:2], [], FAIL],
            [self.t.sigs[:2], [], []],
            [self.t.sigs[:2], self.t.sigs[2:4], FAIL],
        ):
            with self.subTest(crosscheck=type(histories[1]).__name__, counts=[0 if h is FAIL else len(h) for h in histories]):
                self.assert_partial(self.scan(histories))

    def test_later_lookup_can_confirm_previous_partial_history(self):
        self.assert_partial(self.scan([FAIL, self.t.sigs[:2], FAIL]))
        r = self.scan([self.t.sigs, self.t.sigs, FAIL])
        self.assert_complete(r)
        self.assertEqual(r["stats"]["signatures_seen"], 45)

    def test_vancouver_time_before_and_after_november_2026(self):
        def stamp(y, m, d):
            return int(datetime.datetime(y, m, d, 18, 47, tzinfo=datetime.timezone.utc).timestamp())
        self.assertEqual(render.when(stamp(2025, 12, 29)), "Dec 29 2025 10:47 AM PT")
        self.assertEqual(render.when(stamp(2026, 12, 29)), "Dec 29 2026 11:47 AM PT")
        self.assertEqual(render.when(stamp(2027, 7, 1)), "Jul 01 2027 11:47 AM PT")
        self.assertEqual(render.when(stamp(2027, 12, 29)), "Dec 29 2027 11:47 AM PT")


if __name__ == "__main__":
    unittest.main()
