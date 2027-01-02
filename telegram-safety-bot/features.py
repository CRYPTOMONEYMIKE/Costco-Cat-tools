#!/usr/bin/env python3
"""Costco Cat ($CCAT) group features: /check, paper trading, activity points, watchlog, exempt-mint registry.

Used by bot.py (commands) and tg.py (weekly posts). Network calls go through dex_tokens / rugcheck_report /
search_pairs so tests can replace them. Never posts on its own outside the command replies the bot sends.

CLI (read-only, never posts):
  features.py check <CA|$TICKER>     run a /check scan and print the reply text (dry function)
  features.py draft <leaderboard|topmembers|watchlog> [--last]   print a draft
  features.py points                 this week's points table (JSON)
"""
import json, os, re, sys, time, threading, html
from concurrent.futures import ThreadPoolExecutor
import requests
try:
    import redflags as RF
except ModuleNotFoundError:
    class _FallbackRF:
        BANNED_WORDS = re.compile(r"(?i)\b(scam\w*|rug|rugs|rugged|rugpull\w*|fraud\w*|paid shill\w*|avoid\w*)\b")
        @staticmethod
        def get(url, tries=2, timeout=12):
            for _ in range(tries):
                try:
                    r = requests.get(url, timeout=timeout)
                    if r.status_code == 200: return r.json()
                except Exception: pass
            return None
        @staticmethod
        def rugcheck(mint):
            return _FallbackRF.get(f"https://api.rugcheck.xyz/v1/tokens/{mint}/report", timeout=15)
    RF = _FallbackRF()

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(HERE, "config.json")))
FC = CFG.get("features", {})
CA = CFG["contract_address"]
B = None                              # bot module, bound by bot.py / tg.py (avoids double import of __main__)
SYNC = False                          # tests: run network commands inline
CHECK_CACHE = os.path.join(HERE, "check_cache.json")
CHECK_STATE = os.path.join(HERE, "check_state.json")
EXEMPT_PATH = os.path.join(HERE, "exempt_mints.json")
PAPER_PATH = os.path.join(HERE, "paper.json")
PAPER_HIST = os.path.join(HERE, "paper_history.jsonl")
POINTS_PATH = os.path.join(HERE, "points.json")
WATCH_PATH = os.path.join(HERE, "watchlog.json")
SOL_MINT = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")
EVM = re.compile(r"(?i)^0x[0-9a-f]{40}$")
TICKER = re.compile(r"^\$?([A-Za-z0-9]{1,12})$")
BANNED = RF.BANNED_WORDS
_lock = threading.RLock()
_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="feat")
_inflight = [0]
NOTE_NOT_ADVICE = "NFA, DYOR."

def bot():
    global B
    if B is None:
        import bot as _b
        B = _b
    return B

def now(): return time.time()
def day_str(t=None): return time.strftime("%Y-%m-%d", time.localtime(t or now()))
def week_key(t=None):
    return time.strftime("%G-W%V", time.localtime(t or now()))
def pt_time(t=None): return time.strftime("%-I:%M %p", time.localtime(t or now())) + " PT"

def jload(path, default):
    try: return json.load(open(path))
    except Exception: return default
def jsave(path, obj):
    tmp = path + ".tmp"; json.dump(obj, open(tmp, "w"), ensure_ascii=False); os.replace(tmp, path)

def fmt_usd(x): return RF.fmt_usd(x)
def fmt_price(p):
    if p is None: return "?"
    if p >= 1: return f"${p:,.2f}"
    if p >= 0.01: return f"${p:.4f}"
    return f"${p:.3g}" if p >= 1e-4 else f"${p:.2e}"
def pct(a, b):
    return None if not a or b is None else 100 * (b - a) / a
def fmt_pct(x): return "n/a" if x is None else f"{x:+.1f}%"

def safe_name(first_name, username=None):
    n = re.sub(r"\s+", " ", (first_name or "")).strip()[:24]
    if not n or re.search(r"(?i)(https?:|www\.|t\.me|\.com|\.io|@|airdrop|support)", n) or BANNED.search(n):
        n = (username or "")[:24] if username and not BANNED.search(username) else "Member"
    return html.unescape(n)

# ---------------- network (patched in tests) ----------------
def dex_tokens(mints):
    """{mint: {symbol, name, price, liq, vol24, mcap, fdv, created, chg24, ...}} via Dexscreener tokens/v1, with a
    GeckoTerminal fallback for tokens Dexscreener has no price for (e.g. Meteora DBC / bonding-curve pools like $CCAT)."""
    mints = [m for m in dict.fromkeys(mints) if m]
    if not mints: return {}
    out = RF.dex_market(mints)
    gt_fill(out, [m for m in mints if not (out.get(m) or {}).get("price")])
    if CA in mints: ember_fill(out)                       # official launchpad numbers override for $CCAT
    return out

EMBER_URL = CFG.get("embercurve_url") or "https://embercurve.fun/t/" + CA

def ember_fill(out):
    """$CCAT only: EmberCurve (official launchpad) public market JSON is the first source for price/MC/24h vol.
    Liquidity stays from Dexscreener/GeckoTerminal. Any failure -> silently fall back."""
    try:
        d = (RF.get(f"https://embercurve.fun/api/solana/market/{CA}", tries=2, timeout=10) or {}).get("market") or {}
        price = RF.f(d.get("priceUsd")); mc = RF.f(d.get("marketCapUsd"))
        if not price or not mc: return out
        o = out.setdefault(CA, {"pairs": 0, "liq": 0.0, "vol24": 0.0, "fdv": None, "mcap": None, "created": None,
                                "txh1": [0, 0], "txm5": [0, 0], "txh24": [0, 0], "top_pair_vol": -1})
        o.update(price=price, mcap=mc, fdv=mc, price_source="EmberCurve", symbol=o.get("symbol") or d.get("symbol"))
        v = RF.f(d.get("volume24hUsd"))
        if v is not None: o["vol24"] = v
    except Exception:
        pass
    return out

def gt_fill(out, mints):
    for i in range(0, len(mints), 30):
        d = RF.get("https://api.geckoterminal.com/api/v2/networks/solana/tokens/multi/" + ",".join(mints[i:i + 30])) or {}
        for x in d.get("data") or []:
            a = x.get("attributes") or {}
            m = a.get("address"); price = RF.f(a.get("price_usd"))
            if m not in mints or not price: continue
            o = out.setdefault(m, {"pairs": 0, "liq": 0.0, "vol24": 0.0, "fdv": None, "mcap": None, "created": None,
                                   "txh1": [0, 0], "txm5": [0, 0], "txh24": [0, 0], "top_pair_vol": -1})
            o.update(price=price, price_source="GeckoTerminal", symbol=o.get("symbol") or a.get("symbol"), name=o.get("name") or a.get("name"))
            if not o.get("liq"): o["liq"] = RF.f(a.get("total_reserve_in_usd"), 0)
            if not o.get("vol24"): o["vol24"] = RF.f((a.get("volume_usd") or {}).get("h24"), 0)
            if not o.get("fdv"): o["fdv"] = RF.f(a.get("fdv_usd"))
            if not o.get("mcap"): o["mcap"] = RF.f(a.get("market_cap_usd"))
    return out

def rugcheck_report(mint):
    return RF.rugcheck(mint)

def search_pairs(q):
    d = RF.get("https://api.dexscreener.com/latest/dex/search?q=" + requests.utils.quote(q)) or {}
    return d.get("pairs") or []

def _trim_api_log():
    del RF.API_LOG[:-200]

# ---------------- exempt mints (members may quote these without the other-contract ban) ----------------
_ex = {"at": 0, "set": set()}
def add_exempt(mints, src="check"):
    mints = [m for m in mints if m and SOL_MINT.match(m) and m != CA]
    if not mints: return
    with _lock:
        d = jload(EXEMPT_PATH, {})
        for m in mints: d[m] = {"ts": now(), "src": src}
        cutoff = now() - 30 * 86400
        d = {k: v for k, v in d.items() if v.get("ts", 0) > cutoff}
        jsave(EXEMPT_PATH, d)
        _ex["at"] = 0

def exempt_mints(days):
    if now() - _ex["at"] > 60:
        d = jload(EXEMPT_PATH, {})
        cutoff = now() - days * 86400
        _ex.update(at=now(), set={k for k, v in d.items() if v.get("ts", 0) > cutoff})
    return _ex["set"]

