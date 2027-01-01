#!/usr/bin/env python3
"""/freeze (alias /freezecheck) Stablecoin Freeze Check for the Costco Cat group (Dec 29 2026). Free for everyone.

Paste a PUBLIC Ethereum / Base address (0x...) and see whether the issuer has frozen it for USDT on Ethereum,
USDC on Ethereum, or USDC on Base. Read-only eth_call to the issuer contracts on public RPCs. No Helius, no keys,
stores no member data. A failed read is shown as unknown, never as "not frozen". "Not frozen" is not proof the
address is trustworthy.
Config: config.json -> "freeze_check": {"mode": "off|admins|public", "user_cooldown_seconds": 20}.
"""
import json
import os
import re
import sys
import threading
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import dm_waiting
import guided_base as GB

HERE = os.path.dirname(os.path.abspath(__file__))
SD_DIR = os.environ.get("SAME_DEV_DIR") or os.path.join(os.path.dirname(HERE), "tools", "same-dev")
if SD_DIR not in sys.path:
    sys.path.insert(0, SD_DIR)

KEY = "freeze"
CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 20}
MOD_EXEMPT = True
EVM_INPUT = True
COMMANDS = ("freeze", "freezecheck")
MENU_BUTTON = {"text": "\U0001F9CA Stablecoin Freeze Check", "callback_data": "freeze:open"}
ICON = "\U0001F9CA"
NFA = "NFA \u00B7 DYOR \U0001F431\U0001F6E1\uFE0F"

# (label, chain, contract, selector, rpc urls, expected chain id)
CHECKS = (
    ("USDT on Ethereum", "Ethereum", "0xdAC17F958D2ee523a2206206994597C13D831ec7", "0xe47d6060",
     ("https://ethereum-rpc.publicnode.com", "https://cloudflare-eth.com"), "0x1"),
    ("USDC on Ethereum", "Ethereum", "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48", "0xfe575a87",
     ("https://ethereum-rpc.publicnode.com", "https://cloudflare-eth.com"), "0x1"),
    ("USDC on Base", "Base", "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913", "0xfe575a87",
     ("https://base-rpc.publicnode.com", "https://mainnet.base.org"), "0x2105"),
)
CALL_FN = None   # test hook: (check_tuple, address) -> True frozen / False not / raises
SYNC = False
JOBS = GB.Jobs(max_running=2, max_waiting=4)
COOL = GB.Cooldown()
LOG_CMD_RE = GB.cmd_re(COMMANDS)

ADDR_RE = re.compile(r"(?<![0-9a-fA-Fx])(0x[0-9a-fA-F]{40})(?![0-9a-fA-F])")
EXPLORER_RE = re.compile(r"^https://(?:www\.)?(?:etherscan\.io|basescan\.org)/address/(0x[0-9a-fA-F]{40})/?(?:#[A-Za-z0-9_-]*)?$")
TX_LINK_RE = re.compile(r"^https://(?:www\.)?(?:etherscan\.io|basescan\.org)/tx/0x[0-9a-fA-F]{64}/?(?:#[A-Za-z0-9_-]*)?$", re.I)   # L4
RPC_TIMEOUT = 8   # L1
_chain_ok = {}    # L1: url -> chain id already confirmed
_chain_lock = threading.Lock()
SOL_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            c.update(json.load(f).get("freeze_check") or {})
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("freeze_check config read failed: %s\n" % type(e).__name__)
    return c


def mode():
    return str(cfg().get("mode", "off")).lower()


def is_on():
    return mode() == "public"


def handles(cmd):
    return cmd in COMMANDS and mode() in ("admins", "public")


def prompt_text():
    return (ICON + " Stablecoin Freeze Check\n\nSend the PUBLIC 0x address you are about to send USDT or USDC to. "
            "I'll check if Tether or Circle has frozen it on Ethereum, and USDC on Base.\n\n"
            "Never send your seed phrase or private key. I only need the public address.")


def is_secret(text):
    try:
        from samedev import secret_guard
        return bool(secret_guard.is_secret(str(text)[:20000]))
    except Exception:  # noqa: BLE001 - fail closed
        s = str(text)
        return len(s.split()) >= 12 or len(s.strip()) >= 64


def classify(text):
    """('secret'|'empty'|'address'|'solana'|'invalid', address)."""
    t = (text or "").strip()
    # P6-M1 follow-up: browsers read U+FF0E, U+3002 and U+FF61 as dots, so map only those to "." before matching.
    t = t.translate({0xFF0E: ".", 0x3002: ".", 0xFF61: "."})
    if not t:
        return "empty", None
    if TX_LINK_RE.match(t):   # L4: an explorer transaction link is not a private key
        return "tx", None
    if is_secret(t):
        return "secret", None
    m = EXPLORER_RE.match(t)
    if m:
        return "address", m.group(1).lower()
    parts = t.split()
    if len(parts) == 1:
        m = ADDR_RE.fullmatch(parts[0])
        if m:
            return "address", m.group(1).lower()
        if SOL_RE.match(parts[0]):
            return "solana", None
    found = ADDR_RE.findall(t)
    if len(found) == 1 and len(parts) <= 3 and "http" not in t.lower():
        return "address", found[0].lower()
    return "invalid", None


def redact_for_log(text):
    s = str(text or "")
    m = LOG_CMD_RE.match(s)
    if not m:
        return None
    if is_secret(s[m.end():]):
        return s[:m.end()].strip() + " [redacted potential secret]"
    return s


