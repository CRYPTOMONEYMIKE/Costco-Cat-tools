#!/usr/bin/env python3
"""Offline unit tests for LST Peg (fixtures = live accounts captured by the web v1 build on Dec 23 2026)."""
import base64
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from lp import fmt  # noqa: E402
from lp.base58 import encode_base58  # noqa: E402
from lp.catalog import CURATED_LSTS, SOL_MINT  # noqa: E402
from lp.exit_calc import compare_sell_vs_unstake  # noqa: E402
from lp.guard import inspect_lst_input  # noqa: E402
from lp.inspect import run_check  # noqa: E402
from lp.marinade import MARINADE_STATE, MSOL_MINT, decode_marinade_state  # noqa: E402
from lp.net import LstClient, NetworkUnavailableError  # noqa: E402
from lp.stake_pool import STAKE_POOL_OFFSETS, decode_stake_pool  # noqa: E402
from lp.verdict import compute_spread, verdict_from_spread  # noqa: E402

FIX = json.load(open(os.path.join(ROOT, "fixtures", "live-accounts.json")))["accounts"]
DASH = "-" * 5
SEED = " ".join(["abandon", "ability", "able", "about", "above", "absent", "absorb", "abstract", "absurd", "abuse", "access", "accident"])  # public BIP39 test vector, not a real wallet
SPOOL = "SPoo1Ku8WFXoNDMHPsrGSTSG1Y47rzgn41SLUNakuHy"
SPL_OWNER = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"


def fx(key):
    f = FIX[key]
    return {"owner": f["owner"], "lamports": 1, "executable": False, "data": base64.b64decode(f["dataBase64"])}


def pool_with(mint, total, supply, epoch):
    d = bytearray(fx("jitosol")["data"])
    from lp.base58 import decode_base58
    d[162:194] = decode_base58(mint)
    d[258:266] = int(total).to_bytes(8, "little")
    d[266:274] = int(supply).to_bytes(8, "little")
    d[274:282] = int(epoch).to_bytes(8, "little")
    return bytes(d)


class FakeClient:
    def __init__(self, accounts=None, prices=None, epoch=1122, fail=False):
        self.accounts = accounts or {}
        self.prices = prices if prices is not None else {}
        self.epoch = epoch
        self.fail = fail
        self.calls = []

    def _chk(self):
        if self.fail:
            raise NetworkUnavailableError("down")

    def get_account(self, a):
        self.calls.append(("getAccountInfo", a))
        self._chk()
        return self.accounts.get(a)

    def get_multiple_accounts(self, addrs):
        self.calls.append(("getMultipleAccounts", tuple(addrs)))
        self._chk()
        return [self.accounts.get(a) for a in addrs]

    def get_epoch(self):
        self.calls.append(("getEpochInfo", None))
        self._chk()
        return self.epoch

    def get_prices(self, mints):
        self.calls.append(("jupiter", tuple(mints)))
        return {m: {"usdPrice": self.prices[m]} for m in mints if m in self.prices}


def curated_client(epoch=1122, price_overrides=None):
    accounts = {}
    prices = {SOL_MINT: 100.0}
    # Build each curated pool from the JitoSOL fixture layout with a fair value of 1.25 SOL.
    for item in CURATED_LSTS:
        if item.get("pool"):
            accounts[item["pool"]] = {"owner": SPOOL, "lamports": 1, "executable": False,
                                      "data": pool_with(item["mint"], 125 * 10**9, 100 * 10**9, epoch)}
            prices[item["mint"]] = 125.0
    accounts[MARINADE_STATE] = fx("marinade")
    msol_fair = decode_marinade_state(fx("marinade")["data"])["fairSolPerLst"]
    prices[MSOL_MINT] = msol_fair * 100.0
    prices[[i for i in CURATED_LSTS if i["symbol"] == "INF"][0]["mint"]] = 147.0
    prices.update(price_overrides or {})
    return FakeClient(accounts, prices, epoch)


