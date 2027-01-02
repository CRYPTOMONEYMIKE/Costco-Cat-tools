#!/usr/bin/env python3
"""/alerts Personal Alerts for the Costco Cat bot (Dec 30 2026).

Holders opt in, in a private chat with @CostcopussycatCCAT_bot, to get direct-message alerts:
  1. Red Flag: a coin on their watchlist gets a Costco Cat Red Flag (research_work/redflags_posted.json).
  2. Big move / cooling off: a watchlist coin moves sharply (1h or 24h price change) or its trading cools off
     (reuses cooling_off_tg.resolve / analyse).
  3. Fear & Greed: the crypto Fear & Greed Index crosses into Extreme Fear or Extreme Greed
     (reuses fear_greed_tg._load / _label).
Everything is one tap: inline buttons to turn alerts on, pick alert types, add or remove coins, pause and stop.
Plain wording, an "Stop alerts" button on every alert, at most max_per_day alerts per user per PT day.
Only users who started the bot privately and tapped "Turn on alerts" are messaged (Telegram only lets a bot DM a
user who started it). A user who blocks the bot is paused after repeated failures.
TODO (holders): there is no existing check that links a Telegram user to $CCAT holdings (Bag Watch checks a pasted
wallet), so Personal Alerts is open to members for now. Add a holder check here when one exists.
The background checker rides the Watch Bot loop inside the bot process (watch_bot._loop -> maybe_cycle).
Config: config.json -> "personal_alerts": {"mode": "off|admins|public", ...}.
"""
import json
import math
import os
import re
import sqlite3
import sys
import threading
import time
import urllib.parse

# A7 (Kepler #2, Dec 30 2026): quiet hours and the daily cap use B.C. Pacific time (America/Vancouver). Since the 2026
# time-zone change, Vancouver stays on UTC-7 all winter, unlike America/Los_Angeles (UTC-8 in winter). If the zone
# can't load, non-urgent alerts are held instead of using the host's time zone.
TZ_NAME = "America/Vancouver"
try:
    from zoneinfo import ZoneInfo
    TZ = ZoneInfo(TZ_NAME)
except Exception:  # noqa: BLE001
    TZ = None

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = "alerts"
CFG_PATH = os.path.join(HERE, "config.json")
DB_PATH = os.environ.get("PERSONAL_ALERTS_DB") or os.path.join(HERE, "personal_alerts.sqlite")
POSTED_PATH = os.environ.get("PERSONAL_ALERTS_POSTED") or os.path.join(HERE, "research_work", "redflags_posted.json")
BOT_USERNAME = "CostcopussycatCCAT_bot"
DEEP_LINK = "https://t.me/%s?start=alerts" % BOT_USERNAME
COMMANDS = ("alerts", "myalerts")
MENU_BUTTON = {"text": "\U0001F514 Personal Alerts", "callback_data": "alerts:open"}
ICON = "\U0001F514"
NFA = "NFA \u00B7 DYOR \U0001F431\U0001F6E1\uFE0F"
TYPES = ("redflag", "moves", "fng")
TYPE_LABEL = {"redflag": "\U0001F6A9 Red Flags on my coins", "moves": "\U0001F4C9 Big moves & cooling off",
              "fng": "\U0001F628 Fear & Greed extremes"}
DEFAULTS = {
    "mode": "off",
    "check_every_seconds": 600,
    "max_per_day": 3,
    "max_coins": 10,
    "max_users": 500,
    "move_1h_pct": 20.0,
    "move_24h_pct": 40.0,
    "coin_cooldown_seconds": 21600,
    "add_wait_seconds": 600,
    "action_cooldown_seconds": 2,
    "lookup_cooldown_seconds": 5,
    "quiet_start_hour": 22,
    "quiet_end_hour": 8,
}
SOL_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")
TICKER_RE = re.compile(r"^\$?[A-Za-z0-9]{1,15}$")
LINK_RE = re.compile(r"^(?:https?://)?(?:www\.)?(?:dexscreener\.com/solana|solscan\.io/token)/([1-9A-HJ-NP-Za-km-z]{32,44})/?(?:[?#]\S*)?$", re.I)
CMD_RE = re.compile(r"^/([a-zA-Z_]+)(?:@(\w+))?(?![A-Za-z0-9_])(.*)$", re.S)
REDFLAG_MAX_AGE = 3 * 86400     # never alert on a Red Flag older than 3 days (e.g. after downtime)

CLOCK = time.time
SYNC = False
RESOLVE_FN = None     # test hook: (kind, value) -> (mint, symbol)
MARKET_FN = None      # test hook: [mints] -> {mint: pair dict}
FNG_FN = None         # test hook: () -> newest-first [(value, ts)]
_lock = threading.RLock()
_cycle_lock = threading.Lock()
_last_cycle = [0.0]
_cool = {}


# A12: every numeric setting is range-checked; a bad value falls back to the default.
LIMITS = {
    "check_every_seconds": (60, 86400),
    "max_per_day": (1, 50),
    "max_coins": (1, 50),
    "max_users": (1, 100000),
    "move_1h_pct": (0.1, 10000.0),
    "move_24h_pct": (0.1, 10000.0),
    "coin_cooldown_seconds": (0, 7 * 86400),
    "add_wait_seconds": (30, 3600),
    "action_cooldown_seconds": (0, 60),
    "lookup_cooldown_seconds": (0, 300),
    "quiet_start_hour": (0, 23),
    "quiet_end_hour": (0, 23),
}


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH) as f:
            c.update(json.load(f).get("personal_alerts") or {})
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("personal_alerts config read failed: %s\n" % type(e).__name__)
    for k, (lo, hi) in LIMITS.items():
        v = c.get(k)
        try:
            if isinstance(v, bool) or v is None:
                raise ValueError(k)
            v = float(v)
            if not math.isfinite(v) or v < lo or v > hi:
                raise ValueError(k)
            c[k] = int(v) if isinstance(DEFAULTS[k], int) else v
        except (TypeError, ValueError, OverflowError):
            c[k] = DEFAULTS[k]
    return c


def mode():
    m = str(cfg().get("mode", "off")).lower()
    return m if m in ("admins", "public") else "off"


def is_on():
    return mode() != "off"


