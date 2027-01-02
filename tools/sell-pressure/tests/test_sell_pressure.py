#!/usr/bin/env python3
"""Unit tests for Sell Pressure Check (offline; network replaced by fakes)."""
import base64
import datetime
import hashlib
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sellpressure import check, demos, inputs, render, scan  # noqa: E402

ALPH = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def b58(b):
    n = int.from_bytes(b, "big")
    s = ""
    while n:
        n, r = divmod(n, 58)
        s = ALPH[r] + s
    return s


def addr(tag):
    return b58(hashlib.sha256(("sell-" + tag).encode()).digest())


MINT, POOL, SIDE = addr("mint"), addr("pool"), addr("side")
DEV, TOP1, TOP2, BOT = addr("dev"), addr("top1"), addr("top2"), addr("bot")
NOW = 1798200000


def iso(ts):
    return datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def trade(i, side, wallet, usd, ago, tx=None, mint=MINT):
    frm, to = (mint, scan.WSOL) if side == "sell" else (scan.WSOL, mint)
    return {"id": "t%s" % i, "type": "trade", "attributes": {
        "block_timestamp": iso(NOW - ago), "tx_hash": tx or ("tx%s" % i), "tx_from_address": wallet,
        "kind": side, "from_token_address": frm, "to_token_address": to, "volume_in_usd": str(usd)}}


def flow(n, buy_usd, sell_usd, start_ago=60, step=20, prefix="f"):
    """n alternating trades, spread over time, from distinct ordinary wallets."""
    rows = []
    for i in range(n):
        side = "buy" if i % 2 == 0 else "sell"
        usd = buy_usd if side == "buy" else sell_usd
        rows.append(trade("%s%d" % (prefix, i), side, addr("%s%d" % (prefix, i)), usd, start_ago + i * step))
    return rows


class FakeNet:
    def __init__(self, kind="mint", trades=None, dex=None, jup=None, rug=None, gecko=None, side_trades=None):
        self.kind, self.trades, self.dex, self.jup, self.rug, self.gecko = kind, trades, dex, jup, rug, gecko
        self.side_trades = side_trades
        self.urls = []

    def rpc(self, method, params):
        if method == "getAccountInfo":
            if self.kind == "mint":
                return {"value": {"owner": "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
                                  "data": {"parsed": {"type": "mint", "info": {}}}}}
            if self.kind == "wallet":
                return {"value": {"owner": "11111111111111111111111111111111", "data": ["", "base64"]}}
            if self.kind == "pool":
                return {"value": {"owner": "pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA", "data": ["", "base64"]}}
            return {"value": None}
        raise AssertionError(method)

    def get(self, url):
        self.urls.append(url)
        if "/trades" in url:
            if SIDE in url:
                return {"data": self.side_trades or []}
            return {"data": self.trades or []}
        if "geckoterminal" in url and url.endswith("/info"):
            return self.gecko if self.gecko is not None else {"data": {"attributes": {"symbol": "TST"}}}
        if "dexscreener.com/latest/dex/tokens" in url:
            return self.dex if self.dex is not None else {"pairs": [pair(POOL, 50000)]}
        if "dexscreener.com/latest/dex/pairs" in url:
            return {"pairs": [{"pairAddress": POOL, "baseToken": {"address": MINT},
                               "quoteToken": {"address": scan.WSOL}}]}
        if "jup.ag" in url:
            return self.jup if self.jup is not None else [{"id": MINT, "symbol": "TST", "dev": DEV,
                                                           "stats1h": {"buyVolume": 1000, "sellVolume": 900}}]
        if "rugcheck" in url:
            return self.rug if self.rug is not None else default_rug()
        return None


def pair(pool, liq, dex="pumpswap", base=None):
    return {"chainId": "solana", "dexId": dex, "pairAddress": pool,
            "baseToken": {"address": base or MINT, "symbol": "TST"},
            "quoteToken": {"address": scan.WSOL, "symbol": "SOL"},
            "liquidity": {"usd": liq} if liq is not None else None}


