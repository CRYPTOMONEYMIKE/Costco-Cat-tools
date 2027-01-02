#!/usr/bin/env python3
"""Component 1: new-pair collector (PRIVATE, PAPER-ONLY, silent). Discovers fresh Solana pools (GeckoTerminal new_pools) and
snapshots each at ~+3(early trades, hot only) / +15 / +30 / +60 min, then +6h / +24h for coins that were eligible at +60.
Everything is written to data/state.db (sqlite WAL) and the immutable ledgers; nothing is posted anywhere.
Usage: collector.py run | once | status | init"""
import sys, os, signal, gzip, shutil, traceback, threading
from common import *
import sources, botwallets

CFG = load_config()
STAGE_ORDER = ["S15", "S30", "S60", "S6h", "S24h"]
GATE = {"S15": ("new",), "S30": ("alive",), "S60": ("alive",), "S6h": ("eligible",), "S24h": ("eligible",)}
LOG = None
STOP = [False]
BATCH = 30

def lg():
    global LOG
    if LOG is None: LOG = get_logger("collector")
    return LOG

# ------------------------------------------------------------------ discovery
# Extra GeckoTerminal new_pools pages used only by the keepalive discover loop as a
# catch-up buffer. Frozen config stays at pages 1-3 (prepump-v1 thresholds untouched).
# Live GT pages 1-3 only cover ~3-5 min of launches; pages 4-6 extend that to ~7 min
# so a brief hitch does not permanently miss coins that fall off the first three pages.
CATCHUP_PAGES = (4, 5, 6)
# Nov 25 2026 (feed fix): the box is paused while no agent/routine is active, so the collector can sleep
# for many minutes at a time. GeckoTerminal new_pools only serves pages 1-10 (~6-10 min of launches), so
# after any gap longer than WAKE_GAP_S the keepalive loop pulls every allowed page once to catch up as far
# back as the source allows, and logs the gap so capture coverage can be reported honestly.
WAKE_CATCHUP_PAGES = (4, 5, 6, 7, 8, 9, 10)
WAKE_GAP_S = 150

def discover(cfg=CFG, extra_pages=None):
    new = 0; ok = 0
    pages = list(cfg["discovery"]["pages"])
    if extra_pages:
        pages += [pg for pg in extra_pages if pg not in pages]
    for page in pages:
        pools = sources.gt_new_pools(page)
        if pools is None: continue
        ok += 1; t = now()
        for p in pools:
            if not (p["pool"] and p["mint"] and p["created_ts"]): continue
            hot = 1 if (p.get("buys_m5") or 0) >= cfg["hot_buys_for_early_trades"] else 0
            c = ins("pools", {"pool": p["pool"], "mint": p["mint"], "name": p["name"], "dex": p["dex"], "quote": p["quote"],
                              "created_ts": p["created_ts"], "discovered_ts": t, "status": "new", "hot": hot, "d0": json.dumps({k: p[k] for k in ("price", "liq", "fdv", "buys_m5", "sells_m5", "vol_m5")})})
            if c:
                new += 1; ins("snapshots", snap_row("D0", t, p["created_ts"], p, None))
    meta_set("last_discovery", now()); meta_set("last_discovery_new", new)
    return new, ok

def snap_row(stage, ts, created_ts, gt, dx, missed=0):
    g = gt or {}; d = dx or {}
    price = g.get("price") if g.get("price") is not None else d.get("price")
    liq = g.get("liq") if g.get("liq") is not None else d.get("liq")
    migrated = 1 if (d.get("pair") and g.get("pool") and d["pair"] != g["pool"] and (d.get("liq") or 0) > 2 * (g.get("liq") or 0) + 500) else 0
    r = {"pool": g.get("pool") or d.get("_pool"), "stage": stage, "ts": ts, "age_min": round((ts - created_ts) / 60, 2) if created_ts else None, "missed": missed,
         "price": price, "fdv": g.get("fdv") if g.get("fdv") is not None else d.get("fdv"), "liq": liq,
         "dx_pair": d.get("pair"), "dx_dex": d.get("dex"), "dx_price": d.get("price"), "dx_liq": d.get("liq"), "migrated": migrated}
    for k in ("vol_m5", "vol_h1", "vol_h6", "vol_h24", "buys_m5", "sells_m5", "buys_h1", "sells_h1", "buyers_h1", "sellers_h1", "pc_m5", "pc_h1", "pc_h6", "pc_h24"):
        v = g.get(k)
        if v is None: v = d.get(k)
        r[k] = v
    return r

