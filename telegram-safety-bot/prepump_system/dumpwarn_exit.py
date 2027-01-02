#!/usr/bin/env python3
"""PAPER-ONLY dump-warning exit (dumpwarn-exit-v1).

Mike approved Nov 29 2026, 11:23 PM Pacific ("Do all").

On the existing exit_v1 entries (prepump-v1 flags and matched random controls):
  * Hold the position and exit at the first topholder_dump_rpc warning after entry
    (live wallet balance checks from rugwarn-v1).
  * If no warning fires, exit at the first poll at or after 6 hours (20 min late at most).
  * Vanished pair or liquidity under $1,000 is dead and valued at 0.
  * 3% each-way cost assumption, $100 flat notional.
  * Official evidence is FORWARD only (t0 strictly after registered_at).

Nothing posts, alerts, connects a wallet or trades. Frozen configs are not touched.
Commands: tick | report | export | status
"""
import sys, csv, argparse, hashlib, fcntl, json
from common import *

NAME = "dumpwarn_exit"
LED = lambda: Ledger(NAME)
CFG_PATH = CODE / "dumpwarn_exit_config.json"
FROZEN_PATH = CODE / "frozen_hashes_dumpwarn.json"
SIGNAL = "topholder_dump_rpc"

def vcfg(): return json.loads(CFG_PATH.read_text())
def cfg_hash(): return hashlib.sha256(CFG_PATH.read_bytes()).hexdigest()
def registered_ts(cfg=None): return parse_iso((cfg or vcfg())["registered_at"])

def sample_label(t0, cfg=None):
    cfg = cfg or vcfg(); reg = registered_ts(cfg)
    if t0 is not None and reg is not None and t0 > reg: return "forward"
    return "replay"

def frozen_check():
    fz = json.loads(FROZEN_PATH.read_text())
    ok = fz["files"]["dumpwarn_exit_config.json"] == cfg_hash()
    return ok, fz["files"]["dumpwarn_exit_config.json"]

def ensure_snapshot(cfg=None):
    cfg = cfg or vcfg(); led = LED()
    if led.has("config_snapshot", cfg["version"]): return None
    return led.append("config_snapshot", cfg["version"], {
        "config": cfg, "sha256": cfg_hash(), "registered_at": cfg["registered_at"],
        "note": "Immutable copy of dumpwarn_exit_config.json at first run. Append-only; a change needs dumpwarn-exit-v2 side by side."})

def _ecfg_for_pack(cfg):
    return {"haircut_each_way": cfg["haircut_each_way"], "stress_haircut_each_way": cfg["stress_haircut_each_way"]}

def _gone(o):
    return (o.get("pair") or "") == "GONE"

def _px(o, dead):
    import exit_v1 as EV
    if _gone(o) or EV.is_dead_obs(o, dead): return 0.0
    px = o.get("price")
    return None if px is None or px <= 0 else px

# ------------------------------------------------------------------ warnings (rugwarn ledger, read-only)
_WARN_CACHE = {"mtime": None, "by_mint": None}

def dump_warnings_index(path=None, rows=None):
    """mint -> list of topholder_dump_rpc warning dicts, sorted by t_warn_unix.

    `rows` is an optional iterable of already-parsed warning data dicts (tests).
    Live path reads the append-only rugwarn ledger and never writes it.
    """
    if rows is not None:
        by = {}
        for d in rows:
            if (d or {}).get("signal") != SIGNAL: continue
            mint, t = d.get("mint"), d.get("t_warn_unix")
            if mint and t is not None:
                by.setdefault(mint, []).append(d)
        for mint in by:
            by[mint].sort(key=lambda x: x["t_warn_unix"])
        return by
    path = path or (P.ledgers / "rugwarn.jsonl")
    mtime = path.stat().st_mtime if path.exists() else 0
    if _WARN_CACHE["mtime"] == mtime and _WARN_CACHE["by_mint"] is not None:
        return _WARN_CACHE["by_mint"]
    by = {}
    if path.exists():
        with open(path) as f:
            for line in f:
                try:
                    r = json.loads(line)
                except Exception:
                    continue
                if r.get("type") != "warning": continue
                d = r.get("data") or {}
                if d.get("signal") != SIGNAL: continue
                mint, t = d.get("mint"), d.get("t_warn_unix")
                if mint and t is not None:
                    by.setdefault(mint, []).append(d)
    for mint in by:
        by[mint].sort(key=lambda x: x["t_warn_unix"])
    _WARN_CACHE["mtime"] = mtime
    _WARN_CACHE["by_mint"] = by
    return by

