"""Faithful port of the Copy-Trader Wallet Audit web app src/lib/format.ts."""
import datetime as _dt
import math
from decimal import Decimal

from .jsutil import to_fixed


def _locale(abs_value, digits):
    if abs_value >= 1e21:  # toLocaleString prints full digits, unlike toFixed
        s = format(Decimal(abs_value), ".%df" % digits)
    else:
        s = to_fixed(abs_value, digits)
    if "." in s:
        whole, frac = s.split(".", 1)
        frac = "." + frac
    else:
        whole, frac = s, ""
    neg = whole.startswith("-")
    if neg:
        whole = whole[1:]
    groups = []
    while len(whole) > 3:
        groups.insert(0, whole[-3:])
        whole = whole[:-3]
    groups.insert(0, whole)
    return ("-" if neg else "") + ",".join(groups) + frac


def format_usd(value, digits=0):
    sign = "-" if value < 0 else ""
    return sign + "$" + _locale(abs(value), digits)


def format_usd_signed(value, digits=0):
    if value > 0:
        return "+" + format_usd(value, digits)
    return format_usd(value, digits)


def format_pct(value, digits=1):
    pct = value * 100
    sign = "+" if pct > 0 else ""
    return sign + to_fixed(pct, digits) + "%"


def format_win_rate(rate):
    return to_fixed(rate * 100, 0) + "%"


def format_hold(seconds):
    if seconds < 1:
        return "%dms" % int(math.floor(seconds * 1000 + 0.5))
    if seconds < 60:
        return to_fixed(seconds, 1) + "s"
    if seconds < 3600:
        return to_fixed(seconds / 60, 1) + "m"
    if seconds < 86400:
        return to_fixed(seconds / 3600, 1) + "h"
    return to_fixed(seconds / 86400, 1) + "d"


def short_address(address):
    n = len(address.encode("utf-16-le")) // 2
    if n <= 12:
        return address
    return address[:4] + "\u2026" + address[-4:]


def utc_stamp(ms):
    d = _dt.datetime.fromtimestamp(ms / 1000.0, _dt.timezone.utc)
    return "%04d-%02d-%02d %02d:%02d UTC" % (d.year, d.month, d.day, d.hour, d.minute)


def median(values):
    if len(values) == 0:
        return 0
    s = sorted(values)
    mid = len(s) // 2
    if len(s) % 2 == 1:
        return s[mid]
    return (s[mid - 1] + s[mid]) / 2
