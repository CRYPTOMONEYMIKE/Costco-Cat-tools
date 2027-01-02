"""Telegram Secret Guard for Crypto First-Aid.

Starts from the ported web STOP guard (secrets.detect_secret) and adds the extra secret shapes the other Costco Cat
Telegram tools already refuse: base64 64-byte keypairs, JSON keypair objects, 32-byte hex seeds, nsec1 keys, and
seed phrases written with other separators. It only ever refuses MORE than the web guard, never less."""
import base64
import binascii
import json
import re

from .secrets import detect_secret

_B64_RE = re.compile(r"(?<![A-Za-z0-9+/=_\-])([A-Za-z0-9+/_\-]{86,90}={0,2})(?![A-Za-z0-9+/=_\-])")
_NSEC_RE = re.compile(r"(?i)\bnsec1[02-9ac-hj-np-z]{50,}")
_JSON_KEY_RE = re.compile(r"(?i)[\"']?(?:secret_?key|private_?key|priv_?key|seed)[\"']?\s*[:=]")
_BYTE_LIST_RE = re.compile(r"\[\s*(?:\d{1,3}\s*,\s*){30,}\d{1,3}\s*\]")


def _b64_keypair(text):
    for m in _B64_RE.finditer(text):
        cand = m.group(1).replace("-", "+").replace("_", "/")
        cand += "=" * (-len(cand) % 4)
        try:
            raw = base64.b64decode(cand, validate=True)
        except (binascii.Error, ValueError):
            continue
        if len(raw) == 64:
            return True
    return False


def _json_secret(text):
    s = text.strip()
    if "{" not in s and "[" not in s:
        return False
    if _BYTE_LIST_RE.search(s):
        nums = [int(x) for x in re.findall(r"\d{1,3}", _BYTE_LIST_RE.search(s).group(0))]
        if len(nums) >= 32 and all(n <= 255 for n in nums):
            return True
    if _JSON_KEY_RE.search(s):
        try:
            obj = json.loads(s[s.find("{"):s.rfind("}") + 1])
        except ValueError:
            return True
        if isinstance(obj, dict):
            return True
    return False


def detect(text):
    """Return a secret kind string, or None. Checks the strictest web field rules (address + notes, no chain)."""
    s = str(text or "")
    if not s.strip():
        return None
    for field in ("address", "notes", "url"):
        hit = detect_secret(s, field, None)
        if hit:
            return hit["kind"]
    # Seed phrases split by commas, semicolons or pipes.
    if re.search(r"[,;|]", s):
        hit = detect_secret(re.sub(r"[,;|]+", " ", s), "address", None)
        if hit:
            return hit["kind"]
    if _NSEC_RE.search(s):
        return "nsec"
    if _json_secret(s):
        return "keypair"
    if _b64_keypair(s):
        return "solana-secret"
    return None


def is_secret(text):
    return detect(text) is not None
