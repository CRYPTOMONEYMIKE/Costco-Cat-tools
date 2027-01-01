#!/usr/bin/env python3
"""Token Safety Scanner tests. Fully offline: every API is mocked through T.SOURCES / T.HTTP_IMPL."""
import os
import sys
import tempfile
import time
import unittest

os.environ.setdefault("BAG_WATCH_DB", os.path.join(tempfile.mkdtemp(prefix="bwtest_"), "bw.sqlite"))
os.environ.pop("TELEGRAM_BOT_TOKEN", None)
os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
LIVE = "/workspace/telegram"
sys.path.insert(0, HERE)
if LIVE not in sys.path:
    sys.path.insert(1, LIVE)
os.chdir(LIVE)
import token_scanner_tg as T  # noqa: E402

T.SYNC = True
CFG = dict(T.DEFAULTS, mode="admins")
T.cfg = lambda: dict(CFG)
MINT = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"
EVM = "0x6982508145454ce325ddbe47a25d4ec3d2311933"
SEED = " ".join(["abandon"] * 11 + ["about"])
HEXKEY = "0x" + "ab" * 32
NOW = 1_800_000_000.0
T.CLOCK = lambda: NOW


def _rpc_offline(url, payload, timeout):
    """Offline default: every proxy slot reads zero (not a proxy). Tests override T.RPC_IMPL as needed."""
    items = payload if isinstance(payload, list) else [payload]
    return [{"jsonrpc": "2.0", "id": p["id"], "result": "0x" + "0" * 64} for p in items]


T.RPC_IMPL = _rpc_offline


class FakeBot:
    DRY_RUN = True

    def __init__(self, admin=True):
        self.sent, self.acts, self.logs, self.admin = [], [], [], admin

    def send(self, text, why, reply_to=None, thread=None, chat_id=None, reply_markup=None):
        self.sent.append(text)
        return {"ok": True}

    def act(self, method, why, **kw):
        self.acts.append(method)
        return {"ok": True}

    def log(self, action, **kw):
        self.logs.append((action, kw))

    def is_privileged(self, msg):
        return self.admin

    def msg_thread(self, msg):
        return None


def dm(uid, text):
    return {"message_id": 5, "from": {"id": uid}, "chat": {"id": uid, "type": "private"}, "text": text}


def rc_report(mint_auth=None, freeze=None, creator_bal=0, holders=None, markets=None, risks=None, dead=False):
    return T.slim_rugcheck({
        "token": {"mintAuthority": mint_auth, "freezeAuthority": freeze, "supply": 1_000_000_000_000, "decimals": 6},
        "tokenMeta": {"name": "Good Coin", "symbol": "GOOD", "mutable": False},
        "creator": "Crea111111111111111111111111111111111111111", "creatorBalance": creator_bal,
        "topHolders": holders if holders is not None else (
            [{"owner": "Pool", "address": "a", "pct": 30.0}] + [{"owner": "W%d" % i, "pct": 2.0} for i in range(12)]),
        "knownAccounts": {"Pool": {"type": "AMM"}},
        "markets": markets if markets is not None else [{"marketType": "raydium", "lp": {"lpLockedPct": 100, "quoteUSD": 200000, "baseUSD": 200000}}],
        "risks": risks or [], "totalHolders": 9000, "totalLPProviders": 3, "rugged": dead,
        "verification": {"jup_verified": True}})


def dex(liq=400000, mc=20e6, vol=500000, buys=900, sells=800, age_days=400, socials=True):
    return {"symbol": "GOOD", "name": "Good Coin", "liquidity_usd": liq, "mc": mc, "volume_24h": vol, "buys_24h": buys,
            "sells_24h": sells, "pair_created_at": NOW - age_days * 86400, "websites": ["https://x.example"] if socials else [],
            "socials": [{"type": "twitter"}, {"type": "telegram"}] if socials else [], "total_pairs": 3}


def mint_acct(mint=None, freeze=None):
    return {"owner": "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA", "type": "mint",
            "info": {"mintAuthority": mint, "freezeAuthority": freeze}}


def no_traps():
    return {"traps": [], "notes": [], "is2022": False, "rpc_ok": True, "gp_ok": True, "fee_bps": None}


def set_sol(rc=None, dx=None, acct=None, traps=None, calls=None):
    def wrap(name, val):
        def f(*a):
            if calls is not None:
                calls.append(name)
            if callable(val):
                return val()
            return val
        return f
    T.SOURCES.clear()
    T.SOURCES.update({"rugcheck": wrap("rc", rc_report() if rc is None else rc), "dex": wrap("dex", dex() if dx is None else dx),
                      "mint_account": wrap("acct", mint_acct() if acct is None else acct),
                      "traps": wrap("traps", no_traps() if traps is None else traps)})


def gp_ok(**over):
    g = {"token_symbol": "PEPE", "token_name": "Pepe", "is_open_source": "1", "is_honeypot": "0", "buy_tax": "0",  # nosec B105 - token name, not a password
         "sell_tax": "0", "owner_address": "0x0000000000000000000000000000000000000000", "holder_count": "500000",
         "holders": [{"address": "0x%040d" % (i + 1), "percent": "0.02", "is_locked": 0} for i in range(12)],
         "lp_holders": [{"address": "0x000000000000000000000000000000000000dead", "percent": "0.99", "is_locked": 0}],
         "creator_percent": "0.0"}
    g.update(over)
    return g


def set_evm(gp=None, hp=None, dx=None, chain="ethereum"):
    T.SOURCES.clear()
    T.SOURCES.update({
        "evm": lambda a: {"chain_id": chain, "chain_label": "ETH", "dex": dex() if dx is None else dx, "gp": gp_ok() if gp is None else gp},
        "honeypot": lambda a, c: hp if hp is not None else {"is_honeypot": False, "sim_ok": True, "buy_tax": 0.0, "sell_tax": 0.0},
        "goplus_evm": lambda c, a: gp_ok() if gp is None else gp})


class ParseTests(unittest.TestCase):
    def test_solana_and_evm(self):
        self.assertEqual(T.parse_input(" " + MINT)[0:2], ("sol", MINT))
        self.assertEqual(T.parse_input(EVM)[0:2], ("evm", EVM))
        self.assertEqual(T.parse_input(EVM + " base")[2], "base")

    def test_links(self):
        self.assertEqual(T.parse_input("https://rugcheck.xyz/tokens/" + MINT)[:2], ("sol", MINT))
        k, a, h, n = T.parse_input("https://dexscreener.com/base/" + EVM)
        self.assertEqual((k, a, h, n), ("evm", EVM, "base", "dexlink:base"))
        self.assertEqual(T.parse_input("https://basescan.org/token/" + EVM)[2], "base")
        self.assertEqual(T.parse_input("https://solscan.io/tx/5abc")[0], "tx")
        self.assertEqual(T.parse_input("https://evil.example/token/" + MINT)[0], "bad")

    def test_bad_inputs(self):
        self.assertEqual(T.parse_input("hello")[0], "bad")
        self.assertEqual(T.parse_input("0x1234")[0], "bad")
        self.assertEqual(T.parse_input("one two three")[0], "bad")
        self.assertEqual(T.parse_input(MINT + " moon")[0], "bad")
        self.assertEqual(T.parse_input("")[0], "empty")
        self.assertEqual(T.parse_input("$CCAT")[0], "ccat")

    def test_secrets(self):
        self.assertEqual(T.parse_input(SEED)[0], "secret")
        self.assertEqual(T.parse_input(HEXKEY)[0], "secret")
        self.assertFalse(T.is_secret(MINT))
        self.assertFalse(T.is_secret(EVM))

    def test_mod_input(self):
        self.assertTrue(T.mod_input_ok(" " + MINT))
        self.assertTrue(T.mod_input_ok(" " + EVM))
        self.assertFalse(T.mod_input_ok(" https://dexscreener.com/solana/" + MINT))
        self.assertFalse(T.mod_input_ok(" " + MINT + " buy now"))
        self.assertFalse(T.mod_input_ok(MINT))

    def test_redact(self):
        self.assertIsNone(T.redact_for_log("/safescan " + MINT))
        self.assertIn("redacted", T.redact_for_log("/safescan " + SEED))
        self.assertIsNone(T.redact_for_log("hello"))


