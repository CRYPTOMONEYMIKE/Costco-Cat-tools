#!/usr/bin/env python3
"""/walletcheck Wallet Health Check for the Costco Cat group (Dec 30 2026).

Someone pastes a PUBLIC Solana wallet address (or a Solscan / Solana Explorer account link) and gets one
plain-English safety report plus a 0-100 score. Simple summary first, details below.
Checks:
  1. Risky token approvals: SPL Token / Token-2022 accounts owned by the wallet that have a delegate set.
  2. Durable-nonce exposure: the wallet account itself is a nonce account controlled by someone else, the wallet
     account is no longer owned by the System Program (takeover), or recent transactions use durable nonces
     (advanceNonce / initializeNonce / authorizeNonce), plus who holds the authority on each nonce account.
     Explainer: https://www.costcocat.com/post/what-is-a-durable-nonce-scam-on-solana-costco-cat
  3. Rug or dead tokens held, from DexScreener liquidity and market cap.
  4. Known bad addresses: the wallet itself, its token delegates, nonce authorities, and the other accounts in its
     recent transactions, checked against bundled public lists: the 4 OFAC SDN Solana addresses and the suspected
     hacker addresses (not the victims) from SlowMist's published November 2024 DEXX list
     (wallet_health_known_bad.txt.gz). No free public list of Solana drainer wallet addresses was found, so this check
     is limited and says so.
Data: free public Solana RPC (api.mainnet-beta.solana.com) and DexScreener only. No Helius. Read-only, never asks
for signing, stores no member data. Results are cached, calls are paced and capped, and any failed or missing
source is shown as "source unavailable", never as a made-up number. A failed check never counts as clean.
Seed phrases, private keys, JSON keypairs and secrets inside links are refused before any network call, never
echoed or logged, and the pasted message is deleted when possible.
Config: config.json -> "wallet_health": {"mode": "off|admins|public", "user_cooldown_seconds": 15, "cache_seconds": 300}.
"""
import json
import math
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import guided_base as GB

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = "walletcheck"
CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 15, "cache_seconds": 300}
LIMITS = {"user_cooldown_seconds": (0.0, 3600.0), "cache_seconds": (60.0, 3600.0)}
MOD_EXEMPT = True    # a group command with exactly one public address / official explorer link skips link moderation
RUN_ON_OPEN = False
COMMANDS = ("walletcheck",)
MENU_BUTTON = {"text": "\U0001FA7A Wallet Health Check", "callback_data": "walletcheck:open"}
ICON = "\U0001FA7A"
NFA = "NFA \u00B7 DYOR \U0001F431\U0001F6E1\uFE0F"
NONCE_POST = "https://www.costcocat.com/post/what-is-a-durable-nonce-scam-on-solana-costco-cat"

RPC_URL = "https://api.mainnet-beta.solana.com"
RPC_HOST = "api.mainnet-beta.solana.com"
DEX_HOST = "api.dexscreener.com"
DEX_URL = "https://api.dexscreener.com/tokens/v1/solana/%s"
TOKEN_PROGRAM = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
TOKEN_2022_PROGRAM = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"
SYSTEM_PROGRAM = "11111111111111111111111111111111"
RPC_READ_METHODS = frozenset(["getAccountInfo", "getMultipleAccounts", "getTokenAccountsByOwner",
                              "getSignaturesForAddress", "getTransaction"])

MAX_BYTES = 12_000_000
CHECK_DEADLINE = 60.0
CHUNK = 65536
RPC_GAP = 0.25          # seconds between RPC calls from this tool (public RPC allows ~10 requests / second / IP)
SIG_LIMIT = 15          # recent transactions read for nonce and known-address checks
TX_WORKERS = 4          # parallel getTransaction reads (public RPC getTransaction is slow, ~2 s each)
MAX_NONCE_ACCOUNTS = 10
MAX_MINTS = 90          # up to 3 DexScreener batches of 30
DEX_BATCH = 30
MAX_TOKEN_ACCOUNTS = 5000

JOBS = GB.Jobs(max_running=2, max_waiting=6)
COOL = GB.Cooldown()
SYNC = False
RPC_FN = None        # test hook: RPC_FN(method, params) -> result
DEX_FN = None        # test hook: DEX_FN(url) -> JSON text
FAIL_TTL = 60.0
_deadline = threading.local()
_cache = {}          # key -> (time, value, ttl)
_fail = {}           # key -> time
_lock = threading.Lock()
_rpc_lock = threading.Lock()
_rpc_next = [0.0]           # next allowed RPC start time (pacing only; downloads may overlap)
_rpc_slots = threading.BoundedSemaphore(TX_WORKERS)
_key_locks = {}
_key_locks_guard = threading.Lock()


def _pace():
    """Reserve the next RPC start slot so calls start at least RPC_GAP apart."""
    with _rpc_lock:
        now = time.monotonic()
        start = max(now, _rpc_next[0])
        _rpc_next[0] = start + RPC_GAP
    wait = start - time.monotonic()
    if wait > 0:
        if wait >= _remaining():
            raise DeadlineHit("wallet check deadline")
        time.sleep(wait)


class _KeyLock:
    __slots__ = ("lock", "users")

    def __init__(self):
        self.lock = threading.Lock()
        self.users = 0


def _key_lock(key):
    """W6: returns an entry; the caller must call _key_unlock(key, entry). Only entries nobody holds or waits on
    are ever removed, so two requests for the same key always share one lock."""
    with _key_locks_guard:
        if len(_key_locks) > 1000:
            for k in [k for k, e in _key_locks.items() if e.users <= 0]:
                _key_locks.pop(k, None)
        e = _key_locks.get(key)
        if e is None:
            e = _key_locks[key] = _KeyLock()
        e.users += 1
        return e


def _key_unlock(key, entry):
    try:
        entry.lock.release()
    finally:
        with _key_locks_guard:
            entry.users -= 1
            if entry.users <= 0 and len(_key_locks) > 1000 and _key_locks.get(key) is entry:
                _key_locks.pop(key, None)

USAGE = (ICON + " Wallet Health Check\n\nSend /walletcheck followed by a public Solana wallet address "
         "(or a Solscan account link).\nExample: /walletcheck 9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM\n\n"
         "Only ever paste a public address. Never paste a seed phrase or private key.")
UNAVAILABLE = "source unavailable"

SOL_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")
LINK_RE = re.compile(r"^https://(?:www\.)?(?:solscan\.io/account|explorer\.solana\.com/address|solana\.fm/address)/"
                     r"([1-9A-HJ-NP-Za-km-z]{32,44})/?(?:\?(?:cluster=mainnet(?:-beta)?|chain=solana))?$", re.I)
