"""Offline unit tests for stable-peg (fake data sources, no network)."""
import io
import json
import os
import sys
import unittest
import urllib.error
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import speg.check as CK  # noqa: E402
from speg import coins as C  # noqa: E402
from speg import fmt  # noqa: E402
from speg import net as NET  # noqa: E402

USDC = C.BY_SYMBOL["USDC"]["mint"]
USDT = C.BY_SYMBOL["USDT"]["mint"]
EURC = C.BY_SYMBOL["EURC"]["mint"]
USDY = C.BY_SYMBOL["USDY"]["mint"]
FAKE_USDC = "GdruVh5yRm3cxYbXMqrzxmRifjAYvRjBVKpyf6ANpump"
UNKNOWN_MINT = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"


def tok(mint, symbol, name, price, liq, verified=False, tags=None):
    return {"id": mint, "symbol": symbol, "name": name, "usdPrice": price, "liquidity": liq,
            "isVerified": verified or None, "tags": tags or (["verified", "stable"] if verified else ["unknown"])}


SEARCH = {
    "USDC": [tok(USDC, "USDC", "USD Coin", 0.9997, 3.5e8, True),
             tok(FAKE_USDC, "USDC", "unstable coin", 0.000004, 4290),
             tok("5hmYtAj4H7zoukpfSEjZWkTtwtoqDusFRRhXvgUJpump", "USDC", "USDC @evil http://x.com", 0.000004, 4290),
             tok("9BEcn9aPEmhSPbPQeFGjidRiEKki46fVQDyPpSQXPA2D", "jlUSDC", "Jupiter Lend USDC", 1.07, 3e8, True)],
    "USDT": [tok(USDT, "USDT", "USDT", 0.9993, 2.7e7, True)],
    "EURC": [tok(EURC, "EURC", "EURC", 1.0703, 5e5, True)],
    "USDY": [tok(USDY, "USDY", "Ondo US Dollar Yield", 1.1578, 2e6, True)],
    "BONK": [tok(UNKNOWN_MINT, "Bonk", "Bonk", 0.00002, 1e7, True, tags=["verified"])],
    FAKE_USDC: [tok(FAKE_USDC, "USDC", "unstable coin", 0.000004, 4290)],
    USDC: [tok(USDC, "USDC", "USD Coin", 0.9997, 3.5e8, True)],
    UNKNOWN_MINT: [tok(UNKNOWN_MINT, "Bonk", "Bonk", 0.00002, 1e7, True, tags=["verified"])],
}
PRICES = {USDC: 0.9997, USDT: 0.9993, EURC: 1.0703, USDY: 1.1578, FAKE_USDC: 0.000004, UNKNOWN_MINT: 0.00002}
LIQ = {USDC: 3.5e8, FAKE_USDC: 4290}
LLAMA = {"2": {"id": "2", "name": "USD Coin", "price": 0.99977, "pegMechanism": "fiat-backed",
               "chainCirculating": {"Solana": {"current": {"peggedUSD": 6.0e9}}}},
         "50": {"id": "50", "name": "EURC", "price": 1.0699, "pegMechanism": "fiat-backed"}}


def fake(prices=None, llama=None, eur=1.0695, search=None, fail=()):
    prices = PRICES if prices is None else prices
    llama = LLAMA if llama is None else llama

    def f_prices(mints):
        if "prices" in fail:
            raise NET.NetError("down")
        return {m: {"usdPrice": prices[m], "liquidity": LIQ.get(m, 1e6), "priceChange24h": 0.01}
                for m in mints if m in prices}

    def f_search(q):
        if "search" in fail:
            raise NET.NetError("down")
        src = SEARCH if search is None else search
        return list(src.get(q, src.get(str(q).upper(), [])))

    def f_llama():
        if "llama" in fail:
            raise NET.NetError("down")
        return llama

    def f_eur():
        if "eur" in fail:
            raise NET.NetError("down")
        return eur

    return {"prices": f_prices, "search": f_search, "llama": f_llama, "eur": f_eur}


