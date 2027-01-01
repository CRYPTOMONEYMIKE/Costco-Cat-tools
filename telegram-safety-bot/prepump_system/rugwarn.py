#!/usr/bin/env python3
"""Component 11: PRIVATE, PAPER-ONLY early rug/dump warning tracker (rugwarn-v1). Nothing posts, nothing trades, no wallets are connected (read-only data only).
Detector (pre-registered in rugwarn_config.json): first meaningful liquidity removal (LP down >=15% in one tick / 15 min), creator-wallet sells, top-holder dumps.
  lp_drop_15, lp_removal_excess  : replayed on stored DexScreener polls (prices table)           -> backfill + forward
  dev_sell_rc, topholder_dump_rc : RugCheck refreshes (holder_hist)                               -> backfill + forward
  dev_sell_rpc, topholder_dump_rpc: Helius/Solana RPC token-account balances, budget-capped      -> forward only
Every warning is a row in ledgers/rugwarn.jsonl (hash-chained, append-only); what happened after 2h/6h/24h (pool drained? price drawdown? lead time) is appended later as NEW outcome rows.
Commands: tick | backfill | report | status | selftest"""
import sys, csv, argparse
from common import *
import sources

SCHEMA = """CREATE TABLE IF NOT EXISTS rw_rpc(mint TEXT, role TEXT, owner TEXT, acct TEXT, base_amt REAL, max_amt REAL, last_amt REAL, last_ts REAL, pct REAL, fired INTEGER DEFAULT 0, misses INTEGER DEFAULT 0, PRIMARY KEY(mint, role, owner));
CREATE TABLE IF NOT EXISTS rw_cursor(k TEXT PRIMARY KEY, v REAL);"""
def rdb():
    d = db(); d.executescript(SCHEMA); return d
def rcfg(): return json.loads((CODE / "rugwarn_config.json").read_text())
LED = lambda: Ledger("rugwarn")
def pair8(p): return (p or "")[:8]
def cur_get(k, default=0.0):
    r = rdb().execute("SELECT v FROM rw_cursor WHERE k=?", (k,)).fetchone(); return r["v"] if r else default
def cur_set(k, v): rdb().execute("INSERT OR REPLACE INTO rw_cursor VALUES(?,?)", (k, v))
def start_ts():
    v = meta_get("rugwarn_start_ts")
    if v is None: meta_set("rugwarn_start_ts", now()); v = meta_get("rugwarn_start_ts")
    return float(v)

def val(o, dead=1000):
    """Value per token of an observation: 0 when the pair vanished or the pool is effectively dead (same convention as exitsim).
    Returns None when the pool is still live but the stored price is missing — callers must skip, not invent a value."""
    if o["pair"] == "GONE" or (o["liq"] is not None and o["pair"] != "gt" and o["liq"] < dead): return 0.0
    return o["price"]

def is_rug_event(obs, dead, dump_x, ref_px):
    """True if this observation is a drain (val 0) or a dump to <= dump_x * ref_px.
    Missing prices are skipped (False): we never invent a price or a dump."""
    if ref_px is None: return False
    v = val(obs, dead)
    if v is None: return False
    return v == 0.0 or v <= dump_x * ref_px

# ---------------------------------------------------------------- pure detectors
def detect_lp(obs, i, cfg):
    """obs: ascending dicts {ts, price, liq, pair}. Returns list of (signal, facts) for observation i (pure, causal)."""
    L = cfg["lp"]; cur = obs[i]; out = []
    if i == 0: return out
    prior = [r for r in obs[:i] if r["ts"] >= cur["ts"] - L["window_min"] * 60] or []
    if obs[i - 1] not in prior: prior.append(obs[i - 1])
    if cur["pair"] == "GONE":
        ref_rows = [r for r in prior if r["pair"] != "GONE" and r["liq"]]
        if ref_rows:
            ref = max(r["liq"] for r in ref_rows)
            if ref >= L["min_ref_liq"]:
                out.append(("lp_drop_15", {"liq_ref_usd": round(ref, 0), "liq_now_usd": 0.0, "liq_change_pct": -100.0, "price_change_pct": None, "already_drained_at_warning": True, "detail": "pair no longer returned by DexScreener"}))
        return out
    same = [r for r in prior if r["pair"] == cur["pair"] and r["liq"]]
    if not same or cur["liq"] is None: return out
    refr = max(same, key=lambda r: r["liq"]); ref = refr["liq"]
    if ref < L["min_ref_liq"]: return out
    chg = (cur["liq"] / ref - 1) * 100
    if chg <= -L["drop_pct"]:
        pc = (cur["price"] / refr["price"] - 1) * 100 if (cur["price"] and refr["price"]) else None
        facts = {"liq_ref_usd": round(ref, 0), "liq_now_usd": round(cur["liq"], 0), "liq_change_pct": round(chg, 1), "price_change_pct": round(pc, 1) if pc is not None else None,
                 "ref_obs_ts": iso(refr["ts"]), "minutes_since_ref": round((cur["ts"] - refr["ts"]) / 60, 1), "already_drained_at_warning": cur["liq"] < cfg["outcome"]["dead_liq_usd"]}
        out.append(("lp_drop_15", facts))
        if pc is not None and (chg - pc) <= -L["excess_pts"]: out.append(("lp_removal_excess", dict(facts, excess_pts=round(chg - pc, 1))))
    return out

