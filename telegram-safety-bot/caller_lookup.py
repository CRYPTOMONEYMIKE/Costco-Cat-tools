#!/usr/bin/env python3
"""Member-requested caller lookup for the Costco Cat Telegram group (topic: Caller Receipts).

Pieces
  bot side  (bot.py calls on_command() and tick(); no network except Telegram)
      /caller @handle -> validate, topic gate, mode gate, per-member daily limit, 24h cache, queue, reply in thread.
  agent side (CLI, uses network + the box's free public X reads tooling, i.e. the `x` MCP search_posts_all)
      python3 caller_lookup.py pending            -> handles waiting for a fetch + the exact X queries to run
      python3 caller_lookup.py ingest HANDLE FILE [--truncated] [--reads N] -> FILE = X search JSON ({"data":[...]} or list); runs the analysis,
                                                    writes cache; the bot's tick() then posts it in the thread.
      python3 caller_lookup.py analyze HANDLE FILE [--days N]   -> print the result text only (no state changes)
      python3 caller_lookup.py status | enable <off|admins|public> | holder <on|off>
Config: config.json -> "caller_lookup" (mode off|admins|public, limits, quiet hours, tiers).  State: ./caller/
"""
import json, os, re, sys, time, datetime, statistics, threading
import requests

HERE = os.path.dirname(os.path.abspath(__file__))
CFG_PATH = os.path.join(HERE, "config.json")
DIR = os.path.join(HERE, "caller")
QUEUE = os.path.join(DIR, "requests.jsonl")
USAGE = os.path.join(DIR, "usage.json")
BUDGET = os.path.join(DIR, "x_budget.json")
SYMCACHE = os.path.join(DIR, "symcache.json")
LOGF = os.path.join(DIR, "caller.log")
TZ = datetime.timezone(datetime.timedelta(hours=-7))          # the group's "PT" = UTC-7
DISCLAIMER = ("⚠️ Based on info available at the time of this scan, which can change fast. "
              "This isn't an accusation or a recommendation, just a heads-up. Always do your own research.")
DEFAULTS = {
    "mode": "off",                       # off = ignored for everyone | admins = group admins only (testing) | public
    "topic_role": "caller_receipts",     # command only works in this topic
    "cache_hours": 24,
    "quiet_hours_pt": [0, 6],            # no lookups/results 12-6 AM (UTC-7); queued until after 6
    "admins_exempt_limit": True,         # admins can test freely; set False once public if wanted
    "max_queue": 25,
    "max_tokens_per_lookup": 12,
    "max_calls_shown": 6,
    "request_timeout_hours": 30,
    "x_reads": {"per_minute": 30, "per_day": 1000, "lookup_daily_cap": 150, "reads_per_lookup": 6, "max_pages_per_query": 3},
    "tiers": {
        "free":   {"per_day": 1, "history_days": 14},
        "holder": {"enabled": False, "per_day": 3, "history_days": 30, "user_ids": []},   # switch on once holder verification exists
    },
}
HANDLE_RE = re.compile(r"^@?([A-Za-z0-9_]{1,15})$")
URL_HANDLE_RE = re.compile(r"(?i)^(?:https?://)?(?:www\.)?(?:x|twitter)\.com/([A-Za-z0-9_]{1,15})(?:[/?#].*)?$")
SOL_RE = re.compile(r"(?<![1-9A-HJ-NP-Za-km-z])[1-9A-HJ-NP-Za-km-z]{32,44}(?![1-9A-HJ-NP-Za-km-z])")
EVM_RE = re.compile(r"(?i)\b0x[0-9a-f]{40}\b")
CASH_RE = re.compile(r"(?<![\w$])\$([A-Za-z][A-Za-z0-9]{1,9})\b")
STRONG_BULL = re.compile(r"(?i)\b(buy|buying|bought|add(?:ed|ing)?|long|longing|longed|ape[sd]?|aping|accumulat\w+|loaded|loading|my call|called it|called|targets?|entry|entered)\b|\b\d+(?:\.\d+)?\s?x\b")
SOFT_BULL = re.compile(r"(?i)\b(bids?|bidding|bullish|undervalued|higher|moon\w*|bag|bags|hold(?:ing)?|gem|send(?:ing)?|rotat\w+ into|looks? good|breakout)\b")
BEAR = re.compile(r"(?i)\b(short(?:ing|ed)?|sold|selling|sell|exit(?:ed)?|bearish|dump(?:ing)?|top is in|fade|take profit|took profit|taking profit)\b")
NOT_CRYPTO = {"SPY", "QQQ", "TSLA", "NVDA", "AAPL", "MSFT", "AMZN", "GOOG", "GOOGL", "META", "MU", "SNDK", "COIN", "MSTR", "HOOD", "AMD", "PLTR",
              "SMCI", "INTC", "IWM", "DIA", "NFLX", "AVGO", "TSM", "ORCL", "UBER", "GLD", "SLV", "USO", "VIX", "DXY", "USD", "EUR", "GBP", "JPY", "CAD",
              "XAU", "XAG", "WTI", "NQ", "ES", "SPX500"}
