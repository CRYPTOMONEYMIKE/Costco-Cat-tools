"""Shared safety & crypto utilities for Phase 13A (/nftcheck).

Pure Python stdlib only:
  * Base58 encode / decode & Solana address validation
  * Ed25519 on-curve validation & Solana PDA derivation (Metaplex Token Metadata PDA)
  * Secret-paste detection (seed phrases, 64-byte base58 private keys, hex keys, JSON keypairs)
  * URL defanging so Telegram never turns drainer links clickable
  * Banned-word & AI-giveaway checks + attacker-controlled text masking
"""

import hashlib
import os
import re
import urllib.parse
from datetime import datetime
from zoneinfo import ZoneInfo

PT_TZ = ZoneInfo("America/Los_Angeles")
NFA_LINE = (
    "Read-only safety check. Not financial advice (NFA) — always verify on-chain before acting. "
    "Not affiliated with Costco Wholesale. 🛡️🐈"
)

SECRET_WARNING = (
    "🛑 Stop! That looks like a seed phrase or private key. "
    "NEVER paste a seed phrase or private key anywhere — not here, not in any chat, and not on any website. "
    "If you already pasted it in a public chat, move your funds to a brand-new wallet right away. 🚨"
)

BANNED_WORDS = [
    "scam",
    "rug",
    "avoid",
    "doxxed",
    "fraud",
    "zero minimum holding threshold",
]

AI_GIVEAWAYS = [
    "delve",
    "tapestry",
    "game-changer",
    "game changer",
    "in conclusion",
    "it's important to note",
    "navigate the",
    "landscape of",
]

_BANNED_WORD_RE = re.compile(
    r"(?i)(?:scam\w*|rug(?:s|ged|pull\w*)?|avoid\w*|doxxed|fraud\w*|zero minimum holding threshold)"
)

_B58_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_B58_MAP = {c: i for i, c in enumerate(_B58_ALPHABET)}
_B58_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]+$")

_HEX_KEY_RE = re.compile(r"(?<![0-9A-Za-z])(?:0x)?([0-9a-fA-F]{64}|[0-9a-fA-F]{128})(?![0-9A-Za-z])")
_JSON_ARRAY_RE = re.compile(r"\[(?:\s*\d{1,3}\s*,){31,63}\s*\d{1,3}\s*\]")
_SEED_KEYWORD_RE = re.compile(r"(?i)\b(seed\s*phrase|private\s*key|secret\s*key|recovery\s*phrase|mnemonic|keypair)\b")

# Ed25519 curve constants (field prime p = 2^255 - 19, curve parameter d = -121665 / 121666 mod p)
_ED25519_P = (1 << 255) - 19
_ED25519_D = (-121665 * pow(121666, _ED25519_P - 2, _ED25519_P)) % _ED25519_P

METAPLEX_METADATA_PROGRAM = "metaqbxxUerdq28cj1RbAWkYQm3ybzjb6a8bt518x1s"
TOKEN_PROGRAM_CLASSIC = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
TOKEN_PROGRAM_2022 = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"
SYSTEM_PROGRAM = "11111111111111111111111111111111"

