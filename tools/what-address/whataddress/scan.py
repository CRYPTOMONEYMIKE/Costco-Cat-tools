"""What Is This Address? scanner (read-only).

Given one Solana address (or a .sol name / explorer link that points at one), answers "what kind of thing is
this address, and which coin does it belong to?"

People paste an address from a chart, a DM or a screenshot and do not know if it is the coin, a pool, a wallet,
or a token account. Checking the wrong address gives a wrong answer, and scammers send pool or wallet addresses
that look like a contract address.

Data (free, public only):
1. getAccountInfo(address, jsonParsed): owner program, executable flag, parsed type (mint / token account /
   nonce / stake / lookup table ...), lamports.
2. Coin names: Token-2022 tokenMetadata extension, else the Metaplex metadata account (read as base64), else
   Jupiter token search / DexScreener.
3. Pools: DexScreener pair lookup by pair address (names the coin and the paired token), plus the pool-owned
   token vaults (getTokenAccountsByOwner, mainnet-beta first) as a fallback.
4. .sol names: resolved read-only with the /solname resolver (sol-name-check), then the resolved address is
   classified.

Account reads: Pocket first, then publicnode, then mainnet-beta. Helius and Birdeye are not needed.
Information only.
"""
import base64
import os
import re
import struct
import sys
import threading
import time
import urllib.parse

from . import net
from .addresses import is_solana_address
from .ata import SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM
from .base58 import decode_base58
from .ata import find_program_address

SYSTEM = "11111111111111111111111111111111"
TOKEN_PROGRAMS = (SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM)
WSOL = "So11111111111111111111111111111111111111112"
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
USDT = "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB"
KNOWN_TOKENS = {WSOL: ("Wrapped SOL", "SOL"), USDC: ("USD Coin", "USDC"), USDT: ("Tether USD", "USDT")}
METAPLEX = "metaqbxxUerdq28cj1RbAWkYQm3ybzjb6a8bt518x1s"
PUMP_FEE_PROGRAM = "pfeeUxB6jkeY1Hxd7CsFCAjcbHA9rWtchMGdZ6VojVZ"
PUMP_CURVE_PROGRAM = "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P"

POOL_PROGRAMS = {
    "pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA": "PumpSwap",
    PUMP_CURVE_PROGRAM: "pump.fun bonding curve",
    "675kPX9MHTjS2zt1qfr1NYHuzeLXfQM9H24wFSUt1Mp8": "Raydium AMM v4",
    "CPMMoo8L3F4NbTegBCKVNunggL7H1ZpdTHKxQB5qKP1C": "Raydium CPMM",
    "CAMMCzo5YL8w4VFF8KVHrK22GGUsp5VTaW7grrKgrWqK": "Raydium CLMM",
    "LanMV9sAd7wArD4vJFi2qDdfnVhFxYSUg6eADduJ3uj": "Raydium LaunchLab",
    "LBUZKhRxPF3XUpBCjp4YzTKgLccjZhTSDM9YuVaPwxo": "Meteora DLMM",
    "Eo7WjKq67rjJQSZxS6z3YkapzY3eMj6Xy8X5EQVn5UaB": "Meteora DAMM v1",
    "cpamdpZCGKUy5JxQXB4dcpGPiikHawvSWAd6mEn1sGG": "Meteora DAMM v2",
    "dbcij3LWUppWqq96dh6gJWwBifmcGfLSB5D4DuSMaqN": "Meteora DBC",
    "whirLbMiicVdio4qvUfM5KAg6Ct8VwpYzGff3uctyCc": "Orca Whirlpool",
    "9W959DqEETiGZocYWCQPaJ6sBmUzgfxXfqGeTEdp3aQP": "Orca v1/v2",
    "dPro1D5wiqnGMH8vMDG23jh35btTHoWdyqXjqkqxe8n": "Meteora DLMM",
    "HpNfyc2Saw7RKkQd8nEL4khUcuPhQ7WwY1B2qjx8jxFq": "PancakeSwap",
}
KNOWN_PROGRAMS = {
    SYSTEM: "System Program",
    SPL_TOKEN_PROGRAM: "SPL Token Program",
    TOKEN_2022_PROGRAM: "Token-2022 Program",
    "ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL": "Associated Token Account Program",
    METAPLEX: "Metaplex Token Metadata Program",
    PUMP_FEE_PROGRAM: "pump.fun fee program",
    "Stake11111111111111111111111111111111111111": "Stake Program",
    "Vote111111111111111111111111111111111111111": "Vote Program",
    "AddressLookupTab1e1111111111111111111111111": "Address Lookup Table Program",
    "ComputeBudget111111111111111111111111111111": "Compute Budget Program",
    "BPFLoaderUpgradeab1e11111111111111111111111": "BPF Upgradeable Loader",
    "BPFLoader2111111111111111111111111111111111": "BPF Loader",
    "JUP6LkbZbjS1jKKwapdHNy74zcZ3tLUZoi5QNyVTaV4": "Jupiter Aggregator v6",
    "namesLPneVptA9Z5rqUDD9tMTWEJwofgaYwp8cawRkX": "Solana Name Service",
}
KNOWN_PROGRAMS.update(POOL_PROGRAMS)
OTHER_TYPES = {
    "Stake11111111111111111111111111111111111111": "stake account",
    "Vote111111111111111111111111111111111111111": "vote account",
    "AddressLookupTab1e1111111111111111111111111": "address lookup table",
    METAPLEX: "Metaplex metadata account",
    "namesLPneVptA9Z5rqUDD9tMTWEJwofgaYwp8cawRkX": "Solana name account",
}
CACHE_TTL_S = 60
SNC_DIR = os.environ.get("SOL_NAME_CHECK_DIR") or "/workspace/tools/sol-name-check"

