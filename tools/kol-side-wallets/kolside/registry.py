"""Known caller/KOL wallet list (data/caller_wallets.json). Every entry has a recorded source."""
import json
import os

DEFAULT_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "caller_wallets.json")


def load_registry(path=None):
    with open(path or DEFAULT_PATH, encoding="utf-8") as f:
        return json.load(f)


def _norm_handle(h):
    return str(h or "").strip().lstrip("@").strip("/").lower()


def find_by_handle(reg, handle):
    h = _norm_handle(handle)
    if not h:
        return []
    hits = []
    for e in reg.get("wallets", []):
        names = [_norm_handle(x) for x in e.get("handles", [])] + [_norm_handle(x) for x in e.get("x_handles", [])]
        if h in names:
            hits.append(e)
    return hits


def find_by_wallet(reg, wallet):
    for e in reg.get("wallets", []):
        if e.get("wallet") == wallet:
            return e
    return None


def known_wallets(reg):
    return {e["wallet"]: e for e in reg.get("wallets", []) if e.get("wallet")}
