"""Phase 12A #5 - Before-You-Send Solana Address & Poisoning Diff Check (/sendcheck).

Mode A: /sendcheck <address>            -> what kind of address is this, can it receive SOL safely?
Mode B: /sendcheck <addr1> vs <addr2>   -> address poisoning / clipboard hijacker comparison.

Read-only. Uses only public Solana RPC (getAccountInfo + getSignaturesForAddress), bounded and
with strict timeouts. Includes the Secret-Paste Stop! guard (never echoes secrets).
"""

import re
import time

from .rpc import DEFAULT_RPC_URL, RpcError, SolanaRpcClient
from .safety import (
    SECRET_WARNING,
    b58decode,
    format_ts_pt,
    is_on_ed25519_curve,
    looks_like_secret,
    mask_banned_words,
    validate_solana_pubkey,
)

MAX_INPUT_CHARS = 1000
SIG_LIMIT = 25
NEW_ACCOUNT_DAYS = 3

SYSTEM_PROGRAM = "11111111111111111111111111111111"
TOKEN_CLASSIC = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
TOKEN_2022 = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"
TOKEN_PROGRAMS = {TOKEN_CLASSIC: "SPL Token", TOKEN_2022: "Token-2022"}

KNOWN_LABELS = {
    "11111111111111111111111111111111": ("System Program", "program"),
    "1nc1nerator11111111111111111111111111111111": ("Burn / incinerator address", "burn"),
    "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA": ("SPL Token Program", "program"),
    "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb": ("Token-2022 Program", "program"),
    "ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL": ("Associated Token Account Program", "program"),
    "ComputeBudget111111111111111111111111111111": ("Compute Budget Program", "program"),
    "MemoSq4gqABAXKb96qnH8TysNcWxMyWCqXgDLGmfcHr": ("Memo Program v2", "program"),
    "Memo1UhkJRfHyvLMcVucJwxXeuD728EqVDDwQDxFMNo": ("Memo Program v1", "program"),
    "Stake11111111111111111111111111111111111111": ("Stake Program", "program"),
    "Vote111111111111111111111111111111111111111": ("Vote Program", "program"),
    "BPFLoaderUpgradeab1e11111111111111111111111": ("BPF Upgradeable Loader", "program"),
    "AddressLookupTab1e1111111111111111111111111": ("Address Lookup Table Program", "program"),
    "So11111111111111111111111111111111111111112": ("Wrapped SOL (WSOL) mint", "mint"),
    "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v": ("USDC mint", "mint"),
    "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB": ("USDT mint", "mint"),
    "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH": ("$CCAT mint", "mint"),
    "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN": ("JUP mint", "mint"),
    "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263": ("BONK mint", "mint"),
    "5tzFkiKscXHK5ZXCGbXZxdw7gTjjD1mBwuoFbhUvuAi9": ("Binance hot wallet", "exchange"),
    "9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM": ("Binance hot wallet 2", "exchange"),
    "2ojv9BAiHUrvsm9gxDe7fJSzbNZSJcxZvf8dqmWGHG8S": ("Coinbase hot wallet", "exchange"),
    "H8sMJSCQxfKiFTCfDR3DUMLPwcRbM61LGFJ8N4dK3WjS": ("Coinbase hot wallet 2", "exchange"),
    "FWznbcNXWQuHTawe9RxvQ2LdCENssh12dsznf4RiouN5": ("Kraken hot wallet", "exchange"),
    "5VCwKtCXgCJ6kit5FybXjvriW3xELsFDhYrPSqtJNmcD": ("OKX hot wallet", "exchange"),
    "AC5RDfQFmDS1deWZos921JfqscXdByf8BKHs5ACWjtW2": ("Bybit hot wallet", "exchange"),
    "worm2ZoG2kUd4vFXhvjh93UUH596ayRfgQ2MgjNMTth": ("Wormhole core bridge", "bridge"),
    "wormDTUJ6AWPNvk59vGQbDvGJmqbDTdgWgAqcLBCgUb": ("Wormhole token bridge", "bridge"),
}

