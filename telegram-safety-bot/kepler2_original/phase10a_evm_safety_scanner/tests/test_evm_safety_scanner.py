"""Unit tests for the Phase 10A EVM Safety Scanner (mocked network, no live calls)."""
import ast
import copy
import io
import json
import os
import socket
import sys
import unittest
import urllib.error
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from evm_safety_scanner import (TTLCache, clear_cache, count_emojis, find_banned_words, format_evm_result,
                                handle_evm_command, is_valid_evm_address, normalize_chain_hint, scan_evm_token,
                                tax_to_pct)
from evm_safety_scanner import scanner as S
from evm_safety_scanner.cli import main as cli_main
from evm_safety_scanner.formatter import NFA, USAGE

ADDR = "0x1111111111111111111111111111111111111111"
BASE_USDC = "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913"
PEPE = "0x6982508145454Ce325dDbE47a25d4ec3d2311933"
SOL_CA = "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH"


# ---------------------------------------------------------------- helpers
class FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def http_error(code):
    return urllib.error.HTTPError("http://x", code, "err", {}, None)


def clean_goplus(**over):
    g = {
        "token_name": "Clean Coin", "token_symbol": "CLEAN",
        "is_honeypot": "0", "cannot_buy": "0", "cannot_sell_all": "0", "trading_cooldown": "0",
        "transfer_pausable": "0", "is_blacklisted": "0", "slippage_modifiable": "0",
        "buy_tax": "0", "sell_tax": "0", "transfer_tax": "0",
        "is_mintable": "0", "is_proxy": "0", "hidden_owner": "0", "can_take_back_ownership": "0",
        "owner_change_balance": "0", "selfdestruct": "0", "is_open_source": "1",
        "owner_address": "0x0000000000000000000000000000000000000000",
        "holder_count": "1234",
        "holders": [{"address": "0x2222222222222222222222222222222222222222", "percent": "0.05", "is_contract": 0}],
        "lp_holder_count": "3",
        "lp_holders": [
            {"address": "0x000000000000000000000000000000000000dead", "percent": "0.90", "is_locked": 0},
            {"address": "0x3333333333333333333333333333333333333333", "percent": "0.05", "is_locked": 1},
            {"address": "0x4444444444444444444444444444444444444444", "percent": "0.05", "is_locked": 0},
        ],
    }
    g.update(over)
    return g


def goplus_body(entry, addr=ADDR, code=1):
    return {"code": code, "message": "OK", "result": {addr.lower(): entry} if entry is not None else {}}


def pair(chain="ethereum", addr=ADDR, liq=500000.0, dex="uniswap", symbol="CLEAN"):
    return {"chainId": chain, "dexId": dex, "pairAddress": "0x" + "a" * 40,
            "baseToken": {"address": addr, "name": symbol + " Token", "symbol": symbol},
            "quoteToken": {"address": "0x" + "b" * 40, "name": "Wrapped", "symbol": "WETH"},
            "priceUsd": "0.0123", "liquidity": {"usd": liq}, "volume": {"h24": 45678.9},
            "priceChange": {"h24": -1.2}, "pairCreatedAt": 1700000000000, "fdv": 1000000}


def dex_body(pairs):
    return {"schemaVersion": "1.0.0", "pairs": pairs}


class FakeNet:
    """Routes URLs to canned responses; records calls. A route value may be a dict, an exception, or a callable."""

    def __init__(self, dex=None, goplus=None):
        self.dex = dex
        self.goplus = goplus or {}
        self.calls = []

    def __call__(self, url, timeout=None):
        self.calls.append(url)
        if "dexscreener.com" in url:
            r = self.dex
        elif "gopluslabs.io" in url:
            cid = url.split("/token_security/")[1].split("?")[0]
            r = self.goplus.get(cid)
        else:
            raise AssertionError("unexpected url " + url)
        if isinstance(r, BaseException):
            raise r
        if callable(r):
            return r(url)
        if r is None:
            if "gopluslabs" in url:
                return {"code": 1, "message": "OK", "result": {}}
            return {"pairs": None}
        return copy.deepcopy(r)

    def goplus_calls(self):
        return [u for u in self.calls if "gopluslabs" in u]


