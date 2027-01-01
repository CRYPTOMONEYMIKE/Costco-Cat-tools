"""Component 2: hidden paper flag `prepump_watch` (never published). Frozen rule (config.json / DEFAULT_CONFIG, version-stamped):
 eligible at +60min AND (first-hour return >= +50%  OR  up-candle share >= 0.75 over >=3 candles)
 AND organic share of recent trade volume >= 0.5 (bot-like wallets excluded) AND organic 1h volume >= $2,000
 AND no hard block (active mint/freeze authority, RugCheck 'rugged').
Every flag + 3 seeded matched controls (same launch window +-3h, same liquidity bucket, not flagged) go to the append-only ledger;
outcomes (2x hit, max drawdown, return at 6h/24h) are appended later."""
from common import *
import outcomes

LED = lambda: Ledger("prepump_watch")

def candle_features(candles, created_ts, now_ts):
    """candles: ascending [ts,o,h,l,c,v] 15-min. First-hour window = candles starting before created+60min."""
    if not candles: return {}
    first_hour = [c for c in candles if c[0] < created_ts + 3600]
    if not first_hour: return {}
    up = sum(1 for c in first_hour if c[4] > c[1])
    launch_price = first_hour[0][1]; last_close = first_hour[-1][4]
    return {"n_candles": len(first_hour), "up_frac": round(up / len(first_hour), 3),
            "ret60": round(last_close / launch_price - 1, 4) if launch_price else None, "launch_price": launch_price,
            "last_close": last_close, "last_candle_ts": first_hour[-1][0]}

def decide(f, cfg=None):
    """Pure function: returns (flagged, rule_label, reasons). f = features dict."""
    cfg = cfg or load_config()["prepump_watch"]
    if f.get("hard_block"): return False, "hard_block", [f["hard_block"]]
    if f.get("ret60") is None: return False, "no_candles", ["no first-hour candles"]
    if f.get("stale_candles"): return False, "stale_candles", ["pool candles do not reach current price (likely migrated pool)"]
    a = f["ret60"] >= cfg["ret60_min"]
    b = f.get("up_frac") is not None and f.get("n_candles", 0) >= cfg["min_candles"] and f["up_frac"] >= cfg["up_frac_min"]
    if not (a or b): return False, "momentum_below_threshold", []
    org = f.get("organic_share"); ov = f.get("organic_vol_h1")
    if org is None: return False, "organic_unknown", ["trade sample unavailable"]
    if org < cfg["organic_share_min"]: return False, "bot_volume_discount", [f"organic share {org:.2f} < {cfg['organic_share_min']}"]
    if (ov or 0) < cfg["organic_vol_h1_min"]: return False, "organic_volume_low", [f"organic 1h volume ${ov or 0:,.0f}"]
    rule = "A+B" if a and b else ("A_ret60" if a else "B_upfrac")
    return True, rule, []

def liq_bucket(liq, cfg=None):
    b = (cfg or load_config()["prepump_watch"])["liq_buckets"]
    return sum(1 for x in b if (liq or 0) >= x)

def build_features(pool_row, snap, enr, ts_sum, candles):
    f = {"pool": pool_row["pool"], "mint": pool_row["mint"], "name": pool_row["name"], "dex": pool_row["dex"], "created_at": iso(pool_row["created_ts"]),
         "snap_age_min": snap["age_min"], "price60": snap["dx_price"] or snap["price"], "liq": snap["dx_liq"] or snap["liq"], "fdv": snap["fdv"],
         "vol_h1": snap["vol_h1"], "buys_h1": snap["buys_h1"], "sells_h1": snap["sells_h1"], "buyers_h1": snap["buyers_h1"], "migrated": snap["migrated"]}
    f.update(candle_features(candles, pool_row["created_ts"], snap["ts"]))
    if f.get("last_close") and f["price60"] and not (0.5 <= f["price60"] / f["last_close"] <= 2.0): f["stale_candles"] = True
    if enr and enr["holders"] is not None:
        f.update({"holders": enr["holders"], "top1_pct": enr["top1_pct"], "top10_ex_pool": enr["top10_ex_pool"], "lp_locked_pct": enr["lp_locked_pct"],
                  "mint_auth": enr["mint_auth"], "freeze_auth": enr["freeze_auth"], "creator_bal": enr["creator_bal"], "rugged": enr["rugged"]})
        if enr["mint_auth"] or enr["freeze_auth"]: f["hard_block"] = "active mint/freeze authority"
        if enr["rugged"]: f["hard_block"] = "RugCheck rugged=true"
    if ts_sum and ts_sum["organic_share"] is not None:
        f.update({"organic_share": ts_sum["organic_share"], "trades_sampled": ts_sum["n"], "trades_cov_min": ts_sum["cov_min"], "bot_buyers": ts_sum["bot_buyers"],
                  "uniq_buyers_sample": ts_sum["uniq_buyers"], "organic_vol_h1": round((snap["vol_h1"] or 0) * ts_sum["organic_share"], 2)})
    return f

