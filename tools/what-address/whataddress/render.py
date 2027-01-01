"""Plain-English Telegram rendering for What Is This Address?.

Plain-English verdict first (clear for a 13-year-old), technical details below. Label-safe: no @ mentions and
no clickable links. Addresses are truncated. Information only: never a buy or sell signal."""

from .demos import DEMO_BLURB, DEMO_ORDER
from .scan import clean_text, short_addr_fallback

ICON = "\U0001F9ED"
NFA = "NFA. Read-only check of public data. Not financial advice, and not a buy or sell signal."
SAFE = ("Read-only: it only looks at public blockchain data. No wallet connect, nothing is signed, and it never asks "
        "for keys or your wallet.")
LIMITS = ("How to read it: a coin's contract address is its token mint. A pool, a wallet, a token account and a "
          "fee account are different addresses, even when they belong to that coin. If someone sends you an address "
          "and calls it \"the CA\", check it here first. Then use /check or /rugscore on the coin's own contract "
          "address. This is a snapshot, not a promise.")


def short_addr(value):
    return short_addr_fallback(value)


def _num(v, digits=2):
    if v is None:
        return "?"
    if v >= 1_000_000_000:
        return "%.2fB" % (v / 1_000_000_000)
    if v >= 1_000_000:
        return "%.2fM" % (v / 1_000_000)
    if v >= 1000:
        return "{:,.0f}".format(v)
    if v == int(v):
        return "{:,}".format(int(v))
    return ("{:,.%df}" % digits).format(v)


def _sol(lamports):
    try:
        return "%.4f SOL" % (int(lamports) / 1_000_000_000)
    except (TypeError, ValueError):
        return "?"


def _usd(v):
    if v is None:
        return "?"
    if v >= 1_000_000:
        return "$%.2fM" % (v / 1_000_000)
    if v >= 1000:
        return "$%.1fK" % (v / 1000)
    return "$%.2f" % v


def coin_label(coin):
    coin = coin or {}
    sym = coin.get("symbol")
    name = coin.get("name")
    if name and sym and name.lower() != sym.lower():
        return "%s (%s)" % (name, sym)
    return sym or name or "an unnamed coin"


def sym_of(coin):
    coin = coin or {}
    return coin.get("symbol") or coin.get("name") or "this coin"


def usage():
    return "\n".join([
        ICON + " What Is This Address?: is it a coin, a pool, a wallet, or something else?",
        "",
        "Paste any Solana address (from a chart, a DM or a screenshot). It tells you exactly what the address is, "
        "and which coin it belongs to, so you don't check the wrong address.",
        "",
        "How to use:",
        "\u2022 /whataddress <address>",
        "\u2022 A .sol name, or a Solscan, DexScreener or Pump.fun link, works too",
        "\u2022 Try a demo: /whataddress demo mint | demo pool | demo wallet | demo token-account | "
        "demo fee-account | demo program | demo empty",
        "",
        "Alias: /addresstype. " + SAFE,
        "Never paste a seed phrase or private key.",
        "",
        NFA,
    ])


def demo_list():
    lines = [ICON + " What Is This Address? demos (made-up data, no network lookup)", ""]
    for d in DEMO_ORDER:
        lines.append("\u2022 /whataddress demo %s \u2014 %s" % (d, DEMO_BLURB[d]))
    lines += ["", NFA]
    return "\n".join(lines)


def blocked():
    return "\n".join([
        "\U0001F6D1 STOP. That looks like a seed phrase or private key.",
        "",
        "What Is This Address? never needs it. Do not paste your seed phrase or private key anywhere, "
        "including here. If you already pasted it somewhere else, treat that wallet as stolen: move your funds "
        "to a brand-new wallet on a clean device.",
        "",
        "Send only a public address, a .sol name, or a Solscan / DexScreener / Pump.fun link.",
    ])


def invalid(message):
    return ICON + " " + message + "\n\n" + NFA


def error(message):
    return message + "\n\n" + NFA


def evm(addr):
    return "\n".join([
        ICON + " THIS IS AN EVM ADDRESS. %s looks like an Ethereum-style (EVM) address, not a Solana address."
        % short_addr(addr),
        "",
        "Use /evm to check an EVM token or address. Solana addresses never start with 0x.",
        "",
        NFA,
    ])


def _auth(a):
    return "none (given up)" if not a else short_addr(a)