class SlimTests(unittest.TestCase):
    def test_pools_left_out_and_creator_pct(self):
        rc = rc_report(creator_bal=50_000_000_000)
        f = T.facts_from({"chain": "solana", "addr": MINT, "rc": rc, "dex": dex(), "acct": mint_acct(), "traps": no_traps()})
        self.assertAlmostEqual(f["top10"], 20.0)
        self.assertAlmostEqual(f["top10_raw"], 48.0)
        self.assertAlmostEqual(f["creator_pct"], 5.0)
        self.assertEqual(f["lp_locked"], 100.0)

    def test_lp_weighted(self):
        rc = rc_report(markets=[{"marketType": "a", "lp": {"lpLockedPct": 100, "quoteUSD": 50, "baseUSD": 50}},
                                {"marketType": "b", "lp": {"lpLockedPct": 0, "quoteUSD": 150, "baseUSD": 150}}])
        f = T.facts_from({"chain": "solana", "addr": MINT, "rc": rc, "dex": dex(), "acct": mint_acct(), "traps": no_traps()})
        self.assertAlmostEqual(f["lp_locked"], 25.0)

    def test_pump_curve(self):
        rc = rc_report(markets=[{"marketType": "pump_fun", "lp": {"lpLockedPct": 100, "quoteUSD": 1000, "baseUSD": 1000}}])
        f = T.facts_from({"chain": "solana", "addr": MINT, "rc": rc, "dex": dex(liq=None), "acct": mint_acct(), "traps": no_traps()})
        self.assertTrue(f["on_curve"])
        self.assertEqual(f["liquidity"], 1000.0)


class ScoreTests(unittest.TestCase):
    def facts(self, **kw):
        d = {"chain": "solana", "addr": MINT, "rc": kw.get("rc", rc_report()), "dex": kw.get("dx", dex()),
             "acct": kw.get("acct", mint_acct()), "traps": kw.get("traps", no_traps())}
        return T.facts_from(d)

    def test_clean_token_scores_high(self):
        sc = T.score(self.facts(), now=NOW)
        self.assertGreater(sc["total"], 80)
        self.assertEqual(sc["red"], [])
        self.assertEqual(len(sc["checks"]), 5)
        self.assertTrue(all(0 <= v <= 20 for _, v in sc["checks"]))

    def test_mint_and_freeze_on(self):
        sc = T.score(self.facts(acct=mint_acct("Dev1", "Dev2")), now=NOW)
        self.assertLessEqual(sc["total"], 35)
        self.assertTrue(any("Freeze authority is ON" in x for x in sc["red"]))
        self.assertTrue(any("Mint authority is ON" in x for x in sc["red"]))
        self.assertEqual(sc["verdict"][0], "\U0001F534")

    def test_dead_and_banned_word_sanitised(self):
        rc = rc_report(risks=[{"name": "Rugged token", "level": "danger"}], dead=True)
        f = self.facts(rc=rc)
        sc = T.score(f, now=NOW)
        self.assertLessEqual(sc["total"], 5)
        text = T._final_safe(T.build_report(f, sc))
        chk = text.replace("RugCheck", "").split("Verify:")[0]
        self.assertIsNone(T.BANNED.search(chk))

    def test_concentrated_holders_and_dev(self):
        rc = rc_report(holders=[{"owner": "Whale", "pct": 55.0}, {"owner": "B", "pct": 10.0}], creator_bal=150_000_000_000)
        sc = T.score(self.facts(rc=rc), now=NOW)
        self.assertTrue(any("Top 10 wallets hold" in x for x in sc["red"]))
        self.assertTrue(any("Dev/creator wallet holds 15.0%" in x for x in sc["red"]))

    def test_new_token_capped_at_60(self):
        sc = T.score(self.facts(dx=dex(age_days=0.2)), now=NOW)
        self.assertLessEqual(sc["total"], 60)
        self.assertTrue(any("under 24 hours" in x for x in sc["warn"]))

    def test_very_new_token_capped_at_50_and_copycat_red(self):
        rc = rc_report(risks=[{"name": "Copycat token", "level": "warn"}])
        sc = T.score(self.facts(rc=rc, dx=dex(age_days=0.05)), now=NOW)
        self.assertLessEqual(sc["total"], 45)
        self.assertTrue(any("Copycat" in x for x in sc["red"]))
        self.assertFalse(any("Copycat" in x for x in sc["warn"]))

    def test_symbol_dollar_not_doubled(self):
        f = self.facts(dx=dict(dex(), symbol="$WIF"))
        self.assertIn("$WIF", T.build_report(f, T.score(f, now=NOW)))
        self.assertNotIn("$" + "$WIF", T.build_report(f, T.score(f, now=NOW)))

    def test_zero_sells(self):
        sc = T.score(self.facts(dx=dex(buys=200, sells=0)), now=NOW)
        self.assertTrue(any("zero sells" in x for x in sc["red"]))

    def test_unknown_data_scores_lower(self):
        f = T.facts_from({"chain": "solana", "addr": MINT, "rc": None, "dex": dex(), "acct": None, "traps": None})
        sc = T.score(f, now=NOW)
        self.assertLess(sc["total"], T.score(self.facts(), now=NOW)["total"])
        self.assertTrue(any("unknown" in x.lower() or "unavailable" in x.lower() for x in sc["warn"]))

    def test_issuer_stablecoin_not_red(self):
        usdc = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
        f = T.facts_from({"chain": "solana", "addr": usdc, "rc": rc_report(), "dex": dex(), "acct": mint_acct("Circle", "Circle"), "traps": no_traps()})
        sc = T.score(f, now=NOW)
        self.assertFalse(any("authority is ON" in x for x in sc["red"]))
        self.assertIn("official USDC", T.plain_summary(f, sc))

    def test_evm_honeypot_capped(self):
        f = T.facts_from({"chain": "ethereum", "addr": EVM, "dex": dex(), "gp": gp_ok(is_honeypot="1"),
                          "hp": {"is_honeypot": True, "sim_ok": False}})
        sc = T.score(f, now=NOW)
        self.assertLessEqual(sc["total"], 10)
        self.assertTrue(sc["red"][0].startswith("HONEYPOT"))

    def test_evm_high_tax_and_owner_powers(self):
        f = T.facts_from({"chain": "ethereum", "addr": EVM, "dex": dex(),
                          "gp": gp_ok(sell_tax="0.25", owner_address="0xabc0000000000000000000000000000000000001", is_mintable="1", is_open_source="0"),
                          "hp": {"is_honeypot": False, "sim_ok": True, "buy_tax": 1.0, "sell_tax": 25.0}})
        sc = T.score(f, now=NOW)
        self.assertTrue(any("High tax" in x for x in sc["red"]))
        self.assertTrue(any("Owner can mint" in x for x in sc["red"]))
        self.assertTrue(any("closed source" in x for x in sc["red"]))

    def test_evm_renounced_owner_powers_downgraded(self):
        f = T.facts_from({"chain": "ethereum", "addr": EVM, "dex": dex(), "gp": gp_ok(is_blacklisted="1"),
                          "hp": {"is_honeypot": False, "sim_ok": True, "buy_tax": 0, "sell_tax": 0}})
        sc = T.score(f, now=NOW)
        self.assertFalse(any("blacklist" in x for x in sc["red"]))
        self.assertTrue(any("blacklist" in x and "renounced" in x for x in sc["warn"]))
        self.assertGreater(f["lp_locked"], 98)


