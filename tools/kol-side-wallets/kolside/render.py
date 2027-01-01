"""Plain-English output for KOL Side-Wallet Finder. Label-safe: no @ mentions."""
import datetime
from zoneinfo import ZoneInfo

# Mike is in Vancouver. Since November 2026, America/Vancouver stays at UTC-7 year-round.
PACIFIC = ZoneInfo("America/Vancouver")
TELEGRAM_MAX_LEN = 4000

NFA = "NFA. Read-only research. Not financial advice."
ICON = "\U0001F50E"
DISCLAIMER = ("These are evidence-based leads, not proof of ownership. A direct transfer shows two wallets moved "
              "SOL or tokens between them. It does not show who controls either wallet. Payments, friends, services "
              "and bots can all send transfers.")
LIMITS = ("Recent and cached transactions are checked through public Solana RPC; older history may not be available. DEX swaps, mass airdrops, dust, "
          "exchanges and program accounts are filtered out. Exchange deposit addresses are not labelled, so a few can slip through.")


def short(a):
    a = str(a or "")
    return a if len(a) < 12 else "%s\u2026%s" % (a[:4], a[-4:])


def when(ts):
    if not ts:
        return "time unknown"
    try:
        return datetime.datetime.fromtimestamp(int(ts), PACIFIC).strftime("%b %d %Y %I:%M %p") + " PT"
    except (ValueError, OSError, OverflowError):
        return "time unknown"


def amount(t):
    v = t.get("amount") or 0
    s = ("%.4f" % v).rstrip("0").rstrip(".") if v < 1000 else "{:,.0f}".format(v)
    return "%s %s" % (s, t.get("asset"))


def usage(registry_size=None):
    n = "" if registry_size is None else " (%d caller wallets on file)" % registry_size
    return "\n".join([
        ICON + " KOL Side-Wallet Finder: which other wallets does this caller send SOL or tokens to, or get them from?",
        "",
        "Give a caller handle or a public wallet" + n + ". It reads recent on-chain transfers and lists other wallets "
        "linked by direct SOL or token transfers, with the transactions behind each link.",
        "",
        "How to use:",
        "\u2022 python3 cli.py <caller handle>",
        "\u2022 python3 cli.py <public wallet>  (a Solscan, GMGN or pump.fun profile link works too)",
        "\u2022 python3 cli.py list   (show the caller wallets on file)",
        "\u2022 add --json for the full data",
        "\u2022 add --show-spam to show unsolicited incoming token transfers",
        "\u2022 add --no-cache to neither read nor save cached transactions",
        "",
        "Read-only: no wallet connect, nothing is signed, and it never asks for keys.",
        "Never paste a seed phrase or private key.",
        "",
        DISCLAIMER,
        "",
        NFA,
    ])


def render_list(reg):
    lines = [ICON + " Caller wallets on file: %d" % len(reg.get("wallets", [])), ""]
    for e in reg.get("wallets", []):
        x = (" | X: " + ", ".join(e.get("x_handles") or [])) if e.get("x_handles") else ""
        lines.append("%s  %s%s" % (", ".join(e.get("handles", [])), e.get("wallet"), x))
    lines += ["", "Source: dethective KOLlector copytrader board snapshots in redflags/weekly_copytrader. "
              "Third-party attribution, not proof of who controls a wallet."]
    return "\n".join(lines)


