import os, sys, json, tempfile, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE.parent))
os.environ["PREPUMP_ROOT"] = tempfile.mkdtemp(prefix="prepump_v12_")
import common, rugwarn, rugfilter, exitsim

T0 = 1_000_000.0; M = 60.0
def O(m, price, liq=20000.0, pair="PAIRAAAA"): return {"ts": T0 + m * M, "price": price, "liq": liq, "pair": pair}
CFG = rugwarn.rcfg()

class TestRugwarnLP(unittest.TestCase):
    def test_one_tick_drop_fires_and_is_early(self):
        obs = [O(0, 1.0, 20000), O(5, 1.0, 20000), O(10, 0.95, 16000), O(15, 0.2, 100)]
        got = [(i, rugwarn.detect_lp(obs, i, CFG)) for i in range(len(obs))]
        self.assertEqual(got[2][1][0][0], "lp_drop_15")                          # -20% liquidity at i=2 -> fires BEFORE the pool is drained
        self.assertFalse(got[2][1][0][1]["already_drained_at_warning"])
        self.assertEqual([x[0] for x in got[2][1]], ["lp_drop_15", "lp_removal_excess"])   # liquidity fell 20 pts, price only 5 -> excess
    def test_small_drop_and_low_ref_do_not_fire(self):
        self.assertEqual(rugwarn.detect_lp([O(0, 1, 20000), O(5, 1, 17500)], 1, CFG), [])      # -12.5%
        self.assertEqual(rugwarn.detect_lp([O(0, 1, 2000), O(5, 1, 500)], 1, CFG), [])         # ref < $3k
    def test_pure_price_selloff_is_not_excess(self):
        obs = [O(0, 1.0, 20000), O(5, 0.5, 14000)]                                   # price -50%, liquidity -30% (AMM-like) -> drop but NOT excess
        sigs = [s for s, _ in rugwarn.detect_lp(obs, 1, CFG)]; self.assertEqual(sigs, ["lp_drop_15"])
    def test_gone_is_after_the_fact(self):
        obs = [O(0, 1.0, 20000), {"ts": T0 + 300, "price": None, "liq": 0.0, "pair": "GONE"}]
        r = rugwarn.detect_lp(obs, 1, CFG); self.assertTrue(r[0][1]["already_drained_at_warning"])
    def test_other_pair_not_compared(self):
        obs = [O(0, 1, 20000, "AAAAAAAA"), O(5, 1, 3000, "BBBBBBBB")]; self.assertEqual(rugwarn.detect_lp(obs, 1, CFG), [])

class TestHolders(unittest.TestCase):
    def rows(self, bal2, amt2, ex2):
        top = lambda a, pct: [{"owner": "W1", "acct": "a1", "pct": pct, "amt": a, "pool": 0}, {"owner": "POOL", "acct": "p", "pct": 40, "amt": 4e8, "pool": 1}]
        return [{"ts": T0, "holders": 100, "top10_ex_pool": 10.0, "creator": "CR", "creator_bal": 100.0, "toph": top(5e7, 5.0)},
                {"ts": T0 + 1800, "holders": 100, "top10_ex_pool": ex2, "creator": "CR", "creator_bal": bal2, "toph": top(amt2, 5.0 * amt2 / 5e7)}]
    def test_dev_sell(self):
        self.assertEqual([s for s, _ in rugwarn.detect_holders(self.rows(70.0, 5e7, 10.0), 1, CFG)], ["dev_sell_rc"])
        self.assertEqual(rugwarn.detect_holders(self.rows(80.0, 5e7, 10.0), 1, CFG), [])      # -20% < 25%
    def test_topholder_dump(self):
        self.assertEqual([s for s, _ in rugwarn.detect_holders(self.rows(100.0, 2e7, 8.0), 1, CFG)], ["topholder_dump_rc"])   # wallet -60%
        self.assertEqual(rugwarn.detect_holders(self.rows(100.0, 3e7, 8.5), 1, CFG), [])      # wallet -40%, aggregate -15%
    def test_rpc_thresholds(self):
        self.assertEqual(rugwarn.detect_rpc_balance("creator", 70, 100, CFG), "dev_sell_rpc")
        self.assertIsNone(rugwarn.detect_rpc_balance("creator", 80, 100, CFG))
        self.assertEqual(rugwarn.detect_rpc_balance("top2", 40, 100, CFG), "topholder_dump_rpc")
        self.assertIsNone(rugwarn.detect_rpc_balance("top2", 60, 100, CFG))

