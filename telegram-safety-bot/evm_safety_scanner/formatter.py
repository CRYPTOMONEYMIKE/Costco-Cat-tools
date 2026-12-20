"""Telegram-ready plain-text formatter for /evm results.

Layout (Mike's Dec 18 2026 post rule): plain 13-year-old summary at the top in Mike's voice with
3+ emojis and a clear verdict badge, then Technical Details below, then NFA.
"""
from datetime import datetime

from .scanner import CHAINS, EvmScanResult, short

DOT = {"green": "🟢", "yellow": "🟡", "red": "🔴"}
NFA = "Read-only public data from GoPlus and DexScreener. 🛡️ Not financial advice (NFA), always DYOR. 🐈"
DIVIDER = "── Technical Details (GoPlus Security + DexScreener) ──"

USAGE = (
    "🔎 EVM Safety Check 🛡️\n"
    "Send a token's 0x address and I'll check it for danger signs.\n\n"
    "👉 How to use it:\n"
    "• /evm 0x1234…abcd  (I find the chain for you)\n"
    "• /evm base 0x1234…abcd\n"
    "• /evm eth 0x…  ·  /evm bsc 0x…  ·  /evm arb 0x…\n\n"
    "🧭 Chains I can check: Ethereum, Base, BSC and Arbitrum.\n"
    "💡 Solana tokens use /scan <CA> instead.\n\n"
    + NFA
)


def _pct(v):
    if v is None:
        return "not reported"
    s = ("%.2f" % v).rstrip("0").rstrip(".")
    return (s or "0") + "%"


def _usd(v):
    if v is None:
        return "not reported"
    if v >= 1:
        return "$" + format(v, ",.2f")
    return "$" + ("%.10f" % v).rstrip("0").rstrip(".")


def _yesno(v, yes="Yes", no="No"):
    if v is True:
        return yes
    if v is False:
        return no
    return "not reported"


def _age(days):
    if days is None:
        return "not reported"
    if days < 1:
        return "%d hours" % int(days * 24)
    if days < 60:
        return "%d days" % int(days)
    if days < 730:
        return "%.1f months" % (days / 30.44)
    return "%.1f years" % (days / 365.25)