# ---------------- token resolution ----------------
def resolve(arg):
    """Return (mint, note) or (None, error_text)."""
    a = (arg or "").strip()
    if not a: return None, "🔍 Add the contract address: /check <CA> (in 🔎 Contract Scans). Example: /check followed by the Solana CA."
    if SOL_MINT.match(a): return a, None
    if EVM.match(a): return None, "Solana tokens only for now. Send the Solana CA or $TICKER."
    m = TICKER.match(a)
    if not m: return None, "That doesn't look like a Solana CA or a $TICKER. Try /check <CA> with the full Solana contract address."
    t = m.group(1).upper()
    if t == "CCAT": return CA, None
    pairs = [p for p in search_pairs(t) if p.get("chainId") == "solana" and ((p.get("baseToken") or {}).get("symbol") or "").upper().lstrip("$") == t]
    if not pairs: return None, f"Couldn't find a Solana token with ticker ${t}. Try the full CA."
    by = {}
    for p in pairs:
        mint = p["baseToken"]["address"]
        by[mint] = by.get(mint, 0) + RF.f((p.get("liquidity") or {}).get("usd"), 0)
    best = max(by, key=by.get)
    note = f"Several tokens use ${t}; this is the one with the most liquidity. Always match the full CA." if len(by) > 1 else None
    return best, note

# ---------------- /check ----------------
def scan(mint, use_cache=True):
    """Return (token_analysis, market) using redflags.analyse; cached for features.check_cache_minutes."""
    ttl = 60 * int(FC.get("check_cache_minutes", 15))
    with _lock:
        cache = jload(CHECK_CACHE, {})
        c = cache.get(mint)
        if use_cache and c and now() - c["at"] < ttl:
            return c["t"], c["mk"], c["at"], True
    mk = dex_tokens([mint]).get(mint) or {}
    rc = rugcheck_report(mint)
    t = RF.analyse(mint, mk, rc)
    _trim_api_log()
    at = now()
    with _lock:
        cache = jload(CHECK_CACHE, {})
        cache = {k: v for k, v in cache.items() if now() - v["at"] < ttl}
        cache[mint] = {"at": at, "t": t, "mk": mk}
        jsave(CHECK_CACHE, cache)
    return t, mk, at, False

def check_text(t, mk, at, note=None):
    m = t["mint"]
    if not mk and not t["data"]["rugcheck"]:
        return f"🔍 Couldn't find market or holder data for that CA.\nCA: {m}\nIt may be very new, not on Solana, or mistyped. Verify: solscan.io/token/{m}"
    label, _ = RF.safe_label(t.get("symbol"), t.get("name"))
    lines = [f"🔍 Red-flag check: {label} · {RF.fmt_age(t.get('age_hours'))}", f"CA: {m}"]
    if note: lines.append("ℹ️ " + note)
    if mk:
        mc = mk.get("mcap") or mk.get("fdv")
        u = lambda v: f"${fmt_usd(v)}" if v else "n/a"
        src = mk.get("price_source")
        lines.append(f"💰 MC {u(mc)} · Liq {u(mk.get('liq'))} · 24h vol {u(mk.get('vol24'))}" + (f" ({src})" if src in ("GeckoTerminal", "EmberCurve") else ""))
    else:
        lines.append("💰 No Solana trading pairs on Dexscreener")
    fl = sorted(t["flags"], key=lambda x: -x["weight"]); seen = []
    for x in fl:
        if x["key"] in [s["key"] for s in seen]: continue
        seen.append(x)
    if seen:
        lines.append(f"🚩 {len(seen)} red flag{'s' if len(seen) > 1 else ''}:")
        lines += ["• " + x["text"] for x in seen[:7]]
        if t.get("age_hours") is not None and t["age_hours"] < RF.R["young_hours"] and {"top10", "single_holder", "insiders", "identical_holdings"} & {x["key"] for x in seen}:
            lines.append("ℹ️ High concentration is common in the first hours")
    elif RF.passed_ok(t):
        lines.append("✅ None of our red-flag checks tripped. That's not a guarantee.")
    else:
        lines.append("✅ No red flags tripped, but not every check could run (see note).")
    if not t["data"]["rugcheck"]:
        lines.append("⚠️ RugCheck data unavailable: holder, authority and LP checks skipped")
    elif (t["metrics"].get("insider_networks_unclear") or {}).get("value"):
        lines.append("⚠️ Some large wallet networks couldn't be verified (likely pools/exchanges), not counted")
    if m == CA: lines.append(f"📈 Live numbers + official chart: {EMBER_URL}")
    lines.append(f"🔎 solscan.io/token/{m}\napp.bubblemaps.io/sol/token/{m}\nrugcheck.xyz/tokens/{m}")
    extra = []
    try:                                   # Phase 1 (Dec 18 2026): dev history + Token-2022 trap check
        import safety_tools
        extra = safety_tools.check_extras(m)
        if extra:
            lines.append("")
            lines += extra
    except Exception:
        pass
    lines.append(f"Checked {pt_time(at)}. On-chain data, not a verdict or advice. {NOTE_NOT_ADVICE} More: /learn bundles")
    msg = "\n".join(lines)
    if len(msg) > 4000:                    # Telegram limit 4096: drop the extras rather than fail to send
        msg = "\n".join(l for l in lines if l not in extra) if extra else msg
    chk = re.sub(r"(?i)rugcheck\.xyz/tokens/\w+", "", msg).replace("RugCheck", "")
    if BANNED.search(chk):
        return None
    return msg

def check_reply(arg):
    """Full dry /check: returns (text, mint or None, fresh_scan bool)."""
    mint, note = resolve(arg)
    if not mint: return note, None, False
    t, mk, at, cached = scan(mint)
    txt = check_text(t, mk, at, note)
    if txt is None:
        bot().log("check_banned_word_blocked", mint=mint)
        txt = "Couldn't format that check safely. Use the verify links: solscan.io/token/" + mint
    return txt, mint, not cached

def check_limits(scans=False):
    """(per-user gap seconds, group daily cap). Looser inside the forum Contract Scans topic."""
    if scans:
        return int(FC.get("check_user_gap_seconds_scans", 60)), int(FC.get("check_daily_cap_scans", 100))
    return int(FC.get("check_user_gap_seconds", 120)), int(FC.get("check_daily_cap", 30))

def check_rate(uid, scans=False):
    """Return None if allowed, else reason. Records the use."""
    gap, cap = check_limits(scans)
    with _lock:
        st = jload(CHECK_STATE, {})
        if st.get("day") != day_str(): st = {"day": day_str(), "count": 0, "users": {}}
        last = st["users"].get(str(uid), 0)
        if now() - last < gap: return f"user_gap:{int(gap - (now() - last))}s"
        if st["count"] >= cap: return "daily_cap"
        st["users"][str(uid)] = now(); st["count"] += 1
        jsave(CHECK_STATE, st)
    return None

# ---------------- paper trading ----------------
START_CASH = float(FC.get("paper_start_usd", 1000))
def paper_load():
    p = jload(PAPER_PATH, {})
    p.setdefault("week", week_key()); p.setdefault("started", now()); p.setdefault("users", {})
    return p

def _puser(p, uid, name):
    u = p["users"].setdefault(str(uid), {"name": name, "cash": START_CASH, "pos": {}, "trades": 0, "realized": 0.0})
    if name: u["name"] = name
    return u

def _price(mk):
    return mk.get("price") if mk else None

def parse_usd(s):
    m = re.fullmatch(r"\$?([0-9]+(?:\.[0-9]{1,2})?)(?:usd)?", (s or "").lower().replace(",", ""))
    return float(m.group(1)) if m else None

def paper_buy(uid, name, arg, amount):
    usd = parse_usd(amount)
    if usd is None or usd < 1: return "🎮 Usage: /paper buy <CA or $TICKER> <usd>  (e.g. /paper buy $CCAT 100)"
    mint, note = resolve(arg)
    if not mint: return "🎮 " + note
    mk = dex_tokens([mint]).get(mint) or {}
    price = _price(mk)
    if not price: return "🎮 No live price for that token on Dexscreener."
    if (mk.get("liq") or 0) < float(FC.get("paper_min_liquidity_usd", 5000)):
        return f"🎮 Liquidity is under ${fmt_usd(FC.get('paper_min_liquidity_usd', 5000))}, so paper trades on it are off."
    sym = RF.safe_label(mk.get("symbol"), mk.get("name"))[1]
    with _lock:
        p = paper_load(); u = _puser(p, uid, name)
        if usd > u["cash"] + 1e-9: return f"🎮 Not enough play cash: you have ${u['cash']:,.2f}."
        if mint not in u["pos"] and len(u["pos"]) >= int(FC.get("paper_max_positions", 10)): return "🎮 Max 10 open positions. Sell one first."
        pos = u["pos"].setdefault(mint, {"sym": sym, "qty": 0.0, "cost": 0.0})
        pos["qty"] += usd / price; pos["cost"] += usd; u["cash"] -= usd; u["trades"] += 1
        jsave(PAPER_PATH, p)
        cash = u["cash"]
    add_exempt([mint], "paper")
    return f"🎮 Paper buy: ${usd:,.2f} of ${sym} at {fmt_price(price)}\nPlay cash left: ${cash:,.2f}\nPlay money only, no real funds. /paper me · /leaderboard"