def default_rug():
    return {"creator": DEV, "knownAccounts": {DEV: {"name": "Creator", "type": "CREATOR"},
                                              POOL: {"name": "Pump Fun AMM", "type": "AMM"}},
            "markets": [{"pubkey": POOL}], "totalHolders": 500,
            "topHolders": [{"owner": POOL, "address": addr("poolvault"), "pct": 20.0},
                           {"owner": TOP1, "address": addr("t1a"), "pct": 3.0},
                           {"owner": TOP2, "address": addr("t2a"), "pct": 2.0}]}


def run_fake(fake, rest=MINT):
    orig_rpc = scan.net.try_endpoints
    scan.net.try_endpoints = lambda m, p, t=None: fake.rpc(m, p)
    try:
        return scan.scan_token(rest, None, None, fake.get, now=NOW, use_cache=False)
    finally:
        scan.net.try_endpoints = orig_rpc


def text_fake(fake, rest=MINT):
    orig_rpc = scan.net.try_endpoints
    scan.net.try_endpoints = lambda m, p, t=None: fake.rpc(m, p)
    try:
        return check.run(rest, None, fake.get)
    finally:
        scan.net.try_endpoints = orig_rpc


class TestInputs(unittest.TestCase):
    def test_mint(self):
        p = inputs.parse_input(MINT)
        self.assertEqual((p["kind"], p["address"]), ("address", MINT))

    def test_links(self):
        for link in ("https://dexscreener.com/solana/" + POOL, "https://solscan.io/token/" + MINT,
                     "https://pump.fun/coin/" + MINT, "solscan.io/token/" + MINT,
                     "https://birdeye.so/token/" + MINT):
            self.assertEqual(inputs.parse_input(link)["kind"], "address", link)

    def test_demos(self):
        for d in demos.DEMO_ORDER:
            self.assertEqual(inputs.parse_input("demo " + d), {"kind": "demo", "demo": d})
            self.assertEqual(inputs.parse_input("demo-" + d), {"kind": "demo", "demo": d})
        self.assertEqual(inputs.parse_input("demo")["kind"], "demo_list")
        self.assertEqual(inputs.parse_input("")["kind"], "empty")
        self.assertEqual(inputs.parse_input("demo nope")["kind"], "demo_unknown")

    def test_invalid(self):
        self.assertEqual(inputs.parse_input("hello world")["kind"], "invalid")
        self.assertEqual(inputs.parse_input("https://example.com/x")["kind"], "invalid")
        self.assertIn("/sellpressure", inputs.INVALID_MESSAGE)

    def test_seed_phrase_refused(self):
        seed = " ".join(["abandon"] * 11 + ["about"])
        self.assertEqual(inputs.parse_input(seed)["kind"], "secret")
        text, secret = check.run(seed)
        self.assertTrue(secret)
        self.assertIn("STOP", text)
        self.assertNotIn("abandon", text)

    def test_base64_keypair_with_plus_and_slash_in_link(self):
        key = base64.b64encode(bytes(range(64))).decode()
        plus = None
        for i in range(2000):
            cand = base64.b64encode(bytes([(i * 7 + j * 13) % 256 for j in range(64)])).decode()
            if "+" in cand and "/" in cand:
                plus = cand
                break
        self.assertIsNotNone(plus)
        for k in (key, plus):
            for link in ("https://solscan.io/token/" + k,
                         "https://solscan.io/account/" + k.replace("+", "%2B").replace("/", "%2F"),
                         "https://pump.fun/coin/" + k):
                self.assertEqual(inputs.parse_input(link)["kind"], "secret", link)

    def test_hex_private_key_refused(self):
        self.assertEqual(inputs.parse_input("a" * 64 + "b" * 64)["kind"], "secret")

    def test_secret_never_hits_network(self):
        def boom(*a, **k):
            raise AssertionError("network called for a secret")
        orig_rpc, orig_get = scan.net.try_endpoints, scan.net.http_get_json
        scan.net.try_endpoints, scan.net.http_get_json = boom, boom
        try:
            text, secret = check.run("abandon abandon abandon abandon abandon abandon abandon abandon abandon "
                                     "abandon abandon about")
        finally:
            scan.net.try_endpoints, scan.net.http_get_json = orig_rpc, orig_get
        self.assertTrue(secret)


