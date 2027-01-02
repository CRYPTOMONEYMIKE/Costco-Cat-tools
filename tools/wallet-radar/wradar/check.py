"""Entry point: parse /walletradar text, run demos or live scans, return a result dict."""
import re

from . import render as R
from .demos import DEMO_ALIASES, get_demo
from .scan import scan_public_wallet
from .secret_guard import STOP_MESSAGE, detect_secret, guard_wallet_input

_DEMO_RE = re.compile(r"(?i)^demo(?:\s+(\S+))?\s*$")


def run_check(rest, transport=None):
    rest = (rest or "").strip()
    if rest and detect_secret(rest):
        return {"status": "blocked", "message": STOP_MESSAGE}
    if not rest:
        return {"status": "usage"}
    m = _DEMO_RE.match(rest)
    if m:
        which = (m.group(1) or "").lower()
        if not which:
            return {"status": "usage"}
        demo_id = DEMO_ALIASES.get(which)
        if not demo_id:
            return {"status": "invalid", "message": "Unknown demo. Try: /walletradar demo clean | demo risky | demo evm"}
        return {"status": "ok", "result": get_demo(demo_id)["result"]}
    g = guard_wallet_input(rest)
    if not g["ok"]:
        if g["kind"] in ("invalid", "empty"):
            return {"status": "invalid", "message": g["message"]}
        return {"status": "blocked", "message": g["message"]}
    outcome = scan_public_wallet(rest, transport=transport)
    if outcome.get("ok"):
        return {"status": "ok", "result": outcome["result"]}
    return {"status": "failed", "message": outcome.get("message"), "lookupStatus": outcome.get("status")}


def render(res):
    st = res.get("status")
    if st == "usage":
        return R.usage()
    if st == "blocked":
        return R.render_blocked(res.get("message") or STOP_MESSAGE)
    if st == "invalid":
        return R.render_invalid(res.get("message") or "")
    if st == "ok":
        return R.render_result(res["result"])
    return R.render_failure(res)
