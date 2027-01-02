import os, sys, json, tempfile, unittest, time
from pathlib import Path
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE.parent))
import common

def O(ts, price, liq=20000.0, pair="PAIRAAAA"): return {"ts": float(ts), "price": price, "liq": liq, "pair": pair, "vol_m5": 1.0, "buys_m5": 1, "sells_m5": 1}
T0 = 1_000_000.0; M = 60.0
def mk(points, **kw):  # points: [(minutes, price[, liq])]
    return [O(T0 + m * M, p, *(rest)) for m, p, *rest in points]

class TestSim(unittest.TestCase):
    def setUp(self):
        import exitsim; self.x = exitsim; self.cfg = json.loads(json.dumps(exitsim.xcfg())); self.d = common.load_config()["dump"]
        self.rules = {r["name"]: r for r in self.cfg["rules"]}
    def run_rule(self, name, hist, as_of=None, entry=1.0):
        return self.x.sim_rule(self.rules[name], entry, T0, hist, as_of if as_of is not None else T0 + 30 * 3600, self.cfg, self.d)
    def test_haircut_math(self):
        legs = [{"frac": 1.0, "px": 2.0}]
        self.assertAlmostEqual(self.x.net_ret(legs, 1.0, 0.03), 2 * 0.97 / 1.03 - 1, places=9)
        self.assertAlmostEqual(self.x.net_ret([{"frac": 0.5, "px": 2.0}, {"frac": 0.5, "px": 0.0}], 1.0, 0.0), 0.0)
    def test_hard_stop_fills_at_observed_gap_price(self):
        h = mk([(5, 0.95), (10, 0.85), (15, 0.4), (20, 0.2)] + [(60 * k, 0.2) for k in range(1, 26)])
        r = self.run_rule("HS30_hold24", h)
        self.assertEqual(r["status"], "closed"); self.assertEqual(r["legs"][0]["reason"], "hard_stop"); self.assertEqual(r["legs"][0]["px"], 0.4)
    def test_hold24_when_no_stop(self):
        h = mk([(5, 1.1), (60, 1.2), (24 * 60 + 5, 1.5)])
        r = self.run_rule("HS30_hold24", h); self.assertEqual(r["legs"][0]["reason"], "hold_24h"); self.assertEqual(r["legs"][0]["px"], 1.5)
        self.assertEqual(self.run_rule("HS30_hold24", [o for o in h if o["ts"] <= T0 + 3600], as_of=T0 + 3600)["status"], "open")
    def test_time_stops_and_missing_data(self):
        h = mk([(30, 1.0), (121, 0.9), (300, 0.8)])
        self.assertEqual(self.run_rule("T2h_time_exit", h)["legs"][0]["px"], 0.9)
        h2 = mk([(30, 1.0), (240, 0.5)])      # first obs after 2h is 4h -> too late
        self.assertEqual(self.run_rule("T2h_time_exit", h2)["status"], "no_data")
        self.assertEqual(self.run_rule("T5h_time_exit", mk([(30, 1.0)]), as_of=T0 + 3600)["status"], "open")
    def test_half_trail(self):
        h = mk([(5, 1.2), (10, 2.1), (15, 2.2), (20, 3.0), (25, 2.5), (30, 2.0), (35, 1.0)] + [(60 * k, 1.0) for k in range(1, 26)])
        r = self.run_rule("R1_half2x_trail30", h)
        self.assertEqual([l["reason"] for l in r["legs"]], ["take_2x", "trail_stop"])      # 2x confirmed on 2nd poll (2.2), trail at 2.0 <= 0.7*3.0
        self.assertEqual(r["legs"][0]["px"], 2.2); self.assertEqual(r["legs"][1]["px"], 2.0); self.assertAlmostEqual(sum(l["frac"] for l in r["legs"]), 1.0)
    def test_single_spike_does_not_confirm_2x(self):
        h = mk([(5, 2.5), (10, 1.0), (60, 1.0)] + [(60 * k, 1.0) for k in range(2, 26)])
        r = self.run_rule("R1_half2x_trail30", h); self.assertEqual(r["legs"][0]["reason"], "hold_24h")
    def test_half_trail_stop_variant(self):
        h = mk([(5, 0.9), (10, 0.65), (15, 3.0)] + [(60 * k, 3.0) for k in range(1, 26)])
        r = self.run_rule("R1S_half2x_trail30_stop30", h); self.assertEqual(r["legs"][0]["reason"], "hard_stop"); self.assertEqual(r["legs"][0]["px"], 0.65)
        self.assertEqual(self.run_rule("R1_half2x_trail30", h)["legs"][-1]["reason"], "hold_24h")   # no stop in plain R1
    def test_dead_pool_zero_and_last_good(self):
        h = mk([(5, 1.1, 20000.0), (10, 1.2, 15000.0), (15, 1.2, 0.0)] + [(60 * k, 1.2, 0.0) for k in range(1, 26)])
        r = self.run_rule("T2h_time_exit", h); self.assertEqual(r["legs"][0]["px"], 0.0); self.assertEqual(r["legs"][0]["px_alt"], 1.2)
        self.assertEqual(self.run_rule("HS30_hold24", h)["legs"][0]["reason"], "pair_gone_or_dead_pool")
    def test_gone_pair(self):
        h = mk([(5, 1.0), (10, 1.0)]) + [O(T0 + (15 + 60 * k) * M, None, 0.0, "GONE") for k in range(0, 26)]
        r = self.run_rule("B24_hold24", h); self.assertEqual(r["legs"][0]["px"], 0.0)
    def test_liq_trigger_replay_matches_thresholds(self):
        base = [(5, 1.0, 20000.0), (15, 1.0, 20000.0), (30, 1.0, 18000.0), (45, 1.0, 15000.0), (50, 0.95, 11000.0)]   # 45% below the 1h max 20000 -> drop trigger
        r = self.run_rule("LQ_liqdrop_stop30", mk(base + [(60 * k, 1.0, 11000.0) for k in range(2, 26)]))
        self.assertEqual(r["legs"][0]["reason"], "liquidity_drop"); self.assertEqual(r["legs"][0]["px"], 0.95)
        mild = [(5, 1.0, 20000.0), (15, 1.0, 20000.0), (30, 1.0, 18000.0), (45, 1.0, 13000.0)]    # 35% < 40% -> no trigger
        self.assertEqual(self.run_rule("LQ_liqdrop_stop30", mk(mild + [(60 * k, 1.0, 13000.0) for k in range(2, 26)]))["legs"][0]["reason"], "hold_24h")
    def test_not_applicable_without_liquidity_series(self):
        h = [{"ts": T0 + 900 * k, "price": 1.0, "liq": None, "pair": "gt", "vol_m5": None, "buys_m5": None, "sells_m5": None} for k in range(1, 120)]
        self.assertEqual(self.run_rule("LQ_liqdrop_stop30", h)["status"], "not_applicable")
    def test_candle_only_path_confirms_2x_without_liquidity(self):
        h = [{"ts": T0 + 900 * k, "price": p, "liq": None, "pair": "gt", "vol_m5": None, "buys_m5": None, "sells_m5": None}
             for k, p in enumerate([1.0, 1.0, 2.1, 2.2, 3.0, 1.9, 1.0] + [1.0] * 100, start=0)]
        r = self.x.sim_rule(self.rules["R1_half2x_trail30"], 1.0, T0 - 900, h, T0 + 100 * 900, self.cfg, self.d)
        self.assertEqual(r["legs"][0]["reason"], "take_2x")
    def test_prefix_invariance_causality(self):
        full = mk([(5, 0.9), (10, 1.5), (20, 2.2), (25, 2.3), (30, 3.1), (40, 2.0), (50, 1.0)] + [(60 * k, 1.0) for k in range(1, 26)])
        for name in ("R1_half2x_trail30", "R1S_half2x_trail30_stop30", "HS30_hold24", "LQ_liqdrop_stop30", "T2h_time_exit"):
            r_full = self.run_rule(name, full)
            cut = [o for o in full if o["ts"] <= T0 + 50 * M]
            r_cut = self.run_rule(name, cut, as_of=T0 + 50 * M)
            if r_cut["status"] == "closed": self.assertEqual(r_cut["legs"], r_full["legs"], name)
    def test_metrics(self):
        h = mk([(5, 0.9), (10, 0.8), (20, 2.1), (25, 2.2), (30, 1.5), (60, 1.0)])
        m = self.x.path_metrics(1.0, T0, h, self.cfg)
        self.assertEqual(m["peak_x"], 2.2); self.assertEqual(m["time_to_peak_min"], 25.0); self.assertEqual(m["time_to_2x_min"], 20.0); self.assertEqual(m["time_to_2x_confirmed_min"], 25.0)
        self.assertAlmostEqual(m["max_drawdown_before_peak"], -0.2, places=3); self.assertEqual(m["min_x_before_peak"], 0.8)