class TestNormalize(unittest.TestCase):
    def test_side_from_token_direction(self):
        rows = [trade(1, "sell", TOP1, 10, 5), trade(2, "buy", TOP2, 20, 6)]
        # kind says the opposite, but the token direction decides
        rows[0]["attributes"]["kind"] = "buy"
        out = scan.normalize_trades(rows, MINT)
        self.assertEqual([t["side"] for t in out], ["sell", "buy"])

    def test_group_by_tx(self):
        rows = [trade(1, "sell", TOP1, 100, 5, tx="same"), trade(2, "sell", TOP1, 50, 5, tx="same"),
                trade(3, "buy", TOP2, 10, 9)]
        g = scan.group_by_tx(scan.normalize_trades(rows, MINT))
        self.assertEqual(len(g), 2)
        self.assertEqual(g[0]["usd"], 150)
        self.assertEqual(g[0]["legs"], 2)

    def test_bad_rows_skipped(self):
        rows = [trade(1, "sell", TOP1, 10, 5), {"attributes": {"kind": "sell"}}, None, "x"]
        self.assertEqual(len(scan.normalize_trades(rows, MINT)), 1)

    def test_parse_time(self):
        self.assertEqual(scan.parse_time("2026-12-25T23:58:02.000Z"), scan.parse_time("2026-12-25T23:58:02Z"))
        self.assertIsNone(scan.parse_time("not a date"))


