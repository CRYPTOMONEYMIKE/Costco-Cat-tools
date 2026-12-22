#!/usr/bin/env python3
"""Costco Cat Safety Lab (#6): one free web dashboard for the Costco Cat safety tools.

Serves the static web UI (static/) and cached, per-IP rate-limited JSON endpoints that
reuse the live Telegram engines in /workspace/telegram/safety_tools.py (read-only import):

  GET /api/health
  GET /api/dev?ca=<CA or $TICKER>        #1 Dev Detective (+ Token-2022 trap check)
  GET /api/twins?q=<CA or TICKER>        #2 Copycat Checker (official $CCAT always pinned)
  GET /api/link?url=<URL>                #3 Link & Phishing Check
  GET /api/wallet?addr=<PUBLIC KEY>      #4 Wallet Health Check (public address only)
  GET /api/bundle?ca=<CA or $TICKER>     #5 Launch Bundle X-Ray

Read-only. Never asks to connect a wallet or for a seed phrase. Free public APIs only
(no Helius, no Birdeye). Python standard library only.

Run:  python3 server.py --port 8787        (binds 127.0.0.1 by default)
"""
import argparse, hashlib, importlib.util, ipaddress, json, mimetypes, os, posixpath, re, sys, threading, time
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, parse_qs, unquote

HERE = os.path.dirname(os.path.abspath(__file__))
STATIC = os.path.join(HERE, "static")
DATA = os.path.join(HERE, "data")
ENGINE_PATH = os.environ.get("SAFETY_LAB_ENGINE", "/workspace/telegram/safety_tools.py")

def _load_engine(path):
    spec = importlib.util.spec_from_file_location("ccat_safety_tools", path)
    mod = importlib.util.module_from_spec(spec)
    sys.dont_write_bytecode = True
    spec.loader.exec_module(mod)
    return mod

ST = _load_engine(ENGINE_PATH)
# Keep the engine's own disk cache inside the Safety Lab folder so /workspace/telegram is never written.
os.makedirs(DATA, exist_ok=True)
ST.CACHE_PATH = os.path.join(DATA, "engine_cache.json")

CCAT_CA = "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH"
if getattr(ST, "CA", CCAT_CA) != CCAT_CA:
    sys.stderr.write("WARNING: engine CCAT CA differs from the pinned official CA\n")
TG_BOT = "https://t.me/CostcopussycatCCAT_bot"
VERSION = "phase4-1.0"

CACHE_TTL = int(os.environ.get("SAFETY_LAB_CACHE_TTL", "300"))          # 5 minutes
RATE_PER_MIN = int(os.environ.get("SAFETY_LAB_RATE", "20"))              # 20 requests / minute / IP
RATE_BURST = int(os.environ.get("SAFETY_LAB_BURST", str(RATE_PER_MIN)))
CACHE_MAX = 2000
TRUST_PROXY = os.environ.get("SAFETY_LAB_TRUST_PROXY", "0") == "1"
ALLOWED_ORIGINS = [o.strip() for o in os.environ.get(
    "SAFETY_LAB_ORIGINS", "https://www.costcocat.com,https://costcocat.com").split(",") if o.strip()]

# Banned-word filter (words are assembled from pieces so this file itself stays clean)
_BW = ["sc" + "am\\w*", "r" + "ug", "r" + "ugs", "r" + "ugged", "r" + "ugpull\\w*", "fr" + "aud\\w*",
       "paid " + "shill\\w*", "av" + "oid\\w*"]
BANNED = re.compile("(?i)\\b(" + "|".join(_BW) + ")\\b")
BANNED_SUB = [(re.compile("(?i)" + "r" + "ugpull\\w*"), "pulled liquidity"), (re.compile("(?i)\\b" + "sc" + "am\\w*"), "trick"),
              (re.compile("(?i)\\b" + "r" + "ug(s|ged)?\\b"), "pulled liquidity"), (re.compile("(?i)\\b" + "fr" + "aud\\w*"), "trick"),
              (re.compile("(?i)\\b" + "paid " + "shill\\w*"), "promoted post"), (re.compile("(?i)\\b" + "av" + "oid\\w*"), "steer clear of")]

