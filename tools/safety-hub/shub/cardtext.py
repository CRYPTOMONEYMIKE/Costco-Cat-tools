"""Port of src/lib/cardtext.ts (Safety Hub web app share card text layout)."""
import re

from .jsutil import JS_S, js_len, js_slice

_SPLIT = re.compile(JS_S + "+")


def ellipsize(text, max_chars):
    if js_len(text) <= max_chars:
        return text
    if max_chars <= 3:
        return "." * max(0, max_chars)
    return js_slice(text, 0, max_chars - 3) + "..."


def _chunk_long(word, max_chars):
    chunks = []
    n = js_len(word)
    i = 0
    while i < n:
        chunks.append(js_slice(word, i, i + max_chars))
        i += max_chars
    return chunks


def wrap_card_lines(text, max_chars, max_lines):
    words = [w for w in _SPLIT.split(text) if w]
    lines = []
    current = ""
    for word in words:
        pieces = _chunk_long(word, max_chars) if js_len(word) > max_chars else [word]
        for piece in pieces:
            nxt = current + " " + piece if current else piece
            if js_len(nxt) <= max_chars:
                current = nxt
            else:
                if current:
                    lines.append(current)
                current = piece
            if len(lines) >= max_lines:
                last = lines[max_lines - 1] if max_lines - 1 < len(lines) and max_lines >= 1 else ""
                del lines[max_lines:]
                lines[max_lines - 1] = last if last.endswith("...") else ellipsize(last + "...", max_chars)
                return lines
    if current:
        lines.append(current)
    if len(lines) > max_lines:
        kept = lines[:max_lines]
        last = kept[max_lines - 1] if max_lines >= 1 else ""
        kept[max_lines - 1] = last if last.endswith("...") else ellipsize(last + "...", max_chars)
        return kept
    return lines
