#!/usr/bin/env python3
"""Suggestion 1 (v13): real-time watch of FLAGGED coins' pool balances. PRIVATE, PAPER-ONLY, read-only, no wallets, nothing posted.
How: Helius standard WebSocket `accountSubscribe` (included in the free plan) on each flagged coin's QUOTE vault (the SOL/USDC/USDT side of the pool),
8-byte dataSlice so a notification is ~200 bytes. When the quote balance falls >=30% / >=80% below its max of the last 15 min an `event` row is appended
(hash-chained ledger `stream_watch`). Fallback: fast polling (getMultipleAccounts, Helius within budget else Shyft/public RPC) every 30 s.
Later `timing` rows compare the stream event time with when the OLD method (5-15 min DexScreener poll in `prices`) first saw the drain.
Commands: run | once | status | timing | report"""
import sys, asyncio, base64, signal, collections, statistics
from common import *
from v13util import *
import sources

LED = lambda: Ledger("stream_watch")
WSOL = "So11111111111111111111111111111111111111112"
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"; USDT = "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB"
QUOTES = {WSOL: ("SOL", 9), USDC: ("USDC", 6), USDT: ("USDT", 6)}
SKIP_MARKETS = {"pump_fun"}
SLICE = {"offset": 64, "length": 8}            # SPL token account: amount = u64 LE at byte 64
SCHEMA = """CREATE TABLE IF NOT EXISTS sw_target(mint TEXT PRIMARY KEY, pool TEXT, quote_vault TEXT, base_vault TEXT, quote_kind TEXT, quote_dec INTEGER,
  base_dec INTEGER, base_ref REAL, added_ts REAL, flag_ts REAL, state TEXT, tries INTEGER DEFAULT 0, market_type TEXT);"""
STOP = [False]
def sdb():
    c = db(); c.executescript(SCHEMA); return c
def lg(): return get_logger("stream_watch")

# ------------------------------------------------------------------ pure helpers (unit tested)
def amount_from_value(value):
    """accountNotification / getMultipleAccounts `value` (base64 + 8-byte dataSlice) -> raw token amount. None/closed/empty account = 0 (drained/closed)."""
    if not value: return 0
    d = value.get("data")
    if isinstance(d, list) and d and d[0]:
        try: raw = base64.b64decode(d[0])
        except Exception: return None
        if len(raw) >= 8: return int.from_bytes(raw[:8], "little")
        return 0 if len(raw) == 0 else None
    return 0 if (value.get("lamports") == 0) else None

def pick_vaults(report, mint, flagged_pool=None):
    """RugCheck report -> best market's vaults. Returns dict or None. Quote side = mint in SOL/USDC/USDT; prefers the flagged pool, else the largest quote balance."""
    best = None
    for m in (report or {}).get("markets") or []:
        try:
            ma, mb = m.get("mintA"), m.get("mintB")
            if ma == mint and mb in QUOTES: base_side, quote_side = "A", "B"
            elif mb == mint and ma in QUOTES: base_side, quote_side = "B", "A"
            else: continue
            qv, bv = m.get(f"liquidity{quote_side}"), m.get(f"liquidity{base_side}")
            qa, ba = m.get(f"liquidity{quote_side}Account") or {}, m.get(f"liquidity{base_side}Account") or {}
            if not qv or not bv: continue
            qmint = m.get(f"mint{quote_side}"); kind, dec = QUOTES[qmint]
            q_ui = (fnum(qa.get("amount"), 0) or 0) / 10 ** dec
            cand = {"pool": m.get("pubkey"), "quote_vault": qv, "base_vault": bv, "quote_kind": kind, "quote_dec": dec,
                    "base_dec": (m.get(f"mint{base_side}Account") or {}).get("decimals"), "base_amt": fnum(ba.get("amount")),
                    "quote_ui_reported": q_ui, "market_type": m.get("marketType")}
            score = (1 if flagged_pool and cand["pool"] == flagged_pool else 0, q_ui)
            if best is None or score > best[0]: best = (score, cand)
        except Exception: continue
    return best[1] if best else None

