#!/usr/bin/env python3
"""KOL Side-Wallet Finder CLI: python3 cli.py [caller handle | public wallet | link | list] [--json] [--show-spam] [--no-cache]"""
import json
import sys

from kolside import check, registry, render


def main(argv):
    as_json = "--json" in argv
    flags = {"--json", "--show-spam", "--no-cache"}
    args = [a for a in argv if a not in flags]
    if args and args[0].lower() == "list":
        reg = registry.load_registry()
        print(json.dumps(reg, indent=1) if as_json else render.render_list(reg))
        return 0
    res = check.run(" ".join(args), show_spam="--show-spam" in argv, use_cache="--no-cache" not in argv)
    if as_json:
        print(json.dumps(res, indent=1, default=str))
    elif not args:
        print(render.usage(len(registry.load_registry().get("wallets", []))))
    else:
        print(render.render(res))
    return 0 if res.get("ok") or res.get("kind") == "empty" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
