#!/usr/bin/env python3
"""/safescan (alias /tokenscan) Token Safety Scanner for the Costco Cat group (Dec 30 2026).

One deep, plain-English safety report for a token contract address. Solana first, EVM (Ethereum, Base, BSC and the
other GoPlus chains) too. Verdict first, then the details:
  - mint and freeze authority (live Solana RPC, RugCheck as backup), Token-2022 traps (reuses safety_tools.trap_info)
  - LP burned or locked (RugCheck markets, liquidity-weighted; GoPlus LP holders on EVM)
  - top-10 holder share (pools and lockers left out) and dev / creator wallet share
  - token age, liquidity, market cap, 24h volume and buys/sells (DexScreener)
  - honeypot and buy/sell tax on EVM (honeypot.is sell simulation + GoPlus)
  - website and socials listed
  - a red-flag list and a 0-100 score: five 20-point checks with the /score bands (High 15-20, Mid 8-14, Low 0-7)
    and the 65 / 40 verdict cutoffs, adapted to safety checks.
Read-only. Free public sources only (no Helius, no paid keys). Results are cached per address, each source is paced,
every source has a timeout, and the whole scan has a deadline, so a slow source shows as "unknown", never as "safe".
Overlap note: /scan (safety_tools) stays the 4-pillar launch scan with the scorecard image and /rugscore stays the quick
RugCheck grade; this tool is the long-form checklist that puts every safety fact in one message.
Label-safe: no @ mentions, no clickable links except the two verify lines, banned words never reach the group.
Config: config.json -> "token_scanner": {"mode": "off|admins|public", "user_cooldown_seconds": 30, "cache_seconds": 300}.
"""
import json
import math
import os
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import dm_waiting
import guided_base as GB

HERE = os.path.dirname(os.path.abspath(__file__))
SD_DIR = os.environ.get("SAME_DEV_DIR") or os.path.join(os.path.dirname(HERE), "tools", "same-dev")
if SD_DIR not in sys.path:
    sys.path.insert(0, SD_DIR)

KEY = "safescan"
SECTION = "token_scanner"
CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 30, "cache_seconds": 300}
LIMITS = {"user_cooldown_seconds": (0.0, 3600.0), "cache_seconds": (30.0, 3600.0)}
MOD_EXEMPT = False   # group moderation uses mod_input_ok() below (one raw address only)
RUN_ON_OPEN = False
COMMANDS = ("safescan", "tokenscan")
MENU_BUTTON = {"text": "\U0001F6E1\uFE0F Token Safety Scanner", "callback_data": "safescan:open"}
ICON = "\U0001F6E1\uFE0F"
NFA = "\u26A0\uFE0F Not financial advice. A good score is not a buy signal. DYOR \U0001F431"
MAX_TEXT = 3900          # Telegram hard limit is 4096; leave room
SCAN_DEADLINE = 28.0     # whole scan, seconds
SRC_TIMEOUT = 14.0       # one HTTP source, seconds
SYNC = False
JOBS = GB.Jobs(max_running=2, max_waiting=4)
COOL = GB.Cooldown()
LOG_CMD_RE = GB.cmd_re(COMMANDS)

SOL_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")
EVM_RE = re.compile(r"^0x[0-9a-fA-F]{40}$")
BANNED = re.compile(r"(?i)\b(scam\w*|rug|rugs|rugged|rugpull\w*|fraud\w*|paid shill\w*|avoid\w*)\b")
DEAD_EVM = {"0x0000000000000000000000000000000000000000", "0x000000000000000000000000000000000000dead",
            "0xdead000000000000000042069420694206942069"}
POOL_TYPES = {"AMM", "LOCKER", "LP", "POOL", "BURN"}
# Big regulated stablecoins keep mint/freeze on purpose. Exact contract addresses only (lookalikes get no pass).
KNOWN_ISSUER_TOKENS = {
    "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v": "USDC",
    "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCecSn6U8NB": "USDT",
    "2b1kV6DkPAnxd5ixfnxCpjxmKwqjjaYmCZfHsFu24GXo": "PYUSD",
    "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48": "USDC",
    "0xdac17f958d2ee523a2206206994597c13d831ec7": "USDT",
    "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913": "USDC",
}
OWNER_ONLY_POWERS = {"is_mintable", "is_blacklisted", "transfer_pausable", "slippage_modifiable",
                     "personal_slippage_modifiable", "trading_cooldown"}
# RugCheck risks already covered by our own checks (not repeated in the flag lists)
RC_COVERED = re.compile(r"(?i)mutable metadata|freeze authority|mint authority|top 10 holders|single holder|"
                        r"large amount of lp unlocked|low liquidity")
COPYCAT = re.compile(r"(?i)copycat")
CAP_REASONS = {45: "tokens under 6 hours old can't score higher yet", 5: "RugCheck marks it drained / dead", 10: "honeypot", 30: "you can't sell your whole bag",
               35: "freeze authority is on", 50: "mint authority is on", 60: "tokens under a day old can't score higher yet"}
# Kepler #2 review fixes (Dec 30 2026): every cap now carries its own reason (several caps share a number).
R_UNKNOWN_BOTH = "mint and freeze authority couldn't be read, and unknown never counts as safe"
R_UNKNOWN_FREEZE = "freeze authority couldn't be read, so it could still be on"
R_UNKNOWN_MINT = "mint authority couldn't be read, so it could still be on"
R_UNKNOWN_EVM = "the contract checks couldn't be loaded, and unknown never counts as safe"
R_T22 = "Token-2022 trap: the creator keeps control of your tokens"
R_T22_DELEGATE = "Token-2022 trap: a permanent delegate can move or burn tokens in any wallet"
R_T22_NOSEND = "Token-2022 trap: the token can't be sent or sold"
R_EVM_CONTROL = "the owner can change balances or has hidden / take-back control of the contract"
R_EVM_CLOSED = "the contract code is closed source, so the safety checks can't really see inside it"
R_EVM_MINT = "the owner can still mint more tokens"
R_EVM_SELFDESTRUCT = "the contract can self-destruct"
R_LOW_LIQ = "liquidity is under $2K"
# Kepler #2 v2 fix check (Dec 30 2026)
R_TAX_50 = "buy/sell tax or transfer fee is 50% or more: you'd lose half or more on every sell"
R_TAX_25 = "buy/sell tax or transfer fee is over 25%"
R_TAX_10 = "buy/sell tax or transfer fee is over 10%"
R_OWNER_POWERS_2 = "the owner can still change the rules (2 or more of: change the tax, pause trading, blacklist, upgrade the code)"
R_OWNER_POWERS_1 = "the owner can still change the rules (change the tax, pause trading, blacklist or upgrade the code)"
R_LP_UNLOCKED = "under 50% of the liquidity is locked on a normal pool, so most of it could be pulled"
# Kepler #2 v3 fix check (Dec 30 2026)
R_PROXY_ADMIN = "the proxy admin can still upgrade the code (swap in a honeypot, a new tax or new mint powers)"
R_PROXY_UNKNOWN = "it's an upgradeable proxy and the proxy admin couldn't be read, so the code could still be swapped"
R_UNKNOWN_SELL = "sellability couldn't be checked (no sell test), and unknown never counts as safe"
UNKNOWN_CAPS = {R_UNKNOWN_BOTH, R_UNKNOWN_FREEZE, R_UNKNOWN_MINT, R_UNKNOWN_EVM, R_UNKNOWN_SELL}
# L2: readable names for failed sources
SOURCE_NAMES = {"rc": "RugCheck", "dex": "DexScreener", "acct": "Solana RPC", "traps": "Token-2022 check",
                "hp": "honeypot.is", "evm": "DexScreener/GoPlus", "goplus": "GoPlus"}
# L5: DexScreener chain slugs we can link to
DEX_SLUGS = {"ethereum", "base", "bsc", "arbitrum", "polygon", "optimism", "avalanche", "solana"}
# L6: anything Telegram could turn into a link (domain-like text, t.me, www., http)
URLISH = re.compile(r"(?i)(?:https?://|www\.)\S*|[\w-]+(?:\.[a-z][\w-]*)+(?:/\S*)?")
# L7: only the pump.fun bonding curve itself (PumpSwap AMM pools are "pump_fun_amm")
CURVE_TYPES = {"pump_fun"}
# M4: concentrated-liquidity pool types (many LP positions are normal there)
CONCENTRATED_RE = re.compile(r"(?i)clmm|dlmm|whirlpool|^orca$")
# L3: pool / locker tags on EVM holders (short words matched as whole words only, so "Help" isn't "lp")
EVM_POOL_TAG = re.compile(r"(?i)uniswap|pancake|aerodrome|sushi|locker|\b(?:pool|lp|burn|null)\b")
MAX_BODY = 12_000_000
HONEYPOT_CHAINS = {"ethereum": "1", "bsc": "56", "base": "8453"}
CHAIN_WORDS = {"eth": "ethereum", "ethereum": "ethereum", "base": "base", "bsc": "bsc", "bnb": "bsc",
               "arb": "arbitrum", "arbitrum": "arbitrum", "polygon": "polygon", "matic": "polygon",
               "op": "optimism", "optimism": "optimism", "avax": "avalanche", "avalanche": "avalanche",
               "sol": "solana", "solana": "solana"}
LINK_RES = (
    re.compile(r"^https?://(?:www\.)?dexscreener\.com/([a-z0-9]+)/([1-9A-HJ-NP-Za-km-z]{32,44}|0x[0-9a-fA-F]{40})/?(?:\?.*)?$"),
    re.compile(r"^https?://(?:www\.)?(?:rugcheck\.xyz/tokens|solscan\.io/token|birdeye\.so/token|pump\.fun/coin|explorer\.solana\.com/address|solana\.fm/address)/([1-9A-HJ-NP-Za-km-z]{32,44})/?(?:\?.*)?$"),
    re.compile(r"^https?://(?:www\.)?(etherscan\.io|basescan\.org|bscscan\.com|arbiscan\.io|polygonscan\.com)/(?:token|address)/(0x[0-9a-fA-F]{40})/?(?:[?#].*)?$"),
)
EXPLORER_CHAIN = {"etherscan.io": "ethereum", "basescan.org": "base", "bscscan.com": "bsc", "arbiscan.io": "arbitrum",
                  "polygonscan.com": "polygon"}

# ---------------- test hooks ----------------
HTTP_IMPL = None      # (url, timeout) -> (status_code, parsed_json_or_None)
SOURCES = {}          # name -> callable; tests replace fetchers here (see _src)