# ------------------------------------------------------------------ stage snapshots
def sweep_missed(stage, cfg=CFG, cap=500):
    """Pools past their stage tolerance with no snapshot -> explicit missed row (coverage is reported honestly)."""
    off = cfg["stages_min"][stage]; tol = cfg["stage_tolerance_min"][stage]; t = now()
    q = ",".join("?" * len(GATE[stage]))
    rows = db().execute(f"""SELECT p.pool, p.created_ts FROM pools p LEFT JOIN snapshots s ON s.pool=p.pool AND s.stage=?
        WHERE s.pool IS NULL AND p.status IN ({q}) AND p.created_ts + ? < ? LIMIT ?""", (stage, *GATE[stage], (off + tol) * 60, t, cap)).fetchall()
    for r in rows:
        ins("snapshots", {"pool": r["pool"], "stage": stage, "ts": t, "age_min": (t - r["created_ts"]) / 60, "missed": 1})
        if stage == "S15": db().execute("UPDATE pools SET status='unseen' WHERE pool=?", (r["pool"],))
        if stage in ("S30", "S60"): db().execute("UPDATE pools SET status='lost' WHERE pool=?", (r["pool"],))
    return len(rows)

def due_pools(stage, cfg=CFG, limit=BATCH):
    off = cfg["stages_min"][stage]; tol = cfg["stage_tolerance_min"][stage]; t = now()
    q = ",".join("?" * len(GATE[stage]))
    return db().execute(f"""SELECT p.pool, p.mint, p.created_ts FROM pools p LEFT JOIN snapshots s ON s.pool=p.pool AND s.stage=?
        WHERE s.pool IS NULL AND p.status IN ({q}) AND p.created_ts + ? <= ? AND p.created_ts + ? >= ?
        ORDER BY p.created_ts LIMIT ?""", (stage, *GATE[stage], off * 60, t, (off + tol) * 60, t, limit)).fetchall()

def run_stage(stage, cfg=CFG, budget_s=25):
    t_end = now() + budget_s; done = 0
    sweep_missed(stage, cfg)
    while now() < t_end and not STOP[0]:
        rows = due_pools(stage, cfg)
        if not rows: break
        gt = sources.gt_pools_multi([r["pool"] for r in rows])
        if gt is None: break           # rate limit / outage: retry next tick (tolerance window protects us)
        dx = sources.dx_tokens(sorted({r["mint"] for r in rows}))
        t = now()
        for r in rows:
            g = gt.get(r["pool"]); d = dict(dx.get(r["mint"]) or {}) if dx else {}
            d["_pool"] = r["pool"]
            if g is None and not d.get("pair"):
                ins("snapshots", {"pool": r["pool"], "stage": stage, "ts": t, "age_min": (t - r["created_ts"]) / 60, "missed": 1, "extra": "gone_from_sources"})
                db().execute("UPDATE pools SET status='lost' WHERE pool=?", (r["pool"],)); continue
            row = snap_row(stage, t, r["created_ts"], g, d); row["pool"] = r["pool"]
            ins("snapshots", row); done += 1; after_stage(stage, r, row, cfg)
    return done

def after_stage(stage, r, row, cfg):
    pool = r["pool"]; a = cfg["alive"]; e = cfg["eligible"]
    if stage == "S15":
        alive = (row.get("vol_h1") or 0) >= a["vol_h1_min"] or (row.get("buys_h1") or 0) >= a["buys_h1_min"]
        db().execute("UPDATE pools SET status=? WHERE pool=?", ("alive" if alive else "dead", pool))
        import latecomer
        latecomer.check_collector_s15(pool, r["mint"], row, cfg)
    elif stage == "S60":
        tx = (row.get("buys_h1") or 0) + (row.get("sells_h1") or 0)
        ok = (row.get("liq") or 0) >= e["liq_min"] and tx >= e["tx_h1_min"] and (row.get("vol_h1") or 0) >= e["vol_h1_min"]
        db().execute("UPDATE pools SET status=? WHERE pool=?", ("eligible" if ok else "ineligible", pool))

