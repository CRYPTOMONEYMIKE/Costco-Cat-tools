"""Offline tests for the TTWO / second-source pool FDV fallback. No network."""
import unittest
from datetime import datetime
from zoneinfo import ZoneInfo

import pool_price_history as PPH
import promo_pattern_flags as PPF

PT = ZoneInfo("America/Dawson_Creek")
MINT = "FWrtYbukgGRxozggKzxgMJ78PQDFqgBHSJ8sd1MF1dPx"
PRIMARY = "BdqCGaJQGFHyWpRd3hTFfy3Qo6mDnTAAAWsbvJriDUYq"
FALLBACK_SOL = "6mcdY4KeGcUj5f7eD3pjCwyxXUSgYQEcQMcLcB2d7h9b"
FALLBACK_TTWO = "7VzDC1r3jEEWAq1mM33budLfDYgU7qUUnfq8k3Zjgbyn"
SUPPLY = 962_435_435.9054625
CHECK_AT = datetime(2026, 11, 18, 8, 23, tzinfo=PT)


def ts(h, m=0):
    return datetime(2026, 11, 18, h, m, tzinfo=PT).timestamp()


# Tiny frozen candle sets (shape of this morning's fallback, not a live fetch).
SOL_USD = [
    [ts(7, 0), 0.00017, 0.0002403, 0.00016, 0.00018, 10],
    [ts(7, 30), 0.00018, 0.00019, 0.00009, 0.00010, 8],
    [ts(8, 0), 0.00010, 0.00011, 0.00002, 0.00003, 5],
]
TTWO_USD = [
    [ts(6, 35), 1.4e-5, 4.47e-5, 1.4e-5, 4.46e-5, 100],
]
TTWO_TOKEN = [
    [ts(6, 35), 6.78e-8, 2.075e-7, 6.6e-8, 2.07e-7, 180],
]


class HelperTests(unittest.TestCase):
    def test_short_addr_is_6_ellipsis_4(self):
        self.assertEqual(PPH.short_addr(PRIMARY), "BdqCGa…DUYq")
        self.assertEqual(PPH.short_addr("short"), "short")

    def test_usd_like_quote_from_pool_name(self):
        self.assertTrue(PPH.is_usd_like_quote("Koda / SOL"))
        self.assertTrue(PPH.is_usd_like_quote("USDC"))
        self.assertFalse(PPH.is_usd_like_quote("Koda / TTWO"))

    def test_choose_fallback_skips_primary_and_prefers_sol(self):
        pools = [
            {"address": PRIMARY, "name": "Koda / TTWO", "created_at": "2026-11-18T13:23:39Z", "reserve_in_usd": 20000},
            {"address": FALLBACK_TTWO, "name": "Koda / TTWO", "created_at": "2026-11-18T13:23:39Z", "reserve_in_usd": 0, "quote_symbol": "TTWO"},
            {"address": FALLBACK_SOL, "name": "Koda / SOL", "created_at": "2026-11-18T13:45:58Z", "reserve_in_usd": 12, "quote_symbol": "SOL"},
        ]
        picked = PPH.choose_fallback_pools(pools, PRIMARY)
        self.assertEqual([p["address"] for p in picked], [FALLBACK_SOL, FALLBACK_TTWO])

    def test_scale_ohlcv_to_usd_scalar(self):
        # TTWO ~ $218; token-currency high 2.075e-7 * 218 ≈ 4.52e-5
        out = PPH.scale_ohlcv_to_usd(TTWO_TOKEN, 218.0)
        self.assertEqual(len(out), 1)
        self.assertAlmostEqual(out[0][2], 2.075e-7 * 218.0, delta=1e-10)

    def test_scale_ohlcv_uses_quote_series_at_or_before(self):
        quote = [
            [ts(6, 0), 200, 200, 200, 200, 0],
            [ts(7, 0), 220, 220, 220, 220, 0],
        ]
        native = [[ts(6, 30), 1, 2, 0.5, 1.5, 10]]
        out = PPH.scale_ohlcv_to_usd(native, quote)
        self.assertAlmostEqual(out[0][2], 400.0)  # 2 * 200 (6:00 price still in force at 6:30)

    def test_extract_empty_and_present(self):
        self.assertEqual(PPH.extract_ohlcv_list({"data": {"attributes": {"ohlcv_list": []}}}), [])
        self.assertEqual(len(PPH.extract_ohlcv_list({"data": {"attributes": {"ohlcv_list": SOL_USD}}})), 3)

    def test_source_label_has_no_full_address(self):
        label = PPH.source_label("fallback", PRIMARY)
        self.assertIn("BdqCGa…DUYq", label)
        self.assertNotIn(PRIMARY, label)