# M7: EIP-1967 proxy slots (and the older ZeppelinOS slots), read with eth_getStorageAt on public read-only RPCs
SLOT_1967_IMPL = "0x360894a13ba1a3210667c828492db98dca3e2076cc3735a920a3ca505d382bbc"
SLOT_1967_ADMIN = "0xb53127684a568b3173ae13b9f8a6016e243e63b6e8ee1178d6a717850b5d6103"
SLOT_1967_BEACON = "0xa3f0ad74e5423aebfd80d3ef4346578335a9a72aeaee59ff6cb3582b35133d50"
SLOT_ZEP_IMPL = "0x7050c9e0f4ca769c69bd3a8ef740bc37934f8e2c036e5a723fd8ee048ed3f8c3"
SLOT_ZEP_ADMIN = "0x10d6a54a4754c8869d6886b5f5d7fbfa5b4522237ea5c60d11bc4e7a1ff9390b"
SEL_OWNER = "0x8da5cb5b"
EVM_RPCS = {
    "ethereum": ("https://ethereum-rpc.publicnode.com", "https://eth.drpc.org", "https://1rpc.io/eth"),
    "base": ("https://base-rpc.publicnode.com", "https://mainnet.base.org", "https://1rpc.io/base"),
    "bsc": ("https://bsc-rpc.publicnode.com", "https://bsc-dataseed.bnbchain.org", "https://1rpc.io/bnb"),
    "polygon": ("https://polygon-bor-rpc.publicnode.com", "https://polygon-rpc.com", "https://1rpc.io/matic"),
    "arbitrum": ("https://arbitrum-one-rpc.publicnode.com", "https://arb1.arbitrum.io/rpc", "https://1rpc.io/arb"),
    "optimism": ("https://optimism-rpc.publicnode.com", "https://mainnet.optimism.io", "https://1rpc.io/op"),
    "avalanche": ("https://avalanche-c-chain-rpc.publicnode.com", "https://api.avax.network/ext/bc/C/rpc"),
    "fantom": ("https://fantom-rpc.publicnode.com", "https://rpc.ftm.tools"),
    "linea": ("https://linea-rpc.publicnode.com", "https://rpc.linea.build"),
    "blast": ("https://blast-rpc.publicnode.com", "https://rpc.blast.io"),
    "scroll": ("https://scroll-rpc.publicnode.com", "https://rpc.scroll.io"),
}
RPC_IMPL = None       # tests replace the JSON-RPC POST here
PROXY_TIMEOUT = 6.0
CLOCK = time.time


def _st():
    import safety_tools
    return safety_tools


# ---------------- config ----------------
def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            top = json.load(f)
        section = top.get(SECTION) if isinstance(top, dict) else None
        if isinstance(section, dict):
            c.update(section)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("token_scanner config read failed: %s\n" % type(e).__name__)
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
    return (ICON + " Token Safety Scanner\n\n"
            "Send the token's contract address (CA). Solana or 0x (Ethereum, Base, BSC...).\n"
            "You can also paste a DexScreener, RugCheck, Solscan or Etherscan token link.\n\n"
            "I check mint & freeze powers, LP lock, top holders, dev wallet, age, liquidity, taxes, honeypot and socials, "
            "then give a plain-English verdict and a 0-100 score.\n\n"
            "Never send your seed phrase or private key. A contract address is public and safe to share.")


# ---------------- small helpers ----------------
def fnum(x, d=None):
    try:
        if x is None or x == "" or isinstance(x, bool):
            return d
        v = float(x)
        return v if math.isfinite(v) else d
    except (TypeError, ValueError):
        return d


def usd(x):
    v = fnum(x)
    if v is None:
        return "n/a"
    a = abs(v)
    for div, suf in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if a >= div:
            return "$%.2f%s" % (v / div, suf)
    if 0 < a < 0.01:
        return "under $0.01"   # L11: no scientific notation like $1.413e-05
    return "$%.2f" % v if a >= 1 else "$%.4g" % v


def pct(x, nd=1):
    v = fnum(x)
    return "n/a" if v is None else ("%." + str(nd) + "f%%") % v


def short(a, n=4):
    a = str(a or "")
    return a if len(a) <= 2 * n + 1 else "%s\u2026%s" % (a[:n], a[-n:])


def age_text(seconds):
    s = fnum(seconds)
    if s is None or s < 0:
        return "unknown"
    d = s / 86400.0
    if d < 1:
        h = s / 3600.0
        return "%d min" % max(1, int(s / 60)) if h < 1 else "%.0f h" % h
    if d < 60:
        return "%d days" % int(d)
    if d < 730:
        return "%d months" % int(d / 30.4)
    return "%.1f years" % (d / 365.25)


def clean(s):
    """Banned words never reach the group (RugCheck risk names can contain them)."""
    return BANNED.sub("danger", str(s or ""))


def ptime():
    """L1: BC local time with its real zone label (never a hard-coded "PT")."""
    try:
        import datetime as _dt
        from zoneinfo import ZoneInfo
        dt = _dt.datetime.fromtimestamp(CLOCK(), ZoneInfo("America/Vancouver"))
        return dt.strftime("%-I:%M %p ") + (dt.tzname() or "MST")   # real zone label (BC is on MST, UTC-7, in tzdata 2026f)
    except Exception:  # noqa: BLE001
        return time.strftime("%-I:%M %p", time.localtime(CLOCK())) + " MST"


def label_safe(s):
    """L6: token names/symbols are labels only: drop anything Telegram could make clickable."""
    t = URLISH.sub("", str(s or "")).replace("@", "")
    return re.sub(r"\s{2,}", " ", t).strip()


# ---------------- HTTP: pacing, timeouts ----------------
class Pacer:
    """Minimum gap between calls to one host, shared by all threads. Waits at most max_wait, else says busy."""

    def __init__(self, gap, max_wait=4.0):
        self.gap, self.max_wait = gap, max_wait
        self._next = 0.0
        self._lock = threading.Lock()

    def slot(self):
        with self._lock:
            now = time.monotonic()
            start = max(now, self._next)
            if start - now > self.max_wait:
                return False
            self._next = start + self.gap
        if start > now:
            time.sleep(start - now)
        return True


PACERS = {"api.rugcheck.xyz": Pacer(0.7), "api.honeypot.is": Pacer(0.5), "api.dexscreener.com": Pacer(0.25),
          "api.gopluslabs.io": Pacer(0.5)}
UA = {"User-Agent": "CostcoCatBot/token-scanner (+https://costcocat.com)", "Accept": "application/json"}


def http_json(url, timeout=SRC_TIMEOUT):
    """(status, json or None). Never raises. status 0 = network error/timeout, -1 = paced out (busy)."""
    host = url.split("/")[2] if "://" in url else ""
    p = PACERS.get(host)
    if p is not None and not p.slot():
        return -1, None
    if HTTP_IMPL is not None:
        try:
            return HTTP_IMPL(url, timeout)
        except Exception:  # noqa: BLE001
            return 0, None
    try:
        import requests
        r = requests.get(url, headers=UA, timeout=timeout, stream=True)
        try:
            if r.status_code != 200:
                return r.status_code, None
            cl = fnum(r.headers.get("Content-Length"))
            if cl is not None and cl > MAX_BODY:
                return 413, None
            buf = bytearray()
            for chunk in r.iter_content(65536):
                buf += chunk
                if len(buf) > MAX_BODY:
                    return 413, None
            return 200, json.loads(bytes(buf))
        finally:
            r.close()
    except Exception:  # noqa: BLE001
        return 0, None


# ---------------- cache ----------------
_CACHE = {}
_CACHE_LOCK = threading.Lock()


def cache_get(key):
    ttl = float(cfg().get("cache_seconds", 300))
    with _CACHE_LOCK:
        e = _CACHE.get(key)
        if e and CLOCK() - e[0] < ttl:
            return e[1]
    return None


def cache_put(key, val):
    with _CACHE_LOCK:
        _CACHE[key] = (CLOCK(), val)
        if len(_CACHE) > 300:
            for k in sorted(_CACHE, key=lambda k: _CACHE[k][0])[:150]:
                _CACHE.pop(k, None)


def cache_clear():
    with _CACHE_LOCK:
        _CACHE.clear()


# ---------------- input ----------------
def is_secret(text):
    s = str(text or "").strip()
    if not s:
        return False
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("token_scanner strict secret check failed: %s\n" % type(e).__name__)
    try:
        from samedev import secret_guard
        return bool(secret_guard.is_secret(s[:20000])) or len(s) > 20000
    except Exception:  # noqa: BLE001 - fail closed
        return len(s.split()) >= 12 or len(s) >= 80


_B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def _b58_is_32(a):
    n = 0
    for ch in a:
        i = _B58.find(ch)
        if i < 0:
            return False
        n = n * 58 + i
    lead = len(a) - len(a.lstrip("1"))
    return lead + (n.bit_length() + 7) // 8 == 32


def valid_sol(a):
    if not SOL_RE.match(a or ""):
        return False
    try:
        return bool(_st().valid_pubkey(a))
    except Exception:  # noqa: BLE001 - L8: no fail-open; fall back to a local base58 32-byte check
        return _b58_is_32(a)


def parse_input(rest):
    """-> (kind, address, chain_hint, note). kind: empty | secret | sol | evm | ccat | tx | bad."""
    t = str(rest or "").strip().translate({0xFF0E: ".", 0x3002: ".", 0xFF61: "."})
    note = None
    if not t:
        return "empty", None, None, None
    if is_secret(t):
        return "secret", None, None, None
    parts = t.split()
    if len(parts) > 2:
        return "bad", None, None, "Send just one contract address."
    tok = parts[0].strip("<>()[]'\"")
    hint = CHAIN_WORDS.get(parts[1].lower()) if len(parts) == 2 else None
    if len(parts) == 2 and hint is None:
        return "bad", None, None, "Send one contract address, optionally followed by a chain like base or bsc."
    if tok.lower() in ("$ccat", "ccat"):
        return "ccat", None, "solana", None
    if re.match(r"(?i)^https?://", tok):
        if re.search(r"(?i)/tx/", tok):
            return "tx", None, None, "That's a transaction link, not a token. Send the token's contract address."
        for i, rx in enumerate(LINK_RES):
            m = rx.match(tok)
            if not m:
                continue
            if i == 0:
                chain, addr = m.group(1).lower(), m.group(2)
                hint = hint or ("solana" if chain == "solana" else chain)
                note = "dexlink:" + chain
            elif i == 1:
                addr = m.group(1)
                hint = "solana"
            else:
                addr = m.group(2)
                hint = hint or EXPLORER_CHAIN.get(m.group(1).lower())
            tok = addr
            break
        else:
            return "bad", None, None, "I can read DexScreener, RugCheck, Solscan, Birdeye, pump.fun and Etherscan-style token links. Or just paste the address."
    if EVM_RE.match(tok):
        if hint == "solana":
            hint = None
        return "evm", tok, hint, note
    if valid_sol(tok):
        return "sol", tok, "solana", note
    if SOL_RE.match(tok) or tok.lower().startswith("0x"):
        return "bad", None, None, "That address isn't valid (a character is missing or wrong). Copy it again from the chart or explorer."
    return "bad", None, None, "That doesn't look like a contract address. Solana addresses are 32-44 letters/numbers; EVM ones start with 0x."


