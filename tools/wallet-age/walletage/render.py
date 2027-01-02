"""Plain-English output for Wallet Age & Funder Check (v2)."""
import datetime
from zoneinfo import ZoneInfo

ICON = "\U0001F9EC"
NFA = "\u26A0\uFE0F NFA. Information only, from free public data. Age and funder are clues, not proof. Never share your seed phrase."
PT = ZoneInfo("America/Los_Angeles")


def short(a):
    a = str(a or "")
    return a if len(a) < 12 else a[:4] + "\u2026" + a[-4:]


def when(ts):
    if not ts:
        return "unknown"
    d = datetime.datetime.fromtimestamp(float(ts), PT)
    return d.strftime("%b %-d, %Y %-I:%M %p") + " PT"


def _n(v, unit):
    return "%d %s%s" % (v, unit, "" if v == 1 else "s")


def age_words(d):
    if d is None:
        return "unknown age"
    mins = round(d * 1440)
    if mins < 60:
        return _n(max(1, mins), "minute") + " old"
    hours = round(d * 24)
    if hours < 24:
        return _n(hours, "hour") + " old"
    days = round(d)
    if days < 60:
        return _n(days, "day") + " old"
    if d < 730:
        return "about %s old" % _n(round(d / 30.4), "month")
    return "about %.1f years old" % (d / 365.25)


def usage():
    return (ICON + " Wallet Age & Funder Check\n\n"
            "See how old any Solana wallet is and WHO first sent it SOL. Devs often make a brand-new wallet for every launch, "
            "so the funder tells you more than the dev wallet does.\n\n"
            "Use: /walletage <public wallet address> (alias /whofunded)\n\n"
            "Never send a seed phrase or private key. " + NFA)


def prompt():
    return (ICON + " Wallet Age & Funder Check\n\nSend me the PUBLIC Solana wallet address you want to check "
            "(a dev, a promoter, a 'team wallet', or whoever messaged you). Never send a seed phrase or private key.")


def blocked():
    return ("\U0001F6D1 STOP. That looks like a seed phrase or private key. I deleted it if I could. Never share it with "
            "anyone, not even a bot. If you pasted it anywhere online, move your funds to a new wallet.\n\n"
            "This tool only needs a PUBLIC wallet address.")


def invalid(kind="invalid"):
    if kind == "multiple":
        return ICON + " Please send ONE wallet address at a time."
    if kind == "too_long":
        return ICON + " That message is too long. Send just one public wallet address."
    return ICON + " That doesn't look like a Solana wallet address. Send a public address like 7xKX\u2026 (32 to 44 letters and numbers)."


def could_not(why):
    return "\u2754 COULD NOT CHECK\n\n%s Please try again in a few minutes.\n\n%s" % (why, NFA)


def verdict(r):
    """(emoji, headline, reasons). Descriptive only, never 'safe'; green only when every check ran."""
    flags, notes = [], []
    h = r.get("history") or {}
    st = h.get("status")
    d = r.get("age_days")
    if st == "failed":
        return "\u2754", "COULD NOT CHECK", ["Solana history lookups failed."]
    if st == "partial":
        return "\u26A0\uFE0F", "COULD NOT CONFIRM THE FULL HISTORY", [
            "Only a backup data source answered, and it often leaves out older transactions. So I can't say how old this "
            "wallet is or who first funded it. Try again in a few minutes."]
    if h.get("count", 0) == 0:
        return "\u2754", "UNUSED WALLET", ["This wallet has no transactions yet."]
    if st == "complete" and d is None:
        return "\u2754", "AGE UNKNOWN", ["Its transactions have no dates, so I can't tell how old it is."]
    if st == "complete" and d < 1:
        flags.append("The wallet is brand new (%s)." % age_words(d))
    elif st == "complete" and d < 7:
        flags.append("The wallet is new (%s)." % age_words(d))
    if st == "complete" and h.get("count", 0) < 10:
        notes.append("It has very little history (%s)." % _n(h.get("count", 0), "transaction"))
    missing = False
    if r.get("funder_status") == "incomplete":
        notes.append("I couldn't read its earliest transactions right now, so the first funder isn't shown.")
        missing = True
    if r.get("funder"):
        fa = r.get("funder_age_days")
        if r.get("funder_label"):
            notes.append("It was first funded from what a public list labels %s. Exchange funding is normal for real people, "
                         "but it also hides who is behind a wallet." % r["funder_label"])
        elif fa is not None and fa < 7:
            flags.append("The wallet that funded it is also new (%s), a common throwaway chain." % age_words(fa))
        fac = r.get("factory") or {}
        if fac.get("wallets_funded", 0) >= 5:
            flags.append("The funder sent SOL to %d other accounts in its last %s. That may mean one person is making "
                         "many fresh wallets." % (fac["wallets_funded"], _n(fac.get("read", 0), "transaction")))
        if "funder_age" in (r.get("notes") or []):
            notes.append("I couldn't check the funder's own age right now.")
            missing = True
        if "factory" in (r.get("notes") or []):
            if r.get("factory") is None:
                notes.append("I couldn't check the funder's recent sends right now.")
            else:
                notes.append("I could read only %d of the funder's last %d transactions." % (fac.get("read", 0), fac.get("asked", 0)))
            missing = True
    if r.get("timed_out"):
        notes.append("The check ran out of time before finishing.")
        missing = True
    if flags:
        emoji, head = ("\U0001F6A9", "FRESH / THROWAWAY SIGNS") if len(flags) >= 2 else ("\u26A0\uFE0F", "CHECK CAREFULLY")
    elif st == "capped":
        emoji, head = "\U0001F7E2", "BUSY WALLET (LOTS OF HISTORY)"
        notes.append("It has %d+ transactions, so it isn't a fresh throwaway, but its first funder is too far back to read." % h.get("count", 0))
    elif missing:
        emoji, head = "\U0001F7E1", "OLDER WALLET (SOME CHECKS DIDN'T FINISH)"
    else:
        emoji, head = "\U0001F7E2", "OLDER WALLET, NO THROWAWAY SIGNS FOUND"
    return emoji, head, flags + notes


