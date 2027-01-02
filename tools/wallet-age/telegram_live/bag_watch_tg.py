#!/usr/bin/env python3
"""Bag Watch (/bagwatch) for the Costco Cat Telegram bot (Dec 29 2026). Holder perk.

A holder DMs the bot their PUBLIC Solana wallet address once (or taps "Watch My Bags" on /tools, which opens the DM
with /start bagwatch and asks for the address). Bag Watch reads the coins that wallet holds (Portfolio Rug-Exposure
Scan holdings reader + dust/spam filter), keeps the top ~10 by dollar value, and checks them on the Watch Bot's
4-minute loop. If a coin's pool loses a lot of its money, trading dries up, the mint or freeze control changes, or a
few wallets start holding more and more of it, the holder gets a private message in plain words with the evidence.
"/bagwatch stop" turns it off. Alerts have cooldowns and only repeat if things get worse.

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
}
SKIP_MINTS = {
    "So11111111111111111111111111111111111111112",   # wrapped SOL / native SOL
    "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",  # USDC
    "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB",  # USDT
}
MAX_PRICED_MINTS = 120       # cap DexScreener lookups for huge wallets
AWAIT_SECONDS = 1800        # how long the bot waits for a pasted address after the prompt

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
  is_admin INTEGER DEFAULT 0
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
  PRIMARY KEY (user_id, mint)
);
CREATE TABLE IF NOT EXISTS bw_alerts (
  user_id INTEGER NOT NULL, mint TEXT NOT NULL, kind TEXT NOT NULL,
  sent_at REAL NOT NULL, level REAL,
  PRIMARY KEY (user_id, mint, kind)
);
"""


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


def db():
    con = sqlite3.connect(DB_PATH, timeout=15, factory=_Closing)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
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
        try:
            r = requests.get("https://api.dexscreener.com/tokens/v1/solana/" + ",".join(chunk), timeout=12,
                             headers={"User-Agent": "CostcoCatBot/bagwatch"})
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
            liq = _f((p.get("liquidity") or {}).get("usd")) or 0.0
            price = _f(p.get("priceUsd"))
            vol = _f((p.get("volume") or {}).get("h24")) or 0.0
            t = (p.get("txns") or {}).get("h24") or {}
            txns = (_f(t.get("buys")) or 0.0) + (_f(t.get("sells")) or 0.0)
            o = out.setdefault(m, {"price": None, "liq": 0.0, "vol24": 0.0, "txns24": 0.0, "top_liq": -1.0,
                                   "symbol": (p.get("baseToken") or {}).get("symbol"), "found": True})
            o["liq"] += liq
            o["vol24"] += vol
            o["txns24"] += txns
            if price is not None and liq >= o["top_liq"]:
                o["price"], o["top_liq"] = price, liq
        time.sleep(0.25)
    for m in mints:
        out.setdefault(m, {"price": None, "liq": None, "vol24": None, "txns24": None, "symbol": None, "found": False})
    return out


def fetch_rug(mint):
    """{ok, mint_auth, freeze_auth, conc} where conc = % of supply held by the top 10 non-pool holders."""
    if RUG_FN is not None:
        return RUG_FN(mint)
    import requests
    try:
        r = requests.get("https://api.rugcheck.xyz/v1/tokens/%s/report" % mint, timeout=15)
        if r.status_code != 200:
            return {"ok": False}
        d = r.json()
    except Exception:
        return {"ok": False}
    if not isinstance(d, dict) or not d.get("mint"):
        return {"ok": False}
    return summarize_rug(d)


def summarize_rug(d):
    pools = set()
    for mk in d.get("markets") or []:
        if isinstance(mk, dict):
            for k in ("liquidityA", "liquidityB", "pubkey"):
                if mk.get(k):
                    pools.add(mk.get(k))
    known = d.get("knownAccounts") or {}
    pcts = []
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
            pcts.append(p)
    conc = round(sum(sorted(pcts, reverse=True)[:10]), 2) if pcts else None
    return {"ok": True, "mint_auth": _authority(d, "mintAuthority"), "freeze_auth": _authority(d, "freezeAuthority"),
            "conc": conc}


