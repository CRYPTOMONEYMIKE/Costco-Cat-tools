"""Social Links Match Check scanner (read-only).

Given a Solana token mint, a pool address, a $TICKER, or a DexScreener / Solscan / pump.fun / Birdeye link,
answers "do the social links this coin carries on-chain match the ones Jupiter and DexScreener show?"

Steps:
1. Resolve the mint (Jupiter search for a $TICKER; a pool address is mapped to its coin with DexScreener).
2. On-chain links: read the mint (jsonParsed). Token-2022: the tokenMetadata extension holds the URI (and may
   hold extra keys such as twitter / website). SPL Token: derive the Metaplex metadata PDA and decode
   name / symbol / uri. Fetch the URI (own host first; ipfs.io links retried on gateway.pinata.cloud, then
   dweb.link) and read twitter / x / website / telegram, including the "extensions" object.
3. Jupiter links: lite-api tokens/v2/search (twitter, website).
4. DexScreener links: token-pairs/v1/solana/{mint}, info.socials and info.websites of the main pair.
5. Cross-check: GeckoTerminal token info twitter_handle and websites.
6. Normalize before comparing: lowercase, drop http(s), www, query strings and trailing slashes, treat
   twitter.com and x.com as the same, reduce x.com/<handle>/status/<id> to <handle>, keep
   x.com/i/communities/<id> as "an X community", treat a "website" that is really an x.com link as an X link.

Sources (free, public): Solana RPC (Pocket, PublicNode, mainnet-beta), Jupiter lite, DexScreener,
GeckoTerminal, public IPFS gateways. Helius is only an optional last resort. Information only.
"""
import base64
import ipaddress
import json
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
CACHE_TTL_S = 120
URI_TIMEOUT_S = 6.0
URI_BUDGET_S = 8.0
URI_MAX_BYTES = 300_000
IPFS_FALLBACKS = ("https://gateway.pinata.cloud/ipfs/", "https://dweb.link/ipfs/", "https://ipfs.filebase.io/ipfs/")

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
    return "%s\u2026%s" % (value[:4], value[-4:])


def clean_text(s, limit=60):
    """Sanitize hostile metadata text: drop control / invisible chars, neutralise @ and links, truncate."""
    s = str(s or "")
    s = "".join(ch for ch in s if ch.isprintable() and ch not in "\u200b\u200c\u200d\u2060\ufeff")
    s = s.replace("@", "(at)").replace("http://", "hxxp://").replace("https://", "hxxps://")
    s = re.sub(r"\s+", " ", s).strip()
    if len(s) > limit:
        s = s[:limit - 1] + "\u2026"
    return s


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


def accounts(addrs, rpc_transport=None, encoding="jsonParsed"):
    """getMultipleAccounts for up to 100 addresses. Returns a list aligned with addrs (None = missing)."""
    res = _rpc_each("getMultipleAccounts", [list(addrs), {"encoding": encoding}], rpc_transport, lambda r: True)
    vals = res.get("value") if isinstance(res, dict) else None
    if not isinstance(vals, list):
        return [None] * len(addrs)
    return [v if isinstance(v, dict) else None for v in vals] + [None] * (len(addrs) - len(vals))


def account_info(addr, rpc_transport=None, encoding="jsonParsed"):
    return accounts([addr], rpc_transport, encoding)[0]


def kind_of(v):
    """mint | token_account | pool | wallet | program | missing."""
    if not v:
        return "missing"
    owner = v.get("owner")
    data = v.get("data")
    if isinstance(data, dict):
        t = (data.get("parsed") or {}).get("type")
        if t == "mint":
            return "mint"
        if t == "account":
            return "token_account"
    if owner in DEX_PROGRAMS:
        return "pool"
    if v.get("executable"):
        return "program"
    if owner == SYSTEM:
        return "wallet"
    return "program"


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
        "jupiter": "https://lite-api.jup.ag/tokens/v2/search?query=" + mint,
        "dex": "https://api.dexscreener.com/token-pairs/v1/solana/" + mint,
        "gecko": "https://api.geckoterminal.com/api/v2/networks/solana/tokens/" + mint + "/info",
    }
    out = {}
    with ThreadPoolExecutor(max_workers=3) as ex:
        futs = {k: ex.submit(_get, u, get_transport) for k, u in urls.items()}
        for k, f in futs.items():
            try:
                out[k] = f.result()
            except Exception:  # noqa: BLE001
                out[k] = None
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


