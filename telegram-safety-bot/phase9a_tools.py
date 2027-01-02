#!/usr/bin/env python3
"""Costco Cat ($CCAT) Phase 9A community safety tools (built Dec 19, 2026).

  1. /tx <signature or Solscan URL>  — Plain-English Solana Transaction Explainer
  2. /wrapped <public Solana wallet> — 2026 Wallet Wrapped + Shareable PNG Card

Rules enforced:
- Free public Solana RPC only (via safety_tools.rpc2 — never Helius or Birdeye).
- Plain-English top section (easy for a 13-year-old) + Technical Details below.
- Honest error & partial-RPC handling (never green / never Grade A when partial or unreadable).
- Zero banned words ("scam", "rug", "avoid", etc.) in member-facing text.
- Read-only; never asks for seed phrases, private keys, or wallet connections.
"""
import os
import re
import sys
import time
from datetime import datetime
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import safety_tools as ST

PT_TZ = ZoneInfo("America/Los_Angeles")
NFA_LINE = "Not financial advice. Verify on-chain before acting. Not affiliated with Costco Wholesale."

TOKEN_CLASSIC = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
TOKEN_2022 = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"
DEFAULT_ATA_RENT_SOL = 0.00203928
WRAPPED_SIG_CAP = 100

_TX_URL_RE = re.compile(
    r"(?:solscan\.io|solana\.fm|explorer\.solana\.com|solanabeach\.io)/(?:tx|transaction)/([1-9A-HJ-NP-Za-km-z]{64,88})(?=$|[/?#\s])",
    re.I,
)
_SIG_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{64,88}$")
SYSTEM_PROGRAM = "11111111111111111111111111111111"
_SEED_PREFIX_RE = re.compile(r"(?i)^(seed|private|secret|mnemonic|recovery)")

KNOWN_MINTS = {
    "So11111111111111111111111111111111111111112": "WSOL",
    "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v": "USDC",
    "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB": "USDT",
    "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH": "$CCAT",
    "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN": "JUP",
    "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263": "BONK",
    "EKpQGSJtjMFqKZ9KQanSqYXRcF8fBopzLHYxdM65zcjm": "WIF",
}

DEX_PROGRAMS = {
    "JUP6LkbZbjS1jKKwapdHNy74zcZ3tLUZoi5QNyVTaV4": "Jupiter",
    "JUP4Fb2cqiRUcaTHdrPC8h2gNsA2ETXiPDD33WcGuJB": "Jupiter v4",
    "675kPX9MHTjS2zt1qfr1NYHuzeLXfQM9H24wFSUt1Mp8": "Raydium AMM",
    "CPMMoo8L3F4NbTegBCKVNunggL7H1ZpdTHKxQB5qKP1C": "Raydium CPMM",
    "CAMMCzo5YL8w4VFF8KVHrK22GGUsp5VTaW7grrKgrWqK": "Raydium CLMM",
    "whirLbMiicVdio4qvUfM5KAg6Ct8VwpYzGff3uctyCc": "Orca Whirlpool",
    "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P": "Pump.fun",
    "pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA": "PumpSwap",
    "LBUZKhRxPF3XUpBCjp4YzTKgLccjZhTSDM9YuVaPwxo": "Meteora DLMM",
    "Eo7WjKq67rjJQSZxS6z3YkapzY3eMj6Xy8X5EQVn5UaB": "Meteora Pools",
}

SPL_CUSTOM_ERRORS = {
    0: "Not enough SOL for rent exemption (account needs a small minimum SOL balance).",
    1: "Insufficient funds — wallet didn't have enough SOL or tokens for this step.",
    2: "Invalid token mint address for this instruction.",
    3: "Token account mint didn't match the expected coin.",
    4: "Owner mismatch — the signer does not own that token account.",
    5: "Fixed supply — no more tokens can be minted.",
    6: "Account already in use.",
    10: "Account not initialized yet.",
    14: "Token account is frozen and cannot transfer.",
    17: "Slippage exceeded — price moved beyond your limit before the transaction landed.",
    6000: "Program rejected the trade (often slippage or bounds check failed).",
    6001: "Slippage tolerance exceeded — price moved too much before confirmation.",
    6002: "Too much SOL required / slippage limit exceeded.",
    6003: "Too little output received / slippage limit exceeded.",
    6004: "Swap amount was too small or zero.",
    6024: "Insufficient funds or output below minimum.",
    6025: "Slippage limit exceeded on swap.",
}

TOP_LEVEL_TX_ERRORS = {
    "AccountNotFound": "One of the accounts in this transaction does not exist on-chain (or has 0 SOL).",
    "InsufficientFundsForFee": "Not enough SOL in the fee payer wallet to pay the Solana network fee.",
    "InsufficientFundsForRent": "Not enough SOL left to cover Solana account rent.",
    "AccountInUse": "An account in this transaction was locked by another transaction at the same time.",
    "AlreadyProcessed": "This exact transaction was already processed on-chain.",
    "BlockhashNotFound": "The transaction expired before the network confirmed it (safe to retry).",
    "BlockhashExpired": "The transaction expired before the network confirmed it (safe to retry).",
    "MaxLoadedAccountsDataSizeExceeded": "Transaction tried to load more account data than Solana allows.",
    "ProgramAccountNotFound": "The program this transaction tried to call does not exist.",
    "InvalidAccountForFee": "The fee payer account cannot pay network fees.",
}

INSTRUCTION_ERRORS = {
    "InsufficientFunds": "Insufficient funds — not enough SOL or token balance to finish this step.",
    "AccountAlreadyInitialized": "That account is already initialized.",
    "AccountAlreadyInUse": "That account is already in use.",
    "UninitializedAccount": "One of the required accounts has not been initialized yet.",
    "MissingRequiredSignature": "A required wallet signature was missing.",
    "InvalidAccountData": "Program rejected the account data format.",
    "InvalidInstructionData": "Program rejected the instruction inputs.",
    "ComputationalBudgetExceeded": "Transaction ran out of Solana compute units before finishing.",
    "ProgramFailedToComplete": "The on-chain program hit a runtime error and stopped.",
    "PrivilegeEscalation": "Program tried to modify an account without permission.",
    "ReadonlyLamportChange": "Program tried to spend SOL from a read-only account.",
}


def _pt_now_str(ts=None):
    dt = datetime.fromtimestamp(ts, PT_TZ) if ts else datetime.now(PT_TZ)
    return dt.strftime("%b %-d, %Y · %-I:%M %p PT")


def _pt_date_str(ts):
    return datetime.fromtimestamp(ts, PT_TZ).strftime("%b %-d, %Y")


def _clean(text, fallback=""):
    s = str(text or "").strip()
    if not s:
        return fallback
    return ST.BANNED.sub("[filtered]", s)


def _short(a, n=4):
    s = str(a or "")
    return f"{s[:n]}...{s[-n:]}" if len(s) > 2 * n + 3 else s


def _mint_label(mint):
    m = str(mint or "")
    return KNOWN_MINTS.get(m, _short(m, 4))


def _is_rate_limit(err):
    s = str(err or "").lower()
    return "429" in s or "rate" in s or "too many requests" in s


SECRET_WARNING = (
    "🛑 Stop! That looks like a seed phrase or private key. NEVER paste a seed phrase or private key anywhere — "
    "not even to this bot. If you already shared it, move your funds to a new wallet right away. "
    "These tools only need PUBLIC information (a public wallet address or a transaction signature)."
)
REDACTED_SECRET = "[redacted potential secret]"

