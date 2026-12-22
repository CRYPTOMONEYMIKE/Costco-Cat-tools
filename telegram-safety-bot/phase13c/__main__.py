"""CLI entry point for Phase 13C standalone tools (/repocheck and /locks)."""

import sys

from .locks import check_solana_locks, format_locks_reply
from .repocheck import check_repo_or_package, format_repocheck_reply


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ("-h", "--help"):
        print("Usage:")
        print("  python3 -m phase13c repocheck <github-url | owner/repo | npm:pkg | pypi:pkg>")
        print("  python3 -m phase13c locks <Solana_Mint_CA>")
        return 0

    cmd = args[0].lower().lstrip("/")
    rest = " ".join(args[1:])
    if cmd == "repocheck":
        res = check_repo_or_package(rest)
        print(format_repocheck_reply(res))
        return 0
    if cmd == "locks":
        res = check_solana_locks(rest)
        print(format_locks_reply(res))
        return 0

    print(f"Unknown command: {cmd}. Use 'repocheck' or 'locks'.", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
