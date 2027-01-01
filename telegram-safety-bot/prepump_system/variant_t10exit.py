#!/usr/bin/env python3
"""PAPER-ONLY side-by-side pack t10exit-v1 (Mike approved Nov 15 2026, 10:25 PM Pacific).

On the existing exit_v1 entries (prepump-v1 flags and matched random controls):
  * Filter: RugCheck top-10 holders ex-pool at +60 min <= 18.6% (same frozen cutoff as t10rf-v1 part A;
    NOT stacked with the rug filter — that combination stays in section 0b).
  * NEW default exit: whole position at the first poll at/after 30 minutes (T30m; vanished pair = 0).
  * Old default exit-v1 (tp30_s30) is kept as a comparison and is read from the existing exit_v1 outcomes
    (not re-simulated, not deleted).
  * Partial take-profit: sell 50% at 2x, remainder at the 30-minute mark or a -30% stop if it applies first.
    Scored on both filtered and unfiltered groups.
  * Fixed $100 notional per paper trade; sizing stays fixed until a filtered group shows positive EV
    after costs across at least 100 forward trades. This module never auto-resizes.

Also: launch-capture health (warn if unique mints fall below about 15,000/day pace) for the daily review.

Nothing posts, alerts, connects a wallet or trades. Frozen configs are not touched.
Commands: tick | report | export | status | launch_health
"""
import sys, csv, argparse, hashlib, fcntl, json
from common import *

NAME = "variant_t10exit"
LED = lambda: Ledger(NAME)
CFG_PATH = CODE / "variant_t10exit_config.json"
FROZEN_PATH = CODE / "frozen_hashes_t10exit.json"
LAUNCH_PACE_FLOOR = 15000

def vcfg(): return json.loads(CFG_PATH.read_text())
def cfg_hash(): return hashlib.sha256(CFG_PATH.read_bytes()).hexdigest()
def registered_ts(cfg=None): return parse_iso((cfg or vcfg())["registered_at"])

def sample_label(t0, cfg=None):
    cfg = cfg or vcfg(); reg = registered_ts(cfg)
    if t0 is not None and reg is not None and t0 > reg: return "forward"
    return "replay"

def top10_pass(v, cfg=None):
    cut = (cfg or vcfg())["filter"]["max_top10_ex_pool_pct"]
    return None if v is None else bool(float(v) <= cut)

def _top10(pool):
    r = db().execute("SELECT top10_ex_pool FROM enrich WHERE pool=? AND stage='S60'", (pool,)).fetchone()
    return None if r is None else r["top10_ex_pool"]

def ensure_snapshot(cfg=None):
    cfg = cfg or vcfg(); led = LED()
    if led.has("config_snapshot", cfg["version"]): return None
    return led.append("config_snapshot", cfg["version"], {
        "config": cfg, "sha256": cfg_hash(), "registered_at": cfg["registered_at"],
        "note": "Immutable copy of variant_t10exit_config.json at first run. Append-only; a change needs t10exit-v2 side by side."})

# ------------------------------------------------------------------ pure simulations
def _gone(o):
    return (o.get("pair") or "") == "GONE"

def _px(o, dead):
    """Mark price at this poll. 0 if the pair is gone or the pool is dead; None if unusable."""
    import exit_v1 as EV
    if _gone(o) or EV.is_dead_obs(o, dead): return 0.0
    px = o.get("price")
    return None if px is None or px <= 0 else px

def sim_t30m(entry, t0, hist, horizon_h, as_of, cfg=None):
    """Pure. New default: exit all at first poll at/after 30 minutes (15 min late at most). GONE = dead = 0.
    horizon_h is unused for the exit decision; later checkpoints copy this realized close."""
    import exit_v1 as EV
    cfg = cfg or vcfg()
    if not entry or entry <= 0: return None
    rule = cfg["default_rule"]; dead = cfg["dead_liq_usd"]
    hours, tol_min = rule["hours"], rule["tolerance_min"]
    t_exit = t0 + hours * 3600
    t_late = t_exit + tol_min * 60
    obs = [o for o in hist if t0 < o["ts"] <= t_late]
    for o in obs:
        if _gone(o):
            legs = [{"frac": 1.0, "ts": o["ts"], "px": 0.0, "reason": "dead"}]
            return EV._pack("closed", "dead", legs, t0, entry, _ecfg_for_pack(cfg), time_to=round((o["ts"] - t0) / 60.0, 2))
        if o["ts"] < t_exit: continue
        px = _px(o, dead)
        if px is None: continue
        kind = "dead" if px == 0.0 else "time_exit_30m"
        legs = [{"frac": 1.0, "ts": o["ts"], "px": px, "reason": kind}]
        return EV._pack("closed", kind, legs, t0, entry, _ecfg_for_pack(cfg), time_to=round((o["ts"] - t0) / 60.0, 2))
    if as_of < t_late: return None
    return None  # no usable poll in the 30-minute window (and 15-min tolerance)

