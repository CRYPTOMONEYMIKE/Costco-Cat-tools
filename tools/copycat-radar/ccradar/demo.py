"""Port of src/lib/demo.ts. Fictional serial-rugger demo."""
import datetime as _dt

from .classify import classify_query
from .group import group_by_creator
from .signals import build_verdict, collect_spoof_warnings, compute_gap

NOW = int(_dt.datetime(2026, 12, 23, tzinfo=_dt.timezone.utc).timestamp() * 1000)

DEMO_PRESETS = {
    "bonk": {"id": "bonk", "label": "Live Ticker Clone Scan (BONK)", "query": "BONK"},
    "serial": {"id": "serial", "label": "Serial-Rugger Chain (Fictional Demo \u2014 e.g. $FAKECAT / $FAKECAT2 sharing a creator address)", "query": "FAKECAT"},
    "usdc": {"id": "usdc", "label": "Clean Original Token (Live USDC)", "query": "USDC"},
}


def _rug(mint, creator, score, sn, risks, mint_auth, freeze_auth, copycat, insider):
    return {
        "mint": mint, "creator": creator, "score": score, "scoreNormalised": sn, "risks": risks,
        "mintAuthorityActive": mint_auth, "freezeAuthorityActive": freeze_auth, "mutableMetadata": True,
        "jupVerified": False, "name": None, "symbol": None, "totalMarketLiquidity": None,
        "copycatFlag": copycat, "insiderFlag": insider, "dangerFlag": True,
    }


def build_serial_rugger_demo(now=NOW):
    creator = "RugDemoCreator111111111111111111111111111"
    m1 = "FakeCatDemoMint111111111111111111111111111"
    m2 = "FakeCatDemoMint222222222222222222222222222"
    m3 = "FakeCatDemoMint333333333333333333333333333"
    r1 = _rug(m1, creator, 8200, 78, [
        {"name": "Freeze Authority still enabled", "level": "danger", "description": "Tokens can be frozen", "score": 4000},
        {"name": "Low Liquidity", "level": "danger", "description": "Tiny pool", "score": 2000}], True, True, False, True)
    r1["name"], r1["symbol"], r1["totalMarketLiquidity"] = "Fake Cat", "FAKECAT", 1800
    r2 = _rug(m2, creator, 9100, 84, [
        {"name": "Mint Authority still enabled", "level": "danger", "description": "Supply can grow", "score": 3500},
        {"name": "Low Liquidity", "level": "danger", "description": "Tiny pool", "score": 2000}], True, True, True, True)
    r2["name"], r2["symbol"], r2["totalMarketLiquidity"] = "Fake Cat 2", "FAKECAT2", 640
    r3 = _rug(m3, creator, 9600, 88, [
        {"name": "Copycat token", "level": "warn", "description": "Reused ticker", "score": 500}], True, False, True, False)
    r3["name"], r3["symbol"], r3["totalMarketLiquidity"] = "Fake Cat", "FAKECAT", 210

    def snap(mint, symbol, name, liq, vol, created, rug):
        return {"mint": mint, "symbol": symbol, "name": name, "liquidityUsd": liq, "volume24h": vol,
                "pairCreatedAt": created, "pairCount": 1, "hasSocials": False, "hasWebsite": False,
                "dexUrl": None, "rugError": None, "rug": rug}

    tokens = [
        snap(m1, "FAKECAT", "Fake Cat", 1800, 420, now - 2 * 86_400_000, r1),
        snap(m2, "FAKECAT2", "Fake Cat 2", 640, 55, now - 6 * 3_600_000, r2),
        snap(m3, "FAKECAT", "Fake Cat", 210, 12, now - 90 * 60_000, r3),
    ]
    ranked = []
    for index, token in enumerate(tokens):
        t = dict(token)
        t["score"] = 10 - index
        t["role"] = "original" if index == 0 else "clone"
        rug = token["rug"]
        t["warnings"] = (["Missing socials", "Tiny liquidity pool"]
                         + (["Freeze authority still on"] if rug and rug.get("freezeAuthorityActive") else [])
                         + (["Mint authority still on"] if rug and rug.get("mintAuthorityActive") else [])
                         + (["RugCheck copycat flag"] if rug and rug.get("copycatFlag") else []))
        ranked.append(t)
    original = ranked[0]
    clones = ranked[1:]
    creator_groups = group_by_creator(ranked)
    verdict = build_verdict(False, original, clones, len([g for g in creator_groups if g["serial"]]), "$FAKECAT")
    return {
        "ok": True,
        "fictional": True,
        "query": classify_query("$FAKECAT"),
        "officialReference": False,
        "officialMint": None,
        "verdict": "warning",
        "headline": "Fictional demo: serial-rugger chain",
        "plainEnglish": ("This is a made-up teaching demo, not a live token. $FAKECAT, $FAKECAT2, and a second $FAKECAT mint "
                         "share one creator wallet. Same maker, tiny pools, missing socials, and freeze or mint switches "
                         "still on. That is the serial-rugger pattern: launch, drain, repeat with a new ticker."),
        "cloneCount": len(clones),
        "tokens": ranked,
        "original": original,
        "clones": clones,
        "creatorGroups": creator_groups,
        "gap": compute_gap(original, clones, now),
        "spoofWarnings": collect_spoof_warnings(original, clones),
        "notices": ["Fictional demo data only. These addresses are not real Solana tokens.", verdict["plainEnglish"]],
        "errors": [],
        "scannedAt": now,
        "sources": {"dexscreener": "skipped", "rugcheck": "skipped"},
    }
