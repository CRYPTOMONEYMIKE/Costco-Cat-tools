"""Price-series outcome scoring shared by every component (prepump_watch, controls, dump-risk, take-profit, late flags).
Series = our own poller samples (DexScreener best pair, ~5 min then ~15 min) plus the stage snapshots. Rules fixed in advance."""
from common import *

def series(mint, t0, t1, extra=()):
    rows = db().execute("SELECT ts, price, liq FROM prices WHERE mint=? AND ts>=? AND ts<=? AND price IS NOT NULL ORDER BY ts", (mint, t0, t1)).fetchall()
    pts = [(r["ts"], r["price"], r["liq"]) for r in rows]
    for e in extra: pts.append(e)
    # stage snapshots (pool-based) for this mint fill early gaps
    srows = db().execute("""SELECT s.ts, COALESCE(s.dx_price, s.price) p, COALESCE(s.dx_liq, s.liq) l FROM snapshots s JOIN pools o ON o.pool=s.pool
        WHERE o.mint=? AND s.ts>=? AND s.ts<=? AND s.missed=0 AND COALESCE(s.dx_price, s.price) IS NOT NULL""", (mint, t0, t1)).fetchall()
    pts += [(r["ts"], r["p"], r["l"]) for r in srows]
    return sorted(set(pts))

def score_window(pts, t0, base, horizon_h, cfg=None, expected_gap_min=15):
    """pts: [(ts, price, liq)] within [t0, t0+horizon]; base = reference price at t0. Pure function (tested)."""
    cfg = cfg or load_config()["outcome"]
    end = t0 + horizon_h * 3600
    pts = [p for p in pts if t0 < p[0] <= end and p[1] is not None and p[1] > 0]
    if not pts or not base or base <= 0:
        return {"horizon_h": horizon_h, "n_points": 0, "coverage_ok": False, "reason": "no_points"}
    peak = base; mdd = 0.0; trough = base; peak_x = 1.0; hit_ts = None
    gaps = []; prev = t0
    for ts, p, _l in pts:
        gaps.append((ts - prev) / 60); prev = ts
        if p > peak: peak = p
        mdd = min(mdd, p / peak - 1)
        trough = min(trough, p); peak_x = max(peak_x, p / base)
        if hit_ts is None and p / base >= cfg["hit_x"]: hit_ts = ts
    gaps.append((end - prev) / 60)
    last = pts[-1]
    expected = horizon_h * 60 / expected_gap_min
    cov = min(1.0, len(pts) / max(1.0, expected * 0.5)) if horizon_h > 1 else min(1.0, len(pts) / 3)
    full = (pts[-1][0] >= end - max(30 * 60, horizon_h * 3600 * 0.1))
    return {"horizon_h": horizon_h, "n_points": len(pts), "base_price": base, "peak_x": round(peak_x, 4),
            "hit_2x": 1 if hit_ts else 0, "hit_ts": iso(hit_ts) if hit_ts else None,
            "ret_end": round(last[1] / base - 1, 4), "last_ts": iso(last[0]), "last_liq": last[2],
            "min_ret_within": round(trough / base - 1, 4), "max_drawdown_from_peak": round(mdd, 4),
            "max_gap_min": round(max(gaps), 1), "window_fully_observed": bool(full),
            "coverage_ok": bool(full and cov >= cfg["min_coverage"])}

def price_at(pts, t, tol_s=1800):
    """Last observed price at or before t (within tol)."""
    best = None
    for ts, p, _ in pts:
        if ts <= t and t - ts <= tol_s: best = (ts, p)
    return best
