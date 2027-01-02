"""Faithful port of the Rug-Check Scorecard web app src/lib/scoring.ts (5 checks x 20 points, A-F grade)."""
import math

from .base58 import USDC_MINT
from .format import clamp, format_age, format_pct, format_usd
from .jsutil import js_number_to_string, to_fixed

VERIFIED_MAJOR_MINTS = frozenset([
    USDC_MINT,
    "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB",
    "So11111111111111111111111111111111111111112",
])

UNDEF = object()


def g(obj, key, default=None):
    """Property read on a dict that may be missing or not an object (JS optional chaining -> undefined)."""
    if isinstance(obj, dict):
        return obj.get(key, default)
    return default


def js_truthy(v):
    if v is None or v is UNDEF:
        return False
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return not (v == 0 or (isinstance(v, float) and math.isnan(v)))
    if isinstance(v, str):
        return v != ""
    return True


def js_string(v):
    """JS String(v) for template literals."""
    if v is None:
        return "null"
    if v is UNDEF:
        return "undefined"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return js_number_to_string(v)
    if isinstance(v, str):
        return v
    if isinstance(v, list):
        return ",".join("" if x is None else js_string(x) for x in v)
    return "[object Object]"


def nullish(v, default):
    return default if v is None else v


def js_lower(s):
    return str(s).replace("\u0130", "i\u0307").lower()


def grade_from_score(score):
    if score >= 90:
        return "A"
    if score >= 75:
        return "B"
    if score >= 60:
        return "C"
    if score >= 40:
        return "D"
    return "F"