def detect_holders(rows, i, cfg):
    """rows: ascending holder_hist dicts {ts, holders, top10_ex_pool, creator, creator_bal, toph(list)}. Detect at refresh i vs earlier refreshes."""
    H = cfg["holders"]; out = []
    if i == 0: return out
    cur = rows[i]; prev = rows[i - 1]
    if cur.get("creator_bal") is not None:
        pb = max((r.get("creator_bal") or 0) for r in rows[:i])
        if pb > 0 and cur["creator_bal"] <= pb * (1 - H["dev_drop_pct"] / 100):
            out.append(("dev_sell_rc", {"creator": cur.get("creator"), "creator_balance_before_max": pb, "creator_balance_now": cur["creator_bal"], "change_pct": round((cur["creator_bal"] / pb - 1) * 100, 1),
                                         "refresh_gap_min": round((cur["ts"] - prev["ts"]) / 60, 1), "note": "a balance drop may be a sale or a transfer between the creator's own wallets"}))
    pm = {h["owner"]: h for h in (prev.get("toph") or []) if not h.get("pool")}; sellers = []
    for h in [x for x in (cur.get("toph") or []) if not x.get("pool")][:10]:
        o = pm.get(h["owner"])
        if o and o.get("amt") and (o.get("pct") or 0) >= H["min_wallet_pct"] and h.get("amt") is not None and h["amt"] <= o["amt"] * (1 - H["wallet_drop_pct"] / 100):
            sellers.append({"wallet": h["owner"], "pct_before": o["pct"], "pct_now": h.get("pct"), "change_pct": round((h["amt"] / o["amt"] - 1) * 100, 1), "is_creator": h["owner"] == cur.get("creator")})
    # a wallet that left the top-20 entirely while holding >= min_wallet_pct before is a dump/transfer too
    cur_owners = {h["owner"] for h in (cur.get("toph") or [])}
    for o in (prev.get("toph") or [])[:10]:
        if not o.get("pool") and (o.get("pct") or 0) >= H["min_wallet_pct"] and o["owner"] not in cur_owners and (cur.get("toph") or []):
            sellers.append({"wallet": o["owner"], "pct_before": o["pct"], "pct_now": None, "change_pct": -100.0, "is_creator": o["owner"] == cur.get("creator"), "left_top20": True})
    agg = None
    if cur.get("top10_ex_pool") is not None and prev.get("top10_ex_pool"):
        agg = (1 - cur["top10_ex_pool"] / prev["top10_ex_pool"]) * 100
    if sellers or (agg is not None and agg >= H["top10_drop_rel_pct"]):
        out.append(("topholder_dump_rc", {"wallets_reducing": sellers[:5], "top10_ex_pool_before": prev.get("top10_ex_pool"), "top10_ex_pool_now": cur.get("top10_ex_pool"), "top10_rel_change_pct": round(-agg, 1) if agg is not None else None,
                                          "refresh_gap_min": round((cur["ts"] - prev["ts"]) / 60, 1), "note": "holdings fell; a reduction can be a sale or a transfer"}))
    return out

def detect_rpc_balance(role, amt, max_amt, cfg):
    """Pure threshold check for RPC polls: returns signal name or None."""
    R = cfg["rpc"]
    if not max_amt or max_amt <= 0 or amt is None: return None
    if role == "creator" and amt <= max_amt * (1 - R["dev_drop_pct"] / 100): return "dev_sell_rpc"
    if role.startswith("top") and amt <= max_amt * (1 - R["wallet_drop_pct"] / 100): return "topholder_dump_rpc"
    return None

# ---------------------------------------------------------------- data access
def load_obs(mint, a, b):
    rows = db().execute("SELECT ts, price, liq, pair FROM prices WHERE mint=? AND ts>=? AND ts<=? ORDER BY ts", (mint, a, b)).fetchall()
    return [{"ts": r["ts"], "price": r["price"], "liq": r["liq"], "pair": pair8(r["pair"])} for r in rows]

