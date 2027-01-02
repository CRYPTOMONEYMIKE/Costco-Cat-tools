#!/usr/bin/env python3
"""Token-Account Hijack Check CLI: python3 cli.py [public wallet | Solscan/Solana Explorer account link | demo hijacked|watch|clean]"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hijackcheck import check  # noqa: E402

if __name__ == "__main__":
    text, secret = check.run(" ".join(sys.argv[1:]))
    print(text)
    sys.exit(2 if secret else 0)