def sim_half2x_t30m(entry, t0, hist, horizon_h, as_of, cfg=None):
    """Pure. Sell 50% at first 2x poll with liq>=$1k; remainder at 30-min mark or -30% stop. Dead/GONE first."""
    import exit_v1 as EV
    cfg = cfg or vcfg()
    if not entry or entry <= 0: return None
    rule = cfg["partial_rule"]; dead = cfg["dead_liq_usd"]
    hours, tol_min = rule["hours"], rule["tolerance_min"]
    t_exit = t0 + hours * 3600
    t_late = t_exit + tol_min * 60
    stop_px = entry * (1 - rule["stop"])
    target = entry * rule["mult"]
    min_liq = rule.get("min_liq_for_2x", 1000)
    rem, legs, sold1 = 1.0, [], False
    pack_cfg = _ecfg_for_pack(cfg)

    def close(kind, o, px):
        L = legs + [{"frac": rem, "ts": o["ts"], "px": px, "reason": kind}]
        # keep a single outcome name that records whether 2x was hit
        if sold1 and kind == "dead": kind = "hit_2x_then_dead"
        elif sold1 and kind == "stopped_-30": kind = "hit_2x_then_stopped_-30"
        elif sold1 and kind == "time_exit_30m": kind = "hit_2x_then_time_exit_30m"
        L[-1]["reason"] = {"hit_2x_then_dead": "dead", "hit_2x_then_stopped_-30": "stopped_-30",
                           "hit_2x_then_time_exit_30m": "time_exit_30m"}.get(kind, kind)
        return EV._pack("closed", kind, L, t0, entry, pack_cfg, time_to=round((o["ts"] - t0) / 60.0, 2))

    obs = [o for o in hist if t0 < o["ts"] <= t_late]
    for o in obs:
        if _gone(o) or EV.is_dead_obs(o, dead):
            return close("dead", o, 0.0)
        px = o.get("price")
        if px is None or px <= 0: continue
        if px <= stop_px:
            return close("stopped_-30", o, px)
        if (not sold1) and px >= target and (o.get("liq") is None or o.get("liq") >= min_liq):
            frac = rule["sell_frac_at_2x"]
            legs.append({"frac": frac, "ts": o["ts"], "px": px, "reason": "hit_2x"})
            rem = round(1 - frac, 6); sold1 = True
            if o["ts"] >= t_exit:
                return close("time_exit_30m", o, px)
            continue
        if o["ts"] >= t_exit:
            return close("time_exit_30m", o, px)
    if rem <= 1e-12:
        return EV._pack("closed", "hit_2x_then_time_exit_30m", legs, t0, entry, pack_cfg,
                        time_to=round((legs[-1]["ts"] - t0) / 60.0, 2))
    if as_of < t_late: return None
    return None

def _ecfg_for_pack(cfg):
    """exit_v1._pack reads haircuts from a cfg dict with the same keys."""
    return {"haircut_each_way": cfg["haircut_each_way"], "stress_haircut_each_way": cfg["stress_haircut_each_way"]}

