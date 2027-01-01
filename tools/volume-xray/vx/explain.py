"""Plain-English explanations (port of volume-xray web v2 src/lib/explain.ts).

Keeps v2 fixes: top-3 wallet copy says 3 wallets (v1 should-fix 3); organic text only says "with mixed buy and sell
sizes" when the tape is two-sided and only mentions the vol/liq ratio when it is a normal neighbourhood (v1 should-fix 5).
Telegram tweak: the web text "tap a built-in scenario" becomes "/vol demo wash" style hints.
"""
from .fmt import format_pct, format_ratio, format_usd


def verdict_label(verdict):
    return {"organic": "ORGANIC VOLUME", "mixed": "MIXED / WATCH CLOSELY", "wash": "LIKELY WASH-TRADED"}.get(
        verdict, "NOT ENOUGH TRADES YET")


def build_plain_english(i):
    verdict, trade_count, unique = i["verdict"], i["tradeCount"], i["uniqueWallets"]
    buy_share, limited = i["buyShare"], i["limitedTape"]
    if trade_count == 0:
        if limited:
            return ("We found the token, but no recent trades came back yet. Try again in a minute, or type "
                    "/vol demo wash to see how the X-ray works.")
        return "There are no trades to inspect. Paste a token mint or ticker, or type /vol demo wash to see an example."
    if trade_count == 1:
        return ("Only 1 recent trade showed up. That is too little tape to tell real shoppers from volume bots. "
                "Check back after more trades print.")
    if verdict == "insufficient":
        if trade_count < 20 and (buy_share >= 0.9 or buy_share <= 0.1):
            return ("Only %d recent trades showed up, and almost all of them went one way. That is too thin to call "
                    "the volume organic. Wait for a thicker two-sided tape." % trade_count)
        return ("Only %d recent trades showed up from %d wallet%s. Wait for a thicker tape before trusting a volume "
                "verdict." % (trade_count, unique, "" if unique == 1 else "s"))
    if verdict == "wash":
        ppw = i["pingPongWalletCount"]
        if i["pingPongTrades"] >= js_round(trade_count * 0.45) and ppw > 0:
            return ("%d of the last %d trades came from just %d wallet%s trading back and forth. That is a classic "
                    "volume-bot loop: the same wallets buy and sell to each other so the chart looks busy."
                    % (i["pingPongTrades"], trade_count, ppw, "" if ppw == 1 else "s"))
        n = i["topWalletCountForShare"]
        if i["topShareTrades"] >= js_round(trade_count * 0.6):
            return ("%d of the last %d trades came from the top %d wallet%s. Real coins usually have a crowd of "
                    "different buyers and sellers, not a tiny group printing most of the tape."
                    % (i["topShareTrades"], trade_count, n, "" if n == 1 else "s"))
        if i["identicalCount"] >= 40 and i["identicalUsd"] is not None:
            return ("%d of the last %d trades were almost the same size, about %s. People buying snacks do not all "
                    "spend the exact same dollar amount. Robots often do."
                    % (i["identicalCount"], trade_count, format_usd(i["identicalUsd"])))
        return ("The last %d trades look staged. Only %d wallets showed up, and the tape has the fingerprints of "
                "volume bots rather than a real crowd." % (trade_count, unique))
    if verdict == "mixed":
        bit = " This tape is thin, so treat the score as a first look rather than a final call." if limited else ""
        return ("Some of this tape looks like real shoppers, and some of it looks automated. %d wallets made the last "
                "%d trades. Watch the top wallets and any copy-paste trade sizes before you trust the volume "
                "number.%s" % (unique, trade_count, bit))
    two_sided = 0.15 < buy_share < 0.85
    ratio = i["volLiqRatio"]
    vol_bit = ""
    if ratio is not None and math_finite(ratio) and 0 < ratio < 8 and trade_count >= 25:
        vol_bit = " 24h volume is about %s the pool's liquidity." % format_ratio(ratio)
    crowd = "with mixed buy and sell sizes" if two_sided else "though the recent tape leans one way"
    lim = " Fewer than 25 recent trades came back, so this is a limited tape." if limited else ""
    return ("%d different wallets made the last %d trades, %s. That looks like a real crowd, not a handful of bots "
            "painting volume.%s%s" % (unique, trade_count, crowd, vol_bit, lim))


def js_round(x):
    import math
    return int(math.floor(x + 0.5))


def math_finite(x):
    import math
    return isinstance(x, (int, float)) and math.isfinite(x)


def build_findings(r):
    f = []
    if r["tradeCount"] == 0:
        return ["No recent trades were available to X-ray."]
    f.append("%d unique wallets made %d trades (%s unique)." % (
        r["uniqueWallets"], r["tradeCount"], format_pct(r["uniqueWallets"] / r["tradeCount"] if r["tradeCount"] else 0)))
    f.append("The top wallet made %s of trades; the top 3 made %s." % (
        format_pct(r["topWalletTradeShare"]), format_pct(r["top3TradeShare"])))
    f.append("%d ping-pong round trips covered %s of the tape." % (r["pingPongPairs"], format_pct(r["pingPongTradeShare"])))
    if r["identicalClusterCount"] >= 40 and r["identicalClusterUsd"] is not None:
        f.append("%d trades clustered near %s, a robotic size spike." % (
            r["identicalClusterCount"], format_usd(r["identicalClusterUsd"])))
    f.append("Buys were %s of the inspected trades." % format_pct(r["buyShare"]))
    if r["volLiqRatio"] is not None:
        f.append("24h volume / liquidity is %s." % format_ratio(r["volLiqRatio"]))
    return f[:6]


def build_technical_summary(r):
    if r["verdict"] == "insufficient":
        return ("The six wash-trade checks need a thicker recent tape. Market stats can still load, but the Organic "
                "Score stays on hold until more trades arrive.")
    worst = sorted(r["signals"], key=lambda s: s["organicScore"])[0] if r["signals"] else None
    return ("Organic Volume Score %d/100. Weakest check: %s (%d/100). %s" % (
        js_round(r["organicScore"]), worst["name"] if worst else "n/a",
        js_round(worst["organicScore"]) if worst else 0, worst["detail"] if worst else "")).strip()