def _coin_details(coin, prefix="Coin"):
    coin = coin or {}
    lines = []
    if coin.get("mint"):
        lines.append("\u2022 %s contract address: %s" % (prefix, short_addr(coin["mint"])))
    if coin.get("found"):
        prog = "Token-2022" if coin.get("program") == "token2022" else "classic SPL Token"
        lines.append("\u2022 Token program: %s" % prog)
        if coin.get("supply") is not None:
            lines.append("\u2022 Supply: %s (decimals %s)" % (_num(coin["supply"]), coin.get("decimals")))
        lines.append("\u2022 Mint authority: %s" % _auth(coin.get("mint_authority")))
        lines.append("\u2022 Freeze authority: %s" % _auth(coin.get("freeze_authority")))
    return lines


def verdict_lines(rep):
    k = rep.get("kind")
    coin = rep.get("coin") or {}
    if k == "mint":
        return ["\U0001FA99 THIS IS A COIN. This is the contract address of %s." % coin_label(coin),
                "Checks on this coin: use /check or /rugscore with this address."]
    if k == "pool":
        ps = rep.get("pool_pair") or {}
        cm = ps.get("coin_mint")
        if cm:
            head = ("\U0001F3CA THIS IS A POOL, NOT THE COIN. This is a trading pool for %s. The coin's contract "
                    "address is different: %s." % (sym_of(coin) if coin else (ps.get("base_symbol") or "a coin"),
                                                   short_addr(cm)))
            return [head, "To check the coin itself, use /check or /rugscore on %s." % short_addr(cm)]
        return ["\U0001F3CA THIS IS A POOL, NOT THE COIN. This address belongs to a %s pool program, but the coin "
                "it trades could not be found." % (rep.get("pool_program") or "trading")]
    if k == "wallet":
        return ["\U0001F45B THIS IS A WALLET. This is a wallet address, not a coin.",
                "To look at what a wallet holds, use /wallet."]
    if k == "empty":
        return ["\U0001F45B THIS IS AN EMPTY WALLET. This address has never been used on Solana (no account exists "
                "yet), so it is not a coin.",
                "A brand-new wallet looks like this until it receives SOL or tokens."]
    if k == "token_account":
        ta = rep.get("token_account") or {}
        owner = ta.get("owner")
        hk = rep.get("holder_kind")
        who = {"pool": "a trading pool", "program": "a program", "fee": "a pump.fun fee account"}.get(hk, "wallet")
        if hk == "pool":
            s = ("\U0001F4E6 THIS IS A TOKEN ACCOUNT. This account holds %s inside a trading pool (%s), not a "
                 "person's wallet." % (sym_of(coin), short_addr(owner)))
        else:
            s = "\U0001F4E6 THIS IS A TOKEN ACCOUNT. This account holds %s for %s %s." % (
                sym_of(coin), who, short_addr(owner))
        out = [s, "It is not the coin's contract address. The coin's contract address is %s."
               % short_addr(ta.get("mint"))]
        return out
    if k == "fee_account":
        m = rep.get("fee_mint")
        s = "\U0001F9FE THIS IS A PUMP FEE ACCOUNT, NOT A DEV WALLET. pump.fun uses this account to share creator fees"
        s += " for %s." % coin_label(coin) if m else "."
        out = [s]
        if m:
            out.append("The coin's contract address is %s. Check it with /check or /rugscore." % short_addr(m))
        return out
    if k == "program":
        nm = rep.get("program_name")
        return ["\u2699\uFE0F THIS IS A PROGRAM. This address is a program (smart contract code)%s, not a coin or a "
                "wallet." % (" \u2014 the %s" % nm if nm else ""),
                "Use /program to look at a program."]
    if k == "other":
        t = rep.get("other_type") or "program-owned account"
        out = ["\u2699\uFE0F THIS IS A %s. This address is a %s, not a coin." % (t.upper(), t)]
        if rep.get("metadata_mint"):
            out.append("It stores the name and symbol (%s) of the coin %s." % (
                coin_label({"name": rep.get("metadata_name"), "symbol": rep.get("metadata_symbol")}),
                short_addr(rep["metadata_mint"])))
        return out
    if k == "name_unresolved":
        st = rep.get("name_status")
        if st == "not_registered":
            return ["\u26AA COULD NOT CHECK. The name %s is not registered, so it does not point at any address."
                    % clean_text(rep.get("sol_name"), 70).replace(".", "[.]")]
        return ["\u26AA COULD NOT CHECK. The name %s could not be resolved to an address right now."
                % clean_text(rep.get("sol_name"), 70).replace(".", "[.]")]
    return ["\u26AA COULD NOT CHECK. This address could not be identified."]