# ------------------------------------------------------------------ classify + score
def classify_all(cfg=None):
    cfg = cfg or vcfg(); led = LED(); n = 0
    import exit_v1 as EV
    for e in EV.entries():
        eid = e["id"]
        if led.has("class", eid): continue
        d = e["data"]; pool = d.get("pool"); t0 = d.get("t0_unix")
        if not pool or t0 is None: continue
        t10 = _top10(pool); a = top10_pass(t10, cfg) is True
        led.append("class", eid, {
            "variant_version": cfg["version"], "of": d["of"], "ref": eid, "pool": pool, "mint": d.get("mint"),
            "for_flag": d.get("for_flag"), "t0": d.get("t0"), "t0_unix": t0, "sample": sample_label(t0, cfg),
            "exit_v1_source": d.get("source"), "top10_ex_pool": t10,
            "top10_cutoff_pct": cfg["filter"]["max_top10_ex_pool_pct"], "A_low_top10": a,
            "fresh_only_h1": d.get("fresh_only_h1"), "classified_at": iso(),
            "classified_before_6h_checkpoint": bool(now() < t0 + 6 * 3600),
            "outcome_blind": True, "paper_only": True,
            "note": "Entry-time data only (S60 RugCheck top-10 ex-pool). No price or outcome is read."}, ts=now())
        n += 1
    return n

def score_outcomes(cfg=None, as_of=None, budget_s=90):
    import exit_v1 as EV
    cfg = cfg or vcfg(); led = LED(); n = 0; as_of = as_of or now(); t_start = now()
    sims = (("t30m", sim_t30m), ("half2x_t30m", sim_half2x_t30m))
    max_h = 0.5  # both new rules close by 30 min + 15 min tolerance
    slack = cfg["default_rule"]["tolerance_min"] * 60 + 60
    for e in EV.entries():
        if now() - t_start > budget_s: break
        d = e["data"]; t0 = d.get("t0_unix"); entry = d.get("entry_price_paper"); mint = d.get("mint")
        if not t0 or not entry or not mint: continue
        import retired_variants as RV
        need = False
        for rule, _fn in sims:
            if RV.is_retired(rule, t0):
                continue
            for h in cfg["horizons_h"]:
                if not led.has("outcome", f"{e['id']}|{rule}|{EV.horizon_label(h, EV.ecfg())}"):
                    need = True
        if not need: continue
        hist = EV.load_hist(mint, t0, t0 + max_h * 3600 + slack + 3600)
        import retired_variants as RV
        for rule, fn in sims:
            if RV.is_retired(rule, t0):
                continue
            last_closed = None
            for h in cfg["horizons_h"]:
                oid = f"{e['id']}|{rule}|{EV.horizon_label(h, EV.ecfg())}"
                if led.has("outcome", oid):
                    continue
                if last_closed and last_closed["status"] == "closed":
                    res = dict(last_closed)
                else:
                    res = fn(entry, t0, hist, h, as_of, cfg)
                    if res is None: continue
                    if res["status"] == "closed": last_closed = res
                    elif not (as_of >= t0 + h * 3600 + cfg["wait_after_horizon_s"]):
                        continue
                row = dict(res)
                row.update({"of": d["of"], "ref": e["id"], "mint": mint, "pool": d.get("pool"), "t0": d["t0"],
                            "t0_unix": t0, "entry_price_paper": entry, "horizon_h": h,
                            "horizon": EV.horizon_label(h, EV.ecfg()), "rule": rule,
                            "source": d.get("source"), "age_at_flag_min": d.get("age_at_flag_min"),
                            "age_bucket": d.get("age_bucket"), "fresh_only_h1": d.get("fresh_only_h1"),
                            "sample": sample_label(t0, cfg), "paper_only": True})
                led.append("outcome", oid, row); n += 1
    return n

def tick(score=True, force=False, budget_s=90):
    if not score and not force: return None
    if not force and now() - float(meta_get("variant_t10exit_last_run", 0)) < 240: return None
    P.data.mkdir(parents=True, exist_ok=True)
    lk = open(P.data / ".variant_t10exit.lock", "a")
    try: fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError: return None
    try:
        cfg = vcfg(); ensure_snapshot(cfg)
        res = {"classified_new": classify_all(cfg), "outcomes_new": 0}
        if score: res["outcomes_new"] = score_outcomes(cfg, budget_s=budget_s)
        try: res["alarm"] = exit_results_alarm_tick()["alarm"]
        except Exception as e: res["alarm_error"] = type(e).__name__
        meta_set("variant_t10exit_last_run", now()); meta_set("variant_t10exit_last_result", json.dumps(res))
        return res
    finally:
        fcntl.flock(lk, fcntl.LOCK_UN); lk.close()


# ------------------------------------------------------------------ exit-results alarm (Dec 6 2026 plumbing fix; read by status.py and the nightly review via launch_health_md)
ALARM_MATURE_MIN = 75        # an entry is "matured" 75 min after t0 (30 min exit + 15 min tolerance + 30 min slack)
ALARM_WINDOW_H = 4           # look at entries that matured within the last 4 hours
ALARM_MIN_ENTRIES = 3        # need at least this many matured entries before it can fire (quiet market = no alarm)