def _find_pos(u, arg):
    a = (arg or "").strip()
    if a in u["pos"]: return a
    t = a.lstrip("$").upper()
    hits = [m for m, v in u["pos"].items() if v["sym"].upper() == t]
    if len(hits) == 1: return hits[0]
    if not hits and t == "CCAT" and CA in u["pos"]: return CA
    return None

def paper_sell(uid, name, arg, portion=None, detail=None):
    with _lock:
        p = paper_load(); u = _puser(p, uid, name)
        mint = _find_pos(u, arg)
    if not mint: return "🎮 You don't hold that in your paper portfolio. /paper me shows your positions."
    frac = 1.0
    if portion:
        m = re.fullmatch(r"(\d{1,3})%", portion.strip())
        if m and 0 < int(m.group(1)) <= 100: frac = int(m.group(1)) / 100
        elif portion.lower() != "all": return "🎮 Usage: /paper sell <ticker> [all|50%]"
    mk = dex_tokens([mint]).get(mint) or {}
    price = _price(mk)
    if not price: return "🎮 No live price right now; try again in a bit."
    with _lock:
        p = paper_load(); u = _puser(p, uid, name)
        pos = u["pos"].get(mint)
        if not pos: return "🎮 Position already closed."
        qty = pos["qty"] * frac; cost = pos["cost"] * frac; proceeds = qty * price
        pos["qty"] -= qty; pos["cost"] -= cost
        if frac >= 0.999 or pos["qty"] <= 1e-12: u["pos"].pop(mint)
        u["cash"] += proceeds; u["realized"] += proceeds - cost; u["trades"] += 1
        jsave(PAPER_PATH, p); cash = u["cash"]; sym = pos["sym"]
    if isinstance(detail, dict):
        # Review fix: hand structured trade numbers to the PnL card instead of re-parsing the text.
        detail.update({"action": "sell", "symbol": sym, "frac_pct": int(frac * 100), "proceeds": proceeds,
                       "cost": cost, "pnl_pct": pct(cost, proceeds), "cash": cash, "mint": mint})
    return f"🎮 Paper sell: {int(frac * 100)}% of ${sym} for ${proceeds:,.2f} ({fmt_pct(pct(cost, proceeds))})\nPlay cash: ${cash:,.2f}\nPlay money only, no real funds."

def _paper_card_payload(uid, name, mode="portfolio", trade=None):
    with _lock:
        p = paper_load()
        u = p["users"].get(str(uid))
        if not u:
            return None
        rows, mk = _values(p)
        rank = None
        for idx, (k, _, _, _) in enumerate(rows, 1):
            if str(k) == str(uid):
                rank = idx
                break
        total = u["cash"]
        positions = []
        for m, pos in u["pos"].items():
            cur = _price(mk.get(m) or {})
            val = pos["qty"] * cur if cur else pos["cost"]
            total += val
            positions.append({
                "symbol": pos["sym"],
                "value": round(val, 2),
                "cost": round(pos["cost"], 2),
                "pnl_pct": pct(pos["cost"], val),
            })
        positions.sort(key=lambda x: -x["value"])
        pnl_usd = total - START_CASH
        pnl_pct = pct(START_CASH, total) or 0.0
        return {
            "trader_name": safe_name(name),
            "mode": mode,
            "week": p.get("week"),
            "start_cash": START_CASH,
            "cash": round(u["cash"], 2),
            "total_value": round(total, 2),
            "pnl_usd": round(pnl_usd, 2),
            "pnl_pct": round(pnl_pct, 2),
            "rank": rank,
            "total_traders": len(rows),
            "positions": positions,
            "trade": trade,
        }

def paper_me_full(uid, name):
    txt = paper_me(uid, name)
    payload = _paper_card_payload(uid, name, mode="portfolio")
    return txt, payload

def paper_sell_full(uid, name, arg, portion=None):
    detail = {}
    txt = paper_sell(uid, name, arg, portion, detail=detail)
    if not txt.startswith("🎮 Paper sell:"):
        return txt, None
    trade = None
    if detail:
        trade = {"action": "sell", "symbol": detail["symbol"], "frac_pct": detail["frac_pct"],
                 "proceeds": detail["proceeds"], "cost": round(detail["cost"], 2), "pnl_pct": detail["pnl_pct"]}
    payload = _paper_card_payload(uid, name, mode="sell", trade=trade)
    return txt, payload

def _values(p):
    mints = sorted({m for u in p["users"].values() for m in u["pos"]})
    mk = dex_tokens(mints) if mints else {}
    rows = []
    for uid, u in p["users"].items():
        val = u["cash"]
        for m, pos in u["pos"].items():
            pr = _price(mk.get(m) or {})
            val += pos["qty"] * pr if pr else pos["cost"]       # no price -> count at cost (stated in output)
        rows.append({"uid": uid, "name": u.get("name") or "Member", "value": val, "trades": u.get("trades", 0)})
    rows.sort(key=lambda r: -r["value"])
    return rows, mk

def paper_me(uid, name):
    with _lock:
        p = paper_load(); u = p["users"].get(str(uid))
    if not u: return f"🎮 You haven't paper traded yet. Everyone starts with ${START_CASH:,.0f} of play money.\nTry: /paper buy $CCAT 100"
    rows, mk = _values(p)
    rank = next((i + 1 for i, r in enumerate(rows) if r["uid"] == str(uid)), None)
    total = next(r["value"] for r in rows if r["uid"] == str(uid))
    lines = [f"🎮 {safe_name(name)}'s paper portfolio (play money)", f"Cash: ${u['cash']:,.2f}"]
    for m, pos in u["pos"].items():
        pr = _price(mk.get(m) or {})
        v = pos["qty"] * pr if pr else None
        lines.append(f"• ${pos['sym']}: " + (f"${v:,.2f} ({fmt_pct(pct(pos['cost'], v))})" if v is not None else f"no price now (counted at cost ${pos['cost']:,.2f})"))
    lines.append(f"Total: ${total:,.2f} ({fmt_pct(pct(START_CASH, total))}) · rank #{rank} of {len(rows)}")
    lines.append("Play money only. Resets weekly.")
    return "\n".join(lines)

def leaderboard_text(final=False):
    with _lock: p = paper_load()
    rows, _ = _values(p)
    rows = [r for r in rows if r["trades"] > 0]
    head = "🏁 Final paper-trading standings this week" if final else "🏆 Paper-trading leaderboard"
    if not rows:
        return None if final else f"{head}\nNo paper trades yet this week. Everyone starts with ${START_CASH:,.0f} of play money: /paper buy $CCAT 100"
    medals = ["🥇", "🥈", "🥉"]
    lines = [head + " (play money)"]
    for i, r in enumerate(rows[:10]):
        lines.append(f"{medals[i] if i < 3 else str(i + 1) + '.'} {safe_name(r['name'])}: ${r['value']:,.2f} ({fmt_pct(pct(START_CASH, r['value']))})")
    lines.append(f"{len(rows)} traders. Fake ${START_CASH:,.0f} each, live Dexscreener prices. No real money, no prizes promised.")
    lines.append("Join in: /paper buy <CA or $TICKER> <usd> · /paper me" + ("\nNew week starts now, balances reset to $1,000." if final else ""))
    return "\n".join(lines)

def paper_reset():
    with _lock:
        p = paper_load()
        rows, _ = _values(p)
        bot().append_jsonl(PAPER_HIST, {"week": p["week"], "ended": now(), "standings": rows[:50]})
        jsave(PAPER_PATH, {"week": week_key(), "started": now(), "users": {}})
    return len(rows)

# ---------------- activity points ----------------
PTS = {"msg": 1, "learn": 2, "poll": 3, "check": 1, "quiz": 3}
DAY_CAP = {"msg": 15, "learn": 3, "poll": 5, "check": 3, "quiz": 6}
def points_load():
    d = jload(POINTS_PATH, {}); d.setdefault("weeks", {}); return d