# Common BIP39 words for standalone fallback if phase12a.safety isn't importable
_COMMON_SEED_WORDS = frozenset({
    "abandon", "ability", "able", "about", "above", "absent", "absorb", "abstract",
    "absurd", "abuse", "access", "accident", "account", "accuse", "achieve", "acid",
    "acoustic", "acquire", "across", "act", "action", "actor", "actual", "adapt",
    "add", "addict", "address", "adjust", "admit", "adult", "advance", "advice",
    "aerobic", "affair", "afford", "afraid", "again", "age", "agent", "agree",
    "ahead", "aim", "air", "airport", "aisle", "alarm", "album", "alcohol",
    "alert", "alien", "all", "alley", "allow", "almost", "alone", "alpha",
    "already", "also", "alter", "always", "amateur", "amazing", "among", "amount",
    "amused", "analyst", "anchor", "ancient", "anger", "angle", "angry", "animal",
    "ankle", "announce", "annual", "another", "answer", "antenna", "antique", "anxiety",
    "any", "apart", "apology", "appear", "apple", "approve", "april", "arch",
    "arctic", "area", "arena", "argue", "arm", "armed", "armor", "army",
    "around", "arrange", "arrest", "arrive", "arrow", "art", "artefact", "artist",
    "artwork", "ask", "aspect", "assault", "asset", "assist", "assume", "asthma",
    "athlete", "atom", "attack", "attend", "attitude", "attract", "auction", "audit",
    "august", "aunt", "author", "auto", "autumn", "average", "avocado", "avoid",
    "awake", "aware", "away", "awesome", "awful", "awkward", "axis", "baby",
    "bacon", "badge", "bag", "balance", "balcony", "ball", "bamboo", "banana",
    "banner", "bar", "barely", "bargain", "barrel", "base", "basic", "basket",
    "battle", "beach", "bean", "beauty", "because", "become", "beef", "before",
    "begin", "behave", "behind", "believe", "below", "belt", "bench", "benefit",
    "best", "betray", "better", "between", "beyond", "bicycle", "bid", "bike",
    "bind", "biology", "bird", "birth", "bitter", "black", "blade", "blame",
    "blanket", "blast", "bleak", "bless", "blind", "blood", "blossom", "blouse",
    "blue", "blur", "blush", "board", "boat", "body", "boil", "bomb",
    "bone", "bonus", "book", "boost", "border", "boring", "borrow", "boss",
    "bottom", "bounce", "box", "boy", "bracket", "brain", "brand", "brass",
    "brave", "bread", "breeze", "brick", "bridge", "brief", "bright", "bring",
    "brisk", "broccoli", "broken", "bronze", "broom", "brother", "brown", "brush",
    "bubble", "buddy", "budget", "buffalo", "build", "bulb", "bulk", "bullet",
    "bundle", "bunker", "burden", "burger", "burst", "bus", "business", "busy",
    "butter", "buyer", "buzz", "cabbage", "cabin", "cable", "cactus", "cage",
    "cake", "call", "calm", "camera", "camp", "can", "canal", "cancel",
    "candy", "cannon", "canoe", "canvas", "canyon", "capable", "capital", "captain",
    "car", "carbon", "card", "cargo", "carpet", "carry", "cart", "case",
    "cash", "casino", "castle", "casual", "cat", "catalog", "catch", "category",
    "cattle", "caught", "cause", "caution", "cave", "ceiling", "celery", "cement",
    "census", "century", "cereal", "certain", "chair", "chalk", "champion", "change",
    "chaos", "chapter", "charge", "chase", "chat", "cheap", "check", "cheese",
    "chef", "cherry", "chest", "chicken", "chief", "child", "chimney", "choice",
    "choose", "chronic", "chuckle", "chunk", "churn", "cigar", "cinnamon", "circle",
    "citizen", "city", "civil", "claim", "clap", "clarify", "claw", "clay",
    "clean", "clerk", "clever", "click", "client", "cliff", "climb", "clinic",
    "clip", "clock", "clog", "close", "cloth", "cloud", "clown", "club",
    "clump", "cluster", "clutch", "coach", "coast", "coconut", "code", "coffee",
    "coil", "coin", "collect", "color", "column", "combine", "come", "comfort",
    "comic", "common", "company", "concert", "conduct", "confirm", "congress", "connect",
    "consider", "control", "convince", "cook", "cool", "copper", "copy", "coral",
    "core", "corn", "correct", "cost", "cotton", "couch", "country", "couple",
    "course", "cousin", "cover", "coyote", "crack", "cradle", "craft", "cram",
    "crane", "crash", "crater", "crawl", "crazy", "cream", "credit", "creek",
    "crew", "cricket", "crime", "crisp", "critic", "crop", "cross", "crouch",
    "crowd", "crucial", "cruel", "cruise", "crumble", "crunch", "crush", "cry",
    "crystal", "cube", "culture", "cup", "cupboard", "curious", "current", "curtain",
    "curve", "cushion", "custom", "cute", "cycle", "zoo",
})


