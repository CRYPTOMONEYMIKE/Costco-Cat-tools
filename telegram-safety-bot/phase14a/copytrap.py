"""Phase 14A — /copytrap <Solana_Wallet> [token_CA] (Copy-Trader Trap Check).

Uses free public Solana RPC (getSignaturesForAddress + getTransaction) and
DexScreener (api.dexscreener.com/latest/dex/tokens/...) to spot classic
copy-trader trap patterns:
  * Ultra-short hold times (<90s round-trip flips where copy-traders become exit liquidity)
  * Buying micro-liquidity tokens (<$15k LP USD) where a 1-2 SOL copy-buy spikes price
  * Repeated quick-dump patterns across multiple tokens
  * Coordinated funding / side-wallet warning cues (honest, never fabricating unseen links)
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Callable

from .net import HttpError, fetch_json, rpc_call
from .safety import (
    NFA_LINE,
    enforce_telegram_cap,
    fmt_usd,
    guard_input,
    is_valid_solana_address,
    now_pt_str,
    sanitize_display_text,
    short_addr,
)

SOLANA_RPC_URL = "https://api.mainnet-beta.solana.com"
ALLOWED_RPC_HOSTS = frozenset({"api.mainnet-beta.solana.com"})

DEXSCREENER_TOKENS_URL = "https://api.dexscreener.com/latest/dex/tokens/"
ALLOWED_DEX_HOSTS = frozenset({"api.dexscreener.com"})

BASE_MINTS = frozenset({
    "So11111111111111111111111111111111111111112",  # WSOL
    "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",  # USDC
    "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB",  # USDT
})

ULTRA_SHORT_FLIP_SEC = 90
FAST_FLIP_SEC = 300
MICRO_LP_USD = 15_000.0
DEFAULT_SIG_LIMIT = 25
DEFAULT_MAX_TXS = 12


def _parse_args(raw_input: str | None) -> tuple[str | None, str | None, str | None]:
    """Return (wallet, token_ca, error_code)."""
    if not raw_input:
        return None, None, "missing_wallet"
    text = raw_input.strip()
    if text.lower().startswith("/copytrap"):
        text = text[len("/copytrap"):].strip()
    parts = text.split()
    if not parts:
        return None, None, "missing_wallet"
    wallet = parts[0].strip()
    if not is_valid_solana_address(wallet):
        return None, None, "invalid_wallet"
    token_ca = None
    if len(parts) >= 2:
        cand = parts[1].strip()
        if not is_valid_solana_address(cand):
            return wallet, None, "invalid_token_ca"
        token_ca = cand
    return wallet, token_ca, None


def _default_rpc(method: str, params: list[Any]) -> Any:
    return rpc_call(SOLANA_RPC_URL, method, params, allowed_hosts=ALLOWED_RPC_HOSTS)


def _default_dex(mints: list[str]) -> Any:
    if not mints:
        return {"pairs": []}
    joined = ",".join(mints[:10])
    return fetch_json(DEXSCREENER_TOKENS_URL + joined, allowed_hosts=ALLOWED_DEX_HOSTS)


def _extract_account_keys(tx: dict[str, Any]) -> list[str]:
    msg = (tx.get("transaction") or {}).get("message") or {}
    raw_keys = msg.get("accountKeys") or []
    out = []
    for k in raw_keys:
        if isinstance(k, str):
            out.append(k)
        elif isinstance(k, dict) and k.get("pubkey"):
            out.append(str(k["pubkey"]))
    return out


def _parse_tx_events(tx: dict[str, Any], wallet: str, sig: str) -> tuple[list[dict[str, Any]], list[str]]:
    """Extract token buy/sell events and incoming SOL funder addresses for wallet."""
    events: list[dict[str, Any]] = []
    funders: list[str] = []
    meta = tx.get("meta")
    if not isinstance(meta, dict) or meta.get("err") is not None:
        return events, funders

    block_time = tx.get("blockTime")
    keys = _extract_account_keys(tx)
    sol_delta = 0.0
    if wallet in keys:
        idx = keys.index(wallet)
        pre_bals = meta.get("preBalances") or []
        post_bals = meta.get("postBalances") or []
        if idx < len(pre_bals) and idx < len(post_bals):
            sol_delta = (post_bals[idx] - pre_bals[idx]) / 1e9

    pre_tok: dict[str, float] = defaultdict(float)
    post_tok: dict[str, float] = defaultdict(float)

    for tb in meta.get("preTokenBalances") or []:
        if isinstance(tb, dict) and tb.get("owner") == wallet:
            mint = tb.get("mint")
            amt = float(((tb.get("uiTokenAmount") or {}).get("uiAmount")) or 0.0)
            if mint:
                pre_tok[mint] += amt

    for tb in meta.get("postTokenBalances") or []:
        if isinstance(tb, dict) and tb.get("owner") == wallet:
            mint = tb.get("mint")
            amt = float(((tb.get("uiTokenAmount") or {}).get("uiAmount")) or 0.0)
            if mint:
                post_tok[mint] += amt

    all_mints = set(pre_tok.keys()) | set(post_tok.keys())
    has_token_trade = False
    for mint in all_mints:
        if mint in BASE_MINTS:
            continue
        delta = post_tok[mint] - pre_tok[mint]
        if abs(delta) <= 1e-12:
            continue
        has_token_trade = True
        events.append({
            "mint": mint,
            "side": "BUY" if delta > 0 else "SELL",
            "delta": delta,
            "sol_delta": sol_delta,
            "block_time": int(block_time) if isinstance(block_time, (int, float)) else None,
            "sig": sig,
        })

    # Detect direct SOL funding transfers into wallet (when not a token swap)
    if not has_token_trade and sol_delta >= 0.05:
        msg = (tx.get("transaction") or {}).get("message") or {}
        for ix in msg.get("instructions") or []:
            if not isinstance(ix, dict):
                continue
            parsed = ix.get("parsed")
            if isinstance(parsed, dict) and parsed.get("type") == "transfer":
                info = parsed.get("info") or {}
                if info.get("destination") == wallet and info.get("source") and info.get("source") != wallet:
                    lamports = int(info.get("lamports") or 0)
                    if lamports >= 50_000_000:  # >= 0.05 SOL
                        funders.append(str(info["source"]))

    return events, funders


def _analyze_flips(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Pair chronological BUY -> SELL events per mint to measure hold durations."""
    by_mint: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for ev in events:
        if ev.get("block_time") is not None:
            by_mint[ev["mint"]].append(ev)

    flips: list[dict[str, Any]] = []
    for mint, evs in by_mint.items():
        evs.sort(key=lambda e: e["block_time"])
        open_buy = None
        for ev in evs:
            if ev["side"] == "BUY":
                if open_buy is None:
                    open_buy = ev
            elif ev["side"] == "SELL" and open_buy is not None:
                hold_sec = max(0, ev["block_time"] - open_buy["block_time"])
                flips.append({
                    "mint": mint,
                    "hold_sec": hold_sec,
                    "buy_time": open_buy["block_time"],
                    "sell_time": ev["block_time"],
                    "ultra_short": hold_sec < ULTRA_SHORT_FLIP_SEC,
                    "fast": hold_sec < FAST_FLIP_SEC,
                })
                open_buy = None
    flips.sort(key=lambda f: f["hold_sec"])
    return flips


