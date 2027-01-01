#!/usr/bin/env python3
"""/buyjournal Buy Journal for the Costco Cat bot (Dec 30 2026).

Saved buy history with live prices.
/buyjournal
/buyjournal add <coin> <amount> <price paid per coin>
/buyjournal remove <number>
/buyjournal clear

Each person can save up to 30 buys. The journal is stored by Telegram user id.
Showing the journal looks up live USD prices from CoinGecko and compares them with the average buy price.
Public coin names, amounts and prices only. Seed phrases and private keys are refused.
Config: config.json -> "buy_journal": {"mode": "off|admins|public", "user_cooldown_seconds": 10}.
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
KEY = "buyjournal"
CFG_PATH = os.path.join(HERE, "config.json")
STORE_PATH = os.environ.get("BUY_JOURNAL_PATH") or os.path.join(HERE, "buy_journal.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 10}
LIMITS = {"user_cooldown_seconds": (0.0, 3600.0)}
MOD_EXEMPT = False
RUN_ON_OPEN = True
COMMANDS = ("buyjournal",)
MENU_BUTTON = {"text": "\U0001F4D2 Buy Journal", "callback_data": "buyjournal:open"}
ICON = "\U0001F4D2"
NFA = "NFA \u00B7 DYOR \U0001F431\U0001F6E1\uFE0F"
JOBS = GB.Jobs(max_running=2, max_waiting=6)
COOL = GB.Cooldown()
SYNC = False
MAX_BUYS = 30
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
    ICON + " Buy Journal\n\n"
    "Save each buy, then compare your average buy price with the live price.\n"
    "/buyjournal - show your saved buys, average price, and live profit or loss\n"
    "/buyjournal add btc 0.5 45000 - save a buy: coin, amount, and price paid for one coin\n"
    "/buyjournal remove 2 - remove buy number 2\n"
    "/buyjournal clear confirm - remove all of your saved buys\n\n"
    "Use a coin name or ticker, like btc, eth, or sol.\n"
    "This saves only what you type. It does not connect to a wallet or an exchange.\n"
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
        section = top.get("buy_journal") if isinstance(top, dict) else None
        if isinstance(section, dict):
            c.update(section)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("buy_journal config read failed: %s\n" % type(e).__name__)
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
    m = re.match(r"^\s*/buyjournal(?:@\w+)?(?![A-Za-z0-9_])(.*)$", s, re.I | re.S)
    if not m:
        return None
    rest = (m.group(1) or "").strip()
    if not rest:
        return None
    return "/buyjournal [input not logged]"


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
    return SG.load(STORE_PATH, "buy_journal")


def _save_store(data):
    """Review 2: flush and fsync before the atomic replace."""
    SG.save(STORE_PATH, data, "buy_journal_")



def _user_rows(uid):
    return SG.read_user(STORE_PATH, STORE_LOCK, "buy_journal", uid, list)


def _set_user_rows(uid, rows):
    SG.write_user(STORE_PATH, STORE_LOCK, "buy_journal", "buy_journal_", uid, rows)


def _update_user(uid, fn):
    """Review 3: the whole read-modify-write runs under one lock. fn(rows) -> (new_rows, result)."""
    return SG.update_user(STORE_PATH, STORE_LOCK, "buy_journal", "buy_journal_", uid, fn, list)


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


def _coin_label(row):
    sym = str(row.get("symbol") or "").strip()
    name = str(row.get("name") or "").strip()
    if sym and name and sym.lower() != name.lower():
        return "%s (%s)" % (sym.upper(), name)
    return (sym or name or row.get("id") or "coin").upper()


def show_journal(uid, private=True):
    rows = _user_rows(uid)
    if not rows:
        return USAGE
    prices = {}
    try:
        prices = fetch_prices(sorted({str(r.get("id") or "") for r in rows if isinstance(r, dict)}))   # v3 N12
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("buy_journal price lookup failed: %s\n" % type(e).__name__)
    lines = [ICON + " Buy Journal", ""]
    groups = {}
    order = []
    skipped = 0
    for i, row in enumerate(rows, 1):
        label = _coin_label(row) if isinstance(row, dict) else "COIN"   # review 14: show the coin name for ambiguous coins
        try:
            if not isinstance(row, dict):
                raise ValueError("bad row")
            amount = Decimal(str(row.get("amount") or "0"))
            price = Decimal(str(row.get("price") or "0"))
            if not amount.is_finite() or not price.is_finite():
                raise ValueError("bad row")
        except Exception:
            skipped += 1
            lines.append("%d. %s: this saved row could not be read. Remove it with /%s remove %d." % (i, label, "buyjournal", i))
            continue
        lines.append("%d. %s: %s at %s" % (i, label, _plain(amount), _money(price)))
        cid = str(row.get("id") or "")
        if cid not in groups:
            groups[cid] = {"label": label, "amount": Decimal(0), "cost": Decimal(0)}
            order.append(cid)
        groups[cid]["amount"] += amount
        groups[cid]["cost"] += amount * price
    if skipped:
        lines.append("")
        lines.append("%d saved row%s could not be read and %s left out of the totals. You can remove a bad row by its number." % (skipped, "" if skipped == 1 else "s", "was" if skipped == 1 else "were"))
    lines.append("")
    for cid in order:
        g = groups[cid]
        avg = g["cost"] / g["amount"] if g["amount"] else Decimal(0)
        lines.append("%s total: %s coins, average buy price %s" % (g["label"], _plain(g["amount"]), _money(avg)))
        if cid in prices:
            now = prices[cid]
            value = g["amount"] * now
            diff = value - g["cost"]
            if avg > 0:
                pct = (now - avg) / avg * Decimal(100)
            else:
                pct = Decimal(0)
            if diff > 0:
                word = "profit"
            elif diff < 0:
                word = "loss"
            else:
                word = "no change"
            lines.append("Live price %s. Value now %s. %s of %s (%s%%)." % (
                _money(now), _money(value), word, _money(abs(diff)), format(pct, "+.2f")))
        else:
            lines.append("Live price unavailable for %s." % g["label"])
    lines += [
        "",
        "This does not include fees.",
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
        return show_journal(uid, private)
    parts = text.split()
    action = parts[0].lower()
    if action in ("show", "list"):
        return show_journal(uid, private)
    if action == "clear":
        if len(parts) == 1:
            return ICON + " This removes all of your saved entries. Send /buyjournal clear confirm to do it.\n\n" + NFA
        if len(parts) != 2 or parts[1].lower() != "confirm":
            return ICON + " Send /buyjournal clear confirm to remove all of your saved entries.\n\n" + NFA
        _set_user_rows(uid, [])
        return ICON + " Your buy journal is cleared.\n\n" + NFA
    if action == "remove":
        if len(parts) != 2 or not re.fullmatch(r"[0-9]{1,3}", parts[1]):
            return ICON + " Send the buy number to remove, like /buyjournal remove 2.\n\n" + NFA
        n = int(parts[1])
        rows = _user_rows(uid)
        if n < 1 or n > len(rows):
            return ICON + " There is no buy with that number. Send /buyjournal to see the numbers.\n\n" + NFA
        removed = rows.pop(n - 1)
        _set_user_rows(uid, rows)
        symbol = removed.get("symbol") if isinstance(removed, dict) else None   # v3 N12: malformed rows can be removed
        return ICON + " Removed buy %d, %s.\n\n" % (n, str(symbol or "coin").upper()) + NFA
    if action == "add":
        if len(parts) != 4:
            return ICON + " Send a coin, an amount, and the price paid for one coin, like /buyjournal add btc 0.5 45000.\n\n" + NFA
        amount = _parse_amount(parts[2])
        price = _parse_price(parts[3])
        if amount is None or price is None:
            bad = parts[2] if amount is None else parts[3]
            if "," in bad:
                return ICON + " " + COMMA_HELP + "\n\n" + NFA
            return ICON + " Send an amount and a price greater than 0, like /buyjournal add btc 0.5 45000.\n\n" + NFA
        coin = resolve_coin(parts[1])
        if coin is None:
            return ICON + " I couldn't find that coin. Try a ticker like btc, eth, or sol.\n\n" + NFA
        rows = _user_rows(uid)
        if len(rows) >= MAX_BUYS:
            return ICON + " You can save up to %d buys. Remove one before adding another.\n\n" % MAX_BUYS + NFA
        rows.append({
            "id": coin["id"],
            "symbol": coin["symbol"],
            "name": coin["name"],
            "amount": format(amount, "f"),
            "price": format(price, "f"),
        })
        _set_user_rows(uid, rows)
        return ICON + " Saved buy %d: %s %s at %s.\n\nSend /buyjournal to compare it with the live price.\n\n" % (
            len(rows), _plain(amount), _shown_coin(coin), _money(price)) + NFA
    return ICON + " Send /buyjournal, or add, remove, or clear.\n\n" + USAGE


def _work(B, msg, rest, private):
    uid = (msg.get("from") or {}).get("id")
    try:
        text = apply_command(uid, rest, private)
    except SG.StoreError:
        text = ICON + " Your saved data is temporarily unavailable, so nothing was changed. Please try again later.\n\n" + NFA
    except SG.StoreFull:
        text = ICON + " Saved storage is full, so nothing was changed.\n\n" + NFA
    except Exception as e:  # noqa: BLE001
        B.log("buy_journal_error", error=type(e).__name__)
        text = ICON + " I couldn't update your buy journal right now. Please try again.\n\n" + NFA
    for part in RS.split_reply(text):
        GB.send(B, msg, part, private, "command:/buyjournal")


def _pasted_secret(rest):
    s = str(rest or "").strip()
    if not s:
        return False
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("buy_journal strict secret check failed: %s\n" % type(e).__name__)
    try:
        import dm_secret_guard
        return bool(dm_secret_guard._last_resort(s))
    except Exception:  # noqa: BLE001
        return len(s.split()) >= 12


def run_secret_refusal(B, msg, private):
    GB.delete(B, msg, private, "buy_journal_secret_paste")
    B.log("buy_journal_secret_refused", private=private)
    GB.send(B, msg, "STOP. That looks like a seed phrase or private key. I deleted it if I could. "
            "Never share it with anyone, not even a bot. Buy Journal only needs a coin, an amount, and a price.",
            private, "buy_journal_secret_warning")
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
        deleted_ok = bool(GB.delete(B, msg, False, "buy_journal_group_redirect"))
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("buy_journal group delete failed: %s\n" % type(e).__name__)
        deleted_ok = False
    # v3 N13: if the command is still visible in the group, say so in the reply (reply limits unchanged).
    note = "" if deleted_ok else " I could not delete your message, so please delete it yourself."
    uid = (msg.get("from") or {}).get("id")
    chat_id = (msg.get("chat") or {}).get("id")
    if not COOL.hit("g:%s" % uid, float(cfg().get("user_cooldown_seconds", 10))) and _group_limit_ok(chat_id):
        markup = {"inline_keyboard": [[{"text": ICON + " Open Buy Journal", "url": deep_link()}]]}
        GB.send(B, msg, ICON + " Buy Journal works ONLY in a private chat with me, so your saved data stays private." + note + " Tap below.",
                False, "command:/buyjournal:group", markup=markup)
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
            GB.send(B, msg, "One moment, please. Try again in a few seconds.", private, "buy_journal_cooldown")
        return True
    if not JOBS.try_start(_work, (B, msg, rest, private), sync=SYNC):
        GB.send(B, msg, ICON + " Buy Journal is busy right now. Please try again in a minute.", private,
                "buy_journal_busy")
    return True
