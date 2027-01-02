"""Organic Volume Score and verdict (port of volume-xray web v2 src/lib/score.ts).

Six weighted checks: unique traders 0.22, concentration 0.18, ping-pong 0.22, identical sizes 0.16, cadence 0.10,
volume/liquidity 0.12. >= 72 ORGANIC, >= 42 MIXED, else LIKELY WASH-TRADED; < 8 trades = NOT ENOUGH TRADES YET.
v2 fixes kept: thin buy-only tapes (< 20 trades, >= 90% one side) downgrade organic -> insufficient; < 20-trade tapes
downgrade organic -> mixed; top-3 share used for the top-3 copy.
Nice-to-have from Kepler #2 v1 applied: trades are sorted oldest-first before taking the last 300 (slice(-300)
assumed pre-sorted input).
"""
import math

from . import detectors as D
from .explain import build_findings, build_plain_english, build_technical_summary, verdict_label
from .fmt import format_pct, format_ratio, format_usd
from .soften import soften_major_market_scores

SCORE_WEIGHTS = {"unique": 0.22, "concentration": 0.18, "pingPong": 0.22, "identical": 0.16, "cadence": 0.10,
                 "volLiq": 0.12}
ORGANIC_THRESHOLD = 72
MIXED_THRESHOLD = 42


def verdict_from_score(score, trade_count):
    if trade_count < D.MIN_TRADES_FOR_VERDICT:
        return "insufficient"
    if score >= ORGANIC_THRESHOLD:
        return "organic"
    if score >= MIXED_THRESHOLD:
        return "mixed"
    return "wash"


def _severity(score):
    if score >= 70:
        return "low"
    if score >= 40:
        return "medium"
    return "high"