class TestDecode(unittest.TestCase):
    def test_offsets(self):
        self.assertEqual(STAKE_POOL_OFFSETS["totalLamports"], 258)
        self.assertEqual(STAKE_POOL_OFFSETS["poolTokenSupply"], 266)
        self.assertEqual(STAKE_POOL_OFFSETS["poolMint"], 162)

    def test_live_fixtures(self):
        expected = {"jitosol": ("J1toso1uCk3RLmjorhTtrVwY9HJ7X8V9yYac6Y7kGCPn", SPOOL),
                    "bsol": ("bSo13r4TkiE4KumL71LsHTPpL2euBYLFx6h9HP3piy1", SPOOL),
                    "jupsol": ("jupSoLaHXQiZZTSfEWMTRRgpnyFm8f6sZdosWBjx93v",
                               "SPMBzsVUuoHA4Jm6KunbsotaahvVikZs1JyTW6iJvbn")}
        for key, (mint, owner) in expected.items():
            self.assertEqual(FIX[key]["owner"], owner)
            self.assertEqual(FIX[key]["dataLen"], 611)
            d = decode_stake_pool(fx(key)["data"])
            self.assertEqual(d["poolMint"], mint)
            self.assertEqual(d["accountType"], 1)
            self.assertGreater(d["totalLamports"], d["poolTokenSupply"])
            self.assertTrue(1 < d["fairSolPerLst"] < 2)
            self.assertGreater(d["lastUpdateEpoch"], 1000)
            self.assertIsNotNone(d["solWithdrawalFee"])
            self.assertAlmostEqual(d["solWithdrawalFee"]["numerator"] / d["solWithdrawalFee"]["denominator"],
                                   0.001, places=9)

    def test_fair_value_ratio(self):
        d = decode_stake_pool(fx("jitosol")["data"])
        self.assertAlmostEqual(d["fairSolPerLst"], d["totalLamports"] / d["poolTokenSupply"], places=8)

    def test_rejects_short_and_wrong_type(self):
        with self.assertRaises(ValueError):
            decode_stake_pool(b"\x01" * 100)
        bad = bytearray(fx("jitosol")["data"])
        bad[0] = 2
        with self.assertRaises(ValueError):
            decode_stake_pool(bytes(bad))

    def test_marinade(self):
        self.assertEqual(FIX["marinade"]["owner"], "MarBmsSgKXdrN1egZf5sqe1TMai9K1rChYNDJgjq7aD")
        d = decode_marinade_state(fx("marinade")["data"])
        self.assertEqual(d["msolMint"], MSOL_MINT)
        self.assertTrue(1 < d["fairSolPerLst"] < 2)
        self.assertGreater(d["msolSupply"], 0)
        bad = bytearray(fx("marinade")["data"])
        bad[0] ^= 0xFF
        with self.assertRaises(ValueError):
            decode_marinade_state(bytes(bad))


class TestMath(unittest.TestCase):
    def test_spread(self):
        s = compute_spread(1.31, 1.32)
        self.assertAlmostEqual(s["spreadPct"], ((1.31 - 1.32) / 1.32) * 100, places=10)
        self.assertAlmostEqual(s["spreadBps"], s["spreadPct"] * 100, places=10)

    def test_thresholds(self):
        for v in (0, 0.5, -0.5):
            self.assertEqual(verdict_from_spread(v)["kind"], "healthy")
        self.assertEqual(verdict_from_spread(-0.51)["kind"], "slight-discount")
        self.assertEqual(verdict_from_spread(-1.5)["kind"], "slight-discount")
        self.assertEqual(verdict_from_spread(0.51)["kind"], "slight-premium")
        self.assertEqual(verdict_from_spread(1.5)["kind"], "slight-premium")
        self.assertEqual(verdict_from_spread(1.51)["kind"], "rich-premium")
        v = verdict_from_spread(-1.51)
        self.assertEqual(v["kind"], "depeg-warning")
        self.assertEqual(v["badge"], "Depeg Warning")
        self.assertIn("panic-sell", v["kidExplain"])

    def test_calculator(self):
        c = compare_sell_vs_unstake(10, 1.3, 1.32, 60, 0.001)
        self.assertAlmostEqual(c["sellSol"], 13, places=10)
        self.assertAlmostEqual(c["fairSolGross"], 13.2, places=10)
        self.assertAlmostEqual(c["unstakeSol"], 13.2 * 0.999, places=10)
        self.assertAlmostEqual(c["sellMinusFairSol"], -0.2, places=10)
        self.assertAlmostEqual(c["sellMinusFairUsd"], -12, places=10)
        self.assertAlmostEqual(c["sellMinusUnstakeSol"], 13 - 13.2 * 0.999, places=10)
        self.assertIn("discount", c["takeaway"])
        with self.assertRaises(ValueError):
            compare_sell_vs_unstake(0, 1.3, 1.32, 60, 0.001)