class PipelineTests(unittest.TestCase):
    def setUp(self):
        T.cache_clear()
        T.SOURCES.clear()
        T.COOL.clear()

    def test_full_solana_report(self):
        set_sol()
        out = T.scan(" " + MINT)
        self.assertTrue(out.splitlines()[0].startswith(T.ICON))
        self.assertIn("VERDICT", out.splitlines()[4])
        for needle in ("Mint authority", "LP burned/locked", "Top 10", "dev/creator", "Age:", "Mcap", "24h vol", "Website",
                       "Score:", "Not financial advice", "Red flags"):
            self.assertIn(needle, out)
        self.assertLess(len(out), 4096)

    def test_cache_hit_skips_sources(self):
        calls = []
        set_sol(calls=calls)
        T.scan(MINT)
        n = len(calls)
        out = T.scan(MINT)
        self.assertEqual(len(calls), n)
        self.assertIn("(cached)", out)

    def test_timeout_is_unknown_not_cached(self):
        calls = []

        def slow():
            time.sleep(1.5)
            return rc_report()
        set_sol(rc=slow, calls=calls)
        old = T.SCAN_DEADLINE
        T.SCAN_DEADLINE = 0.6
        try:
            out = T.scan(MINT)
        finally:
            T.SCAN_DEADLINE = old
        self.assertIn("Timed out or failed: RugCheck", out)   # L2: readable source names
        n = len(calls)
        T.scan(MINT)
        self.assertGreater(len(calls), n)   # not cached after a failure

    def test_unknown_token(self):
        set_sol(rc={"missing": True}, dx=None, acct={"missing": True})
        T.SOURCES["dex"] = lambda a: None
        out = T.scan(MINT)
        self.assertIn("couldn't find a token", out)

    def test_wallet_address(self):
        set_sol(rc={"missing": True}, acct={"owner": "11111111111111111111111111111111", "type": None, "info": {}})
        T.SOURCES["dex"] = lambda a: None
        self.assertIn("not a token", T.scan(MINT))

    def test_all_sources_down(self):
        set_sol(rc=lambda: None, acct=lambda: None, traps=lambda: None)
        T.SOURCES["dex"] = lambda a: None
        out = T.scan(MINT)
        self.assertIn("try again", out)
        self.assertNotIn("VERDICT", out)

    def test_evm_pipeline_and_hint(self):
        set_evm()
        out = T.scan(EVM)
        self.assertIn("Honeypot: no", out)
        self.assertIn("Tax buy 0.0% / sell 0.0%", out)
        seen = []
        T.SOURCES["goplus_evm"] = lambda c, a: seen.append(c) or gp_ok()
        T.cache_clear()
        T.scan(EVM + " base")
        self.assertEqual(seen, ["base"])

    def test_dex_pair_link_resolves_base_token(self):
        set_sol()
        T.SOURCES["dex"] = lambda a: dex() if a == MINT else None
        pair = "58oQChx4yWmvKdwLLZzBi4ChoCc2fqCUWBkwMihLYQo2"
        T.SOURCES["dex_pair"] = lambda ch, p: MINT
        out = T.scan("https://dexscreener.com/solana/" + pair)
        self.assertIn("DezXA", out)

    def test_ccat_never_prints_full_ca(self):
        set_sol()
        import safety_tools
        out = T.scan("$CCAT")
        self.assertNotIn(safety_tools.CA, out)
        self.assertIn("official $CCAT", out)

    def test_fit_long_report(self):
        set_sol(rc=rc_report(risks=[{"name": "Risk number %d with a long description" % i, "level": "warn"} for i in range(40)]))
        f = T.facts_from({"chain": "solana", "addr": MINT, "rc": rc_report(), "dex": dex(), "acct": mint_acct(), "traps": no_traps()})
        sc = T.score(f, now=NOW)
        sc["warn"] = ["x" * 300] * 40
        sc["red"] = ["y" * 300] * 40
        out = T.build_report(f, sc)
        self.assertLessEqual(len(out), T.MAX_TEXT)
        self.assertIn("VERDICT", out)


