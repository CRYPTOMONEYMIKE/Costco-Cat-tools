#!/usr/bin/env python3
"""Liquidity Drain Watch CLI: python3 cli.py [token mint | pool address | DexScreener/Solscan/Pump.fun link | demo steady|price-drop|pulled|dead-pool]"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lpwatch import check  # noqa: E402

if __name__ == "__main__":
    text, secret = check.run(" ".join(sys.argv[1:]))
    print(text)
    sys.exit(2 if secret else 0)
