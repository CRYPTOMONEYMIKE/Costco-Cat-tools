"""Phase 11C — Post-Drain Wallet Tracer (/drain <public Solana wallet>).

Read-only public Solana RPC tracer that inspects recent outbound SOL & SPL token
moves from a drained wallet, groups destination wallets, and traces 1-2 hops
forward to spot consolidation or known exchange deposit hot wallets.

Zero API keys, stdlib only, non-custodial, bounded RPC call budget.
"""

from dataclasses import dataclass, field
import re

from .rpc import DEFAULT_RPC_URL, RpcError, SolanaRpcClient
from .safety import (
    NFA_LINE,
    SECRET_WARNING,
    format_ts_pt,
    looks_like_secret,
    mask_banned_words,
    now_pt_str,
    sanitize_untrusted_text,
    short,
    validate_solana_pubkey,
)

LAMPORTS_PER_SOL = 1_000_000_000
SYSTEM_PROGRAM = "11111111111111111111111111111111"
TOKEN_CLASSIC = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
TOKEN_2022 = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"

MIN_OUTBOUND_SOL = 0.005

KNOWN_MINTS = {
    "So11111111111111111111111111111111111111112": "WSOL",
    "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v": "USDC",
    "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB": "USDT",
    "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH": "$CCAT",
    "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN": "JUP",
    "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263": "BONK",
}

KNOWN_EXCHANGE_LABELS = {
    "5tzFkiKscXHK5ZXCGbXZxdw7gTjjD1mBwuoFbhUvuAi9": "Binance Hot Wallet",
    "9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM": "Binance Hot Wallet 2",
    "2ojv9BAiHUrvsm9gxDe7fJSzbNZSJcxZvf8dqmWGHG8S": "Coinbase Hot Wallet",
    "H8sMJSCQxfKiFTCfDR3DUMLPwcRbM61LGFJ8N4dK3WjS": "Coinbase Hot Wallet 2",
    "FWznbcNXWQuHTawe9RxvQ2LdCENssh12dsznf4RiouN5": "Kraken Hot Wallet",
    "5VCwKtCXgCJ6kit5FybXjvriW3xELsFDhYrPSqtJNmcD": "OKX Hot Wallet",
    "AC5RDfQFmDS1deWZos921JfqscXdByf8BKHs5ACWjtW2": "Bybit Hot Wallet",
}

IGNORE_DESTS = {
    SYSTEM_PROGRAM,
    TOKEN_CLASSIC,
    TOKEN_2022,
    "ComputeBudget111111111111111111111111111111",
    "ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL",
    "SysvarRent111111111111111111111111111111111",
    "SysvarC1ock11111111111111111111111111111111",
    "Vote111111111111111111111111111111111111111",
}

RECOVERY_WARNING = (
    "⚠️ Watch out for fake recovery DMs: Anyone DM'ing you offering paid wallet recovery is almost certainly "
    "a second trap — nobody can reverse confirmed Solana transactions."
)

NEXT_STEPS_CHECKLIST = [
    "Move any remaining funds out right now to a brand-new wallet with a brand-new seed phrase (never reuse a compromised wallet).",
    "Revoke any leftover token approvals/delegates if anything remains in the old wallet.",
    "Save the transaction hashes below — exchanges and local cybercrime reports need exact tx signatures and timestamps.",
]

USAGE_TEXT = (
    "🔎 Post-Drain Wallet Tracer (1–2 Hops) 🛡️\n\n"
    "Paste a public Solana wallet address to trace where recent outbound SOL and tokens went (1–2 hops) and get a clear next-step checklist.\n\n"
    "👉 How to use it:\n"
    "• /drain <public Solana wallet address>\n\n"
    "🔒 Read-only — NEVER paste a seed phrase or private key.\n\n"
    + RECOVERY_WARNING
    + "\n\n"
    + NFA_LINE
)


@dataclass
class DrainHop:
    from_wallet: str
    to_wallet: str
    label: str | None = None
    sol_amount: float = 0.0
    token_moves: list = field(default_factory=list)
    tx_signatures: list = field(default_factory=list)
    last_time: int | None = None


@dataclass
class DrainDestination:
    address: str
    label: str | None = None
    sol_received: float = 0.0
    token_moves: list = field(default_factory=list)
    tx_signatures: list = field(default_factory=list)
    first_time: int | None = None
    last_time: int | None = None
    hop2_moves: list = field(default_factory=list)


