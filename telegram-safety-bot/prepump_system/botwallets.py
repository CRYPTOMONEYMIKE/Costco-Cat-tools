"""Component 3: sniper-bot discount. Organic-volume metric excludes the 29 research bot-like wallets plus any newly detected ones.
Labels are neutral pattern descriptions ('bot-like activity'), never claims about intent or identity."""
from common import *
import sources

WL = CODE.parent / "prepump_research" / "wallet_watchlist.json"
LED = lambda: Ledger("botwallets")

def seed_wallets():
    try: return {w["address"]: w for w in json.loads(WL.read_text())["wallets"]}
    except Exception: return {}
def dyn_path(): return P.data / "bot_wallets_dynamic.json"
def dynamic_wallets():
    p = dyn_path()
    return json.loads(p.read_text()) if p.exists() else {}
_cache = {"t": 0, "set": set()}
def bot_set(force=False):
    if force or now() - _cache["t"] > 60:
        _cache["set"] = set(seed_wallets()) | set(dynamic_wallets()); _cache["t"] = now()
    return _cache["set"]

def seed_ledger():
    """First-run: one evidence row per research-seed wallet (cites findings.md; read-only RPC research on Nov 9)."""
    led = LED(); n = 0
    for addr, w in seed_wallets().items():
        r = led.append("bot_wallet_added", addr, {"source": "research_seed", "classification": w.get("classification"),
            "confidence": w.get("confidence"), "evidence": w.get("evidence"), "tokens_hit_winners": w.get("tokens_hit_winners"),
            "early_entry_seconds_after_launch": w.get("early_entry_seconds_after_launch"),
            "evidence_file": str(WL)}, once=True)
        n += 1 if r else 0
    return n

def organic_summary(trades, created_ts=None, bots=None):
    """trades: normalized GT trades (last <=300). Returns volume split with bot-like wallets excluded."""
    bots = bot_set() if bots is None else bots
    tot = sum(t["usd"] or 0 for t in trades); bot = sum((t["usd"] or 0) for t in trades if t["wallet"] in bots)
    ts = [t["ts"] for t in trades if t["ts"]]
    buyers = {t["wallet"] for t in trades if t["kind"] == "buy"}
    return {"n": len(trades), "total_usd": round(tot, 2), "bot_usd": round(bot, 2),
            "organic_share": round(1 - bot / tot, 4) if tot > 0 else None,
            "buys": sum(1 for t in trades if t["kind"] == "buy"), "sells": sum(1 for t in trades if t["kind"] == "sell"),
            "uniq_buyers": len(buyers), "bot_buyers": len(buyers & bots),
            "cov_min": round((max(ts) - min(ts)) / 60, 2) if ts else 0.0}

def record_early_buys(pool, mint, created_ts, trades, max_delay_s=60):
    n = 0
    for t in trades:
        if t["kind"] != "buy" or not t["wallet"] or not t["ts"] or created_ts is None: continue
        d = t["ts"] - created_ts
        if 0 <= d <= max_delay_s:
            n += ins("early_buys", {"wallet": t["wallet"], "pool": pool, "mint": mint, "tx": t["tx"] or "", "delay_s": d, "usd": t["usd"], "ts": t["ts"]})
    return n

def detect_new(cfg=None, rpc_check=True):
    """Auto-add wallets that buy within the first N s of >=K distinct launches (or within 60 s of >=M launches) in our own collected data."""
    cfg = cfg or load_config()["bots"]; known = bot_set(force=True); led = LED(); added = []
    rows = db().execute("""SELECT wallet, COUNT(DISTINCT pool) pools_all,
        COUNT(DISTINCT CASE WHEN delay_s<=? THEN pool END) fast, COUNT(DISTINCT CASE WHEN delay_s<=60 THEN pool END) p60,
        MIN(delay_s) mind FROM early_buys GROUP BY wallet HAVING fast>=? OR p60>=?""",
        (cfg["first_seconds"], cfg["min_pools_fast"], cfg["min_pools_60s"])).fetchall()
    checks = 0
    for r in rows:
        w = r["wallet"]
        if w in known or led.has("bot_wallet_added", w): continue
        ev = db().execute("SELECT pool, mint, delay_s, usd, ts FROM early_buys WHERE wallet=? AND delay_s<=60 ORDER BY ts", (w,)).fetchall()
        evid = [{"mint": e["mint"], "pool": e["pool"], "delay_s": round(e["delay_s"], 1), "usd": round(e["usd"] or 0, 2), "at": iso(e["ts"])} for e in ev][:20]
        act = None
        if rpc_check and checks < cfg["max_rpc_checks_per_tick"]:
            checks += 1; sigs = sources.rpc_sigs(w, limit=1000)
            if isinstance(sigs, list) and sigs:
                bt = [s.get("blockTime") for s in sigs if s.get("blockTime")]
                act = {"n_sigs_page": len(sigs), "capped": len(sigs) >= 1000, "span_h": round((max(bt) - min(bt)) / 3600, 2) if bt else None}
        why = (f"bought within {cfg['first_seconds']}s of launch in {r['fast']} distinct launches" if r["fast"] >= cfg["min_pools_fast"]
               else f"bought within 60s of launch in {r['p60']} distinct launches")
        data = {"source": "auto_detect", "rule": why, "classification": "bot_like_timing_pattern (sniper, trading bot or serial launcher; cannot tell which)", "confidence": "moderate" if r["fast"] >= 5 else "low",
                "launches_fast": r["fast"], "launches_60s": r["p60"], "min_delay_s": round(r["mind"], 1), "rpc_activity": act,
                "evidence": evid, "note": "Pattern label only: describes timing/frequency of buys, not intent or identity."}
        if led.append("bot_wallet_added", w, data):
            d = dynamic_wallets(); d[w] = {"added": iso(), "rule": why}; dyn_path().write_text(json.dumps(d, indent=1)); added.append(w)
    if added: bot_set(force=True)
    return added
