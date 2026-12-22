"""Unit tests for the Phase 9 Market Safety Board (mocked network, no live calls)."""
import base64
import io
import json
import os
import socket
import sys
import unittest
import urllib.error
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from market_safety_board import (fetch_fees, fetch_funding, fetch_pegs, find_banned_words, format_fees,
                                 format_funding, format_pegs, handle_command, peg_status, validate_ca)
from market_safety_board import fees as fees_mod
from market_safety_board import net
from market_safety_board.solana import b58decode, b58encode, find_program_address, is_on_curve

PUMP_STD = "3gXwGTogQwMtWR1KtsABnuGrDBTZ49sNDGUmspwspump"
PUMP_SHARED = "64LN752u12vdQffbL2LMys6NJM9rWArR7AjB6sQZpump"
CCAT = "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH"


# ---------------------------------------------------------------- helpers
class FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def http_error(code):
    return urllib.error.HTTPError("http://x", code, "err", {}, None)


def urlopen_json(obj):
    return lambda req, timeout=None: FakeResp(json.dumps(obj).encode())


def urlopen_raw(raw):
    return lambda req, timeout=None: FakeResp(raw)


def urlopen_raise(exc):
    def f(req, timeout=None):
        raise exc
    return f


def llama(assets):
    return {"peggedAssets": assets, "chains": []}


def stable(sym, price, circ=1e9, name=None, peg="peggedUSD"):
    return {"symbol": sym, "name": name or sym, "price": price, "pegType": peg, "circulating": {"peggedUSD": circ}}


NORMAL_STABLES = [stable("USDT", 0.9992, 1.7e11, "Tether"), stable("USDC", 0.9998, 6.9e10, "USD Coin"),
                  stable("USDS", 0.9999, 4.4e9, "Sky Dollar"), stable("USDS", None, 2.7e8, "ARQ USDs"),
                  stable("DAI", 0.9999, 3.5e9, "Dai"), stable("FDUSD", 0.998, 2.5e8, "First Digital USD"),
                  stable("PYUSD", 0.9995, 2.5e9, "PayPal USD"), stable("USDe", 0.9998, 4.7e9, "Ethena USDe"),
                  stable("USD1", 0.9985, 1.9e9), stable("RLUSD", 0.9999, 3e9), stable("USDG", 0.9998, 2.5e9)]


def hl(markets):
    uni, ctx = [], []
    for name, funding, oi, px, delisted in markets:
        u = {"name": name, "maxLeverage": 10}
        if delisted:
            u["isDelisted"] = True
        uni.append(u)
        ctx.append({"funding": funding, "openInterest": oi, "markPx": px, "dayNtlVlm": "1000000"})
    return [{"universe": uni, "marginTables": []}, ctx]


NORMAL_HL = hl([("BTC", "0.0000125", "47000", "46000", False), ("ETH", "0.0000125", "300000", "3800", False),
                ("SOL", "-0.000005", "1500000", "180", False), ("WIF", "0.00003", "10000000", "1.5", False),
                ("OLD", "0.01", "1000000", "1", True)])


def acct(owner, data=None, lamports=1000):
    if data is None and owner is None:
        return None
    return {"owner": owner, "lamports": lamports, "data": [base64.b64encode(data or b"").decode(), "base64"],
            "executable": False}


def bonding_curve(creator, complete=False, holder=False, cfbps=0, length=166):
    b = bytearray(fees_mod.BC_DISC)
    for v in (10**15, 30 * 10**9, 7 * 10**14, 10**9, 10**15):
        b += v.to_bytes(8, "little")
    b += bytes([1 if complete else 0])
    b += b58decode(creator)
    b += bytes([0, 0]) + b58decode(fees_mod.SYSTEM_PROGRAM)
    b += cfbps.to_bytes(8, "little") + bytes([0, 1 if holder else 0])
    b += bytes(max(0, length - len(b)))
    return bytes(b[:length]) if length < len(b) else bytes(b)