# ------------------------------------------------------------------ enrichment (RugCheck + trades + candles)
ENRICH_WINDOW_MIN = {"S15": 25, "S60": 30, "S6h": 90, "S24h": 240}
def pending_enrich(stage, limit=20):
    t = now()
    return db().execute("""SELECT p.pool, p.mint, p.created_ts, s.ts sts FROM pools p JOIN snapshots s ON s.pool=p.pool AND s.stage=? AND s.missed=0
        LEFT JOIN enrich e ON e.pool=p.pool AND e.stage=? WHERE e.pool IS NULL AND s.ts + ? >= ?
        AND p.status IN ('alive','eligible','ineligible') AND (? != 'S15' OR p.status IN ('alive','eligible','ineligible'))
        AND (? NOT IN ('S6h','S24h') OR p.status='eligible') AND (? != 'S60' OR p.status='eligible') ORDER BY s.ts LIMIT ?""",
        (stage, stage, ENRICH_WINDOW_MIN[stage] * 60, t, stage, stage, stage, limit)).fetchall()

def expire_enrich(stage):
    """Give up (explicitly) on enrichments past their window so downstream steps proceed and gaps are visible."""
    t = now()
    rows = db().execute("""SELECT p.pool, s.ts sts FROM pools p JOIN snapshots s ON s.pool=p.pool AND s.stage=? AND s.missed=0
        LEFT JOIN enrich e ON e.pool=p.pool AND e.stage=? WHERE e.pool IS NULL AND s.ts + ? < ?
        AND p.status IN ('alive','eligible','ineligible') LIMIT 300""", (stage, stage, ENRICH_WINDOW_MIN[stage] * 60, t)).fetchall()
    for r in rows: ins("enrich", {"pool": r["pool"], "stage": stage, "ts": t, "risks": "UNAVAILABLE_window_expired"})
    return len(rows)

def _sql_scalar(v):
    """RugCheck sometimes returns an object (not a string/null) for an authority field; sqlite cannot bind a dict, which used to abort the whole enrich step every tick."""
    return v if v is None or isinstance(v, (str, int, float)) else json.dumps(v, sort_keys=True, default=str)

def store_enrich(pool, stage, rc):
    t = now()
    if not rc or rc.get("_http"):
        return False
    ins("enrich", {"pool": pool, "stage": stage, "ts": t, "holders": rc["holders"], "top1_pct": rc["top1_pct"], "top10_pct": rc["top10_pct"],
                   "top10_ex_pool": rc["top10_ex_pool"], "lp_locked_pct": rc["lp_locked_pct"], "mint_auth": _sql_scalar(rc["mint_auth"]),
                   "freeze_auth": _sql_scalar(rc["freeze_auth"]), "creator": _sql_scalar(rc["creator"]), "creator_bal": rc["creator_bal"], "rugged": rc["rugged"],
                   "n_risks": rc["n_risks"], "risks": json.dumps(rc["risks"]), "toph": json.dumps(rc["toph"]),
                   "insiders_n": rc.get("insiders_n"), "insider_pct": rc.get("insider_pct")}, mode="OR REPLACE")
    return True

def do_trades(pool, mint, created_ts, stage):
    tr = sources.gt_trades(pool)
    if tr is None: return None
    s = botwallets.organic_summary(tr)
    ins("trades_sum", {"pool": pool, "stage": stage, "ts": now(), "n": s["n"], "cov_min": s["cov_min"], "total_usd": s["total_usd"], "bot_usd": s["bot_usd"],
                       "organic_share": s["organic_share"], "buys": s["buys"], "sells": s["sells"], "uniq_buyers": s["uniq_buyers"], "bot_buyers": s["bot_buyers"]}, mode="OR REPLACE")
    botwallets.record_early_buys(pool, mint, created_ts, tr)
    return s

def do_candles(pool, stage):
    c = sources.gt_ohlcv(pool, 15, 100)
    if c is None: return None
    ins("candles", {"pool": pool, "stage": stage, "ts": now(), "data": json.dumps(c)}, mode="OR REPLACE")
    return c

def run_enrich(cfg=CFG, budget_s=25):
    t_end = now() + budget_s; n = 0
    for stage in ("S60", "S15", "S6h", "S24h"):
        expire_enrich(stage)
        for r in pending_enrich(stage):
            if now() > t_end or STOP[0]: return n
            rc = sources.rugcheck(r["mint"])
            ok = store_enrich(r["pool"], stage, rc)
            if stage in ("S15", "S60"):
                have = db().execute("SELECT 1 FROM trades_sum WHERE pool=? AND stage=?", (r["pool"], stage)).fetchone()
                if not have: do_trades(r["pool"], r["mint"], r["created_ts"], stage)
            if stage == "S60":
                if not db().execute("SELECT 1 FROM candles WHERE pool=? AND stage='S60'", (r["pool"],)).fetchone(): do_candles(r["pool"], "S60")
            if not ok and stage in ("S15",) and rc is not None and rc.get("_http") == 404:
                ins("enrich", {"pool": r["pool"], "stage": stage, "ts": now(), "risks": "UNAVAILABLE_rugcheck_404"})
            n += 1
    return n