def now(): return time.time()
def pt_time(t=None): return time.strftime("%-I:%M %p", time.localtime(t or now())) + " PT"

def scrub(x):
    """Recursively replace banned words in every string of a response."""
    if isinstance(x, str):
        # keep rugcheck.xyz links intact, scrub the rest of the text
        parts = re.split(r"(?i)((?:https?://)?(?:www\.)?rugcheck\.xyz/\S*)", x)
        for i in range(0, len(parts), 2):
            for rx, rep in BANNED_SUB:
                parts[i] = rx.sub(rep, parts[i])
        return "".join(parts)
    if isinstance(x, dict): return {k: scrub(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)): return [scrub(v) for v in x]
    if isinstance(x, set): return sorted(scrub(v) for v in x)
    return x

def clean_text(s, n=80):
    return ST.clean_label(s, n) if s else s

# ---------------- TTL cache ----------------
class TTLCache:
    def __init__(self, ttl=CACHE_TTL, maxsize=CACHE_MAX):
        self.ttl, self.maxsize = ttl, maxsize
        self.d = OrderedDict(); self.lock = threading.Lock()
        self.hits = 0; self.misses = 0
    def get(self, key):
        with self.lock:
            e = self.d.get(key)
            if e and now() - e[0] < self.ttl:
                self.d.move_to_end(key); self.hits += 1; return e[1]
            if e: del self.d[key]
            self.misses += 1; return None
    def put(self, key, val):
        with self.lock:
            self.d[key] = (now(), val); self.d.move_to_end(key)
            while len(self.d) > self.maxsize: self.d.popitem(last=False)
    def clear(self):
        with self.lock: self.d.clear()

CACHE = TTLCache()
_inflight = {}
_inflight_lock = threading.Lock()

# ---------------- per-IP token bucket ----------------
class RateLimiter:
    def __init__(self, per_min=RATE_PER_MIN, burst=RATE_BURST):
        self.rate = per_min / 60.0; self.burst = burst
        self.b = {}; self.lock = threading.Lock()
    def allow(self, ip):
        t = now()
        with self.lock:
            tokens, last = self.b.get(ip, (float(self.burst), t))
            tokens = min(self.burst, tokens + (t - last) * self.rate)
            if tokens >= 1:
                self.b[ip] = (tokens - 1, t); ok, retry = True, 0
            else:
                self.b[ip] = (tokens, t); ok, retry = False, max(1, int((1 - tokens) / self.rate + 0.999))
            if len(self.b) > 20000:
                self.b = {k: v for k, v in self.b.items() if t - v[1] < 600}
            return ok, retry

LIMITER = RateLimiter()

# ---------------- input validation ----------------
class BadInput(Exception):
    def __init__(self, msg, status=400):
        super().__init__(msg); self.msg = msg; self.status = status

CTRL = re.compile(r"[\x00-\x1f\x7f]")
TICKER_OK = re.compile(r"^\$?[A-Za-z0-9 ._\-]{1,32}$")

def _one(params, *names):
    for n in names:
        v = params.get(n)
        if v:
            return v[0]
    return ""

def clean_query(s, maxlen=120):
    s = unquote(s or "").strip()
    if looks_secret(s):
        raise BadInput("Stop! That looks like secret words. NEVER share a seed phrase or private key with anyone. These tools only need a public contract address, a link, or a PUBLIC wallet address.")
    if CTRL.search(s): raise BadInput("That input has characters that aren't allowed.")
    if len(s) > maxlen: raise BadInput(f"That input is too long (max {maxlen} characters).")
    return s

def looks_secret(s):
    return len(s.split()) >= 6 or bool(re.search(r"(?i)^(seed|private|secret)", s))