_HEX_KEY_RE = re.compile(r"(?<![0-9A-Za-z])(?:0x)?([0-9a-fA-F]{64}|[0-9a-fA-F]{128})(?![0-9A-Za-z])")
_JSON_ARRAY_RE = re.compile(r"\[\s*\d{1,3}(?:\s*,\s*\d{1,3}){31,63}\s*,?\s*\]")
_B58_64B_RE = re.compile(r"(?<![1-9A-HJ-NP-Za-km-z])[1-9A-HJ-NP-Za-km-z]{86,90}(?![1-9A-HJ-NP-Za-km-z])")
_CMD_PREFIX_RE = re.compile(r"^\s*/([A-Za-z0-9_]+)(?:@\w+)?")
_MNEMONIC_COUNTS = (12, 15, 18, 21, 24, 25)


def _b58_len(s):
    try:
        b = ST.b58decode(s)
    except Exception:
        return -1
    return len(b) if b is not None else -1


def is_valid_tx_signature(s):
    s = str(s or "")
    return bool(_SIG_RE.match(s)) and _b58_len(s) == 64


def _is_b58_64byte(tok):
    tok = str(tok or "").strip().rstrip("/.,;)")
    return bool(re.fullmatch(r"[1-9A-HJ-NP-Za-km-z]{86,90}", tok)) and _b58_len(tok) == 64


def _json_byte_arrays(text):
    out = []
    for m in _JSON_ARRAY_RE.finditer(text or ""):
        nums = [int(x) for x in re.findall(r"\d{1,3}", m.group(0))]
        if 32 <= len(nums) <= 64 and all(0 <= n <= 255 for n in nums):
            out.append(m.group(0))
    return out


def _word_tokens(text):
    return [w for w in re.split(r"[\s,;]+", text or "") if w]


def _mnemonic_like(text, min_words=12):
    """Space- OR comma-separated seed words (alphabetic words, no links)."""
    words = _word_tokens(text)
    if words and words[0].startswith("/"):
        words = words[1:]
    if len(words) < min_words:
        return False
    alpha = [w for w in words if re.fullmatch(r"[A-Za-z]{2,10}", w)]
    return len(alpha) >= min_words and len(alpha) >= 0.8 * len(words)


def looks_like_secret(text, context="generic"):
    """True if text looks like a seed phrase or private key (never echo/store it).

    context:
      "tx"      — a /tx argument: a valid 64-byte base58 tx signature is NOT a secret.
      "wrapped" — a /wrapped argument: an 86-90 char base58 string decoding to 64 bytes is a private key.
      "log"/"generic" — standalone secrets; base58 64-byte strings are only secret when tied to /wrapped or key words.
    """
    s = str(text or "")
    if not s.strip():
        return False
    if _SEED_PREFIX_RE.search(s.strip()) or re.search(r"(?i)\b(seed phrase|private key|secret key|recovery phrase|mnemonic)\b", s):
        # Only treat keyword mentions as secrets when key-like material follows
        rest = re.sub(r"(?i)\b(seed phrase|private key|secret key|recovery phrase|mnemonic|seed|private|secret|recovery)\b", " ", s)
        if _mnemonic_like(rest, 6) or _HEX_KEY_RE.search(rest) or _json_byte_arrays(rest) or any(_is_b58_64byte(t) for t in _word_tokens(rest)):
            return True
    if _json_byte_arrays(s):
        return True
    if _HEX_KEY_RE.search(s):
        return True
    m = _CMD_PREFIX_RE.match(s)
    cmd = m.group(1).lower() if m else ""
    body = s[m.end():] if m else s
    if context == "tx" or (context in ("log", "generic") and cmd == "tx"):
        if _mnemonic_like(body, 6):
            return True
        return False
    if context == "fees" or cmd == "fees":
        # Phase 9B: /fees <CA> takes a 32-byte mint; an 86-90 char base58 string decoding to 64 bytes is a private key.
        if _mnemonic_like(body, 6):
            return True
        return any(_is_b58_64byte(t) for t in _word_tokens(body))
    if context == "wrapped" or cmd == "wrapped":
        if _mnemonic_like(body, 6):
            return True
        return any(_is_b58_64byte(t) for t in _word_tokens(body))
    if context == "evm" or cmd == "evm":
        # Phase 10A: /evm takes a public 0x token address (40 hex). Private keys (64/128 hex), seed phrases
        # (spaces or commas), JSON key arrays and base58 secret keys pasted after /evm are secrets.
        try:
            from evm_safety_scanner.scanner import looks_like_secret as _evm_secret
            if _evm_secret(body[:5000]):
                return True
        except Exception:
            if _mnemonic_like(body, 6):
                return True
    # generic / log: standalone mnemonic (12+ words) — but not a /tx line
    if _mnemonic_like(s, 12) and len(_word_tokens(s)) in _MNEMONIC_COUNTS or _mnemonic_like(s, 12):
        return True
    return False


_P12_LOG_CMD_RE = re.compile(r"^\s*/(admincheck|scamcheck|sendcheck|sweeper|approvals|nftcheck|meet|repocheck|locks|hlwallet|copytrap|polycheck|airdrop|bridge)(?:@\w+)?(?=\s|$)", re.I)
_P12_LOG_KEEP = {"admincheck": 200, "scamcheck": 200, "sendcheck": 160, "sweeper": 160, "approvals": 160, "nftcheck": 160, "meet": 200, "repocheck": 200, "locks": 160, "hlwallet": 160, "copytrap": 160, "polycheck": 200, "airdrop": 200, "bridge": 160}


def _phase12_log_redact(s):
    """Phase 12A/12B log redaction for /admincheck, /scamcheck, /sendcheck, /sweeper, /approvals.

    Any pasted seed phrase / private key / keypair is logged ONLY as '/<cmd> [redacted potential secret]'.
    Long pasted text is truncated cleanly. Returns None if not a Phase 12 command line."""
    m = _P12_LOG_CMD_RE.match(s)
    if not m:
        return None
    cmd = m.group(1).lower()
    body = s[m.end():].strip()
    secret = False
    if body:
        try:
            import safety_tools
            secret = bool(
                safety_tools.phase13a_secret_pasted(cmd, body) if cmd == "nftcheck" else (
                safety_tools.phase13b_secret_pasted(cmd, body) if cmd == "meet" else (
                safety_tools.phase13c_secret_pasted(cmd, body) if cmd in ("repocheck", "locks") else (
                safety_tools.phase14a_secret_pasted(cmd, body) if cmd in ("hlwallet", "copytrap", "polycheck") else (
                safety_tools.phase15_secret_pasted(cmd, body) if cmd in ("airdrop", "bridge") else
                safety_tools.phase12_secret_pasted(cmd, body)))))
            )
        except Exception:
            secret = looks_like_secret(s, context="log") or bool(_JSON_ARRAY_RE.search(body)) or bool(_HEX_KEY_RE.search(body))
    if secret:
        return "/" + cmd + " " + REDACTED_SECRET
    keep = _P12_LOG_KEEP[cmd]
    if len(body) > keep:
        return "/" + cmd + " " + body[:keep] + "… [truncated, %d chars total]" % len(body)
    return s


