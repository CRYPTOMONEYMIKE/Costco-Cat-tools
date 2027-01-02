import os, sys, json, tempfile, unittest, hashlib
from pathlib import Path
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE.parent))
os.environ["PREPUMP_ROOT"] = tempfile.mkdtemp(prefix="prepump_exitv1_")
import common, exit_v1 as ev

T0 = 1_800_000_000.0
M = 60.0

def O(m, price, liq=20000.0, pair="PAIRAAAA"):
    return {"ts": T0 + m * M, "price": price, "liq": liq, "pair": pair}

CFG = ev.ecfg()

class TestAgeAndSource(unittest.TestCase):
    def test_buckets(self):
        self.assertEqual(ev.age_bucket(0, CFG), "<5")
        self.assertEqual(ev.age_bucket(4.99, CFG), "<5")
        self.assertEqual(ev.age_bucket(5, CFG), "5-15")
        self.assertEqual(ev.age_bucket(14.9, CFG), "5-15")
        self.assertEqual(ev.age_bucket(15, CFG), "15-60")
        self.assertEqual(ev.age_bucket(59.9, CFG), "15-60")
        self.assertEqual(ev.age_bucket(60, CFG), "60+")
        self.assertEqual(ev.age_bucket(80, CFG), "60+")
        self.assertEqual(ev.age_bucket(200, CFG), "60+")
        self.assertEqual(ev.age_bucket(None, CFG), "unknown")
    def test_age_and_delay(self):
        self.assertEqual(ev.age_at_flag_min(T0 + 60 * M, T0), 60.0)
        self.assertEqual(ev.age_at_flag_min(T0 + 90 * M, T0), 90.0)
        self.assertIsNone(ev.age_at_flag_min(T0, None))
    def test_fresh_cutoff_is_preregistered_80(self):
        self.assertEqual(CFG["fresh_only_hypothesis"]["cutoff_age_min"], 80)
        self.assertEqual(CFG["fresh_only_hypothesis"]["registered_at"], "2026-11-10T20:05:00-07:00")
        self.assertTrue(ev.is_fresh(80, CFG)); self.assertTrue(ev.is_fresh(60, CFG))
        self.assertFalse(ev.is_fresh(80.01, CFG)); self.assertIsNone(ev.is_fresh(None, CFG))
    def test_source_split(self):
        reg = ev.registered_ts(CFG)
        self.assertEqual(ev.source_for(reg - 1, CFG), "backfill_system")
        self.assertEqual(ev.source_for(reg, CFG), "backfill_system")
        self.assertEqual(ev.source_for(reg + 1, CFG), "forward")

class TestSimV1(unittest.TestCase):
    def sim(self, hist, h=6, as_of=None, entry=1.0):
        return ev.sim_v1(entry, T0, hist, h, as_of if as_of is not None else T0 + 8 * 3600, CFG)
    def test_hit_tp30(self):
        r = self.sim([O(5, 1.1), O(10, 1.3), O(20, 0.5)] + [O(60 * k, 0.5, 20000) for k in range(1, 8)])
        self.assertEqual(r["outcome"], "hit_tp30"); self.assertEqual(r["status"], "closed")
        self.assertEqual(r["legs"][0]["px"], 1.3); self.assertEqual(r["time_to_outcome_min"], 10.0)
        self.assertAlmostEqual(r["gross_ret"], 0.3, places=5)
    def test_stop_before_tp(self):
        r = self.sim([O(5, 0.9), O(10, 0.69), O(15, 2.0)])
        self.assertEqual(r["outcome"], "stopped_-30"); self.assertEqual(r["legs"][0]["px"], 0.69)
    def test_same_poll_stop_first(self):
        # a single poll cannot be both 0.7 and 1.3; model a gap-through by a poll at 0.5 after a 1.0,
        # and a synthetic: if we only have a down print, stop wins. Also check dead beats both.
        r = self.sim([O(5, 0.5)])
        self.assertEqual(r["outcome"], "stopped_-30")
    def test_dead_beats_price(self):
        r = self.sim([O(5, 1.5, 50.0)])  # liq under $1k, even if price is +50%
        self.assertEqual(r["outcome"], "dead"); self.assertEqual(r["legs"][0]["px"], 0.0)
        self.assertAlmostEqual(r["gross_ret"], -1.0, places=5)
        self.assertAlmostEqual(r["net_ret"], -1.0, places=5)
    def test_gone(self):
        r = self.sim([O(5, 1.1), {"ts": T0 + 10 * M, "price": None, "liq": 0.0, "pair": "GONE"}])
        self.assertEqual(r["outcome"], "dead")
    def test_open_at_horizon(self):
        hist = [O(30, 1.05), O(60, 1.10), O(120, 1.00), O(360, 1.02)]
        r = self.sim(hist, h=6, as_of=T0 + 6 * 3600 + 900)
        self.assertEqual(r["outcome"], "open"); self.assertEqual(r["status"], "open")
        self.assertIsNone(r["time_to_outcome_min"]); self.assertAlmostEqual(r["gross_ret"], 0.02, places=5)
    def test_waits_if_window_not_due_and_not_closed(self):
        self.assertIsNone(self.sim([O(10, 1.05)], h=6, as_of=T0 + 3600))
    def test_closed_can_score_before_horizon(self):
        r = self.sim([O(10, 1.4)], h=6, as_of=T0 + 15 * M)
        self.assertEqual(r["outcome"], "hit_tp30")
    def test_haircut_math(self):
        r = self.sim([O(10, 1.3)])
        # 1.3 * 0.97 / 1.03 - 1
        self.assertAlmostEqual(r["net_ret"], 1.3 * 0.97 / 1.03 - 1, places=5)