def handles(cmd):
    return str(cmd or "").lower() in COMMANDS and is_on()


def _log(B, action, **kw):
    try:
        B.log(action, **kw)
    except Exception:  # noqa: BLE001
        sys.stderr.write("personal_alerts: %s\n" % action)


def _is_admin(B, frm):
    try:
        return (frm or {}).get("id") in B.admin_ids()
    except Exception:  # noqa: BLE001
        return False


def _admin_set(B):
    try:
        return set(B.admin_ids())
    except Exception:  # noqa: BLE001
        return set()


def allowed(B, frm):
    m = mode()
    if m == "public":
        return True
    if m == "admins":
        return _is_admin(B, frm)
    return False


def _local(ts):
    if TZ is None:
        return time.gmtime(ts)   # A7: never the host zone; callers hold non-urgent alerts when TZ is None
    return __import__("datetime").datetime.fromtimestamp(ts, TZ).timetuple()


def day_key(ts=None):
    return time.strftime("%Y-%m-%d", _local(CLOCK() if ts is None else ts))


def in_quiet_hours(ts=None):
    if TZ is None:
        return True   # A7: time zone unavailable, so hold non-urgent alerts
    c = cfg()
    h = _local(CLOCK() if ts is None else ts).tm_hour
    s, e = int(c.get("quiet_start_hour", 22)), int(c.get("quiet_end_hour", 8))
    if s == e:
        return False
    return (h >= s or h < e) if s > e else (s <= h < e)


# ---------------- storage ----------------
SCHEMA = """
CREATE TABLE IF NOT EXISTS pa_users (
  user_id INTEGER PRIMARY KEY,
  started INTEGER DEFAULT 0,
  subscribed INTEGER DEFAULT 0,
  paused INTEGER DEFAULT 0,
  redflag INTEGER DEFAULT 1,
  moves INTEGER DEFAULT 1,
  fng INTEGER DEFAULT 1,
  awaiting_until REAL DEFAULT 0,
  day TEXT,
  sent_today INTEGER DEFAULT 0,
  dm_fails INTEGER DEFAULT 0,
  created_at REAL,
  updated_at REAL
);
CREATE TABLE IF NOT EXISTS pa_coins (
  user_id INTEGER NOT NULL,
  mint TEXT NOT NULL,
  symbol TEXT,
  added_at REAL,
  PRIMARY KEY (user_id, mint)
);
CREATE TABLE IF NOT EXISTS pa_sent (
  user_id INTEGER NOT NULL,
  kind TEXT NOT NULL,
  ref TEXT NOT NULL,
  at REAL,
  PRIMARY KEY (user_id, kind, ref)
);
CREATE TABLE IF NOT EXISTS pa_state (k TEXT PRIMARY KEY, v TEXT);
"""


class _Closing(sqlite3.Connection):
    def __exit__(self, *a):
        try:
            return super().__exit__(*a)
        finally:
            self.close()


def _secure_db_file():
    """A15: the database (user IDs and watchlists) is readable only by the bot's own user."""
    try:
        if not os.path.exists(DB_PATH):
            fd = os.open(DB_PATH, os.O_CREAT | os.O_WRONLY, 0o600)
            os.close(fd)
        if (os.stat(DB_PATH).st_mode & 0o077) != 0:
            os.chmod(DB_PATH, 0o600)
    except OSError:
        pass


def db():
    _secure_db_file()
    con = sqlite3.connect(DB_PATH, timeout=10, factory=_Closing)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    cols = {r[1] for r in con.execute("PRAGMA table_info(pa_users)")}
    if "subscribed_at" not in cols:   # A9/A10: when this user last turned alerts on
        con.execute("ALTER TABLE pa_users ADD COLUMN subscribed_at REAL DEFAULT 0")
    return con


def get_user(uid):
    with db() as con:
        r = con.execute("SELECT * FROM pa_users WHERE user_id=?", (int(uid),)).fetchone()
        return dict(r) if r else None


def coins(uid):
    with db() as con:
        return [dict(r) for r in con.execute("SELECT * FROM pa_coins WHERE user_id=? ORDER BY added_at", (int(uid),))]


def _touch(con, uid, started=True):
    now = CLOCK()
    con.execute("INSERT OR IGNORE INTO pa_users(user_id, created_at, updated_at) VALUES (?,?,?)", (int(uid), now, now))
    if started:
        con.execute("UPDATE pa_users SET started=1, updated_at=? WHERE user_id=?", (now, int(uid)))


def state_get(k, default=None):
    with db() as con:
        r = con.execute("SELECT v FROM pa_state WHERE k=?", (k,)).fetchone()
    if not r:
        return default
    try:
        return json.loads(r[0])
    except Exception:  # noqa: BLE001
        return default


def state_set(k, v):
    with _lock, db() as con:
        con.execute("INSERT OR REPLACE INTO pa_state(k, v) VALUES (?,?)", (k, json.dumps(v)))


# ---------------- posted Red Flags ----------------
def _finite(v):
    try:
        v = float(v)
    except (TypeError, ValueError, OverflowError):
        return None
    return v if math.isfinite(v) else None


def load_posted(path=None):
    """{mint: {"symbol": str, "ts": float, "fp": str}} of posted Costco Cat Red Flags. Unreadable -> None (unknown)."""
    try:
        with open(path or POSTED_PATH) as f:
            d = json.load(f)
    except Exception:  # noqa: BLE001
        return None
    if not isinstance(d, dict):
        return None
    out = {}
    for mint, v in d.items():
        if not isinstance(mint, str) or not SOL_RE.match(mint) or not isinstance(v, dict):
            continue
        if v.get("posted_tg") is False or v.get("duplicate_deleted"):
            continue
        ts = v.get("ts")
        if isinstance(ts, bool) or not isinstance(ts, (int, float)):
            continue
        ts = _finite(ts)   # A11: NaN, inf or absurd values are skipped, never crash a cycle
        if ts is None or ts <= 0 or ts > 4102444800:   # after year 2100 is not a real post time
            continue
        fp = v.get("fingerprint")
        if not isinstance(fp, str) or not fp.strip() or len(fp) > 200:
            mid = v.get("message_id")
            fp = "msg:%s" % mid if isinstance(mid, (int, str)) and not isinstance(mid, bool) and str(mid).strip() else ""
        # A9: dedupe by the stored fingerprint (or message ID), so a changed timestamp doesn't re-alert
        out[mint] = {"symbol": clean(v.get("symbol"), 15), "ts": ts, "fp": fp.strip()}
    return out