def _authority(d, key):
    """Authority pubkey as a string. RugCheck puts the pubkey in token.<key>; the top-level field can be an
    account-info object, so only strings are used."""
    tok = d.get("token") if isinstance(d.get("token"), dict) else {}
    for v in (tok.get(key), d.get(key)):
        if isinstance(v, str) and v:
            return v
    return ""


def ccat_balance(wallet):
    """$CCAT held by a public wallet (ui amount), or None if the RPC failed."""
    if CCAT_FN is not None:
        return CCAT_FN(wallet)
    import watch_bot
    res, err = watch_bot._rpc("getTokenAccountsByOwner", [wallet, {"mint": CCAT_MINT}, {"encoding": "jsonParsed"}])
    if res is None:
        return None
    total = 0.0
    for item in (res.get("value") or []) if isinstance(res, dict) else []:
        try:
            total += _f(item["account"]["data"]["parsed"]["info"]["tokenAmount"]["uiAmount"]) or 0.0
        except (KeyError, TypeError):
            continue   # malformed token account row: skip it
    return total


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


def read_bags(wallet, c):
    """Return (coins, error)."""
    try:
        holdings = fetch_holdings(wallet)
    except Exception as e:
        return None, type(e).__name__
    if not isinstance(holdings, list):
        return None, "bad_holdings"
    mints = []
    for h in holdings:
        try:
            if h.get("mint") and float(h.get("amount") or 0) > 0 and h["mint"] not in mints:
                mints.append(h["mint"])
        except (KeyError, TypeError, ValueError):
            continue   # malformed holding row: skip it
    market = fetch_market(mints[:MAX_PRICED_MINTS]) if mints else {}
    if mints and all((market.get(m) or {}).get("error") for m in mints[:MAX_PRICED_MINTS]):
        return None, "market_busy"
    return select_coins(holdings, market, c), None


# ---------------- detection (pure, unit-tested) ----------------
def detect(coin, mk, rc, c, alerts):
    """Compare one watched coin with fresh data. Returns (events, updates).
    events: list of (kind, level, text). alerts: {kind: (sent_at, level)} for cooldown / worse-only repeats."""
    events, upd = [], {}
    now = CLOCK()
    cooldown = float(c.get("alert_cooldown_seconds", 21600))

    def allowed(kind, level, worse_by):
        prev = alerts.get(kind)
        if not prev:
            return True
        sent_at, prev_level = prev
        if now - sent_at >= cooldown:
            return True
        return prev_level is not None and level >= prev_level + worse_by

    sym = coin.get("symbol") or "?"
    ok_mk = bool(mk) and not mk.get("error") and mk.get("found")
    if ok_mk:
        liq = mk.get("liq")
        if liq is not None:
            base = coin.get("base_liq")
            if base is None:
                upd["base_liq"] = liq
            elif base > 0:
                drop = (base - liq) / base * 100.0
                if drop >= float(c.get("liq_drop_pct", 30)) and allowed("liq", drop, 15):
                    events.append(("liq", drop, "\U0001F4A7 $%s: the trading pool lost %.0f%% of its money (%s -> %s). "
                                   "When a pool drains, it can become hard or impossible to sell." % (sym, drop, usd(base), usd(liq))))
                    upd["base_liq"] = liq
                elif liq > base:
                    upd["base_liq"] = liq      # pool grew: track the new high
            upd["last_liq"] = liq
        vol = mk.get("vol24")
        txns = mk.get("txns24")
        if vol is not None:
            base_v = coin.get("base_vol")
            if base_v is None:
                upd["base_vol"] = vol
                upd["base_txns"] = txns
            elif base_v >= 1000:
                drop = (base_v - vol) / base_v * 100.0
                quiet = txns is not None and txns <= 5
                if (drop >= float(c.get("volume_drop_pct", 80)) or quiet) and drop >= 50 and allowed("volume", drop, 10):
                    events.append(("volume", drop, "\U0001F4C9 $%s: trading dried up. 24h volume went from %s to %s%s. "
                                   "Few buyers can mean it gets hard to sell." % (
                                       sym, usd(base_v), usd(vol),
                                       "" if txns is None else " (%d trades in 24h)" % int(txns))))
                elif vol > base_v:
                    upd["base_vol"] = vol
                    upd["base_txns"] = txns
            upd["last_vol"] = vol
    if rc and rc.get("ok"):
        if coin.get("auth_known"):
            for col, key, label, can in (("mint_auth", "mint_auth", "mint control", "make more tokens"),
                                         ("freeze_auth", "freeze_auth", "freeze control", "freeze wallets so they can't sell")):
                old, new = coin.get(col) or "", rc.get(key) or ""
                if new != old:
                    if new:
                        what = "was turned on" if not old else "changed to a different wallet"
                        events.append((key, 1.0, "\U0001F511 $%s: the %s %s (%s). Whoever holds it can %s." % (
                            sym, label, what, short(new), can)))
                    # turned off = safer; just record it
                    upd[col] = new
        else:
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
                if jump >= float(c.get("concentration_jump_points", 10)) and allowed("conc", jump, 5):
                    events.append(("conc", jump, "\U0001F40B $%s: a few wallets now hold more of it. The top 10 holders went "
                                   "from %.1f%% to %.1f%% of the supply. If they sell, the price can drop fast." % (sym, base_c, conc)))
                    upd["base_conc"] = conc
                elif conc < base_c:
                    upd["base_conc"] = conc
            upd["last_conc"] = conc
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
    return False