def analyze_tape(trades, market, source="live", scenario_id=None, token_label=None, token_address=None,
                 limited_tape=False):
    trades = sorted(trades, key=lambda t: t["timestamp"])[-300:]
    unique = D.detect_unique_traders(trades)
    conc = D.detect_concentration(trades)
    pp = D.detect_ping_pong(trades)
    ident = D.detect_identical_sizes(trades)
    cad = D.detect_cadence(trades)
    vl = D.detect_vol_liq(market, unique["uniqueRatio"], len(trades))
    soft = soften_major_market_scores({
        "market": market, "uniqueWallets": unique["uniqueWallets"], "uniqueRatio": unique["uniqueRatio"],
        "tradeCount": len(trades), "pingPongTradeShare": pp["pingPongTradeShare"],
        "uniqueScore": unique["organicScore"], "concentrationScore": conc["organicScore"],
        "identicalScore": ident["organicScore"], "pingPongScore": pp["organicScore"]})
    unique["organicScore"] = soft["uniqueScore"]
    conc["organicScore"] = soft["concentrationScore"]
    ident["organicScore"] = soft["identicalScore"]
    pp["organicScore"] = soft["pingPongScore"]
    n = len(trades)
    signals = [
        {"id": "unique", "name": "Unique traders vs trade count", "organicScore": unique["organicScore"],
         "weight": SCORE_WEIGHTS["unique"], "severity": _severity(unique["organicScore"]),
         "summary": "%d wallets / %d trades" % (unique["uniqueWallets"], unique["tradeCount"]),
         "detail": "No trades to compare." if unique["tradeCount"] == 0 else
         "%s of trades came from a new wallet. A tiny unique-wallet ratio is a bot tell." % format_pct(unique["uniqueRatio"])},
        {"id": "concentration", "name": "Top wallet concentration", "organicScore": conc["organicScore"],
         "weight": SCORE_WEIGHTS["concentration"], "severity": _severity(conc["organicScore"]),
         "summary": "Top wallet %s of trades" % format_pct(conc["topWalletTradeShare"]),
         "detail": "Top wallet holds %s of trades and %s of USD volume. Top 3 wallets hold %s of trades." % (
             format_pct(conc["topWalletTradeShare"]), format_pct(conc["topWalletVolumeShare"]),
             format_pct(conc["top3TradeShare"]))},
        {"id": "pingpong", "name": "Ping-pong / round-trip wash", "organicScore": pp["organicScore"],
         "weight": SCORE_WEIGHTS["pingPong"], "severity": _severity(pp["organicScore"]),
         "summary": "%d ping-pong pairs" % pp["pairCount"],
         "detail": "%d buy/sell round trips landed within 5 minutes and 15%% size. Those loops cover %s of inspected "
                   "trades." % (pp["pairCount"], format_pct(pp["pingPongTradeShare"]))},
        {"id": "identical", "name": "Repeated identical trade sizes", "organicScore": ident["organicScore"],
         "weight": SCORE_WEIGHTS["identical"], "severity": _severity(ident["organicScore"]),
         "summary": "No size cluster" if ident["clusterUsd"] is None else
         "%d trades near %s" % (ident["clusterCount"], format_usd(ident["clusterUsd"])),
         "detail": "No repeated size cluster stood out." if ident["clusterUsd"] is None else
         "%d trades (%s) sat within 1%% of %s. 40+ copy-paste sizes is a robot fingerprint." % (
             ident["clusterCount"], format_pct(ident["clusterShare"]), format_usd(ident["clusterUsd"]))},
        {"id": "cadence", "name": "Buy/sell imbalance and cadence", "organicScore": cad["organicScore"],
         "weight": SCORE_WEIGHTS["cadence"], "severity": _severity(cad["organicScore"]),
         "summary": "%s buys" % format_pct(cad["buyShare"]),
         "detail": "The tape is almost entirely one-sided, which can hide a honeypot-style market." if cad["honeypotTape"]
         else "Buys and sells landed in a robotic 50/50 drumbeat from a tiny wallet set." if cad["roboticFiftyFifty"]
         else "Buy share is %s. Same-wallet side flips ran at %s." % (
             format_pct(cad["buyShare"]), format_pct(cad["alternationRate"]))},
        {"id": "volliq", "name": "Volume-to-liquidity ratio", "organicScore": vl["organicScore"],
         "weight": SCORE_WEIGHTS["volLiq"], "severity": _severity(vl["organicScore"]),
         "summary": "Ratio unavailable" if vl["ratio"] is None else "%s vol/liq" % format_ratio(vl["ratio"]),
         "detail": "Liquidity is zero or missing, so 24h volume cannot be trusted against pool depth."
         if vl["liquidityUsd"] <= 0 else
         "24h volume %s versus liquidity %s is %s. Extreme ratios plus few wallets often mean painted volume." % (
             format_usd(vl["volume24h"]), format_usd(vl["liquidityUsd"]), format_ratio(vl["ratio"] or 0))},
    ]
    organic = (unique["organicScore"] * SCORE_WEIGHTS["unique"] + conc["organicScore"] * SCORE_WEIGHTS["concentration"]
               + pp["organicScore"] * SCORE_WEIGHTS["pingPong"] + ident["organicScore"] * SCORE_WEIGHTS["identical"]
               + cad["organicScore"] * SCORE_WEIGHTS["cadence"] + vl["organicScore"] * SCORE_WEIGHTS["volLiq"])
    verdict = verdict_from_score(organic, n)
    thin_buy_only = 0 < n < D.THIN_TAPE_TRADES and (cad["buyShare"] >= 0.9 or cad["buyShare"] <= 0.1)
    if thin_buy_only and verdict == "organic":
        verdict = "insufficient"
    if n < D.THIN_TAPE_TRADES and verdict == "organic":
        verdict = "mixed"
    pp_wallet_count = len(pp["pingPongWallets"])
    top_count = min(3, max(1, unique["uniqueWallets"]))
    top_share_trades = int(math.floor(conc["top3TradeShare"] * n + 0.5))
    limited = bool(limited_tape) or n < D.LIMITED_TAPE_TRADES
    robotic_spike = ident["clusterCount"] >= D.ROBOTIC_SPIKE_COUNT
    label = token_label or (market or {}).get("tokenSymbol") or ((token_address or "")[:6] or "TOKEN")
    r = {
        "organicScore": 0 if n < D.MIN_TRADES_FOR_VERDICT else organic,
        "verdict": verdict, "verdictLabel": verdict_label(verdict), "plainEnglish": "", "technicalSummary": "",
        "findings": [], "signals": signals, "uniqueWallets": unique["uniqueWallets"], "tradeCount": n,
        "topWalletTradeShare": conc["topWalletTradeShare"], "topWalletVolumeShare": conc["topWalletVolumeShare"],
        "top3TradeShare": conc["top3TradeShare"], "pingPongPairs": pp["pairCount"],
        "pingPongTradeShare": pp["pingPongTradeShare"], "identicalClusterCount": ident["clusterCount"],
        "identicalClusterShare": ident["clusterShare"], "identicalClusterUsd": ident["clusterUsd"],
        "buyShare": cad["buyShare"],
        "volLiqRatio": vl["ratio"] if vl["ratio"] is not None and math.isfinite(vl["ratio"]) else None,
        "traders": D.build_trader_rows(trades, set(pp["pingPongWallets"])),
        "histogram": D.build_histogram(trades, ident["clusterUsd"] if robotic_spike else None),
        "market": market, "source": source, "scenarioId": scenario_id, "tokenLabel": label,
        "tokenAddress": token_address or (market or {}).get("tokenAddress") or "", "limitedTape": limited,
        "softening": soft, "honeypotTape": cad["honeypotTape"], "roboticFiftyFifty": cad["roboticFiftyFifty"],
    }
    r["plainEnglish"] = build_plain_english({
        "verdict": verdict, "tradeCount": n, "uniqueWallets": unique["uniqueWallets"],
        "pingPongTrades": pp["pingPongTrades"], "pingPongWalletCount": pp_wallet_count or top_count,
        "topWalletCountForShare": top_count, "topShareTrades": top_share_trades,
        "identicalCount": ident["clusterCount"], "identicalUsd": ident["clusterUsd"], "buyShare": cad["buyShare"],
        "volLiqRatio": r["volLiqRatio"], "limitedTape": limited})
    r["findings"] = build_findings(r)
    r["technicalSummary"] = build_technical_summary(r)
    return r
