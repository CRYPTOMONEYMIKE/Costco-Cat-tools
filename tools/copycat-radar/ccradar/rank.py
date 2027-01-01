"""Port of src/lib/rank.ts."""
import functools
import math
import re
import time

from .aggregate import looks_like_clone
from .official import OFFICIAL_CCAT_MINT, is_canonical_mint, normalize_ticker


def _now_ms():
    return time.time() * 1000.0


def _rug(token):
    r = token.get("rug")
    return r if isinstance(r, dict) else None


def originality_score(token, now):
    rug = _rug(token)
    volume = math.log10(token["volume24h"] + 1)
    liquidity = math.log10(token["liquidityUsd"] + 1)
    pc = token.get("pairCreatedAt")
    age_days = max(0, (now - pc) / 86_400_000) if pc else 0
    age = min(age_days, 1500) / 120
    social = 1.6 if token.get("hasSocials") else 0
    website = 0.7 if token.get("hasWebsite") else 0
    verified = 4.5 if (rug is not None and rug.get("jupVerified")) else 0
    canonical = 7 if is_canonical_mint(token["mint"]) else 0
    official = 8 if token["mint"] == OFFICIAL_CCAT_MINT else 0
    sn = rug.get("scoreNormalised") if rug is not None else None
    risk = sn / 22 if sn is not None else 0
    mismatch = 5 if token["liquidityUsd"] >= 100_000 and token["volume24h"] < 50 else 0
    tiny = 1.5 if token["liquidityUsd"] > 0 and token["liquidityUsd"] < 2_000 else 0
    return volume * 3.4 + liquidity * 1.05 + age + social + website + verified + canonical + official - risk - mismatch - tiny


def _cmp_num(x):
    return 0 if isinstance(x, float) and math.isnan(x) else x


def _scored_cmp(a, b):
    for key in ("score", "volume24h", "liquidityUsd"):
        d = _cmp_num(b[key]) - _cmp_num(a[key])
        if isinstance(d, float) and math.isnan(d):
            d = 0
        if d:
            return -1 if d < 0 else 1
    return 0


def collect_warnings(token):
    warnings = []
    rug = _rug(token)
    verified = bool(rug is not None and rug.get("jupVerified")) or is_canonical_mint(token["mint"])
    if not token.get("hasSocials") and not verified:
        warnings.append("Missing socials")
    if token["liquidityUsd"] > 0 and token["liquidityUsd"] < 5_000:
        warnings.append("Tiny liquidity pool")
    if token["liquidityUsd"] >= 100_000 and token["volume24h"] < 50:
        warnings.append("Big pool, almost no trading")
    if rug is not None and rug.get("copycatFlag"):
        warnings.append("RugCheck copycat flag")
    if rug is not None and rug.get("insiderFlag"):
        warnings.append("Insider / holder concentration flag")
    if rug is not None and rug.get("dangerFlag"):
        warnings.append("RugCheck danger flag")
    if not verified and rug is not None and rug.get("freezeAuthorityActive"):
        warnings.append("Freeze authority still on")
    if not verified and rug is not None and rug.get("mintAuthorityActive"):
        warnings.append("Mint authority still on")
    if rug is not None and rug.get("mutableMetadata"):
        warnings.append("Mutable metadata")
    if rug is not None and any(
            re.search("honeypot", r.get("name") or "", re.I | re.ASCII) or re.search("honeypot", r.get("description") or "", re.I | re.ASCII)
            for r in (rug.get("risks") or [])):
        warnings.append("Honeypot-style warning")
    return warnings


def clone_danger(token, now_ms=None):
    rug = _rug(token)
    sn = rug.get("scoreNormalised") if rug is not None else None
    risk = sn if sn is not None else 0
    tiny = 20 if token["liquidityUsd"] < 5_000 else 0
    now = _now_ms() if now_ms is None else now_ms
    pc = token.get("pairCreatedAt")
    young = 10 if pc and now - pc < 14 * 86_400_000 else 0
    flags = len(token["warnings"]) * 3
    return risk + tiny + young + flags


def rank_tokens(tokens, query_ticker, now, preferred_mint=None, clock_ms=None):
    scored = []
    for token in tokens:
        t = dict(token)
        t["score"] = originality_score(token, now)
        t["role"] = "related"
        t["warnings"] = collect_warnings(token)
        scored.append(t)
    scored = sorted(scored, key=functools.cmp_to_key(_scored_cmp))
    if not scored:
        return []
    original = scored[0]
    if preferred_mint:
        preferred = next((t for t in scored if t["mint"] == preferred_mint), None)
        if preferred is not None:
            original = preferred
    qt = normalize_ticker(query_ticker or original["symbol"])
    mapped = []
    for token in scored:
        t = dict(token)
        if token["mint"] == original["mint"]:
            t["role"] = "original"
        elif looks_like_clone(token, original, qt):
            t["role"] = "clone"
        mapped.append(t)
    rank = {"original": 0, "clone": 1, "related": 2}

    def cmp(a, b):
        if rank[a["role"]] != rank[b["role"]]:
            return rank[a["role"]] - rank[b["role"]]
        if a["role"] == "clone":
            d = clone_danger(b, clock_ms) - clone_danger(a, clock_ms)
            if d:
                return -1 if d < 0 else 1
            d = a["liquidityUsd"] - b["liquidityUsd"]
            if isinstance(d, float) and math.isnan(d):
                return 0
            return 0 if d == 0 else (-1 if d < 0 else 1)
        return _scored_cmp(a, b)

    return sorted(mapped, key=functools.cmp_to_key(cmp))


def pick_original(tokens):
    for t in tokens:
        if t["role"] == "original":
            return t
    return tokens[0] if tokens else None


def pick_clones(tokens):
    return [t for t in tokens if t["role"] == "clone"]