def mod_input_ok(rest):
    """Group moderation exemption: exactly one raw public address (no links, no extra text)."""
    t = str(rest or "")
    m = re.fullmatch(r"[ \t]+(\S+)[ \t]*", t)
    if not m or not t.isascii():
        return False
    tok = m.group(1)
    return bool(EVM_RE.match(tok)) or valid_sol(tok)


def redact_for_log(text):
    s = str(text or "")
    m = LOG_CMD_RE.match(s)
    if not m:
        return None
    rest = s[m.end():]
    return ("/" + COMMANDS[0] + " [redacted potential secret]") if is_secret(rest) else None


# ---------------- sources ----------------
def _src(name, fn):
    return SOURCES.get(name, fn)


def fetch_rugcheck(mint):
    """Slim RugCheck report: dict, {"missing": True} for an unknown token (404 only), or None when RugCheck failed."""
    st, d = http_json("https://api.rugcheck.xyz/v1/tokens/%s/report" % mint)
    if st == 404:   # M6: only 404 means "no such token"; 400 ("unable to generate report") is RugCheck failing
        return {"missing": True}
    if st != 200 or not isinstance(d, dict):
        return None
    return slim_rugcheck(d)


def slim_rugcheck(d):
    tok = d.get("token") or {}
    dec = int(fnum(tok.get("decimals"), 0) or 0)
    supply = fnum(tok.get("supply"))
    ka = d.get("knownAccounts") or {}
    creator = d.get("creator") or ""
    holders = []
    for h in (d.get("topHolders") or [])[:40]:
        if not isinstance(h, dict):
            continue
        info = ka.get(h.get("owner")) or ka.get(h.get("address")) or {}
        typ = str(info.get("type") or "").upper()
        if creator and h.get("owner") == creator:
            typ = typ or "CREATOR"
        holders.append({"pct": fnum(h.get("pct"), 0) or 0.0, "owner": h.get("owner") or "", "type": typ,
                        "insider": bool(h.get("insider"))})
    markets = []
    for m in (d.get("markets") or [])[:20]:
        lp = (m or {}).get("lp") or {}
        val = (fnum(lp.get("quoteUSD"), 0) or 0) + (fnum(lp.get("baseUSD"), 0) or 0)
        markets.append({"type": str((m or {}).get("marketType") or ""), "locked_pct": fnum(lp.get("lpLockedPct"), 0) or 0.0,
                        "usd": val})
    cpct = None
    cb = fnum(d.get("creatorBalance"))
    if cb is not None and supply and creator:
        cpct = 100.0 * cb / supply
    risks = []
    for r in (d.get("risks") or [])[:15]:
        if isinstance(r, dict) and r.get("name"):
            risks.append({"name": str(r.get("name"))[:80], "level": str(r.get("level") or "").lower(),
                          "desc": str(r.get("description") or "")[:140]})
    meta = d.get("tokenMeta") or {}
    ver = d.get("verification") or {}
    lpad = d.get("launchpad") or {}
    return {"name": str(meta.get("name") or "")[:40], "symbol": str(meta.get("symbol") or "")[:20],
            "mint_authority": tok.get("mintAuthority"), "freeze_authority": tok.get("freezeAuthority"),
            # L9: RugCheck sends null for a renounced authority; a missing key / token object is NOT renounced
            "mint_authority_read": isinstance(d.get("token"), dict) and "mintAuthority" in tok,
            "freeze_authority_read": isinstance(d.get("token"), dict) and "freezeAuthority" in tok,
            "mutable": meta.get("mutable"), "supply": supply, "decimals": dec, "creator": creator,
            "creator_pct": cpct, "holders": holders, "markets": markets, "risks": risks,
            "total_holders": int(fnum(d.get("totalHolders"), 0) or 0) or None,
            "lp_providers": int(fnum(d.get("totalLPProviders"), 0) or 0),
            "insiders_detected": int(fnum(d.get("graphInsidersDetected"), 0) or 0),
            "flagged_dead": bool(d.get("rugged")), "detected_at": d.get("detectedAt"),
            "launchpad": str(lpad.get("name") or "")[:30], "jup_verified": bool(ver.get("jup_verified")),
            "transfer_fee_pct": fnum((d.get("transferFee") or {}).get("pct"), 0) or 0.0,
            "token_program": d.get("tokenProgram") or ""}


def _dex_says_missing(addr):
    """True only when DexScreener really answered with no pairs (not when it failed)."""
    st, d = http_json("https://api.dexscreener.com/latest/dex/tokens/%s" % addr)
    return st == 200 and isinstance(d, dict) and not d.get("pairs")


def fetch_dex(addr):
    """DexScreener summary, {"missing": True} when it answered "no pairs", or None when it failed (M1)."""
    try:
        d = _st().dex_token(addr)
    except Exception:  # noqa: BLE001
        d = None
    if d:
        return d
    return {"missing": True} if _dex_says_missing(addr) else None


def fetch_dex_pair(chain, pair):
    """A DexScreener link can point at a pair; return its base token address."""
    st, d = http_json("https://api.dexscreener.com/latest/dex/pairs/%s/%s" % (chain, pair))
    pairs = (d or {}).get("pairs") if isinstance(d, dict) else None
    if st != 200 or not pairs:
        return None
    return ((pairs[0] or {}).get("baseToken") or {}).get("address")


def fetch_mint_account(mint):
    try:
        return _st().mint_account(mint)
    except Exception:  # noqa: BLE001
        return None


def fetch_traps(mint):
    """trap_info plus the mint/freeze authorities it actually read (H1: auth_read only when both were read)."""
    try:
        st = _st()
        t = st.trap_info(mint)
    except Exception:  # noqa: BLE001
        return None
    if not isinstance(t, dict):
        return None
    t = dict(t, auth_read=False)
    try:
        a = st.mint_account(mint)   # cached: the same read trap_info just used
    except Exception:  # noqa: BLE001
        a = None
    info = (a or {}).get("info") if isinstance(a, dict) else None
    if isinstance(a, dict) and a.get("type") == "mint" and isinstance(info, dict) \
            and "mintAuthority" in info and "freezeAuthority" in info:
        t.update(auth_read=True, mint_authority=info.get("mintAuthority"), freeze_authority=info.get("freezeAuthority"))
    return t


def _goplus_says_missing(chain_num, addr):
    st, d = http_json("https://api.gopluslabs.io/api/v1/token_security/%s?contract_addresses=%s" % (chain_num, addr.lower()))
    return st == 200 and isinstance(d, dict) and str(d.get("code")) == "1" and not d.get("result")


def fetch_evm(addr):
    """DexScreener + GoPlus with chain probing (reuses safety_tools.evm_scan_info).
    M1: dex_missing / gp_missing are set only when the source really answered "not found"."""
    try:
        st = _st()
        ev = st.evm_scan_info(addr)
    except Exception:  # noqa: BLE001
        return None
    if not isinstance(ev, dict):
        return None
    ev = dict(ev)
    if not ev.get("dex"):
        ev["dex_missing"] = _dex_says_missing(addr)
    if not ev.get("gp"):
        num = st.EVM_CHAIN_IDS.get((ev.get("chain_id") or "").lower()) or st.EVM_CHAIN_IDS.get("ethereum")
        ev["gp_missing"] = bool(num) and _goplus_says_missing(num, addr)
    return ev


def fetch_goplus_evm(chain_id, addr):
    try:
        st = _st()
        num = st.EVM_CHAIN_IDS.get(chain_id)
        return st.goplus_evm_token(num, addr) if num else None
    except Exception:  # noqa: BLE001
        return None


def fetch_honeypot(addr, chain_id):
    num = HONEYPOT_CHAINS.get(chain_id)
    if not num:
        return {"unsupported": True}
    st, d = http_json("https://api.honeypot.is/v2/IsHoneypot?address=%s&chainID=%s" % (addr, num))
    if st == 200 and isinstance(d, dict):
        sim = d.get("simulationResult") or {}
        return {"is_honeypot": bool((d.get("honeypotResult") or {}).get("isHoneypot")),
                "sim_ok": bool(d.get("simulationSuccess")),
                "buy_tax": fnum(sim.get("buyTax")), "sell_tax": fnum(sim.get("sellTax")),
                "transfer_tax": fnum(sim.get("transferTax")),
                "risk": str((d.get("summary") or {}).get("risk") or ""),
                "flags": [str((f or {}).get("description") or f)[:100] if isinstance(f, dict) else str(f)[:100]
                          for f in (d.get("flags") or [])[:5]],
                "open_source": (d.get("contractCode") or {}).get("openSource"),
                "pair_created": fnum(((d.get("pair") or {}).get("createdAtTimestamp")))}
    if st == 404:
        return {"missing": True}
    return None


def rpc_post(url, payload, timeout=PROXY_TIMEOUT):
    """JSON-RPC POST -> parsed json or None. Never raises."""
    if RPC_IMPL is not None:
        try:
            return RPC_IMPL(url, payload, timeout)
        except Exception:  # noqa: BLE001
            return None
    try:
        import requests
        r = requests.post(url, json=payload, headers=UA, timeout=timeout)
        if r.status_code != 200:
            return None
        return r.json()
    except Exception:  # noqa: BLE001
        return None


def _slot_addr(v):
    """Address stored in a 32-byte slot, or None if the value isn't a slot word."""
    if not isinstance(v, str) or not re.fullmatch(r"0x[0-9a-fA-F]{1,64}", v):
        return None
    return "0x" + v[2:].rjust(64, "0")[-40:].lower()


def _zero(a):
    return a is None or a in DEAD_EVM or (isinstance(a, str) and re.fullmatch(r"0x0{40}", a) is not None)


def _batch_results(resp, ids):
    if isinstance(resp, dict):
        resp = [resp]
    if not isinstance(resp, list):
        return None
    by_id = {r.get("id"): r for r in resp if isinstance(r, dict)}
    out = []
    for i in ids:
        r = by_id.get(i)
        if not r or "result" not in r or r.get("error"):
            return None
        out.append(r["result"])
    return out


