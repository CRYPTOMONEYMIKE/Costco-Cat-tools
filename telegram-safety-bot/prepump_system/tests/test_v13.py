"""v13 tests (Nov 10): stream watch, mooner arms, early callers, alert engine (dry-run), check-my-coin core, Shyft/Bitquery backups. Offline; temp root; nothing is sent anywhere."""
import os, sys, json, tempfile, unittest, asyncio, base64, time, re
from pathlib import Path
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE.parent))
os.environ.setdefault("PREPUMP_ROOT", tempfile.mkdtemp(prefix="prepump_v13_"))
import common
_OLD_ROOT = None
def setUpModule():
    global _OLD_ROOT
    _OLD_ROOT = common.P.root; common.close_db(); common.set_root(tempfile.mkdtemp(prefix="prepump_v13b_"))
def tearDownModule():
    common.close_db(); common.set_root(_OLD_ROOT)
from common import *
import v13util, stream_watch as SW, mooner_variants as MV, caller_early as CE, alerts as AL, coinfacts as CF, backup_sources as BS, v13
import sources, outcomes

def raw(n): return base64.b64encode(int(n).to_bytes(8, "little")).decode()
SOL = 10 ** 9
T0 = 1_800_000_000.0

class TestStreamCore(unittest.TestCase):
    def test_amount_parsing(self):
        self.assertEqual(SW.amount_from_value({"data": [raw(12345), "base64"]}), 12345)
        self.assertEqual(SW.amount_from_value(None), 0)                    # closed account = drained/closed
        self.assertEqual(SW.amount_from_value({"data": ["", "base64"], "lamports": 0}), 0)
        self.assertIsNone(SW.amount_from_value({"data": ["!!notb64", "base64"]}))
    def test_pick_vaults_from_real_rugcheck_fixture(self):
        rep = json.loads((HERE / "fixtures" / "rugcheck.json").read_text())
        v = SW.pick_vaults(rep, rep["mint"])
        self.assertEqual(v["quote_kind"], "SOL"); self.assertEqual(v["quote_dec"], 9); self.assertTrue(v["quote_vault"] and v["base_vault"] and v["quote_vault"] != v["base_vault"])
        self.assertIsNone(SW.pick_vaults({"markets": []}, "x")); self.assertIsNone(SW.pick_vaults(rep, "SomeOtherMint1111111111111111111111111111"))
    def test_tracker_levels_once_and_min_reference(self):
        tr = SW.Tracker(); tr.register("M", "V", "SOL", 9, seed_raw=10 * SOL, ts=T0)
        self.assertEqual(tr.update("V", 9 * SOL, T0 + 10), [])
        e = tr.update("V", 6.5 * SOL, T0 + 20); self.assertEqual([x["level"] for x in e], ["drop30"]); self.assertAlmostEqual(e[0]["change_pct"], -35.0)
        self.assertEqual(tr.update("V", 6 * SOL, T0 + 30), [])             # once per level
        e = tr.update("V", 1.5 * SOL, T0 + 40); self.assertEqual([x["level"] for x in e], ["drain80"])
        self.assertEqual(tr.update("V", 0, T0 + 50), [])
        small = SW.Tracker(); small.register("M2", "V2", "SOL", 9, seed_raw=2 * SOL, ts=T0)    # reference below 3 SOL: never an event
        self.assertEqual(small.update("V2", 0, T0 + 5), [])
    def test_tracker_jump_straight_to_drain_fires_one_event(self):
        tr = SW.Tracker(); tr.register("M", "V", "SOL", 9, seed_raw=10 * SOL, ts=T0)
        e = tr.update("V", 0, T0 + 5); self.assertEqual([x["level"] for x in e], ["drain80"]); self.assertEqual(tr.update("V", 0, T0 + 6), [])
    def test_reference_window_slides(self):
        tr = SW.Tracker(); tr.register("M", "V", "SOL", 9, seed_raw=10 * SOL, ts=T0)
        self.assertEqual(tr.update("V", 8 * SOL, T0 + 16 * 60), [])        # the 10 SOL seed is >15 min old: ref is now 8 (after prune ref=None -> no event)
        self.assertEqual(tr.update("V", 7 * SOL, T0 + 17 * 60), [])        # -12.5% vs 8
    def test_stable_quote_min_reference(self):
        tr = SW.Tracker(); tr.register("M", "V", "USDC", 6, seed_raw=300 * 10 ** 6, ts=T0); self.assertEqual(tr.update("V", 0, T0 + 5), [])
        tr.register("M3", "V3", "USDC", 6, seed_raw=5000 * 10 ** 6, ts=T0); self.assertEqual(tr.update("V3", 100 * 10 ** 6, T0 + 5)[0]["level"], "drain80")

