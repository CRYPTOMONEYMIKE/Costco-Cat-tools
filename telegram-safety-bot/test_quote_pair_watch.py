"""Offline tests for the private TTWO/DJT quote-pool tracker. No network, no posting."""
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import quote_pair_watch as QPW

PT = ZoneInfo("America/Dawson_Creek")
CHECK_AT = datetime(2026, 11, 18, 20, 22, tzinfo=PT)
TTWO = "TTWofwAge91oFhZs7kpQdyrVRkmevgM88xijGvQFbKo"
DJT = "DJTu7vi8norVzdVAffgvb39VP7wjKeTsgaMBJrzfxvoF"
ADCY = "HPNQF2iC4hgVBQ8UWW6eq8AG46NKaLVaYM3FNsMVNYnF"
POOL = "FRNj1wT3vg1C7etpBv3HoYjtTSCRNqHu4nqL51iaKZYX"
SOL_POOL = "SoL11111111111111111111111111111111111111112"


def dx_pair(quote_mint, quote_symbol, mint=ADCY, symbol="ADCY", pool=POOL, quote_sol=False):
    return {
        "chainId": "solana",
        "dexId": "pumpswap",
        "pairAddress": pool,
        "baseToken": {"address": mint, "name": "AudaCity", "symbol": symbol},
        "quoteToken": {
            "address": quote_mint,
            "name": "quote",
            "symbol": quote_symbol,
        },
        "priceUsd": "0.000004471",
        "fdv": 4324,
        "marketCap": 4324,
        "liquidity": {"usd": 4081.02},
        "volume": {"h24": 182202.93},
    }


class WatchFilterTests(unittest.TestCase):
    def test_watched_by_mint_or_symbol(self):
        self.assertTrue(QPW.is_watched_quote(TTWO, "TTWO"))
        self.assertTrue(QPW.is_watched_quote(DJT, None))
        self.assertTrue(QPW.is_watched_quote(None, "djt"))
        self.assertFalse(QPW.is_watched_quote("So11111111111111111111111111111111111111112", "SOL"))
        self.assertFalse(QPW.is_watched_quote(None, None))

    def test_snapshot_only_for_watched_quotes(self):
        row = QPW.snapshot_from_dex_pair(
            dx_pair(TTWO, "TTWO"), checked_at=CHECK_AT, run_id="r20261118_2015",
        )
        self.assertIsNotNone(row)
        self.assertEqual(row["quote_symbol"], "TTWO")
        self.assertEqual(row["fdv_usd"], 4324)
        self.assertTrue(row["private"])
        self.assertTrue(row["do_not_post"])
        self.assertIsNone(QPW.snapshot_from_dex_pair(
            dx_pair("So11111111111111111111111111111111111111112", "SOL", pool=SOL_POOL),
            checked_at=CHECK_AT,
        ))

    def test_djt_pair_is_watched(self):
        row = QPW.snapshot_from_dex_pair(
            dx_pair(DJT, "DJT", mint="8zHjeXxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxpump",
                    symbol="MAGACITY", pool="HaDzaM25VmxFPyKQuGoLz9r8vnLiieXnuLcc7TC7Z83x"),
            checked_at=CHECK_AT,
        )
        self.assertEqual(row["quote_symbol"], "DJT")


class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="TEST_qpw_")
        self.path = Path(self.tmp.name) / "events.jsonl"

    def tearDown(self):
        self.tmp.cleanup()

    def test_append_once_per_run_and_never_rewrites(self):
        pairs = [dx_pair(TTWO, "TTWO")]
        written = QPW.record_snapshots(
            pairs, run_id="r20261118_2015", checked_at=CHECK_AT, path=self.path,
        )
        self.assertEqual(len(written), 1)
        again = QPW.record_snapshots(
            pairs, run_id="r20261118_2015", checked_at=CHECK_AT, path=self.path,
        )
        self.assertEqual(again, [])
        self.assertEqual(len(QPW.load_rows(self.path)), 1)
        # A later run appends a new snapshot; first row is unchanged.
        later = datetime(2026, 11, 18, 21, 0, tzinfo=PT)
        more = QPW.record_snapshots(
            pairs, run_id="r20261118_2100", checked_at=later, path=self.path,
        )
        self.assertEqual(len(more), 1)
        rows = QPW.load_rows(self.path)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["run_id"], "r20261118_2015")
        self.assertEqual(rows[0]["fdv_usd"], 4324)
        snaps = QPW.snapshots_for_mint(ADCY, path=self.path)
        self.assertEqual(len(snaps), 2)
        self.assertEqual(snaps[0]["price_usd"], 0.000004471)

    def test_sol_pair_not_recorded(self):
        written = QPW.record_snapshots(
            [dx_pair("So11111111111111111111111111111111111111112", "SOL", pool=SOL_POOL)],
            run_id="r1", checked_at=CHECK_AT, path=self.path,
        )
        self.assertEqual(written, [])
        self.assertEqual(QPW.load_rows(self.path), [])


if __name__ == "__main__":
    unittest.main()
