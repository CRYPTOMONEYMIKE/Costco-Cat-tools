"""Phase 15: /bridge — Canonical Bridge Domain & Wrapped/Stablecoin Contract Verifier.

Pure Python stdlib only, zero paid API keys.
"""

from __future__ import annotations

import re
import urllib.parse
from typing import Any, Callable

from .net import HttpError, _ip_literal_kind, fetch_json
from .safety import (
    MAX_BRIDGE_INPUT_CHARS,
    MAX_TELEGRAM_CHARS,
    NFA_LINE,
    SECRET_WARNING,
    defang_host,
    detect_secret_paste,
    enforce_telegram_cap,
    is_valid_evm_address,
    is_valid_solana_address,
    sanitize_display_text,
)

OFFICIAL_BRIDGES: dict[str, tuple[str, ...]] = {
    "Wormhole": ("portalbridge.com", "wormhole.com"),
    "Across": ("across.to", "app.across.to"),
    "deBridge": ("app.debridge.finance", "debridge.finance"),
    "Stargate / LayerZero": ("stargate.finance", "layerzero.network"),
    "Relay": ("relay.link",),
    "Mayan": ("swap.mayan.finance", "mayan.finance"),
    "Jupiter Bridge": ("jup.ag",),
    "Base Bridge": ("bridge.base.org", "superbridge.app"),
    "Arbitrum Bridge": ("bridge.arbitrum.io",),
    "Optimism Bridge": ("app.optimism.io", "superbridge.app"),
    "Hop": ("app.hop.exchange", "hop.exchange"),
    "Circle CCTP": ("circle.com", "www.circle.com"),
}

BRIDGE_KEYWORDS: dict[str, str] = {
    "wormhole": "Wormhole",
    "portalbridge": "Wormhole",
    "across": "Across",
    "debridge": "deBridge",
    "stargate": "Stargate / LayerZero",
    "layerzero": "Stargate / LayerZero",
    "relay": "Relay",
    "mayan": "Mayan",
    "superbridge": "Base Bridge",
    "arbitrum": "Arbitrum Bridge",
    "optimism": "Optimism Bridge",
    "hop": "Hop",
    "circle": "Circle CCTP",
    "cctp": "Circle CCTP",
    "jupiter": "Jupiter Bridge",  # Phase 15.1 [L-3]
}

