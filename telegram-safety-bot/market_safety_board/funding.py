"""/funding - Perp funding & crowd positioning from Hyperliquid's free public info API."""
import math
import re
from datetime import datetime

from .net import FetchError, request_json

HL_URL = "https://api.hyperliquid.xyz/info"
MAJORS = ["BTC", "ETH", "SOL"]
EXTREME_COUNT = 5
MIN_OI_USD_FOR_EXTREME = 250_000.0  # ignore tiny markets when ranking extremes

# Annualized funding thresholds (percent per year)
ELEVATED_ANNUAL_PCT = 25.0
EXTREME_ANNUAL_PCT = 100.0

DOT = {"green": "🟢", "yellow": "🟡", "red": "🔴"}
NFA = "Read-only public data from Hyperliquid. Not financial advice, always DYOR. 🐈"


def _now():
    return datetime.now().astimezone().strftime("%b %d, %Y %I:%M %p %Z")


def _f(x):
    if isinstance(x, bool) or x is None:
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def crowd_text(funding_hourly):
    if funding_hourly is None:
        return "unknown who is paying whom"
    if funding_hourly > 0:
        return "longs paying shorts"
    if funding_hourly < 0:
        return "shorts paying longs"
    return "nobody paying (funding is flat)"


def funding_level(annual_pct):
    if annual_pct is None:
        return "yellow"
    a = abs(annual_pct)
    if a >= EXTREME_ANNUAL_PCT:
        return "red"
    if a >= ELEVATED_ANNUAL_PCT:
        return "yellow"
    return "green"


def _row(u, c):
    name = str(u.get("name") or "?")
    f = _f(c.get("funding"))
    oi = _f(c.get("openInterest"))
    px = _f(c.get("markPx")) or _f(c.get("oraclePx"))
    hourly = f * 100.0 if f is not None else None
    annual = hourly * 24.0 * 365.0 if hourly is not None else None
    oi_usd = oi * px if (oi is not None and px is not None) else None
    return {
        "coin": name, "funding_hourly": f, "hourly_pct": hourly, "annual_pct": annual,
        "open_interest": oi, "mark_px": px, "open_interest_usd": oi_usd,
        "day_volume_usd": _f(c.get("dayNtlVlm")),
        "crowd": crowd_text(f), "level": funding_level(annual),
        "max_leverage": u.get("maxLeverage"),
    }


def fetch_funding(symbol=None, timeout=12.0, url=HL_URL):
    out = {"ok": False, "status": "yellow", "error": None, "error_kind": None, "majors": [],
           "extremes": [], "single": None, "symbol": symbol, "market_count": 0,
           "checked_at": _now(), "source": url}
    try:
        data = request_json(url, {"type": "metaAndAssetCtxs"}, timeout=timeout)
    except FetchError as e:
        out["error"], out["error_kind"] = e.message, e.kind
        return out
    if not (isinstance(data, list) and len(data) >= 2 and isinstance(data[0], dict) and isinstance(data[1], list)):
        out["error"], out["error_kind"] = "Hyperliquid sent back data in a shape we didn't expect.", "bad_shape"
        return out
    universe = data[0].get("universe")
    ctxs = data[1]
    if not isinstance(universe, list) or not universe:
        out["error"], out["error_kind"] = "Hyperliquid sent back an empty market list.", "bad_shape"
        return out
    rows = []
    for u, c in zip(universe, ctxs):
        if not isinstance(u, dict) or not isinstance(c, dict) or u.get("isDelisted"):
            continue
        rows.append(_row(u, c))
    readable = [r for r in rows if r["hourly_pct"] is not None]
    if not readable:
        out["error"], out["error_kind"] = "Hyperliquid didn't include readable funding rates.", "bad_shape"
        return out

    if symbol:
        want = str(symbol).strip().upper().lstrip("$")[:20]
        want = re.sub(r"[^A-Z0-9:._@/-]", "?", want) or "?"   # Phase 9B review fix: never echo arbitrary text
        hit = next((r for r in rows if r["coin"].upper() == want), None)
        if hit is None:
            out.update({"ok": False, "error_kind": "unknown_symbol",
                        "error": "We couldn't find a Hyperliquid perp market called %s." % want})
            return out
        out.update({"ok": True, "single": hit, "status": hit["level"], "market_count": len(rows)})
        return out

    majors = []
    for m in MAJORS:
        hit = next((r for r in rows if r["coin"] == m), None)
        majors.append(hit if hit else {"coin": m, "hourly_pct": None, "annual_pct": None, "open_interest_usd": None,
                                       "crowd": crowd_text(None), "level": "yellow", "missing": True})
    major_names = set(MAJORS)
    # Phase 9B review fix: a market whose open interest couldn't be read can't be confirmed as "big",
    # so it no longer sneaks into the biggest-funding list.
    pool = [r for r in readable if r["coin"] not in major_names and
            r["open_interest_usd"] is not None and r["open_interest_usd"] >= MIN_OI_USD_FOR_EXTREME]
    extremes = sorted(pool, key=lambda r: -abs(r["hourly_pct"]))[:EXTREME_COUNT]

    levels = [r["level"] for r in majors]
    if "red" in levels:
        status = "red"
    elif "yellow" in levels:
        status = "yellow"
    else:
        status = "green"
    out.update({"ok": True, "status": status, "majors": majors, "extremes": extremes, "market_count": len(rows)})
    return out


def _pct(v, digits=4):
    return "n/a" if v is None else ("%+." + str(digits) + "f%%") % v


def _usd(x):
    if x is None:
        return "n/a"
    for div, suf in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if abs(x) >= div:
            return "$%.2f%s" % (x / div, suf)
    return "$%.0f" % x


