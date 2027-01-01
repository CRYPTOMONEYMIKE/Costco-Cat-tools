#!/usr/bin/env python3
"""Component 13: PRIVATE, PAPER-ONLY 'caller cluster' observation (callercluster-v1).

Mike approved suggestion 4 (Nov 10, 2026): any new coin pushed by 8 or more known
repeat callers within 15 minutes of launch is logged as a NEUTRAL observation.
This is NOT a scam verdict and NOT an automatic Red Flag. We log a baseline and
follow up at 1h / 6h / 24h / 7d, compare with random-control coins, and only
share numbers after Mike approves the data.

Thresholds are pre-registered in callercluster_config.json (frozen). Do not tune
them on results; bump the version and evaluate side by side instead.

Commands: tick | tick_now | backfill | report | export | status
"""
import sys, csv, argparse, fcntl
from common import *
import outcomes, caller_timing

LED = lambda: Ledger("callercluster")
CFG_PATH = CODE / "callercluster_config.json"

def ccfg():
    return json.loads(CFG_PATH.read_text())

# ------------------------------------------------------------------ roster + posts

def known_repeat_handles():
    """Lowercased handles on the known repeat-caller roster. See callercluster_config.json."""
    out = set()
    rc = CODE.parent / "research_work" / "repeat_callers.json"
    try:
        d = json.loads(rc.read_text())
        if isinstance(d, dict):
            out.update(h.lower() for h in d.keys() if h)
    except Exception:
        pass
    p = P.data / "caller_scores.json"
    try:
        min_n = load_config()["caller"]["min_posts_listed"]
        sc = json.loads(p.read_text()) if p.exists() else {"callers": []}
        for c in sc.get("callers") or []:
            if c.get("n", 0) >= min_n and c.get("handle"):
                out.add(c["handle"].lower())
    except Exception:
        pass
    return out

def load_posts():
    """Forward-ingested caller posts from the caller_timing ledger (one dict per row)."""
    out = []
    try:
        for r in caller_timing.LED().rows("post"):
            d = r["data"]
            if d.get("mint") and d.get("handle") and d.get("post_ts"):
                out.append(d)
    except Exception:
        pass
    return out

def first_posts_by_handle(posts, known=None):
    """Earliest post per known-repeat handle (case-insensitive). Unknown handles dropped."""
    known = known if known is not None else known_repeat_handles()
    first = {}
    for p in posts:
        h = (p.get("handle") or "").lower()
        if not h or h not in known: continue
        ts = p.get("post_ts")
        if ts is None: continue
        cur = first.get(h)
        if cur is None or ts < cur["post_ts"]:
            first[h] = p
    return first

def earliest_cluster(first_by_handle, min_callers=8, window_s=15 * 60):
    """Pure function. Return the earliest 15-min window that first reaches min_callers distinct handles.

    Result: {t0, window_start, members, n} where t0 is the post_ts of the Nth unique handle
    in that window (the moment the observation triggers). None if no such window.
    """
    items = sorted(first_by_handle.values(), key=lambda p: p["post_ts"])
    n = len(items)
    if n < min_callers: return None
    best = None
    j = 0
    for i in range(n):
        if j < i: j = i
        while j < n and items[j]["post_ts"] - items[i]["post_ts"] <= window_s:
            if (j - i + 1) >= min_callers:
                t0 = items[i + min_callers - 1]["post_ts"]
                members = items[i:j + 1]
                rec = {"t0": t0, "window_start": items[i]["post_ts"], "window_end": items[j]["post_ts"],
                       "members": members, "n": len(members)}
                if best is None or rec["t0"] < best["t0"] or (rec["t0"] == best["t0"] and rec["window_start"] < best["window_start"]):
                    best = rec
                break
            j += 1
    return best

def near_launch(t0, created_ts, pre_slack_s=15 * 60, post_s=15 * 60):
    """True if t0 is inside [created - pre_slack, created + post]. None if launch time unknown."""
    if created_ts is None or t0 is None: return None
    return (created_ts - pre_slack_s) <= t0 <= (created_ts + post_s)

