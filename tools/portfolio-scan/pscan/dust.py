"""Dust / spam filtering, port of portfolio-scan v3 web src/lib/dust.ts."""
import math
import re

from .constants import DUST_USD_THRESHOLD, ESTABLISHED_MINTS, MAX_SCAN_TOKENS, WRAPPED_SOL_MINT

_URL_RE = re.compile(r"https?://", re.ASCII)
_SPAM_WORD_RE = re.compile(r"\b(claim|airdrop|visit|www\.)\b", re.ASCII)


def _finite(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def holding_value_usd(amount, price_usd):
    if price_usd is None or not _finite(price_usd) or not _finite(amount):
        return None
    return amount * price_usd


def is_zero_balance(amount):
    return not _finite(amount) or amount <= 0


def drop_zero_balance_holdings(holdings):
    return [h for h in holdings if not is_zero_balance(h["amount"])]


def is_dust_holding(holding):
    if is_zero_balance(holding["amount"]):
        return True
    value = holding.get("valueUsd")
    if holding["mint"] == WRAPPED_SOL_MINT or holding.get("program") == "native":
        return value is not None and value < DUST_USD_THRESHOLD
    if holding["mint"] in ESTABLISHED_MINTS:
        return value is not None and value < DUST_USD_THRESHOLD
    if value is not None and value < DUST_USD_THRESHOLD:
        return True
    liq = holding.get("liquidityUsd")
    no_market = holding.get("priceUsd") is None and (liq is None or liq <= 0)
    if no_market and holding["amount"] < 1e-6:
        return True
    return False


def _js_lower(s):
    # JS toLowerCase is Unicode-aware; Python lower is close enough for these labels.
    return s.lower()


def is_spam_like(holding):
    label = _js_lower("%s %s" % (holding.get("symbol") or "", holding.get("name") or ""))
    if _URL_RE.search(label) or _SPAM_WORD_RE.search(label):
        return True
    if len(holding.get("symbol") or "") > 16:
        return True
    return False


def _sort_score(holding):
    if holding.get("valueUsd") is not None:
        return holding["valueUsd"]
    if holding.get("liquidityUsd") is not None:
        return holding["liquidityUsd"] * 0.0001
    return 0


def filter_dust_and_cap(holdings, max_tokens=MAX_SCAN_TOKENS):
    accounts_seen = len(holdings)
    non_zero = [h for h in holdings if not is_zero_balance(h["amount"])]
    skipped_dust = accounts_seen - len(non_zero)
    survivors = []
    for holding in non_zero:
        if is_dust_holding(holding) or is_spam_like(holding):
            skipped_dust += 1
            continue
        survivors.append(holding)
    survivors.sort(key=lambda h: -_sort_score(h))  # stable, like JS sort
    kept = survivors[:max_tokens]
    skipped_overflow = max(0, len(survivors) - len(kept))
    return {"kept": kept, "skippedDust": skipped_dust, "skippedOverflow": skipped_overflow,
            "accountsSeen": accounts_seen}