def clean(s, n=30):
    s = re.sub(r"[^A-Za-z0-9 ._\-$]", "", str(s or ""))[:n].strip()
    return s


# ---------------- market data (reuses Cooling-Off Check and Fear & Greed) ----------------
def official_ccat():
    try:
        with open(CFG_PATH) as f:
            ca = json.load(f).get("contract_address")
        return ca if isinstance(ca, str) and SOL_RE.match(ca) else None
    except Exception:  # noqa: BLE001
        return None


def resolve_coin(kind, val):
    """(mint, symbol). Raises cooling_off_tg.NotFound / Ambiguous or other errors."""
    if RESOLVE_FN is not None:
        return RESOLVE_FN(kind, val)
    import cooling_off_tg as CO
    ccat = official_ccat()
    if kind == "ticker" and val == "CCAT" and ccat:
        return ccat, "CCAT"   # many copycats use $CCAT; the ticker means the official coin
    CO._deadline.at = time.monotonic() + CO.CHECK_DEADLINE
    try:
        pair, mint = CO.resolve(kind, val)
    except CO.NotFound:
        if kind == "address" and SOL_RE.match(val):
            return val, "CCAT" if val == ccat else val[:4] + "..." + val[-4:]
        raise
    finally:
        CO._deadline.at = None
    if kind == "address" and SOL_RE.match(val):
        # C1: a token address the user sent is always the coin saved, never another coin from the pair.
        # N1 (Kepler #2, Dec 30 2026): a DexScreener link usually carries the PAIR address. When val is not the
        # pair's base or quote token but is the pair's own address, save the base token the resolver returned
        # (cooling_off_tg.resolve finds it through DexScreener's /latest/dex/pairs/solana/<pair> endpoint).
        base_addr = (pair.get("baseToken") or {}).get("address")
        quote_addr = (pair.get("quoteToken") or {}).get("address")
        if val in (base_addr, quote_addr) or pair.get("pairAddress") != val:
            mint = val
        elif isinstance(base_addr, str) and SOL_RE.match(base_addr) and base_addr == mint:
            pass   # pair link: keep the base token mint
        else:
            raise CO.NotFound(val)
    base = pair.get("baseToken") or {}
    if base.get("address") != mint:
        quote = pair.get("quoteToken") or {}
        base = quote if quote.get("address") == mint else {}
    return mint, clean(base.get("symbol"), 15) or (val[:4] + "..." + val[-4:] if kind == "address" else clean(val, 15))


def market(mints):
    """{mint: best Solana pair}. Missing coins are simply absent."""
    if MARKET_FN is not None:
        return MARKET_FN(mints)
    import cooling_off_tg as CO
    out = {}
    mints = list(dict.fromkeys(mints))
    CO._deadline.at = time.monotonic() + 60.0
    try:
        for i in range(0, len(mints), 30):
            chunk = mints[i:i + 30]
            try:
                data = CO._json(CO.TOKEN_URL % urllib.parse.quote(",".join(chunk), safe=","))
                pairs = CO._pairs(data)
            except Exception as e:  # noqa: BLE001
                sys.stderr.write("personal_alerts market fetch failed: %s\n" % type(e).__name__)
                continue
            for m in chunk:
                mine = [p for p in pairs if (p.get("baseToken") or {}).get("address") == m]
                best = CO._best(mine)
                if best is not None:
                    out[m] = best
    finally:
        CO._deadline.at = None
    return out


def fng_rows():
    if FNG_FN is not None:
        return FNG_FN()
    import fear_greed_tg as FG
    FG._deadline.at = time.monotonic() + FG.CHECK_DEADLINE
    try:
        return FG._load()
    finally:
        FG._deadline.at = None


def fng_label(n):
    import fear_greed_tg as FG
    return FG._label(n)


def coin_signals(pair):
    """List of (kind, text) for one pair: sharp moves and cooling off. Bad data -> no signal."""
    try:
        return _coin_signals(pair)
    except Exception:  # noqa: BLE001 - A11: a malformed pair gives no signal instead of aborting the cycle
        return []


def _coin_signals(pair):
    import cooling_off_tg as CO
    c = cfg()
    out = []
    chg = pair.get("priceChange") if isinstance(pair, dict) else None
    pc1 = CO._num(chg.get("h1")) if isinstance(chg, dict) else None
    pc24 = CO._num(chg.get("h24")) if isinstance(chg, dict) else None
    t1, t24 = float(c.get("move_1h_pct", 20.0)), float(c.get("move_24h_pct", 40.0))
    if pc1 is not None and math.isfinite(pc1) and abs(pc1) >= t1:
        out.append(("move1h", "moved %+.1f%% in the last hour" % pc1))
    elif pc24 is not None and math.isfinite(pc24) and abs(pc24) >= t24:
        out.append(("move24h", "moved %+.1f%% in the last 24 hours" % pc24))
    try:
        a = CO.analyse(pair)
        if str(a.get("verdict", "")).startswith("cooling off"):
            out.append(("cool", "trading is cooling off (last hour at %d%% of its earlier hourly average)%s" % (
                round((a.get("ratio") or 0) * 100), ", while the price looks calm" if a.get("calm") else "")))
    except Exception:  # noqa: BLE001 - unknown data, no signal
        pass
    return out


# ---------------- screens ----------------
def _btn(text, data):
    return {"text": text, "callback_data": data}