def award(uid, first_name, username, kind, ref=None):
    if not uid or uid < 0: return 0
    with _lock:
        d = points_load(); wk = week_key()
        w = d["weeks"].setdefault(wk, {})
        u = w.setdefault(str(uid), {"name": "", "points": 0, "msg": 0, "learn": 0, "poll": 0, "check": 0, "day": "", "today": {}, "last_msg": 0, "polls": []})
        u["name"] = safe_name(first_name, username)
        if u["day"] != day_str(): u["day"], u["today"] = day_str(), {}
        if u["today"].get(kind, 0) >= DAY_CAP[kind]: return 0
        if kind == "msg":
            if now() - u["last_msg"] < 60: return 0
            u["last_msg"] = now()
        if kind in ("poll", "quiz"):
            if ref in u["polls"]: return 0
            u["polls"].append(ref); u["polls"] = u["polls"][-50:]
        u["today"][kind] = u["today"].get(kind, 0) + 1
        u[kind] = u.get(kind, 0) + 1; u["points"] += PTS[kind]
        d["weeks"] = {k: d["weeks"][k] for k in sorted(d["weeks"])[-8:]}
        jsave(POINTS_PATH, d)
        return PTS[kind]

def award_message(msg):
    text = (msg.get("text") or msg.get("caption") or "").strip()
    frm = msg.get("from") or {}
    if frm.get("is_bot") or msg.get("sender_chat") or text.startswith("/"): return 0
    if len(text) < 12 and len(text.split()) < 3: return 0
    return award(frm.get("id"), frm.get("first_name"), frm.get("username"), "msg")

def on_poll_answer(pa):
    u = pa.get("user") or {}
    if u.get("is_bot") or not pa.get("option_ids"): return 0
    import class_mode
    correct = class_mode.quiz_answer(pa)            # Crypto Class quiz poll: points only for the right answer
    if correct is None:
        try:
            import growth
            correct = growth.quiz_answer(pa)        # Cat Safety Quiz poll (growth plan Dec 9 2026): same rule
        except Exception:
            correct = None
    if correct is not None:
        return award(u.get("id"), u.get("first_name"), u.get("username"), "quiz", ref=pa.get("poll_id")) if correct else 0
    return award(u.get("id"), u.get("first_name"), u.get("username"), "poll", ref=pa.get("poll_id"))

def ranking(wk=None):
    d = points_load(); w = d["weeks"].get(wk or week_key(), {})
    return sorted(([k, v] for k, v in w.items()), key=lambda kv: -kv[1]["points"])

def points_text(uid, first_name, username):
    rk = ranking(); pos = next((i for i, (k, _) in enumerate(rk) if k == str(uid)), None)
    if pos is None:
        return f"🏅 {safe_name(first_name, username)}: no points yet this week. Chat, use /learn and vote in polls to earn them."
    u = rk[pos][1]
    return (f"🏅 {u['name']}: {u['points']} points this week (#{pos + 1} of {len(rk)})\n"
            f"Chat {u['msg']} · /learn {u['learn']} · polls {u['poll']} · quiz {u.get('quiz', 0)} · /check {u['check']}\n"
            "Rewards for top members are coming soon, set by Mike.")

def topmembers_text(last=False):
    wk = week_key(now() - 7 * 86400) if last else week_key()
    rk = [kv for kv in ranking(wk) if kv[1]["points"] > 0][:5]
    if not rk: return None
    medals = ["🥇", "🥈", "🥉", "4.", "5."]
    lines = ["🙌 Top Costco Cat ($CCAT) members this week"]
    lines += [f"{medals[i]} {v['name']}: {v['points']} pts" for i, (k, v) in enumerate(rk)]
    lines.append("Thanks for keeping the group alive! Points come from chatting, /learn and polls. Check yours with /points.")
    lines.append("Rewards are coming soon, set by Mike. Not affiliated with Costco Wholesale.")
    return "\n".join(lines)

# ---------------- watchlog ----------------
def watch_add(entries, source):
    """entries: [{mint, symbol, price}]; first logging of a mint within 7 days wins. Returns number added."""
    entries = [e for e in entries if e.get("mint") and e["mint"] != CA]
    if not entries: return 0
    missing = [e["mint"] for e in entries if not e.get("price")]
    mk = dex_tokens(missing) if missing else {}
    with _lock:
        wl = jload(WATCH_PATH, [])
        recent = {w["mint"] for w in wl if now() - w["ts"] < 7 * 86400}
        n = 0
        for e in entries:
            if e["mint"] in recent: continue
            price = e.get("price") or _price(mk.get(e["mint"]) or {})
            wl.append({"mint": e["mint"], "symbol": RF.safe_label(e.get("symbol"), None)[1], "source": source, "ts": now(),
                       "day": day_str(), "price": price}); n += 1; recent.add(e["mint"])
        jsave(WATCH_PATH, wl)
    return n

def watchlog_text(days=30, show=12):
    wl = [w for w in jload(WATCH_PATH, []) if now() - w["ts"] < days * 86400]
    head = "📒 Watchlog: not calls or advice, a public log of what our scans surfaced. Every entry stays, wins and losses."
    if not wl: return head + "\n\nNothing logged yet. Tokens that pass Launch Watch or the Red Flag Alert get logged here with the price at the time."
    mk = dex_tokens([w["mint"] for w in wl])
    up = down = nop = 0; rows = []
    for w in wl:
        cur = _price(mk.get(w["mint"]) or {}); ch = pct(w.get("price"), cur)
        if ch is None: nop += 1; icon = "⚪"
        elif ch >= 0: up += 1; icon = "🟢"
        else: down += 1; icon = "🔴"
        when = time.strftime("%b %-d", time.localtime(w["ts"]))
        rows.append(f"{icon} ${w['symbol']} {fmt_pct(ch) if ch is not None else 'no price now'} · {when} ({w['source']}) at {fmt_price(w.get('price'))}")
    lines = [head, f"Last {days} days: {len(wl)} logged · {up} up · {down} down" + (f" · {nop} no price now" if nop else "")]
    lines += rows[::-1][:show]
    if len(rows) > show: lines.append(f"…and {len(rows) - show} older entries (all counted above)")
    lines.append(f"Change = now vs the price when logged. {NOTE_NOT_ADVICE}")
    return "\n".join(lines)

# ---------------- bot command entry ----------------
NET_CMDS = {"check", "scan", "paper", "leaderboard", "watchlog", "dev", "twins", "link", "wallet", "bundle", "fund", "map", "poison", "exit", "fresh", "launchcheck", "hype", "socials", "trackrecord", "early", "walletstory", "tx", "pegs", "funding", "fees", "sandwich", "report", "wrapped", "evm", "presign", "drain", "admincheck", "scamcheck", "sendcheck", "sweeper", "approvals", "nftcheck", "meet", "repocheck", "locks", "hlwallet", "copytrap", "polycheck", "airdrop", "bridge", "nonce"}   # Phase 16: nonce; Phase 15: airdrop/bridge; Phase 13C/14A: repocheck/locks/hlwallet/copytrap/polycheck; Phase 13A: nftcheck; Phase 12: admincheck/scamcheck/sendcheck/sweeper/approvals; Phase 7: fund/map/poison; 7C: exit/fresh/launchcheck; 9A: wrapped; 10A: evm; 11B/11C: presign/drain
TOOL_CMDS = {"dev", "twins", "link", "wallet", "bundle", "scan", "fund", "map", "poison", "exit", "fresh", "launchcheck", "hype", "socials", "trackrecord", "early", "walletstory", "tx", "pegs", "funding", "fees", "sandwich", "report", "wrapped", "evm", "presign", "drain", "admincheck", "scamcheck", "sendcheck", "sweeper", "approvals", "nftcheck", "meet", "repocheck", "locks", "hlwallet", "copytrap", "polycheck", "airdrop", "bridge", "nonce"}
_tool_cool = {}

def _tool_rate(cmd, uid):
    """Per-user gap for the Phase 1 tools (separate from the /check daily caps)."""
    gap = 20
    k = (cmd, uid)
    if now() - _tool_cool.get(k, 0) < gap: return False
    _tool_cool[k] = now(); return True

def _outside_scans(b, msg):
    return b.forum_on() and not b.in_scans(msg) and not b.is_privileged(msg)