def price_at(obs, ts, max_back_s=1800):
    best = None
    for o in obs:
        if o["ts"] <= ts and o["price"]: best = o
        elif o["ts"] > ts: break
    return best if best and ts - best["ts"] <= max_back_s else None

def coin_ctx(mint):
    d = rdb(); p = d.execute("SELECT pool, created_ts FROM pools WHERE mint=? LIMIT 1", (mint,)).fetchone(); w = d.execute("SELECT tier, source FROM watch WHERE mint=?", (mint,)).fetchone()
    coh = []
    if p:
        try:
            r = d.execute("SELECT cohorts, source FROM exitsim_coin WHERE pool=?", (p["pool"],)).fetchone()
            if r and r["cohorts"]: coh = json.loads(r["cohorts"])
        except Exception: pass
    return {"pool": p["pool"] if p else None, "created_ts": p["created_ts"] if p else None, "watch_tier": w["tier"] if w else None, "watch_source": w["source"] if w else None, "cohorts": coh}

def emit(mint, signal, t, facts, obs_ctx, source, cfg, led=None):
    led = led or LED(); ctx = coin_ctx(mint)
    ref = price_at(obs_ctx, t) if obs_ctx else None
    data = {"rugwarn_version": cfg["version"], "mint": mint, "signal": signal, "t_warn": iso(t), "t_warn_unix": t, "source": source, "facts": facts,
            "price_at_warning": ref["price"] if ref else None, "price_obs_ts": ref["ts"] if ref else None, "liq_at_warning": ref["liq"] if ref else None,
            "already_drained_at_warning": bool(facts.get("already_drained_at_warning")), "coin_age_min_at_warning": round((t - ctx["created_ts"]) / 60, 1) if ctx["created_ts"] else None,
            "pool": ctx["pool"], "exitsim_cohorts": ctx["cohorts"], "watch_tier": ctx["watch_tier"], "appended_at": iso(), "paper_only": True,
            "wording_if_ever_used": "factual: 'on-chain data shows the pool's liquidity fell X% in Y minutes'; educational only, never 'sell now', never calls anyone a scammer"}
    return led.append("warning", f"{mint}|{signal}", data, ts=t)

# ---------------------------------------------------------------- scanners (forward tick AND backfill share the same code)
def scan_prices(cfg, budget_s=40, limit_mints=None):
    d = rdb(); t_end = now() + budget_s; led = LED(); st = start_ts(); n = 0
    cursor = cur_get("prices_cursor"); hi = d.execute("SELECT MAX(ts) FROM prices").fetchone()[0] or 0
    if hi <= cursor: return 0
    mints = [r[0] for r in d.execute("SELECT DISTINCT mint FROM prices WHERE ts>? AND ts<=?", (cursor, hi)).fetchall()]
    for m in mints:
        if now() > t_end: return n         # cursor not advanced: remaining mints are redone next tick (ledger ids make it idempotent)
        obs = load_obs(m, cursor - 3600, hi)
        for i, o in enumerate(obs):
            if o["ts"] <= cursor: continue
            for sig, facts in detect_lp(obs, i, cfg):
                if emit(m, sig, o["ts"], facts, obs, "forward" if o["ts"] >= st else "backfill", cfg, led): n += 1
    cur_set("prices_cursor", hi); return n

def scan_holders(cfg, budget_s=20):
    d = rdb(); t_end = now() + budget_s; led = LED(); st = start_ts(); n = 0
    cursor = cur_get("holders_cursor"); hi = d.execute("SELECT MAX(ts) FROM holder_hist").fetchone()[0] or 0
    if hi <= cursor: return 0
    mints = [r[0] for r in d.execute("SELECT DISTINCT mint FROM holder_hist WHERE ts>? AND ts<=?", (cursor, hi)).fetchall()]
    for m in mints:
        if now() > t_end: return n
        rows = []
        for r in d.execute("SELECT * FROM holder_hist WHERE mint=? AND ts<=? ORDER BY ts", (m, hi)).fetchall():
            rows.append({"ts": r["ts"], "holders": r["holders"], "top10_ex_pool": r["top10_ex_pool"], "creator": r["creator"], "creator_bal": r["creator_bal"], "toph": json.loads(r["toph"] or "[]")})
        if len(rows) < 2: continue
        obs = load_obs(m, rows[0]["ts"] - 3600, hi + 3600)
        for i, r in enumerate(rows):
            if r["ts"] <= cursor: continue
            for sig, facts in detect_holders(rows, i, cfg):
                if emit(m, sig, r["ts"], facts, obs, "forward" if r["ts"] >= st else "backfill", cfg, led): n += 1
    cur_set("holders_cursor", hi); return n

