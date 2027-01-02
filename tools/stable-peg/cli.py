#!/usr/bin/env python3
"""CLI for Costco Cat stable-peg.

  python3 cli.py                     all main Solana stablecoins at a glance
  python3 cli.py USDC                one stablecoin + copies using the same ticker
  python3 cli.py <mint address>      exact token by mint
  python3 cli.py USDT --json         JSON output
  python3 cli.py --simple            hide the technical details
  python3 cli.py USDC --no-copies    skip the same-ticker copies list
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from speg.check import check as run_check  # noqa: E402
from speg import fmt  # noqa: E402


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "check":
        argv = argv[1:]
    ap = argparse.ArgumentParser(description="Stablecoin peg check: is my dollar coin still worth $1?")
    ap.add_argument("input", nargs="*", help="stablecoin ticker, token mint address, or nothing for all")
    ap.add_argument("--json", action="store_true", help="print the raw result as JSON")
    ap.add_argument("--simple", action="store_true", help="hide the technical details")
    ap.add_argument("--no-copies", action="store_true", help="skip the same-ticker copies list")
    a = ap.parse_args(argv)
    text = " ".join(a.input).strip()
    res = run_check(text, copies=not a.no_copies)
    if a.json:
        print(json.dumps(res, indent=2, ensure_ascii=False))
    else:
        print(fmt.render(res, technical=not a.simple))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
