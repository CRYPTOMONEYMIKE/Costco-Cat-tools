"""Offline tests for crash_recheck.py (Dec 1 rule H). No network."""
import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import crash_recheck as CR

TZ = ZoneInfo("America/Dawson_Creek")
MINT = "9MXb2p3FwokbSNnugEZniB6E6ggqmvrQDCNdyWBBpump"
POOL = "FFVM9SGRY6pQ7mvgws9LiWercHA1sKzD5nSa4VZGHGqt"
SUPPLY = 1_000_000_000
T_HIGH = datetime(2026, 12, 1, 3, 45, tzinfo=TZ).timestamp()
T_NOW = datetime(2026, 12, 1, 11, 0, tzinfo=TZ).timestamp()


def write_run(root, day, stamp, *, mints, highs=None):
    d = Path(root) / day / stamp
    (d / "x_scan").mkdir(parents=True)
    summary = {"mints": mints, "generated_pt": "test"}
    (d / "x_scan" / "summary.json").write_text(json.dumps(summary))
    if highs is not None:
        (d / "gt_highs.json").write_text(json.dumps(highs))
    return d


def dx_payload(mint, fdv, price, pool=POOL, symbol="MUUNGKEY"):
    return [{
        "chainId": "solana",
        "baseToken": {"address": mint, "symbol": symbol},
        "pairAddress": pool,
        "priceUsd": str(price),
        "fdv": fdv,
        "liquidity": {"usd": 2000},
    }]


def gt_payload(candles):
    return {"data": {"attributes": {"ohlcv_list": candles}}}


class LatestRunDirTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_latest_and_before(self):
        a = write_run(self.root, "2026-12-01", "022733-0700",
                      mints=[{"mint": "AAA", "distinct_promoting_accounts": 12, "tickers": ["A"]}])
        b = write_run(self.root, "2026-12-01", "082818-0700",
                      mints=[{"mint": "BBB", "distinct_promoting_accounts": 11, "tickers": ["B"]}])
        self.assertEqual(CR.latest_run_dir(self.root), b)
        self.assertEqual(CR.latest_run_dir(self.root, before=b), a)
        cut = datetime(2026, 12, 1, 8, 0, tzinfo=TZ)
        self.assertEqual(CR.latest_run_dir(self.root, before=cut), a)
        self.assertEqual(CR.latest_run_dir(self.root, before=str(b)), a)