class TestStreamTransport(unittest.TestCase):
    def setUp(self):
        self._rpc = SW.rpc_amounts; SW.rpc_amounts = lambda addrs, prio="low": {}
        self._sync = SW.sync_targets; SW.sync_targets = lambda tr, led=None, now_ts=None: ([], [])
        SW.STOP[0] = False
    def tearDown(self): SW.rpc_amounts = self._rpc; SW.sync_targets = self._sync
    def test_websocket_session_against_local_server(self):
        import websockets
        amounts = [10 * SOL, 9.5 * SOL, 6 * SOL, 1 * SOL]
        async def handler(ws):
            async for m in ws:
                j = json.loads(m)
                if j["method"] == "accountSubscribe":
                    self.assertEqual(j["params"][1]["dataSlice"], SW.SLICE); self.assertEqual(j["params"][1]["encoding"], "base64")
                    await ws.send(json.dumps({"jsonrpc": "2.0", "result": 77, "id": j["id"]}))
                    for a in amounts[1:]:
                        await ws.send(json.dumps({"jsonrpc": "2.0", "method": "accountNotification", "params": {"result": {"context": {"slot": 5}, "value": {"data": [raw(a), "base64"], "lamports": 2039280}}, "subscription": 77}}))
                        await asyncio.sleep(0.05)
        async def go():
            async with websockets.serve(handler, "127.0.0.1", 0) as srv:
                port = srv.sockets[0].getsockname()[1]
                tr = SW.Tracker(); tr.register("MINTX", "VAULTX", "SOL", 9, seed_raw=amounts[0], ts=now()); led = SW.LED()
                why = await SW.ws_session(tr, led, url=f"ws://127.0.0.1:{port}/?api-key=SECRET", max_s=2)
                return why, led
        why, led = asyncio.run(go())
        self.assertEqual(why, "max_s")
        ev = [e for e in led.rows("event") if e["data"]["mint"] == "MINTX"]; self.assertEqual([e["data"]["level"] for e in ev], ["drop30", "drain80"]); self.assertEqual(ev[0]["data"]["source"], "ws"); self.assertEqual(ev[0]["data"]["slot"], 5)
        self.assertNotIn("SECRET", json.dumps(ev))                           # the URL/key is never written anywhere
    def test_connect_failure_reason_has_no_key(self):
        async def go(): return await SW.ws_session(SW.Tracker(), SW.LED(), url="ws://127.0.0.1:1/?api-key=SECRET", max_s=1)
        why = asyncio.run(go()); self.assertTrue(why.startswith("connect_failed")); self.assertNotIn("SECRET", why)
    def test_poll_fallback_same_detector(self):
        seq = iter([{"VAULTP": 10 * SOL}, {"VAULTP": 2 * SOL}])
        SW.rpc_amounts = lambda addrs, prio="low": next(seq)
        tr = SW.Tracker(); tr.register("MINTP", "VAULTP", "SOL", 9, seed_raw=10 * SOL, ts=now() - 30); led = SW.LED()
        self.assertEqual(SW.poll_once(tr, led), 0); self.assertEqual(SW.poll_once(tr, led), 1)
        e = [r for r in led.rows("event") if r["data"]["mint"] == "MINTP"]; self.assertEqual(e[0]["data"]["source"], "poll"); self.assertEqual(e[0]["data"]["level"], "drain80")
    def test_meter_credits(self):
        m = SW.Meter(); m.conn = 1; m.add(250_000); before = int(meta_get("stream_credits_" + v13util.ymd(), 0)); owed = m.flush()
        self.assertEqual(owed, 6)                                            # 2 credits per 100 KB (5) + 1 connection
        self.assertEqual(int(meta_get("stream_credits_" + v13util.ymd(), 0)), before + 6)
    def test_timing_vs_old_method(self):
        mint = "TIMINGMINT"; ev = T0 + 3600
        for ts, liq, pair in ((ev - 600, 20000, "PAIRPAIR"), (ev - 300, 19000, "PAIRPAIR"), (ev + 400, 500, "PAIRPAIR")):
            db().execute("INSERT OR REPLACE INTO prices(mint, ts, price, liq, pair) VALUES(?,?,?,?,?)", (mint, ts, 1.0, liq, pair))
        o = SW.old_method_detect(mint, ev); self.assertEqual(o["old_method"], "detected"); self.assertEqual(o["lead_s"], 400.0)
        self.assertEqual(SW.old_method_detect("NOPRICES", ev)["old_method"], "no_reference_liquidity")
        led = Ledger("stream_watch_timing_test"); led.append("event", mint + "|drain80", {"mint": mint, "level": "drain80", "ts_unix": ev, "event_time": iso(ev), "source": "ws", "change_pct": -90.0}, ts=ev)
        self.assertEqual(SW.score_timing(led, t=ev + 10), 0)                 # old method has had < 45 min
        self.assertEqual(SW.score_timing(led, t=ev + 3000), 1); self.assertEqual(SW.score_timing(led, t=ev + 3100), 0)
        s = SW.timing_summary(led); self.assertEqual(s["median_lead_s"], 400.0); self.assertEqual(s["stream_first_share"], 1.0)