CANONICAL_TOKENS: dict[str, list[tuple[str, str, str]]] = {
    "USDC": [
        ("Solana", "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v", "Circle Native USDC"),
        ("Ethereum", "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48", "Circle Native USDC"),
        ("Base", "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913", "Circle Native USDC"),
        ("Arbitrum", "0xaf88d065e77c8cC2239327C5EDb3A432268e5831", "Circle Native USDC"),
        ("Optimism", "0x0b2C639c533813f4Aa9D7837CAf62653d097Ff85", "Circle Native USDC"),
        ("Polygon", "0x3c499c542cEF5E3811e1192ce70d8cC03d5c3359", "Circle Native USDC"),
        ("BSC", "0x8AC76a51cc950d9822D68b83fE1Ad97B32Cd580d", "Binance-Peg USDC"),
    ],
    "USDT": [
        ("Solana", "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB", "Tether Native USDT"),
        ("Ethereum", "0xdAC17F958D2ee523a2206206994597C13D831ec7", "Tether Native USDT"),
        ("Arbitrum", "0xFd086bC7CD5C481DCC9C85ebE478A1C0b69FCbb9", "Tether USDT0 / Canonical"),
        ("Optimism", "0x94b008aA00579c1307B0EF2c499aD98a8ce58e58", "Canonical Bridged USDT"),
        ("Polygon", "0xc2132D05D31c914a87C6611C10748AEb04B58e8F", "Canonical PoS USDT"),
        ("BSC", "0x55d398326f99059fF775485246999027B3197955", "Binance-Peg USDT"),
    ],
    "WBTC": [
        ("Ethereum", "0x2260FAC5E5542a773Aa44fBCfeDf7C193bc2C599", "BitGo Canonical WBTC"),
        ("Arbitrum", "0x2f2a2543B76A4166549F7aaB2e75Bef0aefC5B0f", "Canonical Arbitrum WBTC"),
        ("Optimism", "0x68f180fcCe6836688e9084f035309E29Bf0A2095", "Canonical Optimism WBTC"),
        ("Polygon", "0x1BFD67037B42Cf73acF2047067bd4F2C47D9BfD6", "Canonical Polygon WBTC"),
        ("Solana", "3NZ9JMVBmGAqocybic2c7LQCJScmgsAZ6vQqTDzcqmJh", "Wormhole Portal WBTC"),
    ],
    "WETH": [
        ("Ethereum", "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2", "Canonical WETH9"),
        ("Base", "0x4200000000000000000000000000000000000006", "Canonical OP-Stack WETH"),
        ("Arbitrum", "0x82aF49447D8a07e3bd95BD0d56f35241523fBab1", "Canonical Arbitrum WETH"),
        ("Optimism", "0x4200000000000000000000000000000000000006", "Canonical OP-Stack WETH"),
        ("Polygon", "0x7ceB23fD6bC0adD59E62ac25578270cFf1b9f619", "Canonical PoS WETH"),
        ("Solana", "7vfCXTUXx5WJV5JADk17DUJ4ksgau7utNKj4b963voxs", "Wormhole Portal WETH"),
    ],
    "CBBTC": [
        ("Ethereum", "0xcbB7C0000aB88B473b1f5aFd9ef808440eed33Bf", "Coinbase Wrapped BTC"),
        ("Base", "0xcbB7C0000aB88B473b1f5aFd9ef808440eed33Bf", "Coinbase Wrapped BTC"),
        ("Arbitrum", "0xcbB7C0000aB88B473b1f5aFd9ef808440eed33Bf", "Coinbase Wrapped BTC"),
        ("Solana", "cbbtcf3aa214zXHbiAZQwf4122FBYbraNdFqgw4iMij", "Coinbase Wrapped BTC (SPL)"),
    ],
    "WSOL": [
        ("Solana", "So11111111111111111111111111111111111111112", "Native Wrapped SOL"),
    ],
    "JITOSOL": [
        ("Solana", "J1toso1uCk3RLmjorhTtrVwY9HJ7X8V9yYac6Y7kGCPn", "Jito Staked SOL"),
    ],
    "MSOL": [
        ("Solana", "mSoLzYCxHdYgdzU16g5QSh3i5K3z3KZK7ytfqcJm7So", "Marinade Staked SOL"),
    ],
    "STETH": [
        ("Ethereum", "0xae7ab96520DE3A18E5e111B5EaAb095312D7fE84", "Lido Staked ETH"),
    ],
    "WSTETH": [
        ("Ethereum", "0x7f39C581F595B53c5cb19bD0b3f8dA6c935E2Ca0", "Lido Wrapped stETH"),
        ("Base", "0xc1CBa3fCea344f92D9239c08C0568f6F2F0ee452", "Canonical Base wstETH"),
        ("Arbitrum", "0x5979D7b546E38E414F7E9822514be443A4800529", "Canonical Arbitrum wstETH"),
        ("Optimism", "0x1F32b1c2345538c0c6f582fCB022739c4A194Ebb", "Canonical Optimism wstETH"),
    ],
    "CCAT": [
        ("Solana", "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH", "Official Costco Cat ($CCAT)"),
    ],
}

_ADDR_INDEX: dict[str, list[tuple[str, str, str, str]]] = {}
for _tkr, _entries in CANONICAL_TOKENS.items():
    for _chain, _addr, _note in _entries:
        _key = _addr.lower() if _addr.startswith("0x") else _addr
        _ADDR_INDEX.setdefault(_key, []).append((_tkr, _chain, _addr, _note))

PROTECTED_TICKERS = frozenset(CANONICAL_TOKENS.keys())

