"""Telegram text rendering for Volume X-Ray. Label-safe: no @ mentions, no links."""
from .fmt import format_pct, format_usd, js_round, safe_text, short_address

HEAD = "\U0001F52C VOLUME X-RAY"
NFA = "Read-only educational volume check. Not financial advice."
VERDICT_EMOJI = {"organic": "\u2705", "mixed": "\U0001F7E1", "wash": "\U0001F534", "insufficient": "\u26AA"}
SEV = {"low": "\U0001F7E2", "medium": "\U0001F7E1", "high": "\U0001F534"}


def usage():
    return "\n".join([
        HEAD, "",
        "See if a Solana token's trading volume looks real or fake (wash-traded) by bots.", "",
        "How to use:",
        "\u2022 /vol <token mint> \u2014 paste the public mint (DexScreener or Solscan links work)",
        "\u2022 /vol <ticker> \u2014 e.g. /vol BONK (picks the verified Solana token with that ticker)",
        "\u2022 /vol demo wash | /vol demo mixed | /vol demo organic \u2014 see sample tapes",
        "Aliases: /volxray, /wash", "",
        "It reads the last 300 trades of the top pool and runs 6 checks: unique wallets, top-wallet concentration, "
        "ping-pong buy/sell loops, copy-paste trade sizes, buy/sell balance, and 24h volume vs liquidity.", "",
        "Public token addresses only. Never paste a seed phrase or private key.", "", NFA])


def scenario_list():
    return "\n".join([HEAD + " \u2014 demo tapes", "",
                       "\u2022 /vol demo wash \u2014 classic volume-bot wash loop",
                       "\u2022 /vol demo mixed \u2014 mixed launch hype",
                       "\u2022 /vol demo organic \u2014 healthy organic tape", "",
                       "These are made-up sample tapes, not real tokens.", "", NFA])


def _bar(score, width=10):
    filled = max(0, min(width, js_round(score / 100 * width)))
    return "\u25B0" * filled + "\u25B1" * (width - filled)


