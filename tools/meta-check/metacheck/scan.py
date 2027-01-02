"""Name & Logo Change Check scanner (read-only).

Given a Solana token mint, a pool address, a $TICKER, or a DexScreener / Solscan / pump.fun link, answers
"can someone still change this coin's name, logo or links, and was it changed recently?"

Steps:
1. getAccountInfo(mint, jsonParsed): classic SPL Token or Token-2022, mint / freeze authority.
2. Token-2022 with a tokenMetadata extension: read updateAuthority, name, symbol, uri, and the metadataPointer
   (pointer authority, and whether the metadata lives in another account). Token-2022 mints without that
   extension can still carry Metaplex metadata, so step 3 is tried for them too.
3. Metaplex: derive the metadata PDA ["metadata", metaqbxx..., mint] locally and read it (base64). Decode the
   update authority, name, symbol, uri and is_mutable.
4. Fetch the metadata JSON at the uri (IPFS via public gateways, Arweave, or https; short timeout, size cap,
   public hosts only, redirects checked) to list the website / X / Telegram links as defanged plain text.
   Listed link domains are checked against the local /link phishing/drainer blocklist (read-only).
5. Compare the update authority with the creator (RugCheck creator, Jupiter dev, GeckoTerminal developer).
6. History hint (bounded): recent signatures of the metadata account (one page) and up to HIST_TX_CAP
   transactions, looking for Metaplex UpdateMetadataAccount / UpdateMetadataAccountV2 / Update, or Token-2022
   UpdateField / RemoveKey / UpdateAuthority, or a MetadataPointer change. Creation is not a change.

Sources (free, public): Solana RPC (mainnet-beta, Pocket, PublicNode), RugCheck, Jupiter lite, GeckoTerminal,
DexScreener, public IPFS / Arweave gateways. Helius and Birdeye are not needed. Information only.
"""
import base64
import ipaddress
import json
import os
import re
import socket
import struct
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from . import net
from .addresses import is_solana_address
from .ata import SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM, find_program_address
from .base58 import decode_base58
from .ed25519 import is_on_curve_address

SYSTEM = "11111111111111111111111111111111"
METAPLEX = "metaqbxxUerdq28cj1RbAWkYQm3ybzjb6a8bt518x1s"
TOKEN_PROGRAMS = {SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM}
WSOL = "So11111111111111111111111111111111111111112"
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
USDT = "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB"
QUOTES = {WSOL, USDC, USDT}
DEX_PROGRAMS = {
    "pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA", "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P",
    "675kPX9MHTjS2zt1qfr1NYHuzeLXfQM9H24wFSUt1Mp8", "CPMMoo8L3F4NbTegBCKVNunggL7H1ZpdTHKxQB5qKP1C",
    "CAMMCzo5YL8w4VFF8KVHrK22GGUsp5VTaW7grrKgrWqK", "LanMV9sAd7wArD4vJFi2qDdfnVhFxYSUg6eADduJ3uj",
    "LBUZKhRxPF3XUpBCjp4YzTKgLccjZhTSDM9YuVaPwxo", "Eo7WjKq67rjJQSZxS6z3YkapzY3eMj6Xy8X5EQVn5UaB",
    "cpamdpZCGKUy5JxQXB4dcpGPiikHawvSWAd6mEn1sGG", "dbcij3LWUppWqq96dh6gJWwBifmcGfLSB5D4DuSMaqN",
    "whirLbMiicVdio4qvUfM5KAg6Ct8VwpYzGff3uctyCc",
}
SIG_PAGE = 1000
HIST_TX_CAP = 30
TIME_BUDGET_S = 45
CACHE_TTL_S = 120
URI_TIMEOUT_S = 7
URI_MAX_BYTES = 300_000
IPFS_GATEWAYS = ("https://gateway.pinata.cloud/ipfs/", "https://ipfs.filebase.io/ipfs/", "https://ipfs.io/ipfs/")
BLOCKLIST_PATH = os.environ.get("META_CHECK_BLOCKLIST") or "/workspace/telegram/job2a_phishing_drainer_domains.json"