# ---------------------------------------------------------------- RPC polling (forward only, budget-capped; read-only getTokenAccountBalance / getTokenAccountsByOwner)
def _credits_today(): return int(meta_get("rw_rpc_credits_" + datetime.datetime.now(TZ).strftime("%Y%m%d"), 0))
def _credits_add(n): k = "rw_rpc_credits_" + datetime.datetime.now(TZ).strftime("%Y%m%d"); meta_set(k, int(meta_get(k, 0)) + n)
def _bal(acct):
    r = sources.rpc("getTokenAccountBalance", [acct], tries=1, prio="low"); _credits_add(1)
    try: return float(r["value"]["uiAmount"]) if r and r.get("value") and r["value"].get("uiAmount") is not None else (0.0 if r and r.get("value") else None)
    except Exception: return None
def _creator_acct(owner, mint):
    r = sources.rpc("getTokenAccountsByOwner", [owner, {"mint": mint}, {"encoding": "jsonParsed"}], tries=1, prio="low"); _credits_add(1)
    try:
        v = (r or {}).get("value") or []
        return v[0]["pubkey"] if v else None
    except Exception: return None

def rpc_poll(cfg, led=None):
    """Poll creator + top-N holder token-account balances for recent cohort coins (flag first, then first-hour signal). Forward only. Stops at max_calls_per_tick / daily credit cap / Helius budget."""
    R = cfg["rpc"]; d = rdb(); led = led or LED(); t = now()
    if not (key("HELIUS_API_KEY") and load_config()["helius"]["enabled"]): return {"skipped": "no_helius_key_or_disabled"}
    budget = R["max_calls_per_tick"]; calls = 0; warned = 0
    if _credits_today() >= R["daily_credit_cap"]: return {"skipped": "daily_credit_cap", "credits_today": _credits_today()}
    try: rows = d.execute("SELECT pool, mint, t0, cohorts FROM exitsim_coin WHERE status='active' AND kind='poll' AND t0>=? ORDER BY t0 DESC", (t - R["max_age_h"] * 3600,)).fetchall()
    except Exception: rows = []
    def prio(r):
        c = json.loads(r["cohorts"] or "[]"); return (0 if "flag" in c else 1 if "signal_up60" in c else 2, -r["t0"])
    cand = sorted([r for r in rows if {"flag", "signal_up60"} & set(json.loads(r["cohorts"] or "[]"))], key=prio)
    # least recently polled first within priority
    def lastpoll(r):
        x = d.execute("SELECT MIN(last_ts) FROM rw_rpc WHERE mint=?", (r["mint"],)).fetchone()[0]; return x or 0
    cand = sorted(cand, key=lambda r: (prio(r)[0], lastpoll(r)))
    for r in cand:
        if calls >= budget: break
        mint = r["mint"]; roles = d.execute("SELECT * FROM rw_rpc WHERE mint=?", (mint,)).fetchall()
        if not roles:                                                  # first sight: resolve accounts from the latest RugCheck refresh
            hh = d.execute("SELECT creator, creator_bal, toph FROM holder_hist WHERE mint=? ORDER BY ts DESC LIMIT 1", (mint,)).fetchone()
            if not hh: continue
            th = [h for h in json.loads(hh["toph"] or "[]") if not h.get("pool")]
            for i, h in enumerate(th[:R["top_n"]]):
                role = "creator" if h["owner"] == hh["creator"] else f"top{i + 1}"
                d.execute("INSERT OR IGNORE INTO rw_rpc(mint, role, owner, acct, pct) VALUES(?,?,?,?,?)", (mint, role, h["owner"], h.get("acct"), h.get("pct")))
            if hh["creator"] and not any(h["owner"] == hh["creator"] for h in th[:R["top_n"]]) and (hh["creator_bal"] or 0) > 0 and calls < budget:
                acct = _creator_acct(hh["creator"], mint); calls += 1
                if acct: d.execute("INSERT OR IGNORE INTO rw_rpc(mint, role, owner, acct, pct) VALUES(?,?,?,?,?)", (mint, "creator", hh["creator"], acct, None))
            roles = d.execute("SELECT * FROM rw_rpc WHERE mint=?", (mint,)).fetchall()
        for ro in roles:
            if calls >= budget or _credits_today() >= R["daily_credit_cap"]: break
            if not ro["acct"] or ro["fired"] or t - (ro["last_ts"] or 0) < R["min_interval_s"]: continue
            amt = _bal(ro["acct"]); calls += 1
            if amt is None:                    # RPC error / account not found: three misses in a row on an account that once held tokens = treated as closed (balance 0)
                ms = (ro["misses"] or 0) + 1; d.execute("UPDATE rw_rpc SET misses=?, last_ts=? WHERE mint=? AND role=? AND owner=?", (ms, t, mint, ro["role"], ro["owner"]))
                if ms < 3 or not (ro["max_amt"] or 0) > 0: continue
                amt = 0.0
            else: d.execute("UPDATE rw_rpc SET misses=0 WHERE mint=? AND role=? AND owner=?", (mint, ro["role"], ro["owner"]))
            mx = max(ro["max_amt"] or 0, amt); base = ro["base_amt"] if ro["base_amt"] is not None else amt
            sig = detect_rpc_balance(ro["role"], amt, ro["max_amt"] or base, cfg) if ro["last_ts"] else None
            d.execute("UPDATE rw_rpc SET base_amt=?, max_amt=?, last_amt=?, last_ts=? WHERE mint=? AND role=? AND owner=?", (base, mx, amt, t, mint, ro["role"], ro["owner"]))
            if sig:
                obs = load_obs(mint, t - 7200, t + 60)
                if emit(mint, sig, t, {"wallet": ro["owner"], "role": ro["role"], "balance_max_seen": ro["max_amt"] or base, "balance_now": amt, "change_pct": round((amt / (ro["max_amt"] or base) - 1) * 100, 1),
                                       "pct_supply_at_setup": ro["pct"], "note": "token-account balance fell; may be a sale or a transfer to another own wallet"}, obs, "forward", cfg, led):
                    warned += 1; d.execute("UPDATE rw_rpc SET fired=1 WHERE mint=? AND role=? AND owner=?", (mint, ro["role"], ro["owner"]))
    meta_set("rugwarn_rpc_calls_last", calls)
    return {"calls": calls, "warnings": warned, "credits_today": _credits_today()}

