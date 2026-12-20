"""/pegs - Stablecoin peg health from DefiLlama's free stablecoins API."""
import math
from datetime import datetime

from .net import FetchError, request_json

PEGS_URL = "https://stablecoins.llama.fi/stablecoins?includePrices=true"

GREEN_MAX_PCT = 0.5   # <= 0.5% off $1.00 -> green
YELLOW_MAX_PCT = 1.5  # > 0.5% and <= 1.5% -> yellow; > 1.5% -> red

# (symbol, display name) in display order
CORE_STABLES = [
    ("USDT", "Tether"),
    ("USDC", "USD Coin"),
    ("USDS", "Sky Dollar"),
    ("DAI", "Dai"),
    ("FDUSD", "First Digital USD"),
    ("PYUSD", "PayPal USD"),
    ("USDe", "Ethena USDe"),
    ("USD1", "World Liberty Financial USD"),
    ("RLUSD", "Ripple USD"),
    ("USDG", "Global Dollar"),
]
_CASE_SENSITIVE = {"USDe"}

DOT = {"green": "🟢", "yellow": "🟡", "red": "🔴"}
NFA = "Read-only public data from DefiLlama. Not financial advice, always DYOR. 🐈"


def _now():
    return datetime.now().astimezone().strftime("%b %d, %Y %I:%M %p %Z")


def _num(x):
    if isinstance(x, bool) or x is None:
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(v) or v <= 0:
        return None
    return v


def _circ(a):
    c = a.get("circulating")
    if isinstance(c, dict):
        try:
            return float(c.get("peggedUSD") or 0)
        except (TypeError, ValueError):
            return 0.0
    return 0.0


def peg_status(price):
    """green / yellow / red for a price. Missing or unreadable price is NEVER green."""
    v = _num(price)
    if v is None:
        return "yellow"
    dev = abs(v - 1.0) * 100.0
    if dev <= GREEN_MAX_PCT + 1e-9:
        return "green"
    if dev <= YELLOW_MAX_PCT + 1e-9:
        return "yellow"
    return "red"


def _match(assets, sym, name):
    cands = []
    for a in assets:
        if not isinstance(a, dict):
            continue
        s = str(a.get("symbol") or "").strip()
        if sym in _CASE_SENSITIVE:
            if s != sym:
                continue
        elif s.upper() != sym.upper():
            continue
        if a.get("pegType") not in (None, "peggedUSD"):
            continue
        cands.append(a)
    if not cands:
        return None
    named = [a for a in cands if str(a.get("name") or "").strip().lower() == name.lower()]
    pool = named or cands
    return max(pool, key=_circ)


def _fmt_usd(x):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return "?"
    for div, suf in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")):
        if abs(x) >= div:
            return "$%.2f%s" % (x / div, suf)
    return "$%.0f" % x


def fetch_pegs(timeout=12.0, url=PEGS_URL):
    """Structured peg data. Never raises for API problems; returns ok=False instead."""
    out = {"ok": False, "status": "yellow", "error": None, "error_kind": None,
           "rows": [], "checked_at": _now(), "source": url}
    try:
        data = request_json(url, timeout=timeout)
    except FetchError as e:
        out["error"], out["error_kind"] = e.message, e.kind
        return out
    assets = data.get("peggedAssets") if isinstance(data, dict) else None
    if not isinstance(assets, list) or not assets:
        out["error"], out["error_kind"] = "DefiLlama sent back data in a shape we didn't expect.", "bad_shape"
        return out

    rows = []
    for sym, name in CORE_STABLES:
        a = _match(assets, sym, name)
        if a is None:
            rows.append({"symbol": sym, "name": name, "price": None, "dev_usd": None, "dev_pct": None,
                         "status": "yellow", "circ_usd": None, "note": "not listed by DefiLlama right now"})
            continue
        price = _num(a.get("price"))
        row = {"symbol": sym, "name": str(a.get("name") or name), "price": price,
               "circ_usd": _circ(a), "status": peg_status(price)}
        if price is None:
            row.update({"dev_usd": None, "dev_pct": None, "note": "price missing or unreadable"})
        else:
            row.update({"dev_usd": price - 1.0, "dev_pct": (price - 1.0) * 100.0, "note": None})
        rows.append(row)

    # Other big USD stablecoins (>= $100M) that are off peg, so nothing large slips by.
    core_ids = set()
    for sym, name in CORE_STABLES:
        a = _match(assets, sym, name)
        if a is not None:
            core_ids.add(id(a))
    others = []
    for a in assets:
        if not isinstance(a, dict) or id(a) in core_ids or a.get("pegType") != "peggedUSD":
            continue
        c = _circ(a)
        p = _num(a.get("price"))
        if c >= 100_000_000 and p is not None and abs(p - 1.0) * 100.0 > GREEN_MAX_PCT:
            others.append({"symbol": str(a.get("symbol") or "?"), "name": str(a.get("name") or "?"),
                           "price": p, "dev_pct": (p - 1.0) * 100.0, "status": peg_status(p), "circ_usd": c})
    others.sort(key=lambda r: -abs(r["dev_pct"]))

    statuses = [r["status"] for r in rows] + [r["status"] for r in others]
    if "red" in statuses:
        overall = "red"
    elif "yellow" in statuses:
        overall = "yellow"
    else:
        overall = "green"
    out.update({"ok": True, "status": overall, "rows": rows, "others": others[:5]})
    return out


