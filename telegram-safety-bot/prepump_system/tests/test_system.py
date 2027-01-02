import os, sys, json, tempfile, unittest, time
from pathlib import Path
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE.parent))
import common
FIX = HERE / "fixtures"
def fx(n): return json.loads((FIX / n).read_text())

class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); common.close_db(); common.set_root(self.tmp.name)
        import botwallets; botwallets._cache["t"] = 0
    def tearDown(self): common.close_db(); self.tmp.cleanup()

class TestSources(unittest.TestCase):
    def test_gt_new_pool(self):
        import sources
        p = sources.gt_norm_pool(fx("gt_new_pools.json")["data"][0])
        self.assertTrue(p["pool"] and p["mint"].endswith("pump")); self.assertEqual(p["dex"], "pump-fun")
        self.assertIsNotNone(p["created_ts"]); self.assertEqual(p["buys_h1"], 1); self.assertGreater(p["liq"], 0)
    def test_gt_trades_ohlcv(self):
        import sources
        t = sources.gt_norm_trades(fx("gt_trades.json")); self.assertTrue(t and t[0]["wallet"] and t[0]["kind"] in ("buy", "sell") and t[0]["price"])
        c = sources.gt_norm_ohlcv(fx("gt_ohlcv.json")); self.assertEqual(len(c[0]), 6)
    def test_dx_best(self):
        import sources
        pairs = fx("dx_tokens.json"); m = pairs[0]["baseToken"]["address"]
        b = sources.dx_best_by_mint(pairs, [m]); self.assertIn(m, b); self.assertGreater(b[m]["liq"], 0)
    def test_rugcheck_pool_excluded(self):
        import sources
        r = sources.rc_norm(fx("rugcheck.json"))
        self.assertEqual(r["holders"], 2114); self.assertIsNone(r["mint_auth"])
        self.assertLess(r["top10_ex_pool"], r["top10_pct"])      # pool/curve holder excluded
        self.assertEqual(sum(h["pool"] for h in r["toph"]), 1)

class TestLedger(Base):
    def test_append_verify_tamper(self):
        led = common.Ledger("t1"); self.assertTrue(led.verify()[0])
        r1 = led.append("flag", "a", {"x": 1}); self.assertIsNotNone(r1)
        self.assertIsNone(led.append("flag", "a", {"x": 2}))                 # once: no duplicate / no overwrite
        led.append("flag", "b", {"x": 3}); led.append("outcome", "a|6h", {"y": 1})
        ok, n, head, err = led.verify(); self.assertTrue(ok); self.assertEqual(n, 3)
        txt = led.path.read_text().replace('"x": 1', '"x": 9'); led.path.write_text(txt)   # edit a past row
        self.assertFalse(common.Ledger("t1").verify()[0])
    def test_delete_row_detected(self):
        led = common.Ledger("t2")
        for i in range(4): led.append("e", str(i), {"i": i})
        lines = led.path.read_text().splitlines(); led.path.write_text("\n".join(lines[:1] + lines[2:]) + "\n")
        self.assertFalse(common.Ledger("t2").verify()[0])

class TestOutcomes(Base):
    def test_score_window(self):
        import outcomes
        t0 = 1000000; pts = [(t0 + 600 * i, p, 5000) for i, p in enumerate([1.2, 1.5, 2.5, 1.0, 0.8, 1.1], 1)]
        r = outcomes.score_window(pts, t0, 1.0, 1, expected_gap_min=10)
        self.assertEqual(r["hit_2x"], 1); self.assertAlmostEqual(r["peak_x"], 2.5); self.assertAlmostEqual(r["ret_end"], 0.1)
        self.assertAlmostEqual(r["max_drawdown_from_peak"], 0.8 / 2.5 - 1, places=3); self.assertAlmostEqual(r["min_ret_within"], -0.2)
        self.assertEqual(outcomes.score_window([], t0, 1.0, 6)["n_points"], 0)
    def test_coverage_flag(self):
        import outcomes
        t0 = 0; pts = [(600, 1.1, 1)]                       # one sample in 6h window = poor coverage
        self.assertFalse(outcomes.score_window(pts, t0, 1.0, 6)["coverage_ok"])

