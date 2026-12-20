"""Shared safety helpers for Phase 12B EVM wallet safety (/sweeper, /approvals).

  * Secret-paste Stop! guard (64-hex private keys with/without 0x, 12/24-word seed
    phrases incl. comma-separated, JSON key arrays, Solana base58 keys).
    When the guard fires, the input is NEVER echoed, logged, or stored.
  * Strict 0x + 40 hex EVM address validation, Solana-address hint, chain parsing.
  * EIP-55 checksum verification (pure-stdlib Keccak-256) with a mixed-case warning.
  * Banned-word masking for attacker-controlled on-chain strings (token/NFT names).
"""

import re
from datetime import datetime
from zoneinfo import ZoneInfo

PT_TZ = ZoneInfo("America/Los_Angeles")
NFA_LINE = ("Read-only safety check. Not financial advice (NFA) — always double-check on the block "
            "explorer before acting. Not affiliated with Costco Wholesale. 🛡️🐈")

SECRET_WARNING = (
    "🛑 STOP! That looks like a private key or seed phrase. 🚨\n\n"
    "1. Delete that message from the chat right now. 🧹\n"
    "2. NEVER paste a private key or seed phrase anywhere — not here, not in any chat, not on any website. 🔒\n"
    "3. If it was ever shared or pasted online, treat that wallet as exposed and move your funds to a "
    "brand-new wallet with a brand-new seed phrase. 🏃\n"
    "4. For these checks you only need your PUBLIC wallet address (it starts with 0x and has 42 characters). ✅\n\n"
    "⚠️ Watch out for anyone who DMs you offering to \"recover\" funds — that is almost always a second trap. 🙅\n\n"
    + NFA_LINE
)

MAX_INPUT_CHARS = 400

BANNED_WORDS = ["scam", "rug", "avoid", "doxxed", "fraud", "zero minimum holding threshold"]
AI_GIVEAWAYS = ["delve", "tapestry", "game-changer", "game changer", "in conclusion",
                "it's important to note", "navigate the", "landscape of"]
_BANNED_WORD_RE = re.compile(r"(?i)(?:scam\w*|rug(?:s|ged|pull\w*)?|avoid\w*|doxxed|fraud\w*|zero minimum holding threshold)")
_EMOJI_RE = re.compile(
    "[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F000-\U0001F2FF\U00002B00-\U00002BFF\U00002300-\U000023FF]")

EVM_ADDR_RE = re.compile(r"^0x[0-9a-fA-F]{40}$")
_HEX_KEY_RE = re.compile(r"(?<![0-9A-Za-z])(?:0x)?([0-9a-fA-F]{64}|[0-9a-fA-F]{128})(?![0-9A-Za-z])")
_JSON_ARRAY_RE = re.compile(r"\[(?:\s*\d{1,3}\s*,){11,63}\s*\d{1,3}\s*\]")
_SEED_KEYWORD_RE = re.compile(r"(?i)\b(seed\s*phrase|seed|private\s*key|secret\s*key|recovery\s*phrase|mnemonic|keypair)\b")
_B58_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_B58_MAP = {c: i for i, c in enumerate(_B58_ALPHABET)}

CHAINS = {
    "1": {"name": "Ethereum", "key": "eth", "explorer": "https://etherscan.io/address/",
          "revoke": "https://revoke.cash/address/{addr}?chainId=1",
          "rpcs": ["https://ethereum-rpc.publicnode.com", "https://1rpc.io/eth", "https://rpc.flashbots.net"]},
    "8453": {"name": "Base", "key": "base", "explorer": "https://basescan.org/address/",
             "revoke": "https://revoke.cash/address/{addr}?chainId=8453",
             "rpcs": ["https://base-rpc.publicnode.com", "https://mainnet.base.org", "https://1rpc.io/base"]},
    "56": {"name": "BSC", "key": "bsc", "explorer": "https://bscscan.com/address/",
           "revoke": "https://revoke.cash/address/{addr}?chainId=56",
           "rpcs": ["https://bsc-rpc.publicnode.com", "https://bsc-dataseed.bnbchain.org", "https://1rpc.io/bnb"]},
    "42161": {"name": "Arbitrum", "key": "arb", "explorer": "https://arbiscan.io/address/",
              "revoke": "https://revoke.cash/address/{addr}?chainId=42161",
              "rpcs": ["https://arbitrum-one-rpc.publicnode.com", "https://arb1.arbitrum.io/rpc", "https://1rpc.io/arb"]},
}
CHAIN_ORDER = ["1", "8453", "56", "42161"]
_CHAIN_ALIASES = {
    "eth": "1", "ethereum": "1", "mainnet": "1", "1": "1", "erc20": "1",
    "base": "8453", "8453": "8453",
    "bsc": "56", "bnb": "56", "binance": "56", "bnbchain": "56", "56": "56", "bep20": "56",
    "arb": "42161", "arbitrum": "42161", "arbitrumone": "42161", "42161": "42161",
    "all": "all",
}


