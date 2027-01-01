#!/usr/bin/env python3
"""Unit tests for LP Owner Check (offline; network replaced by fakes)."""
import base64
import hashlib
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lpowners import check, demos, inputs, render, scan  # noqa: E402

ALPH = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def b58(b):
    n = int.from_bytes(b, "big")
    s = ""
    while n:
        n, r = divmod(n, 58)
        s = ALPH[r] + s
    return s


def addr(tag):
    return b58(hashlib.sha256(("lpown-" + tag).encode()).digest())


MINT = addr("mint")
CREATOR = addr("creator")
WSOL = scan.WSOL
USDC = scan.USDC
SYS = scan.SYSTEM


def dex_pair(pair, liq, dex="raydium", labels=None, base=MINT, quote=WSOL, base_sym="TEST"):
    p = {"chainId": "solana", "dexId": dex, "pairAddress": pair,
         "baseToken": {"address": base, "symbol": base_sym},
         "quoteToken": {"address": quote, "symbol": "SOL" if quote == WSOL else "USDC"},
         "liquidity": {"usd": liq}}
    if labels:
        p["labels"] = labels
    return p


def holder(owner, pct):
    return {"address": addr("acct-" + owner), "owner": owner, "pct": pct, "amount": 1}


def market(pair, mtype, locked, holders=None, mint_lp=None, other=WSOL, usd=None, cur=None, res=None):
    lp = {"lpLockedPct": locked, "holders": holders or [], "quoteUSD": (usd or 0) / 2, "baseUSD": (usd or 0) / 2}
    if cur is not None:
        lp["currentSupply"] = cur
    if res is not None:
        lp["reserveSupply"] = res
    if mint_lp is None:
        mint_lp = SYS if mtype in scan.POSITION_TYPES else addr("lp-" + pair)
    return {"pubkey": pair, "marketType": mtype, "mintA": MINT, "mintB": other, "mintLP": mint_lp, "lp": lp}


class FakeNet:
    def __init__(self, kind="mint", pairs=None, markets=None, lockers=None, known=None, gecko=None,
                 pair_lookup=None, owner_programs=None, jup=None, rugcheck_fail=False, creator=CREATOR):
        self.kind = kind
        self.pairs = pairs or []
        self.markets = markets or []
        self.lockers = lockers or {}
        self.known = known or {}
        self.gecko = gecko
        self.pair_lookup = pair_lookup or {}
        self.owner_programs = owner_programs or {}
        self.jup = jup
        self.rugcheck_fail = rugcheck_fail
        self.creator = creator

    def rpc(self, method, params):
        if method == "getAccountInfo":
            if self.kind == "mint":
                return {"value": {"owner": "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
                                  "data": {"parsed": {"type": "mint", "info": {}}}}}
            if self.kind == "wallet":
                return {"value": {"owner": SYS, "data": ["", "base64"]}}
            if self.kind == "pool":
                return {"value": {"owner": "LBUZKhRxPF3XUpBCjp4YzTKgLccjZhTSDM9YuVaPwxo", "data": ["", "base64"]}}
            return {"value": None}
        if method == "getMultipleAccounts":
            out = []
            for a in params[0]:
                prog = self.owner_programs.get(a, SYS)
                out.append(None if prog is None else {"owner": prog})
            return {"value": out}
        raise AssertionError(method)

    def get(self, url):
        if "rugcheck" in url:
            if self.rugcheck_fail:
                raise RuntimeError("down")
            return {"creator": self.creator, "markets": self.markets, "lockers": self.lockers,
                    "knownAccounts": self.known, "tokenMeta": {"symbol": "TEST"}}
        if "/latest/dex/pairs/solana/" in url:
            a = url.rsplit("/", 1)[1]
            p = self.pair_lookup.get(a)
            return {"pairs": [p] if p else []}
        if "/latest/dex/tokens/" in url:
            return {"pairs": self.pairs}
        if "geckoterminal" in url:
            return self.gecko if self.gecko is not None else {"data": []}
        if "jup.ag" in url:
            return self.jup if self.jup is not None else []
        raise AssertionError(url)


