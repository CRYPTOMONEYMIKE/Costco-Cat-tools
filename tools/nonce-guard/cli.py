#!/usr/bin/env python3
"""Nonce Guard CLI: python3 cli.py [public wallet | Solscan account URL | demo clean|takeover|nonce] [--json]"""
import json
import sys

from ng import render
from ng.check import run_check
from ng.rpc import NonceGuardClient


def main(argv):
    as_json = "--json" in argv
    args = [a for a in argv if a != "--json"]
    res = run_check(" ".join(args), NonceGuardClient)
    if as_json and res.get("status") != "secret":
        print(json.dumps(res, indent=1, default=str))
    else:
        print(render.render(res))
    status = res.get("status")
    if status == "invalid":
        return 2
    if status == "secret":  # secret pasted: refused, nothing echoed
        return 3
    if status == "error":
        return 4
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
