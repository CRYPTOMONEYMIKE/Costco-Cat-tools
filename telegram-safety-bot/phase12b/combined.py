"""Combined EVM wallet safety helper: runs /sweeper + /approvals together."""

from concurrent.futures import ThreadPoolExecutor

from .approvals import check_approvals, render_approvals
from .safety import SECRET_WARNING, parse_wallet_input
from .sweeper import check_sweeper, input_error_reply, render_sweeper

TG_LIMIT = 4096


def evm_wallet_safety_reply(wallet, rpc_call=None, fetch=None, split=False):
    """Run both checks for one public EVM wallet.

    Returns one combined string, or a list of message parts if split=True
    (each part stays under Telegram's 4,096-character message limit).
    A chain argument, if present, is honoured by the approvals half only.
    """
    p = parse_wallet_input(wallet, allow_chain=True)
    if p["status"] != "ok":
        msg = input_error_reply(p["status"], p.get("reason"), "/approvals")
        if p["status"] == "empty":
            msg = ("🛡️ EVM Wallet Safety Check 🔎\n\n👉 Use: /sweeper 0xYourPublicWallet or /approvals 0xYourPublicWallet\n\n"
                   "🔒 Read-only — NEVER paste a seed phrase or private key.")
        return [msg] if split else msg

    addr = p["wallet"]
    appr_arg = addr + ("" if p["chain"] == "all" else " " + p["chain"])
    with ThreadPoolExecutor(max_workers=2) as ex:
        fs = ex.submit(check_sweeper, addr, rpc_call, fetch)
        fa = ex.submit(check_approvals, appr_arg, fetch)
        s_txt = render_sweeper(fs.result())
        a_txt = render_approvals(fa.result())
    header = "🛡️ EVM WALLET SAFETY CHECK — delegation + approvals 🔎🐱"
    parts = [header + "\n\n" + s_txt, a_txt]
    if split:
        out = []
        for part in parts:
            out.extend(_chunk(part))
        return out
    return "\n\n━━━━━━━━━━━━━━━\n\n".join(parts)


def _chunk(text, limit=TG_LIMIT):
    if len(text) <= limit:
        return [text]
    out, cur = [], ""
    for line in text.split("\n"):
        if len(cur) + len(line) + 1 > limit and cur:
            out.append(cur)
            cur = line
        else:
            cur = (cur + "\n" + line) if cur else line
    if cur:
        out.append(cur)
    return out
