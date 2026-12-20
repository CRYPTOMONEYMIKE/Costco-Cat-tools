"""Offline tests for candle_spike.py (Dec 1 rule O). No network, no Telegram."""
import unittest

import candle_spike as CS


def candles(highs, start=1_000_000, step=60):
    rows = []
    for i, h in enumerate(highs):
        rows.append([start + i * step, h * 0.9, h, h * 0.8, h * 0.95, 10])
    return rows


class QuoteTests(unittest.TestCase):
    def test_usd_like_and_stonk(self):
        self.assertTrue(CS.is_usd_like_quote("SOL"))
        self.assertTrue(CS.is_usd_like_quote("WOLF / SOL"))
        self.assertTrue(CS.is_usd_like_quote("USDC"))
        self.assertFalse(CS.is_non_usd_quote("SOL"))
        self.assertTrue(CS.is_non_usd_quote("STONK"))
        self.assertTrue(CS.is_non_usd_quote("WOLF / STONK"))
        self.assertTrue(CS.is_non_usd_quote("TTWO"))
        self.assertFalse(CS.is_non_usd_quote(None))
        self.assertFalse(CS.is_non_usd_quote(""))

    def test_should_filter(self):
        self.assertTrue(CS.should_filter_spikes("STONK"))
        self.assertFalse(CS.should_filter_spikes("SOL"))
        self.assertFalse(CS.should_filter_spikes(None))
        self.assertTrue(CS.should_filter_spikes(None, converted=True))
        self.assertFalse(CS.should_filter_spikes("SOL", converted=True))
        self.assertTrue(CS.should_filter_spikes("SOL", apply=True))
        self.assertFalse(CS.should_filter_spikes("STONK", apply=False))


class FilterTests(unittest.TestCase):
    def test_drops_single_candle_spike_on_stonk(self):
        # Neighbours at 1, middle at 6 (>5x both).
        rows = candles([1.0, 6.1, 1.1])
        r = CS.filter_ohlcv(rows, "STONK")
        self.assertTrue(r["applied"])
        self.assertEqual(r["n_ignored"], 1)
        self.assertEqual(r["note"], "single-candle spike ignored")
        self.assertEqual(len(r["ohlcv_list"]), 2)
        highs = [row[2] for row in r["ohlcv_list"]]
        self.assertNotIn(6.1, highs)
        self.assertEqual(highs, [1.0, 1.1])

    def test_exactly_5x_is_kept(self):
        rows = candles([1.0, 5.0, 1.0])
        r = CS.filter_ohlcv(rows, "STONK")
        self.assertTrue(r["applied"])
        self.assertEqual(r["n_ignored"], 0)
        self.assertIsNone(r["note"])
        self.assertEqual(r["ohlcv_list"][1][2], 5.0)

    def test_just_over_5x_is_dropped(self):
        rows = candles([1.0, 5.01, 1.0])
        r = CS.filter_ohlcv(rows, "STONK")
        self.assertEqual(r["n_ignored"], 1)
        self.assertEqual(r["note"], CS.NOTE)

    def test_sol_quote_is_not_filtered(self):
        rows = candles([1.0, 100.0, 1.0])
        r = CS.filter_ohlcv(rows, "SOL")
        self.assertFalse(r["applied"])
        self.assertEqual(r["n_ignored"], 0)
        self.assertIsNone(r["note"])
        self.assertEqual(r["ohlcv_list"][1][2], 100.0)

    def test_unknown_quote_is_not_filtered(self):
        rows = candles([1.0, 100.0, 1.0])
        r = CS.filter_ohlcv(rows, None)
        self.assertFalse(r["applied"])
        self.assertEqual(r["ohlcv_list"][1][2], 100.0)

    def test_newest_first_input_still_uses_time_neighbours(self):
        # Same three candles, newest first (GeckoTerminal often returns this).
        rows = candles([1.0, 6.1, 1.1])
        rows = list(reversed(rows))
        r = CS.filter_ohlcv(rows, "STONK")
        self.assertEqual(r["n_ignored"], 1)
        self.assertEqual(len(r["ohlcv_list"]), 2)
        highs = [row[2] for row in r["ohlcv_list"]]
        self.assertNotIn(6.1, highs)
        self.assertEqual(highs, [1.1, 1.0])

    def test_first_and_last_are_kept(self):
        rows = candles([100.0, 1.0, 1.0])
        r = CS.filter_ohlcv(rows, "STONK")
        self.assertEqual(r["n_ignored"], 0)
        self.assertEqual(r["ohlcv_list"][0][2], 100.0)
        rows2 = candles([1.0, 1.0, 100.0])
        r2 = CS.filter_ohlcv(rows2, "STONK")
        self.assertEqual(r2["n_ignored"], 0)

    def test_configurable_ratio(self):
        rows = candles([1.0, 3.1, 1.0])
        r = CS.filter_ohlcv(rows, "STONK", spike_ratio=3.0)
        self.assertEqual(r["n_ignored"], 1)
        r2 = CS.filter_ohlcv(rows, "STONK", spike_ratio=5.0)
        self.assertEqual(r2["n_ignored"], 0)

    def test_series_dict_rows(self):
        series = [
            {"ts": 100, "fdv_high_usd": 10_000, "fdv_close_usd": 9_000},
            {"ts": 160, "fdv_high_usd": 80_000, "fdv_close_usd": 11_000},
            {"ts": 220, "fdv_high_usd": 12_000, "fdv_close_usd": 11_500},
        ]
        r = CS.filter_series(series, "STONK")
        self.assertEqual(r["n_ignored"], 1)
        self.assertEqual(r["note"], CS.NOTE)
        self.assertEqual(len(r["ohlcv_list"]), 2)
        highs = [row["fdv_high_usd"] for row in r["ohlcv_list"]]
        self.assertNotIn(80_000, highs)
        self.assertEqual(highs, [10_000, 12_000])


if __name__ == "__main__":
    unittest.main()
