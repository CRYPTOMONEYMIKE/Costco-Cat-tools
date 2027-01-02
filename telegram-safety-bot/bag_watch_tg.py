#!/usr/bin/env python3
"""Bag Watch (/bagwatch) for the Costco Cat Telegram bot (Dec 29 2026). Holder perk.

A holder DMs the bot their PUBLIC Solana wallet address once (or taps "Watch My Bags" on /tools, which opens the DM
with /start bagwatch and asks for the address). Bag Watch reads the coins that wallet holds (Portfolio Rug-Exposure
Scan holdings reader + dust/spam filter), keeps the top ~10 by dollar value, and checks them on the Watch Bot's
4-minute loop. If a coin's pool loses a lot of its money, trading dries up, the mint or freeze control changes, or a
few wallets start holding more and more of it, the holder gets a private message in plain words with the evidence.
"/bagwatch stop" turns it off and deletes the stored wallet. Alerts have cooldowns and only repeat early if things get
worse (after the cooldown a problem that is still there is repeated). Dec 29 2026 review fixes: background work runs in
its own thread with a time budget and never blocks the Watch Bot loop; coins are checked oldest-first so every coin
gets its turn; alerts wait in a delivery queue until Telegram accepts them and are split so nothing is trimmed; stale
background results are dropped when a user stops or changes wallet (generation number).

Safety: public addresses only. Seed phrases, private keys and key files are refused before any network call, never
stored, never logged, and the pasted DM is deleted when possible.

Holder gate: the Telegram bot has no per-person holder check (no Telegram account is linked to a wallet), so the
gate checks the watched PUBLIC wallet itself: it must hold at least "min_ccat" $CCAT (read-only balance check).
Group admins are exempt. Turn off with "holders_only": false.

Config: config.json -> "bag_watch": {"mode": "off|admins|public", "holders_only": true, "min_ccat": 1000000,
"max_coins": 10, "min_value_usd": 1, "holdings_refresh_seconds": 3600, "check_every_seconds": 240,
"liq_drop_pct": 30, "volume_drop_pct": 80, "concentration_jump_points": 10, "alert_cooldown_seconds": 21600,
"max_users": 200}. Read on each use, no restart needed for settings.
"""
import json
import os
import re
import sqlite3
import sys
import threading
import time

import dm_waiting

HERE = os.path.dirname(os.path.abspath(__file__))
PS_DIR = os.environ.get("PORTFOLIO_SCAN_DIR") or "/workspace/tools/portfolio-scan"
if PS_DIR not in sys.path:
    sys.path.insert(0, PS_DIR)

CFG_PATH = os.path.join(HERE, "config.json")
DB_PATH = os.environ.get("BAG_WATCH_DB") or os.path.join(HERE, "bag_watch.sqlite")
CCAT_MINT = "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH"
BOT_USERNAME = "CostcopussycatCCAT_bot"
DEEP_LINK = "https://t.me/%s?start=bagwatch" % BOT_USERNAME
COMMANDS = ("bagwatch", "bagguard", "watchbags")
MENU_BUTTON = {"text": "\U0001F392 Watch My Bags", "callback_data": "bagwatch:open"}
NFA = "\u26A0\uFE0F NFA. Automated alert from free public data. Always check on-chain before acting. Never share your seed phrase."

DEFAULTS = {
    "mode": "off",
    "holders_only": True,
    "min_ccat": 1000000,
    "max_coins": 10,
    "min_value_usd": 1.0,
    "holdings_refresh_seconds": 3600,
    "check_every_seconds": 240,
    "liq_drop_pct": 30.0,
    "volume_drop_pct": 80.0,
    "concentration_jump_points": 10.0,
    "alert_cooldown_seconds": 21600,
    "max_users": 200,
    "max_mints_per_cycle": 150,
    "user_cooldown_seconds": 10,
    "cycle_budget_seconds": 150,     # review #4: a pass stops starting new network work after this
    "refresh_users_per_cycle": 15,   # review #4: hourly holdings refreshes are spread over passes
    "admin_slots": 10,               # review #21: admins can still start when max_users is reached
}
SKIP_MINTS = {
    "So11111111111111111111111111111111111111112",   # wrapped SOL / native SOL
    "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",  # USDC
    "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB",  # USDT
    "2b1kV6DkPAnxd5ixfnxCpjxmKwqjjaYmCZfHsFu24GXo",  # PYUSD (review #20: other stablecoins)
    "HzwqbKZw8HxMN6bF2yFZNrht3c2iXXzpKcFu7uBEDKtr",  # EURC
    "USDSwr9ApdHk5bvJKMjzff41FfuX8bSxdKcR81vTwcA",   # USDS
    "9zNQRsGLjNKwCUU5Gq5LR8beUCPzQMVMqKAi3SSZh54u",  # FDUSD
    "A1KLoBrKBde8Ty9qtNQUtq3C2ortoC3u7twggz7sEto6",  # USDY
    "7kbnvuGBxxj8AG9qp8Scn56muWGaRaFqxg1FsRp3PaFT",  # UXD
}
MAX_PRICED_MINTS = 300       # review #12: price every non-skipped holding up to this many (10 batches of 30)
AWAIT_SECONDS = 1800        # how long the bot waits for a pasted address after the prompt
MAX_TG_UNITS = 3900          # review #6: alert messages stay under Telegram's 4,096 UTF-16 limit
OUTBOX_MAX_AGE = 24 * 3600   # undelivered alerts are dropped after a day
MAX_SETUP_JOBS = 3           # review #18: wallet setups running at once (others get "busy")
RUG_CACHE_SECONDS = 900      # RugCheck results reused for 15 min across passes
GROUP_REPLY_COOLDOWN = 30    # review #15

# Test hooks (None = real network / real clock)
HOLDINGS_FN = None          # wallet -> list of holdings dicts
MARKET_FN = None            # mints -> {mint: market}
RUG_FN = None               # mint -> rugcheck summary
CCAT_FN = None              # wallet -> ccat ui amount
CLOCK = time.time
SYNC = False

_lock = threading.RLock()
_cool = {}
_cycle_lock = threading.Lock()
_last_cycle = [0.0]
_rug_cache = {}              # mint -> (time, summary)
_rug_backoff = [0.0]         # RugCheck 429: no calls until this time
_mk_backoff = [0.0]          # DexScreener 429: no calls until this time
_setup_jobs = [0]
_db_ready = {}               # DB_PATH -> True once the schema/migrations ran


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            c.update(json.load(f).get("bag_watch") or {})
    except Exception as e:
        sys.stderr.write("bag_watch config read failed: %s\n" % type(e).__name__)
    return c


def mode():
    return str(cfg().get("mode", "off")).lower()


def is_on():
    """True while Bag Watch is public (the /tools menu shows its button only then)."""
    return mode() == "public"


def handles(cmd):
    return cmd in COMMANDS and mode() != "off"


# ---------------- secret guard (Portfolio Scan guard) ----------------
def _inputs():
    from pscan import inputs as I
    return I


def classify(text):
    """'secret' | 'wallet' | 'empty' | 'invalid', plus the wallet. Secrets are checked on the full text first."""
    text = (text or "").strip()
    if not text:
        return "empty", None
    try:
        r = _inputs().parse_input(text[:20000])
    except Exception:
        return ("secret", None) if (len(text.split()) >= 12 or len(text) >= 64) else ("invalid", None)
    if r.get("kind") == "secret":
        return "secret", None
    if r.get("kind") == "wallet":
        return "wallet", r.get("wallet")
    return "invalid", None


def is_secret(text):
    return classify(text)[0] == "secret"


LOG_CMD_RE = re.compile(r"(?i)^\s*/(?:bagwatch|bagguard|watchbags|start)(?:@\w+)?(?:\s|$)")


def redact_for_log(text):
    """Redacted copy for logs if this is a Bag Watch line carrying a secret, else None. Never returns the secret."""
    s = str(text or "")
    m = LOG_CMD_RE.match(s)
    if m and is_secret(s[m.end():]):
        return s[:m.end()].strip() + " [redacted potential secret]"
    if not s.lstrip().startswith("/") and is_secret(s):
        return "[redacted potential secret]"
    return None