class TestFlagRule(Base):
    def test_candle_features(self):
        import prepump_watch as pw
        c0 = 1_000_000; cs = [[c0 + 900 * i, 1.0 + i * .4, 2, 1, 1.0 + (i + 1) * .4, 1] for i in range(4)] + [[c0 + 3600, 3, 3, 3, 3, 1]]
        f = pw.candle_features(cs, c0, c0 + 3600); self.assertEqual(f["n_candles"], 4); self.assertEqual(f["up_frac"], 1.0); self.assertAlmostEqual(f["ret60"], 2.6 / 1.0 - 1, places=3)
    def test_decide(self):
        import prepump_watch as pw
        base = {"ret60": 0.6, "up_frac": 0.5, "n_candles": 4, "organic_share": 0.9, "organic_vol_h1": 5000}
        self.assertEqual(pw.decide(base)[:2], (True, "A_ret60"))
        self.assertEqual(pw.decide(dict(base, ret60=0.1, up_frac=0.8))[:2], (True, "B_upfrac"))
        self.assertEqual(pw.decide(dict(base, up_frac=0.9))[:2], (True, "A+B"))
        self.assertEqual(pw.decide(dict(base, ret60=0.1))[:2], (False, "momentum_below_threshold"))
        self.assertEqual(pw.decide(dict(base, organic_share=0.3))[1], "bot_volume_discount")      # sniper-bot volume discounted
        self.assertEqual(pw.decide(dict(base, organic_vol_h1=900))[1], "organic_volume_low")
        self.assertEqual(pw.decide(dict(base, hard_block="x"))[1], "hard_block")
        self.assertEqual(pw.decide(dict(base, n_candles=2, ret60=0.1, up_frac=1.0))[1], "momentum_below_threshold")

class TestBots(Base):
    def test_organic_excludes_bots(self):
        import botwallets as b
        tr = [{"ts": 10, "wallet": "BOT", "kind": "buy", "usd": 300, "tx": "1"}, {"ts": 20, "wallet": "H1", "kind": "buy", "usd": 100, "tx": "2"}, {"ts": 70, "wallet": "H2", "kind": "sell", "usd": 100, "tx": "3"}]
        s = b.organic_summary(tr, bots={"BOT"}); self.assertAlmostEqual(s["organic_share"], 0.4); self.assertEqual(s["bot_buyers"], 1)
        self.assertIn("haqq6qnVBCZt97amh9VUFZRFCkD6NJxoYifacCuqqqq", b.bot_set(force=True))     # 29 seed wallets loaded
        self.assertEqual(len(b.seed_wallets()), 29)
    def test_detect_new_with_evidence_log(self):
        import botwallets as b
        db = common.db()
        for i in range(3):
            common.ins("early_buys", {"wallet": "NEWBOT", "pool": f"p{i}", "mint": f"m{i}", "tx": f"t{i}", "delay_s": 4.0 + i, "usd": 50, "ts": 100 + i})
        common.ins("early_buys", {"wallet": "SLOW", "pool": "p9", "mint": "m9", "tx": "t9", "delay_s": 50, "usd": 5, "ts": 5})
        added = b.detect_new(rpc_check=False); self.assertEqual(added, ["NEWBOT"])
        self.assertIn("NEWBOT", b.bot_set(force=True)); self.assertNotIn("SLOW", b.bot_set(force=True))
        row = common.Ledger("botwallets").rows("bot_wallet_added")[0]; self.assertEqual(len(row["data"]["evidence"]), 3)
        self.assertEqual(b.detect_new(rpc_check=False), [])        # not re-added
    def test_seed_ledger(self):
        import botwallets as b; self.assertEqual(b.seed_ledger(), 29); self.assertEqual(b.seed_ledger(), 0)