class TestGuard(unittest.TestCase):
    def refused(self, text):
        g = inspect_lst_input(text)
        return (not g["ok"]) and g["refused_private"]

    def test_secrets(self):
        for s in (SEED, SEED + " " + SEED, "my seed phrase is " + SEED, " ".join(["abandon"] * 13),
                  " ".join("%d- abandon" % (i + 1) for i in range(12)),
                  " ".join("%d: abandon" % (i + 1) for i in range(12)),
                  encode_base58(bytes([7]) * 64), "11" * 32, "0x" + "11" * 32, "ab" * 64,
                  json.dumps(list(range(64))), json.dumps([str(i) for i in range(64)]),
                  "[" + ",".join('"%d"' % i for i in range(40)),
                  DASH + "BEGIN OPENSSH PRIVATE KEY" + DASH, "xprv9s21ZrQH143K3QTDL4LXw2F7HEK3wJUD2nW2nRk4",
                  "nsec1vl029mgpspedva04g90vltkh6fvh240zqtv9k0t9af8935ke9laqsnlfe5"):
            self.assertTrue(self.refused(s), s[:30])

    def test_public_ok(self):
        for s in ("J1toso1uCk3RLmjorhTtrVwY9HJ7X8V9yYac6Y7kGCPn", "Jito4APyf642JPZPx3hGc6WWJ8zPKtRbRs4P815Awbb",
                  "JitoSOL", "mSOL 5", ""):
            self.assertTrue(inspect_lst_input(s)["ok"], s)

    def test_secret_never_networks(self):
        c = curated_client()
        res = run_check(SEED, c)
        self.assertEqual(res["verdict"], "secret-blocked")
        self.assertEqual(c.calls, [])
        self.assertNotIn("abandon", fmt.render(res))


