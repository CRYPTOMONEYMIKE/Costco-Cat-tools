"""CLI test runner: python -m evm_safety_scanner [chain] <0xAddress> [--json] [--no-cache]"""
import argparse
import json
import sys

from .formatter import USAGE, format_evm_result
from .safety_words import find_banned_words
from .scanner import scan_evm_token


def build_parser():
    p = argparse.ArgumentParser(prog="evm_safety_scanner",
                                description="Phase 10A /evm EVM Safety Scanner (read-only public data).")
    p.add_argument("args", nargs="*", help="[chain] <0xAddress>, e.g. base 0x8335… or 0x6982…")
    p.add_argument("--chain", default=None, help="chain hint: eth, base, bsc, arb")
    p.add_argument("--json", action="store_true", help="print structured data instead of text")
    p.add_argument("--timeout", type=float, default=12.0)
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    rest = list(args.args)
    chain = args.chain
    if len(rest) == 2:
        chain, address = rest
    elif len(rest) == 1:
        address = rest[0]
    else:
        print(USAGE)
        return 2
    info = scan_evm_token(address, chain=chain, timeout=args.timeout)
    text = format_evm_result(info)
    if args.json:
        print(json.dumps(info.to_dict(), indent=2, default=str))
    else:
        print(text)
    bad = find_banned_words(text)
    if bad:
        print("BANNED WORD CHECK FAILED: %s" % bad, file=sys.stderr)
        return 3
    return 0 if info.ok else 2


if __name__ == "__main__":
    sys.exit(main())