def launch_ts(mint):
    r = db().execute("SELECT MIN(created_ts) c FROM pools WHERE mint=?", (mint,)).fetchone()
    if r and r["c"]: return r["c"]
    r = db().execute("SELECT created_ts FROM watch WHERE mint=?", (mint,)).fetchone()
    if r and r["created_ts"]: return r["created_ts"]
    return None

# ------------------------------------------------------------------ baseline snapshot (read-only on market tables)

def _closest_price(mint, t0, after_s=1800, before_s=900):
    rows = db().execute("SELECT ts, price, liq, pair FROM prices WHERE mint=? AND ts BETWEEN ? AND ? AND (price IS NOT NULL OR pair='GONE') ORDER BY ts",
                        (mint, t0 - before_s, t0 + after_s)).fetchall()
    if not rows: return None
    # prefer at-or-after t0, else the last before
    after = [r for r in rows if r["ts"] >= t0 and r["price"]]
    if after: r = after[0]; return {"ts": r["ts"], "price": r["price"], "liq": r["liq"], "pair": r["pair"], "source": "prices"}
    before = [r for r in rows if r["ts"] <= t0 and r["price"]]
    if before: r = before[-1]; return {"ts": r["ts"], "price": r["price"], "liq": r["liq"], "pair": r["pair"], "source": "prices"}
    return None

def _snap_at(mint, t0, after_s=1800, before_s=900):
    rows = db().execute("""SELECT s.ts, s.stage, COALESCE(s.dx_price, s.price) price, COALESCE(s.dx_liq, s.liq) liq, s.fdv, s.dx_pair, p.pool, p.name
        FROM snapshots s JOIN pools p ON p.pool=s.pool
        WHERE p.mint=? AND s.missed=0 AND COALESCE(s.dx_price, s.price) IS NOT NULL AND s.ts BETWEEN ? AND ? ORDER BY s.ts""",
        (mint, t0 - before_s, t0 + after_s)).fetchall()
    if not rows: return None
    after = [r for r in rows if r["ts"] >= t0]
    r = after[0] if after else rows[-1]
    return {k: r[k] for k in r.keys()}

def _holders_at(mint, t0):
    r = db().execute("SELECT ts, holders, top10_ex_pool FROM holder_hist WHERE mint=? AND holders IS NOT NULL ORDER BY ABS(ts - ?) LIMIT 1", (mint, t0)).fetchone()
    if r: return {"holders": r["holders"], "top10_ex_pool": r["top10_ex_pool"], "ts": r["ts"], "source": "holder_hist", "lag_min": round((r["ts"] - t0) / 60, 1)}
    r = db().execute("""SELECT e.ts, e.holders, e.top10_ex_pool, e.lp_locked_pct, e.rugged, e.pool FROM enrich e JOIN pools p ON p.pool=e.pool
        WHERE p.mint=? AND e.holders IS NOT NULL ORDER BY ABS(e.ts - ?) LIMIT 1""", (mint, t0)).fetchone()
    if r: return {"holders": r["holders"], "top10_ex_pool": r["top10_ex_pool"], "lp_locked_pct": r["lp_locked_pct"], "rugged": r["rugged"],
                  "ts": r["ts"], "source": "enrich", "lag_min": round((r["ts"] - t0) / 60, 1)}
    return None

