#!/usr/bin/env python3
"""Costco Cat Watch Bot v2 (#7, Phase 3 + Phase 5 upgrades, Dec 19 2026): private DM token & wallet watch alerts.

  /watch <CA> [label] [liq=20%] [price=25%]  add a Solana token to YOUR personal watch list (max 8 per person)
  /watchset <CA or #> [liq=20] [price=25]    update custom alert thresholds (10-90%) for a watched token
  /unwatch <CA or #>                         remove a watched token (or "/unwatch all")
  /watchwallet <wallet> [label]              watch a Solana dev/holder wallet for big transfers/sells (max 4)
  /unwatchwallet <wallet or #>               stop watching a wallet (or "/unwatchwallet all")
  /watchdigest on|off                        toggle 9:00 AM PT daily DM watch summary
  /watchlist                                 your watched tokens & wallets with live status
  /scan <CA>                                 full 0-100 Safety Report (works in DMs and any group topic)

Private-chat commands are answered in the DM. In the public group the watch is still saved for that
person and the bot replies with one short line saying alerts arrive by private DM; the reply
auto-deletes so the group stays quiet.

Background loop (daemon thread inside bot.py): every 4 minutes, only while at least one active token
or wallet watch exists, checks each distinct watched token (DexScreener batch, GeckoTerminal fallback,
RugCheck report) and watched wallet (public Solana RPC) and DMs the owner with inline tap buttons
(Unwatch, Run /check, Run /bundle).

Red Flags auto-feed: when a severe liquidity drop (>=50%) or a newly enabled/changed mint or freeze
authority is detected on a watched token, a structured JSONL receipt is appended to
red_flags_watch_queue.jsonl (deduped per CA per 24h) for human/routine review. Never auto-posts to X
or the public group.

Free public APIs only. Never posts to the group by itself.

CLI (read-only, never sends):
  python3 watch_bot.py snapshot <CA>
  python3 watch_bot.py wallet <ADDR>
  python3 watch_bot.py stats
  python3 watch_bot.py once --dry      run one watcher cycle, print would-be DMs
"""
import inspect, json, os, re, sys, time, sqlite3, threading, unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(HERE, "watch_bot.sqlite")
RED_FLAGS_QUEUE_PATH = os.path.join(HERE, "red_flags_watch_queue.jsonl")
SOLANA_RPC = "https://api.mainnet-beta.solana.com"
TOKEN_PROGRAM = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
TOKEN_2022_PROGRAM = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"
OFFICIAL_CCAT_CA = "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH"
from concurrent.futures import ThreadPoolExecutor
_cb_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="wb_cb")
_off_sem = threading.BoundedSemaphore(12)   # full audit Jan 1 2027: at most 12 queued + running offloaded jobs


_off_user = {}   # FULLAUDIT_R6: uid -> offloaded jobs queued or running
_off_user_lock = threading.Lock()


def _offload(b, fn, on_busy=None, uid=None):
    """Run slow network work off the Telegram polling thread. Inline for tests / dry runs (b is not the live bot).
    Bounded: when 12 jobs are already queued or running, on_busy() is called and the job is dropped."""
    if getattr(b, "DRY_RUN", False) or getattr(b, "__name__", None) != "__main__":
        fn()
        return True
    if uid is not None:
        with _off_user_lock:
            if _off_user.get(uid, 0) >= 2:
                busy_user = True
            else:
                busy_user = False
                _off_user[uid] = _off_user.get(uid, 0) + 1
        if busy_user:
            if on_busy is not None:
                try:
                    on_busy()
                except Exception:  # noqa: BLE001
                    pass
            return False

    def _user_done():
        if uid is not None:
            with _off_user_lock:
                n = _off_user.get(uid, 1) - 1
                if n <= 0:
                    _off_user.pop(uid, None)
                else:
                    _off_user[uid] = n
    if not _off_sem.acquire(blocking=False):
        _user_done()
        if on_busy is not None:
            try:
                on_busy()
            except Exception:  # noqa: BLE001
                pass
        return False

    def _job():
        try:
            fn()
        except Exception as e:  # noqa: BLE001
            try:
                b.log("watch_offload_error", error=b.redact(f"{type(e).__name__}: {e}"))
            except Exception:  # noqa: BLE001
                pass
        finally:
            _off_sem.release()
            _user_done()
    try:
        _cb_pool.submit(_job)
    except Exception:  # noqa: BLE001
        _off_sem.release()
        _user_done()
        raise
    return True
_HTTP = None
def _sess():
    global _HTTP
    if _HTTP is None:
        import requests
        _HTTP = requests.Session()
        _HTTP.headers.update({"User-Agent": "CostcoCatWatchBot/2.0"})
    return _HTTP

MAX_PER_USER = 8
MAX_WALLETS_PER_USER = 4
CHECK_EVERY = 240            # seconds between watcher cycles
IDLE_POLL = 60               # seconds between "is anything watched?" checks while empty
LIQ_DROP = 0.30
PRICE_SWING = 0.35
MIN_THRESHOLD_PCT = 10.0
MAX_THRESHOLD_PCT = 90.0
RED_FLAG_LIQ_DROP = 0.50
RED_FLAG_DEDUP_SECONDS = 24 * 3600
ALERT_COOLDOWN = 6 * 3600
WALLET_ALERT_COOLDOWN = 3600
MAX_FAILS_BEFORE_PAUSE = 3   # DM failures (e.g. user never opened the bot) -> pause that user's alerts
DIGEST_HOUR_PT = 9           # 9:00 AM PT (box local time)

SOL_MINT = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")
CMDS = {"watch", "unwatch", "watchlist", "watchwallet", "unwatchwallet", "watchset", "watchdigest"}
FOOTER = "⚠️ NFA. Automated alert from free public data. Always verify on-chain before acting."
BOT_NAME = "@CostcopussycatCCAT_bot"

try:
    import redflags as RF
    BANNED = RF.BANNED_WORDS
except Exception:                                   # pragma: no cover
    BANNED = re.compile(r"(?i)\b(scam\w*|rug|rugs|rugged|rugpull\w*|fraud\w*|paid shill\w*|avoid\w*)\b")
# Phase 12: "/scamcheck" is a command name, not an accusation, so it alone does not trip the banned-word filter.
BANNED = re.compile(BANNED.pattern.replace("scam\\w*", "(?!scamcheck\\b)scam\\w*"), BANNED.flags)

_lock = threading.RLock()
_started = [False]

def now(): return time.time()
def pt_time(t=None): return time.strftime("%b %-d, %-I:%M %p", time.localtime(t)) + " PT"
def pt_date(t=None): return time.strftime("%Y-%m-%d", time.localtime(t))

def clean(s, n=24):
    """User labels and token names are untrusted: strip links/mentions/banned words, trim."""
    s = unicodedata.normalize("NFKC", str(s or ""))
    s = re.sub(r"[\r\n\t<>&]+", " ", s).strip()
    if not s: return ""
    if BANNED.search(s) or re.search(r"(?i)(https?:|www\.|t\.me|@|\.\w{2,}/)", s): return "(hidden)"
    return s[:n]

def safe_text(text):
    chk = re.sub(r"(?i)rugcheck\.xyz/tokens/\w+", "", text).replace("RugCheck", "")
    if BANNED.search(chk):
        return "📬 Watch Bot: something changed on a token or wallet you watch. Check it on-chain.\n\n" + FOOTER
    return text

def usd(x):
    if x is None: return "n/a"
    x = float(x)
    if x >= 1e9: return f"${x/1e9:.2f}B"
    if x >= 1e6: return f"${x/1e6:.2f}M"
    if x >= 1e3: return f"${x/1e3:.1f}K"
    return f"${x:,.2f}" if x >= 1 else f"${x:.4f}"

def price_fmt(p):
    if p is None: return "n/a"
    p = float(p)
    if p >= 1: return f"${p:,.4f}"
    s = f"{p:.12f}".rstrip("0")
    return "$" + s

def sol_fmt(s):
    if s is None: return "n/a"
    return f"{float(s):,.4f} SOL"

def short(a): return f"{a[:4]}…{a[-4:]}"

# ---------------- database ----------------
SCHEMA = """
CREATE TABLE IF NOT EXISTS watches (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL,
  mint TEXT NOT NULL,
  label TEXT,
  symbol TEXT,
  added_at REAL NOT NULL,
  base_price REAL, base_liq REAL,
  last_price REAL, last_liq REAL,
  last_mint_auth TEXT, last_freeze_auth TEXT, auth_known INTEGER DEFAULT 0,
  last_risks TEXT,
  last_checked REAL, last_status TEXT,
  liq_drop_pct REAL, price_swing_pct REAL,
  UNIQUE(user_id, mint)
);
CREATE TABLE IF NOT EXISTS alerts (
  watch_id INTEGER NOT NULL, kind TEXT NOT NULL, sent_at REAL NOT NULL,
  PRIMARY KEY (watch_id, kind)
);
CREATE TABLE IF NOT EXISTS wallet_watches (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL,
  wallet TEXT NOT NULL,
  label TEXT,
  added_at REAL NOT NULL,
  last_sig TEXT,
  last_sol REAL,
  last_tokens TEXT,
  last_checked REAL,
  last_status TEXT,
  UNIQUE(user_id, wallet)
);
CREATE TABLE IF NOT EXISTS wallet_alerts (
  watch_id INTEGER NOT NULL, kind TEXT NOT NULL, sent_at REAL NOT NULL,
  PRIMARY KEY (watch_id, kind)
);
CREATE TABLE IF NOT EXISTS users (
  user_id INTEGER PRIMARY KEY,
  dm_ok INTEGER DEFAULT 0,
  dm_fails INTEGER DEFAULT 0,
  paused INTEGER DEFAULT 0,
  digest_on INTEGER DEFAULT 0,
  last_digest_date TEXT
);
CREATE TABLE IF NOT EXISTS red_flag_queue_log (
  mint TEXT PRIMARY KEY,
  queued_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT);
"""

def _migrate(con):
    wcols = {r[1] for r in con.execute("PRAGMA table_info(watches)")}
    if "liq_drop_pct" not in wcols:
        con.execute("ALTER TABLE watches ADD COLUMN liq_drop_pct REAL")
    if "price_swing_pct" not in wcols:
        con.execute("ALTER TABLE watches ADD COLUMN price_swing_pct REAL")
    ucols = {r[1] for r in con.execute("PRAGMA table_info(users)")}
    if "digest_on" not in ucols:
        con.execute("ALTER TABLE users ADD COLUMN digest_on INTEGER DEFAULT 0")
    if "last_digest_date" not in ucols:
        con.execute("ALTER TABLE users ADD COLUMN last_digest_date TEXT")

def db():
    # Make sure the folder exists (fresh checkout / extracted release zip has no watch_bot.sqlite yet).
    d = os.path.dirname(DB_PATH)
    if d:
        os.makedirs(d, exist_ok=True)
    con = sqlite3.connect(DB_PATH, timeout=15)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    _migrate(con)
    return con

def list_watches(uid):
    with db() as con:
        return [dict(r) for r in con.execute("SELECT * FROM watches WHERE user_id=? ORDER BY id", (int(uid),))]

def list_wallet_watches(uid):
    with db() as con:
        return [dict(r) for r in con.execute("SELECT * FROM wallet_watches WHERE user_id=? ORDER BY id", (int(uid),))]

def active_mints():
    with db() as con:
        return [r[0] for r in con.execute(
            "SELECT DISTINCT w.mint FROM watches w LEFT JOIN users u ON u.user_id=w.user_id WHERE COALESCE(u.paused,0)=0")]

def active_wallets():
    with db() as con:
        return [r[0] for r in con.execute(
            "SELECT DISTINCT w.wallet FROM wallet_watches w LEFT JOIN users u ON u.user_id=w.user_id WHERE COALESCE(u.paused,0)=0")]

def user_row(uid):
    with db() as con:
        r = con.execute("SELECT * FROM users WHERE user_id=?", (int(uid),)).fetchone()
        if r:
            return dict(r)
        return {"user_id": int(uid), "dm_ok": 0, "dm_fails": 0, "paused": 0, "digest_on": 0, "last_digest_date": None}

def mark_dm(uid, ok):
    with _lock, db() as con:
        con.execute("INSERT OR IGNORE INTO users(user_id) VALUES (?)", (int(uid),))
        if ok:
            con.execute("UPDATE users SET dm_ok=1, dm_fails=0, paused=0 WHERE user_id=?", (int(uid),))
        else:
            con.execute("UPDATE users SET dm_fails=dm_fails+1 WHERE user_id=?", (int(uid),))
            con.execute("UPDATE users SET paused=1 WHERE user_id=? AND dm_fails>=?", (int(uid), MAX_FAILS_BEFORE_PAUSE))

# ---------------- threshold parsing ----------------
THRESH_RE = re.compile(r"(?i)^(liq|price)=([0-9]+(?:\.[0-9]+)?)%?$")