def metadata_urls(uri):
    """Candidate download URLs: the file's own host first, then IPFS fallback gateways."""
    storage = uri_storage(uri)
    if storage in ("none", "other"):
        return []
    if storage == "arweave":
        return ["https://arweave.net/" + arweave_id(uri)]
    if storage == "ipfs":
        cid = ipfs_cid_path(uri)
        urls = []
        u = str(uri).strip()
        if re.match(r"(?i)^https://", u):
            urls.append(u)
        elif re.match(r"(?i)^http://", u):
            urls.append("https://" + u[7:])
        for g in IPFS_FALLBACKS:
            if g + cid not in urls:
                urls.append(g + cid)
        return urls
    return [str(uri).strip()]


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


def http_get_bytes(url, timeout=URI_TIMEOUT_S):
    """GET a metadata file. Returns bytes or raises. Tests replace this via URI_FETCHER."""
    if not url_allowed(url):
        raise ValueError("url not allowed")
    req = urllib.request.Request(url, method="GET", headers={  # noqa: S310
        "Accept": "application/json, */*", "User-Agent": "CostcoCat-social-match/1.0"})
    with _uri_opener.open(req, timeout=timeout) as resp:
        data = resp.read(URI_MAX_BYTES + 1)
    if len(data) > URI_MAX_BYTES:
        raise ValueError("metadata file too large")
    return data


URI_FETCHER = None  # tests replace the metadata-file download: fn(url) -> bytes


def fetch_metadata_json(uri, budget=URI_BUDGET_S):
    """Return (json_dict or None, status). status: ok | not_json | failed | skipped. Total budget under 8 s."""
    urls = metadata_urls(uri)
    if not urls:
        return None, "skipped"
    fetcher = URI_FETCHER
    deadline = time.time() + budget
    saw_not_json = False
    failed_urls = 0
    for url in urls:
        left = deadline - time.time()
        if left <= 0.3:
            break
        try:
            if fetcher is not None:
                raw = fetcher(url)
            else:
                raw = http_get_bytes(url, timeout=min(URI_TIMEOUT_S, left))
            obj = json.loads(raw.decode("utf-8", errors="replace"))
            if isinstance(obj, dict):
                return obj, "ok"
            saw_not_json = True
        except Exception:  # noqa: BLE001 - try the next gateway
            failed_urls += 1
    return None, "not_json" if saw_not_json else "failed"


# ---------------------------------------------------------------- link extraction and normalisation (pure)

_X_HOSTS = {"x.com", "twitter.com", "mobile.x.com", "mobile.twitter.com", "www.x.com", "www.twitter.com",
            "fxtwitter.com", "vxtwitter.com", "fixupx.com"}
_TG_HOSTS = {"t.me", "telegram.me", "telegram.dog", "www.t.me"}
_X_RESERVED = {"i", "home", "search", "intent", "share", "hashtag", "explore", "settings", "messages",
               "notifications", "compose", "login", "signup"}
_NOT_WEBSITES = {"discord.gg", "discord.com", "instagram.com", "tiktok.com", "youtube.com", "youtu.be",
                 "reddit.com", "facebook.com"}
_HANDLE_RE = re.compile(r"\A@?([A-Za-z0-9_]{1,15})\Z")