def _rugfilter_snapshot(mint, t0):
    """Read-only: existing rugfilter class for this mint, else a point-in-time classify from enrich (not written to the rugfilter ledger)."""
    try:
        import rugfilter
        classes = rugfilter.classes()
        pools = [r["pool"] for r in db().execute("SELECT pool FROM pools WHERE mint=?", (mint,)).fetchall()]
        for pool in pools:
            c = classes.get(pool)
            if c:
                lag = None
                if c.get("classified_at"):
                    cts = parse_iso(c["classified_at"]); lag = round((cts - t0) / 60, 1) if cts else None
                return {"source": "rugfilter_ledger", "pool": pool, "variants": c.get("variants"), "F1": c.get("F1"), "F2": c.get("F2"), "F3": c.get("F3"),
                        "lp_locked_pct": c.get("lp_locked_pct"), "creator_pct": c.get("creator_pct"), "bot_share": c.get("bot_share"),
                        "classified_at_lag_min": lag,
                        "note": "existing outcome-blind rugfilter class; not re-classified"}
        # point-in-time from earliest enrich-capable pool, without appending to rugfilter.jsonl
        for pool in pools:
            row = {"pool": pool, "mint": mint}
            snap = rugfilter.classify_system(row, rugfilter.fcfg())
            if snap.get("enrich_present"):
                snap["source"] = "point_in_time_enrich"
                snap["pool"] = pool
                snap["note"] = "computed from stored enrich at detection time; not written to the rugfilter ledger"
                return snap
    except Exception as e:
        return {"source": "unavailable", "reason": type(e).__name__}
    return {"source": "unavailable", "reason": "no_class_and_no_enrich"}

def _watch_row(mint):
    r = db().execute("SELECT * FROM watch WHERE mint=?", (mint,)).fetchone()
    return {k: r[k] for k in r.keys()} if r else None

def baseline_snapshot(mint, t0, cluster_posts=()):
    """Price, mcap, liquidity, holders, rug-filter result at/near t0. Records source and lag; never invents values."""
    px = _closest_price(mint, t0)
    snap = _snap_at(mint, t0)
    w = _watch_row(mint)
    price = liq = fdv = pair = pool = symbol = None
    source = None; src_ts = None
    if px:
        price, liq, pair, source, src_ts = px["price"], px["liq"], px.get("pair"), px["source"], px["ts"]
    if (price is None or liq is None) and snap:
        if price is None:
            price, source, src_ts = snap["price"], f"snapshot:{snap['stage']}", snap["ts"]
        if liq is None: liq = snap["liq"]
        fdv = snap.get("fdv"); pair = pair or snap.get("dx_pair"); pool = snap.get("pool"); symbol = snap.get("name")
    if price is None and w and w.get("first_price") and w.get("first_ts") and abs(w["first_ts"] - t0) <= 1800:
        price, source, src_ts = w["first_price"], "watch.first_price", w["first_ts"]
        pool = pool or w.get("pool"); symbol = symbol or w.get("symbol")
    # ingest-time prices on the cluster posts (may share a batched later quote; lag is recorded)
    if price is None:
        quoted = [p for p in cluster_posts if p.get("price_at_ingest")]
        if quoted:
            q = min(quoted, key=lambda p: abs((p.get("ingest_ts") or p["post_ts"]) - t0))
            price = q["price_at_ingest"]; liq = liq if liq is not None else q.get("liq")
            source, src_ts = "post.price_at_ingest", q.get("ingest_ts") or q["post_ts"]
    if fdv is None and snap: fdv = snap.get("fdv")
    if w:
        pool = pool or w.get("pool"); symbol = symbol or w.get("symbol")
    holders = _holders_at(mint, t0)
    rug = _rugfilter_snapshot(mint, t0)
    return {
        "price": price, "liq": liq, "fdv": fdv, "mcap": fdv, "pair": pair, "pool": pool, "symbol": symbol,
        "price_source": source, "price_ts": iso(src_ts) if src_ts else None,
        "price_lag_min": round((src_ts - t0) / 60, 1) if src_ts else None,
        "holders": (holders or {}).get("holders"), "holders_source": (holders or {}).get("source"),
        "holders_lag_min": (holders or {}).get("lag_min"), "top10_ex_pool": (holders or {}).get("top10_ex_pool"),
        "rugfilter": rug,
    }

# ------------------------------------------------------------------ detect + ledger

def _member_brief(p):
    return {"handle": p.get("handle"), "post_ts": p.get("post_ts"), "post_time": p.get("post_time") or iso(p.get("post_ts")),
            "post_url": p.get("post_url"), "source": p.get("source")}