# ---------------- database ----------------
SCHEMA = """
CREATE TABLE IF NOT EXISTS bw_users (
  user_id INTEGER PRIMARY KEY,
  wallet TEXT,
  active INTEGER DEFAULT 0,
  awaiting_until REAL DEFAULT 0,
  added_at REAL,
  holdings_at REAL DEFAULT 0,
  dm_fails INTEGER DEFAULT 0,
  paused INTEGER DEFAULT 0,
  is_admin INTEGER DEFAULT 0,
  gen INTEGER DEFAULT 0,
  refresh_retry_at REAL DEFAULT 0,
  ccat_fails INTEGER DEFAULT 0,
  paused_reason TEXT,
  limited INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS bw_coins (
  user_id INTEGER NOT NULL,
  mint TEXT NOT NULL,
  symbol TEXT,
  value_usd REAL,
  base_liq REAL, last_liq REAL,
  base_vol REAL, last_vol REAL,
  base_txns REAL,
  mint_auth TEXT, freeze_auth TEXT, auth_known INTEGER DEFAULT 0,
  base_conc REAL, last_conc REAL,
  checked_at REAL DEFAULT 0,
  miss_count INTEGER DEFAULT 0,
  PRIMARY KEY (user_id, mint)
);
CREATE TABLE IF NOT EXISTS bw_alerts (
  user_id INTEGER NOT NULL, mint TEXT NOT NULL, kind TEXT NOT NULL,
  sent_at REAL NOT NULL, level REAL,
  PRIMARY KEY (user_id, mint, kind)
);
CREATE TABLE IF NOT EXISTS bw_setup (
  user_id INTEGER PRIMARY KEY,
  token INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS bw_seq (
  id INTEGER PRIMARY KEY CHECK (id=1),
  n INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS bw_outbox (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL, gen INTEGER NOT NULL, text TEXT NOT NULL,
  created_at REAL NOT NULL, next_try REAL DEFAULT 0, attempts INTEGER DEFAULT 0
);
"""
SCHEMA_VERSION = 2
# review #19: columns added after v1 (ALTER TABLE for databases made by v1)
_MIGRATIONS = (
    ("bw_users", "gen", "ALTER TABLE bw_users ADD COLUMN gen INTEGER DEFAULT 0"),
    ("bw_users", "refresh_retry_at", "ALTER TABLE bw_users ADD COLUMN refresh_retry_at REAL DEFAULT 0"),
    ("bw_users", "ccat_fails", "ALTER TABLE bw_users ADD COLUMN ccat_fails INTEGER DEFAULT 0"),
    ("bw_users", "paused_reason", "ALTER TABLE bw_users ADD COLUMN paused_reason TEXT"),
    ("bw_users", "limited", "ALTER TABLE bw_users ADD COLUMN limited INTEGER DEFAULT 0"),
    ("bw_coins", "checked_at", "ALTER TABLE bw_coins ADD COLUMN checked_at REAL DEFAULT 0"),
    ("bw_coins", "miss_count", "ALTER TABLE bw_coins ADD COLUMN miss_count INTEGER DEFAULT 0"),
)


class _Closing(sqlite3.Connection):
    def __exit__(self, *exc):
        try:
            return super().__exit__(*exc)
        finally:
            self.close()


COIN_UPDATE_COLUMNS = frozenset(["symbol", "value_usd", "base_liq", "last_liq", "base_vol", "last_vol", "base_txns",
                                "mint_auth", "freeze_auth", "auth_known", "base_conc", "last_conc"])


# Fixed statements (column names are never built from data).
_COIN_UPDATE_SQL = {
    "symbol": "UPDATE bw_coins SET symbol=? WHERE user_id=? AND mint=?",
    "value_usd": "UPDATE bw_coins SET value_usd=? WHERE user_id=? AND mint=?",
    "base_liq": "UPDATE bw_coins SET base_liq=? WHERE user_id=? AND mint=?",
    "last_liq": "UPDATE bw_coins SET last_liq=? WHERE user_id=? AND mint=?",
    "base_vol": "UPDATE bw_coins SET base_vol=? WHERE user_id=? AND mint=?",
    "last_vol": "UPDATE bw_coins SET last_vol=? WHERE user_id=? AND mint=?",
    "base_txns": "UPDATE bw_coins SET base_txns=? WHERE user_id=? AND mint=?",
    "mint_auth": "UPDATE bw_coins SET mint_auth=? WHERE user_id=? AND mint=?",
    "freeze_auth": "UPDATE bw_coins SET freeze_auth=? WHERE user_id=? AND mint=?",
    "auth_known": "UPDATE bw_coins SET auth_known=? WHERE user_id=? AND mint=?",
    "base_conc": "UPDATE bw_coins SET base_conc=? WHERE user_id=? AND mint=?",
    "last_conc": "UPDATE bw_coins SET last_conc=? WHERE user_id=? AND mint=?",
}


def _init_db(con):
    """Schema + migrations once per process (review #19), owner-only file, secure_delete (review #1)."""
    con.executescript(SCHEMA)
    for table, col, sql in _MIGRATIONS:
        cols = {r[1] for r in con.execute("PRAGMA table_info(%s)" % table)}  # noqa: S608 # nosec B608 - fixed table names
        if col not in cols:
            con.execute(sql)
    # review #1: one-time cleanup of wallets left behind by v1 "stop" (inactive rows kept the address)
    con.execute("DELETE FROM bw_coins WHERE user_id IN (SELECT user_id FROM bw_users WHERE active=0)")
    con.execute("DELETE FROM bw_alerts WHERE user_id IN (SELECT user_id FROM bw_users WHERE active=0)")
    con.execute("DELETE FROM bw_users WHERE active=0 AND (awaiting_until IS NULL OR awaiting_until < ?)", (time.time(),))
    con.execute("UPDATE bw_users SET wallet=NULL WHERE active=0")
    con.execute("PRAGMA user_version=%d" % SCHEMA_VERSION)
    con.commit()
    try:
        os.chmod(DB_PATH, 0o600)
    except OSError as e:
        sys.stderr.write("bag_watch: chmod failed: %s\n" % type(e).__name__)


def db():
    new = not os.path.exists(DB_PATH)
    if new:
        fd = os.open(DB_PATH, os.O_CREAT | os.O_RDWR, 0o600)   # review #19: owner-only from the start
        os.close(fd)
    con = sqlite3.connect(DB_PATH, timeout=15, factory=_Closing)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA secure_delete=ON")
    if not _db_ready.get(DB_PATH) or new:
        with _lock:
            _init_db(con)
            _db_ready[DB_PATH] = True
    return con


def user_state(uid):
    with db() as con:
        r = con.execute("SELECT * FROM bw_users WHERE user_id=?", (int(uid),)).fetchone()
        return dict(r) if r else None


def watched_coins(uid):
    with db() as con:
        return [dict(r) for r in con.execute(
            "SELECT * FROM bw_coins WHERE user_id=? ORDER BY value_usd DESC", (int(uid),))]


# ---------------- data sources ----------------
def _f(x):
    try:
        v = float(x)
        return v if v == v else None
    except Exception:
        return None


def fetch_holdings(wallet):
    if HOLDINGS_FN is not None:
        return HOLDINGS_FN(wallet)
    from pscan import net as N
    return N.make_rpc_holdings()(wallet)


def fetch_market(mints):
    """{mint: {price, liq, vol24, txns24, symbol}} summed across Solana pairs where the mint is the base token."""
    if MARKET_FN is not None:
        return MARKET_FN(mints)
    import requests
    out = {}
    mints = list(dict.fromkeys(mints))
    for i in range(0, len(mints), 30):
        chunk = mints[i:i + 30]
        if time.time() < _mk_backoff[0]:
            pairs = None
        else:
            try:
                r = requests.get("https://api.dexscreener.com/tokens/v1/solana/" + ",".join(chunk), timeout=12,
                                 headers={"User-Agent": "CostcoCatBot/bagwatch"})
                if r.status_code == 429:
                    _mk_backoff[0] = time.time() + 120   # review #4: back off instead of hammering
                pairs = r.json() if r.status_code == 200 else None
            except Exception:
                pairs = None
        if not isinstance(pairs, list):
            for m in chunk:
                out[m] = {"error": True}
            continue
        for p in pairs:
            if not isinstance(p, dict) or p.get("chainId") != "solana":
                continue
            m = (p.get("baseToken") or {}).get("address")
            if m not in chunk:
                continue
            # review #8: a missing field stays unknown (None), it is never turned into 0
            liq = _f((p.get("liquidity") or {}).get("usd"))
            price = _f(p.get("priceUsd"))
            vol = _f((p.get("volume") or {}).get("h24"))
            t = (p.get("txns") or {}).get("h24")
            txns = None
            if isinstance(t, dict) and (_f(t.get("buys")) is not None or _f(t.get("sells")) is not None):
                txns = (_f(t.get("buys")) or 0.0) + (_f(t.get("sells")) or 0.0)
            o = out.setdefault(m, {"price": None, "liq": None, "vol24": None, "txns24": None, "top_liq": -1.0,
                                   "symbol": (p.get("baseToken") or {}).get("symbol"), "found": True})
            for k, v in (("liq", liq), ("vol24", vol), ("txns24", txns)):
                if v is not None:
                    o[k] = (o[k] or 0.0) + v
            if price is not None and (liq or 0.0) >= o["top_liq"]:
                o["price"], o["top_liq"] = price, (liq or 0.0)
        time.sleep(0.25)
    for m in mints:
        out.setdefault(m, {"price": None, "liq": None, "vol24": None, "txns24": None, "symbol": None, "found": False})
    return out