class TestMoonerArms(unittest.TestCase):
    def test_arms_demotion_and_outcomes(self):
        import rugfilter
        led = Ledger("prepump_watch"); t0 = now() - 30 * 3600
        for pool, mint, strict in (("PA", "MA", True), ("PB", "MB", False), ("PC", "MC", None)):
            led.append("flag", pool, {"mint": mint, "rule": "A+B", "t0": iso(t0), "t0_unix": t0, "entry_price_paper": 1.0, "features": {"created_at": iso(t0)}}, ts=t0)
            for k in range(1, 30):
                db().execute("INSERT OR REPLACE INTO prices(mint, ts, price, liq, pair) VALUES(?,?,?,?,?)", (mint, t0 + k * 3000, 2.5 if mint == "MA" and k > 3 else 0.5, 9000.0, "PAIRPAIR"))
        classes = {"PA": {"variants": {"rf1_strict": True, "rf1_lenient": True}}, "PB": {"variants": {"rf1_strict": False, "rf1_lenient": False}}}
        orig = rugfilter.classes; rugfilter.classes = lambda: classes
        try: n = MV.build()
        finally: rugfilter.classes = orig
        c = {(r["data"]["pool"], r["data"]["arm"]): r["data"] for r in MV.LED().rows("candidate")}
        self.assertEqual(c[("PA", "filtered")]["arm_status"], "included"); self.assertEqual(c[("PB", "filtered")]["arm_status"], "excluded_by_rug_filter")
        self.assertEqual(c[("PB", "current")]["arm_status"], "included")                         # the current version keeps every flag
        self.assertEqual(c[("PC", "filtered")]["arm_status"], "excluded_unclassified")
        self.assertTrue(all(d["momentum_only"] and d["tier"] == "tracking_only" and d["feeds_possible_mooner"] is False for d in c.values()))   # demoted
        self.assertFalse(any(MV.feeds_possible_mooner(d) for d in c.values()))
        self.assertTrue(MV.feeds_possible_mooner({"momentum_only": False, "tier": "candidate"}))
        self.assertEqual(MV.build(), 0)                                                            # idempotent
        self.assertGreater(MV.score(), 0)
        o = {r["id"]: r["data"] for r in MV.LED().rows("outcome")}
        self.assertEqual(o["PA|current|6h"]["hit_2x"], 1); self.assertEqual(o["PB|current|6h"]["hit_2x"], 0); self.assertNotIn("PB|filtered|6h", o)
        s = MV.summary(); self.assertEqual(s["filtered"]["included"], 1); self.assertEqual(s["current"]["included"], 3); self.assertEqual(s["current"]["feeding_possible_mooner"], 0)
    def test_gate_config_flag(self):
        cfg = v13util.v13cfg(); self.assertFalse(cfg["mooner"]["momentum_only_feeds_possible_mooner"])
        cfg2 = json.loads(json.dumps(cfg)); cfg2["mooner"]["momentum_only_feeds_possible_mooner"] = True
        self.assertTrue(MV.feeds_possible_mooner({"momentum_only": True, "tier": "candidate"}, cfg2)); self.assertFalse(MV.feeds_possible_mooner({"momentum_only": True, "tier": "tracking_only"}, cfg2))