def _split(url):
    u = str(url or "").strip()
    if not u:
        return None
    if not re.match(r"(?i)^[a-z][a-z0-9+.-]*://", u):
        u = "https://" + u.lstrip("/")
    try:
        p = urllib.parse.urlsplit(u)
    except ValueError:
        return None
    host = (p.hostname or "").lower().rstrip(".")
    if host.startswith("www."):
        host = host[4:]
    path = urllib.parse.unquote(p.path or "")
    return host, path


def classify_link(url, label=None):
    """Return a dict describing one link, or None if it is not usable.

    kind: x_profile | x_post | x_community | x_other | telegram | website
    key: the comparison key (handle, community id, channel, host+path)."""
    sp = _split(url)
    if not sp or not sp[0]:
        return None
    host, path = sp
    parts = [x for x in path.split("/") if x]
    lab = str(label or "").lower()
    raw_host = (urllib.parse.urlsplit("https://" + host).hostname or host)
    if raw_host in _X_HOSTS or host in {h[4:] if h.startswith("www.") else h for h in _X_HOSTS}:
        if parts and parts[0].lower() == "i" and len(parts) >= 3 and parts[1].lower() in ("communities", "community"):
            cid = re.sub(r"[^0-9]", "", parts[2])
            if cid:
                return {"kind": "x_community", "key": "community:" + cid, "id": cid}
            return {"kind": "x_other", "key": "x:" + "/".join(parts).lower()}
        if parts and parts[0].lower() == "i" and len(parts) >= 3 and parts[1].lower() == "status":
            return {"kind": "x_other", "key": "x:i/status/" + parts[2]}
        if parts and _HANDLE_RE.match(parts[0]) and parts[0].lower() not in _X_RESERVED:
            handle = parts[0].lstrip("@").lower()
            post = len(parts) >= 2 and parts[1].lower() in ("status", "statuses")
            return {"kind": "x_post" if post else "x_profile", "key": "x:" + handle, "handle": handle}
        if not parts and lab in ("twitter", "x"):
            return None
        return {"kind": "x_other", "key": "x:" + "/".join(parts).lower()}
    if host in {h[4:] if h.startswith("www.") else h for h in _TG_HOSTS}:
        if parts:
            return {"kind": "telegram", "key": "tg:" + parts[0].lower().lstrip("@"), "handle": parts[0].lstrip("@")}
        return None
    if host in _NOT_WEBSITES or lab in ("discord", "instagram", "tiktok", "youtube", "reddit", "github"):
        return {"kind": "other_social", "key": "other:" + host + "/" + "/".join(parts).lower()}
    if "." not in host:
        # bare handle like "@name" given as a twitter field
        m = _HANDLE_RE.match(str(url or "").strip())
        if m and lab in ("twitter", "x", "twitter_handle"):
            h = m.group(1).lower()
            return {"kind": "x_profile", "key": "x:" + h, "handle": h}
        return None
    pth = "/".join(parts).lower()
    key = host + ("/" + pth if pth else "")
    return {"kind": "website", "key": "web:" + key, "host": host}


def defang_link(link):
    """Plain-text, non-clickable description of a classified link."""
    if not link:
        return "none listed"
    k = link["kind"]
    if k in ("x_profile", "x_post"):
        s = "x[.]com/" + link["handle"]
        return s + " (a post)" if k == "x_post" else s
    if k == "x_community":
        return "x[.]com/i/communities/" + link["id"] + " (an X community)"
    if k == "x_other":
        return ("x[.]com/" + link["key"][2:]).replace("@", "(at)")
    if k == "telegram":
        return ("t[.]me/" + link["handle"]).replace("@", "(at)")
    s = link["key"][4:].replace(".", "[.]")
    s = s.replace("@", "(at)")
    return s[:80] + ("\u2026" if len(s) > 80 else "")


_X_KEYS = ("twitter", "x", "twitter_url", "twitterurl")
_WEB_KEYS = ("website", "external_url", "site", "web", "homepage", "url")
_TG_KEYS = ("telegram", "tg")