def panel(uid):
    u = get_user(uid) or {}
    cs = coins(uid)
    on = bool(u.get("subscribed"))
    lines = [ICON + " Personal Alerts", ""]
    if not on:
        lines.append("Get a private message here when something happens that you care about.")
    elif u.get("paused"):
        lines.append("Status: paused. Tap Resume to start getting alerts again.")
    else:
        lines.append("Status: on.")
    lines.append("")
    lines.append("Alert types:")
    for t in TYPES:
        lines.append("%s %s" % ("\u2705" if u.get(t, 1) else "\u2B1C", TYPE_LABEL[t]))
    lines.append("")
    if cs:
        lines.append("Your coins:")
        for x in cs:
            lines.append("\u2022 $%s  %s" % (x.get("symbol") or "?", x["mint"]))
    else:
        lines.append("Your coins: none yet. Tap Add a coin.")
    lines.append("")
    lines.append("At most %d alerts a day. Overnight (10 PM to 8 AM Pacific), only Red Flag alerts are sent. "
                 "Every alert has a Stop alerts button." % int(cfg().get("max_per_day", 3)))   # A16
    lines.append(NFA)
    rows = []
    if not on:
        rows.append([_btn("\U0001F514 Turn on alerts", "alerts:on")])
    for t in TYPES:
        rows.append([_btn(("\u2705 " if u.get(t, 1) else "\u2B1C ") + TYPE_LABEL[t], "alerts:t:" + t)])
    r = [_btn("\u2795 Add a coin", "alerts:add")]
    if cs:
        r.append(_btn("\u2796 Remove a coin", "alerts:rm"))
    rows.append(r)
    if on:
        rows.append([_btn("\u25B6\uFE0F Resume" if u.get("paused") else "\u23F8\uFE0F Pause", "alerts:resume" if u.get("paused") else "alerts:pause")])
        rows.append([_btn("\U0001F6D1 Stop alerts", "alerts:off")])
    return "\n".join(lines), {"inline_keyboard": rows}


ALERT_BUTTONS = {"inline_keyboard": [[_btn("\u2699\uFE0F My alerts", "alerts:home"), _btn("\U0001F6D1 Stop alerts", "alerts:off")]]}


def _send_panel(B, uid, edit_msg=None):
    text, markup = panel(uid)
    if edit_msg is not None:
        try:
            res = B.act("editMessageText", "personal_alerts_panel", chat_id=int(uid), message_id=int(edit_msg),
                        text=text, reply_markup=markup)
            if res and res.get("ok"):
                return
            if "not modified" in str((res or {}).get("description") or "").lower():
                return
        except Exception:  # noqa: BLE001
            pass
    B.send(text, "personal_alerts_panel", chat_id=int(uid), reply_markup=markup)


def _answer(B, cb, text=None):
    try:
        kw = {"callback_query_id": cb.get("id")}
        if text:
            kw["text"] = text
        B.act("answerCallbackQuery", "personal_alerts_tap", **kw)
    except Exception:  # noqa: BLE001
        pass


def _secret(text):
    s = str(text or "").strip()
    if not s:
        return False
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(s):
            return True
    except Exception:  # noqa: BLE001
        pass
    try:
        import guided_base as GB
        return bool(GB.is_secret(s))
    except Exception:  # noqa: BLE001
        return len(s.split()) >= 12


def _delete(B, msg):
    try:
        if getattr(B, "DRY_RUN", False):
            _log(B, "WOULD_deleteMessage", why="personal_alerts_secret")
            return
        B.act("deleteMessage", "personal_alerts_secret", chat_id=(msg.get("chat") or {}).get("id"),
              message_id=int(msg.get("message_id")))
    except Exception:  # noqa: BLE001
        pass


SECRET_TEXT = ("\U0001F6D1 STOP. That looks like a seed phrase or private key. I deleted it if I could. Never share it "
               "with anyone, not even a bot. Personal Alerts only needs a token address or $TICKER.")


def parse_coin(text):
    r = str(text or "").strip()
    m = LINK_RE.match(r)
    if m:
        return "address", m.group(1)
    if SOL_RE.match(r) and not r.isalpha() and any(ch.isdigit() for ch in r):
        return "address", r
    if TICKER_RE.match(r):
        return "ticker", r.lstrip("$").upper()
    return "bad", r


# ---------------- shared DM prompt state (A2) and per-user rate limits (A6) ----------------
_rate = {}          # (uid, what) -> monotonic time of last accepted action
_rate_lock = threading.Lock()


def _rate_limited(uid, what, seconds):
    """True if this user did <what> less than <seconds> ago. Otherwise records now."""
    if seconds <= 0:
        return False
    now = time.monotonic()
    with _rate_lock:
        if len(_rate) > 5000:
            for k in [k for k, t in _rate.items() if now - t > 300]:
                _rate.pop(k, None)
        last = _rate.get((int(uid), what))
        if last is not None and now - last < seconds:
            return True
        _rate[(int(uid), what)] = now
        return False


def clear_add_prompt(uid):
    """A2/A3: end this user's Add a coin prompt (saved flag + shared dm_waiting entry). Returns True if it was open."""
    u = get_user(uid)
    had = bool(u and (u.get("awaiting_until") or 0) > CLOCK())
    if had:
        with _lock, db() as con:
            con.execute("UPDATE pa_users SET awaiting_until=0 WHERE user_id=?", (int(uid),))
    try:
        import dm_waiting
        if dm_waiting.current(uid) == KEY:
            had = True
        dm_waiting.clear(uid, KEY)
    except Exception:  # noqa: BLE001
        pass
    return had


def _prompt_is_mine(uid):
    """A2: the newest prompt owns the next message. Another tool's shared prompt, or Bag Watch's saved prompt after a
    restart, wins over an older alerts prompt."""
    try:
        import dm_waiting
        cur = dm_waiting.current(uid)
    except Exception:  # noqa: BLE001
        cur = None
    if cur is not None and cur != KEY:
        return False
    if cur is None:
        try:
            import bag_watch_tg as BW
            st = BW.user_state(uid)
            if st and (st.get("awaiting_until") or 0) > BW.CLOCK():
                return False
        except Exception:  # noqa: BLE001
            pass
    return True


def _start_add_prompt(B, uid):
    """A2: clear every earlier prompt (guided tools, Bag Watch saved prompt, older alerts prompt), then register
    this one in the shared dm_waiting state so the newest prompt gets the next message."""
    secs = float(cfg().get("add_wait_seconds", 600))
    try:
        import guided_tools
        _had, ok = guided_tools.end_prompts(B, uid)
    except Exception:  # noqa: BLE001
        ok = True
        try:
            import dm_waiting
            dm_waiting.clear(uid)
        except Exception:  # noqa: BLE001
            pass
    if not ok:
        B.send("⚠️ Something went wrong opening that. Please try again in a minute.",
               "personal_alerts_add_prompt_error", chat_id=int(uid))
        return False
    with _lock, db() as con:
        _touch(con, uid)
        con.execute("UPDATE pa_users SET awaiting_until=? WHERE user_id=?", (CLOCK() + secs, int(uid)))
    try:
        import dm_waiting
        dm_waiting.set_waiting(uid, KEY, secs)
    except Exception:  # noqa: BLE001
        pass
    return True