def first_dump_warning(mint, t0, index=None):
    """First topholder_dump_rpc warning with t_warn_unix strictly after entry t0."""
    if not mint or t0 is None: return None
    for d in (index if index is not None else dump_warnings_index()).get(mint, []):
        if d.get("t_warn_unix") is not None and d["t_warn_unix"] > t0:
            return d
    return None

# ------------------------------------------------------------------ pure simulation
def sim_dumpwarn(entry, t0, hist, horizon_h, as_of, cfg=None, warning=None):
    """Pure. Exit all at first poll at/after the dump warning, else at 6h. GONE/dead = 0.

    horizon_h caps how far we look: a 6h time-exit must not be copied back into the 1h bucket.
    Later checkpoints (24h, 7d) may reuse the realized 6h close. Dead or dump-warning closes
    that already happened by this checkpoint still count.
    warning: first topholder_dump_rpc after t0, or None.
    Returns None if the trade is still open at this checkpoint (as_of has not passed the
    relevant late window and no closing poll has been seen).
    """
    import exit_v1 as EV
    cfg = cfg or vcfg()
    if not entry or entry <= 0: return None
    rule = cfg["rule"]; dead = cfg["dead_liq_usd"]
    hours, tol_min = rule["hours"], rule["tolerance_min"]
    h = hours if horizon_h is None else float(horizon_h)
    t_time = t0 + hours * 3600
    t_time_late = t_time + tol_min * 60
    t_horizon = t0 + h * 3600
    t_horizon_late = t_horizon + tol_min * 60
    t_warn = (warning or {}).get("t_warn_unix") if warning else None
    t_warn_late = (t_warn + tol_min * 60) if t_warn else None
    # Only look as far as this checkpoint (and never past the rule's 6h late window).
    t_late = min(t_time_late, t_horizon_late)
    pack_cfg = _ecfg_for_pack(cfg)

    def close(kind, o, px):
        legs = [{"frac": 1.0, "ts": o["ts"], "px": px, "reason": kind}]
        return EV._pack("closed", kind, legs, t0, entry, pack_cfg,
                        time_to=round((o["ts"] - t0) / 60.0, 2))

    obs = [o for o in hist if t0 < o["ts"] <= t_late]
    for o in obs:
        if _gone(o) or EV.is_dead_obs(o, dead):
            return close("dead", o, 0.0)
        px = _px(o, dead)
        if px is None: continue
        if px == 0.0:
            return close("dead", o, 0.0)
        # Conservative same-poll order: dead (above), then dump warning, then 6h time exit.
        if t_warn is not None and o["ts"] >= t_warn:
            kind = "dead" if px == 0.0 else "dump_warning_exit"
            return close(kind, o, px)
        # The 6h time exit only applies at checkpoints at or after the rule horizon.
        if h >= hours and o["ts"] >= t_time:
            kind = "dead" if px == 0.0 else "time_exit_6h"
            return close(kind, o, px)

    if as_of < t_late:
        return None  # still open
    return None  # no usable poll in the window


def score_outcomes(cfg=None, as_of=None, budget_s=90, warn_index=None):
    import exit_v1 as EV
    cfg = cfg or vcfg(); led = LED(); n = 0; as_of = as_of or now(); t_start = now()
    max_h = cfg["rule"]["hours"]
    slack = cfg["rule"]["tolerance_min"] * 60 + 60
    index = warn_index if warn_index is not None else dump_warnings_index()
    for e in EV.entries():
        if now() - t_start > budget_s: break
        d = e["data"]; t0 = d.get("t0_unix"); entry = d.get("entry_price_paper"); mint = d.get("mint")
        if not t0 or not entry or not mint: continue
        need = False
        for h in cfg["horizons_h"]:
            if not led.has("outcome", f"{e['id']}|dumpwarn_t6h|{EV.horizon_label(h, EV.ecfg())}"):
                need = True
        if not need: continue
        hist = EV.load_hist(mint, t0, t0 + max_h * 3600 + slack + 3600)
        warning = first_dump_warning(mint, t0, index)
        last_closed = None
        for h in cfg["horizons_h"]:
            oid = f"{e['id']}|dumpwarn_t6h|{EV.horizon_label(h, EV.ecfg())}"
            if led.has("outcome", oid):
                continue
            if last_closed and last_closed["status"] == "closed":
                # Copy the realized close forward only (6h close may fill 24h/7d).
                # Never copy a later close backward into an earlier checkpoint.
                close_min = last_closed.get("time_to_outcome_min")
                if close_min is not None and close_min > h * 60.0 + cfg["rule"]["tolerance_min"]:
                    continue
                res = dict(last_closed)
            else:
                res = sim_dumpwarn(entry, t0, hist, h, as_of, cfg, warning=warning)
                if res is None: continue
                if res["status"] == "closed": last_closed = res
                elif not (as_of >= t0 + h * 3600 + cfg["wait_after_horizon_s"]):
                    continue
            row = dict(res)
            row.update({"of": d["of"], "ref": e["id"], "mint": mint, "pool": d.get("pool"), "t0": d["t0"],
                        "t0_unix": t0, "entry_price_paper": entry, "horizon_h": h,
                        "horizon": EV.horizon_label(h, EV.ecfg()), "rule": "dumpwarn_t6h",
                        "source": d.get("source"), "age_at_flag_min": d.get("age_at_flag_min"),
                        "age_bucket": d.get("age_bucket"), "fresh_only_h1": d.get("fresh_only_h1"),
                        "sample": sample_label(t0, cfg), "paper_only": True,
                        "warning_id": (warning or {}).get("warning_id") or (warning or {}).get("t_warn"),
                        "t_warn_unix": (warning or {}).get("t_warn_unix"),
                        "signal": SIGNAL if warning else None})
            led.append("outcome", oid, row); n += 1
    return n

