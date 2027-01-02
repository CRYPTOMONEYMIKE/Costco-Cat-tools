"""Defang / refang, ported from the Link X-Ray web app src/lib/defang.ts."""
import re

_SCHEME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")


def defang_url(raw):
    trimmed = raw.strip()
    if not trimmed:
        return ""
    out = trimmed
    out = re.sub(r"^https://", "hxxps://", out, flags=re.IGNORECASE)
    out = re.sub(r"^http://", "hxxp://", out, flags=re.IGNORECASE)
    out = re.sub(r"^hxxps://", "hxxps://", out, flags=re.IGNORECASE)
    out = re.sub(r"^hxxp://", "hxxp://", out, flags=re.IGNORECASE)
    if not re.match(r"^hxxps?://", out, re.IGNORECASE) and re.match(r"^[a-z0-9.-]+\.[a-z]{2,}", out, re.IGNORECASE):
        out = "hxxps://" + out
    return out.replace(".", "[.]")


def refang_url(raw):
    s = raw.strip().replace("[.]", ".")
    s = re.sub(r"^hxxps://", "https://", s, flags=re.IGNORECASE)
    s = re.sub(r"^hxxp://", "http://", s, flags=re.IGNORECASE)
    return s