def now_pt_str():
    """Current timestamp formatted in Pacific Time (America/Los_Angeles)."""
    return datetime.now(PT_TZ).strftime("%b %d, %Y %I:%M %p %Z")


def b58decode(s):
    """Decode base58 string to bytes. Returns None on invalid input."""
    if not isinstance(s, str) or not s or not _B58_RE.match(s):
        return None
    n = 0
    for ch in s:
        n = n * 58 + _B58_MAP[ch]
    pad = 0
    for ch in s:
        if ch == "1":
            pad += 1
        else:
            break
    if n == 0:
        return b"\x00" * pad
    raw = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return (b"\x00" * pad) + raw


def b58encode(b):
    """Encode bytes to base58 string."""
    if not b:
        return ""
    n = int.from_bytes(b, "big")
    chars = []
    while n > 0:
        n, r = divmod(n, 58)
        chars.append(_B58_ALPHABET[r])
    pad = 0
    for byte in b:
        if byte == 0:
            pad += 1
        else:
            break
    return ("1" * pad) + "".join(reversed(chars))


def is_valid_solana_address(s):
    """True iff s is a valid 32-byte base58 Solana public key."""
    if not isinstance(s, str):
        return False
    s = s.strip()
    if not (32 <= len(s) <= 44):
        return False
    raw = b58decode(s)
    return raw is not None and len(raw) == 32


def short_addr(addr, n=4):
    """Shorten a Solana address for display (e.g., AbCd…WxYz)."""
    s = str(addr or "")
    if len(s) <= n * 2 + 2:
        return s
    return f"{s[:n]}…{s[-n:]}"