_P11BC_LOG_CMD_RE = re.compile(r"^\s*/(presign|drain)(?:@\w+)?(?=\s|$)", re.I)
_P11BC_LOG_KEEP = 160   # long /presign payloads are truncated in logs


def _phase11bc_log_redact(s):
    """Phase 11B/11C: '/presign <unsigned tx>' / '/drain <public wallet>' log redaction.

    Any pasted seed phrase / private key / keypair is logged ONLY as '/presign [redacted potential secret]'
    or '/drain [redacted potential secret]'. Long payloads are truncated cleanly. Returns None if not a
    /presign or /drain line."""
    m = _P11BC_LOG_CMD_RE.match(s)
    if not m:
        return None
    cmd = m.group(1).lower()
    body = s[m.end():].strip()
    secret = False
    try:
        from phase11bc.safety import looks_like_secret as _p11_secret
        secret = bool(body) and (_p11_secret("/" + cmd + " " + body, context=cmd) or looks_like_secret(s, context="log"))
    except Exception:
        secret = bool(body) and (looks_like_secret(s, context="log") or len(body.split()) >= 6
                                 or bool(_JSON_ARRAY_RE.search(body)) or bool(_HEX_KEY_RE.search(body)))
    if secret:
        return "/" + cmd + " " + REDACTED_SECRET
    if len(body) > _P11BC_LOG_KEEP:
        return "/" + cmd + " " + body[:_P11BC_LOG_KEEP] + "… [truncated, %d chars total]" % len(body)
    return s


_P16_LOG_CMD_RE = re.compile(r"^\s*/(nonce|nonces|noncecheck)(?:@\w+)?(?=\s|$)", re.I)


def _phase16_log_redact(s):
    """Phase 16: '/nonce <public wallet>' log redaction (aliases /nonces, /noncecheck).

    Any pasted seed phrase / private key / keypair is logged ONLY as '/nonce [redacted potential secret]'.
    Returns None if not a /nonce command line."""
    m = _P16_LOG_CMD_RE.match(s)
    if not m:
        return None
    body = s[m.end():].strip()
    if body:
        secret = False
        try:
            from phase16_nonce.safety import detect_secret_paste as _p16_secret
            secret = bool(_p16_secret("/nonce " + body))
        except Exception:
            secret = looks_like_secret(s, context="log") or len(body.split()) >= 11
        if secret:
            return "/nonce " + REDACTED_SECRET
        if len(body) > 160:
            return "/nonce " + body[:160] + "… [truncated, %d chars total]" % len(body)
    return s


def redact_secrets_for_log(text):
    """Redact seed phrases / private keys before persisting a message to recent.jsonl."""
    s = str(text or "")
    if not s:
        return s
    _p11 = _phase11bc_log_redact(s)
    if _p11 is not None:
        return _p11
    _p12 = _phase12_log_redact(s)
    if _p12 is not None:
        return _p12
    _p16 = _phase16_log_redact(s)
    if _p16 is not None:
        return _p16
    if looks_like_secret(s, context="log"):
        m = _CMD_PREFIX_RE.match(s)
        return (s[:m.end()] + " " + REDACTED_SECRET) if m else REDACTED_SECRET
    # Partial redaction of embedded key material even when the whole line isn't a secret
    out = s
    for arr in _json_byte_arrays(out):
        out = out.replace(arr, REDACTED_SECRET)
    out = _HEX_KEY_RE.sub(REDACTED_SECRET, out)
    m = _CMD_PREFIX_RE.match(out)
    if not (m and m.group(1).lower() == "tx"):
        def _b58_sub(mm):
            return REDACTED_SECRET if _b58_len(mm.group(0)) == 64 else mm.group(0)
        # Only redact bare 64-byte base58 when the line mentions wrapped/key/wallet-secret context
        if (m and m.group(1).lower() in ("wrapped", "fees")) or re.search(r"(?i)key|secret|seed|private", out):
            out = _B58_64B_RE.sub(_b58_sub, out)
    return out


def _account_keys_list(tx):
    msg = (tx.get("transaction") or {}).get("message") or {}
    keys = msg.get("accountKeys") or []
    out = []
    for k in keys:
        if isinstance(k, dict):
            out.append(k.get("pubkey") or "")
        elif isinstance(k, str):
            out.append(k)
    loaded = (tx.get("meta") or {}).get("loadedAddresses") or {}
    for k in (loaded.get("writable") or []) + (loaded.get("readonly") or []):
        if isinstance(k, str):
            out.append(k)
    return out


def _signer_keys_list(tx):
    msg = (tx.get("transaction") or {}).get("message") or {}
    keys = msg.get("accountKeys") or []
    signers = []
    for k in keys:
        if isinstance(k, dict) and k.get("signer"):
            pk = k.get("pubkey") or ""
            if pk:
                signers.append(pk)
    if not signers:
        akeys = _account_keys_list(tx)
        if akeys:
            signers.append(akeys[0])
    return signers


# ==============================================================================
# 1. /tx <signature or Solscan URL> — Plain-English Solana Transaction Explainer
# ==============================================================================

def extract_tx_signature(raw):
    """Extract a Solana transaction signature from a raw sig or Solscan/SolanaFM/Explorer URL."""
    s = (raw or "").strip()
    if not s:
        return None
    m = _TX_URL_RE.search(s)
    if m:
        cand = m.group(1)
        return cand if _b58_len(cand) == 64 else None
    tok = s.split()[0].strip().rstrip("/.,;)")
    if _SIG_RE.match(tok) and _b58_len(tok) == 64:
        return tok
    return None


def decode_tx_error(meta_err, logs=None):
    """Decode Solana meta.err + logMessages into (plain_english_reason, tech_code)."""
    if meta_err is None:
        return None, None

    log_blob = " ".join(str(x) for x in (logs or []))
    log_low = log_blob.lower()

    if isinstance(meta_err, str):
        reason = TOP_LEVEL_TX_ERRORS.get(meta_err, f"Transaction failed with Solana error: {meta_err}.")
        return _clean(reason), _clean(meta_err)

    if isinstance(meta_err, dict):
        if "InstructionError" in meta_err:
            ie = meta_err["InstructionError"]
            idx = ie[0] if isinstance(ie, list) and len(ie) >= 1 else "?"
            detail = ie[1] if isinstance(ie, list) and len(ie) >= 2 else ie
            if isinstance(detail, str):
                reason = INSTRUCTION_ERRORS.get(detail, f"Step #{idx} failed with error: {detail}.")
                return _clean(reason), _clean(f"InstructionError[{idx}]: {detail}")
            if isinstance(detail, dict) and "Custom" in detail:
                code = detail["Custom"]
                tech = f"InstructionError[{idx}]: Custom({code})"
                if "slippage" in log_low or "toomuchsolrequired" in log_low or "toolittlesolreceived" in log_low or "exceededslippage" in log_low:
                    return "Slippage exceeded — the token price moved past your limit before the trade landed.", tech
                if "insufficient lamports" in log_low or "insufficient funds" in log_low:
                    return "Insufficient funds — the wallet didn't have enough SOL or tokens to finish this step.", tech
                if "already in use" in log_low:
                    return "Account already in use — a duplicate account collided.", tech
                if "frozen" in log_low:
                    return "Token account is frozen and cannot be moved.", tech
                if isinstance(code, int) and code in SPL_CUSTOM_ERRORS:
                    return _clean(SPL_CUSTOM_ERRORS[code]), tech
                return f"On-chain program stopped with custom error code {code} (often slippage, pool state change, or a program rule).", tech
            return f"Step #{idx} failed on-chain ({_clean(str(detail))}).", _clean(f"InstructionError[{idx}]: {detail}")

        first_k = next(iter(meta_err.keys()), "UnknownError")
        if first_k in TOP_LEVEL_TX_ERRORS:
            return _clean(TOP_LEVEL_TX_ERRORS[first_k]), _clean(str(meta_err))

    if "slippage" in log_low:
        return "Slippage exceeded — price moved past your limit before confirmation.", _clean(str(meta_err))
    if "insufficient lamports" in log_low or "insufficient funds" in log_low:
        return "Insufficient funds — not enough SOL or token balance for this transaction.", _clean(str(meta_err))
    return f"Transaction failed on-chain ({_clean(str(meta_err))}).", _clean(str(meta_err))