class TestCallers(Base):
    def test_classify_and_lists(self):
        import caller_timing as ct
        posts = [{"handle": "late1", "mint": f"m{i}", "post_url": f"u{i}", "pct_since_post": -90, "pct_below_high": -2, "cohort": "x"} for i in range(3)] + \
                [{"handle": "early1", "mint": f"e{i}", "post_url": f"v{i}", "pct_since_post": 80, "pct_below_high": -50, "cohort": "x"} for i in range(2)] + \
                [{"handle": "mix", "mint": "z", "post_url": "w", "pct_since_post": -10, "pct_below_high": -5, "cohort": "x"}]
        sc = {c["handle"]: c for c in ct.score(posts)}
        self.assertEqual(sc["late1"]["late_share"], 1.0); self.assertEqual(sc["early1"]["early_share"], 1.0); self.assertEqual(sc["mix"]["n_late"], 1)  # near high then lower
        (common.P.data / "caller_scores.json").write_text(json.dumps({"callers": list(sc.values())}))
        self.assertEqual([c["handle"] for c in ct.late_callers()], ["late1"]); self.assertEqual([c["handle"] for c in ct.early_callers()], ["early1"])
    def test_run_on_real_history(self):
        import caller_timing as ct
        s = ct.run(); self.assertGreater(s["posts_scored"], 10); self.assertTrue((common.P.data / "late_callers.json").exists())
        self.assertEqual(len(common.Ledger("caller_timing").rows("snapshot")), 1)

def add_prices(mint, t0, series, step=300, pair="PAIR", liq=10000, vol=None):
    for i, p in enumerate(series):
        common.ins("prices", {"mint": mint, "ts": t0 + i * step, "price": p, "liq": liq(i) if callable(liq) else liq, "vol_m5": vol(i) if callable(vol) else 100, "buys_m5": 5, "sells_m5": 5, "pc_h1": 0, "pair": pair})

