#!/usr/bin/env python3
"""Offline unit tests for honest-bags (Telegram v1). No network: saved/synthetic samples only."""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from hb import fmt, guard, mathx, net  # noqa: E402
from hb.scan import Source, scan_wallet  # noqa: E402

WALLET = "7FjhNkeoyDy9oVT56oMYFZMJniPfHEmk1G36wiCQtsQp"
BONK = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"
JITO = "J1toso1uCk3RLmjorhTtrVwY9HJ7X8V9yYac6Y7kGCPn"
SEED = " ".join(["abandon"] * 11 + ["about"])
HEX64 = "a" * 64
HEX128 = "b" * 128


class GuardTests(unittest.TestCase):
    def ok(self, raw):
        g = guard.inspect_wallet_input(raw)
        self.assertTrue(g["ok"], raw)
        return g["wallet"]

    def secret(self, raw):
        g = guard.inspect_wallet_input(raw)
        self.assertFalse(g["ok"])
        self.assertTrue(g["refused_private"], raw[:20])
        self.assertNotIn(raw.strip()[:12], g["reason"])

    def test_public_wallet(self):
        self.assertEqual(self.ok(WALLET), WALLET)
        self.assertEqual(self.ok("  " + WALLET + "\n"), WALLET)

    def test_solscan_links(self):
        for kind in ("account", "address", "token"):
            self.assertEqual(self.ok("https://solscan.io/%s/%s" % (kind, WALLET)), WALLET)
        self.assertEqual(self.ok("solscan.io/account/%s?cluster=mainnet" % WALLET), WALLET)

    def test_seed_phrase(self):
        self.secret(SEED)
        self.secret("1. abandon 2. abandon 3. abandon 4. abandon 5. abandon 6. abandon 7. abandon 8. abandon "
                    "9. abandon 10. abandon 11. abandon 12. about")

    def test_hex64_seed_v1_mustfix_2(self):
        self.secret(HEX64)
        self.secret("0x" + HEX64)
        self.secret("0X" + HEX64.upper())

    def test_hex128_key(self):
        self.secret(HEX128)
        self.secret("0x" + HEX128)

    def test_prefixed_secrets(self):
        self.secret("xprv9s21ZrQH143K3QTDL4LXw2F7HEK3wJUD2nW2nRk4stbPy6cq3jPPqjiChkVvvNKmPGJxWUtg6LnF5kejMRNNU3TGtRBeJgk33yuGBxrMPHi")
        self.secret("nsec1vl029mgpspedva04g90vltkh6fvh240zqtv9k0t9af8935ke9laqsnlfe5")
        dash = "-" * 5
        self.secret(dash + "BEGIN PRIVATE KEY" + dash + "\nMIIEvQIBADANBg\n" + dash + "END PRIVATE KEY" + dash)

    def test_base58_private_key(self):
        # 64-byte keypair encoded in base58 (88 chars)
        import hashlib
        raw = hashlib.sha512(b"honest-bags-test").digest()
        n = int.from_bytes(raw, "big")
        s = ""
        while n:
            n, r = divmod(n, 58)
            s = guard.BASE58_ALPHABET[r] + s
        self.assertIn(len(s), (87, 88))
        self.secret(s)

    def test_json_keypair(self):
        self.secret(json.dumps(list(range(64))))
        self.secret(json.dumps(list(range(12))))  # web v2 treats 8+ byte arrays as key material
        self.secret(json.dumps({"secretKey": list(range(64))}))

    def test_invalid(self):
        for bad in ("hello", "0OIl" + WALLET[4:], "abc"):
            g = guard.inspect_wallet_input(bad)
            self.assertFalse(g["ok"], bad)
            self.assertFalse(g["refused_private"], bad)

    def test_empty_is_usage(self):
        g = guard.inspect_wallet_input("")
        self.assertFalse(g["ok"])
        self.assertTrue(g["usage"])


class LabelTests(unittest.TestCase):
    def lab(self, paper, state, impact, exit_usd, cash=False):
        return mathx.label_for_holding(cash, paper, state, impact, exit_usd)

    def test_cash(self):
        self.assertEqual(self.lab(10, "cash", 0, 10, cash=True), "Cash")

    def test_easy_costly_trapped(self):
        self.assertEqual(self.lab(100, "ok", 1.0, 99), "Easy Exit")
        self.assertEqual(self.lab(100, "ok", 5.0, 95), "Costly Exit")
        self.assertEqual(self.lab(100, "ok", 20.0, 80), "Trapped")

    def test_impact_zero_cannot_hide_heavy_loss_v1_mustfix_3(self):
        self.assertEqual(self.lab(1000, "ok", 0, 200), "Trapped")
        self.assertEqual(self.lab(1000, "ok", 0, 950), "Costly Exit")
        self.assertEqual(self.lab(1000, "ok", None, 200), "Trapped")

    def test_dead_pool_and_no_route(self):
        self.assertEqual(self.lab(100, "ok", 0, 0.5), "Trapped")
        self.assertEqual(self.lab(100, "no_route", 100, 0), "Trapped")

    def test_failed_quote_is_not_zero(self):
        self.assertEqual(self.lab(100, "failed", None, None), "Quote failed")

    def test_exit_better_than_paper_is_easy(self):
        self.assertEqual(self.lab(100, "ok", 0.2, 101), "Easy Exit")


