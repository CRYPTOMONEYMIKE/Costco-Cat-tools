#!/usr/bin/env python3
"""Bought or Gifted Check CLI: python3 cli.py [public wallet | Solscan account link] [token mint] | demo bought|gifted|devgift|spam|partial"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from giftcheck import check  # noqa: E402

if __name__ == "__main__":
    text, secret = check.run(" ".join(sys.argv[1:]))
    print(text)
    sys.exit(2 if secret else 0)
