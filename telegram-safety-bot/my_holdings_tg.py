#!/usr/bin/env python3
"""/myholdings Saved Holdings for the Costco Cat bot (Dec 30 2026).

Holder helper with saved state and live prices.
/myholdings
/myholdings add <coin> <amount>
/myholdings remove <coin>
/myholdings clear

Each person can save up to 15 coins and amounts. The list is stored by Telegram user id.
Showing the list looks up live USD prices from CoinGecko.
Public coin names and amounts only. Seed phrases and private keys are refused.
Config: config.json -> "my_holdings": {"mode": "off|admins|public", "user_cooldown_seconds": 10}.
"""
import json
import math
import os
import re
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request
from decimal import Decimal

import guided_base as GB
import coingecko_cache as CGC

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = "myholdings"
CFG_PATH = os.path.join(HERE, "config.json")
STORE_PATH = os.environ.get("MY_HOLDINGS_PATH") or os.path.join(HERE, "my_holdings.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 10}
LIMITS = {"user_cooldown_seconds": (0.0, 3600.0)}
MOD_EXEMPT = False
RUN_ON_OPEN = True
COMMANDS = ("myholdings",)
MENU_BUTTON = {"text": "\U0001F4BC My Holdings", "callback_data": "myholdings:open"}
ICON = "\U0001F4BC"
NFA = "NFA \u00B7 DYOR \U0001F431\U0001F6E1\uFE0F"
JOBS = GB.Jobs(max_running=2, max_waiting=6)
COOL = GB.Cooldown()
SYNC = False
MAX_COINS = 15
STORE_LOCK = threading.Lock()
MAX_AMOUNT_CHARS = 40      # review M2: cap amount length
MAX_DECIMALS = 18         # review M2: cap decimal places
MAX_USERS = 20000         # review M2: cap stored users
MAX_STORE_BYTES = 5 * 1024 * 1024   # review M2: cap store file size
MAX_CORRUPT_COPIES = 3              # fix check v3 L7


class StoreError(Exception):
    """The saved file exists but could not be read safely. Never overwrite it."""


class StoreFull(Exception):
    """Storage limits reached."""

USAGE = (
    ICON + " My Holdings\n\n"
    "Save the coins you hold, then see what they are worth at the live price.\n"
    "/myholdings - show your saved coins and their live value\n"
    "/myholdings add btc 0.5 - save or update a coin\n"
    "/myholdings remove btc - remove one coin\n"
    "/myholdings clear - remove all of your saved coins\n\n"
    "Use a coin name or ticker, like btc, eth, or sol.\n"
    "This saves only the coin and amount you type. It does not connect to a wallet.\n"
    "Use this ONLY in a private chat with me, so your holdings are not posted in the group.\n"
    "Your list is saved until you send /myholdings clear.\n"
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
        section = top.get("my_holdings") if isinstance(top, dict) else None
        if isinstance(section, dict):
            c.update(section)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("my_holdings config read failed: %s\n" % type(e).__name__)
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
    m = re.match(r"^\s*/myholdings(?:@\w+)?(?:\s+(.*))?$", s, re.I | re.S)
    if not m:
        return None
    rest = (m.group(1) or "").strip()
    if not rest:
        return None
    return "/myholdings [input not logged]"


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
        s = "0" + s          # review L5: accept .5
    if s.endswith("."):
        s = s[:-1]          # review L5: accept 5.
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", s):
        return None
    return s


def _parse_amount(tok):
    raw = str(tok or "").strip()
    if len(raw) > MAX_AMOUNT_CHARS:
        return None
    s = _normalize_number(raw)
    if s is None:
        return None
    if "." in s and len(s.split(".", 1)[1]) > MAX_DECIMALS:
        return None
    try:
        v = Decimal(s)
    except Exception:
        return None
    if not v.is_finite() or v <= 0 or v > Decimal("1e15"):
        return None
    return v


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
    """Review M1: {} only when the file does not exist. Any other read error raises StoreError and keeps a copy."""
    try:
        with open(STORE_PATH, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return {}
    except Exception as e:  # noqa: BLE001
        _keep_corrupt(type(e).__name__)
        raise StoreError(type(e).__name__) from None
    if not isinstance(data, dict):
        _keep_corrupt("not_a_dict")
        raise StoreError("not_a_dict")
    return data


def _keep_corrupt(why):
    import shutil
    try:
        # Fix check v3 L7: one copy per distinct corrupt content (named by its hash), at most MAX_CORRUPT_COPIES kept.
        import glob
        import hashlib
        with open(STORE_PATH, "rb") as cf:
            digest = hashlib.sha256(cf.read()).hexdigest()[:16]
        dst = "%s.corrupt-%s" % (STORE_PATH, digest)
        existing = glob.glob(glob.escape(STORE_PATH) + ".corrupt-*")
        if not os.path.exists(dst) and len(existing) < MAX_CORRUPT_COPIES:
            shutil.copy2(STORE_PATH, dst)
            os.chmod(dst, 0o600)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("my_holdings could not keep corrupt copy: %s\n" % type(e).__name__)
    sys.stderr.write("my_holdings store unreadable (%s); writes refused, copy kept\n" % why)


def _serialize(data):
    """Fix check v3 L6: the exact text written to disk, so the size check measures the real file."""
    return json.dumps(data, indent=2, sort_keys=True) + "\n"


def _save_store(data, text=None):
    folder = os.path.dirname(STORE_PATH) or "."
    fd, tmp = tempfile.mkstemp(prefix="my_holdings_", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text if text is not None else _serialize(data))
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())   # review M1
        os.chmod(tmp, 0o600)
        os.replace(tmp, STORE_PATH)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _rows_of(data, uid):
    rows = data.get(str(uid), [])
    return rows if isinstance(rows, list) else []


def _user_rows(uid):
    with STORE_LOCK:
        data = _load_store()
    return _rows_of(data, uid)


def _update_user(uid, fn):
    """Review L2: read-modify-write inside ONE lock hold. fn(rows) -> (new_rows, result).
    new_rows None means no write. Raises StoreError / StoreFull."""
    with STORE_LOCK:
        data = _load_store()
        key = str(uid)
        rows = [dict(r) for r in _rows_of(data, uid) if isinstance(r, dict)]
        new_rows, result = fn(rows)
        if new_rows is None:
            return result
        if new_rows:
            if key not in data and len(data) >= MAX_USERS:
                raise StoreFull("users")
            data[key] = new_rows
        else:
            data.pop(key, None)
        text = _serialize(data)
        size = len(text.encode("utf-8"))
        if size > MAX_STORE_BYTES:
            # Fix check v3 L6: removals and clears that shrink the file are always allowed.
            try:
                before = os.path.getsize(STORE_PATH)
            except OSError:
                before = 0
            if size >= before:
                raise StoreFull("bytes")
        _save_store(data, text)
        return result


def _set_user_rows(uid, rows):
    _update_user(uid, lambda _old: (list(rows), None))


class _SameHostRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not str(newurl).startswith("https://api.coingecko.com/"):
            raise ValueError("redirected")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_OPENER = urllib.request.build_opener(_SameHostRedirect)

# Fix check v3 L8: cache CoinGecko answers and cap total requests, so many public users cannot exhaust the limit.
PRICE_CACHE_SECONDS = 60.0
STALE_PRICE_MAX_SECONDS = 300.0    # v3 N6: oldest last-known price served when the request limit is reached
SEARCH_CACHE_SECONDS = 3600.0
GLOBAL_REQUESTS_PER_MINUTE = 25
_PRICE_CACHE = {}     # coin id -> (time, Decimal price)
_SEARCH_CACHE = {}    # query -> (time, result dict or None)
_REQ_TIMES = []
_CACHE_LOCK = threading.Lock()


def _global_request_ok():
    now = time.monotonic()
    with _CACHE_LOCK:
        while _REQ_TIMES and now - _REQ_TIMES[0] > 60.0:
            _REQ_TIMES.pop(0)
        if len(_REQ_TIMES) >= GLOBAL_REQUESTS_PER_MINUTE:
            return False
        _REQ_TIMES.append(now)
    return True


def clear_caches():
    with _CACHE_LOCK:
        _PRICE_CACHE.clear()
        _SEARCH_CACHE.clear()
        _REQ_TIMES.clear()


def _get_json(url):
    """Shared short cache for CoinGecko reads used by holdings and derived tools."""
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


def _is_ccat(name):
    key = re.sub(r"[^a-z0-9-]", "", str(name or "").strip().lower())
    return key in ("ccat", "costcocat")


CCAT_NOTE = "Costco Cat ($CCAT) isn't on CoinGecko yet, so it can't be saved here."


def resolve_coin(name):
    key = re.sub(r"[^a-z0-9-]", "", str(name or "").strip().lower())
    if not key or len(key) > 40:
        return None
    if key in KNOWN:
        cid = KNOWN[key]
        if cid is None:
            return None
        return {"id": cid, "symbol": _known_symbol(key, cid), "name": cid.replace("-", " ")}
    now = time.monotonic()
    with _CACHE_LOCK:
        hit = _SEARCH_CACHE.get(key)
    if hit and now - hit[0] < SEARCH_CACHE_SECONDS:
        return dict(hit[1]) if hit[1] else None
    if not _global_request_ok():
        return dict(hit[1]) if hit and hit[1] else None
    try:
        data = _get_json("https://api.coingecko.com/api/v3/search?query=" + urllib.parse.quote(key))
    except Exception:
        return None
    found = _pick_search(data, key)
    with _CACHE_LOCK:
        if len(_SEARCH_CACHE) > 2000:
            _SEARCH_CACHE.clear()
        _SEARCH_CACHE[key] = (now, found)
    return dict(found) if found else None


def _pick_search(data, key):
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
    return {"id": cid, "symbol": sym or key.upper(), "name": nm or cid}


def fetch_prices(ids):
    ids = [i for i in ids if re.fullmatch(r"[a-z0-9-]{1,80}", i)]
    if not ids:
        return {}
    # Fix check v3 L8: serve prices cached in the last PRICE_CACHE_SECONDS; fetch only the rest, in one request.
    now = time.monotonic()
    out = {}
    missing = []
    with _CACHE_LOCK:
        for cid in ids:
            hit = _PRICE_CACHE.get(cid)
            if hit and now - hit[0] < PRICE_CACHE_SECONDS:
                out[cid] = hit[1]
            elif cid not in missing:
                missing.append(cid)
    if not missing:
        return out
    url = "https://api.coingecko.com/api/v3/simple/price?ids=%s&vs_currencies=usd" % urllib.parse.quote(",".join(missing))
    # v3 N6: a lookup the shared cache can answer does not count toward the per-minute request limit.
    shared_hit = CGC.peek(url)[0]
    if not shared_hit and not _global_request_ok():
        # v3 N6: over the global limit, use a last known price only while it is at most
        # STALE_PRICE_MAX_SECONDS old; anything older is reported as unavailable, never shown as live.
        with _CACHE_LOCK:
            for cid in missing:
                hit = _PRICE_CACHE.get(cid)
                if hit and now - hit[0] <= STALE_PRICE_MAX_SECONDS:
                    out[cid] = hit[1]
        return out
    data = _get_json(url)
    ids = missing
    if not isinstance(data, dict):
        return out
    for cid in ids:
        item = data.get(cid)
        if isinstance(item, dict) and isinstance(item.get("usd"), (int, float)) and not isinstance(item.get("usd"), bool):
            price = Decimal(str(item["usd"]))
            if price.is_finite() and price > 0:   # v3 N7: a zero price is not a real price
                out[cid] = price
                with _CACHE_LOCK:
                    if len(_PRICE_CACHE) > 5000:
                        _PRICE_CACHE.clear()
                    _PRICE_CACHE[cid] = (now, price)
    return out


def _coin_label(row):
    sym = str(row.get("symbol") or "").strip()
    name = str(row.get("name") or "").strip()
    if sym and name and sym.lower() != name.lower():
        return "%s (%s)" % (sym.upper(), name)
    return (sym or name or row.get("id") or "coin").upper()


def show_holdings(uid, private=True):
    rows = _user_rows(uid)
    if not rows:
        return USAGE
    prices = {}
    price_error = False
    try:
        prices = fetch_prices([str(r.get("id") or "") for r in rows])
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("my_holdings price lookup failed: %s\n" % type(e).__name__)
        price_error = True
    lines = [ICON + " My Holdings", ""]
    total = Decimal(0)
    priced = 0
    for row in rows:
        amount = Decimal(str(row.get("amount") or "0"))
        cid = str(row.get("id") or "")
        label = _coin_label(row)
        if cid in prices:
            value = amount * prices[cid]
            total += value
            priced += 1
            lines.append("%s: %s at %s = %s" % (label, _plain(amount), _money(prices[cid]), _money(value)))
        else:
            lines.append("%s: %s (live price unavailable)" % (label, _plain(amount)))
    lines.append("")
    if priced:
        lines.append("Total live value: %s" % _money(total))
        if priced != len(rows):
            lines.append("The total leaves out coins whose live price was unavailable.")
    elif price_error or rows:
        lines.append("Live prices are unavailable right now. Your saved amounts are still here.")
    lines += [
        "",
        "Prices come from CoinGecko and can change quickly.",
        "This is not advice.",
        "",
        NFA,
    ]
    if not private:
        lines += ["", "This result is visible to the group. You can use a private chat with me if you want it private."]
    return "\n".join(lines)


def _match_saved(rows, name):
    """Review L3: match the saved rows by symbol, id or name first, without any network call."""
    key = re.sub(r"[^a-z0-9-]", "", str(name or "").strip().lower())
    if not key:
        return None
    known_id = KNOWN.get(key)
    for r in rows:
        if (str(r.get("symbol") or "").lower() == key or str(r.get("id") or "").lower() == key
                or str(r.get("name") or "").lower() == key or (known_id and r.get("id") == known_id)):
            return r.get("id")
    return None


def apply_command(uid, rest, private=True):
    text = str(rest or "").strip()
    if not text:
        return show_holdings(uid, private)
    parts = text.split()
    action = parts[0].lower()
    if action in ("show", "list"):
        return show_holdings(uid, private)
    if action == "clear":
        if len(parts) != 1:
            return ICON + " Send /myholdings clear, with nothing after it.\n\n" + NFA
        _update_user(uid, lambda _rows: ([], None))
        return ICON + " Your saved holdings are cleared.\n\n" + NFA
    if action == "remove":
        if len(parts) != 2:
            return ICON + " Send the coin to remove, like /myholdings remove btc.\n\n" + NFA
        saved_id = _match_saved(_user_rows(uid), parts[1])
        if saved_id is None:
            coin = resolve_coin(parts[1])
            saved_id = coin["id"] if coin else None

        def _rm(rows):
            kept = [r for r in rows if r.get("id") != saved_id] if saved_id else rows
            if len(kept) == len(rows):
                return None, False
            return kept, True
        if not _update_user(uid, _rm):
            return ICON + " That coin is not in your saved holdings.\n\n" + NFA
        return ICON + " Removed %s from your saved holdings.\n\n" % parts[1].upper() + NFA
    if action == "add":
        if len(parts) != 3:
            return ICON + " Send a coin and an amount, like /myholdings add btc 0.5.\n\n" + NFA
        amount = _parse_amount(parts[2])
        if amount is None:
            if "," in parts[2]:
                return ICON + " " + COMMA_HELP + "\n\n" + NFA
            return ICON + " Send an amount greater than 0, like /myholdings add btc 0.5 (up to 18 decimals).\n\n" + NFA
        if _is_ccat(parts[1]):
            return ICON + " " + CCAT_NOTE + "\n\n" + NFA
        coin = resolve_coin(parts[1])
        if coin is None:
            return ICON + " I couldn't find that coin. Try a ticker like btc, eth, or sol.\n\n" + NFA
        # Fix check v3 L5: never Decimal.normalize() here (28-digit context rounds long amounts); "f" keeps every digit.
        amount_text = format(amount, "f")
        if "." in amount_text:
            amount_text = amount_text.rstrip("0").rstrip(".")

        def _add(rows):
            for row in rows:
                if row.get("id") == coin["id"]:
                    row["amount"] = amount_text
                    row["symbol"] = coin["symbol"]
                    row["name"] = coin["name"]
                    return rows, "updated"
            if len(rows) >= MAX_COINS:
                return None, "full"
            rows.append({"id": coin["id"], "symbol": coin["symbol"], "name": coin["name"], "amount": amount_text})
            return rows, "saved"
        res = _update_user(uid, _add)
        if res == "full":
            return ICON + " You can save up to %d coins. Remove one before adding another.\n\n" % MAX_COINS + NFA
        verb = "Updated" if res == "updated" else "Saved"
        return ICON + " %s %s %s.\n\nSend /myholdings to see the live value.\n\n" % (verb, _plain(amount), coin["symbol"].upper()) + NFA
    return ICON + " Send /myholdings, or add, remove, or clear.\n\n" + USAGE


def _work(B, msg, rest, private):
    uid = (msg.get("from") or {}).get("id")
    try:
        text = apply_command(uid, rest, private)
    except StoreError as e:
        B.log("my_holdings_store_unreadable", error=str(e))
        text = ICON + " I couldn't read the saved holdings file, so nothing was changed. Please tell an admin.\n\n" + NFA
    except StoreFull:
        B.log("my_holdings_store_full")
        text = ICON + " Saved holdings storage is full right now, so nothing was changed.\n\n" + NFA
    except Exception as e:  # noqa: BLE001
        B.log("my_holdings_error", error=type(e).__name__)
        text = ICON + " I couldn't update your holdings right now. Please try again.\n\n" + NFA
    GB.send(B, msg, text, private, "command:/myholdings")


def _pasted_secret(rest):
    s = str(rest or "").strip()
    if not s:
        return False
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("my_holdings strict secret check failed: %s\n" % type(e).__name__)
    try:
        import dm_secret_guard
        return bool(dm_secret_guard._last_resort(s))
    except Exception:  # noqa: BLE001
        return len(s.split()) >= 12


def run_secret_refusal(B, msg, private):
    GB.delete(B, msg, private, "my_holdings_secret_paste")
    B.log("my_holdings_secret_refused", private=private)
    GB.send(B, msg, "STOP. That looks like a seed phrase or private key. I deleted it if I could. "
            "Never share it with anyone, not even a bot. My Holdings only needs a coin name and an amount.",
            private, "my_holdings_secret_warning")
    return True


BOT_USERNAME = "CostcopussycatCCAT_bot"


def deep_link():
    return "https://t.me/%s?start=%s" % (BOT_USERNAME, KEY)


GROUP_REDIRECT_LIMIT = 3          # fix check M2: at most this many redirect replies per group per window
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


_ADMIN_ALERT_AT = {}


def _alert_admins_delete_failed(B, msg):
    """Fix check v3 L1 (optional): privately tell admins once per window that a group /myholdings message could not be
    deleted. Never posts in the group."""
    chat_id = (msg.get("chat") or {}).get("id")
    now = time.monotonic()
    with _GROUP_LOCK:
        if now - _ADMIN_ALERT_AT.get(chat_id, -1e9) < GROUP_REDIRECT_WINDOW:
            return
        _ADMIN_ALERT_AT[chat_id] = now
        if len(_ADMIN_ALERT_AT) > 2000:
            _ADMIN_ALERT_AT.clear()
            _ADMIN_ALERT_AT[chat_id] = now
    try:
        ids = B.admin_ids() if hasattr(B, "admin_ids") else []
        for aid in list(ids)[:10]:
            B.act("sendMessage", "my_holdings_delete_failed_admin", chat_id=int(aid),
                  text="\u26a0\ufe0f My Holdings: I could not delete a group /myholdings message (message %s). "
                       "Please check the group and delete it if it shows holdings." % msg.get("message_id"))
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("my_holdings admin alert failed: %s\n" % type(e).__name__)


def group_redirect(B, msg):
    # try to delete the member's /myholdings message so amounts typed after it don't stay in the group
    try:
        deleted_ok = bool(GB.delete(B, msg, False, "my_holdings_group_redirect"))
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("my_holdings group delete failed: %s\n" % type(e).__name__)
        deleted_ok = False
    # Fix check M2: always delete the member's message, but only send the redirect reply when the member is not
    # in their per-user cooldown and the group has had fewer than GROUP_REDIRECT_LIMIT replies in the window.
    uid = (msg.get('from') or {}).get('id')
    chat_id = (msg.get('chat') or {}).get('id')
    if not deleted_ok:
        # Fix check L1: the message (possibly with amounts) is still visible; ask the member to delete it.
        B.log("my_holdings_group_delete_failed", message_id=msg.get("message_id"))
        _alert_admins_delete_failed(B, msg)
    # Fix check v3 L1: the "please delete it yourself" reply (deletion failed) uses the SAME per-user cooldown and
    # per-group limit as the normal redirect, so a flood is still limited when the bot cannot delete.
    if (not COOL.hit('g:%s' % uid, float(cfg().get('user_cooldown_seconds', 10)))
            and _group_limit_ok(chat_id)):
        markup = {"inline_keyboard": [[{"text": ICON + " Open My Holdings", "url": deep_link()}]]}
        note = "" if deleted_ok else " I could not delete your message, so please delete it yourself."
        GB.send(B, msg, ICON + " My Holdings works ONLY in a private chat with me, so your holdings stay private."
                + note + " Tap below.", False, "command:/myholdings:group", markup=markup)
    return True


def run(B, msg, rest, private):
    m = mode()
    if m not in ("admins", "public") or (m == "admins" and not B.is_privileged(msg)):
        return False
    if rest and _pasted_secret(rest):
        return run_secret_refusal(B, msg, private)
    if not private:
        # Review H1: private-chat only. Never show or change holdings in the group.
        return group_redirect(B, msg)
    uid = (msg.get("from") or {}).get("id")
    if COOL.hit("u:%s" % uid, float(cfg().get("user_cooldown_seconds", 10))) and not B.is_privileged(msg):
        if not COOL.hit("c:%s" % uid, float(cfg().get("user_cooldown_seconds", 10))):
            GB.send(B, msg, "One moment, please. Try again in a few seconds.", private, "my_holdings_cooldown")
        return True
    if not JOBS.try_start(_work, (B, msg, rest, private), sync=SYNC):
        GB.send(B, msg, ICON + " My Holdings is busy right now. Please try again in a minute.", private,
                "my_holdings_busy")
    return True