def metadata_links(meta, extra=None):
    """Collect raw (label, value) links from a metadata JSON (top level, extensions, links/socials lists)."""
    out = []

    def add(label, v):
        if isinstance(v, str) and v.strip() and len(out) < 30:
            if (str(label).lower(), v.strip()) not in out:
                out.append((str(label).lower(), v.strip()))

    def walk(d):
        if not isinstance(d, dict):
            return
        for k, v in d.items():
            kl = str(k).lower()
            if kl in _X_KEYS or kl in _WEB_KEYS or kl in _TG_KEYS:
                add(kl, v)
        ext = d.get("extensions")
        if isinstance(ext, dict):
            for k, v in ext.items():
                add(k, v)
        for k in ("links", "socials"):
            lst = d.get(k)
            if isinstance(lst, list):
                for item in lst[:10]:
                    if isinstance(item, str):
                        add(k, item)
                    elif isinstance(item, dict):
                        add(item.get("type") or item.get("label") or k, item.get("url"))
            elif isinstance(lst, dict):
                for k2, v in lst.items():
                    add(k2, v)

    walk(meta)
    if isinstance(extra, dict):
        for k, v in extra.items():
            add(k, v)
    return out


def source_links(raw):
    """raw: list of (label, value). Returns {"x": [...], "web": [...], "tg": [...]} of classified links."""
    res = {"x": [], "web": [], "tg": []}
    for label, v in raw:
        c = classify_link(v, label)
        if not c:
            continue
        if c["kind"] == "other_social":
            continue
        bucket = "x" if c["kind"].startswith("x_") else ("tg" if c["kind"] == "telegram" else "web")
        if all(c["key"] != o["key"] for o in res[bucket]):
            res[bucket].append(c)
    return res


def jupiter_entry(j, mint):
    if isinstance(j, list):
        for t in j:
            if isinstance(t, dict) and t.get("id") == mint:
                return t
    return None


def jupiter_links(t):
    raw = []
    if isinstance(t, dict):
        for k in ("twitter", "website", "telegram"):
            if isinstance(t.get(k), str):
                raw.append((k, t[k]))
    return source_links(raw)


def dex_main_pair(d, mint):
    pairs = d if isinstance(d, list) else ((d or {}).get("pairs") if isinstance(d, dict) else None)
    if not isinstance(pairs, list):
        return None
    best, best_liq = None, -1.0
    for p in pairs:
        if not isinstance(p, dict):
            continue
        base = (p.get("baseToken") or {}).get("address")
        quote = (p.get("quoteToken") or {}).get("address")
        if mint not in (base, quote):
            continue
        liq = _f((p.get("liquidity") or {}).get("usd")) or 0.0
        if liq > best_liq:
            best, best_liq = p, liq
    if best is not None and not isinstance(best.get("info"), dict):
        withinfo = [p for p in pairs if isinstance(p, dict) and isinstance(p.get("info"), dict)
                    and best_mint_in(p, mint)]
        if withinfo:
            withinfo.sort(key=lambda p: _f((p.get("liquidity") or {}).get("usd")) or 0.0, reverse=True)
            return withinfo[0]
    return best


def best_mint_in(p, mint):
    return mint in ((p.get("baseToken") or {}).get("address"), (p.get("quoteToken") or {}).get("address"))


def dex_links(p):
    raw = []
    info = (p or {}).get("info") if isinstance(p, dict) else None
    if isinstance(info, dict):
        for w in info.get("websites") or []:
            if isinstance(w, dict) and isinstance(w.get("url"), str):
                raw.append(("website", w["url"]))
        for s in info.get("socials") or []:
            if isinstance(s, dict) and isinstance(s.get("url"), str):
                raw.append((str(s.get("type") or "social"), s["url"]))
    return source_links(raw)