@dataclass
class DrainResult:
    status: str  # "traced" | "no_outbound" | "caution" | "invalid" | "non_wallet" | "secret"
    wallet: str = ""
    sol_balance: float | None = None
    txs_inspected: int = 0
    total_sol_out: float = 0.0
    destinations: list = field(default_factory=list)
    partial: bool = False
    partial_reasons: list = field(default_factory=list)
    error_message: str | None = None
    rpc_calls_used: int = 0
    checked_at: str = field(default_factory=now_pt_str)


def _extract_wallet_arg(raw_text: str) -> str:
    s = str(raw_text or "").strip()
    if s.startswith("/"):
        parts = s.split(None, 1)
        s = parts[1].strip() if len(parts) > 1 else ""
    m = re.search(
        r"(?:solscan\.io|solana\.fm|explorer\.solana\.com)/(?:account|address)/([1-9A-HJ-NP-Za-km-z]{32,44})(?=$|[/?#\s])",
        s,
        re.I,
    )
    if m:
        return m.group(1)
    toks = s.split()
    return toks[0].strip() if toks else ""


def _parse_ui_amount(ta: dict) -> float:
    if not isinstance(ta, dict):
        return 0.0
    s = ta.get("uiAmountString")
    if s not in (None, ""):
        try:
            return float(s)
        except (TypeError, ValueError):
            pass
    u = ta.get("uiAmount")
    if u is not None:
        try:
            return float(u)
        except (TypeError, ValueError):
            pass
    if ta.get("amount") is not None:
        try:
            return int(ta["amount"]) / (10 ** int(ta.get("decimals") or 0))
        except (TypeError, ValueError):
            pass
    return 0.0


def _mint_label(mint: str) -> str:
    if mint in KNOWN_MINTS:
        return KNOWN_MINTS[mint]
    return short(mint, 4)


def _extract_account_keys(tx_obj: dict) -> list[str]:
    msg = (tx_obj.get("transaction") or {}).get("message") or {}
    keys = []
    for k in msg.get("accountKeys") or []:
        if isinstance(k, str):
            keys.append(k)
        elif isinstance(k, dict) and k.get("pubkey"):
            keys.append(str(k["pubkey"]))
    loaded = (tx_obj.get("meta") or {}).get("loadedAddresses") or {}
    for k in loaded.get("writable") or []:
        keys.append(str(k))
    for k in loaded.get("readonly") or []:
        keys.append(str(k))
    return keys


def _extract_outbound_from_tx(source_wallet: str, tx_obj: dict) -> tuple[dict, dict]:
    meta = tx_obj.get("meta") or {}
    if meta.get("err") is not None:
        return {}, {}

    keys = _extract_account_keys(tx_obj)
    pre_bal = meta.get("preBalances") or []
    post_bal = meta.get("postBalances") or []

    sol_to_dest = {}
    if source_wallet in keys and len(pre_bal) == len(post_bal) and len(keys) >= len(pre_bal):
        src_idx = keys.index(source_wallet)
        if src_idx < len(pre_bal):
            src_delta = (post_bal[src_idx] - pre_bal[src_idx]) / LAMPORTS_PER_SOL
            if src_delta <= -MIN_OUTBOUND_SOL:
                total_out = abs(src_delta)
                fee_sol = (meta.get("fee") or 0) / LAMPORTS_PER_SOL
                net_out = max(0.0, total_out - fee_sol)
                if net_out >= MIN_OUTBOUND_SOL:
                    receivers = []
                    for i in range(len(pre_bal)):
                        if i == src_idx or i >= len(keys):
                            continue
                        addr = keys[i]
                        if addr in IGNORE_DESTS:
                            continue
                        d = (post_bal[i] - pre_bal[i]) / LAMPORTS_PER_SOL
                        if d >= MIN_OUTBOUND_SOL:
                            receivers.append((addr, d))
                    for addr, d in receivers:
                        sol_to_dest[addr] = sol_to_dest.get(addr, 0.0) + min(d, net_out)

    pre_tok = {}
    for tb in meta.get("preTokenBalances") or []:
        owner = tb.get("owner")
        mint = tb.get("mint")
        if owner and mint:
            pre_tok[(owner, mint)] = pre_tok.get((owner, mint), 0.0) + _parse_ui_amount(tb.get("uiTokenAmount") or {})

    post_tok = {}
    for tb in meta.get("postTokenBalances") or []:
        owner = tb.get("owner")
        mint = tb.get("mint")
        if owner and mint:
            post_tok[(owner, mint)] = post_tok.get((owner, mint), 0.0) + _parse_ui_amount(tb.get("uiTokenAmount") or {})

    all_pairs = set(pre_tok.keys()) | set(post_tok.keys())
    src_out_mints = {}
    for owner, mint in all_pairs:
        if owner == source_wallet:
            delta = post_tok.get((owner, mint), 0.0) - pre_tok.get((owner, mint), 0.0)
            if delta < -1e-9:
                src_out_mints[mint] = abs(delta)

    token_to_dest = {}
    for mint, out_amt in src_out_mints.items():
        for owner, m in all_pairs:
            if m != mint or owner == source_wallet or owner in IGNORE_DESTS:
                continue
            delta = post_tok.get((owner, m), 0.0) - pre_tok.get((owner, m), 0.0)
            if delta > 1e-9:
                token_to_dest.setdefault(owner, []).append((_mint_label(mint), min(delta, out_amt)))

    return sol_to_dest, token_to_dest