class TestParse(unittest.TestCase):
    def test_overview_words(self):
        for w in ("", "  ", "all", "ALL", "list"):
            self.assertEqual(CK.parse_input(w)["kind"], "overview", w)

    def test_ticker(self):
        for w, sym in (("USDC", "USDC"), ("$usdc", "USDC"), (" usdt ", "USDT"), ("usde", "USDe"), ("tether", "USDT")):
            p = CK.parse_input(w)
            self.assertEqual((p["kind"], p["symbol"]), ("ticker", sym), w)

    def test_mint(self):
        self.assertEqual(CK.parse_input(USDC)["kind"], "mint")

    def test_unknown_ticker(self):
        self.assertEqual(CK.parse_input("FOO")["kind"], "unknown_ticker")

    def test_invalid(self):
        for w in ("hello world!", "<script>", "a" * 30 + " b"):
            self.assertEqual(CK.parse_input(w)["kind"], "invalid", w)


class TestClassify(unittest.TestCase):
    def test_bands(self):
        self.assertEqual(CK.classify(0.0), "on_peg")
        self.assertEqual(CK.classify(-0.5), "on_peg")
        self.assertEqual(CK.classify(-0.51), "slightly_below")
        self.assertEqual(CK.classify(0.8), "slightly_above")
        self.assertEqual(CK.classify(-1.5), "off_below")
        self.assertEqual(CK.classify(2.9), "off_above")
        self.assertEqual(CK.classify(-3.5), "depeg_below")
        self.assertEqual(CK.classify(10), "depeg_above")
        self.assertEqual(CK.classify(None), "unknown")


