"""Unit tests for From-the-Peak Check (offline, no network)."""
import base64
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from frompeak import check, demos, inputs, render, scan  # noqa: E402

HOUR = 3600
T0 = 1798000000 - (1798000000 % HOUR)


def rows(highs, closes=None, step=HOUR, start=T0, vol=100.0):
    closes = closes or highs
    return [[start + i * step, c, h, min(h, c), c, vol] for i, (h, c) in enumerate(zip(highs, closes, strict=True))]


def payload(rs):
    return {"data": {"attributes": {"ohlcv_list": list(reversed(rs))}}}


class SpikeTests(unittest.TestCase):
    def test_single_spike_dropped(self):
        r = rows([1, 1.1, 20, 1.2, 1.0])
        kept, spikes = scan.drop_spikes(r)
        self.assertEqual(len(spikes), 1)
        self.assertEqual(spikes[0][2], 20)
        self.assertEqual(scan.peak_of(kept)[0], 1.2)

    def test_exactly_5x_not_dropped(self):
        r = rows([1, 5, 1])
        self.assertEqual(scan.spike_indices(r), [])

    def test_just_over_5x_dropped(self):
        r = rows([1, 5.01, 1])
        self.assertEqual(scan.spike_indices(r), [1])

    def test_high_vs_one_neighbour_only_kept(self):
        r = rows([1, 10, 9])
        self.assertEqual(scan.spike_indices(r), [])

    def test_first_and_last_never_dropped(self):
        r = rows([50, 1, 1, 1, 60])
        self.assertEqual(scan.spike_indices(r), [])

    def test_short_series(self):
        self.assertEqual(scan.spike_indices(rows([1, 100])), [])

    def test_matches_candle_spike_rule(self):
        sys.path.insert(0, "/workspace/telegram")
        try:
            import candle_spike
        except Exception:  # noqa: BLE001
            self.skipTest("candle_spike.py not available")
        r = rows([1, 2, 30, 2, 3, 3.5, 40, 3, 2, 2])
        self.assertEqual(scan.spike_indices(r), candle_spike.spike_indices(r))


class ParseTests(unittest.TestCase):
    def test_sorted_oldest_first_and_dedup(self):
        rs = rows([1, 2, 3])
        p = payload(rs)
        p["data"]["attributes"]["ohlcv_list"].append(rs[0])
        out = scan.parse_ohlcv(p)
        self.assertEqual([r[0] for r in out], [r[0] for r in rs])

    def test_bad_rows_skipped(self):
        p = {"data": {"attributes": {"ohlcv_list": [[T0, 1, 1, 1, 1, 1], ["x"], None, [T0 + 1, 1, 0, 0, 0, 0],
                                                   [T0 + 2, 1, "a", 1, 1, 1]]}}}
        self.assertEqual(len(scan.parse_ohlcv(p)), 1)

    def test_invalid_payload(self):
        self.assertIsNone(scan.parse_ohlcv(None))
        self.assertIsNone(scan.parse_ohlcv({"errors": []}))
        self.assertEqual(scan.parse_ohlcv({"data": {"attributes": {"ohlcv_list": []}}}), [])


class FetchTests(unittest.TestCase):
    def test_pages_back_with_before_timestamp(self):
        page1 = rows([1.0] * 1000, start=T0 + 1000 * HOUR)
        page2 = rows([2.0] * 180, start=T0 + 820 * HOUR)
        calls = []

        def gt(url):
            calls.append(url)
            if "before_timestamp" not in url:
                return payload(page1)
            if url.count("before_timestamp") == 1 and "before_timestamp=%d" % page1[0][0] in url:
                return payload(page2)
            return payload([])

        out, ok, used = scan.fetch_ohlcv("P" * 40, "day", 1, "base", gt, pages=3)
        self.assertTrue(ok)
        self.assertEqual(len(out), 1180)
        self.assertEqual(used, 3)
        self.assertIn("currency=usd", calls[0])
        self.assertIn("token=base", calls[0])

    def test_stops_at_pool_start(self):
        page1 = rows([1.0] * 1000, start=T0)

        def gt(url):
            self.assertNotIn("before_timestamp", url)
            return payload(page1)

        out, ok, used = scan.fetch_ohlcv("P" * 40, "hour", 1, "base", gt, pages=3, stop_before=T0 + 10)
        self.assertEqual(used, 1)
        self.assertEqual(len(out), 1000)

    def test_failure(self):
        def gt(url):
            raise RuntimeError("down")
        out, ok, used = scan.fetch_ohlcv("P" * 40, "hour", 1, "base", gt, pages=3)
        self.assertFalse(ok)
        self.assertEqual(out, [])

    def test_quote_side_token_param(self):
        seen = []

        def gt(url):
            seen.append(url)
            return payload(rows([1, 1, 1]))
        scan.fetch_ohlcv("P" * 40, "hour", 1, "quote", gt)
        self.assertIn("token=quote", seen[0])