def _is_admin(B, frm):
    try:
        return (frm or {}).get("id") in B.admin_ids()
    except Exception:
        return False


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


def start_watch(uid, wallet, is_admin):
    c = cfg()
    ok, msg = holder_check(wallet, is_admin, c)
    if not ok:
        return msg
    coins, err = read_bags(wallet, c)
    if err:
        return "\U0001F392 I couldn't read that wallet right now. Please try again in a minute."
    now = CLOCK()
    with _lock, db() as con:
        n = con.execute("SELECT COUNT(*) FROM bw_users WHERE active=1 AND user_id<>?", (int(uid),)).fetchone()[0]
        if n >= int(c.get("max_users", 200)):
            return "\U0001F392 Bag Watch is full right now. Please try again later."
        con.execute("INSERT INTO bw_users(user_id, wallet, active, awaiting_until, added_at, holdings_at, is_admin) "
                    "VALUES (?,?,1,0,?,?,?) ON CONFLICT(user_id) DO UPDATE SET wallet=excluded.wallet, active=1, "
                    "awaiting_until=0, added_at=excluded.added_at, holdings_at=excluded.holdings_at, dm_fails=0, paused=0, "
                    "is_admin=excluded.is_admin", (int(uid), wallet, now, now, 1 if is_admin else 0))
        con.execute("DELETE FROM bw_coins WHERE user_id=?", (int(uid),))
        con.execute("DELETE FROM bw_alerts WHERE user_id=?", (int(uid),))
        dm_waiting.clear(uid, "bagwatch")
        for x in coins:
            con.execute("INSERT OR REPLACE INTO bw_coins(user_id, mint, symbol, value_usd) VALUES (?,?,?,?)",
                        (int(uid), x["mint"], x["symbol"], x["value_usd"]))
    return ("\u2705 Bag Watch is on for wallet %s.\n\n%s\n\nI'll message you here if a coin's pool loses a lot of its money, "
            "trading dries up, the mint or freeze control changes, or a few wallets start holding more of it. "
            "I re-check your coins every hour, so new buys get picked up.\n\n/bagwatch status \u00B7 /bagwatch stop\n\n%s"
            % (short(wallet), coin_lines(coins), NFA))


def clear_awaiting(uid):
    """Another tool asked this member something newer: drop Bag Watch's saved prompt."""
    with _lock, db() as con:
        con.execute("UPDATE bw_users SET awaiting_until=0 WHERE user_id=?", (int(uid),))
    dm_waiting.clear(uid, "bagwatch")


