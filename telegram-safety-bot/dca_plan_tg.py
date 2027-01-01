#!/usr/bin/env python3
"""/dcaplan DCA Planner for the Costco Cat bot (Dec 30 2026).

Saved recurring-buy plans with live prices.
/dcaplan
/dcaplan set <coin> <usd per buy> <daily|weekly|monthly> <number of buys>
/dcaplan remove <number>
/dcaplan clear

Each person can save up to 10 plans. Plans are stored by Telegram user id.
Showing the plans looks up live USD prices from CoinGecko and works out how much coin
each buy would get at today's price. It does not place buys or send reminders.
Config: config.json -> "dca_plan": {"mode": "off|admins|public", "user_cooldown_seconds": 10}.
"""
import json
import math
import os
import re
import sys
import time
import threading
import urllib.parse
import urllib.request
from decimal import Decimal

import guided_base as GB
import reply_split as RS
import coingecko_cache as CGC
import saved_store_guard as SG

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = "dcaplan"
CFG_PATH = os.path.join(HERE, "config.json")
STORE_PATH = os.environ.get("DCA_PLAN_PATH") or os.path.join(HERE, "dca_plan.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 10}
LIMITS = {"user_cooldown_seconds": (0.0, 3600.0)}
MOD_EXEMPT = False
RUN_ON_OPEN = True
COMMANDS = ("dcaplan",)
MENU_BUTTON = {"text": "\U0001F4C5 DCA Planner", "callback_data": "dcaplan:open"}
ICON = "\U0001F4C5"
NFA = "NFA \u00B7 DYOR \U0001F431\U0001F6E1\uFE0F"
JOBS = GB.Jobs(max_running=2, max_waiting=6)
COOL = GB.Cooldown()
SYNC = False
MAX_PLANS = 10
SCHEDULES = ("daily", "weekly", "monthly")
STORE_LOCK = threading.Lock()
USER_LOCKS = {}
USER_LOCKS_GUARD = threading.Lock()


def _user_lock(uid):
    """Review 3: one user's commands run one at a time, so two at once cannot drop a change."""
    with USER_LOCKS_GUARD:
        lock = USER_LOCKS.get(str(uid))
        if lock is None:
            lock = threading.RLock()
            USER_LOCKS[str(uid)] = lock
        return lock

USAGE = (
    ICON + " DCA Planner\n\n"
    "Save a plan for regular buys, then see how much coin each buy gets at the live price.\n"
    "/dcaplan - show your saved plans\n"
    "/dcaplan set btc 50 weekly 12 - save or update a plan: $50 of BTC every week, 12 times\n"
    "/dcaplan remove 2 - remove plan number 2\n"
    "/dcaplan clear confirm - remove all of your saved plans\n\n"
    "Schedules: daily, weekly, or monthly. Number of buys: 1 to 520.\n"
    "This saves only the plan you type. It does not buy anything or connect to a wallet.\n"
    "Never paste a seed phrase or private key.\n\n" + NFA
)

KNOWN = {
    "btc": "bitcoin", "bitcoin": "bitcoin",
    "eth": "ethereum", "ethereum": "ethereum",
    "sol": "solana", "solana": "solana",
    "xrp": "ripple", "ripple": "ripple",
    "ada": "cardano", "cardano": "cardano",
    "doge": "dogecoin", "dogecoin": "dogecoin",
    "dot": "polkadot", "polkadot": "polkadot",
    "avax": "avalanche-2", "avalanche": "avalanche-2",
    "link": "chainlink", "chainlink": "chainlink",
    "ltc": "litecoin", "litecoin": "litecoin",
    "bnb": "binancecoin",
    "matic": "matic-network", "polygon": "matic-network",
    "atom": "cosmos", "cosmos": "cosmos",
    "xlm": "stellar", "stellar": "stellar",
    "trx": "tron", "tron": "tron",
    "usdt": "tether", "tether": "tether",
    "usdc": "usd-coin",
    "ccat": None,
}


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            top = json.load(f)
        section = top.get("dca_plan") if isinstance(top, dict) else None
        if isinstance(section, dict):
            c.update(section)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("dca_plan config read failed: %s\n" % type(e).__name__)
    for key, (lo, hi) in LIMITS.items():
        v = c.get(key)
        ok = isinstance(v, (int, float)) and not isinstance(v, bool)
        try:
            ok = ok and math.isfinite(v)
        except OverflowError:
            ok = False
        c[key] = DEFAULTS[key] if not ok else min(hi, max(lo, float(v)))
    return c


def mode():
    return str(cfg().get("mode", "off")).lower()


def is_on():
    return mode() == "public"


def handles(cmd):
    return cmd in COMMANDS and mode() in ("admins", "public")


def prompt_text():
    return USAGE


def redact_for_log(text):
    s = str(text or "")
    m = re.match(r"^\s*/dcaplan(?:@\w+)?(?![A-Za-z0-9_])(.*)$", s, re.I | re.S)
    if not m:
        return None
    rest = (m.group(1) or "").strip()
    if not rest:
        return None
    return "/dcaplan [input not logged]"


def mod_input_ok(rest):
    return False


COMMA_HELP = ("I couldn't read that amount. Use a dot for decimals, like 0.5. A comma can be a decimal comma, "
              "like 1,5 for 1.5, or thousands, like 1,234 for 1234. A comma followed by exactly 3 digits is read as thousands.")


def _normalize_number(tok):
    s = str(tok or "").strip()
    if s.startswith("$"):
        return None
    if not s or s.count(".") > 1:
        return None
    if "," in s:
        if "." in s:
            whole, frac = s.split(".", 1)
            if not re.fullmatch(r"[0-9]{1,3}(?:,[0-9]{3})+", whole) or not frac.isdigit():
                return None
            s = whole.replace(",", "") + "." + frac
        elif re.fullmatch(r"[1-9][0-9]{0,2}(?:,[0-9]{3})+", s):
            s = s.replace(",", "")
        elif re.fullmatch(r"[0-9]+,[0-9]+", s) and not re.fullmatch(r"[1-9][0-9]{0,2},[0-9]{3}", s):
            s = s.replace(",", ".", 1)
        else:
            return None
    if s.startswith("."):
        s = "0" + s
    if s.endswith("."):
        s = s[:-1]
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", s):
        return None
    return s


MAX_AMOUNT_CHARS = 40
MAX_DECIMALS = 18


def _parse_amount(tok):
    raw = str(tok or "").strip()
    if len(raw) > MAX_AMOUNT_CHARS:
        return None
    s = _normalize_number(tok)
    if s is not None and "." in s and len(s.split(".", 1)[1]) > MAX_DECIMALS:
        return None
    if s is None:
        return None
    try:
        v = Decimal(s)
    except Exception:
        return None
    if not v.is_finite() or v <= 0 or v > Decimal("1e15"):
        return None
    return v


def _parse_price(tok):
    s = str(tok or "").strip()
    if s.startswith("$"):
        s = s[1:]
    return _parse_amount(s)


def _plain(v):
    d = v if isinstance(v, Decimal) else Decimal(str(v))
    if d == 0:
        return "0"
    ad = abs(d)
    if ad < Decimal("1e-8") or ad >= Decimal("1e12"):
        return format(d.normalize(), "e")
    text = format(d, ",.8f") if ad >= 1 else format(d, ".8f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text


def _money(v):
    d = v if isinstance(v, Decimal) else Decimal(str(v))
    if d != 0 and abs(d) < Decimal("0.01"):
        return "$" + _plain(d)
    return "$" + format(d, ",.2f")


def _load_store():
    """Review 2: {} only when the file is missing. Any other error raises StoreError and keeps a copy."""
    return SG.load(STORE_PATH, "dca_plan")


def _save_store(data):
    """Review 2: flush and fsync before the atomic replace."""
    SG.save(STORE_PATH, data, "dca_plan_")



def _user_rows(uid):
    return SG.read_user(STORE_PATH, STORE_LOCK, "dca_plan", uid, list)


def _set_user_rows(uid, rows):
    SG.write_user(STORE_PATH, STORE_LOCK, "dca_plan", "dca_plan_", uid, rows)


def _update_user(uid, fn):
    """Review 3: the whole read-modify-write runs under one lock. fn(rows) -> (new_rows, result)."""
    return SG.update_user(STORE_PATH, STORE_LOCK, "dca_plan", "dca_plan_", uid, fn, list)


class _SameHostRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not str(newurl).startswith("https://api.coingecko.com/"):
            raise ValueError("redirected")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_OPENER = urllib.request.build_opener(_SameHostRedirect)


def _get_json(url):
    """Review 5: shared short cache, request spacing, and 429 backoff."""
    return CGC.cached(url, _get_json_uncached)


def _get_json_uncached(url):
    if not url.startswith("https://api.coingecko.com/"):
        raise ValueError("bad url")
    req = urllib.request.Request(url, headers={"User-Agent": "CostcoCatHoldings/1.0", "Accept": "application/json"})
    with _OPENER.open(req, timeout=12) as resp:  # noqa: S310 - fixed https host, redirects checked
        if not str(resp.geturl()).startswith("https://api.coingecko.com/"):
            raise ValueError("redirected")
        raw = resp.read(400000)
    return json.loads(raw.decode("utf-8"))



def _known_symbol(key, cid):
    tickers = {
        "bitcoin": "BTC", "ethereum": "ETH", "solana": "SOL", "ripple": "XRP",
        "cardano": "ADA", "dogecoin": "DOGE", "polkadot": "DOT", "avalanche-2": "AVAX",
        "chainlink": "LINK", "litecoin": "LTC", "binancecoin": "BNB", "matic-network": "MATIC",
        "cosmos": "ATOM", "stellar": "XLM", "tron": "TRX", "tether": "USDT", "usd-coin": "USDC",
    }
    return tickers.get(cid, key.upper())



def _shown_coin(coin):
    sym = str(coin.get("symbol") or "").upper()
    name = str(coin.get("name") or "").strip()
    if coin.get("ambiguous") and name and name.lower() != sym.lower():
        return "%s (%s)" % (sym, name)
    return sym


def resolve_coin(name):
    raw_name = str(name or "").strip()
    if raw_name.startswith("$"):
        raw_name = raw_name[1:].strip()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 -]{0,39}", raw_name):
        return None
    key = raw_name.lower().replace(" ", "-")
    if not key or len(key) > 40:
        return None
    if key in KNOWN:
        cid = KNOWN[key]
        if cid is None:
            return None
        return {"id": cid, "symbol": _known_symbol(key, cid), "name": cid.replace("-", " ")}
    try:
        data = _get_json("https://api.coingecko.com/api/v3/search?query=" + urllib.parse.quote(key))
    except Exception:
        return None
    coins = data.get("coins") if isinstance(data, dict) else None
    if not isinstance(coins, list):
        return None
    exact = []
    for c in coins:
        if not isinstance(c, dict):
            continue
        sym = str(c.get("symbol") or "").lower()
        cid = str(c.get("id") or "")
        nm = str(c.get("name") or "")
        if not cid or not re.fullmatch(r"[a-z0-9-]{1,80}", cid):
            continue
        if sym == key or cid == key or nm.lower() == key:
            rank = c.get("market_cap_rank")
            rank = rank if isinstance(rank, int) else 10**9
            exact.append((rank, cid, sym.upper(), nm))
    if not exact:
        return None
    exact.sort()
    _rank, cid, sym, nm = exact[0]
    sym = re.sub(r"[^A-Za-z0-9]", "", sym or key.upper())[:16] or key.upper()[:16]
    nm = re.sub(r"[^A-Za-z0-9 ._-]", "", nm or cid)[:40] or cid[:40]
    ambiguous = len({item[1] for item in exact}) > 1
    return {"id": cid, "symbol": sym, "name": nm, "ambiguous": ambiguous}


def fetch_prices(ids):
    ids = [i for i in ids if re.fullmatch(r"[a-z0-9-]{1,80}", i)]
    if not ids:
        return {}
    url = "https://api.coingecko.com/api/v3/simple/price?ids=%s&vs_currencies=usd" % urllib.parse.quote(",".join(ids))
    data = _get_json(url)
    out = {}
    if not isinstance(data, dict):
        return out
    for cid in ids:
        item = data.get(cid)
        if isinstance(item, dict) and isinstance(item.get("usd"), (int, float)) and not isinstance(item.get("usd"), bool):
            price = Decimal(str(item["usd"]))
            if price.is_finite() and price > 0:   # KEP-553: a zero price is treated as unavailable
                out[cid] = price
    return out


def _coin_label(row):
    sym = str(row.get("symbol") or "").strip()
    name = str(row.get("name") or "").strip()
    if sym and name and sym.lower() != name.lower():
        return "%s (%s)" % (sym.upper(), name)
    return (sym or name or row.get("id") or "coin").upper()


def _parse_count(tok):
    s = str(tok or "").strip()
    if not re.fullmatch(r"[0-9]{1,3}", s):
        return None
    n = int(s)
    if n < 1 or n > 520:
        return None
    return n


def show_plans(uid, private=True):
    rows = _user_rows(uid)
    if not rows:
        return USAGE
    prices = {}
    try:
        prices = fetch_prices([str(r.get("id") or "") for r in rows])
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("dca_plan price lookup failed: %s\n" % type(e).__name__)
    lines = [ICON + " DCA Planner", ""]
    for i, row in enumerate(rows, 1):
        label = _coin_label(row)
        usd = Decimal(str(row.get("usd") or "0"))
        count = int(row.get("count") or 0)
        sched = str(row.get("schedule") or "")
        total = usd * count
        cid = str(row.get("id") or "")
        lines.append("%d. %s: %s %s, %d buys, %s in total" % (i, label, _money(usd), sched, count, _money(total)))
        if cid in prices and prices[cid] > 0:
            price = prices[cid]
            per_buy = usd / price
            lines.append("   Live price %s. One buy gets about %s %s. All %d buys at today's price would get about %s %s." % (
                _money(price), _plain(per_buy), str(row.get("symbol") or "").upper(), count, _plain(total / price),
                str(row.get("symbol") or "").upper()))
        else:
            lines.append("   Live price unavailable right now.")
    lines += [
        "",
        "Coin amounts use today's CoinGecko price. Future prices will be different, so later buys will get different amounts.",
        "This does not place buys or send reminders.",
        "This is not advice.",
        "",
        NFA,
    ]
    if not private:
        lines += ["", "This result is visible to the group. You can use a private chat with me if you want it private."]
    return "\n".join(lines)


def apply_command(uid, rest, private=True):
    with _user_lock(uid):
        words = str(rest or "").strip().split()
        action = words[0].lower() if words else ""
        mutating = action in ("add", "set", "remove", "clear")
        if mutating:
            SG.begin_mutation()
        try:
            return _apply_command(uid, rest, private)
        finally:
            if mutating:
                SG.end_mutation()


def _apply_command(uid, rest, private=True):
    text = str(rest or "").strip()
    if not text:
        return show_plans(uid, private)
    parts = text.split()
    action = parts[0].lower()
    if action in ("show", "list"):
        return show_plans(uid, private)
    if action == "clear":
        if len(parts) == 1:
            return ICON + " This removes all of your saved entries. Send /dcaplan clear confirm to do it.\n\n" + NFA
        if len(parts) != 2 or parts[1].lower() != "confirm":
            return ICON + " Send /dcaplan clear confirm to remove all of your saved entries.\n\n" + NFA
        _set_user_rows(uid, [])
        return ICON + " Your saved DCA plans are cleared.\n\n" + NFA
    if action == "remove":
        if len(parts) != 2 or not re.fullmatch(r"[0-9]{1,3}", parts[1]):
            return ICON + " Send the plan number to remove, like /dcaplan remove 2.\n\n" + NFA
        n = int(parts[1])
        rows = _user_rows(uid)
        if n < 1 or n > len(rows):
            return ICON + " There is no plan with that number. Send /dcaplan to see the numbers.\n\n" + NFA
        removed = rows.pop(n - 1)
        _set_user_rows(uid, rows)
        return ICON + " Removed plan %d, %s.\n\n" % (n, str(removed.get("symbol") or "coin").upper()) + NFA
    if action in ("set", "add"):
        example = "/dcaplan set btc 50 weekly 12"
        if len(parts) != 5:
            return ICON + " Send a coin, the dollars per buy, a schedule, and the number of buys, like %s.\n\n" % example + NFA
        usd = _parse_price(parts[2])
        sched = parts[3].lower()
        count = _parse_count(parts[4])
        if usd is None:
            if "," in parts[2]:
                return ICON + " " + COMMA_HELP + "\n\n" + NFA
            return ICON + " Send dollars per buy greater than 0, like %s.\n\n" % example + NFA
        if sched not in SCHEDULES:
            return ICON + " Use daily, weekly, or monthly as the schedule, like %s.\n\n" % example + NFA
        if count is None:
            return ICON + " Send a number of buys from 1 to 520, like %s.\n\n" % example + NFA
        coin = resolve_coin(parts[1])
        if coin is None:
            return ICON + " I couldn't find that coin. Try a ticker like btc, eth, or sol.\n\n" + NFA
        rows = _user_rows(uid)
        plan = {"id": coin["id"], "symbol": coin["symbol"], "name": coin["name"],
                "usd": format(usd, "f"), "schedule": sched, "count": count}
        for i, row in enumerate(rows):
            if row.get("id") == coin["id"] and row.get("schedule") == sched:
                rows[i] = plan
                _set_user_rows(uid, rows)
                return ICON + " Updated plan %d: %s of %s %s, %d buys.\n\nSend /dcaplan to see it at the live price.\n\n" % (
                    i + 1, _money(usd), _shown_coin(coin), sched, count) + NFA
        if len(rows) >= MAX_PLANS:
            return ICON + " You can save up to %d plans. Remove one before adding another.\n\n" % MAX_PLANS + NFA
        rows.append(plan)
        _set_user_rows(uid, rows)
        return ICON + " Saved plan %d: %s of %s %s, %d buys.\n\nSend /dcaplan to see it at the live price.\n\n" % (
            len(rows), _money(usd), _shown_coin(coin), sched, count) + NFA
    return ICON + " Send /dcaplan, or set, remove, or clear.\n\n" + USAGE


def _work(B, msg, rest, private):
    uid = (msg.get("from") or {}).get("id")
    try:
        text = apply_command(uid, rest, private)
    except SG.StoreError:
        text = ICON + " Your saved data is temporarily unavailable, so nothing was changed. Please try again later.\n\n" + NFA
    except SG.StoreFull:
        text = ICON + " Saved storage is full, so nothing was changed.\n\n" + NFA
    except Exception as e:  # noqa: BLE001
        B.log("dca_plan_error", error=type(e).__name__)
        text = ICON + " I couldn't update your DCA plans right now. Please try again.\n\n" + NFA
    for part in RS.split_reply(text):
        GB.send(B, msg, part, private, "command:/dcaplan")


def _pasted_secret(rest):
    s = str(rest or "").strip()
    if not s:
        return False
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("dca_plan strict secret check failed: %s\n" % type(e).__name__)
    try:
        import dm_secret_guard
        return bool(dm_secret_guard._last_resort(s))
    except Exception:  # noqa: BLE001
        return len(s.split()) >= 12


def run_secret_refusal(B, msg, private):
    GB.delete(B, msg, private, "dca_plan_secret_paste")
    B.log("dca_plan_secret_refused", private=private)
    GB.send(B, msg, "STOP. That looks like a seed phrase or private key. I deleted it if I could. "
            "Never share it with anyone, not even a bot. DCA Planner only needs a coin, dollars per buy, a schedule, and a number of buys.",
            private, "dca_plan_secret_warning")
    return True


BOT_USERNAME = "CostcopussycatCCAT_bot"


def deep_link():
    return "https://t.me/%s?start=%s" % (BOT_USERNAME, KEY)


GROUP_REDIRECT_LIMIT = 3
GROUP_REDIRECT_WINDOW = 30.0
_GROUP_HITS = {}
_GROUP_LOCK = threading.Lock()


def _group_limit_ok(chat_id):
    now = time.monotonic()
    with _GROUP_LOCK:
        hits = [t for t in _GROUP_HITS.get(chat_id, []) if now - t < GROUP_REDIRECT_WINDOW]
        ok = len(hits) < GROUP_REDIRECT_LIMIT
        if ok:
            hits.append(now)
        _GROUP_HITS[chat_id] = hits
        if len(_GROUP_HITS) > 2000:
            _GROUP_HITS.clear()
    return ok


def group_redirect(B, msg):
    """Review 1 (HIGH): personal tools never show or change saved data in a group."""
    try:
        deleted_ok = bool(GB.delete(B, msg, False, "dca_plan_group_redirect"))
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("dca_plan group delete failed: %s\n" % type(e).__name__)
        deleted_ok = False
    # v3 N13: if the command is still visible in the group, say so in the reply (reply limits unchanged).
    note = "" if deleted_ok else " I could not delete your message, so please delete it yourself."
    uid = (msg.get("from") or {}).get("id")
    chat_id = (msg.get("chat") or {}).get("id")
    if not COOL.hit("g:%s" % uid, float(cfg().get("user_cooldown_seconds", 10))) and _group_limit_ok(chat_id):
        markup = {"inline_keyboard": [[{"text": ICON + " Open DCA Planner", "url": deep_link()}]]}
        GB.send(B, msg, ICON + " DCA Planner works ONLY in a private chat with me, so your saved data stays private." + note + " Tap below.",
                False, "command:/dcaplan:group", markup=markup)
    return True


def run(B, msg, rest, private):
    m = mode()
    if m not in ("admins", "public") or (m == "admins" and not B.is_privileged(msg)):
        return False
    if not private:
        return group_redirect(B, msg)
    if msg.get("sender_chat") or not isinstance((msg.get("from") or {}).get("id"), int):
        return True
    if rest and _pasted_secret(rest):
        return run_secret_refusal(B, msg, private)
    uid = (msg.get("from") or {}).get("id")
    if COOL.hit("u:%s" % uid, float(cfg().get("user_cooldown_seconds", 10))) and not B.is_privileged(msg):
        if not COOL.hit("c:%s" % uid, float(cfg().get("user_cooldown_seconds", 10))):
            GB.send(B, msg, "One moment, please. Try again in a few seconds.", private, "dca_plan_cooldown")
        return True
    if not JOBS.try_start(_work, (B, msg, rest, private), sync=SYNC):
        GB.send(B, msg, ICON + " DCA Planner is busy right now. Please try again in a minute.", private,
                "dca_plan_busy")
    return True