def _tail_lines(path, nbytes):
    if not path.exists(): return []
    with open(path, "rb") as f:
        f.seek(0, 2); size = f.tell(); f.seek(max(0, size - nbytes)); return f.read().splitlines()[1:] if size > nbytes else f.read().splitlines()

def exit_results_health(as_of=None):
    """Pure-ish read-only check. Alarm = entries (flags/controls) exist that matured in the last 4h but NONE of them has a t30m result,
    or the dump-warning variant logged nothing for 3h+ while entries exist. Returns a dict with 'alarm' (bool) and plain-words 'msg'."""
    t = as_of or now(); out = {"checked_at": iso(t), "alarm": False, "problems": []}
    matured = {}
    for line in _tail_lines(P.ledgers / "exit_v1.jsonl", 3_000_000):
        if b'"type": "entry"' not in line: continue
        try: r = json.loads(line)
        except Exception: continue
        d = r.get("data") or {}; t0 = d.get("t0_unix")
        if not t0: continue
        mt = t0 + ALARM_MATURE_MIN * 60
        if t - ALARM_WINDOW_H * 3600 <= mt <= t: matured[r["id"]] = t0
    done = set(); last_out = None
    for line in _tail_lines(P.ledgers / f"{NAME}.jsonl", 6_000_000):
        if b'"type": "outcome"' not in line or b"|t30m|" not in line: continue
        try: r = json.loads(line)
        except Exception: continue
        rid = r.get("id") or ""
        done.add(rid.split("|t30m|")[0]); last_out = max(last_out or 0, r.get("ts_unix") or 0)
    if last_out:   # only entries that matured AFTER the latest t30m result can show "results stopped coming in"
        matured = {k: v0 for k, v0 in matured.items() if v0 + ALARM_MATURE_MIN * 60 > last_out}
    covered = sum(1 for k in matured if k in done)
    out.update({"entries_matured_since_last_result_4h": len(matured), "with_t30m_result": covered,
                "last_t30m_result": iso(last_out) if last_out else None,
                "last_t30m_result_age_h": round((t - last_out) / 3600, 2) if last_out else None})
    if len(matured) >= ALARM_MIN_ENTRIES and covered == 0:
        out["problems"].append(f"{len(matured)} flagged/control coins finished their first hour in the last {ALARM_WINDOW_H}h but none has a 30-minute exit result (last result logged {out['last_t30m_result'] or 'never'}); newly flagged coins are probably not getting a price check in the 30-45 minute window")
    # dump-warning variant: logging must continue while entries exist
    last_dw = None
    for line in _tail_lines(P.ledgers / "dumpwarn_exit.jsonl", 2_000_000):
        if b'"type": "outcome"' not in line: continue
        try: r = json.loads(line)
        except Exception: continue
        last_dw = max(last_dw or 0, r.get("ts_unix") or 0)
    out["last_dumpwarn_result"] = iso(last_dw) if last_dw else None
    if matured and last_dw is not None and t - last_dw > 3 * 3600:
        out["problems"].append(f"the dump-warning exit variant has logged no new result since {iso(last_dw)} while flagged coins exist")
    out["alarm"] = bool(out["problems"])
    out["msg"] = ("ALARM: " + "; ".join(out["problems"]) + ".") if out["alarm"] else (
        f"OK: {covered}/{len(matured)} entries that matured in the last {ALARM_WINDOW_H}h (after the latest result) have a 30-minute exit result; last t30m result {out['last_t30m_result'] or 'n/a'}; last dump-warning result {out['last_dumpwarn_result'] or 'n/a'}.")
    return out

def exit_results_alarm_tick():
    """Writes data/exit_results_alarm.json + meta; appends ONE line to progress_log.md when the alarm turns on or off (state change only)."""
    h = exit_results_health()
    P.data.mkdir(parents=True, exist_ok=True)
    (P.data / "exit_results_alarm.json").write_text(json.dumps(h, indent=1))
    prev = meta_get("exit_results_alarm_state"); cur = "ALARM" if h["alarm"] else "OK"
    meta_set("exit_results_alarm_state", cur); meta_set("exit_results_alarm_msg", h["msg"])
    if prev is not None and prev != cur or (prev is None and h["alarm"]):
        try:
            with open(CODE / "progress_log.md", "a") as f:
                f.write(f"\n- {iso()} exit-results alarm {cur}: {h['msg']}\n")
        except Exception: pass
    return h