def add_coin(B, uid, text):
    kind, val = parse_coin(text)
    if kind == "bad":
        B.send(ICON + " Please send a Solana token address or a $TICKER, for example $CCAT.", "personal_alerts_add_bad",
               chat_id=int(uid))
        return False
    max_coins = int(cfg().get("max_coins", 10))
    if len(coins(uid)) >= max_coins:
        clear_add_prompt(uid)
        B.send(ICON + " Your list is full. Remove a coin first.", "personal_alerts_add_full", chat_id=int(uid),
               reply_markup=panel(uid)[1])
        return False
    if _rate_limited(uid, "lookup", float(cfg().get("lookup_cooldown_seconds", 5))):   # A6
        B.send(ICON + " One moment, please. Send the coin again in a few seconds.", "personal_alerts_add_cooldown",
               chat_id=int(uid))
        return False
    try:
        mint, sym = resolve_coin(kind, val)
    except Exception as e:  # noqa: BLE001
        name = type(e).__name__
        # N2: a QuoteOnly result is a NotFound, so resolve_coin already returns the pasted address above.
        if name == "Ambiguous":
            opts = "\n".join("\u2022 %s: %s" % (clean(n) or "?", a) for a, n in getattr(e, "options", [])[:5])
            B.send(ICON + " More than one Solana coin uses that ticker. Send the token address instead:\n\n" + opts,
                   "personal_alerts_add_ambiguous", chat_id=int(uid))
        elif name == "NotFound":
            B.send(ICON + " I couldn't find that coin. Check the address or ticker and try again.",
                   "personal_alerts_add_notfound", chat_id=int(uid))
        elif name:
            B.send(ICON + " I couldn't look up that coin right now. Please try again in a few minutes.",
                   "personal_alerts_add_error", chat_id=int(uid))
        if name:
            return False
    if not isinstance(mint, str) or not SOL_RE.match(mint):
        B.send(ICON + " I couldn't find that coin. Check the address or ticker and try again.",
               "personal_alerts_add_notfound", chat_id=int(uid))
        return False
    full = False
    with _lock, db() as con:
        con.execute("BEGIN IMMEDIATE")   # A6: the coin limit is checked inside the write transaction
        _touch(con, uid)
        have = [r[0] for r in con.execute("SELECT mint FROM pa_coins WHERE user_id=?", (int(uid),))]
        if mint not in have and len(have) >= max_coins:
            full = True
        else:
            con.execute("INSERT OR REPLACE INTO pa_coins(user_id, mint, symbol, added_at) VALUES (?,?,?,?)",
                        (int(uid), mint, clean(sym, 15), CLOCK()))
        con.execute("UPDATE pa_users SET awaiting_until=0 WHERE user_id=?", (int(uid),))
    clear_add_prompt(uid)
    if full:
        B.send(ICON + " Your list is full. Remove a coin first.", "personal_alerts_add_full", chat_id=int(uid),
               reply_markup=panel(uid)[1])
        return False
    B.send(ICON + " Added $%s to your coins." % (clean(sym, 15) or "?"), "personal_alerts_added", chat_id=int(uid))
    _send_panel(B, uid)
    return True


# ---------------- DM and callbacks ----------------
def handle_private(B, msg):
    """Private chat messages. Returns True when handled."""
    if (msg.get("chat") or {}).get("type") != "private":
        return False
    frm = msg.get("from") or {}
    uid = frm.get("id") or 0
    if not uid or frm.get("is_bot"):
        return False
    text = (msg.get("text") or "").strip()
    if not text:
        return False
    m = CMD_RE.match(text) if text.startswith("/") else None
    cmd = m.group(1).lower() if m else None
    rest = (m.group(3) or "").strip() if m else ""
    if m and m.group(2) and m.group(2).lower() != BOT_USERNAME.lower():
        return False
    mine = (cmd in COMMANDS) or (cmd == "start" and rest.split()[:1] == ["alerts"])
    stop_cmd = mine and cmd in COMMANDS and rest.lower() in ("stop", "off")
    u = get_user(uid)
    waiting = bool(u and (u.get("awaiting_until") or 0) > CLOCK())
    is_cancel = (cmd == "cancel") or (not m and text.lower() == "cancel")
    if is_cancel and waiting and _prompt_is_mine(uid):
        # A3: /cancel (or "cancel") ends the Add a coin prompt
        clear_add_prompt(uid)
        B.send(ICON + " Cancelled. No coin was added.", "personal_alerts_add_cancelled", chat_id=int(uid))
        _send_panel(B, uid)
        return True
    if stop_cmd:
        # A13: anyone can always stop their own alerts, even if the tool is off or admins-only now
        clear_add_prompt(uid)
        _unsubscribe(uid)
        B.send(ICON + " Alerts are stopped. You won't get any more.", "personal_alerts_stopped", chat_id=int(uid))
        if allowed(B, frm):
            _send_panel(B, uid)
        return True
    if not mine and not (waiting and not m):
        if m and waiting:
            clear_add_prompt(uid)   # A2: any other command ends the alerts prompt
        return False
    if not allowed(B, frm):
        if waiting:
            clear_add_prompt(uid)
        return False
    if mine:
        clear_add_prompt(uid)
        with _lock, db() as con:
            _touch(con, uid)          # they started the bot privately, so the bot may DM them
        try:   # A2: opening the panel ends other tools' pending prompts too
            import guided_tools
            guided_tools.end_prompts(B, uid)
        except Exception:  # noqa: BLE001
            pass
        _send_panel(B, uid)
        return True
    # waiting for a coin to add
    if not _prompt_is_mine(uid):
        clear_add_prompt(uid)   # A2: a newer prompt from another tool owns this and later messages
        return False
    if _secret(text):
        _delete(B, msg)
        clear_add_prompt(uid)
        B.send(SECRET_TEXT, "personal_alerts_secret_warning", chat_id=int(uid))
        return True
    add_coin(B, uid, text)
    return True