class TestEarlyCallers(unittest.TestCase):
    def posts(self, handle, n_early, n_other):
        return [{"handle": handle, "mint": f"{handle}{i}", "sym": "S", "post_url": f"u{handle}{i}", "post_time_utc": "x", "pct_since_post": 60.0 if i < n_early else -10.0, "pct_below_high": None, "cohort": "t"} for i in range(n_early + n_other)]
    def test_positive_only_at_ten(self):
        r = CE.report(self.posts("nine", 9, 3) + self.posts("ten", 10, 0) + self.posts("none", 0, 4))
        by = {c["handle"]: c for c in r["callers"]}
        self.assertEqual(by["nine"]["status"], "unproven"); self.assertEqual(by["nine"]["early_calls_still_needed"], 1)
        self.assertEqual(by["ten"]["status"], "positive_early_caller"); self.assertEqual(by["none"]["status"], "unproven")
        self.assertEqual(r["callers_positive"], 1); self.assertEqual(r["early_calls_total"], 19)
    def test_snapshot_append_only_per_day(self):
        CE.snapshot(); CE.snapshot(); self.assertEqual(len(CE.LED().rows("snapshot")), 1)

class TestAlerts(unittest.TestCase):
    def ts(self, hour):   # a PT timestamp at `hour`:30
        import datetime
        return datetime.datetime(2026, 11, 10, hour, 30, tzinfo=TZ).timestamp()
    def test_quiet_hours(self):
        for h, q in ((23, False), (0, True), (3, True), (5, True), (6, False), (12, False)): self.assertEqual(v13util.in_quiet(self.ts(h)), q, h)
    def cand(self, t0, kind="late_party"): return {"kind": kind, "id": "i", "mint": "M" * 40, "symbol": "S", "t0_unix": t0, "facts": {"gain_pct": 200, "age_min": 15, "liq": 9000}}
    def test_decide(self):
        st = {"sent_today": {}, "last_sent": {}}
        self.assertEqual(AL.decide(self.cand(self.ts(14)), st, self.ts(14) + 600)[0], "would_send")
        self.assertEqual(AL.decide(self.cand(self.ts(14)), st, self.ts(16))[0], "expired")                          # >60 min old
        self.assertEqual(AL.decide(self.cand(self.ts(2)), st, self.ts(3))[0], "held_quiet_hours")                    # never during 12-6 AM PT
        self.assertEqual(AL.decide(self.cand(self.ts(2)), st, self.ts(6) + 1800)[0], "would_send")                   # fresh enough right after 6 AM
        self.assertEqual(AL.decide(self.cand(self.ts(2)), st, self.ts(9))[0], "expired")                             # stale by 9 AM
        self.assertEqual(AL.decide(self.cand(self.ts(14)), {"sent_today": {"late_party": 3}, "last_sent": {}}, self.ts(14) + 600)[0], "rate_limited")
        self.assertEqual(AL.decide(self.cand(self.ts(14)), {"sent_today": {}, "last_sent": {"late_party": self.ts(14)}}, self.ts(14) + 600)[0], "rate_limited")
    def test_texts_pass_lint(self):
        t = AL.late_party_text(self.cand(0)); self.assertEqual(AL.lint_group_text(t), [], t)
        n = {"symbol": "S", "mint": "M" * 40, "multiple": 3, "first_seen_price": 1e-5, "entry_price_paper": 3e-5, "hours_since_first_seen": 1.2, "liq": 9000}
        self.assertEqual(AL.lint_group_text(AL.takeprofit_text(n)), [])
        w = AL.weekly_scorecard_text()
        self.assertEqual(AL.lint_group_text(w), [])
        self.assertNotIn("Early-momentum", w)
        self.assertNotIn("Mixed:", w)
        for bad in ("this is a scam NFA not affiliated with Costco", "paid shill NFA not affiliated with Costco", "see https://evil.com NFA not affiliated with Costco", "visit costcocat.com NFA"):
            self.assertTrue(AL.lint_group_text(bad), bad)
        self.assertEqual(AL.lint_group_text("NFA. not affiliated with Costco. costcocat.com and t.me/costcopussycat"), [])
    def test_process_is_dry_run_and_idempotent(self):
        t = now(); led = Ledger("late_party")
        led.append("flag", "collector_first_sight_up100|MINTL", {"mint": "MINTL" + "1" * 30, "trigger": "collector_first_sight_up100", "t0": iso(t - 120), "t0_unix": t - 120, "entry_price_paper": 1e-5,
                                                             "facts": {"pc_since_launch_pct": 250.0, "liq": 9000.0, "age_min": 15.0}}, ts=t - 120)
        led.append("flag", "collector_first_sight_up100|LOWLIQ", {"mint": "LOWLIQ" + "1" * 30, "trigger": "collector_first_sight_up100", "t0": iso(t - 120), "t0_unix": t - 120, "entry_price_paper": 1e-5,
                                                             "facts": {"pc_since_launch_pct": 250.0, "liq": 1200.0, "age_min": 15.0}}, ts=t - 120)
        self.assertEqual([c["mint"][:5] for c in AL.late_party_candidates(t)], ["MINTL"])                       # the $1,200-liquidity flag is not alert-worthy
        a = AL.process(t); b = AL.process(t + 5)
        if v13util.in_quiet(t): self.assertIn("held_quiet_hours", a)
        else:
            self.assertEqual(a.get("would_send"), 1); self.assertEqual(b, {})
            w = AL.LED().rows("would_send")[0]["data"]; self.assertTrue(w["dry_run"]); self.assertEqual(AL.lint_group_text(w["text"]), [])
        with self.assertRaises(RuntimeError): AL.deliver("anything")
    def test_takeprofit_stats_use_verified_rows(self):
        led = Ledger("takeprofit")
        for i, (liq, lower) in enumerate(((5000.0, 1), (5000.0, 0), (None, 1))):
            led.append("outcome", f"TPX{i}|3x|1h", {"multiple": 3, "horizon_h": 1, "coverage_ok": True, "last_liq": liq, "lower_at_end_than_nudge": lower, "ret_end": -0.2 if lower else 0.5, "peak_x": 1.0}, ts=now())
        s = AL.takeprofit_stats(3)["1h"]; self.assertEqual((s["n"], s["lower"]), (2, 1))                         # the row with no liquidity reading is excluded
    def test_liquidity_drop_warning_stays_private(self):
        cfg = v13util.v13cfg()["alerts"]
        self.assertFalse(set(AL.GROUP_ALERT_KINDS) & set(cfg["never_group_alert"]))
        self.assertIn("liquidity_drop_warning", cfg["never_group_alert"]); self.assertFalse(cfg["live"]); self.assertIsNone(cfg["approved_by_mike_at"])
        self.assertEqual(v13.private_alert_check(), [])
        for fn in ("dumpwatch.py", "rugwarn.py", "alerts.py", "stream_watch.py"):
            self.assertNotRegex((HERE.parent / fn).read_text(), r"api\.telegram\.org|sendMessage")
    def test_no_module_of_the_system_can_post(self):
        for p in HERE.parent.glob("*.py"):
            if p.name == "v13.py": continue          # holds the detector regex itself
            self.assertNotRegex(p.read_text(), r"api\.telegram\.org|bot\{?token|sendMessage|statuses/update|api\.twitter\.com", p.name)