def detect_for_mint(mint, posts, cfg=None, known=None, as_of=None):
    """Pure-ish detector (needs launch_ts from the DB). Returns ('hit'|'pending_launch'|'outside_launch'|'too_few', payload)."""
    cfg = cfg or ccfg(); rule = cfg["rule"]; as_of = as_of or now()
    first = first_posts_by_handle(posts, known)
    cl = earliest_cluster(first, rule["min_callers"], rule["window_min"] * 60)
    if not cl: return "too_few", {"n_known_repeat": len(first)}
    created = launch_ts(mint)
    ok = near_launch(cl["t0"], created, rule["launch_pre_slack_min"] * 60, rule["launch_post_min"] * 60)
    payload = {"mint": mint, "t0": cl["t0"], "window_start": cl["window_start"], "window_end": cl["window_end"],
               "n_callers": cl["n"], "members": cl["members"], "created_ts": created,
               "age_at_t0_min": round((cl["t0"] - created) / 60, 2) if created else None}
    if ok is True: return "hit", payload
    if ok is None:
        # wait for a launch time; if the cluster itself is older than pending_launch_max_h, give up
        if as_of >= cl["t0"] + cfg["pending_launch_max_h"] * 3600:
            return "unresolved_no_launch_time", payload
        return "pending_launch", payload
    return "outside_launch", payload

def _source_label(t0):
    s0 = meta_get("system_start")
    try: start = float(s0) if s0 else 0
    except Exception: start = 0
    # posts ingested since system start, but the cluster time itself may predate a later hook: label
    # anything whose t0 is before this module's registration as backfill_system
    reg = parse_iso(ccfg()["registered_at"]) or start
    return "forward" if t0 >= reg else "backfill_system"

def emit_observation(mint, payload, cfg=None, source=None):
    """Append one observation row (once per mint). Also extends paper tracking to 8 days for the 7d follow-up."""
    from collector import watch_add
    cfg = cfg or ccfg(); led = LED()
    if led.has("observation", mint): return None
    t0 = payload["t0"]; members = payload["members"]
    base = baseline_snapshot(mint, t0, members)
    src = source or _source_label(t0)
    row = led.append("observation", mint, {
        "mint": mint, "symbol": base.get("symbol"), "pool": base.get("pool") or payload.get("pool"),
        "t0": iso(t0), "t0_unix": t0, "window_start": iso(payload["window_start"]), "window_end": iso(payload["window_end"]),
        "n_callers": payload["n_callers"], "callers": [_member_brief(p) for p in members],
        "caller_handles": [p.get("handle") for p in members],
        "created_ts": payload.get("created_ts"), "created_at": iso(payload["created_ts"]) if payload.get("created_ts") else None,
        "age_at_t0_min": payload.get("age_at_t0_min"),
        "entry_price_paper": base.get("price"), "liq": base.get("liq"), "fdv": base.get("fdv"), "mcap": base.get("mcap"),
        "price_source": base.get("price_source"), "price_ts": base.get("price_ts"), "price_lag_min": base.get("price_lag_min"),
        "holders": base.get("holders"), "holders_source": base.get("holders_source"), "holders_lag_min": base.get("holders_lag_min"),
        "top10_ex_pool": base.get("top10_ex_pool"), "rugfilter": base.get("rugfilter"),
        "source": src, "version": cfg["version"],
        "paper_only": True, "is_scam_verdict": False, "is_automatic_red_flag": False,
        "note": "NEUTRAL observation only. Many callers posting a coin in a short window isn't proof of a scam. It can also be normal marketing. Paper-only; not posted, not advice.",
    }, ts=t0)
    if row:
        watch_add(mint, "callercluster", "A", base.get("price"), base.get("symbol"), base.get("pool") or payload.get("pool"),
                  payload.get("created_ts"), track_h=cfg["track_hours"], ts=t0)
    return row