class NetClassifyTests(unittest.TestCase):
    def test_quote_classification(self):
        self.assertEqual(net.classify_quote_response(400, {"error": "x"})["state"], "no_route")
        ok = net.classify_quote_response(200, {"outAmount": "123", "priceImpactPct": "0.0123",
                                               "routePlan": [{"swapInfo": {"label": "Raydium"}}]})
        self.assertEqual(ok["state"], "ok")
        self.assertAlmostEqual(ok["priceImpactPct"], 1.23)
        self.assertEqual(ok["routeLabels"], ["Raydium"])
        self.assertEqual(net.classify_quote_response(429, None)["state"], "failed")
        self.assertEqual(net.classify_quote_response(200, {"oops": 1})["state"], "failed")

    def test_allowlist(self):
        for bad in ("http://lite-api.jup.ag/x", "https://evil.example/x", "https://lite-api.jup.ag:8443/x"):
            with self.assertRaises(net.NetError):
                net._check_url(bad)
        net._check_url("https://lite-api.jup.ag/swap/v1/quote")

    def test_rpc_method_allowlist(self):
        with self.assertRaises(net.NetError):
            net.rpc_call(net.MAINNET_RPC, "sendTransaction", [])

    def test_price_cross_check_prefers_jupiter_when_dex_broken(self):
        def get(url):
            if "dexscreener" in url:
                return [{"baseToken": {"address": JITO, "symbol": "JitoSOL", "name": "Jito Staked SOL"},
                         "quoteToken": {"address": "X"}, "priceUsd": "799536.70", "liquidity": {"usd": 181461619}}]
            if "price/v3" in url:
                return {JITO: {"usdPrice": 80.17}}
            raise AssertionError(url)
        p = net.fetch_token_prices([JITO], 80.0, get=get)
        self.assertAlmostEqual(p[JITO]["usd"], 80.17)
        self.assertEqual(p[JITO]["symbol"], "JitoSOL")

    def test_price_cross_check_keeps_dex_when_close(self):
        def get(url):
            if "dexscreener" in url:
                return [{"baseToken": {"address": BONK, "symbol": "Bonk"}, "quoteToken": {"address": "X"},
                         "priceUsd": "0.0000020", "liquidity": {"usd": 5e6}}]
            return {BONK: {"usdPrice": 0.0000021}}
        p = net.fetch_token_prices([BONK], 80.0, get=get)
        self.assertAlmostEqual(p[BONK]["usd"], 0.0000020)

    def test_token_account_failover_and_error_not_empty(self):
        calls = []

        def rpc_fail(host, method, params):
            calls.append(host)
            raise net.WalletReadError()
        with self.assertRaises(net.WalletReadError):
            net.fetch_token_accounts(WALLET, rpc=rpc_fail)
        self.assertEqual(calls, [net.MAINNET_RPC, net.POCKET_RPC])

        def rpc_err_shape(host, method, params):
            return {"value": None}
        with self.assertRaises(net.WalletReadError):
            net.fetch_token_accounts(WALLET, rpc=rpc_err_shape)

    def test_merge_accounts(self):
        m = net.merge_token_accounts([
            {"mint": BONK, "amountRaw": "5", "decimals": 5, "tokenProgram": "spl-token"},
            {"mint": BONK, "amountRaw": "7", "decimals": 5, "tokenProgram": "spl-token"}])
        self.assertEqual(len(m), 1)
        self.assertEqual(m[0]["amountRaw"], "12")


def fake_source(accounts, prices, quotes, lamports="1000000000", sol=100.0, balance_error=False):
    def bal(w):
        if balance_error:
            raise net.WalletReadError()
        return lamports
    return Source(sol_price=lambda: sol, balance=bal, token_accounts=lambda w: list(accounts),
                  token_prices=lambda mints, s: dict(prices),
                  sell_quote=lambda m, a: quotes.get(m, {"state": "failed"}))


def acct(mint, raw, dec, prog="spl-token"):
    return {"mint": mint, "amountRaw": raw, "decimals": dec, "tokenProgram": prog}


