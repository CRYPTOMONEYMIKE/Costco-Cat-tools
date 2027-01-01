#!/usr/bin/env python3
"""Stake Check CLI: python3 cli.py [wallet | stake account | validator] [--json]"""
import json
import sys

from stk import fmt
from stk.lookup import run_check
from stk.net import StakeClient


def main(argv):
    as_json = "--json" in argv
    args = [a for a in argv if a != "--json"]
    res = run_check(" ".join(args), StakeClient())
    if as_json:
        print(json.dumps(res, indent=1, default=str))
    else:
        print(fmt.render(res))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
