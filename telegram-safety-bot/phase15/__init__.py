"""Phase 15: /airdrop (Airdrop & EIP-712 Drain Trap Checker) and /bridge (Canonical Bridge & Wrapped/Stablecoin Verifier)."""

from .airdrop import check_airdrop, format_airdrop_reply
from .bridge import check_bridge, format_bridge_reply
from .safety import detect_secret_paste, enforce_telegram_cap, SECRET_WARNING, NFA_LINE

__all__ = [
    "check_airdrop",
    "format_airdrop_reply",
    "check_bridge",
    "format_bridge_reply",
    "detect_secret_paste",
    "enforce_telegram_cap",
    "SECRET_WARNING",
    "NFA_LINE",
]