GT_FN = None                 # test hook: mint -> market dict or None


def fetch_market_gt(mint):
    """review #8: GeckoTerminal single-token lookup, used when DexScreener no longer lists a watched coin."""
    if GT_FN is not None:
        return GT_FN(mint)
    if MARKET_FN is not None:   # tests with a fake market never reach the real GeckoTerminal
        return None
    import requests
    try:
        r = requests.get("https://api.geckoterminal.com/api/v2/networks/solana/tokens/%s/pools?page=1" % mint,
                         timeout=12, headers={"Accept": "application/json"})
        if r.status_code != 200:
            return None
        data = (r.json() or {}).get("data")
    except Exception:
        return None
    if not isinstance(data, list):
        return None
    if not data:
        return {"found": False, "confirmed_empty": True, "price": None, "liq": None, "vol24": None, "txns24": None}
    # review N3: a missing fallback field stays unknown (None), never 0
    liq = vol = txns = None
    price = None
    for p in data:
        a = (p or {}).get("attributes") or {}
        v = _f(a.get("reserve_in_usd"))
        if v is not None:
            liq = (liq or 0.0) + v
        v = _f((a.get("volume_usd") or {}).get("h24"))
        if v is not None:
            vol = (vol or 0.0) + v
        t = (a.get("transactions") or {}).get("h24") or {}
        b, sl = _f(t.get("buys")), _f(t.get("sells"))
        if b is not None or sl is not None:
            txns = (txns or 0.0) + (b or 0.0) + (sl or 0.0)
        if price is None:
            price = _f(a.get("base_token_price_usd"))
    return {"found": True, "price": price, "liq": liq, "vol24": vol, "txns24": txns, "symbol": None, "source": "gt"}


def fetch_rug(mint):
    """{ok, mint_auth, freeze_auth, conc} where conc = % of supply held by the top 10 non-pool holders."""
    if RUG_FN is not None:
        return RUG_FN(mint)
    import requests
    now = time.time()
    hit = _rug_cache.get(mint)
    if hit and now - hit[0] < RUG_CACHE_SECONDS:
        return hit[1]
    if now < _rug_backoff[0]:
        return {"ok": False, "backoff": True}
    try:
        r = requests.get("https://api.rugcheck.xyz/v1/tokens/%s/report" % mint, timeout=15)
        if r.status_code == 429:
            _rug_backoff[0] = now + 300   # review #4: stop RugCheck calls for 5 minutes on 429
            return {"ok": False, "backoff": True}
        if r.status_code != 200:
            return {"ok": False}
        d = r.json()
    except Exception:
        return {"ok": False}
    if not isinstance(d, dict) or not d.get("mint"):
        return {"ok": False}
    res = summarize_rug(d)
    _rug_cache[mint] = (now, res)
    if len(_rug_cache) > 3000:
        for k in sorted(_rug_cache, key=lambda k: _rug_cache[k][0])[:1500]:
            _rug_cache.pop(k, None)
    return res


def summarize_rug(d):
    pools = set()
    for mk in d.get("markets") or []:
        if isinstance(mk, dict):
            for k in ("liquidityA", "liquidityB", "pubkey"):
                if mk.get(k):
                    pools.add(mk.get(k))
    known = d.get("knownAccounts") or {}
    by_owner = {}   # review #20: accounts owned by the same wallet count as one holder
    for h in d.get("topHolders") or []:
        if not isinstance(h, dict):
            continue
        if h.get("address") in pools or h.get("owner") in pools:
            continue
        info = known.get(h.get("owner")) or known.get(h.get("address")) or {}
        kind = str((info or {}).get("type") or "").upper()
        if kind in ("AMM", "LOCKER", "BURN"):
            continue
        p = _f(h.get("pct"))
        if p is not None:
            key = h.get("owner") or h.get("address")
            by_owner[key] = by_owner.get(key, 0.0) + p
    pcts = list(by_owner.values())
    conc = round(sum(sorted(pcts, reverse=True)[:10]), 2) if pcts else None
    return {"ok": True, "mint_auth": _authority(d, "mintAuthority"), "freeze_auth": _authority(d, "freezeAuthority"),
            "mint_auth_known": _authority_present(d, "mintAuthority"),      # review N6
            "freeze_auth_known": _authority_present(d, "freezeAuthority"),
            "conc": conc}


def _authority(d, key):
    """Authority pubkey as a string. RugCheck puts the pubkey in token.<key>; the top-level field can be an
    account-info object, so only strings are used."""
    tok = d.get("token") if isinstance(d.get("token"), dict) else {}
    for v in (tok.get(key), d.get(key)):
        if isinstance(v, str) and v:
            return v
    return ""


def _authority_present(d, key):
    """review N6: True only if RugCheck actually included this authority field (a missing field is unknown, not 'off')."""
    tok = d.get("token") if isinstance(d.get("token"), dict) else {}
    return key in tok or key in d


def ccat_balance(wallet):
    """$CCAT held by a public wallet (ui amount), or None if the RPC failed."""
    if CCAT_FN is not None:
        return CCAT_FN(wallet)
    import watch_bot
    res, err = watch_bot._rpc("getTokenAccountsByOwner", [wallet, {"mint": CCAT_MINT}, {"encoding": "jsonParsed"}])
    return _sum_ccat(res)


def _sum_ccat(res):
    """review #17: any unexpected shape -> None (unknown), never 0. Exact amount / decimals."""
    if not isinstance(res, dict) or not isinstance(res.get("value"), list):
        return None
    total = 0
    dec = None
    for item in res["value"]:
        try:
            ta = item["account"]["data"]["parsed"]["info"]["tokenAmount"]
            amt, d = int(ta["amount"]), int(ta["decimals"])
        except (KeyError, TypeError, ValueError):
            return None
        if dec is None:
            dec = d
        elif d != dec:
            return None
        total += amt
    return total / (10 ** dec) if dec is not None else 0.0


# ---------------- holdings selection ----------------
def select_coins(holdings, market, c):
    """Top coins by dollar value after the Portfolio Scan dust/spam filter. Skips SOL and stablecoins."""
    from pscan import dust as D
    from pscan import scan as S
    priced = S.price_holdings(holdings, {
        m: {"priceUsd": (market.get(m) or {}).get("price"), "liquidityUsd": (market.get(m) or {}).get("liq"),
            "symbol": (market.get(m) or {}).get("symbol")} for m in market})
    kept = D.filter_dust_and_cap(priced, max_tokens=200)["kept"]
    out = []
    for h in kept:
        if h["mint"] in SKIP_MINTS or h.get("program") == "native":
            continue
        v = h.get("valueUsd")
        if v is None or v < float(c.get("min_value_usd", 1.0)):
            continue
        out.append({"mint": h["mint"], "symbol": clean_symbol(h.get("symbol") or ""), "value_usd": round(v, 2)})
    out.sort(key=lambda x: -x["value_usd"])
    return out[:int(c.get("max_coins", 10))]


def clean_symbol(s):
    s = re.sub(r"[^A-Za-z0-9 ._$-]", "", str(s or ""))[:16]
    return s or "?"


def read_bags(wallet, c, info=None, keep_mints=()):
    """Return (coins, error). info (dict) gets: held (set of mints held), market, limited (bool).
    review #12: skipped mints are removed first, every remaining holding is priced (up to MAX_PRICED_MINTS),
    already-watched coins are always priced."""
    try:
        holdings = fetch_holdings(wallet)
    except Exception as e:
        return None, type(e).__name__
    if not isinstance(holdings, list):
        return None, "bad_holdings"
    mints = []
    for h in holdings:
        try:
            if (h.get("mint") and h["mint"] not in SKIP_MINTS and h.get("program") != "native"
                    and float(h.get("amount") or 0) > 0 and h["mint"] not in mints):
                mints.append(h["mint"])
        except (KeyError, TypeError, ValueError):
            continue   # malformed holding row: skip it
    held = set(mints)
    first = [m for m in keep_mints if m in held]
    ordered = list(dict.fromkeys(first + mints))
    limited = len(ordered) > MAX_PRICED_MINTS
    ordered = ordered[:MAX_PRICED_MINTS]
    market = fetch_market(ordered) if ordered else {}
    if ordered and all((market.get(m) or {}).get("error") for m in ordered):
        return None, "market_busy"
    if info is not None:
        info.update(held=held, market=market, limited=limited)
    return select_coins(holdings, market, c), None