def _unsubscribe(uid):
    with _lock, db() as con:
        _touch(con, uid, started=False)
        con.execute("UPDATE pa_users SET subscribed=0, paused=0, awaiting_until=0, updated_at=? WHERE user_id=?",
                    (CLOCK(), int(uid)))


def on_callback(B, cb):
    data = str(cb.get("data") or "")
    frm = cb.get("from") or {}
    uid = frm.get("id") or 0
    msg = cb.get("message") or {}
    chat = msg.get("chat") or {}
    if not uid or frm.get("is_bot"):
        _answer(B, cb)
        return True
    if data == "alerts:open":
        # /tools button: open the private chat (Telegram opens t.me/<bot>?start=alerts)
        if not allowed(B, frm):
            _answer(B, cb, "Personal Alerts is off right now.")
            return True
        ok = False
        try:
            res = B.act("answerCallbackQuery", "personal_alerts_menu_open", callback_query_id=cb.get("id"), url=DEEP_LINK)
            ok = bool(res and res.get("ok"))
        except Exception:  # noqa: BLE001
            ok = False
        if not ok:
            _answer(B, cb, "Open a private chat with me and send /alerts")
        return True
    if chat.get("type") != "private" or chat.get("id") != uid:
        _answer(B, cb, "Please use Personal Alerts in a private chat with me.")
        return True
    if data in ("alerts:off", "alerts:forget"):
        # A13: stopping always works. A15: offer to delete saved coins.
        _answer(B, cb)
        clear_add_prompt(uid)
        _unsubscribe(uid)
        if data == "alerts:forget":
            with _lock, db() as con:
                con.execute("DELETE FROM pa_coins WHERE user_id=?", (int(uid),))
                con.execute("DELETE FROM pa_sent WHERE user_id=?", (int(uid),))
            B.send(ICON + " Alerts are stopped and your saved coins are deleted.", "personal_alerts_deleted",
                   chat_id=int(uid))
            return True
        B.send(ICON + " Alerts are stopped. You won't get any more. Send /alerts any time to turn them back on. "
               "Your saved coins are kept unless you delete them.",
               "personal_alerts_stopped", chat_id=int(uid),
               reply_markup={"inline_keyboard": [[_btn("🗑️ Delete my saved coins", "alerts:forget")]]})
        return True
    if not allowed(B, frm):
        _answer(B, cb, "Personal Alerts is off right now.")
        return True
    if _rate_limited(uid, "tap", float(cfg().get("action_cooldown_seconds", 2))):   # A6
        _answer(B, cb, "One moment, please.")
        return True
    _answer(B, cb)
    mid = msg.get("message_id")
    now = CLOCK()
    full = False
    with _lock, db() as con:
        _touch(con, uid)
        if data == "alerts:on":
            n = con.execute("SELECT COUNT(*) FROM pa_users WHERE subscribed=1").fetchone()[0]
            cur = con.execute("SELECT subscribed FROM pa_users WHERE user_id=?", (int(uid),)).fetchone()[0]
            if not cur and n >= int(cfg().get("max_users", 500)):
                full = True
            else:
                full = False
                if not cur:   # A9/A10: remember when they (re)subscribed
                    con.execute("UPDATE pa_users SET subscribed=1, paused=0, dm_fails=0, subscribed_at=?, updated_at=? "
                                "WHERE user_id=?", (now, now, int(uid)))
                else:
                    con.execute("UPDATE pa_users SET subscribed=1, paused=0, dm_fails=0, updated_at=? WHERE user_id=?",
                                (now, int(uid)))
        elif data == "alerts:pause":
            con.execute("UPDATE pa_users SET paused=1, updated_at=? WHERE user_id=?", (now, int(uid)))
        elif data == "alerts:resume":
            con.execute("UPDATE pa_users SET paused=0, dm_fails=0, updated_at=? WHERE user_id=?", (now, int(uid)))
        elif data.startswith("alerts:t:") and data[9:] in TYPES:
            t = data[9:]
            sql = {"redflag": "UPDATE pa_users SET redflag = 1 - redflag, updated_at=? WHERE user_id=?",
                   "moves": "UPDATE pa_users SET moves = 1 - moves, updated_at=? WHERE user_id=?",
                   "fng": "UPDATE pa_users SET fng = 1 - fng, updated_at=? WHERE user_id=?"}[t]
            con.execute(sql, (now, int(uid)))
        elif data == "alerts:add":
            pass   # handled below, outside this transaction (A2)
        elif data.startswith("alerts:rm:"):
            con.execute("DELETE FROM pa_coins WHERE user_id=? AND mint=?", (int(uid), data[10:]))
    if data == "alerts:on" and full:
        B.send(ICON + " Personal Alerts is full right now. Please try again later.", "personal_alerts_full", chat_id=int(uid))
        return True
    if data == "alerts:add":
        if not _start_add_prompt(B, uid):
            return True
        B.send(ICON + " Send the Solana token address or $TICKER of the coin you want to follow. (/cancel to stop)\n\n"
               "Never send a seed phrase or private key.", "personal_alerts_add_prompt", chat_id=int(uid))
        return True
    if data == "alerts:rm":
        cs = coins(uid)
        rows = [[_btn("\u2796 $%s" % (x.get("symbol") or x["mint"][:6]), "alerts:rm:" + x["mint"])] for x in cs]
        rows.append([_btn("\u2B05\uFE0F Back", "alerts:home")])
        B.send(ICON + " Tap a coin to remove it.", "personal_alerts_remove_list", chat_id=int(uid),
               reply_markup={"inline_keyboard": rows})
        return True
    _send_panel(B, uid, edit_msg=mid if data != "alerts:home" or True else None)
    return True


