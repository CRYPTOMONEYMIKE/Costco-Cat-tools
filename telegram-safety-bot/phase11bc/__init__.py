"""Costco Cat ($CCAT) Phase 11B & 11C Community Safety Tools.

  * Phase 11B: /presign <unsigned tx>        — Before-You-Sign Solana Transaction Decoder
  * Phase 11C: /drain <public Solana wallet> — Post-Drain Wallet Tracer (1-2 hops)

Zero API keys, Python standard library only, read-only, non-custodial.
"""

from .presign import (
    DecodedInstruction,
    DecodedTransaction,
    PresignResult,
    decode_solana_transaction,
    analyze_presign,
    format_presign_report,
    presign_reply,
)
from .drain import (
    DrainDestination,
    DrainHop,
    DrainResult,
    trace_drain,
    format_drain_report,
    drain_reply,
)

__all__ = [
    "DecodedInstruction",
    "DecodedTransaction",
    "PresignResult",
    "decode_solana_transaction",
    "analyze_presign",
    "format_presign_report",
    "presign_reply",
    "DrainDestination",
    "DrainHop",
    "DrainResult",
    "trace_drain",
    "format_drain_report",
    "drain_reply",
]