# ------------------------------------------------------------------ launch-count health
def daily_unique_mints(con=None, as_of=None):
    """Unique mints by first collector discovered_ts, bucketed on the Pacific calendar date."""
    as_of = as_of or now()
    if con is None: con = db()
    rows = con.execute("SELECT mint, MIN(discovered_ts) AS ts FROM pools WHERE discovered_ts IS NOT NULL GROUP BY mint").fetchall()
    from collections import Counter
    counts = Counter()
    for r in rows:
        ts = r["ts"] if hasattr(r, "keys") else r[1]
        if ts is None: continue
        counts[datetime.datetime.fromtimestamp(ts, TZ).strftime("%Y-%m-%d")] += 1
    today = datetime.datetime.fromtimestamp(as_of, TZ)
    today_s = today.strftime("%Y-%m-%d")
    start = today.replace(hour=0, minute=0, second=0, microsecond=0)
    hours = max((today - start).total_seconds() / 3600.0, 0.0)
    out = []
    for d in sorted(counts):
        n = counts[d]
        complete = d < today_s
        rec = {"date": d, "n": n, "complete": complete}
        if d == today_s:
            rec["hours_elapsed"] = round(hours, 2)
            rec["pace"] = None if hours < 1 else round(n / hours * 24.0, 1)
        out.append(rec)
    if today_s not in counts:
        out.append({"date": today_s, "n": 0, "complete": False, "hours_elapsed": round(hours, 2),
                    "pace": None if hours < 1 else 0.0})
    return out

def launch_pace_warning(days=None, floor=LAUNCH_PACE_FLOOR, as_of=None):
    """A clear warning line if capture is below the ~15k/day pace, else ''. Pure given `days`."""
    days = days if days is not None else daily_unique_mints(as_of=as_of)
    if not days: return ""
    today = datetime.datetime.fromtimestamp(as_of or now(), TZ).strftime("%Y-%m-%d")
    completed = [d for d in days if d.get("complete")]
    last_two = completed[-2:]
    bad_done = [d for d in last_two if d["n"] < floor]
    today_row = next((d for d in days if d["date"] == today), None)
    today_low = bool(today_row and today_row.get("pace") is not None and today_row["pace"] < floor)
    if not bad_done and not today_low: return ""
    bits = []
    if today_low:
        bits.append(f"today ({today_row['date']}, still in progress, {today_row['hours_elapsed']}h elapsed) "
                    f"has {today_row['n']:,} unique mints, a pace of about {today_row['pace']:,.0f}/day")
    if bad_done:
        bits.append("completed day" + ("s" if len(bad_done) > 1 else "") + " below 15,000: " +
                    ", ".join(f"{d['date']} ({d['n']:,})" for d in bad_done))
    return ("**WARNING: collector launch capture is below the 15,000/day pace.** " +
            "; ".join(bits).capitalize() +
            ". Comparisons that need a large random set are less accurate until capture recovers.")

def launch_health_md(days=None, floor=LAUNCH_PACE_FLOOR, as_of=None):
    days = days if days is not None else daily_unique_mints(as_of=as_of)
    recent = days[-7:] if days else []
    line = "- Unique mints captured per Pacific day (collector first discovery): " + (
        ", ".join(f"{d['date']} {d['n']:,}" + ("" if d.get("complete") else f" so far, pace ~{d['pace']:,.0f}/day" if d.get("pace") is not None else " so far")
                  for d in recent) or "n/a")
    line += f". Floor for a healthy pace: {floor:,}/day.\n"
    warn = launch_pace_warning(days, floor, as_of)
    if warn:
        line += f"- {warn}\n"
    try:
        h = exit_results_health(as_of)
        line += (f"- **{h['msg']}**\n" if h["alarm"] else f"- Exit-results check: {h['msg']}\n")
    except Exception as e:
        line += f"- Exit-results check unavailable ({type(e).__name__}).\n"
    return line

# ------------------------------------------------------------------ report
def classes(): return {r["id"]: r["data"] for r in LED().rows("class")}