def resolve_ca(q, what="contract address"):
    if not q: raise BadInput(f"Add a {what} or $TICKER.")
    if looks_secret(q):
        raise BadInput("Stop! That looks like secret words. Never share a seed phrase or private key. These tools only need a public contract address.")
    if ST.SOL_MINT.match(q):
        if not ST.valid_pubkey(q):
            raise BadInput("That contract address isn't a valid Solana address (it should decode to 32 bytes).")
        return q, None
    if not TICKER_OK.match(q):
        raise BadInput("That doesn't look like a Solana contract address or a $TICKER.")
    mint, note = ST.resolve(q)
    if not mint:
        raise BadInput(f"Couldn't find a Solana token for {clean_text(q, 30)}. Try the full contract address.", 404)
    return mint, note

# ---------------- tool builders (plain-English summary first) ----------------
def _lines(text):
    return [l for l in (text or "").split("\n")]

def level_from_icon(icon):
    return {"🚩": "danger", "⚠️": "warn", "🟡": "caution", "✅": "ok", "❓": "unknown"}.get(icon, "unknown")

def build_dev(params):
    q = clean_query(_one(params, "ca", "q"))
    mint, note = resolve_ca(q)
    d = ST.dev_info(mint)
    icon, verdict = ST.dev_verdict(d)
    try:
        t = ST.trap_info(mint)
        tl = ST.trap_lines(t)
    except Exception:
        t, tl = None, ["🧪 Token traps: couldn't load this check right now."]
    details = ST.dev_lines(d, header=False)[2:]  # skip verdict + blank
    if note and mint != CCAT_CA: details.insert(0, "ℹ️ " + note)
    traps = []
    if t:
        traps = [{"level": lvl, "text": txt} for lvl, txt in t["traps"]]
    trap_level = "danger" if any(x["level"] == "high" for x in traps) else ("warn" if traps else "ok")
    links = [f"https://solscan.io/token/{mint}", f"https://rugcheck.xyz/tokens/{mint}"]
    if d.get("creator"): links.insert(0, f"https://solscan.io/account/{d['creator']}")
    return {
        "tool": "dev", "query": q, "mint": mint, "symbol": clean_text(d.get("symbol") or d.get("name") or "?"),
        "official_ccat": mint == CCAT_CA,
        "level": level_from_icon(icon), "icon": icon, "summary": verdict,
        "traps_level": trap_level, "traps_summary": tl[0] if tl else "", "traps": traps, "traps_lines": tl,
        "details": details,
        "data": {k: d.get(k) for k in ("creator", "earlier_listed", "earlier_dead", "creator_history_flag", "dev_mints",
                                        "dev_migrations", "creator_balance_pct", "launchpad", "total_launches_est")}
                | {"earlier_sample": d.get("earlier_sample") or [],
                   "token_type": ("Token-2022" if t and t.get("is2022") else "classic SPL") if t else None},
        "links": links,
        "telegram_command": f"/dev {mint}",
        "report_text": ST.dev_reply(mint),
    }