class BuildSeriesTests(unittest.TestCase):
    def _getter(self, mapping):
        def get(url):
            for key, payload in mapping.items():
                if key in url:
                    return payload
            raise AssertionError(f"unexpected url {url}")
        return get

    def test_primary_empty_uses_fallback_pools(self):
        get = self._getter({
            f"pools/{PRIMARY}/ohlcv": {"data": {"attributes": {"ohlcv_list": []}}},
            f"tokens/{MINT}/pools": {"data": [
                {"attributes": {"address": FALLBACK_SOL, "name": "Koda / SOL",
                                "pool_created_at": "2026-11-18T13:45:58Z", "reserve_in_usd": "12"}},
                {"attributes": {"address": FALLBACK_TTWO, "name": "Koda / TTWO",
                                "pool_created_at": "2026-11-18T13:23:39Z", "reserve_in_usd": "0"}},
            ]},
            f"pools/{FALLBACK_SOL}/ohlcv": {"data": {"attributes": {"ohlcv_list": SOL_USD}}},
            f"pools/{FALLBACK_TTWO}/ohlcv": {"data": {"attributes": {"ohlcv_list": TTWO_USD}}},
        })
        result = PPH.build_fdv_series(
            MINT, PRIMARY, SUPPLY, get_json=get, sleep=False, checked_at=CHECK_AT,
        )
        self.assertEqual(result["used"], "fallback")
        self.assertEqual(result["status"], "ok")
        self.assertGreaterEqual(result["n_pools_used"], 1)
        self.assertTrue(result["series"])
        # High should reflect the SOL-pool 7:00 AM candle (~$231k)
        highs = [r["fdv_high_usd"] for r in result["series"]]
        self.assertGreater(max(highs), 200_000)
        # Crash check can run on the fallback series
        post = {
            "id": "1", "author_id": "a", "username": "a",
            "text": "22x up on my call", "call_phrase": True, "claim_multiples": [22],
            "created_at_pt": "2026-11-18T08:10:00-07:00",
            "mints": [MINT],
        }
        crash = PPF.check_posts_after_crash(
            [post], [], mint=MINT, symbol="Koda", checked_at=CHECK_AT,
            fallback_series=result["series"],
        )
        self.assertEqual(crash["series_origin"], "fallback")
        self.assertEqual(crash["status"], "compared")
        self.assertTrue(crash["fires"])  # 8:10 close is well below the 7:00 high
        # No full CA in the public-facing source / note
        self.assertNotIn(PRIMARY, crash["note"])
        self.assertNotIn(FALLBACK_SOL, crash.get("pool_source") or "")

    def test_primary_candles_are_used_without_lookup(self):
        calls = []
        def get(url):
            calls.append(url)
            if f"pools/{PRIMARY}/ohlcv" in url:
                return {"data": {"attributes": {"ohlcv_list": SOL_USD}}}
            raise AssertionError(f"should not fetch {url}")
        result = PPH.build_fdv_series(
            MINT, PRIMARY, SUPPLY, get_json=get, sleep=False, checked_at=CHECK_AT,
        )
        self.assertEqual(result["used"], "primary")
        self.assertTrue(result["series"])
        self.assertTrue(all("tokens/" not in u for u in calls))

    def test_token_candles_converted_when_usd_empty(self):
        def get(url):
            if "currency=usd" in url and f"pools/{PRIMARY}/ohlcv" in url:
                return {"data": {"attributes": {"ohlcv_list": []}}}
            if "currency=token" in url and f"pools/{PRIMARY}/ohlcv" in url:
                return {"data": {"attributes": {"ohlcv_list": TTWO_TOKEN}}}
            raise AssertionError(url)
        result = PPH.build_fdv_series(
            MINT, PRIMARY, SUPPLY, get_json=get, sleep=False,
            quote_usd=218.0, checked_at=CHECK_AT,
        )
        self.assertEqual(result["used"], "primary")
        self.assertTrue(result["series"])
        self.assertIn("quote token", result["parts"][0]["source"])
        # 2.075e-7 * 218 * supply ≈ $43.5k
        highs = [r["fdv_high_usd"] for r in result["series"]]
        self.assertGreater(max(highs), 40_000)
        self.assertLess(max(highs), 50_000)

    def test_all_empty_is_incomplete(self):
        def get(url):
            if "tokens/" in url:
                return {"data": []}
            return {"data": {"attributes": {"ohlcv_list": []}}}
        result = PPH.build_fdv_series(
            MINT, PRIMARY, SUPPLY, get_json=get, sleep=False, checked_at=CHECK_AT,
        )
        self.assertEqual(result["used"], "missing")
        self.assertEqual(result["status"], "incomplete")
        self.assertEqual(result["series"], [])



