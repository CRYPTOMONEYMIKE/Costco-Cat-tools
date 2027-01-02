"""Telegram rendering and command flow for Tokenomics Lab. Label-safe: no @ mentions, no clickable links."""
import re

from . import inputs as I
from .format import (format_pct, format_price, format_ratio, format_tokens, format_usd_exact)
from .math import analyze, sanitize_inputs
from .presets import PRESETS
from .summary import RISK_LABEL, float_sentence, kid_summary, technical_lines

ICON = "\U0001F9EA"
NFA = "NFA \u00b7 Research aid only. Not affiliated with Costco Wholesale."
LEVEL_ICON = {"healthy": "\U0001F7E2", "caution": "\U0001F7E1", "high": "\U0001F7E0", "extreme": "\U0001F534"}
DEMO_NAMES = [
    ("healthy", "healthy-fair-launch"),
    ("lowfloat", "low-float-unlock"),
    ("thin", "thin-lp-microcap"),
    ("insider", "bundled-insider"),
    ("custom", "custom"),
]


def _safe(text, limit=80):
    s = str(text if text is not None else "")
    s = "".join(ch for ch in s if ch.isprintable() or ch == " ")
    s = s.replace("@", "[@]")
    s = re.sub(r"(?i)\bhttps://", "hxxps://", s)
    s = re.sub(r"(?i)\bhttp://", "hxxp://", s)
    s = re.sub(r"(?i)\b(www\.)?([a-z0-9-]+)\.(com|io|ag|org|app|net|xyz|bot|example|so|fm)\b",
               lambda m: (m.group(1) or "") + m.group(2) + "[.]" + m.group(3), s)
    return s[:limit]


def blocked():
    return "\n".join([
        ICON + " STOP. That looks like a seed phrase or private key.",
        "",
        "Tokenomics Lab did not use it, did not save it, and did not send it anywhere.",
        "Never paste a seed phrase or private key into a chat, website, or checker.",
        "If this was a real seed, move funds to a new wallet from a trusted device.",
        "",
        "Tokenomics Lab only needs numbers: supply, price, pool liquidity, unlocks and holder %.",
        "",
        NFA,
    ])


def usage():
    return "\n".join([
        ICON + " Tokenomics Lab: FDV vs market cap, slippage and dilution check",
        "",
        "Type in a token's supply, price, pool liquidity, unlocks and top-holder share. The lab shows market cap "
        "vs FDV, how much a sell would move a constant-product pool, and 12-month unlock dilution.",
        "",
        "How to use:",
        "\u2022 /tokenomics demo \u2014 see the 5 built-in example tokens",
        "\u2022 /tokenomics demo healthy \u2014 run one example (healthy, lowfloat, thin, insider, custom)",
        "\u2022 /tokenomics circ=800M total=1B price=0.002 lp=400K top10=18 unlock=1 cliff=0 sell=500",
        "\u2022 /tokenomics healthy sell=5000 \u2014 start from an example and change some numbers",
        "\u2022 Or 8 numbers in this order: circulating, total, price, pool USD, top-10 %, monthly unlock %, "
        "next cliff %, your sell USD",
        "",
        "Fields: circ, total, price, mcap (sets the price from market cap), lp, top10, unlock, cliff, sell. "
        "k / m / b suffixes work (400K, 1B).",
        "",
        "Offline simulator. It does not look up live tokens, never connects a wallet, and never needs a seed phrase.",
        "Alias: /fdvlab",
        "",
        NFA,
    ])


def demos():
    lines = [ICON + " Tokenomics Lab demos (built-in examples, offline)", ""]
    for short, pid in DEMO_NAMES:
        p = I.preset_by_id(pid)
        a = analyze(p["inputs"])
        lines.append("%s /tokenomics demo %s \u2014 %s" % (LEVEL_ICON[a["riskLevel"]], short, p["name"]))
        lines.append("   %s Score %s/100. %s" % (RISK_LABEL[a["riskLevel"]], _n(a["riskScore"]), p["blurb"]))
    lines += ["", "Then try your own numbers: /tokenomics circ=800M total=1B price=0.002 lp=400K top10=18 "
              "unlock=1 cliff=0 sell=500", "", NFA]
    return "\n".join(lines)


def _n(x):
    from .jsnum import js_number_to_string
    return js_number_to_string(x)