class HistoryTests(unittest.TestCase):
    def test_drawdown(self):
        h = rows([1, 2, 4, 3, 2], closes=[1, 2, 3.5, 3, 1])
        a = scan.analyse_history(h, [], [], T0 + 5 * HOUR, T0 - 60, 1.0)
        self.assertEqual(a["peak"], 4)
        self.assertEqual(a["now"], 1)
        self.assertAlmostEqual(a["drawdown"], 0.75)
        self.assertTrue(a["reached_start"])

    def test_spike_not_peak(self):
        h = rows([1, 2, 30, 2, 1.5])
        a = scan.analyse_history(h, [], [], T0 + 5 * HOUR, T0, 1.5)
        self.assertEqual(a["peak"], 2)
        self.assertEqual(len(a["spikes"]), 1)

    def test_not_reached_start(self):
        h = rows([1, 2, 3, 2])
        a = scan.analyse_history(h, [], [], T0 + 4 * HOUR, T0 - 30 * 86400, 2)
        self.assertFalse(a["reached_start"])

    def test_daily_older_peak_used(self):
        h = rows([1, 2, 1.5, 1.2], start=T0 + 100 * 86400)
        d = rows([3, 9, 4, 2], step=86400, start=T0)
        a = scan.analyse_history(h, [], d, T0 + 101 * 86400, T0 - 60, 1.2)
        self.assertEqual(a["peak"], 9)
        self.assertEqual(a["peak_src"], "daily")
        self.assertEqual(a["earliest_ts"], T0)
        self.assertTrue(a["reached_start"])

    def test_minute_sharper_peak(self):
        h = rows([1, 2, 1.5], start=T0)
        m = rows([1, 2.6, 1.5, 1.4], step=300, start=T0 + HOUR)
        a = scan.analyse_history(h, m, [], T0 + 3 * HOUR, T0 - 60, 1.4)
        self.assertEqual(a["peak"], 2.6)
        self.assertEqual(a["peak_src"], "5-minute")
        self.assertEqual(a["now"], 1.4)

    def test_price_mismatch_flagged(self):
        h = rows([1, 2, 3, 2], closes=[1, 2, 3, 2])
        a = scan.analyse_history(h, [], [], T0 + 4 * HOUR, T0, 1.0)
        self.assertIsNotNone(a["price_mismatch"])
        a = scan.analyse_history(h, [], [], T0 + 4 * HOUR, T0, 2.1)
        self.assertIsNone(a["price_mismatch"])

    def test_now_falls_back_to_dexscreener(self):
        a = scan.analyse_history([], [], [], T0, T0, 1.0)
        self.assertEqual(a["now"], 1.0)
        self.assertEqual(a["now_src"], "DexScreener price")

    def test_above_peak_clamped(self):
        h = rows([1, 2, 3], closes=[1, 2, 3.5])
        a = scan.analyse_history(h, [], [], T0 + 3 * HOUR, T0, 3.5)
        self.assertEqual(a["drawdown"], 0.0)
        self.assertTrue(a["above_peak"])

    def test_last_trade(self):
        h = rows([1, 2, 3, 2])
        h[-1][5] = 0
        h[-2][5] = 0
        a = scan.analyse_history(h, [], [], T0 + 4 * HOUR, T0, 2)
        self.assertEqual(a["last_trade_ts"], h[1][0] + HOUR)


def rep_for(dd_close, peak=10.0, vol=50000.0, liq=20000.0, n=10, last_old=False):
    highs = [peak] + [peak * 0.9] * (n - 2) + [dd_close] if n >= 2 else [dd_close]
    closes = list(highs)
    closes[-1] = dd_close
    h = rows(highs, closes)
    if last_old:
        for r in h[-30:]:
            r[5] = 0
    hist = scan.analyse_history(h, [], [], h[-1][0] + HOUR, h[0][0] - 60, dd_close)
    rep = {"mint": "M", "pool": {"address": "P", "dex": "PumpSwap"}, "hist": hist, "ohlcv_ok": True,
           "vol24": vol, "liq_usd": liq, "now_ts": h[-1][0] + HOUR}
    return scan.decide(rep)


