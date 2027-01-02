#!/usr/bin/env python3
"""/tradeplan Trade Plan for the Costco Cat bot (Dec 30 2026).

Saved entry, stop, and target prices compared with the live price.
/tradeplan
/tradeplan set <coin> <entry> <stop> <target>
/tradeplan remove <coin>
/tradeplan clear

Each person can save up to 15 plans. Plans are stored by Telegram user id.
Showing the plans looks up live USD prices from CoinGecko and shows where the live price
sits against the saved entry, stop, and target. It does not trade or send alerts.
Config: config.json -> "trade_plan": {"mode": "off|admins|public", "user_cooldown_seconds": 10}.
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
KEY = "tradeplan"
CFG_PATH = os.path.join(HERE, "config.json")
STORE_PATH = os.environ.get("TRADE_PLAN_PATH") or os.path.join(HERE, "trade_plan.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 10}
LIMITS = {"user_cooldown_seconds": (0.0, 3600.0)}
MOD_EXEMPT = False
RUN_ON_OPEN = True
COMMANDS = ("tradeplan",)
MENU_BUTTON = {"text": "\U0001F5FA\uFE0F Trade Plan", "callback_data": "tradeplan:open"}
ICON = "\U0001F5FA\uFE0F"
NFA = "NFA \u00B7 DYOR \U0001F431\U0001F6E1\uFE0F"
JOBS = GB.Jobs(max_running=2, max_waiting=6)
COOL = GB.Cooldown()
SYNC = False
MAX_PLANS = 15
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
    ICON + " Trade Plan\n\n"
    "Save an entry, a stop, and a target for a coin, then compare them with the live price.\n"
    "/tradeplan - show your saved plans\n"
    "/tradeplan set btc 45000 42000 52000 - save entry $45,000, stop $42,000, target $52,000\n"
    "/tradeplan remove btc - remove one plan\n"
    "/tradeplan clear confirm - remove all of your saved plans\n\n"
    "The stop must be below the entry, and the target must be above the entry.\n"
    "This saves only the prices you type. It does not trade or message you later.\n"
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
        section = top.get("trade_plan") if isinstance(top, dict) else None
        if isinstance(section, dict):
            c.update(section)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("trade_plan config read failed: %s\n" % type(e).__name__)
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
    m = re.match(r"^\s*/tradeplan(?:@\w+)?(?![A-Za-z0-9_])(.*)$", s, re.I | re.S)
    if not m:
        return None
    rest = (m.group(1) or "").strip()
    if not rest:
        return None
    return "/tradeplan [input not logged]"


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
    return SG.load(STORE_PATH, "trade_plan")


def _save_store(data):
    """Review 2: flush and fsync before the atomic replace."""
    SG.save(STORE_PATH, data, "trade_plan_")



def _user_rows(uid):
    return SG.read_user(STORE_PATH, STORE_LOCK, "trade_plan", uid, list)


def _set_user_rows(uid, rows):
    SG.write_user(STORE_PATH, STORE_LOCK, "trade_plan", "trade_plan_", uid, rows)


def _update_user(uid, fn):
    """Review 3: the whole read-modify-write runs under one lock. fn(rows) -> (new_rows, result)."""
    return SG.update_user(STORE_PATH, STORE_LOCK, "trade_plan", "trade_plan_", uid, fn, list)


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



def _removal_matches(rows, key):
    """v3 N11: prefer an exact id, then symbol, then name. Returns the matching rows at the first level that matches."""
    levels = (
        lambda r: str(r.get("id") or "").lower(),
        lambda r: str(r.get("symbol") or "").lower(),
        lambda r: str(r.get("name") or "").lower().replace(" ", "-"),
    )
    for level in levels:
        found = [r for r in rows if isinstance(r, dict) and level(r) == key]
        if found:
            return found
    return []


def _removal_choices(saved):
    ids = []
    for r in saved:
        cid = str(r.get("id") or "")
        if cid and cid not in ids:
            ids.append(cid)
    return ids

def _coin_label(row):
    sym = str(row.get("symbol") or "").strip()
    name = str(row.get("name") or "").strip()
    if sym and name and sym.lower() != name.lower():
        return "%s (%s)" % (sym.upper(), name)
    return (sym or name or row.get("id") or "coin").upper()


def _pct_from(now, level):
    if level <= 0:
        return "0.00%"
    return format(((now - level) / level * Decimal(100)).quantize(Decimal("0.01")), "+,.2f") + "%"


def show_plans(uid, private=True):
    rows = _user_rows(uid)
    if not rows:
        return USAGE
    prices = {}
    try:
        prices = fetch_prices([str(r.get("id") or "") for r in rows])
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("trade_plan price lookup failed: %s\n" % type(e).__name__)
    lines = [ICON + " Trade Plan", ""]
    for i, row in enumerate(rows, 1):
        label = _coin_label(row)
        entry = Decimal(str(row.get("entry") or "0"))
        stop = Decimal(str(row.get("stop") or "0"))
        target = Decimal(str(row.get("target") or "0"))
        lines.append("%d. %s: entry %s, stop %s, target %s" % (i, label, _money(entry), _money(stop), _money(target)))
        cid = str(row.get("id") or "")
        if cid not in prices:
            lines.append("   Live price unavailable right now.")
            continue
        now = prices[cid]
        lines.append("   Live price %s, %s from the entry." % (_money(now), _pct_from(now, entry)))
        if now <= stop:
            lines.append("   The live price is at or below the stop.")
        elif now >= target:
            lines.append("   The live price is at or above the target.")
        elif now < entry:
            lines.append("   The live price is below the entry and above the stop.")
        else:
            lines.append("   The live price is between the entry and the target.")
        lines.append("   Distance to stop: %s. Distance to target: %s." % (_money(abs(now - stop)), _money(abs(target - now))))
    lines += [
        "",
        "This checks only when you ask. It does not trade or send alerts.",
        "Prices come from CoinGecko and can change quickly.",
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
            return ICON + " This removes all of your saved entries. Send /tradeplan clear confirm to do it.\n\n" + NFA
        if len(parts) != 2 or parts[1].lower() != "confirm":
            return ICON + " Send /tradeplan clear confirm to remove all of your saved entries.\n\n" + NFA
        _set_user_rows(uid, [])
        return ICON + " Your saved trade plans are cleared.\n\n" + NFA
    if action == "remove":
        if len(parts) != 2:
            return ICON + " Send the coin to remove, like /tradeplan remove btc.\n\n" + NFA
        rows = _user_rows(uid)
        key = parts[1].lstrip("$").lower()
        saved = _removal_matches(rows, key)
        choices = _removal_choices(saved)
        if len(choices) > 1:
            return (ICON + " More than one saved coin matches that. Remove one by its coin id: "
                    + ", ".join(choices) + ".\n\n" + NFA)
        if saved:
            kept = [r for r in rows if r not in saved]
        else:
            coin = resolve_coin(parts[1])
            if coin is None:
                kept = list(rows)
            else:
                kept = [r for r in rows if r.get("id") != coin["id"]]
        if len(kept) == len(rows):
            return ICON + " That coin has no saved trade plan.\n\n" + NFA
        _set_user_rows(uid, kept)
        return ICON + " Removed the %s trade plan.\n\n" % parts[1].upper() + NFA
    if action == "set":
        example = "/tradeplan set btc 45000 42000 52000"
        if len(parts) != 5:
            return ICON + " Send a coin, an entry, a stop, and a target, like %s.\n\n" % example + NFA
        vals = [_parse_price(p) for p in parts[2:5]]
        if any(v is None for v in vals):
            bad = next(p for p, v in zip(parts[2:5], vals, strict=True) if v is None)
            if "," in bad:
                return ICON + " " + COMMA_HELP + "\n\n" + NFA
            return ICON + " Send prices greater than 0, like %s.\n\n" % example + NFA
        entry, stop, target = vals
        if not (stop < entry < target):
            return ICON + " The stop must be below the entry, and the target must be above the entry, like %s.\n\n" % example + NFA
        coin = resolve_coin(parts[1])
        if coin is None:
            return ICON + " I couldn't find that coin. Try a ticker like btc, eth, or sol.\n\n" + NFA
        rows = _user_rows(uid)
        plan = {"id": coin["id"], "symbol": coin["symbol"], "name": coin["name"],
                "entry": format(entry, "f"), "stop": format(stop, "f"), "target": format(target, "f")}
        for i, row in enumerate(rows):
            if row.get("id") == coin["id"]:
                rows[i] = plan
                _set_user_rows(uid, rows)
                return ICON + " Updated the %s trade plan.\n\nSend /tradeplan to compare it with the live price.\n\n" % _shown_coin(coin) + NFA
        if len(rows) >= MAX_PLANS:
            return ICON + " You can save up to %d plans. Remove one before adding another.\n\n" % MAX_PLANS + NFA
        rows.append(plan)
        _set_user_rows(uid, rows)
        return ICON + " Saved the %s trade plan: entry %s, stop %s, target %s.\n\nSend /tradeplan to compare it with the live price.\n\n" % (
            _shown_coin(coin), _money(entry), _money(stop), _money(target)) + NFA
    return ICON + " Send /tradeplan, or set, remove, or clear.\n\n" + USAGE


def _work(B, msg, rest, private):
    uid = (msg.get("from") or {}).get("id")
    try:
        text = apply_command(uid, rest, private)
    except SG.StoreError:
        text = ICON + " Your saved data is temporarily unavailable, so nothing was changed. Please try again later.\n\n" + NFA
    except SG.StoreFull:
        text = ICON + " Saved storage is full, so nothing was changed.\n\n" + NFA
    except Exception as e:  # noqa: BLE001
        B.log("trade_plan_error", error=type(e).__name__)
        text = ICON + " I couldn't update your trade plans right now. Please try again.\n\n" + NFA
    for part in RS.split_reply(text):
        GB.send(B, msg, part, private, "command:/tradeplan")


def _pasted_secret(rest):
    s = str(rest or "").strip()
    if not s:
        return False
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("trade_plan strict secret check failed: %s\n" % type(e).__name__)
    try:
        import dm_secret_guard
        return bool(dm_secret_guard._last_resort(s))
    except Exception:  # noqa: BLE001
        return len(s.split()) >= 12


def run_secret_refusal(B, msg, private):
    GB.delete(B, msg, private, "trade_plan_secret_paste")
    B.log("trade_plan_secret_refused", private=private)
    GB.send(B, msg, "STOP. That looks like a seed phrase or private key. I deleted it if I could. "
            "Never share it with anyone, not even a bot. Trade Plan only needs a coin, an amount, and a price.",
            private, "trade_plan_secret_warning")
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
        deleted_ok = bool(GB.delete(B, msg, False, "trade_plan_group_redirect"))
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("trade_plan group delete failed: %s\n" % type(e).__name__)
        deleted_ok = False
    # v3 N13: if the command is still visible in the group, say so in the reply (reply limits unchanged).
    note = "" if deleted_ok else " I could not delete your message, so please delete it yourself."
    uid = (msg.get("from") or {}).get("id")
    chat_id = (msg.get("chat") or {}).get("id")
    if not COOL.hit("g:%s" % uid, float(cfg().get("user_cooldown_seconds", 10))) and _group_limit_ok(chat_id):
        markup = {"inline_keyboard": [[{"text": ICON + " Open Trade Plan", "url": deep_link()}]]}
        GB.send(B, msg, ICON + " Trade Plan works ONLY in a private chat with me, so your saved data stays private." + note + " Tap below.",
                False, "command:/tradeplan:group", markup=markup)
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
            GB.send(B, msg, "One moment, please. Try again in a few seconds.", private, "trade_plan_cooldown")
        return True
    if not JOBS.try_start(_work, (B, msg, rest, private), sync=SYNC):
        GB.send(B, msg, ICON + " Trade Plan is busy right now. Please try again in a minute.", private,
                "trade_plan_busy")
    return True