# ---------------- detection (pure, unit-tested) ----------------
def detect(coin, mk, rc, c, alerts):
    """Compare one watched coin with fresh data. Returns (events, updates).
    events: list of (kind, level, text). alerts: {kind: (sent_at, level)} for cooldown / worse-only repeats.

    review #9: baselines are stable references (pool / volume peak, lowest holder concentration). They are NOT
    reset when an alert fires, so every level is measured from the same point. Inside the cooldown an alert repeats
    only if it got worse by the step; after the cooldown a problem that is still there (and not better) repeats.
    A level back under the threshold closes the episode (the "recovered" update clears the alert record).
    review #8: unknown values (None) never alert. review #10: a volume baseline rises whenever volume rises, also
    from under $1,000; quiet trading (5 or fewer trades) alerts once volume is down at least 50%.
    review #20: a zero liquidity baseline rises when liquidity appears."""
    events, upd = [], {}
    now = CLOCK()
    cooldown = float(c.get("alert_cooldown_seconds", 21600))
    recovered = []

    def allowed(kind, level, worse_by):
        prev = alerts.get(kind)
        if not prev:
            return True
        sent_at, prev_level = prev[0], prev[1]
        if prev_level is None:
            return now - sent_at >= cooldown
        if now - sent_at >= cooldown:
            return level >= prev_level
        return level >= prev_level + worse_by

    sym = coin.get("symbol") or "?"
    ok_mk = bool(mk) and not mk.get("error") and mk.get("found")
    if ok_mk:
        liq = mk.get("liq")
        if liq is not None:
            base = coin.get("base_liq")
            if base is None or base <= 0:
                upd["base_liq"] = liq
            else:
                drop = (base - liq) / base * 100.0
                if drop >= float(c.get("liq_drop_pct", 30)):
                    if allowed("liq", drop, 15):
                        events.append(("liq", drop, "\U0001F4A7 $%s: the trading pool lost %.0f%% of its money (%s -> %s). "
                                       "When a pool drains, it can become hard or impossible to sell." % (sym, drop, usd(base), usd(liq))))
                else:
                    if "liq" in alerts:
                        recovered.append("liq")
                    if liq > base:
                        upd["base_liq"] = liq      # pool grew: track the new high
            upd["last_liq"] = liq
        vol = mk.get("vol24")
        txns = mk.get("txns24")
        if vol is not None:
            base_v = coin.get("base_vol")
            if base_v is None:
                upd["base_vol"] = vol
                upd["base_txns"] = txns
            else:
                drop = (base_v - vol) / base_v * 100.0 if base_v > 0 else 0.0
                quiet = txns is not None and txns <= 5
                trig = base_v >= 1000 and (drop >= float(c.get("volume_drop_pct", 80)) or (quiet and drop >= 50))
                if trig:
                    if allowed("volume", drop, 10):
                        events.append(("volume", drop, "\U0001F4C9 $%s: trading dried up. 24h volume went from %s to %s%s. "
                                       "Few buyers can mean it gets hard to sell." % (
                                           sym, usd(base_v), usd(vol),
                                           "" if txns is None else " (%d trades in 24h)" % int(txns))))
                else:
                    if "volume" in alerts:
                        recovered.append("volume")
                    if vol > base_v:
                        upd["base_vol"] = vol
                        upd["base_txns"] = txns
            upd["last_vol"] = vol
    if rc and rc.get("ok"):
        if coin.get("auth_known"):
            for col, key, label, can in (("mint_auth", "mint_auth", "mint control", "make more tokens"),
                                         ("freeze_auth", "freeze_auth", "freeze control", "freeze wallets so they can't sell")):
                if rc.get(key + "_known") is False:   # review N6: field missing from this report -> unknown, skip
                    continue
                old, new = coin.get(col) or "", rc.get(key) or ""
                if new != old:
                    if new:
                        what = "was turned on" if not old else "changed to a different wallet"
                        events.append((key, 1.0, "\U0001F511 $%s: the %s %s (%s). Whoever holds it can %s." % (
                            sym, label, what, short(new), can)))
                    # turned off = safer; just record it
                    upd[col] = new
        elif rc.get("mint_auth_known") is not False and rc.get("freeze_auth_known") is not False:
            upd["mint_auth"] = rc.get("mint_auth") or ""
            upd["freeze_auth"] = rc.get("freeze_auth") or ""
            upd["auth_known"] = 1
        conc = rc.get("conc")
        if conc is not None:
            base_c = coin.get("base_conc")
            if base_c is None:
                upd["base_conc"] = conc
            else:
                jump = conc - base_c
                if jump >= float(c.get("concentration_jump_points", 10)):
                    if allowed("conc", jump, 5):
                        events.append(("conc", jump, "\U0001F40B $%s: a few wallets now hold more of it. The top 10 holders went "
                                       "from %.1f%% to %.1f%% of the supply. If they sell, the price can drop fast." % (sym, base_c, conc)))
                else:
                    if "conc" in alerts:
                        recovered.append("conc")
                    if conc < base_c:
                        upd["base_conc"] = conc
            upd["last_conc"] = conc
    if recovered:
        upd["_recovered"] = recovered
    return events, upd


def usd(x):
    if x is None:
        return "n/a"
    x = float(x)
    if x >= 1_000_000:
        return "$%.2fM" % (x / 1_000_000)
    if x >= 1000:
        return "$%.1fK" % (x / 1000)
    return "$%.2f" % x


def short(a):
    a = str(a or "")
    return a if len(a) <= 10 else "%s...%s" % (a[:4], a[-4:])


# ---------------- texts ----------------
def prompt_text():
    return ("\U0001F392 Bag Watch\n\nSend me your PUBLIC Solana wallet address (the one you share to receive coins). "
            "I'll watch the coins you hold and message you here if one starts looking like a rug.\n\n"
            "Never send your seed phrase or private key. I only need the public address.\n\n"
            "Commands: /bagwatch status \u00B7 /bagwatch stop\n\n" + NFA)


def secret_text():
    return ("\U0001F6D1 STOP. That looks like a seed phrase or private key. I deleted it if I could. "
            "Never share it with anyone, not even a bot. If you pasted it anywhere online, move your funds to a new wallet.\n\n"
            "Bag Watch only needs your PUBLIC wallet address.")


def coin_lines(coins):
    if not coins:
        return "I didn't find coins worth watching (dust and spam tokens are skipped)."
    return "Watching %d coin%s: %s" % (len(coins), "" if len(coins) == 1 else "s",
                                      ", ".join("$%s (%s)" % (x["symbol"], usd(x["value_usd"])) for x in coins))


# ---------------- setup / commands ----------------
def _cooldown(key, seconds):
    now = time.time()
    with _lock:
        if now - _cool.get(key, 0) < seconds:
            return True
        _cool[key] = now
        if len(_cool) > 5000:   # review #19: forget old cooldown entries
            for k in [k for k, t in _cool.items() if now - t > 3600]:
                _cool.pop(k, None)
    return False


def _is_admin(B, frm):
    try:
        return (frm or {}).get("id") in B.admin_ids()
    except Exception:
        return False


def _admin_set(B):
    try:
        return set(B.admin_ids())
    except Exception:
        return None


def holder_check(wallet, is_admin, c):
    """(ok, message_if_not)."""
    if not c.get("holders_only", True) or is_admin:
        return True, None
    bal = ccat_balance(wallet)
    need = float(c.get("min_ccat", 1000000))
    if bal is None:
        return False, "\U0001F392 I couldn't check the $CCAT balance of that wallet right now. Please try again in a minute."
    if bal < need:
        return False, ("\U0001F392 Bag Watch is a $CCAT holder perk. That wallet holds %s $CCAT, and it needs at least %s. "
                       "You can still use the free one-time check /portscan <public wallet> in the group." % (
                           "{:,.0f}".format(bal), "{:,.0f}".format(need)))
    return True, None


def _next_token(con):
    """Dec 29 2026 review N1/N5: a counter that only goes up and survives /bagwatch stop (the user row is deleted)."""
    con.execute("INSERT OR IGNORE INTO bw_seq(id, n) VALUES (1, 0)")
    con.execute("UPDATE bw_seq SET n=n+1 WHERE id=1")
    return int(con.execute("SELECT n FROM bw_seq").fetchone()[0])


_running_setups = {}   # uid -> number of setup jobs still running (pass-2 review P2-N2)


def setup_running(uid):
    with _lock:
        return _running_setups.get(int(uid), 0) > 0


def begin_setup(uid):
    """Record a new setup token for this user; any older setup still running becomes stale."""
    with _lock:
        _running_setups[int(uid)] = _running_setups.get(int(uid), 0) + 1
    try:
        with _lock, db() as con:
            t = _next_token(con)
            con.execute("INSERT INTO bw_setup(user_id, token) VALUES (?,?) ON CONFLICT(user_id) DO UPDATE SET token=excluded.token",
                        (int(uid), t))
            return t
    except Exception:
        with _lock:   # pass 3 review leftover: release the counter if the token could not be saved
            n = _running_setups.get(int(uid), 0) - 1
            if n > 0:
                _running_setups[int(uid)] = n
            else:
                _running_setups.pop(int(uid), None)
        raise