# ---------------------------------------------------------------- outcomes
def outcome_for(w, obs, horizon_h, cfg, as_of):
    """Pure. w: warning data; obs: ascending observations of the coin. Returns outcome dict, or None if the window is not complete yet."""
    O = cfg["outcome"]; t_w = w["t_warn_unix"]; H = horizon_h * 3600; tol = O["tolerance_min"][str(horizon_h)] * 60; dead = O["dead_liq_usd"]
    ref_px = w.get("price_at_warning")
    if not ref_px: return {"status": "no_reference_price"} if as_of >= t_w + H + tol else None
    after = [o for o in obs if t_w < o["ts"] <= t_w + H and (o["price"] is not None or o["pair"] == "GONE")]
    drain = next((o for o in after if val(o, dead) == 0.0), None)
    vals = [(o["ts"], v) for o in after if (v := val(o, dead)) is not None]
    minx = min([v / ref_px for _, v in vals] + [1.0]) if vals else None
    d50 = next((ts for ts, v in vals if v <= O["dump_x"] * ref_px), None)
    last_ts = after[-1]["ts"] if after else None
    event_seen = drain is not None or d50 is not None
    covered = last_ts is not None and last_ts >= t_w + H - tol
    if not event_seen and not covered:
        return None if as_of < t_w + H + tol else {"status": "incomplete_coverage", "n_obs": len(after), "last_obs_min_after": round((last_ts - t_w) / 60, 1) if last_ts else None}
    if as_of < t_w + H: return None        # window still open: wait so every horizon row is a full-window fact
    atH = next((o for o in obs if o["ts"] >= t_w + H), None)
    vH = val(atH, dead) if atH else None
    xH = (vH / ref_px) if (vH is not None and atH["ts"] <= t_w + H + tol) else None
    liqH = atH["liq"] if (atH and atH["ts"] <= t_w + H + tol) else None
    first_ev = min([x for x in (drain["ts"] if drain else None, d50) if x is not None], default=None)
    return {"status": "complete", "horizon_h": horizon_h, "drained": drain is not None, "drain_min_after": round((drain["ts"] - t_w) / 60, 1) if drain else None,
            "dump50": d50 is not None, "dump50_min_after": round((d50 - t_w) / 60, 1) if d50 else None, "rug_event": event_seen, "first_event_min_after": round((first_ev - t_w) / 60, 1) if first_ev else None,
            "min_x_vs_warning_price": round(minx, 4) if minx is not None else None, "max_drawdown_pct": round((minx - 1) * 100, 1) if minx is not None else None,
            "x_at_horizon": round(xH, 4) if xH is not None else None, "liq_at_horizon": liqH, "peak_x_after": round(max([v for _, v in vals] + [0]) / ref_px, 4) if vals else None,
            "n_obs": len(after), "already_drained_at_warning": w.get("already_drained_at_warning"), "signal": w["signal"], "mint": w["mint"], "source": w["source"], "t_warn_unix": t_w}