class TestSimV1b(unittest.TestCase):
    def sim(self, hist, h=6, as_of=None, entry=1.0):
        return ev.sim_v1b(entry, T0, hist, h, as_of if as_of is not None else T0 + 8 * 3600, CFG)
    def test_both_targets_same_poll(self):
        r = self.sim([O(10, 1.35)] + [O(60 * k, 1.0) for k in range(1, 8)])
        self.assertEqual(r["outcome"], "hit_tp20_and_tp30")
        self.assertAlmostEqual(sum(l["frac"] for l in r["legs"]), 1.0)
        self.assertTrue(all(l["px"] == 1.35 for l in r["legs"]))
        self.assertAlmostEqual(r["gross_ret"], 0.35, places=5)
    def test_partial_then_tp30(self):
        r = self.sim([O(10, 1.21), O(20, 1.32)] + [O(60 * k, 1.0) for k in range(1, 8)])
        self.assertEqual(r["outcome"], "hit_tp20_and_tp30")
        self.assertEqual(r["legs"][0]["px"], 1.21); self.assertEqual(r["legs"][1]["px"], 1.32)
        self.assertAlmostEqual(r["gross_ret"], 0.5 * 1.21 + 0.5 * 1.32 - 1, places=5)
    def test_partial_then_stop(self):
        r = self.sim([O(10, 1.21), O(20, 0.60)])
        self.assertEqual(r["outcome"], "hit_tp20_then_stopped_-30")
        self.assertAlmostEqual(r["gross_ret"], 0.5 * 1.21 + 0.5 * 0.60 - 1, places=5)
    def test_partial_then_dead(self):
        r = self.sim([O(10, 1.21), O(20, 1.10, 10.0)])
        self.assertEqual(r["outcome"], "hit_tp20_then_dead")
        self.assertAlmostEqual(r["gross_ret"], 0.5 * 1.21 + 0.5 * 0.0 - 1, places=5)
    def test_stop_before_any_sale(self):
        r = self.sim([O(5, 0.65)])
        self.assertEqual(r["outcome"], "stopped_-30")
        self.assertAlmostEqual(sum(l["frac"] for l in r["legs"]), 1.0)
    def test_partial_still_open_at_horizon(self):
        r = self.sim([O(10, 1.21), O(360, 1.10)], h=6, as_of=T0 + 6 * 3600 + 900)
        self.assertEqual(r["outcome"], "hit_tp20_open")
        self.assertAlmostEqual(r["gross_ret"], 0.5 * 1.21 + 0.5 * 1.10 - 1, places=5)