NFA = "Read-only address check. Not financial advice (NFA). Not affiliated with Costco Wholesale. 🛡️🐈"
TIP = "🐱 Tip: always compare the WHOLE address, not just the first and last few characters. 🐾"


def _client(rpc, rpc_url, timeout):
    if rpc is not None:
        return rpc
    return SolanaRpcClient(rpc_url or DEFAULT_RPC_URL, timeout=timeout, max_calls=3)


def _strip_cmd(text):
    s = str(text or "").strip()
    if s.lower().startswith("/sendcheck"):
        s = s[len("/sendcheck"):].strip()
    return s


_VS_RE = re.compile(r"\s+(?:vs\.?|versus|compared?\s+to)\s+", re.I)


def parse_sendcheck_input(text):
    """Return ('compare', a, b) | ('single', a) | ('bad', reason)."""
    s = _strip_cmd(text)
    if not s:
        return ("empty", None, None)
    parts = _VS_RE.split(s, maxsplit=1)
    if len(parts) == 2:
        return ("compare", parts[0].strip(), parts[1].strip())
    toks = s.split()
    if len(toks) == 2:
        return ("compare", toks[0], toks[1])
    if len(toks) == 1:
        return ("single", toks[0], None)
    return ("bad", None, None)


# ------------------------------------------------------------------ Mode B: compare
def _edge_match(a, b, n):
    return len(a) >= n and len(b) >= n and a[:n] == b[:n]


def compare_addresses(a, b):
    a = str(a or "").strip()
    b = str(b or "").strip()
    res = {"mode": "compare", "a": a, "b": b, "secret": False}
    for x in (a, b):
        if looks_like_secret(x, context="sendcheck"):
            return {"secret": True, "mode": "compare", "reply": SECRET_WARNING}
    va = validate_solana_pubkey(a)
    vb = validate_solana_pubkey(b)
    res["a_valid"] = va[0] is not None
    res["b_valid"] = vb[0] is not None
    diffs = [i for i in range(max(len(a), len(b))) if i >= len(a) or i >= len(b) or a[i] != b[i]]
    res["diff_positions"] = [i + 1 for i in diffs]  # 1-based for humans
    prefix = 0
    while prefix < min(len(a), len(b)) and a[prefix] == b[prefix]:
        prefix += 1
    suffix = 0
    while suffix < min(len(a), len(b)) - prefix and a[-1 - suffix] == b[-1 - suffix]:
        suffix += 1
    res["matching_prefix"] = prefix
    res["matching_suffix"] = suffix
    ci_equal = a.lower() == b.lower() and a != b
    if a == b and res["a_valid"]:
        res["verdict"] = "EXACT MATCH"
        res["poisoning_like"] = False
    elif a == b:
        res["verdict"] = "SAME TEXT, BUT NOT A VALID SOLANA ADDRESS"
        res["poisoning_like"] = False
    else:
        lookalike = (prefix >= 3 and suffix >= 3) or prefix >= 5 or suffix >= 5 or ci_equal
        res["poisoning_like"] = bool(lookalike)
        if lookalike:
            res["verdict"] = "DIFFERENT ADDRESS — POSSIBLE ADDRESS POISONING / CLIPPER SWAP!"
        else:
            res["verdict"] = "DIFFERENT ADDRESS — POSSIBLE ADDRESS POISONING / CLIPPER SWAP! (they don't look alike, but they are still not the same address)"
    res["reply"] = format_compare_report(res)
    return res


def _highlight(a, b):
    out = []
    for i, ch in enumerate(a):
        if i >= len(b) or b[i] != ch:
            out.append(f"[{ch}]")
        else:
            out.append(ch)
    return "".join(out)