def gecko_links(g):
    raw = []
    a = (((g or {}).get("data") or {}).get("attributes") or {}) if isinstance(g, dict) else {}
    if isinstance(a, dict):
        if isinstance(a.get("twitter_handle"), str) and a["twitter_handle"].strip():
            raw.append(("twitter", a["twitter_handle"].strip()))
        for w in a.get("websites") or []:
            if isinstance(w, str):
                raw.append(("website", w))
        if isinstance(a.get("telegram_handle"), str) and a["telegram_handle"].strip():
            raw.append(("telegram", "https://t.me/" + a["telegram_handle"].strip().lstrip("@")))
    return source_links(raw)


def is_stock_token(jup, symbol, name):
    tags = [str(t).lower() for t in ((jup or {}).get("tags") or [])] if isinstance(jup, dict) else []
    if any(t in ("stocks", "stock", "xstocks", "rwa", "equities") for t in tags):
        return True
    lp = str((jup or {}).get("launchpad") or "").lower() if isinstance(jup, dict) else ""
    if "xstock" in lp:
        return True
    s = str(symbol or "")
    return bool(re.search(r"(?i)\bxstock", str(name or ""))) or (len(s) > 2 and s.endswith("x") and s[:-1].isupper()
                                                                  and "xstock" in str(name or "").lower())


# ---------------------------------------------------------------- verdict (pure)

SRC_ORDER = ("onchain", "jupiter", "dexscreener", "geckoterminal")
SRC_NAMES = {"onchain": "The coin's own on-chain metadata", "jupiter": "Jupiter", "dexscreener": "DexScreener",
             "geckoterminal": "GeckoTerminal"}


def _x_accounts(links):
    return {c["key"] for c in links.get("x", []) if c["kind"] in ("x_profile", "x_post")}


def _x_comms(links):
    return {c["key"] for c in links.get("x", []) if c["kind"] == "x_community"}


def _webs(links):
    return {c["key"] for c in links.get("web", [])}


def _web_hosts(links):
    return {c["host"] for c in links.get("web", [])}


def decide(rep):
    """Set verdict fields. verdict: match | partial | mismatch | no_socials | unknown."""
    srcs = rep.get("links_by_source") or {}
    read = {k: bool((rep.get("source_read") or {}).get(k)) for k in SRC_ORDER}
    reasons = []
    accts = {k: _x_accounts(srcs.get(k) or {}) for k in SRC_ORDER}
    comms = {k: _x_comms(srcs.get(k) or {}) for k in SRC_ORDER}
    webs = {k: _webs(srcs.get(k) or {}) for k in SRC_ORDER}
    hosts = {k: _web_hosts(srcs.get(k) or {}) for k in SRC_ORDER}
    listed_x = [k for k in SRC_ORDER[:3] if read[k] and accts[k]]
    listed_c = [k for k in SRC_ORDER[:3] if read[k] and comms[k]]
    listed_w = [k for k in SRC_ORDER[:3] if read[k] and webs[k]]   # GeckoTerminal is a cross-check only
    all_accts = set().union(*[accts[k] for k in listed_x]) if listed_x else set()
    all_comms = set().union(*[comms[k] for k in listed_c]) if listed_c else set()
    rep["x_accounts"] = sorted(all_accts)
    rep["x_communities"] = sorted(all_comms)
    rep["x_listed_by"] = listed_x
    rep["web_listed_by"] = listed_w

    if not read["onchain"]:
        rep["verdict"] = "unknown"
        rep["unknown_reason"] = rep.get("onchain_problem") or "metadata"
        return rep
    if not read["jupiter"] and not read["dexscreener"]:
        rep["verdict"] = "unknown"
        rep["unknown_reason"] = "sources"
        return rep

    if rep.get("stock"):
        rep["verdict"] = "stock"
        rep["reasons"] = []
        return rep
    if not listed_x and not listed_c and not listed_w:
        rep["verdict"] = "no_socials"
        return rep

    if len(all_accts) >= 2:
        # Sources disagree only if no single X account is shared by every source that lists an X account.
        # (One source can list two posts, e.g. the dev's post and a quoted post.)
        # Differ when some source lists an X account that another listing source does not (sets not all equal).
        if any(accts[k] != accts[listed_x[0]] for k in listed_x):
            rep["verdict"] = "mismatch"
            rep["reasons"] = ["x_differ"]
            return rep
        reasons.append("extra_x_posts")
    if len(all_comms) >= 2:
        rep["verdict"] = "mismatch"
        rep["reasons"] = ["community_differ"]
        return rep

    if listed_c and listed_x:
        reasons.append("community_vs_profile")
    if len(listed_x) == 1 and not listed_c:
        reasons.append("one_x_only")
    if not listed_x and listed_c and len(listed_c) == 1:
        reasons.append("one_x_only")
    # sources that list no X while others do
    if listed_x or listed_c:
        missing_x = [k for k in ("onchain", "jupiter", "dexscreener") if read[k] and not accts[k] and not comms[k]]
        if missing_x and "one_x_only" not in reasons:
            reasons.append("x_missing_somewhere")
            rep["x_missing_in"] = missing_x
    # websites
    if listed_w:
        wh = set().union(*[hosts[k] for k in listed_w])
        if len(wh) >= 2:
            reasons.append("website_differs")
        else:
            wk = set().union(*[webs[k] for k in listed_w])
            if len(wk) >= 2:
                reasons.append("website_page_differs")
            missing_w = [k for k in ("onchain", "jupiter", "dexscreener") if read[k] and not webs[k]]
            if missing_w:
                reasons.append("website_missing_somewhere")
                rep["web_missing_in"] = missing_w
    if not read["jupiter"] or not read["dexscreener"]:
        reasons.append("source_unavailable")
        rep["unavailable"] = [k for k in ("jupiter", "dexscreener") if not read[k]]
    rep["reasons"] = reasons
    rep["verdict"] = "partial" if reasons else "match"
    if rep["verdict"] == "match" and not listed_x and not listed_c:
        # only websites, and they agree everywhere
        rep["verdict"] = "match"
        rep["website_only"] = True
    return rep