def stop_watch(uid):
    dm_waiting.clear(uid, "bagwatch")
    with _lock, db() as con:
        con.execute("UPDATE bw_users SET active=0, awaiting_until=0 WHERE user_id=?", (int(uid),))
        con.execute("DELETE FROM bw_coins WHERE user_id=?", (int(uid),))
        con.execute("DELETE FROM bw_alerts WHERE user_id=?", (int(uid),))
    return "\U0001F392 Bag Watch is off. Your wallet address is no longer being watched. Send /bagwatch to turn it on again."


def status_text(uid):
    st = user_state(uid)
    if not st or not st.get("active"):
        return "\U0001F392 Bag Watch is off for you. Send /bagwatch to start."
    coins = watched_coins(uid)
    when = st.get("holdings_at") or st.get("added_at")
    return ("\U0001F392 Bag Watch is on for wallet %s.\n%s\nLast holdings check: %s\n\n/bagwatch stop turns it off." % (
        short(st.get("wallet")), coin_lines(coins),
        time.strftime("%b %-d, %-I:%M %p", time.localtime(when)) + " PT" if when else "n/a"))


def set_awaiting(uid):
    with _lock, db() as con:
        con.execute("INSERT INTO bw_users(user_id, awaiting_until) VALUES (?,?) ON CONFLICT(user_id) DO UPDATE SET "
                    "awaiting_until=excluded.awaiting_until", (int(uid), CLOCK() + AWAIT_SECONDS))
    dm_waiting.set_waiting(uid, "bagwatch", AWAIT_SECONDS)   # shared with guided tools: the newest prompt wins


def _delete(B, msg, why):
    try:
        chat_id = (msg.get("chat") or {}).get("id")
        if getattr(B, "DRY_RUN", False):
            B.log("WOULD_deleteMessage", why=why, message_id=msg.get("message_id"))
        else:
            B.act("deleteMessage", why, chat_id=chat_id, message_id=int(msg.get("message_id")))
    except Exception:
        sys.stderr.write("bag_watch: could not delete message\n")


def _reply(B, chat_id, text, why):
    B.send(text, why, chat_id=chat_id)


def _allowed_mode(B, frm):
    m = mode()
    return m == "public" or (m == "admins" and _is_admin(B, frm))


def handle_private(B, msg):
    """DM handler. Returns True if the message was handled by Bag Watch."""
    if mode() == "off":
        return False
    frm = msg.get("from") or {}
    uid = frm.get("id") or 0
    chat_id = (msg.get("chat") or {}).get("id")
    text = (msg.get("text") or "").strip()
    if not uid or frm.get("is_bot") or not text:
        return False
    m = re.match(r"^/([a-zA-Z_]+)(?:@(\w+))?\b(.*)$", text, re.S)
    cmd = m.group(1).lower() if m else None
    rest = (m.group(3) or "").strip() if m else ""
    if m and m.group(2) and m.group(2).lower() != BOT_USERNAME.lower():
        return False
    is_admin = _is_admin(B, frm)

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
        if low in ("stop", "off"):
            _reply(B, chat_id, stop_watch(uid), "private:/bagwatch:stop")
        elif low == "status":
            _reply(B, chat_id, status_text(uid), "private:/bagwatch:status")
        elif not rest:
            set_awaiting(uid)
            _reply(B, chat_id, prompt_text(), "private:/bagwatch")
        else:
            _take_address(B, msg, uid, chat_id, rest, is_admin)
        return True
    if cmd is not None:
        return False
    # bare text in the DM: only treat it as a wallet if this user was prompted, or it is clearly a secret
    # pasted right after the prompt.
    st = user_state(uid)
    # DB flag survives restarts; a newer guided-tool prompt clears it (clear_awaiting) and owns dm_waiting meanwhile.
    awaiting = bool(st and (st.get("awaiting_until") or 0) > CLOCK()) and dm_waiting.current(uid) in (None, "bagwatch")
    kind, wallet = classify(text)
    if kind == "secret":
        if not awaiting:
            return False
        _delete(B, msg, "bagwatch_secret_paste")
        B.log("bag_watch_secret_refused", user_id=uid)
        _reply(B, chat_id, secret_text(), "private:bagwatch:secret")
        return True
    if not awaiting:
        return False
    if kind == "wallet":
        if not _allowed_mode(B, frm):
            return False
        _take_address(B, msg, uid, chat_id, text, is_admin, already=wallet)
        return True
    return False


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
        return
    _reply(B, chat_id, start_watch(uid, wallet, is_admin), "private:bagwatch:start")
    B.log("bag_watch_setup", user_id=uid)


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
    if not _allowed_mode(B, msg):
        return False
    rest = (rest or "").strip()
    if rest and is_secret(rest):
        _delete(B, msg, "bagwatch_secret_paste")
        B.log("bag_watch_secret_refused", where="group")
        B.send(secret_text(), "command:/bagwatch:secret", thread=B.msg_thread(msg))
        return True
    markup = {"inline_keyboard": [[{"text": "\U0001F392 Open Bag Watch in DM", "url": DEEP_LINK}]]}
    B.send("\U0001F392 Bag Watch works in a private chat with me. Tap below, then send your PUBLIC wallet address. "
           "Never share your seed phrase.", "command:/bagwatch", reply_to=msg.get("message_id"),
           thread=B.msg_thread(msg), reply_markup=markup)
    return True