class Tracker:
    """Per-coin quote-vault balance tracker. Pure logic: feed update(vault, raw_amount, ts); get back events.
    ref = max balance observed in the previous `ref_window_min` minutes (seeded at registration). An event needs ref >= min_ref (3 SOL / $400 stable).
    Levels: drop30 (balance <= 70% of ref), drain80 (<= 20% of ref); each fires once per coin."""
    def __init__(self, cfg=None):
        self.c = (cfg or v13cfg())["stream"]["events"]; self.s = {}
    def register(self, mint, vault, kind, dec, seed_raw=None, ts=None, fired=()):
        st = {"mint": mint, "vault": vault, "kind": kind, "dec": dec, "hist": collections.deque(), "fired": set(fired), "last": None}
        if seed_raw is not None: st["hist"].append((ts or now(), seed_raw)); st["last"] = seed_raw
        self.s[vault] = st
    def drop(self, vault): self.s.pop(vault, None)
    def min_ref_raw(self, st):
        ui = self.c["min_ref_quote_sol"] if st["kind"] == "SOL" else self.c["min_ref_quote_stable_usd"]
        return ui * 10 ** st["dec"]
    def update(self, vault, raw, ts=None, source="ws", slot=None):
        st = self.s.get(vault)
        if st is None or raw is None: return []
        ts = ts or now(); h = st["hist"]; win = self.c["ref_window_min"] * 60
        while h and ts - h[0][0] > win: h.popleft()
        ref = max((a for _, a in h), default=None); out = []
        if ref is not None and ref >= self.min_ref_raw(st) and ref > 0:
            frac = raw / ref
            for lvl, thr in (("drain80", (100 - self.c["drain_pct"]) / 100), ("drop30", (100 - self.c["drop_pct"]) / 100)):
                if frac <= thr and lvl not in st["fired"]:
                    st["fired"].add(lvl)
                    if lvl == "drain80": st["fired"].add("drop30")
                    out.append({"mint": st["mint"], "vault": vault, "level": lvl, "ref_quote": ref / 10 ** st["dec"], "quote_now": raw / 10 ** st["dec"], "quote_kind": st["kind"],
                                "change_pct": round((frac - 1) * 100, 2), "ts_unix": ts, "source": source, "slot": slot})
                    break
        h.append((ts, raw)); st["last"] = raw
        return out

# ------------------------------------------------------------------ targets + vault resolution
def flagged_targets(cfg=None, t=None):
    """Flagged coins only (hidden prepump_watch flags in the last `track_window_h` hours, newest first, capped)."""
    c = (cfg or v13cfg())["stream"]["targets"]; t = t or now()
    return db().execute("SELECT mint, pool, ts FROM evals WHERE flagged=1 AND ts>? ORDER BY ts DESC LIMIT ?", (t - c["track_window_h"] * 3600, c["max_coins"])).fetchall()

def resolve_vaults(mint, pool):
    rep = sources.http_json(f"{sources.RC}/{mint}/report", "rc", tries=2)
    if not isinstance(rep, dict) or rep.get("_http"): return None
    return pick_vaults(rep, mint, pool)

def rpc_amounts(addrs, prio="low"):
    """getMultipleAccounts with an 8-byte slice. Helius within budget, else Shyft/public RPC (sources.rpc). Returns {addr: raw|None}; None = RPC failure."""
    out = {}
    for i in range(0, len(addrs), 100):
        ch = addrs[i:i + 100]
        r = sources.rpc("getMultipleAccounts", [ch, {"encoding": "base64", "dataSlice": SLICE, "commitment": "confirmed"}], prio=prio)
        vals = (r or {}).get("value") if isinstance(r, dict) else None
        if vals is None: continue
        for a, v in zip(ch, vals): out[a] = amount_from_value(v)
    return out

