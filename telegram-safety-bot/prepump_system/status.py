#!/usr/bin/env python3
"""One-screen health: collector liveness, data counts, ledger rows/integrity, Helius credits, frozen-config check, paper-only pieces (exitsim, rugwarn, rugfilter).
Exit 1 if heartbeat stale (>10 min), a ledger chain is broken, a frozen config changed, or a paper-only hook has stalled (>20 min)."""
import sys, hashlib
from common import *
import sources
def _sha(p): return hashlib.sha256((CODE / p).read_bytes()).hexdigest()
def main():
    hb = meta_get("heartbeat"); age = int(now() - float(hb)) if hb else None
    d = db(); c = lambda q: d.execute(q).fetchone()[0]; bad = False; warn = []
    print(f"heartbeat age: {age}s ({'OK' if age is not None and age < 600 else 'STALE'})")
    pid = (P.data / "collector.pid").read_text().strip() if (P.data / "collector.pid").exists() else None
    print("collector pid:", pid, "| supervisor pid:", (P.data / "supervisor.pid").read_text().strip() if (P.data / "supervisor.pid").exists() else None)
    print("pools:", c("SELECT COUNT(*) FROM pools"), {r[0]: r[1] for r in d.execute("SELECT status, COUNT(*) FROM pools GROUP BY status")})
    print("snapshots [captured, missed]:", {r[0]: [r[1] - (r[2] or 0), r[2] or 0] for r in d.execute("SELECT stage, COUNT(*), SUM(missed) FROM snapshots GROUP BY stage")})
    print("evals:", c("SELECT COUNT(*) FROM evals"), "flagged:", c("SELECT COALESCE(SUM(flagged),0) FROM evals"), "| watch active:", c("SELECT COUNT(*) FROM watch WHERE active=1"), "| price rows:", c("SELECT COUNT(*) FROM prices"))
    for comp in ["prepump_watch", "botwallets", "caller_timing", "dumprisk", "takeprofit", "late_party", "exitsim_raw", "exitsim_results", "rugwarn", "rugfilter", "callercluster", "exit_v1", "variant_t10rf", "variant_t10exit", "dumpwarn_exit"]:
        ok, n, head, err = Ledger(comp).verify(); bad |= not ok; print(f"ledger {comp}: {n} rows, chain {'OK' if ok else 'BROKEN ' + str(err)}")
    print("birdeye CU:", sources.birdeye_usage()); print("helius credits:", sources.helius_credits(), "| step errors:", meta_get("errors_total", 0))
    try:
        import moralis_feeds
        print("moralis data feeds:", moralis_feeds.status())
    except Exception as e:
        print("moralis data feeds: unavailable:", e)
    # --- frozen config check (thresholds must never be tuned on results)
    try:
        fz = json.loads((CODE / "frozen_hashes.json").read_text()); changed = [f for f, hh in fz["files"].items() if _sha(f) != hh]
        import exitsim as X
        cur = {r["name"]: X.spec_hash(r) for r in X.xcfg()["rules"]}; chg_rules = [k for k, v in fz["exitsim_rule_spec_hashes"].items() if cur.get(k) != v]; new_rules = [k for k in cur if k not in fz["exitsim_rule_spec_hashes"]]
        print("frozen configs:", "OK (unchanged since " + fz["registered_at"] + ")" if not changed and not chg_rules else f"CHANGED files={changed} rule_specs={chg_rules}", "| rules added since freeze (need pre-registration note):", new_rules or "none")
        bad |= bool(changed or chg_rules)
    except Exception as e: print("frozen configs: could not check:", e); bad = True
    # --- paper-only hooks: last run age, outputs, coverage
    for nm, k in (("exitsim", "exitsim_last_run"), ("rugwarn", "rugwarn_last_run"), ("callercluster", "callercluster_last_run"), ("exit_v1", "exit_v1_last_run"), ("second_look_eval", "second_look_eval_last_run")):
        v = meta_get(k); a = int(now() - float(v)) if v else None; stalled = a is None or a > 1200; bad |= stalled
        print(f"hook {nm}: last run {a}s ago ({'OK' if not stalled else 'STALLED'})")
    try:
        import rugwarn, rugfilter, exitsim as X
        W, O = rugwarn.rows_by_type(); res = json.loads(meta_get("rugwarn_last_result", "{}"))
        by = {}
        for w in W.values(): by[w["signal"]] = by.get(w["signal"], 0) + 1
        print("rugwarn: warnings", len(W), by, "| outcomes", len(O), "| last tick", res, "| rpc credits today", rugwarn._credits_today(), "/", rugwarn.rcfg()["rpc"]["daily_credit_cap"], "| RPC coins", rugwarn.rdb().execute("SELECT COUNT(DISTINCT mint) FROM rw_rpc").fetchone()[0])
        n_ent = d.execute("SELECT COUNT(*) FROM exitsim_coin WHERE status!='skip'").fetchone()[0]; n_cls = len(rugfilter.classes())
        print(f"rugfilter: {n_cls} classified of {n_ent} exitsim coins ({'OK' if n_cls >= n_ent - 5 else 'BEHIND'})"); 
        if n_cls < n_ent - 5: warn.append("rugfilter behind")
        act = X.active_rules(X.xcfg()); print("exitsim active rules:", [r["name"] for r in act], "| inactive:", [r["name"] for r in X.xcfg()["rules"] if not r.get("active", True)])
        n12 = sum(1 for r in X.RES().rows("result") if r["data"].get("rule") == "T12h_time_exit"); print("T12h historical result rows kept in ledger:", n12)
        import callercluster as CC
        st = CC.status(); print("callercluster: observations", st["observations"], "| controls", st["controls"], "| outcomes", st["outcomes"], "| diagnostics", st["diagnostics"], "| last", st["last_result"])
        import exit_v1 as EV
        st = EV.status(); print("exit_v1: entries", st["entries"], "flags", st["flags"], "controls", st["controls"], "forward", st["forward"], "| outcomes", st["outcomes"], "| last", st["last_result"])
        import variant_t10rf as VT          # t10rf-v1 side-by-side paper variant (Nov 11 2026): config must match its pre-registration hash
        vt = VT.status(); bad |= not vt["config_ok"]
        print("variant_t10rf: classified", vt["classified"], "of", vt["exit_v1_entries"], "exit_v1 entries | flags passing", vt["flags_pass"], "| forward", vt["forward"], "| config", vt["config_frozen"], "| last run", vt["last_run_s"], "s ago")
        if vt["classified"] < vt["exit_v1_entries"] - 5: warn.append("variant_t10rf behind (runs from watchdog.sh / scorecard; collector hook loads on next collector restart)")
        import variant_t10exit as TX
        tx = TX.status(); bad |= not tx["config_ok"]
        print("variant_t10exit: classified", tx["classified"], "of", tx["exit_v1_entries"], "exit_v1 entries | flags passing top-10 filter", tx["flags_pass"], "| outcomes", tx["outcomes"], "| forward", tx["forward"], "| config", tx["config_frozen"], "| last run", tx["last_run_s"], "s ago")
        if tx["classified"] < tx["exit_v1_entries"] - 5: warn.append("variant_t10exit behind (runs from watchdog.sh / scorecard; collector hook loads on next collector restart)")
        import dumpwarn_exit as DW
        dw = DW.status(); bad |= not dw["config_ok"]
        print("dumpwarn_exit: outcomes", dw["outcomes"], "| forward", dw["forward"], "| config", dw["config_frozen"], "| last run", dw["last_run_s"], "s ago")
        try:
            import retired_variants as RV
            print("retired variants:", sorted(RV.retired_names()), "after", RV.rcfg()["retired_at"])
        except Exception as e:
            print("retired variants: unavailable:", e)
        try:
            print(TX.launch_health_md().rstrip())
        except Exception as e:
            print("launch-capture health: unavailable:", e)
        try:
            import sys as _sys
            from pathlib import Path as _P2
            tg2 = str(_P2(__file__).resolve().parent.parent)
            if tg2 not in _sys.path: _sys.path.insert(0, tg2)
            import caller_vs_random as CVR
            cs = CVR.status()
            print("caller_vs_random (cvr-v1): running_pid", cs.get("running_pid"), "| tracked", cs.get("tracked"), "| ledger_rows", cs.get("ledger_rows"), "| due_now", cs.get("due_now"))
            if not cs.get("running_pid"): warn.append("caller_vs_random ensure is down (watchdog.sh should restart it)")
        except Exception as e:
            print("caller_vs_random: unavailable:", e); warn.append("caller_vs_random unavailable")
        try:
            import sys
            from pathlib import Path as _P
            tg = str(_P(__file__).resolve().parent.parent)
            if tg not in sys.path:
                sys.path.insert(0, tg)
            import second_look_eval as SL
            g = SL.gate_status(24)
            print("second_look_eval: picks", g["n_picks_logged"], "forward", g["n_forward_picks_logged"], "24h", g["n_forward_sl_24h_or_horizon"], "| gate", g["code"], "| last", meta_get("second_look_eval_last_result"))
        except Exception as e:
            print("second_look_eval: unavailable:", e)
    except Exception as e: print("paper-only extras: error:", e); bad = True
    for w in warn: print("WARN:", w)
    # Dec 17 2026 lock fix: fail loudly on duplicate daemons or a daemon writing a deleted/replaced database file
    # (on Dec 17 the heartbeat looked stale for hours because the collector was writing a deleted state.db).
    try:
        import proc_guard
        probs, summ = proc_guard.check("all")
        if probs:
            for pb in probs: print("proc-guard: ATTENTION", pb)
            print("proc-guard: counts", summ)
            bad = True
        else:
            print("proc-guard: OK", summ, "| no duplicates, no deleted/split database fds")
    except Exception as e:
        print("proc-guard: ERROR", type(e).__name__, e); bad = True
    return 1 if bad or age is None or age > 600 else 0
if __name__ == "__main__": sys.exit(main())
