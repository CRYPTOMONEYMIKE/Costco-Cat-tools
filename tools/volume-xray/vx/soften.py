"""Deep-liquidity and round-size softening (port of volume-xray web v2 src/lib/soften.ts).

This is the fix for Kepler #2 v1 blocker 1: major tokens (JUP, WIF, USDC) were flagged MIXED because one market-maker /
arb wallet did many trades, or because many trades sat near a common round size. Wash-like tapes (ping-pong share
>= 0.35 or <= 10 unique wallets) are never softened.
"""
from .detectors import DEEP_LIQUIDITY_USD


def is_deep_liquid_market(market, unique_wallets, trade_count):
    return bool(market and market.get("liquidityUsd", 0) >= DEEP_LIQUIDITY_USD and unique_wallets >= 18
                and trade_count >= 80)


def soften_major_market_scores(i):
    unique, conc, ident, pp = i["uniqueScore"], i["concentrationScore"], i["identicalScore"], i["pingPongScore"]
    wash_like = i["pingPongTradeShare"] >= 0.35 or i["uniqueWallets"] <= 10
    high_diversity = i["uniqueWallets"] >= 40 or i["uniqueRatio"] >= 0.25
    deep = is_deep_liquid_market(i["market"], i["uniqueWallets"], i["tradeCount"]) and not wash_like
    round_size = high_diversity and not wash_like
    if deep:
        unique = max(unique, 78 if i["uniqueWallets"] >= 40 else 72)
        conc = max(conc, 74)
        pp = max(pp, 70)
    if round_size:
        ident = max(ident, 80)
    return {"uniqueScore": unique, "concentrationScore": conc, "identicalScore": ident, "pingPongScore": pp,
            "appliedDeepLiquidity": deep, "appliedRoundSizeSoftening": round_size}