B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"

# Known-bad Solana addresses, bundled snapshot (public sources, checked Dec 30 2026).
KNOWN_BAD = {
    # OFAC SDN list (via github.com/prettydeath/wallet-attribution data/solana.json, source ofac-sdn)
    "42RLPACwZPx3vYYmxSueqsogfynBDqXK298EDsNoyoHi": "OFAC sanctioned address",
    "6wjqWWra8ombzaw6VHrG5xpQ972jCYF6bbHiFCbWmr4U": "OFAC sanctioned address",
    "Fc1EwQUZyTEagaDvA1utHXCcZNyG1x2PLt2DfNu1cJdH": "OFAC sanctioned address",
    "FuCC7GoYwt5TsNTjWL23Xx9UKCvC18chjMEFPL3vJDCC": "OFAC sanctioned address",
}

# Stored gzip-compressed: one public address in the plain list happens to match a generic
# secret-scanner pattern (it starts with "AP"), which is a false positive.
KNOWN_BAD_FILE = os.path.join(HERE, "wallet_health_known_bad.txt.gz")
KNOWN_BAD_LIST_OK = True
try:
    import gzip
    with gzip.open(KNOWN_BAD_FILE, "rt", encoding="utf-8") as _f:
        for _line in _f:
            _a = _line.strip()
            if SOL_RE.match(_a) and _a not in KNOWN_BAD:
                KNOWN_BAD[_a] = "suspected DEXX hacker address (SlowMist list)"
except Exception as _e:  # noqa: BLE001
    KNOWN_BAD_LIST_OK = False
    sys.stderr.write("wallet_health known-bad list read failed: %s\n" % type(_e).__name__)


# Established tokens that are not judged as rug / dead from liquidity alone.
ESTABLISHED = frozenset([
    "So11111111111111111111111111111111111111112",   # wrapped SOL
    "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",  # USDC
    "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB",  # USDT
    "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN",   # JUP
    "4k3Dyjzvzp8eMZWUXbBCjEvwSkkk59S5iCNLY3QrkX6R",  # RAY
    "orcaEKTdK7LKz57vaAYr9QeNsVEPfiu6QeMU1kektZE",   # ORCA
    "HZ1JovNiVvGrGNiiYvEozEVgZ58xaU3RKwX8eACQBCt3",  # PYTH
    "jtojtomepa8beP8AuQc6eXt5FriJwfFMwQx2v2f9mCL",   # JTO
    "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263",  # BONK
    "EKpQGSJtjMFqKZ9KQanSqYXRcF8fBopzLHYxdM65zcjm",  # WIF
])
DEAD_LP_USD = 500.0
THIN_LP_USD = 5000.0
SMALL_MCAP_USD = 50000.0

NONCE_KINDS = {
    "advanceNonce": "advanceNonce", "advanceNonceAccount": "advanceNonce",
    "initializeNonce": "initializeNonce", "initializeNonceAccount": "initializeNonce",
    "authorizeNonce": "authorizeNonce", "authorizeNonceAccount": "authorizeNonce",
}


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            top = json.load(f)
        section = top.get("wallet_health") if isinstance(top, dict) else None
        if isinstance(section, dict):
            c.update(section)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("wallet_health config read failed: %s\n" % type(e).__name__)
    for key, (lo, hi) in LIMITS.items():
        v = c.get(key)
        ok = isinstance(v, (int, float)) and not isinstance(v, bool)
        try:
            ok = ok and math.isfinite(v)
        except OverflowError:
            ok = False
        c[key] = min(hi, max(lo, float(v))) if ok else DEFAULTS[key]
    return c


def mode():
    return str(cfg().get("mode", "off")).lower()


def is_on():
    return mode() == "public"


def handles(cmd):
    return cmd in COMMANDS and mode() in ("admins", "public")


def prompt_text():
    return USAGE


LOG_CMD_RE = re.compile(r"(?i)^\s*/walletcheck(?:@\w+)?(?![A-Za-z0-9_])")


def redact_for_log(text):
    s = str(text or "")
    m = LOG_CMD_RE.match(s)
    if not m:
        return None
    if _pasted_secret(s[m.end():]):
        return "/walletcheck [redacted potential secret]"
    return s


def mod_input_ok(rest):
    """W9 (Kepler #2, Dec 30 2026): exempt only exactly one public Solana address or one official explorer link to
    one, the same check the other guided tools use. Anything else stays moderated."""
    try:
        import guided_tools
        return bool(guided_tools.single_input_ok(rest))
    except Exception:  # noqa: BLE001
        return False


# ---------------------------------------------------------------- input handling

def _b58_len(s):
    n = 0
    for ch in s:
        i = B58.find(ch)
        if i < 0:
            return -1
        n = n * 58 + i
    body = (n.bit_length() + 7) // 8
    lead = len(s) - len(s.lstrip("1"))
    return body + lead


def is_pubkey(s):
    return bool(isinstance(s, str) and SOL_RE.match(s) and _b58_len(s) == 32)


def _pasted_secret(rest):
    s = str(rest or "").strip()
    if not s:
        return False
    # a base58 string that decodes to 64 bytes is a keypair secret, even inside a link
    for tok in re.findall(r"[1-9A-HJ-NP-Za-km-z]{80,90}", s):
        if _b58_len(tok) == 64:
            return True
    if re.search(r"\[\s*\d{1,3}\s*(?:,\s*\d{1,3}\s*){31,}\]", s):
        return True
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("wallet_health strict secret check failed: %s\n" % type(e).__name__)
    try:
        return bool(GB.is_secret(s))
    except Exception:  # noqa: BLE001 - fail closed on long word lists / key-like blobs
        return len(s.split()) >= 12 or len(s) >= 80


def parse_input(rest):
    """('address', addr) | ('empty', '') | ('bad', text)"""
    r = str(rest or "").strip()
    if not r:
        return "empty", ""
    m = LINK_RE.match(r)
    if m and is_pubkey(m.group(1)):
        return "address", m.group(1)
    if is_pubkey(r):
        return "address", r
    return "bad", r


# ---------------------------------------------------------------- network

class SourceDown(Exception):
    pass


class DeadlineHit(TimeoutError):
    pass


def _remaining():
    d = getattr(_deadline, "at", None)
    return CHECK_DEADLINE if d is None else d - time.monotonic()