def _invalidate_setup(con, uid):
    t = _next_token(con)
    con.execute("INSERT INTO bw_setup(user_id, token) VALUES (?,?) ON CONFLICT(user_id) DO UPDATE SET token=excluded.token",
                (int(uid), t))


CANCELLED = "\U0001F392 That Bag Watch setup was cancelled (you sent /bagwatch stop or started a newer one), so I didn't save that wallet."


def start_watch(uid, wallet, is_admin, token=None):
    c = cfg()
    ok, msg = holder_check(wallet, is_admin, c)
    if not ok:
        return msg
    info = {}
    coins, err = read_bags(wallet, c, info)
    if err:
        return "\U0001F392 I couldn't read that wallet right now. Please try again in a minute."
    now = CLOCK()
    with _lock, db() as con:
        if token is not None:   # review N1: checked inside the same locked transaction that saves the wallet
            r = con.execute("SELECT token FROM bw_setup WHERE user_id=?", (int(uid),)).fetchone()
            if not r or int(r[0]) != int(token):
                return CANCELLED
        n = con.execute("SELECT COUNT(*) FROM bw_users WHERE active=1 AND user_id<>?", (int(uid),)).fetchone()[0]
        cap = int(c.get("max_users", 200)) + (int(c.get("admin_slots", 10)) if is_admin else 0)   # review #21
        if n >= cap:
            return "\U0001F392 Bag Watch is full right now. Please try again later."
        gen = int(token) if token is not None else _next_token(con)   # review N5: never reused, even after stop
        con.execute("INSERT INTO bw_users(user_id, wallet, active, awaiting_until, added_at, holdings_at, is_admin, gen, limited) "
                    "VALUES (?,?,1,0,?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET wallet=excluded.wallet, active=1, "
                    "awaiting_until=0, added_at=excluded.added_at, holdings_at=excluded.holdings_at, dm_fails=0, paused=0, "
                    "paused_reason=NULL, ccat_fails=0, refresh_retry_at=0, is_admin=excluded.is_admin, "
                    "limited=excluded.limited, gen=excluded.gen",
                    (int(uid), wallet, now, now, 1 if is_admin else 0, gen, 1 if info.get("limited") else 0))
        con.execute("DELETE FROM bw_coins WHERE user_id=?", (int(uid),))
        con.execute("DELETE FROM bw_alerts WHERE user_id=?", (int(uid),))
        con.execute("DELETE FROM bw_outbox WHERE user_id=?", (int(uid),))
        dm_waiting.clear(uid, "bagwatch")
        for x in coins:
            con.execute("INSERT OR REPLACE INTO bw_coins(user_id, mint, symbol, value_usd) VALUES (?,?,?,?)",
                        (int(uid), x["mint"], x["symbol"], x["value_usd"]))
    note = ("\n(Your wallet holds a lot of coins, so I only looked at the first %d.)" % MAX_PRICED_MINTS
            if info.get("limited") else "")
    return ("\u2705 Bag Watch is on for wallet %s.\n\n%s%s\n\nI'll message you here if a coin's pool loses a lot of its money, "
            "trading dries up, the mint or freeze control changes, or a few wallets start holding more of it. "
            "I re-check your coins every hour, so new buys get picked up.\n\n/bagwatch status \u00B7 /bagwatch stop\n\n%s"
            % (short(wallet), coin_lines(coins), note, NFA))


def cancel_setup(uid):
    """review N1: /cancel also cancels a Bag Watch setup that is still running in the background.
    Returns True if a setup of this user was still running (pass-2 review P2-N2)."""
    running = setup_running(uid)
    with _lock, db() as con:
        _invalidate_setup(con, uid)
    return running


def clear_awaiting(uid):
    """Another tool asked this member something newer (or /cancel): drop Bag Watch's saved prompt.
    Errors are raised to the caller (review: not swallowed here)."""
    with _lock, db() as con:
        con.execute("UPDATE bw_users SET awaiting_until=0 WHERE user_id=?", (int(uid),))
        con.execute("DELETE FROM bw_users WHERE user_id=? AND active=0", (int(uid),))   # review #19: no empty rows
    dm_waiting.clear(uid, "bagwatch")


def stop_watch(uid):
    """review #1: stop deletes the stored wallet, coins, alerts and queued alerts in one transaction."""
    dm_waiting.clear(uid, "bagwatch")
    with _lock, db() as con:
        _invalidate_setup(con, uid)   # review N1: a setup still running can no longer save this wallet
        con.execute("DELETE FROM bw_coins WHERE user_id=?", (int(uid),))
        con.execute("DELETE FROM bw_alerts WHERE user_id=?", (int(uid),))
        con.execute("DELETE FROM bw_outbox WHERE user_id=?", (int(uid),))
        con.execute("DELETE FROM bw_users WHERE user_id=?", (int(uid),))
    return ("\U0001F392 Bag Watch is off. I deleted your wallet address and coin list. "
            "Send /bagwatch to turn it on again.")


def status_text(uid):
    st = user_state(uid)
    if not st or not st.get("active"):
        return "\U0001F392 Bag Watch is off for you. Send /bagwatch to start."
    coins = watched_coins(uid)
    when = st.get("holdings_at") or st.get("added_at")
    extra = []
    if st.get("paused"):   # review #16
        extra.append("\u23F8\uFE0F Alerts are PAUSED: %s. Send your wallet address again (/bagwatch <address>) to restart." % {
            "dm_failed": "I couldn't message you several times (did you block me?)",
            "holder_check": "I couldn't check the wallet's $CCAT balance for several hours",
        }.get(st.get("paused_reason") or "", "too many failed messages"))
    if mode() == "admins" and not st.get("is_admin"):
        extra.append("\u23F8\uFE0F Bag Watch is in admins-only test mode right now, so alerts are paused for members.")
    stale = [x for x in coins if CLOCK() - (x.get("checked_at") or 0) > 1800]
    if stale:   # review #5
        extra.append("\u23F3 %d coin%s not checked in the last 30 minutes yet (busy or data not available)." % (
            len(stale), "" if len(stale) == 1 else "s"))
    if st.get("limited"):
        extra.append("(Your wallet holds a lot of coins, so I only looked at the first %d.)" % MAX_PRICED_MINTS)
    return ("\U0001F392 Bag Watch is on for wallet %s.\n%s\nLast holdings check: %s%s\n\n/bagwatch stop turns it off." % (
        short(st.get("wallet")), coin_lines(coins),
        time.strftime("%b %-d, %-I:%M %p", time.localtime(when)) + " PT" if when else "n/a",
        ("\n\n" + "\n".join(extra)) if extra else ""))


def set_awaiting(uid):
    with _lock, db() as con:
        con.execute("INSERT INTO bw_users(user_id, awaiting_until) VALUES (?,?) ON CONFLICT(user_id) DO UPDATE SET "
                    "awaiting_until=excluded.awaiting_until", (int(uid), CLOCK() + AWAIT_SECONDS))
    dm_waiting.set_waiting(uid, "bagwatch", AWAIT_SECONDS)   # shared with guided tools: the newest prompt wins


def _delete(B, msg, why):
    """Delete a message; logs only whether it worked (review #14)."""
    ok = False
    try:
        chat_id = (msg.get("chat") or {}).get("id")
        if getattr(B, "DRY_RUN", False):
            B.log("WOULD_deleteMessage", why=why, message_id=msg.get("message_id"))
            ok = True
        else:
            res = B.act("deleteMessage", why, chat_id=chat_id, message_id=int(msg.get("message_id")))
            ok = bool(isinstance(res, dict) and res.get("ok"))
    except Exception:
        ok = False
    try:
        B.log("bag_watch_secret_delete", ok=ok)
    except Exception:
        sys.stderr.write("bag_watch: delete log failed\n")
    return ok


def _reply(B, chat_id, text, why):
    return B.send(text, why, chat_id=chat_id)


def _allowed_mode(B, frm):
    m = mode()
    return m == "public" or (m == "admins" and _is_admin(B, frm))


def _secret_in(msg):
    """True if a private message's text or caption looks like a seed phrase / private key / key file."""
    for field in ("text", "caption"):
        v = str(msg.get(field) or "").strip()
        if not v:
            continue
        m = re.match(r"^/[A-Za-z_]+(?:@\w+)?\s*", v)
        body = v[m.end():] if m else v
        if body and _strict_secret(body):
            return True
    return False


def _strict_secret(text):
    """Secret check for general DMs: only the Portfolio Scan guard's verdict counts (no length fallback)."""
    try:
        return _inputs().parse_input(str(text)[:20000]).get("kind") == "secret"
    except Exception:
        return False