def _clean_label(s, n=24):
    """Token names are attacker-controlled: strip links/@ and trim."""
    import re
    s = str(s or "").strip()
    s = re.sub(r"(?i)(https?://|www\.|t\.me/)\S*", "", s).replace("@", "")
    s = re.sub(r"[<>&]", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    # Phase 10A review fix: token names are attacker-controlled; never let them put banned words in bot output.
    from .safety_words import BANNED_WORDS
    for w in BANNED_WORDS:
        s = re.sub(re.escape(w), lambda m: m.group(0)[0] + "*" * (len(m.group(0)) - 1), s, flags=re.I)
    s = re.sub(r"(?i)(private[ _-]?key|seed phrase)", "[hidden]", s)
    return s[:n] if s else "?"


def _plain_summary(res):
    name = _clean_label(res.token_symbol or res.token_name)
    chain = res.chain_name or "an EVM chain"
    lines = []
    if res.status == "red":
        lines.append("🚨 Stop and look closely! %s on %s tripped %d big danger sign%s. 🛑"
                     % (name, chain, len(res.red_flags), "" if len(res.red_flags) == 1 else "s"))
        lines.append("😬 Here's the big stuff:")
        for f in res.red_flags[:4]:
            lines.append("• 🔴 " + f)
        lines.append("👀 Read the details below before you touch it.")
    elif res.status == "yellow":
        if res.partial and not res.security:
            lines.append("🤔 I couldn't finish this check on %s, so I won't call it safe. 🟡" % chain)
        elif res.partial:
            lines.append("🤔 Heads up! Some of the data for %s on %s didn't load, so this check is only partial. "
                         "I'm keeping it yellow, not green. 🟡" % (name, chain))
        else:
            lines.append("🤔 Careful! %s on %s has %d warning sign%s worth reading. 🟡"
                         % (name, chain, len(res.yellow_flags), "" if len(res.yellow_flags) == 1 else "s"))
        shown = res.yellow_flags[:3]
        if shown:
            lines.append("👀 What stood out:")
            for f in shown:
                lines.append("• 🟡 " + f)
        for n in res.notes[:2]:
            lines.append("• ℹ️ " + n)
    else:
        lines.append("✅ Good news! %s on %s passed the checks I could run, with no big danger signs. 🟢" % (name, chain))
        lines.append("🙌 Still, no check is perfect, so double-check before you buy anything. 👀")
    return lines


def format_evm_result(res):
    """Format an EvmScanResult as Telegram plain text."""
    if not isinstance(res, EvmScanResult):
        return USAGE
    if res.error and not res.ok:
        lines = ["🔎 EVM Safety Check 🛡️", "🟡 Status: CHECK NOT RUN" if res.error_kind in
                 ("invalid_address", "unknown_chain", "secret_like_input") else "🟡 Status: CHECK INCOMPLETE", ""]
        lines.append(("🛑 " if res.error_kind == "secret_like_input" else "😕 ") + res.error + " 🙏")
        if res.error_kind not in ("secret_like_input",):
            lines += ["", "👉 Try: /evm 0x… or /evm base 0x… (also eth, bsc, arb)"]
        lines += ["", NFA]
        return "\n".join(lines)

    dot = DOT.get(res.status, "🟡")
    title_name = _clean_label(res.token_symbol or res.token_name)
    lines = [
        "🔎 EVM Safety Check: %s on %s 🛡️" % (title_name, res.chain_name or "?"),
        "%s Status: %s" % (dot, res.verdict),
        "",
    ]
    lines += _plain_summary(res)
    lines += ["", DIVIDER]
    sec, mk = res.security or {}, res.market or {}
    lines.append("• Address: %s" % res.address)
    src = {"hint": "your chain hint", "dexscreener": "auto-detected from DexScreener",
           "goplus_probe": "auto-detected from GoPlus"}.get(res.chain_source, "unknown")
    lines.append("• Chain: %s (chain id %s, %s)" % (res.chain_name, res.chain_id, src))
    if res.token_name or res.token_symbol:
        lines.append("• Token: %s (%s)" % (_clean_label(res.token_name, 40), _clean_label(res.token_symbol)))

    if sec:
        lines.append("")
        lines.append("🍯 Honeypot & trading blocks:")
        lines.append("• Honeypot: %s · Can't buy: %s · Can't sell all: %s" % (
            _yesno(sec.get("is_honeypot")), _yesno(sec.get("cannot_buy")), _yesno(sec.get("cannot_sell_all"))))
        lines.append("• Trading cooldown: %s · Transfers pausable: %s · Blacklist: %s · Tax changeable: %s" % (
            _yesno(sec.get("trading_cooldown")), _yesno(sec.get("transfer_pausable")),
            _yesno(sec.get("is_blacklisted")), _yesno(sec.get("slippage_modifiable"))))
        lines.append("💸 Taxes: buy %s · sell %s · transfer %s" % (
            _pct(sec.get("buy_tax_pct")), _pct(sec.get("sell_tax_pct")), _pct(sec.get("transfer_tax_pct"))))
        lines.append("")
        lines.append("📜 Contract & owner:")
        lines.append("• Mintable: %s · Proxy: %s · Open source: %s · Self-destruct: %s" % (
            _yesno(sec.get("is_mintable")), _yesno(sec.get("is_proxy")), _yesno(sec.get("is_open_source")),
            _yesno(sec.get("selfdestruct"))))
        lines.append("• Hidden owner: %s · Can take back ownership: %s · Owner can change balances: %s" % (
            _yesno(sec.get("hidden_owner")), _yesno(sec.get("can_take_back_ownership")),
            _yesno(sec.get("owner_change_balance"))))
        owner = sec.get("owner_address")
        if owner:
            if sec.get("owner_renounced"):
                lines.append("• Owner: %s (burn/zero address, so ownership looks renounced)" % short(owner))
            else:
                lines.append("• Owner: %s (still active)" % short(owner))
        else:
            lines.append("• Owner: not reported")
        lines.append("")
        lines.append("🔒 Liquidity & holders:")
        if sec.get("lp_locked_or_burned_pct") is not None:
            lines.append("• LP locked or burned: %s (locked %s · burned %s) · LP holders: %s" % (
                _pct(sec.get("lp_locked_or_burned_pct")), _pct(sec.get("lp_locked_pct")),
                _pct(sec.get("lp_burned_pct")), sec.get("lp_holder_count") if sec.get("lp_holder_count") is not None else "not reported"))
        else:
            lines.append("• LP locked or burned: not reported · LP holders: %s" % (
                sec.get("lp_holder_count") if sec.get("lp_holder_count") is not None else "not reported"))
        top = _pct(sec.get("top_holder_pct"))
        if sec.get("top_holder_address"):
            top += " (%s%s)" % (short(sec.get("top_holder_address")),
                                ", contract" if sec.get("top_holder_is_contract") else "")
        lines.append("• Top holder: %s · Holders: %s" % (
            top, format(sec["holder_count"], ",") if sec.get("holder_count") is not None else "not reported"))
    else:
        lines.append("")
        lines.append("📜 GoPlus security data: unavailable for this check.")

    lines.append("")
    lines.append("📈 Market (DexScreener):")
    if mk:
        lines.append("• DEX: %s%s · Price: %s" % (mk.get("dex") or "not reported",
                                                   (" / " + _clean_label(mk.get("quote_symbol"), 12)) if mk.get("quote_symbol") else "",
                                                   _usd(mk.get("price_usd"))))
        lines.append("• Liquidity: %s · 24h volume: %s · Pair age: %s" % (
            _usd(mk.get("liquidity_usd")), _usd(mk.get("volume_24h_usd")), _age(mk.get("pair_age_days"))))
    else:
        lines.append("• No market data loaded for this check.")

    flagged = [("🔴", f) for f in res.red_flags] + [("🟡", f) for f in res.yellow_flags]
    if flagged:
        lines.append("")
        lines.append("🚩 All flags:")
        for d, f in flagged:
            lines.append("• %s %s" % (d, f))
    if res.notes:
        lines.append("")
        lines.append("ℹ️ Data notes:")
        for n in res.notes:
            lines.append("• " + n)
    if res.info:
        lines.append("")
        lines.append("🧭 Chain notes:")
        for n in res.info:
            lines.append("• " + n)
    lines.append("")
    lines.append("• Rules: 🔴 honeypot, can't sell, self-destruct, owner edits balances, tax 25%+ · "
                 "🟡 tax 5–25%, mintable, proxy, closed source, LP under 50% locked/burned, top holder 20%+, "
                 "or any missing/failed data · 🟢 none of those and all data loaded")
    when = datetime.fromtimestamp(res.checked_at or 0).astimezone().strftime("%b %d, %Y %I:%M %p %Z") if res.checked_at else "?"
    lines.append("• Checked: %s%s" % (when, " (saved result from the last 10 min)" if res.cached else ""))
    lines.append("")
    lines.append(NFA)
    return "\n".join(lines)