class TestDump(Base):
    def watch(self, mint="M1", tier="A", t0=None):
        t0 = t0 or time.time() - 4000
        common.db().execute("INSERT INTO watch(mint,symbol,added_ts,source,tier,first_price,first_ts,active,until_ts) VALUES(?,?,?,?,?,?,?,1,?)", (mint, "S", t0, "test", tier, 1.0, t0, t0 + 1e6))
        return common.db().execute("SELECT * FROM watch WHERE mint=?", (mint,)).fetchone()
    def test_liquidity_drop_and_pulled(self):
        import dumpwatch as dw; cfg = common.load_config()["dump"]; t = time.time()
        w = self.watch(); add_prices("M1", t - 3000, [1.0] * 8 + [0.9], liq=lambda i: 10000 if i < 8 else 5000)
        tr = dict(dw.price_triggers(w, cfg, t)); self.assertIn("liquidity_drop", tr); self.assertEqual(tr["liquidity_drop"]["liq_change_pct"], -50.0)
        common.db().execute("DELETE FROM prices"); add_prices("M1", t - 3000, [1.0] * 8 + [0.5], liq=lambda i: 10000 if i < 8 else 800)
        self.assertIn("liquidity_pulled", dict(dw.price_triggers(w, cfg, t)))
    def test_pair_gone(self):
        import dumpwatch as dw; cfg = common.load_config()["dump"]; t = time.time(); w = self.watch()
        add_prices("M1", t - 2000, [1.0] * 5, liq=9000); common.ins("prices", {"mint": "M1", "ts": t - 100, "price": None, "liq": 0.0, "pair": "GONE"})
        self.assertIn("liquidity_pulled", dict(dw.price_triggers(w, cfg, t)))
    def test_volume_fade(self):
        import dumpwatch as dw; cfg = common.load_config()["dump"]; t = time.time(); w = self.watch()
        vols = [100, 100, 6000, 200, 150, 120, 100, 90, 80, 70]
        add_prices("M1", t - 3000, [1.0] * 10, vol=lambda i: vols[i])
        tr = dict(dw.price_triggers(w, cfg, t)); self.assertIn("volume_fade_after_spike", tr); self.assertEqual(tr["volume_fade_after_spike"]["peak_vol_5m_usd"], 6000)
    def test_no_trigger_quiet(self):
        import dumpwatch as dw; cfg = common.load_config()["dump"]; t = time.time(); w = self.watch()
        add_prices("M1", t - 3000, [1.0] * 10); self.assertEqual(dw.price_triggers(w, cfg, t), [])
    def test_holder_triggers(self):
        import dumpwatch as dw; cfg = common.load_config()["dump"]; w = self.watch()
        th0 = [{"owner": "DEV", "acct": "a1", "pct": 10, "amt": 1000, "pool": 0}, {"owner": "W2", "acct": "a2", "pct": 5, "amt": 500, "pool": 0}, {"owner": "POOL", "acct": "a3", "pct": 50, "amt": 5000, "pool": 1}]
        th1 = [{"owner": "DEV", "acct": "a1", "pct": 2, "amt": 200, "pool": 0}, {"owner": "W2", "acct": "a2", "pct": 5, "amt": 500, "pool": 0}, {"owner": "POOL", "acct": "a3", "pct": 55, "amt": 5500, "pool": 1}]
        d = common.db(); d.execute("INSERT INTO holder_hist VALUES('M1',1000,1000,15,'DEV',1000,?)", (json.dumps(th0),)); d.execute("INSERT INTO holder_hist VALUES('M1',2000,800,7,'DEV',200,?)", (json.dumps(th1),))
        tr = dict(dw.holder_triggers(w, cfg)); self.assertIn("holders_falling", tr); self.assertIn("top10_selling", tr); self.assertIn("dev_selling", tr)
        self.assertEqual(tr["top10_selling"]["wallets_reducing"][0]["wallet"], "DEV"); self.assertTrue(tr["top10_selling"]["wallets_reducing"][0]["is_creator"])
    def test_cex_parse(self):
        import dumpwatch as dw
        tx = {"blockTime": 1, "transaction": {"signatures": ["SIG"], "message": {"accountKeys": [{"pubkey": "W"}, {"pubkey": "SRC"}, {"pubkey": "DEST"}],
              "instructions": [{"parsed": {"type": "transfer", "info": {"source": "SRC", "destination": "DEST", "amount": "5"}}}]}},
              "meta": {"postTokenBalances": [{"accountIndex": 2, "mint": "MINT", "owner": "BINANCEHOT"}], "preTokenBalances": [], "innerInstructions": []}}
        f = dw.parse_cex_transfers(tx, "MINT", "SRC", {"BINANCEHOT": "Binance"}); self.assertEqual(len(f), 1); self.assertEqual(f[0]["cex_label"], "Binance")
        self.assertEqual(dw.parse_cex_transfers(tx, "MINT", "SRC", {"OTHER": "X"}), [])
        self.assertEqual(dw.parse_cex_transfers(tx, "MINT", "NOTSRC", {"BINANCEHOT": "Binance"}), [])
    def test_cex_list_loads(self):
        import dumpwatch as dw; self.assertIn("5tzFkiKscXHK5ZXCGbXZxdw7gTjjD1mBwuoFbhUvuAi9", dw.cex_set())
    def test_emit_cooldown_and_outcome(self):
        import dumpwatch as dw; cfg = common.load_config(); t = time.time() - 30 * 3600; w = self.watch("M1", t0=t - 100)
        self.assertIsNotNone(dw._emit("M1", "liquidity_drop", t, {"a": 1}, cfg["dump"], 1.0))
        self.assertIsNone(dw._emit("M1", "liquidity_drop", t + 60, {"a": 1}, cfg["dump"], 1.0))   # cooldown
        add_prices("M1", t, [1.0, 0.9, 0.6, 0.4, 0.3] + [0.3] * 100)
        self.assertEqual(dw.score_outcomes(cfg), 3)
        o = {r["data"]["horizon_h"]: r["data"] for r in common.Ledger("dumprisk").rows("outcome")}
        self.assertEqual(o[1]["dump_ge50_within"], 1); self.assertEqual(o[24]["dump_ge50_at_end"], 1)
        self.assertEqual(dw.score_outcomes(cfg), 0)       # idempotent, no rewrite