def _levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        curr = [i]
        for j, cb in enumerate(b, 1):
            cost = 0 if ca == cb else 1
            curr.append(min(curr[j - 1] + 1, prev[j] + 1, prev[j - 1] + cost))
        prev = curr
    return prev[-1]

def _check_bridge_url(raw: str) -> dict[str, Any]:
    s = raw.strip()
    parsed = urllib.parse.urlparse(s if "://" in s else "https://" + s)
    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if not host:
        return {"mode": "url", "verdict": "CAUTION", "host": sanitize_display_text(s, 60), "flags": ["Could not parse a valid domain from that URL."]}
    ip_kind = _ip_literal_kind(host)
    if ip_kind in ("noncanonical_ipv4", "ipv4", "ipv6"):
        return {"mode": "url", "verdict": "STOP", "host": sanitize_display_text(host, 60), "official": False, "bridge": None, "flags": ["Disguised or raw IP address — real crypto bridges NEVER run on raw/hex/octal IPs!"]}
    for name, doms in OFFICIAL_BRIDGES.items():
        for d in doms:
            if host == d or host.endswith("." + d):
                return {"mode": "url", "verdict": "OFFICIAL", "host": host, "official": True, "bridge": name, "official_domains": list(doms), "flags": []}
    flags: list[str] = []
    if "xn--" in host or any(ord(c) > 127 for c in host):
        flags.append("Punycode / non-ASCII lookalike characters detected — classic phishing trick!")
    norm = re.sub(r"[^a-z0-9]", "", host)
    matched_bridge = None
    for kw, bname in BRIDGE_KEYWORDS.items():
        if kw in norm:
            matched_bridge = bname
            official_list = ", ".join(OFFICIAL_BRIDGES[bname])
            flags.append(f"FAKE {bname} lookalike! {host} is NOT an official {bname} domain (official: {official_list}).")
            break
    if not matched_bridge:
        parts = [p for p in host.split(".") if p]
        sld = parts[-2] if len(parts) >= 2 else host
        for bname, doms in OFFICIAL_BRIDGES.items():
            for d in doms:
                d_parts = d.split(".")
                stem = d_parts[-2] if len(d_parts) >= 2 else d
                if len(stem) >= 4 and stem != sld:
                    dist = _levenshtein(sld, stem)
                    if dist == 1 or (len(stem) >= 7 and dist <= 2):
                        matched_bridge = bname
                        flags.append(f"Typosquat lookalike of official {bname} domain ({d})!")
                        break
            if matched_bridge:
                break
    if flags:
        return {"mode": "url", "verdict": "STOP", "host": host, "official": False, "bridge": matched_bridge, "flags": flags}
    return {"mode": "url", "verdict": "CAUTION", "host": host, "official": False, "bridge": None, "flags": ["Not in our verified official bridge registry. Double-check the URL via DefiLlama or the protocol official X/docs before bridging funds."]}

