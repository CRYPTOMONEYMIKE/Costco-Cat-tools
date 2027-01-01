"""Plain-text summary, port of portfolio-scan v3 web src/lib/summaryText.ts."""
import datetime
import re

from .constants import NFA_FOOTER
from .jsnum import format_pct, format_usd_portfolio

_ISO_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})(?:T(\d{2}):(\d{2})(?::(\d{2})(?:\.(\d+))?)?(Z|[+-]\d{2}:?\d{2})?)?$")


def parse_js_date(iso):
    """Parse the ISO forms the app produces (new Date().toISOString()) like JavaScript Date."""
    if not isinstance(iso, str):
        return None
    m = _ISO_RE.match(iso)
    if not m:
        try:
            from email.utils import parsedate_to_datetime
            return parsedate_to_datetime(iso).astimezone(datetime.timezone.utc)
        except Exception:
            return None
    y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
    hh, mi, ss = int(m.group(4) or 0), int(m.group(5) or 0), int(m.group(6) or 0)
    tz = m.group(8)
    try:
        dt = datetime.datetime(y, mo, d, hh, mi, ss)
    except ValueError:
        return None
    if m.group(4) is None:
        return dt  # date-only is UTC in JS too
    if tz is None:
        # date-time without zone is local time in JS; the bot runs in the user's zone.
        return dt.astimezone(datetime.timezone.utc).replace(tzinfo=None)
    if tz == "Z":
        return dt
    sign = 1 if tz[0] == "+" else -1
    tzs = tz[1:].replace(":", "")
    off = datetime.timedelta(hours=int(tzs[:2]), minutes=int(tzs[2:]))
    return dt - sign * off


def format_utc_stamp(iso):
    date = parse_js_date(iso)
    if date is None:
        return "Scanned unknown UTC"
    return "Scanned %04d-%02d-%02d %02d:%02d UTC" % (date.year, date.month, date.day, date.hour, date.minute)


def build_plain_text_summary(result):
    who = ("Demo: %s" % result["presetName"]) if result["source"] == "demo" else ("Wallet: %s" % result["wallet"])
    ex = result["exposure"]
    st = result["stats"]
    lines = [
        "Costco Cat Portfolio Rug-Exposure Scan",
        who,
        "Wallet Health Grade: %s" % result["grade"],
        "%s / 9 Lives Left" % _js_num_str(result["livesLeft"]),
        "Value at risk: %s" % format_pct(result["valueAtRiskPct"]),
        "Exposure: Safe %s \u00b7 Caution %s \u00b7 High-risk %s" % (format_pct(ex["safePct"]), format_pct(ex["cautionPct"]),
                                                                  format_pct(ex["highPct"])),
        "Portfolio value: %s" % format_usd_portfolio(ex["totalUsd"]),
        "Scanned %s tokens \u00b7 skipped %s as dust/spam" % (_js_num_str(st["scanned"]), _js_num_str(st["skippedDust"])),
        "",
        result["summary"],
        "",
        "What to check first:",
    ]
    lines += (["%s. %s \u2014 %s" % (_js_num_str(i["rank"]), i["title"], i["detail"]) for i in result["priorities"]]
              or ["No urgent flags in the scanned set."])
    lines += ["", "Top risk flags:"]
    lines += (["- %s" % f for f in result["topFlags"]] or ["- None"])
    lines += ["", format_utc_stamp(result["scannedAt"]), NFA_FOOTER]
    return "\n".join(lines)


def _js_num_str(v):
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)
