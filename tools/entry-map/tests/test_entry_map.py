#!/usr/bin/env python3
"""Unit tests for the Holder Entry Map core (offline, mocked network)."""
import base64
import hashlib
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from entrymap import check, demos, inputs, net, render, scan  # noqa: E402

MINT = "DtcicPCKTKeAh7TDEzTym3hXeoHAoMiBdYJhMYxZpump"
WSOL = scan.WSOL
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
SEED = " ".join(["abandon"] * 11 + ["about"])  # standard BIP39 test-vector words, not a real wallet
LAUNCH = 1_790_000_000
NOW = LAUNCH + 30 * 86400
from entrymap.addresses import is_solana_address  # noqa: E402


def b58encode(b):
    n = int.from_bytes(b, "big")
    s = ""
    while n:
        n, r = divmod(n, 58)
        s = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"[r] + s
    return s


HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def addr(tag):
    import hashlib
    a = b58encode(hashlib.sha256(tag.encode()).digest())
    if not is_solana_address(a):
        raise ValueError(a)
    return a


def plus_key():
    for i in range(2000):
        cand = base64.b64encode(bytes([(i * 7 + j * 13) % 256 for j in range(64)])).decode()
        if "+" in cand and "/" in cand:
            return cand
    raise AssertionError("no key")