def fetch_proxy(addr, chain_id):
    """M7: read the proxy implementation / admin / beacon slots of an EVM token, plus the ProxyAdmin (or beacon)
    owner. Returns dict(ok=True, impl, admin, beacon, admin_code, admin_owner, beacon_owner) or None if unreadable."""
    urls = EVM_RPCS.get((chain_id or "").lower()) or ()
    a = addr.lower()
    slots = [SLOT_1967_IMPL, SLOT_1967_ADMIN, SLOT_1967_BEACON, SLOT_ZEP_IMPL, SLOT_ZEP_ADMIN]
    for url in urls:
        resp = rpc_post(url, [{"jsonrpc": "2.0", "id": i, "method": "eth_getStorageAt", "params": [a, sl, "latest"]}
                              for i, sl in enumerate(slots)])
        vals = _batch_results(resp, list(range(len(slots))))
        if vals is None:
            continue
        got = [_slot_addr(v) for v in vals]
        if any(g is None for g in got):
            continue
        impl, admin, beacon, zimpl, zadmin = got
        if _zero(impl) and not _zero(zimpl):
            impl = zimpl
        if _zero(admin) and not _zero(zadmin):
            admin = zadmin
        out = {"ok": True, "impl": impl, "admin": admin, "beacon": beacon,
               "admin_code": None, "admin_owner": None, "beacon_owner": None}
        calls, ids = [], []
        if not _zero(admin):
            calls.append({"jsonrpc": "2.0", "id": 10, "method": "eth_getCode", "params": [admin, "latest"]})
            calls.append({"jsonrpc": "2.0", "id": 11, "method": "eth_call",
                          "params": [{"to": admin, "data": SEL_OWNER}, "latest"]})
            ids += [10, 11]
        if not _zero(beacon):
            calls.append({"jsonrpc": "2.0", "id": 12, "method": "eth_call",
                          "params": [{"to": beacon, "data": SEL_OWNER}, "latest"]})
            ids.append(12)
        if calls:
            res = rpc_post(url, calls)
            by_id = {r.get("id"): r for r in res if isinstance(r, dict)} if isinstance(res, list) else \
                ({res.get("id"): res} if isinstance(res, dict) else {})
            if 10 in ids:
                c = by_id.get(10) or {}
                if isinstance(c.get("result"), str):
                    out["admin_code"] = c["result"] not in ("0x", "0x0", "")
                o = by_id.get(11) or {}
                out["admin_owner"] = _slot_addr(o.get("result")) if not o.get("error") else None
            if 12 in ids:
                o = by_id.get(12) or {}
                out["beacon_owner"] = _slot_addr(o.get("result")) if not o.get("error") else None
        return out
    return None


def proxy_state(px, is_proxy_gp):
    """M7 -> 'upgradeable' (a non-zero admin / ProxyAdmin owner / beacon owner can swap the code),
    'locked' (admin slot set but its controller is zero/dead), 'no_admin' (implementation set, admin slot empty:
    UUPS or a transparent proxy whose admin was renounced; the implementation owner decides),
    'unknown' (GoPlus says proxy but nothing readable), or 'not_proxy'."""
    if not isinstance(px, dict) or not px.get("ok"):
        return "unknown" if is_proxy_gp else "not_proxy"
    impl, admin, beacon = px.get("impl"), px.get("admin"), px.get("beacon")
    controllers = []
    if not _zero(admin):
        if px.get("admin_code") and px.get("admin_owner") is not None:
            controllers.append(px["admin_owner"])   # ProxyAdmin: its owner controls upgrades
        else:
            controllers.append(admin)               # EOA admin, or a contract whose owner() didn't answer
    if not _zero(beacon):
        controllers.append(px["beacon_owner"] if px.get("beacon_owner") is not None else beacon)
    if any(not _zero(c) for c in controllers):
        return "upgradeable"
    if controllers:
        return "locked"
    if not _zero(impl):
        return "no_admin"
    return "unknown" if is_proxy_gp else "not_proxy"


def _run_parallel(jobs, deadline):
    """jobs: {name: (fn, args)} -> {name: result or None}, errors -> list of names that failed/timed out."""
    out, errors = {}, []
    ex = ThreadPoolExecutor(max_workers=max(1, len(jobs)))
    futs = {k: ex.submit(fn, *args) for k, (fn, args) in jobs.items()}
    for k, fut in futs.items():
        try:
            out[k] = fut.result(timeout=max(0.5, deadline - time.monotonic()))
        except Exception:  # noqa: BLE001 - timeout or source error = unknown, never "safe"
            out[k] = None
            errors.append(k)
    ex.shutdown(wait=False, cancel_futures=True)
    return out, errors


def gather(kind, addr, hint=None):
    """Collect raw facts for one token. Never raises."""
    deadline = time.monotonic() + SCAN_DEADLINE
    t0 = time.monotonic()
    if kind == "sol":
        res, errs = _run_parallel({
            "rc": (_src("rugcheck", fetch_rugcheck), (addr,)),
            "dex": (_src("dex", fetch_dex), (addr,)),
            "acct": (_src("mint_account", fetch_mint_account), (addr,)),
            "traps": (_src("traps", fetch_traps), (addr,)),
        }, deadline)
        dx = res.get("dex")
        dex_missing = isinstance(dx, dict) and dx.get("missing") is True
        if dex_missing:
            res["dex"] = None
        for k in ("rc", "dex", "acct", "traps"):   # M1: a source that answered nothing is a failure, not a "no"
            if res.get(k) is None and k not in errs and not (k == "dex" and dex_missing):
                errs.append(k)
        tr = res.get("traps")
        if isinstance(tr, dict) and "gp_ok" in tr and not tr.get("gp_ok") and not tr.get("rpc_ok") and "traps" not in errs:
            errs.append("traps")
        data = {"chain": "solana", "chain_label": "SOLANA", "addr": addr, **res, "errors": errs, "dex_missing": dex_missing}
    else:
        r1, errs = _run_parallel({"evm": (_src("evm", fetch_evm), (addr,))}, deadline)   # M1: keep stage-1 errors
        ev = r1.get("evm") or {}
        if not ev and "evm" not in errs:
            errs.append("evm")
        chain_id = (ev.get("chain_id") or "").lower()
        if chain_id == "evm":
            chain_id = ""
        dex_missing, gp_missing = bool(ev.get("dex_missing")), bool(ev.get("gp_missing"))
        if hint and hint != chain_id:
            if chain_id:   # the same 0x address on another chain is a different token: drop the other chain's data
                ev["dex"] = None
                dex_missing = True   # DexScreener answered; it just has nothing on the hinted chain
            chain_id = hint
            r2, e2 = _run_parallel({"goplus": (_src("goplus_evm", fetch_goplus_evm), (chain_id, addr))}, deadline)
            errs += e2
            ev["gp"] = r2.get("goplus")
            # L13: keep GoPlus's real "not found" on the hinted chain (None alone can't tell not-found from down)
            gp_missing = False
            if not ev["gp"] and "goplus" not in e2:
                try:
                    num = _st().EVM_CHAIN_IDS.get(chain_id)
                    gp_missing = bool(num) and _goplus_says_missing(num, addr)
                except Exception:  # noqa: BLE001 - can't confirm: treat as a failure
                    gp_missing = False
        hp, e3 = _run_parallel({"hp": (_src("honeypot", fetch_honeypot), (addr, chain_id)),
                                "proxy": (_src("proxy", fetch_proxy), (addr, chain_id))}, deadline)   # M7
        errs += e3
        if not ev.get("dex") and not dex_missing and "dex" not in errs:
            errs.append("dex")
        if not ev.get("gp") and not gp_missing and "goplus" not in errs:
            errs.append("goplus")
        if hp.get("hp") is None and "hp" not in errs:
            errs.append("hp")
        st = None
        try:
            st = _st()
        except Exception:  # noqa: BLE001
            st = None
        label = (st.EVM_CHAIN_LABELS.get(chain_id) if st else None) or (chain_id or "EVM").upper()[:8]
        data = {"chain": chain_id or "evm", "chain_label": label, "addr": addr, "dex": ev.get("dex"),
                "gp": ev.get("gp"), "hp": hp.get("hp"), "errors": errs, "dex_missing": dex_missing, "gp_missing": gp_missing,
                "proxy": hp.get("proxy")}
    data["elapsed"] = round(time.monotonic() - t0, 1)
    return data


# ---------------- scoring (pure) ----------------
def _band(n):
    return "High" if n >= 15 else ("Mid" if n >= 8 else "Low")


def _gp1(gp, k):
    return str((gp or {}).get(k, "")).strip() == "1"


def _gp_pct(gp, k):
    v = fnum((gp or {}).get(k))
    if v is None:
        return None
    return v * 100.0 if v <= 1.0 else v