# Metaplex Token Metadata instruction discriminators (first byte).
MPL_CREATE = {0, 16, 33, 42}
MPL_UPDATE = {1: "UpdateMetadataAccount", 15: "UpdateMetadataAccountV2", 50: "Update"}
MPL_OTHER_NAMES = {7: "SignMetadata", 25: "SetAndVerifyCollection", 41: "Burn", 54: "Collect", 56: "Resize"}
# Token-2022 metadata interface discriminators (first 8 bytes of sha256 of the interface label).
T22_META = {
    bytes.fromhex("dde9312db5cadcc8"): "UpdateField",
    bytes.fromhex("ea122038598d25b5"): "RemoveKey",
    bytes.fromhex("d7e4a6e45464567b"): "UpdateAuthority",
}
T22_POINTER_IX = 39  # MetadataPointerExtension
T22_POINTER_SET = 1  # ...::Set

_cache = {}
_cache_lock = threading.Lock()


class NotToken(Exception):
    def __init__(self, kind):
        super().__init__(kind)
        self.kind = kind


class TickerProblem(Exception):
    def __init__(self, kind, ticker, options=None):
        super().__init__(kind)
        self.kind = kind
        self.ticker = ticker
        self.options = options or []


def _f(v):
    try:
        if v is None or isinstance(v, bool):
            return None
        x = float(v)
        return x if x == x and x not in (float("inf"), float("-inf")) else None
    except (TypeError, ValueError):
        return None


def short_addr_fallback(value):
    value = str(value or "")
    if len(value) < 12:
        return value or "unknown"
    return "%s…%s" % (value[:4], value[-4:])


def _none_auth(a):
    return a in (None, "", SYSTEM)


# ---------------------------------------------------------------- RPC helpers

def _rpc_each(method, params, rpc_transport, accept):
    if rpc_transport is not None:
        return rpc_transport(method, params)
    last = None
    fallback = None
    for url in net.rpc_endpoints():
        try:
            res = net.rpc_request(url, method, params, retries=1)
        except net.RpcError as e:
            last = e
            continue
        if accept(res):
            return res
        if fallback is None:
            fallback = res
    if fallback is not None:
        return fallback
    raise last if last else net.RpcError("All RPC endpoints failed")


def account_info(addr, rpc_transport=None, encoding="jsonParsed"):
    res = _rpc_each("getAccountInfo", [addr, {"encoding": encoding}], rpc_transport, lambda r: True)
    v = res.get("value") if isinstance(res, dict) else None
    return v if isinstance(v, dict) else None


def account_kind(addr, rpc_transport=None):
    """Return (kind, info). kind: mint | token_account | pool | wallet | program | missing | rpc_failed."""
    try:
        v = account_info(addr, rpc_transport)
    except net.RpcError:
        return "rpc_failed", None
    if not v:
        return "missing", None
    owner = v.get("owner")
    data = v.get("data")
    if isinstance(data, dict):
        t = (data.get("parsed") or {}).get("type")
        if t == "mint":
            return "mint", v
        if t == "account":
            return "token_account", v
    if owner in DEX_PROGRAMS:
        return "pool", v
    if v.get("executable"):
        return "program", v
    if owner == SYSTEM:
        return "wallet", v
    return "program", v


def _get(url, transport, tries=2):
    for i in range(tries):
        try:
            return net.http_get_json(url, transport)
        except Exception:  # noqa: BLE001 - a missing optional source is handled by the caller
            if transport is not None or i == tries - 1:
                return None
            time.sleep(0.5 * (i + 1))
    return None


def lookup_pair(addr, get_transport=None):
    d = _get("https://api.dexscreener.com/latest/dex/pairs/solana/" + addr, get_transport)
    if not isinstance(d, dict):
        return None
    pairs = d.get("pairs") or ([d["pair"]] if d.get("pair") else [])
    for p in pairs:
        if isinstance(p, dict) and p.get("pairAddress") == addr:
            return p
    for p in pairs:
        if isinstance(p, dict):
            return p
    return None


def coin_from_pair(p):
    base = (p.get("baseToken") or {}).get("address")
    quote = (p.get("quoteToken") or {}).get("address")
    if base in QUOTES and quote and is_solana_address(quote) and quote not in QUOTES:
        return quote
    if base and is_solana_address(base):
        return base
    if quote and is_solana_address(quote):
        return quote
    return None