def scan(net, addr=ADDR, chain=None, cache=None, **kw):
    return scan_evm_token(addr, chain=chain, getter=net, cache=cache if cache is not None else TTLCache(), **kw)


def std_net(entry=None, chain="ethereum", pairs=None, cid="1"):
    return FakeNet(dex=dex_body(pairs if pairs is not None else [pair(chain)]),
                   goplus={cid: goplus_body(entry if entry is not None else clean_goplus())})


# ---------------------------------------------------------------- validation
class TestValidation(unittest.TestCase):
    def test_valid_addresses(self):
        self.assertTrue(is_valid_evm_address(BASE_USDC))
        self.assertTrue(is_valid_evm_address(PEPE.lower()))
        self.assertTrue(is_valid_evm_address("  " + PEPE + " "))

    def test_invalid_addresses(self):
        for bad in ["", "0x123", "0x" + "g" * 40, "0x" + "1" * 39, "0x" + "1" * 41, PEPE[2:], SOL_CA, None, 5]:
            self.assertFalse(is_valid_evm_address(bad), bad)

    def test_solana_address_rejected_with_hint(self):
        net = FakeNet()
        res = scan(net, SOL_CA)
        self.assertFalse(res.ok)
        self.assertEqual(res.error_kind, "invalid_address")
        self.assertIn("Solana", res.error)
        self.assertIn("/scan", res.error)
        self.assertEqual(net.calls, [])
        txt = format_evm_result(res)
        self.assertIn("/evm", txt)

    def test_invalid_input_no_network(self):
        net = FakeNet()
        res = scan(net, "hello")
        self.assertEqual(res.status, "yellow")
        self.assertEqual(net.calls, [])

    def test_seed_phrase_not_echoed(self):
        words = "alpha bravo charlie delta echo foxtrot golf hotel india juliet kilo lima"
        res = scan(FakeNet(), words)
        self.assertEqual(res.error_kind, "secret_like_input")
        txt = format_evm_result(res)
        self.assertNotIn("foxtrot", txt)
        self.assertIn("seed phrase", txt)

    def test_unknown_chain_hint(self):
        net = FakeNet()
        res = scan(net, ADDR, chain="polygon")
        self.assertEqual(res.error_kind, "unknown_chain")
        self.assertEqual(net.calls, [])

    def test_chain_hint_aliases(self):
        for h, cid in [("eth", "1"), ("Ethereum", "1"), ("base", "8453"), ("BASE", "8453"), ("bsc", "56"),
                       ("bnb", "56"), ("arb", "42161"), ("arbitrum", "42161"), ("42161", "42161")]:
            self.assertEqual(normalize_chain_hint(h), cid, h)
        self.assertIsNone(normalize_chain_hint("sol"))

    def test_explorer_and_dexscreener_links(self):
        net = std_net(chain="base", cid="8453")
        res = scan(net, "https://basescan.org/token/" + ADDR)
        self.assertEqual(res.chain_id, "8453")
        self.assertEqual(res.chain_source, "hint")
        net = std_net()
        res = scan(net, "https://dexscreener.com/ethereum/" + ADDR)
        self.assertEqual(res.address, ADDR)
        self.assertTrue(res.ok)