# ---------------- background cycle (called from the Watch Bot loop) ----------------
def _send(B, uid, text):
    try:
        res = B.send(text, "bag_watch_alert", chat_id=int(uid))
        return bool(res and res.get("ok"))
    except Exception:
        return False


def refresh_holdings(c, now):
    with db() as con:
        rows = [dict(r) for r in con.execute("SELECT * FROM bw_users WHERE active=1 AND paused=0")]
    for u in rows:
        if now - (u.get("holdings_at") or 0) < float(c.get("holdings_refresh_seconds", 3600)):
            continue
        if c.get("holders_only", True) and not u.get("is_admin"):
            bal = ccat_balance(u["wallet"])
            if bal is not None and bal < float(c.get("min_ccat", 1000000)):
                with _lock, db() as con:
                    con.execute("UPDATE bw_users SET active=0 WHERE user_id=?", (u["user_id"],))
                    con.execute("DELETE FROM bw_coins WHERE user_id=?", (u["user_id"],))
                continue
        coins, err = read_bags(u["wallet"], c)
        if err:
            continue
        keep = {x["mint"] for x in coins}
        with _lock, db() as con:
            old = {r[0] for r in con.execute("SELECT mint FROM bw_coins WHERE user_id=?", (u["user_id"],))}
            for gone in old - keep:
                con.execute("DELETE FROM bw_coins WHERE user_id=? AND mint=?", (u["user_id"], gone))
                con.execute("DELETE FROM bw_alerts WHERE user_id=? AND mint=?", (u["user_id"], gone))
            for x in coins:
                if x["mint"] in old:
                    con.execute("UPDATE bw_coins SET symbol=?, value_usd=? WHERE user_id=? AND mint=?",
                                (x["symbol"], x["value_usd"], u["user_id"], x["mint"]))
                else:
                    con.execute("INSERT INTO bw_coins(user_id, mint, symbol, value_usd) VALUES (?,?,?,?)",
                                (u["user_id"], x["mint"], x["symbol"], x["value_usd"]))
            con.execute("UPDATE bw_users SET holdings_at=? WHERE user_id=?", (now, u["user_id"]))
        time.sleep(0.3)