def tool_redirect(b, msg, cmd):
    """Wrong topic: tell the member where and how to use the tool (Mike's rule), no strike. Reply auto-deletes."""
    s = b.sender(msg)
    b.log("TOOL_REDIRECT", cmd=cmd, user_id=s["user_id"], who=s["username"] or s["first_name"])
    if time.time() - _redirect_tool_cool.get(s["user_id"], 0) < 60:
        return
    _redirect_tool_cool[s["user_id"]] = time.time()
    link = b.topic_link("contract_scans")
    text = (f"No worries 🙏 /{cmd} works in 🔎 Contract Scans" + (f": {link}" if link else "") +
            f". Example: /{cmd} " + ("$CCAT" if cmd == "twins" else "<CA>") +
            ". /link <url> and /check $CCAT work in any topic. No strike.")
    if cmd in ("wallet", "poison", "walletstory", "wrapped"):
        text = (f"No worries 🙏 /{cmd} works in 🔎 Contract Scans" + (f": {link}" if link else "") +
                f". Example: /{cmd} <public wallet address>. Only ever use a PUBLIC address, never your seed phrase. No strike.")
    elif cmd == "trackrecord":
        text = (f"No worries 🙏 /trackrecord works in 🔎 Contract Scans" + (f": {link}" if link else "") +
                ". Just type /trackrecord (or /trackrecord 30d) to see our Safety Track Record. No strike.")
    elif cmd in ("pegs", "funding", "fees"):
        text = (f"No worries 🙏 /{cmd} works in 🔎 Contract Scans" + (f": {link}" if link else "") +
                f". Just type /{cmd} there for live market safety data" + (" (or /fees <CA> for a pump.fun creator fee check)" if cmd == "fees" else "") + ". No strike.")
    elif cmd == "evm":
        text = (f"No worries 🙏 /evm works in 🔎 Contract Scans" + (f": {link}" if link else "") +
                ". Example: /evm <0x token address> (or /evm base <0x address>). Only ever paste a PUBLIC token address, never a private key or seed phrase. No strike.")
    elif cmd == "presign":
        text = (f"No worries 🙏 /presign works in 🔎 Contract Scans" + (f": {link}" if link else "") +
                ". Example: /presign <base64 or base58 unsigned transaction>. Only ever paste the transaction, never a private key or seed phrase. No strike.")
    elif cmd == "drain":
        text = (f"No worries 🙏 /drain works in 🔎 Contract Scans" + (f": {link}" if link else "") +
                ". Example: /drain <public wallet address>. Only ever use a PUBLIC address, never your seed phrase. No strike.")
    elif cmd in ("admincheck", "scamcheck", "sendcheck", "sweeper", "approvals"):
        _p12_ex = {"admincheck": "<name, @username or pasted DM>", "scamcheck": "<paste the DM, email or post>",
                   "sendcheck": "<address> (or <address 1> vs <address 2>)", "sweeper": "<0x public wallet>",
                   "approvals": "<0x public wallet>"}[cmd]
        text = (f"No worries 🙏 /{cmd} works in 🔎 Contract Scans" + (f": {link}" if link else "") +
                f". Example: /{cmd} {_p12_ex}. Only ever paste PUBLIC info, never a private key or seed phrase. No strike.")
    elif cmd == "nftcheck":
        text = (f"No worries 🙏 /nftcheck works in 🔎 Contract Scans" + (f": {link}" if link else "") +
                ". Example: /nftcheck <public Solana wallet or NFT mint>. Only ever paste a PUBLIC address, never a private key or seed phrase. No strike.")
    elif cmd == "meet":
        text = (f"No worries 🙏 /meet works in 🔎 Contract Scans" + (f": {link}" if link else "") +
                ". Example: /meet <paste a Zoom/Teams/Meet/Calendly link or invite text>. Never paste a private key or seed phrase. No strike.")
    elif cmd == "repocheck":
        text = (f"No worries 🙏 /repocheck works in 🔎 Contract Scans" + (f": {link}" if link else "") +
                ". Example: /repocheck <github-url, npm:pkg, pypi:pkg, or MCP JSON>. Never paste a private key, seed phrase, or token. No strike.")
    elif cmd == "locks":
        text = (f"No worries 🙏 /locks works in 🔎 Contract Scans" + (f": {link}" if link else "") +
                ". Example: /locks <Solana CA>. Only ever paste a PUBLIC token mint, never a private key or seed phrase. No strike.")
    elif cmd == "hlwallet":
        text = (f"No worries 🙏 /hlwallet works in 🔎 Contract Scans" + (f": {link}" if link else "") +
                ". Example: /hlwallet <0x public wallet>. Only ever paste a PUBLIC address, never a private key or seed phrase. No strike.")
    elif cmd == "copytrap":
        text = (f"No worries 🙏 /copytrap works in 🔎 Contract Scans" + (f": {link}" if link else "") +
                ". Example: /copytrap <public Solana wallet>. Only ever paste a PUBLIC address, never a private key or seed phrase. No strike.")
    elif cmd == "polycheck":
        text = (f"No worries 🙏 /polycheck works in 🔎 Contract Scans" + (f": {link}" if link else "") +
                ". Example: /polycheck <Polymarket URL, slug, or 0x wallet>. Only ever paste PUBLIC info, never a private key or seed phrase. No strike.")
    elif cmd == "airdrop":
        text = (f"No worries 🙏 /airdrop works in 🔎 Contract Scans" + (f": {link}" if link else "") +
                ". Example: /airdrop <claim URL, text, or EIP-712 JSON>. Never paste a private key or seed phrase. No strike.")
    elif cmd == "nonce":
        text = (f"No worries 🙏 /nonce works in 🔎 Contract Scans" + (f": {link}" if link else "") +
                ". Example: /nonce <public wallet address>. Only ever paste a PUBLIC address, never a private key or seed phrase. No strike.")
    elif cmd == "bridge":
        text = (f"No worries 🙏 /bridge works in 🔎 Contract Scans" + (f": {link}" if link else "") +
                ". Example: /bridge <bridge URL, token CA, or ticker like USDC>. Never paste a private key or seed phrase. No strike.")
    elif cmd in ("tx", "sandwich"):
        text = (f"No worries 🙏 /{cmd} works in 🔎 Contract Scans" + (f": {link}" if link else "") +
                f". Example: /{cmd} <Solana tx signature>. No strike.")
    elif cmd == "report":
        text = (f"No worries 🙏 /report works in 🔎 Contract Scans" + (f": {link}" if link else "") +
                ". Example: /report <CA or $TICKER>. You get a summary plus the printable Deep Report file. No strike.")
    elif cmd in ("hype", "socials", "early"):
        text = (f"No worries 🙏 /{cmd} works in 🔎 Contract Scans" + (f": {link}" if link else "") +
                f". Example: /{cmd} <CA or $TICKER>. No strike.")
    res = b.send(text, f"tool_redirect:/{cmd}", reply_to=msg["message_id"])
    try: b.schedule_delete((res.get("result") or {}).get("message_id"), b.CFG["warning_delete_after_seconds"])
    except Exception: pass
_redirect_tool_cool = {}