# ---------------------------------------------------------------- chains
class TestChains(unittest.TestCase):
    def test_all_four_chains_with_hint(self):
        for hint, cid, slug in [("eth", "1", "ethereum"), ("base", "8453", "base"), ("bsc", "56", "bsc"),
                                ("arb", "42161", "arbitrum")]:
            net = std_net(chain=slug, cid=cid)
            res = scan(net, ADDR, chain=hint)
            self.assertTrue(res.ok, hint)
            self.assertEqual(res.chain_id, cid)
            self.assertEqual(res.status, "green", (hint, res.yellow_flags, res.notes))
            self.assertTrue(any("/token_security/%s?" % cid in u for u in net.goplus_calls()), hint)
            self.assertEqual(res.market["chain"], S.CHAINS[cid]["name"])

    def test_auto_detect_from_dexscreener(self):
        for slug, cid in [("ethereum", "1"), ("base", "8453"), ("bsc", "56"), ("arbitrum", "42161")]:
            net = std_net(chain=slug, cid=cid)
            res = scan(net, ADDR)
            self.assertEqual(res.chain_id, cid)
            self.assertEqual(res.chain_source, "dexscreener")
            self.assertEqual(len(net.goplus_calls()), 1)

    def test_auto_detect_picks_deepest_chain_and_notes_others(self):
        net = FakeNet(dex=dex_body([pair("base", liq=1000), pair("ethereum", liq=90000)]),
                      goplus={"1": goplus_body(clean_goplus())})
        cache = TTLCache()
        res = scan(net, ADDR, cache=cache)
        self.assertEqual(res.chain_id, "1")
        self.assertTrue(any("more than one chain" in n for n in res.info))
        self.assertEqual(res.status, "green")
        self.assertEqual(len(cache), 0)  # ambiguous chain choice is not cached under "auto"

    def test_auto_detect_falls_back_to_goplus_probe(self):
        net = FakeNet(dex={"pairs": None}, goplus={"56": goplus_body(clean_goplus())})
        res = scan(net, ADDR)
        self.assertEqual(res.chain_id, "56")
        self.assertEqual(res.chain_source, "goplus_probe")
        self.assertEqual(res.sources["goplus"], "ok")

    def test_auto_detect_not_found_anywhere(self):
        net = FakeNet(dex={"pairs": []}, goplus={})
        res = scan(net, ADDR)
        self.assertFalse(res.ok)
        self.assertEqual(res.status, "yellow")
        self.assertEqual(res.error_kind, "not_found")
        self.assertIn("chain hint", format_evm_result(res))

    def test_unsupported_dex_chains_ignored(self):
        net = FakeNet(dex=dex_body([pair("polygon", liq=9e9), pair("base", liq=10)]),
                      goplus={"8453": goplus_body(clean_goplus())})
        res = scan(net, ADDR)
        self.assertEqual(res.chain_id, "8453")

    def test_quote_token_pairs_not_used_for_detection(self):
        p = pair("bsc", liq=5e8)
        p["baseToken"], p["quoteToken"] = p["quoteToken"], {"address": ADDR, "name": "X", "symbol": "X"}
        net = FakeNet(dex=dex_body([p, pair("arbitrum", liq=100)]), goplus={"42161": goplus_body(clean_goplus())})
        res = scan(net, ADDR)
        self.assertEqual(res.chain_id, "42161")


