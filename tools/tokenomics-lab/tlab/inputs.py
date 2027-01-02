"""Telegram command parsing for Tokenomics Lab.

Turns the text after /tokenomics into a preset plus inputs, using the web app's own parseNumber for each value
(plus k/m/b/t suffixes, a Telegram convenience). Never raises on user text."""
import re

from . import secret_guard
from .format import parse_number
from .math import draft_inputs, price_from_market_cap
from .presets import CUSTOM_DEFAULTS, PRESETS, get_preset

FIELDS = ["circulatingSupply", "totalSupply", "price", "poolLiquidityUsd", "top10HolderPct", "monthlyUnlockPct",
          "nextCliffPct", "positionUsd"]

KEY_ALIASES = {
    "circ": "circulatingSupply", "circulating": "circulatingSupply", "circulatingsupply": "circulatingSupply",
    "cir": "circulatingSupply", "c": "circulatingSupply",
    "total": "totalSupply", "totalsupply": "totalSupply", "supply": "totalSupply", "t": "totalSupply",
    "price": "price", "p": "price",
    "mcap": "marketCap", "marketcap": "marketCap", "mc": "marketCap", "market": "marketCap",
    "lp": "poolLiquidityUsd", "pool": "poolLiquidityUsd", "liquidity": "poolLiquidityUsd",
    "poolliquidity": "poolLiquidityUsd", "liq": "poolLiquidityUsd",
    "top10": "top10HolderPct", "top": "top10HolderPct", "holders": "top10HolderPct", "top10holders": "top10HolderPct",
    "unlock": "monthlyUnlockPct", "monthly": "monthlyUnlockPct", "monthlyunlock": "monthlyUnlockPct",
    "cliff": "nextCliffPct", "nextcliff": "nextCliffPct",
    "sell": "positionUsd", "pos": "positionUsd", "position": "positionUsd", "size": "positionUsd",
    "yousell": "positionUsd",
}

PRESET_ALIASES = {
    "healthy": "healthy-fair-launch", "fair": "healthy-fair-launch", "fairlaunch": "healthy-fair-launch",
    "healthy-fair-launch": "healthy-fair-launch", "health": "healthy-fair-launch", "good": "healthy-fair-launch",
    "lowfloat": "low-float-unlock", "low": "low-float-unlock", "vc": "low-float-unlock",
    "unlock": "low-float-unlock", "unlocks": "low-float-unlock", "low-float-unlock": "low-float-unlock",
    "fdv": "low-float-unlock", "highfdv": "low-float-unlock",
    "thin": "thin-lp-microcap", "thinlp": "thin-lp-microcap", "microcap": "thin-lp-microcap",
    "micro": "thin-lp-microcap", "thin-lp-microcap": "thin-lp-microcap",
    "insider": "bundled-insider", "insiders": "bundled-insider", "bundled": "bundled-insider",
    "bundle": "bundled-insider", "bundled-insider": "bundled-insider",
    "custom": "custom",
}

_SUFFIX = {"k": 1e3, "m": 1e6, "b": 1e9, "t": 1e12}
_NUM_RE = re.compile(r"^([^a-zA-Z]*?)([kmbtKMBT])?$")
_ADDR_RE = re.compile(r"^(?:0x[0-9a-fA-F]{40}|[1-9A-HJ-NP-Za-km-z]{32,44})$")


def parse_value(raw):
    """Web parseNumber, plus a k/m/b/t suffix (Telegram convenience). Returns None if not a number."""
    s = str(raw).strip()
    m = _NUM_RE.match(s)
    if not m:
        return None
    body, suf = m.group(1), m.group(2)
    cleaned = re.sub(r"[$,%\s,]", "", body)
    if cleaned in ("", "-", ".", "+") or not re.search(r"\d", cleaned):
        return None
    v = parse_number(body)
    if v == 0 and not re.fullmatch(r"[+-]?[0.]*", cleaned):
        return None
    if suf:
        v = v * _SUFFIX[suf.lower()]
    return v