def emit_diagnostic(kind, mint, payload, cfg=None):
    led = LED(); oid = f"{kind}|{mint}"
    if led.has("diagnostic", oid): return None
    return led.append("diagnostic", oid, {"kind": kind, "mint": mint, "t0": iso(payload.get("t0")) if payload.get("t0") else None,
                                          "t0_unix": payload.get("t0"), "n_callers": payload.get("n_callers"),
                                          "created_ts": payload.get("created_ts"), "age_at_t0_min": payload.get("age_at_t0_min"),
                                          "handles": [p.get("handle") for p in payload.get("members") or []],
                                          "note": "Diagnostic only; not a rule hit and not a Red Flag."})

def scan_posts(cfg=None, as_of=None, known=None):
    """Group ingested posts by mint and emit new observations / diagnostics."""
    cfg = cfg or ccfg(); as_of = as_of or now(); known = known if known is not None else known_repeat_handles()
    posts = load_posts(); by = {}
    for p in posts: by.setdefault(p["mint"], []).append(p)
    n_hit = n_pend = n_out = n_unres = 0
    for mint, lst in by.items():
        status, payload = detect_for_mint(mint, lst, cfg, known, as_of=as_of)
        if status == "hit":
            if emit_observation(mint, payload, cfg): n_hit += 1
        elif status == "pending_launch":
            n_pend += 1
        elif status == "outside_launch":
            if emit_diagnostic("outside_launch", mint, payload, cfg): n_out += 1
        elif status == "unresolved_no_launch_time":
            if emit_diagnostic("unresolved_no_launch_time", mint, payload, cfg): n_unres += 1
    return {"hits_new": n_hit, "pending_launch": n_pend, "outside_launch_new": n_out, "unresolved_new": n_unres, "mints_scanned": len(by)}

# ------------------------------------------------------------------ controls + outcomes

def liq_bucket(liq, cfg=None):
    b = (cfg or ccfg())["controls"]["liq_buckets"]
    return sum(1 for x in b if (liq or 0) >= x)

def draw_controls(cfg=None):
    """Seeded matched controls, outcome-blind, one draw per observation."""
    cfg = cfg or ccfg(); cc = cfg["controls"]; led = LED(); n = 0
    flagged = {r["data"]["mint"] for r in led.rows("observation")}
    for obs in led.rows("observation"):
        mint = obs["id"]
        if led.has("controls_drawn", mint): continue
        d = obs["data"]; created = d.get("created_ts"); t0 = d["t0_unix"]
        if not created: led.append("controls_drawn", mint, {"n_candidates": 0, "n_drawn": 0, "state": "no_launch_time"}); continue
        bucket = liq_bucket(d.get("liq"), cfg); w = cc["ctrl_window_h"] * 3600
        used = {c["data"]["mint"] for c in led.rows("control")}
        age = d.get("age_at_t0_min")
        cand = db().execute("""SELECT pool, mint, ts, created_ts, liq, features FROM evals
            WHERE flagged=0 AND liq_bucket=? AND created_ts BETWEEN ? AND ? AND rule NOT IN ('hard_block','no_candles','stale_candles')
            ORDER BY pool""", (bucket, created - w, created + w)).fetchall()
        cand = [c for c in cand if c["mint"] not in used and c["mint"] not in flagged]
        seed = hashlib.sha256((cfg["version"] + mint).encode()).hexdigest(); rng = random.Random(int(seed, 16))
        rng.shuffle(cand); pick = cand[:cc["ctrl_per_hit"]]
        for c in pick:
            f = json.loads(c["features"] or "{}")
            # prefer a price at the same coin age as the hit; fall back to the +60 min price
            entry = None; entry_src = "S60"; entry_ts = c["ts"]
            if age is not None:
                tgt = c["created_ts"] + age * 60
                px = _closest_price(c["mint"], tgt, after_s=1800, before_s=1800)
                if px and px.get("price"):
                    entry, entry_src, entry_ts = px["price"], "age_matched_price", px["ts"]
            if entry is None:
                entry = f.get("price60"); entry_src = "S60_price60"; entry_ts = c["ts"]
            led.append("control", f"{mint}|{c['pool']}", {"for_observation": mint, "mint": c["mint"], "pool": c["pool"],
                       "t0": iso(entry_ts), "t0_unix": entry_ts, "entry_price_paper": entry, "entry_source": entry_src,
                       "liq": f.get("liq") or c["liq"], "created_ts": c["created_ts"], "features": f,
                       "seed_sha256": seed, "selection_uses_outcomes": False}, ts=entry_ts)
            n += 1
        led.append("controls_drawn", mint, {"n_candidates": len(cand), "n_drawn": len(pick), "seed_sha256": seed, "bucket": bucket,
                   "window_h": cc["ctrl_window_h"], "state": "matched" if len(pick) >= cc["ctrl_per_hit"] else ("partial" if pick else "no_match")})
    return n