def _check_contract(addr: str, *, offline: bool = False, fetcher: Callable[..., Any] | None = None) -> dict[str, Any]:
    ca = addr.strip()
    is_evm = is_valid_evm_address(ca)
    key = ca.lower() if is_evm else ca
    matches = _ADDR_INDEX.get(key)
    if matches:
        return {"mode": "contract", "verdict": "CANONICAL", "address": ca, "chain_family": "EVM" if is_evm else "Solana", "matches": matches, "flags": []}
    dex_symbol = None
    dex_name = None
    dex_chain = None
    dex_liq = None
    rug_score = None
    impersonated_ticker = None
    flags: list[str] = []
    if not offline:
        fn = fetcher or fetch_json
        try:
            dex = fn(f"https://api.dexscreener.com/latest/dex/tokens/{urllib.parse.quote(ca, safe='')}", timeout=6, allowed_hosts={"api.dexscreener.com"})
            if isinstance(dex, dict) and isinstance(dex.get("pairs"), list) and dex["pairs"]:
                pair = dex["pairs"][0]
                base = pair.get("baseToken") or {}
                dex_symbol = str(base.get("symbol") or "").strip().upper()
                dex_name = str(base.get("name") or "").strip()
                dex_chain = str(pair.get("chainId") or "").strip()
                liq = pair.get("liquidity") or {}
                if isinstance(liq, dict) and liq.get("usd") is not None:
                    dex_liq = float(liq["usd"])
                clean_sym = dex_symbol.lstrip("$")
                if clean_sym in PROTECTED_TICKERS:
                    impersonated_ticker = clean_sym
                    flags.append(f"FAKE / IMPERSONATOR TOKEN ALERT! This contract uses ticker {clean_sym} ({sanitize_display_text(dex_name, 40)}) on {dex_chain or 'chain'}, but its address does NOT match the official canonical {clean_sym} contract!")
        except (HttpError, Exception):
            pass
        if not is_evm:
            try:
                rc = fn(f"https://api.rugcheck.xyz/v1/tokens/{urllib.parse.quote(ca, safe='')}/report/summary", timeout=6, allowed_hosts={"api.rugcheck.xyz"})
                if isinstance(rc, dict) and rc.get("score") is not None:
                    rug_score = rc.get("score")
            except (HttpError, Exception):
                pass
    if impersonated_ticker:
        verdict = "FAKE_IMPERSONATOR"
    else:
        verdict = "UNVERIFIED"
        flags.append("Not in our canonical wrapped/stablecoin registry (USDC, USDT, WBTC, WETH, cbBTC, WSOL, JitoSOL, mSOL, stETH, wstETH, $CCAT).")
    return {
        "mode": "contract",
        "verdict": verdict,
        "address": ca,
        "chain_family": "EVM" if is_evm else "Solana",
        "matches": [],
        "impersonated_ticker": impersonated_ticker,
        "dex_symbol": dex_symbol,
        "dex_name": dex_name,
        "dex_chain": dex_chain,
        "dex_liq": dex_liq,
        "rug_score": rug_score,
        "flags": flags,
    }

def check_bridge(raw_input: str, *, offline: bool = False, fetcher: Callable[..., Any] | None = None) -> dict[str, Any]:
    text = (raw_input or "").strip()
    if not text:
        return {"mode": "help", "verdict": "HELP"}
    if detect_secret_paste(text, allow_eip712_hashes=False):
        return {"mode": "secret", "verdict": "SECRET_STOP"}
    if len(text) > MAX_BRIDGE_INPUT_CHARS:
        return {"mode": "oversized", "verdict": "CAUTION", "length": len(text)}
    token = text.split()[0].strip()
    if is_valid_evm_address(token) or (is_valid_solana_address(token) and "." not in token and "://" not in token):
        return _check_contract(token, offline=offline, fetcher=fetcher)
    clean_tkr = token.lstrip("$").upper()
    if clean_tkr in CANONICAL_TOKENS and "." not in token and "/" not in token:
        return {"mode": "ticker", "verdict": "TICKER_INFO", "ticker": clean_tkr, "entries": CANONICAL_TOKENS[clean_tkr]}
    if "://" in token or "." in token or token.startswith("["):
        return _check_bridge_url(token)
    low = token.lower()
    if low in BRIDGE_KEYWORDS:
        bname = BRIDGE_KEYWORDS[low]
        return {"mode": "bridge_info", "verdict": "OFFICIAL", "bridge": bname, "official_domains": list(OFFICIAL_BRIDGES[bname])}
    return {"mode": "unknown", "verdict": "CAUTION", "query": sanitize_display_text(token, 50)}

