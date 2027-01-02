#!/usr/bin/env python3
"""/realizedgain Realized Gain for the Costco Cat bot (Dec 30 2026).

Compares saved buys with saved sells.
/realizedgain

Reads the buys saved with /buyjournal and the sells saved with /selljournal for the same person.
For each coin that has both, it uses the average buy price to estimate the cost of the coins sold,
then compares that cost with the sale proceeds. It does not change either journal and does not use live prices.
Config: config.json -> "realizedgain": {"mode": "off|admins|public", "user_cooldown_seconds": 10}.
"""
import json
import math
import os
import re
import sys
import threading
import time
import urllib.parse
import urllib.request
from decimal import Decimal

import guided_base as GB
import reply_split as RS
import coingecko_cache as CGC
import buy_journal_tg as BJ
import sell_journal_tg as SJ

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = "realizedgain"
CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 10}
LIMITS = {"user_cooldown_seconds": (0.0, 3600.0)}
MOD_EXEMPT = False
RUN_ON_OPEN = True
COMMANDS = ("realizedgain",)
MENU_BUTTON = {"text": "\U0001F4B5 Realized Gain", "callback_data": "realizedgain:open"}
ICON = "\U0001F4B5"
NFA = "NFA \u00B7 DYOR \U0001F431\U0001F6E1\uFE0F"
JOBS = GB.Jobs(max_running=2, max_waiting=6)
COOL = GB.Cooldown()
SYNC = False