def _drained_in(pts, t0, horizon_h, baseline_liq, dead):
    end = t0 + horizon_h * 3600
    thin_ok = baseline_liq is None or baseline_liq >= dead
    drain_ts = None
    for ts, p, l in pts:
        if ts <= t0 or ts > end: continue
        gone = (p is None and (l is None or l <= 0)) or (l is not None and l <= 0 and (p is None or p == 0))
        low = l is not None and l < dead
        if gone or (low and thin_ok) or (low and l == 0):
            drain_ts = ts; break
    return drain_ts

def _rugged_later(mint, t0, end):
    r = db().execute("""SELECT e.ts, e.rugged FROM enrich e JOIN pools p ON p.pool=e.pool
        WHERE p.mint=? AND e.rugged=1 AND e.ts>? AND e.ts<=? ORDER BY e.ts LIMIT 1""", (mint, t0, end)).fetchone()
    return r["ts"] if r else None

def score_one(row, typ, horizon_h, cfg, as_of=None):
    d = row["data"]; t0 = d["t0_unix"]; base = d.get("entry_price_paper")
    wait_h = cfg["outcome"]["wait_after_h"].get(str(horizon_h), 1)
    as_of = as_of or now()
    if as_of < t0 + (horizon_h + wait_h) * 3600: return None
    if not base: return {"horizon_h": horizon_h, "n_points": 0, "coverage_ok": False, "reason": "no_baseline_price",
                         "of": typ, "ref": row["id"], "mint": d["mint"]}
    pts = outcomes.series(d["mint"], t0, t0 + horizon_h * 3600 + 1800)
    oc = dict(cfg["outcome"]); oc["hit_x"] = cfg["outcome"]["hit_x"]; oc["min_coverage"] = cfg["outcome"]["min_coverage"]
    # load_config outcome is used by score_window for hit_x / min_coverage; pass a merged view
    merged = dict(load_config()["outcome"]); merged["hit_x"] = oc["hit_x"]; merged["min_coverage"] = oc["min_coverage"]
    gap = 10 if horizon_h <= 1 else 15
    res = outcomes.score_window(pts, t0, base, horizon_h, merged, expected_gap_min=gap)
    drain_ts = _drained_in(pts, t0, horizon_h, d.get("liq"), cfg["outcome"]["dead_liq_usd"])
    rug_ts = _rugged_later(d["mint"], t0, t0 + horizon_h * 3600)
    res.update({"of": typ, "ref": row["id"], "mint": d["mint"], "t0": d["t0"],
                "pumped": 1 if res.get("hit_2x") else 0,
                "drained": 1 if drain_ts else 0, "drain_ts": iso(drain_ts) if drain_ts else None,
                "rugged": 1 if (drain_ts or rug_ts) else 0, "rugcheck_rugged_ts": iso(rug_ts) if rug_ts else None,
                "source": d.get("source")})
    return res

