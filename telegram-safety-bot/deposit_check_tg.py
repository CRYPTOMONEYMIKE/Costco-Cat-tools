#!/usr/bin/env python3
"""/depositcheck Deposit Network Check for the Costco Cat group (Dec 30 2026).

Beginner helper before sending crypto to an exchange or another wallet.
/depositcheck
/depositcheck xrp | xlm | atom | usdt | usdc | eth | sol | btc
/depositcheck <public address>
Tells the member which address shape they pasted, warns when one shape is used on
several networks, and reminds them about a memo or destination tag when the coin
often needs one. Fully offline: no network calls, stores no member data.
It does not look up a live deposit page, and it does not say an address is safe.
Moderation: this tool never exempts anything from moderation (mod_input_ok is always False).
Config: config.json -> "deposit_check": {"mode": "off|admins|public", "user_cooldown_seconds": 10}.
"""
import json
import math
import os
import re
import sys

import guided_base as GB

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = "depositcheck"
CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 10}
LIMITS = {"user_cooldown_seconds": (0.0, 3600.0)}
MOD_EXEMPT = False
RUN_ON_OPEN = False
COMMANDS = ("depositcheck",)
MENU_BUTTON = {"text": "\U0001F4E5 Deposit Network Check", "callback_data": "depositcheck:open"}
ICON = "\U0001F4E5"
NFA = "NFA \u00B7 DYOR \U0001F431\U0001F6E1\uFE0F"
JOBS = GB.Jobs(max_running=2, max_waiting=6)
COOL = GB.Cooldown()
SYNC = False

USAGE = (
    ICON + " Deposit Network Check\n\n"
    "Before you send crypto to an exchange or another wallet, check the network.\n"
    "Send a coin name, or paste the public deposit address.\n"
    "Examples: /depositcheck xrp\n"
    "/depositcheck usdt\n\n"
    "Never paste a seed phrase or private key.\n"
    "This does not open a deposit page and does not say an address is safe.\n\n" + NFA
)

CHECKLIST = [
    "Use the network named on the deposit page you opened yourself.",
    "The same address shape can be used on more than one network. The shape alone does not prove the network.",
    "If the deposit page shows a memo, destination tag, or comment, copy it exactly.",
    "Send a small test amount first when the deposit page allows it.",
    "If a deposit is missing, contact the exchange only through its official app or website.",
    "Anyone who offers to recover a missing deposit for a fee, or asks for your seed phrase, is a scammer.",
]

COINS = {
    "xrp": (
        "XRP",
        "Exchanges often use one shared XRP address and a destination tag to know which account to credit.",
        "If the deposit page shows a destination tag, copy it exactly. A missing tag can leave the deposit uncredited.",
    ),
    "xlm": (
        "Stellar (XLM)",
        "Exchanges often use one shared Stellar address and a memo to know which account to credit.",
        "If the deposit page shows a memo, copy it exactly. A missing memo can leave the deposit uncredited.",
    ),
    "atom": (
        "Cosmos (ATOM)",
        "Some exchange deposits for ATOM ask for a memo next to the address.",
        "If the deposit page shows a memo, copy it exactly.",
    ),
    "usdt": (
        "USDT",
        "USDT exists on several networks, including Ethereum, Tron, Solana and others.",
        "Pick the same network the receiving deposit page names. A matching token name is not enough.",
    ),
    "usdc": (
        "USDC",
        "USDC exists on several networks, including Ethereum, Solana, Base and others.",
        "Pick the same network the receiving deposit page names. A matching token name is not enough.",
    ),
    "eth": (
        "ETH",
        "An address that starts with 0x is used on Ethereum and on other networks such as Base, Arbitrum, BNB Chain and Polygon.",
        "Match the network named on the deposit page. The 0x shape does not tell you which network it is.",
    ),
    "sol": (
        "SOL",
        "A Solana address is usually 32 to 44 letters and numbers, and it does not start with 0x.",
        "Still match the network named on the deposit page, and check the whole address, not just the start and end.",
    ),
    "btc": (
        "BTC",
        "Bitcoin addresses can start with 1, 3, or bc1.",
        "Use the Bitcoin network the deposit page names. Do not send BTC to an address made for another network.",
    ),
}