class TestIntegration(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); common.close_db(); common.set_root(self.tmp.name)
        import exitsim; self.x = exitsim
    def tearDown(self): common.close_db(); self.tmp.cleanup()
    def seed(self, n=3, base=None):
        d = common.db(); self.x.edb(); base = base or (float(int(time.time())) - 30 * 3600)   # integral seconds: path rows are stored rounded to 0.01 s, so exact-boundary synthetic polls must not carry fractions
        for i in range(n):
            pool, mint = f"POOL{i}xxxxxxxx", f"MINT{i}xxxxxxxx"; t0 = base + i * 60
            f = {"pool": pool, "mint": mint, "name": f"C{i}", "price60": 1.0, "liq": 20000.0, "fdv": 50000.0, "holders": 300, "snap_age_min": 60.5, "up_frac": 0.8 if i % 2 == 0 else 0.3, "n_candles": 4, "ret60": 0.6,
                 "created_at": common.iso(t0 - 3600), "dex": "pumpswap"}
            d.execute("INSERT INTO evals(pool,mint,ts,created_ts,liq,liq_bucket,flagged,rule,features) VALUES(?,?,?,?,?,?,?,?,?)", (pool, mint, t0, t0 - 3600, 20000, 1, 1 if i == 0 else 0, "A+B" if i == 0 else "momentum_below_threshold", json.dumps(f)))
            for k in range(1, 330):                      # 5-min polls for 27h
                p = 1.0 + 0.5 * (k % 7 == 0) - (0.9 if (i == 1 and k > 40) else 0)
                d.execute("INSERT OR IGNORE INTO prices(mint,ts,price,liq,pair) VALUES(?,?,?,?,?)", (mint, t0 + k * 300, p, 20000.0, "PAIRAAAAAA"))
    def test_tick_idempotent_and_chain_ok(self):
        self.seed(); n = self.x.tick(force=True)
        self.assertGreaterEqual(n, 2)                    # flag + signal (+ maybe random); i=1 is non-signal unless random drawn
        st = self.x.status_line(); self.assertTrue(st["raw_ledger"][0] and st["results_ledger"][0])
        n_raw = st["raw_ledger"][1]; n_res = st["results_ledger"][1]
        self.x.tick(force=True); st2 = self.x.status_line()
        self.assertEqual((n_raw, n_res), (st2["raw_ledger"][1], st2["results_ledger"][1]))      # nothing duplicated
        res = [r["data"] for r in self.x.RES().rows("result") if r["data"]["pool"] == "POOL0xxxxxxxx"]
        self.assertEqual(len(res), len(self.x.active_rules(self.x.xcfg()))); self.assertTrue(all(r["status"] == "closed" for r in res))
        self.assertTrue(any(r["rule"] == "B24_hold24" and r["net_ret"] is not None for r in res))
        chunks = [r for r in self.x.RAW().rows("path_chunk") if r["data"]["pool"] == "POOL0xxxxxxxx"]; self.assertTrue(chunks)
        self.assertTrue(self.x.RES().rows("metrics"))
    def test_rerun_new_rule_without_recollecting(self):
        self.seed(); self.x.tick(force=True); before = len(self.x.RES().rows("result"))
        rules = json.loads(json.dumps(self.x.xcfg()["rules"])) + [{"name": "T1h_time_exit", "kind": "time", "hours": 1}]
        p = Path(self.tmp.name) / "rules.json"; p.write_text(json.dumps(rules))
        n = self.x.rerun(str(p)); self.assertGreater(n, 0); self.assertEqual(len(self.x.RES().rows("result")), before + n)
        self.assertEqual(self.x.rerun(str(p)), 0)       # idempotent
        self.assertTrue(self.x.RES().verify()[0])
    def test_replay_from_raw_ledger_equals_live_results(self):
        self.seed(); self.x.tick(force=True)
        live = {r["id"]: r["data"]["net_ret"] for r in self.x.RES().rows("result") if r["data"]["status"] == "closed"}
        live = {k.rsplit("|", 1)[0]: v for k, v in live.items()}
        coins = self.x.load_raw(); cfg = self.x.xcfg(); dcfg = common.load_config()["dump"]
        for pool, c in coins.items():
            e = c["entry"]
            for spec in cfg["rules"]:
                k = f"{pool}|{self.x.rule_key(spec)}"
                if k in live:
                    r = self.x.sim_rule(spec, e["entry_price_gross"], e["t0_unix"], c["obs"], time.time(), cfg, dcfg)
                    legs = r["legs"]; self.assertAlmostEqual(self.x.net_ret(legs, e["entry_price_gross"], cfg["haircut_each_way"]), live[k], places=4, msg=k)
    def test_exports_and_scorecard(self):
        self.seed(); self.x.tick(force=True); self.x.export_csv(); s, p = self.x.write_scorecard()
        for fn in ("exitsim_trades.csv", "exitsim_rule_results.csv", "exitsim_paths.csv"): self.assertTrue((common.P.exports / fn).exists())
        self.assertIn("insufficient data", s)
    def test_random_draw_is_deterministic_and_outcome_blind(self):
        a = [self.x.random_draw(f"P{i}")[0] for i in range(400)]; b = [self.x.random_draw(f"P{i}")[0] for i in range(400)]
        self.assertEqual(a, b); self.assertTrue(60 < sum(a) < 140)       # ~25%

