"""Risk classification, port of portfolio-scan v3 web src/lib/risk.ts."""
import re

from .constants import (DEAD_LP_USD, ESTABLISHED_MINTS, REGULATED_STABLE_MINTS, THIN_LP_USD,
                         TOKEN_2022_PROGRAM_ID, WRAPPED_SOL_MINT)
from .jsnum import js_round, to_fixed, to_locale_en_us
from .rugcheck import is_token_2022_program

_PULLED_RE = re.compile(r"lp.*(unlock|removed|pulled)|liquidity removed", re.IGNORECASE | re.ASCII)
_INSIDER_RE = re.compile(r"insider|top holder|holder concentration", re.IGNORECASE | re.ASCII)
_MUTABLE_RE = re.compile(r"mutable metadata", re.IGNORECASE | re.ASCII)


def _flag(fid, label, severity, detail):
    return {"id": fid, "label": label, "severity": severity, "detail": detail}


def _risks(rug):
    r = rug.get("risks") if rug else None
    return r if isinstance(r, list) else []


def _risk_join(r):
    return "%s %s" % (r.get("name") if r.get("name") is not None else "", r.get("description") if r.get("description") is not None else "")


def classify_holding(holding, market, rug):
    flags = []
    market_unresolved = bool(market) and market.get("resolved") is False
    confirmed_no_market = (bool(market) and market.get("resolved") is True and market.get("liquidityUsd") is None
                           and market.get("priceUsd") is None and holding.get("program") != "native")
    if confirmed_no_market:
        liquidity_usd = None
    else:
        liquidity_usd = market.get("liquidityUsd") if market and market.get("liquidityUsd") is not None else None
        if liquidity_usd is None and rug is not None and rug.get("totalMarketLiquidity") is not None:
            liquidity_usd = rug.get("totalMarketLiquidity")
    established = holding["mint"] in ESTABLISHED_MINTS or holding["mint"] == WRAPPED_SOL_MINT
    regulated_stable = holding["mint"] in REGULATED_STABLE_MINTS
    rug_program = rug.get("tokenProgram") if rug else None
    token2022 = (holding.get("program") == "token2022" or is_token_2022_program(rug_program)
                 or rug_program == TOKEN_2022_PROGRAM_ID)

    if not rug or not rug.get("available"):
        flags.append(_flag("rugcheckUnavailable", "RugCheck unavailable", "info",
                           "RugCheck did not return a report, so authority and LP-lock checks may be incomplete."))

    if market_unresolved:
        flags.append(_flag("unpriced", "Unpriced / rate-limited", "info",
                           "DexScreener omitted this mint from the batch or the lookup failed, so liquidity was not verified."))
    elif market and market.get("priceUsd") is None and holding.get("program") != "native":
        flags.append(_flag("priceUnavailable", "Price unavailable", "info",
                           "DexScreener had no Solana pair with this mint as the base token."))

    if rug and rug.get("rugged"):
        flags.append(_flag("rugged", "Rugged", "high", "RugCheck marked this token as rugged."))

    resolved_not_false = not (market and market.get("resolved") is False)
    dead = (not established and not market_unresolved and
            ((liquidity_usd is not None and liquidity_usd < DEAD_LP_USD) or
             (liquidity_usd is None and resolved_not_false and
              ((market is not None and market.get("priceUsd") is None) or market is None) and
              holding.get("program") != "native")))
    if dead:
        flags.append(_flag("dead", "Dead / no liquidity", "high",
                           "This coin has little or no tradable liquidity, so exiting may be impossible."))
    elif not market_unresolved and not established and liquidity_usd is not None and liquidity_usd < THIN_LP_USD:
        flags.append(_flag("thinLp", "Thin LP", "caution",
                           "Pool depth is about $%s, which is easy to move or drain."
                           % to_locale_en_us(js_round(liquidity_usd), 3)))

    if rug and rug.get("available") and rug.get("mintAuthority") and not regulated_stable:
        flags.append(_flag("mintAuthority", "Mint authority active", "high",
                           "Someone can still mint more tokens and dilute holders."))
    if rug and rug.get("available") and rug.get("freezeAuthority") and not regulated_stable:
        flags.append(_flag("freezeAuthority", "Freeze authority active", "high",
                           "Someone can freeze token accounts and block transfers."))

    unlocked = (rug and rug.get("available") and rug.get("lpLockedPct") is not None and rug.get("lpLockedPct") < 50
                and not established and (liquidity_usd is None or liquidity_usd < 250_000))
    if unlocked:
        flags.append(_flag("unlockedLp", "LP unlocked",
                           "high" if liquidity_usd is not None and liquidity_usd < THIN_LP_USD else "caution",
                           "Only %s%% of LP looks locked." % to_fixed(rug.get("lpLockedPct"), 1)))
    if any(_PULLED_RE.search(_risk_join(r)) for r in _risks(rug)):
        flags.append(_flag("pulledLp", "LP pulled or unlocked", "high",
                           "RugCheck flagged unlocked or removed liquidity."))

    if token2022:
        flags.append(_flag("token2022", "Token-2022", "caution",
                           "This mint uses the Token-2022 program, which can carry extra transfer controls."))
    fee = rug.get("transferFeeBps") if rug else None
    if fee:
        flags.append(_flag("transferFee", "Transfer fee", "high" if fee >= 500 else "caution",
                           "Token-2022 transfer fee is about %s%%." % to_fixed(fee / 100, 2)))
    if rug and rug.get("permanentDelegate"):
        flags.append(_flag("permanentDelegate", "Permanent delegate", "high",
                           "A permanent delegate can move or burn tokens from holder accounts."))
    if rug and rug.get("transferHook"):
        flags.append(_flag("transferHook", "Transfer hook", "high",
                           "A transfer hook program can intercept or block token transfers."))

    insider = False
    if rug:
        th, t10 = rug.get("topHolderPct"), rug.get("top10Pct")
        insider = ((th is not None and th >= 40) or (t10 is not None and t10 >= 80) or
                   any(_INSIDER_RE.search(_risk_join(r)) for r in _risks(rug)))
    if insider and not established:
        flags.append(_flag("insiderConcentration", "Insider concentration", "high",
                           "A few wallets hold a large share of supply and can dump on everyone else."))

    if any(_MUTABLE_RE.search(r.get("name") if r.get("name") is not None else "") for r in _risks(rug)):
        flags.append(_flag("mutableMetadata", "Mutable metadata", "info",
                           "Token name and image can still be changed by the metadata owner."))

    high = any(f["severity"] == "high" for f in flags)
    caution = any(f["severity"] == "caution" for f in flags)
    bucket = "safe"
    if high:
        bucket = "high"
    elif caution:
        bucket = "caution"
    elif (not established and rug and rug.get("scoreNormalised") is not None and rug.get("scoreNormalised") >= 40):
        bucket = "caution"

    if (established and not (rug and rug.get("rugged"))
            and not any(f["id"] in ("mintAuthority", "freezeAuthority") for f in flags)):
        bucket = "caution" if any(f["severity"] == "high" for f in flags) else "safe"

    reasons = [f["label"] for f in flags if f["severity"] != "info"]
    if len(reasons) == 0:
        reasons.append("Established market with no critical flags" if established else "No critical rug flags detected")

    return {"bucket": bucket, "flags": flags, "reasons": reasons, "liquidityUsd": liquidity_usd}