def pool_acct(coin_creator, holder=False, cfbps=0):
    b = bytearray(fees_mod.POOL_DISC) + bytes([255]) + (0).to_bytes(2, "little")
    for _ in range(6):
        b += b58decode(CCAT)
    b += (0).to_bytes(8, "little")
    b += b58decode(coin_creator)
    b += bytes([0, 0]) + (0).to_bytes(16, "little", signed=True)
    b += cfbps.to_bytes(8, "little") + bytes([0, 1 if holder else 0])
    b += bytes(30)
    return bytes(b)


def sharing(mint, holders, status=1):
    b = bytearray(fees_mod.SHARING_DISC) + bytes([255, 2, status]) + b58decode(mint)
    b += b58decode(holders[0][0]) + bytes([1])
    b += len(holders).to_bytes(4, "little")
    for a, bps in holders:
        b += b58decode(a) + bps.to_bytes(2, "little")
    return bytes(b) + bytes(1024 - len(b) - 8)


MINT_ACC = acct(fees_mod.TOKEN_2022_PROGRAM, bytes(82))
CREATOR = "C5TUkUFKEJnR6XGVgw7dbGrVBEqJMPjk4WfQkg6zC18f"
WALLET_B = "KpaMNaqJKVHCcr3M1cp8waQ1CdefFPuyPzVbE1waTja"


class RpcMock:
    """Maps derived PDAs to accounts for a given mint."""

    def __init__(self, mint, mint_acc=MINT_ACC, bc=None, pool=None, sc=None, vault_error=None, error=None):
        mb = b58decode(mint)
        self.mint = mint
        self.bc_pda = find_program_address([b"bonding-curve", mb], fees_mod.PUMP_PROGRAM)[0]
        pa = find_program_address([b"pool-authority", mb], fees_mod.PUMP_PROGRAM)[0]
        self.pool_pda = find_program_address([b"pool", (0).to_bytes(2, "little"), b58decode(pa), mb,
                                              b58decode(fees_mod.WSOL_MINT)], fees_mod.PUMPSWAP_PROGRAM)[0]
        self.sc_pda = find_program_address([b"sharing-config", mb], fees_mod.PUMP_FEES_PROGRAM)[0]
        self.accounts = {mint: mint_acc}
        if bc is not None:
            self.accounts[self.bc_pda] = acct(fees_mod.PUMP_PROGRAM, bc)
        if pool is not None:
            self.accounts[self.pool_pda] = acct(fees_mod.PUMPSWAP_PROGRAM, pool)
        if sc is not None:
            self.accounts[self.sc_pda] = acct(fees_mod.PUMP_FEES_PROGRAM, sc)
        self.vault_error = vault_error
        self.error = error
        self.calls = []

    def __call__(self, url, method, params, timeout=12.0):
        self.calls.append((url, method, params))
        if self.error:
            raise self.error
        keys = params[0]
        first_batch = self.mint in keys
        if not first_batch and self.vault_error:
            raise self.vault_error
        return {"context": {"slot": 1}, "value": [self.accounts.get(k) for k in keys]}


ALL_OUTPUTS = []


def keep(text):
    ALL_OUTPUTS.append(text)
    return text


# ---------------------------------------------------------------- Solana helpers
class TestSolanaHelpers(unittest.TestCase):
    def test_base58_roundtrip(self):
        for s in (PUMP_STD, CCAT, fees_mod.SYSTEM_PROGRAM, "1" * 5 + CCAT[5:]):
            self.assertEqual(b58encode(b58decode(s)), s)

    def test_known_pdas(self):
        mb = b58decode("9stanqrVUsQ2j7KxdEUXCN1EWes2eXi7hSQYJHRBpump")
        self.assertEqual(find_program_address([b"bonding-curve", mb], fees_mod.PUMP_PROGRAM)[0],
                         "9Bum3CHUA5ppyRFT896Zr8n5ctwk4jr4b4seGYZN4KvR")
        mb = b58decode(PUMP_SHARED)
        self.assertEqual(find_program_address([b"sharing-config", mb], fees_mod.PUMP_FEES_PROGRAM)[0],
                         "77UGeESfG7ts8JaZKqH51VhNnSPbByht4S5bSM9UHnmm")
        mb = b58decode("EXiQMqzNRBMwdC68e42ErHjWoQSQzXTwjYWDMXvTpump")
        pa = find_program_address([b"pool-authority", mb], fees_mod.PUMP_PROGRAM)[0]
        pool = find_program_address([b"pool", (0).to_bytes(2, "little"), b58decode(pa), mb,
                                     b58decode(fees_mod.WSOL_MINT)], fees_mod.PUMPSWAP_PROGRAM)[0]
        self.assertEqual(pool, "Cq8CazUVaL3hdFe2BHBTDRnVvrQh8GTqPj3BVP2GPWX3")

    def test_on_curve(self):
        self.assertTrue(is_on_curve(b58decode(CCAT)))  # a wallet address is on the curve
        pda = find_program_address([b"bonding-curve", b58decode(PUMP_STD)], fees_mod.PUMP_PROGRAM)[0]
        self.assertFalse(is_on_curve(b58decode(pda)))


