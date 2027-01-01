"""Plain-English rendering for the SPL Approval & Drain Checker.

Verdict first, then active approvals with revoke steps, then suspicious outbound activity with Solscan links,
then limits. Solscan links are plain solscan.io URLs (public explorer pages). No @ mentions. Times in PT."""
import datetime
import re
import unicodedata
from zoneinfo import ZoneInfo

from .demos import DEMO_BLURB, DEMO_ORDER
from .inputs import INVALID_MESSAGE
from .scan import SOL, fmt_amount, short

PT = ZoneInfo("America/Vancouver")
ICON = "\U0001F9F9"
NFA = "Read-only check of public on-chain data. Not financial advice."
SAFE = "Read-only: no wallet connect, nothing is signed, and it never asks for a seed phrase or private key."
REVOKE = ("How to revoke: open a revoke page you trust (for example the revoke tool inside your own wallet app, or "
          "Solana Explorer's token approval view) while connected with the wallet that OWNS these tokens, and revoke "
          "each delegate you do not recognize. Revoking costs a tiny network fee. Never type your seed phrase into "
          "any site to do this.")
LIMITS = ("Limits: approvals are the wallet's current token accounts. The drain check reads the wallet's last %d "
          "transactions only, and normal swaps, sells and buys (where something came back in the same transaction) "
          "are not flagged. A clean result does not prove a wallet is safe.")


def clean_text(value, limit=40):
    if not isinstance(value, str):
        return ""
    out = []
    for ch in unicodedata.normalize("NFKC", value):
        cat = unicodedata.category(ch)
        if cat[0] == "C" or cat in ("Zl", "Zp"):
            continue
        out.append(ch)
    s = "".join(out).replace("@", "")
    s = re.sub(r"(?i)https?", "", s)
    return re.sub(r"\s+", " ", s).strip()[:limit]


def fmt_pt(ts):
    if not ts:
        return "?"
    return datetime.datetime.fromtimestamp(int(ts), PT).strftime("%b %d %Y %I:%M %p PT")


def solscan_tx(sig):
    return "https://solscan.io/tx/" + str(sig)


def solscan_acct(addr):
    return "https://solscan.io/account/" + str(addr)


def approved_text(v, unlimited=False):
    """u64::MAX approvals are unlimited in practice."""
    d = _num(v)
    if unlimited or (d is not None and d >= UNLIMITED_UI_FLOOR):
        return "an unlimited amount (%s)" % fmt_amount(d)
    d2 = _num(v)
    return fmt_amount(d2) if d2 is not None else str(v)


UNLIMITED_UI_FLOOR = 10 ** 12


def asset_name(a):
    return "SOL" if a == SOL else "token " + short(a)


def usage():
    return "\n".join([
        ICON + " SPL Approval & Drain Checker: does anyone else have permission to move your Solana tokens, and "
        "did anything suspicious leave this wallet recently?",
        "",
        "Paste a public Solana wallet address. It lists active token approvals (delegates) that can spend your "
        "tokens, with how to revoke them, and checks recent transactions for drain signs: several tokens swept out "
        "at once, Approve / SetAuthority changes, and large sends to new wallets.",
        "",
        "How to use:",
        "\u2022 /detox <public Solana wallet address>",
        "\u2022 A Solscan / Solana Explorer account link works too",
        "\u2022 Try a demo: /detox demo delegates | demo drained | demo clean",
        "",
        "Alias: /spldetox. " + SAFE,
        "Never paste a seed phrase or private key.",
        "",
        NFA,
    ])


def demo_list():
    lines = [ICON + " SPL Approval & Drain Checker demos (made-up data, no network lookup)", ""]
    for d in DEMO_ORDER:
        lines.append("\u2022 /detox demo %s \u2014 %s" % (d, DEMO_BLURB[d]))
    lines += ["", NFA]
    return "\n".join(lines)


def blocked():
    return ("\U0001F6D1 STOP. That looks like a seed phrase or private key. It was not checked, saved or shared. "
            "If this is your real seed phrase or private key and it was pasted anywhere online, move your funds to a "
            "new wallet with a new seed phrase.\n\n" + ICON + " For this check, send only a PUBLIC wallet address.")


def invalid(message=None):
    return ICON + " " + (message or INVALID_MESSAGE)


def not_wallet(kind):
    what = {"program": "a program", "token-account": "a token account", "program-owned": "an account owned by a program",
            "mint": "a token mint"}.get(kind, "not a normal wallet")
    return (ICON + " That address looks like %s, not a personal wallet. Paste the public wallet address that holds "
            "your tokens.\n\n%s" % (what, NFA))


def error(msg):
    return ICON + " " + msg + "\n\n" + NFA


def _verdict_line(rep):
    v = rep["verdict"]
    n = len(rep["active"])
    if v == "RISK FOUND":
        bits = []
        if n:
            bits.append("%d active token approval%s" % (n, "" if n == 1 else "s"))
        sweeps = sum(1 for f in rep["flags"] if f["kind"] in ("sweep", "burst"))
        if sweeps:
            bits.append("%d sweep-like outflow%s" % (sweeps, "" if sweeps == 1 else "s"))
        auth = sum(1 for f in rep["flags"] if f["kind"] == "setAuthority")
        if auth and not bits:
            bits.append("%d authority change%s" % (auth, "" if auth == 1 else "s"))
        return "\U0001F534 RISK FOUND. " + (", ".join(bits) if bits else "Something needs a look") + "."
    if v == "CHECK THIS":
        return "\U0001F7E1 CHECK THIS. No active approvals with an amount, but there are items below to look at."
    if v == "PARTIAL CHECK":
        return "\u26AA PARTIAL CHECK. Some data could not be read, so this is not a clean bill of health."
    return "\U0001F7E2 NO APPROVALS OR DRAINS FOUND in what was checked."


