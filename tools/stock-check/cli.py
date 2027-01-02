#!/usr/bin/env python3
"""CLI for Costco Cat stock-check.

  python3 cli.py TSLAx            real issuer mint + copies using the same ticker
  python3 cli.py <mint address>   check one exact token
  python3 cli.py TSLAx --json     JSON output
  python3 cli.py TSLAx --simple   hide the technical details
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sc.check import check as run_check  # noqa: E402
from sc import fmt  # noqa: E402


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "check":
        argv = argv[1:]
    ap = argparse.ArgumentParser(description="Tokenized stock check: is this tokenized stock real?")
    ap.add_argument("input", nargs="*", help="ticker like TSLAx, or a token mint address")
    ap.add_argument("--json", action="store_true", help="print the raw result as JSON")
    ap.add_argument("--simple", action="store_true", help="hide the technical details")
    a = ap.parse_args(argv)
    res = run_check(" ".join(a.input))
    if a.json:
        print(json.dumps(res, indent=2, ensure_ascii=False))
    else:
        print(fmt.render(res, technical=not a.simple))
    return 0


if __name__ == "__main__":
    sys.exit(main())
