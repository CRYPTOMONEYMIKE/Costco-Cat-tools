#!/usr/bin/env python3
"""Ask Costco Cat CLI: python3 cli.py "is belemradio reliable?"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from askcc.engine import answer, usage  # noqa: E402

if __name__ == "__main__":
    print(answer(" ".join(sys.argv[1:])) if len(sys.argv) > 1 else usage())
