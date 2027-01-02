#!/usr/bin/env python3
"""Usage: python3 cli.py <program id | known name | solscan link> [--json]"""
import json
import sys

from pg.analyze import analyze_program
from pg.fmt import render
from pg.rpc import SolanaRpcClient

args = [a for a in sys.argv[1:] if a != "--json"]
res = analyze_program(" ".join(args), SolanaRpcClient())
print(json.dumps(res, indent=2) if "--json" in sys.argv else render(res))