def facts_from(data):
    """Normalise Solana / EVM raw data into one flat dict of facts (None = unknown)."""
    dex = data.get("dex") or {}
    f = {"chain": data.get("chain"), "chain_label": data.get("chain_label"), "addr": data.get("addr"),
         "symbol": dex.get("symbol") or "", "name": dex.get("name") or "",
         "liquidity": fnum(dex.get("liquidity_usd")), "mc": fnum(dex.get("mc")), "vol24": fnum(dex.get("volume_24h")),
         "buys24": dex.get("buys_24h"), "sells24": dex.get("sells_24h"), "change24": fnum(dex.get("change_24h")),
         "created": fnum(dex.get("pair_created_at")), "websites": list(dex.get("websites") or []),
         "socials": [str((s or {}).get("type") or (s or {}).get("platform") or "").lower() for s in (dex.get("socials") or [])],
         "dex_ok": bool(dex), "pairs": dex.get("total_pairs"), "dex_id": dex.get("dex_id") or "",
         "issuer_token": KNOWN_ISSUER_TOKENS.get(data.get("addr") or "") or KNOWN_ISSUER_TOKENS.get((data.get("addr") or "").lower()),
         "mint_auth": None, "freeze_auth": None, "mutable": None, "traps": [], "trap_notes": [], "is2022": False,
         "lp_locked": None, "lp_note": "", "lp_providers": 0, "top10": None, "top10_raw": None, "biggest": None,
         "creator_pct": None, "holders": None, "insiders": 0, "insider_top": 0, "risks": [], "flagged_dead": False,
         "honeypot": None, "sim_ok": None, "buy_tax": None, "sell_tax": None, "contract": {}, "unknown_token": False,  # nosec B105 - a flag, not a password
         "launchpad": "", "on_curve": False, "jup_verified": False, "transfer_fee": None, "sources": [], "errors": list(data.get("errors") or []),
         "lp_concentrated": False, "top_n": None, "sell_test": None}
    if dex:
        f["sources"].append("DexScreener")
    if data.get("chain") == "solana":
        rc = data.get("rc") or {}
        acct = data.get("acct") or {}
        traps = data.get("traps") or {}
        rc_ok = bool(rc) and not rc.get("missing")
        if rc_ok:
            f["sources"].append("RugCheck")
        info = acct.get("info") or {} if isinstance(acct, dict) else {}
        acct_ok = bool(acct) and not acct.get("missing") and acct.get("type") == "mint"
        # H1: three states per authority (True on, False renounced, None unknown). False only from a real read.
        if acct_ok:
            f["sources"].append("Solana RPC")
            f["mint_auth"] = info.get("mintAuthority") or False
            f["freeze_auth"] = info.get("freezeAuthority") or False
        elif isinstance(traps, dict) and traps.get("auth_read"):
            f["mint_auth"] = traps.get("mint_authority") or False
            f["freeze_auth"] = traps.get("freeze_authority") or False
        elif rc_ok:
            # L9: renounced only if the authority key was really in the report
            if rc.get("mint_authority_read", "mint_authority" in rc):
                f["mint_auth"] = rc.get("mint_authority") or False
            if rc.get("freeze_authority_read", "freeze_authority" in rc):
                f["freeze_auth"] = rc.get("freeze_authority") or False
        f["not_a_token"] = bool(acct) and not acct.get("missing") and acct.get("type") != "mint" and not rc_ok and not dex
        f["unknown_token"] = (not dex) and (not rc_ok) and (bool(acct) and acct.get("missing") is True or rc.get("missing") is True)
        if rc_ok:
            f["symbol"] = f["symbol"] or rc.get("symbol") or ""
            f["name"] = f["name"] or rc.get("name") or ""
            f["mutable"] = rc.get("mutable")
            f["creator_pct"] = rc.get("creator_pct")
            f["holders"] = rc.get("total_holders")
            f["insiders"] = rc.get("insiders_detected") or 0
            f["risks"] = rc.get("risks") or []
            f["flagged_dead"] = rc.get("flagged_dead")
            f["launchpad"] = rc.get("launchpad") or ""
            f["jup_verified"] = rc.get("jup_verified")
            f["lp_providers"] = rc.get("lp_providers") or 0
            f["transfer_fee"] = rc.get("transfer_fee_pct")
            hs = rc.get("holders") or []
            if hs:
                real = [h for h in hs if h["type"] not in POOL_TYPES]
                f["top10_raw"] = sum(h["pct"] for h in hs[:10])
                if real:   # L10: every top holder is a pool -> holder spread unknown, not "0.0% well spread"
                    f["top10"] = sum(h["pct"] for h in real[:10])
                    f["biggest"] = max(h["pct"] for h in real)
                f["insider_top"] = sum(1 for h in real[:10] if h["insider"])
                if f["creator_pct"] is None:
                    f["creator_pct"] = sum(h["pct"] for h in hs if h["type"] == "CREATOR") or None
            mk = rc.get("markets") or []
            tot = sum(m["usd"] for m in mk)
            if mk:
                if all(m["type"].lower() in CURVE_TYPES for m in mk):   # L7: the curve itself, not PumpSwap AMM
                    f["on_curve"] = True
                    f["lp_locked"] = 100.0
                    f["lp_note"] = "pump.fun bonding curve, the launchpad holds it"
                    if f["liquidity"] is None and tot > 0:
                        f["liquidity"] = tot / 2.0   # curve SOL side only, the same way DexScreener counts liquidity
                elif tot > 0:
                    f["lp_locked"] = sum(m["locked_pct"] * m["usd"] for m in mk) / tot
                    best = max(mk, key=lambda m: m["usd"])
                    f["lp_note"] = "%d pool%s, biggest on %s" % (len(mk), "" if len(mk) == 1 else "s", best["type"] or "a DEX")
                    unl = max(mk, key=lambda m: m["usd"] * (100.0 - min(100.0, m["locked_pct"])))   # M4
                    f["lp_concentrated"] = bool(CONCENTRATED_RE.search(unl["type"] or ""))
                else:
                    f["lp_locked"] = max(m["locked_pct"] for m in mk)
            if not f["created"] and rc.get("detected_at"):
                try:
                    import datetime as _dt
                    f["created"] = _dt.datetime.fromisoformat(str(rc["detected_at"])[:19]).replace(
                        tzinfo=_dt.timezone.utc).timestamp()
                except Exception:  # noqa: BLE001 - unreadable date: age stays unknown
                    f["created"] = None
        if traps:
            raw = traps.get("traps") or []
            if not acct_ok:   # H1: a trap line saying an authority is ON wins over an unknown / RugCheck value
                if any("Mint authority" in txt for _l, txt in raw):
                    f["mint_auth"] = f["mint_auth"] or True
                if any("Freeze authority" in txt for _l, txt in raw):
                    f["freeze_auth"] = f["freeze_auth"] or True
            # L14: the transfer-fee trap line repeats our own fee check and gave the wrong cap reason; _fee_cap handles it
            f["traps"] = [(lvl, txt) for lvl, txt in raw
                          if "Freeze authority" not in txt and "Mint authority" not in txt
                          and not txt.startswith("Transfer fee:")]
            # L15: a transfer fee the creator can raise later (transferFeeConfigAuthority)
            f["fee_up"] = bool(traps.get("fee_up")) or any("fee can be changed" in txt for _l, txt in raw) or \
                any("could raise it" in str(n) for n in (traps.get("notes") or []))
            f["trap_notes"] = [n for n in (traps.get("notes") or []) if "etadata" not in n][:3]
            f["is2022"] = bool(traps.get("is2022"))
            if traps.get("fee_bps"):
                f["transfer_fee"] = traps["fee_bps"] / 100.0
    else:
        gp = data.get("gp") or {}
        hp = data.get("hp") or {}
        if gp:
            f["sources"].append("GoPlus")
        if hp and not hp.get("missing") and not hp.get("unsupported"):
            f["sources"].append("honeypot.is")
        f["unknown_token"] = (not dex) and (not gp) and bool(data.get("dex_missing")) and bool(data.get("gp_missing"))   # M1
        f["symbol"] = f["symbol"] or str(gp.get("token_symbol") or "")[:20]
        f["name"] = f["name"] or str(gp.get("token_name") or "")[:40]
        # M2: honeypot is True if any source says so, False only after a real sell test or an explicit GoPlus "0"
        hp_real = bool(hp) and not hp.get("unsupported") and not hp.get("missing")
        gp_hp = str(gp.get("is_honeypot", "")).strip()
        if gp_hp == "1" or (hp_real and hp.get("is_honeypot") is True):
            f["honeypot"] = True
        elif hp_real and hp.get("sim_ok") is True:
            f["honeypot"] = False
        elif gp_hp == "0":
            f["honeypot"] = False
            if hp_real and hp.get("sim_ok") is False:   # L12: GoPlus says no, but the sell simulation failed
                f["honeypot_gp_only"] = True
        f["sim_ok"] = hp.get("sim_ok") if hp_real else None
        f["sell_test"] = ("unsupported" if hp.get("unsupported") else "missing" if hp.get("missing") else
                          "down" if not hp else "ok" if hp.get("sim_ok") else "failed")
        bt = hp.get("buy_tax") if hp.get("sim_ok") else None
        stx = hp.get("sell_tax") if hp.get("sim_ok") else None
        gbt, gst = _gp_pct(gp, "buy_tax"), _gp_pct(gp, "sell_tax")
        f["buy_tax"] = max([x for x in (bt, gbt) if x is not None], default=None)
        f["sell_tax"] = max([x for x in (stx, gst) if x is not None], default=None)
        f["transfer_tax"] = hp.get("transfer_tax") if hp.get("sim_ok") else None   # H4
        f["contract"] = {k: _gp1(gp, k) for k in ("is_mintable", "can_take_back_ownership", "hidden_owner", "is_proxy",
                                                   "is_blacklisted", "transfer_pausable", "slippage_modifiable",
                                                   "cannot_sell_all", "owner_change_balance", "selfdestruct",
                                                   "personal_slippage_modifiable", "trading_cooldown", "external_call")}
        f["contract"]["open_source"] = None if not gp else _gp1(gp, "is_open_source")
        owner = str(gp.get("owner_address") or "").lower()
        # M3: only a dead/zero owner counts as renounced; "" means no owner() function found = unknown (roles may exist)
        f["contract"]["owner_renounced"] = None if not gp else (True if owner in DEAD_EVM else (None if owner == "" else False))
        f["contract"]["owner_blank"] = bool(gp) and owner == ""
        px = data.get("proxy")
        f["contract"]["proxy_state"] = proxy_state(px, f["contract"]["is_proxy"])   # M7
        if isinstance(px, dict) and px.get("ok"):
            f["contract"]["proxy_admin"] = px.get("admin")
            f["contract"]["proxy_admin_owner"] = px.get("admin_owner")
            f["sources"].append("EVM RPC")
        f["mint_auth"] = None if not gp else f["contract"]["is_mintable"]
        hs = gp.get("holders") or []
        if hs:
            real = [h for h in hs if str(h.get("address") or "").lower() not in DEAD_EVM and str(h.get("is_locked")) != "1"
                    and not EVM_POOL_TAG.search(str(h.get("tag") or ""))]   # L3: word boundaries
            pcts = [100.0 * (fnum(h.get("percent"), 0) or 0) for h in real]
            f["top10_raw"] = sum(100.0 * (fnum(h.get("percent"), 0) or 0) for h in hs[:10])
            if pcts:   # L10
                f["top10"] = sum(pcts[:10])
                f["top_n"] = min(10, len(pcts))   # L3: GoPlus only sends 10, so after pools this can be fewer
                f["biggest"] = max(pcts)
        if gp:
            cp = [x for x in (_gp_pct(gp, "creator_percent"), _gp_pct(gp, "owner_percent")) if x is not None]
            f["creator_pct"] = max(cp) if cp else None
            f["holders"] = int(fnum(gp.get("holder_count"), 0) or 0) or None
        lps = gp.get("lp_holders") or []
        if lps:
            lk = sum(100.0 * (fnum(h.get("percent"), 0) or 0) for h in lps
                     if str(h.get("is_locked")) == "1" or str(h.get("address") or "").lower() in DEAD_EVM)
            f["lp_locked"] = min(100.0, lk)
            f["lp_note"] = "burned or locked share of the LP tokens"
            f["lp_providers"] = int(fnum(gp.get("lp_holder_count"), 0) or 0)
        if not f["created"] and hp.get("pair_created"):
            f["created"] = hp["pair_created"]
    return f