def detail_lines(rep):
    k = rep.get("kind")
    lines = []
    if rep.get("sol_name"):
        lines.append("\u2022 .sol name: %s \u2192 %s" % (clean_text(rep["sol_name"], 70).replace(".", "[.]"),
                                                     short_addr(rep.get("address"))))
    lines.append("\u2022 Address checked: %s" % short_addr(rep.get("address")))
    if k == "mint":
        lines += _coin_details(rep.get("coin"), "Coin")
        c = rep.get("coin") or {}
        if c.get("name_source") and c.get("name_source") != "demo":
            lines.append("\u2022 Name source: %s" % c["name_source"])
    elif k == "pool":
        ps = rep.get("pool_pair") or {}
        lines.append("\u2022 Pool program: %s" % (rep.get("pool_program") or "?"))
        if rep.get("is_curve"):
            lines.append("\u2022 This is a pump.fun bonding curve (where the coin trades before it graduates).")
        if ps.get("coin_mint"):
            q = rep.get("quote") or {}
            lines.append("\u2022 Pool trades: %s / %s" % (sym_of(rep.get("coin")), q.get("symbol") or "?"))
            lines += _coin_details(dict(rep.get("coin") or {}, mint=ps.get("coin_mint")), "Coin")
        if ps.get("liquidity_usd") is not None:
            lines.append("\u2022 Liquidity shown by DexScreener: %s" % _usd(ps["liquidity_usd"]))
        if rep.get("pool_confirmed_by"):
            lines.append("\u2022 Pool confirmed by: %s" % rep["pool_confirmed_by"])
        if rep.get("vaults"):
            lines.append("\u2022 Pool vaults found: %d" % len(rep["vaults"]))
    elif k in ("wallet", "empty"):
        lines.append("\u2022 SOL balance: %s" % _sol(rep.get("lamports")))
        if k == "wallet":
            lines.append("\u2022 Owner program: System Program (normal wallets are owned by it)")
    elif k == "token_account":
        ta = rep.get("token_account") or {}
        lines.append("\u2022 Holds: %s %s" % (_num(ta.get("amount")), sym_of(rep.get("coin"))))
        lines.append("\u2022 Coin contract address: %s" % short_addr(ta.get("mint")))
        lines.append("\u2022 Belongs to: %s (%s)" % (short_addr(ta.get("owner")), {
            "pool": "a trading pool" + (" \u2014 " + rep["holder_program"] if rep.get("holder_program") else ""),
            "wallet": "a wallet", "program": "a program", "fee": "a pump.fun fee account"}.get(
                rep.get("holder_kind"), "an account")))
        lines.append("\u2022 State: %s" % ("FROZEN (the owner cannot move these coins)" if ta.get("state") == "frozen"
                                         else ("not frozen" if ta.get("state") == "initialized" else (ta.get("state") or "?"))))
        lines.append("\u2022 Token program: %s" % ("Token-2022" if rep.get("token_program") == "token2022"
                                                 else "classic SPL Token"))
    elif k == "fee_account":
        lines.append("\u2022 Owner program: pump.fun fee program (pfee\u2026)")
        if rep.get("fee_mint"):
            lines += _coin_details(dict(rep.get("coin") or {}, mint=rep["fee_mint"]), "Coin")
    elif k == "program":
        lines.append("\u2022 Loader: %s" % (rep.get("loader") or "?"))
    elif k == "other":
        lines.append("\u2022 Owner program: %s" % (rep.get("owner_name") or short_addr(rep.get("owner_program"))))
        if rep.get("other_type") == "nonce account" and rep.get("nonce_authority"):
            lines.append("\u2022 Nonce authority: %s" % short_addr(rep["nonce_authority"]))
    if k not in ("empty", None, "name_unresolved") and rep.get("space") is not None:
        lines.append("\u2022 Account size: %s bytes" % rep.get("space"))
    return lines


def render_report(rep, demo=False):
    lines = [ICON + " What Is This Address?" + (" (DEMO, made-up data)" if demo else "")]
    lines += verdict_lines(rep)
    det = detail_lines(rep) if rep.get("kind") != "name_unresolved" else []
    if det:
        lines += ["", "Details:"] + det
    lines += ["", LIMITS, "", NFA]
    return "\n".join(lines)