def format_compare_report(res):
    a, b = res["a"], res["b"]
    lines = ["🔍 Before-You-Send: Address Compare", ""]
    if res["verdict"] == "EXACT MATCH":
        lines.append("✅ EXACT MATCH — both addresses are exactly the same, letter by letter. 👍")
    elif res["verdict"].startswith("SAME TEXT"):
        lines.append("⚠️ Both texts are the same, but this is not a valid Solana address. Check what you copied. 🧐")
    elif res["poisoning_like"]:
        lines.append("🚨 DIFFERENT ADDRESS — POSSIBLE ADDRESS POISONING / CLIPPER SWAP!")
        lines.append("These two look almost the same at the start and/or end, but the middle is different. That's exactly how address-poisoning and clipboard-swap tricks fool people. Do NOT send until you confirm the full address from a trusted source. 🛑")
    else:
        lines.append("🛑 DIFFERENT ADDRESS — POSSIBLE ADDRESS POISONING / CLIPPER SWAP!")
        lines.append("These two addresses are not the same. Only send to the address you got directly from the person or service you trust. 🧐")
    lines.append("")
    lines.append(f"A: {_highlight(a, b)[:200]}")
    lines.append(f"B: {_highlight(b, a)[:200]}")
    lines.append("(Characters in [brackets] are different.)")
    for label, ok in (("A", res["a_valid"]), ("B", res["b_valid"])):
        if not ok:
            lines.append(f"⚠️ {label} is not a valid 32-byte base58 Solana address.")
    lines.append("")
    lines.append(TIP)
    lines.append("")
    lines.append("—— Technical details ——")
    lines.append(f"Length A: {len(a)} | Length B: {len(b)}")
    lines.append(f"Matching characters at start: {res['matching_prefix']} | at end: {res['matching_suffix']}")
    dp = res["diff_positions"]
    lines.append("Differing positions (1-based): " + (", ".join(map(str, dp[:60])) + (" …" if len(dp) > 60 else "") if dp else "none"))
    lines.append(f"Look-alike pattern (same start/end, different middle): {'yes' if res['poisoning_like'] else 'no'}")
    lines.append("Comparison is case-sensitive (Solana base58 is case-sensitive). No network calls in compare mode.")
    lines.append(NFA)
    return "\n".join(lines)


# ------------------------------------------------------------------ Mode A: classify
def _rpc_err_text(e):
    kind = getattr(e, "kind", "network")
    return {
        "rate_limited": "public Solana RPC is rate-limiting right now (429)",
        "timeout": "public Solana RPC timed out",
        "blocked_url": "the RPC URL was blocked by the safety guard (only public https allowed)",
        "budget_exceeded": "the safe RPC lookup limit was reached",
    }.get(kind, "public Solana RPC could not be reached or answered badly")