class TestCheck(unittest.TestCase):
    def test_usdc_on_peg(self):
        r = CK.check("USDC", fetch=fake())
        self.assertTrue(r["ok"])
        self.assertEqual(r["status"], "on_peg")
        self.assertEqual(r["mint"], USDC)
        self.assertAlmostEqual(r["price"], 0.9997)
        self.assertEqual(r["llama"]["price"], 0.99977)
        text = fmt.render(r)
        self.assertIn("USDC is $0.9997, on peg, normal", text)
        self.assertIn("Not financial advice", text)

    def test_copies_listed_without_real_or_other_tickers(self):
        r = CK.check("USDC", fetch=fake())
        mints = [c["mint"] for c in r["copies"]]
        self.assertIn(FAKE_USDC, mints)
        self.assertNotIn(USDC, mints)
        self.assertEqual(len(mints), 2)
        text = fmt.render(r)
        self.assertIn("Other Solana tokens using the USDC ticker: 2 found", text)
        self.assertIn(FAKE_USDC, text)

    def test_copies_can_be_skipped(self):
        r = CK.check("USDC", copies=False, fetch=fake())
        self.assertIsNone(r["copies"])
        self.assertNotIn("Other Solana tokens", fmt.render(r))

    def test_warning_and_depeg_text(self):
        r = CK.check("USDC", fetch=fake(prices=dict(PRICES, **{USDC: 0.985})))
        self.assertEqual(r["status"], "off_below")
        self.assertIn("Warning: USDC is $0.9850, trading 1.50% below $1", fmt.render(r))
        r = CK.check("USDC", fetch=fake(prices=dict(PRICES, **{USDC: 0.90})))
        self.assertEqual(r["status"], "depeg_below")
        self.assertIn("BIG WARNING", fmt.render(r))
        r = CK.check("USDC", fetch=fake(prices=dict(PRICES, **{USDC: 1.007})))
        self.assertEqual(r["status"], "slightly_above")
        self.assertIn("a little above $1", fmt.render(r))

    def test_thin_liquidity_note(self):
        r = CK.check("USDC", fetch=fake(prices=dict(PRICES)))
        self.assertFalse(r["thin"])
        f = fake()
        orig = f["prices"]
        f["prices"] = lambda m: {k: dict(v, liquidity=5000) for k, v in orig(m).items()}
        r = CK.check("USDC", fetch=f)
        self.assertTrue(r["thin"])
        self.assertIn("Thin trading", fmt.render(r))

    def test_mint_real_usdc(self):
        r = CK.check(USDC, fetch=fake())
        self.assertTrue(r["ok"])
        self.assertEqual(r["status"], "on_peg")
        self.assertIsNone(r["copy_of"])

    def test_mint_fake_usdc_is_copycat(self):
        r = CK.check(FAKE_USDC, fetch=fake())
        self.assertTrue(r["ok"])
        self.assertEqual(r["copy_of"]["mint"], USDC)
        self.assertNotIn(FAKE_USDC, [c["mint"] for c in r["copies"]])
        text = fmt.render(r)
        self.assertIn("NOT the real USDC", text)
        self.assertIn("copycat token", text)
        self.assertNotIn("depeg", text.split("Lesson")[0])

    def test_unknown_mint_not_found(self):
        r = CK.check("11111111111111111111111111111112", fetch=fake())
        self.assertFalse(r["ok"])
        self.assertEqual(r["status"], "not_found")
        self.assertIn("Couldn't find that token", fmt.render(r))

    def test_unknown_ticker_non_stable(self):
        r = CK.check("BONK", fetch=fake())
        self.assertTrue(r["ok"])
        self.assertFalse(r["coin"]["known"])
        self.assertIn("not a known stablecoin", fmt.render(r))

    def test_unknown_ticker_not_found(self):
        r = CK.check("ZZZZQ", fetch=fake())
        self.assertFalse(r["ok"])
        self.assertIn("Couldn't find a Solana token", fmt.render(r))

    def test_invalid_input(self):
        r = CK.check("hello world!", fetch=fake())
        self.assertFalse(r["ok"])
        self.assertIn("doesn't look like", fmt.render(r))

    def test_eurc_uses_euro_rate(self):
        r = CK.check("EURC", fetch=fake())
        self.assertEqual(r["status"], "on_peg")
        self.assertAlmostEqual(r["target_usd"], 1.0695)
        self.assertIn("1 euro is about $1.0695", fmt.render(r))
        self.assertIn("ECB", fmt.render(r))

    def test_eurc_without_rate_is_unknown_not_wrong(self):
        r = CK.check("EURC", fetch=fake(fail=("eur",)))
        self.assertEqual(r["status"], "unknown")
        self.assertIn("euro-to-dollar rate", fmt.render(r))

    def test_usdy_yield(self):
        r = CK.check("USDY", fetch=fake())
        self.assertEqual(r["status"], "yield")
        self.assertIn("yield token", fmt.render(r))

    def test_jupiter_down_falls_back_to_defillama(self):
        r = CK.check("USDC", fetch=fake(fail=("prices", "search")))
        self.assertTrue(r["ok"])
        self.assertEqual(r["price_source"], "DefiLlama")
        self.assertEqual(r["status"], "on_peg")

    def test_all_sources_down(self):
        r = CK.check("USDC", fetch=fake(fail=("prices", "search", "llama")))
        self.assertFalse(r["ok"])
        self.assertEqual(r["status"], "error")
        self.assertIn("try again", fmt.render(r))

    def test_llama_down_still_works(self):
        r = CK.check("USDC", fetch=fake(fail=("llama",)))
        self.assertTrue(r["ok"])
        self.assertTrue(any("DefiLlama" in e for e in r["errors"]))

    def test_source_gap_note(self):
        llama = {"2": {"id": "2", "price": 0.95}}
        r = CK.check("USDC", fetch=fake(llama=llama))
        self.assertTrue(any("differ" in n for n in r["notes"]))

    def test_overview(self):
        prices = {c["mint"]: 0.9995 for c in C.COINS}
        prices[EURC] = 1.07
        prices[USDY] = 1.15
        r = CK.check("", fetch=fake(prices=prices))
        self.assertEqual(r["kind"], "overview")
        self.assertTrue(r["ok"])
        self.assertEqual(len(r["coins"]), len(C.COINS))
        text = fmt.render(r)
        self.assertIn("all main stablecoins", text)
        self.assertIn("yield token", text)
        self.assertLessEqual(len(text), 4096)

    def test_overview_all_down(self):
        r = CK.overview(fetch=fake(fail=("prices", "llama")))
        self.assertFalse(r["ok"])
        self.assertIn("try again", fmt.render(r))

    def test_simple_hides_technical(self):
        r = CK.check("USDC", fetch=fake())
        self.assertIn("Technical details", fmt.render(r))
        self.assertNotIn("Technical details", fmt.render(r, technical=False))


