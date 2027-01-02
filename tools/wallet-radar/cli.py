#!/usr/bin/env python3
"""Wallet Radar CLI: python3 cli.py [demo clean|risky|evm | <public wallet> [chain]] [--json]"""
import json
import sys

from wradar import check


def main(argv):
    as_json = "--json" in argv
    rest = " ".join(a for a in argv if a != "--json")
    res = check.run_check(rest)
    print(json.dumps(res, indent=2, ensure_ascii=False) if as_json else check.render(res))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
