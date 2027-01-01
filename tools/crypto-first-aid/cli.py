#!/usr/bin/env python3
"""Crypto First-Aid CLI: python3 cli.py [seed-leaked | solana bad-sign | evm | demo ...] [--json]

Offline emergency triage checklist. Never paste a seed phrase or private key."""
import json
import sys

from cfaid import guard, render


def main(argv):
    as_json = "--json" in argv
    rest = " ".join(a for a in argv if a != "--json")
    if guard.is_secret(rest):
        text, status = render.blocked(), "blocked"
    else:
        text, p = render.build(rest)
        status = p["kind"]
    if as_json:
        print(json.dumps({"status": status, "text": text}, indent=2, ensure_ascii=False))
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