def classify_address(address, rpc=None, rpc_url=None, timeout=8.0, now=None):
    addr, raw, on_curve = validate_solana_pubkey(address)
    res = {"mode": "single", "address": str(address or "").strip(), "valid": addr is not None,
           "on_curve": bool(on_curve) if addr else None, "kind": None, "label": None, "label_type": None,
           "owner": None, "executable": None, "lamports": None, "token_owner": None, "mint": None,
           "activity": None, "partial": False, "rpc_notes": [], "warnings": [], "secret": False}
    if addr is None:
        res["kind"] = "invalid"
        return res
    if addr in KNOWN_LABELS:
        res["label"], res["label_type"] = KNOWN_LABELS[addr]

    client = None
    try:
        client = _client(rpc, rpc_url, timeout)
    except RpcError as e:
        res["partial"] = True
        res["rpc_notes"].append(_rpc_err_text(e))
    except Exception:
        res["partial"] = True
        res["rpc_notes"].append("public Solana RPC could not be set up")

    acct_ok = False
    value = None
    if client is not None:
        try:
            r = client.call("getAccountInfo", [addr, {"encoding": "jsonParsed", "commitment": "confirmed"}])
            if isinstance(r, dict) and "value" in r:
                value = r.get("value")
                acct_ok = True
            elif r is None:
                res["partial"] = True
                res["rpc_notes"].append("public Solana RPC returned no account data")
            else:
                res["partial"] = True
                res["rpc_notes"].append("public Solana RPC returned an unexpected account response")
        except RpcError as e:
            res["partial"] = True
            res["rpc_notes"].append(_rpc_err_text(e))
        except Exception:
            res["partial"] = True
            res["rpc_notes"].append("public Solana RPC could not be reached or answered badly")

    if acct_ok:
        if value is None:
            res["kind"] = "unused_on_curve" if on_curve else "unused_off_curve"
            res["lamports"] = 0
        elif isinstance(value, dict):
            owner = value.get("owner")
            res["owner"] = owner
            res["executable"] = bool(value.get("executable"))
            res["lamports"] = value.get("lamports")
            data = value.get("data")
            parsed = data.get("parsed") if isinstance(data, dict) else None
            ptype = parsed.get("type") if isinstance(parsed, dict) else None
            info = parsed.get("info") if isinstance(parsed, dict) and isinstance(parsed.get("info"), dict) else {}
            if res["executable"]:
                res["kind"] = "program"
            elif owner in TOKEN_PROGRAMS and ptype == "mint":
                res["kind"] = "mint"
                res["mint_info"] = {"decimals": info.get("decimals"), "supply": info.get("supply"),
                                    "mint_authority": info.get("mintAuthority"), "program": TOKEN_PROGRAMS[owner]}
            elif owner in TOKEN_PROGRAMS and ptype == "account":
                res["kind"] = "token_account"
                res["token_owner"] = info.get("owner")
                res["mint"] = info.get("mint")
                res["token_program"] = TOKEN_PROGRAMS[owner]
            elif owner in TOKEN_PROGRAMS:
                res["kind"] = "token_program_other"
            elif owner == SYSTEM_PROGRAM:
                space = value.get("space")
                if on_curve and (space in (0, None)):
                    res["kind"] = "wallet"
                elif on_curve:
                    res["kind"] = "system_account_with_data"
                else:
                    res["kind"] = "off_curve_system"
            else:
                res["kind"] = "program_owned" if not on_curve else "program_owned_on_curve"
        else:
            res["partial"] = True
            res["rpc_notes"].append("public Solana RPC returned an unexpected account value")
    if res["kind"] is None:
        # offline / partial fallback from curve + labels only
        if res["label_type"] in ("program", "burn"):
            res["kind"] = "program" if res["label_type"] == "program" else "burn"
        elif res["label_type"] == "mint":
            res["kind"] = "mint"
        elif not on_curve:
            res["kind"] = "off_curve_unknown"
        else:
            res["kind"] = "unknown_on_curve"

    # Activity
    if client is not None and res["kind"] not in ("program",):
        try:
            sigs = client.call("getSignaturesForAddress", [addr, {"limit": SIG_LIMIT}])
            if isinstance(sigs, list):
                times = [s.get("blockTime") for s in sigs if isinstance(s, dict) and s.get("blockTime")]
                failed = sum(1 for s in sigs if isinstance(s, dict) and s.get("err"))
                t_now = now if now is not None else time.time()
                act = {"count": len(sigs), "capped": len(sigs) >= SIG_LIMIT, "failed": failed,
                       "newest": max(times) if times else None, "oldest_seen": min(times) if times else None}
                if times:
                    act["newest_age_days"] = round((t_now - act["newest"]) / 86400, 1)
                    act["oldest_seen_age_days"] = round((t_now - act["oldest_seen"]) / 86400, 1)
                res["activity"] = act
            else:
                res["partial"] = True
                res["rpc_notes"].append("activity lookup returned an unexpected response")
        except RpcError as e:
            res["partial"] = True
            res["rpc_notes"].append("activity lookup: " + _rpc_err_text(e))
        except Exception:
            res["partial"] = True
            res["rpc_notes"].append("activity lookup: public Solana RPC could not be reached")
    return res