_cache = {}
_cache_lock = threading.Lock()


class LookupFailed(Exception):
    pass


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
    """Sanitize hostile text: drop control / invisible chars, neutralise @ and links, truncate."""
    s = str(s or "")
    s = "".join(ch for ch in s if ch.isprintable() and ch not in "\u200b\u200c\u200d\u2060\ufeff")
    s = s.replace("@", "(at)").replace("http://", "hxxp://").replace("https://", "hxxps://")
    s = s.replace(".", "[.]") if "hxxp" in s else s
    s = re.sub(r"\s+", " ", s).strip()
    if len(s) > limit:
        s = s[:limit - 1] + "\u2026"
    return s


# ---------------------------------------------------------------- RPC helpers

MAINNET = net.MAINNET_RPC


def _rpc_order(prefer_mainnet):
    eps = net.rpc_endpoints()
    if prefer_mainnet:
        return eps
    pub = [u for u in eps if u != MAINNET and "helius" not in u]
    rest = [u for u in eps if u not in pub]
    return pub + rest


def rpc_call(method, params, rpc_transport=None, prefer_mainnet=False, accept=None):
    if rpc_transport is not None:
        return rpc_transport(method, params)
    last = None
    fallback = None
    for url in _rpc_order(prefer_mainnet):
        try:
            res = net.rpc_request(url, method, params, retries=1)
        except net.RpcError as e:
            last = e
            continue
        if accept is None or accept(res):
            return res
        if fallback is None:
            fallback = res
    if fallback is not None:
        return fallback
    raise last if last else net.RpcError("All RPC endpoints failed")


def account_info(addr, rpc_transport=None, encoding="jsonParsed"):
    res = rpc_call("getAccountInfo", [addr, {"encoding": encoding}], rpc_transport)
    v = res.get("value") if isinstance(res, dict) else None
    return v if isinstance(v, dict) else None


def _parsed(v):
    data = (v or {}).get("data")
    if isinstance(data, dict):
        p = data.get("parsed")
        if isinstance(p, dict):
            return p
    return None