def score_outcomes(cfg, budget_s=40):
    led = LED(); t_end = now() + budget_s; as_of = now(); n = 0
    have = {r["id"] for r in led.rows("outcome")}; ws = led.rows("warning")
    for r in ws:
        w = r["data"]
        for h in cfg["outcome"]["horizons_h"]:
            oid = f"{r['id']}|{h}h"
            if oid in have: continue
            if as_of < w["t_warn_unix"] + h * 3600: continue
            if now() > t_end: return n
            obs = load_obs(w["mint"], w["t_warn_unix"] - 3600, w["t_warn_unix"] + h * 3600 + 7200)
            o = outcome_for(w, obs, h, cfg, as_of)
            if o is None: continue
            o.update({"warning_id": r["id"], "horizon_h": h, "rugwarn_version": cfg["version"], "scored_at": iso()})
            led.append("outcome", oid, o, ts=as_of); have.add(oid); n += 1
    return n

# ---------------------------------------------------------------- tick
def tick(score=True, force=False, budget_s=40):
    if not force and not score: return None
    if not force and now() - float(meta_get("rugwarn_last_run", 0)) < 240: return None
    lk = open(P.data / ".rugwarn.lock", "w")
    try: fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError: return None
    try:
        cfg = rcfg(); res = {}
        res["lp_warnings"] = scan_prices(cfg, budget_s)
        res["holder_warnings"] = scan_holders(cfg)
        try: res["rpc"] = rpc_poll(cfg)
        except Exception as e: res["rpc"] = {"error": str(e)}; get_logger("collector").error("rugwarn rpc_poll failed: %s", e)
        res["outcomes"] = score_outcomes(cfg)
        meta_set("rugwarn_last_run", now()); meta_set("rugwarn_last_result", json.dumps(res)); return res
    finally:
        fcntl.flock(lk, fcntl.LOCK_UN); lk.close()

# ---------------------------------------------------------------- analysis / report
def rows_by_type():
    led = LED(); W = {}; O = {}
    for r in led.rows():
        if r["type"] == "warning": W[r["id"]] = r["data"]
        elif r["type"] == "outcome": O[r["id"]] = r["data"]
    return W, O

def all_tracked_obs(min_liq=0):
    d = rdb(); out = {}
    for r in d.execute("SELECT mint, ts, price, liq, pair FROM prices ORDER BY mint, ts"):
        out.setdefault(r["mint"], []).append({"ts": r["ts"], "price": r["price"], "liq": r["liq"], "pair": pair8(r["pair"])})
    return out

def base_rate(cfg, H, obs_by_mint, as_of=None):
    """Unconditional P(rug_event within H hours) from every observation (liq >= baseline.min_liq, live pool) with full coverage or an event inside the window."""
    O = cfg["outcome"]; tol = O["tolerance_min"][str(H)] * 60; dead = O["dead_liq_usd"]; n = k = 0; coins = set(); coins_k = set(); as_of = now() if as_of is None else as_of
    for m, obs in obs_by_mint.items():
        for i, o in enumerate(obs):
            if o["pair"] == "GONE" or (o["liq"] or 0) < cfg["baseline"]["min_liq"] or not o["price"] or as_of < o["ts"] + H * 3600: continue      # same rule as warning outcomes: the whole window must have elapsed
            win = [x for x in obs[i + 1:] if x["ts"] <= o["ts"] + H * 3600]
            ev = False; usable = []
            for x in win:
                v = val(x, dead)
                if v is None:
                    continue  # missing price: skip this poll, do not invent a dump or a hold
                usable.append(x)
                if v == 0.0 or v <= O["dump_x"] * o["price"]:
                    ev = True
            if not ev and not (usable and usable[-1]["ts"] >= o["ts"] + H * 3600 - tol): continue
            n += 1; coins.add(m)
            if ev: k += 1; coins_k.add(m)
    return {"n_obs": n, "k_obs": k, "rate": k / n if n else None, "n_coins": len(coins), "k_coins": len(coins_k)}

