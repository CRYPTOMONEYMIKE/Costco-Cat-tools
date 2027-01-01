"""Central private-message secret guard (Dec 29 2026, Wallet Age / guided router review N1).

Runs at the very beginning of the bot's private-message handling, for new and edited messages, text and captions,
BEFORE guided tools, Bag Watch, the phishing checker and Watch Bot. It does not depend on Bag Watch being importable.
A message that looks like a seed phrase / private key (also "/cancel <seed phrase>" or any "/command <seed>") is
deleted and refused. The secret itself is never logged or echoed."""
import os
import re
import sys

# pass-2 review P2-N1: put the guards on sys.path ourselves instead of relying on other modules
for _d in (os.environ.get("PORTFOLIO_SCAN_DIR") or "/workspace/tools/portfolio-scan",
           os.environ.get("SAME_DEV_DIR") or "/workspace/tools/same-dev"):
    if _d not in sys.path:
        sys.path.insert(0, _d)

_CMD = re.compile(r"^/[A-Za-z_]+(?:@\w+)?\s*")

SECRET_TEXT = ("\U0001F6D1 STOP. That looks like a seed phrase or private key. I deleted it if I could. "
               "Never share it with anyone, not even a bot. If you pasted it anywhere online, move your funds to a new wallet.")  # noqa: S105  # nosec B105 - warning text


def _strict_secret(text):
    try:
        from pscan import inputs as I
        return I.parse_input(str(text)[:20000]).get("kind") == "secret"
    except Exception:  # noqa: BLE001 - fall back to the shared guard, then fail closed on long word lists
        try:
            from samedev import secret_guard
            return bool(secret_guard.is_secret(str(text)[:20000]))
        except Exception:  # noqa: BLE001 - last resort: key-shaped blobs, plus the BIP39 wordlist ratio
            return _last_resort(str(text)) or _bip39_fallback(str(text))


def _last_resort(text):
    t = text.strip()
    if re.search(r"\[", t) and len(re.findall(r"\b\d{1,3}\b", t)) >= 32:
        return True
    if re.search(r"[1-9A-HJ-NP-Za-km-z]{64,90}", t):
        return True
    # Fix check v3 L9: the old "run of 12 words of 3-8 letters" rule flagged ordinary sentences as seeds.
    # Real seed phrases are caught by _bip39_fallback (BIP39 wordlist ratio) instead.
    if re.search(r"(?<![0-9a-fA-Fx])(?:0x)?[0-9a-fA-F]{64}(?![0-9a-fA-F])", t):
        return True
    return False


def _bip39_fallback(text):
    """Fix check v3 L9: when neither pscan nor samedev can be imported, still catch real seed phrases by the
    BIP39 wordlist ratio (bip39_ratio reads the wordlist file directly). Never a plain word count."""
    try:
        import bip39_ratio
        return bip39_ratio.bip39_ratio_secret(text)
    except Exception:  # noqa: BLE001
        return False


_FREEZE_CMD = re.compile(r"^/(?:freeze|freezecheck)(?:@(\w+))?\s+(\S+)\s*$", re.I)
_TX_LINK = re.compile(r"^https://(?:www\.)?(?:etherscan\.io|basescan\.org)/tx/0x[0-9a-fA-F]{64}/?(?:#[A-Za-z0-9_-]*)?$", re.I)
BOT_USERNAME = "CostcopussycatCCAT_bot"


def _freeze_tx_link(msg):
    """P5-L1: an exact official Etherscan/Basescan transaction link sent with /freeze, /freezecheck, or as the reply to a
    pending /freeze prompt, is not a private key. Text messages only; bare 64-hex strings are still blocked."""
    if msg.get("caption") is not None and not msg.get("text"):
        return False
    v = str(msg.get("text") or "").strip()
    if not v:
        return False
    # P6-M1 follow-up: U+FF0E, U+3002 and U+FF61 are read as dots by browsers; map only those to "." before matching.
    v = v.translate({0xFF0E: ".", 0x3002: ".", 0xFF61: "."})
    m = _FREEZE_CMD.match(v)
    if m:
        if m.group(1) and m.group(1).lower() != BOT_USERNAME.lower():
            return False
        return bool(_TX_LINK.match(m.group(2)))
    if v.startswith("/") or not _TX_LINK.match(v):
        return False
    try:
        import dm_waiting
        uid = (msg.get("from") or {}).get("id")
        return bool(uid) and dm_waiting.current(uid) == "freeze"
    except Exception:  # noqa: BLE001 - fail closed
        return False