def score_outcomes(cfg=None, as_of=None):
    cfg = cfg or ccfg(); led = LED(); n = 0; as_of = as_of or now()
    for typ in ("observation", "control"):
        for r in led.rows(typ):
            for h in cfg["outcome"]["horizons_h"]:
                label = cfg["outcome"]["horizon_labels"][str(h)]
                oid = f"{r['id']}|{label}"
                if led.has("outcome", oid): continue
                res = score_one(r, typ, h, cfg, as_of=as_of)
                if res is None: continue
                led.append("outcome", oid, res); n += 1
    return n

# ------------------------------------------------------------------ tick / report

def tick(score=True, force=False, budget_s=120):
    if not score and not force: return None
    if not force and now() - float(meta_get("callercluster_last_run", 0)) < 240: return None
    lk = open(P.data / ".callercluster.lock", "a")
    try: fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError: return None
    try:
        res = scan_posts()
        if score:
            res["controls_new"] = draw_controls()
            res["outcomes_new"] = score_outcomes()
        meta_set("callercluster_last_run", now()); meta_set("callercluster_last_result", json.dumps(res))
        return res
    finally:
        fcntl.flock(lk, fcntl.LOCK_UN); lk.close()

def _hit_stats(rs):
    ok = [r for r in rs if r.get("n_points")]
    pumped = sum(1 for r in ok if r.get("pumped") or r.get("hit_2x"))
    drained = sum(1 for r in ok if r.get("drained"))
    rugged = sum(1 for r in ok if r.get("rugged"))
    return {"n": len(ok), "pumped": pumped, "drained": drained, "rugged": rugged,
            "med_ret": median([r.get("ret_end") for r in ok]), "med_peak_x": median([r.get("peak_x") for r in ok])}

def observations():
    return list(LED().rows("observation"))