def _tx_info_uncached(sig):
    tx, err = ST.rpc2(
        "getTransaction",
        [sig, {"encoding": "jsonParsed", "maxSupportedTransactionVersion": 0}],
        timeout=10,
        deadline=time.time() + 12,
        tries=2,
    )
    malformed = isinstance(tx, dict) and not (isinstance(tx.get("meta"), dict) and isinstance(tx.get("transaction"), dict))
    if not isinstance(tx, dict) or malformed:
        rl = _is_rate_limit(err)
        if rl:
            msg = f"Solana public RPC is rate-limiting requests right now (429). Couldn't read transaction {_short(sig, 6)} — try again in a minute."
            status = "rate_limited"
        elif malformed:
            msg = f"Solana public RPC returned an incomplete/unreadable record for transaction {_short(sig, 6)} — can't verify it right now. Try again in a minute."
            status = "malformed"
        elif err:
            msg = f"Couldn't load transaction {_short(sig, 6)} from Solana public RPC right now ({_clean(err)})."
            status = "rpc_error"
        else:
            msg = f"Transaction {_short(sig, 6)} was not found on Solana mainnet RPC (check the signature, or it may be too old / still pending)."
            status = "not_found"
        return {
            "ok": False,
            "sig": sig,
            "status": status,
            "rate_limited": rl,
            "error": msg,
            "checked_at": _pt_now_str(),
        }

    meta = tx.get("meta") or {}
    meta_err = meta.get("err")
    logs = meta.get("logMessages") or []
    succeeded = meta_err is None
    err_plain, err_tech = decode_tx_error(meta_err, logs) if not succeeded else (None, None)

    fee_lamports = int(meta.get("fee") or 0)
    fee_sol = fee_lamports / 1e9
    slot = tx.get("slot")
    block_time = tx.get("blockTime")

    akeys = _account_keys_list(tx)
    signers = _signer_keys_list(tx)
    fee_payer = signers[0] if signers else (akeys[0] if akeys else "")

    pre_sol = meta.get("preBalances") or []
    post_sol = meta.get("postBalances") or []
    sol_moves = []
    sol_by_wallet = {}
    for i in range(min(len(akeys), len(pre_sol), len(post_sol))):
        w = akeys[i]
        diff = (post_sol[i] - pre_sol[i]) / 1e9
        if w == fee_payer and abs(diff + fee_sol) < 1e-6:
            continue
        if abs(diff) >= 0.0001:
            sol_moves.append((w, round(diff, 6)))
            sol_by_wallet[w] = round(diff, 6)
    sol_moves.sort(key=lambda x: abs(x[1]), reverse=True)

    def _tb_map(arr):
        m = {}
        for x in arr or []:
            k = (x.get("owner") or "", x.get("mint") or "")
            v = _parse_ui_amount(x.get("uiTokenAmount") or {})
            m[k] = m.get(k, 0.0) + v
        return m

    pre_tb = _tb_map(meta.get("preTokenBalances"))
    post_tb = _tb_map(meta.get("postTokenBalances"))
    tok_moves = []
    for k in set(pre_tb) | set(post_tb):
        diff = post_tb.get(k, 0.0) - pre_tb.get(k, 0.0)
        if abs(diff) > 1e-9:
            tok_moves.append({"owner": k[0], "mint": k[1], "delta": diff})
    tok_moves.sort(key=lambda x: abs(x["delta"]), reverse=True)

    swap_summary = None
    candidate_wallets = signers + [m["owner"] for m in tok_moves if m["owner"] and m["owner"] not in signers]
    for w in candidate_wallets:
        if not w:
            continue
        sent_parts = []
        recv_parts = []
        w_sol = sol_by_wallet.get(w, 0.0)
        if w == fee_payer and w_sol < 0:
            net_sol = round(w_sol + fee_sol, 6)
        else:
            net_sol = w_sol
        if net_sol <= -0.0005:
            sent_parts.append(f"{abs(net_sol):.4g} SOL")
        elif net_sol >= 0.0005:
            recv_parts.append(f"{net_sol:.4g} SOL")
        for m in tok_moves:
            if m["owner"] != w:
                continue
            lbl = _mint_label(m["mint"])
            if m["delta"] < 0:
                sent_parts.append(f"{abs(m['delta']):.4g} {lbl}")
            elif m["delta"] > 0:
                recv_parts.append(f"{m['delta']:.4g} {lbl}")
        if sent_parts and recv_parts:
            swap_summary = f"{' + '.join(sent_parts[:2])} → {' + '.join(recv_parts[:2])}"
            break

    ixs = ((tx.get("transaction") or {}).get("message") or {}).get("instructions") or []
    inner = []
    for grp in (meta.get("innerInstructions") or []):
        inner.extend(grp.get("instructions") or [])

    approvals = []
    auth_changes = []
    revokes = 0
    closures = 0
    unparsed_other = []
    rent_reclaimed_sol = 0.0
    dex_names = sorted({DEX_PROGRAMS[k] for k in akeys if k in DEX_PROGRAMS})

    for ix in ixs + inner:
        if not isinstance(ix, dict):
            continue
        parsed = ix.get("parsed")
        if not isinstance(parsed, dict):
            kind, detail = _decode_unparsed_ix(ix, akeys)
            if kind == "auth":
                auth_changes.append({"authority_type": detail, "new_authority": "see explorer"})
            elif kind == "other":
                unparsed_other.append(detail)
            continue
        itype = str(parsed.get("type") or "").lower()
        pinfo_early = parsed.get("info") if isinstance(parsed.get("info"), dict) else {}
        if itype in ("assign", "assignwithseed"):
            auth_changes.append({
                "authority_type": f"account owner reassigned (SystemProgram.{parsed.get('type')})",
                "new_authority": str(pinfo_early.get("owner") or pinfo_early.get("newOwner") or "new program"),
            })
            continue
        if itype == "initializepermanentdelegate":
            auth_changes.append({
                "authority_type": "permanent delegate set (Token-2022 InitializePermanentDelegate)",
                "new_authority": str(pinfo_early.get("delegate") or "unknown"),
            })
            continue
        pinfo = parsed.get("info") if isinstance(parsed.get("info"), dict) else {}
        if itype in ("approve", "approvechecked"):
            amt = None
            if isinstance(pinfo.get("tokenAmount"), dict):
                amt = pinfo["tokenAmount"].get("uiAmountString") or pinfo["tokenAmount"].get("uiAmount")
            elif pinfo.get("amount") is not None:
                amt = pinfo.get("amount")
            approvals.append({
                "delegate": str(pinfo.get("delegate") or "unknown"),
                "source": str(pinfo.get("source") or ""),
                "mint": str(pinfo.get("mint") or ""),
                "amount": str(amt) if amt is not None else None,
            })
        elif itype == "setauthority":
            auth_changes.append({
                "authority_type": str(pinfo.get("authorityType") or "authority"),
                "new_authority": str(pinfo.get("newAuthority") or "none/revoked"),
            })
        elif itype == "revoke":
            revokes += 1
        elif itype == "closeaccount":
            closures += 1

    if closures > 0:
        pos_signer_sol = sum(d for w, d in sol_moves if w in signers and d > 0)
        # M4: swap proceeds (e.g. WSOL unwrap closeAccount) are not reclaimed rent.
        if swap_summary or pos_signer_sol > closures * 0.01 or pos_signer_sol <= 0:
            rent_reclaimed_sol = round(closures * DEFAULT_ATA_RENT_SOL, 6)
        else:
            rent_reclaimed_sol = round(pos_signer_sol, 6)

    warnings = []
    if approvals:
        dels = ", ".join(_short(a["delegate"], 4) for a in approvals[:2])
        warnings.append(
            f"This transaction granted token spending approval (delegate) to {len(approvals)} address(es) ({dels}). "
            "A delegate can move approved tokens later — double-check you meant to allow that, and revoke if unsure."
        )
    if auth_changes:
        types = ", ".join(a["authority_type"] for a in auth_changes[:2])
        warnings.append(
            f"This transaction changed account/token authority ({types}). Only trusted apps should change authority."
        )

    if not succeeded:
        verdict = "FAILED TRANSACTION"
        badge = "🔴"
        plain = (
            f"This transaction FAILED on-chain — no tokens or SOL were transferred, "
            f"though the network fee ({fee_sol:.6f} SOL) was still paid. "
            f"Why: {err_plain}"
        )
    elif warnings:
        verdict = "APPROVAL / AUTHORITY WARNING"
        badge = "🔴"
        plain = " ".join(warnings)
    elif unparsed_other:
        verdict = "UNPARSED INSTRUCTION"
        badge = "🟡"
        plain = (
            f"This transaction succeeded, but {len(unparsed_other)} token/system instruction(s) could not be fully decoded "
            f"({'; '.join(sorted(set(unparsed_other))[:2])}). Check it on an explorer before trusting what it did "
            f"(network fee: {fee_sol:.6f} SOL)."
        )
    elif swap_summary:
        verdict = "TOKEN SWAP"
        badge = "🟢"
        via = f" via {', '.join(dex_names[:2])}" if dex_names else ""
        plain = f"Confirmed swap{via}: {swap_summary} (network fee: {fee_sol:.6f} SOL)."
    elif tok_moves:
        verdict = "TOKEN TRANSFER"
        badge = "🟢"
        plain = f"Confirmed token transfer across {len(tok_moves)} token balance change(s) (network fee: {fee_sol:.6f} SOL)."
    elif closures:
        verdict = "ACCOUNT CLOSURE"
        badge = "🟢"
        plain = f"Closed {closures} empty account(s) and reclaimed ~{rent_reclaimed_sol:.5f} SOL in rent (fee: {fee_sol:.6f} SOL)."
    elif sol_moves:
        verdict = "SOL TRANSFER"
        badge = "🟢"
        top_w, top_d = sol_moves[0]
        plain = f"Confirmed SOL transfer (largest move: {top_d:+.4f} SOL on {_short(top_w, 4)}; fee: {fee_sol:.6f} SOL)."
    elif revokes:
        verdict = "APPROVAL REVOKED"
        badge = "🟢"
        plain = f"Revoked {revokes} token spending approval(s) — good wallet hygiene (fee: {fee_sol:.6f} SOL)."
    else:
        verdict = "ON-CHAIN ACTION"
        badge = "🟢"
        plain = f"Transaction succeeded on-chain with no major SOL or token balance changes (fee: {fee_sol:.6f} SOL)."

    return {
        "ok": True,
        "sig": sig,
        "status": "succeeded" if succeeded else "failed",
        "succeeded": succeeded,
        "verdict": verdict,
        "badge": badge,
        "plain_summary": _clean(plain),
        "err_plain": err_plain,
        "err_tech": err_tech,
        "fee_sol": fee_sol,
        "fee_payer": fee_payer,
        "signers": signers,
        "slot": slot,
        "block_time": block_time,
        "block_time_str": _pt_now_str(block_time) if block_time else "unknown",
        "sol_moves": sol_moves[:6],
        "tok_moves": tok_moves[:6],
        "swap_summary": swap_summary,
        "dex_names": dex_names,
        "approvals": approvals,
        "auth_changes": auth_changes,
        "revokes": revokes,
        "closures": closures,
        "unparsed_other": unparsed_other,
        "rent_reclaimed_sol": rent_reclaimed_sol,
        "warnings": warnings,
        "checked_at": _pt_now_str(),
    }