class K2ReviewTests(unittest.TestCase):
    """Kepler #2 review (Dec 30 2026): every High / Medium / Low repro as a regression test."""

    def setUp(self):
        T.cache_clear()
        T.SOURCES.clear()
        T.COOL.clear()

    def sol_facts(self, **kw):
        d = {"chain": "solana", "chain_label": "SOLANA", "addr": MINT, "rc": rc_report(), "dex": dex(), "acct": mint_acct(), "traps": no_traps()}
        d.update(kw)
        return T.facts_from(d)

    def evm_facts(self, **kw):
        d = {"chain": "ethereum", "chain_label": "ETH", "addr": EVM, "dex": dex(),
             "gp": gp_ok(owner_address="0xabc0000000000000000000000000000000000001"),
             "hp": {"is_honeypot": False, "sim_ok": True, "buy_tax": 0.0, "sell_tax": 0.0}}
        d.update(kw)
        return T.facts_from(d)

    # ---- H1 ----
    def test_h1_unknown_freeze_never_renounced(self):
        tr = dict(no_traps(), traps=[("high", "Mint authority is still enabled")])
        f = self.sol_facts(acct=None, rc=None, traps=tr)
        self.assertIs(f["mint_auth"], True)
        self.assertIsNone(f["freeze_auth"])
        sc = T.score(f, now=NOW)
        self.assertLess(sc["total"], 40)
        self.assertFalse(any("renounced" in x for x in sc["good"]))
        self.assertTrue(any("Freeze authority couldn't be read" in x for x in sc["warn"]))
        out = T.build_report(f, sc)
        self.assertIn("Freeze authority: unknown", out)
        self.assertNotIn("Freeze authority renounced", out)

    def test_h1_rpc_ok_without_authority_read_is_unknown(self):
        f = self.sol_facts(acct=None, rc=None, traps=no_traps())
        self.assertIsNone(f["mint_auth"])
        self.assertIsNone(f["freeze_auth"])
        sc = T.score(f, now=NOW)
        self.assertLess(sc["total"], 40)
        self.assertIn("couldn't be read", sc["verdict"][1])

    def test_h1_traps_real_read_counts(self):
        tr = dict(no_traps(), auth_read=True, mint_authority=None, freeze_authority=None)
        f = self.sol_facts(acct=None, rc=None, traps=tr)
        self.assertIs(f["mint_auth"], False)
        self.assertIs(f["freeze_auth"], False)
        tr2 = dict(no_traps(), auth_read=True, mint_authority=None, freeze_authority="Dev1")
        sc = T.score(self.sol_facts(acct=None, rc=None, traps=tr2), now=NOW)
        self.assertLessEqual(sc["total"], 35)

    def test_h1_mixed_known_unknown_mint(self):
        f = self.sol_facts()
        f["mint_auth"] = None   # freeze read as off, mint unknown
        sc = T.score(f, now=NOW)
        self.assertLessEqual(sc["total"], 50)
        self.assertFalse(any("Mint authority renounced" in x for x in sc["good"]))

    def test_h1_unknown_freeze_sellability_not_full(self):
        f = self.sol_facts()
        f["freeze_auth"] = None
        sc = T.score(f, now=NOW)
        self.assertLess(dict(sc["checks"])["Sellability & socials"], 20)

    # ---- H2 ----
    def test_h2_balance_change_and_hidden_owner_capped(self):
        sc = T.score(self.evm_facts(gp=gp_ok(owner_address="0xabc0000000000000000000000000000000000001",
                                             owner_change_balance="1", hidden_owner="1")), now=NOW)
        self.assertLessEqual(sc["total"], 30)
        self.assertEqual(sc["verdict"][0], "\U0001F534")

    def test_h2_take_back_ownership_capped_even_if_renounced(self):
        sc = T.score(self.evm_facts(gp=gp_ok(can_take_back_ownership="1")), now=NOW)
        self.assertLessEqual(sc["total"], 30)
        self.assertFalse("Ownership renounced" in sc["good"])

    def test_h2_closed_source_capped(self):
        blank = {k: "" for k in ("is_mintable", "owner_change_balance", "hidden_owner", "is_honeypot", "buy_tax",
                                 "sell_tax", "owner_address")}
        sc = T.score(self.evm_facts(gp=gp_ok(is_open_source="0", **blank)), now=NOW)
        self.assertLess(sc["total"], 40)
        self.assertTrue(any("closed source" in x for x in sc["red"]))

    def test_h2_mintable_live_owner_capped_50(self):
        sc = T.score(self.evm_facts(gp=gp_ok(owner_address="0xabc0000000000000000000000000000000000001", is_mintable="1")), now=NOW)
        self.assertLessEqual(sc["total"], 50)

    def test_h2_selfdestruct_capped(self):
        sc = T.score(self.evm_facts(gp=gp_ok(selfdestruct="1")), now=NOW)
        self.assertLess(sc["total"], 40)

    def test_evm_no_goplus_is_unknown_capped(self):
        sc = T.score(self.evm_facts(gp=None), now=NOW)
        self.assertLess(sc["total"], 40)

    # ---- H3 ----
    def test_h3_permanent_delegate_capped_20(self):
        tr = dict(no_traps(), traps=[("high", "Permanent delegate: the creator can move or burn tokens in any wallet")], is2022=True)
        sc = T.score(self.sol_facts(traps=tr), now=NOW)
        self.assertLessEqual(sc["total"], 20)
        self.assertIn("permanent delegate", sc["cap_reason"])

    def test_h3_any_high_trap_capped_35(self):
        for txt in ("Pausable: an authority can pause all transfers",
                    "Transfer hook: every transfer runs an extra program that can block sells",
                    "New wallets get this token frozen by default; only the creator can unfreeze"):
            tr = dict(no_traps(), traps=[("high", txt)], is2022=True)
            sc = T.score(self.sol_facts(traps=tr), now=NOW)
            self.assertLessEqual(sc["total"], 35, txt)
        tr = dict(no_traps(), traps=[("high", "Non-transferable: this token cannot be sent or sold")], is2022=True)
        self.assertLessEqual(T.score(self.sol_facts(traps=tr), now=NOW)["total"], 10)

    def test_h3_issuer_token_exempt(self):
        usdc = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
        tr = dict(no_traps(), traps=[("high", "Permanent delegate: X can move or burn this token out of ANY holder's wallet")])
        f = T.facts_from({"chain": "solana", "addr": usdc, "rc": rc_report(), "dex": dex(), "acct": mint_acct(), "traps": tr})
        self.assertGreater(T.score(f, now=NOW)["total"], 40)

    # ---- M1 ----
    def test_m1_rugcheck_none_is_reported_and_not_cached(self):
        calls = []
        set_sol(rc=lambda: None, calls=calls)
        out = T.scan(MINT)
        self.assertIn("Timed out or failed: RugCheck", out)
        n = len(calls)
        T.scan(MINT)
        self.assertGreater(len(calls), n)

    def test_m1_dex_missing_is_not_an_error(self):
        set_sol(dx={"missing": True})
        out = T.scan(MINT)
        self.assertNotIn("Timed out or failed", out)
        self.assertIn("No DEX liquidity found", out)

    def test_m1_evm_outage_is_not_fake_address(self):
        T.SOURCES.update({"evm": lambda a: {"chain_id": "evm", "dex": None, "gp": None},
                          "honeypot": lambda a, c: None})
        out = T.scan(EVM)
        self.assertNotIn("couldn't find a token", out)

    def test_m1_evm_real_not_found(self):
        T.SOURCES.update({"evm": lambda a: {"chain_id": "evm", "dex": None, "gp": None, "dex_missing": True, "gp_missing": True},
                          "honeypot": lambda a, c: {"unsupported": True}})
        self.assertIn("couldn't find a token", T.scan(EVM))

    def test_m1_hint_goplus_tracked(self):
        set_evm()

        def boom(c, a):
            raise RuntimeError("down")
        T.SOURCES["goplus_evm"] = boom
        out = T.scan(EVM + " base")
        self.assertIn("GoPlus", out.split("Timed out or failed:")[1] if "Timed out or failed:" in out else "")

    def test_m1_stage1_errors_kept(self):
        def boom(a):
            raise RuntimeError("down")
        T.SOURCES.update({"evm": boom, "honeypot": lambda a, c: {"unsupported": True}})
        f = T.facts_from(T.gather("evm", EVM))
        self.assertIn("evm", f["errors"])

    # ---- M2 ----
    def test_m2_failed_sim_no_goplus_is_unknown(self):
        f = self.evm_facts(gp=None, hp={"is_honeypot": False, "sim_ok": False})
        self.assertIsNone(f["honeypot"])
        out = T.build_report(f, T.score(f, now=NOW))
        self.assertIn("Honeypot: unknown", out)

    def test_m2_unsupported_chain_watch_out(self):
        f = self.evm_facts(chain="arbitrum", gp=gp_ok(is_honeypot=""), hp={"unsupported": True})
        sc = T.score(f, now=NOW)
        self.assertIsNone(f["honeypot"])
        self.assertTrue(any("Sell test not available" in x for x in sc["warn"]))

    def test_m2_goplus_explicit_zero_is_no(self):
        f = self.evm_facts(hp=None)
        self.assertIs(f["honeypot"], False)

    # ---- M3 ----
    def test_m3_blank_owner_not_renounced(self):
        f = self.evm_facts(gp=gp_ok(owner_address="", is_mintable="1", is_blacklisted="1", transfer_pausable="1"))
        self.assertIsNone(f["contract"]["owner_renounced"])
        sc = T.score(f, now=NOW)
        self.assertLessEqual(sc["total"], 50)
        self.assertFalse(any("likely unusable" in x for x in sc["warn"]))

    def test_m3_no_downgrade_with_hidden_owner(self):
        f = self.evm_facts(gp=gp_ok(hidden_owner="1", is_blacklisted="1"))
        sc = T.score(f, now=NOW)
        self.assertTrue(any("blacklist" in x for x in sc["warn"] + sc["red"]))
        self.assertFalse(any("likely unusable" in x for x in sc["warn"]))

    # ---- M4 ----
    def test_m4_amm_pool_not_softened(self):
        rc = rc_report(markets=[{"marketType": "raydium", "lp": {"lpLockedPct": 10, "quoteUSD": 200000, "baseUSD": 200000}}])
        f = self.sol_facts(rc=rc)
        f["lp_providers"] = 20
        sc = T.score(f, now=NOW)
        self.assertTrue(any("could be pulled" in x for x in sc["red"]))

    def test_m4_clmm_softened_but_ordered(self):
        def lp_pts(locked, typ, prov):
            rc = rc_report(markets=[{"marketType": typ, "lp": {"lpLockedPct": locked, "quoteUSD": 200000, "baseUSD": 200000}}])
            f = self.sol_facts(rc=rc)
            f["lp_providers"] = prov
            return dict(T.score(f, now=NOW)["checks"])["Liquidity & LP"]
        soft = lp_pts(10, "raydium_clmm", 20)
        self.assertGreater(soft, lp_pts(10, "raydium", 20))
        self.assertLess(soft, lp_pts(60, "raydium", 3))

    # ---- Lows ----
    def test_l1_ptime_pacific(self):
        import datetime
        from zoneinfo import ZoneInfo
        dt = datetime.datetime.fromtimestamp(NOW, ZoneInfo("America/Vancouver"))
        self.assertEqual(T.ptime(), dt.strftime("%-I:%M %p ") + dt.tzname())
        self.assertFalse(T.ptime().endswith(" PT"))

    def test_l3_evm_tags_and_top_n(self):
        hs = [{"address": "0x%040d" % (i + 1), "percent": "0.02", "is_locked": 0, "tag": "Help Desk" if i == 0 else ""} for i in range(8)]
        hs += [{"address": "0x%040d" % 99, "percent": "0.2", "is_locked": 0, "tag": "Uniswap V2: PEPE"},
               {"address": "0x%040d" % 98, "percent": "0.1", "is_locked": 0, "tag": "LP Locker"}]
        f = self.evm_facts(gp=gp_ok(holders=hs))
        self.assertEqual(f["top_n"], 8)
        self.assertIn("Top 8 (no pools)", T.build_report(f, T.score(f, now=NOW)))

    def test_l4_liquidity_unknown_when_dex_failed(self):
        f = self.sol_facts(dex=None, errors=["dex"])
        sc = T.score(f, now=NOW)
        self.assertTrue(any("Liquidity unknown" in x for x in sc["warn"]))
        self.assertFalse(any("No DEX liquidity" in x for x in sc["red"]))

    def test_l5_no_dead_evm_link(self):
        f = self.evm_facts(chain="evm")
        self.assertNotIn("dexscreener.com/evm/", T.build_report(f, T.score(f, now=NOW)))

    def test_l6_name_not_linkable(self):
        f = self.sol_facts(dex=dict(dex(), name="t.me/xyz Coin", symbol="site.com"))
        out = T.build_report(f, T.score(f, now=NOW)).split("Verify:")[0]
        self.assertNotIn("t.me", out)
        self.assertNotIn("site.com", out)

    def test_l7_pumpswap_not_curve(self):
        rc = rc_report(markets=[{"marketType": "pump_fun_amm", "lp": {"lpLockedPct": 100, "quoteUSD": 1000, "baseUSD": 1000}}])
        self.assertFalse(self.sol_facts(rc=rc)["on_curve"])

    def test_l8_liquidity_floor_and_valid_sol_fallback(self):
        sc = T.score(self.sol_facts(dex=dex(liq=732, mc=40000, age_days=3)), now=NOW)
        self.assertLessEqual(sc["total"], 35)
        old = T._st
        T._st = lambda: (_ for _ in ()).throw(ImportError("x"))
        try:
            self.assertTrue(T.valid_sol(MINT))
            self.assertFalse(T.valid_sol("1" * 40))
            self.assertTrue(T.mod_input_ok(" " + MINT))
        finally:
            T._st = old