def run_early_trades(cfg=CFG):
    """Hot pools (many buys in the first minute): pull trades at ~+3 min so first-seconds buyers are visible for bot detection."""
    t = now(); off = cfg["stages_min"]["E3"] * 60; tol = cfg["stage_tolerance_min"]["E3"] * 60
    rows = db().execute("""SELECT p.pool, p.mint, p.created_ts FROM pools p LEFT JOIN trades_sum x ON x.pool=p.pool AND x.stage='E3'
        WHERE p.hot=1 AND x.pool IS NULL AND p.created_ts + ? <= ? AND p.created_ts + ? >= ? ORDER BY p.created_ts LIMIT ?""",
        (off, t, off + tol, t, cfg["max_early_trade_pulls_per_tick"])).fetchall()
    for r in rows:
        if do_trades(r["pool"], r["mint"], r["created_ts"], "E3") is None: break
    return len(rows)

# ------------------------------------------------------------------ watch list + price poller
def watch_add(mint, source, tier, price=None, symbol=None, pool=None, created_ts=None, note=None, track_h=None, ts=None):
    """Add a coin to the paper watch (tier A = flagged/manual/scan/caller; tier B = research universe). First-seen price is fixed at admission."""
    cfg = load_config(); t = ts or now()
    until = t + (track_h or cfg["poller"]["track_hours"]) * 3600
    cur = db().execute("SELECT tier, until_ts FROM watch WHERE mint=?", (mint,)).fetchone()
    if cur:
        # upgrade tier B -> A and extend tracking; never touch first_price/first_ts
        new_tier = "A" if (tier == "A" or cur["tier"] == "A") else "B"
        db().execute("UPDATE watch SET tier=?, until_ts=MAX(until_ts, ?), active=1, note=COALESCE(note,'')||? WHERE mint=?", (new_tier, until, f" | +{source}" if source else "", mint))
        return False
    if tier == "B":
        nB = db().execute("SELECT COUNT(*) c FROM watch WHERE tier='B' AND active=1").fetchone()["c"]
        if nB >= cfg["poller"]["max_active_tierB"]:
            meta_set("tierB_cap_skips", int(meta_get("tierB_cap_skips", 0)) + 1); return False
    db().execute("INSERT INTO watch(mint, symbol, pool, added_ts, source, tier, first_price, first_ts, active, until_ts, next_poll, note, created_ts) VALUES(?,?,?,?,?,?,?,?,1,?,0,?,?)",
                 (mint, symbol, pool, t, source, tier, price, t, until, note, created_ts))
    return True

def _fill_liq_from_gt(need, budget_until=None, max_calls=2):
    """DexScreener often returns a last traded price with liquidity=None on pump.fun pairs (the price then looks 'frozen').
    GeckoTerminal usually still has reserve_in_usd for the same pool. Fill liq on this poll's dicts only; never rewrite older price rows.
    Capped (2 multi-calls / 60 pools, tier A first) so the GT rate limit does not starve discovery."""
    need = [(r, p) for r, p in need if p and p.get("liq") is None and r["pool"]]
    if not need: return 0
    need.sort(key=lambda x: 0 if (x[0]["tier"] or "") == "A" else 1)
    pools, seen = [], set()
    for r, p in need:
        if r["pool"] not in seen:
            seen.add(r["pool"]); pools.append(r["pool"])
    gt = {}
    for i in range(0, len(pools), 30):
        if max_calls <= 0 or (budget_until and now() >= budget_until): break
        part = sources.gt_pools_multi(pools[i:i + 30]); max_calls -= 1
        if part: gt.update(part)
    filled = 0
    for r, p in need:
        n = gt.get(r["pool"])
        if n and n.get("liq") is not None:
            p["liq"] = n["liq"]; filled += 1
    if filled: meta_set("poll_gt_liq_fills", int(meta_get("poll_gt_liq_fills", 0)) + filled)
    return filled