class TestGlitchExclusion(unittest.TestCase):
    """Reporting-only >+900% guard: averages drop glitch trades; inputs are not mutated."""
    def setUp(self):
        import exitsim; self.x = exitsim; self.cfg = json.loads(json.dumps(exitsim.xcfg()))
    def _row(self, net, gross=None, entry=1.0, px=None):
        if px is None:
            px = entry * ((gross + 1) if gross is not None else (net + 1))
        if gross is None:
            gross = px / entry - 1
        return {"status": "closed", "net_ret": net, "gross_ret": gross, "entry_price_gross": entry,
                "legs": [{"frac": 1.0, "px": px, "px_alt": px, "reason": "time_stop_24h"}],
                "net_ret_lastgood": net, "pool": "TESTPOOL", "rule": "B24_hold24", "source": "forward"}
    def test_threshold_is_exclusive_over_900pct(self):
        self.assertFalse(self.x.is_outlier_row(self._row(9.0, 9.0, px=10.0)))   # exactly +900% stays in
        self.assertTrue(self.x.is_outlier_row(self._row(9.0001, 9.5, px=10.5)))
        self.assertTrue(self.x.is_outlier_row(self._row(8.65, 9.25, px=10.25)))  # gross over +900%
        self.assertFalse(self.x.is_outlier_row(self._row(-1.0, -1.0, px=0.0)))
    def test_stats_exclude_glitch_and_leave_input_untouched(self):
        keep = self._row(0.20, 0.27, px=1.27); keep["pool"] = "KEEP"
        glitch = self._row(1900.0, 2000.0, px=2001.0); glitch["pool"] = "GLITCH"
        rows = [keep, glitch]
        st = self.x._stats(rows, self.cfg)
        self.assertEqual(st["n"], 1)
        self.assertAlmostEqual(st["avg"], 0.20)
        self.assertEqual(st["n_glitch"], 1)
        self.assertEqual(len(rows), 2)          # raw list not mutated
        self.assertEqual(rows[1]["net_ret"], 1900.0)
    def test_glitch_list_heading(self):
        glitch = self._row(20.0, 22.0, px=23.0)
        md = self.x.glitch_exclusion_md([glitch], ent={"TESTPOOL": {"cohorts": ["flag"]}}, active_names={"B24_hold24"})
        self.assertIn("Excluded as likely price glitch (>+900%)", md)
        self.assertIn("TESTPOOL", md)
        self.assertIn("B24_hold24", md)

if __name__ == "__main__": unittest.main()