class TestInputs(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(inputs.parse_input("")["kind"], "empty")
        self.assertEqual(inputs.parse_input("help")["kind"], "empty")

    def test_mint(self):
        p = inputs.parse_input(MINT)
        self.assertEqual((p["kind"], p["address"]), ("address", MINT))

    def test_links(self):
        for link, hint in (("https://solscan.io/token/" + MINT, "token"),
                           ("https://explorer.solana.com/token/" + MINT, "token"),
                           ("solscan.io/token/" + MINT + "?cluster=mainnet", "token"),
                           ("https://solana.fm/token/" + MINT, "token"),
                           ("https://pump.fun/coin/" + MINT, "token"),
                           ("https://pump.fun/" + MINT, "token"),
                           ("https://birdeye.so/token/" + MINT + "?chain=solana", "token"),
                           ("https://dexscreener.com/solana/" + MINT, "dexpair"),
                           ("https://solscan.io/account/" + MINT, "account")):
            p = inputs.parse_input(link)
            self.assertEqual(p["kind"], "address", link)
            self.assertEqual(p["address"], MINT, link)
            self.assertEqual(p["hint"], hint, link)

    def test_invalid(self):
        self.assertEqual(inputs.parse_input("https://example.com/x")["kind"], "invalid")
        self.assertEqual(inputs.parse_input("hello world")["kind"], "invalid")
        self.assertEqual(inputs.parse_input("0x" + "a" * 40)["kind"], "invalid")

    def test_demos(self):
        self.assertEqual(inputs.parse_input("demo")["kind"], "demo_list")
        for d in ("sniperheavy", "organic", "underwater"):
            self.assertEqual(inputs.parse_input("demo " + d)["demo"], d)
        self.assertEqual(inputs.parse_input("demo sniper")["demo"], "sniperheavy")
        self.assertEqual(inputs.parse_input("demo nope")["kind"], "demo_unknown")

    def test_secrets(self):
        kp = base64.b64encode(bytes(range(64))).decode()
        plus = plus_key()
        for s in (SEED, ",".join(SEED.split()), kp, "a3" * 32,
                  "https://solscan.io/token/" + kp.replace("+", "%2B"),
                  "https://solscan.io/account/" + plus,
                  "https://solscan.io/account/" + plus.replace("+", "%2B"),
                  "https://solscan.io/token/" + plus.replace("/", "%2F")):
            self.assertEqual(inputs.parse_input(s)["kind"], "secret", s[:20])

    def test_public_not_secret(self):
        for s in (MINT, "https://solscan.io/token/" + MINT, "https://dexscreener.com/solana/" + MINT,
                  "https://pump.fun/coin/" + MINT, "demo sniperheavy"):
            self.assertNotEqual(inputs.parse_input(s)["kind"], "secret", s)

    def test_guard_copied_unchanged(self):
        for f in ("secret_guard.py", "web_secrets.py"):
            a = hashlib.sha256(open(os.path.join(HERE, "entrymap", f), "rb").read()).hexdigest()
            b = hashlib.sha256(open("/workspace/tools/pnl-helper/pnlhelper/" + f, "rb").read()).hexdigest()
            self.assertEqual(a, b, f)

    def test_link_secret_checks_same_as_pnl(self):
        src_a = open(os.path.join(HERE, "entrymap", "inputs.py"), encoding="utf-8").read()
        src_b = open("/workspace/tools/pnl-helper/pnlhelper/inputs.py", encoding="utf-8").read()

        def block(src):
            return src[src.index("_LINK_PART_RE"):src.index("def parse_input")].split("\n\ndef _csv_flag")[0].rstrip()
        self.assertEqual(block(src_a), block(src_b))


def tb(mint, owner, amt, idx=0):
    return {"accountIndex": idx, "mint": mint, "owner": owner,
            "uiTokenAmount": {"uiAmountString": str(amt), "uiAmount": float(amt), "decimals": 6}}


def tx(owner, pre_sol, post_sol, pre_tok=(), post_tok=(), fee=5000):
    keys = [owner, "E7qDNxgBiNMGmnbY9CHVw3bHGz3JQimt1z4FSCXRqmpS"]
    return {"blockTime": LAUNCH + 60, "transaction": {"message": {"accountKeys": [{"pubkey": k} for k in keys]}},
            "meta": {"err": None, "fee": fee, "preBalances": [pre_sol, 0], "postBalances": [post_sol, 0],
                     "preTokenBalances": list(pre_tok), "postTokenBalances": list(post_tok)}}


class TestEntry(unittest.TestCase):
    O = addr("Ownr")

    def test_sol_buy(self):
        t = tx(self.O, 5_000_000_000, 2_998_000_000, [], [tb(MINT, self.O, 1_000_000)])
        e = scan.entry_from_tx(t, self.O, MINT, 120)
        self.assertEqual(e["how"], "buy")
        self.assertAlmostEqual(e["price_sol"], 2.001995 / 1_000_000, places=12)

    def test_stable_buy(self):
        t = tx(self.O, 1_000_000_000, 997_900_000, [tb(USDC, self.O, 100, 1)],
               [tb(USDC, self.O, 40, 1), tb(MINT, self.O, 2000)])
        e = scan.entry_from_tx(t, self.O, MINT, 120)
        self.assertEqual(e["how"], "buy")
        self.assertAlmostEqual(e["price_sol"], (60 / 120) / 2000, places=12)

    def test_transfer(self):
        t = tx(self.O, 1_000_000_000, 999_995_000, [], [tb(MINT, self.O, 5000)])
        self.assertEqual(scan.entry_from_tx(t, self.O, MINT, 120)["how"], "transfer")

    def test_rent_only_is_not_buy(self):
        # token account creation rent ~0.0015 SOL must not be read as a payment
        t = tx(self.O, 1_000_000_000, 998_480_000, [], [tb(MINT, self.O, 5000)])
        self.assertEqual(scan.entry_from_tx(t, self.O, MINT, 120)["how"], "transfer")

    def test_other_coin_swap(self):
        other = addr("PAY")
        t = tx(self.O, 1_000_000_000, 998_480_000, [tb(other, self.O, 300, 2)],
               [tb(other, self.O, 150, 2), tb(MINT, self.O, 5000)])
        self.assertEqual(scan.entry_from_tx(t, self.O, MINT, 120)["how"], "swap_other")

    def test_no_token_gain_unknown(self):
        t = tx(self.O, 1_000_000_000, 998_000_000, [], [tb(MINT, self.O, 0)])
        self.assertEqual(scan.entry_from_tx(t, self.O, MINT, 120)["how"], "unknown")
        self.assertEqual(scan.entry_from_tx(None, self.O, MINT, 120)["how"], "unknown")

    def test_buckets(self):
        self.assertEqual(scan.bucket_for(LAUNCH + 600, LAUNCH, NOW), "launch")
        self.assertEqual(scan.bucket_for(LAUNCH + 5000, LAUNCH, NOW), "early")
        self.assertEqual(scan.bucket_for(LAUNCH + 10 * 86400, LAUNCH, NOW), "mid")
        self.assertEqual(scan.bucket_for(NOW - 86400, LAUNCH, NOW), "late")
        self.assertEqual(scan.bucket_for(None, LAUNCH, NOW), "unknown")
        self.assertEqual(scan.bucket_for(LAUNCH + 600, None, NOW), "unknown")
        # busy account: oldest seen is an upper bound
        self.assertEqual(scan.bucket_for(LAUNCH + 600, LAUNCH, NOW, False), "launch")
        self.assertEqual(scan.bucket_for(LAUNCH + 10 * 86400, LAUNCH, NOW, False), "unknown")

    def test_pnl_state(self):
        self.assertEqual(scan.pnl_state(1.0, 2.0)[0], "profit")
        self.assertEqual(scan.pnl_state(2.0, 1.0)[0], "loss")
        self.assertEqual(scan.pnl_state(1.0, 1.0)[0], "flat")
        self.assertEqual(scan.pnl_state(None, 1.0), (None, None))

    def test_parse_iso(self):
        self.assertEqual(scan.parse_iso("2026-10-06T18:29:44.467389327Z"), 1791311384.0)
        self.assertIsNone(scan.parse_iso("0001-01-01T00:00:00Z"))
        self.assertIsNone(scan.parse_iso(None))


class TestInfra(unittest.TestCase):
    def test_labels(self):
        known = {"PoolOwner111": {"name": "Pump Fun AMM", "type": "AMM"},
                 "VaultOwner11": {"name": "Streamflow Vault", "type": "LOCKER"}}
        self.assertEqual(scan.infra_label({"owner": scan.SYSTEM_PROGRAM, "address": "x"}, {}, set()), "burn")
        self.assertEqual(scan.infra_label({"owner": "PoolOwner111", "address": "x"}, known, set()), "Pump Fun AMM")
        self.assertEqual(scan.infra_label({"owner": "VaultOwner11", "address": "x"}, known, set()), "Streamflow Vault")
        self.assertEqual(scan.infra_label({"owner": "M", "address": "x"}, {}, {"M"}), "pool")
        self.assertIsNone(scan.infra_label({"owner": "Normal", "address": "x"}, known, set()))

    def test_market_addresses(self):
        rc = {"markets": [{"pubkey": MINT, "liquidityA": addr("Liq")}], "lockers": {addr("Lock"): {}}}
        m = scan.market_addresses(rc)
        self.assertIn(MINT, m)
        self.assertIn(addr("Liq"), m)
        self.assertIn(addr("Lock"), m)


class TestDemosAndRender(unittest.TestCase):
    def test_demo_verdicts(self):
        self.assertEqual(demos.demo_report("sniperheavy")["level"], "high")
        self.assertEqual(demos.demo_report("organic")["level"], "low")
        r = demos.demo_report("underwater")
        self.assertIn("higher price", r["verdict"])

    def test_demo_text(self):
        for d in demos.DEMO_ORDER:
            t = render.render_report(demos.demo_report(d), demo=True)
            self.assertIn("DEMO", t)
            self.assertIn("NFA", t)
            self.assertIn("Read-only", t)
            self.assertNotIn("@", t)
            self.assertNotIn("http", t)
            self.assertLessEqual(len(t.encode("utf-16-le")) // 2, 4096)

    def test_usage_blocked_list(self):
        self.assertIn("/entrymap <token mint>", render.usage())
        self.assertIn("/holderentry", render.usage())
        self.assertIn("STOP", render.blocked())
        for d in demos.DEMO_ORDER:
            self.assertIn("demo " + d, render.demo_list())

    def test_price_format(self):
        self.assertEqual(render.price(0.0000040), "0.000004")
        self.assertEqual(render.price(None), "?")


# ---------------------------------------------------------------- mocked live scan

def make_world(scenario="sniper"):
    owners = [addr("H%d" % i) for i in range(6)]
    tas = [addr("T%d" % i) for i in range(6)]
    pool_owner = addr("Pool")
    dev = addr("Dev")
    top = [{"address": addr("PoolT"), "owner": pool_owner, "pct": 20.0},
           {"address": addr("DevT"), "owner": dev, "pct": 5.0}]
    pcts = [6.0, 5.0, 4.0, 3.0, 2.0, 1.0]
    for ta, o, p in zip(tas, owners, pcts, strict=True):
        top.append({"address": ta, "owner": o, "pct": p, "insider": False})
    rc = {"mint": MINT, "creator": dev, "detectedAt": "2026-09-21T14:13:20Z", "topHolders": top,
          "knownAccounts": {pool_owner: {"name": "Pump Fun AMM", "type": "AMM"}},
          "markets": [{"marketType": "pump_fun_amm", "pubkey": pool_owner}],
          "tokenMeta": {"symbol": "TESTCAT", "name": "Test Cat"}, "totalHolders": 900}
    if scenario == "sniper":
        offsets = [60, 120, 300, 600, 1800, 3000]
        paid = [0.2, 0.2, 0.3, 0.3, 0.4, 0.4]      # SOL paid for 1,000,000 tokens
    elif scenario == "underwater":
        offsets = [5 * 86400, 6 * 86400, 8 * 86400, 9 * 86400, 10 * 86400, 11 * 86400]
        paid = [50, 50, 40, 40, 30, 30]
    else:
        offsets = [600, 2 * 86400, 8 * 86400, 12 * 86400, 20 * 86400, 25 * 86400]
        paid = [1, 2, 3, 2, 2, 3]
    launch = scan.parse_iso(rc["detectedAt"])
    sigs, txs = {}, {}
    for i, ta in enumerate(tas):
        sig = "sig%d" % i
        sigs[ta] = [{"signature": sig, "blockTime": int(launch + offsets[i]), "err": None}]
        o = owners[i]
        lamports = int(paid[i] * 1e9)
        txs[sig] = {"blockTime": int(launch + offsets[i]),
                    "transaction": {"message": {"accountKeys": [{"pubkey": o}, {"pubkey": pool_owner}]}},
                    "meta": {"err": None, "fee": 5000, "preBalances": [10_000_000_000, 0],
                             "postBalances": [10_000_000_000 - lamports - 5000, 0],
                             "preTokenBalances": [], "postTokenBalances": [tb(MINT, o, 1_000_000)]}}
    return rc, sigs, txs, owners


class TestScan(unittest.TestCase):
    def run_scan(self, scenario, rc_override=None):
        rc, sigs, txs, owners = make_world(scenario)
        if rc_override:
            rc_override(rc)
        calls = []

        def rpc(method, params):
            calls.append(method)
            if method == "getMultipleAccounts":
                return {"value": [{"owner": scan.SYSTEM_PROGRAM} for _ in params[0]]}
            if method == "getSignaturesForAddress":
                return list(sigs.get(params[0], []))
            if method == "getTransaction":
                return txs.get(params[0])
            if method == "getAccountInfo":
                return {"value": {"owner": scan.SPL_TOKEN_PROGRAM, "data": {"parsed": {"type": "mint"}}}}
            raise net.RpcError("unexpected " + method)

        def get(url):
            calls.append(url)
            if "rugcheck" in url:
                return rc
            if "dexscreener" in url and WSOL in url:
                return {"pairs": [{"chainId": "solana", "baseToken": {"address": WSOL},
                                   "quoteToken": {"symbol": "USDC"}, "priceUsd": "100", "liquidity": {"usd": 1e9}}]}
            if "dexscreener" in url:
                # USDC-quoted pair: priceNative equals priceUsd, must NOT be used as SOL price
                return {"pairs": [{"chainId": "solana", "baseToken": {"address": MINT, "symbol": "TESTCAT"},
                                   "quoteToken": {"symbol": "USDC", "address": USDC}, "priceUsd": "0.001",
                                   "priceNative": "0.001", "pairCreatedAt": (scan.parse_iso(rc["detectedAt"]) + 60) * 1000,
                                   "liquidity": {"usd": 50000}, "marketCap": 1000000}]}
            raise net.RpcError("unexpected url")

        rep = scan.analyze_token(MINT, rpc, get, now=scan.parse_iso(rc["detectedAt"]) + 30 * 86400)
        return rep, calls

    def test_sniper(self):
        rep, calls = self.run_scan("sniper")
        self.assertEqual(rep["level"], "high")
        self.assertAlmostEqual(rep["price_sol"], 0.00001)
        self.assertEqual([s["skip"] for s in rep["skipped"]], ["pool", "dev wallet"])
        self.assertTrue(all(h["bucket"] == "launch" for h in rep["holders"]))
        self.assertTrue(all(h["pnl"] == "profit" for h in rep["holders"]))
        text = render.render_report(rep)
        self.assertIn("sell-overhang", text)
        self.assertIn("$TESTCAT", text)
        self.assertLessEqual(set(calls) - {c for c in calls if isinstance(c, str) and c.startswith("http")},
                             {"getMultipleAccounts", "getSignaturesForAddress", "getTransaction"})

    def test_underwater(self):
        rep, _ = self.run_scan("underwater")
        self.assertIn("higher price", rep["verdict"])
        self.assertTrue(all(h["pnl"] == "loss" for h in rep["holders"]))

    def test_organic(self):
        rep, _ = self.run_scan("organic")
        self.assertEqual(rep["level"], "low")

    def test_program_owner_skipped(self):
        rc, sigs, txs, owners = make_world("sniper")

        def rpc(method, params):
            if method == "getMultipleAccounts":
                return {"value": [{"owner": "Prog111" if o == owners[0] else scan.SYSTEM_PROGRAM} for o in params[0]]}
            if method == "getSignaturesForAddress":
                return list(sigs.get(params[0], []))
            if method == "getTransaction":
                return txs.get(params[0])
            raise net.RpcError("unexpected")

        def get(url):
            if "rugcheck" in url:
                return rc
            return {"pairs": []}
        rep = scan.analyze_token(MINT, rpc, get, now=NOW)
        self.assertNotIn(owners[0], [h["owner"] for h in rep["holders"]])
        self.assertIn("program account (pool or vault)", [s["skip"] for s in rep["skipped"]])

    def test_busy_holder(self):
        rc, sigs, txs, owners = make_world("organic")
        busy_ta = [h["address"] for h in rc["topHolders"] if h["owner"] == owners[0]][0]

        def rpc(method, params):
            if method == "getMultipleAccounts":
                return {"value": [{"owner": scan.SYSTEM_PROGRAM} for _ in params[0]]}
            if method == "getSignaturesForAddress":
                if params[0] == busy_ta:
                    before = params[1].get("before")
                    n = int(before[1:]) + 1 if before else 0
                    return [{"signature": "b%d" % (n * 1000 + k), "blockTime": int(NOW - n * 1000 - k), "err": None}
                            for k in range(1000)]
                return list(sigs.get(params[0], []))
            if method == "getTransaction":
                return txs.get(params[0])
            raise net.RpcError("unexpected")

        def get(url):
            return rc if "rugcheck" in url else {"pairs": []}
        rep = scan.analyze_token(MINT, rpc, get, now=scan.parse_iso(rc["detectedAt"]) + 30 * 86400)
        h0 = [h for h in rep["holders"] if h["owner"] == owners[0]][0]
        self.assertFalse(h0["reached_start"])
        self.assertEqual(h0["how"], "busy")
        self.assertIn("too busy", render.render_report(rep))

    def test_check_paths(self):
        self.assertIn("Holder Entry Map", check.run("")[0])
        self.assertIn("demo sniperheavy", check.run("demo")[0])
        self.assertIn("DEMO", check.run("demo organic")[0])
        text, secret = check.run(SEED)
        self.assertTrue(secret)
        self.assertNotIn("abandon", text)
        self.assertIn("not a Solana token", check.run("nonsense here")[0])

    def test_wallet_rejected(self):
        def rpc(method, params):
            return {"value": {"owner": scan.SYSTEM_PROGRAM, "data": ["", "base64"]}}
        text, secret = check.run("3N2hGTkj2n5fvcg7nJbLVt3RRaLQkNs4Wv4Mon35n91H", rpc, lambda u: {})
        self.assertIn("not a token mint", text)
        self.assertFalse(secret)

    def test_rpc_failure_friendly(self):
        def rpc(method, params):
            raise net.RpcError("HTTP 429", True, 429)
        text, _ = check.run(MINT, rpc, lambda u: {})
        self.assertIn("rate-limiting", text)

    def test_method_allow_list(self):
        for m in ("getAccountInfo", "getSignaturesForAddress", "getTransaction", "getTokenLargestAccounts",
                  "getMultipleAccounts", "getTokenSupply"):
            self.assertIn(m, net.ALLOWED_RPC_METHODS)
        self.assertNotIn("sendTransaction", net.ALLOWED_RPC_METHODS)
        with self.assertRaises(net.RpcError):
            net.rpc_post(net.MAINNET_RPC, "sendTransaction", [])

    def test_endpoint_order(self):
        self.assertEqual(net.PUBLIC_RPCS[0], "https://api.mainnet-beta.solana.com")
        eps = net.rpc_endpoints()
        self.assertTrue(all("helius" not in e for e in eps[:-1]))


if __name__ == "__main__":
    unittest.main()