def poll_watch(cfg=CFG, budget_s=40, only_mints=None):
    """Price poller. only_mints (Dec 6 2026 plumbing fix): poll just these watched coins now, regardless of next_poll (priority poll)."""
    t0 = now(); t_end = t0 + budget_s; n = 0; pc = cfg["poller"]
    db().execute("UPDATE watch SET active=0 WHERE active=1 AND until_ts < ?", (t0,))
    todo = list(only_mints) if only_mints is not None else None
    while now() < t_end and not STOP[0]:
        if todo is not None:
            if not todo: break
            chunk, todo = todo[:BATCH], todo[BATCH:]
            rows = db().execute("SELECT mint, first_ts, first_price, symbol, pool, tier FROM watch WHERE active=1 AND mint IN (%s)" % ",".join("?" * len(chunk)), chunk).fetchall()
            if not rows: continue
        else:
            rows = db().execute("SELECT mint, first_ts, first_price, symbol, pool, tier FROM watch WHERE active=1 AND next_poll <= ? ORDER BY next_poll LIMIT ?", (now(), BATCH)).fetchall()
            if not rows: break
        res = sources.dx_tokens([r["mint"] for r in rows])
        if res is None: break
        t = now()
        pending = []
        for r in rows:
            p = res.get(r["mint"]); age_h = (t - r["first_ts"]) / 3600
            nxt = t + 60 * (pc["interval_min_fast"] if age_h < pc["fast_hours"] else pc["interval_min_slow"])
            pending.append((r, p, nxt))
        _fill_liq_from_gt([(r, p) for r, p, _ in pending], budget_until=t_end)
        for r, p, nxt in pending:
            if p:
                ins("prices", {"mint": r["mint"], "ts": t, "price": p["price"], "liq": p["liq"], "vol_m5": p["vol_m5"], "vol_h1": p["vol_h1"],
                               "buys_m5": p["buys_m5"], "sells_m5": p["sells_m5"], "pc_h1": p["pc_h1"], "pair": p["pair"]})
                if r["first_price"] is None and p["price"]: db().execute("UPDATE watch SET first_price=? WHERE mint=?", (p["price"], r["mint"]))
                if not r["symbol"] and p.get("symbol"): db().execute("UPDATE watch SET symbol=? WHERE mint=?", (p["symbol"], r["mint"]))
            else:
                ins("prices", {"mint": r["mint"], "ts": t, "price": None, "liq": 0.0, "pair": "GONE"})
            db().execute("UPDATE watch SET next_poll=? WHERE mint=?", (nxt, r["mint"])); n += 1
    return n

# ------------------------------------------------------------------ priority price check for the 30-minute exit (Dec 6 2026 plumbing fix)
T30_LO_MIN, T30_HI_MIN = 30.0, 44.5      # the frozen t30m rule: first poll at/after 30 min, 15 min tolerance (variant_t10exit_config.json)
def t30_window_mints(t=None, tail_bytes=3_000_000):
    """Mints of exit_v1 entries (flags + matched controls) whose age is inside the t30m exit window and that have no price row at/after t0+30 min yet.
    Reads only the tail of the append-only exit_v1 ledger (read-only). Entry-time data only; no rule or threshold is touched."""
    t = t or now(); path = P.ledgers / "exit_v1.jsonl"
    if not path.exists(): return []
    with open(path, "rb") as f:
        f.seek(0, 2); size = f.tell(); f.seek(max(0, size - tail_bytes)); lines = f.read().splitlines()
    out = []
    for line in lines:
        if b'"type": "entry"' not in line: continue
        try: r = json.loads(line)
        except Exception: continue
        d = r.get("data") or {}; t0 = d.get("t0_unix"); mint = d.get("mint")
        if not t0 or not mint: continue
        age_min = (t - t0) / 60.0
        if not (T30_LO_MIN <= age_min <= T30_HI_MIN): continue
        have = db().execute("SELECT 1 FROM prices WHERE mint=? AND ts>=? AND ts<=? LIMIT 1", (mint, t0 + T30_LO_MIN * 60, t0 + 45 * 60)).fetchone()
        if have: continue
        out.append(mint)
    return list(dict.fromkeys(out))

def poll_priority(cfg=CFG, budget_s=25):
    """Price-check coins in their 30-minute exit window FIRST, ahead of the general backlog. Returns number polled."""
    mints = t30_window_mints()
    if not mints: return 0
    n = poll_watch(cfg, budget_s, only_mints=mints)
    meta_set("t30_priority_last_run", now()); meta_set("t30_priority_polled_total", int(meta_get("t30_priority_polled_total", 0)) + n)
    return n