def handle_group(B, st, msg, cmd, rest):
    """Group /alerts: point to the private chat. Never sets anything up in the group."""
    if not allowed(B, msg.get("from")):
        return False
    if rest and _secret(rest):
        if not getattr(B, "DRY_RUN", False):
            try:
                B.act("deleteMessage", "personal_alerts_secret", chat_id=(msg.get("chat") or {}).get("id"),
                      message_id=int(msg.get("message_id")))
            except Exception:  # noqa: BLE001
                pass
        B.send(SECRET_TEXT, "command:/alerts:secret", thread=B.msg_thread(msg))
        return True
    markup = {"inline_keyboard": [[{"text": ICON + " Open Personal Alerts in DM", "url": DEEP_LINK}]]}
    B.send(ICON + " Personal Alerts works in a private chat with me. Tap below, then tap Turn on alerts.",
           "command:/alerts", reply_to=msg.get("message_id"), thread=B.msg_thread(msg), reply_markup=markup)
    return True


# ---------------- background checker ----------------
def _eligible_users(B):
    only_admins = mode() == "admins"
    admins = _admin_set(B)
    with db() as con:
        rows = [dict(r) for r in con.execute(
            "SELECT * FROM pa_users WHERE started=1 AND subscribed=1 AND paused=0")]
    return [r for r in rows if not only_admins or r["user_id"] in admins]


def _already(con, uid, kind, ref):
    return con.execute("SELECT 1 FROM pa_sent WHERE user_id=? AND kind=? AND ref=?", (uid, kind, ref)).fetchone() is not None


def _recent(con, uid, kind, ref, now, secs):
    r = con.execute("SELECT at FROM pa_sent WHERE user_id=? AND kind=? AND ref=?", (uid, kind, ref)).fetchone()
    return bool(r and now - (r[0] or 0) < secs)


MOVE_KINDS = ("move1h", "move24h", "cool")


def _coin_recent(con, uid, mint, now, secs):
    """A5: ONE shared cooldown per user per coin across 1h moves, 24h moves and cooling off."""
    r = con.execute("SELECT MAX(at) FROM pa_sent WHERE user_id=? AND ref=? AND kind IN ('move1h','move24h','cool')",
                    (uid, mint)).fetchone()
    return bool(r and r[0] is not None and now - r[0] < secs)


def _rf_already(con, uid, mint, ref, ts):
    """Red Flag already sent: same ref, or (old-format refs) same mint and same timestamp."""
    if _already(con, uid, "redflag", ref):
        return True
    return con.execute("SELECT 1 FROM pa_sent WHERE user_id=? AND kind='redflag' AND ref=?",
                       (uid, "%s:%d" % (mint, int(ts)))).fetchone() is not None


def _rf_ref(mint, p):
    return "%s:%s" % (mint, p["fp"]) if p.get("fp") else "%s:%d" % (mint, int(p["ts"]))


def collect(B, now=None):
    """Work out candidate alerts: {uid: [(kind, ref, text)]}. No sending."""
    now = CLOCK() if now is None else now
    # A9: the Red Flag baseline is set on the first cycle, whether or not anyone is eligible yet
    posted = load_posted()
    base = state_get("rf_base")
    if posted is not None and base is None:
        base = {"at": now, "ts": {m: v["ts"] for m, v in posted.items()},
                "fp": {m: v["fp"] for m, v in posted.items() if v.get("fp")}}
        state_set("rf_base", base)   # first run: baseline, no old alerts
    users = _eligible_users(B)
    if not users:
        _track_fng(now)
        return {}
    uids = [u["user_id"] for u in users]
    with db() as con:
        watch = {}
        for r in con.execute("SELECT * FROM pa_coins"):
            if r["user_id"] in uids:
                watch.setdefault(r["user_id"], []).append(dict(r))
    out = {}
    # 1. Red Flags
    if posted is not None and isinstance(base, dict):
        bts = base.get("ts") or {}
        bfp = base.get("fp") or {}
        with db() as con:
            for u in users:
                if not u.get("redflag"):
                    continue
                for c in watch.get(u["user_id"], []):
                    p = posted.get(c["mint"])
                    if not p:
                        continue
                    if p.get("fp") and bfp.get(c["mint"]) == p["fp"]:
                        continue   # A9: same posted flag as at baseline, even if its timestamp changed
                    if c["mint"] in bts and bts[c["mint"]] >= p["ts"]:
                        continue
                    if p["ts"] < (_finite(base.get("at")) or 0) - 3600:
                        continue   # older than the baseline moment: never alert on history
                    if now - p["ts"] > REDFLAG_MAX_AGE or p["ts"] < (c.get("added_at") or 0):
                        continue
                    sub_at = _finite(u.get("subscribed_at")) or 0
                    if sub_at and p["ts"] < sub_at:
                        continue   # A9: posted before this user turned alerts on (or back on)
                    ref = _rf_ref(c["mint"], p)
                    if _rf_already(con, u["user_id"], c["mint"], ref, p["ts"]):
                        continue
                    out.setdefault(u["user_id"], []).append(("redflag", ref,
                        "\U0001F6A9 $%s on your list just got a Costco Cat Red Flag." % (c.get("symbol") or p["symbol"] or "?")))
    # 2. big moves and cooling off
    need = sorted({c["mint"] for u in users if u.get("moves") for c in watch.get(u["user_id"], [])})
    if need:
        mk = market(need)
        cool_s = float(cfg().get("coin_cooldown_seconds", 21600))
        with db() as con:
            for u in users:
                if not u.get("moves"):
                    continue
                for c in watch.get(u["user_id"], []):
                    pair = mk.get(c["mint"]) if isinstance(mk, dict) else None
                    if not isinstance(pair, dict):
                        continue
                    if _coin_recent(con, u["user_id"], c["mint"], now, cool_s):   # A5
                        continue
                    for kind, text in coin_signals(pair)[:1]:
                        out.setdefault(u["user_id"], []).append((kind, c["mint"],
                            "\U0001F4C9 $%s on your list %s." % (c.get("symbol") or "?", text)))
    # 3. Fear & Greed crossing into an extreme
    pend, label, cur = _track_fng(now)
    if pend is not None:
        ref = "%s:%d" % (pend["label"], int(pend["at"]))
        with db() as con:
            for u in users:
                if not u.get("fng") or _already(con, u["user_id"], "fng", ref):
                    continue
                sub_at = _finite(u.get("subscribed_at")) or 0
                if sub_at and sub_at > float(pend["at"]):   # A10: subscribed after the crossing
                    continue
                out.setdefault(u["user_id"], []).append(("fng", ref,
                    "😨 Crypto Fear & Greed just moved into %s (%d out of 100)." % (label, cur)))
    return out


