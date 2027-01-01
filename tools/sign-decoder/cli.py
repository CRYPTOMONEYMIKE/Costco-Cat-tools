#!/usr/bin/env python3
"""Sign Decoder CLI: python3 cli.py [demo <name> | <base64/base58 transaction> | <signature>] [--offline] [--json]

--offline skips the read-only simulation of pasted raw transactions."""
import json
import sys

from sdec import check


def main(argv):
    as_json = "--json" in argv
    offline = "--offline" in argv
    rest = " ".join(a for a in argv if a not in ("--json", "--offline"))
    res = check.run(rest, simulate=not offline)
    if as_json:
        a = res.get("analysis")
        print(json.dumps({"status": res["status"], "analysis": a, "text": res["text"]}, indent=2, ensure_ascii=False,
                         default=lambda v: v.hex() if isinstance(v, (bytes, bytearray)) else str(v)))
    else:
        print(res["text"])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