def raw_data(addr, rpc_transport=None):
    v = account_info(addr, rpc_transport, encoding="base64")
    if not v:
        return None, None
    d = v.get("data")
    if isinstance(d, list) and d and isinstance(d[0], str):
        try:
            return base64.b64decode(d[0]), v.get("owner")
        except (ValueError, TypeError):
            return None, v.get("owner")
    return None, v.get("owner")


def _parsed_token_account(v):
    p = _parsed(v)
    if not p or p.get("type") != "account":
        return None
    info = p.get("info") or {}
    ta = info.get("tokenAmount") or {}
    amt = _f(ta.get("uiAmountString"))
    if amt is None:
        amt = _f(ta.get("uiAmount")) or 0.0
    return {"mint": info.get("mint"), "amount": amt, "owner": info.get("owner"), "state": info.get("state")}


def pool_owned_vaults(pool, rpc_transport=None):
    out = []
    ok = False
    for prog in TOKEN_PROGRAMS:
        try:
            res = rpc_call("getTokenAccountsByOwner", [pool, {"programId": prog}, {"encoding": "jsonParsed"}],
                           rpc_transport, prefer_mainnet=True)
        except net.RpcError:
            continue
        ok = True
        for a in (res or {}).get("value") or []:
            p = _parsed_token_account((a or {}).get("account"))
            if p and p["mint"]:
                p["address"] = a.get("pubkey")
                out.append(p)
    return out if ok else None


# ---------------------------------------------------------------- HTTP sources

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
    pairs = d.get("pairs") or ([d["pair"]] if isinstance(d.get("pair"), dict) else [])
    for p in pairs:
        if isinstance(p, dict) and p.get("pairAddress") == addr:
            return p
    return None


def jup_token(mint, get_transport=None):
    j = _get("https://lite-api.jup.ag/tokens/v2/search?query=" + urllib.parse.quote(mint), get_transport)
    if isinstance(j, list):
        for t in j:
            if isinstance(t, dict) and t.get("id") == mint:
                return t
    return None


def dex_token_name(mint, get_transport=None):
    d = _get("https://api.dexscreener.com/latest/dex/tokens/" + mint, get_transport)
    if not isinstance(d, dict):
        return None
    for p in d.get("pairs") or []:
        if not isinstance(p, dict):
            continue
        for side in ("baseToken", "quoteToken"):
            t = p.get(side) or {}
            if t.get("address") == mint and (t.get("symbol") or t.get("name")):
                return {"name": t.get("name"), "symbol": t.get("symbol")}
    return None


# ---------------------------------------------------------------- metadata decoding (pure, from Name & Logo Change Check)

_B58_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def b58encode32(data):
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


def metadata_pda(mint):
    m = decode_base58(mint)
    p = decode_base58(METAPLEX)
    if not m or len(m) != 32:
        return None
    return find_program_address([b"metadata", bytes(p), bytes(m)], METAPLEX)


def _bstr(buf, off, max_len):
    if off + 4 > len(buf):
        return None, off
    n = struct.unpack_from("<I", buf, off)[0]
    off += 4
    if n > max_len or off + n > len(buf):
        return None, off
    return buf[off:off + n].decode("utf-8", errors="replace").replace("\x00", "").strip(), off + n


def parse_metaplex(raw):
    if not isinstance(raw, (bytes, bytearray)) or len(raw) < 69 or raw[0] != 4:
        return None
    buf = bytes(raw)
    off = 1 + 64
    name, off = _bstr(buf, off, 256)
    symbol, off = _bstr(buf, off, 128)
    if name is None or symbol is None:
        return None
    return {"name": name, "symbol": symbol}


def token2022_metadata(info):
    for e in info.get("extensions") or []:
        if isinstance(e, dict) and e.get("extension") == "tokenMetadata" and isinstance(e.get("state"), dict):
            return e["state"]
    return None


PUMP_FEE_DISC = bytes.fromhex("d84a0900388c5d4b")


