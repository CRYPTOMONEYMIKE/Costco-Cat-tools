#!/usr/bin/env python3
"""SPL Approval & Drain Checker CLI: python3 cli.py <public Solana wallet | Solscan account link> | demo delegates|drained|clean"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from spldrain import check  # noqa: E402

if __name__ == "__main__":
    text, secret = check.run(" ".join(sys.argv[1:]))
    print(text)
    sys.exit(2 if secret else 0)