def run_scan(fake, a=MINT, hint=None):
    return scan.scan_token(a, hint, fake.rpc, fake.get, use_cache=False)


def run_text(fake, text):
    return check.run(text, fake.rpc, fake.get)


class TestInputs(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(inputs.parse_input("")["kind"], "empty")

    def test_mint(self):
        p = inputs.parse_input(MINT)
        self.assertEqual((p["kind"], p["address"]), ("address", MINT))

    def test_dex_link(self):
        p = inputs.parse_input("https://dexscreener.com/solana/" + MINT)
        self.assertEqual(p["kind"], "address")
        self.assertEqual(p["address"], MINT)

    def test_solscan_and_pump_links(self):
        self.assertEqual(inputs.parse_input("https://solscan.io/token/" + MINT)["address"], MINT)
        self.assertEqual(inputs.parse_input("https://pump.fun/coin/" + MINT)["address"], MINT)

    def test_ticker(self):
        self.assertEqual(inputs.parse_input("$BONK"), {"kind": "ticker", "ticker": "BONK"})
        self.assertEqual(inputs.parse_input("bonk")["kind"], "ticker")

    def test_demos(self):
        for d in demos.DEMO_ORDER:
            self.assertEqual(inputs.parse_input("demo " + d), {"kind": "demo", "demo": d})
        self.assertEqual(inputs.parse_input("demo")["kind"], "demo_list")
        self.assertEqual(inputs.parse_input("demo nope")["kind"], "demo_unknown")

    def test_invalid(self):
        self.assertEqual(inputs.parse_input("https://example.com/claim")["kind"], "invalid")
        self.assertEqual(inputs.parse_input("hello world foo")["kind"], "invalid")

    def test_secret_seed(self):
        seed = " ".join(["abandon"] * 11 + ["about"])
        self.assertEqual(inputs.parse_input(seed)["kind"], "secret")
        self.assertEqual(inputs.parse_input(",".join(seed.split()))["kind"], "secret")

    def test_secret_base64_in_link(self):
        kp = base64.b64encode(bytes(range(64))).decode()
        self.assertEqual(inputs.parse_input(kp)["kind"], "secret")
        self.assertEqual(inputs.parse_input("https://solscan.io/account/" + kp.replace("+", "%2B"))["kind"], "secret")

    def test_plus_slash_base64_link(self):
        plus = None
        for i in range(2000):
            cand = base64.b64encode(bytes([(i * 7 + j * 13) % 256 for j in range(64)])).decode()
            if "+" in cand and "/" in cand:
                plus = cand
                break
        self.assertIsNotNone(plus)
        for form in (plus, plus.replace("+", "%2B"), plus.replace("/", "%2F")):
            self.assertEqual(inputs.parse_input("https://solscan.io/token/" + form)["kind"], "secret", form)
        text, secret = check.run("https://solscan.io/token/" + plus)
        self.assertTrue(secret)
        self.assertIn("STOP", text)
        self.assertNotIn(plus[:20], text)

    def test_hex_key(self):
        self.assertEqual(inputs.parse_input("a3" * 32)["kind"], "secret")

    def test_public_mint_not_secret(self):
        self.assertNotEqual(inputs.parse_input("https://dexscreener.com/solana/" + MINT)["kind"], "secret")


class TestClassify(unittest.TestCase):
    def test_pool_kinds(self):
        self.assertEqual(scan.pool_kind("meteoraDlmm", SYS), "position")
        self.assertEqual(scan.pool_kind("meteora_damm_v2", SYS), "position")
        self.assertEqual(scan.pool_kind("raydium_clmm", SYS), "position")
        self.assertEqual(scan.pool_kind("orca", SYS), "position")
        self.assertEqual(scan.pool_kind("meteora", None, "meteora", ["DLMM Pro"]), "position")
        self.assertEqual(scan.pool_kind("pump_fun_amm", addr("x")), "pumpswap")
        self.assertEqual(scan.pool_kind("pump_fun", None), "launchpad")
        self.assertEqual(scan.pool_kind("raydium_cpmm", addr("lp")), "lp")
        self.assertEqual(scan.pool_kind("meteora", addr("lp"), "meteora", ["DYN"]), "lp")
        self.assertEqual(scan.pool_kind(None, None), "unknown")


class TestVerdicts(unittest.TestCase):
    def test_raydium_locked(self):
        p1 = addr("p1")
        lp = addr("lpmint1")
        fake = FakeNet(pairs=[dex_pair(p1, 100000)],
                       markets=[market(p1, "raydium_cpmm", 99.5, [holder(addr("h1"), 0.5)], mint_lp=lp)],
                       lockers={lp: {"type": "raydium_locker", "unlockDate": 0, "uri": "pool_id=" + p1}})
        rep = run_scan(fake)
        self.assertEqual(rep["verdict"], "safe")
        text = render.render_report(rep)
        self.assertIn("LP CAN'T BE PULLED", text)
        self.assertIn("lock has no end date", text)

    def test_raydium_burned(self):
        p1 = addr("pb")
        fake = FakeNet(pairs=[dex_pair(p1, 50000)],
                       markets=[market(p1, "raydium", 100.0, [holder(SYS, 100.0)], cur=0, res=10**12)])
        rep = run_scan(fake)
        self.assertEqual(rep["verdict"], "safe")
        self.assertIn("burn address", render.render_report(rep))

    def test_pumpswap_launchpad(self):
        p1 = addr("ps")
        d1 = addr("dlmm")
        fake = FakeNet(pairs=[dex_pair(p1, 60000, "pumpswap"), dex_pair(d1, 15000, "meteora", ["DLMM"])],
                       markets=[market(p1, "pump_fun_amm", 100.0, cur=0, res=4193388282950),
                                market(d1, "meteoraDlmm", 0.0)])
        rep = run_scan(fake)
        self.assertEqual(rep["verdict"], "safe")
        text = render.render_report(rep)
        self.assertIn("locked by the launchpad", text)
        self.assertIn("position-based pool", text)
        self.assertNotIn("ONE WALLET", text)

    def test_unlocked_creator(self):
        p1 = addr("pu")
        fake = FakeNet(pairs=[dex_pair(p1, 12000, quote=USDC)],
                       markets=[market(p1, "raydium_cpmm", 0.0, [holder(CREATOR, 100.0)], other=USDC)])
        rep = run_scan(fake)
        self.assertEqual(rep["verdict"], "one_wallet")
        self.assertTrue(rep["one_wallet_creator"])
        text = render.render_report(rep)
        self.assertIn("ONE WALLET CAN PULL IT", text)
        self.assertIn("creator", text)

    def test_unlocked_other_wallet(self):
        p1 = addr("pw")
        fake = FakeNet(pairs=[dex_pair(p1, 40000)],
                       markets=[market(p1, "raydium", 0.05, [holder(addr("whale"), 96.0), holder(addr("w2"), 3.9)])])
        rep = run_scan(fake)
        self.assertEqual(rep["verdict"], "one_wallet")
        self.assertFalse(rep["one_wallet_creator"])

    def test_unlocked_shared_is_partly(self):
        p1 = addr("psh")
        hs = [holder(addr("s%d" % i), 12.0) for i in range(8)]
        fake = FakeNet(pairs=[dex_pair(p1, 40000)], markets=[market(p1, "raydium", 4.0, hs)])
        rep = run_scan(fake)
        self.assertEqual(rep["verdict"], "partly")
        self.assertIn("PARTLY PULLABLE", render.render_report(rep))

    def test_dlmm_only_not_unlocked(self):
        d1, d2 = addr("d1"), addr("d2")
        fake = FakeNet(pairs=[dex_pair(d1, 48000, "meteora", ["DLMM"]), dex_pair(d2, 7000, "orca", ["wp"])],
                       markets=[market(d1, "meteoraDlmm", 0.0), market(d2, "orca", 0.0)])
        rep = run_scan(fake)
        self.assertEqual(rep["verdict"], "position")
        text = render.render_report(rep)
        self.assertIn("NOT APPLICABLE: POSITION-BASED POOLS", text)
        self.assertIn("does NOT mean the liquidity is unlocked", text)
        self.assertNotIn("ONE WALLET CAN PULL IT", text)
        self.assertNotIn("PARTLY PULLABLE", text)

    def test_clmm_odd_locked_pct_still_position(self):
        c1 = addr("clmm")
        fake = FakeNet(pairs=[dex_pair(c1, 30000, "raydium", ["CLMM"])], markets=[market(c1, "raydium_clmm", 50.0)])
        self.assertEqual(run_scan(fake)["verdict"], "position")

    def test_damm_v2_position(self):
        c1 = addr("damm2")
        fake = FakeNet(pairs=[dex_pair(c1, 30000, "meteora", ["DYN2"])], markets=[market(c1, "meteora_damm_v2", 0.0)])
        self.assertEqual(run_scan(fake)["verdict"], "position")

    def test_mixed_small_side_pool_stays_green(self):
        m, s = addr("mm"), addr("ms")
        fake = FakeNet(pairs=[dex_pair(m, 96000), dex_pair(s, 2400, quote=USDC)],
                       markets=[market(m, "raydium", 98.9, [holder(addr("x"), 1.1)]),
                                market(s, "raydium_cpmm", 0.0, [holder(addr("side"), 100.0)], other=USDC)])
        rep = run_scan(fake)
        self.assertEqual(rep["verdict"], "safe")
        self.assertIn("small side pool", render.render_report(rep))

    def test_big_unlocked_side_pool_partly(self):
        m, s = addr("bm"), addr("bs")
        fake = FakeNet(pairs=[dex_pair(m, 60000), dex_pair(s, 40000)],
                       markets=[market(m, "raydium", 99.0),
                                market(s, "raydium_cpmm", 0.0, [holder(addr("a"), 30.0), holder(addr("b"), 30.0),
                                                                holder(addr("c"), 40.0)])])
        rep = run_scan(fake)
        self.assertIn(rep["verdict"], ("partly", "one_wallet"))
        self.assertNotEqual(rep["verdict"], "safe")

    def test_unlock_soon_downgrades(self):
        p1 = addr("soon")
        lp = addr("lpsoon")
        import time
        fake = FakeNet(pairs=[dex_pair(p1, 50000)], markets=[market(p1, "raydium", 99.0, mint_lp=lp)],
                       lockers={lp: {"type": "raydium_locker", "unlockDate": time.time() + 3 * 86400}})
        rep = run_scan(fake)
        self.assertEqual(rep["verdict"], "partly")
        self.assertIn("lock ends soon", render.render_report(rep))

    def test_program_held_not_one_wallet(self):
        p1 = addr("prog")
        vault = addr("vault")
        fake = FakeNet(pairs=[dex_pair(p1, 20000, "meteora", ["DYN"])],
                       markets=[market(p1, "meteora", 0.0, [holder(vault, 100.0)])],
                       owner_programs={vault: "Eo7WjKq67rjJQSZxS6z3YkapzY3eMj6Xy8X5EQVn5UaB"})
        rep = run_scan(fake)
        self.assertEqual(rep["verdict"], "partly")
        self.assertIn("program account", render.render_report(rep))

    def test_quote_side_rugcheck_market_ignored(self):
        m, q = addr("qm"), addr("qp")
        fake = FakeNet(pairs=[dex_pair(m, 50000, "pumpswap")],
                       markets=[market(m, "pump_fun_amm", 100.0, cur=0, res=10**12),
                                market(q, "raydium_cpmm", 0.0, [holder(addr("z"), 100.0)], other=addr("othercoin"),
                                       usd=40000)])
        rep = run_scan(fake)
        self.assertEqual(rep["verdict"], "safe")
        self.assertNotIn(q, [p["pair"] for p in rep["counted"]])

    def test_rugcheck_sol_market_missing_from_dex_included(self):
        m, r = addr("dm"), addr("rm")
        fake = FakeNet(pairs=[dex_pair(m, 20000, "orca", ["wp"])],
                       markets=[market(m, "orca", 0.0),
                                market(r, "raydium", 0.0, [holder(CREATOR, 100.0)], usd=80000)])
        rep = run_scan(fake)
        self.assertIn(r, [p["pair"] for p in rep["counted"]])
        self.assertEqual(rep["verdict"], "one_wallet")

    def test_rugcheck_down_could_not_check(self):
        p1 = addr("down")
        fake = FakeNet(pairs=[dex_pair(p1, 50000)], rugcheck_fail=True)
        rep = run_scan(fake)
        self.assertEqual(rep["verdict"], "unknown")
        text = render.render_report(rep)
        self.assertIn("COULD NOT CHECK", text)
        self.assertNotIn("LP CAN'T BE PULLED", text)

    def test_no_pools(self):
        fake = FakeNet(pairs=[], markets=[])
        self.assertEqual(run_scan(fake)["verdict"], "unknown")

    def test_wallet_rejected(self):
        fake = FakeNet(kind="wallet")
        text, _ = run_text(fake, addr("wallet"))
        self.assertIn("looks like a wallet", text)

    def test_pasted_pool_resolves(self):
        pool = addr("pasted")
        fake = FakeNet(kind="pool", pairs=[dex_pair(pool, 50000, "pumpswap")],
                       markets=[market(pool, "pump_fun_amm", 100.0, cur=0, res=10**12)],
                       pair_lookup={pool: dex_pair(pool, 50000, "pumpswap")})
        rep = run_scan(fake, pool)
        self.assertEqual(rep["mint"], MINT)
        self.assertEqual(rep["verdict"], "safe")
        self.assertIn("Pool you pasted", render.render_report(rep))

    def test_ticker_clear(self):
        p1 = addr("tk")
        fake = FakeNet(pairs=[dex_pair(p1, 50000, "pumpswap")],
                       markets=[market(p1, "pump_fun_amm", 100.0, cur=0, res=10**12)],
                       jup=[{"id": MINT, "symbol": "TEST", "liquidity": 50000}])
        text, _ = run_text(fake, "$TEST")
        self.assertIn("LP CAN'T BE PULLED", text)
        self.assertIn("Ticker $TEST", text)

    def test_ticker_ambiguous(self):
        fake = FakeNet(jup=[{"id": MINT, "symbol": "TEST", "liquidity": 5000},
                            {"id": addr("m2"), "symbol": "TEST", "liquidity": 4000}])
        text, _ = run_text(fake, "TEST")
        self.assertIn("More than one coin", text)

    def test_ticker_not_found(self):
        text, _ = run_text(FakeNet(jup=[]), "$ZZZZ")
        self.assertIn("couldn't find", text)


class TestRender(unittest.TestCase):
    def test_demos_render(self):
        want = {"burned": "LP CAN'T BE PULLED", "locked": "LP CAN'T BE PULLED", "pumpswap": "locked by the launchpad",
                "unlocked-dev": "ONE WALLET CAN PULL IT", "dlmm": "NOT APPLICABLE: POSITION-BASED POOLS",
                "mixed": "small side pool"}
        for d, w in want.items():
            text, secret = check.run("demo " + d)
            self.assertFalse(secret)
            self.assertIn("DEMO", text)
            self.assertIn(w, text, d)
            self.assertIn("Read-only", text)
            self.assertIn("NFA", text)
            self.assertNotIn("@", text)
            self.assertNotIn("http", text)
            self.assertLessEqual(len(text.encode("utf-16-le")) // 2, 4096)

    def test_usage_and_secret(self):
        text, _ = check.run("")
        self.assertIn("/lpowners", text)
        self.assertIn("/wholp", text)
        text, secret = check.run(" ".join(["abandon"] * 11 + ["about"]))
        self.assertTrue(secret)
        self.assertIn("STOP", text)

    def test_demo_list(self):
        text, _ = check.run("demo")
        for d in demos.DEMO_ORDER:
            self.assertIn("demo " + d, text)


if __name__ == "__main__":
    unittest.main()
