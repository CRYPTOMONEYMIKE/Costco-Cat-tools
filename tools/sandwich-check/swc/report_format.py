"""Check-row formatting (port of approved sandwich-check web v2 src/lib/reportFormat.ts).

Keeps the v2 fix: no "slot ?" when slot is null.
"""
from .constants import UNCHECKED_MESSAGE


def format_check_row(check):
    if check.get("slot") is None:
        return check["message"]
    sig = check.get("victimSignature") or ""
    signature = sig[:4] + "\u2026" + sig[-4:] if len(sig) > 12 else sig
    prefix = signature + " \u00b7 " if sig else ""
    detail = UNCHECKED_MESSAGE if check["status"] == "unchecked" else check["message"]
    slot = check["slot"]
    if isinstance(slot, float) and slot.is_integer():
        slot = int(slot)
    return "%sslot %s \u00b7 %s" % (prefix, slot, detail)


def should_link_explorer(source):
    return source == "live"