# ---------------------------------------------------------------- risk flags
class TestRiskFlags(unittest.TestCase):
    def run_with(self, **over):
        return scan(std_net(clean_goplus(**over)), chain="eth")

    def test_clean_is_green(self):
        res = self.run_with()
        self.assertEqual(res.status, "green")
        self.assertFalse(res.partial)
        self.assertEqual(res.verdict, "LOWER RISK")

    def test_honeypot_red(self):
        res = self.run_with(is_honeypot="1")
        self.assertEqual(res.status, "red")
        self.assertTrue(any("Honeypot" in f for f in res.red_flags))

    def test_cannot_sell_all_and_cannot_buy_red(self):
        self.assertEqual(self.run_with(cannot_sell_all="1").status, "red")
        self.assertEqual(self.run_with(cannot_buy="1").status, "red")

    def test_selfdestruct_and_owner_change_balance_red(self):
        self.assertEqual(self.run_with(selfdestruct="1").status, "red")
        self.assertEqual(self.run_with(owner_change_balance="1").status, "red")

    def test_hidden_owner(self):
        self.assertEqual(self.run_with(hidden_owner="1").status, "yellow")
        self.assertEqual(self.run_with(hidden_owner="1", is_mintable="1").status, "red")

    def test_tax_conversion(self):
        self.assertEqual(tax_to_pct("0.05"), 5.0)
        self.assertEqual(tax_to_pct("0.25"), 25.0)
        self.assertEqual(tax_to_pct("0"), 0.0)
        self.assertEqual(tax_to_pct("1"), 100.0)
        self.assertIsNone(tax_to_pct(""))
        self.assertIsNone(tax_to_pct(None))
        self.assertIsNone(tax_to_pct("abc"))

    def test_tax_levels(self):
        res = self.run_with(buy_tax="0.05")
        self.assertEqual(res.status, "yellow")
        self.assertEqual(res.security["buy_tax_pct"], 5.0)
        self.assertTrue(any("Buy tax is 5%" in f for f in res.yellow_flags))
        self.assertEqual(self.run_with(sell_tax="0.049").status, "green")
        res = self.run_with(sell_tax="0.25")
        self.assertEqual(res.status, "red")
        self.assertEqual(self.run_with(buy_tax="0.10").status, "yellow")
        self.assertEqual(self.run_with(buy_tax="0.99").status, "red")

    def test_moderate_flags_yellow(self):
        for over in [dict(is_mintable="1"), dict(is_proxy="1"), dict(is_open_source="0"),
                     dict(can_take_back_ownership="1"), dict(transfer_pausable="1"), dict(is_blacklisted="1"),
                     dict(trading_cooldown="1"), dict(slippage_modifiable="1")]:
            res = self.run_with(**over)
            self.assertEqual(res.status, "yellow", over)
            self.assertFalse(res.partial, over)

    def test_red_beats_yellow(self):
        res = self.run_with(is_mintable="1", is_honeypot="1")
        self.assertEqual(res.status, "red")
        self.assertTrue(res.yellow_flags)

    def test_lp_locked_and_burned(self):
        res = self.run_with()
        self.assertAlmostEqual(res.security["lp_burned_pct"], 90.0)
        self.assertAlmostEqual(res.security["lp_locked_pct"], 5.0)
        self.assertAlmostEqual(res.security["lp_locked_or_burned_pct"], 95.0)
        unlocked = [{"address": "0x5555555555555555555555555555555555555555", "percent": "0.8", "is_locked": 0},
                    {"address": "0x000000000000000000000000000000000000dead", "percent": "0.2", "is_locked": 0}]
        res = self.run_with(lp_holders=unlocked)
        self.assertEqual(res.status, "yellow")
        self.assertTrue(any("LP mostly unlocked" in f for f in res.yellow_flags))

    def test_top_holder_concentration_skips_burn(self):
        res = self.run_with(holders=[{"address": "0x000000000000000000000000000000000000dead", "percent": "0.9"},
                                     {"address": "0x6666666666666666666666666666666666666666", "percent": "0.07"}])
        self.assertAlmostEqual(res.security["top_holder_pct"], 7.0)
        self.assertEqual(res.status, "green")
        res = self.run_with(holders=[{"address": "0x6666666666666666666666666666666666666666", "percent": "0.35"}])
        self.assertEqual(res.status, "yellow")
        self.assertTrue(any("Top holder owns 35%" in f for f in res.yellow_flags))

    def test_owner_renounced_detection(self):
        self.assertTrue(self.run_with().security["owner_renounced"])
        res = self.run_with(owner_address="0x000000000000000000000000000000000000dEaD")
        self.assertTrue(res.security["owner_renounced"])
        res = self.run_with(owner_address="0x7777777777777777777777777777777777777777")
        self.assertFalse(res.security["owner_renounced"])
        self.assertIn("still active", format_evm_result(res))

    def test_low_liquidity_yellow(self):
        net = FakeNet(dex=dex_body([pair(liq=250.0)]), goplus={"1": goplus_body(clean_goplus())})
        res = scan(net, chain="eth")
        self.assertEqual(res.status, "yellow")
        self.assertTrue(any("low DEX liquidity" in f for f in res.yellow_flags))

    def test_market_fields_parsed(self):
        res = self.run_with()
        mk = res.market
        self.assertEqual(mk["dex"], "uniswap")
        self.assertEqual(mk["price_usd"], 0.0123)
        self.assertEqual(mk["liquidity_usd"], 500000.0)
        self.assertEqual(mk["volume_24h_usd"], 45678.9)
        self.assertGreater(mk["pair_age_days"], 100)
        self.assertEqual(mk["quote_symbol"], "WETH")