def tx_info(sig):
    return ST.cached(f"p9a_tx:{sig}", lambda: _tx_info_uncached(sig))


def format_tx_report(info):
    if not info or not info.get("ok"):
        err_msg = _clean((info or {}).get("error") or "Couldn't load that transaction right now.")
        return (
            "🟡 Solana Transaction Explainer — Unverified / Unavailable\n\n"
            f"{err_msg}\n\n"
            f"Checked: {(info or {}).get('checked_at') or _pt_now_str()}\n"
            + NFA_LINE
        )

    lines = [
        f"🔎 Solana Transaction Explainer — {info['badge']} {info['verdict']}",
        "",
        "Plain English (quick read):",
        f"• {info['plain_summary']}",
    ]

    if info.get("swap_summary") and info["succeeded"] and not info.get("warnings"):
        lines.append(f"• Swap Summary: {info['swap_summary']}")
    elif info.get("swap_summary") and info["succeeded"]:
        lines.append(f"• Swap Also Detected: {info['swap_summary']}")

    _failed_note = "" if info["succeeded"] else " — attempted (failed on-chain — not granted)"
    if info.get("approvals"):
        if info["succeeded"]:
            lines.append(f"• ⚠️ Hidden Approval / Delegate Alert: {len(info['approvals'])} delegate approval(s) granted!")
        else:
            lines.append(f"• ⚠️ Approval / Delegate Attempt: {len(info['approvals'])} delegate approval(s){_failed_note}")
        for a in info["approvals"][:3]:
            amt_s = f" (amount: {a['amount']})" if a.get("amount") else ""
            lines.append(f"  ↳ Delegate {_short(a['delegate'], 5)}{amt_s}")

    if info.get("auth_changes"):
        if info["succeeded"]:
            lines.append(f"• ⚠️ Authority Change Alert: {len(info['auth_changes'])} authority change(s)!")
        else:
            lines.append(f"• ⚠️ Authority Change Attempt: {len(info['auth_changes'])} authority change(s){_failed_note}")
        for a in info["auth_changes"][:3]:
            lines.append(f"  ↳ {a['authority_type']} → {_short(a['new_authority'], 5)}")

    if info.get("closures"):
        lines.append(f"• Accounts Closed: {info['closures']} (reclaimed ~{info['rent_reclaimed_sol']:.5f} SOL rent)")

    if info.get("revokes"):
        lines.append(f"• Approvals Revoked: {info['revokes']}")

    lines.append("")
    lines.append("Technical Details:")
    lines.append(f"• Signature: {_short(info['sig'], 8)}")
    lines.append(f"• Status: {'Succeeded ✅' if info['succeeded'] else 'Failed ❌'}")
    if info.get("err_tech"):
        lines.append(f"• Error Code: {info['err_tech']}")
    if info.get("fee_payer"):
        lines.append(f"• Signer / Fee Payer: {_short(info['fee_payer'], 5)} ({len(info.get('signers') or [])} signer(s))")
    lines.append(f"• Time: {info['block_time_str']} (slot {info.get('slot') or '?'})")
    lines.append(f"• Network Fee: {info['fee_sol']:.6f} SOL")
    if info.get("dex_names"):
        lines.append(f"• Programs / DEXs: {', '.join(info['dex_names'])}")
    if info.get("sol_moves"):
        mv_s = ", ".join(f"{_short(w, 4)} ({d:+.4f} SOL)" for w, d in info["sol_moves"][:4])
        lines.append(f"• Net SOL Moves: {mv_s}")
    if info.get("tok_moves"):
        tm_s = ", ".join(f"{_mint_label(m['mint'])} ({m['delta']:+.4g})" for m in info["tok_moves"][:4])
        lines.append(f"• Token Moves: {tm_s}")
    lines.append(f"• Explorer: https://solscan.io/tx/{info['sig']}")
    lines.append(f"• Checked: {info['checked_at']}")
    lines.append("")
    lines.append(NFA_LINE)
    return _clean("\n".join(lines))[:4000]