class HttpTests(unittest.TestCase):
    def tearDown(self):
        T.HTTP_IMPL = None

    def test_rugcheck_status_mapping(self):
        T.HTTP_IMPL = lambda u, t: (404, None)
        self.assertEqual(T.fetch_rugcheck(MINT), {"missing": True})
        T.HTTP_IMPL = lambda u, t: (500, None)
        self.assertIsNone(T.fetch_rugcheck(MINT))

        def boom(u, t):
            raise TimeoutError()
        T.HTTP_IMPL = boom
        self.assertEqual(T.http_json("https://api.rugcheck.xyz/x"), (0, None))

    def test_honeypot_parse(self):
        T.HTTP_IMPL = lambda u, t: (200, {"honeypotResult": {"isHoneypot": True}, "simulationSuccess": True,
                                          "simulationResult": {"buyTax": 1, "sellTax": 99}, "flags": []})
        r = T.fetch_honeypot(EVM, "ethereum")
        self.assertTrue(r["is_honeypot"])
        self.assertEqual(r["sell_tax"], 99)
        self.assertEqual(T.fetch_honeypot(EVM, "polygon"), {"unsupported": True})

    def test_pacer_busy(self):
        p = T.Pacer(10.0, max_wait=0.1)
        self.assertTrue(p.slot())
        self.assertFalse(p.slot())


class BotTests(unittest.TestCase):
    def setUp(self):
        T.cache_clear()
        T.COOL.clear()
        set_sol()
        CFG["mode"] = "admins"

    def test_off_and_non_admin(self):
        CFG["mode"] = "off"
        self.assertFalse(T.run(FakeBot(), dm(1, MINT), MINT, True))
        self.assertFalse(T.handles("safescan"))
        CFG["mode"] = "admins"
        self.assertTrue(T.handles("safescan"))
        self.assertFalse(T.run(FakeBot(admin=False), dm(1, MINT), MINT, True))

    def test_admin_gets_report(self):
        B = FakeBot()
        self.assertTrue(T.run(B, dm(1, MINT), MINT, True))
        self.assertEqual(len(B.sent), 1)
        self.assertIn("VERDICT", B.sent[0])

    def test_secret_deleted(self):
        B = FakeBot()
        self.assertTrue(T.run(B, dm(1, SEED), SEED, True))
        self.assertIn("STOP", B.sent[0])
        self.assertTrue(any("token_scanner_secret_refused" == a for a, _ in B.logs))

    def test_public_cooldown(self):
        CFG["mode"] = "public"
        B = FakeBot(admin=False)
        T.run(B, dm(2, MINT), MINT, True)
        T.run(B, dm(2, MINT), MINT, True)
        self.assertEqual(sum(1 for s in B.sent if "VERDICT" in s), 1)
        self.assertTrue(any("One scan at a time" in s for s in B.sent))

    def test_bad_input_reply(self):
        B = FakeBot()
        T.run(B, dm(3, "hello"), "hello", True)
        self.assertIn("doesn't look like", B.sent[0])

    def test_empty_prompts(self):
        B = FakeBot()
        T.run(B, dm(4, ""), "", True)
        self.assertIn("Send the token's contract address", B.sent[0])