def sync_targets(tracker, led=None, now_ts=None):
    """Add newly flagged coins (resolve vaults, seed balances, log `target` row), drop expired ones. Returns (added, removed) lists of vaults."""
    cfg = v13cfg(); led = led or LED(); d = sdb(); t = now_ts or now(); added = []; removed = []
    want = {r["mint"]: r for r in flagged_targets(cfg, t)}
    for mint, r in want.items():
        row = d.execute("SELECT * FROM sw_target WHERE mint=?", (mint,)).fetchone()
        if row and (row["state"] != "unresolved" and row["state"] != "seed_failed" or row["tries"] >= 3): continue
        if row and t - row["added_ts"] < 60 * row["tries"]: continue
        tries = (row["tries"] if row else 0) + 1
        v = resolve_vaults(mint, r["pool"])
        if not v:
            d.execute("INSERT OR REPLACE INTO sw_target(mint,pool,added_ts,flag_ts,state,tries) VALUES(?,?,?,?,?,?)", (mint, r["pool"], t, r["ts"], "unresolved", tries))
            if tries >= 3: led.append("target", mint + "|unresolved", {"mint": mint, "flag_pool": r["pool"], "state": "unresolved_no_vault_data", "tries": tries, "flag_ts": iso(r["ts"])}, ts=t)
            continue
        if v["market_type"] in SKIP_MARKETS:       # bonding-curve pools hold SOL as native lamports on the curve account (not a token vault) and cannot have LP pulled before graduation
            d.execute("INSERT OR REPLACE INTO sw_target(mint,pool,added_ts,flag_ts,state,tries,market_type) VALUES(?,?,?,?,?,?,?)", (mint, r["pool"], t, r["ts"], "skipped_bonding_curve", tries, v["market_type"]))
            led.append("target", mint + "|not_watched_bonding_curve", {"mint": mint, "flag_pool": r["pool"], "market_type": v["market_type"], "state": "not_watched_bonding_curve", "flag_ts": iso(r["ts"])}, ts=t); continue
        am = rpc_amounts([v["quote_vault"], v["base_vault"]], prio="high")
        q = am.get(v["quote_vault"]); b = am.get(v["base_vault"])
        if q is None:
            d.execute("INSERT OR REPLACE INTO sw_target(mint,pool,added_ts,flag_ts,state,tries) VALUES(?,?,?,?,?,?)", (mint, r["pool"], t, r["ts"], "seed_failed", tries)); continue
        min_ref = cfg["stream"]["events"]["min_ref_quote_sol" if v["quote_kind"] == "SOL" else "min_ref_quote_stable_usd"] * 10 ** v["quote_dec"]
        if q < min_ref:                            # nothing meaningful left to drain at the moment we start watching: log it, spend no subscription
            d.execute("INSERT OR REPLACE INTO sw_target(mint,pool,added_ts,flag_ts,state,tries,market_type) VALUES(?,?,?,?,?,?,?)", (mint, v["pool"], t, r["ts"], "below_min_reference", tries, v["market_type"]))
            led.append("target", mint + "|below_min", {"mint": mint, "flag_pool": r["pool"], "watched_pool": v["pool"], "market_type": v["market_type"], "state": "not_watched_quote_below_minimum_at_start",
                                        "quote_at_start": q / 10 ** v["quote_dec"], "quote_kind": v["quote_kind"], "flag_ts": iso(r["ts"])}, ts=t); continue
        d.execute("INSERT OR REPLACE INTO sw_target VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)", (mint, v["pool"], v["quote_vault"], v["base_vault"], v["quote_kind"], v["quote_dec"], v["base_dec"], b, t, r["ts"], "ok", tries, v["market_type"]))
        tracker.register(mint, v["quote_vault"], v["quote_kind"], v["quote_dec"], seed_raw=q, ts=t)
        led.append("target", mint + "|watching", {"mint": mint, "flag_pool": r["pool"], "watched_pool": v["pool"], "market_type": v["market_type"], "quote_vault": v["quote_vault"], "base_vault": v["base_vault"],
                                    "quote_kind": v["quote_kind"], "quote_at_start": q / 10 ** v["quote_dec"], "flag_ts": iso(r["ts"]), "state": "watching", "subscribe": "quote_vault_only"}, ts=t)
        added.append(v["quote_vault"])
    for row in d.execute("SELECT * FROM sw_target WHERE state='ok'").fetchall():
        if row["mint"] not in want and t - row["flag_ts"] > cfg["stream"]["targets"]["track_window_h"] * 3600:
            tracker.drop(row["quote_vault"]); removed.append(row["quote_vault"]); d.execute("UPDATE sw_target SET state='expired' WHERE mint=?", (row["mint"],))
    # re-register active ones after a restart (seed from a fresh read)
    missing = [r for r in d.execute("SELECT * FROM sw_target WHERE state='ok'").fetchall() if r["quote_vault"] not in tracker.s]
    if missing:
        am = rpc_amounts([r["quote_vault"] for r in missing], prio="high")
        for r in missing:
            fired = {e["data"]["level"] for e in led.rows("event") if e["data"]["mint"] == r["mint"]}
            tracker.register(r["mint"], r["quote_vault"], r["quote_kind"], r["quote_dec"], seed_raw=am.get(r["quote_vault"]), ts=t, fired=fired); added.append(r["quote_vault"])
    return added, removed