def _flag_lines(f, demo):
    lines = []
    rows = f.get("rows") or []
    when = fmt_pt(rows[0].get("time")) if rows else "?"
    if f["kind"] == "sweep":
        lines.append("\U0001F534 Sweep in one transaction (%s): %d assets left (%s) and nothing came back."
                     % (when, len(f["assets"]), ", ".join(asset_name(a) for a in f["assets"][:6])))
    elif f["kind"] == "burst":
        mins = max(1, round((f.get("span_s") or 0) / 60))
        lines.append("\U0001F534 Rapid sweep (%s): %d assets left across %d transactions within about %d min, and "
                     "nothing came back." % (when, len(f["assets"]), len(rows), mins))
    elif f["kind"] == "approve":
        ev = f["event"]
        lines.append("\U0001F7E0 Approve (%s): this wallet gave %s permission to spend %s of %s."
                     % (when, short(ev.get("delegate")), fmt_amount(_num(ev.get("amount"))),
                        asset_name(ev.get("mint") or "token")))
    elif f["kind"] == "setAuthority":
        ev = f["event"]
        new = ev.get("new_authority")
        lines.append("\U0001F534 SetAuthority (%s): the %s authority on %s was changed to %s."
                     % (when, clean_text(ev.get("authority_type") or "account", 24) or "account",
                        short(ev.get("account")), short(new) if new else "nobody (removed)"))
    elif f["kind"] == "outbound":
        share = f.get("share")
        pct = (" (%d%% of the balance it had)" % round(float(share) * 100)) if share is not None else ""
        lines.append("\U0001F7E0 Outbound (%s): %s %s left and nothing came back%s."
                     % (when, fmt_amount(f.get("amount")), asset_name(f["asset"]), pct))
    recv = f.get("receivers") or []
    if recv and f["kind"] in ("sweep", "burst", "outbound"):
        fresh = set(f.get("fresh") or [])
        parts = []
        for r in recv[:3]:
            parts.append(short(r) + (" (looks new: very few transactions)" if r in fresh else ""))
        lines.append("   Went to: " + ", ".join(parts))
    if not demo:
        for r in rows[:3]:
            if r.get("signature"):
                lines.append("   Solscan: " + solscan_tx(r["signature"]))
    return lines


def _num(v):
    from decimal import Decimal, InvalidOperation
    try:
        return Decimal(str(v))
    except (InvalidOperation, ValueError):
        return None


def render_report(rep, demo=False):
    lines = []
    if demo:
        lines.append(ICON + " DEMO (made-up data)")
    lines.append(_verdict_line(rep))
    lines.append("Wallet: %s%s" % (rep["wallet"], "" if demo else ""))
    if not demo:
        lines.append("Solscan: " + solscan_acct(rep["wallet"]))
    lines.append("")
    lines.append("\U0001F510 Active token approvals (delegates): %d" % len(rep["active"]))
    for a in rep["active"][:8]:
        lines.append("\u2022 %s: delegate %s can move up to %s (balance %s)%s"
                     % (asset_name(a["mint"]), a["delegate"], approved_text(a["delegated"], a.get("unlimited")), a["balance"],
                        " [Token-2022]" if a["program"] == "token-2022" else ""))
        if not demo:
            lines.append("   Token account: " + solscan_acct(a["account"]))
    if len(rep["active"]) > 8:
        lines.append("\u2022 ... and %d more" % (len(rep["active"]) - 8))
    if rep["active"]:
        lines.append(REVOKE)
    elif not rep["partial"] or rep["token_accounts"]:
        lines.append("\u2705 No token account has a delegate with an approved amount above 0.")
    if rep["zero"]:
        lines.append("\u2139\uFE0F %d token account%s still name%s a delegate, but the approved amount is 0."
                     % (len(rep["zero"]), "" if len(rep["zero"]) == 1 else "s", "s" if len(rep["zero"]) == 1 else ""))
    for c in rep["close"][:4]:
        lines.append("\U0001F7E0 Close authority: %s can close the %s token account."
                     % (short(c["close_authority"]), asset_name(c["mint"])))
    for p in rep["permanent"][:4]:
        lines.append("\U0001F7E0 Token-2022 permanent delegate: %s can move or burn your %s at any time. The holder "
                     "cannot switch this off. Some issued tokens (for example tokenized stocks) use this on purpose." % (short(p["permanent_delegate"]), asset_name(p["mint"])))
    lines.append("")
    span = ""
    if rep.get("oldest") and rep.get("newest"):
        span = ", from %s to %s" % (fmt_pt(rep["oldest"]), fmt_pt(rep["newest"]))
    lines.append("\U0001F50E Recent activity: checked %d successful transaction%s%s."
                 % (rep["tx_checked"], "" if rep["tx_checked"] == 1 else "s", span))
    if rep["flags"]:
        for f in rep["flags"][:8]:
            lines.extend(_flag_lines(f, demo))
        if len(rep["flags"]) > 8:
            lines.append("\u2022 ... and %d more" % (len(rep["flags"]) - 8))
        lines.append("If you did not make these moves or approvals yourself, treat the wallet as compromised: move "
                     "what is left to a new wallet from a clean device, and revoke approvals.")
    else:
        lines.append("\u2705 No sweep, Approve, SetAuthority or large unexplained outflow stood out.")
    for n in rep["notes"]:
        lines.append("\u26A0\uFE0F " + n)
    lines.append("")
    lines.append(LIMITS % max(rep.get("tx_listed") or 0, rep.get("tx_checked") or 0))
    lines.append(SAFE)
    lines.append(NFA)
    return "\n".join(lines)