class TestCoinFacts(unittest.TestCase):
    FACTS = {"mint": "BQn2Wz514RzRoMSg32wAa8YZa4xDvNSzh127SmYYpump", "ts": iso(), "sources_used": ["RugCheck", "DexScreener"], "sources_failed": [],
             "rugcheck": {"score_normalised": 40, "rugged_flag": False, "mint_authority_active": False, "freeze_authority_active": False, "lp_locked_pct": 100.0, "holders": 2043, "top1_pct": 48.6, "top10_ex_pool_pct": 50.8,
                          "risk_labels": ["Single holder ownership", "Low Liquidity", "This looks like a scam"], "n_risks": 3, "insider_networks_n": 2, "total_market_liquidity_usd": 6000.0, "symbol": "DV"},
             "dex": {"symbol": "DV", "pair": "P", "dex": "pumpswap", "liq_usd": 6201.0, "vol_h24": 1069.0, "vol_h1": 10.0, "pc_h1": None, "pc_h24": -5.0, "pair_age_h": 59.3},
             "callers": {"callers_posted": 3, "posts": 3, "callers_measured_late_share": 0.89, "cluster_observation": True}, "late": {"gain_pct": 340.0, "basis": "since launch (15-min candles)", "meets_100pct_definition": True, "in_our_late_party_ledger": True}}
    def test_render_facts_only_and_lint(self):
        t = CF.render(self.FACTS); self.assertEqual(AL.lint_group_text(t), [], t)
        for need in ("Liquidity and trading", "RugCheck says", "Caller network", "Late to the Party", "NFA", "not affiliated with Costco", "top 10 holders excluding the pool", "8+ callers", "not an all-clear"): self.assertIn(need, t)
        self.assertNotIn("scam", t.lower()); self.assertNotIn("safe", t.lower())                              # a risk label containing a banned word is dropped, not quoted
    def test_input_validation_and_rpc_backup_render(self):
        self.assertFalse(CF.run("0x" + "ab" * 20)["ok"]); self.assertFalse(CF.run("hello")["ok"])
        f = dict(self.FACTS); f.pop("rugcheck"); f["sources_failed"] = ["RugCheck"]; f["rpc_backup"] = {"mint_authority": None, "freeze_authority": None, "top1_account_pct": 48.6, "top10_accounts_pct": 99.0}
        t = CF.render(f); self.assertIn("RugCheck was unavailable", t); self.assertEqual(AL.lint_group_text(t), [])
    def test_gather_uses_backups_when_primary_down(self):
        o = (CF._rc_raw, sources.dx_tokens, BS.rugcheck_backup, BS.bitquery_pools, CF.caller_network, CF.late_measure)
        CF._rc_raw = lambda m: (None, None); sources.dx_tokens = lambda m: {}
        BS.rugcheck_backup = lambda m: {"mint_authority": None, "freeze_authority": None, "top1_account_pct": 10.0, "top10_accounts_pct": 30.0}
        BS.bitquery_pools = lambda m: [{"pool": "p", "dex": "pump_amm", "quote_symbol": "WSOL", "quote_usd": 2400.0, "base_amount": 1.0, "as_of": "x", "source": "bitquery"}]
        CF.caller_network = lambda m: {"callers_posted": 0, "posts": 0, "callers_measured_late_share": None, "cluster_observation": False}; CF.late_measure = lambda m, d: {"gain_pct": None, "basis": "x", "meets_100pct_definition": False, "in_our_late_party_ledger": False}
        try: f = CF.gather("A" * 40)
        finally: CF._rc_raw, sources.dx_tokens, BS.rugcheck_backup, BS.bitquery_pools, CF.caller_network, CF.late_measure = o
        self.assertIn("RugCheck", f["sources_failed"]); self.assertIn("rpc_backup", f); self.assertIn("bitquery_pools", f)
        t = CF.render(f); self.assertIn("Bitquery", t); self.assertEqual(AL.lint_group_text(t), [])