def build_twins(params):
    q = clean_query(_one(params, "q", "ca", "ticker"), 64)
    if not q: raise BadInput("Add a $TICKER, name or contract address.")
    if looks_secret(q): raise BadInput("Stop! That looks like secret words. Never share a seed phrase or private key.")
    if CTRL.search(q) or re.search(r"[<>]", q): raise BadInput("That input has characters that aren't allowed.")
    if ST.SOL_MINT.match(q) and not ST.valid_pubkey(q):
        raise BadInput("That contract address isn't a valid Solana address.")
    if not ST.SOL_MINT.match(q) and not TICKER_OK.match(q):
        raise BadInput("Use a $TICKER, a short name, or a full Solana contract address.")
    target_sym, target_name, by_ca, res = ST.gather_twins(q)
    if not res:
        raise BadInput("Couldn't find that token. Try the full contract address or a $TICKER.", 404)
    toks = dict(res["toks"]); ccat = bool(res["ccat"])
    off = None
    if ccat:
        off = toks.pop(CCAT_CA, None) or {"mint": CCAT_CA}
        if not off.get("created") or not off.get("liq"):
            jp = ST.jup_token(CCAT_CA) or {}
            off["created"] = off.get("created") or ST.parse_iso(jp.get("createdAt"))
            off["liq"] = off.get("liq") or ST.fnum(jp.get("liquidity"))
    others = sorted(toks.values(), key=lambda t: (t.get("created") is None, t.get("created") or 0))
    n = len(others)
    if ccat:
        icon = "👯"
        summary = (f"Only ONE coin is the real Costco Cat ($CCAT), and it's pinned at the top 📌. "
                   f"We found {n} other coin{'s' if n != 1 else ''} using the CCAT ticker or the Costco name. None of them is the real Costco Cat.")
        level = "warn" if n else "ok"
        if by_ca and by_ca != CCAT_CA:
            summary += " The address you checked is NOT the official Costco Cat, so it is an imposter token."
            level = "danger"
    else:
        if n <= 1:
            icon, level = "✅", "ok"; summary = f"Only {n} coin turned up with this ticker or name in our searches. Still, always match the full contract address."
        else:
            icon, level = "⚠️", "warn"; summary = f"{n} different coins use this ticker or name! Copycats are common, so always match the full contract address before buying."
    def row(t, official=False):
        flags = []
        if ccat and not official: flags.append("NOT official")
        if not official and (ST.fnum(t.get("liq"), 0) or 0) < 1000: flags.append("tiny liquidity")
        if not official and t.get("created") and now() - t["created"] < 86400: flags.append("under 1 day old")
        if by_ca and t["mint"] == by_ca and not official: flags.append("the CA you checked")
        return {"mint": t["mint"], "symbol": clean_text(t.get("symbol") or "?", 12), "name": clean_text(t.get("name") or "", 28),
                "created": ST.date_str(t.get("created")) if t.get("created") else None,
                "age": ST.age_str(t.get("created")), "liquidity_usd": ST.fnum(t.get("liq")),
                "liquidity": ST.usd(t.get("liq")), "flags": flags, "official": official,
                "checked": bool(by_ca and t["mint"] == by_ca)}
    rows = [row(t) for t in others[:25]]
    official_row = row(off, True) if off else None
    if official_row:
        official_row["symbol"], official_row["name"] = "CCAT", "Costco Cat"
    label = clean_text(target_sym or target_name or q, 16).lstrip("$")
    return {
        "tool": "twins", "query": q, "label": label, "ccat_query": ccat, "checked_ca": by_ca,
        "official_ccat_ca": CCAT_CA, "official": official_row,
        "level": level, "icon": icon, "summary": summary,
        "others_count": n, "others": rows, "more": max(0, n - len(rows)),
        "sources": sorted(res.get("sources") or []),
        "details": _lines(ST.twins_reply(q)),
        "links": [f"https://solscan.io/token/{CCAT_CA}"] if ccat else ([f"https://solscan.io/token/{by_ca}"] if by_ca else []),
        "telegram_command": f"/twins {q}",
        "report_text": ST.twins_reply(q),
    }