def error_text(parsed):
    reason = parsed.get("reason")
    tok = _safe(parsed.get("token", ""))
    if reason == "address":
        msg = ("Tokenomics Lab is an offline simulator, so it does not look up a token address, ticker or link. "
               "Type the token's numbers instead, or try /tokenomics demo.")
    elif reason == "unknown-demo":
        msg = "Unknown demo \"%s\". Try /tokenomics demo to see the list." % tok
    elif reason == "unknown-field":
        msg = "Unknown field \"%s\". Fields: circ, total, price, mcap, lp, top10, unlock, cliff, sell." % tok
    elif reason == "bad-number":
        msg = "\" %s\" is not a number I can read. Example: lp=400K or price=0.002." % tok
    elif reason == "count":
        msg = ("Plain numbers must be exactly 8, in this order: circulating, total, price, pool USD, top-10 %%, "
               "monthly unlock %%, next cliff %%, your sell USD. I counted %d. Named fields also work: "
               "circ=800M total=1B price=0.002." % parsed.get("count", 0))
    elif reason == "mixed":
        msg = "Use either named fields (circ=800M total=1B ...) or 8 plain numbers, not both."
    elif reason == "mcap-no-circ":
        msg = "Market cap can set the price only when circulating supply is above zero."
    else:
        msg = "I didn't understand \"%s\". Try /tokenomics for how to use it, or /tokenomics demo." % tok
    return "\n".join([ICON + " " + msg, "", NFA])


def report(parsed):
    entered = parsed["inputs"]
    analysis = analyze(entered)
    base = I.preset_by_id(parsed["baseId"])
    if parsed["presetId"] == "custom" and parsed["baseId"] != "custom":
        name = "Custom Token (started from %s)" % base["name"]
    elif parsed["presetId"] == "custom":
        name = "Custom Token"
    else:
        name = I.preset_by_id(parsed["presetId"])["name"]
    kid = kid_summary(analysis, name)
    v = analysis["valuation"]
    inp = analysis["inputs"]
    you, whale, insiders = analysis["you"], analysis["whale"], analysis["insiders"]
    lines = [
        "%s Tokenomics Lab \u2014 %s" % (ICON, name),
        "",
        "%s %s (score %s/100)" % (LEVEL_ICON[analysis["riskLevel"]], kid["headline"], _n(analysis["riskScore"])),
        kid["body"],
        "",
        "Price: %s" % format_price(inp["price"]),
        "Circulating / total: %s / %s" % (format_tokens(inp["circulatingSupply"]), format_tokens(inp["totalSupply"])),
        "Market cap: %s" % format_usd_exact(v["marketCap"]),
        "FDV: %s" % format_usd_exact(v["fdv"]),
        "Float: %s \u00b7 FDV / market cap: %s" % (format_pct(v["floatRatio"] * 100, 2),
                                                  format_ratio(v["overhangMultiplier"])),
        "Pool liquidity: %s \u00b7 LP / market cap: %s" % (format_usd_exact(inp["poolLiquidityUsd"]),
                                                         format_pct(v["lpToMcap"] * 100, 2)),
        "Top-10 holders: %s" % format_pct(inp["top10HolderPct"], 1),
        "Monthly unlock: %s \u00b7 next cliff: %s" % (format_pct(inp["monthlyUnlockPct"], 2),
                                                     format_pct(inp["nextCliffPct"], 2)),
        "",
        "Exit check (fee-free constant-product pool):",
        "\u2022 Your sell %s \u2192 receive %s (impact %s)" % (
            format_usd_exact(inp["positionUsd"]), format_usd_exact(you["quoteOut"]),
            format_pct(you["priceImpactPct"], 2)),
        "\u2022 A 5%% whale sells \u2192 receive %s (impact %s)" % (
            format_usd_exact(whale["quoteOut"]), format_pct(whale["priceImpactPct"], 2)),
        "\u2022 Insiders dump 20%% of supply \u2192 receive %s (impact %s)" % (
            format_usd_exact(insiders["quoteOut"]), format_pct(insiders["priceImpactPct"], 2)),
    ]
    if not you["canExit"] and inp["positionUsd"] > 0:
        lines.append("\u2022 This sell cannot get cash out of the pool.")
    last = analysis["unlocks"][-1]
    lines += [
        "",
        "12-month unlocks: circulating %s \u2192 %s. Price to hold market cap flat: %s." % (
            format_tokens(analysis["unlocks"][0]["circulating"]), format_tokens(last["circulating"]),
            format_price(last["priceToHoldMcap"])),
    ]
    clean = sanitize_inputs(entered)
    if entered["totalSupply"] > 0 and entered["circulatingSupply"] > entered["totalSupply"]:
        lines += ["", "Note: circulating supply was higher than total supply, so the lab capped it at total supply."]
    if parsed.get("mcap") is not None:
        lines += ["", "Note: price was set from market cap %s / circulating supply." % format_usd_exact(parsed["mcap"])]
    lines += ["", "Tips:"]
    for tip in kid["tips"]:
        lines.append("\u2022 " + tip)
    lines += ["", "Technical:"]
    lines += technical_lines(analysis)
    lines += ["", "Offline simulator. Not a live token lookup.", "", NFA]
    _ = clean
    _ = float_sentence
    _ = PRESETS
    return "\n".join(lines)


def run(rest):
    """Return (text, secret_flag)."""
    parsed = I.parse_input(rest)
    kind = parsed["kind"]
    if kind == "secret":
        return blocked(), True
    if kind == "usage":
        return usage(), False
    if kind == "demos":
        return demos(), False
    if kind == "error":
        return error_text(parsed), False
    return report(parsed), False