# ---------------------------------------------------------------- partial / degraded
class TestPartialHonestYellow(unittest.TestCase):
    def assert_partial_yellow_uncached(self, net, cache):
        res = scan(net, chain="eth", cache=cache)
        self.assertEqual(res.status, "yellow", (res.status, res.notes))
        self.assertTrue(res.partial)
        self.assertNotEqual(res.status, "green")
        self.assertEqual(len(cache), 0)
        return res

    def test_goplus_429_http(self):
        cache = TTLCache()
        net = FakeNet(dex=dex_body([pair()]))
        with mock.patch("urllib.request.urlopen", side_effect=http_error(429)):
            res = scan_evm_token(ADDR, chain="eth", cache=cache)
        self.assertEqual(res.status, "yellow")
        self.assertTrue(res.partial)
        self.assertEqual(res.sources["goplus"], "rate_limited")
        self.assertEqual(len(cache), 0)

    def test_goplus_code_4029(self):
        cache = TTLCache()
        net = FakeNet(dex=dex_body([pair()]), goplus={"1": {"code": 4029, "message": "too many", "result": None}})
        res = self.assert_partial_yellow_uncached(net, cache)
        self.assertEqual(res.sources["goplus"], "rate_limited")

    def test_dexscreener_429(self):
        cache = TTLCache()
        net = FakeNet(dex=S.FetchError("rate_limited", "429", 429), goplus={"1": goplus_body(clean_goplus())})
        res = self.assert_partial_yellow_uncached(net, cache)
        self.assertEqual(res.sources["dexscreener"], "rate_limited")
        self.assertTrue(res.security)  # GoPlus still shown

    def test_timeouts(self):
        cache = TTLCache()
        net = FakeNet(dex=dex_body([pair()]), goplus={"1": S.FetchError("timeout", "slow")})
        res = self.assert_partial_yellow_uncached(net, cache)
        self.assertEqual(res.sources["goplus"], "timeout")
        net = FakeNet(dex=S.FetchError("timeout", "slow"), goplus={"1": goplus_body(clean_goplus())})
        self.assert_partial_yellow_uncached(net, cache)

    def test_real_timeout_classification(self):
        with mock.patch("urllib.request.urlopen", side_effect=socket.timeout("timed out")):
            with self.assertRaises(S.FetchError) as cm:
                S.get_json("https://example.invalid/x")
        self.assertEqual(cm.exception.kind, "timeout")
        with mock.patch("urllib.request.urlopen", side_effect=urllib.error.URLError(socket.timeout("timed out"))):
            with self.assertRaises(S.FetchError) as cm:
                S.get_json("https://example.invalid/x")
        self.assertEqual(cm.exception.kind, "timeout")

    def test_http_500_and_bad_json(self):
        with mock.patch("urllib.request.urlopen", side_effect=http_error(500)):
            with self.assertRaises(S.FetchError) as cm:
                S.get_json("https://example.invalid/x")
        self.assertEqual(cm.exception.kind, "http_error")
        with mock.patch("urllib.request.urlopen", return_value=FakeResp(b"<html>nope")):
            with self.assertRaises(S.FetchError) as cm:
                S.get_json("https://example.invalid/x")
        self.assertEqual(cm.exception.kind, "bad_json")
        with mock.patch("urllib.request.urlopen", return_value=FakeResp(json.dumps({"a": 1}).encode())):
            self.assertEqual(S.get_json("https://example.invalid/x"), {"a": 1})

    def test_network_error_both_sources(self):
        cache = TTLCache()
        net = FakeNet(dex=S.FetchError("network", "down"), goplus={"1": S.FetchError("network", "down")})
        res = self.assert_partial_yellow_uncached(net, cache)
        self.assertFalse(res.ok)
        txt = format_evm_result(res)
        self.assertIn("🟡", txt)

    def test_missing_core_fields_partial(self):
        cache = TTLCache()
        entry = clean_goplus()
        del entry["is_honeypot"]
        net = FakeNet(dex=dex_body([pair()]), goplus={"1": goplus_body(entry)})
        res = self.assert_partial_yellow_uncached(net, cache)
        self.assertTrue(any("partial" in n for n in res.notes))

    def test_missing_taxes_partial(self):
        cache = TTLCache()
        entry = clean_goplus(buy_tax="", sell_tax="")
        net = FakeNet(dex=dex_body([pair()]), goplus={"1": goplus_body(entry)})
        self.assert_partial_yellow_uncached(net, cache)

    def test_goplus_no_result_partial(self):
        cache = TTLCache()
        net = FakeNet(dex=dex_body([pair()]), goplus={"1": {"code": 1, "message": "OK", "result": {}}})
        res = self.assert_partial_yellow_uncached(net, cache)
        self.assertEqual(res.sources["goplus"], "not_found")
        self.assertTrue(res.market)

    def test_no_dex_pair_on_chain_partial(self):
        cache = TTLCache()
        net = FakeNet(dex=dex_body([pair("base")]), goplus={"1": goplus_body(clean_goplus())})
        self.assert_partial_yellow_uncached(net, cache)

    def test_red_stays_red_when_partial(self):
        net = FakeNet(dex=S.FetchError("timeout", "slow"), goplus={"1": goplus_body(clean_goplus(is_honeypot="1"))})
        cache = TTLCache()
        res = scan(net, chain="eth", cache=cache)
        self.assertEqual(res.status, "red")
        self.assertTrue(res.partial)
        self.assertEqual(len(cache), 0)

    def test_partial_then_recovery_refetches(self):
        cache = TTLCache()
        bad = FakeNet(dex=dex_body([pair()]), goplus={"1": S.FetchError("rate_limited", "429", 429)})
        self.assertEqual(scan(bad, chain="eth", cache=cache).status, "yellow")
        good = std_net()
        res = scan(good, chain="eth", cache=cache)
        self.assertEqual(res.status, "green")
        self.assertFalse(res.cached)
        self.assertTrue(good.calls)