def fee_account_mint(raw):
    """The pump fee-sharing account stores its coin mint at byte offset 11 (checked live on 4 accounts)."""
    if not isinstance(raw, (bytes, bytearray)) or len(raw) < 43 or bytes(raw[:8]) != PUMP_FEE_DISC:
        return None
    mint = b58encode32(raw[11:43])
    return mint if is_solana_address(mint) and mint != SYSTEM else None


# ---------------------------------------------------------------- coin info

def coin_info(mint, rpc_transport=None, get_transport=None, mint_account=None):
    """Name / symbol / supply / decimals / authorities for a mint. Never raises."""
    out = {"mint": mint, "name": None, "symbol": None, "program": None, "decimals": None, "supply": None,
           "mint_authority": None, "freeze_authority": None, "found": False, "name_source": None}
    if mint in KNOWN_TOKENS:
        out["name"], out["symbol"] = KNOWN_TOKENS[mint]
        out["name_source"] = "known"
    v = mint_account
    if v is None and mint:
        try:
            v = account_info(mint, rpc_transport)
        except net.RpcError:
            v = None
    p = _parsed(v)
    if p and p.get("type") == "mint":
        info = p.get("info") or {}
        out["found"] = True
        out["program"] = "token2022" if v.get("owner") == TOKEN_2022_PROGRAM else "spl"
        out["decimals"] = info.get("decimals")
        sup = _f(info.get("supply"))
        if sup is not None and isinstance(out["decimals"], int):
            out["supply"] = sup / (10 ** out["decimals"])
        out["mint_authority"] = info.get("mintAuthority")
        out["freeze_authority"] = info.get("freezeAuthority")
        tm = token2022_metadata(info)
        if tm and (tm.get("name") or tm.get("symbol")) and out["name_source"] != "known":
            out["name"], out["symbol"], out["name_source"] = tm.get("name"), tm.get("symbol"), "Token-2022 metadata"
    if out["name_source"] in (None,) and mint:
        pda = metadata_pda(mint)
        if pda:
            try:
                raw, owner = raw_data(pda, rpc_transport)
            except net.RpcError:
                raw, owner = None, None
            md = parse_metaplex(raw) if owner == METAPLEX else None
            if md and (md["name"] or md["symbol"]):
                out["name"], out["symbol"], out["name_source"] = md["name"], md["symbol"], "Metaplex metadata"
    if out["name_source"] is None and mint:
        j = jup_token(mint, get_transport)
        if j and (j.get("name") or j.get("symbol")):
            out["name"], out["symbol"], out["name_source"] = j.get("name"), j.get("symbol"), "Jupiter"
        else:
            d = dex_token_name(mint, get_transport)
            if d:
                out["name"], out["symbol"], out["name_source"] = d.get("name"), d.get("symbol"), "DexScreener"
    out["name"] = clean_text(out["name"], 40) if out["name"] else None
    out["symbol"] = clean_text(out["symbol"], 16) if out["symbol"] else None
    return out


def _owner_kind(addr, rpc_transport=None):
    """Classify the owner of a token account: wallet | pool | program | other | unknown."""
    if not addr:
        return "unknown", None
    try:
        v = account_info(addr, rpc_transport)
    except net.RpcError:
        return "unknown", None
    if not v:
        return "wallet", None
    owner = v.get("owner")
    if v.get("executable"):
        return "program", KNOWN_PROGRAMS.get(addr)
    if owner in POOL_PROGRAMS:
        return "pool", POOL_PROGRAMS[owner]
    if owner == SYSTEM:
        return "wallet", None
    if owner == PUMP_FEE_PROGRAM:
        return "fee", None
    return "other", KNOWN_PROGRAMS.get(owner)


# ---------------------------------------------------------------- classification

