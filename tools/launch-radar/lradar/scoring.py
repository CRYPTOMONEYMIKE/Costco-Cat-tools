"""Faithful port of the Launch Radar web app v2 src/lib/scoring.ts (0-100 Safety Score, 7 checks)."""
from .format import clamp, format_age, format_pct, format_ratio, format_usd


def verdict_from_score(score):
    if score >= 72:
        return "LOW RISK SIGNALS"
    if score >= 42:
        return "CAUTION"
    return "HIGH RISK"


def status_from_ratio(score, mx):
    pct = 0 if mx == 0 else score / mx
    if pct >= 0.75:
        return "pass"
    if pct >= 0.45:
        return "warn"
    return "fail"


def ratio(numer, denom):
    if numer is None or denom is None or denom <= 0:
        return None
    return numer / denom


def _check(id_, title, score, mx, status, plain, why, metric):
    return {"id": id_, "title": title, "score": score, "max": mx, "status": status, "plain": plain, "why": why,
            "metric": metric}


def score_liquidity(snapshot):
    liq = snapshot["liquidityUsd"]
    why = ("Thin pools move hard on small trades. Under $10K is a critical first-5-minutes trap; under $30K is still "
           "easy to slip or pull.")
    if liq is None:
        return _check("liquidity", "Liquidity USD", 6, 20, "unknown",
                      "Pool liquidity was missing, so this check cannot treat the market as safe.", why, "Unknown")
    score = 20
    if liq < 10_000:
        score = 2
    elif liq < 30_000:
        score = 8
    elif liq < 100_000:
        score = 14
    elif liq < 500_000:
        score = 17
    plain = "The top pool shows about %s of liquidity." % format_usd(liq)
    if liq < 10_000:
        plain += " That is critical. A small sell can crash the price."
    elif liq < 30_000:
        plain += " That is thin. Bigger trades can still slip hard."
    elif liq < 100_000:
        plain += " That is modest for a new launch."
    else:
        plain += " That is deeper than a typical first-minutes pool."
    return _check("liquidity", "Liquidity USD", score, 20, status_from_ratio(score, 20), plain, why, format_usd(liq))


def score_age(snapshot, now):
    why = ("The first 5 minutes are when rugs, snipes, and fake volume show up most. Brand-new pairs deserve extra "
           "caution.")
    if snapshot["pairCreatedAt"] is None:
        return _check("age", "Pair Age", 6, 20, "unknown",
                      "Pair age was missing, so this radar cannot tell a first-minutes launch from an established pool.",
                      why, "Unknown")
    age_ms = max(0, now - snapshot["pairCreatedAt"])
    minutes = age_ms / 60_000
    score = 20
    if minutes < 5:
        score = 1
    elif minutes < 60:
        score = 5
    elif minutes < 24 * 60:
        score = 10
    elif minutes < 7 * 24 * 60:
        score = 14
    elif minutes < 30 * 24 * 60:
        score = 17
    age_label = format_age(snapshot["pairCreatedAt"], now)
    plain = "This pair is about %s old." % age_label
    if minutes < 5:
        plain += " It is still inside the first 5 minutes."
    elif minutes < 60:
        plain += " It is less than 1 hour old."
    elif minutes < 24 * 60:
        plain += " It is less than 24 hours old."
    else:
        plain += " It is older than a same-day launch."
    return _check("age", "Pair Age", score, 20, status_from_ratio(score, 20), plain, why, age_label)


def score_fdv(snapshot):
    why = ("A huge FDV sitting on a tiny pool is a slippage trap. The chart can look rich while exits stay expensive.")
    fdv_ratio = ratio(snapshot["fdvUsd"], snapshot["liquidityUsd"])
    if fdv_ratio is None:
        return _check("fdv", "FDV / Liquidity", 6, 15, "unknown",
                      "FDV or liquidity was missing, so the slippage-trap ratio could not be computed.", why, "Unknown")
    liq = snapshot["liquidityUsd"] if snapshot["liquidityUsd"] is not None else 0
    score = 15
    if fdv_ratio > 100:
        score = 1
    elif fdv_ratio > 50:
        score = 4
    elif fdv_ratio > 20:
        score = 8
    elif fdv_ratio > 10:
        score = 11
    # Deep pools can carry a large FDV without being a first-minutes slippage trap.
    if liq >= 500_000 and score < 12:
        score = 12
    elif liq >= 100_000 and score < 10:
        score = 10
    plain = "FDV is about %s the pool liquidity (%s FDV)." % (format_ratio(fdv_ratio), format_usd(snapshot["fdvUsd"]))
    if liq < 30_000 and fdv_ratio > 50:
        plain += " That is an extreme thin-liquidity setup."
    elif liq < 30_000 and fdv_ratio > 20:
        plain += " That is stretched. Exits can slip."
    elif fdv_ratio > 50:
        plain += (" The quoted valuation is large versus this pool, but liquidity is deeper than a first-minutes "
                  "trap.")
    else:
        plain += " The pool is closer in size to the quoted valuation."
    return _check("fdv", "FDV / Liquidity", score, 15, status_from_ratio(score, 15), plain, why, format_ratio(fdv_ratio))


