#!/usr/bin/env python3
"""Kepler #2 market-tools review fixes. Offline."""
import os, sys, time, unittest
from datetime import datetime, timezone
os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.chdir(HERE)

import tvl_trend_tg as T
import mining_pools_tg as M
import btc_mempool_tg as B
import chain_tvl_tg as C
import stable_chains_tg as S
import free_tools_menu as FM


class MarketFixes(unittest.TestCase):
    def test_tvl_dates_are_utc(self):
        ts = int(datetime(2026, 12, 30, tzinfo=timezone.utc).timestamp())
        self.assertEqual(T._day(ts), "30 Dec 2026 UTC")

    def test_tvl_week_gap_is_unknown(self):
        ts = int(datetime(2026, 12, 30, tzinfo=timezone.utc).timestamp())
        rows = [{"date": ts - (9 - i) * 86400, "tvl": 100 + i} for i in range(10)]
        self.assertIsNotNone(T.parse_trend(rows, now=ts + 3600)["change"])
        gap = [r for i, r in enumerate(rows) if i != 2]
        parsed = T.parse_trend(gap, now=ts + 3600)
        self.assertIsNone(parsed["change"])
        self.assertIn("unknown", T.render(parsed))

    def test_unknown_pool_not_counted(self):
        a = M.parse_pools({"blockCount": 1000, "pools": [
            {"name": "Foundry", "blockCount": 400},
            {"name": "Antpool", "blockCount": 300},
            {"name": "ViaBTC", "blockCount": 200},
            {"name": "Unknown", "blockCount": 100},
        ]})
        text = M.render(a)
        self.assertIn("Mining pools that found blocks: 3", text)
        self.assertIn("Unidentified blocks: 100", text)
        self.assertIn("Top 3 pools together: 90.0%", text)

    def test_retrieved_time(self):
        for mod in (M, B, C, S):
            mod._cache["u"] = (time.time(), {}, 600)
            line = mod._retrieved_line()
            self.assertTrue(line.startswith("Retrieved: "), line)
            self.assertTrue(line.endswith(" PT"), line)

    def test_chain_keeps_unusual_name_and_reports_skips(self):
        b = C.parse_chains([
            {"name": "Ethereum", "tvl": 10},
            {"name": "Solana", "tvl": 8},
            {"name": "Base", "tvl": 6},
            {"name": "Café:chain", "tvl": 4},
            {"name": "Bad", "tvl": "x"},
        ])
        self.assertEqual(b["skipped"], 1)
        self.assertTrue(any("Caf" in n for n, _ in b["rows"]))
        self.assertIn("excludes 1 entry", C.render(b))

    def test_stable_distinguishes_non_dollar(self):
        c = S.parse_chains([
            {"name": "Ethereum", "totalCirculatingUSD": {"peggedUSD": 10}},
            {"name": "Solana", "totalCirculatingUSD": {"peggedUSD": 8}},
            {"name": "Base", "totalCirculatingUSD": {"peggedUSD": 6}},
            {"name": "Euro", "totalCirculatingUSD": {"peggedEUR": 3}},
            {"name": "Broken", "totalCirculatingUSD": {"peggedUSD": "x"}},
            {"name": "Zürich", "totalCirculatingUSD": {"peggedUSD": 2}},
        ])
        self.assertEqual(c["skipped"], 1)
        self.assertTrue(any(n == "Zürich" for n, _ in c["rows"]))
        self.assertFalse(any(n == "Euro" for n, _ in c["rows"]))

    def test_categories(self):
        trade = [x for x in FM.CATEGORIES if x[0] == "trade"][0][2]
        for key in ("zecflows", "miningpools", "btcmempool", "chaintvl", "stablechains", "tvltrend"):
            self.assertIn(key, trade)

    def test_modes_admins(self):
        for mod in (T, M, B, C, S):
            self.assertIn(mod.mode(), ("admins", "public"), mod.__name__)


if __name__ == "__main__":
    unittest.main(verbosity=2)