def _track_fng(now):
    """Update the Fear & Greed state. Returns (pending crossing or None, label, value)."""
    try:
        rows = fng_rows()
        cur = int(rows[0][0])
    except Exception:  # noqa: BLE001
        return None, None, None
    try:
        label = fng_label(cur)
    except Exception:  # noqa: BLE001
        return None, None, None
    prev = state_get("fng_label")
    state_set("fng_label", label)
    if prev is not None and label != prev and label in ("Extreme Fear", "Extreme Greed"):
        state_set("fng_pending", {"label": label, "value": cur, "at": now})
    pend = state_get("fng_pending")
    if isinstance(pend, dict) and pend.get("label") in ("Extreme Fear", "Extreme Greed"):  
        at = _finite(pend.get("at"))
        if at is not None and 0 <= now - at <= 86400 and label == pend.get("label"):
            pend = dict(pend, at=at)
            return pend, label, cur
    return None, label, cur


def _send_alert(B, uid, text):
    try:
        res = B.send(text, "personal_alerts_alert", chat_id=int(uid), reply_markup=ALERT_BUTTONS)
    except Exception:  # noqa: BLE001
        return False, False
    res = res if isinstance(res, dict) else {}
    ok = bool(res.get("ok"))
    return ok, res.get("error_code") in (400, 403)


def _still_valid(B, uid, items, now):
    """A4: recheck everything right before sending. Returns (items still valid, user row, today, used)."""
    m = mode()
    if m == "off":
        return [], None, None, 0
    if m == "admins" and uid not in _admin_set(B):
        return [], None, None, 0
    u = get_user(uid)
    if not u or not (u.get("started") and u.get("subscribed")) or u.get("paused"):
        return [], None, None, 0
    cap = int(cfg().get("max_per_day", 3))
    today = day_key(now)
    used = u.get("sent_today") or 0 if u.get("day") == today else 0
    if used >= cap:
        return [], u, today, used
    quiet = in_quiet_hours(now)   # A8: quiet hours and the day are recalculated for each delivery
    have = {c["mint"]: c for c in coins(uid)}
    cool_s = float(cfg().get("coin_cooldown_seconds", 21600))
    keep = []
    with db() as con:
        coin_cooled = set()
        for k, ref, t in items:
            if k == "redflag":
                mint = ref.split(":", 1)[0]
                if not u.get("redflag") or mint not in have:
                    continue
                if _already(con, uid, "redflag", ref):
                    continue
            elif k in MOVE_KINDS:
                if not u.get("moves") or ref not in have:
                    continue
                if ref in coin_cooled or _coin_recent(con, uid, ref, now, cool_s):
                    continue
                if quiet:
                    continue
                coin_cooled.add(ref)
            elif k == "fng":
                if not u.get("fng") or _already(con, uid, "fng", ref):
                    continue
                if quiet:
                    continue
            else:
                continue
            keep.append((k, ref, t))
    return keep[:3], u, today, used


def deliver(B, cands, now=None, dry=False):
    """Send at most one message per user per pass, within the daily cap and outside quiet hours. Returns [(uid, text)].
    A4: mode, admin status, preferences, coins, cap and cooldowns are rechecked immediately before each send."""
    sent = []
    for uid, items in cands.items():
        now = CLOCK()   # A8
        keep, u, today, used = _still_valid(B, uid, items, now)
        if not keep:
            continue
        text = ICON + " Personal Alert\n\n" + "\n".join(t for _k, _r, t in keep) + "\n\n" + NFA
        ok, permanent = (True, False) if dry else _send_alert(B, uid, text)
        with _lock, db() as con:
            if ok:
                for k, r, _t in keep:
                    con.execute("INSERT OR REPLACE INTO pa_sent(user_id, kind, ref, at) VALUES (?,?,?,?)", (uid, k, r, now))
                con.execute("UPDATE pa_users SET day=?, sent_today=? WHERE user_id=?", (today, used + 1, uid))
                sent.append((uid, text))
            elif permanent:
                con.execute("UPDATE pa_users SET dm_fails=dm_fails+1 WHERE user_id=?", (uid,))
                con.execute("UPDATE pa_users SET paused=1 WHERE user_id=? AND dm_fails>=3", (uid,))
        _log(B, "personal_alerts_alert", user_id=uid, delivered=ok, dry=dry, kinds=[k for k, _r, _t in keep])
    with _lock, db() as con:
        con.execute("DELETE FROM pa_sent WHERE at < ?", (CLOCK() - 30 * 86400,))
    return sent


def run_cycle(B, dry=False):
    if mode() == "off":
        return []
    now = CLOCK()
    return deliver(B, collect(B, now), now, dry)


def _cycle_thread(B):
    try:
        run_cycle(B)
    except Exception as e:  # noqa: BLE001
        _log(B, "personal_alerts_cycle_error", error=type(e).__name__)
    finally:
        _cycle_lock.release()


def maybe_cycle(B):
    """Called about every 60 s by the Watch Bot loop inside the bot process. Never blocks that loop."""
    if mode() == "off" or getattr(B, "DRY_RUN", False):
        return None
    if CLOCK() - _last_cycle[0] < float(cfg().get("check_every_seconds", 600)):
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
        threading.Thread(target=_cycle_thread, args=(B,), daemon=True, name="personal_alerts").start()
    except Exception:
        _cycle_lock.release()
        raise
    return None


def send_test_alert(B, uid):
    """Live check: one sample alert, only to a group admin who opted in to Personal Alerts (A14)."""
    if uid not in _admin_set(B) or mode() == "off":
        return False
    u = get_user(uid)
    if not u or not (u.get("started") and u.get("subscribed")):
        return False
    text = (ICON + " Personal Alert (test)\n\nThis is a test of Personal Alerts. Real alerts look like this, "
            "with a Stop alerts button.\n\n" + NFA)
    ok, _p = _send_alert(B, uid, text)
    return ok


def stats():
    with db() as con:
        return {"users": con.execute("SELECT COUNT(*) FROM pa_users").fetchone()[0],
                "subscribed": con.execute("SELECT COUNT(*) FROM pa_users WHERE subscribed=1").fetchone()[0],
                "coins": con.execute("SELECT COUNT(*) FROM pa_coins").fetchone()[0]}