class TestBackups(unittest.TestCase):
    def _run(self, helius_ok, helius_result, shyft_result, public_result):
        calls = []; o = (sources._helius_ok, BS.shyft_rpc, sources.http_json)
        sources._helius_ok = lambda prio: helius_ok
        BS.shyft_rpc = lambda m, p: calls.append("shyft") or shyft_result
        def hj(url, host, *a, **k): calls.append(host); return {"result": helius_result} if host == "hel" and helius_result is not None else ({"result": public_result} if host == "rpc" and public_result is not None else None)
        sources.http_json = hj; saved = os.environ.get("HELIUS_API_KEY"); os.environ["HELIUS_API_KEY"] = "testkey"
        try: r = sources.rpc("getSlot", [])
        finally:
            sources._helius_ok, BS.shyft_rpc, sources.http_json = o
            if saved is None: os.environ.pop("HELIUS_API_KEY", None)
            else: os.environ["HELIUS_API_KEY"] = saved
        return r, calls
    def test_helius_failure_goes_to_shyft_before_public(self):
        r, calls = self._run(True, None, {"slot": 1}, 5)
        self.assertEqual(r, {"slot": 1}); self.assertEqual(calls, ["hel", "shyft"])
    def test_budget_skip_keeps_public_first_then_shyft_last_resort(self):
        r, calls = self._run(False, None, {"slot": 2}, 7); self.assertEqual((r, calls), (7, ["rpc"]))                 # unchanged behaviour (existing test_system expects public first)
        r, calls = self._run(False, None, {"slot": 2}, None); self.assertEqual(r, {"slot": 2}); self.assertEqual(calls, ["rpc", "rpc", "rpc", "shyft"])
    def test_everything_down_returns_none(self):
        r, calls = self._run(True, None, None, None); self.assertIsNone(r)
    def test_no_key_no_call(self):
        saved = {k: os.environ.pop(k, None) for k in ("SHYFT_API_KEY", "BITQUERY_API_KEY")}
        try: self.assertIsNone(BS.shyft_rpc("getSlot", [])); self.assertIsNone(BS.bitquery_pools("X" * 40)); self.assertIsNone(BS.shyft_token_info("X" * 40))
        finally:
            for k, v in saved.items():
                if v: os.environ[k] = v
    def test_bitquery_parse_and_cap(self):
        os.environ["BITQUERY_API_KEY"] = "KEYKEY"; o = BS.http_json
        BS.http_json = lambda *a, **k: {"data": {"Solana": {"DEXPools": [{"Block": {"Time": "t"}, "Pool": {"Market": {"MarketAddress": "P1", "QuoteCurrency": {"Symbol": "WSOL"}}, "Dex": {"ProtocolName": "pump_amm"}, "Quote": {"PostAmount": "1", "PostAmountInUSD": "99.5"}, "Base": {"PostAmount": "5"}}}]}}}
        try:
            r = BS.bitquery_pools("Y" * 40); self.assertEqual(r[0]["quote_usd"], 99.5); self.assertNotIn("KEYKEY", json.dumps(r))
            meta_set("bitquery_calls_" + v13util.ymd(), 10 ** 6); self.assertIsNone(BS.bitquery_pools("Y" * 40))      # daily cap
        finally: BS.http_json = o
    def test_rugcheck_backup_parse(self):
        o = (sources.rpc, sources.rpc_largest_accounts)
        sources.rpc = lambda m, p, **k: {"value": {"data": {"parsed": {"info": {"mintAuthority": None, "freezeAuthority": "F", "supply": "1000000", "decimals": 6}}}}}
        sources.rpc_largest_accounts = lambda m, prio="high": [{"amount": "500000"}, {"amount": "250000"}]
        try: r = BS.rugcheck_backup("Z" * 40)
        finally: sources.rpc, sources.rpc_largest_accounts = o
        self.assertEqual((r["top1_account_pct"], r["top10_accounts_pct"], r["freeze_authority"]), (50.0, 75.0, "F"))