def _split(rest):
    s = rest.replace("\u00a0", " ").replace(";", " ")
    s = re.sub(r",(?!\d{3}(?!\d))", " ", s)  # keep thousands separators
    s = re.sub(r"\s*=\s*", "=", s)
    return [t for t in s.split() if t]


def parse_input(rest):
    """Return dict: kind in secret|usage|demos|run|error, plus details."""
    rest = (rest or "").strip()
    if not rest:
        return {"kind": "usage"}
    if secret_guard.is_secret(rest):
        return {"kind": "secret"}
    toks = _split(rest)
    low = [t.lower() for t in toks]
    if low[0] in ("demo", "demos", "presets", "examples", "example") and len(toks) == 1:
        return {"kind": "demos"}
    if low[0] in ("help", "?"):
        return {"kind": "usage"}
    preset_id = None
    idx = 0
    if low[0] in ("demo", "preset", "example"):
        idx = 1
        if idx >= len(toks):
            return {"kind": "demos"}
        if low[idx] in PRESET_ALIASES:
            preset_id = PRESET_ALIASES[low[idx]]
            idx += 1
        else:
            return {"kind": "error", "reason": "unknown-demo", "token": toks[idx]}
    elif low[0] in PRESET_ALIASES:
        preset_id = PRESET_ALIASES[low[0]]
        idx = 1
    args = toks[idx:]
    overrides = {}
    positional = []
    for t in args:
        if _ADDR_RE.match(t) or t.lower().startswith(("http://", "https://", "www.")) or t.startswith("$"):
            return {"kind": "error", "reason": "address", "token": t}
        if "=" in t or ":" in t:
            key, _, val = t.replace(":", "=", 1).partition("=")
            k = KEY_ALIASES.get(key.lower().replace("-", "").replace("_", ""))
            if k is None:
                return {"kind": "error", "reason": "unknown-field", "token": t}
            v = parse_value(val)
            if v is None:
                return {"kind": "error", "reason": "bad-number", "token": t}
            overrides[k] = v
        else:
            v = parse_value(t)
            if v is None:
                if _ADDR_RE.match(t) or t.lower().startswith(("http://", "https://")) or t.startswith("$"):
                    return {"kind": "error", "reason": "address", "token": t}
                return {"kind": "error", "reason": "unknown-word", "token": t}
            positional.append(v)
    if positional:
        if overrides:
            return {"kind": "error", "reason": "mixed"}
        if len(positional) != 8:
            return {"kind": "error", "reason": "count", "count": len(positional)}
        overrides = dict(zip(FIELDS, positional, strict=True))
    if preset_id is None and not overrides:
        return {"kind": "error", "reason": "unknown-word", "token": toks[0]}
    base_id = preset_id or "custom"
    inputs = dict(get_preset(base_id)["inputs"]) if preset_id else dict(CUSTOM_DEFAULTS)
    mcap = overrides.pop("marketCap", None)
    inputs.update(overrides)
    drafted = draft_inputs(inputs)
    note_mcap = None
    if mcap is not None:
        if drafted["circulatingSupply"] > 0:
            drafted["price"] = price_from_market_cap(drafted["circulatingSupply"], max(0, mcap))
            note_mcap = mcap
        else:
            return {"kind": "error", "reason": "mcap-no-circ"}
    if preset_id is None or overrides or mcap is not None:
        shown_id = "custom" if (preset_id in (None, "custom") or overrides or mcap is not None) else preset_id
    else:
        shown_id = preset_id
    if preset_id is not None and not overrides and mcap is None:
        shown_id = preset_id
    return {"kind": "run", "presetId": shown_id, "baseId": base_id, "inputs": drafted,
            "entered": dict(drafted), "mcap": note_mcap, "customized": bool(overrides or mcap is not None)}


def preset_by_id(pid):
    for p in PRESETS:
        if p["id"] == pid:
            return p
    return PRESETS[-1]