def tx_reply(raw):
    if looks_like_secret(raw, context="tx"):
        return SECRET_WARNING
    sig = extract_tx_signature(raw)
    if not sig:
        return (
            "🔎 Plain-English Solana Transaction Explainer\n\n"
            "Paste any Solana transaction signature or Solscan / SolanaFM / Explorer link to see what actually moved, "
            "whether any hidden token approvals were granted, or why a transaction failed.\n"
            "Usage: /tx <signature or Solscan URL>\n\n"
            + NFA_LINE
        )
    return format_tx_report(tx_info(sig))


# ==============================================================================
# 2. /wrapped <public Solana wallet> — 2026 Wallet Wrapped + Shareable PNG Card
# ==============================================================================

def _parse_ui_amount(ta):
    """Token amount as float: prefer uiAmountString, then uiAmount, then raw amount / 10**decimals.
    Solana RPC may return uiAmount: null (deprecated), which must NOT be read as 0."""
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
            return int(ta.get("amount")) / (10 ** int(ta.get("decimals") or 0))
        except (TypeError, ValueError):
            pass
    return 0.0


def _decode_unparsed_ix(ix, akeys):
    """Decode an instruction that has no jsonParsed dict.
    Returns (kind, detail) where kind is 'auth' (takeover/approval), 'other', or None (not a watched program)."""
    pid = ix.get("programId")
    if not pid and isinstance(ix.get("programIdIndex"), int) and 0 <= ix["programIdIndex"] < len(akeys):
        pid = akeys[ix["programIdIndex"]]
    if pid not in (TOKEN_CLASSIC, TOKEN_2022, SYSTEM_PROGRAM):
        return None, None
    data = ix.get("data")
    raw = ST.b58decode(data) if isinstance(data, str) and data else None
    if not raw:
        return "other", f"{_short(pid, 4)} unreadable instruction data"
    if pid == SYSTEM_PROGRAM:
        if len(raw) < 4:
            return "other", "System Program instruction"
        disc = int.from_bytes(raw[:4], "little")
        if disc == 1:
            return "auth", "account owner reassigned (SystemProgram.assign)"
        if disc == 10:
            return "auth", "account owner reassigned (SystemProgram.assignWithSeed)"
        return "other", f"System Program instruction #{disc}"
    disc = raw[0]
    label = "Token-2022" if pid == TOKEN_2022 else "SPL Token"
    if disc == 4:
        return "auth", f"token spending approval ({label} Approve)"
    if disc == 13:
        return "auth", f"token spending approval ({label} ApproveChecked)"
    if disc == 6:
        return "auth", f"authority change ({label} SetAuthority)"
    if pid == TOKEN_2022 and disc == 35:
        return "auth", "permanent delegate set (Token-2022 InitializePermanentDelegate)"
    return "other", f"{label} instruction #{disc}"


def _is_dust_account(ui_amount, decimals):
    """Heuristic for spam/dust token balances (tiny fractional dust)."""
    if ui_amount is None or ui_amount <= 0:
        return False
    if decimals >= 6 and ui_amount <= 0.0001:
        return True
    return False