def tick(score=True, force=False, budget_s=90):
    if not score and not force: return None
    if not force and now() - float(meta_get("dumpwarn_exit_last_run", 0)) < 240: return None
    P.data.mkdir(parents=True, exist_ok=True)
    lk = open(P.data / ".dumpwarn_exit.lock", "a")
    try: fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError: return None
    try:
        cfg = vcfg(); ensure_snapshot(cfg)
        res = {"outcomes_new": 0}
        if score: res["outcomes_new"] = score_outcomes(cfg, budget_s=budget_s)
        meta_set("dumpwarn_exit_last_run", now()); meta_set("dumpwarn_exit_last_result", json.dumps(res))
        return res
    finally:
        fcntl.flock(lk, fcntl.LOCK_UN); lk.close()

# ------------------------------------------------------------------ reporting
def outcome_rows(typ=None, horizon_h=None, sample=None):
    out = []
    for r in LED().rows("outcome"):
        d = r["data"]
        if typ and d.get("of") != typ: continue
        if horizon_h is not None and d.get("horizon_h") != horizon_h: continue
        if sample and d.get("sample") != sample: continue
        out.append(d)
    return out

def _arm_stats(rows, cfg=None):
    import exit_v1 as EV
    cfg = cfg or vcfg()
    closed = [r for r in rows if r.get("status") == "closed" and r.get("net_ret") is not None]
    # exclude +900% glitches the same way exit_v1 / t10exit do
    keep, _excl = [], []
    for r in closed:
        if EV.is_outlier_row(r) if hasattr(EV, "is_outlier_row") else abs(r.get("net_ret") or 0) > 9:
            _excl.append(r)
        else:
            keep.append(r)
    return EV.profit_stats([r["net_ret"] for r in keep], cfg.get("stake_per_trade", 100)) | {
        "n": len(keep), "n_raw": len(closed), "n_excluded": len(_excl),
        "n_dump_exit": sum(1 for r in keep if r.get("outcome") == "dump_warning_exit"),
        "n_time_exit": sum(1 for r in keep if r.get("outcome") == "time_exit_6h"),
        "n_dead": sum(1 for r in keep if r.get("outcome") == "dead"),
    }

def _cell(st, cfg):
    import exit_v1 as EV
    if not st or not st.get("n"):
        return "n=0"
    mark = ""
    if st["n"] < cfg["min_closed_directional"]: mark = "*"
    elif st["n"] < cfg["min_closed_for_result"]: mark = "†"
    ev, win, pnl = st.get("ev"), st.get("win_rate"), st.get("cum_pnl")
    ev_s = "n/a" if ev is None else f"{ev*100:.1f}%"
    win_s = "" if win is None else f"; win {win*100:.0f}%"
    pnl_s = "" if pnl is None else f"; P&L ${pnl:,.0f}"
    return f"{ev_s} (n={st['n']}{mark}{win_s}{pnl_s})"

