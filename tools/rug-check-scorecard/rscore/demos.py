"""Faithful port of the Rug-Check Scorecard web app src/lib/demos.ts (offline fictional demos)."""
import time

from .base58 import USDC_MINT
from .format import iso_from_ms, parse_iso_ms
from .scoring import score_snapshot

MID_RISK_DEMO_MINT = "G37fnRVJVovMxwrsZfpzP3q1Nejzxsgwyj4732eUuGvU"
HIGH_RISK_DEMO_MINT = "13AZipdBB4hu4kifDT4z9mQKVgU2kHSLKeTNZWN4HMmg"

DEMO_PRESETS = [
    {"id": "usdc", "label": "USDC (Safe / Grade A)", "hint": "Live lookup of the official USD Coin mint",
     "mint": USDC_MINT, "live": True},
    {"id": "mid", "label": "Mid-Risk Launch (Demo)", "hint": "Fictional $PAPER launch with mixed warning signs",
     "mint": MID_RISK_DEMO_MINT, "live": False},
    {"id": "high", "label": "High-Risk Rug Trap (Demo)",
     "hint": "Fictional $FAKEPUMP trap so you can try the PNG export", "mint": HIGH_RISK_DEMO_MINT, "live": False},
]

DEMO_NOW = parse_iso_ms("2026-12-23T03:00:00.000Z")


def _wall_iso():
    return iso_from_ms(time.time() * 1000.0)


def is_demo_mint(mint):
    return mint == MID_RISK_DEMO_MINT or mint == HIGH_RISK_DEMO_MINT


def mid_risk_snapshot(fetched_at=None):
    return {
        "mint": MID_RISK_DEMO_MINT,
        "name": "Paper Launch",
        "symbol": "PAPER",
        "source": "demo",
        "notes": ["Fictional demo data. This is not a live token scan."],
        "mintAuthority": None,
        "freezeAuthority": None,
        "authoritiesKnown": True,
        "topHolders": [
            {"pct": 9.4, "insider": False, "isLp": False},
            {"pct": 7.1, "insider": False, "isLp": False},
            {"pct": 5.8, "insider": True, "isLp": False},
            {"pct": 4.2, "insider": False, "isLp": False},
            {"pct": 3.6, "insider": False, "isLp": False},
            {"pct": 2.9, "insider": False, "isLp": False},
            {"pct": 2.4, "insider": False, "isLp": False},
            {"pct": 2.1, "insider": False, "isLp": False},
            {"pct": 1.8, "insider": False, "isLp": False},
            {"pct": 1.5, "insider": False, "isLp": False},
        ],
        "holdersKnown": True,
        "graphInsidersDetected": 6,
        "liquidityUsd": 42_000,
        "lpLockedPct": 55,
        "marketCapUsd": 310_000,
        "pairCreatedAt": DEMO_NOW - 3 * 24 * 3_600_000,
        "volumeH24": 86_000,
        "buysH24": 420,
        "sellsH24": 390,
        "risks": [
            {"name": "Mutable metadata", "level": "warn",
             "description": "Token metadata can be changed by the owner"},
        ],
        "risksKnown": True,
        "rugged": False,
        "jupVerified": False,
        "jupStrict": False,
        "creator": "DemoCreator111111111111111111111111111",
        "creatorBalancePct": 2.4,
        "mutableMetadata": True,
        "rugcheckScoreNormalised": 28,
        "fetchedAt": fetched_at if fetched_at is not None else _wall_iso(),
        "demoLabel": "Mid-Risk Launch (Demo)",
    }


def high_risk_snapshot(fetched_at=None):
    return {
        "mint": HIGH_RISK_DEMO_MINT,
        "name": "Fake Pump",
        "symbol": "FAKEPUMP",
        "source": "demo",
        "notes": ["Fictional demo data. $FAKEPUMP is not a real token and is not a live scan."],
        "mintAuthority": "DemoMintAuthority1111111111111111111111",
        "freezeAuthority": "DemoFreezeAuthority11111111111111111111",
        "authoritiesKnown": True,
        "topHolders": [
            {"pct": 22, "insider": True, "isLp": False},
            {"pct": 16, "insider": True, "isLp": False},
            {"pct": 12, "insider": False, "isLp": False},
            {"pct": 9, "insider": False, "isLp": False},
            {"pct": 7, "insider": False, "isLp": False},
            {"pct": 5, "insider": False, "isLp": False},
            {"pct": 4, "insider": False, "isLp": False},
            {"pct": 3, "insider": False, "isLp": False},
            {"pct": 2.4, "insider": False, "isLp": False},
            {"pct": 1.8, "insider": False, "isLp": False},
        ],
        "holdersKnown": True,
        "graphInsidersDetected": 84,
        "liquidityUsd": 3_200,
        "lpLockedPct": 0,
        "marketCapUsd": 480_000,
        "pairCreatedAt": DEMO_NOW - 40 * 60_000,
        "volumeH24": 19_000,
        "buysH24": 80,
        "sellsH24": 210,
        "risks": [
            {"name": "Mint authority enabled", "level": "danger", "description": "Creator can mint more tokens"},
            {"name": "Freeze authority enabled", "level": "danger",
             "description": "Creator can freeze token accounts"},
            {"name": "Low liquidity", "level": "danger", "description": "Low amount of liquidity in the token pool",
             "value": "$3200"},
            {"name": "High holder concentration", "level": "warn",
             "description": "Top holders own a large share of supply"},
        ],
        "risksKnown": True,
        "rugged": False,
        "jupVerified": False,
        "jupStrict": False,
        "creator": "DemoRugCreator111111111111111111111111",
        "creatorBalancePct": 18,
        "mutableMetadata": True,
        "rugcheckScoreNormalised": 91,
        "fetchedAt": fetched_at if fetched_at is not None else _wall_iso(),
        "demoLabel": "High-Risk Rug Trap (Fictional Demo \u2014 $FAKEPUMP)",
    }


def demo_scorecard(demo_id, now=None):
    snapshot = mid_risk_snapshot() if demo_id == "mid" else high_risk_snapshot()
    return score_snapshot(snapshot, now if now is not None else time.time() * 1000.0)


def demo_scorecard_for_mint(mint, now=None):
    if mint == MID_RISK_DEMO_MINT:
        return demo_scorecard("mid", now)
    if mint == HIGH_RISK_DEMO_MINT:
        return demo_scorecard("high", now)
    return None