def _rpc(url, method, params):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json",
                                                          "User-Agent": "CostcoCat-freeze-check/1.0"})
    with urllib.request.urlopen(req, timeout=RPC_TIMEOUT) as r:  # noqa: S310 - fixed https RPC hosts
        host = url.split("/")[2]
        if r.geturl().split("/")[2] != host:
            raise ValueError("redirected")
        d = json.loads(r.read(200_000))
    if not isinstance(d, dict) or "result" not in d:
        raise ValueError("rpc error")
    return d["result"]


def check_one(chk, address):
    """True = frozen, False = not frozen. Raises if it could not be read."""
    if CALL_FN is not None:
        return CALL_FN(chk, address)
    _label, _chain, contract, selector, urls, want_chain = chk
    data = selector + "0" * 24 + address[2:]
    last = None
    for url in urls:
        try:
            with _chain_lock:
                known = _chain_ok.get(url)
            if known != want_chain:   # L1: check the chain id once per URL
                if _rpc(url, "eth_chainId", []) != want_chain:
                    raise ValueError("wrong chain")
                with _chain_lock:
                    _chain_ok[url] = want_chain
            res = _rpc(url, "eth_call", [{"to": contract, "data": data}, "latest"])
            if not isinstance(res, str) or not re.fullmatch(r"0x[0-9a-fA-F]{64}", res):
                raise ValueError("bad call result")
            v = int(res, 16)
            if v not in (0, 1):
                raise ValueError("unexpected value")
            return v == 1
        except Exception as e:  # noqa: BLE001
            last = e
    raise RuntimeError("check failed: %s" % type(last).__name__)


def short(a):
    return a[:6] + "..." + a[-4:]


def report(address, results):
    lines = [ICON + " Stablecoin Freeze Check", "", "Address %s" % short(address), ""]
    frozen = [lbl for lbl, v in results if v is True]
    unknown = [lbl for lbl, v in results if v is None]
    for lbl, v in results:
        if v is True:
            lines.append("\U0001F6D1 %s: FROZEN by the issuer" % lbl)
        elif v is False:
            lines.append("\u2705 %s: not frozen right now" % lbl)
        else:
            lines.append("\u2753 %s: unknown, I couldn't check" % lbl)
    lines.append("")
    if frozen:
        lines.append("\u26A0\uFE0F Do NOT send to this address on the frozen coin/chain. The issuer has blocked it, "
                     "and funds sent there can get stuck.")
        if unknown:   # L2
            lines.append("Some other checks failed (%s), so those are unknown, not \"not frozen\"." % ", ".join(unknown))
    elif unknown:
        lines.append("Some checks failed, so this is not an all-clear. Try again in a few minutes before sending.")
    else:
        lines.append("None of these issuers has this address frozen right now. That does not prove the address "
                     "belongs to who you think, and an issuer can freeze it later.")
    lines.append("")
    lines.append("Checked live on the issuer contracts: USDT and USDC on Ethereum, USDC on Base. Solana and Tron are not checked.")
    lines.append("")
    lines.append(NFA)
    return "\n".join(lines)


def _work(B, msg, address, private):
    def one(chk):
        try:
            return (chk[0], bool(check_one(chk, address)))
        except Exception as e:  # noqa: BLE001
            B.log("freeze_check_error", check=chk[0], error=type(e).__name__)
            return (chk[0], None)
    with ThreadPoolExecutor(max_workers=len(CHECKS)) as pool:   # L1: the 3 checks run together
        results = list(pool.map(one, CHECKS))
    GB.send(B, msg, report(address, results), private, "command:/freeze")


def run(B, msg, rest, private):
    m = mode()
    if m not in ("admins", "public") or (m == "admins" and not B.is_privileged(msg)):
        return False
    kind, address = classify(rest)
    if kind == "secret":
        GB.delete(B, msg, private, "freeze_check_secret_paste")
        B.log("freeze_check_secret_refused", private=private)
        GB.send(B, msg, "\U0001F6D1 STOP. That looks like a seed phrase or private key. I deleted it if I could. "
                "Never share it with anyone, not even a bot. Freeze Check only needs a PUBLIC 0x address.",
                private, "command:/freeze", reply=False)
        return True
    uid = (msg.get("from") or {}).get("id")
    if kind == "empty":
        GB.send(B, msg, prompt_text(), private, "command:/freeze")
        return True
    if kind == "tx":   # L4
        if private:
            dm_waiting.restore(uid, KEY)
        GB.send(B, msg, ICON + " That's a transaction link, not a wallet address. Send the PUBLIC 0x wallet address you want checked.",
                private, "command:/freeze")
        return True
    if kind == "solana":
        if private:
            dm_waiting.restore(uid, KEY)
        GB.send(B, msg, ICON + " That looks like a Solana address. This check covers Ethereum and Base 0x addresses only.",
                private, "command:/freeze")
        return True
    if kind != "address":
        if private:
            dm_waiting.restore(uid, KEY)
        if not COOL.hit("bad:%s" % uid, 5):
            GB.send(B, msg, ICON + " That doesn't look like an Ethereum / Base address. Send one PUBLIC address that starts with 0x.",
                    private, "command:/freeze")
        return True
    if COOL.hit("u:%s" % uid, float(cfg().get("user_cooldown_seconds", 20))) and not B.is_privileged(msg):
        if private:
            dm_waiting.restore(uid, KEY, 600)
        GB.send(B, msg, "\u23F3 One check at a time, please. Try again in a few seconds.", private, "freeze_check_cooldown")
        return True
    if not JOBS.try_start(_work, (B, msg, address, private), sync=SYNC):
        if private:
            dm_waiting.restore(uid, KEY)
        GB.send(B, msg, ICON + " Freeze Check is busy right now. Please try again in a minute.", private, "freeze_check_busy")
    return True