class TestTakeProfit(Base):
    def test_levels_and_outcomes(self):
        import takeprofit as tp; cfg = common.load_config(); t = time.time() - 30 * 3600
        d = common.db(); d.execute("INSERT INTO watch(mint,symbol,added_ts,source,tier,first_price,first_ts,active,until_ts) VALUES('M','S',?,?,?,?,?,1,?)", (t, "test", "A", 1.0, t, t + 1e7))
        add_prices("M", t, [1.0, 1.1, 2.1, 2.2, 3.5, 3.4, 2.0, 1.2, 0.9] + [0.9] * 100, step=600)
        w = d.execute("SELECT * FROM watch").fetchone()
        # replay poll by poll so confirmation (2 consecutive polls) is evaluated as live
        allp = d.execute("SELECT * FROM prices ORDER BY ts").fetchall(); d.execute("DELETE FROM prices")
        for r in allp:
            common.ins("prices", dict(r)); tp.check_coin(w, ts=r["ts"])
        ev = {e["data"]["multiple"]: e for e in common.Ledger("takeprofit").rows("nudge")}
        self.assertEqual(sorted(ev), [2, 3]); self.assertNotIn(5, ev)
        self.assertEqual(tp.score_outcomes(cfg), 6)
        o = [r["data"] for r in common.Ledger("takeprofit").rows("outcome") if r["data"]["horizon_h"] == 24 and r["data"]["multiple"] == 2][0]
        self.assertEqual(o["back_to_first_seen_within"], 1)
    def test_single_spike_not_confirmed(self):
        import takeprofit as tp; t = time.time() - 4000; d = common.db()
        d.execute("INSERT INTO watch(mint,symbol,added_ts,source,tier,first_price,first_ts,active,until_ts) VALUES('M','S',?,?,?,?,?,1,?)", (t, "test", "A", 1.0, t, t + 1e7))
        add_prices("M", t, [1.0, 1.0, 5.0, 1.0]); self.assertEqual(tp.check_coin(d.execute("SELECT * FROM watch").fetchone()), [])

class TestLate(Base):
    def test_collector_s15_flag_and_outcome(self):
        import latecomer as lc; cfg = common.load_config(); t = time.time() - 30 * 3600
        row = {"ts": t, "pc_h1": 240.0, "dx_price": 1.0, "price": 1.0, "liq": 9000, "vol_h1": 8000, "age_min": 15}
        lc.check_collector_s15("POOL1", "MINT1", row, cfg)
        self.assertEqual(len(common.Ledger("late_party").rows("flag")), 1)
        lc.check_collector_s15("POOL2", "MINT2", dict(row, pc_h1=40.0), cfg); self.assertEqual(len(common.Ledger("late_party").rows("flag")), 1)
        add_prices("MINT1", t, [1.0, 0.8, 0.5, 0.3] + [0.2] * 200, step=600); self.assertEqual(lc.score_outcomes(cfg), 3)
        o = {r["data"]["horizon_h"]: r["data"] for r in common.Ledger("late_party").rows("outcome")}; self.assertEqual(o[24]["fell_50pct"], 1)
    def test_known_late_caller(self):
        import latecomer as lc, sources
        (common.P.data / "caller_scores.json").write_text(json.dumps({"callers": [{"handle": "LateGuy", "n": 3, "late_share": 1.0, "median_pct_since_post": -90, "early_share": 0}]}))
        sources.dx_tokens = lambda m: {m[0]: {"price": 2.0, "pair": "PP", "symbol": "ZZ", "liq": 1000}}
        self.assertIsNotNone(lc.check_caller_post("lateguy", "MINTX", time.time(), "http://x")); self.assertIsNone(lc.check_caller_post("someoneelse", "MINTY", time.time()))