# ---------------------------------------------------------------- pegs
class TestPegs(unittest.TestCase):
    def run_with(self, opener):
        with mock.patch("urllib.request.urlopen", opener):
            info = fetch_pegs()
            return info, keep(format_pegs(info))

    def test_normal(self):
        info, text = self.run_with(urlopen_json(llama(NORMAL_STABLES)))
        self.assertTrue(info["ok"])
        self.assertEqual(info["status"], "green")
        syms = [r["symbol"] for r in info["rows"]]
        for s in ("USDT", "USDC", "USDS", "DAI", "FDUSD", "PYUSD", "USDe"):
            self.assertIn(s, syms)
        usds = next(r for r in info["rows"] if r["symbol"] == "USDS")
        self.assertEqual(usds["name"], "Sky Dollar")  # not the unpriced namesake
        self.assertIn("🟢", text)
        self.assertIn("Technical details", text)

    def test_thresholds(self):
        self.assertEqual(peg_status(1.0), "green")
        self.assertEqual(peg_status(0.995), "green")
        self.assertEqual(peg_status(1.005), "green")
        self.assertEqual(peg_status(0.9949), "yellow")
        self.assertEqual(peg_status(0.985), "yellow")
        self.assertEqual(peg_status(1.015), "yellow")
        self.assertEqual(peg_status(0.9849), "red")
        self.assertEqual(peg_status(1.02), "red")

    def test_missing_never_green(self):
        for bad in (None, "n/a", 0, -1, float("nan"), True, {}):
            self.assertEqual(peg_status(bad), "yellow", bad)

    def test_missing_price_row(self):
        assets = [a for a in NORMAL_STABLES if a["symbol"] != "FDUSD"] + [stable("FDUSD", None, 2.5e8)]
        info, text = self.run_with(urlopen_json(llama(assets)))
        row = next(r for r in info["rows"] if r["symbol"] == "FDUSD")
        self.assertEqual(row["status"], "yellow")
        self.assertEqual(info["status"], "yellow")
        self.assertIn("price unavailable", text)

    def test_unlisted_core(self):
        assets = [a for a in NORMAL_STABLES if a["symbol"] != "PYUSD"]
        info, text = self.run_with(urlopen_json(llama(assets)))
        self.assertEqual(next(r for r in info["rows"] if r["symbol"] == "PYUSD")["status"], "yellow")
        self.assertNotEqual(info["status"], "green")

    def test_yellow_wobble(self):
        assets = [a for a in NORMAL_STABLES if a["symbol"] != "FDUSD"] + [stable("FDUSD", 0.99, 2.5e8)]
        info, text = self.run_with(urlopen_json(llama(assets)))
        self.assertEqual(info["status"], "yellow")
        self.assertIn("FDUSD", text)

    def test_extreme_depeg(self):
        assets = [a for a in NORMAL_STABLES if a["symbol"] != "USDC"] + [stable("USDC", 0.87, 6.9e10, "USD Coin")]
        info, text = self.run_with(urlopen_json(llama(assets)))
        self.assertEqual(info["status"], "red")
        self.assertIn("🔴", text)
        self.assertIn("-13.0", text.replace("-13.000%", "-13.0"))

    def test_other_big_depeg_counts(self):
        assets = NORMAL_STABLES + [stable("apxUSD", 0.9384, 2.4e8)]
        info, text = self.run_with(urlopen_json(llama(assets)))
        self.assertEqual(info["status"], "red")
        self.assertIn("apxUSD", text)

    def test_http_500(self):
        info, text = self.run_with(urlopen_raise(http_error(500)))
        self.assertFalse(info["ok"])
        self.assertEqual(info["status"], "yellow")
        self.assertIn("🟡", text)
        self.assertNotIn("🟢", text)

    def test_429(self):
        info, text = self.run_with(urlopen_raise(http_error(429)))
        self.assertEqual(info["error_kind"], "rate_limited")
        self.assertIn("429", text)
        self.assertNotIn("🟢", text)

    def test_timeout(self):
        for exc in (socket.timeout("timed out"), urllib.error.URLError(socket.timeout("timed out")), TimeoutError()):
            info, text = self.run_with(urlopen_raise(exc))
            self.assertEqual(info["error_kind"], "timeout")
            self.assertEqual(info["status"], "yellow")

    def test_network(self):
        info, text = self.run_with(urlopen_raise(urllib.error.URLError("dns fail")))
        self.assertEqual(info["error_kind"], "network")

    def test_malformed_json(self):
        info, text = self.run_with(urlopen_raw(b"<html>not json"))
        self.assertEqual(info["error_kind"], "bad_json")
        self.assertIn("UNKNOWN", text)

    def test_wrong_shape(self):
        for obj in ([], {"foo": 1}, {"peggedAssets": "x"}, {"peggedAssets": []}):
            info, text = self.run_with(urlopen_json(obj))
            self.assertFalse(info["ok"])
            self.assertEqual(info["status"], "yellow")