class TestProfitStats(unittest.TestCase):
    def test_ev_win_loss(self):
        st = ev.profit_stats([0.20, 0.20, -0.30], stake=100)
        self.assertEqual(st["n"], 3)
        self.assertAlmostEqual(st["ev"], (0.2 + 0.2 - 0.3) / 3)
        self.assertAlmostEqual(st["win_rate"], 2 / 3)
        self.assertAlmostEqual(st["avg_win"], 0.20)
        self.assertAlmostEqual(st["avg_loss"], -0.30)
        self.assertAlmostEqual(st["cum_pnl"], 10.0)  # (0.1)*100
        self.assertAlmostEqual(st["expectancy_check"], st["ev"], places=9)
    def test_empty(self):
        st = ev.profit_stats([])
        self.assertEqual(st["n"], 0); self.assertIsNone(st["ev"])
    def test_verdict_not_profitable(self):
        code, text = ev.verdict(ev.profit_stats([-0.3] * 60), CFG)
        self.assertEqual(code, "not_profitable")
        self.assertIn("No. Nothing is profitable yet", text)
    def test_verdict_insufficient(self):
        code, text = ev.verdict(ev.profit_stats([0.1] * 10), CFG)
        self.assertEqual(code, "profitable_so_far")
        self.assertIn("directional only", text)
    def test_pnl_curve_order(self):
        rows = [
            {"t0_unix": 20, "net_ret": 0.1, "of": "flag", "ref": "b", "legs": [{"ts": 21, "ts_iso": "x"}]},
            {"t0_unix": 10, "net_ret": -0.2, "of": "flag", "ref": "a", "legs": [{"ts": 11, "ts_iso": "y"}]},
        ]
        c = ev.pnl_curve(rows, stake=100)
        self.assertEqual([p["ref"] for p in c], ["a", "b"])
        self.assertAlmostEqual(c[0]["cum"], -20.0)
        self.assertAlmostEqual(c[1]["cum"], -10.0)

class TestLedgerAndTick(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); common.close_db(); common.set_root(self.tmp.name)
    def tearDown(self):
        common.close_db(); self.tmp.cleanup()
    def _seed(self, pool="POOL1", mint="MINT1", typ="flag", t0=None, created=None, price=1.0, extra_id=None):
        t0 = t0 or (T0 + 60 * M); created = created if created is not None else T0
        pw = common.Ledger("prepump_watch")
        rid = extra_id or pool
        features = {"created_at": common.iso(created), "snap_age_min": (t0 - created) / 60.0, "name": "TKN", "liq": 20000}
        if typ == "flag":
            pw.append("flag", rid, {"mint": mint, "t0": common.iso(t0), "t0_unix": t0, "entry_price_paper": price, "features": features}, ts=t0)
        else:
            pw.append("control", rid, {"mint": mint, "pool": pool, "for_flag": "FLAG", "t0": common.iso(t0), "t0_unix": t0,
                                      "entry_price_paper": price, "features": features}, ts=t0)
        common.ins("pools", {"pool": pool, "mint": mint, "name": "TKN", "dex": "raydium", "quote": "SOL",
                             "created_ts": created, "discovered_ts": created, "status": "eligible", "hot": 0, "d0": "{}"})
        # price path: +30% at 10 min, then fade
        for m, px, liq in ((5, 1.1, 20000), (10, 1.32, 20000), (30, 1.0, 15000), (60, 0.9, 8000), (360, 0.8, 5000)):
            common.ins("prices", {"mint": mint, "ts": t0 + m * M, "price": px, "liq": liq, "pair": "PAIRAAAA"})
        return rid
    def test_ingest_and_score_once(self):
        self._seed()
        r1 = ev.tick(force=True); r2 = ev.tick(force=True)
        self.assertEqual(r1["entries_new"], 1)
        self.assertGreaterEqual(r1["outcomes_new"], 1)
        self.assertEqual(r2["entries_new"], 0)
        led = ev.LED(); ok, n, *rest = led.verify(); self.assertTrue(ok)
        snap = led.rows("config_snapshot"); self.assertEqual(len(snap), 1)
        flags = [e for e in led.rows("entry") if e["data"]["of"] == "flag"]
        self.assertEqual(len(flags), 1)
        self.assertEqual(flags[0]["data"]["age_bucket"], "60+")
        self.assertTrue(flags[0]["data"]["fresh_only_h1"])  # age 60 <= 80
        # T0 = 1_800_000_000 is 2027-01-15, after registration, so this entry is forward.
        self.assertEqual(flags[0]["data"]["source"], "forward")
        o6 = [o for o in led.rows("outcome") if o["data"]["rule"] == "exit-v1" and o["data"]["horizon_h"] == 6]
        self.assertEqual(len(o6), 1)
        self.assertEqual(o6[0]["data"]["outcome"], "hit_tp30")
        # second tick must not add duplicate outcomes
        n_out = len(led.rows("outcome"))
        ev.tick(force=True)
        self.assertEqual(len(ev.LED().rows("outcome")), n_out)
    def test_control_tagged_too(self):
        self._seed(pool="POOLF", mint="MINTF", typ="flag", extra_id="POOLF")
        self._seed(pool="POOLC", mint="MINTC", typ="control", extra_id="POOLF|POOLC")
        ev.tick(force=True)
        kinds = sorted(e["data"]["of"] for e in ev.LED().rows("entry"))
        self.assertEqual(kinds, ["control", "flag"])