def resolve_ticker(ticker, get_transport=None):
    j = _get("https://lite-api.jup.ag/tokens/v2/search?query=" + urllib.parse.quote(ticker), get_transport)
    if not isinstance(j, list):
        raise TickerProblem("lookup_failed", ticker)
    same = [t for t in j if isinstance(t, dict) and str(t.get("symbol") or "").lstrip("$").lower() == ticker.lower()
            and is_solana_address(str(t.get("id") or ""))]
    if not same:
        raise TickerProblem("not_found", ticker)
    same.sort(key=lambda t: _f(t.get("liquidity")) or 0.0, reverse=True)
    top = _f(same[0].get("liquidity")) or 0.0
    verified = [t for t in same if t.get("isVerified") or "verified" in (t.get("tags") or [])]
    if len(same) == 1:
        return same[0]["id"]
    if len(verified) == 1 and verified[0] is same[0]:
        return verified[0]["id"]
    second = _f(same[1].get("liquidity")) or 0.0
    if top >= 10000 and top >= 20 * max(second, 1.0):
        return same[0]["id"]
    raise TickerProblem("ambiguous", ticker, [(t["id"], str(t.get("symbol") or ""), _f(t.get("liquidity")))
                                              for t in same[:4]])


def fetch_sources(mint, get_transport=None):
    urls = {
        "rugcheck": "https://api.rugcheck.xyz/v1/tokens/" + mint + "/report",
        "jupiter": "https://lite-api.jup.ag/tokens/v2/search?query=" + mint,
        "gecko": "https://api.geckoterminal.com/api/v2/networks/solana/tokens/" + mint + "/info",
        "dex": "https://api.dexscreener.com/latest/dex/tokens/" + mint,
    }
    out = {}
    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = {k: ex.submit(_get, u, get_transport) for k, u in urls.items()}
        for k, f in futs.items():
            try:
                out[k] = f.result()
            except Exception:  # noqa: BLE001
                out[k] = None
    return out


def creator_candidates(mint, src):
    out = []
    rc = src.get("rugcheck")
    if isinstance(rc, dict) and rc.get("creator") and is_solana_address(str(rc["creator"])):
        out.append(("RugCheck", rc["creator"]))
    j = src.get("jupiter")
    if isinstance(j, list):
        for t in j:
            if isinstance(t, dict) and t.get("id") == mint and t.get("dev") and is_solana_address(str(t["dev"])):
                out.append(("Jupiter", t["dev"]))
                break
    g = src.get("gecko")
    da = (((g or {}).get("data") or {}).get("attributes") or {}).get("developer_address") if isinstance(g, dict) \
        else None
    if da and is_solana_address(str(da)):
        out.append(("GeckoTerminal", da))
    return out


# ---------------------------------------------------------------- metadata decoding (pure)

def metadata_pda(mint):
    m = decode_base58(mint)
    p = decode_base58(METAPLEX)
    if not m or len(m) != 32:
        return None
    return find_program_address([b"metadata", bytes(p), bytes(m)], METAPLEX)


_B58_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def b58encode32(data):
    """Base58 of a 32-byte key. (The shared encode_base58 adds an extra '1' for the all-zero key, which would
    turn the default / system address into 33 chars, so keys are encoded here.)"""
    data = bytes(data)
    n = int.from_bytes(data, "big")
    out = ""
    while n:
        n, r = divmod(n, 58)
        out = _B58_ALPHABET[r] + out
    pad = 0
    for b in data:
        if b:
            break
        pad += 1
    return "1" * pad + out


def _b58_32(buf, off):
    if off + 32 > len(buf):
        return None, off
    return b58encode32(buf[off:off + 32]), off + 32


def _bstr(buf, off, max_len):
    if off + 4 > len(buf):
        return None, off
    n = struct.unpack_from("<I", buf, off)[0]
    off += 4
    if n > max_len or off + n > len(buf):
        return None, off
    return buf[off:off + n].decode("utf-8", errors="replace").replace("\x00", "").strip(), off + n


def parse_metaplex(raw):
    """Decode a Metaplex MetadataV1 account. Returns dict or None."""
    if not isinstance(raw, (bytes, bytearray)) or len(raw) < 69 or raw[0] != 4:
        return None
    buf = bytes(raw)
    ua, off = _b58_32(buf, 1)
    mint, off = _b58_32(buf, off)
    name, off = _bstr(buf, off, 256)
    symbol, off = _bstr(buf, off, 128)
    uri, off = _bstr(buf, off, 1024)
    if name is None or symbol is None or uri is None:
        return None
    out = {"update_authority": ua, "mint": mint, "name": name, "symbol": symbol, "uri": uri,
           "is_mutable": None, "creators": []}
    if off + 2 > len(buf):
        return out
    off += 2  # seller fee
    has_creators = buf[off]
    off += 1
    if has_creators == 1:
        if off + 4 > len(buf):
            return out
        count = struct.unpack_from("<I", buf, off)[0]
        off += 4
        if count > 20:
            return out
        for _ in range(count):
            a, off = _b58_32(buf, off)
            if a is None or off + 2 > len(buf):
                return out
            out["creators"].append({"address": a, "verified": bool(buf[off])})
            off += 2
    if off + 2 > len(buf):
        return out
    off += 1  # primary sale happened
    out["is_mutable"] = bool(buf[off])
    return out