USAGE = (
    ICON + " Realized Gain\n\n"
    "Estimate gain or loss on coins you sold, using your saved buys and sells.\n"
    "/realizedgain - compare your saved sells with your average buy price\n\n"
    "Buys come from /buyjournal, like /buyjournal add btc 0.5 45000.\n"
    "Sells come from /selljournal, like /selljournal add btc 0.1 48000.\n"
    "This is an estimate from average cost. It does not include fees and is not tax advice.\n"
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
        section = top.get("realizedgain") if isinstance(top, dict) else None
        if isinstance(section, dict):
            c.update(section)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("realized_gain config read failed: %s\n" % type(e).__name__)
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
    m = re.match(r"^\s*/realizedgain(?:@\w+)?(?![A-Za-z0-9_])(.*)$", s, re.I | re.S)
    if not m:
        return None
    rest = (m.group(1) or "").strip()
    if not rest:
        return None
    return "/realizedgain [input not logged]"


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



def _groups(rows, price_key):
    out = {}
    skipped = 0
    for row in rows:
        if not isinstance(row, dict):
            skipped += 1
            continue
        cid = str(row.get("id") or "")
        try:
            amount = Decimal(str(row.get("amount") or "0"))
            price = Decimal(str(row.get(price_key) or "0"))
        except Exception:  # noqa: BLE001
            skipped += 1
            continue
        if not amount.is_finite() or not price.is_finite() or amount <= 0 or price <= 0:
            skipped += 1
            continue
        g = out.setdefault(cid, {"label": str(row.get("symbol") or cid or "coin").upper(), "amount": Decimal(0), "value": Decimal(0)})
        g["amount"] += amount
        g["value"] += amount * price
    out["_skipped"] = skipped
    return out


def show_realized(uid, private=True):
    buys = _groups(BJ._user_rows(uid), "price")
    sells = _groups(SJ._user_rows(uid), "price")
    skipped = int(buys.pop("_skipped", 0) or 0) + int(sells.pop("_skipped", 0) or 0)
    if not sells:
        extra = ""
        if skipped:
            extra = "\n%d saved row%s could not be read. Open /selljournal to remove a bad row by its number." % (skipped, "" if skipped == 1 else "s")
        return (ICON + " Realized Gain\n\n"
                "You have no saved sells yet. Save one with /selljournal add btc 0.1 48000, then send /realizedgain." + extra + "\n\n" + NFA)
    lines = [ICON + " Realized Gain", ""]
    total = Decimal(0)
    counted = 0
    for cid, sold in sells.items():
        bought = buys.get(cid)
        label = sold["label"]
        if not bought or bought["amount"] <= 0:
            lines.append("%s: sold %s, but there is no saved buy for it, so cost is unknown." % (label, _plain(sold["amount"])))
            continue
        if sold["amount"] > bought["amount"]:
            # KEP-553 fresh review medium 1: more sold than saved as buys, so the cost is unknown.
            # Leave this coin out of the total and the headline instead of costing the extra coins at the average.
            lines.append("%s: you sold more %s (%s) than the %s saved as buys, so it is left out of the total. Add your buys to see this gain (/buyjournal add %s <amount> <price>)." % (
                label, label, _plain(sold["amount"]), _plain(bought["amount"]), label.lower()))
            continue
        avg = bought["value"] / bought["amount"]
        cost = avg * sold["amount"]
        diff = sold["value"] - cost
        counted += 1
        total += diff
        if diff > 0:
            word = "estimated gain %s" % _money(diff)
        elif diff < 0:
            word = "estimated loss %s" % _money(-diff)
        else:
            word = "no estimated gain or loss"
        lines.append("%s: sold %s for %s. Average buy price %s, estimated cost %s. %s." % (
            label, _plain(sold["amount"]), _money(sold["value"]), _money(avg), _money(cost), word))
    if counted:
        lines.append("")
        if total > 0:
            lines.append("Estimated total gain: %s" % _money(total))
        elif total < 0:
            lines.append("Estimated total loss: %s" % _money(-total))
        else:
            lines.append("Estimated total: no gain or loss")
    if skipped:
        lines.append("")
        lines.append("%d saved row%s could not be read and %s left out of this estimate. Open /buyjournal or /selljournal to remove a bad row by its number." % (skipped, "" if skipped == 1 else "s", "was" if skipped == 1 else "were"))
    lines += [
        "",
        "This uses the average cost of the buys saved in /buyjournal. It does not include fees.",
        "This is not tax advice.",
        "",
        NFA,
    ]
    if not private:
        lines += ["", "This result is visible to the group. You can use a private chat with me if you want it private."]
    return "\n".join(lines)


def apply_command(uid, rest, private=True):
    text = str(rest or "").strip().lower()
    if text in ("", "show"):
        return show_realized(uid, private)
    return ICON + " Send /realizedgain on its own.\n\n" + USAGE


def _work(B, msg, rest, private):
    uid = (msg.get("from") or {}).get("id")
    try:
        text = apply_command(uid, rest, private)
    except Exception as e:  # noqa: BLE001
        B.log("realized_gain_error", error=type(e).__name__)
        text = ICON + " I couldn't work out your realized gain right now. Please try again.\n\n" + NFA
    for part in RS.split_reply(text):
        GB.send(B, msg, part, private, "command:/realizedgain")


def _pasted_secret(rest):
    s = str(rest or "").strip()
    if not s:
        return False
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("realized_gain strict secret check failed: %s\n" % type(e).__name__)
    try:
        import dm_secret_guard
        return bool(dm_secret_guard._last_resort(s))
    except Exception:  # noqa: BLE001
        return len(s.split()) >= 12


def run_secret_refusal(B, msg, private):
    GB.delete(B, msg, private, "realized_gain_secret_paste")
    B.log("realized_gain_secret_refused", private=private)
    GB.send(B, msg, "STOP. That looks like a seed phrase or private key. I deleted it if I could. "
            "Never share it with anyone, not even a bot. Realized Gain only needs /realizedgain.",
            private, "realized_gain_secret_warning")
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
        deleted_ok = bool(GB.delete(B, msg, False, "realized_gain_group_redirect"))
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("realized_gain group delete failed: %s\n" % type(e).__name__)
        deleted_ok = False
    # v3 N13: if the command is still visible in the group, say so in the reply (reply limits unchanged).
    note = "" if deleted_ok else " I could not delete your message, so please delete it yourself."
    uid = (msg.get("from") or {}).get("id")
    chat_id = (msg.get("chat") or {}).get("id")
    if not COOL.hit("g:%s" % uid, float(cfg().get("user_cooldown_seconds", 10))) and _group_limit_ok(chat_id):
        markup = {"inline_keyboard": [[{"text": ICON + " Open Realized Gain", "url": deep_link()}]]}
        GB.send(B, msg, ICON + " Realized Gain works ONLY in a private chat with me, so your saved data stays private." + note + " Tap below.",
                False, "command:/realizedgain:group", markup=markup)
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
            GB.send(B, msg, "One moment, please. Try again in a few seconds.", private, "realized_gain_cooldown")
        return True
    for src, title in ((BJ, "Buy Journal"), (SJ, "Sell Journal")):
        src_mode = src.mode()
        if src_mode not in ("admins", "public") or (src_mode == "admins" and not B.is_privileged(msg)):
            GB.send(B, msg, ICON + " %s is unavailable right now, so this cannot read your saved journal.\n\n" % title + NFA, private, "realized_gain_source_off")
            return True
    if not JOBS.try_start(_work, (B, msg, rest, private), sync=SYNC):
        GB.send(B, msg, ICON + " Realized Gain is busy right now. Please try again in a minute.", private,
                "realized_gain_busy")
    return True