# ------------------------------------------------------------------ retention / rotation
def rotate(cfg=CFG):
    """Archive (gzip jsonl) and delete bulky rows for coins that never became eligible, after retention_days. Ledgers are never rotated."""
    cutoff = now() - cfg["retention_days"] * 86400; arch = P.data / "archive"; arch.mkdir(exist_ok=True)
    pools = db().execute("SELECT pool FROM pools WHERE created_ts < ? AND status IN ('dead','ineligible','unseen','lost','new','alive')", (cutoff,)).fetchall()
    if not pools:
        meta_set("last_rotate", now()); return 0
    ids = [r["pool"] for r in pools]; fn = arch / f"snapshots_{datetime.datetime.now(TZ):%Y%m%d}.jsonl.gz"
    with gzip.open(fn, "at") as f:
        for i in range(0, len(ids), 500):
            ch = ids[i:i + 500]; q = ",".join("?" * len(ch))
            for tb in ("snapshots", "enrich", "trades_sum", "candles"):
                for r in db().execute(f"SELECT * FROM {tb} WHERE pool IN ({q})", ch): f.write(json.dumps({"t": tb, **dict(r)}) + "\n")
            for tb in ("snapshots", "enrich", "trades_sum", "candles"): db().execute(f"DELETE FROM {tb} WHERE pool IN ({q})", ch)
            db().execute(f"DELETE FROM pools WHERE pool IN ({q})", ch)
    db().execute("DELETE FROM early_buys WHERE ts < ?", (now() - 3 * 86400,))
    db().execute("DELETE FROM prices WHERE ts < ? AND mint NOT IN (SELECT mint FROM watch WHERE active=1)", (now() - 45 * 86400,))
    db().execute("PRAGMA wal_checkpoint(TRUNCATE)"); db().execute("PRAGMA incremental_vacuum")
    meta_set("last_rotate", now())
    return len(ids)

# ------------------------------------------------------------------ main loop
def safe(name, fn, *a, **k):
    try:
        try: meta_set("heartbeat", now())
        except Exception: pass
        t0 = now(); r = fn(*a, **k); dt = now() - t0
        if dt >= 15: lg().info("step %s took %.1fs", name, dt)
        return r
    except Exception as e:
        lg().error("step %s failed: %s\n%s", name, e, traceback.format_exc()); meta_set(f"err_{name}", f"{iso()} {e}")
        meta_set("errors_total", int(meta_get("errors_total", 0)) + 1)


def _second_look_eval_tick():
    """Run the Second Look evaluator only on the real pre-pump root (never from unit-test temp roots). Never posts."""
    try:
        from pathlib import Path as _P
        import common as _c
        if _P(_c.P.root).resolve() != _P(__file__).resolve().parent:
            return {"skipped": "non_production_root"}
        import sys
        tg = str(_P(__file__).resolve().parent.parent)
        if tg not in sys.path:
            sys.path.insert(0, tg)
        import second_look_eval
        return second_look_eval.tick(allow_network=False)
    except Exception:
        raise