def token2022_metadata(info):
    """Return (token_metadata_state or None, metadata_pointer_state or None) from a jsonParsed mint."""
    tm, mp = None, None
    for e in info.get("extensions") or []:
        if not isinstance(e, dict):
            continue
        if e.get("extension") == "tokenMetadata" and isinstance(e.get("state"), dict):
            tm = e["state"]
        elif e.get("extension") == "metadataPointer" and isinstance(e.get("state"), dict):
            mp = e["state"]
    return tm, mp


def clean_text(s, limit=60):
    """Sanitize hostile metadata text: drop control / invisible chars, neutralise @ and links, truncate."""
    s = str(s or "")
    s = "".join(ch for ch in s if ch.isprintable() and ch not in "\u200b\u200c\u200d\u2060\ufeff")
    s = s.replace("@", "(at)").replace("http://", "hxxp://").replace("https://", "hxxps://")
    s = re.sub(r"\s+", " ", s).strip()
    if len(s) > limit:
        s = s[:limit - 1] + "\u2026"
    return s


def defang(url):
    u = str(url or "").strip()
    u = "".join(ch for ch in u if ch.isprintable())
    u = re.sub(r"(?i)^http://", "hxxp://", u)
    u = re.sub(r"(?i)^https://", "hxxps://", u)
    u = u.replace("@", "(at)")
    m = re.match(r"(?i)^(hxxps?://)?([^/?#]+)(.*)$", u)
    if m:
        u = (m.group(1) or "") + m.group(2).replace(".", "[.]") + m.group(3)
    if len(u) > 90:
        u = u[:89] + "\u2026"
    return u


# ---------------------------------------------------------------- metadata JSON fetch

def ipfs_cid_path(uri):
    u = str(uri or "").strip()
    m = re.match(r"(?i)^ipfs://(?:ipfs/)?([A-Za-z0-9]{20,120})(/[^\s]*)?$", u)
    if m:
        return m.group(1) + (m.group(2) or "")
    m = re.match(r"(?i)^https?://[^/\s]+/ipfs/([A-Za-z0-9]{20,120})(/[^\s]*)?$", u)
    if m:
        return m.group(1) + (m.group(2) or "")
    return None


def arweave_id(uri):
    u = str(uri or "").strip()
    m = re.match(r"(?i)^ar://([A-Za-z0-9_-]{43})/?$", u)
    if m:
        return m.group(1)
    m = re.match(r"(?i)^https?://(?:[a-z0-9-]+\.)*arweave\.net/([A-Za-z0-9_-]{43})/?$", u)
    if m:
        return m.group(1)
    return None


def uri_storage(uri):
    """'ipfs' | 'arweave' | 'web' | 'none' | 'other'. ipfs/arweave are content-addressed (the file can't be swapped)."""
    u = str(uri or "").strip()
    if not u:
        return "none"
    if ipfs_cid_path(u):
        return "ipfs"
    if arweave_id(u):
        return "arweave"
    if re.match(r"(?i)^https?://", u):
        return "web"
    return "other"


# 198.18.0.0/15 is reserved for network benchmarks; on this machine the outbound proxy maps every public
# hostname into it, so it is treated as public. Real private ranges stay blocked.
_PROXY_BENCH = ipaddress.ip_network("198.18.0.0/15")


def _ip_ok(addr):
    ip = ipaddress.ip_address(addr)
    if ip.version == 6 and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    if ip.version == 4 and ip in _PROXY_BENCH:
        return True
    return ip.is_global and not ip.is_multicast