def score(f, now=None):
    """Five 20-point safety checks -> dict(total, checks, flags, verdict). Pure function."""
    now = now if now is not None else CLOCK()
    sol = f.get("chain") == "solana"
    red, warn, good = [], [], []
    issuer = f.get("issuer_token")
    caps = []   # (cap, reason) pairs

    def cap(n, reason):
        if not issuer:
            caps.append((n, reason))

    # 1. Contract controls
    c1 = 20
    mint_a, frz_a = f.get("mint_auth"), f.get("freeze_auth")
    unknown1 = mint_a is None and (sol and frz_a is None or not sol)
    if unknown1:
        c1 = 8
        warn.append("Couldn't read the contract settings right now, so they are scored as unknown")
        cap(39, R_UNKNOWN_BOTH if sol else R_UNKNOWN_EVM)   # H1: unknown never scores as safe
    elif sol:
        if mint_a is True or (mint_a and mint_a is not False):
            c1 -= 10
            (warn if issuer else red).append("Mint authority is ON: the creator can print more tokens")
            cap(50, CAP_REASONS[50])
        elif mint_a is False:
            good.append("Mint authority renounced (no new tokens can be printed)")
        else:
            c1 -= 6
            warn.append("Mint authority couldn't be read right now (unknown, could still be on)")
            cap(50, R_UNKNOWN_MINT)
        if frz_a is True or (frz_a and frz_a is not False):
            c1 -= 12
            (warn if issuer else red).append("Freeze authority is ON: the creator can freeze your tokens so you can't sell")
            cap(35, CAP_REASONS[35])
        elif frz_a is False:
            good.append("Freeze authority renounced (nobody can freeze your tokens)")
        else:
            c1 -= 8
            warn.append("Freeze authority couldn't be read right now (unknown, could still be on)")
            cap(39, R_UNKNOWN_FREEZE)
    if sol:
        for lvl, txt in f.get("traps") or []:
            c1 -= 8 if lvl == "high" else 4
            (red if lvl == "high" else warn).append(txt)
            if lvl == "high":   # H3: high Token-2022 traps are as bad as freeze authority or worse
                low = txt.lower()
                if "permanent delegate" in low:
                    cap(20, R_T22_DELEGATE)
                elif "non-transferable" in low:
                    cap(10, R_T22_NOSEND)
                else:
                    cap(35, R_T22)
        if f.get("mutable"):
            c1 -= 2
            warn.append("Name, logo and metadata can still be changed")
    elif not unknown1:
        k = f.get("contract") or {}
        if k.get("open_source") is False:
            c1 -= 8
            red.append("Contract code is not verified (closed source)")
            cap(39, R_EVM_CLOSED)   # H2
        elif k.get("open_source"):
            good.append("Contract code is verified (open source)")
        fake_renounce = bool(k.get("hidden_owner") or k.get("can_take_back_ownership"))
        renounced = k.get("owner_renounced") is True and not fake_renounce   # M3
        # M7: the proxy admin, not the implementation owner, controls upgrades
        pstate = k.get("proxy_state") or ("unknown" if k.get("is_proxy") else "not_proxy")
        proxy_controls = (pstate in ("upgradeable", "unknown") or (pstate == "no_admin" and not renounced))
        for key, pts, txt in (("is_mintable", 5, "Owner can mint more tokens"),
                              ("can_take_back_ownership", 6, "Ownership can be taken back after 'renouncing'"),
                              ("hidden_owner", 6, "Contract has a hidden owner"),
                              ("owner_change_balance", 8, "Owner can change wallet balances"),
                              ("selfdestruct", 6, "Contract can self-destruct"),
                              ("is_blacklisted", 3, "Owner can blacklist wallets from selling"),
                              ("transfer_pausable", 4, "Owner can pause all trading"),
                              ("slippage_modifiable", 4, "Owner can change the buy/sell tax"),
                              ("personal_slippage_modifiable", 4, "Owner can set a special tax for chosen wallets"),
                              ("is_proxy", 3, "Upgradeable proxy: the code can be swapped later"),
                              ("trading_cooldown", 2, "Trading cooldown can block quick sells"),
                              ("external_call", 2, "Contract calls outside contracts during transfers")):
            if k.get(key) or (key == "is_proxy" and pstate in ("upgradeable", "locked", "no_admin")):
                if key == "is_proxy" and pstate == "locked":
                    warn.append("Proxy whose admin was given up: the code can no longer be swapped this way")
                    continue
                if renounced and key in OWNER_ONLY_POWERS and not proxy_controls:   # M7: an upgrade can bring powers back
                    c1 -= 1   # the code has the switch, but nobody owns the contract any more
                    warn.append(txt + " (owner renounced, so likely unusable)")
                    continue
                c1 -= pts
                (red if pts >= 5 else warn).append(txt)
        if k.get("owner_change_balance") or k.get("hidden_owner") or k.get("can_take_back_ownership"):
            cap(30, R_EVM_CONTROL)   # H2
        if k.get("is_mintable") and not renounced:
            cap(50, R_EVM_MINT)   # H2: same as Solana mint authority
        if k.get("selfdestruct"):
            cap(39, R_EVM_SELFDESTRUCT)   # H2
        if not renounced or proxy_controls:   # M5: a live (or unknown) owner who can change the rules later; M7: proxy admin
            powers = [key for key in ("slippage_modifiable", "personal_slippage_modifiable", "transfer_pausable",
                                      "is_blacklisted") if k.get(key)]
            if proxy_controls or (k.get("is_proxy") and not renounced and pstate != "locked"):
                powers.append("is_proxy")
            if len(powers) >= 2:
                cap(50, R_OWNER_POWERS_2)
            elif powers:
                cap(60, R_PROXY_UNKNOWN if (powers == ["is_proxy"] and pstate == "unknown") else
                    R_PROXY_ADMIN if (powers == ["is_proxy"] and renounced) else R_OWNER_POWERS_1)
        if proxy_controls and pstate == "upgradeable":
            warn.append("Proxy admin can still upgrade the code, even if the owner is renounced"
                        if renounced else "Proxy admin can still upgrade the code")
        elif proxy_controls and pstate == "unknown":
            warn.append("Upgradeable proxy: the proxy admin couldn't be read, so the code could still be swapped")
        if renounced:
            good.append("Ownership renounced")
        elif k.get("owner_renounced") is True:
            warn.append("Ownership shows as renounced, but there is a hidden owner or it can be taken back")
        elif k.get("owner_renounced") is False:
            warn.append("Owner wallet still has control of the contract")
        elif k.get("owner_blank"):
            warn.append("No standard owner found: admin roles could still control the contract")
    c1 = max(0, min(20, c1))

    # 2. Liquidity and LP
    liq = f.get("liquidity")
    if liq is None:
        c2a = 0
        if "dex" in (f.get("errors") or []) or "evm" in (f.get("errors") or []):   # L4
            warn.append("Liquidity unknown (DexScreener didn't answer)")
        else:
            red.append("No DEX liquidity found (can't trade it, or not listed yet)")
    else:
        if liq < 2_000:
            cap(35, R_LOW_LIQ)   # L8: liquidity floor
        c2a = 10 if liq >= 250_000 else 8 if liq >= 50_000 else 5 if liq >= 10_000 else 2 if liq >= 2_000 else 0
        if liq < 10_000:
            red.append("Very thin liquidity (%s): big price swings, hard to sell" % usd(liq))
        elif liq >= 50_000:
            good.append("Healthy liquidity (%s)" % usd(liq))
    lpl = f.get("lp_locked")
    if f.get("on_curve"):
        c2b = 6
        warn.append("Still on the pump.fun bonding curve: very early, price moves fast")
    elif lpl is None:
        c2b = 3
        warn.append("LP lock status unknown")
    elif lpl >= 95:
        c2b = 10
        good.append("LP %s burned or locked" % pct(lpl, 0))
    elif lpl >= 80:
        c2b = 7
        warn.append("Only %s of LP burned or locked" % pct(lpl, 0))
    elif lpl >= 50:
        c2b = 4
        warn.append("Only %s of LP burned or locked" % pct(lpl, 0))
    else:
        many = (f.get("lp_providers") or 0) >= 20 and bool(f.get("lp_concentrated"))   # M4: CLMM/DLMM only
        c2b = 3 if many else 0   # M4: never above a 50-79% locked pool (4)
        txt = "Most liquidity is NOT locked (%s locked)" % pct(lpl, 0)
        if many:
            warn.append(txt + ", but it is spread over %d liquidity providers" % f["lp_providers"])
        else:
            red.append(txt + ": the liquidity could be pulled")
    if (lpl is not None and lpl < 50 and not f.get("on_curve") and not f.get("lp_concentrated")
            and (f.get("lp_providers") or 0) < 20):
        # Kepler #2 answer: a normal pool with under 50% locked can't be green ("could be pulled")
        cap(60, R_LP_UNLOCKED)
    c2 = c2a + c2b
    mc = f.get("mc")
    if liq and mc and mc > 0 and liq / mc < 0.02 and not issuer:
        c2 -= 2
        warn.append("Liquidity is under 2%% of market cap (%s vs %s): the price is easy to crash" % (usd(liq), usd(mc)))
    c2 = max(0, min(20, c2))

    # 3. Holder spread
    t10 = f.get("top10")
    if t10 is None:
        c3a = 3
        warn.append("Top-holder data unavailable")
    else:
        c3a = 10 if t10 <= 20 else 8 if t10 <= 30 else 5 if t10 <= 45 else 2 if t10 <= 60 else 0
        tn = f.get("top_n") or 10   # L3
        if t10 > 45:
            red.append("Top %d wallets hold %s of supply (pools left out)" % (tn, pct(t10)))
        elif t10 > 30:
            warn.append("Top %d wallets hold %s of supply" % (tn, pct(t10)))
        else:
            good.append("Top %d wallets hold %s (well spread)" % (tn, pct(t10)))
        big = f.get("biggest") or 0
        if big >= 15 and not issuer:
            c3a = max(0, c3a - 2)
            warn.append("One wallet holds %s (could be an exchange or a whale)" % pct(big))
    cp = f.get("creator_pct")
    if cp is None:
        c3b = 2
    else:
        c3b = 5 if cp <= 1 else 3 if cp <= 5 else 1 if cp <= 10 else 0
        if cp > 10:
            red.append("Dev/creator wallet holds %s" % pct(cp))
        elif cp > 5:
            warn.append("Dev/creator wallet holds %s" % pct(cp))
        elif cp <= 1:
            good.append("Dev/creator wallet holds %s" % pct(cp))
    hc = f.get("holders")
    c3c = 0 if not hc else 3 if hc >= 5000 else 2 if hc >= 1000 else 1 if hc >= 200 else 0
    c3d = 2
    if f.get("insider_top"):
        c3d = 0
        red.append("%d of the top 10 wallets are flagged as insiders / linked wallets" % f["insider_top"])
    c3 = max(0, min(20, c3a + c3b + c3c + c3d))

    # 4. Market and age
    created = f.get("created")
    age = (now - created) if created else None
    if age is None:
        c4a = 1
        warn.append("Token age unknown")
    else:
        d = age / 86400.0
        c4a = 8 if d >= 180 else 6 if d >= 30 else 4 if d >= 7 else 2 if d >= 1 else 0
        if d < 1:
            warn.append("Brand new: under 24 hours old")
        elif d >= 180:
            good.append("Trading for %s" % age_text(age))
    c4b = 0 if mc is None else 4 if mc >= 10e6 else 3 if mc >= 1e6 else 2 if mc >= 100e3 else 1 if mc >= 50e3 else 0
    if mc is not None and mc < 50e3 and not issuer:
        warn.append("Tiny market cap (%s): one wallet can move the price a lot" % usd(mc))
    if age is not None and age < 6 * 3600:
        cap(45, CAP_REASONS[45])   # first hours: most launches fail, so never above the low end of the mixed band
    elif age is not None and age < 86400:
        cap(60, CAP_REASONS[60])   # a token under a day old can't land in the lower-risk band yet
    if hc and hc < 100:
        warn.append("Only %d holders so far" % hc)
    vol = f.get("vol24")
    if vol is None:
        c4c = 0
    else:
        c4c = 4 if vol >= 100e3 else 3 if vol >= 10e3 else 1 if vol >= 1e3 else 0
        if vol < 1e3:
            warn.append("Almost no trading in the last 24h (%s)" % usd(vol))
    b, s = f.get("buys24"), f.get("sells24")
    if b is None or s is None:
        c4d = 1
    elif b + s < 20:
        c4d = 1
    elif s == 0:
        c4d = 0
        red.append("%d buys and zero sells in 24h: selling may be blocked" % b)
    else:
        r = b / float(b + s)
        c4d = 4 if 0.3 <= r <= 0.8 else 2
    c4 = max(0, min(20, c4a + c4b + c4c + c4d))

    # 5. Sellability, tax and transparency
    def _fee_cap(x):
        """H4: cap on the highest buy tax / sell tax / transfer fee, scaled by severity."""
        if x is None:
            return
        if x >= 50:
            cap(10, R_TAX_50)
        elif x > 25:
            cap(30, R_TAX_25)
        elif x > 10:
            cap(50, R_TAX_10)

    if sol:
        tf = f.get("transfer_fee")
        if f.get("freeze_auth") and not issuer:
            c5a = 0
        elif f.get("freeze_auth") is None or (tf is None and f.get("mint_auth") is None):
            c5a = 5   # H1: unknown freeze is not full sellability points
        elif tf:
            c5a = 9 if tf <= 1 else 5 if tf <= 5 else 0
            if tf > 10:
                red.append("High transfer fee: %s on every transfer" % pct(tf))
            elif tf > 5:
                warn.append("Transfer fee: %s on every transfer" % pct(tf))
        else:
            c5a = 12
        _fee_cap(tf)
        if f.get("fee_up"):   # L15: the creator can raise the fee later
            cap(60, R_OWNER_POWERS_1)
            warn.append("The transfer fee can be raised later by its authority")
    else:
        if f.get("honeypot"):
            c5a = 0
            red.insert(0, "HONEYPOT: our checks say you may not be able to sell")
            caps.append((10, CAP_REASONS[10]))
        else:
            sim = f.get("sim_ok")
            if f.get("honeypot") is None or sim is None:   # M2
                st_ = f.get("sell_test")
                warn.append("Sell test not available on this chain" if st_ == "unsupported" else
                            "Sell test not available right now, so honeypot status is unknown")
            c5a = 6 if sim else 2 if sim is False else 3
            if f.get("honeypot") is None or sim is None or f.get("honeypot_gp_only"):
                # Dec 30 2026 fresh review HIGH: unknown sell status (sell test down, chain unsupported, or the
                # simulation failed) can never reach the green "Lower risk" band, like Solana's unknown authorities.
                cap(39, R_UNKNOWN_SELL)
                if f.get("honeypot_gp_only"):
                    warn.append("Sellability couldn't be checked: the sell simulation failed")
            if sim is False:
                warn.append("Couldn't simulate a sell, so sellability is unproven")
            elif sim:
                good.append("Test sell went through (not a honeypot right now)")
            tx = max([x for x in (f.get("buy_tax"), f.get("sell_tax")) if x is not None], default=None)
            tt = f.get("transfer_tax")
            if tt is not None and tt > (tx or 0):
                tx = tt
            _fee_cap(tx)   # H4
            if tx is None:
                c5a += 2
            else:
                c5a += 6 if tx <= 1 else 4 if tx <= 5 else 2 if tx <= 10 else 0
                if tx is not None and tx >= 50:
                    red.append("Tax of %s: you'd lose half or more on every sell" % pct(tx, 0))
                elif tx is not None and tx > 10:
                    red.append("High tax: buy %s / sell %s" % (pct(f.get("buy_tax")), pct(f.get("sell_tax"))))
                elif tx > 5:
                    warn.append("Tax: buy %s / sell %s" % (pct(f.get("buy_tax")), pct(f.get("sell_tax"))))
            if (f.get("contract") or {}).get("cannot_sell_all"):
                c5a = max(0, c5a - 6)
                red.append("You can't sell your whole bag in one go")
                caps.append((30, CAP_REASONS[30]))
    soc = set(f.get("socials") or [])
    c5b = (3 if f.get("websites") else 0) + (3 if soc & {"twitter", "x"} else 0) + (2 if soc & {"telegram", "discord"} else 0)
    if not f.get("websites") and not soc:
        warn.append("No website or socials listed on DexScreener")
    c5 = c5a + c5b
    dangers = [r for r in (f.get("risks") or []) if r.get("level") == "danger" and not RC_COVERED.search(r.get("name", ""))]
    copy = [r for r in (f.get("risks") or []) if r.get("level") == "warn" and COPYCAT.search(r.get("name", ""))]
    for r in (dangers + copy)[:4]:
        c5 -= 3
        red.append("RugCheck: " + r["name"] + (" (same name as an older token)" if r in copy else ""))
    for r in [r for r in (f.get("risks") or []) if r.get("level") == "warn" and not RC_COVERED.search(r.get("name", ""))
              and not COPYCAT.search(r.get("name", ""))][:3]:
        warn.append("RugCheck: " + r["name"])
    if f.get("flagged_dead"):
        red.insert(0, "RugCheck marks this token as drained / dead")
        caps.append((5, CAP_REASONS[5]))
    c5 = max(0, min(20, c5))

    checks = [("Contract controls", c1), ("Liquidity & LP", c2), ("Holder spread", c3), ("Market & age", c4),
              ("Sellability & socials", c5)]
    total = sum(v for _, v in checks)
    bind = min(caps, key=lambda c: c[0]) if caps else None
    if bind:
        total = min(total, bind[0])
    unknowns = sum(1 for x in (unknown1, liq is None, t10 is None, age is None) if x)
    if total > 65:
        verdict = ("\U0001F7E2", "Lower risk on our safety checklist")
    elif total >= 40:
        verdict = ("\U0001F7E1", "Mixed: some real risks, only with care")
    elif bind and total == bind[0] and bind[1] in UNKNOWN_CAPS:
        verdict = ("\U0001F534", "High risk until proven otherwise: key safety checks couldn't be read")
    else:
        verdict = ("\U0001F534", "High risk: several danger signs")
    return {"total": int(total), "checks": checks, "red": _dedupe(red), "warn": _dedupe(warn), "good": _dedupe(good),
            "verdict": verdict, "capped": bool(bind) and total == bind[0], "unknowns": unknowns,
            "cap_reason": bind[1] if bind else None, "caps": sorted(caps)}