_EXPLAIN_CMD = re.compile(r"^/(?:explaintx|txexplain)(?:@(\w+))?[ \t]+(\S+(?:[ \t]+\S+)?)[ \t]*$", re.I)


def _explaintx_input(msg, B):
    """Dec 30 2026 Transaction Explainer: ONE validated public tx signature / 0x hash / explorer tx link, sent with
    /explaintx or /txexplain (or as the reply to a pending /explaintx prompt) by a member allowed to use the tool, is not
    a key. tx_explainer_tg.tx_shape_ok refuses Solana keypairs (ed25519 check) and bare 64-hex; a raw 0x hash that is not
    found on-chain is deleted by the tool itself. Text messages only. Fails closed."""
    if B is None or (msg.get("caption") is not None and not msg.get("text")):
        return False
    if (msg.get("chat") or {}).get("type") != "private":   # v2: private chats only; group /explaintx is button-only
        return False
    if msg.get("edit_date") is not None:   # v3 issue 5: edited messages are never processed by the explainer -> no exception
        return False
    v = str(msg.get("text") or "").strip().translate({0xFF0E: ".", 0x3002: ".", 0xFF61: "."})
    if not v or not v.isascii():
        return False
    try:
        import tx_explainer_tg
        if not tx_explainer_tg.allowed_user(B, msg):
            return False
        m = _EXPLAIN_CMD.match(v)
        if m:
            if m.group(1) and m.group(1).lower() != BOT_USERNAME.lower():
                return False
            return tx_explainer_tg.tx_shape_ok(m.group(2))
        if v.startswith("/") or (msg.get("chat") or {}).get("type") != "private":
            return False
        import dm_waiting
        uid = (msg.get("from") or {}).get("id")
        return bool(uid) and dm_waiting.current(uid) == "explaintx" and tx_explainer_tg.tx_shape_ok(v)
    except Exception:  # noqa: BLE001 - fail closed
        return False