def _wrapped_info_uncached(wallet):
    deadline = time.time() + 22
    errors = []

    acc_res, acc_err = ST.rpc2("getAccountInfo", [wallet, {"encoding": "jsonParsed"}], timeout=8, deadline=deadline, tries=2)
    acc_ok = isinstance(acc_res, dict) and "value" in acc_res
    if acc_ok:
        v = acc_res.get("value")
        if isinstance(v, dict):
            owner_prog = v.get("owner") or ""
            data = v.get("data")
            ptype = ((data.get("parsed") or {}).get("type") if isinstance(data, dict) else None)
            if owner_prog in (TOKEN_CLASSIC, TOKEN_2022) and ptype == "mint":
                return {
                    "ok": False,
                    "wallet": wallet,
                    "reject_kind": "mint",
                    "error": f"{_short(wallet, 5)} is a token contract address (mint), not a personal wallet. Use /scan {wallet} to check a coin, or pass your PUBLIC wallet address to /wrapped.",
                    "checked_at": _pt_now_str(),
                }
            if owner_prog in (TOKEN_CLASSIC, TOKEN_2022) and ptype == "account":
                return {
                    "ok": False,
                    "wallet": wallet,
                    "reject_kind": "token_account",
                    "error": f"{_short(wallet, 5)} is a single token account, not a main wallet address. Copy your PUBLIC wallet address from Receive in Phantom or Solflare.",
                    "checked_at": _pt_now_str(),
                }
            if v.get("executable"):
                return {
                    "ok": False,
                    "wallet": wallet,
                    "reject_kind": "program",
                    "error": f"{_short(wallet, 5)} is a Solana program account, not a personal wallet.",
                    "checked_at": _pt_now_str(),
                }
            # M2: accounts owned by any non-System program (PDAs, pools, vaults) are not regular wallets
            if owner_prog and owner_prog != SYSTEM_PROGRAM:
                return {
                    "ok": False,
                    "wallet": wallet,
                    "reject_kind": "program_owned",
                    "error": f"{_short(wallet, 5)} is owned by a Solana program ({_short(owner_prog, 4)}), so it looks like a program / pool / PDA account rather than a regular wallet. /wrapped needs a PUBLIC wallet address (the one from Receive in Phantom or Solflare).",
                    "checked_at": _pt_now_str(),
                }

    bal_res, bal_err = ST.rpc2("getBalance", [wallet], timeout=8, deadline=deadline, tries=2)
    spl_res, spl_err = ST.rpc2(
        "getTokenAccountsByOwner",
        [wallet, {"programId": TOKEN_CLASSIC}, {"encoding": "jsonParsed"}],
        timeout=9,
        deadline=deadline,
        tries=2,
    )
    t22_res, t22_err = ST.rpc2(
        "getTokenAccountsByOwner",
        [wallet, {"programId": TOKEN_2022}, {"encoding": "jsonParsed"}],
        timeout=9,
        deadline=deadline,
        tries=2,
    )
    sigs_res, sigs_err = ST.rpc2(
        "getSignaturesForAddress",
        [wallet, {"limit": WRAPPED_SIG_CAP}],
        timeout=9,
        deadline=deadline,
        tries=2,
    )

    balance_ok = isinstance(bal_res, dict) and bal_res.get("value") is not None
    spl_ok = isinstance(spl_res, dict) and isinstance(spl_res.get("value"), list)
    t22_ok = isinstance(t22_res, dict) and isinstance(t22_res.get("value"), list)
    sigs_ok = isinstance(sigs_res, list)

    for label, ok_flag, err_txt in (
        ("account type", acc_ok, acc_err),
        ("SOL balance", balance_ok, bal_err),
        ("SPL tokens", spl_ok, spl_err),
        ("Token-2022", t22_ok, t22_err),
        ("recent activity", sigs_ok, sigs_err),
    ):
        if not ok_flag:
            errors.append(f"{label}: {err_txt or 'unavailable'}")

    if not (balance_ok or spl_ok or t22_ok or sigs_ok):
        rl = any(_is_rate_limit(e) for e in errors)
        return {
            "ok": False,
            "wallet": wallet,
            "rate_limited": rl,
            "error": (
                "Solana public RPC is rate-limiting requests right now (429). Try /wrapped again in a minute."
                if rl else
                "Couldn't reach Solana public RPC for that wallet right now. Try again in a minute."
            ),
            "checked_at": _pt_now_str(),
        }

    partial_rpc = not (acc_ok and balance_ok and spl_ok and t22_ok and sigs_ok)
    rate_limited = any(_is_rate_limit(e) for e in errors)

    sol_balance = round(float(bal_res["value"]) / 1e9, 4) if balance_ok else None

    all_accounts = []
    if spl_ok:
        all_accounts.extend(spl_res.get("value") or [])
    if t22_ok:
        all_accounts.extend(t22_res.get("value") or [])

    active_tokens = 0
    empty_accounts = 0
    locked_rent_lamports = 0
    delegates = []
    spam_dust_count = 0

    for item in all_accounts:
        acc = (item or {}).get("account") or {}
        lamports = int(acc.get("lamports") or 0)
        parsed = ((acc.get("data") or {}).get("parsed") or {}).get("info") or {}
        ta = parsed.get("tokenAmount") or {}
        ui_amt = _parse_ui_amount(ta)
        try:
            decimals = int(ta.get("decimals") or 0)
        except (TypeError, ValueError):
            decimals = 0
        mint = str(parsed.get("mint") or "")
        delegate = str(parsed.get("delegate") or "").strip()

        if ui_amt > 0:
            active_tokens += 1
            if _is_dust_account(ui_amt, decimals):
                spam_dust_count += 1
        else:
            empty_accounts += 1
            locked_rent_lamports += lamports if lamports > 0 else int(DEFAULT_ATA_RENT_SOL * 1e9)

        if delegate:
            del_amt = ((parsed.get("delegatedAmount") or {}).get("uiAmountString") or
                       (parsed.get("delegatedAmount") or {}).get("uiAmount") or "active")
            delegates.append({
                "mint": mint,
                "delegate": delegate,
                "amount": str(del_amt),
            })

    locked_rent_sol = round(locked_rent_lamports / 1e9, 5)

    tx_count = len(sigs_res) if sigs_ok else None
    tx_capped = bool(sigs_ok and len(sigs_res) >= WRAPPED_SIG_CAP)
    failed_tx_count = 0
    tx_2026_count = 0
    times = []
    if sigs_ok:
        for s in sigs_res:
            if not isinstance(s, dict):
                continue
            if s.get("err") is not None:
                failed_tx_count += 1
            bt = s.get("blockTime")
            if isinstance(bt, (int, float)) and bt > 0:
                times.append(int(bt))
                if datetime.fromtimestamp(int(bt), PT_TZ).year == 2026:
                    tx_2026_count += 1

    if not sigs_ok:
        date_span_label = "Activity unavailable (RPC rate-limited)"
    elif tx_count == 0:
        date_span_label = "0 transactions found"
    elif times:
        d_old = _pt_date_str(min(times))
        d_new = _pt_date_str(max(times))
        cap_note = f"last {tx_count} txs" if tx_capped else f"{tx_count} tx(s)"
        date_span_label = f"{d_old} – {d_new} ({cap_note})" if d_old != d_new else f"{d_new} ({cap_note})"
    else:
        date_span_label = f"Based on last {tx_count} tx(s)"

    # 2026 Safety Grade — NEVER Grade A / green when partial_rpc is True!
    n_del = len(delegates)
    if partial_rpc:
        if n_del > 0:
            grade = "Needs Cleanup"
            grade_label = "Needs Cleanup (Partial RPC)"
            grade_badge = "🔴"
            grade_tone = "red"
            grade_reason = f"Found {n_del} active token approval(s), and some RPC checks were rate-limited."
            persona = "Approval Alert"
        elif empty_accounts >= 15 or spam_dust_count >= 15:
            grade = "C"
            grade_label = "Grade C · Cluttered (Partial RPC)"
            grade_badge = "🟡"
            grade_tone = "amber"
            grade_reason = "Lots of empty accounts or dust found, and not every RPC check completed."
            persona = "Dust Collector"
        else:
            grade = "Partial"
            grade_label = "Partial Check (RPC Busy)"
            grade_badge = "🟡"
            grade_tone = "amber"
            grade_reason = "Some Solana public RPC checks were rate-limited, so we cannot award Grade A."
            persona = "Partial Snapshot"
    else:
        if n_del >= 2 or (n_del >= 1 and (empty_accounts >= 15 or spam_dust_count >= 15)):
            grade = "Needs Cleanup"
            grade_label = "Needs Cleanup"
            grade_badge = "🔴"
            grade_tone = "red"
            grade_reason = f"{n_del} active token approval(s) found — review & revoke any you don't recognize."
            persona = "Approval Alert"
        elif n_del == 1 or empty_accounts >= 15 or spam_dust_count >= 15:
            grade = "C"
            grade_label = "Grade C · Time to Tidy"
            grade_badge = "🟡"
            grade_tone = "amber"
            if n_del == 1:
                grade_reason = "1 active token approval found — double-check and revoke if no longer needed."
            else:
                grade_reason = f"{empty_accounts} empty accounts & {spam_dust_count} dust token(s) cluttering the wallet."
            persona = "Dust Collector"
        elif empty_accounts >= 5 or spam_dust_count >= 5 or (tx_count and failed_tx_count / max(tx_count, 1) >= 0.35):
            grade = "B"
            grade_label = "Grade B · Solid Hygiene"
            grade_badge = "🟡"
            grade_tone = "cyan"
            grade_reason = "No active approvals, just a few empty token accounts or failed swaps to tidy up."
            persona = "Active Explorer" if (tx_count or 0) >= 40 else "Steady Cruiser"
        else:
            grade = "A"
            grade_label = "Grade A · Clean Wallet"
            grade_badge = "🟢"
            grade_tone = "green"
            grade_reason = "Zero active approvals, minimal empty accounts, and clean token hygiene."
            persona = "Vault Keeper" if (sol_balance or 0) >= 5 else "Clean Cruiser"

    return {
        "ok": True,
        "wallet": wallet,
        "wallet_short": _short(wallet, 6),
        "year": 2026,
        "sol_balance": sol_balance,
        "balance_ok": balance_ok,
        "spl_ok": spl_ok,
        "t22_ok": t22_ok,
        "sigs_ok": sigs_ok,
        "partial_rpc": partial_rpc,
        "rate_limited": rate_limited,
        "rpc_errors": errors,
        "active_tokens": active_tokens if (spl_ok or t22_ok) else None,
        "empty_accounts": empty_accounts if (spl_ok or t22_ok) else None,
        "locked_rent_sol": locked_rent_sol if (spl_ok or t22_ok) else None,
        "delegates": delegates,
        "delegate_count": n_del if (spl_ok or t22_ok) else None,
        "spam_dust_count": spam_dust_count if (spl_ok or t22_ok) else None,
        "tx_count": tx_count,
        "tx_2026_count": tx_2026_count if sigs_ok else None,
        "acc_ok": acc_ok,
        "tx_capped": tx_capped,
        "failed_tx_count": failed_tx_count if sigs_ok else None,
        "date_span_label": date_span_label,
        "grade": grade,
        "grade_label": grade_label,
        "grade_badge": grade_badge,
        "grade_tone": grade_tone,
        "grade_reason": _clean(grade_reason),
        "persona": persona,
        "checked_at": _pt_now_str(),
    }