def _dedupe(xs):
    seen, out = set(), []
    for x in xs:
        if x not in seen:
            seen.add(x)
            out.append(x)
    return out


# ---------------- report ----------------
def plain_summary(f, sc):
    if f.get("issuer_token"):
        return ("This is the official %s. Big stablecoin issuers keep mint and freeze powers on purpose to follow the law, "
                "so those flags are expected here." % f["issuer_token"])
    red = sc["red"]
    if not red:
        if sc["total"] > 65:
            return "No major danger signs showed up in these checks. That still doesn't make it a good investment."
        if sc.get("capped") and sc.get("cap_reason"):
            return "The score is held down because %s. Go slow." % sc["cap_reason"]
        return "No single big danger sign, but several smaller weak spots add up. Go slow."
    return "Biggest worries: " + "; ".join(red[:2]) + "."


def yn(v, yes="ON \U0001F6A9", no="renounced \u2705"):
    return "unknown \u2753" if v is None else (yes if v else no)


def build_report(f, sc, cached=False):
    sym = label_safe(clean(f.get("symbol") or "?")).lstrip("$")[:20] or "?"   # L6
    name = label_safe(clean(f.get("name") or ""))[:40]
    is_ccat = False
    try:
        is_ccat = f.get("addr") == _st().CA
    except Exception:  # noqa: BLE001
        is_ccat = False
    head = [ICON + " Token Safety Scanner",
            "$%s%s \u00B7 %s" % (sym, (" (" + name + ")") if name and name.lower() != sym.lower() else "", f.get("chain_label") or ""),
            "CA: %s" % ("official $CCAT" if is_ccat else short(f.get("addr"), 5)), ""]
    emo, vtxt = sc["verdict"]
    head.append("%s VERDICT: %s (%d/100)" % (emo, vtxt, sc["total"]))
    head.append(clean(plain_summary(f, sc)))
    if sc["unknowns"] >= 2:
        head.append("\u2753 Some data couldn't be loaded, so the score is lower and less certain.")
    head.append("")
    red = ["\U0001F6A9 Red flags (%d)" % len(sc["red"])] + ["\u2022 " + clean(x) for x in sc["red"][:8]] if sc["red"] else ["\U0001F6A9 Red flags: none found \u2705"]
    warn = (["", "\u26A0\uFE0F Watch-outs"] + ["\u2022 " + clean(x) for x in sc["warn"][:7]]) if sc["warn"] else []
    good = (["", "\u2705 Good signs"] + ["\u2022 " + clean(x) for x in sc["good"][:6]]) if sc["good"] else []

    det = ["", "\U0001F4CB Details"]
    if f.get("chain") == "solana":
        det.append("\U0001F510 Mint authority: %s \u00B7 Freeze authority: %s" % (yn(f.get("mint_auth")), yn(f.get("freeze_auth"))))
        det.append("   Metadata: %s \u00B7 Token type: %s%s" % (
            "unknown" if f.get("mutable") is None else ("changeable" if f["mutable"] else "locked"),
            "Token-2022" if f.get("is2022") else "classic SPL",
            (" \u00B7 transfer fee %s" % pct(f["transfer_fee"], 2)) if f.get("transfer_fee") else ""))
        for n in (f.get("trap_notes") or [])[:2]:
            det.append("   \u2139\uFE0F " + clean(n))
    else:
        k = f.get("contract") or {}
        det.append("\U0001F510 Code verified: %s \u00B7 Owner: %s \u00B7 Mintable: %s \u00B7 Proxy: %s" % (
            "unknown" if k.get("open_source") is None else ("yes" if k["open_source"] else "NO \U0001F6A9"),
            "unknown" if k.get("owner_renounced") is None else ("renounced" if k["owner_renounced"] else "active"),
            "unknown" if f.get("mint_auth") is None else ("YES \U0001F6A9" if f["mint_auth"] else "no"),
            "unknown" if not k else ("yes" if k.get("is_proxy") else "no")))
        det.append("\U0001F36F Honeypot: %s \u00B7 Tax buy %s / sell %s" % (
            "unknown" if f.get("honeypot") is None else ("YES \U0001F6A9" if f["honeypot"] else
                                                         "no (GoPlus only)" if f.get("honeypot_gp_only") else "no"),
            pct(f.get("buy_tax")), pct(f.get("sell_tax"))))
    lp = "unknown" if f.get("lp_locked") is None else pct(f["lp_locked"], 0)
    liq_txt = usd(f.get("liquidity"))
    if f.get("liquidity") is None and ("dex" in (f.get("errors") or []) or "evm" in (f.get("errors") or [])):
        liq_txt = "unknown"   # L4
    det.append("\U0001F4A7 Liquidity: %s \u00B7 LP burned/locked: %s%s" % (
        liq_txt, lp, (" (" + clean(f["lp_note"]) + ")") if f.get("lp_note") else ""))
    det.append("\U0001F465 Top %d (no pools): %s \u00B7 biggest: %s \u00B7 dev/creator: %s \u00B7 holders: %s" % (
        f.get("top_n") or 10, pct(f.get("top10")), pct(f.get("biggest")), pct(f.get("creator_pct"), 2),
        "{:,}".format(f["holders"]) if f.get("holders") else "n/a"))
    if f.get("insiders"):
        det.append("   Linked/insider wallets spotted by RugCheck: {:,}".format(f["insiders"]))
    created = f.get("created")
    det.append("\U0001F4C8 Age: %s \u00B7 Mcap: %s \u00B7 24h vol: %s \u00B7 24h buys/sells: %s" % (
        age_text(CLOCK() - created) if created else "unknown", usd(f.get("mc")), usd(f.get("vol24")),
        ("%s/%s" % ("{:,}".format(f["buys24"]), "{:,}".format(f["sells24"]))) if f.get("buys24") is not None and f.get("sells24") is not None else "n/a"))
    soc = set(f.get("socials") or [])
    det.append("\U0001F310 Website: %s \u00B7 X: %s \u00B7 Telegram: %s%s" % (
        "yes" if f.get("websites") else "no", "yes" if soc & {"twitter", "x"} else "no",
        "yes" if "telegram" in soc else "no", " \u00B7 Jupiter verified" if f.get("jup_verified") else ""))
    if f.get("launchpad"):
        det.append("   Launched on: " + clean(f["launchpad"]))

    sc_line = ["", "\U0001F9EE Score: %d/100 (5 checks \u00D7 20)" % sc["total"]]
    sc_line.append(" \u00B7 ".join("%s %d (%s)" % (n, v, _band(v)) for n, v in sc["checks"]))
    if sc["capped"]:
        sc_line.append("Capped at %d: %s." % (sc["total"], sc.get("cap_reason") or "serious red flag"))
    sc_line.append("66+ lower risk \u00B7 40-65 mixed \u00B7 under 40 high risk")
    srcs = ", ".join(f.get("sources") or []) or "none answered"
    foot = ["", "Sources: %s \u00B7 %s%s" % (srcs, ptime(), " (cached)" if cached else "")]
    if f.get("errors"):
        foot.append("Timed out or failed: " + ", ".join(sorted(set(SOURCE_NAMES.get(e, e) for e in f["errors"])))
                    + " (shown as unknown)")   # L2
    if not is_ccat:
        if f.get("chain") == "solana":
            foot.append("Verify: rugcheck.xyz/tokens/" + str(f.get("addr")))
        elif f.get("chain") in DEX_SLUGS:   # L5: no dead dexscreener.com/evm/ links
            foot.append("Verify: dexscreener.com/%s/%s" % (f.get("chain"), f.get("addr")))
    foot.append(NFA)
    return fit([head + red, warn, det, sc_line, good, foot])