def md_section(date=None, number="0d"):
    import exit_v1 as EV
    cfg = vcfg()
    s = (f"## {number}. Dump-warning exit `{cfg['version']}` (PAPER ONLY)\n"
         f"Mike approved {cfg['approved_by_mike_at']} (Pacific); pre-registered {cfg['registered_at']}. "
         f"New file `dumpwarn_exit_config.json` (sha256 `{cfg_hash()[:16]}…`); no frozen config was edited. "
         f"**Rule:** hold, then exit the whole position at the first poll at or after the first "
         f"`topholder_dump_rpc` warning (live wallet balance check) after the +60 min entry; "
         f"if no warning fires, exit at the first poll at or after **6 hours** (20 min late at most). "
         f"A vanished pair or liquidity under $1,000 is valued at 0. Same 3% each-way costs and $100 "
         f"notional as section 0 / 0c. Official evidence is **FORWARD only**. Replay is exploratory.\n\n"
         f"Reported next to the 30-minute exit (`t30m`) and matched random controls on the same exit_v1 universe. This rule's max hold is 6 hours, so a later checkpoint is the same 6h close. A 1h column is not shown, because a 6h time-exit must not be copied backward.\n\n")
    samples = [("forward", "FORWARD (t0 after registration — the only evidence)"),
               ("replay", "REPLAY (t0 at or before registration — exploratory only, not evidence)")]
    try:
        import variant_t10exit as TX
        t30_ok = True
    except Exception:
        TX = None; t30_ok = False
    for samp, title in samples:
        body = []
        # Official checkpoint is 6h (the rule's max hold). Do not show 1h from earlier
        # ticks that copied the 6h close backward; 24h/7d equal the 6h close.
        h = 6
        flags = [r for r in outcome_rows("flag", h, samp)]
        ctrls = [r for r in outcome_rows("control", h, samp)]
        st_f = _arm_stats(flags, cfg)
        st_c = _arm_stats(ctrls, cfg)
        t30_f = t30_c = "n/a"
        if t30_ok:
            try:
                t30 = TX.arm_stats("t30m", h, samp)
                t30_f = _cell(t30["flags_all"], cfg) if t30 and t30.get("flags_all") else "n/a"
                t30_c = _cell(t30["controls_all"], cfg) if t30 and t30.get("controls_all") else "n/a"
            except Exception:
                pass
        early = [r for r in flags if (r.get("time_to_outcome_min") or 1e99) <= 60.0
                 and r.get("status") == "closed"]
        early_n = sum(1 for r in early if not (
            abs(r.get("net_ret") or 0) > 9
        ))
        if st_f["n"] or st_c["n"]:
            body.append([EV.horizon_label(h), _cell(st_f, cfg), _cell(st_c, cfg), t30_f, t30_c,
                         f"{st_f.get('n_dump_exit', 0)} dump-warning / {st_f.get('n_time_exit', 0)} 6h / {st_f.get('n_dead', 0)} dead (flags); {early_n} already closed by 1h"])
        s += f"### {title}\n"
        if not body:
            if samp == "forward":
                s += f"_No forward dump-warning-exit results yet. Forward evidence starts with entries whose t0 is after {cfg['registered_at']}._\n\n"
            else:
                s += "_No replay rows scored yet._\n\n"
            continue
        s += EV._table(body, ["Checkpoint", "Dump-warning exit, flags", "Dump-warning exit, random",
                              "t30m, flags", "t30m, random", "Dump-warning exit reasons (flags)"]) + "\n"
        if samp == "replay":
            s += "_Replay rows existed before this exit was pre-registered. They are shown so the plumbing can be checked; they are not out-of-sample evidence._\n\n"
        else:
            s += "\n"
    s += "Nothing here goes to the group, and nothing is traded, without Mike's approval. Paper only.\n"
    return s

def export_csv():
    ocols = ["rule", "horizon", "horizon_h", "of", "ref", "sample", "source", "pool", "mint", "t0",
             "entry_price_paper", "status", "outcome", "gross_ret", "net_ret", "net_ret_stress",
             "time_to_outcome_min", "t_warn_unix", "signal", "paper_only"]
    P.exports.mkdir(parents=True, exist_ok=True)
    with open(P.exports / "dumpwarn_exit_outcomes.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=ocols, extrasaction="ignore"); w.writeheader()
        for r in LED().rows("outcome"):
            w.writerow(r["data"])

def status():
    ok, hh = frozen_check()
    n_out = sum(1 for _ in LED().rows("outcome"))
    n_fwd = sum(1 for r in LED().rows("outcome") if r["data"].get("sample") == "forward")
    last = meta_get("dumpwarn_exit_last_run")
    last_s = int(now() - float(last)) if last else None
    return {"config_ok": ok, "config_frozen": "OK" if ok else "CHANGED",
            "outcomes": n_out, "forward": n_fwd, "last_run_s": last_s,
            "last_result": meta_get("dumpwarn_exit_last_result")}

def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", nargs="?", default="status", choices=["tick", "report", "export", "status"])
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    if a.cmd == "tick":
        print(tick(force=True if a.force else False) or "skipped")
    elif a.cmd == "report":
        print(md_section())
    elif a.cmd == "export":
        export_csv(); print("exported")
    else:
        print(json.dumps(status(), indent=2, default=str))

if __name__ == "__main__":
    main()