class K2V2FixCheckTests(unittest.TestCase):
    """Regression tests for Kepler #2's v2 fix check (Dec 30 2026): H4, M5, M6, L9-L13, locked-LP cap."""

    def setUp(self):
        T.cache_clear()
        T.SOURCES.clear()

    def tearDown(self):
        T.HTTP_IMPL = None
        T.SOURCES.clear()
        T.cache_clear()

    sol_facts = K2ReviewTests.sol_facts
    evm_facts = K2ReviewTests.evm_facts

    def sc_evm(self, **kw):
        return T.score(self.evm_facts(**kw), now=NOW)

    # ---- H4 ----
    def test_h4_evm_99_sell_tax_capped_10(self):
        sc = self.sc_evm(gp=gp_ok(owner_address="0xabc0000000000000000000000000000000000001", sell_tax="0.99"),
                         hp={"is_honeypot": False, "sim_ok": True, "buy_tax": 0.0, "sell_tax": 99.0})
        self.assertLessEqual(sc["total"], 10)
        self.assertTrue(sc["verdict"][1].startswith("High risk"))
        self.assertTrue(any("half or more" in x for x in sc["red"]))

    def test_h4_evm_45_and_30_capped_30(self):
        for over in ({"sell_tax": "0.45"}, {"buy_tax": "0.30"}):
            sc = self.sc_evm(gp=gp_ok(owner_address="0xabc0000000000000000000000000000000000001", **over))
            self.assertLessEqual(sc["total"], 30, over)
            self.assertGreaterEqual(sc["total"], 11, over)

    def test_h4_evm_15_capped_50(self):
        sc = self.sc_evm(gp=gp_ok(owner_address="0xabc0000000000000000000000000000000000001", sell_tax="0.15"))
        self.assertLessEqual(sc["total"], 50)
        self.assertGreater(sc["total"], 30)
        self.assertLessEqual(sc["total"], 65)

    def test_h4_evm_10_percent_not_capped_and_transfer_tax_counts(self):
        sc = self.sc_evm(gp=gp_ok(owner_address="0xabc0000000000000000000000000000000000001", sell_tax="0.10"))
        self.assertGreater(sc["total"], 65)
        sc = self.sc_evm(hp={"is_honeypot": False, "sim_ok": True, "buy_tax": 0.0, "sell_tax": 0.0, "transfer_tax": 60.0})
        self.assertLessEqual(sc["total"], 10)

    def test_h4_solana_transfer_fee_50_capped_10(self):
        f = self.sol_facts(traps=dict(no_traps(), is2022=True, fee_bps=5000))
        sc = T.score(f, now=NOW)
        self.assertLessEqual(sc["total"], 10)
        self.assertTrue(any("High transfer fee" in x for x in sc["red"]))
        sc = T.score(self.sol_facts(traps=dict(no_traps(), is2022=True, fee_bps=1500)), now=NOW)
        self.assertLessEqual(sc["total"], 50)
        self.assertGreater(sc["total"], 30)

    # ---- M5 ----
    def _active(self, **kw):
        return gp_ok(owner_address="0xabc0000000000000000000000000000000000001", **kw)

    def test_m5_proxy_live_owner_capped_60(self):
        sc = self.sc_evm(gp=self._active(is_proxy="1"))
        self.assertLessEqual(sc["total"], 60)
        self.assertLessEqual(sc["total"], 65)

    def test_m5_two_powers_capped_50(self):
        self.assertLessEqual(self.sc_evm(gp=self._active(is_proxy="1", slippage_modifiable="1"))["total"], 50)
        self.assertLessEqual(self.sc_evm(gp=self._active(slippage_modifiable="1", is_blacklisted="1",
                                                         transfer_pausable="1"))["total"], 50)

    def test_m5_each_power_and_unknown_owner(self):
        for key in ("slippage_modifiable", "personal_slippage_modifiable", "transfer_pausable", "is_blacklisted", "is_proxy"):
            self.assertLessEqual(self.sc_evm(gp=self._active(**{key: "1"}))["total"], 60, key)
        self.assertLessEqual(self.sc_evm(gp=gp_ok(owner_address="", is_proxy="1"))["total"], 60)

    def test_m5_renounced_owner_not_capped(self):
        sc = self.sc_evm(gp=gp_ok(owner_address="0x0000000000000000000000000000000000000000", transfer_pausable="1"))
        self.assertGreater(sc["total"], 65)

    def test_m5_fake_renounce_counts_as_live(self):
        sc = self.sc_evm(gp=gp_ok(owner_address="0x0000000000000000000000000000000000000000", hidden_owner="1", is_proxy="1"))
        self.assertLessEqual(sc["total"], 30)   # hidden owner cap 30 is stricter

    # ---- M6 ----
    def test_m6_rugcheck_400_is_failure_not_missing(self):
        T.HTTP_IMPL = lambda u, t: (400, {"error": "unable to generate report"})
        self.assertIsNone(T.fetch_rugcheck(MINT))
        T.HTTP_IMPL = lambda u, t: (404, None)
        self.assertEqual(T.fetch_rugcheck(MINT), {"missing": True})
        T.HTTP_IMPL = lambda u, t: (429, None)
        self.assertIsNone(T.fetch_rugcheck(MINT))

    def test_m6_rugcheck_400_reported_and_not_cached(self):
        calls = []
        T.HTTP_IMPL = lambda u, t: (calls.append(u) or (400, {"error": "unable to generate report"}))
        set_sol()
        T.SOURCES.pop("rugcheck")   # use the real fetch_rugcheck through HTTP_IMPL
        out = T.scan(MINT)
        self.assertIn("Timed out or failed: RugCheck", out)
        n = len(calls)
        self.assertGreater(n, 0)
        T.scan(MINT)
        self.assertGreater(len(calls), n)

    # ---- L9 ----
    def test_l9_missing_authority_keys_are_unknown(self):
        raw = {"token": {"supply": 1_000_000_000_000, "decimals": 6}, "tokenMeta": {"name": "Good Coin", "symbol": "GOOD"},
               "topHolders": [{"owner": "W%d" % i, "pct": 2.0} for i in range(12)],
               "markets": [{"marketType": "raydium", "lp": {"lpLockedPct": 100, "quoteUSD": 200000, "baseUSD": 200000}}]}
        rc = T.slim_rugcheck(raw)
        self.assertFalse(rc["mint_authority_read"])
        f = self.sol_facts(rc=rc, acct=None, traps=dict(no_traps(), rpc_ok=False))
        self.assertIsNone(f["mint_auth"])
        self.assertIsNone(f["freeze_auth"])
        sc = T.score(f, now=NOW)
        self.assertLess(sc["total"], 40)
        self.assertFalse(any("renounced" in x for x in sc["good"]))
        rc2 = T.slim_rugcheck({"tokenMeta": {}})
        f2 = self.sol_facts(rc=rc2, acct=None, traps=dict(no_traps(), rpc_ok=False))
        self.assertIsNone(f2["mint_auth"])
        # null keys really present = renounced
        f3 = self.sol_facts(acct=None, traps=dict(no_traps(), rpc_ok=False))
        self.assertIs(f3["mint_auth"], False)
        self.assertIs(f3["freeze_auth"], False)

    # ---- L10 ----
    def test_l10_all_pool_holders_unknown(self):
        rc = rc_report(holders=[{"owner": "Pool", "address": "a", "pct": 40.0}, {"owner": "Pool", "address": "b", "pct": 20.0}])
        f = self.sol_facts(rc=rc)
        self.assertIsNone(f["top10"])
        sc = T.score(f, now=NOW)
        self.assertFalse(any("well spread" in x for x in sc["good"]))
        self.assertTrue(any("Top-holder data unavailable" in x for x in sc["warn"]))
        gp = gp_ok(holders=[{"address": "0x000000000000000000000000000000000000dead", "percent": "0.5", "is_locked": 0}])
        self.assertIsNone(self.evm_facts(gp=gp)["top10"])

    # ---- L11 ----
    def test_l11_tiny_usd(self):
        self.assertEqual(T.usd(1.413e-05), "under $0.01")
        self.assertEqual(T.usd(0.005), "under $0.01")
        self.assertEqual(T.usd(0.05), "$0.05")
        self.assertEqual(T.usd(0), "$0")
        self.assertEqual(T.usd(1234), "$1.23K")

    # ---- L12 ----
    def test_l12_goplus_no_but_sim_failed(self):
        f = self.evm_facts(hp={"is_honeypot": False, "sim_ok": False, "buy_tax": None, "sell_tax": None})
        self.assertIs(f["honeypot"], False)
        out = T.build_report(f, T.score(f, now=NOW))
        self.assertIn("Honeypot: no (GoPlus only)", out)
        f2 = self.evm_facts()
        self.assertIn("Honeypot: no \u00b7", T.build_report(f2, T.score(f2, now=NOW)))

    # ---- L13 ----
    def test_l13_hint_goplus_not_found_passed_through(self):
        T.SOURCES.clear()
        T.SOURCES.update({
            "evm": lambda a: {"chain_id": "ethereum", "dex": dex(), "gp": gp_ok()},
            "goplus_evm": lambda c, a: None,
            "honeypot": lambda a, c: {"unsupported": True}})
        old = T._goplus_says_missing
        try:
            T._goplus_says_missing = lambda n, a: True
            d = T.gather("evm", EVM, "base")
            self.assertTrue(d["gp_missing"])
            self.assertNotIn("goplus", d["errors"])
            self.assertTrue(T.facts_from(d)["unknown_token"])
            T._goplus_says_missing = lambda n, a: False
            d = T.gather("evm", EVM, "base")
            self.assertFalse(d["gp_missing"])
            self.assertIn("goplus", d["errors"])
        finally:
            T._goplus_says_missing = old

    # ---- locked LP ----
    def _lp(self, locked, typ="raydium", prov=3):
        rc = rc_report(markets=[{"marketType": typ, "lp": {"lpLockedPct": locked, "quoteUSD": 200000, "baseUSD": 200000}}])
        rc["lp_providers"] = prov
        return T.score(self.sol_facts(rc=rc), now=NOW)

    def test_lp_under_50_normal_pool_capped_60(self):
        sc = self._lp(10)
        self.assertLessEqual(sc["total"], 60)
        self.assertLessEqual(self._lp(49)["total"], 60)
        self.assertGreater(self._lp(50)["total"], 65)

    def test_lp_cap_exemptions(self):
        self.assertGreater(self._lp(10, "raydium_clmm", 25)["total"], 65)
        self.assertGreater(self._lp(10, "orca", 25)["total"], 65)
        self.assertGreater(self._lp(10, "raydium", 25)["total"], 65)   # providers >= 20 (Kepler #2's condition)
        rc = rc_report(markets=[{"marketType": "pump_fun", "lp": {"lpLockedPct": 0, "quoteUSD": 2000, "baseUSD": 2000}}])
        f = self.sol_facts(rc=rc)
        self.assertTrue(f["on_curve"])
        self.assertNotIn("under 50% of the liquidity is locked", " ".join(str(c) for c in T.score(f, now=NOW)["caps"]))