def events_recall(cfg, obs_by_mint, W):
    """Rug EVENTS (first drained obs of a pool that held >= ref_liq_min in the previous hour) vs warnings strictly before them."""
    E = cfg["event_recall"]; dead = cfg["outcome"]["dead_liq_usd"]; evs = []
    wt = {}
    for w in W.values(): wt.setdefault(w["mint"], []).append((w["t_warn_unix"], w["signal"], bool(w.get("already_drained_at_warning"))))
    for m, obs in obs_by_mint.items():
        for i, o in enumerate(obs):
            if val(o, dead) != 0.0 or i == 0: continue
            ref = max([x["liq"] or 0 for x in obs[:i] if x["ts"] >= o["ts"] - E["ref_window_min"] * 60 and x["pair"] != "GONE"] or [0])
            if ref < E["ref_liq_min"]: break
            prev = obs[i - 1]; sudden = (prev["liq"] or 0) >= 0.85 * ref        # previous poll still within 15% of the ref liquidity: nothing to warn on via LP
            early = sorted([(t, s) for t, s, ad in wt.get(m, []) if t < o["ts"] and not ad])
            evs.append({"mint": m, "t_event": o["ts"], "ref_liq": ref, "first_warning_t": early[0][0] if early else None, "first_warning_signal": early[0][1] if early else None,
                        "lead_min": (o["ts"] - early[0][0]) / 60 if early else None, "sudden_single_tick": sudden, "signals_before": sorted({s for _, s in early}),
                        "warned_at_same_obs": any(abs(t - o["ts"]) < 1 for t, s, ad in wt.get(m, []))})
            break
    return evs

def _med(xs): return median(xs) if xs else None
def md_section(date=None):
    cfg = rcfg(); W, O = rows_by_type(); s = "## 11. Early rug/dump warnings (rugwarn-v1) - PAPER ONLY, private tracking; nothing posted, nothing traded\n"
    s += (f"Detector pre-registered in `rugwarn_config.json` (frozen). Signals: `lp_drop_15` (liquidity down >= {cfg['lp']['drop_pct']}% in one tick/{cfg['lp']['window_min']} min), `lp_removal_excess` (liquidity fell >= {cfg['lp']['excess_pts']} pts faster than price), "
          "`dev_sell_rc`/`topholder_dump_rc` (RugCheck refreshes), `dev_sell_rpc`/`topholder_dump_rpc` (Helius/RPC balances, forward only). First warning per coin per signal. "
          "Outcome per warning at 2h/6h/24h: pool drained (vanished or < $1,000), price <= 50% of the warning price, drawdown, lead time. **Honest limits:** only coins we tracked past +60 min (rugs inside the first hour are invisible here); "
          "5-15 min polls (a one-poll drain cannot be warned on); a balance drop can be a transfer; backfill = the same detector replayed on stored data; warnings and coins are clustered, so small n.\n\n")
    if not W: return s + "No warnings yet.\n"
    by = {}
    for w in W.values(): by.setdefault((w["signal"], w["source"]), []).append(w)
    rows = []
    for (sig, src), ws in sorted(by.items()):
        pre = [w for w in ws if not w["already_drained_at_warning"]]
        rows.append([sig, src, len(ws), len(pre), len(ws) - len(pre), len({w['mint'] for w in ws})])
    s += "**Warnings logged** (`after the fact` = the pool was already drained at the warning observation, so not an early warning)\n\n" + _tbl(rows, ["Signal", "Source", "Warnings", "Pre-drain (early)", "After the fact", "Coins"]) + "\n"
    obs_by = all_tracked_obs(); base = {H: base_rate(cfg, H, obs_by) for H in cfg["outcome"]["horizons_h"]}
    rows = []
    for sig in sorted({w["signal"] for w in W.values()}):
        for src in ("backfill", "forward"):
            for H in cfg["outcome"]["horizons_h"]:
                outs = [o for k, o in O.items() if o.get("status") == "complete" and o["signal"] == sig and o["source"] == src and o["horizon_h"] == H and not o["already_drained_at_warning"]]
                if not outs: continue
                n = len(outs); ev = sum(1 for o in outs if o["rug_event"]); dr = sum(1 for o in outs if o["drained"]); d5 = sum(1 for o in outs if o["dump50"])
                lead = [o["drain_min_after"] for o in outs if o["drained"]]; b = base[H]["rate"]; rate = ev / n
                lo, hi = wilson(ev, n)
                rows.append([sig, src, f"{H}h", f"{n}{'*' if n < 30 else ''}", f"{dr} ({dr/n*100:.0f}%)", f"{d5} ({d5/n*100:.0f}%)", f"{ev} ({rate*100:.0f}%, CI {lo*100:.0f}-{hi*100:.0f}%)", f"{(1-rate)*100:.0f}%",
                             "-" if b is None else f"{b*100:.0f}% (n={base[H]['n_obs']} obs)", "-" if not b else f"{rate/b:.1f}x", f"{_med(lead):.0f}" if lead else "-", f"{_med([o['max_drawdown_pct'] for o in outs]):.0f}%"])
    s += "**Pre-drain warnings: what happened next** (complete windows only; `*` = n < 30; false-alarm rate = share with no drain and no -50% price move in the window; base rate = same event from ANY observation of a tracked coin with liquidity >= $3k)\n\n"
    s += _tbl(rows, ["Signal", "Source", "Horizon", "n", "Pool drained", "Price <= -50%", "Rug event (drained or -50%)", "False-alarm rate", "Unconditional base rate", "Lift", "Median min warning->drain", "Median max drawdown"]) + "\n" if rows else "No complete outcome windows yet.\n\n"
    evs = events_recall(cfg, obs_by, W)
    if evs:
        warned = [e for e in evs if e["lead_min"] is not None]; sudden = [e for e in evs if e["sudden_single_tick"]]; same = [e for e in evs if e["warned_at_same_obs"] and e["lead_min"] is None]
        leads = [e["lead_min"] for e in warned]
        s += (f"**Event view (all tracked pools, backfill + forward): {len(evs)} pools went from >= $3k liquidity to drained.** {len(warned)} ({len(warned)/len(evs)*100:.0f}%) had at least one earlier pre-drain warning "
              f"(median lead {round(_med(leads), 1) if leads else '-'} min; p25-p75 {(_pct_(leads, .25), _pct_(leads, .75)) if leads else '-'}); {len(sudden)} ({len(sudden)/len(evs)*100:.0f}%) drained in a single poll from a healthy pool (no liquidity warning possible with 5-15 min polls); "
              f"{len(same)} were only flagged on the drained observation itself (too late). Per-signal first-warning counts: {json.dumps({k: sum(1 for e in warned if e['first_warning_signal'] == k) for k in sorted({e['first_warning_signal'] for e in warned})})}.\n\n")
    rr = [["rpc credits today", _credits_today()], ["rpc calls last tick", meta_get("rugwarn_rpc_calls_last", 0)], ["rpc warnings so far", sum(1 for w in W.values() if w['signal'].endswith('_rpc'))], ["RPC coins tracked", rdb().execute("SELECT COUNT(DISTINCT mint) FROM rw_rpc").fetchone()[0]]]
    s += "**RPC (Helius) monitoring, forward only**\n\n" + _tbl(rr, ["Item", "Value"]) + "\n"
    s += "_Nothing here goes to the group without Mike's approval and a pinned how-to post first._\n"
    return s