def tick(cfg=CFG, last=None):
    last = last if last is not None else {}
    import prepump_watch, dumpwatch, takeprofit, latecomer, ingest_existing, caller_timing, exitsim, rugwarn, rugfilter, callercluster, exit_v1, v13
    t = now()
    # Pulse liveness at tick start so a long catch-up tick is not mistaken for a dead collector.
    meta_set("heartbeat", t)
    _safe = globals()["safe"]
    def maybe_discover():
        # Honour last_discovery in meta so the keepalive thread and the tick do not double-fetch.
        last_meta = float(meta_get("last_discovery") or 0)
        if now() - last.get("disc", 0) >= cfg["discovery"]["interval_s"] and now() - last_meta >= cfg["discovery"]["interval_s"]:
            last["disc"] = now(); _safe("discover", discover, cfg)
    def safe(name, fn, *a, **k):          # discovery has priority: re-check it before every step so long steps can't starve it
        maybe_discover(); return _safe(name, fn, *a, **k)
    maybe_discover()
    safe("poll_priority", poll_priority, cfg)   # Dec 6 2026: price-check coins in their 30-min exit window before anything slow runs
    safe("early_trades", run_early_trades, cfg)
    for st in STAGE_ORDER: safe("stage_" + st, run_stage, st, cfg, 10)
    safe("enrich", run_enrich, cfg, 15)
    sc = (t - last.get("score", 0) >= 300)
    if sc: last["score"] = t
    safe("prepump_eval", prepump_watch.tick, sc)
    safe("poll_priority", poll_priority, cfg)
    safe("poll", poll_watch, cfg, 20)
    safe("dumpwatch", dumpwatch.tick, 10, sc)
    safe("takeprofit", takeprofit.tick, sc)
    safe("exitsim", exitsim.tick, sc)          # PAPER-ONLY exit-rule simulation (adds entries, path chunks, rule results; own append-only ledgers)
    safe("rugfilter", rugfilter.tick, sc)      # PAPER-ONLY rug-filter classification of every exitsim coin (outcome-blind, append-only ledger)
    safe("rugwarn", rugwarn.tick, sc)          # PAPER-ONLY early rug/dump warnings + 2h/6h/24h outcomes (append-only ledger; RPC polling is budget-capped)
    safe("callercluster", callercluster.tick, sc)  # PAPER-ONLY caller-cluster observation (8+ known repeat callers in 15 min of launch; neutral, not a scam flag)
    safe("exit_v1", exit_v1.tick, sc)          # PAPER-ONLY default exit-v1 (tp30_s30) + shadow exit-v1b on prepump flags/controls; append-only ledger
    try:
        import variant_t10rf
        safe("variant_t10rf", variant_t10rf.tick, sc)  # PAPER-ONLY t10rf-v1 side-by-side variant (Nov 11 2026): classify exit_v1 entries, own ledger, never posts/trades
    except Exception:
        pass
    try:
        import variant_t10exit
        safe("variant_t10exit", variant_t10exit.tick, sc)  # PAPER-ONLY t10exit-v1 pack (Nov 15 2026): top-10 filter, 30-min default exit, partial 2x; own ledger; never posts/trades
    except Exception:
        pass
    try:
        import dumpwarn_exit
        safe("dumpwarn_exit", dumpwarn_exit.tick, sc)  # PAPER-ONLY dumpwarn-exit-v1 (Nov 29 2026): exit at first topholder_dump_rpc, 6h fallback; own ledger; never posts/trades
    except Exception:
        pass
    safe("latecomer", latecomer.tick, sc)
    safe("v13", v13.tick, sc)             # v13 (Nov 10): Possible-Mooner arms (tracking-only), early-caller snapshot, group-alert DRY RUN, stream timing. Own ledgers; never posts.
    if sc: safe("second_look_eval", _second_look_eval_tick)  # PAPER-ONLY Second Look vs random; draft-only, never posts
    if t - last.get("bots", 0) >= 600: safe("bots", botwallets.detect_new); last["bots"] = t
    if t - last.get("ingest", 0) >= 600: safe("ingest", ingest_existing.tick); last["ingest"] = t
    if t - last.get("caller", 0) >= 6 * 3600: safe("caller_timing", caller_timing.run); last["caller"] = t
    # Rotate at most once per 24h, persisted in meta so a collector restart does not rerun it.
    # A first-tick rotate on every restart was blocking discovery (and getting the process killed).
    if "rotate" not in last:
        v = meta_get("last_rotate")
        if v is None:
            meta_set("last_rotate", t); last["rotate"] = t
        else:
            last["rotate"] = float(v)
    if t - last.get("rotate", 0) >= 86400:
        safe("rotate", rotate, cfg); last["rotate"] = now()
    meta_set("heartbeat", now()); write_health()
    return last

def write_health():
    d = db(); c = lambda q: d.execute(q).fetchone()[0]
    h = {"ts": iso(), "pid": os.getpid(), "pools_total": c("SELECT COUNT(*) FROM pools"),
         "by_status": {r[0]: r[1] for r in d.execute("SELECT status, COUNT(*) FROM pools GROUP BY status")},
         "snapshots_by_stage": {r[0]: [r[1], r[2]] for r in d.execute("SELECT stage, COUNT(*), SUM(missed) FROM snapshots GROUP BY stage")},
         "watch_active": c("SELECT COUNT(*) FROM watch WHERE active=1"), "prices_rows": c("SELECT COUNT(*) FROM prices"),
         "early_buys": c("SELECT COUNT(*) FROM early_buys"), "last_discovery": iso(float(meta_get("last_discovery", 0))) if meta_get("last_discovery") else None,
         "api": STATS, "errors_total": int(meta_get("errors_total", 0)), "db_mb": round((P.data / "state.db").stat().st_size / 1e6, 1)}
    (P.data / "health.json").write_text(json.dumps(h, indent=1))

