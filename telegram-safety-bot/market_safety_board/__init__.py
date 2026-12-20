"""Kepler #1 Phase 9 Market Safety Board: /pegs, /funding, /fees <CA>.

Pure Python standard library, read-only public APIs, no keys.
"""
from .pegs import fetch_pegs, format_pegs, peg_status
from .funding import fetch_funding, format_funding
from .fees import fetch_fees, format_fees, validate_ca

__version__ = "1.0.0"
__all__ = [
    "fetch_pegs", "format_pegs", "peg_status",
    "fetch_funding", "format_funding",
    "fetch_fees", "format_fees", "validate_ca",
    "handle_command", "BANNED_WORDS", "find_banned_words",
]


def handle_command(text):
    """Route a raw Telegram message like '/fees <CA>' to the right formatter.

    Returns the reply text, or None if the message isn't one of these commands.
    Never raises: unexpected errors turn into an honest yellow message.
    """
    parts = str(text or "").strip().split()
    if not parts or not parts[0].startswith("/"):
        return None
    cmd = parts[0][1:].split("@")[0].lower()
    args = parts[1:]
    try:
        if cmd == "pegs":
            return format_pegs()
        if cmd == "funding":
            return format_funding(symbol=args[0] if args else None)
        if cmd == "fees" and args:
            return format_fees(" ".join(args))
        if cmd == "fees":
            return None  # bare /fees stays with the existing gas-fee command
    except Exception:
        return ("😕 Oops, something went wrong running that check. 🟡 Status: UNKNOWN.\n"
                "⏳ Please try again in a minute. 🙏")
    return None


from .safety_words import BANNED_WORDS, find_banned_words  # noqa: E402
