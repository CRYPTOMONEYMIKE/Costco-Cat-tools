"""Cielo List Mover (/importlist) parser (Dec 29 2026).

Cielo (wallet tracker) shuts down tracking on Dec 31 2026; CSV export of tracked wallets opened Dec 28 and stays until
Jan 20 2027. This reads an exported wallet list (CSV or pasted lines) and returns the PUBLIC Solana wallets with their
labels. EVM wallets are counted and skipped (Watch Bot is Solana only). Any line or cell that looks like a seed phrase or
private key makes the whole list refused: nothing is imported and nothing is kept.
"""
import csv
import io
import os
import re
import sys

SD_DIR = os.environ.get("SAME_DEV_DIR") or "/workspace/tools/same-dev"
if SD_DIR not in sys.path:
    sys.path.insert(0, SD_DIR)
from samedev import secret_guard  # noqa: E402
from samedev.addresses import is_solana_address  # noqa: E402

MAX_BYTES = 200_000
MAX_LINES = 3000
SOL_RE = re.compile(r"(?<![1-9A-HJ-NP-Za-km-z])[1-9A-HJ-NP-Za-km-z]{32,44}(?![1-9A-HJ-NP-Za-km-z])")
EVM_RE = re.compile(r"(?<![0-9a-fA-Fx])0x[0-9a-fA-F]{40}(?![0-9a-fA-F])")
KEYWORD_RE = re.compile(r"(?i)\b(private[\s_-]*key|secret[\s_-]*key|seed[\s_-]*phrase|mnemonic|recovery[\s_-]*phrase)\b")
_BYTE_LIST_RE = re.compile(r"\[\s*(?:\"?\d{1,3}\"?(?:\s*,\s*|\s+)){30,}\"?\d{1,3}\"?\s*\]")
NUMBERING_RE = re.compile(r"^\s*(?:\d{1,2}\s*[.):\-]?\s*)")
ALPHA_RE = re.compile(r"[A-Za-z]+")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}(?:[T ][\d:.]+(?:Z|[+-]\d{2}:?\d{2})?)?$")
URL_RE = re.compile(r"(?i)(?:https?://|www\.|\w\.\w{2,}/)")
ADDR_HEADER_RE = re.compile(r"(?i)^(?:wallet(?:[\s_-]*address)?|address|account|public[\s_-]*key|pubkey)$")
NOT_LABEL = re.compile(r"(?i)^(solana|sol|ethereum|eth|base|bsc|evm|chain|network|address|wallet|label|name|true|false|yes|no|\d[\d.,:/ -]*)$")


def _secret(text):
    try:
        return bool(secret_guard.is_secret(text))
    except Exception:  # noqa: BLE001 - fail closed
        return len(text.split()) >= 12 or len(text) >= 80


def parse_list(text):
    """Returns {"secret": bool, "wallets": [(addr, label)], "evm": n, "dupes": n, "lines": n, "too_big": bool}."""
    out = {"secret": False, "wallets": [], "evm": 0, "dupes": 0, "lines": 0, "too_big": False}  # nosec B105 - flags, not a password
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    if len(text.encode("utf-8", "ignore")) > MAX_BYTES:
        out["too_big"] = True
        return out
    if KEYWORD_RE.search(text[:5000]) and re.search(r"[1-9A-HJ-NP-Za-km-z]{60,}|\b[0-9a-fA-F]{64}\b", text):
        out["secret"] = True
        return out
    lines = [ln for ln in text.split("\n") if ln.strip()][:MAX_LINES]
    # review N1: a pretty-printed keypair JSON (one byte per line) is checked over the WHOLE file
    for bm in _BYTE_LIST_RE.finditer(text):   # pass-2 review P2-N4: check every bracketed number list
        nums = [int(x) for x in re.findall(r"\d{1,3}", bm.group(0))]
        if len(nums) >= 32 and all(n <= 255 for n in nums):
            out["secret"] = True
            return out
    if _secret(text) and re.search(r"[\[\]{}]", text) and len(re.findall(r"\b\d{1,3}\b", text)) >= 32:
        out["secret"] = True
        return out
    # review #2: a seed split over lines, numbered ("1. apple", "2) river") or 3-4 words per line: gather the words of
    # every line without an address, in order, and check them together
    # review N1: seed words are gathered from ALL lines/cells; addresses are removed first instead of skipping the line
    words = []
    for ln in lines:
        bare = EVM_RE.sub(" ", SOL_RE.sub(" ", ln))
        words += [w.lower() for w in ALPHA_RE.findall(NUMBERING_RE.sub("", bare))]
    # only real seed words count here: 12+ BIP39 words in a row (labels like "Whale A" are not seed words)
    run = best = 0
    for w in words:
        run = run + 1 if w in secret_guard.BIP39_WORDS else 0
        best = max(best, run)
    if best >= 12:
        out["secret"] = True
        return out
    out["lines"] = len(lines)
    seen = set()
    addr_col = None
    for ln in lines:
        if _secret(ln):
            out["secret"] = True
            out["wallets"] = []
            return out
        try:
            cells = next(csv.reader(io.StringIO(ln)))
        except (csv.Error, StopIteration):
            cells = [ln]
        if len(cells) == 1:
            cells = re.split(r"[\t;|]|\s{2,}", cells[0])
        if len(cells) == 1 and len(cells[0].split()) > 1:
            cells = cells[0].split(None, 1)
        for c in cells:
            if _secret(c.strip()):
                out["secret"] = True
                out["wallets"] = []
                return out
        out["evm"] += len(EVM_RE.findall(ln))
        if addr_col is None and not SOL_RE.search(ln):
            hdr = [i for i, c in enumerate(cells) if ADDR_HEADER_RE.match(c.strip())]
            if hdr:
                addr_col = hdr[0]   # header row: take the wallet from this column
                continue
        # review #5: ONE wallet per row (the address column if there is a header, else the first address), so a
        # token mint in another column is never added as a wallet
        addr = None
        if addr_col is not None and addr_col < len(cells):
            c0 = cells[addr_col].strip()
            if SOL_RE.fullmatch(c0) and is_solana_address(c0):
                addr = c0
        if addr is None and addr_col is None:   # review N2: with a header, never fall back to another column
            addrs = [a for a in SOL_RE.findall(ln) if is_solana_address(a)]
            addr = addrs[0] if addrs else None
        if not addr:
            continue
        # review #6: dates, times and links are never labels
        label_cells = [c.strip() for c in cells if c.strip() and not SOL_RE.fullmatch(c.strip()) and not EVM_RE.search(c)
                       and not NOT_LABEL.match(c.strip()) and not DATE_RE.match(c.strip()) and not URL_RE.search(c)]
        label = label_cells[0] if label_cells else ""
        if addr in seen:
            out["dupes"] += 1
            continue
        seen.add(addr)
        out["wallets"].append((addr, label))
    return out