class HeavyAndRowTests(unittest.TestCase):
    def test_heavily_promoted_threshold_and_early_leads(self):
        rows = [
            {"mint": "A", "ticker": "AA", "promoter_count": 10},
            {"mint": "B", "ticker": "BB", "promoter_count": 9},
            {"mint": "C", "ticker": "CC", "promoter_count": 2},
        ]
        early = {"B": 15, "D": 12}
        got = CR.heavily_promoted(rows, early)
        mints = [r["mint"] for r in got]
        self.assertIn("A", mints)
        self.assertIn("B", mints)
        self.assertIn("D", mints)
        self.assertNotIn("C", mints)
        self.assertEqual(next(r for r in got if r["mint"] == "B")["promoter_count"], 15)
        # Early-lead-only mint should inherit first/last post times for promo_crash schedules.
        got2 = CR.heavily_promoted(
            rows, early,
            early_rows={"D": {"ticker": "DD", "first_post_pt": "Dec 1 2:27 AM PT",
                              "last_post_pt": "Dec 1 3:10 AM PT"}},
        )
        d = next(r for r in got2 if r["mint"] == "D")
        self.assertEqual(d["ticker"], "DD")
        self.assertEqual(d["first_pt"], "Dec 1 2:27 AM PT")
        self.assertEqual(d["last_pt"], "Dec 1 3:10 AM PT")

    def test_fdv_stats_crash_and_not(self):
        # high 0.0002285 * 1e9 = 228500; last close 0.000002 * 1e9 = 2000 (~99% drop)
        candles = [
            [T_HIGH, 0.0002, 0.0002285, 0.00019, 0.00022],
            [T_NOW, 0.000003, 0.000003, 0.0000015, 0.000002],
        ]
        s = CR.fdv_stats(candles, SUPPLY)
        self.assertAlmostEqual(s["prev_high_usd"], 228500, delta=1)
        self.assertAlmostEqual(s["current_usd"], 2000, delta=1)
        self.assertTrue(s["crashed_70"])
        self.assertGreater(s["drop_pct"], 99)
        s2 = CR.fdv_stats([[T_HIGH, 1, 1, 0.9, 0.95]], 1000, current_fdv=900)
        self.assertFalse(s2["crashed_70"])
        self.assertAlmostEqual(s2["drop_pct"], 10.0, places=1)
        # An earlier dip must not become the reported low.
        earlier = T_HIGH - 3600
        s3 = CR.fdv_stats([
            [earlier, 0.0001, 0.0001, 0.00001, 0.0001],  # low before the high
            [T_HIGH, 0.0002, 0.0002285, 0.00019, 0.00022],
            [T_NOW, 0.000003, 0.000003, 0.000002, 0.000002],
        ], SUPPLY)
        self.assertAlmostEqual(s3["prev_high_usd"], 228500, delta=1)
        self.assertAlmostEqual(s3["low_usd"], 2000, delta=1)
        self.assertGreater(s3["low_usd"], 10000 * 0)  # not the pre-high 10k
        self.assertNotAlmostEqual(s3["low_usd"], 10000, delta=1)

    def test_run_dry_appends_nothing_and_builds_row(self):
        tmp = tempfile.TemporaryDirectory()
        root = Path(tmp.name)
        run = write_run(
            root, "2026-12-01", "082818-0700",
            mints=[{
                "mint": MINT, "tickers": ["MUUNGKEY"],
                "distinct_promoting_accounts": 19,
                "distinct_original_accounts": 16,
                "posts": 28, "first_pt": "Dec 1 2:27 AM PT", "last_pt": "Dec 1 8:00 AM PT",
            }, {
                "mint": "LowPromo1111111111111111111111111111111",
                "tickers": ["SKIP"], "distinct_promoting_accounts": 3,
            }],
            highs={MINT: {"fdv_high": 228549.14, "high_time_pt": "3:45 AM",
                          "pool": POOL, "supply": SUPPLY}},
        )
        out = root / "crash_rechecks.jsonl"
        price = 1954 / SUPPLY
        candles = [
            [T_HIGH, 0.0002, 0.000228549, 0.00019, 0.00022],
            [T_NOW, price, price, price * 0.8, price],
        ]
        dx, gt = dx_payload(MINT, 1954, price), gt_payload(candles)

        def fetch(url):
            if "dexscreener" in url:
                return dx
            if "geckoterminal" in url:
                return gt
            raise AssertionError(url)

        rows = CR.run(run, out=out, dry_run=True, now=datetime(2026, 12, 1, 11, 0, tzinfo=TZ),
                      fetch=fetch, sleep=None, early_leads=root / "missing.jsonl")
        self.assertFalse(out.exists())
        self.assertEqual(len(rows), 1)
        r = rows[0]
        self.assertEqual(r["mint"], MINT)
        self.assertEqual(r["ticker"], "MUUNGKEY")
        self.assertEqual(r["promoter_count"], 19)
        self.assertTrue(r["crashed_70"])
        self.assertGreater(r["drop_pct"], 70)
        self.assertIn("DexScreener", " ".join(r["sources"]))
        self.assertIn("GeckoTerminal", " ".join(r["sources"]))
        self.assertTrue(r["checked_at"].endswith("-07:00"))
        self.assertFalse(r["written"])
        # real write
        rows2 = CR.run(run, out=out, dry_run=False, now=datetime(2026, 12, 1, 11, 0, tzinfo=TZ),
                       fetch=fetch, sleep=None, early_leads=root / "missing.jsonl")
        self.assertTrue(out.exists())
        self.assertTrue(rows2[0]["written"])
        saved = CR.load_jsonl(out)
        self.assertEqual(len(saved), 1)
        self.assertTrue(saved[0]["crashed_70"])
        tmp.cleanup()


if __name__ == "__main__":
    unittest.main()