# ---------------------------------------------------------------- caching
class TestCache(unittest.TestCase):
    def test_complete_result_cached(self):
        cache = TTLCache()
        net = std_net()
        r1 = scan(net, chain="eth", cache=cache)
        self.assertFalse(r1.cached)
        n = len(net.calls)
        r2 = scan(net, chain="eth", cache=cache)
        self.assertTrue(r2.cached)
        self.assertEqual(len(net.calls), n)
        self.assertEqual(r2.status, "green")

    def test_complete_yellow_and_red_cached(self):
        for over, want in [(dict(is_mintable="1"), "yellow"), (dict(is_honeypot="1"), "red")]:
            cache = TTLCache()
            net = std_net(clean_goplus(**over))
            self.assertEqual(scan(net, chain="eth", cache=cache).status, want)
            self.assertTrue(scan(net, chain="eth", cache=cache).cached)

    def test_auto_and_hint_share_cache(self):
        cache = TTLCache()
        net = std_net()
        scan(net, cache=cache)  # auto -> chain 1
        r = scan(net, chain="eth", cache=cache)
        self.assertTrue(r.cached)

    def test_ttl_expiry(self):
        t = [1000.0]
        cache = TTLCache(ttl=600, clock=lambda: t[0])
        net = std_net()
        scan(net, chain="eth", cache=cache)
        t[0] += 599
        self.assertTrue(scan(net, chain="eth", cache=cache).cached)
        t[0] += 2
        self.assertFalse(scan(net, chain="eth", cache=cache).cached)

    def test_cached_copy_is_independent(self):
        cache = TTLCache()
        net = std_net()
        scan(net, chain="eth", cache=cache)
        r = scan(net, chain="eth", cache=cache)
        r.red_flags.append("mutated")
        r2 = scan(net, chain="eth", cache=cache)
        self.assertNotIn("mutated", r2.red_flags)

    def test_use_cache_false(self):
        cache = TTLCache()
        net = std_net()
        scan(net, chain="eth", cache=cache)
        self.assertFalse(scan(net, chain="eth", cache=cache, use_cache=False).cached)

    def test_module_cache_clear(self):
        clear_cache()
        self.assertEqual(len(S._CACHE), 0)


