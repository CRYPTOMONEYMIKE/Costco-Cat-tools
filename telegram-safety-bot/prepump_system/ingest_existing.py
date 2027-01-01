"""Bridges the existing Red Flags scan + Caller Receipts data into the paper system (read-only on their files).
 - new scan candidates (observations/*/baseline.json records role=candidate, observed AFTER system start) -> tier-A watch + late-party first-sight check
 - new caller posts (caller/posts/P_*.json, research_work/repeat_callers.json, caller_inbox.jsonl) -> ledger 'post' row, tier-A watch, late-caller check, +24h post_outcome
Forward-only: nothing observed before system_start is back-filled, because first-seen prices must be real."""
import sys
from common import *
import sources, latecomer, caller_timing
from collector import watch_add

TG = CODE.parent
def system_start():
    v = meta_get("system_start")
    if not v: meta_set("system_start", now()); v = meta_get("system_start")
    return float(v)

def ingest_scans():
    n = 0; s0 = system_start(); led = Ledger("late_party")
    for f in sorted((TG / "observations").glob("*/baseline.json")):
        try: d = json.loads(f.read_text())
        except Exception: continue
        obs = parse_iso(d.get("observed_at"))
        if not obs or obs < s0: continue
        for r in d.get("records", []):
            if r.get("role") != "candidate" or not r.get("mint"): continue
            k = f"scan|{d.get('batch')}|{r['mint']}"
            if db().execute("SELECT 1 FROM ingest_seen WHERE k=?", (k,)).fetchone(): continue
            db().execute("INSERT OR IGNORE INTO ingest_seen VALUES(?,?)", (k, now()))
            m = (r.get("market") or {})
            watch_add(r["mint"], "scan_candidate", "A", m.get("price_usd"), r.get("symbol"), m.get("pool"), ts=obs)
            latecomer.check_first_sight(r["mint"], f"scan:{d.get('batch')}", ts=obs, symbol=r.get("symbol")); n += 1
    return n

_CT_LED = [None]
def _ct_led():
    # Dec 6 2026 fix: one shared Ledger object. A new one per post re-read the whole 11 MB caller_timing ledger for every one of ~7,800
    # repeat-caller rows, so this step took ~10 minutes every 10 minutes and starved the price poller. Ledger._index refreshes itself if the file grows.
    if _CT_LED[0] is None: _CT_LED[0] = caller_timing.LED()
    return _CT_LED[0]

def ingest_caller_post(handle, mint, post_ts, url=None, sym=None, source="auto"):
    led = _ct_led(); pid = f"{handle}|{mint}|{url or int(post_ts)}"
    if led.has("post", pid): return None
    p = (sources.dx_tokens([mint]) or {}).get(mint); price = (p or {}).get("price")
    row = led.append("post", pid, {"handle": handle, "mint": mint, "sym": sym or (p or {}).get("symbol"), "post_url": url, "post_time": iso(post_ts), "post_ts": post_ts,
                     "ingested_at": iso(), "ingest_ts": now(), "lag_min": round((now() - post_ts) / 60, 1), "price_at_ingest": price, "liq": (p or {}).get("liq"),
                     "pair_age_h": round((now() - p["created_ts"]) / 3600, 2) if p and p.get("created_ts") else None, "source": source})
    if price: watch_add(mint, f"caller_post:{handle}", "A", price, sym or (p or {}).get("symbol"), (p or {}).get("pair"))
    latecomer.check_caller_post(handle, mint, post_ts, url, price)
    return row

def ingest_calls():
    n = 0; s0 = system_start()
    for f in sorted((TG / "caller" / "posts").glob("P_*.json")):
        handle = f.stem[2:]
        try: d = json.loads(f.read_text())
        except Exception: continue
        for tw in (d.get("data") if isinstance(d, dict) else d) or []:
            ts = parse_iso(tw.get("created_at"))
            if not ts or ts < s0: continue
            for m in set(MINT_RE.findall(tw.get("text", ""))):
                if len(m) >= 40 and ingest_caller_post(handle, m, ts, tw.get("url"), source="caller_posts_file"): n += 1
    try:
        rc = json.loads((TG / "research_work" / "repeat_callers.json").read_text())
        for h, lst in rc.items():
            for p in lst:
                ts = parse_iso(p.get("claim_created_at_utc"))
                if ts and ts >= s0 and p.get("mint") and ingest_caller_post(h, p["mint"], ts, p.get("claim_url"), p.get("sym"), "repeat_callers"): n += 1
    except Exception: pass
    inbox = P.data / "caller_inbox.jsonl"
    if inbox.exists():
        for line in inbox.read_text().splitlines():
            try: e = json.loads(line)
            except Exception: continue
            if ingest_caller_post(e["handle"], e["mint"], e.get("post_ts") or now(), e.get("url"), e.get("sym"), "inbox"): n += 1
    return n

def score_post_outcomes():
    import outcomes
    led = _ct_led(); n = 0; t = now()
    for r in led.rows("post"):
        d = r["data"]; oid = r["id"]
        if led.has("post_outcome", oid) or led.has("post_unscored", oid) or t < d["ingest_ts"] + 24 * 3600 + 900 or not d.get("price_at_ingest"): continue
        if d["lag_min"] > 60: led.append("post_unscored", oid, {"reason": "ingested >60 min after post; price-at-post unknown"}); continue
        pts = outcomes.series(d["mint"], d["ingest_ts"], d["ingest_ts"] + 24 * 3600 + 1800)
        res = outcomes.score_window(pts, d["ingest_ts"], d["price_at_ingest"], 24, expected_gap_min=15)
        if not res.get("n_points"): led.append("post_unscored", oid, {"reason": "no price points"}); continue
        led.append("post_outcome", oid, {"handle": d["handle"], "mint": d["mint"], "sym": d.get("sym"), "post_url": d.get("post_url"), "post_time": d["post_time"],
                   "pct_since_post_24h": round(res["ret_end"] * 100, 2), "peak_x": res["peak_x"], "coverage_ok": res["coverage_ok"]}); n += 1
    return n

def tick():
    system_start()
    out = {"scans": ingest_scans(), "calls": ingest_calls(), "post_outcomes": score_post_outcomes()}
    try:
        import callercluster
        out["callercluster"] = callercluster.tick(force=True)
    except Exception as e:
        out["callercluster"] = {"error": type(e).__name__}
    return out

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "add-caller-post":
        h, m = sys.argv[2], sys.argv[3]; url = sys.argv[4] if len(sys.argv) > 4 else None
        with open(P.data / "caller_inbox.jsonl", "a") as f: f.write(json.dumps({"handle": h, "mint": m, "url": url, "post_ts": now()}) + "\n")
        print("queued")
    else: print(tick())