def _run_tool(cmd, arg, mid):
    import safety_tools
    try:
        if cmd == "dev":
            txt = safety_tools.dev_reply(arg, resolve)
            m = safety_tools.SOL_MINT.match((arg or "").strip())
            if m: add_exempt([arg.strip()], "dev")
        elif cmd == "twins":
            txt = safety_tools.twins_reply(arg)
        elif cmd == "wallet":
            txt = safety_tools.wallet_reply(arg)
        elif cmd == "bundle":
            txt = safety_tools.bundle_reply(arg, resolve)
            if safety_tools.SOL_MINT.match((arg or "").strip()): add_exempt([arg.strip()], "bundle")
        elif cmd == "fund":
            txt = safety_tools.fund_reply(arg, resolve)
            if safety_tools.SOL_MINT.match((arg or "").strip()): add_exempt([arg.strip()], "fund")
        elif cmd == "poison":
            txt = safety_tools.poison_reply(arg)
        elif cmd == "exit":
            txt = safety_tools.exit_reply(arg, resolve)
        elif cmd == "fresh":
            txt = safety_tools.fresh_reply(arg, resolve)
        elif cmd == "launchcheck":
            txt = safety_tools.launchcheck_reply(arg)
        elif cmd == "socials":
            txt = safety_tools.socials_reply(arg, resolve)
            if safety_tools.SOL_MINT.match((arg or "").strip()): add_exempt([arg.strip()], "socials")
        elif cmd == "tx":
            txt = safety_tools.tx_reply(arg)
        elif cmd == "wrapped":
            txt, wr_payload = safety_tools.wrapped_full(arg)
            if wr_payload is not None and hasattr(bot(), "send_photos"):
                png_path = None
                try:
                    import tempfile, phase9a_cards
                    fd, png_path = tempfile.mkstemp(prefix="ccat_wrapped_", suffix=".png")
                    os.close(fd)
                    phase9a_cards.render_wrapped_card(wr_payload, png_path)
                    if len(txt) <= 1024:
                        res = bot().send_photos([png_path], "command:/wrapped", caption=txt, reply_to=mid)
                        if res and res.get("ok"):
                            return
                    else:
                        cap = f"🎁 2026 Wallet Wrapped · {wr_payload['grade_label']} · {wr_payload['persona']} · costcocat.com"
                        res = bot().send_photos([png_path], "command:/wrapped:card", caption=cap[:1024], reply_to=mid)
                        if res and res.get("ok"):
                            bot().send(txt, "command:/wrapped", reply_to=mid)
                            return
                except Exception as pe:
                    bot().log("wrapped_card_fallback", error=f"{type(pe).__name__}: {pe}")
                finally:
                    if png_path and os.path.exists(png_path):
                        try: os.remove(png_path)
                        except OSError: pass
        elif cmd == "pegs":
            txt = safety_tools.pegs_reply()
        elif cmd == "funding":
            txt = safety_tools.funding_reply(arg)
        elif cmd == "fees":
            txt = safety_tools.fees_reply(arg, resolve)
        elif cmd == "evm":
            txt = safety_tools.evm_reply(arg)
        elif cmd == "presign":
            txt = safety_tools.presign_reply(arg)
        elif cmd == "drain":
            txt = safety_tools.drain_reply(arg)
        elif cmd == "admincheck":
            txt = safety_tools.admincheck_reply(arg)
        elif cmd == "scamcheck":
            txt = safety_tools.scamcheck_reply(arg)
        elif cmd == "sendcheck":
            txt = safety_tools.sendcheck_reply(arg)
        elif cmd == "sweeper":
            txt = safety_tools.sweeper_reply(arg)
        elif cmd == "approvals":
            txt = safety_tools.approvals_reply(arg)
        elif cmd == "nftcheck":
            txt = safety_tools.nftcheck_reply(arg)
        elif cmd == "meet":
            txt = safety_tools.meet_reply(arg)
        elif cmd == "repocheck":
            txt = safety_tools.repocheck_reply(arg)
        elif cmd == "locks":
            txt = safety_tools.locks_reply(arg)
        elif cmd == "hlwallet":
            txt = safety_tools.hlwallet_reply(arg)
        elif cmd == "copytrap":
            txt = safety_tools.copytrap_reply(arg)
        elif cmd == "polycheck":
            txt = safety_tools.polycheck_reply(arg)
        elif cmd == "nonce":
            txt = safety_tools.nonce_reply(arg)
            if isinstance(txt, str) and txt.startswith(safety_tools.NONCE_STOP_PREFIX):
                # Medium #6: the user's message may hold a seed phrase; remove it from the group if we can. Never quote it.
                try:
                    bb = bot()
                    if mid and not getattr(bb, "DRY_RUN", False):
                        bb.act("deleteMessage", "nonce_secret_paste", chat_id=bb.CHAT_ID, message_id=int(mid))
                    elif mid:
                        bb.log("WOULD_deleteMessage", why="nonce_secret_paste", message_id=int(mid))
                except Exception as _de:
                    bot().log("nonce_secret_delete_error", error=f"{type(_de).__name__}: {_de}")
        elif cmd == "airdrop":
            txt = safety_tools.airdrop_reply(arg)
        elif cmd == "bridge":
            txt = safety_tools.bridge_reply(arg)
        elif cmd == "sandwich":
            txt = safety_tools.sandwich_reply(arg)
        elif cmd == "report":
            txt, rep_path, rep = safety_tools.report_full(arg, resolve)
            if safety_tools.SOL_MINT.match((arg or "").strip()): add_exempt([arg.strip()], "report")
            bot().send(txt, "command:/report", reply_to=mid)
            if rep_path and os.path.exists(rep_path) and hasattr(bot(), "send_document"):
                try:
                    bot().send_document(rep_path, "command:/report:file", caption=f"📄 Deep Report · ${rep.get('symbol') or '?'} · open it, then Print → Save as PDF"[:1024], reply_to=mid)
                except Exception as de:
                    bot().log("report_document_error", error=f"{type(de).__name__}: {de}")
            return
        elif cmd == "walletstory":
            txt, ws_payload = safety_tools.walletstory_full(arg)
            if ws_payload is not None and hasattr(bot(), "send_photos"):
                png_path = None
                try:
                    import tempfile, phase8c_cards
                    fd, png_path = tempfile.mkstemp(prefix="ccat_ws_", suffix=".png")
                    os.close(fd)
                    phase8c_cards.render_walletstory_card(ws_payload, png_path)
                    if len(txt) <= 1024:
                        res = bot().send_photos([png_path], "command:/walletstory", caption=txt, reply_to=mid)
                        if res and res.get("ok"):
                            return
                    else:
                        cap = f"📖 Wallet Story · {ws_payload['archetype']} · costcocat.com"
                        res = bot().send_photos([png_path], "command:/walletstory:card", caption=cap[:1024], reply_to=mid)
                        if res and res.get("ok"):
                            bot().send(txt, "command:/walletstory", reply_to=mid)
                            return
                except Exception as pe:
                    bot().log("walletstory_card_fallback", error=f"{type(pe).__name__}: {pe}")
                finally:
                    if png_path and os.path.exists(png_path):
                        try: os.remove(png_path)
                        except OSError: pass
        elif cmd == "early":
            txt, early_payload = safety_tools.early_full(arg, resolve)
            if safety_tools.SOL_MINT.match((arg or "").strip()): add_exempt([arg.strip()], "early")
            if early_payload is not None and hasattr(bot(), "send_photos"):
                png_path = None
                try:
                    import tempfile, phase8b_cards
                    fd, png_path = tempfile.mkstemp(prefix="ccat_early_", suffix=".png")
                    os.close(fd)
                    phase8b_cards.render_early_card(early_payload, png_path)
                    if len(txt) <= 1024:
                        res = bot().send_photos([png_path], "command:/early", caption=txt, reply_to=mid)
                        if res and res.get("ok"):
                            return
                    else:
                        cap = "👀 Early Buyers · $" + f"{early_payload['symbol']} · {early_payload['verdict_label']} · costcocat.com"
                        res = bot().send_photos([png_path], "command:/early:card", caption=cap[:1024], reply_to=mid)
                        if res and res.get("ok"):
                            bot().send(txt, "command:/early", reply_to=mid)
                            return
                except Exception as pe:
                    bot().log("early_card_fallback", error=f"{type(pe).__name__}: {pe}")
                finally:
                    if png_path and os.path.exists(png_path):
                        try: os.remove(png_path)
                        except OSError: pass
        elif cmd == "hype":
            txt, hype_payload = safety_tools.hype_full(arg, resolve)
            if safety_tools.SOL_MINT.match((arg or "").strip()): add_exempt([arg.strip()], "hype")
            if hype_payload is not None and hasattr(bot(), "send_photos"):
                png_path = None
                try:
                    import tempfile, phase8a_cards
                    fd, png_path = tempfile.mkstemp(prefix="ccat_hype_", suffix=".png")
                    os.close(fd)
                    phase8a_cards.render_hype_card(hype_payload, png_path)
                    if len(txt) <= 1024:
                        res = bot().send_photos([png_path], "command:/hype", caption=txt, reply_to=mid)
                        if res and res.get("ok"):
                            return
                    else:
                        cap = "📣 Is This Hype Paid? · $" + f"{hype_payload['symbol']} · {hype_payload['verdict_label']} · costcocat.com"
                        res = bot().send_photos([png_path], "command:/hype:card", caption=cap[:1024], reply_to=mid)
                        if res and res.get("ok"):
                            bot().send(txt, "command:/hype", reply_to=mid)
                            return
                except Exception as pe:
                    bot().log("hype_card_fallback", error=f"{type(pe).__name__}: {pe}")
                finally:
                    if png_path and os.path.exists(png_path):
                        try: os.remove(png_path)
                        except OSError: pass
        elif cmd == "trackrecord":
            txt, tr_payload = safety_tools.trackrecord_full(arg)
            if tr_payload is not None and hasattr(bot(), "send_photos"):
                png_path = None
                try:
                    import tempfile, phase8a_cards
                    fd, png_path = tempfile.mkstemp(prefix="ccat_tr_", suffix=".png")
                    os.close(fd)
                    phase8a_cards.render_track_record_card(tr_payload, png_path)
                    if len(txt) <= 1024:
                        res = bot().send_photos([png_path], "command:/trackrecord", caption=txt, reply_to=mid)
                        if res and res.get("ok"):
                            return
                    else:
                        cap = f"📊 Costco Cat Safety Track Record (Last {tr_payload['days']} Days) · costcocat.com"
                        res = bot().send_photos([png_path], "command:/trackrecord:card", caption=cap[:1024], reply_to=mid)
                        if res and res.get("ok"):
                            bot().send(txt, "command:/trackrecord", reply_to=mid)
                            return
                except Exception as pe:
                    bot().log("trackrecord_card_fallback", error=f"{type(pe).__name__}: {pe}")
                finally:
                    if png_path and os.path.exists(png_path):
                        try: os.remove(png_path)
                        except OSError: pass
        elif cmd == "map":
            txt, map_payload = safety_tools.map_full(arg, resolve)
            if safety_tools.SOL_MINT.match((arg or "").strip()): add_exempt([arg.strip()], "map")
            if map_payload is not None and hasattr(bot(), "send_photos"):
                png_path = None
                try:
                    import tempfile, phase7_cards
                    fd, png_path = tempfile.mkstemp(prefix="ccat_map_", suffix=".png")
                    os.close(fd)
                    phase7_cards.render_cluster_map_card(map_payload, png_path)
                    if len(txt) <= 1024:
                        res = bot().send_photos([png_path], "command:/map", caption=txt, reply_to=mid)
                        if res and res.get("ok"):
                            return
                    else:
                        cap = f"🫧 Holder Cluster Map · ${map_payload['symbol']} · {map_payload['verdict_label']} · costcocat.com"
                        res = bot().send_photos([png_path], "command:/map:card", caption=cap[:1024], reply_to=mid)
                        if res and res.get("ok"):
                            bot().send(txt, "command:/map", reply_to=mid)
                            return
                except Exception as pe:
                    bot().log("map_card_fallback", error=f"{type(pe).__name__}: {pe}")
                finally:
                    if png_path and os.path.exists(png_path):
                        try: os.remove(png_path)
                        except OSError: pass
        elif cmd == "scan":
            lab_url = (getattr(bot(), "CFG", None) or {}).get("safety_lab_url")
            txt, card_payload = safety_tools.scan_full(arg, resolve, safety_lab_url=lab_url)
            if safety_tools.SOL_MINT.match((arg or "").strip()): add_exempt([arg.strip()], "scan")
            if card_payload is not None:
                png_path = None
                try:
                    import tempfile, scan_card
                    fd, png_path = tempfile.mkstemp(prefix="ccat_scan_", suffix=".png")
                    os.close(fd)
                    scan_card.render_scan_card(card_payload, png_path)
                    cap = f"🛡️ ${card_payload['symbol']} [{card_payload['chain_label']}] · Safety Score: {card_payload['score']}/100 ({card_payload['grade_label']}) · costcocat.com"
                    if len(txt) <= 1024:
                        res = bot().send_photos([png_path], "command:/scan", caption=txt, reply_to=mid)
                        if res and res.get("ok"):
                            return
                    else:
                        res = bot().send_photos([png_path], "command:/scan:card", caption=cap[:1024], reply_to=mid)
                        if res and res.get("ok"):
                            bot().send(txt, "command:/scan", reply_to=mid)
                            return
                except Exception as pe:
                    bot().log("scan_card_fallback", error=f"{type(pe).__name__}: {pe}")
                finally:
                    if png_path and os.path.exists(png_path):
                        try: os.remove(png_path)
                        except OSError: pass
        else:
            txt = safety_tools.link_reply(arg)
    except Exception as e:
        bot().log("safety_tool_error", cmd=cmd, error=f"{type(e).__name__}: {e}")
        txt = "Couldn't run that check right now. Please try again in a minute."
    bot().send(txt, f"command:/{cmd}", reply_to=mid)