# ---------------------------------------------------------------- formatting / voice
def all_outputs():
    outs = [USAGE]
    cases = [
        std_net(),
        std_net(clean_goplus(is_honeypot="1", sell_tax="0.30")),
        std_net(clean_goplus(is_mintable="1", buy_tax="0.07")),
        FakeNet(dex=dex_body([pair()]), goplus={"1": S.FetchError("rate_limited", "The public API is rate-limiting requests right now (HTTP 429).", 429)}),
        FakeNet(dex=S.FetchError("timeout", "The public API took too long to answer (timeout)."), goplus={"1": goplus_body(clean_goplus())}),
        FakeNet(dex=dex_body([pair("base"), pair("bsc")]), goplus={"8453": goplus_body(clean_goplus()), "56": goplus_body(clean_goplus())}),
    ]
    for net in cases:
        outs.append(format_evm_result(scan(net)))
    for bad in [SOL_CA, "junk", "polygon"]:
        outs.append(handle_evm_command("/evm " + bad))
    outs.append(handle_evm_command("/evm"))
    outs.append(format_evm_result(scan(FakeNet(dex=S.FetchError("network", "x"), goplus={"1": S.FetchError("network", "x")}), chain="eth")))
    return outs


class TestFormatter(unittest.TestCase):
    def test_layout_plain_top_technical_below_nfa(self):
        txt = format_evm_result(scan(std_net(clean_goplus(is_honeypot="1"))))
        top, _, rest = txt.partition("── Technical Details")
        self.assertIn("🔴 Status: HIGH RISK / DANGER", top)
        self.assertIn("Honeypot", top)
        self.assertIn("Taxes", rest)
        self.assertIn("Not financial advice (NFA)", txt)
        self.assertTrue(txt.rstrip().endswith(NFA))

    def test_three_plus_emojis_everywhere(self):
        for o in all_outputs():
            self.assertGreaterEqual(count_emojis(o), 3, o)

    def test_banned_phrases_everywhere(self):
        for o in all_outputs():
            self.assertEqual(find_banned_words(o), [], o)

    def test_banned_words_in_source_literals(self):
        pkg = os.path.join(ROOT, "evm_safety_scanner")
        for fn in os.listdir(pkg):
            if not fn.endswith(".py") or fn == "safety_words.py":
                continue
            with open(os.path.join(pkg, fn), encoding="utf-8") as fh:
                tree = ast.parse(fh.read())
            for node in ast.walk(tree):
                if isinstance(node, ast.Constant) and isinstance(node.value, str):
                    self.assertEqual(find_banned_words(node.value), [], (fn, node.value[:60]))

    def test_green_yellow_badges(self):
        self.assertIn("🟢 Status: LOWER RISK", format_evm_result(scan(std_net())))
        self.assertIn("🟡 Status: CAUTION", format_evm_result(scan(std_net(clean_goplus(is_proxy="1")))))
        net = FakeNet(dex=dex_body([pair()]), goplus={"1": S.FetchError("timeout", "slow")})
        txt = format_evm_result(scan(net))
        self.assertIn("🟡 Status: CAUTION / PARTIAL DATA", txt)
        self.assertNotIn("🟢 Status", txt)

    def test_taxes_shown_as_percent(self):
        txt = format_evm_result(scan(std_net(clean_goplus(buy_tax="0.05", sell_tax="0.03"))))
        self.assertIn("buy 5%", txt)
        self.assertIn("sell 3%", txt)

    def test_attacker_token_name_sanitized(self):
        res = scan(std_net(clean_goplus(token_symbol="@evil https://x.io", token_name="<b>n</b>")))
        txt = format_evm_result(res)
        self.assertNotIn("@evil", txt)
        self.assertNotIn("https://x.io", txt)

    def test_output_under_telegram_limit(self):
        for o in all_outputs():
            self.assertLess(len(o), 4096)