class TestV13Plumbing(unittest.TestCase):
    def test_config_hash_registered_and_matches(self):
        p = HERE.parent / "frozen_hashes_v13.json"
        if p.exists(): self.assertEqual(json.loads(p.read_text())["files"]["v13_config.json"], v13util.cfg_hash())
    def test_frozen_prepump_configs_untouched_by_v13(self):
        fz = json.loads((HERE.parent / "frozen_hashes.json").read_text())["files"]
        import hashlib
        for f, h in fz.items(): self.assertEqual(hashlib.sha256((HERE.parent / f).read_bytes()).hexdigest(), h, f)
    def test_tick_never_raises(self):
        self.assertIn("mooner", v13.tick(True)); self.assertIsNotNone(meta_get("v13_last_run"))
    def test_pinned_howto_drafts_pass_lint(self):
        names = v13.build_drafts(example_reply=lambda: CF.render(TestCoinFacts.FACTS)); self.assertEqual(len(names), 4)
        for n in names:
            txt = (common.P.root / "drafts" / "v13" / n).read_text()
            for block in re.findall(r"```\n(.*?)```", txt, re.S):
                if "NFA" in block: self.assertEqual(AL.lint_group_text(block), [], n)
            self.assertIn("NO IMAGE", txt); self.assertIn("DO NOT POST", txt)
        sc = (common.P.root / "drafts" / "v13" / "12_WEEKLY_SCORECARD_first_post_and_pinned_howto.md").read_text()
        self.assertNotIn("Yellow Mixed", sc); self.assertNotIn("Early-momentum", sc); self.assertNotIn("🟡 Mixed", sc)
    def test_meta_add_atomic(self):
        meta_set("tmp_ctr", 5); v13util.meta_add("tmp_ctr", 7); self.assertEqual(int(meta_get("tmp_ctr")), 12)


