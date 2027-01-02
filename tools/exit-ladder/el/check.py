"""Run one Exit Ladder request and return the reply text."""
from . import parse as P
from . import render as R


def run(rest):
    """Return (text, secret_refused)."""
    res = P.parse(rest)
    kind = res["kind"]
    if kind == "secret":
        return R.secret(res["message"]), True
    if kind == "usage":
        return R.usage(), False
    if kind == "error":
        return R.error(res["message"]), False
    return R.render_plan(res["inputs"], res["title"]), False