def log_event(ev, led=None, flag_ts=None):
    """Append the event (idempotent per coin+level). Reads the base vault ONCE (1 credit) to say whether the token side fell too."""
    led = led or LED(); d = sdb(); r = d.execute("SELECT * FROM sw_target WHERE quote_vault=?", (ev["vault"],)).fetchone()
    base_now = None; kind = "unknown"
    if r:
        am = rpc_amounts([r["base_vault"]], prio="high"); base_now = am.get(r["base_vault"])
        if base_now is not None and r["base_ref"]:
            kind = "pool_balances_both_fell" if base_now <= r["base_ref"] * 0.85 else "quote_fell_token_balance_not_lower"
    data = dict(ev); data.update({"event_time": iso(ev["ts_unix"]), "base_ref_raw": r["base_ref"] if r else None, "base_now_raw": base_now, "shape": kind,
                                  "flag_ts": iso(r["flag_ts"]) if r else None, "minutes_after_flag": round((ev["ts_unix"] - r["flag_ts"]) / 60, 1) if r else None,
                                  "note": "Factual pool-balance observation (quote side of the pool). Not a verdict about anyone; paper-only, not published."})
    return led.append("event", f"{ev['mint']}|{ev['level']}", data, ts=ev["ts_unix"])

# ------------------------------------------------------------------ transports
class Meter:
    """Counts streamed bytes -> Helius credits (2 per 100 KB, 1 per connection), flushed to the shared counters."""
    def __init__(self): self.bytes = 0; self.flushed = 0; self.conn = 0
    def add(self, n): self.bytes += n
    def flush(self):
        owed = int(self.bytes / 100_000 * 2) - self.flushed + self.conn
        if owed > 0: helius_count(owed, "stream_credits"); self.flushed += owed - self.conn; self.conn = 0
        return owed
def stream_credits_today(): return int(meta_get("stream_credits_" + ymd(), 0))

def handle_values(tracker, vault, raw, ts, source, slot=None, led=None):
    n = 0
    for ev in tracker.update(vault, raw, ts, source, slot):
        log_event(ev, led); n += 1; lg().info("event %s %s %s%%", ev["mint"][:6], ev["level"], ev["change_pct"])
    return n

async def ws_session(tracker, led, url=None, max_s=None, key_in_url=True):
    """One websocket session. Returns reason string when it ends. Never logs the URL (it carries the key)."""
    import websockets
    cfg = v13cfg()["stream"]; url = url or (cfg["ws_url"] + "?api-key=" + key("HELIUS_API_KEY"))
    meter = Meter(); subs = {}; req = {}; vault_of_sub = {}; t_start = now(); rid = [0]
    loop = asyncio.get_running_loop()
    async def subscribe(ws, vault):
        rid[0] += 1; req[rid[0]] = vault
        await ws.send(json.dumps({"jsonrpc": "2.0", "id": rid[0], "method": "accountSubscribe", "params": [vault, {"encoding": "base64", "dataSlice": SLICE, "commitment": cfg["commitment"]}]}))
    async def unsubscribe(ws, vault):
        sid = subs.pop(vault, None)
        if sid is not None: rid[0] += 1; await ws.send(json.dumps({"jsonrpc": "2.0", "id": rid[0], "method": "accountUnsubscribe", "params": [sid]})); vault_of_sub.pop(sid, None)
    try:
        async with websockets.connect(url, open_timeout=15, ping_interval=20, ping_timeout=20, max_size=2 ** 20) as ws:
            meter.conn = 1; last_sync = 0; last_flush = now(); set_mode("ws", "connected")
            while not STOP[0]:
                if now() - last_sync >= 20:
                    last_sync = now(); added, removed = await loop.run_in_executor(None, sync_targets, tracker, led)
                    for v in removed: await unsubscribe(ws, v)
                    for v in list(tracker.s):
                        if v not in subs and v not in req.values(): await subscribe(ws, v)
                if now() - last_flush >= 60:
                    last_flush = now(); meter.flush(); meta_set("stream_last_beat", now())   # Dec 6 2026: ws mode never beat, so watchdog restarted this every 15 min
                    if stream_credits_today() >= cfg["credits"]["daily_cap"]: return "daily_credit_cap"
                if max_s and now() - t_start > max_s: return "max_s"
                try: raw = await asyncio.wait_for(ws.recv(), 3)
                except asyncio.TimeoutError: continue
                meter.add(len(raw)); m = json.loads(raw)
                if "id" in m and "result" in m and m["id"] in req:
                    vault = req.pop(m["id"]); subs[vault] = m["result"]; vault_of_sub[m["result"]] = vault
                elif m.get("method") == "accountNotification":
                    p = m["params"]; vault = vault_of_sub.get(p["subscription"]); res = p.get("result") or {}
                    if vault: await loop.run_in_executor(None, handle_values, tracker, vault, amount_from_value(res.get("value")), now(), "ws", (res.get("context") or {}).get("slot"), led)
                elif "error" in m: return "rpc_error_" + str((m["error"] or {}).get("code"))
            return "stopped"
    except Exception as e:
        name = type(e).__name__; msg = str(e)
        code = next((c for c in ("401", "403", "429") if c in msg), "")
        return f"connect_failed:{name}{':' + code if code else ''}"
    finally:
        meter.flush()