# ---------------------------------------------------------------- scan

def _decode_meta_account(acc):
    if not acc or acc.get("owner") != METAPLEX:
        return None
    d = acc.get("data")
    raw = b""
    if isinstance(d, list) and d and d[1] == "base64":
        try:
            raw = base64.b64decode(d[0])
        except Exception:  # noqa: BLE001
            raw = b""
    return parse_metaplex(raw)


def scan_token(addr, hint=None, rpc_transport=None, get_transport=None, use_cache=True, ticker=None):
    t0 = time.time()
    if ticker:
        addr = resolve_ticker(ticker, get_transport)
    try:
        info = account_info(addr, rpc_transport)
    except net.RpcError:
        raise net.RpcError("RPC failed") from None
    kind = kind_of(info)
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
    if mint in QUOTES and mint != WSOL:
        raise NotToken("quote")
    if mint != addr or kind != "mint":
        info = account_info(mint, rpc_transport)
        kind = kind_of(info)
        if kind != "mint":
            raise NotToken("missing" if kind == "missing" else kind)

    live = get_transport is None and rpc_transport is None and URI_FETCHER is None
    if use_cache and live:
        with _cache_lock:
            hit = _cache.get(mint)
        if hit and time.time() - hit[0] < CACHE_TTL_S:
            rep = dict(hit[1])
            rep["cached"] = True
            # request-specific fields must come from this request, not from the cached one
            rep["input"] = addr
            rep["pasted_pair"] = pasted
            rep["ticker"] = ticker
            return rep

    data = info.get("data")
    minfo = (data.get("parsed") or {}).get("info") or {} if isinstance(data, dict) else {}
    program = "token2022" if info.get("owner") == TOKEN_2022_PROGRAM else "spl"
    rep = {"mint": mint, "input": addr, "pasted_pair": pasted, "ticker": ticker, "program": program,
           "metadata_found": False, "notes": [], "cached": False, "uri": None, "extra_meta": {}}

    if program == "token2022":
        tm, mp = token2022_metadata(minfo)
        if tm is None and mp and mp.get("metadataAddress") and mp.get("metadataAddress") != mint:
            rep["metadata_external"] = mp["metadataAddress"]
        if tm is not None:
            rep.update({"metadata_found": True, "metadata_standard": "Token-2022 metadata",
                        "name": tm.get("name"), "symbol": tm.get("symbol"), "uri": tm.get("uri")})
            extra = {}
            for kv in tm.get("additionalMetadata") or tm.get("additional_metadata") or []:
                if isinstance(kv, list) and len(kv) == 2:
                    extra[str(kv[0])] = kv[1]
            rep["extra_meta"] = extra
    pda = metadata_pda(mint)
    if not rep["metadata_found"] and pda:
        parsed = _decode_meta_account(account_info(pda, rpc_transport, "base64"))
        if parsed and parsed.get("mint") == mint:
            rep.update({"metadata_found": True, "metadata_standard": "Metaplex", "name": parsed["name"],
                        "symbol": parsed["symbol"], "uri": parsed["uri"]})

    src = fetch_sources(mint, get_transport)
    jup = jupiter_entry(src.get("jupiter"), mint)
    jup_answered = isinstance(src.get("jupiter"), list)
    dex_answered = isinstance(src.get("dex"), list) or isinstance(src.get("dex"), dict)
    gecko_answered = isinstance(src.get("gecko"), dict)
    pair = dex_main_pair(src.get("dex"), mint) if dex_answered else None

    links = {"jupiter": jupiter_links(jup), "dexscreener": dex_links(pair), "geckoterminal": gecko_links(src.get("gecko"))}
    read = {"jupiter": jup_answered, "dexscreener": dex_answered, "geckoterminal": gecko_answered, "onchain": False}

    meta = None
    status = "no_metadata"
    if rep["metadata_found"]:
        uri = rep.get("uri") or ""
        rep["uri_storage"] = uri_storage(uri)
        if uri.strip():
            meta, status = fetch_metadata_json(uri)
        else:
            status = "no_uri"
        if meta is not None or rep["extra_meta"]:
            read["onchain"] = True
        elif status in ("no_uri",) and not uri.strip():
            # the coin has on-chain metadata but no file: it carries no links on-chain
            read["onchain"] = True
            status = "no_uri"
    else:
        # no metadata account at all: nothing on-chain to compare, treat as "no on-chain links"
        read["onchain"] = True
        status = "no_metadata"
    rep["json_status"] = status
    if status in ("failed", "not_json") and not rep["extra_meta"]:
        rep["onchain_problem"] = "metadata"
    links["onchain"] = source_links(metadata_links(meta, rep["extra_meta"])) if read["onchain"] else {"x": [], "web": [], "tg": []}
    rep["links_by_source"] = links
    rep["source_read"] = read
    rep["raw_onchain"] = metadata_links(meta, rep["extra_meta"]) if meta is not None or rep["extra_meta"] else []

    sym = rep.get("symbol")
    if not sym and pair:
        sym = ((pair.get("baseToken") or {}) if (pair.get("baseToken") or {}).get("address") == mint
               else (pair.get("quoteToken") or {})).get("symbol")
    if not sym and jup:
        sym = jup.get("symbol")
    name = rep.get("name") or (jup or {}).get("name") or ""
    rep["symbol"] = clean_text(sym or "?", 16)
    rep["name"] = clean_text(name, 48)
    rep["stock"] = is_stock_token(jup, sym, name)
    if pair:
        rep["main_pair"] = pair.get("pairAddress")
        rep["main_dex"] = pair.get("dexId")
    decide(rep)
    rep["elapsed_s"] = time.time() - t0
    if use_cache and live:
        with _cache_lock:
            _cache[mint] = (time.time(), dict(rep))
            if len(_cache) > 300:
                for k in sorted(_cache, key=lambda k: _cache[k][0])[:150]:
                    _cache.pop(k, None)
    return rep