def _fit(body):
    """Keep the disclaimer even if the body has to be shortened (Telegram limit 4,096 UTF-16 units)."""
    tail = "\n\n" + NFA
    limit = 3900 - len(tail)
    if len(body.encode("utf-16-le")) // 2 > limit:
        body = body[:limit].rsplit("\n", 1)[0] + "\n(Shortened.)"
    return body + tail


def render(r):
    k = r.get("kind")
    if k == "mint":
        return ICON + " That address is a coin (token mint), not a wallet. Try /coinage for its age or /samedev for its dev. " + NFA
    if k == "token_account":
        return ICON + " That address is a token account, not a wallet. Send the owner's wallet address instead. " + NFA
    if k == "program":
        return ICON + " That address is a program (smart contract), not a wallet. " + NFA
    if k == "unknown":
        return could_not("I couldn't look up what kind of address that is.")
    if r.get("timed_out") and not r.get("history"):
        return could_not("The Solana data sources were too slow.")
    emoji, head, reasons = verdict(r)
    if r.get("self_label"):
        reasons = ["A public list labels this wallet %s (not verified on-chain)." % r["self_label"]] + reasons
    h = r.get("history") or {}
    lines = ["%s Wallet %s: %s" % (emoji, short(r["wallet"]), head), ""]
    if h.get("count") and h.get("status") == "complete":
        lines.append("\u23F3 Age: %s (first seen %s), %s." % (age_words(r.get("age_days")), when(h.get("oldest")), _n(h["count"], "transaction")))
    elif h.get("count") and h.get("status") == "capped":
        lines.append("\u23F3 Age: at least %s (older history not read), %d+ transactions." % (age_words(r.get("age_days")), h["count"]))
    if r.get("funder"):
        f = r["funder"]
        lab = (" (%s, from a public list)" % r["funder_label"]) if r.get("funder_label") else ""
        if r.get("funder_exact", True):
            lines.append("\U0001F4B8 First funded by %s%s with %.3f SOL on %s." % (short(f), lab, r.get("fund_sol") or 0, when(r.get("fund_time"))))
        else:
            lines.append("\U0001F4B8 Its first transaction was paid for by %s%s (possible funder, %.3f SOL came in) on %s." % (
                short(f), lab, r.get("fund_sol") or 0, when(r.get("fund_time"))))
        fa = r.get("funder_age_days")
        fh = r.get("funder_history") or {}
        if fa is not None:
            lines.append("   Funder age: %s, %s." % (age_words(fa), _n(fh.get("count", 0), "transaction")))
        elif fh.get("status") == "capped":
            lines.append("   Funder: busy wallet, %d+ transactions." % fh.get("count", 0))
    elif r.get("funder_status") == "not_found":
        lines.append("\U0001F4B8 First funder: no incoming SOL found in its earliest transactions.")
    if reasons:
        lines += [""] + ["\u2022 " + x for x in reasons]
    if h.get("count") and h.get("status") in ("complete", "capped"):
        lines += ["", "\U0001F50E Next: /samedev %s shows coins this wallet launched." % r["wallet"]]
    lines += ["", "Technical details:", "Wallet: " + r["wallet"]]
    if r.get("funder"):
        lines.append("Funder: " + r["funder"])
        fac = r.get("factory")
        if fac:
            lines.append("Funder recent sends of 0.01+ SOL: %d other accounts (read %d of %d tx)." % (
                fac.get("wallets_funded", 0), fac.get("read", 0), fac.get("asked", 0)))
    if h:
        lines.append("History: %d signatures, %s, from %s." % (h.get("count", 0), h.get("status"), h.get("provider") or "no provider"))
    out = "\n".join(lines)
    while "\n\n\n" in out:
        out = out.replace("\n\n\n", "\n\n")
    return _fit(out)