def build_link(params):
    raw = clean_query(_one(params, "url", "q"), 500)
    if not raw: raise BadInput("Add a website link, for example costcocat.com.")
    raw = raw.split()[0] if raw.split() else raw
    scheme = re.match(r"(?i)^([a-z][a-z0-9+.-]*):", raw)
    if scheme and scheme.group(1).lower() not in ("http", "https"):
        raise BadInput("Only normal website links (http or https) can be checked.")
    c = ST.link_checks(raw)
    if not c or c.get("bad"):
        raise BadInput("That doesn't look like a website link. Example: costcocat.com")
    target = c["input"] if "://" in c["input"] else "https://" + c["input"]
    gp = ST.goplus_phishing(target)
    gp_hit = bool(gp) and str(gp.get("phishing_site", 0)) == "1"
    gp_bad = [x for x in ((gp or {}).get("website_contract_security") or []) if x]
    danger = gp_hit or (bool(c["flags"]) and not c["official"]) or (c["official"] and c["userinfo"])
    if danger:
        icon, level = "🚩", "danger"
        summary = "DANGER: this looks like a fake or phishing site. Do NOT connect your wallet and NEVER type your seed phrase."
    elif c["warn"] or gp_bad:
        icon, level = "⚠️", "warn"
        summary = "Be careful: this link has warning signs. Don't connect your wallet unless you are 100% sure it's real."
    elif c["official"]:
        icon, level = "✅", "ok"
        summary = f"This is the real {c['official']} website ({c.get('base')}), and no phishing warnings came up."
    elif gp is None:
        icon, level = "🟡", "caution"
        summary = "No lookalike tricks found in the address, but the phishing database didn't answer. Stay careful."
    else:
        icon, level = "🟡", "caution"
        summary = "No phishing or lookalike tricks found. Still, only connect your wallet on sites you know and typed yourself."
    details = []
    if c.get("official"): details.append(f"Domain {c.get('base')} is the official {c['official']} site.")
    details += ["🚩 " + x for x in c["flags"]] + ["⚠️ " + x for x in c["warn"]] + ["ℹ️ " + x for x in c["notes"]]
    details.append("GoPlus phishing database: " + ("no answer right now" if gp is None else ("🚩 LISTED AS PHISHING" if gp_hit else "not listed as phishing")))
    if gp_bad: details.append(f"GoPlus: the site interacts with {len(gp_bad)} risky contract(s)")
    details.append("Rules: real teams never DM you links. Type costcocat.com yourself. Never share your seed phrase.")
    shown = ST.defang(c["input"][:120]) if (danger or c["warn"] or gp_bad) else c["input"][:120]
    return {
        "tool": "link", "query": raw, "shown": shown, "host": c.get("host"), "base_domain": c.get("base"),
        "official": c.get("official"), "https": c.get("scheme") == "https",
        "level": level, "icon": icon, "summary": summary, "details": details,
        "flags": c["flags"], "warnings": c["warn"], "notes": c["notes"],
        "phishing_db": None if gp is None else ("listed" if gp_hit else "not listed"),
        "links": [], "telegram_command": "/link " + raw,
        "report_text": ST.link_reply(raw),
    }

def build_wallet(params):
    a = clean_query(_one(params, "addr", "address", "q"), 300)
    if not a: raise BadInput("Add a PUBLIC Solana wallet address. Never a seed phrase.")
    if looks_secret(a):
        raise BadInput("Stop! That looks like secret words. NEVER share a seed phrase or private key with anyone. This check only needs your PUBLIC address. If you typed a seed phrase anywhere online, move your funds to a new wallet.")
    a = a.split()[0]
    if not ST.valid_pubkey(a):
        raise BadInput("That doesn't look like a valid Solana address. A Solana address is 32 to 44 letters and numbers (no spaces, no 0, O, I or l). Only use a PUBLIC address, never a seed phrase.")
    try:
        w = ST.wallet_info(a)
    except Exception:
        raise BadInput("Couldn't read that wallet right now (public Solana data didn't answer). Please try again in a minute.", 503)
    kind = w.get("kind")
    if kind == "mint": raise BadInput(f"{a} is a token contract (CA), not a wallet. Use Dev Detective or Bundle X-Ray for a coin.", 422)
    if kind == "token_account": raise BadInput(f"{a} is a token account, not a wallet address. Use the PUBLIC wallet address you copy from Phantom or Solflare with Receive.", 422)
    if kind == "program": raise BadInput(f"{a} is a program account, not a wallet. Use a PUBLIC wallet address.", 422)
    if not w["balance_ok"] and not w["spl_ok"] and not w["t22_ok"]:
        raise BadInput("Couldn't read that wallet right now (public Solana data is busy or rate limited). Please try again in a minute.", 503)
    summ = []
    if w["balance_ok"]: summ.append(f"This wallet holds {ST.sol(w['lamports'])} SOL.")
    if w["empty_count"]:
        summ.append(f"It has {w['empty_count']} empty token account{'s' if w['empty_count'] != 1 else ''} holding about {ST.sol(w['empty_lamports'])} SOL of locked rent. That SOL comes back to you if the empty accounts are closed safely.")
    elif w["spl_ok"] and w["t22_ok"]:
        summ.append("No empty token accounts, so no SOL is stuck in locked rent.")
    nd = len(w["delegates"])
    if nd:
        summ.append(f"{nd} token approval{'s' if nd != 1 else ''} (delegate{'s' if nd != 1 else ''}) {'are' if nd != 1 else 'is'} still active. That means another address is allowed to move those tokens. If you don't know who it is, revoke it in your wallet app.")
    else:
        summ.append("No active token approvals (delegates) found. Good.")
    ns, ndust = len(w["spam"]), len(w["dust"])
    if ns or ndust:
        summ.append(f"{ns} token{'s look' if ns != 1 else ' looks'} like spam or junk, and {ndust} {'are' if ndust != 1 else 'is'} tiny dust leftover{'s' if ndust != 1 else ''}. Don't open links or scan codes inside spam tokens.")
    icon = "⚠️" if nd else ("🟡" if (ns or w["empty_count"]) else "✅")
    text = ST.wallet_reply(a)
    lines = _lines(text)
    try:
        i = lines.index("Details:")
        details = lines[i + 1:]
    except ValueError:
        details = lines
    return {
        "tool": "wallet", "query": a, "level": level_from_icon(icon), "icon": icon, "summary": " ".join(summ),
        "safety_warning": ST.RECLAIM_WARNING, "details": details,
        "data": {"sol": ST.sol(w["lamports"]) if w["balance_ok"] else None, "lamports": w.get("lamports"),
                 "spl_accounts": w.get("spl_count"), "token2022_accounts": w.get("t22_count"),
                 "empty_accounts": w.get("empty_count"), "empty_rent_sol": ST.sol(w.get("empty_lamports")),
                 "empty_other_closer": w.get("empty_other_closer"),
                 "delegates": [{"mint": r["mint"], "delegate": r["delegate"], "amount": r["delegated_ui"]} for r in w["delegates"][:10]],
                 "spam_count": ns, "spam": [{"mint": r["mint"], "label": r.get("label"), "why": r.get("why")} for r in w["spam"][:10]],
                 "dust_count": ndust, "held": w.get("held"), "partial": not (w["spl_ok"] and w["t22_ok"])},
        "links": [f"https://solscan.io/account/{a}"],
        "telegram_command": f"/wallet {a}", "report_text": text,
    }