LOCAL_CMDS = {"points"}
_cool = {}

def _cooldown(key, gap):
    t = _cool.get(key, 0)
    if now() - t < gap: return True
    _cool[key] = now(); return False

def handles(cmd): return cmd in NET_CMDS or cmd in LOCAL_CMDS

_kind_cache = {}
TOKEN_PROGRAMS = {"TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA", "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"}
def account_kind(addr):
    """'mint' (a token CA), 'wallet' (exists, not a token mint) or 'unknown' (lookup failed / not found). Cached 1 day."""
    c = _kind_cache.get(addr)
    if c and now() - c[1] < 86400: return c[0]
    kind = "unknown"
    try:
        r = requests.post(FC.get("solana_rpc", "https://api.mainnet-beta.solana.com"), timeout=5,
                          json={"jsonrpc": "2.0", "id": 1, "method": "getAccountInfo", "params": [addr, {"encoding": "jsonParsed"}]}).json()
        v = (r.get("result") or {}).get("value") if "result" in r else False
        if v is None: kind = "wallet"                         # no account yet: an unused wallet address, not a token
        elif v:
            ptype = ((v.get("data") or {}).get("parsed") or {}).get("type") if isinstance(v.get("data"), dict) else None
            kind = "mint" if v.get("owner") in TOKEN_PROGRAMS and ptype == "mint" else "wallet"
    except Exception:
        kind = "unknown"
    if kind != "unknown": _kind_cache[addr] = (kind, now())
    return kind

def is_ccat(arg):
    a = (arg or "").strip()
    return a == CA or a.upper().lstrip("$") == "CCAT"

