"""ccat-safety command line interface.

Exit codes:
  0  OK / nothing suspicious found (or info only)
  1  CAUTION - needs a closer look
  2  DANGER - strong warning signs
  3  usage or input error
  4  STOP - the input looked like a seed phrase or private key (never echoed)
"""
import argparse
import json
import os
import sys

from . import __version__
from . import address as A
from . import calldata as C
from . import linkcheck as L
from . import secretcheck as SC
from .safety import STOP_TEXT, clean_text, detect_secret

EXIT_OK, EXIT_CAUTION, EXIT_DANGER, EXIT_USAGE, EXIT_STOP = 0, 1, 2, 3, 4
LEVEL_EXIT = {"ok": 0, "info": 0, "caution": 1, "danger": 2}
LEVEL_LABEL = {"ok": "OK", "info": "INFO", "caution": "CAUTION", "danger": "DANGER"}
MAX_STDIN = 1_000_000
FOOTER = "Offline check. Not financial advice. Costco Cat is not affiliated with Costco. https://costcocat.com"


class Parser(argparse.ArgumentParser):
    def error(self, message):
        # Never echo argv back: a mistyped argument could be a pasted secret.
        safe = message
        for tok in sys.argv[1:]:
            if tok and len(tok) > 3 and tok in safe and detect_secret(tok):
                safe = safe.replace(tok, "[hidden]")
        self.print_usage(sys.stderr)
        sys.stderr.write("%s: error: %s\n" % (self.prog, safe))
        raise SystemExit(EXIT_USAGE)


def build_parser():
    p = Parser(prog="ccat-safety", description="Costco Cat Safety Kit - offline checks for links, meeting invites, "
                                              "wallet addresses, EVM calldata and leaked secrets.")
    p.add_argument("--version", action="version", version="ccat-safety " + __version__)
    p.add_argument("--json", action="store_true", help="print machine-readable JSON")
    sub = p.add_subparsers(dest="cmd", parser_class=Parser)

    def add_json(sp):
        sp.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="print machine-readable JSON")

    s = sub.add_parser("link", help="check a link for phishing / lookalike tricks (offline)")
    s.add_argument("target", nargs="?", help="URL or text containing links; omit or use '-' to read stdin")
    add_json(s)
    s = sub.add_parser("meet", help="check a meeting invite for fake Zoom/Teams/Meet/Calendly and ClickFix lures")
    s.add_argument("target", nargs="?", help="meeting URL or pasted invite text; omit or use '-' to read stdin")
    add_json(s)
    s = sub.add_parser("address", help="check a Solana/EVM wallet address (optionally compare with --vs)")
    s.add_argument("addr")
    s.add_argument("--vs", metavar="ADDR2", help="second address to compare (address-poisoning check)")
    add_json(s)
    s = sub.add_parser("calldata", help="decode EVM calldata (0x...) and flag approvals / permits")
    s.add_argument("hex", nargs="?", help="0x hex calldata; omit or use '-' to read stdin")
    add_json(s)
    s = sub.add_parser("secret-check", help="scan a file, folder or stdin for leaked seeds / private keys (read-only)")
    s.add_argument("path", nargs="?", help="file or folder path; omit or use '-' to read stdin")
    s.add_argument("--recursive", "-r", action="store_true", help="scan a folder recursively")
    add_json(s)
    return p


def _read_stdin():
    data = sys.stdin.buffer.read(MAX_STDIN + 1) if hasattr(sys.stdin, "buffer") else sys.stdin.read(MAX_STDIN + 1).encode()
    return data[:MAX_STDIN].decode("utf-8", errors="replace"), len(data) > MAX_STDIN


def _input(target):
    if target is None or target == "-":
        if target is None and sys.stdin is not None and sys.stdin.isatty():
            return None, False
        return _read_stdin()
    return target, False


def _emit(obj, as_json, lines):
    if as_json:
        sys.stdout.write(json.dumps(obj, indent=2, ensure_ascii=True) + "\n")
    else:
        sys.stdout.write("\n".join(lines) + "\n")


def _stop(cmd, as_json, kind):
    obj = {"tool": "ccat-safety", "command": cmd, "status": "stopped", "level": "stop",
           "secret_kind": kind, "message": STOP_TEXT.replace("\n\n", " ")}
    if as_json:
        sys.stdout.write(json.dumps(obj, indent=2) + "\n")
    else:
        sys.stdout.write(STOP_TEXT + "\n")
    return EXIT_STOP