def score_volume(snapshot, now):
    why = "Volume far above liquidity can be wash trading. Volume near zero on an older pool can mean a dead market."
    h24 = ratio(snapshot["volumeH24"], snapshot["liquidityUsd"])
    h1 = ratio(snapshot["volumeH1"], snapshot["liquidityUsd"])
    if h24 is None and h1 is None:
        return _check("volume", "Volume / Liquidity", 6, 15, "unknown",
                      "Volume or liquidity was missing, so wash-trading and dead-pool checks could not finish.", why,
                      "Unknown")
    age_hours = (None if snapshot["pairCreatedAt"] is None
                 else max(0, now - snapshot["pairCreatedAt"]) / 3_600_000)
    score = 15
    wash = (h24 is not None and h24 > 40) or (h1 is not None and h1 > 15)
    hot = (h24 is not None and h24 > 20) or (h1 is not None and h1 > 8)
    dead = h24 is not None and h24 < 0.02 and (age_hours is None or age_hours >= 1)
    if wash:
        score = 2
    elif hot:
        score = 6
    elif dead:
        score = 4
    elif (h24 is not None and h24 < 0.08) or (h1 is not None and h1 < 0.02):
        score = 9
    parts = ["24h volume / liquidity: %s." % format_ratio(h24), "1h volume / liquidity: %s." % format_ratio(h1)]
    if wash:
        parts.append("Turnover is extreme versus the pool, a common wash-trading pattern.")
    elif dead:
        parts.append("Turnover is nearly dead versus the pool.")
    elif hot:
        parts.append("Turnover is hot. Confirm the volume is real two-way trading.")
    else:
        parts.append("Turnover looks closer to a normal trading range.")
    return _check("volume", "Volume / Liquidity", score, 15, status_from_ratio(score, 15), " ".join(parts), why,
                  "24h %s \u00b7 1h %s" % (format_ratio(h24), format_ratio(h1)))


def imbalance(buys, sells):
    if buys is None or sells is None:
        return None
    total = buys + sells
    if total <= 0:
        return 0
    return (buys - sells) / total


def _n(v):
    return v if v is not None else 0


def _q(v):
    """JS template [object Object]."""
    if v is None:
        return "?"
    from .jsutil import js_number_to_string
    return js_number_to_string(v) if isinstance(v, float) else str(v)


def score_pressure(snapshot):
    why = "A wall of sells can be a dump. A wall of buys with almost no sells can be bots painting a chart."
    h1 = imbalance(snapshot["buysH1"], snapshot["sellsH1"])
    h24 = imbalance(snapshot["buysH24"], snapshot["sellsH24"])
    if h1 is None and h24 is None:
        return _check("pressure", "Buy vs Sell Pressure", 4, 10, "unknown",
                      "Buy and sell counts were missing, so trade pressure could not be scored.", why, "Unknown")
    sells_h1, buys_h1 = _n(snapshot["sellsH1"]), _n(snapshot["buysH1"])
    sells_h24, buys_h24 = _n(snapshot["sellsH24"]), _n(snapshot["buysH24"])
    score = 10
    dump = ((snapshot["sellsH1"] is not None and snapshot["buysH1"] is not None and sells_h1 >= 20
             and sells_h1 > buys_h1 * 2.5)
            or (snapshot["sellsH24"] is not None and snapshot["buysH24"] is not None and sells_h24 >= 40
                and sells_h24 > buys_h24 * 2))
    painted = ((snapshot["buysH1"] is not None and snapshot["sellsH1"] is not None and buys_h1 >= 30
                and buys_h1 > max(1, sells_h1) * 4)
               or (snapshot["buysH24"] is not None and snapshot["sellsH24"] is not None and buys_h24 >= 80
                   and buys_h24 > max(1, sells_h24) * 5))
    if dump:
        score = 2
    elif painted:
        score = 4
    elif (h1 is not None and abs(h1) > 0.45) or (h24 is not None and abs(h24) > 0.4):
        score = 6
    plain = " ".join([
        "1h buys/sells: %s / %s." % (_q(snapshot["buysH1"]), _q(snapshot["sellsH1"])),
        "24h buys/sells: %s / %s." % (_q(snapshot["buysH24"]), _q(snapshot["sellsH24"])),
        "Sell pressure is heavy." if dump else
        "Buys dominate with very few sells, which can be painted demand." if painted else
        "Buy and sell counts are closer to balanced.",
    ])
    return _check("pressure", "Buy vs Sell Pressure", score, 10, status_from_ratio(score, 10), plain, why,
                  "1h %s\u2013%s" % (_q(snapshot["buysH1"]), _q(snapshot["sellsH1"])))


def _abs0(v):
    return 0 if v is None else abs(v)