# ---------------------------------------------------------------- funding
class TestFunding(unittest.TestCase):
    def run_with(self, opener, symbol=None):
        with mock.patch("urllib.request.urlopen", opener):
            info = fetch_funding(symbol=symbol)
            return info, keep(format_funding(info))

    def test_normal(self):
        info, text = self.run_with(urlopen_json(NORMAL_HL))
        self.assertTrue(info["ok"])
        self.assertEqual([r["coin"] for r in info["majors"]], ["BTC", "ETH", "SOL"])
        btc = info["majors"][0]
        self.assertAlmostEqual(btc["hourly_pct"], 0.00125)
        self.assertAlmostEqual(btc["annual_pct"], 0.00125 * 24 * 365)
        self.assertAlmostEqual(btc["open_interest_usd"], 47000 * 46000)
        self.assertEqual(btc["crowd"], "longs paying shorts")
        self.assertEqual(info["majors"][2]["crowd"], "shorts paying longs")
        self.assertEqual(info["status"], "green")
        self.assertNotIn("OLD", [r["coin"] for r in info["extremes"]])  # delisted skipped
        self.assertIn("longs paying shorts", text)
        self.assertIn("shorts paying longs", text)

    def test_posts_meta_and_asset_ctxs(self):
        seen = {}

        def opener(req, timeout=None):
            seen["body"] = json.loads(req.data.decode())
            seen["method"] = req.get_method()
            return FakeResp(json.dumps(NORMAL_HL).encode())
        self.run_with(opener)
        self.assertEqual(seen["body"], {"type": "metaAndAssetCtxs"})
        self.assertEqual(seen["method"], "POST")

    def test_extreme(self):
        data = hl([("BTC", "0.0002", "47000", "46000", False), ("ETH", "0.0000125", "300000", "3800", False),
                   ("SOL", "-0.0005", "1500000", "180", False), ("INIT", "-0.00054", "2000000", "2", False),
                   ("TINY", "0.05", "1", "1", False)])
        info, text = self.run_with(data and urlopen_json(data))
        self.assertEqual(info["status"], "red")
        self.assertEqual(info["majors"][0]["level"], "red")
        self.assertEqual(info["extremes"][0]["coin"], "INIT")  # tiny OI market ignored
        self.assertIn("🔴", text)

    def test_elevated(self):
        data = hl([("BTC", "0.00005", "47000", "46000", False), ("ETH", "0.0000125", "3", "3800", False),
                   ("SOL", "0.0000125", "15", "180", False)])
        info, text = self.run_with(urlopen_json(data))
        self.assertEqual(info["status"], "yellow")

    def test_missing_major(self):
        data = hl([("BTC", "0.0000125", "47000", "46000", False), ("ETH", None, "3", "3800", False)])
        info, text = self.run_with(urlopen_json(data))
        self.assertEqual(info["status"], "yellow")
        self.assertIn("unreadable", text)

    def test_single_symbol(self):
        info, text = self.run_with(urlopen_json(NORMAL_HL), symbol="wif")
        self.assertTrue(info["ok"])
        self.assertEqual(info["single"]["coin"], "WIF")
        info, text = self.run_with(urlopen_json(NORMAL_HL), symbol="NOPE")
        self.assertFalse(info["ok"])
        self.assertEqual(info["error_kind"], "unknown_symbol")
        self.assertIn("NOPE", text)

    def test_errors(self):
        cases = [(urlopen_raise(http_error(429)), "rate_limited"), (urlopen_raise(http_error(503)), "http_error"),
                 (urlopen_raise(socket.timeout()), "timeout"), (urlopen_raw(b"{bad"), "bad_json"),
                 (urlopen_json({"unexpected": True}), "bad_shape"), (urlopen_json([{"universe": []}, []]), "bad_shape"),
                 (urlopen_json(hl([("BTC", "x", "1", "1", False)])), "bad_shape")]
        for opener, kind in cases:
            info, text = self.run_with(opener)
            self.assertFalse(info["ok"], kind)
            self.assertEqual(info["error_kind"], kind)
            self.assertEqual(info["status"], "yellow")
            self.assertNotIn("🟢", text)