class TestVerdicts(unittest.TestCase):
    def test_buyers_in_charge(self):
        r = run_fake(FakeNet(trades=flow(40, 300, 100)))
        self.assertEqual(r["verdict"], "buyers")
        self.assertIn("BUYERS IN CHARGE", render.render_report(r))

    def test_selling_picking_up(self):
        r = run_fake(FakeNet(trades=flow(40, 100, 300)))
        self.assertEqual(r["verdict"], "selling")
        self.assertIn("sells_bigger", r["reasons"])

    def test_dev_dump(self):
        rows = flow(40, 200, 150) + [trade("d%d" % i, "sell", DEV, 400, 100 + i * 200) for i in range(4)]
        r = run_fake(FakeNet(trades=rows))
        self.assertEqual(r["verdict"], "dumping")
        self.assertIn("dev", r["reasons"])
        self.assertAlmostEqual(r["dev_sell_usd"], 1600)
        t = render.render_report(r)
        self.assertIn("BIG WALLETS DUMPING", t)
        self.assertIn("The dev sold", t)

    def test_small_dev_sell_not_dump(self):
        rows = flow(40, 300, 200) + [trade("d", "sell", DEV, 20, 100)]
        r = run_fake(FakeNet(trades=rows))
        self.assertNotEqual(r["verdict"], "dumping")

    def test_dev_round_trip_buy_more_than_sold(self):
        rows = flow(40, 300, 200) + [trade("d1", "sell", DEV, 300, 100), trade("d2", "buy", DEV, 2000, 300)]
        r = run_fake(FakeNet(trades=rows))
        self.assertNotIn("dev", r["reasons"])

    def test_top_holder_dump(self):
        rows = flow(40, 200, 100) + [trade("t1", "sell", TOP1, 1500, 100), trade("t2", "sell", TOP2, 1200, 150)]
        r = run_fake(FakeNet(trades=rows))
        self.assertEqual(r["verdict"], "dumping")
        self.assertIn("top_holders", r["reasons"])
        self.assertIn("top holder", render.render_report(r))

    def test_pool_not_counted_as_top_holder(self):
        rows = flow(40, 300, 200) + [trade("p", "sell", POOL, 5000, 100)]
        r = run_fake(FakeNet(trades=rows))
        self.assertEqual(r["top_sellers"], 0)

    def test_many_small_top_holder_sells_not_dump(self):
        tops = [addr("mt%d" % i) for i in range(8)]
        rug = default_rug()
        rug["topHolders"] = [{"owner": w, "address": addr("a" + w[:4]), "pct": 1.0} for w in tops]
        rows = flow(40, 300, 100) + [trade("m%d" % i, "sell", w, 60, 100 + i * 30) for i, w in enumerate(tops)]
        r = run_fake(FakeNet(trades=rows, rug=rug))
        self.assertNotIn("top_holders", r["reasons"])

    def test_ladder_dump(self):
        lad = addr("ladder")
        rows = flow(40, 300, 100) + [trade("l%d" % i, "sell", lad, 500, 100 + i * 120) for i in range(5)]
        r = run_fake(FakeNet(trades=rows))
        self.assertEqual(r["verdict"], "dumping")
        self.assertIn("ladder", r["reasons"])
        self.assertIn("times in a row", render.render_report(r))

    def test_bot_two_sided_not_dumping(self):
        rows = flow(30, 300, 200)
        for i in range(8):
            rows.append(trade("bb%d" % i, "buy", BOT, 500, 50 + i * 150))
            rows.append(trade("bs%d" % i, "sell", BOT, 520, 120 + i * 150))
        r = run_fake(FakeNet(trades=rows))
        self.assertGreaterEqual(r["bots"], 1)
        self.assertNotEqual(r["verdict"], "dumping")
        self.assertIn("(bot)", render.render_report(r))

    def test_burst_slicer_is_bot(self):
        slicer = addr("slicer")
        rows = flow(30, 300, 200) + [trade("s%d" % i, "sell", slicer, 600, 100 + i * 3) for i in range(6)]
        r = run_fake(FakeNet(trades=rows))
        self.assertNotEqual(r["verdict"], "dumping")
        self.assertGreaterEqual(r["bots"], 1)

    def test_sell_only_slicer_is_bot(self):
        slicer = addr("sellonly")
        rows = flow(30, 300, 200) + [trade("s%d" % i, "sell", slicer, 600, 100 + i * 200) for i in range(9)]
        r = run_fake(FakeNet(trades=rows))
        self.assertNotEqual(r["verdict"], "dumping")

    def test_bot_seen_earlier_in_window(self):
        # Bot bought and sold earlier; in the last hour it only sells. Still a bot.
        mm = addr("mm")
        rows = flow(30, 300, 200)
        for i in range(4):
            rows.append(trade("eb%d" % i, "buy", mm, 800, 4000 + i * 300))
            rows.append(trade("es%d" % i, "sell", mm, 800, 4200 + i * 300))
        for i in range(4):
            rows.append(trade("ls%d" % i, "sell", mm, 900, 200 + i * 400))
        r = run_fake(FakeNet(trades=rows))
        self.assertNotEqual(r["verdict"], "dumping")

    def test_split_route_grouped(self):
        lad = addr("split")
        rows = flow(30, 300, 200)
        for i in range(3):
            rows.append(trade("x%da" % i, "sell", lad, 300, 100 + i * 200, tx="split%d" % i))
            rows.append(trade("x%db" % i, "sell", lad, 300, 100 + i * 200, tx="split%d" % i))
        r = run_fake(FakeNet(trades=rows))
        self.assertEqual(r["merged_legs"], 3)
        self.assertNotIn("ladder", r["reasons"])

    def test_one_wallet_share(self):
        whale = addr("whale")
        rows = flow(30, 100, 60) + [trade("w1", "sell", whale, 1500, 100), trade("w2", "sell", whale, 1400, 900)]
        r = run_fake(FakeNet(trades=rows))
        self.assertEqual(r["verdict"], "dumping")
        self.assertIn("one_wallet", r["reasons"])

    def test_one_sell_while_buyers_in_charge_not_dump(self):
        whale = addr("whale2")
        rows = flow(30, 1000, 20) + [trade("w1", "sell", whale, 1500, 100)]
        r = run_fake(FakeNet(trades=rows))
        self.assertNotIn("one_wallet", r["reasons"])

    def test_too_few_trades(self):
        r = run_fake(FakeNet(trades=flow(3, 20, 15)))
        self.assertEqual(r["verdict"], "too_few")
        self.assertIn("TOO FEW TRADES", render.render_report(r))

    def test_no_trades(self):
        r = run_fake(FakeNet(trades=[]))
        self.assertIn(r["verdict"], ("too_few", "unknown"))

    def test_dev_dump_with_few_trades_still_flagged(self):
        rows = flow(3, 50, 10) + [trade("d", "sell", DEV, 300, 30)]
        r = run_fake(FakeNet(trades=rows))
        self.assertEqual(r["verdict"], "dumping")

    def test_curve_pool_fallback(self):
        dex = {"pairs": [pair(POOL, None, dex="pumpfun")]}
        r = run_fake(FakeNet(trades=flow(20, 50, 40), dex=dex))
        self.assertTrue(r["on_curve"])
        self.assertIn("bonding-curve pool", render.render_report(r))

    def test_main_pool_most_liquid(self):
        dex = {"pairs": [pair(SIDE, 100), pair(POOL, 90000)]}
        fake = FakeNet(trades=flow(20, 300, 100), dex=dex, side_trades=flow(20, 1, 100))
        r = run_fake(fake)
        self.assertEqual(r["pool"], POOL)

    def test_quiet_coin_note(self):
        rows = flow(20, 300, 100, start_ago=8 * 3600, step=60)
        r = run_fake(FakeNet(trades=rows))
        self.assertTrue(r["quiet"])
        self.assertIn("quiet", render.render_report(r))

    def test_pool_address_resolves_to_coin(self):
        fake = FakeNet(kind="pool", trades=flow(20, 300, 100))
        r = run_fake(fake, POOL)
        self.assertEqual(r["mint"], MINT)

    def test_wallet_rejected(self):
        text, _ = text_fake(FakeNet(kind="wallet"))
        self.assertIn("looks like a wallet", text)

    def test_all_sources_down(self):
        text, _ = text_fake(FakeNet(gecko=None, dex=None))
        fake = FakeNet()
        fake.get = lambda url: None
        text, _ = text_fake(fake)
        self.assertIn("COULD NOT CHECK", text)

    def test_jupiter_cross_check_shown(self):
        r = run_fake(FakeNet(trades=flow(20, 300, 100)))
        self.assertIn("Jupiter last hour", render.render_report(r))


