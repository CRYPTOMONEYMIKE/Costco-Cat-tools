"""Phase 14A — Costco Cat Trader Safety & Research Tools.

Standalone stdlib-only package providing:
  * /hlwallet  — Hyperliquid Wallet & Whale Position Check
  * /copytrap  — Solana Copy-Trader Trap Check
  * /polycheck — Polymarket Market & Fresh-Wallet Check
"""

from .hlwallet import check_hlwallet
from .copytrap import check_copytrap
from .polycheck import check_polycheck

__all__ = ["check_hlwallet", "check_copytrap", "check_polycheck"]
