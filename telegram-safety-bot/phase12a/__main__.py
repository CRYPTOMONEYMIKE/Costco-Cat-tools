"""CLI for Phase 12A. Read-only.

    python3 -m phase12a admincheck "<name | @username | DM text>"
    python3 -m phase12a scamcheck "<pasted message>"
    python3 -m phase12a sendcheck "<address>" [--offline]
    python3 -m phase12a sendcheck "<addr1> vs <addr2>"
"""

import argparse
import sys

sys.dont_write_bytecode = True

from .admincheck import admincheck_reply
from .rpc import DEFAULT_RPC_URL
from .scamcheck import scamcheck_reply
from .sendcheck import sendcheck_reply


class _OfflineRpc:
    def call(self, method, params=None):
        from .rpc import RpcError
        raise RpcError("network", "offline mode: no RPC calls made")


def main(argv=None):
    p = argparse.ArgumentParser(prog="phase12a", description="Costco Cat Phase 12A safety tools")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("admincheck", "scamcheck"):
        sp = sub.add_parser(name)
        sp.add_argument("text", nargs="*", help="pasted text")
    sp = sub.add_parser("sendcheck")
    sp.add_argument("text", nargs="*", help="address, or two addresses separated by vs")
    sp.add_argument("--offline", action="store_true", help="skip public RPC lookups")
    sp.add_argument("--rpc-url", default=DEFAULT_RPC_URL)
    a = p.parse_args(argv)
    text = " ".join(a.text)
    if a.cmd == "admincheck":
        out = admincheck_reply(text)
    elif a.cmd == "scamcheck":
        out = scamcheck_reply(text)
    else:
        out = sendcheck_reply(text, rpc=_OfflineRpc() if a.offline else None, rpc_url=a.rpc_url)
    print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
