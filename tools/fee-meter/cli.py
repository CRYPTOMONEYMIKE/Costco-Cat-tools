#!/usr/bin/env python3
"""Fee Meter CLI: python3 cli.py [args] [--json] [--offline]"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fmeter.check import run  # noqa: E402

args = [a for a in sys.argv[1:] if a not in ("--json", "--offline")]
text, secret, details = run(" ".join(args), fetch_price="--offline" not in sys.argv)
if "--json" in sys.argv:
    print(json.dumps({"text": text, "secret": secret, "details": details}, indent=1, default=str))
else:
    print(text)