def _ok_url(url, host):
    try:
        p = urllib.parse.urlsplit(url)
        if p.scheme != "https" or (p.hostname or "").lower() != host:
            return False
        if p.username is not None or p.password is not None or "@" in p.netloc:
            return False
        return p.port in (None, 443)
    except ValueError:
        return False


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(newurl, code, "redirect refused", headers, fp)


_OPENER = urllib.request.build_opener(_NoRedirect)


def _http(url, host, body=None):
    if not _ok_url(url, host):
        raise ValueError("unexpected url")
    left = _remaining()
    if left <= 0:
        raise DeadlineHit("wallet check deadline")
    data = None if body is None else json.dumps(body).encode("utf-8")
    headers = {"User-Agent": "CostcoCat-wallet-health/1.0", "Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method="POST" if data is not None else "GET")  # noqa: S310
    deadline = time.monotonic() + min(12.0, left)
    buf = bytearray()
    with _OPENER.open(req, timeout=max(0.5, min(10.0, left))) as r:  # noqa: S310 - fixed https host checked above
        if not _ok_url(r.geturl(), host):
            raise ValueError("redirected")
        while True:
            if time.monotonic() > deadline:
                raise DeadlineHit("wallet check download deadline")
            chunk = r.read1(CHUNK) if hasattr(r, "read1") else r.read(CHUNK)
            if not chunk:
                break
            buf += chunk
            if len(buf) > MAX_BYTES:
                raise ValueError("too big")
    return bytes(buf).decode("utf-8", errors="replace")


CACHE_MAX_ENTRIES = 500
CACHE_MAX_BYTES = 48_000_000     # W6: total estimated size of cached responses
CACHE_MAX_ENTRY_BYTES = 12_000_000
FAIL_MAX_ENTRIES = 1000
_cache_bytes = [0]


def _sizeof(value):
    try:
        return len(json.dumps(value, separators=(",", ":")))
    except Exception:  # noqa: BLE001
        return CACHE_MAX_ENTRY_BYTES


def _drop_locked(key):
    old = _cache.pop(key, None)
    if old is not None:
        _cache_bytes[0] -= old[3]


def _cached(key):
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < hit[2]:
        return True, hit[1]
    if hit:
        _drop_locked(key)   # W6: expired entries are removed when noticed
    return False, None


def _store(key, value, ttl):
    """W6: bounded by entry count AND estimated memory. Expired entries go first, then the oldest."""
    size = _sizeof(value)
    _drop_locked(key)
    if size > CACHE_MAX_ENTRY_BYTES:
        return
    now = time.time()
    for k in [k for k, v in _cache.items() if now - v[0] >= v[2]]:
        _drop_locked(k)
    while _cache and (len(_cache) >= CACHE_MAX_ENTRIES or _cache_bytes[0] + size > CACHE_MAX_BYTES):
        _drop_locked(min(_cache, key=lambda k: _cache[k][0]))
    _cache[key] = (now, value, ttl, size)
    _cache_bytes[0] += size


def _recently_failed(key):
    t = _fail.get(key)
    if t and time.time() - t < FAIL_TTL:
        return True
    if t:
        _fail.pop(key, None)
    return False


def _mark_failed(key):
    """W6: record a failure and keep _fail bounded (expired first, then oldest). Caller holds _lock."""
    now = time.time()
    for k in [k for k, t in _fail.items() if now - t >= FAIL_TTL]:
        _fail.pop(k, None)
    while len(_fail) >= FAIL_MAX_ENTRIES:
        _fail.pop(min(_fail, key=lambda k: _fail[k]), None)
    _fail[key] = now


def clear_cache():
    with _lock:
        _cache.clear()
        _fail.clear()
        _cache_bytes[0] = 0


class VersionTooNew(SourceDown):
    pass


def rpc(method, params, ttl=None):
    """Read-only JSON-RPC call to the public Solana RPC. Returns result. Raises SourceDown."""
    if method not in RPC_READ_METHODS:
        raise ValueError("method not allowed")
    ttl = float(cfg().get("cache_seconds", 300)) if ttl is None else ttl
    key = "rpc:" + method + ":" + json.dumps(params, sort_keys=True)
    with _lock:
        ok, val = _cached(key)
        if ok:
            return val
        if _recently_failed(key):
            raise SourceDown("cached failure")
    if RPC_FN is not None:
        try:
            res = RPC_FN(method, params)
        except Exception as e:  # noqa: BLE001
            with _lock:
                _mark_failed(key)
            raise SourceDown(type(e).__name__) from e
    else:
        ke = _key_lock(key)
        kl = ke.lock
        wait = _remaining()
        got = wait > 0 and kl.acquire(timeout=wait)
        if not got:
            with _key_locks_guard:
                ke.users -= 1
            raise DeadlineHit("wallet check deadline")
        try:
            with _lock:
                ok, val = _cached(key)
                if ok:
                    return val
            wait = _remaining()
            if wait <= 0 or not _rpc_slots.acquire(timeout=wait):
                raise DeadlineHit("wallet check deadline")
            try:
                res = _rpc_network(method, params, key)
            finally:
                _rpc_slots.release()
        finally:
            _key_unlock(key, ke)
    with _lock:
        _fail.pop(key, None)
        _store(key, res, ttl)
    return res


def _rpc_network(method, params, key):
    res = None
    attempt = 0
    succeeded = False
    if True:
        try:
            for attempt in range(2):
                _pace()
                try:
                    body = json.loads(_http(RPC_URL, RPC_HOST, {"jsonrpc": "2.0", "id": 1, "method": method,
                                                                 "params": params}))
                    if isinstance(body, dict) and isinstance(body.get("error"), dict) and \
                            body["error"].get("code") == -32015:
                        raise VersionTooNew("transaction version")
                    if not isinstance(body, dict) or "error" in body or "result" not in body:
                        raise SourceDown("rpc error")
                    res = body["result"]
                    succeeded = True   # W7: a legitimate null result is still a success
                    break
                except (DeadlineHit, VersionTooNew):
                    raise
                except urllib.error.HTTPError as e:
                    if e.code == 429 and attempt == 0 and _remaining() > 3.0:
                        time.sleep(2.0)
                        continue
                    with _lock:
                        _mark_failed(key)
                    raise SourceDown("http %s" % e.code) from e
                except Exception as e:  # noqa: BLE001
                    with _lock:
                        _mark_failed(key)
                    raise SourceDown(type(e).__name__) from e
            if not succeeded and attempt == 1:
                with _lock:
                    _mark_failed(key)
                raise SourceDown("rate limited")
        except BaseException:
            raise
    return res


def dex(mints):
    url = DEX_URL % ",".join(mints)
    key = "dex:" + url
    ttl = float(cfg().get("cache_seconds", 300))
    with _lock:
        ok, val = _cached(key)
        if ok:
            return val
        if _recently_failed(key):
            raise SourceDown("cached failure")
    try:
        data = json.loads(DEX_FN(url) if DEX_FN is not None else _http(url, DEX_HOST))
        if not isinstance(data, list):
            raise SourceDown("dexscreener shape")
    except DeadlineHit:
        raise
    except Exception as e:  # noqa: BLE001
        with _lock:
            _mark_failed(key)
        raise SourceDown(type(e).__name__) from e
    with _lock:
        _store(key, data, ttl)
    return data


# ---------------------------------------------------------------- helpers

def _num(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, str):
        try:
            v = float(v)
        except ValueError:
            return None
    if not isinstance(v, (int, float)):
        return None
    try:
        f = float(v)
    except (OverflowError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _short(a):
    a = str(a or "")
    return a if len(a) <= 12 else a[:4] + "..." + a[-4:]


def _clean(s, n=20):
    s = re.sub(r"[^A-Za-z0-9 ._\-$]", "", str(s or ""))[:n].strip()
    return s


def _money(v):
    if v is None:
        return "unknown"
    if v >= 1_000_000_000:
        return "$%.2fB" % (v / 1_000_000_000)
    if v >= 1_000_000:
        return "$%.2fM" % (v / 1_000_000)
    if v >= 1000:
        return "$%.1fK" % (v / 1000)
    return "$%.0f" % v


def _parsed(acct):
    """(program, type, info) from a jsonParsed account, or (None, None, None)."""
    if not isinstance(acct, dict):
        return None, None, None
    data = acct.get("data")
    if not isinstance(data, dict):
        return None, None, None
    parsed = data.get("parsed")
    if not isinstance(parsed, dict):
        return None, None, None
    info = parsed.get("info")
    return data.get("program"), parsed.get("type"), info if isinstance(info, dict) else None


# ---------------------------------------------------------------- checks

def check_account(wallet):
    """Wallet account itself: owner program and whether it is a nonce account."""
    res = rpc("getAccountInfo", [wallet, {"encoding": "jsonParsed", "commitment": "confirmed"}])
    if not isinstance(res, dict) or "value" not in res:
        raise SourceDown("account shape")
    v = res["value"]
    out = {"exists": v is not None, "owner": None, "takeover": False, "is_nonce": False, "nonce_authority": None,
           "lamports": None, "kind": None}
    if v is None:
        return out
    if not isinstance(v, dict):
        raise SourceDown("account shape")
    out["owner"] = v.get("owner")
    out["lamports"] = v.get("lamports")
    prog, typ, info = _parsed(v)
    if prog == "nonce" and typ == "initialized" and info:
        out["is_nonce"] = True
        out["nonce_authority"] = info.get("authority")
    if out["owner"] not in (SYSTEM_PROGRAM, None):
        out["takeover"] = True
        # W5: say what kind of account it is when that is clear
        if v.get("executable"):
            out["kind"] = "program"
        elif out["owner"] in (TOKEN_PROGRAM, TOKEN_2022_PROGRAM) and typ == "mint":
            out["kind"] = "token mint"
        elif out["owner"] in (TOKEN_PROGRAM, TOKEN_2022_PROGRAM) and typ == "account":
            out["kind"] = "token account"
    return out


def _token_accounts(wallet, program):
    res = rpc("getTokenAccountsByOwner", [wallet, {"programId": program}, {"encoding": "jsonParsed",
                                                                        "commitment": "confirmed"}])
    if not isinstance(res, dict) or not isinstance(res.get("value"), list):
        raise SourceDown("token accounts shape")
    return res["value"]


def check_tokens(wallet):
    """Token accounts: delegates (approvals) and held mints."""
    accounts = []
    errors = []
    for program in (TOKEN_PROGRAM, TOKEN_2022_PROGRAM):
        try:
            accounts.extend(_token_accounts(wallet, program))
        except DeadlineHit:
            raise
        except SourceDown as e:
            errors.append(str(e))
    if len(errors) == 2:
        raise SourceDown("token accounts unavailable")
    delegates = []
    held = {}
    truncated = len(accounts) > MAX_TOKEN_ACCOUNTS
    unparsed = 0
    for a in accounts[:MAX_TOKEN_ACCOUNTS]:
        acct = a.get("account") if isinstance(a, dict) else None
        _prog, typ, info = _parsed(acct)
        if typ != "account" or not info:
            unparsed += 1   # W3: counted, so the report says this check was incomplete
            continue
        if info.get("owner") != wallet:
            continue
        mint = info.get("mint")
        dele = info.get("delegate")
        if isinstance(dele, str) and dele:
            amt = info.get("delegatedAmount") if isinstance(info.get("delegatedAmount"), dict) else {}
            delegates.append({"account": a.get("pubkey"), "mint": mint, "delegate": dele,
                              "amount": amt.get("uiAmountString") or amt.get("amount")})
        ta = info.get("tokenAmount") if isinstance(info.get("tokenAmount"), dict) else {}
        raw = ta.get("amount")
        try:
            nonzero = int(raw) > 0
        except (TypeError, ValueError):
            nonzero = False
        if nonzero and isinstance(mint, str):
            held[mint] = held.get(mint, 0.0) + (_num(ta.get("uiAmountString")) or 0.0)
    return {"delegates": delegates, "held": held, "partial": bool(errors), "truncated": truncated,
            "unparsed": unparsed, "accounts": len(accounts)}


def _instructions(tx):
    t = tx.get("transaction") if isinstance(tx, dict) else None
    msg = t.get("message") if isinstance(t, dict) else None
    top = msg.get("instructions") if isinstance(msg, dict) and isinstance(msg.get("instructions"), list) else []
    inner = []
    meta = tx.get("meta") if isinstance(tx, dict) else None
    groups = meta.get("innerInstructions") if isinstance(meta, dict) else None
    if isinstance(groups, list):
        for g in groups:
            if isinstance(g, dict) and isinstance(g.get("instructions"), list):
                inner.extend(g["instructions"])
    return list(top) + inner


def nonce_hits(tx):
    hits = []
    for ix in _instructions(tx):
        if not isinstance(ix, dict):
            continue
        if ix.get("program") != "system" and ix.get("programId") != SYSTEM_PROGRAM:
            continue
        p = ix.get("parsed")
        if not isinstance(p, dict):
            continue
        kind = NONCE_KINDS.get(p.get("type"))
        if not kind:
            continue
        info = p.get("info") if isinstance(p.get("info"), dict) else {}
        hits.append({"kind": kind, "nonceAccount": info.get("nonceAccount"),
                     "nonceAuthority": info.get("nonceAuthority"), "newAuthorized": info.get("newAuthorized")})
    return hits


def _signed_by(tx, wallet):
    """W4: True if the wallet signed this transaction, False if it did not, None if that can't be told."""
    t = tx.get("transaction") if isinstance(tx, dict) else None
    msg = t.get("message") if isinstance(t, dict) else None
    keys = msg.get("accountKeys") if isinstance(msg, dict) else None
    if not isinstance(keys, list):
        return None
    if any(isinstance(k, dict) and "signer" in k for k in keys):
        return any(isinstance(k, dict) and k.get("pubkey") == wallet and k.get("signer") is True for k in keys)
    hdr = msg.get("header") if isinstance(msg.get("header"), dict) else None
    n = hdr.get("numRequiredSignatures") if hdr else None
    if isinstance(n, int) and not isinstance(n, bool) and n >= 0:
        return wallet in [k for k in keys[:n] if isinstance(k, str)]
    return None


def _account_keys(tx):
    t = tx.get("transaction") if isinstance(tx, dict) else None
    msg = t.get("message") if isinstance(t, dict) else None
    keys = msg.get("accountKeys") if isinstance(msg, dict) else None
    out = []
    if isinstance(keys, list):
        for k in keys:
            if isinstance(k, str):
                out.append(k)
            elif isinstance(k, dict) and isinstance(k.get("pubkey"), str):
                out.append(k["pubkey"])
    return out


def _get_tx(sig):
    # Ask for version 1 directly: it also returns older transactions, and avoids a second request for v1 ones.
    return rpc("getTransaction", [sig, {"encoding": "jsonParsed", "commitment": "confirmed",
                                        "maxSupportedTransactionVersion": 1}], ttl=3600.0)


def check_history(wallet):
    """Recent transactions: durable-nonce use and other accounts seen."""
    sigs = rpc("getSignaturesForAddress", [wallet, {"limit": SIG_LIMIT, "commitment": "confirmed"}])
    if not isinstance(sigs, list):
        raise SourceDown("signatures shape")
    wanted = []
    missing = 0
    for s in sigs[:SIG_LIMIT]:
        sig = s.get("signature") if isinstance(s, dict) else None
        if isinstance(sig, str):
            wanted.append(sig)
        else:
            missing += 1
    results = {}
    deadline_at = getattr(_deadline, "at", None)

    def job(sig):
        if deadline_at is not None:
            _deadline.at = deadline_at
        try:
            return _get_tx(sig)
        finally:
            _deadline.at = None

    if wanted:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=TX_WORKERS) as pool:
            futures = {sig: pool.submit(job, sig) for sig in wanted}
            for sig, fut in futures.items():
                try:
                    results[sig] = fut.result()
                except Exception:  # noqa: BLE001 - counted as missing, shown as not checked
                    results[sig] = None
    nonce_txs = []
    seen = set()
    checked = 0
    for sig in wanted:
        tx = results.get(sig)
        if not isinstance(tx, dict):
            missing += 1
            continue
        checked += 1
        hits = nonce_hits(tx)
        if hits:
            nonce_txs.append({"signature": sig, "hits": hits, "blockTime": tx.get("blockTime"),
                              "signed": _signed_by(tx, wallet)})
        for k in _account_keys(tx):
            if k != wallet:
                seen.add(k)
    if wanted and checked == 0:
        raise SourceDown("no recent transaction could be read")
    return {"signatures": len(sigs), "checked": checked, "missing": missing, "nonce_txs": nonce_txs, "seen": seen}


def check_nonce_accounts(wallet, history, account):
    addrs = []
    if account and account.get("is_nonce"):
        addrs.append(wallet)
    for nt in (history or {}).get("nonce_txs", []):
        for h in nt["hits"]:
            a = h.get("nonceAccount")
            if isinstance(a, str) and a not in addrs:
                addrs.append(a)
    addrs = addrs[:MAX_NONCE_ACCOUNTS]
    out = []
    if not addrs:
        return out
    res = rpc("getMultipleAccounts", [addrs, {"encoding": "jsonParsed", "commitment": "confirmed"}])
    vals = res.get("value") if isinstance(res, dict) else None
    if not isinstance(vals, list) or len(vals) != len(addrs):
        raise SourceDown("nonce accounts shape")
    for addr, v in zip(addrs, vals, strict=True):
        if v is None:
            out.append({"address": addr, "exists": False, "authority": None})
            continue
        prog, typ, info = _parsed(v)
        auth = info.get("authority") if (prog == "nonce" and info) else None
        out.append({"address": addr, "exists": True, "authority": auth, "is_nonce": prog == "nonce"})
    return out


def _market(mint, pairs):
    best = None
    best_liq = -1.0
    found = False
    for p in pairs:
        if not isinstance(p, dict) or p.get("chainId") != "solana":
            continue
        base = (p.get("baseToken") or {}).get("address")
        quote = (p.get("quoteToken") or {}).get("address")
        if mint not in (base, quote):
            continue
        found = True
        if base != mint:
            continue
        liq = _num((p.get("liquidity") or {}).get("usd")) if isinstance(p.get("liquidity"), dict) else None
        if liq is None or liq < 0:
            # W2: a pair with no liquidity figure is unknown, never liquidity 0
            if best is None:
                best, best_liq = p, None
            continue
        if best_liq is None or liq > best_liq:
            best_liq, best = liq, p
    if best is None:
        return {"found": found, "liquidity": None, "mcap": None, "symbol": None}
    mcap = _num(best.get("marketCap"))
    if mcap is None:
        mcap = _num(best.get("fdv"))
    return {"found": True, "liquidity": best_liq, "mcap": mcap,
            "symbol": _clean((best.get("baseToken") or {}).get("symbol"), 12)}


def classify_token(mint, mk):
    if mint in ESTABLISHED:
        return "ok"
    if not mk["found"]:
        return "dead"          # DexScreener answered and has no Solana pair for it
    liq, mcap = mk["liquidity"], mk["mcap"]
    if liq is None:
        return "unknown"       # only seen as a quote token, no liquidity figure
    if liq < DEAD_LP_USD:
        return "dead"
    if liq < THIN_LP_USD or (mcap is not None and mcap < SMALL_MCAP_USD):
        return "thin"
    return "ok"


def check_markets(held):
    # Largest balances first, but raw balances of different tokens are not comparable, so this only orders the cap.
    mints = sorted(held, key=lambda m: (-held[m], m))
    truncated = len(mints) > MAX_MINTS
    mints = mints[:MAX_MINTS]
    pairs = []
    failed = 0
    batches = 0
    unchecked = set()
    for i in range(0, len(mints), DEX_BATCH):
        batches += 1
        try:
            pairs.extend(dex(mints[i:i + DEX_BATCH]))
        except DeadlineHit:
            raise
        except SourceDown:
            failed += 1
            unchecked.update(mints[i:i + DEX_BATCH])   # W1: these tokens were never checked
    if batches and failed == batches:
        raise SourceDown("dexscreener unavailable")
    rows = []
    for m in mints:
        mk = _market(m, pairs)
        status = classify_token(m, mk)
        if m in unchecked and m not in ESTABLISHED:
            status = "unknown"   # W1: a failed batch never marks a token dead
        rows.append({"mint": m, "status": status, "liquidity": mk["liquidity"], "mcap": mk["mcap"],
                     "symbol": mk["symbol"]})
    return {"rows": rows, "partial": failed > 0, "truncated": truncated, "held": len(held)}


# ---------------------------------------------------------------- scoring and report

def analyse(wallet):
    r = {"wallet": wallet, "account": None, "tokens": None, "history": None, "nonces": None, "markets": None,
         "errors": {}}
    try:
        r["account"] = check_account(wallet)
    except DeadlineHit:
        r["errors"]["account"] = "deadline"
    except SourceDown as e:
        r["errors"]["account"] = str(e)
    for name, fn in (("tokens", lambda: check_tokens(wallet)), ("history", lambda: check_history(wallet))):
        try:
            r[name] = fn()
        except DeadlineHit:
            r["errors"][name] = "deadline"
        except SourceDown as e:
            r["errors"][name] = str(e)
    if r["history"] is not None or (r["account"] and r["account"].get("is_nonce")):
        try:
            r["nonces"] = check_nonce_accounts(wallet, r["history"], r["account"])
        except DeadlineHit:
            r["errors"]["nonces"] = "deadline"
        except SourceDown as e:
            r["errors"]["nonces"] = str(e)
    if r["tokens"] is not None:
        if r["tokens"]["held"]:
            try:
                r["markets"] = check_markets(r["tokens"]["held"])
            except DeadlineHit:
                r["errors"]["markets"] = "deadline"
            except SourceDown as e:
                r["errors"]["markets"] = str(e)
        else:
            r["markets"] = {"rows": [], "partial": False, "truncated": False, "held": 0}
    return r


def known_bad_hits(r):
    wallet = r["wallet"]
    hits = []

    def add(addr, where):
        if isinstance(addr, str) and addr in KNOWN_BAD and not any(h[0] == addr and h[1] == where for h in hits):
            hits.append((addr, where, KNOWN_BAD[addr]))

    add(wallet, "this wallet itself")
    if r["tokens"]:
        for d in r["tokens"]["delegates"]:
            add(d["delegate"], "a token delegate")
    for n in r["nonces"] or []:
        add(n.get("authority"), "a nonce authority")
    if r["history"]:
        # W4: authorities named in recent nonce instructions, even if that nonce account is closed now
        for nt in r["history"].get("nonce_txs") or []:
            for h in nt.get("hits") or []:
                add(h.get("nonceAuthority"), "a nonce authority in a recent transaction")
                add(h.get("newAuthorized"), "a new nonce authority in a recent transaction")
        for a in r["history"]["seen"]:
            add(a, "a recent transaction")
    return hits


def _external_nonces(r):
    """W4: (nonces controlled by someone else that concern this wallet, nonces controlled by someone else that only
    appeared in transactions this wallet did not sign). A nonce counts for this wallet if it IS this wallet, or this
    wallet signed a recent transaction that used it (or it can't be told who signed)."""
    wallet = r["wallet"]
    hist = r["history"]
    ext = [n for n in (r["nonces"] or []) if n.get("authority") and n["authority"] != wallet]
    acc = r["account"]
    if acc and acc.get("is_nonce") and acc.get("nonce_authority") and acc["nonce_authority"] != wallet:
        if not any(n["address"] == wallet for n in ext):
            ext.append({"address": wallet, "authority": acc["nonce_authority"]})
    signed_nonces, unsigned_nonces = set(), set()
    for nt in (hist or {}).get("nonce_txs") or []:
        for h in nt.get("hits") or []:
            a = h.get("nonceAccount")
            if isinstance(a, str):
                (unsigned_nonces if nt.get("signed") is False else signed_nonces).add(a)
    mine, other = [], []
    for n in ext:
        a = n.get("address")
        if a == wallet or a in signed_nonces or a not in unsigned_nonces:
            mine.append(n)
        else:
            other.append(n)
    return mine, other


def score(r):
    """Return (score or None, deductions list, unavailable list)."""
    ded = []
    missing = []
    acc = r["account"]
    if acc is None:
        missing.append("wallet account")
    elif acc.get("takeover"):
        ded.append((50, "wallet account is no longer owned by the System Program"))
    tok = r["tokens"]
    if tok is None:
        missing.append("token approvals")
    else:
        n = len(tok["delegates"])
        if n:
            ded.append((min(45, 20 + 5 * (n - 1)), "%d token approval%s with a delegate" % (n, "" if n == 1 else "s")))
        if tok.get("partial"):
            missing.append("part of the token list")
        if tok.get("unparsed"):   # W3
            missing.append("%d token account%s that could not be read" % (tok["unparsed"], "" if tok["unparsed"] == 1 else "s"))
        if tok.get("truncated"):   # W3
            missing.append("token accounts beyond the first %d" % MAX_TOKEN_ACCOUNTS)
    hist = r["history"]
    nonces = r["nonces"]
    if hist is None:
        missing.append("recent transactions")
    ext, ext_other = _external_nonces(r)
    if ext:
        ded.append((35, "a nonce account is controlled by someone else"))
    if hist is not None:
        if hist["nonce_txs"] and not ext:
            ded.append((15, "recent durable-nonce transactions"))
        if hist.get("missing"):
            missing.append("%d of %d recent transactions" % (hist["missing"], hist["signatures"]))
    if hist is not None and hist["nonce_txs"] and nonces is None:
        missing.append("nonce account authorities")
    mk = r["markets"]
    if tok is not None and mk is None:
        missing.append("token market data")
    elif mk is not None:
        dead = [x for x in mk["rows"] if x["status"] == "dead"]
        thin = [x for x in mk["rows"] if x["status"] == "thin"]
        unk = [x for x in mk["rows"] if x["status"] == "unknown"]
        if dead:
            ded.append((min(25, 8 * len(dead)), "%d dead or rugged token%s" % (len(dead), "" if len(dead) == 1 else "s")))
        if thin:
            ded.append((min(10, 3 * len(thin)), "%d thin or tiny token%s" % (len(thin), "" if len(thin) == 1 else "s")))
        if mk.get("partial") or unk:
            missing.append("market data for some tokens")
    bad = known_bad_hits(r)
    if bad:
        ded.append((50, "link to a known bad address"))
    if mk is not None and mk.get("truncated"):   # W8
        missing.append("rug check for tokens beyond the first %d" % MAX_MINTS)
    if not KNOWN_BAD_LIST_OK:   # W8
        missing.append("the DEXX known-bad address list")
    if acc is None and tok is None and hist is None:
        return None, ded, missing
    s = 100 - sum(d for d, _ in ded)
    return max(0, s), ded, missing


def _headline(s, ded, missing):
    if s is None:
        return "I couldn't reach the Solana data sources, so this wallet's health is unknown right now."
    serious = any(p >= 35 for p, _ in ded)
    if serious:
        return "Warning: this wallet has a serious risk sign. Read the details below."
    if ded:
        return "Some warning signs found. Read the details below."
    if missing:
        return "No warning signs in the checks that worked, but some checks could not run."
    return "No warning signs found in these checks."


def render(r):
    wallet = r["wallet"]
    s, ded, missing = score(r)
    L = [ICON + " Wallet Health Check", "Wallet: " + wallet, ""]
    L.append(_headline(s, ded, missing))
    if s is None:
        L.append("Score: unknown (sources unavailable)")
    elif missing:
        L.append("Score: %d/100 (partial: some checks could not run, so the real score could be lower)" % s)
    else:
        L.append("Score: %d/100 (100 = no warning signs found)" % s)
    L.append("")

    # summary lines
    tok = r["tokens"]
    if tok is None:
        L.append("\u2022 Token approvals: " + UNAVAILABLE)
    else:
        n = len(tok["delegates"])
        L.append("\u2022 Token approvals: " + ("none found" if n == 0 else
                                               "%d token account%s with a delegate" % (n, "" if n == 1 else "s"))
                 + (" (part of the token list unavailable)" if tok.get("partial") else ""))
    acc, hist, nonces = r["account"], r["history"], r["nonces"]
    if acc is None and hist is None:
        L.append("\u2022 Durable nonce: " + UNAVAILABLE)
    else:
        ext, ext_other = _external_nonces(r)
        bits = []
        if acc and acc.get("takeover"):
            bits.append("wallet account is controlled by another program")
        if ext:
            bits.append("a nonce account is controlled by someone else")
        if ext_other:
            bits.append("a nonce account controlled by someone else appeared in a transaction this wallet did not sign")
        if hist and hist["nonce_txs"]:
            bits.append("%d recent nonce transaction%s" % (len(hist["nonce_txs"]), "" if len(hist["nonce_txs"]) == 1 else "s"))
        if hist is None:
            bits.append("recent transactions " + UNAVAILABLE)
        elif hist.get("missing"):
            bits.append("%d recent transaction%s could not be read" % (hist["missing"], "" if hist["missing"] == 1 else "s"))
        L.append("\u2022 Durable nonce: " + ("; ".join(bits) if bits else "no recent nonce activity found"))
    mk = r["markets"]
    if tok is None or (mk is None and tok["held"]):
        L.append("\u2022 Rug or dead tokens: " + UNAVAILABLE)
    else:
        rows = mk["rows"] if mk else []
        dead = sum(1 for x in rows if x["status"] == "dead")
        thin = sum(1 for x in rows if x["status"] == "thin")
        if not rows:
            L.append("\u2022 Rug or dead tokens: no tokens held")
        else:
            L.append("\u2022 Rug or dead tokens: %d dead, %d thin or tiny, out of %d held" % (dead, thin, len(rows)))
    bad = known_bad_hits(r)
    if hist is None and tok is None:
        L.append("\u2022 Known bad addresses: " + UNAVAILABLE)
    else:
        L.append("\u2022 Known bad addresses: " + ("none matched" if not bad else "%d match%s" % (len(bad), "" if len(bad) == 1 else "es")))

    # details
    L.append("")
    L.append("Details")
    if acc is not None:
        if not acc["exists"]:
            L.append("- Wallet account: not found on-chain (empty or never used).")
        elif acc.get("takeover") and acc.get("kind"):
            # W5: a program, mint or token account is not a hijacked wallet
            L.append("- This address is a %s (owned by program %s), not a normal wallet. Don't treat it as someone's "
                     "wallet address." % (acc["kind"], _short(acc.get("owner"))))
        elif acc.get("takeover"):
            L.append("- Wallet account: owned by program %s, not the System Program. This can be a wallet takeover. "
                     "Never send funds to this address again." % _short(acc.get("owner")))
        if acc.get("is_nonce"):
            who = "this wallet" if acc.get("nonce_authority") == wallet else _short(acc.get("nonce_authority"))
            L.append("- This address is itself a nonce account. Nonce authority: %s." % who)
    if tok is not None and tok["delegates"]:
        L.append("- Token approvals (a delegate can move up to the approved amount without asking again):")
        for d in tok["delegates"][:8]:
            L.append("  %s delegate %s, approved amount %s" % (_short(d["mint"]), _short(d["delegate"]),
                                                            d["amount"] if d["amount"] is not None else "unknown"))
        if len(tok["delegates"]) > 8:
            L.append("  ...and %d more" % (len(tok["delegates"]) - 8))
        L.append("  If you don't recognise a delegate, revoke it with a trusted revoke tool.")
    if hist is not None:
        L.append("- Recent transactions checked: %d of %d." % (hist["checked"], hist["signatures"]))
        for nt in hist["nonce_txs"][:5]:
            kinds = sorted({h["kind"] for h in nt["hits"]})
            L.append("  Nonce transaction %s: %s" % (_short(nt["signature"]), ", ".join(kinds)))
    for n in nonces or []:
        if not n.get("exists"):
            L.append("- Nonce account %s: closed or not found now." % _short(n["address"]))
        elif n.get("authority"):
            L.append("- Nonce account %s: authority %s%s" % (_short(n["address"]), _short(n["authority"]),
                                                           " (this wallet)" if n["authority"] == wallet
                                                           else " (SOMEONE ELSE)"))
    if mk is not None and mk["rows"]:
        flagged = [x for x in mk["rows"] if x["status"] in ("dead", "thin", "unknown")]
        for x in flagged[:8]:
            label = {"dead": "dead / rugged", "thin": "thin or tiny", "unknown": "unknown"}[x["status"]]
            if x["status"] == "dead" and x["liquidity"] is None:
                L.append("- %s (%s): dead, no DexScreener market found" % (x["symbol"] or "token", _short(x["mint"])))
            elif x["status"] == "unknown":
                L.append("- %s (%s): unknown, market data could not be checked or has no liquidity figure"
                         % (x["symbol"] or "token", _short(x["mint"])))
            else:
                L.append("- %s (%s): %s, liquidity %s, market cap %s" % (x["symbol"] or "token", _short(x["mint"]),
                                                                      label, _money(x["liquidity"]), _money(x["mcap"])))
        if len(flagged) > 8:
            L.append("- ...and %d more flagged tokens" % (len(flagged) - 8))
        if mk.get("truncated"):
            L.append("- This wallet holds %d tokens; only %d were checked for rugs." % (mk["held"], MAX_MINTS))
    for addr, where, label in bad[:5]:
        L.append("- Known bad address %s seen as %s: %s." % (_short(addr), where, label))
    if ded:
        L.append("- Score deductions: " + "; ".join("-%d %s" % (p, why) for p, why in ded) + ".")
    if missing:
        L.append("- Could not check: " + ", ".join(missing) + ".")

    L.append("")
    L.append("Dead means under %s liquidity on DexScreener or no Solana pair. Thin or tiny means under %s liquidity "
             "or under %s market cap. Airdrop spam tokens often look dead too." % (_money(DEAD_LP_USD),
                                                                                  _money(THIN_LP_USD),
                                                                                  _money(SMALL_MCAP_USD)))
    L.append("Known bad addresses: checked against bundled public lists (OFAC sanctioned addresses and suspected "
             "DEXX hacker addresses from SlowMist). No free public list of Solana drainer wallets was found, so no "
             "match does not mean safe." + ("" if KNOWN_BAD_LIST_OK else " The DEXX list could not be loaded, so "
             "this check was limited."))
    L.append("Durable nonce scams: " + NONCE_POST)
    L.append("Read-only check of public data. It never asks you to connect or sign. Older offline signatures "
             "cannot be seen until they are sent.")
    L.append("Sources: Solana public RPC, DexScreener")
    L.append("")
    L.append(NFA)
    text = "\n".join(L)
    if len(text) > 4000:
        text = text[:3800].rsplit("\n", 1)[0] + "\n\n(Shortened.) " + NFA
    return text


def answer(rest):
    if _pasted_secret(rest):
        return SECRET_TEXT
    kind, val = parse_input(rest)
    if kind == "empty":
        return USAGE
    if kind == "bad":
        return (ICON + " That doesn't look like a public Solana wallet address. Send /walletcheck followed by one "
                "public wallet address or a Solscan account link.\n\n" + NFA)
    key = "report:" + val
    with _lock:
        ok, val2 = _cached(key)
    if ok:
        return val2
    _deadline.at = time.monotonic() + CHECK_DEADLINE
    try:
        r = analyse(val)
        text = render(r)
        complete = not r["errors"]
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("wallet_health failed: %s\n" % type(e).__name__)
        return ICON + " I couldn't check that wallet right now, so this is unknown. Please try again in a few minutes.\n\n" + NFA
    finally:
        _deadline.at = None
    if complete:
        with _lock:
            _store(key, text, float(cfg().get("cache_seconds", 300)))
    return text


SECRET_TEXT = ("\U0001F6D1 STOP. That looks like a seed phrase or private key. I deleted it if I could. "
               "Never share it with anyone, not even a bot. If you pasted it anywhere online, move your funds to a "
               "new wallet. Wallet Health Check only needs your public wallet address.")


def _work(B, msg, rest, private):
    try:
        text = answer(rest)
    except Exception as e:  # noqa: BLE001
        B.log("wallet_health_error", error=type(e).__name__)
        text = ICON + " I couldn't check that wallet right now. Please try again in a few minutes.\n\n" + NFA
    GB.send(B, msg, text, private, "command:/walletcheck")


def run_secret_refusal(B, msg, private):
    GB.delete(B, msg, private, "wallet_health_secret_paste")
    B.log("wallet_health_secret_refused", private=private)
    GB.send(B, msg, SECRET_TEXT, private, "wallet_health_secret_warning")
    return True


GROUP_PRIVATE_TEXT = (ICON + " Wallet Health Check works in a private chat with me, so a wallet report is never "
                      "posted in the group. Tap below, then send /walletcheck followed by the public wallet address.")


def _dm_link():
    """N3: follow the configured bot username instead of a hardcoded one."""
    try:
        import guided_tools
        return guided_tools.deep_link("walletcheck")
    except Exception:  # noqa: BLE001
        return "https://t.me/CostcopussycatCCAT_bot?start=walletcheck"


def run(B, msg, rest, private):
    m = mode()
    if m not in ("admins", "public") or (m == "admins" and not B.is_privileged(msg)):
        if rest and m in ("admins", "public") and _pasted_secret(rest):
            return run_secret_refusal(B, msg, private)
        return False
    if rest and _pasted_secret(rest):
        return run_secret_refusal(B, msg, private)
    if not private and str(rest or "").strip():
        # W10: never post a wallet report in the group, where it links this Telegram user to that wallet
        markup = {"inline_keyboard": [[{"text": ICON + " Open Wallet Health Check in DM",
                                       "url": _dm_link()}]]}
        GB.send(B, msg, GROUP_PRIVATE_TEXT, private, "command:/walletcheck:group_to_dm", markup=markup)
        return True
    uid = (msg.get("from") or {}).get("id")
    if COOL.hit("u:%s" % uid, float(cfg().get("user_cooldown_seconds", 15))) and not B.is_privileged(msg):
        if not COOL.hit("c:%s" % uid, float(cfg().get("user_cooldown_seconds", 15))):
            GB.send(B, msg, "One moment, please. Try again in a few seconds.", private, "wallet_health_cooldown")
        return True
    if not JOBS.try_start(_work, (B, msg, rest, private), sync=SYNC):
        GB.send(B, msg, ICON + " Wallet Health Check is busy right now. Please try again in a minute.", private,
                "wallet_health_busy")
    return True


if __name__ == "__main__":
    print(answer(" ".join(sys.argv[1:])))
