#!/usr/bin/env python3
"""/coincompare Coin Compare for the Costco Cat bot (Dec 30 2026).

Live side-by-side comparison of two coins.
/coincompare <coin> <coin>
Example: /coincompare btc eth

Looks up live USD price, 24-hour change, market cap, and 24-hour volume from CoinGecko
for both coins and shows them side by side. Stores nothing.
Config: config.json -> "coincompare": {"mode": "off|admins|public", "user_cooldown_seconds": 10}.
"""
import json
import math
import os
import re
import sys
import urllib.parse
import urllib.request
from decimal import Decimal

import guided_base as GB
import reply_split as RS
import coingecko_cache as CGC

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = "coincompare"
CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 10}
LIMITS = {"user_cooldown_seconds": (0.0, 3600.0)}
MOD_EXEMPT = False
RUN_ON_OPEN = True
COMMANDS = ("coincompare",)
MENU_BUTTON = {"text": "\U0001F50E Coin Compare", "callback_data": "coincompare:open"}
ICON = "\U0001F50E"
NFA = "NFA \u00B7 DYOR \U0001F431\U0001F6E1\uFE0F"
JOBS = GB.Jobs(max_running=2, max_waiting=6)
COOL = GB.Cooldown()
SYNC = False

USAGE = (
    ICON + " Coin Compare\n\n"
    "Compare two coins side by side, using live market data.\n"
    "/coincompare btc eth - compare Bitcoin and Ethereum\n"
    "/coincompare sol btc - compare Solana and Bitcoin\n\n"
    "Use a coin name or ticker, like btc, eth, or sol.\n"
    "This only shows public market data. It does not trade.\n"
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
        section = top.get("coincompare") if isinstance(top, dict) else None
        if isinstance(section, dict):
            c.update(section)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("coin_compare config read failed: %s\n" % type(e).__name__)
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
    m = re.match(r"^\s*/coincompare(?:@\w+)?(?![A-Za-z0-9_])(.*)$", s, re.I | re.S)
    if not m:
        return None
    rest = (m.group(1) or "").strip()
    if not rest:
        return None
    return "/coincompare [input not logged]"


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
            if price.is_finite() and price >= 0:
                out[cid] = price
    return out


def _coin_label(row):
    sym = str(row.get("symbol") or "").strip()
    name = str(row.get("name") or "").strip()
    if sym and name and sym.lower() != name.lower():
        return "%s (%s)" % (sym.upper(), name)
    return (sym or name or row.get("id") or "coin").upper()



def fetch_markets(ids):
    ids = [i for i in ids if re.fullmatch(r"[a-z0-9-]{1,80}", i)]
    if not ids:
        return {}
    url = ("https://api.coingecko.com/api/v3/coins/markets?vs_currency=usd&ids=%s&price_change_percentage=24h"
           % urllib.parse.quote(",".join(ids)))
    data = _get_json(url)
    out = {}
    if not isinstance(data, list):
        return out
    for item in data:
        if not isinstance(item, dict):
            continue
        cid = str(item.get("id") or "")
        if cid not in ids:
            continue
        row = {}
        for key, field in (("price", "current_price"), ("change", "price_change_percentage_24h"),
                           ("cap", "market_cap"), ("volume", "total_volume")):
            v = item.get(field)
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                d = Decimal(str(v))
                if d.is_finite() and (key == "change" or d >= 0):
                    row[key] = d
        out[cid] = row
    return out


def _big(v):
    if v is None:
        return "unavailable"
    d = v if isinstance(v, Decimal) else Decimal(str(v))
    sign = "-" if d < 0 else ""
    d = abs(d)
    for size, suffix in ((Decimal("1e12"), "trillion"), (Decimal("1e9"), "billion"), (Decimal("1e6"), "million")):
        if d >= size:
            return "%s$%s %s" % (sign, format((d / size).quantize(Decimal("0.01")), ",.2f"), suffix)
    return sign + _money(d)


def _change(v):
    if v is None:
        return "unavailable"
    return format(v.quantize(Decimal("0.01")), "+,.2f") + "%"


def compare(rest, private=True):
    parts = str(rest or "").strip().split()
    if len(parts) != 2:
        return USAGE
    left = resolve_coin(parts[0])
    right = resolve_coin(parts[1])
    if left is None or right is None:
        bad = parts[0] if left is None else parts[1]
        return ICON + " I couldn't find the coin %s. Try a ticker like btc, eth, or sol.\n\n" % bad.upper()[:20] + NFA
    if left["id"] == right["id"]:
        return ICON + " Those are the same coin. Pick two different coins, like /coincompare btc eth.\n\n" + NFA
    try:
        data = fetch_markets([left["id"], right["id"]])
    except Exception as ex:  # noqa: BLE001
        sys.stderr.write("coin_compare lookup failed: %s\n" % type(ex).__name__)
        data = {}
    if left["id"] not in data or right["id"] not in data:
        return ICON + " Live market data is unavailable right now. Please try again in a minute.\n\n" + NFA
    a = data[left["id"]]
    b = data[right["id"]]
    la = left["symbol"].upper()
    rb = right["symbol"].upper()
    lines = [
        ICON + " Coin Compare",
        "",
        "%s vs %s" % (la, rb),
        "Price: %s vs %s" % (_money(a["price"]) if "price" in a else "unavailable", _money(b["price"]) if "price" in b else "unavailable"),
        "24-hour change: %s vs %s" % (_change(a.get("change")), _change(b.get("change"))),
        "Market cap: %s vs %s" % (_big(a.get("cap")), _big(b.get("cap"))),
        "24-hour volume: %s vs %s" % (_big(a.get("volume")), _big(b.get("volume"))),
    ]
    if a.get("price") and b.get("price") and b["price"] > 0:
        lines.append("1 %s is worth about %s %s." % (la, _plain(a["price"] / b["price"]), rb))
    lines += [
        "",
        "Market data comes from CoinGecko and can change quickly.",
        "This is not advice.",
        "",
        NFA,
    ]
    if not private:
        lines += ["", "This result is visible to the group."]
    return "\n".join(lines)


def apply_command(uid, rest, private=True):
    return compare(rest, private)


def _work(B, msg, rest, private):
    uid = (msg.get("from") or {}).get("id")
    try:
        text = apply_command(uid, rest, private)
    except Exception as e:  # noqa: BLE001
        B.log("coin_compare_error", error=type(e).__name__)
        text = ICON + " I couldn't compare those coins right now. Please try again.\n\n" + NFA
    for part in RS.split_reply(text):
        GB.send(B, msg, part, private, "command:/coincompare")


def _pasted_secret(rest):
    s = str(rest or "").strip()
    if not s:
        return False
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("coin_compare strict secret check failed: %s\n" % type(e).__name__)
    try:
        import dm_secret_guard
        return bool(dm_secret_guard._last_resort(s))
    except Exception:  # noqa: BLE001
        return len(s.split()) >= 12


def run_secret_refusal(B, msg, private):
    GB.delete(B, msg, private, "coin_compare_secret_paste")
    B.log("coin_compare_secret_refused", private=private)
    GB.send(B, msg, "STOP. That looks like a seed phrase or private key. I deleted it if I could. "
            "Never share it with anyone, not even a bot. Coin Compare only needs a coin, dollars per buy, a schedule, and a number of buys.",
            private, "coin_compare_secret_warning")
    return True


def run(B, msg, rest, private):
    m = mode()
    if m not in ("admins", "public") or (m == "admins" and not B.is_privileged(msg)):
        return False
    if rest and _pasted_secret(rest):
        return run_secret_refusal(B, msg, private)
    uid = (msg.get("from") or {}).get("id")
    if COOL.hit("u:%s" % uid, float(cfg().get("user_cooldown_seconds", 10))) and not B.is_privileged(msg):
        if not COOL.hit("c:%s" % uid, float(cfg().get("user_cooldown_seconds", 10))):
            GB.send(B, msg, "One moment, please. Try again in a few seconds.", private, "coin_compare_cooldown")
        return True
    if not JOBS.try_start(_work, (B, msg, rest, private), sync=SYNC):
        GB.send(B, msg, ICON + " Coin Compare is busy right now. Please try again in a minute.", private,
                "coin_compare_busy")
    return True
