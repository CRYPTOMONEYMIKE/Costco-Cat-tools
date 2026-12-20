"""CLI entry point for Phase 14A standalone package.

Usage:
  python3 -m phase14a hlwallet <0xAddress>
  python3 -m phase14a copytrap <Solana_Wallet> [token_CA]
  python3 -m phase14a polycheck <polymarket_url | slug | 0xWallet>
"""

from __future__ import annotations

import sys

from .copytrap import check_copytrap
from .hlwallet import check_hlwallet
from .polycheck import check_polycheck


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 0
    cmd = args[0].lstrip("/").lower()
    rest = " ".join(args[1:])
    if cmd == "hlwallet":
        res = check_hlwallet(rest)
    elif cmd == "copytrap":
        res = check_copytrap(rest)
    elif cmd == "polycheck":
        res = check_polycheck(rest)
    else:
        print(f"Unknown command: {cmd}\n" + __doc__.strip(), file=sys.stderr)
        return 2
    print(res["text"])
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
