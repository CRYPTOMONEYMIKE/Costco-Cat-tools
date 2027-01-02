#!/usr/bin/env python3
"""Holder Entry Map CLI: python3 cli.py [token mint | Solscan/DexScreener/Pump.fun/Birdeye link | demo sniperheavy|organic|underwater]"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from entrymap import check  # noqa: E402

if __name__ == "__main__":
    text, secret = check.run(" ".join(sys.argv[1:]))
    print(text)
    sys.exit(2 if secret else 0)