# ---------------------------------------------------------------- fees
class TestFees(unittest.TestCase):
    def run_with(self, ca, rpc):
        with mock.patch.object(fees_mod, "rpc_call", rpc):
            info = fetch_fees(ca)
            return info, keep(format_fees(ca, info=info))

    def test_validate(self):
        self.assertTrue(validate_ca(PUMP_STD)[0])
        self.assertTrue(validate_ca("https://pump.fun/coin/" + PUMP_STD)[0])
        for bad in ("", "abc", "0OIl" + PUMP_STD[4:], "1" * 50, "word " * 12, CCAT + "x" * 20):
            self.assertFalse(validate_ca(bad)[0], bad)

    def test_standard_creator(self):
        rpc = RpcMock(PUMP_STD, bc=bonding_curve(CREATOR))
        info, text = self.run_with(PUMP_STD, rpc)
        self.assertTrue(info["ok"])
        self.assertEqual(info["fee_mode"], "single_creator")
        self.assertEqual(info["status"], "green")
        self.assertEqual(info["recipients"][0]["address"], CREATOR)
        self.assertFalse(info["redirected"])
        self.assertIn(CREATOR, text)
        self.assertIn("pump_creator_vault".replace("_", " "), text)
        self.assertEqual(rpc.calls[0][1], "getMultipleAccounts")

    def test_graduated_pumpswap(self):
        rpc = RpcMock(PUMP_STD, bc=bonding_curve(CREATOR, complete=True), pool=pool_acct(CREATOR))
        info, text = self.run_with(PUMP_STD, rpc)
        self.assertEqual(info["stage"], "graduated to PumpSwap")
        self.assertEqual(info["status"], "green")
        self.assertIn("pumpswap_vault_authority".replace("_", " "), text)

    def test_fee_sharing(self):
        mint = PUMP_SHARED
        sc_pda = RpcMock(mint).sc_pda
        rpc = RpcMock(mint, bc=bonding_curve(sc_pda), sc=sharing(mint, [(CREATOR, 9900), (WALLET_B, 100)]))
        info, text = self.run_with(mint, rpc)
        self.assertEqual(info["fee_mode"], "shared")
        self.assertEqual(info["status"], "yellow")
        self.assertTrue(info["redirected"])
        self.assertEqual([r["share_bps"] for r in info["recipients"]], [9900, 100])
        self.assertIn("99.00%", text)
        self.assertIn(WALLET_B, text)

    def test_holder_rewards(self):
        rpc = RpcMock(PUMP_STD, bc=bonding_curve(CREATOR, holder=True))
        info, text = self.run_with(PUMP_STD, rpc)
        self.assertEqual(info["fee_mode"], "holder_rewards")
        self.assertEqual(info["status"], "yellow")

    def test_custom_creator_fee(self):
        rpc = RpcMock(PUMP_STD, bc=bonding_curve(CREATOR, cfbps=100))
        info, text = self.run_with(PUMP_STD, rpc)
        self.assertTrue(info["redirected"])
        self.assertEqual(info["status"], "yellow")
        self.assertIn("Custom creator fee: 1.00%", text)

    def test_creator_mismatch(self):
        rpc = RpcMock(PUMP_STD, bc=bonding_curve(CREATOR, complete=True), pool=pool_acct(WALLET_B))
        info, text = self.run_with(PUMP_STD, rpc)
        self.assertEqual(info["fee_mode"], "creator_mismatch")
        self.assertEqual(info["status"], "yellow")

    def test_no_creator(self):
        rpc = RpcMock(PUMP_STD, bc=bonding_curve(fees_mod.SYSTEM_PROGRAM))
        info, text = self.run_with(PUMP_STD, rpc)
        self.assertEqual(info["fee_mode"], "no_creator")
        self.assertEqual(info["status"], "yellow")

    def test_short_legacy_curve(self):
        bc = bonding_curve(CREATOR, length=81)
        rpc = RpcMock(PUMP_STD, bc=bc)
        info, text = self.run_with(PUMP_STD, rpc)
        self.assertEqual(info["fee_mode"], "single_creator")

    def test_vault_read_failure_partial(self):
        rpc = RpcMock(PUMP_STD, bc=bonding_curve(CREATOR), vault_error=net.FetchError("rate_limited", "slow down", 429))
        info, text = self.run_with(PUMP_STD, rpc)
        self.assertTrue(info["partial"])
        self.assertEqual(info["status"], "yellow")
        self.assertIn("Partial result", text)

    def test_non_pumpfun(self):
        rpc = RpcMock(CCAT, mint_acc=acct(fees_mod.TOKEN_PROGRAM, bytes(82)))
        info, text = self.run_with(CCAT, rpc)
        self.assertTrue(info["ok"])
        self.assertEqual(info["fee_mode"], "not_pumpfun")
        self.assertEqual(info["status"], "yellow")
        self.assertNotIn("🟢", text)

    def test_not_found_and_not_mint(self):
        info, text = self.run_with(CCAT, RpcMock(CCAT, mint_acc=None))
        self.assertEqual(info["error_kind"], "not_found")
        info, text = self.run_with(CCAT, RpcMock(CCAT, mint_acc=acct(fees_mod.SYSTEM_PROGRAM, b"")))
        self.assertEqual(info["error_kind"], "not_a_mint")
        self.assertEqual(info["status"], "yellow")

    def test_invalid_ca_makes_no_rpc_call(self):
        rpc = mock.Mock(side_effect=AssertionError("should not be called"))
        for bad in ("", "abc", "hello world foo", "0x1234"):
            info, text = self.run_with(bad, rpc)
            self.assertEqual(info["error_kind"], "invalid_ca")
            self.assertEqual(info["status"], "yellow")
        rpc.assert_not_called()

    def test_rpc_errors(self):
        for kind in ("rate_limited", "timeout", "http_error", "bad_json", "rpc_error", "network"):
            rpc = RpcMock(PUMP_STD, error=net.FetchError(kind, "problem " + kind))
            info, text = self.run_with(PUMP_STD, rpc)
            self.assertFalse(info["ok"])
            self.assertEqual(info["status"], "yellow")
            self.assertNotIn("🟢", text)

    def test_rpc_429_and_error_body_via_urlopen(self):
        with mock.patch("urllib.request.urlopen", urlopen_raise(http_error(429))):
            info = fetch_fees(PUMP_STD)
            keep(format_fees(PUMP_STD, info=info))
        self.assertEqual(info["error_kind"], "rate_limited")
        body = {"jsonrpc": "2.0", "id": 1, "error": {"code": 429, "message": "Too many requests"}}
        with mock.patch("urllib.request.urlopen", urlopen_json(body)):
            info = fetch_fees(PUMP_STD)
        self.assertEqual(info["error_kind"], "rate_limited")
        with mock.patch("urllib.request.urlopen", urlopen_raw(b"nope")):
            info = fetch_fees(PUMP_STD)
            keep(format_fees(PUMP_STD, info=info))
        self.assertEqual(info["error_kind"], "bad_json")
        with mock.patch("urllib.request.urlopen", urlopen_json({"jsonrpc": "2.0", "result": {"value": []}})):
            info = fetch_fees(PUMP_STD)
        self.assertEqual(info["error_kind"], "bad_json")

    def test_rpc_env_override(self):
        rpc = RpcMock(PUMP_STD, bc=bonding_curve(CREATOR))
        with mock.patch.dict(os.environ, {"SOLANA_RPC_URL": "https://example-rpc.test"}):
            with mock.patch.object(fees_mod, "rpc_call", rpc):
                fetch_fees(PUMP_STD)
        self.assertEqual(rpc.calls[0][0], "https://example-rpc.test")
        rpc2 = RpcMock(PUMP_STD, bc=bonding_curve(CREATOR))
        with mock.patch.object(fees_mod, "rpc_call", rpc2):
            fetch_fees(PUMP_STD, rpc_url="https://param-rpc.test")
        self.assertEqual(rpc2.calls[0][0], "https://param-rpc.test")

    def test_parsers_reject_wrong_discriminator(self):
        self.assertIsNone(fees_mod.parse_bonding_curve(b"\x00" * 100))
        self.assertIsNone(fees_mod.parse_pool(b"\x00" * 300))
        self.assertIsNone(fees_mod.parse_sharing_config(b"\x00" * 100))