def _line(r):
    if r.get("missing") or r["hourly_pct"] is None:
        return "• 🟡 %s: funding unreadable right now" % r["coin"]
    return "• %s %s: %s/hr · %s/yr · OI %s · %s" % (
        DOT[r["level"]], r["coin"], _pct(r["hourly_pct"]), _pct(r["annual_pct"], 1),
        _usd(r["open_interest_usd"]), r["crowd"])


def _plain_major(r):
    if r.get("missing") or r["hourly_pct"] is None:
        return None
    side = "longs" if r["hourly_pct"] > 0 else "shorts"
    if r["hourly_pct"] == 0:
        return "%s is balanced" % r["coin"]
    return "%s %s are paying" % (r["coin"], side)


def format_funding(info=None, symbol=None, timeout=12.0):
    """Telegram-ready text for /funding [coin]."""
    if info is None:
        info = fetch_funding(symbol=symbol, timeout=timeout)
    if not info.get("ok"):
        if info.get("error_kind") == "unknown_symbol":
            head = "🤷 %s" % info["error"]
            tip = "Try /funding BTC, or just /funding for the big picture. 🔎"
        else:
            head = "😕 Oops, we couldn't check funding rates right now. %s" % (info.get("error") or "Please try again in a bit.")
            tip = "⏳ Give it a minute and try /funding again. Until then, treat this as unknown. 🙏"
        return "\n".join([
            "⚡ Funding Rate Check 📊",
            "🟡 Status: UNKNOWN (couldn't read the data)" if info.get("error_kind") != "unknown_symbol" else "🟡 Status: COIN NOT FOUND",
            "",
            head,
            tip,
            "",
            "── Technical details ──",
            "• Source: POST %s {\"type\": \"metaAndAssetCtxs\"}" % info.get("source", HL_URL),
            "• Problem: %s" % (info.get("error_kind") or "unknown"),
            "• Checked: %s" % info.get("checked_at", _now()),
            "",
            NFA,
        ])

    if info.get("single"):
        r = info["single"]
        lines = ["⚡ Funding Rate Check: %s 📊" % r["coin"],
                 "%s Funding level: %s" % (DOT[r["level"]], {"green": "NORMAL", "yellow": "ELEVATED / UNKNOWN", "red": "EXTREME"}[r["level"]]),
                 ""]
        if r["hourly_pct"] is None:
            lines.append("🤔 We found %s but couldn't read its funding rate, so this is unknown for now. 🙏" % r["coin"])
        elif r["hourly_pct"] > 0:
            lines.append("📈 Traders betting %s goes UP (longs) are paying the traders betting it goes DOWN (shorts). "
                         "That means the crowd is leaning long. 🐂" % r["coin"])
        elif r["hourly_pct"] < 0:
            lines.append("📉 Traders betting %s goes DOWN (shorts) are paying the traders betting it goes UP (longs). "
                         "That means the crowd is leaning short. 🐻" % r["coin"])
        else:
            lines.append("⚖️ Funding on %s is flat, so neither side is paying the other right now. 👌" % r["coin"])
        if r["level"] == "red":
            lines.append("🚨 This rate is extreme, which usually means one side of the trade is very crowded. 👀")
        lines += ["", "── Technical details (Hyperliquid perps) ──", _line(r),
                  "• Mark price: %s · 24h volume: %s · max leverage: %s" % (
                      "n/a" if r["mark_px"] is None else "$%s" % format(r["mark_px"], ",.6g"),
                      _usd(r["day_volume_usd"]), r.get("max_leverage") or "n/a")]
    else:
        label = {"green": "MAJORS CALM", "yellow": "ELEVATED / SOME DATA MISSING", "red": "EXTREME FUNDING ON A MAJOR"}[info["status"]]
        parts = [p for p in (_plain_major(r) for r in info["majors"]) if p]
        lines = ["⚡ Funding Rate Check 📊", "%s Status: %s" % (DOT[info["status"]], label), ""]
        if parts:
            lines.append("🧭 Quick read: " + ", ".join(parts) + ". 💡")
        lines.append("Funding is a small hourly payment between traders. When longs pay shorts, more people are betting up. "
                     "When shorts pay longs, more people are betting down. 🔄")
        hot = [r for r in info["extremes"] if r["level"] != "green"]
        if hot:
            h = hot[0]
            lines.append("🔥 Most lopsided right now: %s, where %s (%s a year). Crowded trades can snap back fast. 👀"
                         % (h["coin"], h["crowd"].replace(" paying ", " are paying "), _pct(h["annual_pct"], 1)))
        else:
            lines.append("😎 No wild funding on the bigger markets right now.")
        lines += ["", "── Technical details (Hyperliquid perps, %d markets) ──" % info["market_count"], "Majors:"]
        lines += [_line(r) for r in info["majors"]]
        if info["extremes"]:
            lines.append("Biggest funding rates (open interest ≥ %s):" % _usd(MIN_OI_USD_FOR_EXTREME))
            lines += [_line(r) for r in info["extremes"]]

    lines += [
        "• Annualized = hourly × 24 × 365. Positive = longs paying shorts; negative = shorts paying longs.",
        "• Levels: 🟢 under %d%%/yr · 🟡 %d%%–%d%%/yr or unreadable · 🔴 %d%%/yr or more" % (
            ELEVATED_ANNUAL_PCT, ELEVATED_ANNUAL_PCT, EXTREME_ANNUAL_PCT, EXTREME_ANNUAL_PCT),
        "• Checked: %s" % info["checked_at"],
        "",
        NFA,
    ]
    return "\n".join(lines)
