"""Risk scoring (faithful port of wallet-radar web lib/score.ts + types.ts chain labels)."""

EVM_CHAINS = [("1", "Ethereum"), ("8453", "Base"), ("42161", "Arbitrum"), ("56", "BSC"), ("137", "Polygon")]
EVM_CHAIN_IDS = {c for c, _ in EVM_CHAINS}


def chain_label_for(kind, chain_id=None):
    if kind == "solana":
        return "Solana"
    for cid, label in EVM_CHAINS:
        if cid == chain_id:
            return label
    return "Ethereum"


def grade_for_score(score):
    if score >= 90:
        return "A"
    if score >= 80:
        return "B"
    if score >= 70:
        return "C"
    if score >= 55:
        return "D"
    return "F"


def score_findings(findings):
    score = 100
    for finding in findings:
        sev = finding.get("severity")
        if sev == "danger":
            score -= 22
        elif sev == "caution":
            score -= 10
        else:
            score -= 1
    score = max(0, min(100, score))
    return {"score": score, "grade": grade_for_score(score)}


def count_risky_delegates(findings):
    return sum(1 for f in findings if str(f.get("id", "")).startswith(("sol-delegate", "sol-perm", "sol-close")))


def count_risky_approvals(findings):
    return sum(1 for f in findings if str(f.get("id", "")).startswith("evm-"))


def apply_score(result):
    s = score_findings(result["findings"])
    out = dict(result)
    out["score"] = s["score"]
    out["grade"] = s["grade"]
    out["riskyDelegateCount"] = count_risky_delegates(result["findings"])
    out["riskyApprovalCount"] = count_risky_approvals(result["findings"])
    return out


_BIGINT_RE = __import__("re").compile(r"^[+-]?(?:0[xX][0-9a-fA-F]+|0[oO][0-7]+|0[bB][01]+|[0-9]+)$")


def _js_bigint(raw):
    """JavaScript BigInt(string) semantics for the strings GoPlus returns, or None when it would throw."""
    s = raw.strip(" \t\n\r\u00a0\ufeff")
    if s == "":
        return 0
    if not _BIGINT_RE.match(s):
        return None
    sign = -1 if s.startswith("-") else 1
    body = s[1:] if s[:1] in "+-" else s
    if body[:2].lower() in ("0x", "0o", "0b"):
        if s[:1] in "+-":
            return None
        return int(body, 0)
    return sign * int(body, 10)


def _js_number_string(x):  # noqa: D401
    """JavaScript String(number) for finite doubles (shortest round-trip, exponent form outside 1e-6..1e21)."""
    import math
    if math.isnan(x):
        return "NaN"
    if math.isinf(x):
        return "Infinity" if x > 0 else "-Infinity"
    r = repr(float(x))
    if "e" in r:
        mant, exp = r.split("e")
        e = int(exp)
        if -7 < e < 21:
            from decimal import Decimal
            r = format(Decimal(r), "f")
        else:
            mant = mant[:-2] if mant.endswith(".0") else mant
            return "%se%s%d" % (mant, "+" if e >= 0 else "-", abs(e))
    if r.endswith(".0"):
        r = r[:-2]
    return r


def is_unlimited_amount(amount):
    if amount is None:
        return False
    if isinstance(amount, bool):
        raw = "true" if amount else "false"
    elif isinstance(amount, float):
        raw = _js_number_string(amount)
    elif isinstance(amount, int):
        raw = _js_number_string(float(amount))
    else:
        raw = str(amount)
    raw = raw.strip().lower()
    if not raw:
        return False
    if raw in ("unlimited", "infinite") or "unlimited" in raw:
        return True
    if raw in ("max", "max_uint256"):
        return True
    value = _js_bigint(raw)
    if value is not None:
        max_uint256 = (1 << 256) - 1
        near_max = max_uint256 - 10 ** 18
        return value >= near_max
    try:
        numeric = float(raw)
    except ValueError:
        return False
    return numeric == numeric and numeric not in (float("inf"), float("-inf")) and numeric >= 1e30