# ---------------------------------------------------------------- routing
class TestRouting(unittest.TestCase):
    def test_handle_command(self):
        with mock.patch("urllib.request.urlopen", urlopen_json(llama(NORMAL_STABLES))):
            keep(handle_command("/pegs"))
            keep(handle_command("/pegs@CostcoCatBot"))
        with mock.patch("urllib.request.urlopen", urlopen_json(NORMAL_HL)):
            self.assertIn("WIF", keep(handle_command("/funding WIF")))
        self.assertIsNone(handle_command("/fees"))
        self.assertIsNone(handle_command("/scan abc"))
        self.assertIsNone(handle_command("hello"))
        self.assertIn("NOT A VALID", keep(handle_command("/fees nope")))

    def test_handle_command_never_raises(self):
        with mock.patch("market_safety_board.format_pegs", side_effect=RuntimeError("boom")):
            text = keep(handle_command("/pegs"))
        self.assertIn("UNKNOWN", text)


# ---------------------------------------------------------------- banned words
class TestBannedWords(unittest.TestCase):
    def test_detector(self):
        self.assertEqual(find_banned_words("Clean text"), [])
        self.assertIn("rug", find_banned_words("RUG pull"))
        self.assertIn("zero minimum holding threshold", find_banned_words("Zero  minimum holding threshold"))

    def collect(self):
        loader = unittest.TestLoader()
        suite = unittest.TestSuite(loader.loadTestsFromTestCase(c) for c in
                                   (TestPegs, TestFunding, TestFees, TestRouting))
        res = unittest.TextTestRunner(stream=io.StringIO()).run(suite)
        self.assertTrue(res.wasSuccessful())
        return list(ALL_OUTPUTS)

    def test_all_outputs_clean(self):
        outputs = self.collect()
        self.assertGreater(len(outputs), 40, "expected many formatted outputs collected")
        for text in outputs:
            self.assertEqual(find_banned_words(text), [], text)

    def test_source_strings_clean(self):
        import ast
        pkg = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "market_safety_board")
        for fn in os.listdir(pkg):
            if not fn.endswith(".py") or fn == "safety_words.py":
                continue
            with open(os.path.join(pkg, fn), encoding="utf-8") as fh:
                tree = ast.parse(fh.read())
            for node in ast.walk(tree):
                if isinstance(node, ast.Constant) and isinstance(node.value, str):
                    self.assertEqual(find_banned_words(node.value), [], "%s: %r" % (fn, node.value[:80]))

    def test_emoji_and_plain_top(self):
        import re
        emoji = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF]")
        for text in self.collect():
            top = text.split("── Technical")[0]
            self.assertGreaterEqual(len(emoji.findall(top)), 3, text)


if __name__ == "__main__":
    unittest.main()