class TestPipeline(Base):
    """End to end with mocked free APIs: discovery -> +60 snapshot -> eligibility -> enrichment -> flag -> watch -> controls -> outcomes."""
    def test_pipeline(self):
        import collector, sources, prepump_watch as pw
        t = time.time(); cfg = common.load_config()
        def mkpool(i): return {"pool": f"POOL{i}", "mint": f"MINT{i}", "name": f"N{i}", "dex": "pump-fun", "quote": sources.SOL, "created_ts": t - 3700, "price": 1.0, "liq": 9000.0, "fdv": 1e4,
                               "vol_m5": 100.0, "vol_h1": 8000.0, "vol_h6": 8000.0, "vol_h24": 8000.0, "buys_m5": 5, "sells_m5": 5, "buys_h1": 90, "sells_h1": 60, "buyers_h1": 50, "sellers_h1": 30,
                               "pc_m5": 0, "pc_h1": 0, "pc_h6": 0, "pc_h24": 0}
        pools = {f"POOL{i}": mkpool(i) for i in range(6)}
        for k in ("POOL0", "POOL1"): pools[k]["price"] = 1.9
        for p in pools.values():
            common.ins("pools", {"pool": p["pool"], "mint": p["mint"], "name": p["name"], "dex": "pump-fun", "quote": p["quote"], "created_ts": p["created_ts"], "discovered_ts": t - 3600, "status": "alive", "hot": 0, "d0": "{}"})
        sources.gt_pools_multi = lambda addrs: {a: pools[a] for a in addrs}
        sources.dx_tokens = lambda mints: {m: {"pair": "POOL" + m[4:], "dex": "pump-fun", "price": 1.9 if m in ("MINT0", "MINT1") else 1.0, "liq": 9000.0, "fdv": 1e4, "symbol": "S"} for m in mints}
        sources.rugcheck = lambda m: {"mint": m, "holders": 500, "top1_pct": 5, "top10_pct": 30, "top10_ex_pool": 20, "lp_locked_pct": 100, "mint_auth": None, "freeze_auth": None,
                                       "creator": "C", "creator_bal": 0, "rugged": 0, "n_risks": 0, "risks": [], "toph": []}
        # POOL0, POOL1 have momentum + organic volume (flag); others flat
        def trades(pool):
            return [{"ts": t - 3000 + i, "wallet": f"W{i}", "kind": "buy", "usd": 50.0, "tx": f"{pool}{i}", "price": 1.0} for i in range(40)]
        sources.gt_trades = trades
        def candles(pool):
            if pool in ("POOL0", "POOL1"): return [[int(t - 3700 + 900 * i), 1 + .3 * i, 2, 1, 1 + .3 * (i + 1), 1] for i in range(4)]
            return [[int(t - 3700 + 900 * i), 1.0, 1.0, 1.0, 1.0, 1] for i in range(4)]
        sources.gt_ohlcv = lambda pool, a=15, l=100, before=None: candles(pool)
        done = collector.run_stage("S60", cfg, budget_s=10); self.assertEqual(done, 6)
        self.assertEqual(common.db().execute("SELECT COUNT(*) FROM pools WHERE status='eligible'").fetchone()[0], 6)
        collector.run_enrich(cfg, budget_s=10)
        n = pw.evaluate_pending(cfg); self.assertEqual(n, 6)
        led = common.Ledger("prepump_watch"); flags = led.rows("flag")
        # POOL0/1: ret60 = 1.0/1.0-1 (last close 1.0)... candles above end at close 1.0 -> adjust expectation from the features themselves
        fl_ids = {f["id"] for f in flags}
        ev = {r["pool"]: r["rule"] for r in common.db().execute("SELECT pool, rule FROM evals")}
        self.assertEqual(len(ev), 6); self.assertEqual(fl_ids, {"POOL0", "POOL1"}); self.assertEqual(ev["POOL2"], "momentum_below_threshold")
        tiers = {r["mint"]: r["tier"] for r in common.db().execute("SELECT mint, tier FROM watch")}; self.assertEqual(tiers["MINT0"], "A"); self.assertEqual(tiers["MINT2"], "B")
        self.assertEqual(common.db().execute("SELECT COUNT(*) FROM watch").fetchone()[0], 6)          # flagged -> tier A, rest -> tier B
        # now make a flag deterministic through decide path using stored features
        for p in ("POOL0", "POOL1"): self.assertIn(p, ev)
    def test_flag_controls_outcomes_full(self):
        import collector, prepump_watch as pw
        cfg = common.load_config(); t = time.time() - 31 * 3600
        d = common.db()
        feats = lambda i, flagged: {"pool": f"P{i}", "mint": f"M{i}", "name": f"N{i}", "created_at": common.iso(t - 3600), "price60": 1.0, "liq": 9000.0, "ret60": .7 if flagged else .0, "decision": "A_ret60" if flagged else "momentum_below_threshold"}
        # one flagged coin + 8 non-flagged evals in the same window / bucket
        for i in range(9):
            f = feats(i, i == 0)
            common.ins("pools", {"pool": f"P{i}", "mint": f"M{i}", "name": f"N{i}", "dex": "x", "quote": "q", "created_ts": t - 3600, "discovered_ts": t, "status": "eligible", "hot": 0, "d0": "{}"})
            common.ins("snapshots", {"pool": f"P{i}", "stage": "S60", "ts": t, "age_min": 60, "price": 1.0, "liq": 9000.0})
            common.ins("evals", {"pool": f"P{i}", "mint": f"M{i}", "ts": t, "created_ts": t - 3600, "liq": 9000.0, "liq_bucket": pw.liq_bucket(9000.0), "flagged": 1 if i == 0 else 0, "rule": f["decision"], "features": json.dumps(f)})
            series = [1.0, 1.5, 2.2, 1.0, .9] if i == 0 else [1.0, 1.01, .99, .98, .97]
            add_prices(f"M{i}", t, series + [series[-1]] * 400, step=300)
        common.Ledger("prepump_watch").append("flag", "P0", {"mint": "M0", "rule": "A_ret60", "t0": common.iso(t), "t0_unix": t, "entry_price_paper": 1.0, "features": feats(0, True)}, ts=t)
        self.assertEqual(pw.draw_controls(cfg), 3); self.assertEqual(pw.draw_controls(cfg), 0)
        c1 = [r["data"]["mint"] for r in common.Ledger("prepump_watch").rows("control")]
        self.assertEqual(len(set(c1)), 3); self.assertNotIn("M0", c1)
        # deterministic seed: same inputs, same draw
        self.assertEqual(common.Ledger("prepump_watch").rows("controls_drawn")[0]["data"]["state"], "matched")
        self.assertEqual(pw.score_outcomes(cfg), 8)       # 1 flag + 3 controls, x 2 horizons
        out = {r["id"]: r["data"] for r in common.Ledger("prepump_watch").rows("outcome")}
        self.assertEqual(out["P0|6h"]["hit_2x"], 1); self.assertEqual(out["P0|24h"]["of"], "flag")
        self.assertTrue(all(v["hit_2x"] == 0 for k, v in out.items() if not k.startswith("P0|")))
        self.assertEqual(pw.score_outcomes(cfg), 0)
        self.assertTrue(common.Ledger("prepump_watch").verify()[0])
        import scorecard; s, p = scorecard.build("2026-01-01"); self.assertIn("Flagged 2x rate", s); self.assertIn("`M0`", s); self.assertTrue(p.exists())
        self.assertTrue((common.P.exports / "prepump_watch.csv").exists())