def _num_or0(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else 0


def is_verified_major(snapshot):
    if g(snapshot, "mint") in VERIFIED_MAJOR_MINTS:
        return True
    liq = g(snapshot, "liquidityUsd")
    deep_liquidity = nullish(liq, 0) >= 1_000_000
    rc = g(snapshot, "rugcheckScoreNormalised")
    low_rugcheck_risk = rc is None or rc <= 15
    return js_truthy(g(snapshot, "jupStrict")) and deep_liquidity and low_rugcheck_risk


def status_from_score(score):
    if score >= 16:
        return "pass"
    if score >= 9:
        return "warn"
    return "fail"


def top10_excluding_lp(snapshot):
    holders = g(snapshot, "topHolders") or []
    if not js_truthy(g(snapshot, "holdersKnown")) or len(holders) == 0:
        return None
    kept = [h for h in holders if not js_truthy(g(h, "isLp"))]
    top = kept[:10]
    total = 0
    for h in top:
        total = total + g(h, "pct")
    return total


def _authority_text(snapshot, key):
    if js_truthy(g(snapshot, "authoritiesKnown")):
        v = g(snapshot, key)
        # JS: snapshot.mintAuthority ?? 'renounced' (only null/undefined fall back, "" stays "")
        return "renounced" if v is None else js_string(v)
    return "unknown"


def _check(cid, title, score, status, plain, technical):
    return {"id": cid, "title": title, "score": score, "max": 20, "status": status, "plain": plain,
            "technical": technical}


def score_authority(snapshot):
    technical = [
        "Mint authority: " + _authority_text(snapshot, "mintAuthority"),
        "Freeze authority: " + _authority_text(snapshot, "freezeAuthority"),
    ]
    if not js_truthy(g(snapshot, "authoritiesKnown")):
        return _check("authority", "Mint & Freeze Authority", 10, "unknown",
                      "We could not confirm who can print more tokens or freeze wallets. Treat that as a missing "
                      "puzzle piece.", technical)
    mint_on = js_truthy(g(snapshot, "mintAuthority"))
    freeze_on = js_truthy(g(snapshot, "freezeAuthority"))
    verified_major = is_verified_major(snapshot)
    if not mint_on and not freeze_on:
        return _check("authority", "Mint & Freeze Authority", 20, "pass",
                      "Nobody can print extra tokens, and nobody can freeze wallets. That is the safer setup.",
                      technical)
    if verified_major:
        return _check("authority", "Mint & Freeze Authority", 16, "warn",
                      "The official issuer can still mint or freeze this token. For a verified dollar-style token "
                      "that is normal, not a hidden meme-coin trap.",
                      technical + ["Verified major token: issuer controls are expected."])
    if mint_on and freeze_on:
        return _check("authority", "Mint & Freeze Authority", 2, "fail",
                      "Someone can still print more tokens and freeze wallets. That is like leaving the cash "
                      "register and the lock keys with one person.", technical)
    return _check("authority", "Mint & Freeze Authority", 8, "warn",
                  "Mint authority is still on, so someone can print more tokens and shrink everyone else\u2019s share."
                  if mint_on else
                  "Freeze authority is still on, so someone can lock wallets and stop people from selling.",
                  technical)


def score_holders(snapshot):
    top10 = top10_excluding_lp(snapshot)
    holders = g(snapshot, "topHolders") or []
    insider_count = len([h for h in holders if js_truthy(g(h, "insider")) and not js_truthy(g(h, "isLp"))])
    graph = g(snapshot, "graphInsidersDetected")
    technical = [
        "Top 10 holders excluding LP: " + format_pct(top10),
        "Insider flags in top holders: %d" % insider_count,
        "RugCheck insider accounts: " + (js_string(graph) if graph is not None else "unknown"),
    ]
    if top10 is None:
        verified_major = is_verified_major(snapshot)
        return _check("holders", "Top Holders & Insiders", 16 if verified_major else 10,
                      "pass" if verified_major else "unknown",
                      "A full holder list was not available, but this is a widely verified token with deep public "
                      "markets." if verified_major else
                      "Holder data was missing, so we cannot tell if a few wallets own most of the supply.",
                      technical)
    score = 20
    if top10 >= 80:
        score = 2
    elif top10 >= 60:
        score = 6
    elif top10 >= 40:
        score = 10
    elif top10 >= 25:
        score = 14
    elif top10 >= 15:
        score = 17
    if insider_count > 0:
        score -= 4
    graph0 = nullish(graph, 0)
    if graph0 >= 50:
        score -= 3
    elif graph0 >= 10:
        score -= 1
    score = clamp(score, 0, 20)
    plain = "The top 10 wallets, not counting the trading pool, hold about %s of the tokens." % format_pct(top10)
    if top10 >= 60:
        plain += " That is a lot of power in a few hands. They could dump and crash the price."
    elif top10 >= 30:
        plain += " A few wallets still own a big slice, so watch for sudden sells."
    else:
        plain += " Ownership looks more spread out, which is healthier."
    if insider_count > 0:
        plain += " RugCheck also marked some top wallets as insiders."
    return _check("holders", "Top Holders & Insiders", score, status_from_score(score), plain, technical)


def score_liquidity(snapshot):
    verified_major = is_verified_major(snapshot)
    liq = g(snapshot, "liquidityUsd")
    locked = g(snapshot, "lpLockedPct")
    mcap = g(snapshot, "marketCapUsd")
    ratio = mcap / liq if (js_truthy(liq) and js_truthy(mcap) and liq > 0) else None
    technical = [
        "USD liquidity: " + format_usd(liq),
        "LP locked or burned: " + format_pct(locked),
        # The web template is `${ratio === null ? 'unknown' : ratio.toFixed(1)}x`, so a missing ratio reads "unknownx".
    "Market cap to LP ratio: " + ("unknown" if ratio is None else to_fixed(ratio, 1)) + "x",
    ]
    if verified_major and nullish(liq, 0) >= 200_000:
        return _check("liquidity", "Liquidity & LP Lock", 20, "pass",
                      "There is deep public liquidity (%s). For a verified major token, that matters more than a "
                      "single locked meme-coin pool." % format_usd(liq), technical)
    if liq is None:
        return _check("liquidity", "Liquidity & LP Lock", 8, "unknown",
                      "We could not read pool liquidity. Without that, it is hard to know if you could sell without "
                      "crashing the price.", technical)
    score = 2
    if liq >= 200_000:
        score = 18
    elif liq >= 50_000:
        score = 14
    elif liq >= 20_000:
        score = 10
    elif liq >= 5_000:
        score = 6
    if locked is not None:
        if locked >= 90:
            score += 2
        elif locked >= 50:
            score += 1
        elif locked < 20:
            score -= 6
    if ratio is not None:
        if ratio > 100:
            score -= 4
        elif ratio > 50:
            score -= 2
    score = clamp(score, 0, 20)
    plain = "The main pool has about %s of liquidity." % format_usd(liq)
    if liq < 10_000:
        plain += " That is thin. A small sell can move the price a lot, and a rug is easier."
    elif liq < 50_000:
        plain += " That is modest. Bigger trades can still slip."
    else:
        plain += " That is enough for more normal trading."
    if locked is None:
        plain += " LP lock data was missing."
    elif locked >= 90:
        plain += " About %s of the LP looks locked or burned." % format_pct(locked)
    elif locked < 20:
        plain += " Most LP tokens look unlocked, so the pool could be pulled."
    else:
        plain += " About %s of the LP looks locked." % format_pct(locked)
    return _check("liquidity", "Liquidity & LP Lock", score, status_from_score(score), plain, technical)


def score_age(snapshot, now):
    created = g(snapshot, "pairCreatedAt")
    age_label = format_age(created, now)
    buys = g(snapshot, "buysH24")
    sells = g(snapshot, "sellsH24")
    volume = g(snapshot, "volumeH24")
    technical = [
        "Pair age: " + age_label,
        "24h volume: " + format_usd(volume),
        "24h buys / sells: %s / %s" % (js_string(buys) if buys is not None else "unknown",
                                       js_string(sells) if sells is not None else "unknown"),
    ]
    if created is None and volume is None:
        return _check("age", "Token Age & Trading", 8, "unknown",
                      "Age and trading data were missing, so we cannot tell if this market is brand new or under "
                      "heavy sell pressure.", technical)
    score = 10
    if created is not None:
        hours = (now - created) / 3_600_000
        if hours >= 24 * 30:
            score = 18
        elif hours >= 24 * 7:
            score = 16
        elif hours >= 24:
            score = 12
        elif hours >= 1:
            score = 8
        else:
            score = 4
    if buys is not None and sells is not None:
        if sells > buys * 2 and sells >= 20:
            score -= 6
        elif sells > buys * 1.3 and sells >= 10:
            score -= 3
        else:
            score += 2
    if volume is not None and volume <= 0:
        score -= 4
    score = clamp(score, 0, 20)
    plain = "This trading pair is about %s old." % age_label if created else "Pair age was unknown."
    if created and now - created < 3_600_000:
        plain += " Brand-new coins can vanish in minutes."
    elif created and now - created > 30 * 24 * 3_600_000:
        plain += " It has been trading for a while, which is a better sign than a same-hour launch."
    if buys is not None and sells is not None:
        plain += " In the last day there were %s buys and %s sells." % (js_string(buys), js_string(sells))
        if sells > buys * 1.3:
            plain += " More people are selling than buying."
    if volume is not None:
        plain += " 24h volume is %s." % format_usd(volume)
    return _check("age", "Token Age & Trading", score, status_from_score(score), plain, technical)


def translate_risk(name, description):
    key = js_lower(js_string(name) + " " + js_string(description))
    if "mint" in key:
        return "Someone may still be able to print more tokens."
    if "freeze" in key:
        return "Someone may still be able to freeze wallets."
    if "liquidity" in key or "lp" in key:
        return "The trading pool looks thin or easy to pull."
    if "holder" in key or "concentrat" in key:
        return "A few wallets may own too much of the supply."
    if "mutable" in key or "metadata" in key:
        return "The token name or picture can still be changed."
    if "copycat" in key or "impersonat" in key:
        return "This token may be copying a more famous name."
    if "creator" in key:
        return "The creator history has a warning sign."
    if "insider" in key or "bundle" in key:
        return "Linked wallets may have bought together at launch."
    if "fee" in key or "tax" in key:
        return "Trades may take an extra fee."
    return description or name


def score_flags(snapshot):
    risks = g(snapshot, "risks") or []
    dangers = [r for r in risks if js_lower(g(r, "level")) == "danger"]
    warns = [r for r in risks if js_lower(g(r, "level")) != "danger"]
    rc = g(snapshot, "rugcheckScoreNormalised")
    creator = g(snapshot, "creator")
    technical = [
        "RugCheck normalised risk: %s (higher = riskier)" % (js_string(rc) if rc is not None else "unknown"),
        "Danger flags: %d" % len(dangers),
        "Warn flags: %d" % len(warns),
        "Creator: " + (js_string(creator) if creator is not None else "unknown"),
        "Creator still holds: " + format_pct(g(snapshot, "creatorBalancePct")),
    ]
    for r in risks:
        val = g(r, "value")
        technical.append("%s: %s%s" % (js_string(g(r, "level")), js_string(g(r, "name")),
                                       " (" + js_string(val) + ")" if js_truthy(val) else ""))
    if js_truthy(g(snapshot, "rugged")):
        return _check("flags", "Creator & Risk Flags", 0, "fail",
                      "This token is marked as rugged. Treat it as already broken.", technical)
    if not js_truthy(g(snapshot, "risksKnown")) and not is_verified_major(snapshot):
        return _check("flags", "Creator & Risk Flags", 10, "unknown",
                      "Risk-flag data was missing. That does not mean the token is safe. It means this check could "
                      "not finish.", technical)
    score = 20
    score -= len(dangers) * 8
    score -= len(warns) * 3
    cbp = nullish(g(snapshot, "creatorBalancePct"), 0)
    if cbp >= 10:
        score -= 4
    elif cbp >= 5:
        score -= 2
    if js_truthy(g(snapshot, "mutableMetadata")) and not any(
            "mutable" in js_lower(g(r, "name")) for r in warns):
        score -= 2
    if is_verified_major(snapshot) and len(dangers) == 0:
        score = max(score, 18)
    score = clamp(score, 0, 20)
    if len(dangers) == 0 and len(warns) == 0:
        plain = ("No danger flags showed up, and this token is on a verified list." if is_verified_major(snapshot)
                 else "No danger or warning flags showed up in the public report.")
    else:
        translated = [translate_risk(g(r, "name"), g(r, "description")) for r in (dangers + warns)[:3]]
        plain = "Public scanners raised %d danger flag(s) and %d warning(s). %s" % (
            len(dangers), len(warns), " ".join(js_string(t) for t in translated))
    if cbp >= 5:
        plain += " The creator still holds about %s." % format_pct(g(snapshot, "creatorBalancePct"))
    return _check("flags", "Creator & Risk Flags", score, status_from_score(score), plain, technical)


def takeaway_for(card):
    if card["source"] == "demo" and card["grade"] == "F":
        return ("This fictional demo is a trap pattern: live mint/freeze keys, whale wallets, thin unlocked "
                "liquidity, and a brand-new pair.")
    grade = card["grade"]
    if grade == "A":
        return "The public checks look healthy. Still do your own research before you trust any token."
    if grade == "B":
        return "Most checks look okay, with a few caution signs. Read the warnings before you treat this as safe."
    if grade == "C":
        return "This is a mixed picture. Some safety switches look fine, but other checks need a closer look."
    if grade == "D":
        return "Several warning signs showed up. Slow down and read every check before you go further."
    return "This scorecard found serious risk signs. Treat the token as unsafe until proven otherwise."


def score_snapshot(snapshot, now):
    checks = [
        score_authority(snapshot),
        score_holders(snapshot),
        score_liquidity(snapshot),
        score_age(snapshot, now),
        score_flags(snapshot),
    ]
    total = 0
    for c in checks:
        total = total + c["score"]
    score = clamp(total, 0, 100)
    partial = {
        "mint": g(snapshot, "mint"),
        "name": g(snapshot, "name"),
        "symbol": g(snapshot, "symbol"),
        "score": score,
        "grade": grade_from_score(score),
        "checks": checks,
        "source": g(snapshot, "source"),
        "notes": g(snapshot, "notes"),
        "fetchedAt": g(snapshot, "fetchedAt"),
    }
    if isinstance(snapshot, dict) and "demoLabel" in snapshot and snapshot["demoLabel"] is not UNDEF:
        partial["demoLabel"] = snapshot["demoLabel"]
    partial["snapshot"] = snapshot
    out = dict(partial)
    out["takeaway"] = takeaway_for(partial)
    return out
