"""CLI: python3 -m phase13b_meet "<link or invite text>"   |   --json  |  --export-brands [path]"""
import json
import sys

from .analyze import analyze_meet
from .brands import write_meeting_brands_json
from .reply import meet_reply


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "--export-brands":
        print(write_meeting_brands_json(argv[1] if len(argv) > 1 else None))
        return 0
    as_json = "--json" in argv
    rdap = "--no-rdap" not in argv
    args = [a for a in argv if not a.startswith("--")]
    text = " ".join(args) if args else sys.stdin.read()
    if as_json:
        print(json.dumps(analyze_meet(text, rdap=rdap), indent=2, ensure_ascii=False, default=str))
    else:
        print(meet_reply(text, rdap=rdap))
    return 0


if __name__ == "__main__":
    sys.exit(main())