class TestHeliusBudget(Base):
    def test_counter_and_gating(self):
        import sources
        os.environ["HELIUS_API_KEY"] = "TESTKEY"; calls = []
        def fake(url, host, **k): calls.append((url, host)); return {"result": "ok"}
        orig = sources.http_json; sources.http_json = fake
        try:
            self.assertEqual(sources.rpc("getHealth", []), "ok"); self.assertEqual(calls[0][1], "hel"); self.assertEqual(sources.helius_credits()["day"], 1)
            ym, ymd = sources._ym(); common.meta_set(f"helius_credits_{ymd}", 22500)
            calls.clear(); sources.rpc("getHealth", [], prio="low"); self.assertEqual(calls[0][1], "rpc")      # low priority falls back to public RPC
            calls.clear(); sources.rpc("getHealth", [], prio="high"); self.assertEqual(calls[0][1], "hel")
            common.meta_set(f"helius_credits_{ym}", 900001); calls.clear(); sources.rpc("getHealth", []); self.assertEqual(calls[0][1], "rpc")  # monthly stop
        finally: sources.http_json = orig; os.environ.pop("HELIUS_API_KEY", None)

class TestBirdeyeBudget(Base):
    def test_cap_and_counter(self):
        import sources
        os.environ["BIRDEYE_API_KEY"] = "K"; calls = []
        def fake(url, host, headers=None, **k): calls.append(host); return {"data": {"holder": 123, "liquidity": 5000, "price": 1.0}}
        orig = sources.http_json; sources.http_json = fake
        try:
            r = sources.birdeye_overview("M"); self.assertEqual(r["holders"], 123); self.assertEqual(sources.birdeye_usage()["month_cu"], 30)
            ym, ymd = sources._ym(); common.meta_set(f"birdeye_cu_{ymd}", 1490)
            self.assertIsNone(sources.birdeye_overview("M")); self.assertEqual(len(calls), 1)      # daily cap blocks the call
        finally: sources.http_json = orig; os.environ.pop("BIRDEYE_API_KEY", None)

