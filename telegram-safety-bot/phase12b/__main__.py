"""CLI: python3 -m phase12b sweeper <0xWallet> | approvals <0xWallet> [chain] | both <0xWallet>"""

import sys

from .approvals import approvals_reply
from .combined import evm_wallet_safety_reply
from .sweeper import sweeper_reply


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) < 1 or argv[0] not in ("sweeper", "approvals", "both"):
        print(main.__doc__)
        return 2
    cmd, rest = argv[0], " ".join(argv[1:])
    fn = {"sweeper": sweeper_reply, "approvals": approvals_reply, "both": evm_wallet_safety_reply}[cmd]
    print(fn(rest))
    return 0


if __name__ == "__main__":
    sys.exit(main())