def run_cycle(B, dry=False):
    """One Bag Watch pass. Returns [(uid, text)] alerts. No network calls when nobody is watching."""
    if mode() == "off":
        return []
    c = cfg()
    now = CLOCK()
    refresh_holdings(c, now)
    with db() as con:
        coins = [dict(r) for r in con.execute(
            "SELECT c.* FROM bw_coins c JOIN bw_users u ON u.user_id=c.user_id WHERE u.active=1 AND u.paused=0 "
            "ORDER BY c.user_id, c.value_usd DESC")]
    if not coins:
        return []
    mints = list(dict.fromkeys(x["mint"] for x in coins))[:int(c.get("max_mints_per_cycle", 150))]
    market = fetch_market(mints)
    rugs = {}
    for m in mints:
        rugs[m] = fetch_rug(m)
        time.sleep(0.4)
    pending = {}
    for coin in coins:
        if coin["mint"] not in market:
            continue
        with db() as con:
            alerts = {r["kind"]: (r["sent_at"], r["level"]) for r in con.execute(
                "SELECT kind, sent_at, level FROM bw_alerts WHERE user_id=? AND mint=?", (coin["user_id"], coin["mint"]))}
        events, upd = detect(coin, market.get(coin["mint"]), rugs.get(coin["mint"]), c, alerts)
        with _lock, db() as con:
            sets = [(k, v) for k, v in upd.items() if k in COIN_UPDATE_COLUMNS]
            if sets:
                for k, v in sets:
                    con.execute(_COIN_UPDATE_SQL[k], (v, coin["user_id"], coin["mint"]))
        if events:
            pending.setdefault(coin["user_id"], []).append((coin, events))
    sent = []
    for uid, items in pending.items():
        lines = ["\U0001F392 Bag Watch alert", ""]
        for coin, events in items:
            for _, _, t in events:
                lines.append(t)
            lines.append("Coin: %s" % coin["mint"])
            lines.append("")
        lines.append("/bagwatch status \u00B7 /bagwatch stop")
        lines.append("")
        lines.append(NFA)
        text = "\n".join(lines)
        ok = True if dry else _send(B, uid, text)
        with _lock, db() as con:
            if ok:
                for coin, events in items:
                    for kind, level, _ in events:
                        con.execute("INSERT OR REPLACE INTO bw_alerts(user_id, mint, kind, sent_at, level) VALUES (?,?,?,?,?)",
                                    (uid, coin["mint"], kind, now, level))
                con.execute("UPDATE bw_users SET dm_fails=0 WHERE user_id=?", (uid,))
            elif not dry:
                con.execute("UPDATE bw_users SET dm_fails=dm_fails+1 WHERE user_id=?", (uid,))
                con.execute("UPDATE bw_users SET paused=1 WHERE user_id=? AND dm_fails>=3", (uid,))
        sent.append((uid, text))
        try:
            B.log("bag_watch_alert", user_id=uid, coins=[x["mint"] for x, _ in items], delivered=ok, dry=dry)
        except Exception as e:
            sys.stderr.write("bag_watch alert log failed: %s\n" % type(e).__name__)
    return sent


def maybe_cycle(B):
    """Called every ~60 s by the Watch Bot loop; runs a pass every check_every_seconds."""
    if mode() == "off":
        return None
    every = float(cfg().get("check_every_seconds", 240))
    if CLOCK() - _last_cycle[0] < every:
        return None
    if not _cycle_lock.acquire(blocking=False):
        return None
    try:
        _last_cycle[0] = CLOCK()
        return run_cycle(B)
    finally:
        _cycle_lock.release()


def stats():
    with db() as con:
        return {"active_users": con.execute("SELECT COUNT(*) FROM bw_users WHERE active=1").fetchone()[0],
                "coins": con.execute("SELECT COUNT(*) FROM bw_coins").fetchone()[0],
                "alerts": con.execute("SELECT COUNT(*) FROM bw_alerts").fetchone()[0]}


if __name__ == "__main__":
    a = sys.argv[1:]
    if a and a[0] == "stats":
        print(json.dumps(stats()))
    elif a and a[0] == "bags" and len(a) > 1:
        kind, w = classify(a[1])
        print(json.dumps({"kind": kind, "coins": read_bags(w, cfg())[0] if kind == "wallet" else None}, indent=1))
    else:
        print(__doc__)