def build_bundle(params):
    q = clean_query(_one(params, "ca", "q"))
    mint, note = resolve_ca(q)
    d = ST.bundle_info(mint)
    icon, verdict = ST.bundle_verdict(d)
    text = ST.bundle_reply(mint)
    lines = _lines(text)
    details = []
    if note and mint != CCAT_CA: details.append("ℹ️ " + note)
    if d.get("launch_checked"):
        details.append(f"First-blocks window: launch slot + next {ST.LAUNCH_WINDOW_SLOTS} slots · transactions in window: {d.get('window_txs')} · read: {d.get('early_tx_read')}")
        for b in (d.get("early_buyers") or [])[:10]:
            details.append(f"Early wallet {ST.short(b['owner'], 5)}{' (creator)' if b.get('is_creator') else ''}: took {ST._fp(b.get('got_pct'))} at slot +{b.get('slot_offset')}"
                           + (f" · holds {ST._fp(b.get('now_pct'))} now" if b.get("now_pct") is not None else " · now: ?"))
    else:
        why = d.get("walk_error") or ("launch is older than the public history we can replay" if d.get("walk_sigs") else "no launch history loaded")
        details.append(f"Launch replay: not available ({why}). Using the holder + insider picture instead.")
    if d.get("top10_pct") is not None: details.append(f"Top 10 wallets (not counting pools): about {ST._fp(d['top10_pct'])} of supply")
    if d.get("creator_pct") is not None: details.append(f"Creator wallet holds now: {ST._fp(d['creator_pct'])} of supply")
    if d.get("rc_ok"):
        details.append(f"Linked insider groups (RugCheck): {d.get('insider_networks')} groups, {d.get('insider_wallets')} wallets"
                       + (f" · they hold about {ST._fp(d.get('insider_now_pct'))} now" if d.get("insider_networks") else ""))
    if d.get("holders"): details.append(f"Holders: {int(d['holders']):,}")
    if d.get("launchpad"): details.append("Launchpad: " + clean_text(d["launchpad"], 20))
    if mint == CCAT_CA: details.append("This is the official Costco Cat ($CCAT) CA.")
    early = []
    for b in (d.get("early_buyers") or [])[:10]:
        early.append({"owner": b["owner"], "got_pct": b.get("got_pct"), "now_pct": b.get("now_pct"),
                      "slot_offset": b.get("slot_offset"), "is_creator": b.get("is_creator")})
    return {
        "tool": "bundle", "query": q, "mint": mint, "symbol": clean_text(d.get("symbol") or "?", 16),
        "official_ccat": mint == CCAT_CA,
        "level": level_from_icon(icon), "icon": icon, "summary": verdict,
        "launch_replayed": bool(d.get("launch_checked")), "details": details, "early_buyers": early,
        "data": {k: d.get(k) for k in ("early_count", "early_pct", "early_now_pct", "top10_pct", "creator_pct",
                                        "insider_networks", "insider_wallets", "insider_now_pct", "holders", "elapsed")},
        "links": [f"https://solscan.io/token/{mint}", f"https://rugcheck.xyz/tokens/{mint}", f"https://bubblemaps.io/sol/token/{mint}"],
        "telegram_command": f"/bundle {mint}", "report_text": text,
        "_engine_lines": len(lines),
    }

