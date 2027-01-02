"""Formatting helpers (port of fee-trail web v2 src/lib/format.ts) plus label-safe text cleaning."""
import re
import unicodedata

from .constants import LAMPORTS_PER_SOL


def shorten_address(address, size=4):
    address = address or ""
    if len(address) <= size * 2 + 1:
        return address
    return "%s\u2026%s" % (address[:size], address[-size:])


def format_sol(lamports, digits=6):
    sol = lamports / LAMPORTS_PER_SOL
    if sol == 0:
        return "0 SOL"
    if sol < 0.000001:
        return "%.2e SOL" % sol
    text = ("%.*f" % (digits, sol)).rstrip("0").rstrip(".")
    return text + " SOL"


def format_usd(amount):
    if amount is None or not isinstance(amount, (int, float)) or amount != amount:
        return None
    if amount == 0:
        return "$0.00"
    if amount < 0.01:
        return "$%.4f" % amount
    return "$" + format(amount, ",.2f")


def bps_to_percent(bps):
    percent = bps / 100
    if float(percent).is_integer():
        return "%d%%" % int(percent)
    return ("%.2f" % percent).rstrip("0").rstrip(".") + "%"


def clean_text(value, limit=40):
    """Token names/symbols from APIs: strip control chars, @, links and markup; cap length."""
    if not isinstance(value, str):
        return None
    value = unicodedata.normalize("NFKC", value)
    value = "".join(ch for ch in value if ch.isprintable())
    value = value.replace("@", "").replace("<", "").replace(">", "")
    value = re.sub(r"(?i)https?://|www\.|t\.me/", "", value)
    value = " ".join(value.split())
    if len(value) > limit:
        value = value[:limit - 1] + "\u2026"
    return value or None