def wrapped_info(wallet):
    key = f"p9a_wrapped:{wallet}"
    with ST._lock:
        e = ST._cache_load().get(key)
        if e and ST.now() - e.get("at", 0) < ST.CACHE_TTL:
            return e["v"]
    v = _wrapped_info_uncached(wallet)
    if isinstance(v, dict) and v.get("ok") and not v.get("partial_rpc"):
        ST.cached(key, lambda: v)
    return v


def format_wrapped_report(info):
    if not info or not info.get("ok"):
        err_msg = _clean((info or {}).get("error") or "Couldn't build your 2026 Wallet Wrapped right now.")
        return (
            "🟡 2026 Wallet Wrapped — Unavailable\n\n"
            f"{err_msg}\n\n"
            f"Checked: {(info or {}).get('checked_at') or _pt_now_str()}\n"
            + NFA_LINE
        )

    sol_s = f"{info['sol_balance']:.4f} SOL" if info["sol_balance"] is not None else "unavailable (RPC busy)"
    tok_s = str(info["active_tokens"]) if info["active_tokens"] is not None else "unavailable"
    emp_s = (
        f"{info['empty_accounts']} (~{info['locked_rent_sol']:.4f} SOL locked in rent)"
        if info["empty_accounts"] is not None else "unavailable"
    )
    del_s = (
        f"{info['delegate_count']} active approval(s) ⚠️"
        if (info["delegate_count"] or 0) > 0
        else ("0 active approvals ✅" if info["delegate_count"] == 0 else "unavailable")
    )
    dust_s = str(info["spam_dust_count"]) if info["spam_dust_count"] is not None else "unavailable"

    if info["tx_count"] is None:
        act_s = "unavailable (RPC rate-limited)"
    elif info["tx_capped"]:
        act_s = f"Based on last {info['tx_count']} transactions ({info['date_span_label']})"
    else:
        act_s = f"{info['tx_count']} recent transaction(s) ({info['date_span_label']})"
    if info["tx_count"] is not None and info.get("tx_2026_count") is not None:
        act_s += f" · 2026 txs (in last {info['tx_count']} checked): {info['tx_2026_count']}"

    lines = [
        f"🎁 Costco Cat 2026 Wallet Wrapped · {info['wallet_short']}",
        f"{info['grade_badge']} 2026 Safety Grade: {info['grade_label']} · {info['persona']}",
        "",
        "Plain English (quick read):",
        f"• {info['grade_reason']}",
        f"• SOL Balance: {sol_s}",
        f"• Active Tokens: {tok_s} · Dust / Tiny Balances: {dust_s}",
        f"• Empty Token Accounts: {emp_s}",
        f"• Active Token Approvals (Delegates): {del_s}",
        f"• Activity Checked: {act_s}",
    ]

    if info["partial_rpc"]:
        lines.append("• ⚠️ Partial RPC Notice: Solana public RPC rate-limited one or more checks, so this snapshot is partial.")

    if (info["empty_accounts"] or 0) > 0:
        lines.append(
            "• Safety Tip: Never connect your wallet to a random \"free SOL reclaim\" website. "
            "Only close empty accounts inside your own wallet app (Phantom/Solflare) or an open-source tool you trust."
        )

    lines.append("")
    lines.append("Technical Details:")
    lines.append(f"• Wallet: {info['wallet']}")
    lines.append(
        f"• RPC Checks: balance={'ok' if info['balance_ok'] else 'miss'}, "
        f"SPL={'ok' if info['spl_ok'] else 'miss'}, "
        f"Token-2022={'ok' if info['t22_ok'] else 'miss'}, "
        f"history={'ok' if info['sigs_ok'] else 'miss'}"
    )
    if info["sigs_ok"]:
        lines.append(f"• Failed Txs in Window: {info['failed_tx_count']} / {info['tx_count']}")
    if info.get("delegates"):
        d_str = ", ".join(f"{_mint_label(d['mint'])}→{_short(d['delegate'], 4)}" for d in info["delegates"][:3])
        lines.append(f"• Active Delegates: {d_str}")
    lines.append(f"• Checked: {info['checked_at']}")
    lines.append("")
    lines.append(NFA_LINE)
    return _clean("\n".join(lines))[:4000]


def wrapped_full(raw):
    s = (raw or "").strip()
    if not s:
        return (
            "🎁 2026 Wallet Wrapped — get a shareable Costco Cat safety card for any PUBLIC Solana wallet!\n"
            "Usage: /wrapped <public Solana wallet>\n"
            "Read-only — NEVER paste a seed phrase or private key.\n\n"
            + NFA_LINE
        ), None

    if looks_like_secret(s, context="wrapped") or len(s.split()) >= 6:
        return (SECRET_WARNING + " /wrapped only needs your PUBLIC Solana wallet address.", None)

    addr = s.split()[0].strip()
    if not ST.valid_pubkey(addr):
        return (
            "❌ That doesn't look like a valid public Solana wallet address.\n"
            "Usage: /wrapped <public Solana wallet>\n"
            "Tip: copy your PUBLIC address from Receive in Phantom or Solflare (32–44 characters).",
            None,
        )

    info = wrapped_info(addr)
    txt = format_wrapped_report(info)
    if not info.get("ok"):
        return txt, None
    return txt, info


def wrapped_reply(raw):
    txt, _ = wrapped_full(raw)
    return txt


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: phase9a_tools.py <tx|wrapped> <arg>")
        sys.exit(1)
    cmd = sys.argv[1].lower()
    arg = " ".join(sys.argv[2:])
    if cmd == "tx":
        print(tx_reply(arg))
    elif cmd == "wrapped":
        print(wrapped_reply(arg))
    else:
        print(f"Unknown command: {cmd}")
        sys.exit(1)