class TestFrozenUntouched(unittest.TestCase):
    def test_frozen_threshold_files_unchanged(self):
        root = HERE.parent
        fz = json.loads((root / "frozen_hashes.json").read_text())
        for name, expected in fz["files"].items():
            got = hashlib.sha256((root / name).read_bytes()).hexdigest()
            self.assertEqual(got, expected, name)
        # the originally frozen threshold files must still be the ones registered before this work
        self.assertEqual(fz["files"]["config.json"], "e9daec38e2ef323cf79e46528dd8bca0a8b5299dc34205c681aefa4f8e6254f1")
        self.assertEqual(fz["files"]["rugwarn_config.json"], "5867451f45f621f1209b719fb24d31a61496f744f2081f7569b7f32e867172fb")
        self.assertEqual(fz["files"]["rugfilter_config.json"], "049a5fc65b2ac29f1888df68ab2995efb8cbf68d7d288bb7c8b484e541238fb8")
        self.assertEqual(fz["files"]["callercluster_config.json"], "42e2ee2faa5fec2605d6589b2b15654231f3951072adfdb2f4d01a6c430d6129")
        v13 = json.loads((root / "frozen_hashes_v13.json").read_text())
        self.assertEqual(hashlib.sha256((root / "v13_config.json").read_bytes()).hexdigest(), v13["files"]["v13_config.json"])
        self.assertEqual(v13["files"]["v13_config.json"], "caba8dc0ee97106f4716b072326349c47745becb1e1a6d2d6d6c9b48bf5edee3")
    def test_exitsim_rule_hashes_unchanged(self):
        import exitsim
        fz = json.loads((HERE.parent / "frozen_hashes.json").read_text())
        rules = {r["name"]: r for r in exitsim.xcfg()["rules"]}
        for k, v in fz["exitsim_rule_spec_hashes"].items():
            self.assertEqual(exitsim.spec_hash(rules[k]), v, k)
    def test_exit_v1_config_registered(self):
        root = HERE.parent
        fz = json.loads((root / "frozen_hashes.json").read_text())
        self.assertIn("exit_v1_config.json", fz["files"])
        self.assertEqual(hashlib.sha256((root / "exit_v1_config.json").read_bytes()).hexdigest(), fz["files"]["exit_v1_config.json"])

class TestOutlierGuard(unittest.TestCase):
    """Reporting-only: over +900% returns are listed separately and excluded from headline stats."""
    def test_threshold_is_over_900_percent(self):
        self.assertEqual(ev.OUTLIER_NET, 9.0)
        self.assertFalse(ev.is_outlier_row({"net_ret": 9.0, "gross_ret": 9.0, "entry_price_paper": 1.0, "legs": [{"px": 10.0}]}))
        self.assertTrue(ev.is_outlier_row({"net_ret": 9.0001}))
    def test_price_print_implies_outlier(self):
        # net missing, but a sale-leg print implies more than +900%
        self.assertTrue(ev.is_outlier_row({"net_ret": None, "entry_price_paper": 1.0, "legs": [{"px": 10.1}]}))
        self.assertTrue(ev.is_outlier_row({"net_ret": 0.2, "gross_ret": 12.0, "entry_price_paper": 1.0, "legs": [{"px": 1.2}]}))
        self.assertFalse(ev.is_outlier_row({"net_ret": 0.3, "gross_ret": 0.35, "entry_price_paper": 1.0, "legs": [{"px": 1.3}]}))
    def test_split_keeps_raw_and_excludes_from_headline(self):
        rows = [
            {"ref": "ok", "net_ret": -0.4, "entry_price_paper": 1.0, "legs": [{"px": 0.6}]},
            {"ref": "glitch", "net_ret": 190342.87, "gross_ret": 202116.72, "entry_price_paper": 3.211e-05, "legs": [{"px": 6.49}]},
        ]
        clean, bad = ev.split_outliers(rows)
        self.assertEqual([r["ref"] for r in clean], ["ok"])
        self.assertEqual([r["ref"] for r in bad], ["glitch"])
        self.assertEqual(len(rows), 2)  # original list unchanged
        st_all = ev.profit_stats(ev._rets(rows), stake=100)
        st_clean = ev.profit_stats(ev._rets(clean), stake=100)
        self.assertGreater(st_all["ev"], 0)
        self.assertLess(st_clean["ev"], 0)
        code, text = ev.verdict(st_clean, CFG)
        self.assertEqual(code, "not_profitable")
        md = ev.outlier_section(bad, CFG)
        self.assertIn("Outliers (excluded from headline)", md)
        self.assertIn("**1**", md)
        self.assertIn("glitch", md)


if __name__ == "__main__":
    unittest.main()