class VerdictTests(unittest.TestCase):
    def test_near(self):
        self.assertEqual(rep_for(8.0)["verdict"], "near")

    def test_boundary_30_is_near(self):
        self.assertEqual(rep_for(7.0)["verdict"], "near")

    def test_below(self):
        self.assertEqual(rep_for(5.0)["verdict"], "below")

    def test_boundary_80_is_below(self):
        self.assertEqual(rep_for(2.0)["verdict"], "below")

    def test_collapsed(self):
        r = rep_for(1.0)
        self.assertEqual(r["verdict"], "collapsed")
        self.assertFalse(r["dead"])

    def test_collapsed_dead_volume(self):
        r = rep_for(0.5, vol=50.0)
        self.assertEqual(r["verdict"], "collapsed")
        self.assertTrue(r["dead"])
        self.assertIn("almost dead", render.render_report(dict(r, name="X", symbol="X")))

    def test_collapsed_dead_liquidity(self):
        self.assertTrue(rep_for(0.5, liq=100.0)["dead"])

    def test_too_new(self):
        self.assertEqual(rep_for(9.0, n=2)["verdict"], "too_new")

    def test_no_pool(self):
        self.assertEqual(scan.decide({"pool": None})["verdict"], "could_not_check")

    def test_no_history(self):
        r = scan.decide({"pool": {"address": "P"}, "hist": None, "ohlcv_ok": False})
        self.assertEqual(r["verdict"], "could_not_check")
        self.assertEqual(r["reason"], "history_failed")


class DemoTests(unittest.TestCase):
    EXPECT = {"near-peak": "NEAR ITS PEAK", "below": "WELL BELOW ITS PEAK", "collapsed": "COLLAPSED FROM ITS PEAK",
              "dead": "trading is almost dead", "spike-ignored": "Single-candle spike ignored", "too-new": "TOO NEW"}

    def test_demo_verdicts(self):
        for d, want in self.EXPECT.items():
            text = render.render_report(demos.demo_report(d), demo=True)
            self.assertIn(want, text, d)
            self.assertIn("DEMO", text)

    def test_collapsed_demo_not_dead(self):
        self.assertNotIn("almost dead", render.render_report(demos.demo_report("collapsed"), demo=True))

    def test_spike_demo_peak(self):
        rep = demos.demo_report("spike-ignored")
        self.assertAlmostEqual(rep["hist"]["peak"], 0.0025)
        self.assertEqual(len(rep["hist"]["spikes"]), 1)

    def test_demos_reach_start(self):
        for d in demos.DEMO_ORDER:
            self.assertIsNot(demos.demo_report(d)["hist"]["reached_start"], False, d)

    def test_command_forms(self):
        for form in ("demo near-peak", "demo-near-peak", "demo spike-ignored", "demo too-new", "demo dead"):
            text, sec = check.run(form)
            self.assertIn("DEMO", text, form)
            self.assertFalse(sec)

    def test_demo_list(self):
        text, _ = check.run("demo")
        for d in demos.DEMO_ORDER:
            self.assertIn("demo " + d, text)
        text, _ = check.run("demo nope")
        self.assertIn("demo near-peak", text)

    def test_unknown_demo_id(self):
        with self.assertRaises(KeyError):
            demos.demo_report("nope")


class InputTests(unittest.TestCase):
    MINT = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"

    def test_mint(self):
        p = inputs.parse_input(self.MINT)
        self.assertEqual(p["kind"], "address")
        self.assertEqual(p["address"], self.MINT)

    def test_links(self):
        for link in ("https://solscan.io/token/" + self.MINT, "https://dexscreener.com/solana/" + self.MINT,
                     "https://pump.fun/coin/" + self.MINT, "https://birdeye.so/token/" + self.MINT):
            self.assertEqual(inputs.parse_input(link)["kind"], "address", link)

    def test_ticker(self):
        self.assertEqual(inputs.parse_input("$BONK")["kind"], "ticker")

    def test_empty_and_invalid(self):
        self.assertEqual(inputs.parse_input("")["kind"], "empty")
        self.assertEqual(inputs.parse_input("https://example.com/x")["kind"], "invalid")
        self.assertIn("/frompeak", inputs.INVALID_MESSAGE)

    def test_seed_phrase_secret(self):
        seed = " ".join(["abandon"] * 11 + ["about"])
        self.assertEqual(inputs.parse_input(seed)["kind"], "secret")
        self.assertEqual(inputs.parse_input(",".join(seed.split()))["kind"], "secret")

    def test_base64_key_with_plus_and_slash_in_link(self):
        plus = None
        for i in range(3000):
            cand = base64.b64encode(bytes([(i * 7 + j * 13) % 256 for j in range(64)])).decode()
            if "+" in cand and "/" in cand:
                plus = cand
                break
        self.assertIsNotNone(plus)
        for s in (plus, "https://solscan.io/token/" + plus, "https://solscan.io/token/" + plus.replace("/", "%2F"),
                  "https://solscan.io/token/" + plus.replace("+", "%2B")):
            self.assertEqual(inputs.parse_input(s)["kind"], "secret", s[:30])

    def test_hex_key_secret(self):
        self.assertEqual(inputs.parse_input("a3" * 32)["kind"], "secret")

    def test_secret_reply_never_echoes(self):
        seed = " ".join(["abandon"] * 11 + ["about"])
        text, sec = check.run(seed)
        self.assertTrue(sec)
        self.assertIn("STOP", text)
        self.assertNotIn("abandon", text)