def run():
    pidf = P.data / "collector.pid"; lk = open(P.data / "collector.lock", "w")
    try: fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError: print("collector already running"); return 1
    pidf.write_text(str(os.getpid()))
    signal.signal(signal.SIGTERM, lambda *_: STOP.__setitem__(0, True)); signal.signal(signal.SIGINT, lambda *_: STOP.__setitem__(0, True))
    lg().info("collector start pid=%s config=%s", os.getpid(), CFG["config_version"])
    import botwallets as bw; bw.seed_ledger()
    def _keepalive_loop():
        """Pulse heartbeat and run discovery on a side thread so a long tick step
        (rotate, exitsim, rugwarn, write_health, a DB wait) cannot starve capture
        or look like a dead collector to the 10-minute watchdog."""
        last_disc = 0; last_loop = now()
        while not STOP[0]:
            gap = now() - last_loop; last_loop = now()
            if gap > WAKE_GAP_S:
                lg().info("feed gap detected: %.0fs with no loop (box paused or process stalled); wake catch-up uses pages 1-10", gap)
                try:
                    day = datetime.datetime.now(TZ).strftime("%Y%m%d")
                    meta_set(f"feed_gap_s_{day}", round(float(meta_get(f"feed_gap_s_{day}", 0)) + gap))
                except Exception: pass
            try:
                meta_set("heartbeat", now())
            except Exception as e:
                lg().error("heartbeat pulse failed: %s", e)
            try:
                since = now() - max(last_disc, float(meta_get("last_discovery") or 0))
                if now() - last_disc >= CFG["discovery"]["interval_s"]:
                    last_disc = now()
                    pages = WAKE_CATCHUP_PAGES if since > WAKE_GAP_S else CATCHUP_PAGES
                    n, ok = discover(CFG, extra_pages=pages)
                    lg().info("side-discover new=%s pages_ok=%s%s", n, ok, f" (wake catch-up after {since:.0f}s)" if pages is WAKE_CATCHUP_PAGES else "")
                    last_loop = now()
            except Exception as e:
                lg().error("side-discover failed: %s\n%s", e, traceback.format_exc())
            for _ in range(15):
                if STOP[0]: return
                time.sleep(1)
    threading.Thread(target=_keepalive_loop, name="keepalive", daemon=True).start()
    def _stage_loop():
        """Dec 20 2026 forward-snapshot fix: run the stage snapshots (S15/S30/S60/S6h/S24h) on a side thread
        every ~60 s. The main tick runs dumpwatch and other slow steps that take 20-40+ min, so the in-tick
        stage calls arrived after the S30 window (30-45 min) closed; sweep_missed then marked those pools
        'lost', and S60 (which only reads 'alive' pools) stopped capturing after Dec 17 11:20 PM Pacific.
        Same run_stage code, same frozen windows/thresholds; inserts are OR IGNORE so overlap with the
        in-tick call is harmless. Logs one line per pass that captured something, plus a 30-min heartbeat."""
        last_note = 0
        while not STOP[0]:
            got = {}
            for st in STAGE_ORDER:
                if STOP[0]: return
                try:
                    n = run_stage(st, CFG, 20)
                    if n: got[st] = n
                except Exception as e:
                    lg().error("side-stage %s failed: %s\n%s", st, e, traceback.format_exc())
            if got or now() - last_note >= 1800:
                lg().info("side-stage captured %s", json.dumps(got, sort_keys=True)); last_note = now()
            for _ in range(60):
                if STOP[0]: return
                time.sleep(1)
    threading.Thread(target=_stage_loop, name="stage-snapshots", daemon=True).start()
    last = {}
    while not STOP[0]:
        t0 = now()
        last = tick(CFG, last)
        time.sleep(max(1, 12 - (now() - t0)))
    lg().info("collector stop"); pidf.unlink(missing_ok=True); return 0

if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "run"
    if cmd == "run": sys.exit(run())
    elif cmd == "once": tick(CFG, {}); write_health(); print(open(P.data / "health.json").read())
    elif cmd == "status": print(open(P.data / "health.json").read())
    elif cmd == "init": db(); print("db ready", P.data / "state.db")