# Fix check v3 L4 (Dec 30 2026): /lostdeposit and /depositcheck members often paste a transaction hash, a Solana
# signature or a Sui/Aptos address. Classify those apart from real seeds and private keys:
#   "secret"    -> seed phrase, byte-array key, bare 64-hex key, Solana keypair (ed25519 check), other key blobs
#   "ambiguous" -> 0x + 64 hex: an EVM tx hash or Sui/Aptos address, but also how some wallets export a private key.
#                  Cannot be told apart, so it is still deleted, with clearer wording.
#   "public_tx" -> a Solana signature that is NOT a keypair, or an explorer transaction link (public)
#   None        -> not key-shaped
_DEPOSIT_CMD = re.compile(r"^\s*/(?:lostdeposit|depositcheck)(?:@(\w+))?(?![A-Za-z0-9_])", re.I)
_HEX64_0X = re.compile(r"(?<![0-9a-fA-F])0x[0-9a-fA-F]{64}(?![0-9a-fA-F])", re.I)
_HEX64_BARE = re.compile(r"(?<![0-9a-fA-FxX])[0-9a-fA-F]{64}(?![0-9a-fA-F])")
_B58_BLOB = re.compile(r"[1-9A-HJ-NP-Za-km-z]{64,90}")
_TX_LINK_ANY = re.compile(r"https?://[^\s/]+/[^\s]*?(?:tx|transaction|txblock)/[^\s]+", re.I)
_B58_ALPHA = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def _b58decode(s):
    n = 0
    for ch in s:
        i = _B58_ALPHA.find(ch)
        if i < 0:
            return None
        n = n * 58 + i
    body = n.to_bytes((n.bit_length() + 7) // 8, "big") if n else b""
    return b"\x00" * (len(s) - len(s.lstrip("1"))) + body


def _is_sol_keypair(raw):
    """True when 64 bytes are an ed25519 keypair (a Solana private key). Fails closed (True)."""
    if len(raw) != 64:
        return False
    try:
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        pub = Ed25519PrivateKey.from_private_bytes(bytes(raw[:32])).public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        return pub == bytes(raw[32:])
    except Exception:  # noqa: BLE001
        return True


def deposit_paste_kind(text):
    s = str(text or "").strip()
    if not s:
        return None
    if _bip39_fallback(s):
        return "secret"
    if re.search(r"\[", s) and len(re.findall(r"\b\d{1,3}\b", s)) >= 32:
        return "secret"
    if _HEX64_BARE.search(s):
        return "secret"
    public = False
    for m in _B58_BLOB.finditer(s):
        if m.group(0)[0] in "xX" and s[:m.start()].endswith("0"):
            continue   # the hex part of a 0x value ("x" is a base58 character); judged by the 0x rules below
        raw = _b58decode(m.group(0))
        if raw is not None and len(raw) == 64 and not _is_sol_keypair(raw):
            public = True
        else:
            return "secret"
    if _TX_LINK_ANY.search(s) or re.search(r"https?://", s, re.I):
        # Links keep the existing guard behaviour (deleted as key-shaped): letting a link through to the group
        # would hand it to link moderation, which can ban the member.
        return "secret"
    if _HEX64_0X.search(s):
        return "ambiguous"
    if public:
        return "public_tx"
    if _strict_secret(s):
        return "secret"
    return None


def deposit_cmd_kind(msg):
    """For a /lostdeposit or /depositcheck message (text only), the deposit_paste_kind of its text; else None."""
    if msg.get("caption") is not None and not msg.get("text"):
        return None
    v = str(msg.get("text") or "")
    m = _DEPOSIT_CMD.match(v)
    if not m:
        return None
    if m.group(1) and m.group(1).lower() != BOT_USERNAME.lower():
        return None
    return deposit_paste_kind(v[m.end():])



# KEP-605 (Dec 30 2026): public Solana tx signatures pasted with /sandwichcheck, /mevcheck, /signdecoder, /decode,
# /copyaudit or /whaleaudit were deleted in the group (and refused in DM) as key-shaped secrets. A base58 value that
# decodes to exactly 64 bytes and is NOT an ed25519 keypair is a public signature. Only ONE such value (optionally
# after a sandwich-check mode word such as "tx"), or ONE Solana explorer /tx/ link holding one, right after one of
# these commands is let through; the command's own handler still refuses and deletes real secrets. Seed phrases,
# keypairs, hex keys, byte arrays and anything with extra text stay blocked. Text messages only. Fails closed.
_SIG_TOOL_CMD = re.compile(
    r"^/(?:sandwichcheck|mevcheck|signdecoder|decode|copyaudit|whaleaudit)(?:@(\w+))?\s+(\S+(?:\s+\S+)?)\s*$",
    re.I)
# Dec 31 2026 (KEP-591 follow-up): /nonceguard + a Solscan /tx/ link was deleted the same way (the tool itself answers
# "not a valid wallet address"), so it gets the same narrow exception. Members also paste the signature on the next line, wrapped in `backticks`,
# with a trailing sentence period, or separated by a non-breaking space. Normalise ONLY those wrappers before the
# same strict single-public-signature check; anything else is left untouched and stays blocked.
_SIG_MODE_WORDS = frozenset(("tx", "txn", "transaction", "sig", "signature"))
_SIG_TOOL_LINK = re.compile(
    r"^(?:https?://)?(?:www\.)?(?:solscan\.io|solana\.fm|explorer\.solana\.com)/tx/"
    r"([1-9A-HJ-NP-Za-km-z]{64,90})/?(?:\?cluster=[A-Za-z-]{1,20})?(?:#[A-Za-z]{1,40})?$", re.I)
# Dec 31 2026 fix check (Claude M1): the link tail allows ONLY ?cluster=<word> and a short letters-only tab fragment
# (e.g. #instructions), so nothing secret-sized can ride in a query string or fragment.
_SIG_TOOL_BARE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{64,90}$")


def _public_sol_signature(tok):
    raw = _b58decode(tok)
    return raw is not None and len(raw) == 64 and not _is_sol_keypair(raw)


def _unwrap_sig_arg(t):
    """Strip backticks and trailing .,!;: around ONE signature argument (nbsp is turned into a space by the caller;
    zero-width characters are NOT removed - the caller's isascii() check rejects them, which fails closed).

    Returns the cleaned text, or "" (not a public signature) when the wrapping is unbalanced. Only removes
    characters that can never be part of a base58 value or an explorer link, so keypairs stay keypairs."""
    t = t.strip()
    parts = t.split()
    if parts:
        # Dec 31 2026 fix check (Claude L1): links too; validation afterwards is unchanged and strict.
        parts[-1] = parts[-1].rstrip(".,!;:")
        t = " ".join(p for p in parts if p)
    if "`" in t:
        parts = t.split()
        if not parts:
            return ""
        last = parts[-1]
        if last.startswith("```") and last.endswith("```") and len(last) > 6:
            parts[-1] = last[3:-3]
        elif last.startswith("`") and last.endswith("`") and len(last) > 2:
            parts[-1] = last[1:-1]
        elif len(parts) >= 2 and parts[-2] == "`" and last.endswith("`") and len(last) > 1:
            parts[-2] = ""
            parts[-1] = last[:-1]
        else:
            return ""
        t = " ".join(p for p in parts if p)
        if "`" in t:
            return ""
        parts = t.split()
        if parts:
            parts[-1] = parts[-1].rstrip(".,!;:")   # `sig`. / `sig.` -> sig (fix check L1)
            t = " ".join(p for p in parts if p)
    return " ".join(t.split()).strip()


def public_tx_signature_arg(rest):
    """True when rest (text after one of the signature commands) is exactly one public Solana tx signature."""
    t = str(rest or "").strip().translate({0xFF0E: ".", 0x3002: ".", 0xFF61: "."})
    t = t.replace("\u00a0", " ").strip()   # nbsp pasted from phones / web pages counts as a space
    if not t or not t.isascii():
        return False
    t = _unwrap_sig_arg(t)
    if not t:
        return False
    parts = t.split()
    if len(parts) == 2:
        if parts[0].lower().strip(":") not in _SIG_MODE_WORDS:
            return False
        tok = parts[1]
    elif len(parts) == 1:
        tok = parts[0]
    else:
        return False
    m = _SIG_TOOL_LINK.match(tok)
    if m:
        # An explorer /tx/ link is public by nature; refuse only when it carries an actual keypair.
        # Dec 31 2026 fix check (Claude M1): fail closed - exempt only a real 64-byte non-keypair signature.
        return _public_sol_signature(m.group(1))
    if _SIG_TOOL_BARE.match(tok):
        return _public_sol_signature(tok)
    return False


# /nonceguard takes a PUBLIC wallet address. A Solscan /tx/ link pasted there is a public transaction, not a secret;
# the tool answers "not a valid Solana public wallet address". Only ONE explorer /tx/ link (not carrying a keypair) is
# let through. Bare base58 values after /nonceguard stay blocked, because a bare 64-byte value there may be a key.
_NONCE_TX_CMD = re.compile(r"^/nonceguard(?:@(\w+))?\s+(\S+)\s*$", re.I)


def _nonceguard_tx_link(msg):
    if msg.get("caption") is not None and not msg.get("text"):
        return False
    v = str(msg.get("text") or "").strip()
    m = _NONCE_TX_CMD.match(v)
    if not m:
        return False
    if m.group(1) and m.group(1).lower() != BOT_USERNAME.lower():
        return False
    tok = _unwrap_sig_arg(m.group(2).translate({0xFF0E: ".", 0x3002: ".", 0xFF61: "."}))
    if not tok or len(tok.split()) != 1:
        return False
    lm = _SIG_TOOL_LINK.match(tok)
    if not lm:
        return False
    # Dec 31 2026 fix check (Claude M1): fail closed - a truncated / padded key or any non-64-byte value stays blocked.
    return _public_sol_signature(lm.group(1))


_SIG_LINK_ANY = re.compile(
    r"(?i)(?:solscan\.io|solana\.fm|explorer\.solana\.com)/tx/([1-9A-HJ-NP-Za-km-z]{64,100})")


def _sig_link_not_public(msg):
    """Dec 31 2026 fix check (Claude M1): fail closed. A signature command (/nonceguard, /decode, ...) whose argument is
    an explorer /tx/ link holding a long base58 value that is NOT a real 64-byte non-keypair signature (a truncated or
    padded private key, say) is treated as a secret, because the general detector does not look inside links."""
    # round 2 L4: text AND caption, with the same full-width / ideographic dot normalisation as the exemptions
    for field in ("text", "caption"):
        v = str(msg.get(field) or "").strip().translate({0xFF0E: ".", 0x3002: ".", 0xFF61: "."})
        m = _NONCE_TX_CMD.match(v) or _SIG_TOOL_CMD.match(v)
        if not m:
            continue
        for val in _SIG_LINK_ANY.findall(m.group(2)):
            if not _public_sol_signature(val):
                return True
    return False


def _sig_tool_public_tx(msg):
    if msg.get("caption") is not None and not msg.get("text"):
        return False
    v = str(msg.get("text") or "").strip()
    if not v.startswith("/"):
        return False
    m = _SIG_TOOL_CMD.match(v)
    if not m:
        return False
    if m.group(1) and m.group(1).lower() != BOT_USERNAME.lower():
        return False
    return public_tx_signature_arg(m.group(2))

def looks_secret(msg, B=None):
    if _freeze_tx_link(msg):
        return False
    try:
        # Fix check v3 L4: let /lostdeposit and /depositcheck answer public tx signatures and key-shaped
        # 0x hashes / Sui addresses themselves (the tool deletes the ambiguous ones). Real secrets still stopped here.
        if deposit_cmd_kind(msg) in ("ambiguous", "public_tx"):
            return False
    except Exception:  # noqa: BLE001 - fail closed
        pass
    if B is not None and _explaintx_input(msg, B):
        return False
    try:
        # KEP-605: public Solana tx signatures given to /sandwichcheck /mevcheck /signdecoder /decode /copyaudit
        if _sig_tool_public_tx(msg):
            return False
    except Exception:  # noqa: BLE001 - fail closed
        pass
    try:
        if _nonceguard_tx_link(msg):
            return False
    except Exception:  # noqa: BLE001 - fail closed
        pass
    try:
        if _sig_link_not_public(msg):
            return True
    except Exception:  # noqa: BLE001 - fail closed
        return True
    for field in ("text", "caption"):
        v = str(msg.get(field) or "").strip()
        if not v:
            continue
        m = _CMD.match(v)
        body = v[m.end():] if m else v
        if body and _strict_secret(body):
            return True
        if len(v) > 20000 and len(v.split()) >= 12:
            return True
    return False


def guard(B, msg):
    """True if the message was a secret and was handled (deleted + warning sent)."""
    frm = msg.get("from") or {}
    if frm.get("is_bot") or not looks_secret(msg, B):
        return False
    chat_id = (msg.get("chat") or {}).get("id")
    try:
        if getattr(B, "DRY_RUN", False):
            B.log("WOULD_deleteMessage", why="dm_secret_paste", message_id=msg.get("message_id"))
        else:
            res = B.act("deleteMessage", "dm_secret_paste", chat_id=chat_id, message_id=int(msg.get("message_id")))
            if not (isinstance(res, dict) and res.get("ok")):
                B.log("dm_secret_delete_failed", message_id=msg.get("message_id"))
    except Exception:  # noqa: BLE001
        try:
            B.log("dm_secret_delete_failed", message_id=msg.get("message_id"))
        except Exception:  # noqa: BLE001  # nosec B110
            pass
    try:
        B.log("dm_secret_refused", user_id=frm.get("id"))
    except Exception:  # noqa: BLE001
        pass
    B.send(SECRET_TEXT, "private:secret", chat_id=chat_id)
    return True