ALIASES = {
    "ripple": "xrp",
    "stellar": "xlm",
    "cosmos": "atom",
    "tether": "usdt",
    "ethereum": "eth",
    "solana": "sol",
    "bitcoin": "btc",
}

B58 = set("123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz")


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            top = json.load(f)
        section = top.get("deposit_check") if isinstance(top, dict) else None
        if isinstance(section, dict):
            c.update(section)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("deposit_check config read failed: %s\n" % type(e).__name__)
    for key, (lo, hi) in LIMITS.items():
        v = c.get(key)
        ok = isinstance(v, (int, float)) and not isinstance(v, bool)
        try:
            ok = ok and math.isfinite(v)
        except OverflowError:
            ok = False
        c[key] = DEFAULTS[key] if not ok else min(hi, max(lo, float(v)))
    return c


def mode():
    return str(cfg().get("mode", "off")).lower()


def is_on():
    return mode() == "public"


def handles(cmd):
    return cmd in COMMANDS and mode() in ("admins", "public")


def prompt_text():
    return USAGE


def redact_for_log(text):
    s = str(text or "")
    m = re.match(r"^\s*/depositcheck(?:@\w+)?(?:\s+(.*))?$", s, re.I | re.S)
    if not m:
        return None
    rest = (m.group(1) or "").strip()
    if not rest:
        return None
    return "/depositcheck [input not logged]"


def mod_input_ok(rest):
    return False


def _checklist():
    lines = [ICON + " Deposit Network Check", "", "Before you send:"]
    for i, item in enumerate(CHECKLIST, 1):
        lines.append("%d. %s" % (i, item))
    lines += ["", "Send a coin name or a public deposit address for a more specific note.",
              "Examples: /depositcheck xrp    /depositcheck usdt", "", NFA]
    return "\n".join(lines)


def _coin(name):
    title, fact, tip = COINS[name]
    lines = [ICON + " Deposit Network Check", "", title, fact, tip, "", "Before you send:"]
    for i, item in enumerate(CHECKLIST, 1):
        lines.append("%d. %s" % (i, item))
    lines += ["", "This does not open a deposit page. Use the network and memo shown there.", "", NFA]
    return "\n".join(lines)