class TestCollectorPieces(Base):
    def test_watch_add_tiers_and_cap(self):
        import collector
        self.assertTrue(collector.watch_add("A1", "x", "B", 1.0)); self.assertFalse(collector.watch_add("A1", "y", "A", 9.9))
        w = common.db().execute("SELECT * FROM watch WHERE mint='A1'").fetchone(); self.assertEqual(w["tier"], "A"); self.assertEqual(w["first_price"], 1.0)   # first price never changes
    def test_sweep_missed(self):
        import collector; t = time.time()
        common.ins("pools", {"pool": "old", "mint": "m", "name": "n", "dex": "d", "quote": "q", "created_ts": t - 7200, "discovered_ts": t - 7000, "status": "new", "hot": 0, "d0": "{}"})
        self.assertEqual(collector.sweep_missed("S15"), 1); self.assertEqual(common.db().execute("SELECT status FROM pools").fetchone()[0], "unseen")
    def test_ingest_scan_forward_only(self):
        import ingest_existing as ie
        self.assertGreater(ie.system_start(), 0)
        self.assertEqual(ie.ingest_scans(), 0)     # all existing batches predate system_start: nothing back-filled


class TestPollLiqFill(Base):
    """Going forward, when DexScreener has a price but no liquidity (common on pump.fun), fill liq from GeckoTerminal. Do not rewrite older rows."""
    def _watch(self, mint="MINTX", pool="POOL1", tier="A"):
        t = time.time()
        common.db().execute("INSERT INTO watch(mint, symbol, pool, added_ts, source, tier, first_price, first_ts, active, until_ts, next_poll, note, created_ts) VALUES(?,?,?,?,?,?,?,?,1,?,?,?,?)",
                            (mint, "ABC", pool, t - 100, "late_party:x", tier, 1e-5, t - 100, t + 86400, 0, None, None))
    def test_dx_price_without_liq_filled_from_gt(self):
        import collector, sources
        self._watch()
        o = (sources.dx_tokens, sources.gt_pools_multi)
        sources.dx_tokens = lambda mints: {"MINTX": {"price": 1.2e-5, "liq": None, "vol_m5": 1, "vol_h1": 10, "buys_m5": 1, "sells_m5": 1, "pc_h1": 5, "pair": "POOL1", "symbol": "ABC"}}
        sources.gt_pools_multi = lambda addrs: {"POOL1": {"pool": "POOL1", "liq": 8420.5, "price": 1.2e-5}}
        try:
            n = collector.poll_watch(budget_s=10)
        finally:
            sources.dx_tokens, sources.gt_pools_multi = o
        self.assertEqual(n, 1)
        row = common.db().execute("SELECT price, liq, pair FROM prices WHERE mint=?", ("MINTX",)).fetchone()
        self.assertAlmostEqual(row["price"], 1.2e-5)
        self.assertAlmostEqual(row["liq"], 8420.5)
        self.assertEqual(row["pair"], "POOL1")
    def test_gone_pair_is_liq_zero_and_skips_gt(self):
        import collector, sources
        self._watch()
        calls = []
        o = (sources.dx_tokens, sources.gt_pools_multi)
        sources.dx_tokens = lambda mints: {}
        sources.gt_pools_multi = lambda addrs: calls.append(list(addrs)) or {}
        try:
            collector.poll_watch(budget_s=10)
        finally:
            sources.dx_tokens, sources.gt_pools_multi = o
        self.assertEqual(calls, [])
        row = common.db().execute("SELECT price, liq, pair FROM prices WHERE mint=?", ("MINTX",)).fetchone()
        self.assertIsNone(row["price"]); self.assertEqual(row["liq"], 0.0); self.assertEqual(row["pair"], "GONE")

if __name__ == "__main__": unittest.main(verbosity=2)
