"""Demo presets, port of portfolio-scan v3 web src/lib/presets.ts (data copied verbatim from the TS source)."""
import json
import os

from .constants import TOKEN_2022_PROGRAM_ID, TOKEN_PROGRAM_ID
from .risk import classify_holding
from .score import assemble_scan_result

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_PATH = os.path.join(HERE, "presets_data.json")


def _load():
    if not os.path.exists(DATA_PATH):
        raise RuntimeError("presets_data.json missing")
    with open(DATA_PATH, encoding="utf-8") as f:
        return json.load(f)


DEMO_PRESETS = _load()


def _market_from_seed(token):
    return {"mint": token["mint"], "priceUsd": token["priceUsd"], "liquidityUsd": token["liquidityUsd"],
            "pairAddress": None, "dexId": "simulated", "symbol": token["symbol"], "name": token["name"],
            "url": None}


def _rug_from_seed(token):
    top = token["topHolderPct"]
    return {
        "mint": token["mint"],
        "available": True,
        "tokenProgram": TOKEN_2022_PROGRAM_ID if token["program"] == "token2022" else TOKEN_PROGRAM_ID,
        "mintAuthority": token["mintAuthority"],
        "freezeAuthority": token["freezeAuthority"],
        "lpLockedPct": token["lpLockedPct"],
        "scoreNormalised": 90 if token["rugged"] else (70 if (token["mintAuthority"] or token["freezeAuthority"]) else 8),
        "rugged": token["rugged"],
        "risks": [dict(r, value="") for r in token["extraRisks"]] if token.get("extraRisks") is not None else [],
        "topHolderPct": top,
        "top10Pct": min(100, top + 12) if top is not None else None,
        "transferFeeBps": token["transferFeeBps"],
        "permanentDelegate": token["permanentDelegate"],
        "transferHook": token["transferHook"],
        "totalMarketLiquidity": token["liquidityUsd"],
    }


def score_demo_token(token):
    c = classify_holding(token, _market_from_seed(token), _rug_from_seed(token))
    return {
        "mint": token["mint"], "symbol": token["symbol"], "name": token["name"], "amount": token["amount"],
        "decimals": token["decimals"], "program": token["program"], "simulated": True,
        "priceUsd": token["priceUsd"], "valueUsd": token["amount"] * token["priceUsd"],
        "liquidityUsd": c["liquidityUsd"], "lpLockedPct": token["lpLockedPct"], "bucket": c["bucket"],
        "flags": c["flags"], "reasons": c["reasons"], "pairUrl": None, "rugcheckAvailable": True,
    }


def get_preset(preset_id):
    for p in DEMO_PRESETS:
        if p["id"] == preset_id:
            return p
    return None


def scan_demo_preset(preset_id, scanned_at=None):
    preset = get_preset(preset_id)
    if not preset:
        raise ValueError("Unknown demo preset: %s" % preset_id)
    tokens = [score_demo_token(t) for t in preset["tokens"]]
    return assemble_scan_result(
        "demo", None, preset["id"], preset["name"], tokens,
        {"accountsSeen": len(tokens), "scanned": len(tokens), "skippedDust": 0, "skippedOverflow": 0},
        ["Demo portfolio uses simulated holdings and risk flags so you can explore without a wallet."],
        scanned_at)