def guard_secret(B, msg):
    """review #14: any private message (new or edited, text or caption) that looks like a secret is deleted and
    refused, whether or not Bag Watch asked for anything and even while Bag Watch is off. Runs before admin_ids()."""
    frm = msg.get("from") or {}
    if frm.get("is_bot") or not _secret_in(msg):
        return False
    _delete(B, msg, "dm_secret_paste")
    B.log("bag_watch_secret_refused", user_id=frm.get("id"))
    _reply(B, (msg.get("chat") or {}).get("id"), secret_text(), "private:secret")
    return True


def handle_private(B, msg):
    """DM handler. Returns True if the message was handled by Bag Watch."""
    frm = msg.get("from") or {}
    uid = frm.get("id") or 0
    chat_id = (msg.get("chat") or {}).get("id")
    if not uid or frm.get("is_bot"):
        return False
    if guard_secret(B, msg):   # review #14: secrets first, before any admin lookup or mode check
        return True
    text = (msg.get("text") or "").strip()
    m = re.match(r"^/([a-zA-Z_]+)(?:@(\w+))?\b(.*)$", text, re.S)
    cmd = m.group(1).lower() if m else None
    rest = (m.group(3) or "").strip() if m else ""
    if m and m.group(2) and m.group(2).lower() != BOT_USERNAME.lower():
        return False
    if cmd in COMMANDS and rest.lower() in ("stop", "off"):   # review #21: stop always works, even when off
        _reply(B, chat_id, stop_watch(uid), "private:/bagwatch:stop")
        return True
    if mode() == "off":
        return False
    st = user_state(uid)
    # DB flag survives restarts; a newer guided-tool prompt clears it (clear_awaiting) and owns dm_waiting meanwhile.
    awaiting = bool(st and (st.get("awaiting_until") or 0) > CLOCK()) and dm_waiting.current(uid) in (None, "bagwatch")
    if not text:
        if awaiting and msg.get("document"):   # review #14: uploaded files are refused, never stored
            _delete(B, msg, "bagwatch_file_upload")
            _reply(B, chat_id, "\U0001F392 Please don't send files. Bag Watch only needs your PUBLIC wallet address as text. "
                   "Never send a key file or seed phrase.", "private:bagwatch:file")
            return True
        return False

    if cmd == "start" and rest.split()[:1] == ["bagwatch"]:
        if not _allowed_mode(B, frm):
            return False
        set_awaiting(uid)
        _reply(B, chat_id, prompt_text(), "private:/start:bagwatch")
        return True
    if cmd in COMMANDS:
        if not _allowed_mode(B, frm):
            return False
        low = rest.lower()
        if low == "status":
            _reply(B, chat_id, status_text(uid), "private:/bagwatch:status")
        elif not rest:
            set_awaiting(uid)
            _reply(B, chat_id, prompt_text(), "private:/bagwatch")
        else:
            _take_address(B, msg, uid, chat_id, rest, _is_admin(B, frm))
        return True
    if cmd is not None:
        return False
    if not awaiting:
        return False
    kind, wallet = classify(text)
    if kind == "wallet":
        if not _allowed_mode(B, frm):
            return False
        _take_address(B, msg, uid, chat_id, text, _is_admin(B, frm), already=wallet)
        return True
    return False


def _setup_job(B, uid, chat_id, wallet, is_admin, token=None):
    try:
        _setup_job_inner(B, uid, chat_id, wallet, is_admin, token)
    finally:
        with _lock:
            n = _running_setups.get(int(uid), 0) - 1
            if n > 0:
                _running_setups[int(uid)] = n
            else:
                _running_setups.pop(int(uid), None)


def _setup_job_inner(B, uid, chat_id, wallet, is_admin, token=None):
    try:
        text = start_watch(uid, wallet, is_admin, token)
        if text == CANCELLED:
            B.log("bag_watch_setup_cancelled", user_id=uid)
        _reply(B, chat_id, text, "private:bagwatch:start")
        B.log("bag_watch_setup", user_id=uid)
    except Exception as e:
        B.log("bag_watch_error", error=type(e).__name__)
        _reply(B, chat_id, "\U0001F392 Something went wrong setting that up. Please try again in a minute.", "private:bagwatch:error")
    finally:
        with _lock:
            _setup_jobs[0] -= 1


def _take_address(B, msg, uid, chat_id, text, is_admin, already=None):
    kind, wallet = ("wallet", already) if already else classify(text)
    if kind == "secret":
        _delete(B, msg, "bagwatch_secret_paste")
        B.log("bag_watch_secret_refused", user_id=uid)
        _reply(B, chat_id, secret_text(), "private:bagwatch:secret")
        return
    if kind != "wallet":
        set_awaiting(uid)
        _reply(B, chat_id, "\U0001F392 That doesn't look like a Solana wallet address. " + prompt_text(), "private:bagwatch:invalid")
        return
    if _cooldown("u:%s" % uid, float(cfg().get("user_cooldown_seconds", 10))) and not is_admin:
        _reply(B, chat_id, "\u23F3 One moment, I'm still on your last request. Try again in a few seconds.",
               "private:bagwatch:wait")   # review #18: never silent
        return
    with _lock:   # review #18: bounded setup work, the update loop is never blocked for long
        busy = _setup_jobs[0] >= MAX_SETUP_JOBS
        if not busy:
            _setup_jobs[0] += 1
    if busy:
        set_awaiting(uid)
        _reply(B, chat_id, "\u23F3 Lots of people are setting up Bag Watch right now. Please send the address again in a minute.",
               "private:bagwatch:busy")
        return
    try:
        token = begin_setup(uid)
    except Exception:
        with _lock:
            _setup_jobs[0] -= 1
        raise
    if SYNC:
        _setup_job(B, uid, chat_id, wallet, is_admin, token)
        return
    started = False
    try:   # review N6: the setup slot is always released if the reply or the thread start fails
        _reply(B, chat_id, "\U0001F50D Checking that wallet, one moment...", "private:bagwatch:checking")
        threading.Thread(target=_setup_job, args=(B, uid, chat_id, wallet, is_admin, token), daemon=True).start()
        started = True
    except Exception:
        try:
            _reply(B, chat_id, "\U0001F392 I couldn't start that right now. Please try again in a minute.", "private:bagwatch:error")
        except Exception:
            B.log("bag_watch_setup_start_failed", user_id=uid)
    finally:
        if not started:
            with _lock:
                _setup_jobs[0] -= 1
                n = _running_setups.get(int(uid), 0) - 1
                if n > 0:
                    _running_setups[int(uid)] = n
                else:
                    _running_setups.pop(int(uid), None)


def on_menu_callback(B, cb):
    """Tap on the /tools 'Watch My Bags' button: Telegram opens the private chat with /start bagwatch, which prompts
    for the public address (answerCallbackQuery url supports t.me/<this bot>?start= links)."""
    answered = False
    try:
        res = B.act("answerCallbackQuery", "bagwatch_menu_open", callback_query_id=cb.get("id"), url=DEEP_LINK)
        answered = bool(res and res.get("ok"))
    except Exception:
        answered = False
    if not answered:
        # Fallback: answer the tap and post a one-tap link button in the same topic.
        try:
            B.act("answerCallbackQuery", "bagwatch_menu_ack", callback_query_id=cb.get("id"),
                  text="Tap the link to open Bag Watch in a private chat")
        except Exception:
            sys.stderr.write("bag_watch: could not answer menu tap\n")
        msg = cb.get("message") or {}
        tid = B.msg_thread(msg) if msg else None
        markup = {"inline_keyboard": [[{"text": "\U0001F392 Open Bag Watch in DM", "url": DEEP_LINK}]]}
        B.send("\U0001F392 Bag Watch: tap below to open a private chat with me, then send your PUBLIC wallet address. "
               "Never share your seed phrase.", "command:/bagwatch:menu", reply_to=msg.get("message_id"),
               thread=tid, reply_markup=markup)
    return True


def handle_group(B, st, msg, cmd, rest):
    """Group /bagwatch: point to the DM with a one-tap button. Never takes a wallet address in the group."""
    if not _allowed_mode(B, msg.get("from")):   # review #15: the sender is msg["from"]
        return False
    rest = (rest or "").strip()
    if rest and is_secret(rest):
        _delete(B, msg, "bagwatch_secret_paste")
        B.log("bag_watch_secret_refused", where="group")
        B.send(secret_text(), "command:/bagwatch:secret", thread=B.msg_thread(msg))
        return True
    uid = (msg.get("from") or {}).get("id")
    if _cooldown("g:%s" % uid, GROUP_REPLY_COOLDOWN) and not _is_admin(B, msg.get("from")):
        return True   # review #15: repeated group commands get one reply per 30 s
    markup = {"inline_keyboard": [[{"text": "\U0001F392 Open Bag Watch in DM", "url": DEEP_LINK}]]}
    B.send("\U0001F392 Bag Watch works in a private chat with me. Tap below, then send your PUBLIC wallet address. "
           "Never share your seed phrase.", "command:/bagwatch", reply_to=msg.get("message_id"),
           thread=B.msg_thread(msg), reply_markup=markup)
    return True


