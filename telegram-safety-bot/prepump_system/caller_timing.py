"""Component 4: caller timing score from Caller Receipts history (research_work/repeat_callers.json + top_callers.json).
Per post: pct_since_post (price now vs price at post) and distance below the pool high at post time.
 early  = price was >= +25% higher later (post came before further upside)
 late   = price was <= -50% lower later OR post made within 15% of the pool high with a later loss
 other  = neither.
Factual measurement of post timing vs market only; says nothing about motive, payment or honesty of anyone."""
from common import *

RES = CODE.parent / "research_work"
LED = lambda: Ledger("caller_timing")

def load_posts():
    posts = []
    try:
        rc = json.loads((RES / "repeat_callers.json").read_text())
        for h, lst in rc.items():
            for p in lst:
                if p.get("pct_since_post") is None: continue
                posts.append({"handle": h, "mint": p.get("mint"), "sym": p.get("sym"), "post_url": p.get("claim_url"), "post_time_utc": p.get("claim_created_at_utc"),
                              "pct_since_post": p["pct_since_post"], "pct_below_high": p.get("pct_below_pool_high_at_post"), "cohort": "memecoin_promo_repeat_callers"})
    except Exception: pass
    try:
        tc = json.loads((RES / "top_callers.json").read_text())
        for p in tc.get("all_calls", []):
            if p.get("pct_since_post") is None: continue
            posts.append({"handle": p["handle"], "mint": p.get("mint"), "sym": p.get("ticker"), "post_url": p.get("claim_url"), "post_time_utc": p.get("claim_created_at_utc"),
                          "pct_since_post": p["pct_since_post"], "pct_below_high": None, "cohort": "top_ct_callers"})
    except Exception: pass
    # forward-measured posts from our own ingest (ledger 'post_outcome' rows)
    try:
        for r in LED().rows("post_outcome"):
            d = r["data"]
            posts.append({"handle": d["handle"], "mint": d["mint"], "sym": d.get("sym"), "post_url": d.get("post_url"), "post_time_utc": d.get("post_time"),
                          "pct_since_post": d["pct_since_post_24h"], "pct_below_high": None, "cohort": "forward_measured_24h"})
    except Exception: pass
    return posts

def classify(p, cfg=None):
    cfg = cfg or load_config()["caller"]; pct = p["pct_since_post"]; bh = p.get("pct_below_high")
    if pct >= cfg["early_min_pct"]: return "early"
    if pct <= cfg["late_max_pct"]: return "late"
    if bh is not None and bh >= -cfg["near_high_pct"] and pct < 0: return "late"
    return "other"

def score(posts=None, cfg=None):
    cfg = cfg or load_config()["caller"]; posts = posts if posts is not None else load_posts(); by = {}
    seen = set()
    for p in posts:
        k = (p["handle"], p.get("mint"), p.get("post_url"))
        if k in seen: continue
        seen.add(k); p["class"] = classify(p, cfg); by.setdefault(p["handle"], []).append(p)
    out = []
    for h, ps in by.items():
        n = len(ps); e = sum(1 for p in ps if p["class"] == "early"); l = sum(1 for p in ps if p["class"] == "late")
        out.append({"handle": h, "n": n, "median_pct_since_post": round(median([p["pct_since_post"] for p in ps]), 2), "early_share": round(e / n, 3), "late_share": round(l / n, 3),
                    "n_early": e, "n_late": l, "cohorts": sorted({p["cohort"] for p in ps}), "posts": [{k: p.get(k) for k in ("sym", "mint", "post_url", "post_time_utc", "pct_since_post", "pct_below_high", "class")} for p in ps]})
    out.sort(key=lambda c: (-c["early_share"], -c["median_pct_since_post"]))
    return out

def late_callers(min_posts=None):
    cfg = load_config(); mp = min_posts or cfg["late"]["late_caller_min_posts"]
    p = P.data / "caller_scores.json"
    sc = json.loads(p.read_text())["callers"] if p.exists() else score()
    return [c for c in sc if c["n"] >= mp and c["late_share"] >= cfg["late"]["late_caller_late_share"]]
def early_callers(min_posts=None):
    cfg = load_config(); mp = min_posts or cfg["caller"]["min_posts_listed"]
    p = P.data / "caller_scores.json"
    sc = json.loads(p.read_text())["callers"] if p.exists() else score()
    return [c for c in sc if c["n"] >= mp and c["early_share"] >= 0.5]

def run():
    sc = score(); allp = [p for c in sc for p in c["posts"]]
    summary = {"generated_at": iso(), "posts_scored": len(allp), "callers": sc,
               "overall_median_pct_since_post": median([p["pct_since_post"] for p in allp]),
               "overall_early_share": round(sum(1 for p in allp if p["class"] == "early") / len(allp), 3) if allp else None,
               "overall_late_share": round(sum(1 for p in allp if p["class"] == "late") / len(allp), 3) if allp else None,
               "method": __doc__.strip()}
    (P.data / "caller_scores.json").write_text(json.dumps(summary, indent=1))
    early = [c for c in sc if c["n"] >= load_config()["caller"]["min_posts_listed"] and c["early_share"] >= 0.5]
    late = late_callers()
    (P.data / "early_callers.json").write_text(json.dumps({"generated_at": iso(), "criteria": "n>=2 posts and >=50% classified early", "callers": early}, indent=1))
    (P.data / "late_callers.json").write_text(json.dumps({"generated_at": iso(), "criteria": "n>=2 posts and >=60% classified late (price later <= -50%, or posted within 15% of pool high then lower)", "callers": late}, indent=1))
    led = LED(); stamp = datetime.datetime.now(TZ).strftime("%Y-%m-%d")
    rid = led.append("snapshot", f"{stamp}", {"posts_scored": len(allp), "n_callers": len(sc), "early_callers": [c["handle"] for c in early], "late_callers": [c["handle"] for c in late],
                    "overall_median_pct_since_post": summary["overall_median_pct_since_post"], "overall_early_share": summary["overall_early_share"], "overall_late_share": summary["overall_late_share"],
                    "per_caller": [{k: c[k] for k in ("handle", "n", "median_pct_since_post", "early_share", "late_share")} for c in sc]})
    return summary

if __name__ == "__main__":
    s = run(); print(json.dumps({k: s[k] for k in s if k not in ("callers", "method")}, indent=1))
