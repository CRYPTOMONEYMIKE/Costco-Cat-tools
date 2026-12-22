"""CLI entry point for Phase 11B (/presign) and Phase 11C (/drain)."""

import argparse
import sys

from .drain import drain_reply
from .presign import presign_reply
from .rpc import DEFAULT_RPC_URL


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="phase11bc",
        description="Costco Cat Phase 11B (/presign) & Phase 11C (/drain) safety tools",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_pre = sub.add_parser("presign", help="Decode an unsigned Solana transaction (base64 or base58)")
    p_pre.add_argument("tx", help="Base64 or base58 serialized transaction")
    p_pre.add_argument("--simulate", action="store_true", help="Run optional read-only simulateTransaction via public RPC")
    p_pre.add_argument("--rpc-url", default=DEFAULT_RPC_URL, help="Public https Solana RPC URL")

    p_dr = sub.add_parser("drain", help="Trace recent outbound transfers from a drained public Solana wallet")
    p_dr.add_argument("wallet", help="Public Solana wallet address")
    p_dr.add_argument("--rpc-url", default=DEFAULT_RPC_URL, help="Public https Solana RPC URL")
    p_dr.add_argument("--max-calls", type=int, default=20, help="Bounded RPC call budget")

    args = parser.parse_args(argv)
    if args.cmd == "presign":
        print(presign_reply(args.tx, simulate=args.simulate, rpc_url=args.rpc_url))
    elif args.cmd == "drain":
        print(drain_reply(args.wallet, rpc_url=args.rpc_url, max_rpc_calls=args.max_calls))
    return 0


if __name__ == "__main__":
    sys.exit(main())