def trace_drain(
    raw_text: str,
    rpc_url: str = DEFAULT_RPC_URL,
    timeout: float = 10.0,
    max_rpc_calls: int = 20,
    max_hop1_txs: int = 8,
    max_hop2_dests: int = 2,
    max_hop2_txs_per_dest: int = 3,
    client: SolanaRpcClient | None = None,
) -> DrainResult:
    """Trace outbound SOL & SPL transfers from a drained Solana wallet (1-2 hops).

    Never caches failures or partial responses.
    """
    if looks_like_secret(raw_text, context="drain"):
        return DrainResult(status="secret", error_message=SECRET_WARNING)

    wallet_arg = _extract_wallet_arg(raw_text)
    if not wallet_arg:
        return DrainResult(status="invalid", error_message=USAGE_TEXT)

    pubkey, _raw, on_curve = validate_solana_pubkey(wallet_arg)
    if not pubkey:
        return DrainResult(
            status="invalid",
            error_message="That doesn't look like a valid 32-byte public Solana wallet address.",
        )

    if not on_curve:
        return DrainResult(
            status="non_wallet",
            wallet=pubkey,
            error_message=(
                f"{short(pubkey, 5)} is off the Ed25519 curve — that means it's a Program Derived Address (PDA) "
                "or smart-contract vault, not a personal user wallet."
            ),
        )

    try:
        rpc = client if client is not None else SolanaRpcClient(rpc_url=rpc_url, timeout=timeout, max_calls=max_rpc_calls)
    except RpcError as e:
        return DrainResult(
            status="caution",
            wallet=pubkey,
            partial=True,
            partial_reasons=[e.message],
            error_message=e.message,
        )

    partial = False
    partial_reasons = []
    sol_balance = None

    # Step 1: Verify account type via getAccountInfo
    try:
        acct_res = rpc.call("getAccountInfo", [pubkey, {"encoding": "jsonParsed"}])
        acct_val = acct_res.get("value") if isinstance(acct_res, dict) else None
        if isinstance(acct_val, dict):
            owner = str(acct_val.get("owner") or "")
            executable = bool(acct_val.get("executable"))
            lamports = acct_val.get("lamports")
            if isinstance(lamports, int):
                sol_balance = lamports / LAMPORTS_PER_SOL
            if executable:
                return DrainResult(
                    status="non_wallet",
                    wallet=pubkey,
                    sol_balance=sol_balance,
                    rpc_calls_used=rpc.calls_made,
                    error_message=f"{short(pubkey, 5)} is an executable Solana program, not a personal wallet.",
                )
            if owner and owner != SYSTEM_PROGRAM:
                return DrainResult(
                    status="non_wallet",
                    wallet=pubkey,
                    sol_balance=sol_balance,
                    rpc_calls_used=rpc.calls_made,
                    error_message=(
                        f"{short(pubkey, 5)} is owned by program {short(owner, 4)} (likely a token mint, token account, or vault) — "
                        "not a personal Solana wallet."
                    ),
                )
        else:
            sol_balance = 0.0
    except RpcError as e:
        partial = True
        partial_reasons.append(f"Account check couldn't complete ({e.kind}: {e.message}).")
        return DrainResult(
            status="caution",
            wallet=pubkey,
            partial=True,
            partial_reasons=partial_reasons,
            rpc_calls_used=rpc.calls_made,
        )

    # Step 2: Fetch recent signatures for wallet
    try:
        sigs_res = rpc.call("getSignaturesForAddress", [pubkey, {"limit": 20}])
        sigs = sigs_res if isinstance(sigs_res, list) else []
    except RpcError as e:
        partial = True
        partial_reasons.append(f"Couldn't fetch recent transactions ({e.kind}: {e.message}).")
        return DrainResult(
            status="caution",
            wallet=pubkey,
            sol_balance=sol_balance,
            partial=True,
            partial_reasons=partial_reasons,
            rpc_calls_used=rpc.calls_made,
        )

    valid_sigs = [s for s in sigs if isinstance(s, dict) and s.get("signature") and s.get("err") is None]
    dest_map: dict[str, DrainDestination] = {}
    txs_inspected = 0
    total_sol_out = 0.0

    # Step 3: Inspect recent transactions for outbound SOL & SPL moves (Hop 1)
    for sig_entry in valid_sigs[:max_hop1_txs]:
        if rpc.remaining_calls <= 0:
            partial = True
            partial_reasons.append("Hit the safe RPC lookup cap before checking every transaction.")
            break
        sig = str(sig_entry["signature"])
        btime = sig_entry.get("blockTime")
        try:
            tx_obj = rpc.call(
                "getTransaction",
                [sig, {"encoding": "jsonParsed", "maxSupportedTransactionVersion": 0}],
            )
        except RpcError as e:
            partial = True
            partial_reasons.append(f"RPC paused mid-scan ({e.kind}: {e.message}).")
            break
        if not isinstance(tx_obj, dict):
            continue
        txs_inspected += 1
        sol_moves, tok_moves = _extract_outbound_from_tx(pubkey, tx_obj)

        for dst, amt in sol_moves.items():
            total_sol_out += amt
            d = dest_map.setdefault(dst, DrainDestination(address=dst, label=KNOWN_EXCHANGE_LABELS.get(dst)))
            d.sol_received += amt
            if sig not in d.tx_signatures:
                d.tx_signatures.append(sig)
            if isinstance(btime, int):
                d.first_time = btime if d.first_time is None else min(d.first_time, btime)
                d.last_time = btime if d.last_time is None else max(d.last_time, btime)

        for dst, tm_list in tok_moves.items():
            d = dest_map.setdefault(dst, DrainDestination(address=dst, label=KNOWN_EXCHANGE_LABELS.get(dst)))
            d.token_moves.extend(tm_list)
            if sig not in d.tx_signatures:
                d.tx_signatures.append(sig)
            if isinstance(btime, int):
                d.first_time = btime if d.first_time is None else min(d.first_time, btime)
                d.last_time = btime if d.last_time is None else max(d.last_time, btime)

    destinations = sorted(
        dest_map.values(),
        key=lambda d: (d.sol_received, len(d.token_moves), len(d.tx_signatures)),
        reverse=True,
    )

    # Step 4: Hop 2 forward trace on top destinations (skip already-known exchange hot wallets)
    hop2_checked = 0
    for dst in destinations:
        if hop2_checked >= max_hop2_dests:
            break
        if dst.label is not None:
            continue
        if rpc.remaining_calls < 2:
            partial = True
            partial_reasons.append("Stopped Hop-2 trace early to stay within the safe public RPC call budget.")
            break
        hop2_checked += 1
        try:
            h2_sigs = rpc.call("getSignaturesForAddress", [dst.address, {"limit": 8}])
            h2_sigs = h2_sigs if isinstance(h2_sigs, list) else []
        except RpcError as e:
            partial = True
            partial_reasons.append(f"Hop-2 trace on {short(dst.address, 4)} hit RPC limit ({e.kind}).")
            break

        min_ts = dst.first_time or 0
        cand_h2 = [
            s
            for s in h2_sigs
            if isinstance(s, dict)
            and s.get("signature")
            and s.get("err") is None
            and s["signature"] not in dst.tx_signatures
            and (s.get("blockTime") is None or int(s["blockTime"]) >= min_ts)
        ]

        hop2_map: dict[str, DrainHop] = {}
        for h2_entry in cand_h2[:max_hop2_txs_per_dest]:
            if rpc.remaining_calls <= 0:
                partial = True
                partial_reasons.append("Stopped Hop-2 trace early due to RPC call budget.")
                break
            h2_sig = str(h2_entry["signature"])
            h2_time = h2_entry.get("blockTime")
            try:
                h2_tx = rpc.call(
                    "getTransaction",
                    [h2_sig, {"encoding": "jsonParsed", "maxSupportedTransactionVersion": 0}],
                )
            except RpcError as e:
                partial = True
                partial_reasons.append(f"Hop-2 tx lookup paused ({e.kind}).")
                break
            if not isinstance(h2_tx, dict):
                continue
            s_mv, t_mv = _extract_outbound_from_tx(dst.address, h2_tx)
            for next_dst, amt in s_mv.items():
                if next_dst == pubkey:
                    continue
                hop = hop2_map.setdefault(
                    next_dst,
                    DrainHop(from_wallet=dst.address, to_wallet=next_dst, label=KNOWN_EXCHANGE_LABELS.get(next_dst)),
                )
                hop.sol_amount += amt
                if h2_sig not in hop.tx_signatures:
                    hop.tx_signatures.append(h2_sig)
                if isinstance(h2_time, int):
                    hop.last_time = h2_time if hop.last_time is None else max(hop.last_time, h2_time)
            for next_dst, tm_list in t_mv.items():
                if next_dst == pubkey:
                    continue
                hop = hop2_map.setdefault(
                    next_dst,
                    DrainHop(from_wallet=dst.address, to_wallet=next_dst, label=KNOWN_EXCHANGE_LABELS.get(next_dst)),
                )
                hop.token_moves.extend(tm_list)
                if h2_sig not in hop.tx_signatures:
                    hop.tx_signatures.append(h2_sig)
                if isinstance(h2_time, int):
                    hop.last_time = h2_time if hop.last_time is None else max(hop.last_time, h2_time)

        dst.hop2_moves = sorted(
            hop2_map.values(),
            key=lambda h: (h.sol_amount, len(h.token_moves)),
            reverse=True,
        )

    if partial:
        status = "caution"
    elif destinations:
        status = "traced"
    else:
        status = "no_outbound"

    return DrainResult(
        status=status,
        wallet=pubkey,
        sol_balance=sol_balance,
        txs_inspected=txs_inspected,
        total_sol_out=total_sol_out,
        destinations=destinations,
        partial=partial,
        partial_reasons=partial_reasons,
        rpc_calls_used=rpc.calls_made,
    )