def parse_thresholds(raw_text):
    """Parse optional liq=20% and price=25% flags out of a command tail.
    Returns (liq_pct, price_pct, label_text, error_message)."""
    liq_pct, price_pct = None, None
    label_parts = []
    for tok in (raw_text or "").split():
        m = THRESH_RE.match(tok)
        if m:
            key, val = m.group(1).lower(), float(m.group(2))
            if val < MIN_THRESHOLD_PCT or val > MAX_THRESHOLD_PCT:
                return None, None, "", (
                    f"📬 Custom thresholds must be between {int(MIN_THRESHOLD_PCT)}% and {int(MAX_THRESHOLD_PCT)}%. "
                    "Example: liq=20% price=25%"
                )
            if key == "liq":
                liq_pct = round(val, 1)
            else:
                price_pct = round(val, 1)
        else:
            label_parts.append(tok)
    return liq_pct, price_pct, clean(" ".join(label_parts), 30), None

# ---------------- data sources (free public APIs) ----------------
def _f(x):
    try:
        v = float(x)
        return v if v == v else None
    except Exception:
        return None

def fetch_market(mints):
    """{mint: {price, liq, symbol, source, found}} for distinct mints. DexScreener batch (30 per call),
    GeckoTerminal fallback for tokens DexScreener has no pair for (e.g. launchpad bonding curves)."""
    import requests
    out = {}
    mints = list(dict.fromkeys(mints))
    for i in range(0, len(mints), 30):
        chunk = mints[i:i + 30]
        pairs = None
        try:
            r = requests.get("https://api.dexscreener.com/tokens/v1/solana/" + ",".join(chunk), timeout=12,
                             headers={"User-Agent": "CostcoCatBot/watch"})
            if r.status_code == 200: pairs = r.json()
        except Exception:
            pairs = None
        if not isinstance(pairs, list):
            for m in chunk: out[m] = {"error": True}
            continue
        for p in pairs:
            if p.get("chainId") != "solana": continue
            m = (p.get("baseToken") or {}).get("address")
            if m not in chunk: continue
            liq = _f((p.get("liquidity") or {}).get("usd")) or 0.0
            price = _f(p.get("priceUsd"))
            o = out.setdefault(m, {"price": None, "liq": 0.0, "symbol": (p.get("baseToken") or {}).get("symbol"),
                                   "source": "DexScreener", "found": True, "top_liq": -1.0})
            o["liq"] += liq
            if price and liq >= o["top_liq"]:
                o["price"], o["top_liq"] = price, liq
    missing = [m for m in mints if not out.get(m, {}).get("error") and not (out.get(m) or {}).get("price")]
    for i in range(0, len(missing), 30):
        chunk = missing[i:i + 30]
        try:
            r = requests.get("https://api.geckoterminal.com/api/v2/networks/solana/tokens/multi/" + ",".join(chunk), timeout=12,
                             headers={"Accept": "application/json"})
            data = (r.json().get("data") or []) if r.status_code == 200 else []
        except Exception:
            data = []
        for x in data:
            a = x.get("attributes") or {}
            m = a.get("address")
            if m not in chunk: continue
            price = _f(a.get("price_usd")); liq = _f(a.get("total_reserve_in_usd"))
            if price is not None or liq is not None:
                out[m] = {"price": price, "liq": liq, "symbol": a.get("symbol"), "source": "GeckoTerminal", "found": True}
    for m in mints:
        out.setdefault(m, {"price": None, "liq": None, "symbol": None, "source": None, "found": False})
    return out

def fetch_rugcheck(mint):
    """{ok, mint_auth, freeze_auth, risks:[(name, level)], symbol} or {ok: False}."""
    import requests
    try:
        r = requests.get(f"https://api.rugcheck.xyz/v1/tokens/{mint}/report", timeout=15)
        if r.status_code != 200: return {"ok": False, "status": r.status_code}
        d = r.json()
    except Exception:
        return {"ok": False}
    if not isinstance(d, dict) or not d.get("mint"): return {"ok": False}
    risks = [((x.get("name") or "").strip(), (x.get("level") or "").lower()) for x in (d.get("risks") or []) if isinstance(x, dict)]
    return {"ok": True, "mint_auth": d.get("mintAuthority") or "", "freeze_auth": d.get("freezeAuthority") or "",
            "risks": risks, "symbol": (d.get("tokenMeta") or {}).get("symbol")}

def snapshot(mint):
    mk = fetch_market([mint]).get(mint) or {}
    rc = fetch_rugcheck(mint)
    return mk, rc