class TestTakeprofitExample(unittest.TestCase):
    def test_example_skips_outlier_and_null_liq(self):
        led = Ledger("takeprofit")
        led.append("nudge", "ex-huge", {"symbol": "HUGE", "mint": "H" * 40, "multiple": 3, "liq": 1198242.3, "first_seen_price": 1e-5, "entry_price_paper": 3e-5, "hours_since_first_seen": 0.8})
        led.append("nudge", "ex-typ", {"symbol": "TYP", "mint": "T" * 40, "multiple": 3, "liq": 40121.2, "first_seen_price": 1e-5, "entry_price_paper": 3e-5, "hours_since_first_seen": 0.9})
        led.append("nudge", "ex-thin", {"symbol": "THIN", "mint": "N" * 40, "multiple": 3, "liq": None, "first_seen_price": 1e-5, "entry_price_paper": 3e-5, "hours_since_first_seen": 0.9})
        ex = AL.takeprofit_example_nudge()
        self.assertEqual(ex["mint"], "T" * 40)
        self.assertLess(ex["liq"], 150000)
        self.assertNotIn("1,198,242", AL.takeprofit_text(ex))

class TestMoralisStub(unittest.TestCase):
    def test_missing_key_and_disabled_fetch(self):
        import moralis_feeds as MF
        saved = os.environ.pop("MORALIS_API_KEY", None)
        try:
            st = MF.status()
            self.assertEqual(st["state"], "moralis_key_missing")
            self.assertFalse(st["key_present"]); self.assertFalse(st["enabled"])
            self.assertIsNone(MF.fetch("anything")); self.assertIsNone(MF.swaps_for_mint("X" * 40)); self.assertIsNone(MF.transfers_for_mint("X" * 40))
        finally:
            if saved is not None: os.environ["MORALIS_API_KEY"] = saved
    def test_usage_hooks_and_key_never_printed(self):
        import moralis_feeds as MF
        before = MF.usage()
        MF.record_call(2, bytes_=100); MF.record_fields_filled(["holders", "top_holders"])
        u = MF.usage()
        self.assertEqual(u["calls"], before["calls"] + 2)
        self.assertEqual(u["fields_filled"], before["fields_filled"] + 2)
        self.assertEqual(u["bytes_logged"], before["bytes_logged"] + 100)
        os.environ["MORALIS_API_KEY"] = "cm_live_SECRETVALUE_DO_NOT_LEAK"
        try:
            blob = json.dumps(MF.status())
            self.assertNotIn("SECRETVALUE", blob)
            self.assertNotIn("cm_live_SECRET", blob)
            self.assertEqual(MF.status()["key_kind"], "cm_live")
            self.assertEqual(MF.status()["state"], "disabled_stub")
        finally:
            os.environ.pop("MORALIS_API_KEY", None)
    def test_stub_is_not_a_web3_data_api_client(self):
        src = (HERE.parent / "moralis_feeds.py").read_text()
        self.assertNotIn("solana-gateway", src)
        self.assertNotIn("X-API-Key", src)
        self.assertIn("ENABLED = False", src)

if __name__ == "__main__": unittest.main()
