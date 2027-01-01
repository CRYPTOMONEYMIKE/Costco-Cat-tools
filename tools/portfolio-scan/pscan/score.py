"""Portfolio scoring, port of portfolio-scan v3 web src/lib/score.ts."""
import datetime
import functools
import math

from .jsnum import locale_compare


def _finite(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _usd(token):
    v = token.get("valueUsd")
    return max(0, v) if v is not None and _finite(v) else 0


def compute_exposure(tokens):
    safe = caution = high = 0
    for token in tokens:
        value = _usd(token)
        if token.get("bucket") == "safe":
            safe += value
        elif token.get("bucket") == "caution":
            caution += value
        else:
            high += value
    total = safe + caution + high

    def pct(part):
        return (part / total) * 100 if total > 0 else 0
    return {"safePct": pct(safe), "cautionPct": pct(caution), "highPct": pct(high),
            "safeUsd": safe, "cautionUsd": caution, "highUsd": high, "totalUsd": total}


def _has(tokens, ids):
    return any(f.get("id") in ids for t in tokens for f in t.get("flags", []))


def compute_lives_left(tokens, exposure=None):
    if exposure is None:
        exposure = compute_exposure(tokens)
    lives = 9
    high = [t for t in tokens if t.get("bucket") == "high"]
    caution = [t for t in tokens if t.get("bucket") == "caution"]
    lives -= min(3, len(high))
    if len(caution) >= 1:
        lives -= 1
    if len(caution) >= 3:
        lives -= 1
    if exposure["highPct"] >= 25:
        lives -= 1
    if exposure["highPct"] >= 60:
        lives -= 1
    if _has(tokens, ("mintAuthority", "freezeAuthority")):
        lives -= 1
    if _has(tokens, ("permanentDelegate", "transferHook", "transferFee")):
        lives -= 1
    if _has(tokens, ("rugged", "dead")):
        lives -= 1
    return max(0, min(9, lives))


def grade_from_lives(lives, exposure):
    if lives >= 9 and exposure["highPct"] < 1 and exposure["cautionPct"] < 15:
        return "A"
    if lives >= 8:
        return "B"
    if lives >= 7:
        return "B"
    if lives >= 5:
        return "C"
    if lives >= 3:
        return "D"
    return "F"


def value_at_risk_pct(exposure):
    return exposure["highPct"] + exposure["cautionPct"] * 0.35


def build_priorities(tokens):
    items = []

    def push(token, title, detail):
        items.append({"rank": 0, "title": title, "detail": detail, "mint": token["mint"],
                      "symbol": token["symbol"]})

    for token in tokens:
        ids = {f.get("id") for f in token.get("flags", [])}
        sym = token["symbol"]
        if "permanentDelegate" in ids or "transferHook" in ids:
            push(token, "%s: Token-2022 control risk" % sym,
                 "Permanent delegate or transfer hook can block or seize transfers. Check this mint first.")
        if "mintAuthority" in ids or "freezeAuthority" in ids:
            push(token, "%s: mint or freeze authority still active" % sym,
                 "An authority can mint more supply or freeze accounts. Treat this as a high-priority check.")
        if "rugged" in ids or "pulledLp" in ids or "unlockedLp" in ids:
            push(token, "%s: LP lock looks weak" % sym,
                 "Unlocked or pulled liquidity is a classic rug path. Confirm locker status before trusting the chart.")
        if "dead" in ids:
            push(token, "%s: dead or zero-liquidity token" % sym,
                 "There is little or no pool depth. The bag may already be unsellable.")
        if "insiderConcentration" in ids:
            push(token, "%s: heavy insider concentration" % sym,
                 "A few wallets control a large share of supply and can dump into thin liquidity.")
        if "thinLp" in ids and token.get("bucket") != "high":
            push(token, "%s: thin liquidity" % sym, "Shallow LP means price can gap hard on a modest sell.")
        if "transferFee" in ids:
            push(token, "%s: Token-2022 transfer fee" % sym,
                 "Every transfer may skim a fee. Confirm the fee size before moving size.")

    seen = set()
    unique = []
    for item in items:
        key = "%s:%s" % (item["mint"], item["title"])
        if key in seen:
            continue
        seen.add(key)
        unique.append(item)
    out = []
    for index, item in enumerate(unique[:8]):
        d = dict(item)
        d["rank"] = index + 1
        out.append(d)
    return out


def _plural(n):
    return "" if n == 1 else "s"


def build_kid_summary(lives, grade, exposure, tokens):
    high = len([t for t in tokens if t.get("bucket") == "high"])
    caution = len([t for t in tokens if t.get("bucket") == "caution"])
    if len(tokens) == 0:
        return ("This wallet has no priced tokens left after dust filtering. There is nothing risky to score, "
                "and nothing valuable to grade either.")
    if lives >= 9 and grade == "A":
        return ("This bag looks calm. Almost all of the value sits in established coins, and the cat still has "
                "all 9 lives. Grade %s." % grade)
    if high == 0 and caution > 0:
        return ("Most of the money looks okay, but %d coin%s need a closer look for thin pools or warning flags. "
                "The cat has %d of 9 lives left. Grade %s." % (caution, _plural(caution), lives, grade))
    if exposure["highPct"] >= 50:
        return ("More than half of this wallet's value sits in high-risk, rugged, or dead coins. The cat only has "
                "%d of 9 lives left. Grade %s. Check the red flags before you do anything else." % (lives, grade))
    from .jsnum import to_fixed
    return ("This wallet is a mixed bag: %d high-risk coin%s and %d caution coin%s. About %s%% of the value is in "
            "the danger zone. The cat has %d of 9 lives left. Grade %s."
            % (high, _plural(high), caution, _plural(caution), to_fixed(exposure["highPct"], 0), lives, grade))


def _cmp_flags(a, b):
    if a[1] != b[1]:
        return -1 if b[1] - a[1] < 0 else 1
    return locale_compare(a[0], b[0])


def top_risk_flags(tokens):
    counts = {}
    for token in tokens:
        for flag in token.get("flags", []):
            if flag.get("severity") == "info":
                continue
            counts[flag["label"]] = counts.get(flag["label"], 0) + 1
    entries = sorted(counts.items(), key=functools.cmp_to_key(_cmp_flags))
    return [("%s \u00d7%d" % (label, count)) if count > 1 else label for label, count in entries[:3]]


def now_iso():
    now = datetime.datetime.now(datetime.timezone.utc)
    return now.strftime("%Y-%m-%dT%H:%M:%S.") + "%03dZ" % (now.microsecond // 1000)


def assemble_scan_result(source, wallet, preset_id, preset_name, tokens, stats, notes=None, scanned_at=None):
    exposure = compute_exposure(tokens)
    lives = compute_lives_left(tokens, exposure)
    grade = grade_from_lives(lives, exposure)
    return {
        "source": source,
        "wallet": wallet,
        "presetId": preset_id,
        "presetName": preset_name,
        "scannedAt": scanned_at if scanned_at is not None else now_iso(),
        "tokens": tokens,
        "stats": stats,
        "exposure": exposure,
        "livesLeft": lives,
        "grade": grade,
        "valueAtRiskPct": value_at_risk_pct(exposure),
        "summary": build_kid_summary(lives, grade, exposure, tokens),
        "priorities": build_priorities(tokens),
        "topFlags": top_risk_flags(tokens),
        "notes": notes if notes is not None else [],
    }