TOOLS = {"dev": build_dev, "twins": build_twins, "link": build_link, "wallet": build_wallet, "bundle": build_bundle}
CACHEABLE_OK = True

def run_tool(tool, params):
    key = tool + "|" + json.dumps({k: v[0] if v else "" for k, v in sorted(params.items()) if k in ("ca", "q", "url", "addr", "address", "ticker")}, sort_keys=True)
    hit = CACHE.get(key)
    if hit is not None:
        return hit, True
    # collapse simultaneous identical requests into one upstream call
    with _inflight_lock:
        ev = _inflight.get(key)
        owner = ev is None
        if owner:
            ev = threading.Event(); _inflight[key] = ev
    if not owner:
        ev.wait(60)
        hit = CACHE.get(key)
        if hit is not None: return hit, True
    try:
        res = TOOLS[tool](params)
        res.pop("_engine_lines", None)
        res = scrub(res)
        res["ok"] = True
        res["disclaimer"] = "Public on-chain data, not a guarantee or advice. NFA, DYOR. Read-only: never connect a wallet. Not affiliated with Costco Wholesale."
        CACHE.put(key, (res, now()))
        return (res, now()), False
    finally:
        if owner:
            with _inflight_lock: _inflight.pop(key, None)
            ev.set()

# ---------------- HTTP ----------------
SEC_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors https://*.costcocat.com https://costcocat.com https://*.wixsite.com https://*.filesusr.com 'self'; base-uri 'none'; form-action 'self'",
}