def outcome_rows(rule, typ=None, horizon_h=None, sample=None):
    rows = []
    for r in LED().rows("outcome"):
        d = r["data"]
        if d.get("rule") != rule: continue
        if typ is not None and d.get("of") != typ: continue
        if horizon_h is not None and d.get("horizon_h") != horizon_h: continue
        if sample is not None and d.get("sample") != sample: continue
        rows.append(d)
    return rows

ARMS = [
    ("flags_all", "All flags (unfiltered, same entries)", "flag", lambda c: True),
    ("flags_filtered", "**Filtered flags: top-10 holders ≤ 18.6%**", "flag", lambda c: c.get("A_low_top10")),
    ("controls_all", "Random matched controls (unfiltered)", "control", lambda c: True),
    ("controls_filtered", "Random controls passing the same top-10 filter", "control", lambda c: c.get("A_low_top10")),
    ("flags_failed", "diag: flags that FAIL the top-10 filter", "flag", lambda c: not c.get("A_low_top10")),
]

def _rows_for(rule, horizon_h, sample, cl):
    import exit_v1 as EV
    if rule == "exit-v1":
        rows = EV.outcome_rows("exit-v1", None, horizon_h, None)
        if sample is not None:
            rows = [r for r in rows if r.get("ref") in cl and cl[r["ref"]].get("sample") == sample]
        return rows
    return outcome_rows(rule, None, horizon_h, sample)

def arm_stats(rule="t30m", horizon_h=6, sample=None, cl=None, exclude_outliers=True):
    import exit_v1 as EV
    cl = cl if cl is not None else classes(); cfg = vcfg(); out = {}
    rows = _rows_for(rule, horizon_h, sample, cl)
    if exclude_outliers:
        rows, _ = EV.split_outliers(rows)
    stake = cfg["stake_per_trade"]
    for key, _lab, of, pred in ARMS:
        rs = [r for r in rows if r.get("of") == of and r.get("ref") in cl and pred(cl[r["ref"]])]
        st = EV.profit_stats(EV._rets(rs), stake)
        st["n_dead"] = sum(1 for r in rs if str(r.get("outcome") or "").endswith("dead") or r.get("outcome") == "dead")
        st["n_hit_2x"] = sum(1 for r in rs if "hit_2x" in str(r.get("outcome") or ""))
        out[key] = st
    return out

def _cell(st, vc):
    import exit_v1 as EV
    if not st or not st["n"]: return "n=0"
    star = "*" if st["n"] < vc["min_closed_directional"] else ("†" if st["n"] < vc["min_closed_for_result"] else "")
    return f"{EV._pct(st['ev'])} (n={st['n']}{star}; win {EV._pct(st['win_rate'], 0)}; dead {st['n_dead']}; P&L {EV._usd(st['cum_pnl'], 0)})"

def _diff(a, b):
    if not a or not b or not a["n"] or not b["n"] or a["ev"] is None or b["ev"] is None: return "-"
    return f"{(a['ev'] - b['ev']) * 100:+.1f} pts"

def sizing_gate(st_filtered, cfg=None):
    """Pure. Returns (passed: bool, text). Sizing never changes automatically."""
    cfg = cfg or vcfg(); need = cfg["sizing"]["min_trades_positive_ev"]
    n = (st_filtered or {}).get("n") or 0
    ev = (st_filtered or {}).get("ev")
    if ev is None or n < need:
        return False, (f"Sizing stays fixed at ${cfg['sizing']['usd_per_trade']:.0f} per paper trade "
                       f"(no compounding). The resize gate is a positive EV after 3% costs on at least {need} "
                       f"forward filtered-flag trades under the 30-minute default; now n={n}"
                       + (f", EV {ev*100:+.1f}%/trade." if ev is not None else ".")
                       + " This module will not auto-size up.")
    if ev > 0:
        return True, (f"Forward filtered flags under the 30-minute default now show EV {ev*100:+.1f}%/trade "
                      f"across n={n} (≥{need}). Sizing is still fixed at ${cfg['sizing']['usd_per_trade']:.0f} "
                      f"until Mike approves a change; this module will not auto-size up.")
    return False, (f"Forward filtered flags under the 30-minute default have n={n} (≥{need}) but EV is "
                   f"{ev*100:+.1f}%/trade, not yet positive. Sizing stays fixed at "
                   f"${cfg['sizing']['usd_per_trade']:.0f} per paper trade.")