# ---- Kepler #2 v3 fix check: M7, L14, L15, L16 ----
Z = "0x" + "0" * 40
A1 = "0x" + "1" * 40   # implementation
A2 = "0x" + "2" * 40   # admin / ProxyAdmin
A3 = "0x" + "3" * 40   # ProxyAdmin owner


def word(a):
    return "0x" + "0" * 24 + a[2:]


def fake_chain(slots, code=None, owners=None, fail=False):
    """slots: {slot: addr}; code: {addr: bool}; owners: {addr: addr or None (revert)}."""
    code, owners = code or {}, owners or {}

    def rpc(url, payload, timeout):
        if fail:
            return None
        out = []
        for p in payload:
            if p["method"] == "eth_getStorageAt":
                out.append({"id": p["id"], "result": word(slots.get(p["params"][1], Z))})
            elif p["method"] == "eth_getCode":
                out.append({"id": p["id"], "result": "0x6080" if code.get(p["params"][0].lower()) else "0x"})
            elif p["method"] == "eth_call":
                o = owners.get(p["params"][0]["to"].lower())
                out.append({"id": p["id"], "result": word(o)} if o else {"id": p["id"], "error": {"code": 3}})
        return out
    return rpc


class K2V3Tests(unittest.TestCase):
    evm_facts = K2ReviewTests.evm_facts
    sol_facts = K2ReviewTests.sol_facts

    def setUp(self):
        self.old_rpc = T.RPC_IMPL
        T.cache_clear()

    def tearDown(self):
        T.RPC_IMPL = self.old_rpc
        T.SOURCES.clear()

    def scan_evm(self, gp, chain=None):
        if chain is not None:
            T.RPC_IMPL = chain
        set_evm(gp=gp)
        d = T.gather("evm", EVM)
        f = T.facts_from(d)
        return f, T.score(f, now=NOW)

    def renounced(self, **kw):
        return gp_ok(owner_address="0x0000000000000000000000000000000000000000", **kw)

    # M7 repro 1
    def test_m7_proxy_renounced_owner_live_admin_capped_60(self):
        f, sc = self.scan_evm(self.renounced(is_proxy="1"),
                              fake_chain({T.SLOT_1967_IMPL: A1, T.SLOT_1967_ADMIN: A2}))
        self.assertEqual(f["contract"]["proxy_state"], "upgradeable")
        self.assertLessEqual(sc["total"], 60)
        self.assertNotEqual(sc["verdict"][0], "\U0001F7E2")
        self.assertTrue(any("Proxy admin can still upgrade" in w for w in sc["warn"]))

    # M7 repro 2
    def test_m7_proxy_pause_blacklist_renounced_counts_powers(self):
        f, sc = self.scan_evm(self.renounced(is_proxy="1", transfer_pausable="1", is_blacklisted="1"),
                              fake_chain({T.SLOT_1967_IMPL: A1, T.SLOT_1967_ADMIN: A2}))
        self.assertLessEqual(sc["total"], 50)
        self.assertFalse(any("likely unusable" in w for w in sc["warn"]))
        self.assertTrue(any("pause" in w for w in sc["warn"]))

    def test_m7_proxyadmin_owner_controls_upgrades(self):
        px = T.fetch_proxy(EVM, "ethereum") if False else None
        T.RPC_IMPL = fake_chain({T.SLOT_1967_IMPL: A1, T.SLOT_1967_ADMIN: A2}, code={A2: True}, owners={A2: A3})
        px = T.fetch_proxy(EVM, "ethereum")
        self.assertTrue(px["admin_code"])
        self.assertEqual(px["admin_owner"], A3)
        self.assertEqual(T.proxy_state(px, True), "upgradeable")
        T.RPC_IMPL = fake_chain({T.SLOT_1967_IMPL: A1, T.SLOT_1967_ADMIN: A2}, code={A2: True}, owners={A2: Z})
        px = T.fetch_proxy(EVM, "ethereum")
        self.assertEqual(T.proxy_state(px, True), "locked")
        f, sc = self.scan_evm(self.renounced(is_proxy="1"))
        self.assertEqual(f["contract"]["proxy_state"], "locked")
        self.assertGreater(sc["total"], 65)

    def test_m7_proxyadmin_owner_live_capped(self):
        f, sc = self.scan_evm(self.renounced(is_proxy="1"),
                              fake_chain({T.SLOT_1967_IMPL: A1, T.SLOT_1967_ADMIN: A2}, code={A2: True}, owners={A2: A3}))
        self.assertLessEqual(sc["total"], 60)

    def test_m7_beacon_proxy(self):
        T.RPC_IMPL = fake_chain({T.SLOT_1967_IMPL: A1, T.SLOT_1967_BEACON: A2}, owners={A2: A3})
        self.assertEqual(T.proxy_state(T.fetch_proxy(EVM, "ethereum"), True), "upgradeable")
        T.RPC_IMPL = fake_chain({T.SLOT_1967_IMPL: A1, T.SLOT_1967_BEACON: A2}, owners={A2: Z})
        self.assertEqual(T.proxy_state(T.fetch_proxy(EVM, "ethereum"), True), "locked")

    def test_m7_legacy_zeppelin_admin_slot(self):
        T.RPC_IMPL = fake_chain({T.SLOT_ZEP_IMPL: A1, T.SLOT_ZEP_ADMIN: A2})
        px = T.fetch_proxy(EVM, "ethereum")
        self.assertEqual(px["admin"], A2)
        self.assertEqual(T.proxy_state(px, False), "upgradeable")

    def test_m7_slots_found_even_if_goplus_misses_proxy(self):
        f, sc = self.scan_evm(self.renounced(), fake_chain({T.SLOT_1967_IMPL: A1, T.SLOT_1967_ADMIN: A2}))
        self.assertLessEqual(sc["total"], 60)

    def test_m7_uups_or_renounced_admin_with_renounced_owner_not_capped(self):
        f, sc = self.scan_evm(self.renounced(is_proxy="1"), fake_chain({T.SLOT_1967_IMPL: A1}))
        self.assertEqual(f["contract"]["proxy_state"], "no_admin")
        self.assertGreater(sc["total"], 65)

    def test_m7_uups_live_owner_still_capped(self):
        f, sc = self.scan_evm(gp_ok(owner_address="0xabc0000000000000000000000000000000000001", is_proxy="1"),
                              fake_chain({T.SLOT_1967_IMPL: A1}))
        self.assertLessEqual(sc["total"], 60)

    def test_m7_unreadable_slots_proxy_capped(self):
        f, sc = self.scan_evm(self.renounced(is_proxy="1"), fake_chain({}, fail=True))
        self.assertEqual(f["contract"]["proxy_state"], "unknown")
        self.assertLessEqual(sc["total"], 60)
        f, sc = self.scan_evm(self.renounced(), fake_chain({}, fail=True))
        self.assertGreater(sc["total"], 65)   # not a proxy: an RPC miss changes nothing

    def test_m7_issuer_exempt(self):
        T.RPC_IMPL = fake_chain({T.SLOT_1967_IMPL: A1, T.SLOT_1967_ADMIN: A2})
        usdc = "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"
        set_evm(gp=self.renounced(is_proxy="1"))
        f = T.facts_from(dict(T.gather("evm", usdc), addr=usdc))
        self.assertEqual(f["issuer_token"], "USDC")
        self.assertFalse([c for c in T.score(f, now=NOW).get("caps", []) if "proxy" in str(c[1])])

    def test_m7_plain_token_not_proxy(self):
        f, sc = self.scan_evm(self.renounced())
        self.assertEqual(f["contract"]["proxy_state"], "not_proxy")
        self.assertGreater(sc["total"], 65)

    # L14
    def _fee(self, bps, up=False):
        tr = dict(no_traps(), is2022=True, fee_bps=bps or None)
        if bps:
            tr["traps"] = [("high" if bps >= 500 else "med", "Transfer fee: %g%% is taken on every transfer/sell" % (bps / 100.0)
                            + (" and the fee can be changed" if up else ""))]
        elif up:
            tr["notes"] = ["Transfer-fee setting exists at 0%, but an authority could raise it later"]
        return self.sol_facts(traps=tr)

    def test_l14_transfer_fee_trap_not_double_counted(self):
        f = self._fee(600)
        self.assertEqual(f["traps"], [])
        sc = T.score(f, now=NOW)
        self.assertGreater(sc["total"], 65)
        self.assertFalse(any("Token-2022 trap" in str(c) for c in sc.get("caps", [])))
        sc = T.score(self._fee(1500), now=NOW)
        self.assertLessEqual(sc["total"], 50)
        self.assertGreater(sc["total"], 30)
        self.assertEqual(sum(1 for x in sc["red"] if "transfer fee" in x.lower()), 1)
        sc = T.score(self._fee(5000), now=NOW)
        self.assertLessEqual(sc["total"], 10)
        self.assertEqual(sum(1 for x in sc["red"] if "transfer fee" in x.lower()), 1)

    # L15
    def test_l15_changeable_transfer_fee_capped_60(self):
        for bps in (0, 200):
            f = self._fee(bps, up=True)
            self.assertTrue(f["fee_up"], bps)
            sc = T.score(f, now=NOW)
            self.assertLessEqual(sc["total"], 60, bps)
            self.assertTrue(any("raised later" in w for w in sc["warn"]))
        self.assertGreater(T.score(self._fee(200), now=NOW)["total"], 65)

    # L16
    def test_l16_tax_wording(self):
        f = self.evm_facts(gp=gp_ok(owner_address="0xabc0000000000000000000000000000000000001", sell_tax="0.99"),
                           hp={"is_honeypot": False, "sim_ok": True, "buy_tax": 0.0, "sell_tax": 99.0})
        sc = T.score(f, now=NOW)
        self.assertTrue(any(x.startswith("Tax of 99%:") for x in sc["red"]), sc["red"])
        self.assertFalse(any("or more:" in x for x in sc["red"]))


if __name__ == "__main__":
    unittest.main(verbosity=1)