# ---------------------------------------------------------------- command handler / cli
class TestHandler(unittest.TestCase):
    def test_not_our_command(self):
        self.assertIsNone(handle_evm_command("/scan abc"))
        self.assertIsNone(handle_evm_command("hello"))
        self.assertIsNone(handle_evm_command(""))

    def test_usage(self):
        self.assertEqual(handle_evm_command("/evm"), USAGE)
        self.assertEqual(handle_evm_command("/evm help"), USAGE)
        self.assertIn("/evm base", USAGE)

    def test_command_forms(self):
        net = std_net(chain="base", cid="8453")
        with mock.patch.object(S, "get_json", net):
            clear_cache()
            for text in ["/evm base " + ADDR, "/evm@CostcoCatBot base " + ADDR, "/evm " + ADDR + " base",
                         "/EVM BASE " + ADDR]:
                clear_cache()
                txt = handle_evm_command(text)
                self.assertIn("on Base", txt, text)
                self.assertIn("your chain hint", txt, text)
            clear_cache()
            txt = handle_evm_command("/evm " + ADDR)
            self.assertIn("auto-detected", txt)
        clear_cache()

    def test_handler_never_raises(self):
        with mock.patch.object(S, "fetch_dexscreener", side_effect=RuntimeError("boom")):
            txt = handle_evm_command("/evm eth " + ADDR)
        self.assertIn("🟡", txt)

    def test_cli(self):
        net = std_net()
        with mock.patch.object(S, "get_json", net), mock.patch("sys.stdout", new_callable=io.StringIO) as out:
            clear_cache()
            rc = cli_main(["eth", ADDR])
        self.assertEqual(rc, 0)
        self.assertIn("EVM Safety Check", out.getvalue())
        with mock.patch("sys.stdout", new_callable=io.StringIO):
            self.assertEqual(cli_main([SOL_CA]), 2)
            self.assertEqual(cli_main([]), 2)
        with mock.patch.object(S, "get_json", std_net()), mock.patch("sys.stdout", new_callable=io.StringIO) as out:
            clear_cache()
            cli_main([ADDR, "--json"])
            self.assertEqual(json.loads(out.getvalue())["chain_id"], "1")
        clear_cache()


class TestStdlibOnly(unittest.TestCase):
    def test_only_stdlib_imports(self):
        allowed = set(sys.stdlib_module_names)
        pkg = os.path.join(ROOT, "evm_safety_scanner")
        for fn in os.listdir(pkg):
            if not fn.endswith(".py"):
                continue
            with open(os.path.join(pkg, fn), encoding="utf-8") as fh:
                tree = ast.parse(fh.read())
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for a in node.names:
                        self.assertIn(a.name.split(".")[0], allowed, (fn, a.name))
                elif isinstance(node, ast.ImportFrom) and node.level == 0:
                    self.assertIn((node.module or "").split(".")[0], allowed, (fn, node.module))


if __name__ == "__main__":
    unittest.main()