def score_volatility(snapshot):
    why = ("Violent 5-minute, 1-hour, or 24-hour swings are common in first-minutes launches and make exits "
           "unpredictable.")
    m5, h1, h24 = snapshot["priceChangeM5"], snapshot["priceChangeH1"], snapshot["priceChangeH24"]
    if m5 is None and h1 is None and h24 is None:
        return _check("volatility", "Price Swing Volatility", 4, 10, "unknown",
                      "Price-change data was missing, so volatility could not be scored.", why, "Unknown")
    score = 10
    if _abs0(m5) > 40 or _abs0(h1) > 80 or _abs0(h24) > 300:
        score = 1
    elif _abs0(m5) > 20 or _abs0(h1) > 40 or _abs0(h24) > 150:
        score = 4
    elif _abs0(m5) > 10 or _abs0(h1) > 20 or _abs0(h24) > 60:
        score = 7
    return _check("volatility", "Price Swing Volatility", score, 10, status_from_ratio(score, 10),
                  "Price change \u2014 5m %s, 1h %s, 24h %s." % (format_pct(m5), format_pct(h1), format_pct(h24)),
                  why, "5m %s" % format_pct(m5))


def score_pairs(snapshot):
    why = ("Copycat pools reuse a ticker on extra pairs. Always match the full contract, and treat a crowd of "
           "lookalike pools as a warning.")
    count = snapshot["pairCount"]
    liq = snapshot["liquidityUsd"] if snapshot["liquidityUsd"] is not None else 0
    score = 10
    if count <= 0:
        score = 4
    elif count >= 9:
        score = 8 if liq >= 100_000 else 3
    elif count >= 4:
        score = 8 if liq >= 50_000 else 5
    elif count >= 2:
        score = 8
    dex = snapshot["dexId"] or "unknown"
    quote = snapshot["quoteSymbol"] or "quote"
    if count <= 1:
        from .jsutil import js_number_to_string
        plain = ("DexScreener shows %s Solana pool for this contract. Top pair: %s / %s."
                 % (js_number_to_string(max(count, 1)), dex, quote))
    else:
        from .jsutil import js_number_to_string
        plain = ("DexScreener shows %s Solana pools. This radar scores the top pool by liquidity (%s / %s) and notes "
                 "the pool count.%s" % (js_number_to_string(count), dex, quote,
                                        " Extra thin pools can be copycats." if liq < 50_000
                                        else " Extra pools are listed; always match the full contract."))
    from .jsutil import js_number_to_string
    return _check("pairs", "Multi-Pair / Copycat", score, 10, "unknown" if count <= 0 else status_from_ratio(score, 10),
                  plain, why, "%s pool%s" % (js_number_to_string(count), "" if count == 1 else "s"))


def takeaway_for(card):
    if card["source"] == "demo" and card["verdict"] == "HIGH RISK":
        return ("This fictional demo shows a first-minutes wash/rug pattern: thin liquidity, extreme turnover, and "
                "violent swings.")
    if card["verdict"] == "LOW RISK SIGNALS":
        return "Public market checks look calmer. Still confirm the full contract and do your own research."
    if card["verdict"] == "CAUTION":
        return "Mixed launch signals showed up. Slow down and read every check before you treat this as safe."
    return "This radar found serious first-minutes risk signs. Treat the pool as unsafe until proven otherwise."


def score_snapshot(snapshot, now):
    checks = [
        score_liquidity(snapshot),
        score_age(snapshot, now),
        score_fdv(snapshot),
        score_volume(snapshot, now),
        score_pressure(snapshot),
        score_volatility(snapshot),
        score_pairs(snapshot),
    ]
    score = clamp(sum(c["score"] for c in checks), 0, 100)
    partial = {
        "mint": snapshot["mint"],
        "name": snapshot["name"],
        "symbol": snapshot["symbol"],
        "score": score,
        "verdict": verdict_from_score(score),
        "checks": checks,
        "source": snapshot["source"],
        "notes": snapshot["notes"],
        "fetchedAt": snapshot["fetchedAt"],
        "snapshot": snapshot,
    }
    if "demoLabel" in snapshot:
        partial["demoLabel"] = snapshot["demoLabel"]
    out = dict(partial)
    out["takeaway"] = takeaway_for(partial)
    # keep web key order: ..., checks, takeaway, source, demoLabel, notes, fetchedAt, snapshot
    ordered = {}
    for k in ("mint", "name", "symbol", "score", "verdict", "checks", "takeaway", "source", "demoLabel", "notes",
              "fetchedAt", "snapshot"):
        if k in out:
            ordered[k] = out[k]
    return ordered


def top_metrics(card):
    snap = card["snapshot"]
    t = parse_ms_or_now(card["fetchedAt"])
    return [
        {"label": "Liquidity", "value": format_usd(snap["liquidityUsd"])},
        {"label": "Pair age", "value": format_age(snap["pairCreatedAt"], t)},
        {"label": "FDV / liq", "value": format_ratio(ratio(snap["fdvUsd"], snap["liquidityUsd"]))},
        {"label": "24h vol / liq", "value": format_ratio(ratio(snap["volumeH24"], snap["liquidityUsd"]))},
    ]


def parse_ms_or_now(iso):
    import time
    from .format import parse_iso_ms
    v = parse_iso_ms(iso)
    return v if v else time.time() * 1000.0