def now_pt_str():
    return datetime.now(PT_TZ).strftime("%b %d, %Y %I:%M %p %Z")


def format_ts_pt(ts):
    try:
        ts = int(ts)
        if ts <= 0:
            return "unknown time"
        if ts > 10**12:
            ts //= 1000
        return datetime.fromtimestamp(ts, tz=PT_TZ).strftime("%b %d, %Y")
    except Exception:
        return "unknown time"


def short(addr, n=4):
    s = str(addr or "")
    return s if len(s) <= n * 2 + 3 else f"{s[: n + 2]}…{s[-n:]}"


def _b58decode_len(t):
    if not re.fullmatch(r"[1-9A-HJ-NP-Za-km-z]+", t or ""):
        return -1
    num = 0
    for ch in t:
        num = num * 58 + _B58_MAP[ch]
    raw = num.to_bytes((num.bit_length() + 7) // 8, "big") if num else b""
    return len(t) - len(t.lstrip("1")) + len(raw)


def _strip_command(text):
    s = str(text or "").strip()
    if s.startswith("/"):
        parts = s.split(None, 1)
        s = parts[1].strip() if len(parts) > 1 else ""
    return s


def _tokens(text):
    return [w for w in re.split(r"[\s,;]+", text or "") if w]


def _mnemonic_like(text, min_words):
    words = _tokens(text)
    if len(words) < min_words:
        return False
    alpha = [w for w in words if re.fullmatch(r"[A-Za-z]{2,10}", w)]
    return len(alpha) >= min_words and len(alpha) >= 0.8 * len(words)


def looks_like_secret(text):
    """True if input looks like a private key, seed phrase or keypair. Never echo input if True."""
    body = _strip_command(text)
    if not body:
        return False
    if _JSON_ARRAY_RE.search(body):
        return True
    if _HEX_KEY_RE.search(body):
        return True
    if _SEED_KEYWORD_RE.search(body):
        rest = _SEED_KEYWORD_RE.sub(" ", body)
        if _mnemonic_like(rest, 6) or _HEX_KEY_RE.search(rest):
            return True
        for t in _tokens(rest):
            if 86 <= len(t) <= 90 and _b58decode_len(t) == 64:
                return True
    if _mnemonic_like(body, 12):
        return True
    for t in _tokens(body):
        if 86 <= len(t) <= 90 and _b58decode_len(t) == 64:
            return True
    return False


# ---------------------------------------------------------------- Keccak-256 (EIP-55)
_KECCAK_RC = [
    0x0000000000000001, 0x0000000000008082, 0x800000000000808A, 0x8000000080008000,
    0x000000000000808B, 0x0000000080000001, 0x8000000080008081, 0x8000000000008009,
    0x000000000000008A, 0x0000000000000088, 0x0000000080008009, 0x000000008000000A,
    0x000000008000808B, 0x800000000000008B, 0x8000000000008089, 0x8000000000008003,
    0x8000000000008002, 0x8000000000000080, 0x000000000000800A, 0x800000008000000A,
    0x8000000080008081, 0x8000000000008080, 0x0000000080000001, 0x8000000080008008,
]
_KECCAK_ROT = [[0, 36, 3, 41, 18], [1, 44, 10, 45, 2], [62, 6, 43, 15, 61],
               [28, 55, 25, 21, 56], [27, 20, 39, 8, 14]]
_M64 = (1 << 64) - 1


def _rotl(x, n):
    return ((x << n) | (x >> (64 - n))) & _M64 if n else x


def _keccak_f(st):
    for rc in _KECCAK_RC:
        c = [st[x][0] ^ st[x][1] ^ st[x][2] ^ st[x][3] ^ st[x][4] for x in range(5)]
        d = [c[(x - 1) % 5] ^ _rotl(c[(x + 1) % 5], 1) for x in range(5)]
        for x in range(5):
            for y in range(5):
                st[x][y] ^= d[x]
        b = [[0] * 5 for _ in range(5)]
        for x in range(5):
            for y in range(5):
                b[y][(2 * x + 3 * y) % 5] = _rotl(st[x][y], _KECCAK_ROT[x][y])
        for x in range(5):
            for y in range(5):
                st[x][y] = b[x][y] ^ ((~b[(x + 1) % 5][y]) & b[(x + 2) % 5][y] & _M64)
        st[0][0] ^= rc
    return st


def keccak256(data):
    rate = 136
    data = bytearray(data)
    data.append(0x01)
    while len(data) % rate != 0:
        data.append(0)
    data[-1] |= 0x80
    st = [[0] * 5 for _ in range(5)]
    for off in range(0, len(data), rate):
        blk = data[off: off + rate]
        for i in range(rate // 8):
            st[i % 5][i // 5] ^= int.from_bytes(blk[i * 8: i * 8 + 8], "little")
        _keccak_f(st)
    out = b"".join(st[i % 5][i // 5].to_bytes(8, "little") for i in range(rate // 8))
    return out[:32]


def to_checksum_address(addr):
    a = str(addr).lower().replace("0x", "")
    h = keccak256(a.encode("ascii")).hex()
    return "0x" + "".join(ch.upper() if ch.isalpha() and int(h[i], 16) >= 8 else ch for i, ch in enumerate(a))


def checksum_status(addr):
    """'ok' (valid checksum, or all one case), or 'bad' (mixed case with wrong checksum)."""
    body = addr[2:]
    if body == body.lower() or body == body.upper():
        return "ok"
    return "ok" if to_checksum_address(addr) == addr else "bad"


# ---------------------------------------------------------------- input parsing
def parse_wallet_input(raw, allow_chain=False):
    """Parse '/cmd <0xWallet> [chain]'.

    Returns dict: status in {ok, secret, empty, too_long, invalid, solana, bad_chain},
    wallet (checksummed, only if ok), chain ('all' or chain id), notes.
    The raw input is never returned for 'secret'.
    """
    s = str(raw or "")
    if len(s) > MAX_INPUT_CHARS:
        if looks_like_secret(s):
            return {"status": "secret"}
        return {"status": "too_long"}
    if looks_like_secret(s):
        return {"status": "secret"}
    body = _strip_command(s)
    if not body:
        return {"status": "empty"}

    # Explorer links are fine: pull the address out of etherscan-style URLs.
    m = re.search(r"(?i)/(?:address|token)/((?:0x)?[0-9a-fA-F]{40})(?=$|[/?#\s])", body)
    if m:
        rest_words = [t for t in body.split() if m.group(1) not in t]
        body = m.group(1) + " " + " ".join(rest_words)

    toks = body.split()
    addr_tok = toks[0].strip(" ,;.")
    rest = toks[1:]
    notes = []

    if not EVM_ADDR_RE.match(addr_tok) and re.fullmatch(r"[0-9a-fA-F]{40}", addr_tok):
        addr_tok = "0x" + addr_tok
        notes.append("ℹ️ Added the missing 0x prefix.")

    if not EVM_ADDR_RE.match(addr_tok):
        if re.fullmatch(r"[1-9A-HJ-NP-Za-km-z]{32,44}", addr_tok) and _b58decode_len(addr_tok) == 32:
            return {"status": "solana"}
        if re.fullmatch(r"(?i)0x[0-9a-f]*", addr_tok) and len(addr_tok) != 42:
            return {"status": "invalid", "reason": f"it has {len(addr_tok)} characters, but an EVM address is 0x + 40 hex characters (42 total)"}
        return {"status": "invalid", "reason": "it is not a 0x address with 40 hex characters"}

    chain = "all"
    if rest:
        if not allow_chain:
            extra = rest[0].lower().strip(" ,;.")
            if extra in _CHAIN_ALIASES and _CHAIN_ALIASES[extra] != "all":
                notes.append("ℹ️ /sweeper always checks all four chains, so the extra chain word was ignored.")
        else:
            c = rest[0].lower().strip(" ,;.")
            if len(rest) > 1 or c not in _CHAIN_ALIASES:
                return {"status": "bad_chain", "wallet": to_checksum_address(addr_tok)}
            chain = _CHAIN_ALIASES[c]

    if checksum_status(addr_tok) == "bad":
        notes.append("⚠️ The mixed-case checksum on this address doesn't match (EIP-55). "
                     "Double-check you copied the right address — it may have a typo.")
    return {"status": "ok", "wallet": to_checksum_address(addr_tok), "chain": chain, "notes": notes}


def find_banned_words(text):
    low = re.sub(r"\s+", " ", str(text or "").lower())
    return [w for w in BANNED_WORDS + AI_GIVEAWAYS if w in low]


def mask_banned_words(text):
    s = str(text or "")
    return _BANNED_WORD_RE.sub(lambda m: m.group(0)[0] + "*" * (len(m.group(0)) - 1), s)


def sanitize_untrusted_text(text, max_len=32, fallback="?"):
    """Sanitize attacker-controlled token/NFT names & symbols from APIs."""
    s = str(text if text is not None else "").strip()
    if not s:
        return fallback
    s = re.sub(r"(?i)(https?://|www\.|t\.me/|\.(?:com|xyz|io|net|app|org)\b)\S*", "[link]", s)
    s = s.replace("@", "").replace(chr(96), "'").replace("<", "(").replace(">", ")")
    s = re.sub(r"[\x00-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2066-\u2069]", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    if _HEX_KEY_RE.search(s):
        return "[hidden]"
    s = mask_banned_words(s)
    if len(s) > max_len:
        s = s[: max_len - 1] + "…"
    return s or fallback


def count_emojis(text):
    return len(_EMOJI_RE.findall(str(text or "")))


def safe_addr(a):
    """Return a checksummed 0x address if valid, else None (used on API-returned addresses)."""
    s = str(a or "").strip()
    return to_checksum_address(s) if EVM_ADDR_RE.match(s) else None