def md_section(date=None, number="0c"):
    import exit_v1 as EV
    vc = vcfg(); cl = classes()
    s = f"## {number}. Side-by-side pack `{vc['version']}`: low top-10 filter + 30-minute default exit + partial 2x (PAPER ONLY)\n"
    s += (f"Mike approved {vc['approved_by_mike_at']} (Pacific); pre-registered {vc['registered_at']}. "
          f"Config `variant_t10exit_config.json` (separate from every frozen config, including exit-v1 and t10rf-v1; "
          f"sha256 `{cfg_hash()[:16]}…`). "
          f"**Filter:** prepump-v1 flags whose RugCheck top-10 holders ex-pool at +60 min is ≤ **{vc['filter']['max_top10_ex_pool_pct']}%** "
          "(unknown = not passed). Tracked next to the unfiltered flags on the same entries. "
          "This is the top-10 filter alone; the stacked top-10 + rug-filter track remains section 0b.\n\n"
          "**New default paper exit:** `t30m` — sell all at the first poll at or after 30 minutes (15 min late at most); "
          "a vanished pair is valued at 0. The previous default **exit-v1 / `tp30_s30`** is still tracked as a comparison "
          "on the same entries and is not deleted (those numbers are read from the existing exit_v1 outcomes). "
          "**Partial take-profit:** `half2x_t30m` was retired for new paper trades on Nov 29 2026 at 11:35 PM PT "
          "(Mike approved 'Do all'); historical rows are kept and still shown. "
          "The previous default **exit-v1 / tp30_s30** is likewise retired for new trades and remains the historical comparison.\n\n"
          f"Same $100 flat notional, 3% each-way costs, and 1h/6h/24h/7d checkpoints as section 0. "
          f"The 30-minute exits close by 30 minutes, so later checkpoints copy the same realized return. "
          f"`*` n<{vc['min_closed_directional']} = insufficient, `†` n<{vc['min_closed_for_result']} = preliminary. "
          "Trades over +900% are excluded from these averages (listed in section 0) and kept in the raw ledger.\n\n")
    s += f"{vc['sizing']['rule']}\n\n"
    if not cl: return s + "_No entries classified yet._\n"
    nf = {lab: sum(1 for c in cl.values() if c["sample"] == lab) for lab in ("forward", "replay")}
    nflag = {lab: sum(1 for c in cl.values() if c["sample"] == lab and c["of"] == "flag") for lab in nf}
    npass = {lab: sum(1 for c in cl.values() if c["sample"] == lab and c["of"] == "flag" and c.get("A_low_top10")) for lab in nf}
    s += "Classified entries: " + "; ".join(
        f"{lab} {nf[lab]} (flags {nflag[lab]}, flags passing top-10 filter {npass[lab]})" for lab in ("forward", "replay")
    ) + ".\n\n"
    rules = [("t30m", "t30m (default, 30-minute exit, still running)"),
             ("exit-v1", "exit-v1 tp30_s30 (OLD default, RETIRED for new trades, comparison from history)"),
             ("half2x_t30m", "half2x_t30m (RETIRED for new trades; history kept)")]
    samples = [("forward", "FORWARD (t0 after registration — the only evidence)"),
               ("replay", "REPLAY (t0 at or before registration — exploratory only, not evidence)")]
    summary = {}
    for samp, title in samples:
        if not nf[samp]:
            if samp == "forward":
                s += f"### {title}\n_No forward entries yet: forward evidence starts with flags whose +60 min snapshot is after {vc['registered_at']}._\n\n"
            continue
        body = []
        for h in (6, 24, 1, 168):
            for rname, _lab in rules:
                st = arm_stats(rname, h, samp, cl); summary[f"{samp}|{rname}|{h}h"] = st
                if not st["flags_all"]["n"]: continue
                body.append([_lab, EV.horizon_label(h), _cell(st["flags_filtered"], vc), _cell(st["flags_all"], vc),
                             _cell(st["controls_all"], vc), _cell(st["controls_filtered"], vc),
                             _diff(st["flags_filtered"], st["flags_all"]),
                             _diff(st["flags_filtered"], st["controls_all"]),
                             _diff(st["flags_filtered"], st["controls_filtered"])])
        s += f"### {title}\n"
        if not body:
            s += "_No scored checkpoints yet._\n\n"; continue
        s += EV._table(body, ["Rule", "Checkpoint", "Filtered flags (top-10 ≤ 18.6%)", "All flags",
                              "Random controls", "Random passing filter", "Filtered − all flags",
                              "Filtered − random", "Filtered − filtered random"]) + "\n"
        st6 = summary.get(f"{samp}|t30m|6h")
        if st6:
            dg = [[lab, _cell(st6[key], vc)] for key, lab, _o, _p in ARMS if key == "flags_failed"]
            s += "Flags that fail the top-10 filter (new default t30m, 6h, same sample; diagnostic only):\n\n" + EV._table(dg, ["Arm", "EV after 3% each way"]) + "\n"
        if samp == "forward" and st6 and st6["flags_filtered"]["n"]:
            _c, txt = EV.verdict(st6["flags_filtered"], EV.ecfg()); s += f"**Forward read (filtered flags, new default t30m, 6h):** {txt}\n\n"
            _ok, size_txt = sizing_gate(st6["flags_filtered"], vc); s += size_txt + "\n\n"
        if samp == "replay":
            s += "_Replay rows existed before this pack was pre-registered. They are shown so the plumbing can be checked; they are not out-of-sample evidence._\n\n"
    s += "Nothing here goes to the group, and nothing is traded, without Mike's approval. Profitability needs forward n ≥ 50, EV after costs > 0, and the filtered group beating random after costs on forward rows. Sizing stays fixed until the 100-trade positive-EV gate above, and even then only if Mike approves a change.\n"
    return s