class TestRender(unittest.TestCase):
    def test_demo_verdicts(self):
        want = {"buyers": "BUYERS IN CHARGE", "mixed": "SELLING PICKING UP", "dev-dump": "BIG WALLETS DUMPING",
                "thin": "TOO FEW TRADES"}
        for d, w in want.items():
            text = render.render_report(demos.demo_report(d), demo=True)
            self.assertIn(w, text, d)
            self.assertIn("DEMO", text)
            self.assertIn("NFA", text)
            self.assertIn("Read-only", text)
            self.assertIn("not a buy or sell signal", text)
            self.assertNotIn("@", text)
            self.assertNotIn("http", text)
            self.assertLessEqual(len(text.encode("utf-16-le")) // 2, 4096)

    def test_usage_and_lists(self):
        self.assertIn("/bigsells", render.usage())
        for d in demos.DEMO_ORDER:
            self.assertIn("demo " + d, render.demo_list())
        self.assertIn("Sell Pressure Check", check.run("")[0])
        self.assertIn("demo buyers", check.run("demo")[0])

    def test_verdict_is_first(self):
        text = render.render_report(demos.demo_report("dev-dump"))
        lines = [x for x in text.split("\n") if x.strip()]
        self.assertIn("BIG WALLETS DUMPING", lines[1])


class TestGuardCopies(unittest.TestCase):
    def test_secret_guard_identical_to_grad_check(self):
        base = "/workspace/tools/grad-check/gradcheck/"
        here = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sellpressure")
        for f in ("secret_guard.py", "web_secrets.py", "addresses.py", "base58.py", "inputs.py"):
            with open(base + f, "rb") as a, open(os.path.join(here, f), "rb") as b:
                x, y = a.read(), b.read()
            if f == "inputs.py":
                continue
            self.assertEqual(x, y, f)
        with open(base + "inputs.py") as a, open(os.path.join(here, "inputs.py")) as b:
            ga, gb = a.read(), b.read()
        self.assertEqual(ga[ga.index("_LINK_PART_RE"):ga.index("def parse_input")],
                         gb[gb.index("_LINK_PART_RE"):gb.index("def parse_input")])


if __name__ == "__main__":
    unittest.main()