def is_on_ed25519_curve(pub_bytes):
    """Pure-Python Ed25519 compressed point decompression check.

    Returns True iff the 32 bytes decode to a valid point on the Ed25519 curve.
    Solana PDAs are specifically required to be OFF the Ed25519 curve.
    """
    if not isinstance(pub_bytes, (bytes, bytearray)) or len(pub_bytes) != 32:
        return False
    p = _ED25519_P
    d = _ED25519_D
    y = int.from_bytes(pub_bytes, "little") & ((1 << 255) - 1)
    if y >= p:
        return False
    y2 = (y * y) % p
    u = (y2 - 1) % p
    v = (d * y2 + 1) % p
    v3 = (v * v * v) % p
    v7 = (v3 * v3 * v) % p
    # Candidate x = u * v^3 * (u * v^7)^((p - 5) / 8) mod p
    x = (u * v3 * pow((u * v7) % p, (p - 5) // 8, p)) % p
    vx2 = (v * x * x) % p
    if vx2 == u:
        return True
    if vx2 == (-u) % p:
        return True
    return False


def find_program_address(seeds, program_id_bytes):
    """Pure-Python Solana Pubkey.find_program_address(seeds, program_id).

    Returns (pda_bytes, bump) or raises ValueError if no off-curve PDA exists.
    """
    if not isinstance(program_id_bytes, (bytes, bytearray)) or len(program_id_bytes) != 32:
        raise ValueError("program_id_bytes must be 32 bytes")
    prefix = b"".join(seeds)
    suffix = bytes(program_id_bytes) + b"ProgramDerivedAddress"
    for bump in range(255, -1, -1):
        digest = hashlib.sha256(prefix + bytes([bump]) + suffix).digest()
        if not is_on_ed25519_curve(digest):
            return digest, bump
    raise ValueError("Unable to find a viable program address nonce")


_METAPLEX_ID_BYTES = b58decode(METAPLEX_METADATA_PROGRAM)


def derive_metadata_pda(mint_str):
    """Derive the Metaplex Token Metadata PDA base58 string for a Solana NFT mint."""
    mint_bytes = b58decode(str(mint_str or "").strip())
    if mint_bytes is None or len(mint_bytes) != 32:
        raise ValueError("Invalid Solana mint address")
    pda_bytes, _bump = find_program_address(
        [b"metadata", _METAPLEX_ID_BYTES, mint_bytes],
        _METAPLEX_ID_BYTES,
    )
    return b58encode(pda_bytes)


def looks_like_secret(text, context="nftcheck"):
    """True if text looks like a seed phrase, Solana/EVM private key, or JSON keypair."""
    if not text:
        return False
    s = str(text).strip()
    if not s:
        return False
    # Delegate to phase12a.safety if available (includes full 2048-word BIP39 list)
    try:
        from phase12a.safety import looks_like_secret as _p12_secret
        if _p12_secret(s, context=context):
            return True
    except Exception:
        pass

    # Strip leading /command
    body = re.sub(r"^/[A-Za-z0-9_@]+\s*", "", s).strip()
    if not body:
        return False

    # JSON byte array keypair ([12, 34, ..., 56])
    if _JSON_ARRAY_RE.search(body):
        return True

    # 64-char or 128-char hex private key
    if _HEX_KEY_RE.search(body):
        return True

    # Base58 64-byte Solana private key (~86-90 chars)
    for tok in re.split(r"[\s,;]+", body):
        if 80 <= len(tok) <= 95 and _B58_RE.match(tok):
            raw = b58decode(tok)
            if raw is not None and len(raw) == 64:
                return True

    # Seed phrase: 12..24 lowercase words (with optional commas/numbering)
    words = re.findall(r"[a-z]+", body.lower())
    if len(words) >= 12:
        if _SEED_KEYWORD_RE.search(body):
            return True
        if len(words) in (12, 15, 18, 21, 24):
            alpha_only = re.sub(r"[\d.,;:\-)\s]+", " ", body.lower()).strip()
            if alpha_only and all(w.isalpha() for w in alpha_only.split()):
                hits = sum(1 for w in words if w in _COMMON_SEED_WORDS)
                if hits >= 6 or (hits >= 3 and len(words) in (12, 24)):
                    return True
    return False


def mask_banned_words(text):
    """Mask standing-rule banned words so attacker-controlled metadata can never inject them."""
    if not text:
        return ""
    return _BANNED_WORD_RE.sub("[flagged]", str(text))


def defang_url(url):
    """Defang a URL or domain so Telegram will NOT render it as a clickable link."""
    s = str(url or "").strip()
    if not s:
        return ""
    # Handle protocol
    low = s.lower()
    if low.startswith("https://"):
        prefix = "hxxps://"
        rest = s[8:]
    elif low.startswith("http://"):
        prefix = "hxxp://"
        rest = s[7:]
    elif low.startswith("hxxps://") or low.startswith("hxxp://"):
        prefix = ""
        rest = s
    else:
        prefix = ""
        rest = s

    # Split host from path/query
    slash = rest.find("/")
    if slash == -1:
        host, tail = rest, ""
    else:
        host, tail = rest[:slash], rest[slash:]
    host_defanged = host.replace(".", "[.]")
    # Also defang dots in tail if tail looks like a domain redirect
    return f"{prefix}{host_defanged}{tail}"


def sanitize_display_text(text, max_len=80):
    """Clean untrusted NFT name/description for safe display in Telegram."""
    if not text:
        return ""
    s = re.sub(r"[\x00-\x1f\x7f]+", " ", str(text))
    s = re.sub(r"\s+", " ", s).strip()
    s = mask_banned_words(s)
    # Defang any URLs/domains embedded inside display text
    s = re.sub(r"(?i)https?://", lambda m: "hxxps://" if m.group(0).lower().startswith("https") else "hxxp://", s)
    s = re.sub(
        r"\b([a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?)\.(com|io|xyz|fun|fan|top|net|org|app|gg|me|co|site|online|vip|click|cfd|claim|gift|ai|sol|link|pro|info|biz|live|club|shop|win|finance|exchange|trade|network|money|cash|drop|mint|dev|pages|workers|vercel|netlify)\b",
        r"\1[.]\2",
        s,
        flags=re.I,
    )
    if len(s) > max_len:
        s = s[: max_len - 1].rstrip() + "…"
    return s