def _b58decode(s, alphabet):
    n = 0
    for ch in s:
        i = alphabet.find(ch)
        if i < 0:
            return None
        n = n * 58 + i
    raw = n.to_bytes((n.bit_length() + 7) // 8, "big") if n else b""
    pad = 0
    for ch in s:
        if ch == alphabet[0]:
            pad += 1
        else:
            break
    return b"\x00" * pad + raw


def _b58check_ok(s, alphabet):
    import hashlib
    raw = _b58decode(s, alphabet)
    if raw is None or len(raw) < 5:
        return False
    payload, chk = raw[:-4], raw[-4:]
    return hashlib.sha256(hashlib.sha256(payload).digest()).digest()[:4] == chk


_BECH32 = "qpzry9x8gf2tvdw0s3jn54khce6mua7l"


def _bech32_ok(addr):
    if any(ord(c) < 33 or ord(c) > 126 for c in addr):
        return False
    if addr.lower() != addr and addr.upper() != addr:
        return False
    addr = addr.lower()
    pos = addr.rfind("1")
    if pos < 1 or pos + 7 > len(addr) or len(addr) > 90:
        return False
    data = []
    for c in addr[pos + 1:]:
        i = _BECH32.find(c)
        if i < 0:
            return False
        data.append(i)
    hrp = addr[:pos]
    values = [ord(x) >> 5 for x in hrp] + [0] + [ord(x) & 31 for x in hrp] + data
    gen = [0x3B6A57B2, 0x26508E6D, 0x1EA119FA, 0x3D4233DD, 0x2A1462B3]
    chk = 1
    for v in values:
        b = chk >> 25
        chk = ((chk & 0x1FFFFFF) << 5) ^ v
        for i in range(5):
            if (b >> i) & 1:
                chk ^= gen[i]
    return chk in (1, 0x2BC830A3)


def _crc16_xmodem(data):
    crc = 0
    for b in data:
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc


def _stellar_ok(addr):
    import base64
    if len(addr) != 56 or not addr.startswith("G"):
        return False
    if any(c not in "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567" for c in addr):
        return False
    try:
        raw = base64.b32decode(addr)
    except Exception:
        return False
    if len(raw) != 35:
        return False
    payload, chk = raw[:-2], raw[-2:]
    crc = _crc16_xmodem(payload)
    return chk == bytes([crc & 0xFF, crc >> 8])


# Keccak-256 (the original Keccak used by EIP-55, NOT NIST SHA3-256). Pure Python, no dependency.
_KECCAK_RC = (
    0x0000000000000001, 0x0000000000008082, 0x800000000000808A, 0x8000000080008000, 0x000000000000808B,
    0x0000000080000001, 0x8000000080008081, 0x8000000000008009, 0x000000000000008A, 0x0000000000000088,
    0x0000000080008009, 0x000000008000000A, 0x000000008000808B, 0x800000000000008B, 0x8000000000008089,
    0x8000000000008003, 0x8000000000008002, 0x8000000000000080, 0x000000000000800A, 0x800000008000000A,
    0x8000000080008081, 0x8000000000008080, 0x0000000080000001, 0x8000000080008008,
)
_KECCAK_ROT = (
    (0, 36, 3, 41, 18), (1, 44, 10, 45, 2), (62, 6, 43, 15, 61), (28, 55, 25, 21, 56), (27, 20, 39, 8, 14),
)
_MASK64 = (1 << 64) - 1


def _rotl64(x, n):
    n %= 64
    return ((x << n) | (x >> (64 - n))) & _MASK64 if n else x


def _keccak_f(st):
    for rc in _KECCAK_RC:
        c = [st[x][0] ^ st[x][1] ^ st[x][2] ^ st[x][3] ^ st[x][4] for x in range(5)]
        d = [c[(x - 1) % 5] ^ _rotl64(c[(x + 1) % 5], 1) for x in range(5)]
        for x in range(5):
            for y in range(5):
                st[x][y] ^= d[x]
        b = [[0] * 5 for _ in range(5)]
        for x in range(5):
            for y in range(5):
                b[y][(2 * x + 3 * y) % 5] = _rotl64(st[x][y], _KECCAK_ROT[x][y])
        for x in range(5):
            for y in range(5):
                st[x][y] = b[x][y] ^ ((~b[(x + 1) % 5][y]) & b[(x + 2) % 5][y])
        st[0][0] ^= rc
    return st


def _keccak256(data):
    rate = 136
    msg = bytearray(data)
    msg.append(0x01)
    while len(msg) % rate:
        msg.append(0x00)
    msg[-1] |= 0x80
    st = [[0] * 5 for _ in range(5)]
    for off in range(0, len(msg), rate):
        block = msg[off:off + rate]
        for i in range(rate // 8):
            st[i % 5][i // 5] ^= int.from_bytes(block[i * 8:i * 8 + 8], "little")
        _keccak_f(st)
    out = bytearray()
    for i in range(4):
        out += st[i % 5][i // 5].to_bytes(8, "little")
    return bytes(out)


def _eip55_ok(addr):
    """Fix-check M1: EIP-55 checksum uses Keccak-256 of the lowercase hex; compare the first 40 digest chars."""
    body = addr[2:]
    if len(body) != 40 or any(c not in "0123456789abcdefABCDEF" for c in body):
        return False
    if body == body.lower() or body == body.upper():
        return True
    digest = _keccak256(body.lower().encode("ascii")).hex()
    for ch, d in zip(body, digest[:40], strict=True):
        if ch.isalpha() and ch.isupper() != (int(d, 16) >= 8):
            return False
    return True


def _shape(addr):
    if re.fullmatch(r"0x[0-9a-fA-F]{40}", addr) and _eip55_ok(addr):
        return ("This looks like an EVM address (it starts with 0x).",
                "Ethereum, Base, Arbitrum, BNB Chain and Polygon can all use this shape. The shape does not name the network.")
    btc = addr
    if addr.upper() == addr and addr.upper().startswith("BC1"):
        btc = addr.lower()
    if btc.startswith("bc1") and _bech32_ok(btc):
        return ("This looks like a Bitcoin address.",
                "Use it only if the deposit page is for Bitcoin. Do not assume another coin can use it.")
    if re.fullmatch(r"[13][a-km-zA-HJ-NP-Z1-9]{25,34}", addr) and _b58check_ok(addr, "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"):
        return ("This looks like a Bitcoin address.",
                "Use it only if the deposit page is for Bitcoin. Do not assume another coin can use it.")
    xrp_alpha = "rpshnaf39wBUDNEGHJKLM4PQRST7VWXYZ2bcdeCg65jkm8oFqi1tuvAxyz"
    if addr.startswith("r") and 25 <= len(addr) <= 35 and _b58check_ok(addr, xrp_alpha):
        return ("This looks like an XRP address.",
                "If the deposit page also shows a destination tag, copy that tag exactly.")
    if _stellar_ok(addr):
        return ("This looks like a Stellar address.",
                "If the deposit page also shows a memo, copy that memo exactly.")
    if addr.lower().startswith("cosmos1") and _bech32_ok(addr):
        return ("This looks like a Cosmos address.",
                "If the deposit page also shows a memo, copy that memo exactly.")
    b58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
    if addr.startswith("T") and len(addr) == 34 and _b58check_ok(addr, b58):
        raw = _b58decode(addr, b58)
        if raw and raw[0] == 0x41:
            return ("This looks like a Tron address.",
                    "Tron is often used for USDT. Match the network named on the deposit page.")
    # Fix-check M2: Solana addresses can start with T, r, 1 or 3 (e.g. the Token Program and System Program).
    # Bitcoin, XRP and Tron were already checked above, so any remaining 32-44 char Base58 value that decodes to
    # 32 bytes is treated as Solana.
    if 32 <= len(addr) <= 44 and set(addr) <= set(b58) and not addr.startswith("0x"):
        raw = _b58decode(addr, b58)
        if raw is not None and len(raw) == 32:
            return ("This looks like a Solana address.",
                    "Use it only if the deposit page is for Solana. Check the whole address, not just the start and end.")
    return None


def answer(rest):
    text = str(rest or "").strip()
    if not text:
        return _checklist()
    parts = text.split()
    if len(parts) != 1:
        return ICON + " Send one coin name or one public deposit address.\n\n" + USAGE
    token = parts[0]
    key = ALIASES.get(token.lower(), token.lower())
    if key in COINS:
        return _coin(key)
    shape = _shape(token)
    if shape:
        lines = [ICON + " Deposit Network Check", "", shape[0], shape[1], "", "Before you send:"]
        for i, item in enumerate(CHECKLIST, 1):
            lines.append("%d. %s" % (i, item))
        lines += ["", "This is only a format check. It does not say the address is safe, and it does not look the address up.", "", NFA]
        return "\n".join(lines)
    return (ICON + " I could not tell what that is. Send a coin name such as xrp, xlm, atom, usdt, usdc, eth, sol or btc, "
            "or paste one public deposit address.\n\n" + NFA)


def _work(B, msg, rest, private):
    try:
        text = answer(rest)
    except Exception as e:  # noqa: BLE001
        B.log("deposit_check_error", error=type(e).__name__)
        text = ICON + " I couldn't do that check right now. Please try again.\n\n" + NFA
    GB.send(B, msg, text, private, "command:/depositcheck")


def _pasted_secret(rest):
    s = str(rest or "").strip()
    if not s:
        return False
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("deposit_check strict secret check failed: %s\n" % type(e).__name__)
    # Fix check M1: guided_base has no is_secret, and the old fallback treated any 12+ word text as a seed.
    # Use the BIP39 wordlist ratio check instead (never a plain word count).
    import bip39_ratio
    if bip39_ratio.bip39_ratio_secret(s):
        return True
    # key-shaped blobs, even if the strict checker itself could not be imported
    if re.search(r"(?<![0-9a-fA-Fx])(?:0x)?[0-9a-fA-F]{64}(?![0-9a-fA-F])", s):
        return True
    return bool(re.search(r"[1-9A-HJ-NP-Za-km-z]{64,90}", s))


def run_hash_notice(B, msg, private, kind):
    """Fix check v3 L4: a transaction hash / Sui address / Solana signature is not reported as a private key."""
    if kind == "ambiguous":
        # 0x + 64 hex can also be a private key export, so it is still deleted, but the wording explains why.
        GB.delete(B, msg, private, "deposit_check_keyshaped_paste")
        B.log("deposit_check_keyshaped_notice", private=private)
        text = ("That looks like a transaction hash or a Sui/Aptos address. Those are public, but they have the same "
                "shape as some private keys (0x plus 64 letters and numbers), so I deleted the message to be safe. "
                "If it really was a private key, never share it with anyone. " + 'Deposit Network Check only needs a coin name or a public deposit address.')
    else:
        B.log("deposit_check_public_tx_notice", private=private)
        text = ("That looks like a Solana transaction signature or a transaction link. Those are public, not a "
                "private key, so nothing was deleted. This tool does not look up transactions. " + 'Deposit Network Check only needs a coin name or a public deposit address.')
    GB.send(B, msg, text, private, "deposit_check_hash_notice")
    return True


def run_secret_refusal(B, msg, private):
    GB.delete(B, msg, private, "deposit_check_secret_paste")
    B.log("deposit_check_secret_refused", private=private)
    GB.send(B, msg, "STOP. That looks like a seed phrase or private key. I deleted it if I could. "
            "Never share it with anyone, not even a bot. Deposit Network Check only needs a coin name or a public address.",
            private, "deposit_check_secret_warning")
    return True


def run(B, msg, rest, private):
    m = mode()
    if m not in ("admins", "public") or (m == "admins" and not B.is_privileged(msg)):
        return False
    if rest and _pasted_secret(rest):
        try:
            import dm_secret_guard
            kind = dm_secret_guard.deposit_paste_kind(rest)
        except Exception:  # noqa: BLE001 - fail closed: treat as a secret
            kind = "secret"
        if kind in ("ambiguous", "public_tx"):
            return run_hash_notice(B, msg, private, kind)
        return run_secret_refusal(B, msg, private)
    uid = (msg.get("from") or {}).get("id")
    if COOL.hit("u:%s" % uid, float(cfg().get("user_cooldown_seconds", 10))) and not B.is_privileged(msg):
        if not COOL.hit("c:%s" % uid, float(cfg().get("user_cooldown_seconds", 10))):
            GB.send(B, msg, "One moment, please. Try again in a few seconds.", private, "deposit_check_cooldown")
        return True
    if not JOBS.try_start(_work, (B, msg, rest, private), sync=SYNC):
        GB.send(B, msg, ICON + " Deposit Network Check is busy right now. Please try again in a minute.", private,
                "deposit_check_busy")
    return True