# ---------------- background cycle (started from the Watch Bot loop, runs in its own thread) ----------------
def _send(B, uid, text):
    """Returns (ok, retry_after_seconds_or_None, permanent_failure)."""
    try:
        res = B.send(text, "bag_watch_alert", chat_id=int(uid))
    except Exception:
        return False, None, False
    if isinstance(res, dict) and res.get("ok"):
        return True, None, False
    res = res if isinstance(res, dict) else {}
    code = res.get("error_code")
    ra = ((res.get("parameters") or {}).get("retry_after")) if isinstance(res.get("parameters"), dict) else None
    permanent = code in (400, 403)   # blocked the bot / chat not found / deactivated
    return False, (float(ra) if ra else None), permanent


def _still(con, uid, gen):
    """review #2: the subscription a background result belongs to is still the current one."""
    r = con.execute("SELECT gen, active FROM bw_users WHERE user_id=?", (int(uid),)).fetchone()
    return bool(r and r["active"] and int(r["gen"] or 0) == int(gen or 0))


def _u16(text):
    return len(text.encode("utf-16-le")) // 2


def split_alerts(items):
    """review #6: one or more messages, each under MAX_TG_UNITS, each coin's alerts kept together."""
    head = ["\U0001F392 Bag Watch alert", ""]
    tail = ["/bagwatch status \u00B7 /bagwatch stop", "", NFA]
    fixed = _u16("\n".join(head + tail)) + 40
    msgs, cur = [], []
    for coin, events in items:
        block = [t for _, _, t in events] + ["Coin: %s" % coin["mint"], ""]
        size = _u16("\n".join(block)) + 1
        if cur and _u16("\n".join(cur)) + size + fixed > MAX_TG_UNITS:
            msgs.append(cur)
            cur = []
        cur.extend(block)
    if cur:
        msgs.append(cur)
    out = []
    for i, body in enumerate(msgs):
        h = list(head)
        if len(msgs) > 1:
            h[0] = "\U0001F392 Bag Watch alert (%d/%d)" % (i + 1, len(msgs))
        text = "\n".join(h + body + tail)
        if _u16(text) > MAX_TG_UNITS:   # a single huge block (should not happen): cut safely
            text = text.encode("utf-16-le")[:MAX_TG_UNITS * 2].decode("utf-16-le", "ignore")
        out.append(text)
    return out


def _user_rows(only_admins, admins):
    with db() as con:
        rows = [dict(r) for r in con.execute("SELECT * FROM bw_users WHERE active=1 AND paused=0")]
    if only_admins:   # review #11: admins-only mode checks only CURRENT admins
        rows = [u for u in rows if admins is not None and u["user_id"] in admins]
    return rows


def refresh_holdings(c, now, B=None, deadline=None, admins=None):
    """Hourly holdings refresh, spread over passes (review #4) and safe against stop / wallet change (review #2).
    review #7: coins whose market lookup failed, or that are still held but collapsed, are kept (their alerts are
    checked first, in check_coins). review #11 / #16: holder status and admin status are re-checked."""
    only_admins = mode() == "admins"
    rows = _user_rows(only_admins, admins)
    every = float(c.get("holdings_refresh_seconds", 3600))
    due = [u for u in rows if now - (u.get("holdings_at") or 0) >= every and now >= (u.get("refresh_retry_at") or 0)]
    due.sort(key=lambda u: u.get("holdings_at") or 0)
    cache = {}   # review #4: wallets watched by several users are read once
    notices = []
    for u in due[:int(c.get("refresh_users_per_cycle", 15))]:
        if deadline is not None and time.time() > deadline:
            break
        uid, gen, wallet = u["user_id"], u.get("gen") or 0, u["wallet"]
        is_admin = bool(admins is not None and uid in admins) if admins is not None else bool(u.get("is_admin"))
        if c.get("holders_only", True) and not is_admin:
            bal = ccat_balance(wallet)
            if bal is None:
                with _lock, db() as con:
                    if not _still(con, uid, gen):
                        continue
                    con.execute("UPDATE bw_users SET ccat_fails=ccat_fails+1, refresh_retry_at=? WHERE user_id=?", (now + 900, uid))
                    r = con.execute("SELECT ccat_fails FROM bw_users WHERE user_id=?", (uid,)).fetchone()
                    if r and r[0] >= 6:   # review #16: ~6 hours of failed holder checks -> pause and tell them
                        con.execute("UPDATE bw_users SET paused=1, paused_reason='holder_check' WHERE user_id=?", (uid,))
                        notices.append((uid, "\u23F8\uFE0F Bag Watch paused: I couldn't check your wallet's $CCAT balance for "
                                        "several hours. Send /bagwatch <your public address> to restart it."))
                continue
            if bal < float(c.get("min_ccat", 1000000)):
                with _lock, db() as con:
                    if not _still(con, uid, gen):
                        continue
                    for t in ("bw_coins", "bw_alerts", "bw_outbox"):
                        con.execute("DELETE FROM %s WHERE user_id=?" % t, (uid,))  # noqa: S608 # nosec B608 - fixed table names
                    con.execute("DELETE FROM bw_users WHERE user_id=?", (uid,))
                notices.append((uid, "\U0001F392 Bag Watch stopped: that wallet now holds less than %s $CCAT, so the holder "
                                "perk ended. I deleted your wallet address. Send /bagwatch again any time you hold enough." % (
                                    "{:,.0f}".format(float(c.get("min_ccat", 1000000))))))
                continue
        with db() as con:
            watched = [dict(r) for r in con.execute("SELECT * FROM bw_coins WHERE user_id=?", (uid,))]
        info = {}
        if wallet in cache:
            coins, err, info = cache[wallet]
        else:
            coins, err = read_bags(wallet, c, info, keep_mints=[x["mint"] for x in watched])
            cache[wallet] = (coins, err, info)
        with _lock, db() as con:
            if not _still(con, uid, gen):
                continue   # stopped or switched wallet meanwhile: drop this stale result
            if err:
                con.execute("UPDATE bw_users SET refresh_retry_at=? WHERE user_id=?", (now + 900, uid))
                continue
            held, market = info.get("held") or set(), info.get("market") or {}
            keep = {x["mint"]: x for x in coins}
            old = {x["mint"]: x for x in watched}
            for mint, x in old.items():
                if mint in keep:
                    continue
                mk = market.get(mint) or {}
                still_held = mint in held
                lookup_ok = bool(mk) and not mk.get("error")
                # review N2: a coin still in the wallet is removed only after it was checked for alerts in THIS cycle
                # (check_coins stamps checked_at=now, and checks run before this refresh), and only when its market
                # lookup worked. A collapsed coin that was checked already had its alert queued before this point.
                checked_now = (x.get("checked_at") or 0) >= now
                collapsed = not mk.get("found") or mk.get("price") is None   # review N2: kept whatever the list size
                if still_held and (not lookup_ok or not checked_now or collapsed):
                    keep[mint] = {"mint": mint, "symbol": x.get("symbol"), "value_usd": x.get("value_usd"), "_kept": True}
                    continue
                con.execute("DELETE FROM bw_coins WHERE user_id=? AND mint=?", (uid, mint))
                con.execute("DELETE FROM bw_alerts WHERE user_id=? AND mint=?", (uid, mint))
            for mint, x in keep.items():
                if x.get("_kept"):
                    continue
                if mint in old:
                    con.execute("UPDATE bw_coins SET symbol=?, value_usd=? WHERE user_id=? AND mint=?",
                                (x["symbol"], x["value_usd"], uid, mint))
                else:
                    con.execute("INSERT INTO bw_coins(user_id, mint, symbol, value_usd) VALUES (?,?,?,?)",
                                (uid, mint, x["symbol"], x["value_usd"]))
            con.execute("UPDATE bw_users SET holdings_at=?, refresh_retry_at=0, ccat_fails=0, is_admin=?, limited=? "
                        "WHERE user_id=?", (now, 1 if is_admin else 0, 1 if info.get("limited") else 0, uid))
        if HOLDINGS_FN is None:
            time.sleep(0.3)
    return notices