class TestOutcomes(unittest.TestCase):
    def w(self, px=1.0): return {"t_warn_unix": T0, "price_at_warning": px, "signal": "lp_drop_15", "mint": "M", "source": "backfill", "already_drained_at_warning": False}
    def test_drain_and_lead(self):
        obs = [O(0, 1.0), O(10, 0.8), O(40, 0.1, 50.0)] + [O(60 * k, 0.1, 50.0) for k in range(2, 3)]
        o = rugwarn.outcome_for(self.w(), obs, 2, CFG, as_of=T0 + 3 * 3600)
        self.assertTrue(o["drained"]); self.assertEqual(o["drain_min_after"], 40.0); self.assertTrue(o["rug_event"]); self.assertEqual(o["min_x_vs_warning_price"], 0.0)
    def test_false_alarm_needs_coverage(self):
        obs = [O(0, 1.0), O(30, 1.1), O(60, 1.0)]
        self.assertIsNone(rugwarn.outcome_for(self.w(), obs, 2, CFG, as_of=T0 + 2 * 3600 + 10))           # no obs near the 2h mark yet, still inside tolerance
        self.assertEqual(rugwarn.outcome_for(self.w(), obs, 2, CFG, as_of=T0 + 4 * 3600)["status"], "incomplete_coverage")
        obs += [O(115, 1.2)]
        o = rugwarn.outcome_for(self.w(), obs, 2, CFG, as_of=T0 + 3 * 3600); self.assertFalse(o["rug_event"]); self.assertEqual(o["status"], "complete")
    def test_window_open_waits(self):
        self.assertIsNone(rugwarn.outcome_for(self.w(), [O(0, 1.0), O(10, 0.1, 10.0)], 2, CFG, as_of=T0 + 3600))

class TestBaseRateMissingPrice(unittest.TestCase):
    """scorecard section 11 crashed on price=None in base_rate ('<=' NoneType vs float). Missing prices must be skipped, never invented."""
    def test_val_returns_none_for_live_pool_with_no_price(self):
        self.assertIsNone(rugwarn.val({"pair": "PAIRAAAA", "price": None, "liq": 20000.0}))
        self.assertEqual(rugwarn.val({"pair": "GONE", "price": None, "liq": 0.0}), 0.0)
        self.assertFalse(rugwarn.is_rug_event({"pair": "PAIRAAAA", "price": None, "liq": 20000.0}, 1000, 0.5, 1.0))
    def test_base_rate_skips_none_price_and_does_not_crash(self):
        # Start with a priced live pool; the window has a missing-price poll then a still-alive priced poll covering 2h.
        # Must not TypeError, and must not invent a dump from the None price.
        obs = [
            {"ts": T0, "price": 1.0, "liq": 20000.0, "pair": "PAIRAAAA"},
            {"ts": T0 + 30 * M, "price": None, "liq": 18000.0, "pair": "PAIRAAAA"},
            {"ts": T0 + 120 * M, "price": 0.9, "liq": 18000.0, "pair": "PAIRAAAA"},
        ]
        r = rugwarn.base_rate(CFG, 2, {"MINT_NONE": obs}, as_of=T0 + 4 * 3600)
        self.assertEqual(r["n_obs"], 1)
        self.assertEqual(r["k_obs"], 0)
        self.assertEqual(r["rate"], 0.0)
    def test_base_rate_none_only_window_is_incomplete_not_invented(self):
        # Window polls have no price and the pool is not dead: not an event and not complete coverage.
        obs = [
            {"ts": T0, "price": 1.0, "liq": 20000.0, "pair": "PAIRAAAA"},
            {"ts": T0 + 30 * M, "price": None, "liq": 18000.0, "pair": "PAIRAAAA"},
            {"ts": T0 + 120 * M, "price": None, "liq": 18000.0, "pair": "PAIRAAAA"},
        ]
        r = rugwarn.base_rate(CFG, 2, {"MINT_NONE": obs}, as_of=T0 + 4 * 3600)
        self.assertEqual(r["n_obs"], 0)
        self.assertIsNone(r["rate"])
    def test_outcome_for_none_price_at_horizon_does_not_crash(self):
        w = {"t_warn_unix": T0, "price_at_warning": 1.0, "signal": "lp_drop_15", "mint": "M", "source": "backfill", "already_drained_at_warning": False}
        obs = [O(0, 1.0), O(30, 1.0), O(115, 1.1), {"ts": T0 + 120 * M, "price": None, "liq": 15000.0, "pair": "PAIRAAAA"}]
        o = rugwarn.outcome_for(w, obs, 2, CFG, as_of=T0 + 3 * 3600)
        self.assertEqual(o["status"], "complete")
        self.assertFalse(o["rug_event"])
        self.assertIsNone(o["x_at_horizon"])