def md_section(date=None):
    cfg = ccfg(); led = LED()
    obs = led.rows("observation"); ctrls = led.rows("control"); diags = led.rows("diagnostic")
    s = "## 13. Caller-cluster observation (8+ known repeat callers in 15 min of launch)\n"
    s += ("NEUTRAL paper observation, **not a scam verdict and not an automatic Red Flag**. "
          f"Frozen rule `{cfg['version']}` (pre-registered {cfg['registered_at']}): a new coin is logged when 8 or more known "
          "repeat callers each post it inside a 15-minute window, and that window reaches 8 callers within 15 minutes of the "
          "recorded pool launch (15 minutes of pre-launch slack for clock/discovery skew).\n\n")
    s += ("> *Many callers posting a coin in a short window isn't proof of a scam. It can also be normal marketing. "
          "We're tracking what happens next and will share the numbers.\n\n")
    s += (f"- Observations logged: **{len(obs)}** (forward {sum(1 for r in obs if r['data'].get('source')=='forward')}, "
          f"backfill_system {sum(1 for r in obs if r['data'].get('source')=='backfill_system')}); "
          f"matched controls drawn: **{len(ctrls)}**; diagnostics (clusters outside the launch window, or no launch time): {len(diags)}\n")
    rows = []
    for h in cfg["outcome"]["horizons_h"]:
        lab = cfg["outcome"]["horizon_labels"][str(h)]
        fo = [r["data"] for r in led.rows("outcome") if r["data"].get("of") == "observation" and r["data"].get("horizon_h") == h]
        co = [r["data"] for r in led.rows("outcome") if r["data"].get("of") == "control" and r["data"].get("horizon_h") == h]
        f, c = _hit_stats(fo), _hit_stats(co)
        def rate(k, n):
            if not n: return "n/a (n=0)"
            lo, hi = wilson(k, n); return f"{k}/{n} = {k / n * 100:.0f}% (95% CI {lo * 100:.0f}-{hi * 100:.0f}%)"
        def pct(x): return "n/a" if x is None else f"{x * 100:.0f}%"
        rows.append([lab, rate(f["pumped"], f["n"]), rate(c["pumped"], c["n"]),
                     rate(f["drained"], f["n"]), rate(c["drained"], c["n"]),
                     rate(f["rugged"], f["n"]), pct(f["med_ret"]), pct(c["med_ret"])])
    # local table helper (scorecard.table is the same shape)
    def table(rs, header):
        if not rs: return "_none yet_\n"
        out = "| " + " | ".join(header) + " |\n|" + "|".join("---" for _ in header) + "|\n"
        for r in rs: out += "| " + " | ".join(str(c) for c in r) + " |\n"
        return out
    s += "\n**Pumped = peak price >= 2x the baseline price. Drained = liquidity fell below $1,000 or the pair vanished (same definition as rugwarn-v1). Rugged = drained or a later RugCheck rugged=true. Median return is the end-of-horizon return.**\n\n"
    s += table(rows, ["Horizon", "Cluster pumped (2x+)", "Controls pumped", "Cluster drained", "Controls drained", "Cluster rugged", "Cluster median return", "Control median return"])
    n24 = next((r[0] for r in [(_hit_stats([x["data"] for x in led.rows("outcome") if x["data"].get("of")=="observation" and x["data"].get("horizon_h")==24]),)] ), None)
    n24n = _hit_stats([r["data"] for r in led.rows("outcome") if r["data"].get("of") == "observation" and r["data"].get("horizon_h") == 24])["n"]
    need = cfg["min_hits_to_read"]
    verdict = (f"INSUFFICIENT DATA (n<{need}) - no conclusion" if n24n < need
               else f"PRELIMINARY ({need}<=n<100) - directional only" if n24n < 100
               else "DECISIVE ENOUGH TO READ (n>=100) - check CIs do not overlap")
    s += f"\n**Sample size:** {n24n} observations with a scored 24h window. Verdict: **{verdict}**. A first meaningful read is {need}+ hits with 24h outcomes. Thresholds will not be tuned on these results.\n"
    s += "\nRecent observations:\n" + table(
        [[r["data"]["t0"], f"`{r['data']['mint']}`", r["data"].get("symbol") or "", r["data"]["n_callers"],
          r["data"].get("age_at_t0_min"), r["data"].get("source"), r["data"].get("price_lag_min")] for r in obs[-15:]],
        ["Cluster at", "Contract (CA)", "Name", "Callers", "Age at T0 (min)", "Source", "Price lag (min)"])
    pending = [r for r in obs if not led.has("outcome", f"{r['id']}|24h")]
    s += f"\nObservations awaiting a 24h outcome: {len(pending)}. 7d outcomes need the 8-day tracking window.\n"
    s += "\n**Nothing here is posted to the group until Mike approves the data.**\n"
    return s

def export_csv():
    led = LED(); rows = led.rows()
    path = P.exports / "callercluster.csv"
    with open(path, "w", newline="") as f:
        w = csv.writer(f); w.writerow(["seq", "ts", "type", "id", "config_version", "data_json", "hash"])
        for r in rows: w.writerow([r["seq"], r["ts"], r["type"], r["id"], r.get("config_version"), json.dumps(r["data"], sort_keys=True), r["hash"]])
    return str(path)

def status():
    ok, n, head, err = LED().verify()
    last = meta_get("callercluster_last_run")
    age = int(now() - float(last)) if last else None
    return {"ledger_ok": ok, "rows": n, "head": head, "err": err, "last_run_age_s": age,
            "observations": len(LED().rows("observation")), "controls": len(LED().rows("control")),
            "outcomes": len(LED().rows("outcome")), "diagnostics": len(LED().rows("diagnostic")),
            "last_result": json.loads(meta_get("callercluster_last_result", "{}"))}

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["tick", "tick_now", "backfill", "report", "export", "status"])
    a = ap.parse_args()
    if a.cmd == "tick": print(json.dumps(tick() or {"skipped": "throttled_or_locked"}, indent=1, default=str))
    elif a.cmd in ("tick_now", "backfill"): print(json.dumps(tick(force=True) or {"skipped": "locked"}, indent=1, default=str))
    elif a.cmd == "report": print(md_section())
    elif a.cmd == "export": print(export_csv())
    elif a.cmd == "status": print(json.dumps(status(), indent=1, default=str))