def host_is_public(host):
    h = (host or "").strip().lower().rstrip(".")
    if not h or h == "localhost" or h.endswith(".localhost") or h.endswith(".local") or h.endswith(".internal"):
        return False
    try:
        return _ip_ok(h.strip("[]"))
    except ValueError:
        pass
    try:
        infos = socket.getaddrinfo(h, 443, proto=socket.IPPROTO_TCP)
    except OSError:
        return False
    if not infos:
        return False
    for info in infos:
        try:
            if not _ip_ok(info[4][0]):
                return False
        except ValueError:
            return False
    return True


def url_allowed(url):
    try:
        p = urllib.parse.urlsplit(url)
    except ValueError:
        return False
    if p.scheme != "https" or not p.hostname or p.username or p.password or (p.port not in (None, 443)):
        return False
    return host_is_public(p.hostname)


class _CheckedRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not url_allowed(newurl):
            raise urllib.error.URLError("redirect refused")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_uri_opener = urllib.request.build_opener(_CheckedRedirect)


def http_get_bytes(url):
    """GET a metadata file. Returns bytes or raises. Tests replace this via URI_FETCHER."""
    if not url_allowed(url):
        raise ValueError("url not allowed")
    req = urllib.request.Request(url, method="GET", headers={  # noqa: S310
        "Accept": "application/json, */*", "User-Agent": "CostcoCat-meta-check/1.0"})
    with _uri_opener.open(req, timeout=URI_TIMEOUT_S) as resp:
        data = resp.read(URI_MAX_BYTES + 1)
    if len(data) > URI_MAX_BYTES:
        raise ValueError("metadata file too large")
    return data


URI_FETCHER = None  # tests replace the metadata-file download: fn(url) -> bytes


def fetch_metadata_json(uri):
    """Return (json_dict or None, status). status: ok | not_json | failed | skipped."""
    storage = uri_storage(uri)
    if storage in ("none", "other"):
        return None, "skipped"
    if storage == "ipfs":
        urls = [g + ipfs_cid_path(uri) for g in IPFS_GATEWAYS]
    elif storage == "arweave":
        urls = ["https://arweave.net/" + arweave_id(uri)]
    else:
        urls = [str(uri).strip()]
    fetcher = URI_FETCHER or http_get_bytes
    failed_urls = 0
    for url in urls:
        try:
            raw = fetcher(url)
            obj = json.loads(raw.decode("utf-8", errors="replace"))
            if isinstance(obj, dict):
                return obj, "ok"
            return None, "not_json"
        except Exception:  # noqa: BLE001 - try the next gateway
            failed_urls += 1
    return None, "failed"


_LINK_KEYS = ("website", "external_url", "twitter", "x", "telegram", "discord", "site", "web")


def extract_links(meta):
    """Return list of (label, url) from a metadata JSON (website, socials, extensions)."""
    out = []

    def add(label, v):
        if isinstance(v, str) and v.strip() and len(out) < 12:
            v = v.strip()
            if re.match(r"(?i)^(https?://|www\.)", v) or re.match(r"(?i)^[a-z0-9-]+(\.[a-z0-9-]+)+(/|$)", v) \
                    or re.match(r"(?i)^https?://(t\.me|x\.com|twitter\.com)/", v):
                if (label, v) not in out and not any(v == u for _l, u in out):
                    out.append((label, v))

    if not isinstance(meta, dict):
        return out
    for k in _LINK_KEYS:
        add(k, meta.get(k))
    ext = meta.get("extensions")
    if isinstance(ext, dict):
        for k, v in ext.items():
            if str(k).lower() in _LINK_KEYS or (isinstance(v, str) and v.lower().startswith("http")):
                add(str(k)[:20], v)
    for k in ("links", "socials"):
        lst = meta.get(k)
        if isinstance(lst, list):
            for item in lst[:8]:
                if isinstance(item, str):
                    add(k, item)
                elif isinstance(item, dict):
                    add(str(item.get("type") or item.get("label") or k)[:20], item.get("url"))
        elif isinstance(lst, dict):
            for k2, v in lst.items():
                add(str(k2)[:20], v)
    creator = meta.get("creator")
    if isinstance(creator, dict):
        add("creator site", creator.get("site"))
    return out


def link_host(url):
    u = str(url or "").strip()
    if not re.match(r"(?i)^[a-z][a-z0-9+.-]*://", u):
        u = "https://" + u
    try:
        h = urllib.parse.urlsplit(u).hostname or ""
    except ValueError:
        return ""
    h = h.lower().rstrip(".")
    return h[4:] if h.startswith("www.") else h


