#!/usr/bin/env python3
"""Shared seed-phrase check by BIP39 wordlist ratio (Dec 30 2026, fix check M1).

Used by the public tools whose old fallback called guided_base.is_secret (which does not exist) and then treated any
text of 12 or more words as a seed phrase. Same logic as scam_message_tg._bip39_ratio_secret.
The wordlist is loaded from the pscan package when importable, otherwise read straight from the bip39_english.py file,
so it does not depend on pscan.inputs or its data files. Never falls back to a plain word count."""
import os
import re
import sys

_WORDS = None
_TRIED = False


def _load_file(path):
    try:
        with open(path, encoding="utf-8") as f:
            src = f.read()
    except OSError:
        return None
    words = set(re.findall(r"'([a-z]+)'", src))
    return frozenset(words) if len(words) >= 2000 else None


def bip39_words():
    global _WORDS, _TRIED
    if _WORDS or _TRIED:
        return _WORDS
    _TRIED = True
    try:
        from pscan.bip39_english import BIP39_ENGLISH as wl
        if wl and len(wl) >= 2000:
            _WORDS = frozenset(wl)
            return _WORDS
    except Exception:  # noqa: BLE001
        pass
    base = os.environ.get("PORTFOLIO_SCAN_DIR") or "/workspace/tools/portfolio-scan"
    for path in (os.path.join(base, "pscan", "bip39_english.py"),
                 "/workspace/tools/same-dev/samedev/bip39_english.py",
                 os.path.join(os.path.dirname(os.path.abspath(__file__)), "bip39_english.py")):
        wl = _load_file(path)
        if wl:
            _WORDS = wl
            return _WORDS
    return None


def bip39_ratio_secret(text):
    """True for a seed phrase: 12+ words with >=90% BIP39 words, a run of 12+ BIP39 words, or a 12-word window
    with >=11 BIP39 words. Ordinary sentences score well under 0.7."""
    wl = bip39_words()
    if not wl:
        return False
    words = re.findall(r"[a-z]+", str(text or "").lower())
    if len(words) < 12:
        return False
    flags = [w in wl for w in words]
    if sum(flags) / len(flags) >= 0.9:
        return True
    run = 0
    for f in flags:
        run = run + 1 if f else 0
        if run >= 12:
            return True
    for k in range(0, len(flags) - 11):
        if sum(flags[k:k + 12]) >= 11:
            return True
    return False


def pasted_secret(rest, label="tool"):
    """dm_secret_guard._strict_secret plus the BIP39 ratio check."""
    s = str(rest or "").strip()
    if not s:
        return False
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("%s strict secret check failed: %s\n" % (label, type(e).__name__))
    return bip39_ratio_secret(s)
