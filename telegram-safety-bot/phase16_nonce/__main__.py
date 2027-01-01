"""CLI:  python3 -m phase16_nonce <public wallet address | explorer URL> [--history N] [--json]

Exit codes: 0 ok, 2 bad input / usage, 3 secret pasted (nothing echoed), 4 lookup unavailable.
"""
from __future__ import annotations

import argparse
import json
import sys

from .noncecheck import DEFAULT_HISTORY, STOP_SECRET, analyze, format_result
from .safety import detect_secret_paste


class _SafeParser(argparse.ArgumentParser):
    """Low #12: argparse normally echoes the offending argument to stderr. Never echo user input."""

    def error(self, message: str):  # noqa: D401
        sys.stderr.write("Could not read the command options. Usage: python3 -m phase16_nonce <public wallet address> [--history N] [--json]\n")
        raise SystemExit(2)


def main(argv: list[str] | None = None) -> int:
    raw_args = list(sys.argv[1:] if argv is None else argv)
    # Secret guard on the FULL raw arguments BEFORE argparse can print anything.
    if detect_secret_paste(" ".join(raw_args)):
        print(STOP_SECRET)
        return 3
    ap = _SafeParser(prog="phase16_nonce", description="Read-only Durable Nonce & Wallet-Takeover Check (Solana).")
    ap.add_argument("address", nargs="?", help="public Solana wallet address or Solscan/Explorer account URL")
    ap.add_argument("--history", type=int, default=DEFAULT_HISTORY, help=f"recent transactions to read (default {DEFAULT_HISTORY}, max 60)")
    ap.add_argument("--json", action="store_true", help="print the raw result as JSON")
    a = ap.parse_args(raw_args)
    if not a.address:
        print(format_result({"status": "usage"}))
        return 2
    res = analyze(a.address, history=a.history, raw_input=" ".join(raw_args))
    if a.json and res.get("status") != "secret":
        print(json.dumps(res, indent=2, default=str))
    else:
        print(format_result(res))
    return {"secret": 3, "usage": 2, "invalid": 2, "evm": 2, "tx_url": 2, "unavailable": 4}.get(res.get("status"), 0)


if __name__ == "__main__":
    sys.exit(main())
