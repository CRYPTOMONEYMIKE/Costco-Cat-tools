"""Component 7: 'Late to the party' flag (paper). Triggers:
  (a) collector first sight (+15 min snapshot) already up >= +100% since launch (GeckoTerminal 1h change on a <1h-old pool),
  (b) existing scan candidate first seen already up >= +100% (candle-based since-launch multiple when pool <=24h old, else 24h change),
  (c) a known 'late caller' (caller_timing late list) just posted the coin.
Each flag logs the facts at flag time; outcomes (1h/6h/24h price change) are appended later."""
from common import *
import outcomes

LED = lambda: Ledger("late_party")

def flag(mint, kind, price, facts, ts=None, symbol=None, pool=None):
    from collector import watch_add
    ts = ts or now(); led = LED()
    row = led.append("flag", f"{kind}|{mint}", {"mint": mint, "trigger": kind, "t0": iso(ts), "t0_unix": ts, "entry_price_paper": price, "facts": facts,
                     "note": "Factual flag: coin was already well above its launch price (or promoted by an account whose past posts mostly came after the move) when first seen."}, ts=ts)
    if row and price: watch_add(mint, f"late_party:{kind}", "A", price, symbol, pool, ts=ts)
    return row

def check_collector_s15(pool, mint, row, cfg=None):
    cfg = cfg or load_config(); pc = row.get("pc_h1"); price = row.get("dx_price") or row.get("price")
    if pc is not None and pc >= cfg["late"]["min_gain_pct"] and price and (row.get("liq") or 0) >= 1000:   # liq>=$1k sanity guard added 16:15 Nov 9 (before any outcome existed)
        flag(mint, "collector_first_sight_up100", price, {"pc_since_launch_pct": pc, "liq": row.get("liq"), "vol_h1": row.get("vol_h1"),
             "age_min": row.get("age_min"), "pool": pool, "source": "GeckoTerminal h1 change at +15min snapshot"}, ts=row["ts"], pool=pool)

def since_launch_x(pool_or_mint_pair, created_ms, price_now):
    """Candle-based multiple (first candle open -> now) for a pool <= ~25h old; None if unavailable."""
    import sources
    if not created_ms or time.time() - created_ms / 1000 > 24 * 3600: return None
    c = sources.gt_ohlcv(pool_or_mint_pair, 15, 100)
    if not c: return None
    return price_now / c[0][1] if c[0][1] else None

def check_first_sight(mint, source, ts=None, symbol=None, extra=None):
    """For scan/caller ingests: look up the best pair now and flag if already >= +100% over launch or 24h."""
    import sources
    ts = ts or now(); cfg = load_config()["late"]
    d = sources.dx_tokens([mint]); p = (d or {}).get(mint)
    if not p or not p["price"]: return None
    x = since_launch_x(p["pair"], (p["created_ts"] or 0) * 1000, p["price"]) if p.get("created_ts") else None
    gain = (x - 1) * 100 if x else None
    basis = "candles_since_launch" if x else "dexscreener_h24"
    if gain is None: gain = p.get("pc_h24")
    facts = {"gain_pct": gain, "basis": basis, "pair": p["pair"], "liq": p["liq"], "vol_h24": p["vol_h24"], "source": source, "pc_h1": p["pc_h1"], "pc_h6": p["pc_h6"], "pc_h24": p["pc_h24"],
             "pair_age_h": round((time.time() - p["created_ts"]) / 3600, 2) if p.get("created_ts") else None}
    if extra: facts.update(extra)
    if gain is not None and gain >= cfg["min_gain_pct"]:
        return flag(mint, f"first_sight_up100|{source}", p["price"], facts, ts, symbol or p["symbol"], p["pair"])
    # not late by price: still record (no flag) so the denominator is honest
    ins("ingest_seen", {"k": f"nolate|{source}|{mint}", "ts": ts})
    return None

def check_caller_post(handle, mint, post_ts, post_url=None, price=None):
    """Flag when a known late caller posts a coin. Requires caller_timing output."""
    import caller_timing
    late = {c["handle"].lower(): c for c in caller_timing.late_callers()}
    c = late.get(handle.lower())
    if not c: return None
    import sources
    p = (sources.dx_tokens([mint]) or {}).get(mint)
    price = price or (p or {}).get("price")
    return flag(mint, f"known_late_caller|{handle}", price, {"caller": handle, "caller_median_pct_since_post": c["median_pct_since_post"], "caller_late_share": c["late_share"],
        "caller_posts_measured": c["n"], "post_url": post_url, "post_time": iso(post_ts), "liq": (p or {}).get("liq")}, post_ts, (p or {}).get("symbol"), (p or {}).get("pair"))

def score_outcomes(cfg=None):
    cfg = cfg or load_config(); led = LED(); n = 0; t = now()
    for r in led.rows("flag"):
        d = r["data"]; t0 = d["t0_unix"]
        for h in (1, 6, 24):
            oid = f"{r['id']}|{h}h"
            if led.has("outcome", oid) or t < t0 + h * 3600 + 900 or not d.get("entry_price_paper"): continue
            pts = outcomes.series(d["mint"], t0, t0 + h * 3600 + 1800)
            res = outcomes.score_window(pts, t0, d["entry_price_paper"], h, cfg["outcome"], expected_gap_min=10)
            res.update({"ref": r["id"], "mint": d["mint"], "trigger": d["trigger"], "t0": d["t0"],
                        "fell_50pct": 1 if res.get("min_ret_within", 0) <= -0.5 else 0, "ended_below_flag_price": 1 if res.get("ret_end", 0) < 0 else 0})
            led.append("outcome", oid, res); n += 1
    return n

def tick(score=True):
    if score: score_outcomes()
