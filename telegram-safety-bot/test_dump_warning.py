"""Offline tests for dump_warning.py (Dec 1 rule G). No network, no Telegram."""
import datetime
import unittest
from zoneinfo import ZoneInfo

import dump_warning as DW

TZ = ZoneInfo("America/Dawson_Creek")
T0 = datetime.datetime(2026, 12, 1, 10, 0, tzinfo=TZ)


class CheckAgeAndDropTests(unittest.TestCase):
    def test_accepts_fresh_drop(self):
        snap = T0 - datetime.timedelta(minutes=30)
        r = DW.check(snap, T0, before_balance=100, after_balance=20)
        self.assertTrue(r["ok"])
        self.assertIsNone(r["skip_reason"])
        self.assertAlmostEqual(r["drop_pct"], 80.0)
        self.assertAlmostEqual(r["age_min"], 30.0)
        self.assertTrue(r["snapshot_pt"].endswith("-07:00"))
        self.assertNotIn("Z", r["snapshot_pt"])

    def test_accepts_at_exactly_120_min(self):
        snap = T0 - datetime.timedelta(minutes=120)
        r = DW.check(snap, T0, before_balance=50, after_balance=10)
        self.assertTrue(r["ok"], r)
        self.assertIsNone(r["skip_reason"])

    def test_refuses_snapshot_older_than_120_min(self):
        snap = T0 - datetime.timedelta(minutes=121)
        r = DW.check(snap, T0, before_balance=50, after_balance=10)
        self.assertFalse(r["ok"])
        self.assertEqual(r["skip_reason"], DW.SKIP_STALE)
        self.assertGreater(r["age_min"], 120)

    def test_refuses_non_drop(self):
        snap = T0 - datetime.timedelta(minutes=5)
        r = DW.check(snap, T0, before_balance=100, after_balance=100)
        self.assertFalse(r["ok"])
        self.assertEqual(r["skip_reason"], DW.SKIP_NON_DROP)
        r2 = DW.check(snap, T0, before_balance=100, after_balance=150)
        self.assertEqual(r2["skip_reason"], DW.SKIP_NON_DROP)

    def test_negative_change_pct_counts_as_drop(self):
        snap = T0 - datetime.timedelta(minutes=10)
        r = DW.check(snap, T0, drop_pct=-80)
        self.assertTrue(r["ok"])
        self.assertAlmostEqual(r["drop_pct"], 80.0)

    def test_missing_times_skipped(self):
        r = DW.check(None, T0, before_balance=10, after_balance=1)
        self.assertFalse(r["ok"])
        self.assertEqual(r["skip_reason"], DW.SKIP_MISSING)


class WordingTests(unittest.TestCase):
    def test_one_wallet(self):
        s = DW.wording_balance_fell(80, n_wallets=1)
        self.assertEqual(s, "one top wallet's balance fell 80%")
        self.assertNotIn("sold", s.lower())
        self.assertNotIn("dump", s.lower())

    def test_plural_wallets_and_pacific_time(self):
        s = DW.wording_balance_fell(55.4, n_wallets=3, symbol="TEST",
                                    window="in the last 12 minutes",
                                    snapshot_time=T0)
        self.assertIn("3 top wallets' balances fell 55%", s)
        self.assertIn("on TEST", s)
        self.assertIn("in the last 12 minutes", s)
        self.assertIn("10:00 AM Pacific", s)
        self.assertNotIn("sold", s.lower())
        self.assertNotIn("dumped", s.lower())
        self.assertNotIn("UTC", s)
        self.assertNotIn("Z", s)

    def test_wording_rejects_banned_words_if_slipped_in_symbol(self):
        with self.assertRaises(ValueError):
            DW.wording_balance_fell(10, symbol="SOLDCOIN sold")


class WarningSnapshotTimeTests(unittest.TestCase):
    def test_uses_refresh_gap(self):
        w = {"t_warn_unix": T0.timestamp(), "facts": {"refresh_gap_min": 12}}
        snap = DW.snapshot_time_from_warning(w)
        self.assertEqual(snap, T0 - datetime.timedelta(minutes=12))

    def test_n_wallets_from_facts(self):
        self.assertEqual(DW.n_wallets_from_facts({"wallets_reducing": [{}, {}]}), 2)
        self.assertEqual(DW.n_wallets_from_facts({}), 1)
        self.assertEqual(DW.n_wallets_from_facts({"n_wallets": 4}), 4)


if __name__ == "__main__":
    unittest.main()