def render(res, telegram=False, tx_limit=None, max_leads=None):
    if not res.get("ok"):
        if res.get("kind") == "empty":
            return usage()
        return res.get("message") or usage()
    out = []
    for r in res["results"]:
        entry = r.get("entry")
        if entry:
            who = ", ".join(entry.get("handles", []))
            head = "%s Caller %s, wallet %s" % (ICON, who, r["wallet"])
        else:
            head = "%s Wallet %s (not in our caller wallet list)" % (ICON, r["wallet"])
        out.append(head)
        if entry:
            srcs = sorted({s["file"] for s in entry.get("sources", [])})
            if telegram:
                out.append("Listed as a caller wallet by: dethective KOLlector board (%d saved snapshot%s)."
                           % (len(srcs), "" if len(srcs) == 1 else "s"))
            else:
                out.append("Listed as a caller wallet by: dethective KOLlector board, saved in " + ", ".join(srcs))
        if r.get("error"):
            out += ["", r["error"], ""]
            continue
        st = r["stats"]
        leads = r["leads"]
        out.append("")
        if leads:
            out.append("Found %d linked wallet%s (leads only):" % (len(leads), "" if len(leads) == 1 else "s"))
        else:
            out.append("No linked wallets found in the transactions checked.")
        shown = leads if max_leads is None else leads[:max_leads]
        for i, l in enumerate(shown, 1):
            extra = " | also a listed caller wallet: " + l["also_listed_caller"] if l.get("also_listed_caller") else ""
            out.append("")
            out.append("%d. %s  [%s]%s" % (i, l["wallet"], l["strength"], extra))
            out.append("   %s. %s. In: %d, out: %d." % (l["label"], l["why"], l["in"], l["out"]))
            transfers = l["transfers"] if tx_limit is None else l["transfers"][:tx_limit]
            for t in transfers:
                arrow = "caller wallet -> this wallet" if t["direction"] == "out" else "this wallet -> caller wallet"
                out.append("   \u2022 %s: %s, %s" % (when(t.get("block_time")), amount(t), arrow))
                if telegram:
                    out.append("     https://solscan.io/tx/%s" % t["signature"])
                else:
                    out.append("     tx %s" % t["signature"])
            if l["transfers_total"] > len(transfers):
                out.append("   \u2022 %d more transfer(s) not shown" % (l["transfers_total"] - len(transfers)))
        omitted = max(0, len(leads) - len(shown))
        if telegram and shown:
            omitted += max(0, (st.get("leads_found", len(leads)) or 0) - len(leads))
        if omitted:
            out += ["", "%d more linked wallet(s) not shown to keep this message short." % omitted]
        out.append("")
        span = ""
        if st.get("newest_block_time") and st.get("oldest_block_time"):
            span = " from %s back to %s" % (when(st["newest_block_time"]), when(st["oldest_block_time"]))
        n_tx = st.get("transactions_read", 0)
        out.append("Checked %d recent transaction%s%s. Scanned %d signatures. Skipped: %d swaps, %d mass airdrops/payouts, %d dust, %d failed, %d other program calls."
                   % (n_tx, "" if n_tx == 1 else "s", span, st.get("signatures_seen", 0), st.get("swap_skipped", 0),
                      st.get("mass_distribution_skipped", 0), st.get("dust_skipped", 0), st.get("failed_skipped", 0),
                      st.get("other_program_skipped", 0)))
        exc = st.get("excluded_counterparties") or {}
        if exc:
            out.append("Filtered out: " + ", ".join("%d %s" % (v, k) for k, v in sorted(exc.items())))
        if st.get("mode") == "deep":
            out.append("Reused %d cached transaction(s); fetched %d new one(s)."
                       % (st.get("cached_transactions", 0), st.get("fetched_transactions", 0)))
        hidden = st.get("hidden_unsolicited_transfers", 0)
        if hidden:
            hint = ('Tap "Show hidden tokens" or use /sidewallets_all to see them.' if telegram
                    else "Available with --show-spam in the command line.")
            out.append("Hidden: %d incoming token transfer(s) from %d wallet(s), not signed by the caller wallet; often spam. %s"
                       % (hidden, st.get("hidden_unsolicited_wallets", 0), hint))
        if st.get("cache_warning"):
            out.append(st["cache_warning"])
        if st.get("unavailable_transactions"):
            out.append("%d transaction(s) could not be read from the public RPC nodes." % st["unavailable_transactions"])
        if st.get("partial"):
            out.append("Partial result: %s. Treat this as a floor." % st.get("partial_reason"))
        out.append("")
    out += [DISCLAIMER, LIMITS, "", NFA]
    return "\n".join(out)


def utf16_len(text):
    return len(text.encode("utf-16-le")) // 2


def _shorten(text, limit):
    text = str(text)
    if utf16_len(text) <= limit:
        return text
    kept = []
    size = 0
    for ch in text:
        n = 2 if ord(ch) > 0xFFFF else 1
        if size + n > max(0, limit - 1):
            break
        kept.append(ch)
        size += n
    return "".join(kept) + "\u2026"


def render_telegram(res, max_len=TELEGRAM_MAX_LEN):
    """One plain-text Telegram message, measured in UTF-16 units, always with the disclaimer."""
    max_len = min(int(max_len), TELEGRAM_MAX_LEN)
    footer = DISCLAIMER + "\n\n" + NFA
    if max_len < utf16_len(footer) + 40:
        raise ValueError("max_len is too small for the disclaimer")

    if not res.get("ok"):
        text = render(res)
        if utf16_len(text) <= max_len:
            return text
        return _shorten(text, max_len - utf16_len(footer) - 2) + "\n\n" + footer

    for tx_limit, max_leads in ((2, 15), (1, 15), (1, 10), (1, 7), (1, 5),
                                (1, 3), (1, 2), (1, 1), (1, 0)):
        text = render(res, telegram=True, tx_limit=tx_limit, max_leads=max_leads)
        if utf16_len(text) <= max_len:
            return text

    # Extremely long metadata or several wallets: retain a shortened body and the full disclaimer.
    # Drop lines rather than cutting a transaction link into a different, misleading link.
    budget = max_len - utf16_len(footer) - 80
    kept = []
    for line in text.splitlines():
        if utf16_len("\n".join(kept + [line])) > budget:
            break
        kept.append(line)
    return "\n".join(kept).rstrip() + "\n\nSome details were left out to keep this message short.\n\n" + footer