def evaluate_pending(cfg=None, limit=50):
    from collector import watch_add
    cfg = cfg or load_config(); led = LED(); n = 0
    rows = db().execute("""SELECT p.*, s.ts sts FROM pools p JOIN snapshots s ON s.pool=p.pool AND s.stage='S60' AND s.missed=0
        JOIN enrich e ON e.pool=p.pool AND e.stage='S60' LEFT JOIN evals v ON v.pool=p.pool WHERE p.status='eligible' AND v.pool IS NULL
        AND (EXISTS(SELECT 1 FROM candles c WHERE c.pool=p.pool AND c.stage='S60') OR s.ts + 1800 < ?) LIMIT ?""", (now(), limit)).fetchall()
    for p in rows:
        snap = db().execute("SELECT * FROM snapshots WHERE pool=? AND stage='S60'", (p["pool"],)).fetchone()
        enr = db().execute("SELECT * FROM enrich WHERE pool=? AND stage='S60'", (p["pool"],)).fetchone()
        tsum = db().execute("SELECT * FROM trades_sum WHERE pool=? AND stage='S60'", (p["pool"],)).fetchone()
        cr = db().execute("SELECT data FROM candles WHERE pool=? AND stage='S60'", (p["pool"],)).fetchone()
        f = build_features(p, snap, enr, tsum, json.loads(cr["data"]) if cr else [])
        flagged, rule, why = decide(f, cfg["prepump_watch"])
        f["decision"] = rule; f["reasons"] = why
        if flagged:
            import sources
            be = sources.birdeye_overview(p["mint"])        # holder-count cross-check, flagged coins only (CU-capped)
            f["birdeye_cross_check"] = be if be else "unavailable_or_over_budget"
        price = f.get("price60")
        ins("evals", {"pool": p["pool"], "mint": p["mint"], "ts": snap["ts"], "created_ts": p["created_ts"], "liq": f["liq"], "liq_bucket": liq_bucket(f["liq"], cfg["prepump_watch"]),
                      "flagged": 1 if flagged else 0, "rule": rule, "features": json.dumps(f)})
        if price:
            if flagged:
                led.append("flag", p["pool"], {"mint": p["mint"], "rule": rule, "t0": iso(snap["ts"]), "t0_unix": snap["ts"], "entry_price_paper": price, "features": f,
                                              "paper_only": True, "note": "Hidden paper flag. Not published, not advice."}, ts=snap["ts"])
                watch_add(p["mint"], "prepump_watch", "A", price, p["name"], p["pool"], p["created_ts"], ts=snap["ts"])
            else:
                watch_add(p["mint"], "research_universe", "B", price, p["name"], p["pool"], p["created_ts"], ts=snap["ts"])
        n += 1
    return n

def draw_controls(cfg=None):
    """Seeded matched controls, drawn from evaluated NON-flagged coins using only pre-outcome attributes (launch window, liquidity bucket)."""
    cfg = cfg or load_config(); pc = cfg["prepump_watch"]; led = LED(); n = 0
    flags = [r for r in led.rows("flag")]
    for fl in flags:
        pool = fl["id"]
        if led.has("controls_drawn", pool): continue
        created = parse_iso(fl["data"]["features"]["created_at"])
        if now() < created + pc["ctrl_draw_after_h"] * 3600: continue
        bucket = liq_bucket(fl["data"]["features"]["liq"], pc); w = pc["ctrl_window_h"] * 3600
        used = {c["data"]["mint"] for c in led.rows("control")}
        cand = db().execute("""SELECT pool, mint, features FROM evals WHERE flagged=0 AND liq_bucket=? AND created_ts BETWEEN ? AND ? AND rule NOT IN ('hard_block','no_candles','stale_candles')
            ORDER BY pool""", (bucket, created - w, created + w)).fetchall()
        cand = [c for c in cand if c["mint"] not in used and c["mint"] != fl["data"]["mint"]]
        seed = hashlib.sha256((cfg["config_version"] + pool).encode()).hexdigest(); rng = random.Random(int(seed, 16))
        rng.shuffle(cand); pick = cand[:pc["ctrl_per_flag"]]
        for c in pick:
            f = json.loads(c["features"]); snap = db().execute("SELECT ts FROM snapshots WHERE pool=? AND stage='S60'", (c["pool"],)).fetchone()
            led.append("control", f"{pool}|{c['pool']}", {"for_flag": pool, "mint": c["mint"], "pool": c["pool"], "t0": iso(snap["ts"]), "t0_unix": snap["ts"],
                       "entry_price_paper": f.get("price60"), "features": f, "decision": f.get("decision"), "seed_sha256": seed, "selection_uses_outcomes": False}, ts=snap["ts"])
            n += 1
        led.append("controls_drawn", pool, {"n_candidates": len(cand), "n_drawn": len(pick), "seed_sha256": seed, "bucket": bucket,
                   "window_h": pc["ctrl_window_h"], "state": "matched" if len(pick) >= pc["ctrl_per_flag"] else ("partial" if pick else "no_match")})
    return n

def score_outcomes(cfg=None):
    cfg = cfg or load_config(); led = LED(); n = 0; t = now()
    for typ in ("flag", "control"):
        for r in led.rows(typ):
            d = r["data"]; t0 = d["t0_unix"]; mint = d["mint"]
            for h in cfg["outcome"]["horizons_h"]:
                oid = f"{r['id']}|{h}h"
                if led.has("outcome", oid) or t < t0 + h * 3600 + 900: continue
                pts = outcomes.series(mint, t0, t0 + h * 3600 + 1800)
                res = outcomes.score_window(pts, t0, d["entry_price_paper"], h, cfg["outcome"])
                res.update({"of": typ, "ref": r["id"], "mint": mint, "pool": d.get("pool") or r["id"], "t0": d["t0"], "base_source": "S60 snapshot price"})
                led.append("outcome", oid, res); n += 1
    return n

def tick(score=True):
    evaluate_pending()
    if score: draw_controls(); score_outcomes()
