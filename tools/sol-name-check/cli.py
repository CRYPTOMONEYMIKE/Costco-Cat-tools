#!/usr/bin/env python3
"""CLI for Costco Cat sol-name-check.

  python3 cli.py bonfida.sol                 name -> wallet it pays + lookalike check
  python3 cli.py <wallet address>            wallet -> its primary .sol name
  python3 cli.py check toly --json           JSON output
  python3 cli.py bonfida --no-lookalikes     skip the lookalike check
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from snc.check import check as run_check  # noqa: E402
from snc import fmt  # noqa: E402


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "check":
        argv = argv[1:]
    ap = argparse.ArgumentParser(description="SNS (.sol) name resolver + lookalike check")
    ap.add_argument("input", nargs="*", help=".sol/.sns name or Solana wallet address")
    ap.add_argument("--json", action="store_true", help="print the raw result as JSON")
    ap.add_argument("--no-lookalikes", action="store_true", help="skip the lookalike-name check")
    ap.add_argument("--simple", action="store_true", help="hide the technical details")
    a = ap.parse_args(argv)
    text = " ".join(a.input).strip()
    if not text:
        print(fmt.usage())
        return 2
    res = run_check(text, lookalikes=not a.no_lookalikes)
    if a.json:
        print(json.dumps(res, indent=2, ensure_ascii=False))
    else:
        print(fmt.render(res, technical=not a.simple))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
