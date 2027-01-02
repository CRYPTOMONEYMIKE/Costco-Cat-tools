#!/usr/bin/env python3
"""/rebalance Rebalance Check for the Costco Cat bot (Dec 30 2026).

Saved target mix compared with saved holdings at live prices.
/rebalance
/rebalance set <coin> <target percent>
/rebalance remove <coin>
/rebalance clear

Each person can save up to 15 target percentages. Targets are stored by Telegram user id.
Showing the check reads the coins saved with /myholdings, values them at live CoinGecko USD prices,
and shows how far each coin is from its target share. It does not trade or change saved holdings.
Config: config.json -> "rebalance": {"mode": "off|admins|public", "user_cooldown_seconds": 10}.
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
import my_holdings_tg as MH

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = "rebalance"
CFG_PATH = os.path.join(HERE, "config.json")
STORE_PATH = os.environ.get("REBALANCE_PATH") or os.path.join(HERE, "rebalance.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 10}
LIMITS = {"user_cooldown_seconds": (0.0, 3600.0)}
MOD_EXEMPT = False
RUN_ON_OPEN = True
COMMANDS = ("rebalance",)
MENU_BUTTON = {"text": "\u2696\uFE0F Rebalance Check", "callback_data": "rebalance:open"}
ICON = "\u2696\uFE0F"
NFA = "NFA \u00B7 DYOR \U0001F431\U0001F6E1\uFE0F"
JOBS = GB.Jobs(max_running=2, max_waiting=6)
COOL = GB.Cooldown()
SYNC = False
MAX_TARGETS = 15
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
    ICON + " Rebalance Check\n\n"
    "Save the mix you want, then compare it with your saved holdings at live prices.\n"
    "/rebalance - compare your saved holdings with your target mix\n"
    "/rebalance set btc 60 - set a target share, in percent\n"
    "/rebalance remove btc - remove one target\n"
    "/rebalance clear confirm - remove all of your targets\n\n"
    "Holdings come from /myholdings, like /myholdings add btc 0.5.\n"
    "This does not trade or change your saved holdings.\n"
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
        section = top.get("rebalance") if isinstance(top, dict) else None
        if isinstance(section, dict):
            c.update(section)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("rebalance config read failed: %s\n" % type(e).__name__)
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
    m = re.match(r"^\s*/rebalance(?:@\w+)?(?![A-Za-z0-9_])(.*)$", s, re.I | re.S)
    if not m:
        return None
    rest = (m.group(1) or "").strip()
    if not rest:
        return None
    return "/rebalance [input not logged]"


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
    return SG.load(STORE_PATH, "rebalance")


def _save_store(data):
    """Review 2: flush and fsync before the atomic replace."""
    SG.save(STORE_PATH, data, "rebalance_")



def _user_rows(uid):
    return SG.read_user(STORE_PATH, STORE_LOCK, "rebalance", uid, list)


def _set_user_rows(uid, rows):
    SG.write_user(STORE_PATH, STORE_LOCK, "rebalance", "rebalance_", uid, rows)


def _update_user(uid, fn):
    """Review 3: the whole read-modify-write runs under one lock. fn(rows) -> (new_rows, result)."""
    return SG.update_user(STORE_PATH, STORE_LOCK, "rebalance", "rebalance_", uid, fn, list)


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
            if price.is_finite() and price > 0:   # v3 N7: a zero price is treated as unavailable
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



def _parse_percent(tok):
    s = str(tok or "").strip()
    if s.endswith("%"):
        s = s[:-1]
    v = _parse_amount(s)
    if v is None or v > Decimal(100):
        return None
    return v


def _pct(v):
    return format(v.quantize(Decimal("0.01")), ",.2f") + "%"


def show_check(uid, private=True):
    targets = _user_rows(uid)
    if not targets:
        return USAGE
    holdings = MH._user_rows(uid)
    ids = sorted({str(r.get("id") or "") for r in targets} | {str(r.get("id") or "") for r in holdings})
    prices = {}
    try:
        prices = fetch_prices(ids)
    except Exception as ex:  # noqa: BLE001
        sys.stderr.write("rebalance price lookup failed: %s\n" % type(ex).__name__)
    values = {}
    labels = {}
    missing = []
    for row in holdings:
        cid = str(row.get("id") or "")
        labels[cid] = MH._coin_label(row)
        try:
            amount = Decimal(str(row.get("amount") or "0"))
        except Exception:  # noqa: BLE001
            amount = Decimal(0)
        if cid in prices:
            values[cid] = values.get(cid, Decimal(0)) + amount * prices[cid]
        else:
            missing.append(labels[cid])
    total = sum(values.values(), Decimal(0))
    incomplete = bool(missing)
    target_sum = sum((Decimal(str(t.get("percent") or "0")) for t in targets), Decimal(0))
    lines = [ICON + " Rebalance Check", ""]
    if not holdings:
        lines.append("You have no saved holdings yet. Save some with /myholdings add btc 0.5.")
        lines.append("")
    elif incomplete:
        lines.append("The comparison is incomplete because a live price is unavailable for a holding you own.")
        lines.append("")
    elif total <= 0:
        lines.append("Live prices for your saved holdings are unavailable right now.")
        lines.append("")
    lines.append("Target total: %s" % _pct(target_sum))
    if target_sum != Decimal(100):
        lines.append("Your targets add up to %s, not 100%%. The comparison uses them as saved." % _pct(target_sum))
    lines.append("")
    seen = set()
    for t in targets:
        cid = str(t.get("id") or "")
        seen.add(cid)
        label = labels.get(cid) or _coin_label(t)
        want = Decimal(str(t.get("percent") or "0"))
        if incomplete:
            if cid in missing or labels.get(cid) in missing:
                lines.append("%s: price unavailable, target %s" % (label, _pct(want)))
            else:
                lines.append("%s: target %s. The comparison is incomplete, so no change is suggested." % (label, _pct(want)))
        elif total > 0:
            have_value = values.get(cid, Decimal(0))
            have = have_value / total * Decimal(100)
            goal = total * want / Decimal(100)
            diff = goal - have_value
            if abs(diff) < Decimal("0.005"):
                move = "on target"
            elif diff > 0:
                move = "about %s below the target value" % _money(diff)
            else:
                move = "about %s above the target value" % _money(-diff)
            lines.append("%s: now %s (%s), target %s, %s" % (label, _pct(have), _money(have_value), _pct(want), move))
        else:
            lines.append("%s: target %s" % (label, _pct(want)))
    if incomplete:
        for label in missing:
            lines.append("%s: price unavailable" % label)
    for cid, value in sorted(values.items(), key=lambda kv: kv[1], reverse=True):
        if cid not in seen and total > 0 and not incomplete:
            lines.append("%s: now %s (%s), no target saved" % (labels.get(cid, cid.upper()), _pct(value / total * Decimal(100)), _money(value)))
    if total > 0:
        lines.append("")
        if incomplete:
            lines.append("Partial live value of saved holdings (leaves out coins with no live price): %s" % _money(total))
        else:
            lines.append("Total live value of saved holdings: %s" % _money(total))
    if missing:
        lines.append("Left out because a live price was unavailable: %s." % ", ".join(missing))
    lines += [
        "",
        "This compares shares only. It does not trade, and it does not include fees or taxes.",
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
        return show_check(uid, private)
    parts = text.split()
    action = parts[0].lower()
    if action in ("show", "list", "check"):
        return show_check(uid, private)
    if action == "clear":
        if len(parts) == 1:
            return ICON + " This removes all of your saved entries. Send /rebalance clear confirm to do it.\n\n" + NFA
        if len(parts) != 2 or parts[1].lower() != "confirm":
            return ICON + " Send /rebalance clear confirm to remove all of your saved entries.\n\n" + NFA
        _set_user_rows(uid, [])
        return ICON + " Your saved targets are cleared.\n\n" + NFA
    if action == "remove":
        if len(parts) != 2:
            return ICON + " Send the coin to remove, like /rebalance remove btc.\n\n" + NFA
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
            return ICON + " That coin has no saved target.\n\n" + NFA
        _set_user_rows(uid, kept)
        return ICON + " Removed the %s target.\n\n" % parts[1].upper() + NFA
    if action == "set":
        example = "/rebalance set btc 60"
        if len(parts) != 3:
            return ICON + " Send a coin and a target percent, like %s.\n\n" % example + NFA
        pct = _parse_percent(parts[2])
        if pct is None:
            if "," in parts[2]:
                return ICON + " " + COMMA_HELP + "\n\n" + NFA
            return ICON + " Send a target percent greater than 0 and up to 100, like %s.\n\n" % example + NFA
        coin = resolve_coin(parts[1])
        if coin is None:
            return ICON + " I couldn't find that coin. Try a ticker like btc, eth, or sol.\n\n" + NFA
        rows = _user_rows(uid)
        for row in rows:
            if row.get("id") == coin["id"]:
                row["percent"] = format(pct, "f")
                row["symbol"] = coin["symbol"]
                row["name"] = coin["name"]
                _set_user_rows(uid, rows)
                return ICON + " Updated the %s target to %s.\n\nSend /rebalance to compare.\n\n" % (_shown_coin(coin), _pct(pct)) + NFA
        if len(rows) >= MAX_TARGETS:
            return ICON + " You can save up to %d targets. Remove one before adding another.\n\n" % MAX_TARGETS + NFA
        rows.append({"id": coin["id"], "symbol": coin["symbol"], "name": coin["name"], "percent": format(pct, "f")})
        _set_user_rows(uid, rows)
        return ICON + " Saved the %s target at %s.\n\nSend /rebalance to compare.\n\n" % (_shown_coin(coin), _pct(pct)) + NFA
    return ICON + " Send /rebalance, or set, remove, or clear.\n\n" + USAGE


def _work(B, msg, rest, private):
    uid = (msg.get("from") or {}).get("id")
    try:
        text = apply_command(uid, rest, private)
    except SG.StoreError:
        text = ICON + " Your saved data is temporarily unavailable, so nothing was changed. Please try again later.\n\n" + NFA
    except SG.StoreFull:
        text = ICON + " Saved storage is full, so nothing was changed.\n\n" + NFA
    except Exception as e:  # noqa: BLE001
        B.log("rebalance_error", error=type(e).__name__)
        text = ICON + " I couldn't check your mix right now. Please try again.\n\n" + NFA
    for part in RS.split_reply(text):
        GB.send(B, msg, part, private, "command:/rebalance")


def _pasted_secret(rest):
    s = str(rest or "").strip()
    if not s:
        return False
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("rebalance strict secret check failed: %s\n" % type(e).__name__)
    try:
        import dm_secret_guard
        return bool(dm_secret_guard._last_resort(s))
    except Exception:  # noqa: BLE001
        return len(s.split()) >= 12


def run_secret_refusal(B, msg, private):
    GB.delete(B, msg, private, "rebalance_secret_paste")
    B.log("rebalance_secret_refused", private=private)
    GB.send(B, msg, "STOP. That looks like a seed phrase or private key. I deleted it if I could. "
            "Never share it with anyone, not even a bot. Rebalance Check only needs a coin and a target percent.",
            private, "rebalance_secret_warning")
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
        deleted_ok = bool(GB.delete(B, msg, False, "rebalance_group_redirect"))
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("rebalance group delete failed: %s\n" % type(e).__name__)
        deleted_ok = False
    # v3 N13: if the command is still visible in the group, say so in the reply (reply limits unchanged).
    note = "" if deleted_ok else " I could not delete your message, so please delete it yourself."
    uid = (msg.get("from") or {}).get("id")
    chat_id = (msg.get("chat") or {}).get("id")
    if not COOL.hit("g:%s" % uid, float(cfg().get("user_cooldown_seconds", 10))) and _group_limit_ok(chat_id):
        markup = {"inline_keyboard": [[{"text": ICON + " Open Rebalance Check", "url": deep_link()}]]}
        GB.send(B, msg, ICON + " Rebalance Check works ONLY in a private chat with me, so your saved data stays private." + note + " Tap below.",
                False, "command:/rebalance:group", markup=markup)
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
            GB.send(B, msg, "One moment, please. Try again in a few seconds.", private, "rebalance_cooldown")
        return True
    first = str(rest or "").strip().split()[:1]
    reads_source = not (first and first[0].lower() == "clear")   # v3 N9: clearing saved data never reads My Holdings
    src_mode = MH.mode()
    if reads_source and (src_mode not in ("admins", "public") or (src_mode == "admins" and not B.is_privileged(msg))):
        GB.send(B, msg, ICON + " My Holdings is unavailable right now, so this cannot read your saved holdings.\n\n" + NFA, private, "rebalance_source_off")
        return True
    if not JOBS.try_start(_work, (B, msg, rest, private), sync=SYNC):
        GB.send(B, msg, ICON + " Rebalance Check is busy right now. Please try again in a minute.", private,
                "rebalance_busy")
    return True
