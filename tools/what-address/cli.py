#!/usr/bin/env python3
"""What Is This Address? CLI: python3 cli.py <address | .sol name | link> | demo mint|pool|wallet|token-account|fee-account|program|empty"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from whataddress import check  # noqa: E402

if __name__ == "__main__":
    text, secret = check.run(" ".join(sys.argv[1:]))
    print(text)
    sys.exit(2 if secret else 0)
