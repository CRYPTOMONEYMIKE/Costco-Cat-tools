#!/usr/bin/env python3
"""Split long Telegram replies by UTF-16 length so lists are not trimmed (medium tools review, finding 7)."""

LIMIT = 4000


def utf16_len(text):
    return len(str(text).encode("utf-16-le")) // 2


def split_reply(text, limit=LIMIT):
    text = str(text or "")
    if utf16_len(text) <= limit:
        return [text]
    parts = []
    current = []
    size = 0
    for line in text.split("\n"):
        extra = utf16_len(line) + (1 if current else 0)
        if current and size + extra > limit:
            parts.append("\n".join(current))
            current = []
            size = 0
        if not current and utf16_len(line) > limit:
            # v3 N8: an oversized line is chunked whether or not it followed another line
            chunk = ""
            for ch in line:
                if utf16_len(chunk + ch) > limit:
                    parts.append(chunk)
                    chunk = ch
                else:
                    chunk += ch
            current = [chunk] if chunk else []
            size = utf16_len(chunk)
        else:
            extra = utf16_len(line) + (1 if current else 0)
            current.append(line)
            size += extra
    if current:
        parts.append("\n".join(current))
    return parts or [""]
