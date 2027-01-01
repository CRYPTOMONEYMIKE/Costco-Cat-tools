#!/usr/bin/env python3
"""Regression tests for the v2 review findings."""
import datetime
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from kolside import check, deep, inputs, render  # noqa: E402
from kolside.net import RpcReadError  # noqa: E402
from test_deep import Transport, name, swap  # noqa: E402
from test_kol_side_wallets import CALLER, SIDE, sol_tx  # noqa: E402


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cache = deep.Cache(self.tmp.name)

    def scan(self, t, **kw):
        return deep.find_links(CALLER, deep.DeepRPC(transport=t, deadline=kw.pop("deadline", 20)),
                               cache=self.cache, exchanges={}, **kw)

    def test_one_failed_crosscheck_does_not_make_history_partial(self):
        t = Transport({name(1): sol_tx(CALLER, SIDE, 2_000_000_000, [CALLER]),
                       name(2): swap()})

        def flaky(url, payload, timeout):
            if payload["method"] == "getSignaturesForAddress":
                if "mainnet-beta" in url:
                    raise RpcReadError("request failed (TimeoutError)")
                if "pocket" in url:
                    return {"result": t.sigs[:1]}
            return t(url, payload, timeout)

        r = self.scan(flaky)
        self.assertFalse(r["stats"]["partial"])
        self.assertTrue(r["stats"]["history_exhausted"])
        self.assertEqual(len(r["leads"]), 1)

    def test_empty_unconfirmed_history_remains_partial(self):
        def flaky(url, payload, timeout):
            if "mainnet-beta" in url:
                raise RpcReadError("HTTP 503")
            return {"result": []}
        r = self.scan(flaky)
        self.assertTrue(r["stats"]["partial"])

    def test_3000_transaction_wallet_is_not_refetched(self):
        tx = swap()
        t = Transport({name(i): tx for i in range(3000)})
        fetched = []
        # 3,000 transactions take ten lookups at the normal limit; use larger limits to model
        # the reviewer scenario, then finish any remainder and verify zero refetches.
        for _ in range(5):
            t.calls.clear()
            r = self.scan(t, max_transactions=600)
            fetched.append(len(t.fetched()))
        self.assertEqual(fetched, [600, 600, 600, 600, 600])
        self.assertEqual(len(self.cache.load(CALLER)), 3000)
        t.calls.clear()
        r = self.scan(t)
        self.assertEqual(t.fetched(), [])
        self.assertEqual(r["stats"]["cached_transactions"], 3000)
        self.assertEqual(r["stats"]["swap_skipped"], 3000)

    def test_3000_with_empty_final_page_exhausts_history(self):
        tx = swap()
        t = Transport({name(i): tx for i in range(2999)})
        for _ in range(5):
            r = self.scan(t, max_transactions=600)
        self.assertTrue(r["stats"]["history_exhausted"])
        self.assertFalse(r["stats"]["partial"])

    def test_timezone_is_fixed_pacific(self):
        winter = int(datetime.datetime(2026, 12, 29, 18, 47, tzinfo=datetime.timezone.utc).timestamp())
        summer = int(datetime.datetime(2026, 7, 1, 18, 47, tzinfo=datetime.timezone.utc).timestamp())
        old = os.environ.get("TZ")
        try:
            for zone in ("UTC", "Asia/Tokyo"):
                os.environ["TZ"] = zone
                time.tzset()
                self.assertEqual(render.PACIFIC.key, "America/Vancouver")
                self.assertEqual(render.when(winter), "Dec 29 2026 11:47 AM PT")
                self.assertEqual(render.when(summer), "Jul 01 2026 11:47 AM PT")
        finally:
            if old is None:
                os.environ.pop("TZ", None)
            else:
                os.environ["TZ"] = old
            time.tzset()

    def big_result(self):
        tr = {"signature": "5" * 88, "block_time": 1798500000, "direction": "out",
              "asset": "SOL", "amount": 2, "kind": "SOL", "wallet_signed": True}
        lead = {"wallet": SIDE, "strength": "lead", "label": "Evidence-based lead, not proof of ownership",
                "why": "direct transfer signed by the caller wallet", "in": 0, "out": 5,
                "transfers": [dict(tr) for _ in range(5)], "transfers_total": 5, "account_checked": True}
        stats = {"mode": "deep", "transactions_read": 300, "signatures_seen": 1000,
                 "hidden_unsolicited_transfers": 3, "hidden_unsolicited_wallets": 2,
                 "partial": True, "partial_reason": "time limit reached"}
        r = {"wallet": CALLER, "entry": {"handles": ["caller_name"], "sources": [{"file": "snapshot.json"}]},
             "leads": [dict(lead) for _ in range(15)], "stats": stats}
        return {"ok": True, "results": [r]}

    def test_telegram_reply_is_capped_and_keeps_disclaimer(self):
        res = self.big_result()
        cli = render.render(res)
        self.assertGreater(render.utf16_len(cli), 4096)
        text = render.render_telegram(res)
        self.assertLessEqual(render.utf16_len(text), 4000)
        self.assertIn(render.DISCLAIMER, text)
        self.assertIn("https://solscan.io/tx/" + "5" * 88, text)
        self.assertIn("Show hidden tokens", text)
        self.assertNotIn("--show-spam", text)
        self.assertIn("Partial result", text)

        res["results"] = res["results"] * 3
        res["results"][0]["entry"]["handles"] = ["😀" * 5000]
        text = render.render_telegram(res)
        self.assertLessEqual(render.utf16_len(text), 4000)
        self.assertIn(render.DISCLAIMER, text)

        err = render.render_telegram({"ok": False, "message": "x" * 9000})
        self.assertLessEqual(render.utf16_len(err), 4000)
        self.assertIn(render.DISCLAIMER, err)

    def test_sol_mass_payout_filtered(self):
        recipients = ["Recipient%02d" % i for i in range(5)]
        tx = sol_tx(CALLER, recipients[0], 1_000_000_000, [CALLER])
        ixs = tx["transaction"]["message"]["instructions"]
        for dst in recipients[1:]:
            ixs.append(sol_tx(CALLER, dst, 1_000_000_000, [CALLER])["transaction"]["message"]["instructions"][0])
        r = self.scan(Transport({name(1): tx}))
        self.assertEqual(r["leads"], [])
        self.assertEqual(r["stats"]["mass_distribution_skipped"], 5)

    def test_old_cached_sol_entries_are_rechecked(self):
        tx = sol_tx(CALLER, SIDE, 2_000_000_000, [CALLER])
        t = Transport({name(1): tx, name(2): swap()})
        self.scan(t)
        p = Path(self.tmp.name) / (CALLER + ".json")
        d = json.loads(p.read_text())
        d.pop("sol_mass_filter")
        p.write_text(json.dumps(d))
        self.assertEqual(list(self.cache.load(CALLER)), [name(2)])
        self.assertEqual([x["signature"] for x in self.cache.load_pending(CALLER)], [name(1)])
        t.calls.clear()
        r = self.scan(t)
        self.assertEqual(t.fetched(), [name(1)])
        self.assertEqual(len(r["leads"]), 1)

    def test_dethective_links_validate_handle(self):
        self.assertEqual(inputs.parse_input("https://dethective.com/tailers/gake"),
                         {"kind": "handle", "value": "gake"})
        for bad in ("..%2F..%2Fetc", "%40%40", "a%20b"):
            self.assertEqual(inputs.parse_input("https://dethective.com/tailers/" + bad), {"kind": "invalid"})

    def test_timeout_without_progress_does_not_fail(self):
        c = deep.DeepRPC(transport=lambda *a: {"result": []})
        with patch.object(deep, "find_links", side_effect=RpcReadError("unavailable")):
            r = check.run(CALLER, client=c, reg={"wallets": []}, cache_dir=self.tmp.name)
        self.assertIn("error", r["results"][0])


if __name__ == "__main__":
    unittest.main()