def format_bridge_reply(res: dict[str, Any]) -> str:
    mode = res.get("mode")
    if mode == "secret":
        return SECRET_WARNING
    if mode == "help":
        return enforce_telegram_cap(
            "🌉 /bridge — Canonical Bridge & Wrapped/Stablecoin Verifier 🛡️\n\n"
            "Check if a bridge site is real OR if a wrapped token / stablecoin contract is the true canonical version!\n\n"
            "Examples:\n"
            "• /bridge https://portalbridge.com (check a bridge link)\n"
            "• /bridge USDC (list official USDC contracts across chains)\n"
            "• /bridge EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v (verify a contract)\n"
            "• /bridge $CCAT (official Costco Cat CA)\n\n"
            "Supported tickers: USDC, USDT, WBTC, WETH, cbBTC, WSOL, JitoSOL, mSOL, stETH, wstETH, $CCAT\n"
            "🔒 Only paste public links or contract addresses — never a seed phrase or private key.\n"
            + NFA_LINE
        )
    if mode == "oversized":
        return enforce_telegram_cap(
            f"🟡 CAUTION — Input too long ({res.get('length', 0):,} chars > {MAX_BRIDGE_INPUT_CHARS:,} limit) 🔎\n\n"
            "🧒 Plain English: Please send just one bridge URL, contract address, or ticker (like /bridge USDC or /bridge https://across.to).\n\n"
            + NFA_LINE
        )
    if mode == "ticker":
        tkr = res["ticker"]
        entries = res["entries"]
        lines = [
            f"🪙 Official Canonical {tkr} Contracts 🛡️",
            "",
            f"🧒 Plain English: Anyone can make a fake coin named {tkr}! Always compare the contract address character-by-character before you swap or bridge.",
            "",
            "🔧 Verified Canonical Addresses:",
        ]
        for chain, addr, note in entries:
            lines.append(f"• {chain}: {addr} ({note})")
        lines.append("")
        lines.append(NFA_LINE)
        return enforce_telegram_cap("\n".join(lines), MAX_TELEGRAM_CHARS)
    if mode == "bridge_info":
        bname = res["bridge"]
        doms = ", ".join(res["official_domains"])
        # Phase 15.2 [B1-1]: build the header first. Previously an inline ternary was followed by
        # adjacent string literals, which attach only to the else branch, so every bridge whose
        # name ends in "Bridge" lost the Plain English text, Verified Domain(s), and NFA footer.
        header = (
            f"🌉 Official {bname} Domains 🛡️\n\n"
            if bname.endswith("Bridge")
            else f"🌉 Official {bname} Bridge Domains 🛡️\n\n"
        )
        return enforce_telegram_cap(
            header
            + "🧒 Plain English: Only use the exact official domain(s) below — bookmark them and never click sponsored ads for bridges.\n\n"
            f"🔧 Verified Domain(s): {doms}\n\n"
            + NFA_LINE
        )
    if mode == "url":
        verdict = res["verdict"]
        host = res["host"]
        flags = res.get("flags") or []
        if verdict != "OFFICIAL" and host and "." in host:
            # Phase 15.1 [L-1]: defang unofficial/unverified hosts echoed inside flags.
            flags = [f.replace(host, defang_host(host)) for f in flags]
        if verdict == "OFFICIAL":
            doms = ", ".join(res.get("official_domains") or [host])
            return enforce_telegram_cap(
                f"🟢 OFFICIAL BRIDGE DOMAIN — {res['bridge']} 🛡️\n\n"
                f"🧒 Plain English: {host} is an official domain for {res['bridge']}. Still check your browser bar carefully and test with a small amount first.\n\n"
                f"🔧 Technical Details:\n• Checked Host: {host}\n• Official Registry Match: {res['bridge']} ({doms})\n\n"
                + NFA_LINE
            )
        if verdict == "STOP":
            lines = [
                "🛑 STOP — FAKE / SUSPICIOUS BRIDGE LINK 🚨",
                "",
                "🧒 Plain English: Do NOT connect your wallet or bridge funds here! This looks like a fake bridge site designed to steal your tokens.",
                "",
                "🚩 Red Flags:",
            ]
            for fl in flags:
                lines.append(f"• {fl}")
            lines.append("")
            lines.append(f"🔧 Checked Host: {defang_host(host)}")  # Phase 15.1 [L-1]
            lines.append("")
            lines.append(NFA_LINE)
            return enforce_telegram_cap("\n".join(lines), MAX_TELEGRAM_CHARS)
        return enforce_telegram_cap(
            "🟡 CAUTION — UNVERIFIED BRIDGE DOMAIN 🔎\n\n"
            f"🧒 Plain English: {defang_host(host)} is NOT in our verified official bridge list. Double-check it on DefiLlama or the project official docs before moving money.\n\n"
            f"🔧 Checked Host: {defang_host(host)}\n\n"
            + NFA_LINE
        )
    if mode == "contract":
        verdict = res["verdict"]
        ca = res["address"]
        fam = res["chain_family"]
        if verdict == "CANONICAL":
            lines = [
                "🟢 VERIFIED CANONICAL CONTRACT 🛡️",
                "",
                "🧒 Plain English: Good news — this exact contract address matches an official canonical token in our verified registry!",
                "",
                "🔧 Registry Match:",
            ]
            for tkr, chain, caddr, note in res["matches"]:
                lines.append(f"• {tkr} on {chain}: {caddr} ({note})")
            lines.append("")
            lines.append(NFA_LINE)
            return enforce_telegram_cap("\n".join(lines), MAX_TELEGRAM_CHARS)
        if verdict == "FAKE_IMPERSONATOR":
            tkr = res["impersonated_ticker"]
            lines = [
                f"🛑 STOP — FAKE {tkr} IMPERSONATOR CONTRACT! 🚨",
                "",
                f"🧒 Plain English: DANGER! This token calls itself {tkr}, but its contract address is NOT the real canonical {tkr}! Scammers make fake stablecoins/wrapped tokens to trick people.",
                "",
                "🚩 Red Flags:",
            ]
            for fl in res.get("flags") or []:
                lines.append(f"• {fl}")
            lines.append("")
            lines.append("🔧 Technical Details:")
            lines.append(f"• Checked Address ({fam}): {ca}")
            if res.get("dex_symbol"):
                liq_s = f" | Liquidity: ${res['dex_liq']:,.0f}" if res.get("dex_liq") is not None else ""
                lines.append(f"• DexScreener: {res['dex_symbol']} ({sanitize_display_text(res.get('dex_name') or '', 40)}) on {res.get('dex_chain') or 'unknown'}{liq_s}")
            if res.get("rug_score") is not None:
                lines.append(f"• RugCheck Score: {res['rug_score']}")
            lines.append(f"• Run /bridge {tkr} to see the real official {tkr} contracts.")
            lines.append("")
            lines.append(NFA_LINE)
            return enforce_telegram_cap("\n".join(lines), MAX_TELEGRAM_CHARS)
        lines = [
            "🟡 NOT A CANONICAL WRAPPED/STABLECOIN CONTRACT 🔎",
            "",
            "🧒 Plain English: This contract is NOT one of the major official stablecoins or wrapped tokens (USDC, USDT, WBTC, WETH, cbBTC, WSOL, JitoSOL, mSOL, stETH, wstETH, $CCAT). If someone told you it is one of those, STOP!",
            "",
            "🔧 Technical Details:",
            f"• Checked Address ({fam}): {ca}",
        ]
        if res.get("dex_symbol"):
            liq_s = f" | Liquidity: ${res['dex_liq']:,.0f}" if res.get("dex_liq") is not None else ""
            lines.append(f"• DexScreener: {res['dex_symbol']} ({sanitize_display_text(res.get('dex_name') or '', 40)}) on {res.get('dex_chain') or 'unknown'}{liq_s}")
        if res.get("rug_score") is not None:
            lines.append(f"• RugCheck Score: {res['rug_score']}")
        lines.append("• Tip: Use /scan <CA> (Solana) or /evm <CA> (EVM) for a full token safety scan.")
        lines.append("")
        lines.append(NFA_LINE)
        return enforce_telegram_cap("\n".join(lines), MAX_TELEGRAM_CHARS)
    return enforce_telegram_cap(
        f"🟡 Could not recognize {res.get('query', '')} as a bridge URL, contract address, or supported ticker. 🔎\n\n"
        "Try /bridge USDC, /bridge https://portalbridge.com, or /bridge <contract address>.\n\n"
        + NFA_LINE
    )