def classify(addr, rpc_transport=None, get_transport=None):
    rep = {"address": addr, "kind": None, "notes": []}
    try:
        v = account_info(addr, rpc_transport)
    except net.RpcError as e:
        raise LookupFailed(str(e)) from e
    if not v:
        rep.update(kind="empty", lamports=0)
        return rep
    owner = v.get("owner")
    rep["owner_program"] = owner
    rep["lamports"] = v.get("lamports") or 0
    rep["space"] = v.get("space")
    p = _parsed(v)
    ptype = (p or {}).get("type")
    info = (p or {}).get("info") if isinstance((p or {}).get("info"), dict) else {}

    if owner in TOKEN_PROGRAMS and ptype == "mint":
        rep["kind"] = "mint"
        rep["coin"] = coin_info(addr, rpc_transport, get_transport, mint_account=v)
        return rep
    if owner in TOKEN_PROGRAMS and ptype == "account":
        rep["kind"] = "token_account"
        ta = _parsed_token_account(v) or {}
        rep["token_account"] = ta
        rep["token_program"] = "token2022" if owner == TOKEN_2022_PROGRAM else "spl"
        if ta.get("mint"):
            rep["coin"] = coin_info(ta["mint"], rpc_transport, get_transport)
        ok, oname = _owner_kind(ta.get("owner"), rpc_transport)
        rep["holder_kind"], rep["holder_program"] = ok, oname
        if ok == "pool" and ta.get("owner"):
            pair = lookup_pair(ta["owner"], get_transport)
            if pair:
                rep["pool_pair"] = _pair_summary(pair)
        return rep
    if owner in TOKEN_PROGRAMS and ptype == "multisig":
        rep.update(kind="other", other_type="token multisig account")
        return rep
    if v.get("executable"):
        rep.update(kind="program", program_name=KNOWN_PROGRAMS.get(addr), loader=KNOWN_PROGRAMS.get(owner, owner))
        return rep
    if owner in POOL_PROGRAMS:
        return _classify_pool(rep, addr, owner, rpc_transport, get_transport)
    if owner == PUMP_FEE_PROGRAM:
        rep["kind"] = "fee_account"
        try:
            raw, _ = raw_data(addr, rpc_transport)
        except net.RpcError:
            raw = None
        mint = fee_account_mint(raw)
        if mint:
            rep["fee_mint"] = mint
            rep["coin"] = coin_info(mint, rpc_transport, get_transport)
        return rep
    if owner == SYSTEM:
        if ptype == "nonce":
            rep.update(kind="other", other_type="nonce account", nonce_authority=info.get("authority"))
            return rep
        rep["kind"] = "wallet"
        return rep
    # DexScreener can confirm a pool even if the owner program is not in our list.
    pair = lookup_pair(addr, get_transport)
    if pair:
        rep["kind"] = "pool"
        rep["pool_program"] = KNOWN_PROGRAMS.get(owner, "unknown pool program")
        rep["pool_pair"] = _pair_summary(pair)
        rep["pool_confirmed_by"] = "DexScreener"
        return rep
    label = OTHER_TYPES.get(owner)
    if ptype and not label:
        label = {"lookupTable": "address lookup table", "delegated": "stake account",
                 "initialized": "stake account"}.get(ptype)
    if owner == SYSTEM:
        label = None
    rep.update(kind="other", other_type=label or "program-owned account",
               owner_name=KNOWN_PROGRAMS.get(owner))
    if owner == METAPLEX and ptype is None:
        try:
            raw, _ = raw_data(addr, rpc_transport)
        except net.RpcError:
            raw = None
        md = parse_metaplex(raw)
        if md and len(raw) >= 65:
            mint = b58encode32(raw[33:65])
            rep["metadata_mint"] = mint
            rep["metadata_name"], rep["metadata_symbol"] = clean_text(md["name"], 40), clean_text(md["symbol"], 16)
    return rep


def _pair_summary(pair):
    b = pair.get("baseToken") or {}
    q = pair.get("quoteToken") or {}
    dex = pair.get("dexId")
    labels = pair.get("labels") or []
    return {"base_mint": b.get("address"), "base_symbol": clean_text(b.get("symbol"), 16) or None,
            "base_name": clean_text(b.get("name"), 40) or None,
            "quote_mint": q.get("address"), "quote_symbol": clean_text(q.get("symbol"), 16) or None,
            "dex": clean_text(dex, 24) if dex else None,
            "labels": [clean_text(x, 16) for x in labels if isinstance(x, str)][:3],
            "liquidity_usd": _f((pair.get("liquidity") or {}).get("usd"))}