class TestLabelSafe(unittest.TestCase):
    def test_names_sanitized(self):
        r = CK.check("USDC", fetch=fake())
        text = fmt.render(r)
        self.assertNotIn("@evil", text)
        self.assertNotIn("http", text)
        self.assertEqual(fmt.safe_text("a.b"), "a[.]b")
        self.assertEqual(fmt.safe_text("x\u202ey"), "x[U+202E]y")

    def test_usage(self):
        u = fmt.usage()
        self.assertIn("/peg USDC", u)
        self.assertIn("/stablepeg", u)


class _Resp(io.BytesIO):
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class TestNet(unittest.TestCase):
    def setUp(self):
        NET.clear_cache()

    def test_rejects_non_allowlisted(self):
        for url in ("http://lite-api.jup.ag/x", "https://evil.example/x", "https://lite-api.jup.ag.evil.com/x",
                    "https://user@lite-api.jup.ag/x", "file:///etc/passwd"):
            with self.assertRaises(NET.NetError, msg=url):
                NET.get_json(url)

    def test_get_json_and_cache(self):
        calls = []

        def fake_open(req, timeout=None):
            calls.append(req.full_url)
            return _Resp(json.dumps({"ok": 1}).encode())

        with mock.patch.object(NET._opener, "open", side_effect=fake_open):
            self.assertEqual(NET.get_json("https://lite-api.jup.ag/price/v3?ids=x"), {"ok": 1})
            NET.get_json("https://lite-api.jup.ag/price/v3?ids=x")
        self.assertEqual(len(calls), 1)

    def test_network_error_becomes_neterror(self):
        with mock.patch.object(NET._opener, "open", side_effect=urllib.error.URLError("boom")):
            with self.assertRaises(NET.NetError):
                NET.get_json("https://stablecoins.llama.fi/stablecoins?includePrices=true")

    def test_size_cap(self):
        with mock.patch.object(NET, "MAX_BYTES", 10), \
                mock.patch.object(NET._opener, "open", return_value=_Resp(b"x" * 100)):
            with self.assertRaises(NET.NetError):
                NET.get_json("https://lite-api.jup.ag/big")

    def test_bad_json(self):
        with mock.patch.object(NET._opener, "open", return_value=_Resp(b"not json")):
            with self.assertRaises(NET.NetError):
                NET.get_json("https://lite-api.jup.ag/bad")

    def test_redirect_refused(self):
        h = NET._NoRedirect()
        with self.assertRaises(NET.NetError):
            h.redirect_request(None, None, 302, "moved", {}, "https://evil.example/")

    def test_search_query_validation(self):
        with self.assertRaises(NET.NetError):
            NET.jup_search("bad query&x=1")

    def test_jup_prices_parses(self):
        body = {USDC: {"usdPrice": 0.9997, "liquidity": 5, "priceChange24h": 0.1}}
        with mock.patch.object(NET._opener, "open", return_value=_Resp(json.dumps(body).encode())):
            out = NET.jup_prices([USDC, "bad mint"])
        self.assertEqual(out[USDC]["usdPrice"], 0.9997)


class TestCli(unittest.TestCase):
    def test_cli_json(self):
        import cli
        buf = io.StringIO()
        with mock.patch.object(cli, "run_check", return_value={"ok": True, "kind": "overview", "coins": []}), \
                mock.patch("sys.stdout", buf):
            rc = cli.main(["--json"])
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(buf.getvalue())["kind"], "overview")


if __name__ == "__main__":
    unittest.main()