def _pct_(xs, q):
    xs = sorted(xs); return round(xs[min(len(xs) - 1, int(q * len(xs)))], 1) if xs else None
def _tbl(rows, hdr):
    out = "| " + " | ".join(hdr) + " |\n|" + "---|" * len(hdr) + "\n"
    for r in rows: out += "| " + " | ".join(str(x) for x in r) + " |\n"
    return out

def export_csv():
    W, O = rows_by_type()
    with open(P.exports / "rugwarn_warnings.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["id", "signal", "source", "t_warn", "mint", "pool", "coin_age_min", "already_drained_at_warning", "price_at_warning", "liq_at_warning", "cohorts", "facts_json"])
        for i, x in W.items(): w.writerow([i, x["signal"], x["source"], x["t_warn"], x["mint"], x.get("pool"), x.get("coin_age_min_at_warning"), x["already_drained_at_warning"], x.get("price_at_warning"), x.get("liq_at_warning"), "|".join(x.get("exitsim_cohorts") or []), json.dumps(x["facts"], sort_keys=True)])
    with open(P.exports / "rugwarn_outcomes.csv", "w", newline="") as f:
        cols = ["warning_id", "horizon_h", "status", "signal", "source", "already_drained_at_warning", "drained", "drain_min_after", "dump50", "dump50_min_after", "rug_event", "first_event_min_after", "min_x_vs_warning_price", "max_drawdown_pct", "x_at_horizon", "liq_at_horizon", "peak_x_after", "n_obs"]
        w = csv.writer(f); w.writerow(cols)
        for o in O.values(): w.writerow([o.get(c) for c in cols])
    return len(W), len(O)

def status_line():
    W, O = rows_by_type(); ok = LED().verify()
    return {"ledger": [ok[0], ok[1]], "warnings": len(W), "outcomes": len(O), "last_run": meta_get("rugwarn_last_run"), "last_result": json.loads(meta_get("rugwarn_last_result", "{}")), "rpc_credits_today": _credits_today(), "start_ts": meta_get("rugwarn_start_ts")}

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["tick", "tick_now", "backfill", "report", "export", "status"]); a = ap.parse_args()
    if a.cmd == "tick": print(tick(True))
    elif a.cmd in ("tick_now", "backfill"): print(tick(force=True, budget_s=600))
    elif a.cmd == "report": print(md_section())
    elif a.cmd == "export": print(export_csv())
    elif a.cmd == "status": print(json.dumps(status_line(), indent=1, default=str))