def _classify_pool(rep, addr, owner, rpc_transport, get_transport):
    rep["kind"] = "pool"
    rep["pool_program"] = POOL_PROGRAMS.get(owner, "pool program")
    rep["is_curve"] = owner == PUMP_CURVE_PROGRAM
    pair = lookup_pair(addr, get_transport)
    if pair:
        rep["pool_pair"] = _pair_summary(pair)
        rep["pool_confirmed_by"] = "DexScreener"
    vaults = pool_owned_vaults(addr, rpc_transport)
    if vaults:
        rep["vaults"] = [{"mint": x["mint"], "amount": x["amount"]} for x in vaults[:4]]
    if not pair and vaults:
        mints = [x["mint"] for x in vaults]
        quotes = [m for m in mints if m in KNOWN_TOKENS]
        coins = [m for m in mints if m not in KNOWN_TOKENS]
        ps = {"base_mint": (coins or mints)[0], "quote_mint": quotes[0] if quotes else (mints[1] if len(mints) > 1 else None)}
        rep["pool_pair"] = ps
        rep["pool_confirmed_by"] = "pool vaults"
    ps = rep.get("pool_pair")
    if ps and ps.get("base_mint"):
        base, quote = ps.get("base_mint"), ps.get("quote_mint")
        # If the pool's "base" is SOL/USDC and the quote is a coin, the coin is the quote side.
        if base in KNOWN_TOKENS and quote and quote not in KNOWN_TOKENS:
            base, quote = quote, base
            ps["swapped"] = True
        ps["coin_mint"] = base
        rep["coin"] = coin_info(base, rpc_transport, get_transport)
        if quote:
            rep["quote"] = coin_info(quote, rpc_transport, get_transport) if quote not in KNOWN_TOKENS else {
                "mint": quote, "symbol": KNOWN_TOKENS[quote][1], "name": KNOWN_TOKENS[quote][0]}
    return rep


# ---------------------------------------------------------------- .sol names

def resolve_sol_name(name):
    """Resolve a .sol name read-only with the /solname resolver. Returns dict(status, address)."""
    if SNC_DIR not in sys.path:
        sys.path.insert(0, SNC_DIR)
    from snc import resolve as R  # noqa: E402
    from snc import rpc as SRPC  # noqa: E402
    try:
        r = R.resolve_many([name])[0]
    except SRPC.RpcError as e:
        raise LookupFailed(str(e)) from e
    return {"status": r.get("status"), "address": r.get("address"), "registered": r.get("registered")}


NAME_RESOLVER = None  # tests replace it: fn(name) -> dict


def scan_address(addr, rpc_transport=None, get_transport=None, use_cache=True):
    key = ("addr", addr)
    now = time.time()
    if use_cache and rpc_transport is None and get_transport is None:
        with _cache_lock:
            hit = _cache.get(key)
        if hit and now - hit[0] < CACHE_TTL_S:
            return dict(hit[1])
    rep = classify(addr, rpc_transport, get_transport)
    if use_cache and rpc_transport is None and get_transport is None:
        with _cache_lock:
            _cache[key] = (now, dict(rep))
            if len(_cache) > 500:
                for k in sorted(_cache, key=lambda k: _cache[k][0])[:250]:
                    _cache.pop(k, None)
    return rep


def scan_sol_name(name, tld=".sol", rpc_transport=None, get_transport=None):
    r = (NAME_RESOLVER or resolve_sol_name)(name)
    rep = {"sol_name": name + tld, "name_status": r.get("status")}
    if r.get("status") == "resolved" and r.get("address") and is_solana_address(r["address"]):
        rep.update(scan_address(r["address"], rpc_transport, get_transport))
    else:
        rep["kind"] = "name_unresolved"
    return rep
