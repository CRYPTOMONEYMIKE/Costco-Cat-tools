"""CLI test runner: python -m market_safety_board pegs | funding [COIN] | fees <CA> [--json]"""
import argparse
import json
import sys

from . import fetch_fees, fetch_funding, fetch_pegs, format_fees, format_funding, format_pegs
from .safety_words import find_banned_words


def build_parser():
    p = argparse.ArgumentParser(prog="market_safety_board",
                                description="Phase 9 Market Safety Board (read-only public data).")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("pegs", "funding"):
        sp = sub.add_parser(name)
        if name == "funding":
            sp.add_argument("coin", nargs="?", default=None, help="optional coin, e.g. BTC")
        sp.add_argument("--json", action="store_true", help="print structured data instead of text")
        sp.add_argument("--timeout", type=float, default=12.0)
    sf = sub.add_parser("fees")
    sf.add_argument("ca", help="Solana token contract address")
    sf.add_argument("--rpc", default=None, help="Solana RPC URL (default: $SOLANA_RPC_URL or mainnet-beta)")
    sf.add_argument("--json", action="store_true")
    sf.add_argument("--timeout", type=float, default=12.0)
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.cmd == "pegs":
        info = fetch_pegs(timeout=args.timeout)
        text = format_pegs(info)
    elif args.cmd == "funding":
        info = fetch_funding(symbol=args.coin, timeout=args.timeout)
        text = format_funding(info)
    else:
        info = fetch_fees(args.ca, rpc_url=args.rpc, timeout=args.timeout)
        text = format_fees(args.ca, info=info)
    if args.json:
        print(json.dumps(info, indent=2, default=str))
    else:
        print(text)
    bad = find_banned_words(text)
    if bad:
        print("BANNED WORD CHECK FAILED: %s" % bad, file=sys.stderr)
        return 3
    return 0 if info.get("ok") else 2


if __name__ == "__main__":
    sys.exit(main())