def _err(cmd, as_json, msg):
    if as_json:
        sys.stdout.write(json.dumps({"tool": "ccat-safety", "command": cmd, "status": "error",
                                     "message": clean_text(msg)}) + "\n")
    else:
        sys.stderr.write("Error: %s\n" % clean_text(msg))
    return EXIT_USAGE


def _link_lines(cmd, res):
    lines = ["%s check: %s" % (cmd, LEVEL_LABEL[res["level"]]), ""]
    if res["level"] == "danger":
        lines.append("Danger! Strong warning signs. Do not open, download or sign anything from this.")
    elif res["level"] == "caution":
        lines.append("Be careful. Something here needs a closer look.")
    elif res["level"] == "ok":
        lines.append("No lookalike tricks found for the brands this tool knows. That does not prove it is safe.")
    else:
        lines.append("Nothing to check was found (no link, and no lure text).")
    for i, f in enumerate(res["links"], 1):
        lines.append("")
        lines.append("%d) %s  [%s]" % (i, f["input"], LEVEL_LABEL[f["level"]]))
        for x in f["flags"]:
            lines.append("   ! " + x)
        for x in f["warn"]:
            lines.append("   ? " + x)
        for x in f["notes"]:
            lines.append("   - " + x)
    if res["lures"]:
        lines.append("")
        lines.append("Message warning signs:")
        for l in res["lures"]:
            lines.append("   %s %s" % ("!" if l["level"] == "danger" else ("?" if l["level"] == "caution" else "-"), l["text"]))
    if res["incomplete"]:
        lines.append("")
        lines.append("Note: the input was too long or had too many links, so not everything was checked.")
    lines.append("")
    lines.append(FOOTER)
    return lines


def cmd_link_or_meet(cmd, args, as_json):
    text, truncated = _input(args.target)
    if text is None or not text.strip():
        return _err(cmd, as_json, "Nothing to check. Give a link or pipe text on stdin.")
    kind = detect_secret(text, allow_calldata=False)
    if kind:
        text = None
        return _stop(cmd, as_json, kind)
    res = L.check_links(text, meeting=(cmd == "meet"))
    if truncated:
        res["incomplete"] = True
    if cmd == "link" and not res["links"]:
        res["notes"] = ["No link found in the input."]
    obj = {"tool": "ccat-safety", "command": cmd, "version": __version__}
    obj.update(res)
    code = LEVEL_EXIT[res["level"]]
    if res["incomplete"] and code == 0:
        code = EXIT_CAUTION
    obj["exit_code"] = code
    _emit(obj, as_json, _link_lines(cmd, res))
    return code


def cmd_address(args, as_json):
    for v in (args.addr, args.vs):
        if v and detect_secret(v):
            return _stop("address", as_json, detect_secret(v))
    res = A.check_address(args.addr.strip(), args.vs.strip() if args.vs else None)
    obj = {"tool": "ccat-safety", "command": "address", "version": __version__}
    obj.update(res)
    code = LEVEL_EXIT[res["level"]]
    obj["exit_code"] = code
    lines = ["address check: %s" % LEVEL_LABEL[res["level"]], ""]
    for d in res["addresses"]:
        lines.append("- %s%s" % (d["address"], "" if d["valid"] else "  (not valid)"))
    if res["comparison"] is not None and args.vs:
        a = A.classify(args.addr.strip())
        b = A.classify(args.vs.strip())
        if a["valid"] and b["valid"] and a["chain"] == b["chain"]:
            x, m1, y, m2 = A.visual(a, b)
            lines += ["", "Visual compare (^ marks a difference):", "  " + x, "  " + m1, "  " + y, "  " + m2]
    lines.append("")
    for x in res["flags"]:
        lines.append("! " + x)
    for x in res["warn"]:
        lines.append("? " + x)
    for x in res["notes"]:
        lines.append("- " + x)
    lines += ["", FOOTER]
    _emit(obj, as_json, lines)
    return code