def fit(blocks, limit=MAX_TEXT):
    """Join blocks; if too long drop Good signs, then trim Watch-outs and Details lines, never the verdict or NFA."""
    head_red, warn, det, scl, good, foot = blocks

    def join(w, d, g):
        return "\n".join(head_red + w + d + scl + g + foot)
    text = join(warn, det, good)
    if len(text) <= limit:
        return text
    text = join(warn, det, [])
    while len(text) > limit and len(warn) > 3:
        warn = warn[:-1]
        text = join(warn, det, [])
    while len(text) > limit and len(det) > 2:
        det = det[:-1]
        text = join(warn, det, [])
    if len(text) > limit:
        hr = head_red[:12]
        text = "\n".join(hr + scl + foot)
    return text[:limit]


def _final_safe(text):
    chk = re.sub(r"(?i)rugcheck\.xyz/\S+", "", text).replace("RugCheck", "")
    if BANNED.search(chk):
        return BANNED.sub("danger", text)
    return text


def scan(rest):
    """Full pipeline -> reply text. Never raises."""
    kind, addr, hint, note = parse_input(rest)
    if kind == "empty":
        return prompt_text()
    if kind == "secret":
        return "secret"
    if kind in ("bad", "tx"):
        return ICON + " " + (note or "That doesn't look like a contract address.")
    if kind == "ccat":
        try:
            addr = _st().CA
            kind = "sol"
        except Exception:  # noqa: BLE001
            return ICON + " Couldn't load the $CCAT address right now. Paste the CA instead."
    if note and note.startswith("dexlink:") and not _src("dex", fetch_dex)(addr):
        base = _src("dex_pair", fetch_dex_pair)(note.split(":", 1)[1], addr)   # the link was a pair page
        if base and base != addr:
            addr = base
            kind = "evm" if EVM_RE.match(base) else "sol"
    if kind == "evm":
        addr = addr.lower()
    ck = "%s:%s:%s" % (kind, addr, hint or "")
    hit = cache_get(ck)
    if hit is not None:
        f, sc = hit
        return _final_safe(build_report(f, sc, cached=True))
    data = gather(kind, addr, hint)
    f = facts_from(data)
    if kind == "sol" and f.get("not_a_token"):
        return ICON + " That's a wallet or program address, not a token. Send the token's contract (mint) address. For a wallet, try /walletcheck."
    if f.get("unknown_token"):
        return ICON + " I couldn't find a token at %s on %s. Double-check the address (and the chain), or it may be too new to be indexed yet." % (
            short(addr, 5), "Solana" if kind == "sol" else "the EVM chains I check")
    core_sources = [s for s in f["sources"] if s != "DexScreener"]
    if not f["sources"]:
        return ICON + " The data sources are busy or not answering right now. Please try again in a minute. Nothing was scored."
    sc = score(f)
    if core_sources and not f["errors"]:
        cache_put(ck, (f, sc))
    return _final_safe(build_report(f, sc))


# ---------------- Telegram ----------------
def _pasted_secret(rest):
    return is_secret(rest)


def run_secret_refusal(B, msg, private):
    GB.delete(B, msg, private, "token_scanner_secret_paste")
    B.log("token_scanner_secret_refused", private=private)
    GB.send(B, msg, "\U0001F6D1 STOP. That looks like a seed phrase or private key. I deleted it if I could. Never share it "
            "with anyone, not even a bot. This scanner only needs a token's PUBLIC contract address.",
            private, "token_scanner_secret_warning", reply=False)
    return True


def _work(B, msg, rest, private):
    try:
        text = scan(rest)
    except Exception as e:  # noqa: BLE001
        B.log("token_scanner_error", error=type(e).__name__)
        text = ICON + " I couldn't finish that scan right now. Please try again in a minute.\n\n" + NFA
    GB.send(B, msg, text, private, "command:/safescan")


def run(B, msg, rest, private):
    m = mode()
    if m not in ("admins", "public") or (m == "admins" and not B.is_privileged(msg)):
        return False
    if rest and _pasted_secret(rest):
        return run_secret_refusal(B, msg, private)
    uid = (msg.get("from") or {}).get("id")
    kind, _a, _h, note = parse_input(rest)
    if kind == "empty":
        GB.send(B, msg, prompt_text(), private, "command:/safescan")
        return True
    if kind in ("bad", "tx"):
        if private:
            dm_waiting.restore(uid, KEY)
        if not COOL.hit("bad:%s" % uid, 5):
            GB.send(B, msg, ICON + " " + (note or "That doesn't look like a contract address."), private, "command:/safescan")
        return True
    if COOL.hit("u:%s" % uid, float(cfg().get("user_cooldown_seconds", 30))) and not B.is_privileged(msg):
        if private:
            dm_waiting.restore(uid, KEY, 600)
        if not COOL.hit("c:%s" % uid, 10):
            GB.send(B, msg, "\u23F3 One scan at a time, please. Try again in a few seconds.", private, "token_scanner_cooldown")
        return True
    if not JOBS.try_start(_work, (B, msg, rest, private), sync=SYNC):
        if private:
            dm_waiting.restore(uid, KEY)
        GB.send(B, msg, ICON + " The scanner is busy right now. Please try again in a minute.", private, "token_scanner_busy")
    return True
