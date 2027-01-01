#!/usr/bin/env python3
"""LST Peg CLI: python3 cli.py [ticker | mint | pool address | solscan link] [amount] [--json]"""
import json
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lp import fmt  # noqa: E402
from lp.inspect import run_check  # noqa: E402
from lp.net import LstClient  # noqa: E402

args = [a for a in sys.argv[1:] if a != "--json"]
res = run_check(" ".join(args), LstClient())
print(json.dumps(res, indent=2, default=str) if "--json" in sys.argv[1:] else fmt.render(res))