def _rpc(method, params, timeout=12, tries=3):
    s = _sess()
    last_err = "rpc_busy"
    for attempt in range(1, tries + 1):
        try:
            r = s.post(SOLANA_RPC, timeout=timeout,
                       json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
            if r.status_code in (429, 500, 502, 503, 504):
                last_err = f"http_{r.status_code}"
                if attempt < tries:
                    ra = _f(r.headers.get("Retry-After"))
                    time.sleep(min(ra, 4.0) if (ra and ra > 0) else (0.8 * attempt))
                    continue
                return None, last_err
            if r.status_code != 200:
                return None, f"http_{r.status_code}"
            j = r.json()
            if "error" in j:
                return None, str((j["error"] or {}).get("message") or "rpc_error")[:60]
            return j.get("result"), None
        except Exception as e:
            last_err = type(e).__name__
            if attempt < tries:
                time.sleep(0.6 * attempt)
                continue
    return None, last_err

def fetch_wallet_snapshot(wallet):
    """Free public Solana RPC snapshot of a watched wallet: SOL balance, latest sig, non-zero SPL token balances."""
    bal, err1 = _rpc("getBalance", [wallet])
    sigs, err2 = _rpc("getSignaturesForAddress", [wallet, {"limit": 5}])
    toks_spl, err3 = _rpc("getTokenAccountsByOwner", [wallet, {"programId": TOKEN_PROGRAM}, {"encoding": "jsonParsed"}])
    toks_22, err4 = _rpc("getTokenAccountsByOwner", [wallet, {"programId": TOKEN_2022_PROGRAM}, {"encoding": "jsonParsed"}])
    if bal is None and sigs is None and toks_spl is None and toks_22 is None:
        return {"ok": False, "error": err1 or err2 or err3 or err4 or "rpc_busy"}
    combined_vals = ((toks_spl or {}).get("value") or []) + ((toks_22 or {}).get("value") or [])
    toks_res = {"value": combined_vals}
    sol = None
    if isinstance(bal, dict) and "value" in bal:
        sol = round(float(bal["value"]) / 1e9, 6)
    latest_sig = None
    if isinstance(sigs, list) and sigs:
        latest_sig = sigs[0].get("signature")
    tokens = {}
    parse_fail = False
    if isinstance(toks_res, dict):
        for item in (toks_res.get("value") or []):
            try:
                info = item["account"]["data"]["parsed"]["info"]
                m = info.get("mint")
                amt = _f((info.get("tokenAmount") or {}).get("uiAmount"))
                if m and amt and amt > 0:
                    tokens[m] = round(tokens.get(m, 0.0) + amt, 6)
            except Exception:
                parse_fail = True
                sys.stderr.write("watch_bot: a token account could not be parsed; token alerts skipped this cycle\n")
                continue
    # full code audit H1 (Jan 1 2027): if either token query failed, token data is unknown, not "empty"
    tokens_ok = toks_spl is not None and toks_22 is not None and not parse_fail
    return {"ok": True, "sol": sol, "latest_sig": latest_sig, "tokens": tokens, "tokens_ok": tokens_ok}

# full code audit H2 (Jan 1 2027): which saved baseline each alert kind advances. If that alert is suppressed by the
# cooldown or the DM fails, the baseline is kept so the move is still reported later instead of being lost.
def _baseline_keys(kind):
    if kind in ("price_up", "price_down"):
        return ("base_price",)
    if kind == "liq_drop":
        return ("base_liq",)
    if kind == "mint_auth":
        return ("last_mint_auth",)
    if kind == "freeze_auth":
        return ("last_freeze_auth",)
    if kind in ("sol_out", "sol_in"):
        return ("last_sol",)
    return ()   # token kinds are merged per mint by _merge_tokens (audit round 2)


def _merge_tokens(upd, w, keep_kinds):
    """Audit round 2: save new token balances except for mints whose alert is held/undelivered (keep the old one)."""
    if "last_tokens" not in upd:
        return upd
    keep = {k.split(":", 1)[1] for k in keep_kinds if k.startswith(("tok_sell:", "tok_in:"))}
    if not keep:
        return upd
    try:
        prev = json.loads(w.get("last_tokens") or "{}")
        cur = json.loads(upd["last_tokens"])
    except Exception:
        return {k: v for k, v in upd.items() if k != "last_tokens"}
    merged = {}
    for m in set(prev) | set(cur):
        src = prev if m[:8] in keep else cur
        if m in src:
            merged[m] = src[m]
    out = dict(upd)
    out["last_tokens"] = json.dumps(merged)
    return out


def _hold(upd, kinds):
    held = dict(upd)
    for k in kinds:
        for col in _baseline_keys(k):
            held.pop(col, None)
    return held


# ---------------- alert detection (pure functions, unit-tested) ----------------
def detect(w, mk, rc):
    """Compare a watch row w with fresh market mk and RugCheck rc.
    Returns (events, updates). events: list of (kind, text). updates: new column values for the row."""
    events, upd = [], {}
    ok_mk = bool(mk) and not mk.get("error")
    price = mk.get("price") if ok_mk else None
    liq = mk.get("liq") if ok_mk and mk.get("found") else None
    liq_thresh = (float(w["liq_drop_pct"]) / 100.0) if w.get("liq_drop_pct") else LIQ_DROP
    price_thresh = (float(w["price_swing_pct"]) / 100.0) if w.get("price_swing_pct") else PRICE_SWING

    if price is not None:
        moves = []
        for ref, name in ((w.get("base_price"), "since you added it"), (w.get("last_price"), "since the last check")):
            if ref and ref > 0:
                moves.append(((price - ref) / ref, name, ref))
        big = [m for m in moves if abs(m[0]) >= price_thresh]
        if big:
            ch, name, ref = max(big, key=lambda m: abs(m[0]))
            kind = "price_up" if ch > 0 else "price_down"
            word = "jumped" if ch > 0 else "dropped"
            events.append((kind, f"{'📈' if ch > 0 else '📉'} Price {word} {abs(ch)*100:.0f}% {name}: {price_fmt(ref)} → {price_fmt(price)}"))
            upd["base_price"] = price            # new baseline after an alert so one move alerts once
        upd["last_price"] = price
    if liq is not None:
        drops = []
        for ref, name in ((w.get("base_liq"), "since you added it"), (w.get("last_liq"), "since the last check")):
            if ref and ref > 0:
                drops.append(((ref - liq) / ref, name, ref))
        big = [d for d in drops if d[0] >= liq_thresh]
        if big:
            ch, name, ref = max(big, key=lambda d: d[0])
            events.append(("liq_drop", f"💧 Sudden liquidity drop of {ch*100:.0f}% {name}: {usd(ref)} → {usd(liq)}"))
            upd["base_liq"] = liq
        upd["last_liq"] = liq
    if rc and rc.get("ok"):
        prev_risks = json.loads(w["last_risks"]) if w.get("last_risks") else None
        if w.get("auth_known"):
            for col, key, label in (("last_mint_auth", "mint_auth", "Mint authority"), ("last_freeze_auth", "freeze_auth", "Freeze authority")):
                old, new = w.get(col) or "", rc.get(key) or ""
                if new and new != old:
                    what = "was turned on" if not old else "changed to a different wallet"
                    can = "create more tokens" if key == "mint_auth" else "freeze token accounts"
                    events.append((key, f"🔑 {label} {what} ({short(new)}). Whoever holds it can {can}."))
                upd[col] = new
        else:
            upd["last_mint_auth"], upd["last_freeze_auth"], upd["auth_known"] = rc.get("mint_auth") or "", rc.get("freeze_auth") or "", 1
        cur = [n for n, lvl in rc.get("risks") or []]
        if prev_risks is not None:
            new_major = [n for n, lvl in rc.get("risks") or [] if n and n not in prev_risks and lvl in ("danger", "warn")]
            if new_major:
                shown = ", ".join(clean(n, 60) for n in new_major[:3])
                events.append(("new_risk", f"🚩 New RugCheck warning flag: {shown}"))
        upd["last_risks"] = json.dumps(cur)
    upd["last_checked"] = now()
    upd["last_status"] = "checked" if (price is not None or liq is not None or (rc and rc.get("ok"))) else "no data (sources busy)"
    return events, upd

def detect_wallet(w, snap):
    """Compare a wallet_watches row w with fresh RPC snapshot snap.
    Returns (events, updates). Alerts on significant SOL or token sell/transfer moves."""
    events, upd = [], {}
    if not snap or not snap.get("ok"):
        upd["last_checked"] = now()
        upd["last_status"] = "rpc busy"
        return events, upd

    prev_sol = w.get("last_sol")
    cur_sol = snap.get("sol")
    prev_tokens = json.loads(w["last_tokens"]) if w.get("last_tokens") else {}
    tokens_ok = snap.get("tokens_ok", True)
    cur_tokens = (snap.get("tokens") or {}) if tokens_ok else dict(prev_tokens)   # unknown: compare nothing, keep old
    prev_sig = w.get("last_sig")
    cur_sig = snap.get("latest_sig")

    if prev_sol is not None and cur_sol is not None:
        diff = cur_sol - prev_sol
        pct = abs(diff) / prev_sol if prev_sol > 0 else (1.0 if abs(diff) >= 0.5 else 0.0)
        if abs(diff) >= 0.5 or (prev_sol >= 0.1 and pct >= 0.20 and abs(diff) >= 0.1):
            if diff < 0:
                events.append(("sol_out", f"💸 SOL sent/moved out: {sol_fmt(prev_sol)} → {sol_fmt(cur_sol)} ({diff:+.3f} SOL)"))
            else:
                events.append(("sol_in", f"💰 SOL received: {sol_fmt(prev_sol)} → {sol_fmt(cur_sol)} ({diff:+.3f} SOL)"))

    # Token balance drops (sells / transfers out) and major buys
    sells, buys = [], []
    for m, old_amt in prev_tokens.items():
        if not old_amt or old_amt <= 0:
            continue
        new_amt = cur_tokens.get(m, 0.0)
        drop = (old_amt - new_amt) / old_amt
        if drop >= 0.20:
            sells.append((drop, m, old_amt, new_amt))
    for m, new_amt in cur_tokens.items():
        old_amt = prev_tokens.get(m, 0.0)
        if old_amt == 0 and new_amt > 0:
            buys.append((1.0, m, 0.0, new_amt))
        elif old_amt > 0 and (new_amt - old_amt) / old_amt >= 0.50:
            buys.append(((new_amt - old_amt) / old_amt, m, old_amt, new_amt))

    sells.sort(reverse=True)
    buys.sort(reverse=True)
    for drop, m, old_amt, new_amt in sells[:3]:
        events.append((f"tok_sell:{m[:8]}", f"📉 Token sell/transfer out on {short(m)}: dropped {drop*100:.0f}% ({old_amt:,.2f} → {new_amt:,.2f})"))
    for gain, m, old_amt, new_amt in buys[:2]:
        tag = "new token received" if old_amt == 0 else f"up {gain*100:.0f}%"
        events.append((f"tok_in:{m[:8]}", f"📈 Token moved in on {short(m)}: {tag} ({old_amt:,.2f} → {new_amt:,.2f})"))

    if cur_sig:
        upd["last_sig"] = cur_sig
    if cur_sol is not None:
        upd["last_sol"] = cur_sol
    if tokens_ok:
        upd["last_tokens"] = json.dumps(cur_tokens)
    upd["last_checked"] = now()
    upd["last_status"] = "checked" if (cur_sig != prev_sig or prev_sig is None) else "checked (quiet)"
    return events, upd

# ---------------- Red Flags review queue auto-feed ----------------
def check_red_flag_triggers(w, mk, rc, events):
    """Return (triggers, max_liq_drop_pct) when a severe liq drop (>=50%) or mint/freeze authority change happens."""
    triggers = []
    max_drop = 0.0
    ok_mk = bool(mk) and not mk.get("error")
    liq = mk.get("liq") if ok_mk and mk.get("found") else None
    if liq is not None:
        for ref in (w.get("base_liq"), w.get("last_liq")):
            if ref and ref > 0:
                drop = (ref - liq) / ref
                if drop > max_drop:
                    max_drop = drop
        if max_drop >= RED_FLAG_LIQ_DROP:
            triggers.append("severe_liq_drop")
    kinds = {k for k, _ in (events or [])}
    if "mint_auth" in kinds:
        triggers.append("mint_auth_changed")
    if "freeze_auth" in kinds:
        triggers.append("freeze_auth_changed")
    return triggers, round(max_drop * 100, 1)

def maybe_queue_red_flag(w, mk, rc, events, dry=False):
    """Append a structured JSONL record to red_flags_watch_queue.jsonl (deduped per CA per 24h).
    Review queue only — NEVER posts to X or the public Telegram group."""
    mint = w.get("mint") or ""
    if mint == OFFICIAL_CCAT_CA:
        return None
    triggers, drop_pct = check_red_flag_triggers(w, mk, rc, events)
    if not triggers:
        return None
    ts = now()
    with _lock, db() as con:
        row = con.execute("SELECT queued_at FROM red_flag_queue_log WHERE mint=?", (mint,)).fetchone()
        if row and ts - row[0] < RED_FLAG_DEDUP_SECONDS:
            return None
        if not dry:
            con.execute("INSERT OR REPLACE INTO red_flag_queue_log(mint, queued_at) VALUES (?,?)", (mint, ts))

    rec = {
        "mint": mint,
        "symbol": w.get("symbol") or (mk or {}).get("symbol") or (rc or {}).get("symbol") or "",
        "triggers": triggers,
        "liq_drop_pct": drop_pct,
        "before": {
            "liq_usd": w.get("last_liq") if w.get("last_liq") is not None else w.get("base_liq"),
            "base_liq_usd": w.get("base_liq"),
            "price_usd": w.get("last_price") if w.get("last_price") is not None else w.get("base_price"),
            "mint_auth": w.get("last_mint_auth") or "",
            "freeze_auth": w.get("last_freeze_auth") or "",
        },
        "after": {
            "liq_usd": (mk or {}).get("liq") if (mk or {}).get("found") else None,
            "price_usd": (mk or {}).get("price"),
            "mint_auth": (rc or {}).get("mint_auth") if (rc or {}).get("ok") else None,
            "freeze_auth": (rc or {}).get("freeze_auth") if (rc or {}).get("ok") else None,
        },
        "rugcheck_flags": [n for n, lvl in ((rc or {}).get("risks") or []) if lvl in ("danger", "warn")][:8],
        "timestamp_pt": pt_time(ts),
        "timestamp_epoch": int(ts),
        "status": "pending_review",
        "source": "watch_bot_v2",
    }
    if not dry:
        with _lock:
            with open(RED_FLAGS_QUEUE_PATH, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec

# ---------------- alert formatting & inline keyboards ----------------
def alert_keyboard(watch_id, mint):
    return {
        "inline_keyboard": [[
            {"text": "📭 Unwatch", "callback_data": f"wb:unwatch:{watch_id}"},
            {"text": "🔍 Run /check", "callback_data": f"wb:check:{mint}"},
            {"text": "📦 Run /bundle", "callback_data": f"wb:bundle:{mint}"},
        ]]
    }

def wallet_alert_keyboard(watch_id, wallet):
    return {
        "inline_keyboard": [[
            {"text": "📭 Unwatch", "callback_data": f"wb:unwatchw:{watch_id}"},
            {"text": "👛 Run /wallet", "callback_data": f"wb:wallet:{wallet}"},
        ]]
    }

def alert_text(w, events, mk):
    sym = w.get("symbol") or (mk or {}).get("symbol") or ""
    name = clean(w.get("label") or "", 30) or (("$" + clean(sym, 20)) if sym else short(w["mint"]))
    lines = [f"📬 Costco Cat Watch alert: {name} 🚨", f"CA: {w['mint']}", ""]
    lines += [t for _, t in events]
    if mk and mk.get("price") is not None:
        lines += ["", f"Now: price {price_fmt(mk.get('price'))} · liquidity {usd(mk.get('liq'))}"]
    lines += ["", "Tap a button below or use /watchlist · /unwatch <CA or #>", FOOTER]
    return safe_text("\n".join(lines))

def wallet_alert_text(w, events, snap):
    name = clean(w.get("label") or "", 30) or short(w["wallet"])
    lines = [f"👛 Costco Cat Wallet Watch alert: {name} 🔔", f"Wallet: {w['wallet']}", ""]
    lines += [t for _, t in events]
    if snap and snap.get("sol") is not None:
        lines += ["", f"Now: {sol_fmt(snap.get('sol'))} · {len(snap.get('tokens') or {})} non-zero SPL token(s)"]
    lines += ["", "Tap a button below or use /watchlist · /unwatchwallet <addr or #>", FOOTER]
    return safe_text("\n".join(lines))

# ---------------- commands ----------------
USAGE = ("📬 Costco Cat Watch Bot v2 (private alerts) 🐾\n\n"
         "🛡️ /scan <CA> - full 0-100 Safety Report (dev, copycats, traps, bundle)\n"
         "🔔 /watch <CA> [label] [liq=20%] [price=25%] - watch a Solana token (max 8)\n"
         "⚙️ /watchset <CA or #> liq=20 price=25 - change alert thresholds (10-90%)\n"
         "📭 /unwatch <CA or #> - stop watching a token (or /unwatch all)\n"
         "👛 /watchwallet <wallet> [label] - watch a dev/holder wallet for big moves (max 4)\n"
         "📭 /unwatchwallet <wallet or #> - stop watching a wallet\n"
         "🗞️ /watchdigest on|off - daily 9:00 AM PT watch summary in DM\n"
         "📋 /watchlist - see all watched tokens & wallets\n"
         "🚪 /exit <CA> - Sell & Exit Check: can it be sold and how much each sell size moves the price\n"
         "🐣 /fresh <CA> - Fresh-Wallet Radar: brand-new wallets among top holders and shared funders\n"
         "🚀 /launchcheck - Daily Launch Check: newest Solana launches + watched tokens with safety scores\n"
         "📣 /hype <CA> - Paid Promo vs Organic Demand (+ shareable PNG card)\n"
         "🌐 /socials <CA> - Project X-Account & Website Check (age vs launch, RDAP, blocklist)\n"
         "📊 /trackrecord - Costco Cat Safety Track Record (did our warnings come true? + PNG card)\n"
         "👀 /early <CA> - Early Buyers: who stayed vs who left (+ 50-dot PNG card)\n"
         "🎁 /wrapped <public wallet> - 2026 Wallet Wrapped + Safety Grade (+ shareable PNG card)\n"
         "📖 /walletstory <public wallet> - Solana Wallet Story (+ PNG card)\n"
         "🔎 /tx <signature or Solscan URL> - Plain-English Solana Transaction Explainer\n"
         "💵 /pegs - Stablecoin Peg Health · ⚡ /funding [coin] - Perp Funding · ⛽ /fees - SOL & ETH Gas · 💸 /fees <CA> - pump.fun Creator Fee Check\n"
         "🧬 /evm <0xAddress> [chain] - EVM Safety Check for Ethereum, Base, BSC & Arbitrum tokens\n"
         "🔏 /presign <unsigned tx> - Before-You-Sign Check: decodes a base64/base58 Solana transaction and flags approvals, authority changes & account takeovers\n"
         "🧭 /drain <public wallet> - Post-Drain Tracer: where funds went (1-2 hops) + what to do next\n"
         "🕵️ /admincheck <name, @username or DM> - Fake Admin / Impersonation Check · 📨 /scamcheck <pasted message> - Message Check (0-100)\n"
         "🔍 /sendcheck <address> [vs <address>] - Before-You-Send Address Check · 🧹 /sweeper <0xWallet> - EIP-7702 Sweeper Check · 🔐 /approvals <0xWallet> [chain] - EVM Approval Viewer\n"
         "🖼️ /nftcheck <Solana wallet or NFT mint> - Spam/Drainer NFT & cNFT Link/Metadata Checker\n"
    "📅 /meet <link or invite text> - Meeting & Invite Link Checker (Zoom/Teams/Meet/Calendly)\n"
         "📦 /repocheck <github/npm/pypi/mcp> - Repo, Package & MCP Safety Check · 🔒 /locks <Solana CA> - Token Locks & Unlocks\n"
         "🐋 /hlwallet <0x address> - Hyperliquid Whale Check · 🪤 /copytrap <wallet> - Copy-Trader Trap Check · 🎯 /polycheck <0x or market> - Polymarket Check\n"
         "🪂 /airdrop <url, text, or EIP-712 JSON> - Airdrop & Drain Trap Check · 🌉 /bridge <url, CA, or ticker> - Canonical Bridge & Token Check\n"
         "🕰️ /nonce <public wallet> - Durable Nonce & Wallet-Takeover Check (aliases /nonces, /noncecheck)\n"
         "🥪 /sandwich <tx or wallet> - MEV / Sandwich Attack Detector\n"
         "📄 /report <CA or $TICKER> - Safety Lab Deep Report (summary + printable HTML file)\n\n"
         "Watched tokens also alert you if the creator or a top holder sells or moves a big chunk.\n"
         "Alerts come right here in private DM with quick tap buttons (Unwatch, Run /check, Run /bundle).")

def cmd_watch(uid, rest, private):
    parts = (rest or "").split(None, 1)
    if not parts:
        return USAGE if private else "📬 To watch a token, send /watch <CA> to me in a private chat: " + BOT_NAME
    ca = parts[0].strip()
    tail = parts[1] if len(parts) > 1 else ""
    liq_pct, price_pct, label, err = parse_thresholds(tail)
    if err:
        return err
    if ca.startswith("$") or not SOL_MINT.match(ca):
        return "📬 That doesn't look like a Solana contract address. Use the full CA (32 to 44 letters and numbers), like: /watch <CA>"
    rows = list_watches(uid)
    if any(r["mint"] == ca for r in rows):
        return f"📬 You're already watching {short(ca)}. Update thresholds with /watchset or see /watchlist."
    if len(rows) >= MAX_PER_USER:
        return f"📬 Your watch list is full ({MAX_PER_USER} tokens). Remove one with /unwatch <#> first."
    mk, rc = snapshot(ca)
    if mk.get("error") and not rc.get("ok"):
        return "📬 The free data sources are busy right now. Please try /watch again in a minute."
    if not mk.get("found") and not rc.get("ok"):
        return "📬 I couldn't find that token on DexScreener, GeckoTerminal or RugCheck. Check the CA and try again. (To watch a wallet, use /watchwallet <address>.)"
    sym = clean(mk.get("symbol") or rc.get("symbol") or "", 20)
    price = mk.get("price")
    liq = mk.get("liq") if mk.get("found") else None
    risks = json.dumps([n for n, _ in rc.get("risks") or []]) if rc.get("ok") else None
    with _lock, db() as con:
        con.execute("""INSERT INTO watches(user_id,mint,label,symbol,added_at,base_price,base_liq,last_price,last_liq,
                       last_mint_auth,last_freeze_auth,auth_known,last_risks,last_checked,last_status,liq_drop_pct,price_swing_pct)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (int(uid), ca, label or None, sym or None, now(), price, liq, price, liq,
                     rc.get("mint_auth") if rc.get("ok") else None, rc.get("freeze_auth") if rc.get("ok") else None,
                     1 if rc.get("ok") else 0, risks, now(), "added", liq_pct, price_pct))
        if private:
            con.execute("INSERT OR IGNORE INTO users(user_id) VALUES (?)", (int(uid),))
            con.execute("UPDATE users SET dm_ok=1, paused=0, dm_fails=0 WHERE user_id=?", (int(uid),))
    n = len(rows) + 1
    title = (label + " · " if label else "") + (("$" + sym) if sym and sym != "(hidden)" else short(ca))
    eff_liq = int(round(liq_pct if liq_pct is not None else LIQ_DROP * 100))
    eff_price = int(round(price_pct if price_pct is not None else PRICE_SWING * 100))
    base = (f"📬 Watching {title}\nCA: {ca}\nStarting point: price {price_fmt(price)} · liquidity {usd(liq)}\n"
            f"Thresholds: liquidity -{eff_liq}% · price ±{eff_price}% ({n}/{MAX_PER_USER} watches used)")
    if private:
        return base + f"\n\nI'll DM you here if liquidity drops {eff_liq}%+, the price moves {eff_price}%+ either way, or a mint/freeze authority or major warning flag changes. Checked about every 4 minutes.\n\n" + FOOTER
    u = user_row(uid)
    extra = "" if u.get("dm_ok") else f" First open {BOT_NAME} privately and tap Start so I can DM you."
    return f"📬 Saved {title} to your private watch list (liq -{eff_liq}%, price ±{eff_price}%). Alerts arrive by DM.{extra}"

def _find_watch(rows, arg, key="mint"):
    if not arg:
        return []
    if arg.lower() == "all":
        return list(rows)
    if arg.lstrip("#").isdigit() and len(arg.lstrip("#")) <= 3:
        i = int(arg.lstrip("#"))
        return [rows[i - 1]] if 1 <= i <= len(rows) else []
    exact = [r for r in rows if r[key] == arg]
    if exact:
        return exact
    if 4 <= len(arg) <= 44:
        a2 = arg.rstrip(".…")
        matches = [r for r in rows if r[key].startswith(a2) or r[key].endswith(a2)]
        return matches if len(matches) == 1 else []
    return []

def cmd_watchset(uid, rest):
    parts = (rest or "").split(None, 1)
    if len(parts) < 2:
        return "⚙️ Use: /watchset <CA or #> liq=20 price=25 (thresholds 10–90%). Check /watchlist for numbers."
    target, tail = parts[0].strip(), parts[1].strip()
    liq_pct, price_pct, _, err = parse_thresholds(tail)
    if err:
        return err
    if liq_pct is None and price_pct is None:
        return "⚙️ Add at least one threshold: liq=20 and/or price=25 (10–90%). Example: /watchset 1 liq=20 price=25"
    rows = list_watches(uid)
    if not rows:
        return "📬 Your watch list is empty. Add a token first with /watch <CA>."
    found = _find_watch(rows, target, key="mint")
    if not found or target.lower() == "all":
        return "📬 Pick one watched token by # or CA from /watchlist. Example: /watchset 1 liq=20 price=25"
    w = found[0]
    new_liq = liq_pct if liq_pct is not None else w.get("liq_drop_pct")
    new_price = price_pct if price_pct is not None else w.get("price_swing_pct")
    with _lock, db() as con:
        con.execute("UPDATE watches SET liq_drop_pct=?, price_swing_pct=? WHERE id=?", (new_liq, new_price, w["id"]))
    name = clean(w.get("label") or "") or (("$" + w["symbol"]) if w.get("symbol") else short(w["mint"]))
    eff_liq = int(round(new_liq if new_liq is not None else LIQ_DROP * 100))
    eff_price = int(round(new_price if new_price is not None else PRICE_SWING * 100))
    return f"⚙️ Updated alert thresholds for {name}: liquidity drop -{eff_liq}% · price swing ±{eff_price}%."

def cmd_unwatch(uid, rest):
    arg = (rest or "").strip().split()[0] if (rest or "").strip() else ""
    rows = list_watches(uid)
    if not arg:
        return "📬 Which one? Use /unwatch <CA or #> (the # from /watchlist), or /unwatch all."
    if not rows:
        return "📬 Your watch list is empty. Add one with /watch <CA>."
    victims = _find_watch(rows, arg, key="mint")
    if not victims:
        return "📬 I couldn't find that one in your watch list. Check /watchlist for the numbers."
    with _lock, db() as con:
        for v in victims:
            con.execute("DELETE FROM watches WHERE id=?", (v["id"],))
            con.execute("DELETE FROM alerts WHERE watch_id=?", (v["id"],))
    names = ", ".join((clean(v.get("label") or "") or (("$" + v["symbol"]) if v.get("symbol") else short(v["mint"]))) for v in victims)
    return f"📬 Stopped watching {names}. {len(rows) - len(victims)} left on your list."

def cmd_watchwallet(uid, rest, private):
    parts = (rest or "").split(None, 1)
    if not parts:
        return ("👛 Watch a Solana dev or top-holder wallet!\n"
                "Send: /watchwallet <Solana wallet address> [label]\n"
                f"Up to {MAX_WALLETS_PER_USER} wallets per person. I'll DM you if that wallet makes a big SOL or token transfer/sell move.")
    addr = parts[0].strip()
    label = clean(parts[1], 30) if len(parts) > 1 else ""
    if addr.startswith("$") or not SOL_MINT.match(addr):
        return "👛 That doesn't look like a valid Solana wallet address (32–44 characters). Example: /watchwallet <address> dev"
    rows = list_wallet_watches(uid)
    if any(r["wallet"] == addr for r in rows):
        return f"👛 You're already watching wallet {short(addr)}. See /watchlist."
    if len(rows) >= MAX_WALLETS_PER_USER:
        return f"👛 Your wallet watch list is full ({MAX_WALLETS_PER_USER} wallets). Remove one with /unwatchwallet <#> first."
    snap = fetch_wallet_snapshot(addr)
    if not snap.get("ok") or not snap.get("tokens_ok", True):
        return "👛 Public Solana RPC is busy right now. Please try /watchwallet again in a minute."
    with _lock, db() as con:
        con.execute("""INSERT INTO wallet_watches(user_id,wallet,label,added_at,last_sig,last_sol,last_tokens,last_checked,last_status)
                       VALUES (?,?,?,?,?,?,?,?,?)""",
                    (int(uid), addr, label or None, now(), snap.get("latest_sig"), snap.get("sol"),
                     json.dumps(snap.get("tokens") or {}), now(), "added"))
        if private:
            con.execute("INSERT OR IGNORE INTO users(user_id) VALUES (?)", (int(uid),))
            con.execute("UPDATE users SET dm_ok=1, paused=0, dm_fails=0 WHERE user_id=?", (int(uid),))
    n = len(rows) + 1
    title = (label + " · " if label else "") + short(addr)
    tok_count = len(snap.get("tokens") or {})
    if private:
        return (f"👛 Watching wallet {title}\nAddress: {addr}\n"
                f"Starting point: {sol_fmt(snap.get('sol'))} · {tok_count} non-zero SPL token(s) ({n}/{MAX_WALLETS_PER_USER} wallets used)\n\n"
                "I'll DM you here if this wallet makes a significant SOL transfer or token sell/transfer move. Checked about every 4 minutes.\n\n" + FOOTER)
    u = user_row(uid)
    extra = "" if u.get("dm_ok") else f" First open {BOT_NAME} privately and tap Start so I can DM you."
    return f"👛 Saved wallet {title} to your private watch list. Alerts arrive by DM.{extra}"

def cmd_unwatchwallet(uid, rest):
    arg = (rest or "").strip().split()[0] if (rest or "").strip() else ""
    rows = list_wallet_watches(uid)
    if not arg:
        return "👛 Which wallet? Use /unwatchwallet <address or #> (from /watchlist), or /unwatchwallet all."
    if not rows:
        return "👛 You aren't watching any wallets yet. Add one with /watchwallet <address>."
    victims = _find_watch(rows, arg, key="wallet")
    if not victims:
        return "👛 I couldn't find that wallet on your list. Check /watchlist for the numbers."
    with _lock, db() as con:
        for v in victims:
            con.execute("DELETE FROM wallet_watches WHERE id=?", (v["id"],))
            con.execute("DELETE FROM wallet_alerts WHERE watch_id=?", (v["id"],))
    names = ", ".join((clean(v.get("label") or "") or short(v["wallet"])) for v in victims)
    return f"👛 Stopped watching wallet {names}. {len(rows) - len(victims)} wallet(s) left on your list."

def cmd_watchdigest(uid, rest, private):
    arg = (rest or "").strip().lower().split()[0] if (rest or "").strip() else ""
    u = user_row(uid)
    if arg not in ("on", "off"):
        state = "ON" if u.get("digest_on") else "OFF"
        return (f"🗞️ Daily DM Watch Summary is currently {state}.\n"
                "Use /watchdigest on or /watchdigest off. When ON, I send one clean summary of all your watched tokens & wallets at 9:00 AM PT.")
    val = 1 if arg == "on" else 0
    with _lock, db() as con:
        con.execute("INSERT OR IGNORE INTO users(user_id) VALUES (?)", (int(uid),))
        con.execute("UPDATE users SET digest_on=? WHERE user_id=?", (val, int(uid)))
        if private:
            con.execute("UPDATE users SET dm_ok=1, paused=0, dm_fails=0 WHERE user_id=?", (int(uid),))
    if val:
        return "🗞️ Daily DM Watch Summary is now ON! You'll get one clean roundup of your watched tokens & wallets every day at 9:00 AM PT."
    return "🗞️ Daily DM Watch Summary is now OFF. Real-time watch alerts still stay active."

def cmd_watchlist(uid):
    rows = list_watches(uid)
    wrows = list_wallet_watches(uid)
    u = user_row(uid)
    if not rows and not wrows:
        return "📬 Your watch list is empty.\n\n" + USAGE
    lines = []
    if rows:
        mk = fetch_market([r["mint"] for r in rows])
        lines.append(f"📬 Your Costco Cat watch list — watched tokens ({len(rows)}/{MAX_PER_USER})")
        for i, r in enumerate(rows, 1):
            m = mk.get(r["mint"]) or {}
            name = clean(r.get("label") or "") or (("$" + r["symbol"]) if r.get("symbol") else short(r["mint"]))
            price = m.get("price") if m.get("price") is not None else r.get("last_price")
            liq = m.get("liq") if m.get("found") else r.get("last_liq")
            ch = ""
            if price is not None and r.get("base_price"):
                ch = f" ({(price - r['base_price']) / r['base_price'] * 100:+.0f}% since added)"
            checked = ("checked " + pt_time(r["last_checked"])) if r.get("last_checked") else "not checked yet"
            t_note = ""
            if r.get("liq_drop_pct") or r.get("price_swing_pct"):
                el = int(round(r["liq_drop_pct"] if r.get("liq_drop_pct") else LIQ_DROP * 100))
                ep = int(round(r["price_swing_pct"] if r.get("price_swing_pct") else PRICE_SWING * 100))
                t_note = f" · alerts: liq -{el}%, price ±{ep}%"
            lines.append(f"{i}. {name} · {short(r['mint'])}\n   price {price_fmt(price)}{ch} · liquidity {usd(liq)}\n   {checked} · {r.get('last_status') or 'added'}{t_note}")
    if wrows:
        if lines:
            lines.append("")
        lines.append(f"👛 Your watched wallets ({len(wrows)}/{MAX_WALLETS_PER_USER})")
        for i, wr in enumerate(wrows, 1):
            name = clean(wr.get("label") or "") or short(wr["wallet"])
            toks = json.loads(wr["last_tokens"]) if wr.get("last_tokens") else {}
            checked = ("checked " + pt_time(wr["last_checked"])) if wr.get("last_checked") else "not checked yet"
            lines.append(f"{i}. {name} · {short(wr['wallet'])}\n   {sol_fmt(wr.get('last_sol'))} · {len(toks)} SPL token(s) · {checked}")
    digest_state = "ON (9:00 AM PT)" if u.get("digest_on") else "OFF"
    lines.append(f"\n🗞️ Daily DM digest: {digest_state} (/watchdigest on|off)")
    if u.get("paused"):
        lines.append("\n⏸️ Alerts are paused because I couldn't DM you. Send /watchlist here in private to turn them back on.")
    lines += ["", "Manage: /unwatch <#> · /watchset <#> liq=20 price=25 · /unwatchwallet <#> · " + FOOTER]
    return safe_text("\n".join(lines))

def dispatch(uid, cmd, rest, private):
    if cmd == "watch": return cmd_watch(uid, rest, private)
    if cmd == "watchset": return cmd_watchset(uid, rest)
    if cmd == "unwatch": return cmd_unwatch(uid, rest)
    if cmd == "watchlist": return cmd_watchlist(uid)
    if cmd == "watchwallet": return cmd_watchwallet(uid, rest, private)
    if cmd == "unwatchwallet": return cmd_unwatchwallet(uid, rest)
    if cmd == "watchdigest": return cmd_watchdigest(uid, rest, private)
    return USAGE

_cool = {}
def _rate_ok(uid, gap=5):
    t = _cool.get(uid, 0)
    if now() - t < gap: return False
    _cool[uid] = now(); return True

def handles(cmd): return cmd in CMDS

def handle_group(b, cmd, rest, msg):
    """Group usage: save the watch for this person, reply once, auto-delete the reply to keep the group quiet."""
    frm = msg.get("from") or {}
    uid = frm.get("id") or 0
    if not uid or frm.get("is_bot"): return True
    if not _rate_ok(uid): return True
    def _wb_job():
        try:
            txt = dispatch(uid, cmd, rest, private=False)
        except Exception as e:
            b.log("watch_error", cmd=cmd, error=b.redact(f"{type(e).__name__}: {e}"))
            txt = "📬 Watch Bot couldn't do that right now. Please try again in a minute."
        res = b.send(safe_text(txt), f"command:/{cmd}:group", reply_to=msg["message_id"])
        try: b.schedule_delete((res.get("result") or {}).get("message_id"), b.CFG.get("warning_delete_after_seconds", 60))
        except Exception: pass
        b.log("watch_cmd", cmd=cmd, where="group", user_id=uid)
    _offload(b, _wb_job, lambda: b.log("watch_busy", cmd=cmd, where="group", user_id=uid), uid=uid)
    return True

def handle_private(b, msg):
    """Private DM with the bot. Handles watch commands, /scan, and /start, /help, /tools."""
    frm = msg.get("from") or {}
    uid = frm.get("id") or 0
    chat_id = (msg.get("chat") or {}).get("id")
    text = (msg.get("text") or "").strip()
    if not uid or frm.get("is_bot") or not text:
        return False
    m = re.match(r"^/([a-zA-Z_]+)(?:@(\w+))?\b(.*)$", text, re.S)
    if not m:
        b.log("private_message_ignored", user_id=uid); return False
    cmd, target, rest = m.group(1).lower(), m.group(2), (m.group(3) or "").strip()
    if cmd in ("nonces", "noncecheck"):            # Phase 16: documented /nonce aliases
        cmd = "nonce"
    if target and target.lower() != BOT_NAME[1:].lower():
        return False
    if cmd in ("start", "help", "tools"):
        mark_dm(uid, True)
        b.send(safe_text("👋 Hi! This is the Costco Cat Watch Bot.\n\n" + USAGE + "\n\nGroup tools like /check <CA> and /scan <CA> also work in the Costco Cat group."),
               f"private:/{cmd}", chat_id=chat_id)
        return True
    if cmd == "scan":
        mark_dm(uid, True)
        if not _rate_ok(uid, 3): return True
        def _wb_job():
            card_payload = None
            try:
                import safety_tools, features
                lab_url = (getattr(b, "CFG", None) or {}).get("safety_lab_url")
                txt, card_payload = safety_tools.scan_full(rest, features.resolve, safety_lab_url=lab_url)
            except Exception as e:
                b.log("scan_dm_error", error=b.redact(f"{type(e).__name__}: {e}"))
                txt = "🛡️ Couldn't run /scan right now. Please try again in a minute."
            sent_photo = False
            if card_payload is not None and hasattr(b, "send_photos"):
                png_path = None
                try:
                    import tempfile, scan_card
                    fd, png_path = tempfile.mkstemp(prefix="ccat_dm_scan_", suffix=".png")
                    os.close(fd)
                    scan_card.render_scan_card(card_payload, png_path)
                    cap = f"🛡️ ${card_payload['symbol']} [{card_payload['chain_label']}] · Safety Score: {card_payload['score']}/100 ({card_payload['grade_label']}) · costcocat.com"
                    safe_full = safe_text(txt)
                    if len(safe_full) <= 1024:
                        res = b.send_photos([png_path], "private:/scan", caption=safe_full, chat_id=chat_id)
                        sent_photo = bool(res and res.get("ok"))
                    else:
                        res = b.send_photos([png_path], "private:/scan:card", caption=safe_text(cap)[:1024], chat_id=chat_id)
                        if res and res.get("ok"):
                            b.send(safe_full, "private:/scan", chat_id=chat_id)
                            sent_photo = True
                except Exception as pe:
                    b.log("scan_dm_card_fallback", error=b.redact(f"{type(pe).__name__}: {pe}"))
                finally:
                    if png_path and os.path.exists(png_path):
                        try: os.remove(png_path)
                        except OSError: pass
            if not sent_photo:
                b.send(safe_text(txt), "private:/scan", chat_id=chat_id)
            b.log("scan_cmd", where="private", user_id=uid)
        _offload(b, _wb_job, lambda: b.send("⏳ The bot is busy right now. Please try again in a minute.", "private:/scan:busy", chat_id=chat_id), uid=uid)
        return True
    if cmd == "caller":
        mark_dm(uid, True)
        if not _rate_ok(uid, 3): return True
        def _wb_job():
            card_info = None
            try:
                import safety_tools
                txt, card_info = safety_tools.caller_full(rest)
            except Exception as e:
                b.log("caller_dm_error", error=b.redact(f"{type(e).__name__}: {e}"))
                txt = "🧾 Couldn't check that caller right now. Please try again in a minute."
            safe_full = safe_text(txt)
            sent_card = False
            if card_info is not None and hasattr(b, "send_photos"):
                png_path = None
                try:
                    import tempfile, phase7_cards
                    fd, png_path = tempfile.mkstemp(prefix="ccat_caller_", suffix=".png")
                    os.close(fd)
                    phase7_cards.render_caller_card(card_info, png_path)
                    if len(safe_full) <= 1024:
                        r = b.send_photos([png_path], "private:/caller", caption=safe_full, chat_id=chat_id)
                        sent_card = bool(r and r.get("ok"))
                    else:
                        cap = f"🧾 Caller Receipt · @{card_info.get('handle', '?')} · costcocat.com"
                        r = b.send_photos([png_path], "private:/caller:card", caption=safe_text(cap)[:1024], chat_id=chat_id)
                        if r and r.get("ok"):
                            b.send(safe_full, "private:/caller", chat_id=chat_id)
                            sent_card = True
                except Exception as pe:
                    b.log("caller_card_fallback", where="private", error=f"{type(pe).__name__}: {pe}")
                finally:
                    if png_path and os.path.exists(png_path):
                        try: os.remove(png_path)
                        except OSError: pass
            if not sent_card:
                b.send(safe_full, "private:/caller", chat_id=chat_id)
            b.log("caller_cmd", where="private", user_id=uid)
        _offload(b, _wb_job, lambda: b.send("⏳ The bot is busy right now. Please try again in a minute.", "private:/caller:busy", chat_id=chat_id), uid=uid)
        return True
    if cmd == "weeklyreport":
        mark_dm(uid, True)
        is_adm = False
        try:
            is_adm = uid in (b.admin_ids() if hasattr(b, "admin_ids") else set())
        except Exception:
            is_adm = False
        if not is_adm:
            b.send("🛡️ /weeklyreport is an admin-only private preview tool.", "private:/weeklyreport:denied", chat_id=chat_id)
            return True
        if not _rate_ok(uid, 5): return True
        def _run_wr_dm():
            try:
                import safety_tools
                txt, wr_info = safety_tools.weeklyreport_full(rest)
                safe_full = safe_text(txt)
                sent_card = False
                if wr_info is not None and hasattr(b, "send_photos"):
                    png_path = None
                    try:
                        import tempfile, phase8c_cards
                        fd, png_path = tempfile.mkstemp(prefix="ccat_wr_dm_", suffix=".png")
                        os.close(fd)
                        phase8c_cards.render_community_weekly_card(wr_info, png_path)
                        if len(safe_full) <= 1024:
                            r = b.send_photos([png_path], "private:/weeklyreport", caption=safe_full, chat_id=chat_id)
                            sent_card = bool(r and r.get("ok"))
                        else:
                            cap = f"🗞️ Costco Cat Community Weekly Report (Last {wr_info['days']} Days) · Private Preview"
                            r = b.send_photos([png_path], "private:/weeklyreport:card", caption=safe_text(cap)[:1024], chat_id=chat_id)
                            if r and r.get("ok"):
                                b.send(safe_full, "private:/weeklyreport", chat_id=chat_id)
                                sent_card = True
                    except Exception as pe:
                        b.log("weeklyreport_card_fallback", where="private", error=f"{type(pe).__name__}: {pe}")
                    finally:
                        if png_path and os.path.exists(png_path):
                            try: os.remove(png_path)
                            except OSError: pass
                if not sent_card:
                    b.send(safe_full, "private:/weeklyreport", chat_id=chat_id)
            except Exception as e:
                b.log("weeklyreport_dm_error", error=b.redact(f"{type(e).__name__}: {e}"))
                b.send("🛡️ Couldn't build the Weekly Report right now.", "private:/weeklyreport", chat_id=chat_id)
        if getattr(b, "DRY_RUN", False):
            _run_wr_dm()
        else:
            _cb_pool.submit(_run_wr_dm)
        b.log("weeklyreport_cmd", where="private", user_id=uid)
        return True
    if cmd == "report":
        mark_dm(uid, True)
        if not _rate_ok(uid, 3): return True
        def _run_report_dm():
            try:
                import safety_tools, features
                txt, rep_path, rep = safety_tools.report_full(rest, features.resolve)
                b.send(safe_text(txt), "private:/report", chat_id=chat_id)
                if rep_path and os.path.exists(rep_path) and hasattr(b, "send_document"):
                    try:
                        b.send_document(rep_path, "private:/report:file", caption=safe_text(f"📄 Deep Report · ${rep.get('symbol') or '?'} · open it, then Print → Save as PDF")[:1024], chat_id=chat_id)
                    except Exception as de:
                        b.log("report_document_error", where="private", error=f"{type(de).__name__}: {de}")
            except Exception as e:
                b.log("report_dm_error", error=b.redact(f"{type(e).__name__}: {e}"))
                b.send("🛡️ Couldn't build the Deep Report right now. Please try again in a minute.", "private:/report", chat_id=chat_id)
        if getattr(b, "DRY_RUN", False):
            _run_report_dm()
        else:
            _cb_pool.submit(_run_report_dm)
        b.log("report_cmd", where="private", user_id=uid)
        return True
    if cmd in ("wrapped", "walletstory", "tx", "pegs", "funding", "fees", "sandwich", "evm", "presign", "drain", "admincheck", "scamcheck", "sendcheck", "sweeper", "approvals", "nftcheck", "meet", "repocheck", "locks", "hlwallet", "copytrap", "polycheck", "airdrop", "bridge", "nonce"):
        mark_dm(uid, True)
        if not _rate_ok(uid, 20 if cmd in ("wrapped", "tx") else 5): return True
        if cmd in ("pegs", "funding", "fees", "tx", "wrapped"):
            rest = (rest or "")[:401]   # Phase 9B: bound DM arguments like the group path (arg[:400])
        if cmd == "evm" and len(rest or "") > 401:
            # Phase 10A: check the whole DM text for pasted secrets before bounding it
            try:
                import phase10_tools
                rest = "/evm " + rest if phase10_tools.evm_secret_pasted(rest) else rest[:401]
            except Exception:
                rest = rest[:401]
        if cmd in ("presign", "drain"):
            # Phase 11B/11C: secrets are detected on the full DM text first, then /presign is bounded to 16 KB and /drain to 400 chars
            try:
                import safety_tools
                rest = safety_tools.phase11bc_bound_arg(cmd, rest or "")
            except Exception:
                rest = (rest or "")[:(16 * 1024 + 1) if cmd == "presign" else 401]
        if cmd in ("admincheck", "scamcheck", "sendcheck", "sweeper", "approvals"):
            # Phase 12: secrets are detected on the full DM text first, then bounded (4,000 chars text / 400 chars address)
            try:
                import safety_tools
                rest = safety_tools.phase12_bound_arg(cmd, rest or "")
            except Exception:
                rest = (rest or "")[:4001]
        if cmd == "nftcheck":
            # Phase 13A: secrets are detected on the full DM text first, then bounded to 400 chars
            try:
                import safety_tools
                rest = safety_tools.phase13a_bound_arg(cmd, rest or "")
            except Exception:
                rest = (rest or "")[:401]
        if cmd == "meet":
            # Phase 13B: secrets are detected on the full DM text first, then bounded to 4,000 chars
            try:
                import safety_tools
                rest = safety_tools.phase13b_bound_arg(cmd, rest or "")
            except Exception:
                rest = (rest or "")[:4001]
        if cmd in ("repocheck", "locks"):
            # Phase 13C: secrets are detected on the full DM text first, then bounded (4,000 / 400 chars)
            try:
                import safety_tools
                rest = safety_tools.phase13c_bound_arg(cmd, rest or "")
            except Exception:
                rest = (rest or "")[:(4001 if cmd == "repocheck" else 401)]
        if cmd in ("hlwallet", "copytrap", "polycheck"):
            # Phase 14A: secrets are detected on the full DM text first, then bounded (400 / 400 / 2,000 chars)
            try:
                import safety_tools
                rest = safety_tools.phase14a_bound_arg(cmd, rest or "")
            except Exception:
                rest = (rest or "")[:(2001 if cmd == "polycheck" else 401)]
        if cmd in ("airdrop", "bridge"):
            # Phase 15: secrets are detected on the full DM text first, then bounded (6,000 / 1,500 chars)
            try:
                import safety_tools
                rest = safety_tools.phase15_bound_arg(cmd, rest or "")
            except Exception:
                rest = (rest or "")[:(6001 if cmd == "airdrop" else 1501)]
        def _run_p8c_dm():
            try:
                import safety_tools, features
                if cmd == "wrapped":
                    txt, wr_info = safety_tools.wrapped_full(rest)
                    safe_full = safe_text(txt)
                    sent_card = False
                    if wr_info is not None and hasattr(b, "send_photos"):
                        png_path = None
                        try:
                            import tempfile, phase9a_cards
                            fd, png_path = tempfile.mkstemp(prefix="ccat_wrapped_dm_", suffix=".png")
                            os.close(fd)
                            phase9a_cards.render_wrapped_card(wr_info, png_path)
                            if len(safe_full) <= 1024:
                                r = b.send_photos([png_path], "private:/wrapped", caption=safe_full, chat_id=chat_id)
                                sent_card = bool(r and r.get("ok"))
                            else:
                                cap = f"🎁 2026 Wallet Wrapped · {wr_info['grade_label']} · {wr_info['persona']} · costcocat.com"
                                r = b.send_photos([png_path], "private:/wrapped:card", caption=safe_text(cap)[:1024], chat_id=chat_id)
                                if r and r.get("ok"):
                                    b.send(safe_full, "private:/wrapped", chat_id=chat_id)
                                    sent_card = True
                        except Exception as pe:
                            b.log("wrapped_card_fallback", where="private", error=f"{type(pe).__name__}: {pe}")
                        finally:
                            if png_path and os.path.exists(png_path):
                                try: os.remove(png_path)
                                except OSError: pass
                    if not sent_card:
                        b.send(safe_full, "private:/wrapped", chat_id=chat_id)
                elif cmd == "walletstory":
                    txt, ws_info = safety_tools.walletstory_full(rest)
                    safe_full = safe_text(txt)
                    sent_card = False
                    if ws_info is not None and hasattr(b, "send_photos"):
                        png_path = None
                        try:
                            import tempfile, phase8c_cards
                            fd, png_path = tempfile.mkstemp(prefix="ccat_ws_dm_", suffix=".png")
                            os.close(fd)
                            phase8c_cards.render_walletstory_card(ws_info, png_path)
                            if len(safe_full) <= 1024:
                                r = b.send_photos([png_path], "private:/walletstory", caption=safe_full, chat_id=chat_id)
                                sent_card = bool(r and r.get("ok"))
                            else:
                                cap = f"📖 Wallet Story · {ws_info['archetype']} · costcocat.com"
                                r = b.send_photos([png_path], "private:/walletstory:card", caption=safe_text(cap)[:1024], chat_id=chat_id)
                                if r and r.get("ok"):
                                    b.send(safe_full, "private:/walletstory", chat_id=chat_id)
                                    sent_card = True
                        except Exception as pe:
                            b.log("walletstory_card_fallback", where="private", error=f"{type(pe).__name__}: {pe}")
                        finally:
                            if png_path and os.path.exists(png_path):
                                try: os.remove(png_path)
                                except OSError: pass
                    if not sent_card:
                        b.send(safe_full, "private:/walletstory", chat_id=chat_id)
                elif cmd == "tx":
                    b.send(safe_text(safety_tools.tx_reply(rest)), "private:/tx", chat_id=chat_id)
                elif cmd == "pegs":
                    b.send(safe_text(safety_tools.pegs_reply()), "private:/pegs", chat_id=chat_id)
                elif cmd == "funding":
                    b.send(safe_text(safety_tools.funding_reply(rest)), "private:/funding", chat_id=chat_id)
                elif cmd == "fees":
                    b.send(safe_text(safety_tools.fees_reply(rest, features.resolve)), "private:/fees", chat_id=chat_id)
                elif cmd == "evm":
                    _evm_rest = rest[5:].strip() if (rest or "").startswith("/evm ") else rest
                    b.send(safe_text(safety_tools.evm_reply(_evm_rest)), "private:/evm", chat_id=chat_id)
                elif cmd == "presign":
                    b.send(safe_text(safety_tools.presign_reply(rest)), "private:/presign", chat_id=chat_id)
                elif cmd == "drain":
                    b.send(safe_text(safety_tools.drain_reply(rest)), "private:/drain", chat_id=chat_id)
                elif cmd in ("admincheck", "scamcheck", "sendcheck", "sweeper", "approvals"):
                    _p12_fn = getattr(safety_tools, cmd + "_reply")
                    b.send(safety_tools.phase12_dm_text(_p12_fn(rest)), f"private:/{cmd}", chat_id=chat_id)
                elif cmd == "nftcheck":
                    b.send(safe_text(safety_tools.nftcheck_reply(rest)), "private:/nftcheck", chat_id=chat_id)
                elif cmd == "meet":
                    b.send(safe_text(safety_tools.meet_reply(rest)), "private:/meet", chat_id=chat_id)
                elif cmd == "repocheck":
                    b.send(safe_text(safety_tools.repocheck_reply(rest)), "private:/repocheck", chat_id=chat_id)
                elif cmd == "locks":
                    b.send(safe_text(safety_tools.locks_reply(rest)), "private:/locks", chat_id=chat_id)
                elif cmd == "hlwallet":
                    b.send(safe_text(safety_tools.hlwallet_reply(rest)), "private:/hlwallet", chat_id=chat_id)
                elif cmd == "copytrap":
                    b.send(safe_text(safety_tools.copytrap_reply(rest)), "private:/copytrap", chat_id=chat_id)
                elif cmd == "polycheck":
                    b.send(safe_text(safety_tools.polycheck_reply(rest)), "private:/polycheck", chat_id=chat_id)
                elif cmd == "airdrop":
                    b.send(safe_text(safety_tools.airdrop_reply(rest)), "private:/airdrop", chat_id=chat_id)
                elif cmd == "bridge":
                    b.send(safe_text(safety_tools.bridge_reply(rest)), "private:/bridge", chat_id=chat_id)
                elif cmd == "nonce":
                    # Phase 16: full untruncated DM text goes to the Stop! guard; plain text reply
                    b.send(safe_text(safety_tools.nonce_reply(rest or "")), "private:/nonce", chat_id=chat_id)
                else:
                    b.send(safe_text(safety_tools.sandwich_reply(rest)), "private:/sandwich", chat_id=chat_id)
            except Exception as e:
                b.log("p8c_dm_error", cmd=cmd, error=b.redact(f"{type(e).__name__}: {e}"))
                b.send("🛡️ Couldn't finish that check right now. Please try again in a minute.", f"private:/{cmd}", chat_id=chat_id)
        if getattr(b, "DRY_RUN", False):
            _run_p8c_dm()
        else:
            _cb_pool.submit(_run_p8c_dm)
        b.log("p8c_cmd", cmd=cmd, where="private", user_id=uid)
        return True
    if cmd in ("brandwatch", "impersonation"):
        mark_dm(uid, True)
        # Private admin-only review — NEVER posts to group or X
        is_adm = False
        try:
            is_adm = uid in (b.admin_ids() if hasattr(b, "admin_ids") else set())
        except Exception:
            is_adm = False
        if not is_adm:
            b.send("🛡️ /brandwatch is an admin-only private review tool.", f"private:/{cmd}:denied", chat_id=chat_id)
            return True
        if not _rate_ok(uid, 5): return True
        def _run_bw_dm():
            try:
                import safety_tools
                txt = safety_tools.brandwatch_reply()
                b.send(safe_text(txt), f"private:/{cmd}", chat_id=chat_id)
            except Exception as e:
                b.log("brandwatch_dm_error", error=b.redact(f"{type(e).__name__}: {e}"))
                b.send("🛡️ Couldn't run Impersonation Watch right now. Please try again in a minute.", f"private:/{cmd}", chat_id=chat_id)
        if getattr(b, "DRY_RUN", False):
            _run_bw_dm()
        else:
            _cb_pool.submit(_run_bw_dm)
        b.log("brandwatch_cmd", cmd=cmd, where="private", user_id=uid)
        return True
    if cmd == "early":
        mark_dm(uid, True)
        if not _rate_ok(uid, 5): return True
        def _run_early_dm():
            try:
                import safety_tools, features
                txt, e_info = safety_tools.early_full(rest, features.resolve)
                safe_full = safe_text(txt)
                sent_card = False
                if e_info is not None and hasattr(b, "send_photos"):
                    png_path = None
                    try:
                        import tempfile, phase8b_cards
                        fd, png_path = tempfile.mkstemp(prefix="ccat_early_dm_", suffix=".png")
                        os.close(fd)
                        phase8b_cards.render_early_card(e_info, png_path)
                        if len(safe_full) <= 1024:
                            r = b.send_photos([png_path], "private:/early", caption=safe_full, chat_id=chat_id)
                            sent_card = bool(r and r.get("ok"))
                        else:
                            cap = "👀 Early Buyers · $" + f"{e_info['symbol']} · {e_info['verdict_label']} · costcocat.com"
                            r = b.send_photos([png_path], "private:/early:card", caption=safe_text(cap)[:1024], chat_id=chat_id)
                            if r and r.get("ok"):
                                b.send(safe_full, "private:/early", chat_id=chat_id)
                                sent_card = True
                    except Exception as pe:
                        b.log("early_card_fallback", where="private", error=f"{type(pe).__name__}: {pe}")
                    finally:
                        if png_path and os.path.exists(png_path):
                            try: os.remove(png_path)
                            except OSError: pass
                if not sent_card:
                    b.send(safe_full, "private:/early", chat_id=chat_id)
            except Exception as e:
                b.log("early_dm_error", error=b.redact(f"{type(e).__name__}: {e}"))
                b.send("🛡️ Couldn't finish that Early Buyers check right now. Please try again in a minute.", "private:/early", chat_id=chat_id)
        if getattr(b, "DRY_RUN", False):
            _run_early_dm()
        else:
            _cb_pool.submit(_run_early_dm)
        b.log("p8b_cmd", cmd="early", where="private", user_id=uid)
        return True
    if cmd in ("hype", "socials", "trackrecord"):
        mark_dm(uid, True)
        if not _rate_ok(uid, 5): return True
        def _run_p8a_dm():
            try:
                import safety_tools, features
                if cmd == "socials":
                    txt = safety_tools.socials_reply(rest, features.resolve)
                    b.send(safe_text(txt), "private:/socials", chat_id=chat_id)
                elif cmd == "hype":
                    txt, h_info = safety_tools.hype_full(rest, features.resolve)
                    safe_full = safe_text(txt)
                    sent_card = False
                    if h_info is not None and hasattr(b, "send_photos"):
                        png_path = None
                        try:
                            import tempfile, phase8a_cards
                            fd, png_path = tempfile.mkstemp(prefix="ccat_hype_dm_", suffix=".png")
                            os.close(fd)
                            phase8a_cards.render_hype_card(h_info, png_path)
                            if len(safe_full) <= 1024:
                                r = b.send_photos([png_path], "private:/hype", caption=safe_full, chat_id=chat_id)
                                sent_card = bool(r and r.get("ok"))
                            else:
                                cap = "📣 Is This Hype Paid? · $" + f"{h_info['symbol']} · {h_info['verdict_label']} · costcocat.com"
                                r = b.send_photos([png_path], "private:/hype:card", caption=safe_text(cap)[:1024], chat_id=chat_id)
                                if r and r.get("ok"):
                                    b.send(safe_full, "private:/hype", chat_id=chat_id)
                                    sent_card = True
                        except Exception as pe:
                            b.log("hype_card_fallback", where="private", error=f"{type(pe).__name__}: {pe}")
                        finally:
                            if png_path and os.path.exists(png_path):
                                try: os.remove(png_path)
                                except OSError: pass
                    if not sent_card:
                        b.send(safe_full, "private:/hype", chat_id=chat_id)
                else:
                    txt, tr_info = safety_tools.trackrecord_full(rest)
                    safe_full = safe_text(txt)
                    sent_card = False
                    if tr_info is not None and hasattr(b, "send_photos"):
                        png_path = None
                        try:
                            import tempfile, phase8a_cards
                            fd, png_path = tempfile.mkstemp(prefix="ccat_tr_dm_", suffix=".png")
                            os.close(fd)
                            phase8a_cards.render_track_record_card(tr_info, png_path)
                            if len(safe_full) <= 1024:
                                r = b.send_photos([png_path], "private:/trackrecord", caption=safe_full, chat_id=chat_id)
                                sent_card = bool(r and r.get("ok"))
                            else:
                                cap = f"📊 Costco Cat Safety Track Record (Last {tr_info['days']} Days) · costcocat.com"
                                r = b.send_photos([png_path], "private:/trackrecord:card", caption=safe_text(cap)[:1024], chat_id=chat_id)
                                if r and r.get("ok"):
                                    b.send(safe_full, "private:/trackrecord", chat_id=chat_id)
                                    sent_card = True
                        except Exception as pe:
                            b.log("trackrecord_card_fallback", where="private", error=f"{type(pe).__name__}: {pe}")
                        finally:
                            if png_path and os.path.exists(png_path):
                                try: os.remove(png_path)
                                except OSError: pass
                    if not sent_card:
                        b.send(safe_full, "private:/trackrecord", chat_id=chat_id)
            except Exception as e:
                b.log("p8a_dm_error", cmd=cmd, error=b.redact(f"{type(e).__name__}: {e}"))
                b.send("🛡️ Couldn't finish that check right now. Please try again in a minute.", f"private:/{cmd}", chat_id=chat_id)
        if getattr(b, "DRY_RUN", False):
            _run_p8a_dm()
        else:
            _cb_pool.submit(_run_p8a_dm)
        b.log("p8a_cmd", cmd=cmd, where="private", user_id=uid)
        return True
    if cmd in ("exit", "fresh", "launchcheck"):
        mark_dm(uid, True)
        if not _rate_ok(uid, 5): return True
        def _run_p7c_dm():
            import safety_tools, features
            try:
                if cmd == "exit":
                    txt = safety_tools.exit_reply(rest, features.resolve)
                elif cmd == "fresh":
                    txt = safety_tools.fresh_reply(rest, features.resolve)
                else:
                    txt = safety_tools.launchcheck_reply(rest)
            except Exception as e:
                b.log("p7c_dm_error", cmd=cmd, error=b.redact(f"{type(e).__name__}: {e}"))
                txt = "Couldn't run that check right now. Please try again in a minute."
            b.send(safe_text(txt)[:4096], f"private:/{cmd}", chat_id=chat_id)
        _cb_pool.submit(_run_p7c_dm)
        return True
    if cmd in ("fund", "map", "poison"):
        mark_dm(uid, True)
        if not _rate_ok(uid, 5): return True
        def _run_p7_dm():
            import safety_tools
            try:
                if cmd == "fund":
                    import features
                    txt = safety_tools.fund_reply(rest, features.resolve)
                    b.send(safe_text(txt), "private:/fund", chat_id=chat_id)
                elif cmd == "poison":
                    txt = safety_tools.poison_reply(rest)
                    b.send(safe_text(txt), "private:/poison", chat_id=chat_id)
                elif cmd == "map":
                    import features
                    txt, map_info = safety_tools.map_full(rest, features.resolve)
                    safe_full = safe_text(txt)
                    sent_card = False
                    if map_info is not None and hasattr(b, "send_photos"):
                        png_path = None
                        try:
                            import tempfile, phase7_cards
                            fd, png_path = tempfile.mkstemp(prefix="ccat_map_", suffix=".png")
                            os.close(fd)
                            phase7_cards.render_cluster_map_card(map_info, png_path)
                            if len(safe_full) <= 1024:
                                r = b.send_photos([png_path], "private:/map", caption=safe_full, chat_id=chat_id)
                                sent_card = bool(r and r.get("ok"))
                            else:
                                cap = f"🫧 Holder Cluster Map · ${map_info['symbol']} · {map_info['verdict_label']} · costcocat.com"
                                r = b.send_photos([png_path], "private:/map:card", caption=safe_text(cap)[:1024], chat_id=chat_id)
                                if r and r.get("ok"):
                                    b.send(safe_full, "private:/map", chat_id=chat_id)
                                    sent_card = True
                        except Exception as pe:
                            b.log("map_card_fallback", where="private", error=f"{type(pe).__name__}: {pe}")
                        finally:
                            if png_path and os.path.exists(png_path):
                                try: os.remove(png_path)
                                except OSError: pass
                    if not sent_card:
                        b.send(safe_full, "private:/map", chat_id=chat_id)
            except Exception as e:
                b.log("p7_dm_error", cmd=cmd, error=b.redact(f"{type(e).__name__}: {e}"))
                b.send("🛡️ Couldn't finish that check right now. Please try again in a minute.", f"private:/{cmd}", chat_id=chat_id)
        if getattr(b, "DRY_RUN", False):
            _run_p7_dm()
        else:
            _cb_pool.submit(_run_p7_dm)
        b.log("p7_cmd", cmd=cmd, where="private", user_id=uid)
        return True
    if cmd not in CMDS:
        b.log("private_message_ignored", user_id=uid, cmd=cmd); return False
    mark_dm(uid, True)            # they messaged us privately, so DMs can reach them
    if not _rate_ok(uid, 3): return True
    def _wb_job():
        try:
            txt = dispatch(uid, cmd, rest, private=True)
        except Exception as e:
            b.log("watch_error", cmd=cmd, error=b.redact(f"{type(e).__name__}: {e}"))
            txt = "📬 Watch Bot couldn't do that right now. Please try again in a minute."
        b.send(safe_text(txt), f"private:/{cmd}", chat_id=chat_id)
        b.log("watch_cmd", cmd=cmd, where="private", user_id=uid)
    _offload(b, _wb_job, lambda: b.send("⏳ The bot is busy right now. Please try again in a minute.", f"private:/{cmd}:busy", chat_id=chat_id), uid=uid)
    return True

# ---------------- inline button callbacks ----------------
def handle_callback(b, cq):
    """Handle Telegram inline keyboard callback_query taps from Watch Bot DM alerts."""
    cq_id = cq.get("id")
    frm = cq.get("from") or {}
    uid = frm.get("id") or 0
    msg = cq.get("message") or {}
    chat_id = (msg.get("chat") or {}).get("id") or uid
    data = (cq.get("data") or "").strip()

    def _ack(text=""):
        if not cq_id:
            return
        try:
            b.act("answerCallbackQuery", "watch_callback_ack", callback_query_id=cq_id, text=text[:180])
        except Exception:
            pass

    if not uid or not data.startswith("wb:"):
        _ack()
        return False
    mark_dm(uid, True)
    parts = data.split(":", 2)
    if len(parts) != 3:
        _ack("Unknown button.")
        return False
    _, action, arg = parts

    if action == "unwatch":
        if not arg.isdigit():
            _ack("Invalid watch ID.")
            return True
        wid = int(arg)
        with _lock, db() as con:
            row = con.execute("SELECT * FROM watches WHERE id=? AND user_id=?", (wid, int(uid))).fetchone()
            if not row:
                _ack("Already removed.")
                b.send("📬 That token is already off your watch list.", "callback:unwatch:missing", chat_id=chat_id)
                return True
            con.execute("DELETE FROM watches WHERE id=?", (wid,))
            con.execute("DELETE FROM alerts WHERE watch_id=?", (wid,))
        name = clean(row["label"] or "") or (("$" + row["symbol"]) if row["symbol"] else short(row["mint"]))
        _ack(f"Stopped watching {name}")
        b.send(safe_text(f"📭 Stopped watching {name} ({short(row['mint'])}). See /watchlist anytime."), "callback:unwatch", chat_id=chat_id)
        b.log("watch_callback", cb_action="unwatch", user_id=uid, watch_id=wid)
        return True

    if action == "unwatchw":
        if not arg.isdigit():
            _ack("Invalid wallet watch ID.")
            return True
        wid = int(arg)
        with _lock, db() as con:
            row = con.execute("SELECT * FROM wallet_watches WHERE id=? AND user_id=?", (wid, int(uid))).fetchone()
            if not row:
                _ack("Already removed.")
                b.send("👛 That wallet is already off your watch list.", "callback:unwatchw:missing", chat_id=chat_id)
                return True
            con.execute("DELETE FROM wallet_watches WHERE id=?", (wid,))
            con.execute("DELETE FROM wallet_alerts WHERE watch_id=?", (wid,))
        name = clean(row["label"] or "") or short(row["wallet"])
        _ack(f"Stopped watching {name}")
        b.send(safe_text(f"📭 Stopped watching wallet {name} ({short(row['wallet'])}). See /watchlist anytime."), "callback:unwatchw", chat_id=chat_id)
        b.log("watch_callback", cb_action="unwatchw", user_id=uid, watch_id=wid)
        return True

    if action == "check":
        if not SOL_MINT.match(arg):
            _ack("Invalid token address.")
            return True
        if not _rate_ok(uid, 5):   # full audit Jan 1 2027: callback buttons are rate-limited too
            _ack("Please wait a few seconds.")
            return True
        _ack("Running /check…")
        def _wb_job():
            try:
                import features
                txt, _, _ = features.check_reply(arg)
            except Exception as e:
                b.log("watch_callback_error", cb_action="check", error=b.redact(f"{type(e).__name__}: {e}"))
                txt = "🔍 Couldn't run /check right now. Please try again in a minute."
            b.send(safe_text(txt), "callback:check", chat_id=chat_id)
            b.log("watch_callback", cb_action="check", user_id=uid, mint=arg)
        _offload(b, _wb_job, lambda: b.send("⏳ The bot is busy right now. Please try again in a minute.", "callback:check:busy", chat_id=chat_id), uid=uid)
        return True

    if action == "bundle":
        if not SOL_MINT.match(arg):
            _ack("Invalid token address.")
            return True
        if not _rate_ok(uid, 5):   # full audit Jan 1 2027: callback buttons are rate-limited too
            _ack("Please wait a few seconds.")
            return True
        _ack("Running /bundle…")
        def _wb_job():
            try:
                import safety_tools, features
                txt = safety_tools.bundle_reply(arg, features.resolve)
            except Exception as e:
                b.log("watch_callback_error", cb_action="bundle", error=b.redact(f"{type(e).__name__}: {e}"))
                txt = "📦 Couldn't run /bundle right now. Please try again in a minute."
            b.send(safe_text(txt), "callback:bundle", chat_id=chat_id)
            b.log("watch_callback", cb_action="bundle", user_id=uid, mint=arg)
        _offload(b, _wb_job, lambda: b.send("⏳ The bot is busy right now. Please try again in a minute.", "callback:bundle:busy", chat_id=chat_id), uid=uid)
        return True

    if action == "wallet":
        if not SOL_MINT.match(arg):
            _ack("Invalid wallet address.")
            return True
        if not _rate_ok(uid, 5):   # full audit Jan 1 2027: callback buttons are rate-limited too
            _ack("Please wait a few seconds.")
            return True
        _ack("Running /wallet…")
        def _wb_job():
            try:
                import safety_tools
                txt = safety_tools.wallet_reply(arg)
            except Exception as e:
                b.log("watch_callback_error", cb_action="wallet", error=b.redact(f"{type(e).__name__}: {e}"))
                txt = "👛 Couldn't run /wallet right now. Please try again in a minute."
            b.send(safe_text(txt), "callback:wallet", chat_id=chat_id)
            b.log("watch_callback", cb_action="wallet", user_id=uid, wallet=arg)
        _offload(b, _wb_job, lambda: b.send("⏳ The bot is busy right now. Please try again in a minute.", "callback:wallet:busy", chat_id=chat_id), uid=uid)
        return True

    _ack("Unknown action.")
    return False

# ---------------- daily DM watch digest ----------------
def build_digest(uid, market=None):
    rows = list_watches(uid)
    wrows = list_wallet_watches(uid)
    if not rows and not wrows:
        return None
    mk = market if market is not None else (fetch_market([r["mint"] for r in rows]) if rows else {})
    lines = [f"🗞️ Costco Cat Daily Watch Summary ({pt_date()}) 🐾", ""]
    if rows:
        lines.append(f"📊 Watched Tokens ({len(rows)}/{MAX_PER_USER}):")
        for i, r in enumerate(rows, 1):
            m = mk.get(r["mint"]) or {}
            name = clean(r.get("label") or "") or (("$" + r["symbol"]) if r.get("symbol") else short(r["mint"]))
            price = m.get("price") if m.get("price") is not None else r.get("last_price")
            liq = m.get("liq") if m.get("found") else r.get("last_liq")
            ch = ""
            if price is not None and r.get("base_price"):
                ch = f" ({(price - r['base_price']) / r['base_price'] * 100:+.0f}%)"
            lines.append(f"{i}. {name} · price {price_fmt(price)}{ch} · liq {usd(liq)}")
    if wrows:
        if rows:
            lines.append("")
        lines.append(f"👛 Watched Wallets ({len(wrows)}/{MAX_WALLETS_PER_USER}):")
        for i, wr in enumerate(wrows, 1):
            name = clean(wr.get("label") or "") or short(wr["wallet"])
            toks = json.loads(wr["last_tokens"]) if wr.get("last_tokens") else {}
            lines.append(f"{i}. {name} ({short(wr['wallet'])}) · {sol_fmt(wr.get('last_sol'))} · {len(toks)} SPL token(s)")
    lines += ["", "Turn off daily summary: /watchdigest off · Manage: /watchlist", FOOTER]
    return safe_text("\n".join(lines))

def run_daily_digests(b, now_ts=None, dry=False):
    """Send 9:00 AM PT daily DM watch summary to opted-in users (at most once per PT calendar day)."""
    ts = now_ts if now_ts is not None else now()
    lt = time.localtime(ts)
    if lt.tm_hour < DIGEST_HOUR_PT:
        return []
    today = pt_date(ts)
    with db() as con:
        users = [dict(r) for r in con.execute(
            "SELECT * FROM users WHERE COALESCE(digest_on,0)=1 AND COALESCE(paused,0)=0 AND COALESCE(last_digest_date,'')!=?",
            (today,))]
    if not users:
        return []
    all_mints = []
    user_watches = {}
    for u in users:
        uid = u["user_id"]
        rows = list_watches(uid)
        wrows = list_wallet_watches(uid)
        if rows or wrows:
            user_watches[uid] = (rows, wrows)
            all_mints.extend(r["mint"] for r in rows)
    if not user_watches:
        return []
    mk = fetch_market(all_mints) if all_mints else {}
    sent = []
    for uid in user_watches:
        text = build_digest(uid, market=mk)
        if not text:
            continue
        ok = True if dry else send_dm(b, uid, text)
        if ok and not dry:
            with _lock, db() as con:
                con.execute("UPDATE users SET last_digest_date=? WHERE user_id=?", (today, int(uid)))
        sent.append((uid, text))
        b.log("watch_digest", user_id=uid, date=today, delivered=ok, dry=dry)
    return sent

# ---------------- background watcher ----------------
def send_dm(b, uid, text, reply_markup=None):
    try:
        sig = inspect.signature(b.send)
        if reply_markup is not None and "reply_markup" in sig.parameters:
            res = b.send(text, "watch_alert", chat_id=int(uid), reply_markup=reply_markup)
        else:
            res = b.send(text, "watch_alert", chat_id=int(uid))
    except Exception:
        res = b.send(text, "watch_alert", chat_id=int(uid))
    ok = bool(res.get("ok"))
    mark_dm(uid, ok)
    return ok

def run_cycle(b, dry=False):
    """One watcher pass across tokens & wallets. Returns list of (user_id, text) alerts.
    Zero API calls when nothing is watched."""
    mints = active_mints()
    wallets = active_wallets()
    sent = []
    if not mints and not wallets:
        return sent

    if mints:
        market = fetch_market(mints)
        rc_cache = {}
        devsell_cache = {}
        with db() as con:
            rows = [dict(r) for r in con.execute(
                "SELECT w.* FROM watches w LEFT JOIN users u ON u.user_id=w.user_id WHERE COALESCE(u.paused,0)=0 ORDER BY w.id")]
        for w in rows:
            mk = market.get(w["mint"]) or {}
            if w["mint"] not in rc_cache:
                rc_cache[w["mint"]] = fetch_rugcheck(w["mint"])
                time.sleep(0.4)                        # gentle on RugCheck's free limit
            rc = rc_cache[w["mint"]]
            events, upd = detect(w, mk, rc)
            # Wave 7C #3: creator / top-holder sell alerts for watched tokens (once per mint per cycle)
            try:
                import phase7c_tools
                if w["mint"] not in devsell_cache:
                    devsell_cache[w["mint"]] = phase7c_tools.dev_sell_check(w["mint"])
                for _dk, _dt in devsell_cache[w["mint"]]:
                    if (_dk, _dt) not in events:
                        events.append((_dk, _dt))
            except Exception as e:
                b.log("dev_sell_check_error", mint=w["mint"], error=b.redact(f"{type(e).__name__}: {e}"))

            # Auto-feed severe catches into Red Flags review queue (never auto-posts)
            try:
                rf_rec = maybe_queue_red_flag(w, mk, rc, events, dry=dry)
                if rf_rec:
                    b.log("red_flag_watch_queued", mint=w["mint"], triggers=rf_rec["triggers"], dry=dry)
            except Exception as e:
                b.log("red_flag_queue_error", mint=w["mint"], error=b.redact(f"{type(e).__name__}: {e}"))

            fire, held_kinds = [], []
            with _lock, db() as con:
                for kind, t in events:
                    r = con.execute("SELECT sent_at FROM alerts WHERE watch_id=? AND kind=?", (w["id"], kind)).fetchone()
                    if r and now() - r[0] < ALERT_COOLDOWN:
                        held_kinds.append(kind)
                        continue
                    fire.append((kind, t))
                upd_now = _hold(upd, held_kinds + [k for k, _ in fire])   # fired baselines are saved after delivery
                if upd_now:
                    cols = ", ".join(f"{k}=?" for k in upd_now)
                    con.execute(f"UPDATE watches SET {cols} WHERE id=?", list(upd_now.values()) + [w["id"]])  # noqa: S608  # nosec B608 - column names are fixed detect() keys, values are bound
            if not fire:
                continue
            text = alert_text(w, fire, mk)
            kb = alert_keyboard(w["id"], w["mint"])
            ok = True if dry else send_dm(b, w["user_id"], text, reply_markup=kb)
            if not ok:   # audit round 4: a failed DM retries after ~15 minutes, not a full cooldown
                with _lock, db() as con:
                    for kind, _ in fire:
                        con.execute("INSERT OR REPLACE INTO alerts(watch_id,kind,sent_at) VALUES (?,?,?)",
                                    (w["id"], kind, now() - max(0, ALERT_COOLDOWN - 900)))
            if ok:
                with _lock, db() as con:
                    for kind, _ in fire:
                        con.execute("INSERT OR REPLACE INTO alerts(watch_id,kind,sent_at) VALUES (?,?,?)", (w["id"], kind, now()))
                    _held_cols = {c for hk in held_kinds for c in _baseline_keys(hk)}
                    fired_upd = {k: v for k, v in upd.items()
                                 if k not in _held_cols and any(k in _baseline_keys(fk) for fk, _ in fire)}
                    if fired_upd:
                        cols = ", ".join(f"{k}=?" for k in fired_upd)
                        con.execute(f"UPDATE watches SET {cols} WHERE id=?", list(fired_upd.values()) + [w["id"]])  # noqa: S608  # nosec B608 - column names are fixed detect() keys, values are bound
            sent.append((w["user_id"], text))
            b.log("watch_alert", user_id=w["user_id"], mint=w["mint"], kinds=[k for k, _ in fire], delivered=ok, dry=dry)

    if wallets:
        snap_cache = {}
        with db() as con:
            wrows = [dict(r) for r in con.execute(
                "SELECT w.* FROM wallet_watches w LEFT JOIN users u ON u.user_id=w.user_id WHERE COALESCE(u.paused,0)=0 ORDER BY w.id")]
        for w in wrows:
            if w["wallet"] not in snap_cache:
                snap_cache[w["wallet"]] = fetch_wallet_snapshot(w["wallet"])
                time.sleep(0.35)
            snap = snap_cache[w["wallet"]]
            events, upd = detect_wallet(w, snap)
            fire, held_kinds = [], []
            with _lock, db() as con:
                for kind, t in events:
                    r = con.execute("SELECT sent_at FROM wallet_alerts WHERE watch_id=? AND kind=?", (w["id"], kind)).fetchone()
                    if r and now() - r[0] < WALLET_ALERT_COOLDOWN:
                        held_kinds.append(kind)
                        continue
                    fire.append((kind, t))
                upd_now = _merge_tokens(_hold(upd, held_kinds + [k for k, _ in fire]), w, held_kinds + [k for k, _ in fire])
                if upd_now:
                    cols = ", ".join(f"{k}=?" for k in upd_now)
                    con.execute(f"UPDATE wallet_watches SET {cols} WHERE id=?", list(upd_now.values()) + [w["id"]])  # noqa: S608  # nosec B608 - column names are fixed detect() keys, values are bound
            if not fire:
                continue
            text = wallet_alert_text(w, fire, snap)
            kb = wallet_alert_keyboard(w["id"], w["wallet"])
            ok = True if dry else send_dm(b, w["user_id"], text, reply_markup=kb)
            if not ok:   # audit round 4: a failed DM retries after ~15 minutes, not a full cooldown
                with _lock, db() as con:
                    for kind, _ in fire:
                        con.execute("INSERT OR REPLACE INTO wallet_alerts(watch_id,kind,sent_at) VALUES (?,?,?)",
                                    (w["id"], kind, now() - max(0, WALLET_ALERT_COOLDOWN - 900)))
            if ok:
                with _lock, db() as con:
                    for kind, _ in fire:
                        con.execute("INSERT OR REPLACE INTO wallet_alerts(watch_id,kind,sent_at) VALUES (?,?,?)", (w["id"], kind, now()))
                    _held_cols = {c for hk in held_kinds for c in _baseline_keys(hk)}
                    fired_upd = {k: v for k, v in upd.items()
                                 if k not in _held_cols and any(k in _baseline_keys(fk) for fk, _ in fire)}
                    if "last_tokens" in upd:   # audit round 2: delivered mints advance, held mints keep old values
                        fired_upd["last_tokens"] = _merge_tokens(upd, w, held_kinds)["last_tokens"]
                    if fired_upd:
                        cols = ", ".join(f"{k}=?" for k in fired_upd)
                        con.execute(f"UPDATE wallet_watches SET {cols} WHERE id=?", list(fired_upd.values()) + [w["id"]])  # noqa: S608  # nosec B608 - column names are fixed detect() keys, values are bound
            sent.append((w["user_id"], text))
            b.log("watch_wallet_alert", user_id=w["user_id"], wallet=w["wallet"], kinds=[k for k, _ in fire], delivered=ok, dry=dry)

    with _lock, db() as con:
        con.execute("INSERT OR REPLACE INTO meta(k,v) VALUES ('last_cycle', ?)", (str(now()),))
        con.execute("INSERT OR REPLACE INTO meta(k,v) VALUES ('last_cycle_mints', ?)", (str(len(mints)),))
        con.execute("INSERT OR REPLACE INTO meta(k,v) VALUES ('last_cycle_wallets', ?)", (str(len(wallets)),))
    return sent

def _loop(b):
    b.log("watch_loop_started", every_seconds=CHECK_EVERY)
    last = 0
    while getattr(b, "RUNNING", True):
        try:
            if (active_mints() or active_wallets()) and now() - last >= CHECK_EVERY:
                last = now()
                run_cycle(b)
            run_daily_digests(b)
        except Exception as e:
            try: b.log("watch_loop_error", error=b.redact(f"{type(e).__name__}: {e}"))
            except Exception: pass
        try:                                   # Dec 29 2026: Bag Watch rides this loop (own 4-minute timer, no-op while off)
            import bag_watch_tg
            bag_watch_tg.maybe_cycle(b)
        except Exception as e:
            try: b.log("bag_watch_loop_error", error=b.redact(f"{type(e).__name__}: {e}"))
            except Exception: pass
        try:                                   # Dec 30 2026: Personal Alerts rides this loop (own timer, no-op while off)
            import personal_alerts_tg
            personal_alerts_tg.maybe_cycle(b)
        except Exception as e:
            try: b.log("personal_alerts_loop_error", error=b.redact(f"{type(e).__name__}: {e}"))
            except Exception: pass
        for _ in range(IDLE_POLL):
            if not getattr(b, "RUNNING", True): return
            time.sleep(1)

def start_loop(b):
    if _started[0] or getattr(b, "DRY_RUN", False):
        return False
    _started[0] = True
    threading.Thread(target=_loop, args=(b,), name="watch_bot", daemon=True).start()
    return True

def stats():
    with db() as con:
        n = con.execute("SELECT COUNT(*) FROM watches").fetchone()[0]
        nw = con.execute("SELECT COUNT(*) FROM wallet_watches").fetchone()[0]
        u = con.execute("SELECT COUNT(DISTINCT user_id) FROM (SELECT user_id FROM watches UNION SELECT user_id FROM wallet_watches)").fetchone()[0]
        a = con.execute("SELECT COUNT(*) FROM alerts").fetchone()[0]
        rf = con.execute("SELECT COUNT(*) FROM red_flag_queue_log").fetchone()[0]
        meta = {r[0]: r[1] for r in con.execute("SELECT k,v FROM meta")}
    return {"watches": n, "wallet_watches": nw, "users": u, "alert_records": a, "red_flag_queued": rf, "meta": meta}

if __name__ == "__main__":
    a = sys.argv[1:]
    if not a or a[0] in ("-h", "--help"): print(__doc__); sys.exit(0)
    if a[0] == "snapshot" and len(a) > 1:
        mk, rc = snapshot(a[1]); print(json.dumps({"market": mk, "rugcheck": rc}, indent=1, default=str))
    elif a[0] == "wallet" and len(a) > 1:
        print(json.dumps(fetch_wallet_snapshot(a[1]), indent=1, default=str))
    elif a[0] == "stats":
        print(json.dumps(stats(), indent=1))
    elif a[0] == "once":
        class B:
            RUNNING = True; DRY_RUN = True
            @staticmethod
            def redact(s): return str(s)
            @staticmethod
            def log(action, **kw): print(json.dumps({"action": action, **kw}))
        for uid, t in run_cycle(B, dry=True): print(f"--- would DM {uid}\n{t}\n")