_phish = {"loaded": False, "set": set()}
_phish_lock = threading.Lock()


def phish_set():
    if _phish["loaded"]:
        return _phish["set"]
    with _phish_lock:
        if not _phish["loaded"]:
            s = set()
            try:
                with open(BLOCKLIST_PATH, encoding="utf-8") as fh:
                    data = json.load(fh)
                doms = data.get("domains") if isinstance(data, dict) else data
                if isinstance(doms, list):
                    s = {str(d).strip().lower() for d in doms if d}
            except Exception:  # noqa: BLE001
                s = set()
            _phish["set"] = s
            _phish["loaded"] = True
    return _phish["set"]


def blocklisted(host, pset=None):
    ps = phish_set() if pset is None else pset
    h = (host or "").strip().lower().rstrip(".")
    if not ps or not h:
        return False
    parts = [p for p in h.split(".") if p]
    return any(".".join(parts[i:]) in ps for i in range(0, max(len(parts) - 1, 1)))


# ---------------------------------------------------------------- history

def _instructions(tx):
    msg = (tx.get("transaction") or {}).get("message") or {}
    ixs = [ix for ix in msg.get("instructions") or [] if isinstance(ix, dict)]
    meta = tx.get("meta") or {}
    for inner in meta.get("innerInstructions") or []:
        ixs += [ix for ix in (inner.get("instructions") or []) if isinstance(ix, dict)]
    return ixs


def _ix_data(ix):
    d = ix.get("data")
    if not isinstance(d, str) or not d:
        return b""
    try:
        return bytes(decode_base58(d) or b"")
    except Exception:  # noqa: BLE001
        return b""


def classify_history_tx(tx, meta_account, mint, kind):
    """Return list of change labels found in one successful transaction."""
    found = []
    for ix in _instructions(tx):
        prog = ix.get("programId")
        accts = ix.get("accounts") or []
        data = _ix_data(ix)
        if not data:
            continue
        if kind == "metaplex" and prog == METAPLEX and meta_account in accts:
            if data[0] in MPL_UPDATE:
                found.append(MPL_UPDATE[data[0]])
        if kind == "token2022" and prog == TOKEN_2022_PROGRAM and mint in accts:
            if data[:8] in T22_META:
                found.append("Token-2022 " + T22_META[data[:8]])
            elif len(data) >= 2 and data[0] == T22_POINTER_IX and data[1] == T22_POINTER_SET:
                found.append("MetadataPointer Set")
        if kind == "token2022" and prog == METAPLEX and meta_account in accts and data[0] in MPL_UPDATE:
            found.append(MPL_UPDATE[data[0]])
    return found


def history_hint(meta_account, mint, kind, rpc_transport=None, deadline=None):
    res = {"checked": 0, "listed": 0, "reached_oldest": False, "changes": [], "failed": False,
           "oldest_checked_time": None, "created_time": None}
    try:
        rows = _rpc_each("getSignaturesForAddress", [meta_account, {"limit": SIG_PAGE}], rpc_transport,
                         lambda r: isinstance(r, list))
    except net.RpcError:
        res["failed"] = True
        return res
    rows = [r for r in rows if isinstance(r, dict) and r.get("signature")] if isinstance(rows, list) else []
    res["listed"] = len(rows)
    res["reached_oldest"] = len(rows) < SIG_PAGE
    ok = [r for r in rows if r.get("err") is None]
    pick = ok[:HIST_TX_CAP]

    def one(row):
        try:
            return row, _rpc_each("getTransaction", [row["signature"], {"encoding": "jsonParsed",
                                                                        "maxSupportedTransactionVersion": 0}],
                                  rpc_transport, lambda r: isinstance(r, dict))
        except net.RpcError:
            return row, None

    unread = 0
    with ThreadPoolExecutor(max_workers=6) as ex:
        for row, tx in ex.map(one, pick):
            if deadline and time.time() > deadline:
                unread += 1
                continue
            if not isinstance(tx, dict):
                unread += 1
                continue
            res["checked"] += 1
            t = row.get("blockTime") or tx.get("blockTime")
            if t and (res["oldest_checked_time"] is None or t < res["oldest_checked_time"]):
                res["oldest_checked_time"] = t
            for label in classify_history_tx(tx, meta_account, mint, kind):
                res["changes"].append({"label": label, "time": t, "signature": row["signature"]})
    res["unread"] = unread
    res["changes"].sort(key=lambda c: c.get("time") or 0)
    return res