class RenderTests(unittest.TestCase):
    def label_safe(self, t):
        self.assertIsNone(re.search(r"@[A-Za-z0-9_]", t))
        self.assertNotIn("http", t)
        self.assertIn("NFA", t)
        self.assertLessEqual(len(t.encode("utf-16-le")) // 2, 4096)

    def test_all_demos_label_safe(self):
        for d in demos.DEMO_ORDER:
            self.label_safe(render.render_report(demos.demo_report(d), demo=True))

    def test_usage_and_lists(self):
        for t in (render.usage(), render.demo_list(), render.blocked()):
            self.assertIsNone(re.search(r"@[A-Za-z0-9_]", t))
            self.assertNotIn("http", t)
        self.assertIn("/peakcheck", render.usage())

    def test_no_buy_sell_language(self):
        for d in demos.DEMO_ORDER:
            t = render.render_report(demos.demo_report(d), demo=True).lower()
            for bad in ("cheap", "will recover", "good buy", "should buy", "should sell"):
                self.assertNotIn(bad, t.replace("does not say the coin is cheap", ""), (d, bad))

    def test_plain_verdict_before_details(self):
        t = render.render_report(demos.demo_report("below"), demo=True)
        self.assertLess(t.index("WELL BELOW ITS PEAK"), t.index("Details:"))

    def test_times_in_pt(self):
        t = render.render_report(demos.demo_report("below"), demo=True)
        self.assertIn(" PT", t)

    def test_price_format(self):
        self.assertEqual(render._price(0.00000515), "$0.00000515")
        self.assertEqual(render._price(None), "?")
        self.assertEqual(render._price(1500), "$1,500")

    def test_pct(self):
        self.assertEqual(render._pct(0.5), "50%")
        self.assertEqual(render._pct(0.9999), "99.9%+")
        self.assertEqual(render._pct(0.004), "under 1%")

    def test_partial_history_note(self):
        rep = demos.demo_report("below")
        rep["hist"]["reached_start"] = False
        t = render.render_report(rep)
        self.assertIn("peak in the last", t)

    def test_hostile_name_sanitized(self):
        rep = demos.demo_report("below")
        rep["name"] = "@evil https://x.com \u202e"
        t = render.render_report(rep)
        self.assertNotIn("@evil", t)
        self.assertNotIn("https://", t)

    def test_not_token_and_ticker_messages(self):
        self.assertIn("wallet", render.not_token("A" * 40, "wallet"))
        self.assertIn("More than one coin", render.ticker_problem("ABC", "ambiguous", [("B" * 40, "ABC", 1)]))


class ScanFlowTests(unittest.TestCase):
    def test_network_error_friendly(self):
        def boom(*a, **k):
            raise RuntimeError("network down")
        text, sec = check.run("DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263", boom, boom)
        self.assertIn("COULD NOT CHECK", text)
        self.assertFalse(sec)

    def test_rate_limit_message(self):
        self.assertIn("rate-limiting", check.friendly_error(RuntimeError("HTTP 429")))

    def test_wallet_rejected(self):
        def rpc(method, params):
            return {"value": {"owner": scan.SYSTEM, "executable": False, "data": ["", "base64"], "lamports": 1}}

        def get(url):
            return None
        text, _ = check.run("4GUgVRftPkeqTNFc7nwZVRjqheBPMVToAhNYdkQVUz3e", rpc, get)
        self.assertIn("wallet", text)


if __name__ == "__main__":
    unittest.main()
