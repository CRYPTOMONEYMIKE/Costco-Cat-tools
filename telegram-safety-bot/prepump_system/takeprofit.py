"""Component 6: take-profit nudges (paper). When a watched coin reaches 2x/3x/5x its first-seen price (confirmed by 2 consecutive polls,
liquidity >= $1,000) an event is logged. NOTHING is posted. Outcomes at +1h/+6h/+24h record what happened after the nudge level was hit
(price vs nudge price, whether it returned to the first-seen price, max further multiple)."""
from common import *
import outcomes

LED = lambda: Ledger("takeprofit")

def check_coin(w, cfg=None, ts=None):
    cfg = cfg or load_config()["takeprofit"]; led = LED(); out = []
    if not w["first_price"]: return out
    rows = db().execute("SELECT ts, price, liq, vol_m5, buys_m5, sells_m5, pair FROM prices WHERE mint=? AND price IS NOT NULL AND ts>=? ORDER BY ts DESC LIMIT ?",
                        (w["mint"], w["first_ts"], cfg["confirm_polls"] + 1)).fetchall()
    if len(rows) < cfg["confirm_polls"]: return out
    recent = rows[:cfg["confirm_polls"]]; cur = rows[0]
    for k in cfg["multiples"]:
        if led.has("nudge", f"{w['mint']}|{k}x"): continue
        if all(r["price"] / w["first_price"] >= k for r in recent) and (cur["liq"] or 0) >= cfg["min_liq_usd"]:
            e = db().execute("SELECT holders FROM enrich e JOIN pools p ON p.pool=e.pool WHERE p.mint=? AND e.holders IS NOT NULL ORDER BY e.ts DESC LIMIT 1", (w["mint"],)).fetchone()
            # earliest observed touch of the level (not the confirmation time)
            first_touch = db().execute("SELECT MIN(ts) t FROM prices WHERE mint=? AND price>=? AND ts>=?", (w["mint"], k * w["first_price"], w["first_ts"])).fetchone()["t"]
            row = led.append("nudge", f"{w['mint']}|{k}x", {"mint": w["mint"], "symbol": w["symbol"], "multiple": k, "first_seen_price": w["first_price"], "first_seen_at": iso(w["first_ts"]),
                 "first_seen_source": w["source"], "tier": w["tier"], "t0": iso(cur["ts"]), "t0_unix": cur["ts"], "entry_price_paper": cur["price"], "level_first_touched": iso(first_touch),
                 "price_now_x": round(cur["price"] / w["first_price"], 3), "liq": cur["liq"], "vol_m5": cur["vol_m5"], "buys_m5": cur["buys_m5"], "sells_m5": cur["sells_m5"],
                 "holders_last_known": e["holders"] if e else None, "hours_since_first_seen": round((cur["ts"] - w["first_ts"]) / 3600, 2),
                 "wording_if_ever_used": "educational: some members may consider taking initials out"}, ts=cur["ts"])
            if row: out.append(row)
    return out

def score_outcomes(cfg=None):
    cfg = cfg or load_config(); led = LED(); n = 0; t = now()
    for r in led.rows("nudge"):
        d = r["data"]; t0 = d["t0_unix"]
        for h in (1, 6, 24):
            oid = f"{r['id']}|{h}h"
            if led.has("outcome", oid) or t < t0 + h * 3600 + 900: continue
            pts = outcomes.series(d["mint"], t0, t0 + h * 3600 + 1800)
            res = outcomes.score_window(pts, t0, d["entry_price_paper"], h, cfg["outcome"], expected_gap_min=10)
            fp = d["first_seen_price"]
            res.update({"ref": r["id"], "mint": d["mint"], "multiple": d["multiple"], "t0": d["t0"],
                        "back_to_first_seen_within": 1 if any(p[1] <= fp for p in pts if t0 < p[0] <= t0 + h * 3600) else 0,
                        "lower_at_end_than_nudge": 1 if res.get("ret_end", 0) < 0 else 0,
                        "further_x_vs_nudge_peak": res.get("peak_x")})
            led.append("outcome", oid, res); n += 1
    return n

def tick(score=True):
    for w in db().execute("SELECT * FROM watch WHERE active=1").fetchall(): check_coin(w)
    if score: score_outcomes()