class ScanTests(unittest.TestCase):
    def test_secret_never_calls_network(self):
        def boom(*a, **k):
            raise AssertionError("network called for secret input")
        src = Source(sol_price=boom, balance=boom, token_accounts=boom, token_prices=boom, sell_quote=boom)
        for s in (SEED, HEX64, "0x" + HEX64, json.dumps(list(range(64)))):
            r = scan_wallet(s, src)
            self.assertEqual(r["status"], "bad_input")
            self.assertTrue(r["refused_private"])
            self.assertNotIn("abandon", fmt.render(r))
            self.assertNotIn(HEX64, fmt.render(r))

    def test_read_error_is_not_empty_wallet(self):
        r = scan_wallet(WALLET, fake_source([], {}, {}, balance_error=True))
        self.assertEqual(r["status"], "read_error")
        text = fmt.render(r)
        self.assertIn("Couldn't read this wallet", text)
        self.assertIn("does NOT mean the wallet is empty", text)
        self.assertNotIn("$0.00", text)

    def test_clean_wallet(self):
        src = fake_source([acct(BONK, "100000000", 5)], {BONK: {"usd": 0.001, "symbol": "Bonk"}},
                          {BONK: {"state": "ok", "outAmount": "9900000", "priceImpactPct": 0.5}})
        r = scan_wallet(WALLET, src)
        self.assertEqual(r["status"], "ok")
        s = r["summary"]
        self.assertAlmostEqual(s["paperUsd"], 101.0)   # 1 SOL * $100 + 1000 BONK * $0.001
        self.assertAlmostEqual(s["exitUsd"], 100.99)
        self.assertFalse(s["incomplete"])
        labels = {h["symbol"]: h["label"] for h in r["holdings"]}
        self.assertEqual(labels["SOL"], "Cash")
        self.assertEqual(labels["Bonk"], "Easy Exit")

    def test_heavy_loss_with_zero_impact_is_trapped(self):
        src = fake_source([acct(BONK, "100000000", 5)], {BONK: {"usd": 1.0, "symbol": "MEME"}},
                          {BONK: {"state": "ok", "outAmount": "2000000", "priceImpactPct": 0}})
        r = scan_wallet(WALLET, src)
        meme = [h for h in r["holdings"] if h["symbol"] == "MEME"][0]
        self.assertEqual(meme["label"], "Trapped")

    def test_failed_quote_marks_incomplete(self):
        src = fake_source([acct(BONK, "100000000", 5)], {BONK: {"usd": 0.001, "symbol": "Bonk"}}, {})
        r = scan_wallet(WALLET, src)
        self.assertTrue(r["summary"]["incomplete"])
        text = fmt.render(r)
        self.assertIn("not final", text)
        self.assertIn("not $0", text)

    def test_no_route_is_trapped_zero_exit(self):
        src = fake_source([acct(BONK, "100000000", 5)], {BONK: {"usd": 0.001, "symbol": "Bonk"}},
                          {BONK: {"state": "no_route"}})
        r = scan_wallet(WALLET, src)
        b = [h for h in r["holdings"] if h["symbol"] == "Bonk"][0]
        self.assertEqual(b["label"], "Trapped")
        self.assertEqual(b["exitUsd"], 0.0)

    def test_junk_hidden(self):
        src = fake_source([acct(BONK, "1000", 5), acct(JITO, "5", 9)], {BONK: {"usd": 0.001, "symbol": "Bonk"}}, {})
        r = scan_wallet(WALLET, src)
        self.assertEqual(len(r["junk"]), 2)
        self.assertIn("Hidden tiny or unpriced coins: 2", fmt.render(r))

    def test_wrapped_sol_labelled(self):
        src = fake_source([acct(net.SOL_MINT, "500000000", 9)], {}, {})
        r = scan_wallet(WALLET, src)
        self.assertIn("SOL (wrapped)", fmt.render(r))

    def test_concurrent_scans_do_not_clobber_v1_mustfix_1(self):
        import threading
        out = {}

        def run(name, src):
            out[name] = scan_wallet(WALLET, src)
        a = fake_source([acct(BONK, "100000000", 5)], {BONK: {"usd": 0.001, "symbol": "Bonk"}},
                        {BONK: {"state": "ok", "outAmount": "9900000", "priceImpactPct": 0.5}})
        b = fake_source([], {}, {}, lamports="0")
        ts = [threading.Thread(target=run, args=("a%d" % i, a)) for i in range(4)] + \
             [threading.Thread(target=run, args=("b%d" % i, b)) for i in range(4)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        for k, v in out.items():
            if k.startswith("a"):
                self.assertAlmostEqual(v["summary"]["paperUsd"], 101.0)
            else:
                self.assertAlmostEqual(v["summary"]["paperUsd"], 0.0)


class FormatTests(unittest.TestCase):
    def test_label_safe_symbols(self):
        self.assertNotIn("@", fmt.safe_text("@admin"))
        self.assertIn("evil[.]com", fmt.safe_text("evil.com"))
        self.assertEqual(fmt.safe_symbol({"symbol": "PORNcoin"}), "[name hidden]")

    def test_usage(self):
        u = fmt.usage()
        self.assertIn("/bags <public wallet>", u)
        self.assertIn("Not financial advice", u)

    def test_render_under_limit_and_label_safe(self):
        accts = [acct("Mint%040d" % i, "100000000", 5) for i in range(0)]
        src = fake_source(accts + [acct(BONK, "100000000", 5)], {BONK: {"usd": 0.001, "symbol": "@evil.site"}},
                          {BONK: {"state": "ok", "outAmount": "9900000", "priceImpactPct": 0.5}})
        text = fmt.render(scan_wallet(WALLET, src))
        self.assertLessEqual(len(text), 4096)
        self.assertNotIn("@", text)
        self.assertNotIn("http", text)
        self.assertIn("Not financial advice", text)
        self.assertIn("Paper value", text)
        self.assertIn("Real exit value", text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