def export_csv():
    cl = classes(); n = 0
    cols = ["ref", "of", "sample", "exit_v1_source", "pool", "mint", "t0", "top10_ex_pool", "top10_cutoff_pct",
            "A_low_top10", "fresh_only_h1", "classified_at", "classified_before_6h_checkpoint"]
    with open(P.exports / "variant_t10exit_classes.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore"); w.writeheader()
        for c in cl.values(): w.writerow(c); n += 1
    ocols = ["rule", "horizon", "horizon_h", "of", "ref", "sample", "source", "pool", "mint", "t0",
             "entry_price_paper", "status", "outcome", "gross_ret", "net_ret", "net_ret_stress",
             "time_to_outcome_min", "paper_only"]
    with open(P.exports / "variant_t10exit_outcomes.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=ocols, extrasaction="ignore"); w.writeheader()
        for r in LED().rows("outcome"):
            w.writerow(r["data"])
    return n

def frozen_check():
    try:
        fz = json.loads(FROZEN_PATH.read_text()); bad = [f for f, h in fz["files"].items() if hashlib.sha256((CODE / f).read_bytes()).hexdigest() != h]
        return (not bad), ("OK" if not bad else f"CHANGED {bad}")
    except Exception as e:
        return False, f"could not check: {e}"

def status():
    ok, n, head, err = LED().verify(); cl = classes()
    import exit_v1 as EV
    n_ent = len(EV.entries()); last = meta_get("variant_t10exit_last_run")
    fok, fdet = frozen_check()
    n_out = sum(1 for _ in LED().rows("outcome"))
    return {"ok": ok, "rows": n, "head": head, "err": err, "classified": len(cl), "outcomes": n_out,
            "exit_v1_entries": n_ent,
            "flags_pass": sum(1 for c in cl.values() if c["of"] == "flag" and c.get("A_low_top10")),
            "forward": sum(1 for c in cl.values() if c["sample"] == "forward"),
            "last_run_s": int(now() - float(last)) if last else None, "cfg_sha256": cfg_hash(),
            "config_frozen": fdet, "config_ok": fok, "last_result": meta_get("variant_t10exit_last_result")}

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", default="status", choices=["tick", "report", "export", "status", "launch_health"])
    a = ap.parse_args()
    if a.cmd == "tick": print(json.dumps(tick(force=True, budget_s=240), default=str))
    elif a.cmd == "report": tick(force=True, budget_s=240); print(md_section())
    elif a.cmd == "export": print(export_csv())
    elif a.cmd == "launch_health":
        days = daily_unique_mints(); print(launch_health_md(days)); print(json.dumps(days[-10:], indent=1))
    else: print(json.dumps(status(), indent=1, default=str))