class AggregateAndBackupTests(unittest.TestCase):
    """Nov 18 2026 8:58 PM Pacific: 1-min aggregate + token-level / snapshot backups."""

    def _getter(self, mapping):
        def get(url):
            for key, payload in mapping.items():
                if key in url:
                    return payload
            raise AssertionError(f"unexpected url {url}")
        return get

    def test_source_label_reflects_aggregate(self):
        self.assertIn("1-min", PPH.source_label("primary", PRIMARY, aggregate=1))
        self.assertIn("5-min", PPH.source_label("primary", PRIMARY, aggregate=5))
        self.assertIn("token-level", PPH.source_label("token", aggregate=1))
        self.assertNotIn(PRIMARY, PPH.source_label("primary", PRIMARY, aggregate=1))

    def test_build_requests_one_minute_aggregate(self):
        urls = []
        def get(url):
            urls.append(url)
            if f"pools/{PRIMARY}/ohlcv" in url and "aggregate=1" in url and "currency=usd" in url:
                return {"data": {"attributes": {"ohlcv_list": SOL_USD}}}
            raise AssertionError(url)
        result = PPH.build_fdv_series(
            MINT, PRIMARY, SUPPLY, get_json=get, sleep=False,
            checked_at=CHECK_AT, aggregate=1,
        )
        self.assertEqual(result["used"], "primary")
        self.assertEqual(result["aggregate"], 1)
        self.assertTrue(all("aggregate=1" in u for u in urls))
        self.assertIn("1-min", result["parts"][0]["source"])

    def test_token_level_ohlcv_used_when_pools_empty(self):
        get = self._getter({
            f"pools/{PRIMARY}/ohlcv": {"data": {"attributes": {"ohlcv_list": []}}},
            f"tokens/{MINT}/pools": {"data": []},
            f"tokens/{MINT}/ohlcv": {"data": {"attributes": {"ohlcv_list": SOL_USD}}},
        })
        result = PPH.build_fdv_series(
            MINT, PRIMARY, SUPPLY, get_json=get, sleep=False,
            checked_at=CHECK_AT, aggregate=1,
        )
        self.assertEqual(result["used"], "token")
        self.assertEqual(result["status"], "ok")
        self.assertTrue(result["series"])
        self.assertIn("token-level", result["parts"][0]["source"])
        self.assertGreater(max(r["fdv_high_usd"] for r in result["series"]), 200_000)

    def test_snapshot_series_used_when_gt_empty(self):
        def get(url):
            if "tokens/" in url and "/ohlcv" in url:
                return {"data": {"attributes": {"ohlcv_list": []}}}
            if "tokens/" in url:
                return {"data": []}
            return {"data": {"attributes": {"ohlcv_list": []}}}
        snaps = [
            {"ts": ts(7, 0), "price_usd": 0.0002403},
            {"ts": ts(8, 0), "price_usd": 0.00003},
        ]
        result = PPH.build_fdv_series(
            MINT, PRIMARY, SUPPLY, get_json=get, sleep=False,
            checked_at=CHECK_AT, aggregate=1, snapshot_series=snaps,
        )
        self.assertEqual(result["used"], "snapshots")
        self.assertEqual(result["status"], "ok")
        highs = [r["fdv_high_usd"] for r in result["series"]]
        self.assertGreater(max(highs), 200_000)
        self.assertIn("DexScreener", result["parts"][0]["source"])

    def test_snapshots_to_ohlcv_skips_bad_rows(self):
        out = PPH.snapshots_to_ohlcv([
            {"ts": ts(7, 0), "price_usd": 0.5},
            {"ts": ts(7, 1), "price_usd": None},
            {"not": "a snapshot"},
        ])
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0][4], 0.5)



if __name__ == "__main__":
    unittest.main()