def _fmt_sol(val: float) -> str:
    if val >= 1:
        return f"{val:,.4f}".rstrip("0").rstrip(".") + " SOL"
    return f"{val:.4f}".rstrip("0").rstrip(".") + " SOL"


def _fmt_tokens(token_moves: list) -> str:
    if not token_moves:
        return ""
    agg = {}
    for label, amt in token_moves:
        clean_lbl = sanitize_untrusted_text(label, max_len=16)
        agg[clean_lbl] = agg.get(clean_lbl, 0.0) + float(amt)
    parts = []
    for lbl, amt in list(agg.items())[:3]:
        parts.append(f"{amt:,.4g} {lbl}")
    return ", ".join(parts)


def format_drain_report(res: DrainResult) -> str:
    """Format a DrainResult into a warm, plain-English, Mike-voiced Telegram report."""
    if res.status == "secret":
        return SECRET_WARNING

    if res.status == "invalid":
        if res.error_message == USAGE_TEXT:
            return USAGE_TEXT
        return (
            "🟡 Couldn't Check That Address 🔎\n\n"
            f"⚠️ {mask_banned_words(res.error_message or 'Please send a valid public Solana wallet address.')}\n"
            "💡 Example: /drain <public Solana wallet address>\n\n"
            + RECOVERY_WARNING
            + "\n\n"
            + NFA_LINE
        )

    if res.status == "non_wallet":
        return (
            "🟡 Not a Personal Solana Wallet 🔎\n\n"
            f"⚠️ {mask_banned_words(res.error_message or 'That address is not a personal wallet.')}\n"
            "💡 Paste the drained personal wallet's public address (not a PDA, token mint, or program ID).\n\n"
            + RECOVERY_WARNING
            + "\n\n"
            + NFA_LINE
        )

    lines = []

    if res.partial:
        lines.append("🟡 PARTIAL DRAIN TRACE (CAUTION — PUBLIC RPC LIMITED) 🔎🛡️")
        lines.append(
            f"I checked what I could for {short(res.wallet, 5)}, but public Solana RPC cut the scan short, "
            "so treat this as a partial trail rather than the full picture."
        )
    elif res.destinations:
        lines.append("🚨 POST-DRAIN TRAIL FOUND (1–2 HOPS) 🔎🛡️")
        lines.append(
            f"Sorry this happened — here's the plain-English trail of where funds recently left {short(res.wallet, 5)}:"
        )
    else:
        lines.append("🟢 NO RECENT LARGE OUTBOUND TRANSFERS FOUND 🔎🛡️")
        lines.append(
            f"In the last {res.txs_inspected} confirmed transaction(s) checked for {short(res.wallet, 5)}, "
            "I didn't spot any large outbound SOL or SPL transfers."
        )

    if res.partial_reasons:
        lines.append("")
        lines.append("⚠️ Partial Data Notes:")
        for r in res.partial_reasons[:3]:
            lines.append(f"• 🟡 {r}")

    if res.destinations:
        lines.append("")
        lines.append("🧭 Where the funds went:")
        for i, dst in enumerate(res.destinations[:4], start=1):
            lbl = f" ({dst.label})" if dst.label else ""
            moved = []
            if dst.sol_received > 0:
                moved.append(_fmt_sol(dst.sol_received))
            tok_str = _fmt_tokens(dst.token_moves)
            if tok_str:
                moved.append(tok_str)
            moved_s = " + ".join(moved) if moved else "token activity"
            lines.append(f"• Hop 1 #{i}: {short(dst.address, 5)}{lbl} received {moved_s}")
            lines.append(f"  🔗 https://solscan.io/account/{dst.address}")
            for h2 in dst.hop2_moves[:2]:
                h2_lbl = f" ({h2.label})" if h2.label else ""
                h2_parts = []
                if h2.sol_amount > 0:
                    h2_parts.append(_fmt_sol(h2.sol_amount))
                h2_tok = _fmt_tokens(h2.token_moves)
                if h2_tok:
                    h2_parts.append(h2_tok)
                h2_s = " + ".join(h2_parts) if h2_parts else "funds"
                lines.append(f"  ↳ Hop 2: forwarded {h2_s} to {short(h2.to_wallet, 5)}{h2_lbl}")
                lines.append(f"     🔗 https://solscan.io/account/{h2.to_wallet}")

    lines.append("")
    lines.append(RECOVERY_WARNING)
    lines.append("")
    lines.append("✅ Next-Step Checklist:")
    for idx, step in enumerate(NEXT_STEPS_CHECKLIST, start=1):
        lines.append(f"{idx}. {step}")

    lines.append("")
    lines.append("── Technical Details ──")
    lines.append(f"• Wallet: {short(res.wallet, 6)} (https://solscan.io/account/{res.wallet})")
    if res.sol_balance is not None:
        lines.append(f"• Current SOL Balance: {_fmt_sol(res.sol_balance)}")
    lines.append(f"• Recent Confirmed Txs Inspected: {res.txs_inspected} (RPC calls used: {res.rpc_calls_used})")
    if res.total_sol_out > 0:
        lines.append(f"• Total Outbound SOL Spotted: {_fmt_sol(res.total_sol_out)}")
    sample_sigs = []
    for dst in res.destinations[:3]:
        for s in dst.tx_signatures[:2]:
            if s not in sample_sigs:
                sample_sigs.append(s)
    if sample_sigs:
        lines.append(f"• Sample Outbound Tx Hashes: {', '.join(short(s, 6) for s in sample_sigs[:4])}")
    if res.destinations and res.destinations[0].last_time:
        lines.append(f"• Latest Outbound Move: {format_ts_pt(res.destinations[0].last_time)}")
    lines.append(f"• Checked: {res.checked_at}")
    lines.append("")
    lines.append(NFA_LINE)

    return mask_banned_words("\n".join(lines))[:4000]


def drain_reply(
    raw_text: str,
    rpc_url: str = DEFAULT_RPC_URL,
    timeout: float = 10.0,
    max_rpc_calls: int = 20,
) -> str:
    """One-call Telegram handler for /drain <public Solana wallet>."""
    return format_drain_report(
        trace_drain(raw_text, rpc_url=rpc_url, timeout=timeout, max_rpc_calls=max_rpc_calls)
    )
