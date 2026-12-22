"""Kepler #1 Phase 10A: /evm <0xAddress> EVM Safety Scanner (Ethereum, Base, BSC, Arbitrum).

Pure Python standard library, read-only public APIs (GoPlus Security + DexScreener), no keys.
"""
from .scanner import (CHAINS, EvmScanResult, TTLCache, clear_cache, is_valid_evm_address,
                      normalize_chain_hint, scan_evm_token, tax_to_pct)
from .formatter import USAGE, format_evm_result
from .safety_words import BANNED_WORDS, count_emojis, find_banned_words

__version__ = "1.0.0"
__all__ = [
    "CHAINS", "EvmScanResult", "TTLCache", "clear_cache", "is_valid_evm_address", "normalize_chain_hint",
    "scan_evm_token", "tax_to_pct", "USAGE", "format_evm_result", "handle_evm_command", "handle_command",
    "BANNED_WORDS", "count_emojis", "find_banned_words",
]

_USAGE_WORDS = {"help", "?", "chains"}


def handle_evm_command(text, **scan_kwargs):
    """Handle a raw Telegram message like '/evm 0x…', '/evm base 0x…' or '/evm@Bot 0x…'.

    Returns the reply text, or None if the message isn't an /evm command.
    Never raises: unexpected errors turn into an honest yellow message.
    """
    parts = str(text or "").strip().split()
    if not parts or not parts[0].startswith("/"):
        return None
    cmd = parts[0][1:].split("@")[0].lower()
    if cmd != "evm":
        return None
    args = parts[1:]
    if not args or (len(args) == 1 and args[0].lower() in _USAGE_WORDS):
        return USAGE
    # Phase 10A review fix: look at the WHOLE message (any argument count) for pasted secrets before anything else.
    try:
        from .scanner import looks_like_secret, SECRET_WARNING, MAX_INPUT_CHARS
        rest = str(text or "").strip()[len(parts[0]):]
        if looks_like_secret(rest[:5000]):
            return ("🛑 " + SECRET_WARNING + " 🙏\n\nRead-only check. Not financial advice (NFA). 🐈")
        if len(rest) > MAX_INPUT_CHARS + 10:
            return ("🔎 EVM Safety Check 🛡️\n🟡 Status: CHECK NOT RUN\n\n😕 That input is too long for /evm. "
                    "Send just the token's 0x address, optionally with a chain like base, eth, bsc or arb. 🙏\n\n"
                    "Read-only check. Not financial advice (NFA). 🐈")
    except Exception:
        pass
    try:
        chain = None
        address = None
        if len(args) == 1:
            address = args[0]
        else:
            # accept "/evm base 0x…" and "/evm 0x… base"
            if normalize_chain_hint(args[0]) is not None or not args[0].lower().startswith("0x"):
                chain, address = args[0], args[1]
            else:
                address, chain = args[0], args[1]
            if len(args) > 2:
                return USAGE
        res = scan_evm_token(address, chain=chain, **scan_kwargs)
        return format_evm_result(res)
    except Exception:
        return ("😕 Oops, something went wrong running that EVM check. 🟡 Status: UNKNOWN.\n"
                "⏳ Please try again in a minute. 🙏\n\nRead-only check. Not financial advice (NFA). 🐈")


handle_command = handle_evm_command
