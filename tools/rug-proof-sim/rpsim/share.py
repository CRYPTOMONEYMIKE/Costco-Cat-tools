"""Share text, completion date and certificate data ported from the web app src/lib/share.ts and certificate.ts."""
import datetime
import math

from .sanitize import sanitize_handle
from .scoring import js_is_finite, js_num_str, rank_for_score

_MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
           "November", "December"]


def format_share_text(handle, score, total=None, rank=None):
    total = 10 if total is None else total
    handle = sanitize_handle(handle)
    score = max(0, min(total, math.floor(score))) if js_is_finite(score) else 0
    rank = rank if rank is not None else rank_for_score(score, total)
    return "\n".join([
        "Costco Cat Certified Rug-Proof",
        "Scout: " + handle,
        "Score: %s/%s" % (js_num_str(score), js_num_str(total)),
        "Rank: " + str(rank),
        "EDUCATIONAL SIMULATION",
        "NFA \u00b7 Research aid only",
        "costcocat.com",
    ])


def format_completion_date(dt):
    """Intl en-US long date in UTC, e.g. "December 25, 2026"."""
    if dt.tzinfo is not None:
        dt = dt.astimezone(datetime.timezone.utc)
    return "%s %d, %d" % (_MONTHS[dt.month - 1], dt.day, dt.year)


def normalize_certificate_data(data):
    score = data["score"]
    total = data["total"]
    score = max(0, min(total, math.floor(score))) if js_is_finite(score) else 0
    return {
        "handle": sanitize_handle(data["handle"]),
        "score": score,
        "total": total,
        "rank": data["rank"] if data.get("rank") else rank_for_score(score, total),
        "completedOn": data["completedOn"],
    }