def poll_once(tracker, led=None):
    vaults = list(tracker.s)
    if not vaults: return 0
    am = rpc_amounts(vaults, prio="low"); t = now(); n = 0
    for v, raw in am.items(): n += handle_values(tracker, v, raw, t, "poll", None, led)
    meta_set("stream_last_poll", t); return n

def set_mode(mode, why):
    if meta_get("stream_mode") != mode:
        try: LED().append("mode_change", f"{iso()}|{mode}", {"mode": mode, "why": why, "at": iso()}, once=False)
        except Exception: pass
    meta_set("stream_mode", mode); meta_set("stream_mode_why", why); meta_set("stream_last_beat", now())

async def poll_session(tracker, led, secs):
    cfg = v13cfg()["stream"]["poll_fallback"]; end = now() + secs; loop = asyncio.get_running_loop(); last_sync = 0
    set_mode("poll", "fallback")
    while now() < end and not STOP[0]:
        if now() - last_sync >= 20: last_sync = now(); await loop.run_in_executor(None, sync_targets, tracker, led)
        await loop.run_in_executor(None, poll_once, tracker, led); meta_set("stream_last_beat", now())
        await asyncio.sleep(cfg["interval_s"])

async def main_async():
    cfg = v13cfg()["stream"]; led = LED(); tracker = Tracker(); fails = 0
    lg().info("stream_watch start pid=%s", os.getpid())
    while not STOP[0]:
        if not cfg["enabled"]: await asyncio.sleep(30); continue
        if not key("HELIUS_API_KEY") or stream_credits_today() >= cfg["credits"]["daily_cap"]:
            await poll_session(tracker, led, cfg["poll_fallback"]["retry_ws_after_s"]); continue
        why = await ws_session(tracker, led); meta_set("stream_last_end", f"{iso()} {why}")
        lg().info("ws session ended: %s", why)
        if why in ("stopped",): break
        fails = fails + 1 if why.startswith(("connect_failed", "rpc_error")) else 0
        if why == "daily_credit_cap" or fails >= 3 or any(c in why for c in (":401", ":403", ":429")):
            await poll_session(tracker, led, cfg["poll_fallback"]["retry_ws_after_s"]); fails = 0
        else: await asyncio.sleep(min(60, 5 * (fails + 1)))

# ------------------------------------------------------------------ timing vs the OLD method (5-15 min polling)
def old_method_detect(mint, event_ts, cfg=None):
    c = (cfg or v13cfg())["stream"]["timing"]; d = db()
    ref = d.execute("SELECT MAX(liq) m FROM prices WHERE mint=? AND ts BETWEEN ? AND ? AND pair!='GONE'", (mint, event_ts - 3600, event_ts + 60)).fetchone()["m"]
    prev = d.execute("SELECT MAX(ts) t FROM prices WHERE mint=? AND ts<=?", (mint, event_ts)).fetchone()["t"]
    nxt = d.execute("SELECT MIN(ts) t FROM prices WHERE mint=? AND ts>?", (mint, event_ts)).fetchone()["t"]
    out = {"ref_liq_usd": ref, "last_poll_before_event": iso(prev) if prev else None, "first_poll_after_event": iso(nxt) if nxt else None}
    if not ref or ref < 3000: out.update({"old_method": "no_reference_liquidity", "old_detect_ts": None}); return out
    rows = d.execute("SELECT ts, liq, pair FROM prices WHERE mint=? AND ts>? ORDER BY ts", (mint, event_ts - 120)).fetchall()
    for r in rows:
        if r["pair"] == "GONE" or (r["liq"] is not None and r["liq"] <= ref * (1 - c["old_detect_pct"] / 100)):
            out.update({"old_method": "detected", "old_detect_ts": r["ts"], "old_detect_iso": iso(r["ts"]), "lead_s": round(r["ts"] - event_ts, 1)}); return out
    out.update({"old_method": "not_detected_yet", "old_detect_ts": None}); return out