def _lamports_sol(l):
    try:
        return f"{int(l) / 1e9:.6f} SOL"
    except Exception:
        return "unknown"


def format_sendcheck_report(res):
    lines = ["🔍 Before-You-Send Address Check", "", f"Address: {res['address'][:60]}", ""]
    k = res["kind"]
    if res.get("label_type") == "burn":
        k = "burn"
    if k == "invalid":
        lines.append("❌ That doesn't look like a Solana address. A Solana address is 32–44 letters and numbers (base58, no 0, O, I or l).")
        lines.append("")
        lines.append("Example: /sendcheck <address>   or   /sendcheck <address 1> vs <address 2>")
        lines.append(NFA)
        return "\n".join(lines)
    plain = {
        "wallet": "✅ This looks like a normal Solana wallet. It can receive SOL. Still double-check every character before you send. 👍",
        "unused_on_curve": "🆕 This address is valid, but it has never been used on-chain (no account yet). It could be a brand-new wallet — or a typo. Check every character carefully before sending. 🧐",
        "unused_off_curve": "⚠️ This address is valid but 'off-curve' (a program-derived style address) and has no account yet. Don't send here unless you know exactly what it is. 🛑",
        "mint": "🚨 STOP! This is a TOKEN MINT address, not a wallet. SOL sent to a mint can get stuck and may be lost for good. 🛑",
        "token_account": "🚨 STOP! This is a TOKEN ACCOUNT (it holds one kind of token for one owner), not a normal wallet. SOL sent here can get stuck. Send to the OWNER wallet instead (shown below). 🛑",
        "token_program_other": "⚠️ This account belongs to a token program but isn't a normal wallet. Don't send SOL here unless you know exactly what it is. 🛑",
        "program": "🚨 STOP! This is a PROGRAM (smart contract) address. Don't send SOL straight to a program. 🛑",
        "burn": "🚨 STOP! This is a burn address. Anything sent here is gone forever. 🛑",
        "program_owned": "⚠️ This is a PROGRAM-OWNED address (likely a pool, vault, PDA or program data). Sending SOL straight here can get it stuck. Only use it if the app itself told you to. 🛑",
        "program_owned_on_curve": "⚠️ This account is owned by a program, not the System Program. It is not a normal wallet. Be careful sending SOL here. 🧐",
        "off_curve_system": "⚠️ This is an off-curve address (program-derived style). It may be a vault or PDA. Be careful sending SOL here. 🧐",
        "system_account_with_data": "⚠️ This is a System Program account that holds data (for example a nonce account). It is not a normal wallet. Be careful. 🧐",
        "off_curve_unknown": "⚠️ This address is off-curve (program-derived style, like a PDA). I couldn't check on-chain right now, so don't send until you confirm what it is. 🧐",
        "unknown_on_curve": "❔ This address is a valid on-curve Solana address, but I couldn't check on-chain right now. Try again in a minute and compare every character before sending. 🧐",
    }
    lines.append(plain.get(k, "❔ Couldn't classify this address."))
    if res["label"]:
        lt = res["label_type"]
        if lt == "exchange":
            lines.append(f"🏷️ Known label: {res['label']}. Exchange hot wallets are shared — deposits usually need YOUR personal deposit address from the exchange, plus any memo/tag it asks for.")
        elif lt == "bridge":
            lines.append(f"🏷️ Known label: {res['label']}. Don't send straight to a bridge program.")
        else:
            lines.append(f"🏷️ Known label: {res['label']}.")
    if k == "token_account":
        lines.append(f"👤 Token account owner: {res.get('token_owner') or 'unknown'}")
        lines.append(f"🪙 Token mint: {res.get('mint') or 'unknown'}")
    act = res.get("activity")
    if act is not None and k in ("wallet", "unused_on_curve", "unknown_on_curve"):
        if act["count"] == 0:
            lines.append("📭 Recent activity: none found. This address looks brand new or unused.")
        else:
            newest = format_ts_pt(act["newest"]) if act.get("newest") else "unknown time"
            lines.append(f"📈 Recent activity: {act['count']}{'+' if act['capped'] else ''} recent transaction(s); newest {newest}.")
            if act.get("oldest_seen_age_days") is not None and not act["capped"] and act["oldest_seen_age_days"] <= NEW_ACCOUNT_DAYS:
                lines.append("🆕 All activity seen is from the last few days — this looks like a brand-new address. Double-check who gave it to you.")
    if res["partial"]:
        lines.append("")
        lines.append("🟡 PARTIAL RESULT: " + "; ".join(dict.fromkeys(res["rpc_notes"])) + ". On-chain details may be incomplete — this is NOT a clean bill of health.")
    lines.append("")
    lines.append(TIP)
    lines.append("🐱 Want to compare with an address you trust? Use: /sendcheck <address 1> vs <address 2>")
    lines.append("")
    lines.append("—— Technical details ——")
    lines.append(f"Base58 decodes to 32 bytes: yes | Ed25519 on-curve: {'yes' if res['on_curve'] else 'no (off-curve / PDA-style)'}")
    lines.append(f"Classification: {k}")
    if res.get("owner"):
        lines.append(f"Account owner program: {res['owner']}")
    if res.get("executable") is not None:
        lines.append(f"Executable: {'yes' if res['executable'] else 'no'}")
    if res.get("lamports") is not None:
        lines.append(f"Balance: {_lamports_sol(res['lamports'])}")
    if res.get("mint_info"):
        mi = res["mint_info"]
        lines.append(f"Mint program: {mi.get('program')} | decimals: {mi.get('decimals')} | supply: {mi.get('supply')}")
    if act is not None:
        lines.append(f"Signatures checked: {act['count']} (limit {SIG_LIMIT}) | failed txs: {act['failed']}")
    if res["rpc_notes"]:
        lines.append("RPC notes: " + "; ".join(dict.fromkeys(res["rpc_notes"])))
    lines.append("RPC calls used: getAccountInfo + getSignaturesForAddress only (read-only, bounded).")
    lines.append(NFA)
    return "\n".join(lines)


