"""Text helpers ported from the Tokenomics Lab web app src/lib/exportCard.ts (PNG drawing is browser-only)."""
import math
import re

from .jsnum import JS_WS

REVOKE_DELAY_MS = 6000
_SPLIT_RE = re.compile("[" + JS_WS + "]+")


def _trim(s):
    return s.strip(JS_WS)


def _trim_end(s):
    return s.rstrip(JS_WS)


def _ellipsize(text, max_width, measure):
    if measure(text) <= max_width:
        return text
    trimmed = text
    while len(trimmed) > 0 and measure(trimmed + "\u2026") > max_width:
        trimmed = _trim_end(trimmed[:-1])
    return trimmed + "\u2026" if trimmed else "\u2026"


def wrap_lines(text, max_width, measure, max_lines=3):  # noqa: F811 - keeps the loop state local
    words = [w for w in _SPLIT_RE.split(_trim(text)) if w]
    if len(words) == 0 or max_lines <= 0:
        return []
    lines = []
    current = ""
    for i, word in enumerate(words):
        nxt = current + " " + word if current else word
        if not current or measure(nxt) <= max_width:
            current = nxt
            continue
        if len(lines) + 1 >= max_lines:
            lines.append(_ellipsize(" ".join([current] + words[i:]), max_width, measure))
            return lines
        lines.append(current)
        current = word
    if current:
        if len(lines) + 1 >= max_lines and measure(current) > max_width:
            lines.append(_ellipsize(current, max_width, measure))
        else:
            lines.append(current)
    return lines[: int(max_lines) if math.isfinite(max_lines) else None]