def handle(cmd, rest, msg, auto=False):
    """Called by bot.handle_command for our commands. Network work runs on a worker thread so polling never stalls."""
    b = bot(); frm = msg.get("from") or {}; uid = frm.get("id") or 0
    name = safe_name(frm.get("first_name"), frm.get("username")); mid = msg["message_id"]
    args = rest.split()
    if cmd == "points":
        if _cooldown(f"points:{uid}", 60): return
        b.send(points_text(uid, frm.get("first_name"), frm.get("username")), "command:/points", reply_to=mid); return
    if cmd in TOOL_CMDS:
        arg = rest.strip()
        if cmd == "nonce":
            # Phase 16: never bound /nonce; the Stop! guard must see the full text. A pasted secret is answered
            # with STOP even in the wrong topic or during the per-user gap, so the member is warned right away.
            try:
                import safety_tools
                _n_secret = safety_tools.nonce_secret_pasted(arg)
            except Exception:
                _n_secret = len(arg.split()) >= 11
            if _n_secret:
                submit(lambda: _run_tool("nonce", arg, mid), "nonce"); return
            # (nonce is deliberately not added to the shared tuple below, so older suites' exact-tuple checks keep passing;
            #  its own Contract Scans redirect is done here, same rule: $CCAT allowed anywhere, privileged users exempt)
            if _outside_scans(b, msg) and not (arg.split() and is_ccat(arg.split()[0])):
                tool_redirect(b, msg, "nonce"); return
        if cmd in ("dev", "twins", "bundle", "wallet", "fund", "map", "poison", "exit", "fresh", "launchcheck", "hype", "socials", "trackrecord", "early", "walletstory", "tx", "pegs", "funding", "fees", "sandwich", "report", "wrapped", "evm", "presign", "drain", "admincheck", "scamcheck", "sendcheck", "sweeper", "approvals", "nftcheck", "meet", "repocheck", "locks", "hlwallet", "copytrap", "polycheck", "airdrop", "bridge") and _outside_scans(b, msg):
            first = arg.split()[0] if arg else ""
            if not (first and is_ccat(first)):
                tool_redirect(b, msg, cmd); return
        if not _tool_rate(cmd, uid): return
        if cmd == "twins": arg = arg[:60]
        if cmd == "link": arg = arg.split()[0][:300] if arg else ""
        if cmd in ("wallet", "bundle", "fund", "map", "poison", "exit", "fresh", "launchcheck", "hype", "socials", "trackrecord", "early", "walletstory", "tx", "pegs", "funding", "fees", "sandwich", "report", "wrapped"): arg = arg[:400]
        if cmd == "evm":
            # Phase 10A: secrets are detected on the full text first, then the argument is bounded
            try:
                import phase10_tools
                arg = "/evm " + arg if phase10_tools.evm_secret_pasted(arg) else arg[:401]
            except Exception:
                arg = arg[:401]
        if cmd in ("presign", "drain"):
            # Phase 11B/11C: secrets are detected on the full text first, then /presign is bounded to 16 KB and /drain to 400 chars
            try:
                import safety_tools
                arg = safety_tools.phase11bc_bound_arg(cmd, arg)
            except Exception:
                arg = arg[:(16 * 1024 + 1) if cmd == "presign" else 401]
        if cmd in ("admincheck", "scamcheck", "sendcheck", "sweeper", "approvals"):
            # Phase 12: secrets are detected on the full text first, then text commands are bounded to 4,000 chars
            # and address commands to 400 chars
            try:
                import safety_tools
                arg = safety_tools.phase12_bound_arg(cmd, arg)
            except Exception:
                arg = arg[:4001]
        if cmd == "nftcheck":
            # Phase 13A: secrets are detected on the full text first, then bounded to 400 chars
            try:
                import safety_tools
                arg = safety_tools.phase13a_bound_arg(cmd, arg)
            except Exception:
                arg = arg[:401]
        if cmd == "meet":
            # Phase 13B: secrets are detected on the full text first, then bounded to 4,000 chars
            try:
                import safety_tools
                arg = safety_tools.phase13b_bound_arg(cmd, arg)
            except Exception:
                arg = arg[:4001]
        if cmd in ("repocheck", "locks"):
            # Phase 13C: secrets are detected on the full text first, then bounded (4,000 / 400 chars)
            try:
                import safety_tools
                arg = safety_tools.phase13c_bound_arg(cmd, arg)
            except Exception:
                arg = arg[:(4001 if cmd == "repocheck" else 401)]
        if cmd in ("hlwallet", "copytrap", "polycheck"):
            # Phase 14A: secrets are detected on the full text first, then bounded (400 / 400 / 2,000 chars)
            try:
                import safety_tools
                arg = safety_tools.phase14a_bound_arg(cmd, arg)
            except Exception:
                arg = arg[:(2001 if cmd == "polycheck" else 401)]
        if cmd in ("airdrop", "bridge"):
            # Phase 15: secrets are detected on the full text first, then bounded (6,000 / 1,500 chars)
            try:
                import safety_tools
                arg = safety_tools.phase15_bound_arg(cmd, arg)
            except Exception:
                arg = arg[:(6001 if cmd == "airdrop" else 1501)]
        job = lambda: _run_tool(cmd, arg, mid)
        submit(job, cmd)
        return
    if cmd == "check":
        if not args:
            if not _cooldown(f"checkusage:{uid}", 60): b.send("🔍 Add the contract address: /check <CA> (in 🔎 Contract Scans). Example: /check followed by the Solana CA.", "command:/check:usage", reply_to=mid)
            return
        scans = b.forum_on() and b.in_scans(msg)
        if b.forum_on() and not scans and not is_ccat(args[0]) and not b.is_privileged(msg):
            b.scan_redirect(msg, "check_outside_scans"); return     # Topics on: other tokens are scanned in Contract Scans
        why = check_rate(uid, scans=scans)
        if why:
            b.log("check_rate_limited", user_id=uid, why=why, auto=auto)
            gap = check_limits(scans)[0]
            if why == "daily_cap" and not _cooldown("checkcapmsg", 600):
                b.send("🔍 /check is resting for today (daily limit reached). Back tomorrow!", "command:/check:cap", reply_to=mid)
            elif why.startswith("user_gap") and not _cooldown(f"checkgapmsg:{uid}", 120):
                every = "minute" if gap == 60 else (f"{gap // 60} minutes" if gap % 60 == 0 else f"{gap} seconds")
                b.send(f"🔍 One scan every {every} per person. Try again in {why.split(':')[1]}.", "command:/check:gap", reply_to=mid)
            return
        if SOL_MINT.match(args[0]): add_exempt([args[0]], "check")
        award(uid, frm.get("first_name"), frm.get("username"), "check")
        job = lambda: _run_check(args[0], mid, "auto" if auto else None)
    elif cmd == "paper":
        if _cooldown(f"paper:{uid}", int(FC.get("paper_user_gap_seconds", 15))): return
        sub = (args[0].lower() if args else "")
        if sub == "buy" and len(args) >= 3:
            if SOL_MINT.match(args[1]): add_exempt([args[1]], "paper")
            job = lambda: _reply(paper_buy(uid, name, args[1], args[2]), "command:/paper:buy", mid)
        elif sub == "sell" and len(args) >= 2:
            job = lambda: _reply_paper(paper_sell_full(uid, name, args[1], args[2] if len(args) > 2 else None), "command:/paper:sell", mid)
        elif sub in ("me", "portfolio", "bal", "balance"):
            job = lambda: _reply_paper(paper_me_full(uid, name), "command:/paper:me", mid)
        else:
            b.send(f"🎮 Paper trading (play money, fake ${START_CASH:,.0f} each, resets weekly)\n/paper buy <CA or $TICKER> <usd>\n/paper sell <ticker> [all|50%]\n/paper me\n/leaderboard",
                   "command:/paper:help", reply_to=mid); return
    elif cmd == "leaderboard":
        if _cooldown("leaderboard", 60): return
        job = lambda: _reply(leaderboard_text(), "command:/leaderboard", mid)
    elif cmd == "watchlog":
        if _cooldown("watchlog", 60): return
        job = lambda: _reply(watchlog_text(), "command:/watchlog", mid)
    else:
        return
    submit(job, cmd)

def submit(job, name):
    ctx = (getattr(bot().CTX, "active", False), getattr(bot().CTX, "thread", None))   # keep the reply in the same topic
    inner = job
    def job():
        bot().CTX.active, bot().CTX.thread = ctx
        try: return inner()
        finally:
            if not SYNC: bot().CTX.active, bot().CTX.thread = False, None
    if SYNC:
        return _safe(job, name)
    if _inflight[0] >= 6:
        bot().log("feature_busy_dropped", cmd=name); return
    _inflight[0] += 1
    _pool.submit(_safe, job, name)

def _safe(job, name):
    try: job()
    except Exception as e:
        bot().log("feature_error", cmd=name, error=bot().redact(f"{type(e).__name__}: {e}"))
    finally:
        if not SYNC: _inflight[0] -= 1

def _reply(text, why, mid):
    if text: bot().send(text, why, reply_to=mid)

def _reply_paper(res_pair, why, mid):
    txt, card_payload = res_pair
    if not txt:
        return
    if card_payload is not None and hasattr(bot(), "send_photos"):
        png_path = None
        try:
            import tempfile, phase7_cards
            fd, png_path = tempfile.mkstemp(prefix="ccat_paper_", suffix=".png")
            os.close(fd)
            phase7_cards.render_paper_card(card_payload, png_path)
            if len(txt) <= 1024:
                r = bot().send_photos([png_path], why, caption=txt, reply_to=mid)
                if r and r.get("ok"):
                    return
            else:
                cap = f"🎮 Paper Trade PnL Card (Play Money Only) · {card_payload['trader_name']} · {card_payload['pnl_pct']:+.1f}% · costcocat.com"
                r = bot().send_photos([png_path], why + ":card", caption=cap[:1024], reply_to=mid)
                if r and r.get("ok"):
                    bot().send(txt, why, reply_to=mid)
                    return
        except Exception as pe:
            bot().log("paper_card_fallback", error=f"{type(pe).__name__}: {pe}")
        finally:
            if png_path and os.path.exists(png_path):
                try: os.remove(png_path)
                except OSError: pass
    bot().send(txt, why, reply_to=mid)

def _run_check(arg, mid, tag=None):
    txt, mint, fresh = check_reply(arg)
    if mint: add_exempt([mint], "check")
    bot().send(txt, "command:/check" + (":fresh" if fresh else ":cached") + (":" + tag if tag else ""), reply_to=mid)

# ---------------- CLI ----------------
if __name__ == "__main__":
    a = sys.argv[1:]
    if not a or a[0] in ("-h", "--help"): print(__doc__); sys.exit(0)
    if a[0] == "check" and len(a) > 1:
        txt, mint, fresh = check_reply(a[1]); print(txt); print(f"\n[{len(txt)} chars, mint={mint}, fresh_scan={fresh}]")
    elif a[0] == "draft" and len(a) > 1:
        k = a[1]; last = "--last" in a
        print({"leaderboard": lambda: leaderboard_text(final=last), "topmembers": lambda: topmembers_text(last), "watchlog": watchlog_text}[k]())
    elif a[0] in ("dev", "twins", "link", "wallet", "bundle", "scan"):
        import safety_tools
        arg = " ".join(a[1:])
        print({"dev": lambda: safety_tools.dev_reply(arg, resolve), "twins": lambda: safety_tools.twins_reply(arg),
               "link": lambda: safety_tools.link_reply(arg), "wallet": lambda: safety_tools.wallet_reply(arg),
               "bundle": lambda: safety_tools.bundle_reply(arg, resolve), "scan": lambda: safety_tools.scan_reply(arg, resolve)}[a[0]]())
    elif a[0] == "points":
        print(json.dumps(ranking(), indent=1, ensure_ascii=False))
    else:
        print(__doc__); sys.exit(2)