class TestLedgerAndEmit(unittest.TestCase):
    def setUp(self):
        common.close_db(); common.set_root(tempfile.mkdtemp(prefix="prepump_v12_emit_"))
    def test_emit_is_first_only_and_chained(self):
        led = rugwarn.LED(); obs = [O(0, 1.0, 20000), O(5, 0.9, 10000)]
        r1 = rugwarn.emit("MINT1", "lp_drop_15", T0 + 300, {"x": 1}, obs, "backfill", CFG, led); r2 = rugwarn.emit("MINT1", "lp_drop_15", T0 + 900, {"x": 2}, obs, "backfill", CFG, led)
        self.assertIsNotNone(r1); self.assertIsNone(r2); ok, n, *_ = led.verify(); self.assertTrue(ok); self.assertEqual(n, 1)

class TestRugfilter(unittest.TestCase):
    def test_creator_pct(self):
        enr = {"toph": json.dumps([{"owner": "C", "pct": 3.2}] + [{"owner": f"x{i}", "pct": 2} for i in range(19)]), "creator": "C", "creator_bal": 5.0}
        self.assertEqual(rugfilter.creator_pct(enr), (3.2, "exact"))
        enr2 = {"toph": json.dumps([{"owner": f"x{i}", "pct": 2 + i * 0.1} for i in range(20)]), "creator": "C", "creator_bal": 5.0}
        self.assertEqual(rugfilter.creator_pct(enr2)[1], "upper_bound")
        self.assertEqual(rugfilter.creator_pct({"toph": "[]", "creator": "C", "creator_bal": 0.0}), (0.0, "zero"))
        self.assertEqual(rugfilter.creator_pct({"toph": "[]", "creator": "C", "creator_bal": 5.0})[1], "unknown")
    def test_variants(self):
        c = rugfilter.fcfg()
        self.assertTrue(rugfilter.classify_pass(True, True, True, 5.0, c)["rf1_strict"]); self.assertTrue(rugfilter.classify_pass(True, True, True, 5.0, c)["rf1_insider"])
        v = rugfilter.classify_pass(True, True, None, None, c); self.assertFalse(v["rf1_strict"]); self.assertTrue(v["rf1_lenient"]); self.assertIsNone(v["rf1_insider"])
        self.assertFalse(rugfilter.classify_pass(False, True, True, None, c)["rf1_lenient"]); self.assertFalse(rugfilter.classify_pass(True, True, False, None, c)["rf1_lenient"])

class TestNewExitRules(unittest.TestCase):
    def setUp(self):
        self.cfg = json.loads(json.dumps(exitsim.xcfg())); self.d = common.load_config()["dump"]; self.rules = {r["name"]: r for r in self.cfg["rules"]}
    def run_rule(self, name, hist, as_of=T0 + 30 * 3600): return exitsim.sim_rule(self.rules[name], 1.0, T0, hist, as_of, self.cfg, self.d)
    def test_30m_and_1h(self):
        h = [O(5, 1.0), O(31, 0.9), O(62, 0.8), O(130, 0.5)]
        self.assertEqual(self.run_rule("T30m_time_exit", h)["legs"][0]["px"], 0.9); self.assertEqual(self.run_rule("T1h_time_exit", h)["legs"][0]["px"], 0.8)
        self.assertEqual(self.run_rule("T30m_time_exit", [O(5, 1.0), O(60, 0.9)])["status"], "no_data")        # first obs after 30m is 30 min too late (tolerance 15)
    def test_sell_all_at_2x(self):
        h = [O(5, 1.2), O(10, 2.1), O(15, 2.2), O(20, 3.0)] + [O(60 * k, 1.0) for k in range(1, 26)]
        r = self.run_rule("X2_sell_all_at_2x", h); self.assertEqual(len(r["legs"]), 1); self.assertEqual(r["legs"][0]["reason"], "take_2x_all"); self.assertEqual(r["legs"][0]["px"], 2.2); self.assertEqual(r["legs"][0]["frac"], 1.0)
        h2 = [O(5, 1.2), O(10, 2.1), O(15, 1.0)] + [O(60 * k, 1.0) for k in range(1, 26)]                         # single spike does not confirm
        self.assertEqual(self.run_rule("X2_sell_all_at_2x", h2)["legs"][0]["reason"], "hold_24h")
    def test_inactive_rule_keeps_identity(self):
        t12 = self.rules["T12h_time_exit"]; self.assertFalse(t12.get("active", True))
        self.assertEqual(exitsim.spec_hash(t12), exitsim.spec_hash({k: v for k, v in t12.items() if k != "active"}))
        self.assertNotIn("T12h_time_exit", [r["name"] for r in exitsim.active_rules(self.cfg)])
    def test_frozen_hashes_match(self):
        fz = json.loads((HERE.parent / "frozen_hashes.json").read_text())
        for k, v in fz["exitsim_rule_spec_hashes"].items(): self.assertEqual(exitsim.spec_hash(self.rules[k]), v, k)

if __name__ == "__main__": unittest.main()
