"""Telegram-ready handler for /nonce. Does NOT send anything itself.

Wire-in (later, after Kepler #2 review and Mike's OK):
    from phase16_nonce.telegram_handler import handle_nonce_command, handle_nonce_command_async
    reply_text = handle_nonce_command(message_text)          # full raw message, untruncated
    reply_text = await handle_nonce_command_async(message_text)   # non-blocking for asyncio bots

Send replies with parse_mode=None (plain text). If the reply is the STOP message in a group,
delete the user's message when the bot has permission (it may contain a seed phrase).
"""
from __future__ import annotations

import asyncio
import re

from .noncecheck import DEFAULT_HISTORY, STOP_SECRET, run_check
from .rpc import RpcClient
from .safety import detect_secret_paste

COMMANDS = ("/nonce", "/nonces", "/noncecheck")
_CMD_RE = re.compile(r"^\s*(/(?:nonce|nonces|noncecheck))(?:@\w+)?(?:\s+(.*))?$", re.IGNORECASE | re.DOTALL)


def is_nonce_command(text: str) -> bool:
    return bool(_CMD_RE.match(text or ""))


def handle_nonce_command(text: str, client: RpcClient | None = None, history: int = DEFAULT_HISTORY) -> str:
    """Return the reply for a /nonce message. Secret guard runs on the FULL text first (zero echo).

    Always pass the complete raw message here, never a truncated arg.
    """
    text = text or ""
    if detect_secret_paste(text):
        return STOP_SECRET
    m = _CMD_RE.match(text)
    arg = (m.group(2) or "").strip() if m else text.strip()
    # Only the first token is the address (unless it's an explorer URL); ignore trailing chatter.
    if arg and "://" not in arg and not arg.lower().startswith(("solscan.", "explorer.", "solana.fm")):
        arg = arg.split()[0]
    return run_check(arg, client=client, history=history, raw_input=text)


async def handle_nonce_command_async(text: str, client: RpcClient | None = None,
                                     history: int = DEFAULT_HISTORY) -> str:
    """Medium #6: run the blocking RPC lookups in a worker thread so the bot's event loop is not blocked."""
    return await asyncio.to_thread(handle_nonce_command, text, client, history)