def _parse_dex_pairs(dex_resp: Any) -> dict[str, dict[str, Any]]:
    """Map mint -> highest-liquidity Solana pair summary."""
    best: dict[str, dict[str, Any]] = {}
    pairs = dex_resp.get("pairs") if isinstance(dex_resp, dict) else None
    if not isinstance(pairs, list):
        return best
    for p in pairs:
        if not isinstance(p, dict):
            continue
        if (p.get("chainId") or "").lower() != "solana":
            continue
        base = p.get("baseToken") or {}
        mint = base.get("address")
        if not mint:
            continue
        liq_usd = float(((p.get("liquidity") or {}).get("usd")) or 0.0)
        prev = best.get(mint)
        if prev is None or liq_usd > prev["liquidity_usd"]:
            best[mint] = {
                "mint": mint,
                "symbol": sanitize_display_text(base.get("symbol") or short_addr(mint), 16),
                "liquidity_usd": liq_usd,
                "fdv": float(p.get("fdv") or 0.0),
                "dex_id": sanitize_display_text(p.get("dexId") or "dex", 16),
            }
    return best


def check_copytrap(
    raw_input: str,
    *,
    rpc_fetcher: Callable[[str, list[Any]], Any] | None = None,
    dex_fetcher: Callable[[list[str]], Any] | None = None,
    sig_limit: int = DEFAULT_SIG_LIMIT,
    max_txs: int = DEFAULT_MAX_TXS,
) -> dict[str, Any]:
    """Run /copytrap check and return structured result + Telegram-ready text."""
    blocked = guard_input(raw_input)
    if blocked:
        return {"ok": False, "blocked": True, "text": blocked}

    wallet, token_ca, err = _parse_args(raw_input)
    if err:
        if err == "invalid_token_ca":
            hint = "The optional second argument is not a valid Solana token contract address."
        else:
            hint = "Please pass a valid Solana wallet address (and optional token CA)."
        msg = (
            "🪤 Copy-Trader Trap Check (/copytrap)\n\n"
            f"{hint}\n"
            "Example: /copytrap <Solana_Wallet> [optional_token_CA]\n\n"
            "Never paste a private key or seed phrase. 🔐\n\n"
            + NFA_LINE
        )
        return {"ok": False, "error": err, "text": enforce_telegram_cap(msg)}

    rpc = rpc_fetcher or _default_rpc
    dex = dex_fetcher or _default_dex
    coverage_notes: list[str] = []

    try:
        sigs_raw = rpc("getSignaturesForAddress", [wallet, {"limit": sig_limit}])
    except HttpError as e:
        msg = (
            f"🪤 Copy-Trader Trap Check — {short_addr(wallet, 6)}\n\n"
            f"⚠️ Could not fetch recent transactions from public Solana RPC ({e.message}).\n"
            "Try again in a moment — free public RPC nodes can throttle during busy times. 🔄\n\n"
            + NFA_LINE
        )
        return {"ok": False, "error": "rpc_unavailable", "wallet": wallet, "text": enforce_telegram_cap(msg)}

    sigs = [s for s in (sigs_raw or []) if isinstance(s, dict) and s.get("signature")]
    ok_sigs = [s for s in sigs if s.get("err") is None]
    to_fetch = ok_sigs[:max_txs]

    events: list[dict[str, Any]] = []
    funders: set[str] = set()
    parsed_count = 0
    failed_tx_fetches = 0

    for s in to_fetch:
        sig = s["signature"]
        try:
            tx = rpc("getTransaction", [sig, {"encoding": "jsonParsed", "maxSupportedTransactionVersion": 0}])
        except HttpError:
            failed_tx_fetches += 1
            continue
        except Exception:
            failed_tx_fetches += 1
            continue
        if not isinstance(tx, dict):
            failed_tx_fetches += 1
            continue
        parsed_count += 1
        tx_events, tx_funders = _parse_tx_events(tx, wallet, sig)
        events.extend(tx_events)
        funders.update(tx_funders)

    if failed_tx_fetches > 0:
        coverage_notes.append(f"{failed_tx_fetches} of {len(to_fetch)} tx lookups failed/rate-limited on public RPC")

    flips = _analyze_flips(events)
    ultra_short_flips = [f for f in flips if f["ultra_short"]]
    fast_flips = [f for f in flips if f["fast"]]
    quick_dump_mints = {f["mint"] for f in ultra_short_flips}

    traded_mints = list(dict.fromkeys([e["mint"] for e in events if e["side"] == "BUY"] + [e["mint"] for e in events]))
    dex_query_mints = list(dict.fromkeys(([token_ca] if token_ca else []) + traded_mints))[:10]

    dex_map: dict[str, dict[str, Any]] = {}
    if dex_query_mints:
        try:
            dex_resp = dex(dex_query_mints)
            dex_map = _parse_dex_pairs(dex_resp)
        except HttpError as e:
            coverage_notes.append(f"DexScreener liquidity lookup failed ({e.message})")
        except Exception:
            coverage_notes.append("DexScreener liquidity lookup failed")

    bought_mints = {e["mint"] for e in events if e["side"] == "BUY"}
    micro_lp_buys = [
        dex_map[m] for m in bought_mints
        if m in dex_map and 0 < dex_map[m]["liquidity_usd"] < MICRO_LP_USD
    ]

    risk_flags: list[str] = []
    if len(quick_dump_mints) >= 2:
        risk_flags.append(
            f"Repeated quick-dump pattern: flipped {len(quick_dump_mints)} different tokens in under "
            f"{ULTRA_SHORT_FLIP_SEC}s — classic exit-liquidity pattern against copy-traders."
        )
    elif ultra_short_flips:
        f0 = ultra_short_flips[0]
        sym = dex_map.get(f0["mint"], {}).get("symbol") or short_addr(f0["mint"])
        risk_flags.append(
            f"Ultra-short flip (<{ULTRA_SHORT_FLIP_SEC}s): bought and sold {sym} in {f0['hold_sec']}s "
            f"(copy-traders who enter seconds later often buy the top)."
        )
    elif len(fast_flips) >= 2:
        risk_flags.append(
            f"Fast-exit habit: {len(fast_flips)} round-trip flips under 5 minutes in the sampled window."
        )

    if micro_lp_buys:
        lowest = min(micro_lp_buys, key=lambda x: x["liquidity_usd"])
        risk_flags.append(
            f"Micro-liquidity buys (<$15k LP): bought {len(micro_lp_buys)} thin-pool token(s), "
            f"lowest {lowest['symbol']} at {fmt_usd(lowest['liquidity_usd'])} LP "
            f"(even a 1–2 SOL copy-buy can spike price into a fast sell)."
        )

    if len(funders) >= 3:
        risk_flags.append(
            f"Multiple SOL funders cue: received SOL from {len(funders)} different wallets in this sample — "
            f"worth checking with /fund, though public RPC alone cannot prove side-wallet control."
        )

    # Risk level
    if len(quick_dump_mints) >= 2 or (ultra_short_flips and micro_lp_buys):
        risk_badge = "🔴 HIGH TRAP RISK"
        summary_line = (
            "Strong copy-trader trap signals in recent history — this wallet flips thin tokens very fast, "
            "which is where automatic copy-buyers end up holding the bag."
        )
    elif risk_flags:
        risk_badge = "🟡 CAUTION / WATCH"
        summary_line = (
            "Some fast-flip or thin-liquidity cues showed up in the recent sample. "
            "Be careful auto-copying this wallet without strict slippage and liquidity limits."
        )
    elif parsed_count == 0:
        risk_badge = "⚪ INSUFFICIENT DATA"
        summary_line = (
            "No parsed transactions were available in this sample window, so I cannot rate copy-trade risk."
        )
    else:
        risk_badge = "🟢 NO OBVIOUS TRAP PATTERN IN SAMPLE"
        summary_line = (
            f"No under-90-second quick flips or micro-LP trap buys showed up in the last {parsed_count} "
            f"parsed transactions — still stay alert, because side wallets are not visible from one address alone."
        )

    lines = [
        f"🪤 Copy-Trader Trap Check — {short_addr(wallet, 6)}",
        f"Status: {risk_badge} 📊",
        "",
        "💡 Plain-English Summary:",
        f"• {summary_line}",
        f"• Sample window: based on last {parsed_count} parsed transaction(s) (out of {len(sigs)} recent signatures).",
    ]

    if risk_flags:
        lines.append("")
        lines.append("🚩 Trap Signals Spotted:")
        for rf in risk_flags:
            lines.append(f"• {rf}")

    lines.append(
        "• Honest limit: Public RPC only shows this wallet's sampled transactions — "
        "it never guesses or invents unseen side-wallet links. 🔍"
    )

    lines.append("")
    lines.append("🔎 Technical Details:")
    lines.append(f"• Wallet: {wallet}")
    lines.append(
        f"• Sampled Activity: {len([e for e in events if e['side'] == 'BUY'])} token buy(s), "
        f"{len([e for e in events if e['side'] == 'SELL'])} token sell(s) across {len(traded_mints)} mint(s)"
    )

    if flips:
        lines.append(f"• Round-Trip Flips Detected ({len(flips)} total, {len(ultra_short_flips)} under 90s):")
        for fl in flips[:5]:
            sym = dex_map.get(fl["mint"], {}).get("symbol") or short_addr(fl["mint"])
            lp_info = dex_map.get(fl["mint"])
            lp_str = f" | LP {fmt_usd(lp_info['liquidity_usd'])}" if lp_info else ""
            tag = " [ULTRA-SHORT]" if fl["ultra_short"] else (" [FAST]" if fl["fast"] else "")
            lines.append(f"  - {sym} ({short_addr(fl['mint'])}): held {fl['hold_sec']}s{tag}{lp_str}")
    else:
        lines.append("• Round-Trip Flips Detected: none in sampled window")

    if micro_lp_buys:
        micro_str = ", ".join(f"{m['symbol']} ({fmt_usd(m['liquidity_usd'])} LP)" for m in micro_lp_buys[:4])
        lines.append(f"• Micro-Liquidity Buys (<$15k LP): {micro_str}")

    if token_ca:
        tok_dex = dex_map.get(token_ca)
        tok_evs = [e for e in events if e["mint"] == token_ca]
        if tok_dex:
            lines.append(
                f"• Target Token {tok_dex['symbol']} ({short_addr(token_ca)}): "
                f"LP {fmt_usd(tok_dex['liquidity_usd'])} | FDV {fmt_usd(tok_dex['fdv'])} | "
                f"wallet events in sample: {len(tok_evs)}"
            )
        else:
            lines.append(
                f"• Target Token ({short_addr(token_ca)}): not indexed on DexScreener | "
                f"wallet events in sample: {len(tok_evs)}"
            )

    if funders:
        lines.append(f"• Direct SOL Funders Seen in Sample: {len(funders)} wallet(s)")

    if coverage_notes:
        lines.append(f"• Partial Coverage: {'; '.join(coverage_notes)}")
    else:
        lines.append(f"• Coverage: {parsed_count}/{len(to_fetch)} sampled txs parsed + DexScreener liquidity checked")

    lines.append(f"• Checked: {now_pt_str()}")
    lines.append("")
    lines.append(NFA_LINE)

    text = enforce_telegram_cap("\n".join(lines))
    return {
        "ok": True,
        "wallet": wallet,
        "token_ca": token_ca,
        "risk_badge": risk_badge,
        "sample_window": {"signatures_seen": len(sigs), "txs_parsed": parsed_count, "txs_failed": failed_tx_fetches},
        "flips": flips,
        "ultra_short_flips": ultra_short_flips,
        "micro_lp_buys": micro_lp_buys,
        "funders_count": len(funders),
        "risk_flags": risk_flags,
        "coverage_notes": coverage_notes,
        "text": text,
    }