class Handler(BaseHTTPRequestHandler):
    server_version = "CostcoCatSafetyLab/" + VERSION
    sys_version = ""

    def log_message(self, fmt, *args):
        if os.environ.get("SAFETY_LAB_QUIET") != "1":
            sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def client_ip(self):
        ip = self.client_address[0]
        if TRUST_PROXY:
            xff = self.headers.get("X-Forwarded-For")
            if xff:
                cand = xff.split(",")[0].strip()
                try:
                    ipaddress.ip_address(cand); ip = cand
                except ValueError:
                    pass
        return ip

    def cors(self):
        origin = self.headers.get("Origin")
        if origin and (origin in ALLOWED_ORIGINS or "*" in ALLOWED_ORIGINS):
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
        elif not origin:
            self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, HEAD, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Max-Age", "600")

    def send_json(self, obj, status=200, extra=None, head=False):
        body = json.dumps(scrub(obj), ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.cors()
        for k, v in SEC_HEADERS.items(): self.send_header(k, v)
        for k, v in (extra or {}).items(): self.send_header(k, str(v))
        self.end_headers()
        if not head: self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(204); self.cors()
        self.send_header("Content-Length", "0"); self.end_headers()

    def do_HEAD(self): self.route(head=True)
    def do_GET(self): self.route(head=False)

    def _deny_write(self):
        self.send_json({"ok": False, "error": "Read-only service. Only GET is supported."}, 405, {"Allow": "GET, HEAD, OPTIONS"})
    do_POST = do_PUT = do_DELETE = do_PATCH = _deny_write

    def route(self, head=False):
        try:
            sp = urlsplit(self.path)
            path = sp.path
            if path.startswith("/api/"):
                return self.api(path, parse_qs(sp.query, keep_blank_values=True), head)
            if path in ("/", "/index.html", "/safety-lab", "/safety-lab/", "/tools", "/tools/"):
                return self.static("index.html", head)
            if path.startswith("/static/"):
                return self.static(path[len("/static/"):], head)
            return self.static(path.lstrip("/"), head)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:
            try:
                self.send_json({"ok": False, "error": "Something went wrong on our side. Please try again in a minute.", "type": type(e).__name__}, 500)
            except Exception:
                pass

    def api(self, path, params, head):
        name = path[len("/api/"):].strip("/")
        if name == "health":
            return self.send_json({"ok": True, "service": "Costco Cat Safety Lab", "version": VERSION,
                                   "endpoints": ["/api/health", "/api/dev?ca=", "/api/twins?q=", "/api/link?url=", "/api/wallet?addr=", "/api/bundle?ca="],
                                   "cache_ttl_s": CACHE.ttl, "rate_limit_per_min": RATE_PER_MIN,
                                   "cache": {"hits": CACHE.hits, "misses": CACHE.misses, "entries": len(CACHE.d)},
                                   "official_ccat_ca": CCAT_CA, "read_only": True, "wallet_connect": False,
                                   "time_pt": pt_time()}, 200, head=head)
        if name not in TOOLS:
            return self.send_json({"ok": False, "error": "Unknown API endpoint."}, 404, head=head)
        ok, retry = LIMITER.allow(self.client_ip())
        if not ok:
            return self.send_json({"ok": False, "error": f"Too many checks from your connection. Please wait {retry} seconds and try again.",
                                   "retry_after_s": retry}, 429, {"Retry-After": retry,
                                   "X-RateLimit-Limit": RATE_PER_MIN}, head=head)
        try:
            (res, at), cached = run_tool(name, params)
        except BadInput as b:
            return self.send_json({"ok": False, "tool": name, "error": b.msg}, b.status, head=head)
        except Exception as e:
            return self.send_json({"ok": False, "tool": name, "error": "Couldn't load this check right now (a free public data source didn't answer). Please try again in a minute.",
                                   "type": type(e).__name__}, 502, head=head)
        out = dict(res); out["cached"] = cached; out["checked_at_pt"] = pt_time(at)
        out["cache_age_s"] = int(now() - at)
        return self.send_json(out, 200, {"X-Cache": "HIT" if cached else "MISS", "X-RateLimit-Limit": RATE_PER_MIN}, head=head)

    def static(self, rel, head):
        rel = posixpath.normpath("/" + unquote(rel)).lstrip("/")
        if not rel or rel.startswith("..") or "/.." in rel:
            return self.send_json({"ok": False, "error": "Not found."}, 404, head=head)
        full = os.path.join(STATIC, rel)
        if not os.path.isfile(full) or not os.path.realpath(full).startswith(os.path.realpath(STATIC) + os.sep):
            return self.send_json({"ok": False, "error": "Not found."}, 404, head=head)
        ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
            ctype += "; charset=utf-8"
        with open(full, "rb") as f: body = f.read()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        for k, v in SEC_HEADERS.items(): self.send_header(k, v)
        self.end_headers()
        if not head: self.wfile.write(body)

def make_server(host="127.0.0.1", port=8787):
    ThreadingHTTPServer.daemon_threads = True
    return ThreadingHTTPServer((host, port), Handler)

def main():
    ap = argparse.ArgumentParser(description="Costco Cat Safety Lab web server")
    ap.add_argument("--host", default=os.environ.get("HOST", "127.0.0.1"))
    ap.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8787")))
    a = ap.parse_args()
    srv = make_server(a.host, a.port)
    print(f"Costco Cat Safety Lab on http://{a.host}:{a.port}/  (Ctrl+C to stop)", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()

if __name__ == "__main__":
    main()