def score_timing(led=None, t=None):
    """Append one `timing` row per event once the old method has had `wait_min_before_scoring` minutes (new row; events are never edited)."""
    led = led or LED(); t = t or now(); c = v13cfg()["stream"]["timing"]; n = 0
    for e in led.rows("event"):
        d = e["data"]
        if led.has("timing", e["id"]) or t < d["ts_unix"] + c["wait_min_before_scoring"] * 60: continue
        o = old_method_detect(d["mint"], d["ts_unix"]); o.update({"mint": d["mint"], "level": d["level"], "stream_event_time": d["event_time"], "stream_source": d["source"], "stream_change_pct": d["change_pct"]})
        led.append("timing", e["id"], o, ts=t); n += 1
    return n

def timing_summary(led=None):
    led = led or LED(); ev = led.rows("event"); tm = [r["data"] for r in led.rows("timing")]
    det = [x for x in tm if x.get("old_method") == "detected"]; leads = [x["lead_s"] for x in det]
    by_mode = collections.Counter(e["data"]["source"] for e in ev)
    return {"targets_watched": len([1 for r in led.rows("target") if r["data"].get("state") == "watching" and r["id"].endswith("|watching")]), "events": len(ev), "events_by_level": dict(collections.Counter(e["data"]["level"] for e in ev)),
            "events_by_source": dict(by_mode), "timing_rows": len(tm), "old_method_detected": len(det), "old_not_detected": sum(1 for x in tm if x.get("old_method") == "not_detected_yet"),
            "no_reference_liq": sum(1 for x in tm if x.get("old_method") == "no_reference_liquidity"),
            "median_lead_s": median(leads), "min_lead_s": min(leads) if leads else None, "max_lead_s": max(leads) if leads else None,
            "stream_first_share": round(sum(1 for v in leads if v > 0) / len(leads), 3) if leads else None,
            "mode": meta_get("stream_mode"), "mode_why": meta_get("stream_mode_why"), "last_beat_age_s": int(now() - float(meta_get("stream_last_beat", 0))) if meta_get("stream_last_beat") else None,
            "stream_credits_today": stream_credits_today(), "daily_cap": v13cfg()["stream"]["credits"]["daily_cap"]}

def md_section():
    s = timing_summary(); return ("## 14. Real-time watch of flagged coins (v13, paper-only)\n"
        f"Mode `{s['mode']}` ({s['mode_why']}), heartbeat {s['last_beat_age_s']}s ago; Helius stream credits today {s['stream_credits_today']}/{s['daily_cap']}. Coins watched: {s['targets_watched']}. Pool-balance events: {s['events']} {s['events_by_level']} by transport {s['events_by_source']}.\n"
        f"Timing vs the old 5-15 min check: {s['timing_rows']} scored; old method saw it in {s['old_method_detected']}, not yet/never {s['old_not_detected']}, no reference liquidity {s['no_reference_liq']}; median lead {s['median_lead_s']} s (stream first in {s['stream_first_share']}). Positive lead = the stream saw it first.\n")

def pidfile(): return P.data / "stream_watch.pid"
def run():
    lk = open(P.data / "stream_watch.lock", "w")
    try: fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError: print("stream_watch already running"); return 1
    pidfile().write_text(str(os.getpid()))
    def stop(*_): STOP[0] = True
    signal.signal(signal.SIGTERM, stop); signal.signal(signal.SIGINT, stop)
    try:
        async def both():
            async def timing_loop():
                while not STOP[0]:
                    try: score_timing()
                    except Exception as e: lg().error("timing: %s", type(e).__name__)
                    await asyncio.sleep(120)
            await asyncio.gather(main_async(), timing_loop())
        asyncio.run(both())
    finally: pidfile().unlink(missing_ok=True)
    return 0

if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "run": sys.exit(run())
    elif cmd == "once":
        tr = Tracker(); sdb(); a, r = sync_targets(tr); print("targets added", len(a), "removed", len(r)); print("poll events", poll_once(tr))
    elif cmd == "timing": print("timing rows appended:", score_timing())
    elif cmd in ("status", "report"): print(json.dumps(timing_summary(), indent=1, default=str))