def analyze_sendcheck(text, rpc=None, rpc_url=None, timeout=8.0, now=None):
    raw = "" if text is None else str(text)
    # K2 Bundle 1 [L-2]: run the secret check on the FULL un-truncated raw input before the length cap.
    if looks_like_secret(raw, context="sendcheck"):
        return {"secret": True, "reply": SECRET_WARNING}
    if len(raw) > MAX_INPUT_CHARS:
        return {"secret": False, "kind": "too_long",
                "reply": "❌ That's too long for an address check. Paste one Solana address, or two addresses separated by 'vs'.\n" + NFA}
    if looks_like_secret(raw, context="sendcheck"):
        return {"secret": True, "reply": SECRET_WARNING}
    mode, a, b = parse_sendcheck_input(raw)
    if mode == "empty":
        return {"secret": False, "kind": "empty",
                "reply": "🔍 Before-You-Send Address Check: paste the address you're about to send to.\nExample: /sendcheck <address>\nCompare two: /sendcheck <address 1> vs <address 2>\n" + TIP}
    if mode == "bad":
        return {"secret": False, "kind": "bad_input",
                "reply": "❌ Please paste one Solana address, or exactly two addresses separated by 'vs'.\nExample: /sendcheck <address 1> vs <address 2>"}
    if mode == "compare":
        return compare_addresses(a, b)
    if looks_like_secret(a, context="sendcheck"):
        return {"secret": True, "reply": SECRET_WARNING}
    res = classify_address(a, rpc=rpc, rpc_url=rpc_url, timeout=timeout, now=now)
    res["reply"] = format_sendcheck_report(res)
    return res


def sendcheck_reply(text, rpc=None, rpc_url=None, timeout=8.0):
    return analyze_sendcheck(text, rpc=rpc, rpc_url=rpc_url, timeout=timeout)["reply"]