def check_coins(B, c, now, deadline=None, admins=None):
    """Check watched coins, oldest-checked first (review #5), and queue alerts (review #3).
    Returns the number of coins checked."""
    only_admins = mode() == "admins"
    users = {u["user_id"]: u for u in _user_rows(only_admins, admins)}
    if not users:
        return 0
    with db() as con:
        coins = [dict(r) for r in con.execute("SELECT * FROM bw_coins ORDER BY checked_at ASC, value_usd DESC")]
    coins = [x for x in coins if x["user_id"] in users]
    if not coins:
        return 0
    mints = list(dict.fromkeys(x["mint"] for x in coins))[:int(c.get("max_mints_per_cycle", 150))]
    market = fetch_market(mints)
    rugs = {}
    for m in mints:
        if deadline is not None and time.time() > deadline:
            break   # review #4: time budget; unchecked coins go first next pass
        rugs[m] = fetch_rug(m)
        if RUG_FN is None and not (rugs[m] or {}).get("backoff"):
            time.sleep(0.4)
    # review #8: a watched coin DexScreener no longer lists: ask GeckoTerminal before deciding
    for m in mints:
        if deadline is not None and time.time() > deadline:
            break   # review N3: GeckoTerminal lookups respect the cycle budget too
        mk = market.get(m) or {}
        if not mk.get("error") and not mk.get("found"):
            g = fetch_market_gt(m)
            if g is not None:
                market[m] = g
            # if GeckoTerminal failed, the DexScreener "not found" is NOT confirmed: leave it unconfirmed
    pending = {}
    checked = set()
    for coin in coins:
        m = coin["mint"]
        if m not in mints or (m not in rugs and deadline is not None and time.time() > deadline):
            continue
        u = users[coin["user_id"]]
        mk = market.get(m) or {}
        with db() as con:
            alerts = {r["kind"]: (r["sent_at"], r["level"]) for r in con.execute(
                "SELECT kind, sent_at, level FROM bw_alerts WHERE user_id=? AND mint=?", (coin["user_id"], m))}
        events, upd = detect(coin, mk, rugs.get(m), c, alerts)
        miss = None
        if not mk.get("error"):
            if mk.get("found"):
                miss = 0
            elif mk.get("confirmed_empty"):   # review N3: only a confirmed empty answer counts as a miss
                miss = (coin.get("miss_count") or 0) + 1
                if miss >= 2 and (coin.get("base_liq") or 0) > 0 and ("gone" not in alerts
                                                                      or now - alerts["gone"][0] >= float(c.get("alert_cooldown_seconds", 21600))):
                    events.append(("gone", 100.0, "\U0001F6A8 $%s: I can't find ANY trading pool for it anymore (it had %s). "
                                   "The pool may have been removed, which can make it impossible to sell." % (
                                       coin.get("symbol") or "?", usd(coin.get("base_liq")))))
        recovered = upd.pop("_recovered", [])
        with _lock, db() as con:
            if not _still(con, coin["user_id"], u.get("gen")):
                continue   # review #2: stopped / switched meanwhile
            for k, v in upd.items():
                if k in COIN_UPDATE_COLUMNS:
                    con.execute(_COIN_UPDATE_SQL[k], (v, coin["user_id"], m))
            con.execute("UPDATE bw_coins SET checked_at=? WHERE user_id=? AND mint=?", (now, coin["user_id"], m))
            if miss is not None:
                con.execute("UPDATE bw_coins SET miss_count=? WHERE user_id=? AND mint=?", (miss, coin["user_id"], m))
            for kind in recovered:
                con.execute("DELETE FROM bw_alerts WHERE user_id=? AND mint=? AND kind=?", (coin["user_id"], m, kind))
            if events:
                # review #3: the alert record and the queued message are saved together; delivery retries until it works
                for kind, level, _ in events:
                    con.execute("INSERT OR REPLACE INTO bw_alerts(user_id, mint, kind, sent_at, level) VALUES (?,?,?,?,?)",
                                (coin["user_id"], m, kind, now, level))
                pending.setdefault((coin["user_id"], u.get("gen") or 0), []).append((coin, events))
        checked.add(m)
    with _lock, db() as con:
        for (uid, gen), items in pending.items():
            if not _still(con, uid, gen):
                continue
            for text in split_alerts(items):
                con.execute("INSERT INTO bw_outbox(user_id, gen, text, created_at, next_try) VALUES (?,?,?,?,0)",
                            (uid, gen, text, now))
    return len(checked)


def deliver(B, now, dry=False, admins=None):
    """Send queued alerts. Keeps them on temporary failures (honours Telegram retry_after); pauses a user only after
    3 permanent failures such as blocking the bot (review #3). Returns [(uid, text)] delivered."""
    only_admins = mode() == "admins"
    with db() as con:
        con.execute("DELETE FROM bw_outbox WHERE created_at < ?", (now - OUTBOX_MAX_AGE,))
        rows = [dict(r) for r in con.execute("SELECT * FROM bw_outbox WHERE next_try <= ? ORDER BY id", (now,))]
    sent = []
    for r in rows:
        uid = r["user_id"]
        if only_admins and (admins is None or uid not in admins):
            continue
        with _lock, db() as con:
            if not _still(con, uid, r["gen"]):
                con.execute("DELETE FROM bw_outbox WHERE id=?", (r["id"],))
                continue
        ok, retry_after, permanent = (True, None, False) if dry else _send(B, uid, r["text"])
        with _lock, db() as con:
            if ok:
                con.execute("DELETE FROM bw_outbox WHERE id=?", (r["id"],))
                con.execute("UPDATE bw_users SET dm_fails=0 WHERE user_id=?", (uid,))
                sent.append((uid, r["text"]))
            else:
                wait = retry_after if retry_after else min(3600, 60 * (2 ** min(r["attempts"], 6)))
                con.execute("UPDATE bw_outbox SET attempts=attempts+1, next_try=? WHERE id=?", (now + wait, r["id"]))
                if permanent:
                    con.execute("UPDATE bw_users SET dm_fails=dm_fails+1 WHERE user_id=?", (uid,))
                    con.execute("UPDATE bw_users SET paused=1, paused_reason='dm_failed' WHERE user_id=? AND dm_fails>=3", (uid,))
        try:
            B.log("bag_watch_alert", user_id=uid, delivered=ok, dry=dry)
        except Exception as e:
            sys.stderr.write("bag_watch alert log failed: %s\n" % type(e).__name__)
        if not ok and retry_after:
            break   # Telegram asked us to slow down: stop this round
    return sent


def cleanup(now):
    """review #19: forget prompt-only rows that expired (no wallet stored)."""
    with _lock, db() as con:
        con.execute("DELETE FROM bw_users WHERE active=0 AND (awaiting_until IS NULL OR awaiting_until < ?)", (now - 3600,))


def run_cycle(B, dry=False):
    """One Bag Watch pass: check coins and queue alerts FIRST (review #7), then refresh holdings, then deliver.
    Returns [(uid, text)] delivered. No network calls when nobody is watching."""
    if mode() == "off":
        return []
    c = cfg()
    now = CLOCK()
    deadline = time.time() + float(c.get("cycle_budget_seconds", 150))
    admins = _admin_set(B)
    check_coins(B, c, now, deadline, admins)
    notices = refresh_holdings(c, now, B, deadline, admins)
    for uid, text in notices:   # review #16: tell users when watching pauses or ends
        if not dry:
            _send(B, uid, text)
    sent = deliver(B, now, dry, admins)
    cleanup(now)
    return sent


def _cycle_thread(B):
    try:
        run_cycle(B)
    except Exception as e:
        try:
            B.log("bag_watch_cycle_error", error=type(e).__name__)
        except Exception:
            sys.stderr.write("bag_watch cycle error: %s\n" % type(e).__name__)
    finally:
        _cycle_lock.release()


def maybe_cycle(B):
    """Called every ~60 s by the Watch Bot loop. review #4: starts the pass in its own daemon thread and returns at
    once, so the Watch Bot loop is never blocked. At most one pass runs at a time."""
    if mode() == "off":
        return None
    every = float(cfg().get("check_every_seconds", 240))
    if CLOCK() - _last_cycle[0] < every:
        return None
    if not _cycle_lock.acquire(blocking=False):
        return None
    _last_cycle[0] = CLOCK()
    if SYNC:
        try:
            return run_cycle(B)
        finally:
            _cycle_lock.release()
    try:
        threading.Thread(target=_cycle_thread, args=(B,), daemon=True).start()
    except Exception:
        _cycle_lock.release()
        raise
    return None


def stats():
    with db() as con:
        return {"active_users": con.execute("SELECT COUNT(*) FROM bw_users WHERE active=1").fetchone()[0],
                "coins": con.execute("SELECT COUNT(*) FROM bw_coins").fetchone()[0],
                "alerts": con.execute("SELECT COUNT(*) FROM bw_alerts").fetchone()[0],
                "queued": con.execute("SELECT COUNT(*) FROM bw_outbox").fetchone()[0]}


if __name__ == "__main__":
    a = sys.argv[1:]
    if a and a[0] == "stats":
        print(json.dumps(stats()))
    elif a and a[0] == "bags" and len(a) > 1:
        kind, w = classify(a[1])
        print(json.dumps({"kind": kind, "coins": read_bags(w, cfg())[0] if kind == "wallet" else None}, indent=1))
    else:
        print(__doc__)