# ---------------------------------------------------------------- verdict

def decide(rep):
    """Set verdict fields on the report."""
    if not rep.get("metadata_found"):
        rep["verdict"] = "no_metadata"
        return rep
    changes = (rep.get("history") or {}).get("changes") or []
    risky = [lk for lk in rep.get("links") or [] if lk.get("blocklisted")]
    if risky:
        rep["verdict"] = "risky_links"
    elif changes:
        rep["verdict"] = "changed"
    elif rep.get("locked"):
        rep["verdict"] = "locked"
    else:
        rep["verdict"] = "mutable"
    return rep


def scan_token(addr, hint=None, rpc_transport=None, get_transport=None, use_cache=True, ticker=None):
    t0 = time.time()
    deadline = t0 + TIME_BUDGET_S
    if ticker:
        addr = resolve_ticker(ticker, get_transport)
    kind, info = account_kind(addr, rpc_transport)
    mint, pasted = addr, None

    def as_pool():
        nonlocal mint, pasted
        pair_obj = lookup_pair(addr, get_transport)
        if not pair_obj:
            raise NotToken("pool_unresolved")
        coin = coin_from_pair(pair_obj)
        if not coin:
            raise NotToken("pool_unresolved")
        mint = coin
        pasted = pair_obj.get("pairAddress") or addr

    if kind in ("pool", "program"):
        try:
            as_pool()
        except NotToken:
            if kind == "program":
                raise NotToken("program") from None
            raise
    elif kind == "token_account":
        raise NotToken("token_account")
    elif kind == "wallet":
        raise NotToken("wallet")
    elif kind == "missing":
        try:
            as_pool()
        except NotToken:
            raise NotToken("missing") from None
    elif kind == "rpc_failed":
        raise net.RpcError("RPC failed")
    if mint in QUOTES and mint != WSOL:
        raise NotToken("quote")
    if mint != addr or kind != "mint":
        kind, info = account_kind(mint, rpc_transport)
        if kind == "rpc_failed":
            raise net.RpcError("RPC failed")
        if kind != "mint":
            raise NotToken("missing" if kind == "missing" else kind)

    if use_cache and get_transport is None and rpc_transport is None:
        with _cache_lock:
            hit = _cache.get(mint)
        if hit and time.time() - hit[0] < CACHE_TTL_S:
            rep = dict(hit[1])
            rep["cached"] = True
            return rep

    data = info.get("data")
    minfo = (data.get("parsed") or {}).get("info") or {} if isinstance(data, dict) else {}
    program = "token2022" if info.get("owner") == TOKEN_2022_PROGRAM else "spl"
    rep = {"mint": mint, "input": addr, "pasted_pair": pasted, "ticker": ticker, "program": program,
           "mint_authority": minfo.get("mintAuthority"), "freeze_authority": minfo.get("freezeAuthority"),
           "metadata_found": False, "notes": [], "links": [], "cached": False}

    hist_kind = "metaplex"
    meta_account = None
    if program == "token2022":
        tm, mp = token2022_metadata(minfo)
        if mp:
            rep["pointer_authority"] = mp.get("authority")
            rep["pointer_address"] = mp.get("metadataAddress")
        if tm is None and mp and mp.get("metadataAddress") and mp.get("metadataAddress") != mint:
            ext = account_info(mp["metadataAddress"], rpc_transport)
            if ext and ext.get("owner") == TOKEN_2022_PROGRAM:
                rep["metadata_external"] = mp["metadataAddress"]
                # external metadata accounts are not parsed by the RPC; fall through to Metaplex lookup
        if tm is not None:
            rep.update({"metadata_found": True, "metadata_standard": "Token-2022 metadata",
                        "name": tm.get("name"), "symbol": tm.get("symbol"), "uri": tm.get("uri"),
                        "update_authority": tm.get("updateAuthority"), "is_mutable": None})
            ua_locked = _none_auth(tm.get("updateAuthority"))
            ptr_locked = _none_auth(rep.get("pointer_authority"))
            rep["locked"] = ua_locked and ptr_locked
            rep["lock_reason"] = "token2022"
            hist_kind = "token2022"
            meta_account = mint
    if not rep["metadata_found"]:
        pda = metadata_pda(mint)
        rep["metadata_pda"] = pda
        acc = account_info(pda, rpc_transport, "base64") if pda else None
        if acc and acc.get("owner") == METAPLEX:
            raw = b""
            d = acc.get("data")
            if isinstance(d, list) and d and d[1] == "base64":
                try:
                    raw = base64.b64decode(d[0])
                except Exception:  # noqa: BLE001
                    raw = b""
            parsed = parse_metaplex(raw)
            if parsed and parsed.get("mint") == mint:
                rep.update({"metadata_found": True, "metadata_standard": "Metaplex",
                            "name": parsed["name"], "symbol": parsed["symbol"], "uri": parsed["uri"],
                            "update_authority": parsed["update_authority"], "is_mutable": parsed["is_mutable"],
                            "verified_creators": [c["address"] for c in parsed["creators"] if c.get("verified")]})
                mutable = parsed["is_mutable"]
                ua_none = _none_auth(parsed["update_authority"])
                if mutable is False:
                    rep["locked"] = True
                elif mutable is True:
                    rep["locked"] = ua_none
                else:
                    rep["locked"] = ua_none
                    rep["notes"].append("is_mutable could not be read; lock judged from the update authority only")
                rep["lock_reason"] = "metaplex"
                meta_account = pda
                hist_kind = "metaplex" if program == "spl" else "token2022"
    rep["meta_account"] = meta_account

    src = fetch_sources(mint, get_transport)
    rc = src.get("rugcheck") if isinstance(src.get("rugcheck"), dict) else None
    rep["sources"] = {"rugcheck": rc is not None, "jupiter": isinstance(src.get("jupiter"), list),
                      "geckoterminal": isinstance(src.get("gecko"), dict),
                      "dexscreener": isinstance(src.get("dex"), dict)}
    cands = creator_candidates(mint, src)
    rep["creators"] = cands
    creator = cands[0][1] if cands else None
    rep["creator"] = creator
    sym = rep.get("symbol")
    if not sym and isinstance(src.get("dex"), dict):
        for p in src["dex"].get("pairs") or []:
            if isinstance(p, dict) and (p.get("baseToken") or {}).get("address") == mint:
                sym = (p.get("baseToken") or {}).get("symbol")
                break
    rep["symbol"] = clean_text(sym or "?", 16)
    rep["name"] = clean_text(rep.get("name") or "", 48)
    lp = (rc or {}).get("launchpad")
    rep["launchpad"] = lp.get("platform") if isinstance(lp, dict) else None

    ua = rep.get("update_authority")
    controllers = [a for a in (ua, rep.get("pointer_authority")) if not _none_auth(a)]
    rel = "none"
    if controllers:
        cand_addrs = {a for _s, a in cands}
        if any(c in cand_addrs for c in controllers):
            rel = "creator"
        else:
            rel = "other"
        rep["controller_is_program"] = not is_on_curve_address(controllers[0])
    rep["controller_relation"] = rel
    rep["controllers"] = controllers

    if rep["metadata_found"]:
        uri = rep.get("uri") or ""
        rep["uri_storage"] = uri_storage(uri)
        meta, status = fetch_metadata_json(uri)
        rep["json_status"] = status
        if meta is not None:
            rep["json_name"] = clean_text(meta.get("name") or "", 48)
            rep["json_symbol"] = clean_text(meta.get("symbol") or "", 16)
            img = meta.get("image")
            rep["image"] = defang(img) if isinstance(img, str) and img.strip() else None
            rep["image_storage"] = uri_storage(img) if isinstance(img, str) else None
            for label, url in extract_links(meta):
                h = link_host(url)
                rep["links"].append({"label": label, "shown": defang(url), "host": h,
                                     "blocklisted": blocklisted(h)})
            rep["blocklist_loaded"] = bool(phish_set())
            jn = (meta.get("name") or "").strip()
            if jn and rep["name"] and clean_text(jn, 48) != rep["name"]:
                rep["name_mismatch"] = True
        if meta_account:
            rep["history"] = history_hint(meta_account, mint, hist_kind, rpc_transport, deadline)
    decide(rep)
    rep["elapsed_s"] = time.time() - t0
    if use_cache and get_transport is None and rpc_transport is None:
        with _cache_lock:
            _cache[mint] = (time.time(), dict(rep))
            if len(_cache) > 300:
                for k in sorted(_cache, key=lambda k: _cache[k][0])[:150]:
                    _cache.pop(k, None)
    return rep