def _plain(info):
    rows = info["rows"]
    readable = [r for r in rows if r["price"] is not None]
    missing = [r for r in rows if r["price"] is None]
    reds = [r for r in readable if r["status"] == "red"] + [r for r in info.get("others", []) if r["status"] == "red"]
    yellows = [r for r in readable if r["status"] == "yellow"]
    if reds:
        w = max(reds, key=lambda r: abs(r["dev_pct"]))
        txt = ("🚨 Heads up! %s is at $%.4f, which is %.2f%% away from $1.00. "
               "That's a real de-peg, so double-check before you swap into it. 👀" % (w["symbol"], w["price"], abs(w["dev_pct"])))
    elif yellows:
        w = max(yellows, key=lambda r: abs(r["dev_pct"]))
        txt = ("👀 Most big dollar stablecoins are sitting close to $1.00, but %s is a little off at $%.4f (%.2f%%). "
               "Worth a look, not panic time." % (w["symbol"], w["price"], abs(w["dev_pct"])))
    elif missing:
        txt = ("🤔 The prices we could read are all close to $1.00, but we couldn't read the price for %s, "
               "so we're not calling everything green yet." % ", ".join(r["symbol"] for r in missing))
    else:
        txt = ("✅ Good news! All %d big dollar stablecoins we checked are holding steady right around $1.00. "
               "Nice and calm. 😌" % len(readable))
    if missing and (reds or yellows):
        txt += " (We also couldn't read the price for %s.)" % ", ".join(r["symbol"] for r in missing)
    if info.get("others") and not reds:
        o = info["others"][0]
        txt += " Also, %s (%s) is %.2f%% off peg." % (o["symbol"], o["name"], abs(o["dev_pct"]))
    return txt


def format_pegs(info=None, timeout=12.0):
    """Telegram-ready text for /pegs."""
    if info is None:
        info = fetch_pegs(timeout=timeout)
    if not info.get("ok"):
        return "\n".join([
            "💵 Stablecoin Peg Check 🔍",
            "🟡 Status: UNKNOWN (couldn't read the data)",
            "",
            "😕 Oops, we couldn't check stablecoin prices right now. %s" % (info.get("error") or "Please try again in a bit."),
            "⏳ Give it a minute and try /pegs again. Until then, treat this as unknown, not safe. 🙏",
            "",
            "── Technical details ──",
            "• Source: %s" % info.get("source", PEGS_URL),
            "• Problem: %s" % (info.get("error_kind") or "unknown"),
            "• Checked: %s" % info.get("checked_at", _now()),
            "",
            NFA,
        ])
    label = {"green": "ALL CHECKED PEGS HOLDING", "yellow": "WATCH / SOME DATA MISSING", "red": "DE-PEG ALERT"}[info["status"]]
    lines = [
        "💵 Stablecoin Peg Check 🔍",
        "%s Status: %s" % (DOT[info["status"]], label),
        "",
        _plain(info),
        "",
        "── Technical details (DefiLlama live prices) ──",
    ]
    for r in info["rows"]:
        if r["price"] is None:
            lines.append("• %s %s (%s): price unavailable — %s" % (DOT["yellow"], r["symbol"], r["name"], r["note"]))
        else:
            lines.append("• %s %s (%s): $%.4f · off by %+.4f USD (%+.3f%%) · supply %s" % (
                DOT[r["status"]], r["symbol"], r["name"], r["price"], r["dev_usd"], r["dev_pct"], _fmt_usd(r["circ_usd"])))
    if info.get("others"):
        lines.append("• Other $100M+ USD stablecoins more than 0.5% off peg:")
        for o in info["others"]:
            lines.append("   %s %s (%s): $%.4f (%+.3f%%) · supply %s" % (
                DOT[o["status"]], o["symbol"], o["name"], o["price"], o["dev_pct"], _fmt_usd(o["circ_usd"])))
    lines += [
        "• Rules: 🟢 within 0.5% of $1.00 · 🟡 0.5%–1.5% off, or price missing · 🔴 more than 1.5% off",
        "• Checked: %s" % info["checked_at"],
        "",
        NFA,
    ]
    return "\n".join(lines)