CHAIN_NET = {"solana": "solana", "ethereum": "eth", "base": "base", "bsc": "bsc", "arbitrum": "arbitrum", "polygon": "polygon_pos"}
UA = {"User-Agent": "Mozilla/5.0 (compatible; CCATCallerLookup/1.0)"}
_lock = threading.Lock()


# ------------------------------------------------------------------ helpers
def cfg():
    try:
        user = json.load(open(CFG_PATH)).get("caller_lookup", {})
    except Exception:
        user = {}
    c = json.loads(json.dumps(DEFAULTS))
    for k, v in user.items():
        if isinstance(v, dict) and isinstance(c.get(k), dict):
            for k2, v2 in v.items():
                if isinstance(v2, dict) and isinstance(c[k].get(k2), dict): c[k][k2].update(v2)
                else: c[k][k2] = v2
        else:
            c[k] = v
    return c

def now(): return time.time()
def local(ts=None): return datetime.datetime.fromtimestamp(ts if ts is not None else now(), TZ)
def day_key(ts=None): return local(ts).strftime("%Y-%m-%d")
def fmt_when(ts): return local(ts).strftime("%b %-d %-I:%M %p")
def iso_ts(s): return datetime.datetime.strptime(s[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=datetime.timezone.utc).timestamp()
def in_quiet(ts=None):
    a, b = cfg()["quiet_hours_pt"]; h = local(ts).hour
    return a <= h < b if a < b else (h >= a or h < b)
def next_open(ts=None):
    t = local(ts); b = cfg()["quiet_hours_pt"][1]
    return t.replace(hour=b, minute=0, second=0, microsecond=0)

def log(**kw):
    kw["ts"] = time.strftime("%Y-%m-%d %H:%M:%S %Z")
    os.makedirs(DIR, exist_ok=True)
    with open(LOGF, "a") as f: f.write(json.dumps(kw, ensure_ascii=False) + "\n")

def jload(p, d):
    try: return json.load(open(p))
    except Exception: return d

def jsave(p, o):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"; json.dump(o, open(tmp, "w"), ensure_ascii=False, indent=1); os.replace(tmp, p)

def read_queue():
    out = []
    try:
        for ln in open(QUEUE):
            ln = ln.strip()
            if ln:
                try: out.append(json.loads(ln))
                except Exception: pass
    except FileNotFoundError: pass
    return out

def write_queue(rows):
    os.makedirs(DIR, exist_ok=True)
    tmp = QUEUE + ".tmp"
    open(tmp, "w").write("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)); os.replace(tmp, QUEUE)

def parse_handle(rest):
    s = (rest or "").strip().split()
    if len(s) != 1: return None                    # exactly one handle
    t = s[0].strip().rstrip(".,!?")
    m = URL_HANDLE_RE.match(t) or HANDLE_RE.match(t)
    return m.group(1) if m else None

def cache_path(h): return os.path.join(DIR, "cache", h.lower() + ".json")

def cache_get(h, history_days):
    c = jload(cache_path(h), None)
    if not c: return None
    if now() - c.get("fetched_at", 0) > cfg()["cache_hours"] * 3600: return None
    if c.get("history_days", 0) < history_days: return None       # holder asked for deeper history than cached
    return c

def tier_for(uid):
    t = cfg()["tiers"]["holder"]
    if t.get("enabled") and uid in (t.get("user_ids") or []): return "holder"
    return "free"

def tier_cfg(tier): return cfg()["tiers"][tier]

# ------------------------------------------------------------------ X read budget (30/min, 1000/day; lookups capped lower)
def budget_ok(n=1):
    xr = cfg()["x_reads"]; b = jload(BUDGET, {"t": []}); t = [x for x in b["t"] if x > now() - 86400]
    last_min = len([x for x in t if x > now() - 60])
    return last_min + n <= xr["per_minute"] and len(t) + n <= min(xr["per_day"], xr["lookup_daily_cap"])

def budget_spend(n):
    b = jload(BUDGET, {"t": []}); t = [x for x in b["t"] if x > now() - 86400] + [now()] * n
    jsave(BUDGET, {"t": t})

# ------------------------------------------------------------------ bot side
def usage_used(uid):
    u = jload(USAGE, {}); return (u.get(day_key(), {}) or {}).get(str(uid), 0)

def usage_add(uid, d=1):
    u = jload(USAGE, {}); today = day_key()
    u = {today: u.get(today, {})}                                      # keep only today
    u[today][str(uid)] = max(0, u[today].get(str(uid), 0) + d); jsave(USAGE, u)

def allowed_user(B, msg):
    mode = cfg()["mode"]
    if mode == "public": return True
    if mode == "admins": return B.is_privileged(msg)
    return False

def on_command(B, msg, rest):
    """Called from bot.handle_command for /caller. True = handled (swallow). False = behave as if the command doesn't exist."""
    with _lock:
        if not allowed_user(B, msg): return False
        c = cfg(); frm = msg.get("from") or {}; uid = frm.get("id") or 0; mid = msg["message_id"]
        tid = B.msg_thread(msg); want = B.topic_id(c["topic_role"])
        priv = B.is_privileged(msg)
        if want and tid != want:
            if not _cooldown(f"redir:{uid}", 120):
                link = B.topic_link(c["topic_role"])
                B.send("🧾 Caller lookups live in the Caller Receipts topic" + (f": {link}" if link else ".") + "\nPost /caller handle there.",
                       "command:/caller:redirect", reply_to=mid, thread=tid)
            return True
        h = parse_handle(rest)
        if not h:
            if not _cooldown(f"usage:{uid}", 60):
                B.send("🧾 Usage: /caller handle  (example: /caller SomeCaller)\nOne lookup per person per day. Results are posted here in this thread.",
                       "command:/caller:usage", reply_to=mid, thread=tid)
            return True
        tier = tier_for(uid)
        tc = tier_cfg(tier); exempt = priv and c["admins_exempt_limit"]
        if not exempt and usage_used(uid) >= tc["per_day"]:
            B.send(f"🧾 You've used your {tc['per_day']} lookup for today. It resets at midnight UTC-7. "
                   "You can still read every past lookup in this topic.", "command:/caller:limit", reply_to=mid, thread=tid)
            return True
        rows = read_queue(); live = [r for r in rows if r["status"] == "queued"]
        cached = cache_get(h, tc["history_days"])
        if cached and not in_quiet():
            if not exempt: usage_add(uid)
            B.send(cached["text"], "command:/caller:cached", reply_to=mid, thread=tid)
            log(ev="cache_reply", handle=h, uid=uid); return True
        if len(live) >= c["max_queue"]:
            B.send("🧾 The lookup queue is full right now. Try again a bit later (this didn't use your daily lookup).",
                   "command:/caller:queuefull", reply_to=mid, thread=tid)
            return True
        rows.append({"id": f"{int(now())}-{mid}", "handle": h, "user_id": uid, "message_id": mid, "thread_id": tid, "tier": tier,
                     "history_days": tc["history_days"], "queued_at": now(), "status": "queued", "counted": not exempt,
                     "quiet_when_queued": in_quiet()})
        write_queue(rows)
        if not exempt: usage_add(uid)
        quiet = in_quiet()          # capture once: quiet hours can flip between checks (6 AM PT race)
        local_info = None
        if quiet:
            ack = (f"🧾 Got it, looking up {h}. Lookups pause 12 to 6 AM PT, so this is queued and the result will be "
                   "posted here after 6 AM PT.")
        else:
            ack = f"🧾 Got it, looking up {h}. The result will be posted in this thread (it can take a while; there's a queue)."
            local_info = None
            try:
                import caller_history
                local_info = caller_history.lookup_caller(h)
                if local_info.get("ok") and local_info.get("has_records"):
                    ack += "\n\n" + caller_history.format_caller_report(local_info, compact=True)
            except Exception:
                local_info = None
        sent_card = False
        if not quiet and local_info and local_info.get("ok") and local_info.get("has_records") and hasattr(B, "send_photos"):
            png_path = None
            try:
                import tempfile, phase7_cards
                fd, png_path = tempfile.mkstemp(prefix="ccat_caller_", suffix=".png")
                os.close(fd)
                phase7_cards.render_caller_card(local_info, png_path)
                r = B.send_photos([png_path], "command:/caller:queued", caption=ack[:1024], reply_to=mid, thread=tid)
                sent_card = bool(r and r.get("ok"))
            except Exception:
                sent_card = False
            finally:
                if png_path and os.path.exists(png_path):
                    try: os.remove(png_path)
                    except OSError: pass
        if not sent_card:
            B.send(ack, "command:/caller:queued", reply_to=mid, thread=tid)
        elif len(ack) > 1024:
            # caption limit is 1024 chars: send the rest as a follow-up instead of dropping it
            B.send(ack[1024:], "command:/caller:queued:continued", reply_to=mid, thread=tid)
        log(ev="queued", handle=h, uid=uid, tier=tier)
        return True

_cool = {}
def _cooldown(key, gap):
    if now() - _cool.get(key, 0) < gap: return True
    _cool[key] = now(); return False

def tick(B):
    """Called every poll loop: post finished results (never in quiet hours), expire stale requests."""
    try:
        if in_quiet(): return
        with _lock:
            rows = read_queue(); changed = False; c = cfg()
            for r in rows:
                if r["status"] != "queued": continue
                cached = cache_get(r["handle"], r["history_days"])
                if cached:                                          # any result inside the 24h cache is fine
                    B.send(cached["text"], "command:/caller:result", reply_to=r["message_id"], thread=r["thread_id"])
                    r["status"] = "sent"; r["sent_at"] = now(); changed = True; log(ev="sent", handle=r["handle"], id=r["id"])
                elif now() - r["queued_at"] > c["request_timeout_hours"] * 3600:
                    B.send(f"🧾 Couldn't finish the lookup for {r['handle']}, so it didn't count against your daily lookup. Please try again later.",
                           "command:/caller:expired", reply_to=r["message_id"], thread=r["thread_id"])
                    if r.get("counted"): usage_add(r["user_id"], -1)
                    r["status"] = "expired"; changed = True; log(ev="expired", handle=r["handle"], id=r["id"])
            if changed: write_queue(rows)
    except Exception as e:
        log(ev="tick_error", error=f"{type(e).__name__}: {e}")

# ------------------------------------------------------------------ market data
_last = {"cg": 0.0, "gt": 0.0}
def _get(url, kind, gap, params=None, tries=4):
    for i in range(tries):
        w = _last[kind] + gap - time.time()
        if w > 0: time.sleep(w)
        _last[kind] = time.time()
        try:
            r = requests.get(url, params=params, headers=UA, timeout=25)
        except Exception:
            time.sleep(3); continue
        if r.status_code == 429: time.sleep(20 * (i + 1)); continue
        if r.status_code == 200:
            try: return r.json()
            except Exception: return None
        if r.status_code in (404, 400): return None
        time.sleep(3)
    return None

def cg_resolve(sym):
    sc = jload(SYMCACHE, {}); k = sym.upper(); e = sc.get(k)
    if e and now() - e["at"] < 86400: return e["v"]
    d = _get("https://api.coingecko.com/api/v3/search", "cg", 3.0, {"query": sym})
    v = None
    if d:
        ex = [c for c in d.get("coins", []) if (c.get("symbol") or "").upper() == k and c.get("market_cap_rank")]
        ex.sort(key=lambda c: c["market_cap_rank"])
        if ex and ex[0]["market_cap_rank"] <= 6000:
            v = {"id": ex[0]["id"], "name": ex[0]["name"], "rank": ex[0]["market_cap_rank"], "same_ticker": len(ex)}
    sc[k] = {"at": now(), "v": v}; jsave(SYMCACHE, sc); return v

def cg_series(cid, t0, t1):
    d = _get(f"https://api.coingecko.com/api/v3/coins/{cid}/market_chart/range", "cg", 3.0,
             {"vs_currency": "usd", "from": int(t0), "to": int(t1)})
    return [(p[0] / 1000.0, p[1]) for p in (d or {}).get("prices", []) if p[1]]

def dex_pair(addr, evm):
    url = (f"https://api.dexscreener.com/latest/dex/tokens/{addr}" if evm else f"https://api.dexscreener.com/tokens/v1/solana/{addr}")
    d = _get(url, "gt", 1.0)
    prs = d.get("pairs") if isinstance(d, dict) else d
    prs = [p for p in (prs or []) if (p.get("baseToken") or {}).get("address", "").lower() == addr.lower() and p.get("chainId") in CHAIN_NET]
    if not prs: return None
    return max(prs, key=lambda p: (p.get("liquidity") or {}).get("usd", 0) or 0)

def gt_series(chain, pair):
    d = _get(f"https://api.geckoterminal.com/api/v2/networks/{CHAIN_NET[chain]}/pools/{pair}/ohlcv/hour", "gt", 2.2,
             {"aggregate": 1, "limit": 1000, "currency": "usd"})
    rows = (((d or {}).get("data") or {}).get("attributes") or {}).get("ohlcv_list") or []
    return sorted([(float(r[0]), float(r[1])) for r in rows if r[1]])        # (candle start, open)

def price_at(series, ts, kind, tol=2 * 3600):
    """Price at ts. 'candle' series: candle containing ts; 'point' series: nearest point within tol."""
    if not series: return None
    if kind == "candle":
        if ts < series[0][0] or ts > series[-1][0] + 3600: return None
        prev = [p for p in series if p[0] <= ts]
        return prev[-1][1] if prev and ts - prev[-1][0] < 3600 + 60 else None
    best = min(series, key=lambda p: abs(p[0] - ts))
    return best[1] if abs(best[0] - ts) <= tol else None

# ------------------------------------------------------------------ analysis
def classify_post(p):
    """-> (tokens, reason). tokens = list of ('mint'|'evm'|'tick', value). reason set when the post is not scored."""
    t = re.sub(r"https?://\S+", " ", p.get("text") or "")
    rt = [r.get("type") for r in (p.get("referenced_tweets") or [])]
    if "retweeted" in rt or (p.get("text") or "").startswith("RT @"): return [], "retweet"
    toks = [("mint", m) for m in dict.fromkeys(SOL_RE.findall(t)) if (any(ch.isdigit() for ch in m) and not m.isalpha()) or m.endswith("pump")]
    toks += [("evm", m.lower()) for m in dict.fromkeys(EVM_RE.findall(t))]
    ticks = [s.upper() for s in dict.fromkeys(CASH_RE.findall(t)) if s.upper() not in NOT_CRYPTO and not s.isdigit()]
    if not toks: toks += [("tick", s) for s in ticks[:1]]       # a contract in the post identifies the token; else first cashtag only
    if not toks: return [], "no_token"
    if len(set(v for _, v in toks if _ != "mint")) + len([1 for k, _ in toks if k == "mint"]) > 4: return [], "many_tokens"
    if re.search(r"(?i)\bspot bids?\b|\bbids? (?:coming|continues|going)\b", t): return [], "market_commentary"
    bear, strong, soft = BEAR.search(t), STRONG_BULL.search(t), SOFT_BULL.search(t)
    if bear and not strong: return [], "bearish_or_exit"
    if bear and strong: return [], "mixed"
    if not strong and not soft: return [], "no_call_wording"
    if not strong and not any(k in ("mint", "evm") for k, _ in toks): return [], "soft_wording_only"
    return toks, None

def build(handle, posts, history_days, tier="free", checked_at=None, truncated=False):
    """Pure analysis (network for prices only). Returns dict(text, stats, calls, coverage)."""
    checked_at = checked_at or now(); cutoff = checked_at - history_days * 86400
    handle_l = handle.lower(); mx = cfg()["max_tokens_per_lookup"]
    seen, mine, other_author = set(), [], 0
    for p in posts:
        if p["id"] in seen: continue
        seen.add(p["id"])
        url = p.get("url") or ""
        m = re.search(r"x\.com/([^/]+)/status", url)
        if m and m.group(1).lower() != handle_l: other_author += 1; continue
        mine.append(p)
    mine = [p for p in mine if iso_ts(p["created_at"]) >= cutoff]
    skipped = {}; cand = []
    for p in sorted(mine, key=lambda p: p["created_at"]):
        toks, why = classify_post(p)
        if why: skipped[why] = skipped.get(why, 0) + 1; continue
        for k, v in toks: cand.append((p, k, v))
    # keep first call per token per 7 days
    keep, last_by = [], {}
    merged = 0
    for p, k, v in cand:
        ts = iso_ts(p["created_at"])
        if v in last_by and ts - last_by[v] < 7 * 86400: merged += 1; continue
        last_by[v] = ts; keep.append((p, k, v))
    # resolve tokens (cap)
    tokens = list(dict.fromkeys(v for _, _, v in reversed(keep)))     # newest first, so the per-lookup cap drops the oldest
    resolved, unresolved, over_cap = {}, [], 0
    for v in tokens:
        if len(resolved) >= mx: over_cap += 1; continue
        kind = next(k for _, k, vv in keep if vv == v)
        t0 = min(iso_ts(p["created_at"]) for p, _, vv in keep if vv == v) - 7200
        if kind == "tick":
            r = cg_resolve(v)
            if not r: unresolved.append(f"${v}"); continue
            ser = cg_series(r["id"], t0, checked_at)
            if len(ser) < 3: unresolved.append(f"${v}"); continue
            resolved[v] = {"label": f"${v}", "contract": None, "name": r["name"], "series": ser, "skind": "point",
                           "now": ser[-1][1], "same_ticker": r["same_ticker"], "rank": r["rank"]}
        else:
            pr = dex_pair(v, kind == "evm")
            if not pr: unresolved.append(v[:6] + "…" + v[-4:]); continue
            ser = gt_series(pr["chainId"], pr["pairAddress"])
            sym = (pr.get("baseToken") or {}).get("symbol", "?")
            if len(ser) < 3: unresolved.append(f"${sym}"); continue
            resolved[v] = {"label": f"${sym}", "contract": v, "name": (pr.get("baseToken") or {}).get("name"), "series": ser, "skind": "candle",
                           "now": float(pr["priceUsd"]), "chain": pr["chainId"], "same_ticker": 1}
    calls, no_price = [], 0
    for p, k, v in keep:
        if v not in resolved: continue
        r = resolved[v]; ts = iso_ts(p["created_at"])
        p0 = price_at(r["series"], ts, r["skind"])
        if not p0: no_price += 1; continue
        def mv(h):
            if ts + h > checked_at - 3600: return None
            q = price_at(r["series"], ts + h, r["skind"]); return (q / p0 - 1) * 100 if q else None
        q = (re.sub(r"\s+", " ", re.sub(r"https?://\S+|[^\x00-\x7F]+", " ", p["text"])).strip())
        q = re.sub(r"(?i)\b(\w*(?:shit|fuck|bitch|cunt|nigg|fag|retard)\w*)\b", lambda m: m.group(1)[0] + "***", q)
        calls.append({"label": r["label"], "contract": r["contract"], "same_ticker": r.get("same_ticker", 1) if (r.get("rank") or 0) > 300 else 1, "ts": ts, "url": f"https://x.com/{handle}/status/{p['id']}",
                      "quote": (q[:90].rsplit(" ", 1)[0] + "…") if len(q) > 90 else q, "p0": p0, "now_price": r["now"],
                      "m24": mv(86400), "m7": mv(7 * 86400), "since": (r["now"] / p0 - 1) * 100, "claim": claim_mult(p["text"])})
    cov = {"posts_read": len(posts), "posts_in_window": len(mine), "skipped": skipped, "merged_repeat_posts": merged,
           "unresolved": unresolved, "no_price_at_call": no_price, "over_cap": over_cap, "history_days": history_days,
           "truncated_oldest": (min(p["created_at"] for p in posts) if (truncated and posts) else None)}
    text = format_text(handle, calls, cov, checked_at, tier)
    return {"handle": handle, "text": text, "calls": calls, "coverage": cov, "fetched_at": checked_at, "history_days": history_days}

def claim_mult(text):
    m = re.search(r"(?i)(?<![\w.])(\d{1,4}(?:\.\d+)?)\s?x\b", text or "")
    return m.group(1) + "x" if m else None

def fmt_price(x):
    if x >= 100: return f"${x:,.0f}"
    if x >= 1: return f"${x:,.2f}"
    if x >= 0.01: return f"${x:.4f}"
    return f"${x:.8f}".rstrip("0")

def fp(x): return "n/a" if x is None else f"{x:+.1f}%".replace("-", "−")

def stats_lines(calls):
    n = len(calls); out = []
    for key, name in (("m24", "24h after"), ("m7", "7d after"), ("since", "since the post")):
        v = [c[key] for c in calls if c[key] is not None]
        if not v: out.append(f"• {name}: no data yet"); continue
        hit = sum(1 for x in v if x > 0)
        out.append(f"• {name}: n={len(v)} · up {hit}/{len(v)} ({hit * 100 // len(v)}%) · avg {fp(statistics.mean(v))} · median {fp(statistics.median(v))}")
    return out

def format_text(handle, calls, cov, checked_at, tier):
    days = cov["history_days"]; shown = cfg()["max_calls_shown"]
    head = (f"🧾 Caller lookup · {handle}\nWindow: last {days} days · Checked {fmt_when(checked_at)} (UTC-7) · "
            f"{len(calls)} scored call{'s' if len(calls) != 1 else ''} found\n")
    if not calls:
        s = "No scorable calls found in this window. That says nothing about the account either way; see the coverage notes below.\n"
        body = head + "\n" + s
    else:
        lines = []
        for c in sorted(calls, key=lambda c: -c["ts"])[:shown]:
            l = f"• {c['label']}" + (f" · contract {c['contract']}" if c["contract"] else "") + f"\n  Post: “{c['quote']}” ({fmt_when(c['ts'])}) {c['url']}\n"
            if c.get("same_ticker", 1) > 1: l += f"  (ticker shared by {c['same_ticker']} listings; matched the largest, so check the contract)\n"
            if c.get("claim"): l += f"  (the post itself claims {c['claim']})\n"
            l += f"  Price at post ~{fmt_price(c['p0'])} → 24h {fp(c['m24'])} · 7d {fp(c['m7'])} · now {fmt_price(c['now_price'])} ({fp(c['since'])})"
            lines.append(l)
        more = f"\n(+{len(calls) - shown} older scored calls counted in the stats below)" if len(calls) > shown else ""
        body = head + "\nCalls (newest first):\n" + "\n".join(lines) + more + "\n"
        bw = sorted(calls, key=lambda c: c["since"])
        best, worst = bw[-1], bw[0]
        body += f"\nStats (sample n={len(calls)}):\n" + "\n".join(stats_lines(calls)) + "\n"
        def nm(c): return c["label"] + (f" ({c['contract'][:4]}…{c['contract'][-4:]})" if c["contract"] else "")
        body += f"• Best call so far: {nm(best)} {fp(best['since'])} · {best['url']}\n• Weakest call so far: {nm(worst)} {fp(worst['since'])} · {worst['url']}\n"
        v24 = [c["m24"] for c in calls if c["m24"] is not None]
        if len(calls) >= 5 and v24 and sum(1 for x in v24 if x > 0) / len(v24) >= 0.6:
            body += f"✅ Credit where it's due: {sum(1 for x in v24 if x > 0)} of {len(v24)} scored calls were higher 24h later.\n"
        elif len(calls) >= 3 and v24 and sum(1 for x in v24 if x > 0) / len(v24) >= 0.6:
            body += f"✅ Credit where it's due: {sum(1 for x in v24 if x > 0)} of {len(v24)} 24h readings were positive (small sample).\n"
    notes = [f"{cov['posts_in_window']} posts read in the window"]
    if len(calls) < 5: notes.append(f"sample of {len(calls)} is too small to say anything firm")
    if cov["merged_repeat_posts"]: notes.append(f"{cov['merged_repeat_posts']} repeat posts on the same token within 7 days counted once")
    if cov["unresolved"]: notes.append("no market data found for " + ", ".join(cov["unresolved"][:6]))
    if cov["no_price_at_call"]: notes.append(f"{cov['no_price_at_call']} posts predate available price data")
    if cov.get("truncated_oldest"): notes.append("busy account: only posts back to " + fmt_when(iso_ts(cov["truncated_oldest"])) + " were read (page cap), so older posts in the window were not covered")
    if cov["over_cap"]: notes.append(f"{cov['over_cap']} more tokens skipped (per-lookup cap)")
    sk = cov["skipped"]; nsk = sum(v for k, v in sk.items() if k not in ("no_token", "retweet"))
    if nsk: notes.append(f"{nsk} token posts not scored (exits/bearish, mixed or unclear wording)")
    notes.append("calls are found by wording rules (buy/long/target/“my call”), so some may be missed or misread (posts naming several tokens count the first one only); X search may not return every post")
    notes.append("hourly prices (±1h); ticker-only posts are matched to the largest listed coin with that ticker, so check the contract")
    body += "\nCoverage limits: " + "; ".join(notes) + ".\n"
    body += "Sources: X public reads, CoinGecko hourly prices, GeckoTerminal/DexScreener for on-chain tokens. Handles are plain text.\n\n" + DISCLAIMER
    if len(body) > 4000:
        body = body[:3990 - len(DISCLAIMER) - 5].rsplit("\n", 1)[0] + "\n…\n\n" + DISCLAIMER
    return body

# ------------------------------------------------------------------ agent-side CLI
def load_posts(path):
    raw = open(path).read(); i = min([x for x in (raw.find("{"), raw.find("[")) if x >= 0] or [0])
    d = json.JSONDecoder().raw_decode(raw[i:])[0]
    if isinstance(d, dict): d = d["data"] if isinstance(d.get("data"), list) else list(d.values())
    flat = []
    for x in d:
        if isinstance(x, dict) and "data" in x and isinstance(x["data"], list): flat += x["data"]
        elif isinstance(x, dict): flat.append(x)
    return flat

PAGINATE = "follow meta.next_token (pagination_token) until the oldest post is older than start_time, at most max_pages_per_query pages; every page is one read. If the cap is hit with a next_token left, ingest with --truncated. Save all pages merged as one JSON list (or {'data':[...]})."
def x_queries(handle, days):
    start = (datetime.datetime.utcnow() - datetime.timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return [{"tool": "x.search_posts_all", "query": f"from:{handle} -is:retweet has:cashtags", "start_time": start, "max_results": 100,
             "post.fields": "created_at,referenced_tweets,public_metrics", "paginate": PAGINATE},
            {"tool": "x.search_posts_all", "query": f"from:{handle} -is:retweet (CA OR contract OR \"my call\" OR \"from my call\" OR pump)", "start_time": start,
             "max_results": 100, "post.fields": "created_at,referenced_tweets,public_metrics", "paginate": PAGINATE}]

def cli(a):
    if not a or a[0] in ("-h", "--help"): print(__doc__); return
    if a[0] == "pending":
        rows = [r for r in read_queue() if r["status"] == "queued" and not cache_get(r["handle"], r["history_days"])]
        if in_quiet(): print(json.dumps({"quiet_hours": True, "note": "no X reads 12-6 AM PT; nothing to do until 6 AM", "pending": len(rows)})); return
        by = {}
        for r in rows: by[r["handle"]] = max(by.get(r["handle"], 0), r["history_days"])
        out = []
        for h, d in by.items():
            n = cfg()["x_reads"]["reads_per_lookup"]
            out.append({"handle": h, "history_days": d, "budget_ok": budget_ok(n), "reads": n, "queries": x_queries(h, d)})
        print(json.dumps(out, indent=1)); return
    if a[0] in ("ingest", "analyze"):
        h, f = a[1], a[2]; days = int(a[a.index("--days") + 1]) if "--days" in a else None
        rows = [r for r in read_queue() if r["handle"].lower() == h.lower() and r["status"] == "queued"]
        days = days or max([r["history_days"] for r in rows] or [tier_cfg("free")["history_days"]])
        posts = load_posts(f); res = build(h, posts, days, truncated=("--truncated" in a))
        if a[0] == "analyze": print(res["text"]); print(f"\n[{len(res['text'])} chars]"); return
        reads = int(a[a.index("--reads") + 1]) if "--reads" in a else cfg()["x_reads"]["reads_per_lookup"]
        budget_spend(reads); jsave(cache_path(h), res)
        os.makedirs(os.path.join(DIR, "posts"), exist_ok=True); json.dump(posts, open(os.path.join(DIR, "posts", f"{h.lower()}.json"), "w"))
        log(ev="ingested", handle=h, calls=len(res["calls"]), reads=reads); print(res["text"]); return
    if a[0] == "status":
        rows = read_queue(); c = cfg()
        print(json.dumps({"mode": c["mode"], "holder_tier_enabled": c["tiers"]["holder"]["enabled"], "queued": len([r for r in rows if r["status"] == "queued"]),
                          "sent": len([r for r in rows if r["status"] == "sent"]), "quiet_now": in_quiet(), "usage_today": jload(USAGE, {})}, indent=1)); return
    if a[0] in ("enable", "holder"):
        conf = json.load(open(CFG_PATH)); cl = conf.setdefault("caller_lookup", {})
        if a[0] == "enable":
            assert a[1] in ("off", "admins", "public"); cl["mode"] = a[1]
        else:
            cl.setdefault("tiers", {}).setdefault("holder", {})["enabled"] = (a[1] == "on")
        jsave(CFG_PATH, conf); print("ok", cl); return
    print(__doc__)

if __name__ == "__main__":
    cli(sys.argv[1:])
