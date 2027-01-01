"""Input handling: a caller handle, a public wallet, or an explorer / GMGN / pump.fun profile link.

Secrets are checked on the FULL text before anything else happens."""
import re
import urllib.parse

from .addresses import is_solana_address, normalize_address_input
from .secret_guard import is_secret

SECRET_STOP_MESSAGE = "STOP. That looks like a seed phrase or private key. Never paste it anywhere. Only a public wallet or a caller handle is needed."  # noqa: S105  # nosec B105

_ADDR = r"([1-9A-HJ-NP-Za-km-z]{32,44})"
_LINK_RES = [
    re.compile(r"(?i)(?:https?://)?(?:www\.)?(?:solscan\.io|explorer\.solana\.com|solana\.fm|solanabeach\.io)/account/" + _ADDR),
    re.compile(r"(?i)(?:https?://)?(?:www\.)?gmgn\.ai/sol/address/(?:[A-Za-z0-9]+_)?" + _ADDR),
    re.compile(r"(?i)(?:https?://)?(?:www\.)?pump\.fun/profile/" + _ADDR),
]
_HANDLE_RE = re.compile(r"\A@?[A-Za-z0-9_.]{1,40}\Z")
_X_LINK_RE = re.compile(r"(?i)\A(?:https?://)?(?:www\.)?(?:x|twitter)\.com/([A-Za-z0-9_]{1,20})/?\Z")
_DETH_RE = re.compile(r"(?i)\A(?:https?://)?(?:www\.)?dethective\.com/tailers/([^/?#]{1,60})/?\Z")


def parse_input(text):
    raw = "" if text is None else str(text)
    if is_secret(raw):
        return {"kind": "secret"}
    t = normalize_address_input(raw).strip()
    if not t or t.lower() in ("help", "how"):
        return {"kind": "empty"}
    for rx in _LINK_RES:
        m = rx.search(t)
        if m and is_solana_address(m.group(1)):
            return {"kind": "wallet", "value": m.group(1)}
    if is_solana_address(t):
        return {"kind": "wallet", "value": t}
    m = _X_LINK_RE.match(t) or _DETH_RE.match(t)
    if m:
        handle = urllib.parse.unquote(m.group(1))
        if _HANDLE_RE.match(handle):
            return {"kind": "handle", "value": handle.lstrip("@")}
        return {"kind": "invalid"}
    if _HANDLE_RE.match(t):
        return {"kind": "handle", "value": t.lstrip("@")}
    return {"kind": "invalid"}