class TestChecks(unittest.TestCase):
    def test_overview(self):
        res = run_check("", curated_client())
        self.assertTrue(res["ok"])
        self.assertEqual(res["mode"], "overview")
        self.assertEqual(len(res["rows"]), 9)
        by = {r["symbol"]: r for r in res["rows"]}
        self.assertEqual(by["JitoSOL"]["verdict"]["kind"], "healthy")
        self.assertAlmostEqual(by["bSOL"]["fairSolPerLst"], 1.25, places=9)
        self.assertEqual(by["mSOL"]["verdict"]["kind"], "healthy")
        self.assertEqual(by["INF"]["verdict"]["kind"], "market-only")
        text = fmt.render(res)
        self.assertIn("JitoSOL", text)
        self.assertLessEqual(len(text), 4096)

    def test_ticker_and_amount(self):
        res = run_check("jitosol 10", curated_client())
        self.assertEqual(res["row"]["symbol"], "JitoSOL")
        self.assertEqual(res["amount"], 10.0)
        text = fmt.render(res)
        self.assertIn("Sell Now vs Unstake for 10 JitoSOL", text)
        self.assertIn("after withdrawal fee", text)
        self.assertIn("before fee", text)

    def test_depeg(self):
        mint = CURATED_LSTS[0]["mint"]
        res = run_check("JitoSOL", curated_client(price_overrides={mint: 120.0}))
        self.assertEqual(res["row"]["verdict"]["kind"], "depeg-warning")
        self.assertIn("Depeg Warning", fmt.render(res))

    def test_price_sanity(self):
        mint = CURATED_LSTS[0]["mint"]
        res = run_check("JitoSOL", curated_client(price_overrides={mint: 1.0}))
        self.assertTrue(res["row"]["priceSuspect"])
        self.assertEqual(res["row"]["verdict"]["badge"], "Needs More Data")

    def test_stale_banner(self):
        c = curated_client(epoch=1122)
        pool = CURATED_LSTS[0]["pool"]
        c.accounts[pool]["data"] = pool_with(CURATED_LSTS[0]["mint"], 125 * 10**9, 100 * 10**9, 1119)
        res = run_check("JitoSOL", c)
        self.assertTrue(res["row"]["stale"])
        self.assertIn("Stale data", fmt.render(res))
        res = run_check("", c)
        self.assertIn("pool data last updated epoch 1119", fmt.render(res))

    def test_mint_lookup(self):
        res = run_check(CURATED_LSTS[1]["mint"], curated_client())
        self.assertEqual(res["row"]["symbol"], "bSOL")

    def test_custom_pool_owner_check(self):
        # Kepler #2 note 1: a >=282-byte account NOT owned by a stake pool program is not decoded as a pool.
        addr = "9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM"
        c = curated_client()
        c.accounts[addr] = {"owner": "11111111111111111111111111111111", "lamports": 1, "executable": False,
                            "data": fx("jitosol")["data"]}
        res = run_check(addr, c)
        self.assertFalse(res["ok"])
        self.assertEqual(res["verdict"], "not-lst")

    def test_custom_pool_decoded(self):
        addr = "9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM"
        mint = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"
        c = curated_client()
        c.accounts[addr] = {"owner": SPOOL, "lamports": 1, "executable": False,
                            "data": pool_with(mint, 130 * 10**9, 100 * 10**9, 1122)}
        c.accounts[mint] = {"owner": SPL_OWNER, "lamports": 1, "executable": False, "data": bytes(82)}
        c.prices[mint] = 130.0
        res = run_check(addr, c)
        self.assertTrue(res["ok"])
        self.assertEqual(res["row"]["symbol"], "Custom LST")
        self.assertAlmostEqual(res["row"]["fairSolPerLst"], 1.3, places=9)
        self.assertEqual(res["row"]["verdict"]["kind"], "healthy")

    def test_custom_pool_fake_mint_rejected(self):
        addr = "9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM"
        mint = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"
        c = curated_client()
        c.accounts[addr] = {"owner": SPOOL, "lamports": 1, "executable": False,
                            "data": pool_with(mint, 130 * 10**9, 100 * 10**9, 1122)}
        res = run_check(addr, c)
        self.assertFalse(res["ok"])

    def test_rpc_failure(self):
        res = run_check("JitoSOL", curated_client_fail())
        self.assertEqual(res["verdict"], "rpc-unavailable")
        self.assertIn("Couldn't Check", fmt.render(res))

    def test_unknown_address(self):
        res = run_check("9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM", curated_client())
        self.assertEqual(res["verdict"], "not-found")

    def test_invalid(self):
        res = run_check("hello", curated_client())
        self.assertEqual(res["verdict"], "invalid-input")


def curated_client_fail():
    c = curated_client()
    c.fail = True
    return c


class TestNet(unittest.TestCase):
    def test_read_only_methods(self):
        c = LstClient(fetch=lambda *a, **k: {})
        with self.assertRaises(NetworkUnavailableError):
            c.rpc("sendTransaction", [])

    def test_fallback_and_allowlist(self):
        seen = []

        def fetch(url, payload=None, timeout=8):
            seen.append(url)
            if "publicnode" in url:
                raise NetworkUnavailableError("HTTP 503")
            return {"result": {"epoch": 1124}}
        c = LstClient(fetch=fetch)
        self.assertEqual(c.get_epoch(), 1124)
        self.assertEqual(len(seen), 2)
        from lp.net import http_json
        for bad in ("http://solana-rpc.publicnode.com/", "https://evil.example/"):
            with self.assertRaises(NetworkUnavailableError):
                http_json(bad, {})

    def test_label_safe_and_copy(self):
        import re
        texts = [fmt.usage(), fmt.render(run_check("", curated_client())),
                 fmt.render(run_check("mSOL 3", curated_client()))]
        for t in texts:
            self.assertIsNone(re.search(r"@[A-Za-z0-9_]", t))
            self.assertNotIn("http", t)
            self.assertIn("Not financial advice", t)
            for banned in ("doxxed", "doxed", "zero minimum"):
                self.assertNotIn(banned, t.lower())


if __name__ == "__main__":
    unittest.main(verbosity=2)
