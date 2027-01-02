#!/usr/bin/env python3
"""Agent Shield CLI.

    python3 cli.py serve [--host 127.0.0.1] [--port 8795]
    python3 cli.py health
    python3 cli.py caller belemradio
    python3 cli.py token '$PQC'
    python3 cli.py ask "is belemradio reliable?"
    python3 cli.py botcheck "guaranteed 10% daily AI bot"
    python3 cli.py solname bonfida.sol
    python3 cli.py peg [USDC]
    python3 cli.py lendhealth <public wallet>
    python3 cli.py shield <anything>        # combined check: routes to the right tool
    python3 cli.py openapi
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from shieldapi import engine as E  # noqa: E402


def main(argv):
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(__doc__)
        return 0
    cmd, rest = argv[0], argv[1:]
    arg = " ".join(rest)
    try:
        if cmd == "serve":
            from shieldapi.server import main as serve
            return serve(rest)
        if cmd == "health":
            out = E.health()
        elif cmd == "caller":
            out = E.caller(arg)
        elif cmd == "token":
            out = E.token(arg)
        elif cmd == "ask":
            out = E.ask(arg)
        elif cmd == "botcheck":
            out = E.botcheck(arg, fetch="--no-fetch" not in rest)
        elif cmd == "solname":
            out = E.solname(arg)
        elif cmd == "peg":
            out = E.peg(arg)
        elif cmd == "lendhealth":
            out = E.lendhealth(arg)
        elif cmd == "shield":
            kind, out = E.combined(arg)
            out = {"kind": kind, "result": out}
        elif cmd == "openapi":
            from shieldapi.openapi import openapi_schema
            out = openapi_schema()
        else:
            print("Unknown command: %s" % cmd)
            print(__doc__)
            return 2
    except E.ShieldError as e:
        print(json.dumps({"ok": False, "error": {"code": e.code, "message": e.message}}, indent=2))
        return 1
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