def render_result(res):
    r = res["result"]
    m = r.get("market") or {}
    lines = []
    if res.get("scenario"):
        lines.append(HEAD + " \u2014 DEMO: " + safe_text(r.get("scenarioName"), 48))
        lines.append("(" + safe_text(r.get("scenarioBlurb"), 120) + " Made-up sample tape, not a real token.)")
    else:
        sym = safe_text(m.get("tokenSymbol"), 16).lstrip("$")
        name = safe_text(m.get("tokenName"), 40)
        lines.append("%s \u2014 $%s (%s)" % (HEAD, sym, name))
        lines.append("Mint: %s" % (r.get("tokenAddress") or "?"))
        pool_bits = [safe_text(m.get("dexId"), 20), "pool " + short_address(m.get("pairAddress"), 4, 4)]
        if m.get("chainId") and m.get("chainId") != "solana":
            pool_bits.insert(0, "chain " + safe_text(m.get("chainId"), 16))
        lines.append("Top pool: " + ", ".join(pool_bits))
        if res.get("poolMode"):
            lines.append("(You pasted a pool address, so this pool's trades were checked.)")
        tk = res.get("ticker")
        if tk:
            picked = tk.get("picked") or {}
            how = "Jupiter-verified token with this ticker" if picked.get("verified") else "most-traded Solana token with this ticker"
            lines.append("Ticker %s matched this mint (%s)." % (safe_text(tk["ticker"], 20), how))
            if tk.get("others"):
                others = "; ".join("$%s %s%s" % (safe_text(o["symbol"], 12).lstrip("$"), short_address(o["mint"], 4, 4),
                                                   " (verified)" if o.get("verified") else "")
                                   for o in tk["others"])
                lines.append("Other Solana tokens with this ticker: %s. Paste the exact mint to check one of those."
                             % others)
    lines.append("")
    if r["verdict"] == "insufficient":
        lines.append("%s %s" % (VERDICT_EMOJI["insufficient"], r["verdictLabel"]))
    else:
        lines.append("%s %s \u2014 Organic Score %d/100" % (VERDICT_EMOJI.get(r["verdict"], ""), r["verdictLabel"],
                                                         js_round(r["organicScore"])))
    lines.append(r["plainEnglish"])
    if r.get("limitedTape") and r["tradeCount"] > 0 and r["verdict"] != "insufficient":
        lines.append("\u2139\uFE0F Limited tape: fewer than 25 recent trades came back, so treat this as a first look.")
    if res.get("tradesFailed"):
        lines.append("\u2139\uFE0F The recent-trades feed did not answer, so the trade checks could not run. "
                     "Try again in a minute.")
    lines.append("")
    lines.append("Market: liquidity %s \u00b7 24h volume %s \u00b7 24h txns %d buys / %d sells" % (
        format_usd(m.get("liquidityUsd")), format_usd((m.get("volume") or {}).get("h24")),
        ((m.get("txns") or {}).get("h24") or {}).get("buys", 0), ((m.get("txns") or {}).get("h24") or {}).get("sells", 0)))
    if r["tradeCount"]:
        lines.append("Tape checked: last %d trades from %d wallet%s \u00b7 buys %s" % (
            r["tradeCount"], r["uniqueWallets"], "" if r["uniqueWallets"] == 1 else "s", format_pct(r["buyShare"])))
    lines.append("")
    lines.append("The 6 checks (higher = more organic):")
    for s in r["signals"]:
        lines.append("%s %s: %d/100 \u2014 %s" % (SEV.get(s["severity"], ""), s["name"], js_round(s["organicScore"]),
                                                s["summary"]))
    top = [t for t in r.get("traders", [])][:3]
    if top and r["tradeCount"]:
        lines.append("")
        lines.append("Busiest wallets:")
        for i, t in enumerate(top, 1):
            lines.append("%d. %s \u2014 %d trades (%s), %s of volume, %d buys / %d sells%s" % (
                i, short_address(t["wallet"], 4, 4), t["trades"], format_pct(t["tradeShare"]),
                format_pct(t["volumeShare"]), t["buys"], t["sells"], ", ping-pong loops" if t["pingPong"] else ""))
    spikes = [b for b in r.get("histogram", []) if b.get("spike")]
    if spikes:
        lines.append("")
        lines.append("\U0001F4CF Size spike: %s" % "; ".join("%d trades around %s" % (b["count"], b["label"])
                                                          for b in spikes[:3]))
    lines.append("")
    lines.append("Tip: wash traders buy and sell to themselves to fake hype. A busy chart is not the same as real "
                 "buyers. Pair this with /check for mint, freeze and holder risks.")
    lines.append("")
    lines.append(NFA)
    return "\n".join(lines)


def render(res):
    kind = res.get("kind")
    if kind == "usage":
        return usage()
    if kind == "scenario-list":
        return scenario_list()
    if kind == "result":
        return render_result(res)
    if kind == "secret-blocked":
        return HEAD + "\n\n\U0001F6D1 " + res.get("reason", "") + "\n\n" + NFA
    if kind == "bad-input":
        return HEAD + "\n\n" + res.get("reason", "") + "\n\n" + usage().split("\n", 2)[2]
    if kind == "ticker-not-found":
        return (HEAD + "\n\nNo Solana token with the ticker %s showed up in the search. Tickers can be copied, so "
                "pasting the exact mint is always safest.\n\n%s" % (safe_text(res.get("ticker"), 20), NFA))
    if kind == "not-found":
        return (HEAD + "\n\nNo trading pool was found for %s. It may be brand new, not trading yet, or mistyped.\n\n%s"
                % (short_address(res.get("address") or "", 6, 6), NFA))
    if kind == "unavailable":
        return (HEAD + "\n\nThe %s source did not answer right now, so no verdict was made. Please try again in a "
                "minute.\n\n%s" % (res.get("what", "market data"), NFA))
    return HEAD + "\n\nCouldn't run Volume X-Ray right now. Please try again shortly.\n\n" + NFA


_ = _bar