def cmd_calldata(args, as_json):
    text, _ = _input(args.hex)
    if text is None or not text.strip():
        return _err("calldata", as_json, "Nothing to check. Give 0x hex calldata or pipe it on stdin.")
    kind = detect_secret(text, allow_calldata=True)
    if kind:
        text = None
        return _stop("calldata", as_json, kind)
    try:
        res = C.decode_calldata(text)
    except C.CalldataError as e:
        return _err("calldata", as_json, str(e))
    obj = {"tool": "ccat-safety", "command": "calldata", "version": __version__}
    obj.update(res)
    code = LEVEL_EXIT[res["level"]]
    if res["incomplete"] and code == 0:
        code = EXIT_CAUTION
    obj["exit_code"] = code
    lines = ["calldata check: %s" % LEVEL_LABEL[res["level"]], ""]
    if res["level"] == "danger":
        lines.append("Danger! This transaction can give someone else permission to take your tokens or NFTs.")
    elif res["level"] == "caution":
        lines.append("Be careful. Read every line before you sign.")
    else:
        lines.append("No approval or permission tricks found. Still check the site and amounts before signing.")
    lines.append("")
    for c in res["calls"]:
        pad = "  " * c["depth"]
        argtxt = ", ".join("%s=%s" % (k, v) for k, v in c["args"].items())
        lines.append("%s%s %s%s" % (pad, c["selector"], c["function"], (" (" + argtxt + ")") if argtxt else ""))
    lines.append("")
    for x in res["flags"]:
        lines.append("! " + x)
    for x in res["warn"]:
        lines.append("? " + x)
    for x in res["notes"]:
        lines.append("- " + x)
    lines += ["", FOOTER]
    _emit(obj, as_json, lines)
    return code


def cmd_secret(args, as_json):
    path = args.path
    if args.path and detect_secret(args.path) and not os.path.exists(args.path):
        return _stop("secret-check", as_json, detect_secret(args.path))
    if path is None or path == "-":
        text, truncated = _read_stdin()
        findings, skipped, n = SC.scan_text(text, "<stdin>"), [], 1
        if truncated:
            skipped.append({"source": "<stdin>", "reason": "input truncated at %d bytes" % MAX_STDIN})
        src = "<stdin>"
    else:
        if not os.path.exists(path):
            return _err("secret-check", as_json, "Path not found.")
        try:
            findings, skipped, n = SC.scan_path(path, recursive=args.recursive)
        except OSError as e:
            return _err("secret-check", as_json, "Cannot read path (%s)." % e.__class__.__name__)
        src = path
    if n == 0 and skipped:
        code = EXIT_USAGE if not os.path.isdir(path or "") or args.recursive else EXIT_USAGE
        status = "error"
    else:
        code = EXIT_DANGER if findings else EXIT_OK
        status = "found" if findings else "clean"
    obj = {"tool": "ccat-safety", "command": "secret-check", "version": __version__, "status": status,
           "source": src, "files_scanned": n, "findings": findings, "skipped": skipped, "exit_code": code,
           "note": "Matched secrets are never shown. Findings list only the file, line and kind."}
    lines = ["secret-check: %s" % ("FOUND %d possible secret(s)" % len(findings) if findings else
                                   ("nothing scanned" if status == "error" else "no secrets found"))]
    for f in findings:
        lines.append("  ! %s:%d  %s  (%s)" % (f["source"], f["line"], f["kind"], f["severity"]))
    for s in skipped:
        lines.append("  - skipped %s: %s" % (s["source"], s["reason"]))
    lines.append("Files scanned: %d. Matched secrets are never shown." % n)
    if findings:
        lines.append("If any of these are real wallet secrets, move funds to a new wallet with a new seed phrase, "
                     "and remove the secret from the file.")
    _emit(obj, as_json, lines)
    return code


def main(argv=None):
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as e:
        return e.code if isinstance(e.code, int) else EXIT_USAGE
    as_json = bool(getattr(args, "json", False))
    if not args.cmd:
        parser.print_help()
        return EXIT_USAGE
    try:
        if args.cmd in ("link", "meet"):
            return cmd_link_or_meet(args.cmd, args, as_json)
        if args.cmd == "address":
            return cmd_address(args, as_json)
        if args.cmd == "calldata":
            return cmd_calldata(args, as_json)
        if args.cmd == "secret-check":
            return cmd_secret(args, as_json)
    except BrokenPipeError:
        return EXIT_OK
    except KeyboardInterrupt:
        return 130
    return EXIT_USAGE


if __name__ == "__main__":
    raise SystemExit(main())
