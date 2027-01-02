#!/usr/bin/env python3
"""/routecheck (alias /swaproute) Safe Swap Route Checker for the Costco Cat ($CCAT) group (Dec 30 2026).

Before a swap, a member sees the real path the trade takes, about what comes back, the price impact, and whether the
token is the official $CCAT. Private chat only, one-tap buttons.

  Buy official $CCAT   $CCAT trades in a Meteora pool priced in COST, and Jupiter has no direct SOL -> $CCAT route.
                       So a SOL buy is two steps: (1) SOL -> COST, a live Jupiter quote with its route, price impact
                       and minimum received; (2) COST -> $CCAT on the official pool, estimated from the pool's own
                       on-chain price (sqrt price in the Meteora DBC pool account), the live pool fee and the pool
                       liquidity. Shows the combined result, the official contract address and a checklist.
  Sell official $CCAT  The reverse: $CCAT -> COST on the official pool (estimate), then COST -> SOL (Jupiter quote).
  Check another token  Paste a token contract address (or a Solscan / DexScreener / GeckoTerminal link). Buy with SOL
                       or sell for SOL: live Jupiter quote with route, price impact, minimum received. If the token
                       calls itself CCAT but is not the official mint, a big copycat warning comes first. If Jupiter
                       has no route, the tool says so and shows the token's pools from GeckoTerminal.

Live data: Jupiter public quote, price and token APIs (lite-api.jup.ag), GeckoTerminal, EmberCurve public market JSON,
public Solana RPC. No Helius. Results are cached briefly and outbound calls are paced. Missing data is shown as
"unavailable", never as a made-up number. Nothing is stored on disk; per-user screen state lives in memory briefly.

Never asks for, stores or echoes a seed phrase or private key. Seed phrases, private keys, JSON keypairs and secrets
inside links are refused before any network call (dm_secret_guard + BIP39 wordlist ratio), the pasted message is
deleted when possible, and pasted input is never written to the log.
Hooks into guided_tools.py (KEY, COMMANDS, MENU_BUTTON, mode(), run(), RUN_ON_OPEN) plus CALLBACK_PREFIX/on_callback.
In a group, /routecheck only replies with one button that opens the private chat.
Config: config.json -> "route_check": {"mode": "off|admins|public", "user_cooldown_seconds": 10, "cache_seconds": 45}.
"""
import base64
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
KEY = "routecheck"
CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 10, "cache_seconds": 45}
MOD_EXEMPT = False
RUN_ON_OPEN = True
SYNC = False
COMMANDS = ("routecheck", "swaproute")
CALLBACK_PREFIX = "rchk:"
ICON = "\U0001F9ED"
NAME = "Safe Swap Route Checker"
MENU_BUTTON = {"text": ICON + " Safe Swap Route Checker", "callback_data": "routecheck:open"}
BOT_USERNAME = "CostcopussycatCCAT_bot"
FOOTER = "Education only, never a buy or sell signal. Quotes change every few seconds. NFA, DYOR. Not affiliated with Costco Wholesale."
FALLBACK_CCAT = "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH"
FALLBACK_COST = "CZEB3WNZuF2Yz1z2H81RcCk8T7fsw82KB33zqamASVsg"
# The official $CCAT pool, pinned by address (Meteora DBC, base mint = official $CCAT, quote = COST). Never picked by
# GeckoTerminal liquidity, so a padded look-alike pool cannot become "the official pool".
OFFICIAL_POOL = "3i9HGe74b5UBWBrgJSvVuJj2xL446EBTAwUGoLMNgELW"
MARKET_REFRESH_SECONDS = 20   # a Refresh tap reuses the pool facts when they are younger than this

SOL_RPC = "https://api.mainnet-beta.solana.com"
GT_POOLS = "https://api.geckoterminal.com/api/v2/networks/solana/tokens/%s/pools?page=1"
JUP_PRICE = "https://lite-api.jup.ag/price/v3?ids="
JUP_QUOTE = "https://lite-api.jup.ag/swap/v1/quote?"
JUP_SEARCH = "https://lite-api.jup.ag/tokens/v2/search?query="
EMBER = "https://embercurve.fun/api/solana/market/%s"
WSOL = "So11111111111111111111111111111111111111112"
DBC_PROGRAM = "dbcij3LWUppWqq96dh6gJWwBifmcGfLSB5D4DuSMaqN"
TOKEN_PROGRAMS = ("TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA", "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb")
ALLOWED_HOSTS = ("api.geckoterminal.com", "lite-api.jup.ag", "embercurve.fun", "api.mainnet-beta.solana.com")
MAX_BYTES = 4_000_000
UA = {"User-Agent": "CostcoCatBot/route-check (+https://costcocat.com)", "Accept": "application/json",
      "Content-Type": "application/json"}
SLIPPAGE_BPS = 100          # 1%, the minimum-received figure shown
MIN_CALL_GAP = 0.25         # seconds between outbound calls from this tool (rate limit)
RPC_IMPL = None    # tests: (url, payload dict) -> parsed JSON (raise for network errors)
GET_IMPL = None    # tests: (url) -> parsed JSON, or (status, parsed JSON); raise for network errors
CLOCK = time.time
SLEEP = time.sleep
JOBS = GB.Jobs(max_running=2, max_waiting=4)
COOL = GB.Cooldown()
STATE_TTL = 1800
MAX_SOL = 10_000.0
MAX_USD = 1_000_000.0
MAX_TOKENS = 1e15
SOL_PRESETS = (("0.1", "a01"), ("0.25", "a025"), ("0.5", "a05"), ("1", "a1"))
CCAT_PRESETS = (("100,000", "c100k"), ("1,000,000", "c1m"), ("10,000,000", "c10m"))
PRESET_VALUES = {"a01": (0.1, "sol"), "a025": (0.25, "sol"), "a05": (0.5, "sol"), "a1": (1.0, "sol"),
                 "c100k": (100_000.0, "token"), "c1m": (1_000_000.0, "token"), "c10m": (10_000_000.0, "token")}

_B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_ADDR_RE = re.compile(r"[%s]{32,44}" % _B58)
_LINK_RE = re.compile(
    r"(?i)^(?:https?://)?(?:www\.)?(?:solscan\.io/(?:account|token)|explorer\.solana\.com/address|solana\.fm/address|"
    r"dexscreener\.com/solana|geckoterminal\.com/solana/pools|jup\.ag/swap/[A-Za-z0-9]+-|embercurve\.fun/t)/"
    r"([%s]{32,44})/?(?:[?#]\S*)?$" % _B58)
_NUM = r"(\d{1,15}(?:[.,]\d{1,9})?|\d{1,3}(?:,\d{3})+(?:\.\d{1,9})?|\d{1,3}(?:_\d{3})+)"
_AMOUNT_RE = re.compile(r"(?i)^\s*(\$)?\s*" + _NUM + r"\s*(\$|usd|dollars?|bucks|sol|ccat|tokens?)?\s*$")
_SIDE_RE = re.compile(r"(?i)^(buy|sell)\b\s*(.*)$", re.S)
_CB_RE = re.compile(r"^rchk:(home|buy|sell|other|how|custom|refresh|obuy|osell|again|"
                    r"a01|a025|a05|a1|c100k|c1m|c10m)$")

_LOCK = threading.RLock()
_STATE = {}     # uid -> {"screen": ..., "side": ..., "mint": ..., "amount": (v, unit), "t": ts}
_TAP = {}
_CACHE = {}     # key -> (t, value)
_LAST_CALL = [0.0]
_PACE = threading.Lock()


# ---------------- config ----------------
def _top_cfg():
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            top = json.load(f)
        return top if isinstance(top, dict) else {}
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("route check config read failed: %s\n" % type(e).__name__)
        return {}


def cfg():
    c = dict(DEFAULTS)
    section = _top_cfg().get("route_check")
    if isinstance(section, dict):
        c.update(section)
    return c


def mode():
    m = str(cfg().get("mode", "off")).lower()
    return m if m in ("off", "admins", "public") else "off"


def is_on():
    return mode() == "public"


def official_ca():
    ca = str(_top_cfg().get("contract_address") or "").strip()
    return ca if valid_address(ca) else FALLBACK_CCAT


def official_buy_url():
    ca = official_ca()
    url = str(_top_cfg().get("embercurve_url") or "").strip()
    if url.startswith("https://embercurve.fun/") and url.rstrip("/").endswith("/" + ca):
        return url
    return "https://embercurve.fun/t/" + ca


def handles(cmd):
    return cmd in COMMANDS and mode() in ("admins", "public")


def allowed(B, frm):
    m = mode()
    if m == "public":
        return True
    if m == "admins":
        try:
            return bool(B.is_privileged({"from": frm or {}}))
        except Exception:  # noqa: BLE001
            return False
    return False


def prompt_text():
    return home_screen()[0]


def deep_link():
    return "https://t.me/%s?start=%s" % (BOT_USERNAME, KEY)


def redact_for_log(text):
    s = str(text or "").strip()
    m = re.match(r"(?i)^/(routecheck|swaproute)(?:@\w+)?(?![A-Za-z0-9_])(.*)$", s, re.S)
    if m and m.group(2).strip():
        return "/" + m.group(1).lower() + " [input not logged]"
    return None


def mod_input_ok(rest):
    return False   # group use only ever gets the DM button, so nothing needs a moderation exemption


# ---------------- input ----------------
def _b58_len(s):
    n = 0
    for ch in s:
        n = n * 58 + _B58.index(ch)
    size = (n.bit_length() + 7) // 8
    return size + (len(s) - len(s.lstrip("1")))


def valid_address(s):
    return bool(_ADDR_RE.fullmatch(s or "")) and _b58_len(s) == 32


def parse_address(text):
    s = str(text or "").strip()
    m = _LINK_RE.match(s)
    if m:
        s = m.group(1)
    return s if valid_address(s) else None


def _to_float(raw):
    if re.fullmatch(r"\d{1,3}(?:,\d{3})+(?:\.\d{1,9})?", raw):
        raw = raw.replace(",", "")
    raw = raw.replace("_", "")
    if "," in raw:
        if "." in raw:
            return None
        raw = raw.replace(",", ".")
    try:
        return float(raw)
    except ValueError:
        return None


def parse_amount(text):
    """Returns (value, unit) with unit in 'sol' | 'usd' | 'token' | None (no unit typed), or None."""
    s = str(text or "").strip()
    m = _AMOUNT_RE.match(s)
    if not m:
        return None
    v = _to_float(m.group(2))
    if v is None or not math.isfinite(v) or v <= 0:
        return None
    tail = (m.group(3) or "").lower()
    if m.group(1) or tail in ("$", "usd", "dollar", "dollars", "bucks"):
        unit = "usd"
    elif tail == "sol":
        unit = "sol"
    elif tail:
        unit = "token"
    else:
        unit = None
    cap = {"usd": MAX_USD, "sol": MAX_SOL}.get(unit, MAX_TOKENS)
    if v > cap:
        return None
    return v, unit


def split_side(rest):
    """'sell 100 ccat' -> ('sell', '100 ccat'); otherwise (None, rest)."""
    m = _SIDE_RE.match(str(rest or "").strip())
    if m:
        return m.group(1).lower(), m.group(2).strip()
    return None, str(rest or "").strip()


def _looks_like_input(s):
    if parse_amount(s) is not None or parse_address(s):
        return True
    side, rest = split_side(s)
    if side and rest and (parse_amount(rest) is not None or parse_address(rest)):
        return True
    parts = s.split()
    if len(parts) == 2:
        a, b = parts
        if (parse_address(a) and parse_amount(b)) or (parse_amount(a) and parse_address(b)):
            return True
    return False


def _pasted_secret(rest):
    s = str(rest or "").strip()
    if not s:
        return False
    if _looks_like_input(s):
        return False
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("route check strict secret check failed: %s\n" % type(e).__name__)
    try:
        import bip39_ratio
        if bip39_ratio.bip39_ratio_secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("route check bip39 check failed: %s\n" % type(e).__name__)
    try:
        import dm_secret_guard
        return bool(dm_secret_guard._last_resort(s))
    except Exception:  # noqa: BLE001
        return False


def run_secret_refusal(B, msg, private):
    GB.delete(B, msg, private, "route_check_secret_paste")
    B.log("route_check_secret_refused", private=private)
    GB.send(B, msg, "\U0001F6D1 STOP. That looks like a seed phrase or private key. I deleted it if I could. "
            "Never share it with anyone, not even a bot, and never type it into a website to \"swap\" or \"claim\". "
            "If you pasted it anywhere online, move your funds to a new wallet. The Safe Swap Route Checker never "
            "needs it.", private, "route_check_secret_warning")
    return True


# ---------------- network ----------------
class _SameHostRedirects(urllib.request.HTTPRedirectHandler):
    """Allows a redirect only to https on one of ALLOWED_HOSTS (the same host or another allowlisted API host)."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new = urllib.parse.urlparse(newurl)
        if new.scheme != "https" or new.hostname not in ALLOWED_HOSTS:
            raise urllib.error.URLError("redirect to another host refused")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_OPENER = urllib.request.build_opener(_SameHostRedirects)


def _pace():
    with _PACE:
        wait = _LAST_CALL[0] + MIN_CALL_GAP - time.monotonic()
        if wait > 0:
            SLEEP(wait)
        _LAST_CALL[0] = time.monotonic()


def get_json(url):
    """GET JSON from an allowed host. Returns (status, data). status 0 = network failure."""
    host = urllib.parse.urlparse(url).hostname
    if urllib.parse.urlparse(url).scheme != "https" or host not in ALLOWED_HOSTS:
        return 0, None
    if GET_IMPL is not None:
        try:
            r = GET_IMPL(url)
        except Exception:  # noqa: BLE001
            return 0, None
        if isinstance(r, tuple) and len(r) == 2:
            return r
        return (200, r) if r is not None else (0, None)
    for i in range(2):
        _pace()
        try:
            req = urllib.request.Request(url, headers={k: v for k, v in UA.items() if k != "Content-Type"})  # noqa: S310  # nosec B310 - host checked against ALLOWED_HOSTS above
            with _OPENER.open(req, timeout=15) as r:  # noqa: S310  # nosec B310 - fixed https API hosts, redirects only to allowlisted hosts
                return r.status, json.loads(r.read(MAX_BYTES))
        except urllib.error.HTTPError as e:
            if e.code == 429:
                SLEEP(1.5 * (i + 1))
                continue
            try:
                body = json.loads(e.read(MAX_BYTES))
            except Exception:  # noqa: BLE001
                body = None
            return e.code, body
        except Exception:  # noqa: BLE001
            SLEEP(0.8)
    return 0, None


def rpc(method, params, tries=3):
    """Public Solana RPC. Returns result, or raises RuntimeError."""
    last = None
    for i in range(tries):
        try:
            payload = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
            if RPC_IMPL is not None:
                d = RPC_IMPL(SOL_RPC, payload)
            else:
                _pace()
                req = urllib.request.Request(SOL_RPC, json.dumps(payload).encode(), UA)
                with _OPENER.open(req, timeout=20) as r:  # noqa: S310  # nosec B310 - fixed https RPC host
                    d = json.loads(r.read(MAX_BYTES))
            if isinstance(d, dict) and "result" in d:
                return d["result"]
            last = "rpc error"
        except Exception as e:  # noqa: BLE001
            last = type(e).__name__
        SLEEP(1.0 * (i + 1))
    raise RuntimeError("%s failed: %s" % (method, last))


def _num(x):
    try:
        v = float(x)
        return v if math.isfinite(v) else None
    except (TypeError, ValueError):
        return None


def _cache_ttl():
    try:
        return max(0.0, min(600.0, float(cfg().get("cache_seconds", 45))))
    except (TypeError, ValueError):
        return 45.0


def _cached(key, fn, refresh=False, ttl=None, cache_ok=None, refresh_min_age=None):
    """cache_ok(val) -> False keeps a failed result out of the cache. refresh_min_age: a refresh still reuses a cached
    value younger than this many seconds."""
    ttl = _cache_ttl() if ttl is None else ttl
    with _LOCK:
        hit = _CACHE.get(key)
        if hit is not None:
            age = CLOCK() - hit[0]
            if (not refresh and age < ttl) or (refresh and refresh_min_age is not None and age < refresh_min_age):
                return hit[1]
    val = fn()
    if cache_ok is not None and not cache_ok(val):
        return val
    with _LOCK:
        _CACHE[key] = (CLOCK(), val)
        if len(_CACHE) > 2000:
            for k in sorted(_CACHE, key=lambda k: _CACHE[k][0])[:1000]:
                _CACHE.pop(k, None)
    return val


# ---------------- $CCAT pool facts ----------------
def _gt_pools(mint):
    st, d = get_json(GT_POOLS % mint)
    out = []
    for p in ((d or {}).get("data") or []) if isinstance(d, dict) else []:
        a = p.get("attributes") or {}
        rel = p.get("relationships") or {}
        out.append({
            "address": a.get("address"), "name": str(a.get("name") or "")[:40],
            "base": (((rel.get("base_token") or {}).get("data") or {}).get("id") or "").replace("solana_", "", 1),
            "quote": (((rel.get("quote_token") or {}).get("data") or {}).get("id") or "").replace("solana_", "", 1),
            "base_price_usd": _num(a.get("base_token_price_usd")),
            "quote_price_usd": _num(a.get("quote_token_price_usd")),
            "liquidity_usd": _num(a.get("reserve_in_usd")),
            "dex": (((rel.get("dex") or {}).get("data") or {}).get("id") or ""),
        })
    return out


def _prices(ids):
    st, d = get_json(JUP_PRICE + ",".join(ids))
    out = {}
    if isinstance(d, dict):
        for i in ids:
            out[i] = _num((d.get(i) or {}).get("usdPrice")) if isinstance(d.get(i), dict) else None
    return out


def _mint_decimals(mint):
    info = rpc("getAccountInfo", [mint, {"encoding": "jsonParsed"}])
    val = (info or {}).get("value") if isinstance(info, dict) else None
    if isinstance(val, dict) and val.get("owner") in TOKEN_PROGRAMS:
        parsed = (val.get("data") or {}).get("parsed") if isinstance(val.get("data"), dict) else None
        if isinstance(parsed, dict) and parsed.get("type") == "mint":
            try:
                return int(parsed["info"]["decimals"])
            except Exception:  # noqa: BLE001
                return None
    return None


def _account_bytes(addr):
    """Raw bytes of an account owned by the DBC program, or None."""
    info = rpc("getAccountInfo", [addr, {"encoding": "base64"}])
    val = (info or {}).get("value") if isinstance(info, dict) else None
    if not isinstance(val, dict) or val.get("owner") != DBC_PROGRAM:
        return None
    data = val.get("data")
    if not (isinstance(data, list) and data and data[1] == "base64"):
        return None
    try:
        return base64.b64decode(data[0])
    except Exception:  # noqa: BLE001
        return None


def _pool_bytes(pool, base_mint):
    b = _account_bytes(pool)
    if b is None or len(b) < 306 or _b58encode(b[136:168]) != base_mint:
        return None
    return b


def pool_spot_price(pool, base_mint):
    """On-chain spot price of the base token in quote-token units, from a Meteora DBC pool account. None if unreadable."""
    b = _pool_bytes(pool, base_mint)
    if b is None:
        return None
    sqrt_price = int.from_bytes(b[280:296], "little")
    if sqrt_price <= 0:
        return None
    raw = (sqrt_price / 2 ** 64) ** 2
    try:
        bd = _mint_decimals(base_mint)
        qd_vault = None
        quote_vault = _b58encode(b[200:232])
        vinfo = rpc("getAccountInfo", [quote_vault, {"encoding": "jsonParsed"}])
        vval = (vinfo or {}).get("value") if isinstance(vinfo, dict) else None
        if isinstance(vval, dict) and isinstance(vval.get("data"), dict):
            qd_vault = ((vval["data"].get("parsed") or {}).get("info") or {}).get("tokenAmount", {}).get("decimals")
    except Exception:  # noqa: BLE001
        bd, qd_vault = None, None
    if bd is None or qd_vault is None:
        return None
    price = raw * 10 ** (int(bd) - int(qd_vault))
    return price if 0 < price < 1e12 else None


# Meteora DBC layouts (Anchor, 8-byte discriminator included in the offsets).
POOL_CONFIG_OFFSET = 72          # VirtualPool.config
POOL_MIGRATED_OFFSET = 305       # VirtualPool.is_migrated
CFG_QUOTE_MINT_OFFSET = 8        # PoolConfig.quote_mint
CFG_COLLECT_FEE_MODE_OFFSET = 232
CFG_SQRT_START_OFFSET = 392      # PoolConfig.sqrt_start_price (u128)
CFG_CURVE_OFFSET = 408           # PoolConfig.curve: 20 x (sqrt_price u128, liquidity u128)
CFG_CURVE_POINTS = 20
Q128 = 2 ** 128


def read_curve(pool, base_mint, quote_mint=None):
    """Curve segments of a Meteora DBC pool: {"sqrt": current sqrt price, "segments": [(lo, hi, L), ...],
    "collect_fee_mode": 0 quote / 1 output}. None when the pool or its config can't be read or verified.
    The pool must be owned by the DBC program and its base mint must be base_mint (the official $CCAT)."""
    b = _pool_bytes(pool, base_mint)
    if b is None or b[POOL_MIGRATED_OFFSET] != 0:
        return None
    sqrt_price = int.from_bytes(b[280:296], "little")
    config = _b58encode(b[POOL_CONFIG_OFFSET:POOL_CONFIG_OFFSET + 32])
    if sqrt_price <= 0 or not valid_address(config):
        return None
    c = _account_bytes(config)
    if c is None or len(c) < CFG_CURVE_OFFSET + 32 * CFG_CURVE_POINTS:
        return None
    if quote_mint and _b58encode(c[CFG_QUOTE_MINT_OFFSET:CFG_QUOTE_MINT_OFFSET + 32]) != quote_mint:
        return None
    start = int.from_bytes(c[CFG_SQRT_START_OFFSET:CFG_SQRT_START_OFFSET + 16], "little")
    points = []
    for i in range(CFG_CURVE_POINTS):
        o = CFG_CURVE_OFFSET + 32 * i
        sp = int.from_bytes(c[o:o + 16], "little")
        liq = int.from_bytes(c[o + 16:o + 32], "little")
        if sp == 0 or liq == 0:
            break
        points.append((sp, liq))
    segments, lo = [], start
    for sp, liq in points:
        if sp > lo:
            segments.append((lo, sp, liq))
        lo = max(lo, sp)
    if not segments or not (segments[0][0] <= sqrt_price <= segments[-1][1]):
        return None
    return {"sqrt": sqrt_price, "segments": segments, "collect_fee_mode": c[CFG_COLLECT_FEE_MODE_OFFSET],
            "config": config}


def _segment_index(segments, sqrt_price, up):
    """Index of the segment that holds sqrt_price. At a boundary, the upper segment when moving up, else the lower."""
    for i, (lo, hi, _l) in enumerate(segments):
        if up and lo <= sqrt_price < hi:
            return i
        if not up and lo < sqrt_price <= hi:
            return i
    return len(segments) - 1 if up else 0


def _ceil_div(a, b):
    return -(-a // b)


def curve_buy(curve, quote_in_raw):
    """Quote -> base on the curve (raw units, before any output fee). Returns (base_out_raw, next_sqrt) or None.
    next = cur + dQuote*2^128/L ; base out = L*(next-cur)/(cur*next). Walks into the next segment at a boundary.
    Past the last segment (the migration price) the output is capped at what the curve holds."""
    if not curve or quote_in_raw is None or quote_in_raw <= 0:
        return None
    segs = curve["segments"]
    cur = curve["sqrt"]
    i = _segment_index(segs, cur, True)
    left = int(quote_in_raw)
    out = 0
    while left > 0 and i < len(segs):
        lo, hi, liq = segs[i]
        if cur >= hi:
            i += 1
            continue
        to_edge = _ceil_div(liq * (hi - cur), Q128)   # quote that lifts the price to this segment's top
        if left < to_edge:
            nxt = cur + (left << 128) // liq
            if nxt > cur:
                out += liq * (nxt - cur) // (cur * nxt)
                cur = nxt
            left = 0
        else:
            out += liq * (hi - cur) // (cur * hi)
            left -= to_edge
            cur = hi
            i += 1
    return out, cur


def curve_sell(curve, base_in_raw):
    """Base -> quote on the curve (raw units, before any output fee). Returns (quote_out_raw, next_sqrt) or None.
    next = L*cur/(L + dBase*cur) ; quote out = L*(cur-next)/2^128. Walks into the previous segment at a boundary.
    Below the curve start the output is capped at the quote the curve holds."""
    if not curve or base_in_raw is None or base_in_raw <= 0:
        return None
    segs = curve["segments"]
    cur = curve["sqrt"]
    i = _segment_index(segs, cur, False)
    left = int(base_in_raw)
    out = 0
    while left > 0 and i >= 0:
        lo, hi, liq = segs[i]
        if cur <= lo:
            i -= 1
            continue
        to_edge = _ceil_div(liq * (cur - lo), cur * lo) if lo > 0 else left
        if left < to_edge:
            nxt = (liq * cur) // (liq + left * cur)
            if nxt < cur:
                out += (liq * (cur - nxt)) >> 128
                cur = nxt
            left = 0
        else:
            out += (liq * (cur - lo)) >> 128
            left -= to_edge
            cur = lo
            i -= 1
    return out, cur


def curve_quote_depth(curve):
    """Virtual quote-side depth of the current segment, L*sqrtP/2^128, in raw quote units."""
    if not curve:
        return None
    segs = curve["segments"]
    _lo, _hi, liq = segs[_segment_index(segs, curve["sqrt"], True)]
    return (liq * curve["sqrt"]) >> 128


def _b58encode(b):
    n = int.from_bytes(b, "big")
    s = ""
    while n:
        n, r = divmod(n, 58)
        s = _B58[r] + s
    return "1" * (len(b) - len(b.lstrip(b"\0"))) + s


def ccat_market(refresh=False):
    """Live facts about the official $CCAT pool. Every field may be None when its source is unavailable.
    A refresh reuses facts younger than MARKET_REFRESH_SECONDS (Refresh taps re-quote only the Jupiter legs)."""
    return _cached("ccat_market", _ccat_market_fetch, refresh=refresh, refresh_min_age=MARKET_REFRESH_SECONDS)


def _ccat_market_fetch():
    ca = official_ca()
    out = {"ca": ca, "pool": None, "quote_mint": None, "quote_symbol": None, "price_usd": None,
           "price_in_quote": None, "price_source": None, "liquidity_usd": None, "fee_pct": None,
           "paused": None, "sol_price_usd": None, "quote_price_usd": None, "ccat_decimals": None,
           "quote_decimals": None}
    out["pool"] = OFFICIAL_POOL   # pinned by address; checked on-chain below (owner + base mint)
    pools = _gt_pools(ca)
    best = None
    for p in pools:
        if p.get("address") == OFFICIAL_POOL and p["base"] == ca:
            best = p
            break
    if best is not None:
        out["liquidity_usd"] = best["liquidity_usd"]
        out["price_usd"] = best["base_price_usd"]
        if valid_address(best["quote"]):
            out["quote_mint"] = best["quote"]
        if "/" in best["name"]:
            out["quote_symbol"] = best["name"].split("/", 1)[1].strip().split(" ")[0][:12] or None
    st, ember = get_json(EMBER % ca)
    mk = (ember or {}).get("market") if isinstance(ember, dict) else None
    if isinstance(mk, dict) and mk.get("mint") == ca:
        if mk.get("quoteTicker"):
            out["quote_symbol"] = str(mk.get("quoteTicker"))[:12]
        if mk.get("quoteMint") and valid_address(str(mk.get("quoteMint"))):
            out["quote_mint"] = str(mk.get("quoteMint"))
        fee = _num(mk.get("feeBps"))
        if fee is not None and 0 <= fee <= 5000:
            out["fee_pct"] = fee / 100.0
        if isinstance(mk.get("paused"), bool):
            out["paused"] = mk.get("paused")
        if mk.get("pool") and str(mk.get("pool")) != OFFICIAL_POOL:
            sys.stderr.write("route check: EmberCurve reports a different pool; keeping the pinned official pool\n")
    if not out["quote_mint"]:
        out["quote_mint"] = FALLBACK_COST if out["quote_symbol"] in (None, "COST") else None
    ids = [WSOL, ca] + ([out["quote_mint"]] if out["quote_mint"] else [])
    pr = _prices(ids)
    out["sol_price_usd"] = pr.get(WSOL)
    out["quote_price_usd"] = pr.get(out["quote_mint"]) if out["quote_mint"] else None
    if out["price_usd"] is None:
        out["price_usd"] = pr.get(ca)
    spot = None
    out["curve"] = None
    out["pool_verified"] = False
    try:
        spot = pool_spot_price(out["pool"], ca)   # None unless DBC-owned and base mint == official $CCAT
        out["pool_verified"] = spot is not None
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("route check pool read failed: %s\n" % type(e).__name__)
    gt_in_quote = None
    if out["price_usd"] and out["quote_price_usd"]:
        gt_in_quote = out["price_usd"] / out["quote_price_usd"]
    if spot and (gt_in_quote is None or 0.2 <= spot / gt_in_quote <= 5.0):
        out["price_in_quote"], out["price_source"] = spot, "on-chain pool price"
    elif gt_in_quote and best is not None:
        out["price_in_quote"], out["price_source"] = gt_in_quote, "GeckoTerminal price"
    try:
        out["ccat_decimals"] = _mint_decimals(ca)
        out["quote_decimals"] = _mint_decimals(out["quote_mint"]) if out["quote_mint"] else None
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("route check decimals read failed: %s\n" % type(e).__name__)
    if out["pool_verified"]:
        try:
            curve = read_curve(out["pool"], ca, out["quote_mint"])
            if curve and out["ccat_decimals"] is not None and out["quote_decimals"] is not None:
                curve["base_decimals"] = out["ccat_decimals"]
                curve["quote_decimals"] = out["quote_decimals"]
                out["curve"] = curve
                depth = curve_quote_depth(curve)
                if depth is not None:
                    out["quote_depth"] = depth / 10 ** int(out["quote_decimals"])
        except Exception as e:  # noqa: BLE001
            sys.stderr.write("route check curve read failed: %s\n" % type(e).__name__)
    return out


# ---------------- Jupiter quotes ----------------
def jup_quote(in_mint, out_mint, raw_amount, refresh=False):
    """Live Jupiter quote. Returns dict: status 'ok' | 'no_route' | 'unavailable', plus amounts."""
    raw_amount = int(raw_amount)
    if raw_amount <= 0:
        return {"status": "unavailable"}
    key = "q:%s:%s:%d" % (in_mint, out_mint, raw_amount)
    return _cached(key, lambda: _jup_quote_fetch(in_mint, out_mint, raw_amount), refresh=refresh,
                   cache_ok=lambda v: isinstance(v, dict) and v.get("status") in ("ok", "no_route"))


def _jup_quote_fetch(in_mint, out_mint, raw_amount):
    q = urllib.parse.urlencode({"inputMint": in_mint, "outputMint": out_mint, "amount": str(raw_amount),
                                "slippageBps": str(SLIPPAGE_BPS), "swapMode": "ExactIn"})
    st, d = get_json(JUP_QUOTE + q)
    if st == 400 and isinstance(d, dict) and ("NOT_TRADABLE" in str(d.get("errorCode") or "")
                                              or "NO_ROUTES" in str(d.get("errorCode") or "")
                                              or "not tradable" in str(d.get("error") or "").lower()
                                              or "no route" in str(d.get("error") or "").lower()):
        return {"status": "no_route", "reason": str(d.get("errorCode") or "")[:40]}
    if st != 200 or not isinstance(d, dict) or "outAmount" not in d:
        return {"status": "unavailable"}
    try:
        out_raw = int(d["outAmount"])
        min_raw = int(d.get("otherAmountThreshold") or 0)
    except (TypeError, ValueError):
        return {"status": "unavailable"}
    if out_raw <= 0:
        return {"status": "no_route", "reason": "zero output"}
    hops = []
    for h in d.get("routePlan") or []:
        si = (h or {}).get("swapInfo") or {}
        label = _clean_label(si.get("label"))
        pct = h.get("percent")
        hops.append((label, pct if isinstance(pct, int) else None))
    impact = _num(d.get("priceImpactPct"))
    return {"status": "ok", "out_raw": out_raw, "min_raw": min_raw if min_raw > 0 else None,
            "impact_pct": impact * 100.0 if impact is not None else None,
            "usd": _num(d.get("swapUsdValue")), "hops": hops[:8]}


def direct_ccat_route(refresh=False):
    """Does Jupiter offer a direct SOL -> $CCAT route? Returns 'no_route' | 'ok' | 'unavailable'."""
    ca = official_ca()
    return _cached("direct", lambda: jup_quote(WSOL, ca, 100_000_000, refresh=True)["status"], refresh=refresh, ttl=600,
                   cache_ok=lambda v: v in ("ok", "no_route"),
                   refresh_min_age=MARKET_REFRESH_SECONDS if refresh else None)


# ---------------- estimates ----------------
def _impact(usd_in, liq):
    if usd_in is None or not liq or liq <= 0:
        return None
    side = liq / 2.0
    return usd_in / (side + usd_in) * 100.0


def _curve_ready(mk):
    c = mk.get("curve")
    return c if c and c.get("base_decimals") is not None and c.get("quote_decimals") is not None else None


def pool_leg_buy(cost_in, mk):
    """COST -> $CCAT on the official pool (estimate). Uses the DBC curve math when the curve was read."""
    res = {"in": cost_in, "fee_pct": mk.get("fee_pct"), "fee": None, "out": None, "impact_pct": None, "usd_in": None,
           "model": None, "before_impact": False}
    if cost_in is None:
        return res
    fee_pct = mk.get("fee_pct")
    curve = _curve_ready(mk)
    mode = curve.get("collect_fee_mode") if curve else 0
    after = cost_in
    if fee_pct is not None and mode != 1:
        res["fee"] = cost_in * fee_pct / 100.0
        after = cost_in - res["fee"]
    if mk.get("quote_price_usd"):
        res["usd_in"] = cost_in * mk["quote_price_usd"]
    if curve:
        raw_in = _raw(after, curve["quote_decimals"])
        got = curve_buy(curve, raw_in) if raw_in else None
        if got:
            out_raw, _nxt = got
            if fee_pct is not None and mode == 1:
                res["fee"] = _ui(out_raw, curve["base_decimals"]) * fee_pct / 100.0
                out_raw = out_raw * (1.0 - fee_pct / 100.0)
            spot_raw = curve["sqrt"] * curve["sqrt"]
            ideal = raw_in * Q128 / spot_raw
            res["out"] = _ui(out_raw, curve["base_decimals"])
            res["impact_pct"] = max(0.0, (1.0 - out_raw / ideal) * 100.0) if ideal > 0 else None
            res["model"] = "curve"
            return res
    # Fallback: rough model from the pool price and GeckoTerminal pool value.
    p = mk.get("price_in_quote")
    if p and p > 0:
        out = after / p
        if mk.get("quote_price_usd"):
            res["impact_pct"] = _impact(after * mk["quote_price_usd"], mk.get("liquidity_usd"))
        if res["impact_pct"] is not None:
            out *= 1.0 - res["impact_pct"] / 100.0
        else:
            res["before_impact"] = True
        res["out"] = out
        res["model"] = "rough"
    return res


def pool_leg_sell(ccat_in, mk):
    """$CCAT -> COST on the official pool (estimate). The curve runs on the full input; the fee comes off the output."""
    res = {"in": ccat_in, "fee_pct": mk.get("fee_pct"), "fee": None, "out": None, "impact_pct": None, "usd_in": None,
           "model": None, "before_impact": False}
    if ccat_in is None:
        return res
    fee_pct = mk.get("fee_pct")
    if mk.get("price_usd"):
        res["usd_in"] = ccat_in * mk["price_usd"]
    curve = _curve_ready(mk)
    if curve:
        raw_in = _raw(ccat_in, curve["base_decimals"])
        got = curve_sell(curve, raw_in) if raw_in else None
        if got:
            out_raw, _nxt = got
            spot_raw = curve["sqrt"] * curve["sqrt"]
            ideal = raw_in * spot_raw / Q128
            res["impact_pct"] = max(0.0, (1.0 - out_raw / ideal) * 100.0) if ideal > 0 else None
            gross = _ui(out_raw, curve["quote_decimals"])
            if fee_pct is not None:
                res["fee"] = gross * fee_pct / 100.0
                gross -= res["fee"]
            res["out"] = gross
            res["model"] = "curve"
            return res
    p = mk.get("price_in_quote")
    if not p or p <= 0:
        return res
    gross = ccat_in * p
    # Impact on the pre-fee input value.
    if mk.get("quote_price_usd"):
        res["impact_pct"] = _impact(gross * mk["quote_price_usd"], mk.get("liquidity_usd"))
    if res["impact_pct"] is not None:
        gross *= 1.0 - res["impact_pct"] / 100.0
    else:
        res["before_impact"] = True
    if fee_pct is not None:
        res["fee"] = gross * fee_pct / 100.0
        gross -= res["fee"]
    res["out"] = gross
    res["model"] = "rough"
    return res


def _raw(amount, decimals):
    if amount is None or decimals is None:
        return None
    try:
        return int(math.floor(amount * 10 ** int(decimals)))
    except (TypeError, ValueError, OverflowError):
        return None


def _ui(raw, decimals):
    if raw is None or decimals is None:
        return None
    return raw / 10 ** int(decimals)


def check_buy_ccat(amount, unit, refresh=False):
    mk = ccat_market(refresh=refresh)
    sol = amount
    problem = None
    if unit == "usd":
        sol = amount / mk["sol_price_usd"] if mk.get("sol_price_usd") else None
    elif unit == "token":
        # "buy 500000 ccat": a token amount, never SOL. Convert with the live prices.
        if mk.get("price_usd") and mk.get("sol_price_usd"):
            sol = amount * mk["price_usd"] / mk["sol_price_usd"]
        else:
            sol, problem = None, "convert"
    if sol is not None and sol > MAX_SOL:
        sol, problem = None, "too_big"
    res = {"side": "buy", "amount": amount, "unit": unit, "sol": sol, "mk": mk, "problem": problem,
           "direct": direct_ccat_route(), "leg1": None, "leg2": None, "cost": None}
    raw = _raw(sol, 9)
    if raw:
        res["leg1"] = jup_quote(WSOL, mk["quote_mint"], raw, refresh=refresh) if mk.get("quote_mint") else {"status": "unavailable"}
        if res["leg1"]["status"] == "ok":
            res["cost"] = _ui(res["leg1"]["out_raw"], mk.get("quote_decimals"))
    res["leg2"] = pool_leg_buy(res["cost"], mk)
    return res


def check_sell_ccat(amount, unit, refresh=False):
    mk = ccat_market(refresh=refresh)
    ccat = amount
    if unit == "usd":
        ccat = amount / mk["price_usd"] if mk.get("price_usd") else None
    elif unit == "sol":
        ccat = amount * mk["sol_price_usd"] / mk["price_usd"] if mk.get("sol_price_usd") and mk.get("price_usd") else None
    res = {"side": "sell", "amount": amount, "unit": unit, "ccat": ccat, "mk": mk,
           "direct": direct_ccat_route(), "leg1": pool_leg_sell(ccat, mk), "leg2": None, "sol": None}
    if unit == "sol" and amount > MAX_SOL:
        res["ccat"] = ccat = None
        res["leg1"] = pool_leg_sell(None, mk)
        res["problem"] = "too_big"
    cost_out = res["leg1"]["out"]
    raw = _raw(cost_out, mk.get("quote_decimals"))
    if raw and mk.get("quote_mint"):
        res["leg2"] = jup_quote(mk["quote_mint"], WSOL, raw, refresh=refresh)
        if res["leg2"]["status"] == "ok":
            res["sol"] = _ui(res["leg2"]["out_raw"], 9)
    return res


def token_info(mint):
    """Symbol, name, decimals and audit flags for a token, from Jupiter's token search. Missing -> None."""
    def fetch():
        st, d = get_json(JUP_SEARCH + urllib.parse.quote(mint))
        for t in d if isinstance(d, list) else []:
            if isinstance(t, dict) and t.get("id") == mint:
                audit = t.get("audit") if isinstance(t.get("audit"), dict) else {}
                return {"symbol": _clean(t.get("symbol"), 16), "name": _clean(t.get("name"), 40),
                        "decimals": t.get("decimals") if isinstance(t.get("decimals"), int) else None,
                        "holders": t.get("holderCount") if isinstance(t.get("holderCount"), int) else None,
                        "mint_auth_off": audit.get("mintAuthorityDisabled"),
                        "freeze_auth_off": audit.get("freezeAuthorityDisabled"),
                        "top_holders_pct": _num(audit.get("topHoldersPercentage")), "found": True}
        return {"found": False}
    return _cached("tok:" + mint, fetch, ttl=600)


def _clean(s, n):
    return re.sub(r"[^\w .$#+\-/!?']", "", str(s or ""))[:n].strip() or None


def address_kind(addr):
    """'mint' | 'other'. Raises RuntimeError when RPC is unavailable."""
    info = rpc("getAccountInfo", [addr, {"encoding": "jsonParsed"}])
    val = (info or {}).get("value") if isinstance(info, dict) else None
    if isinstance(val, dict) and val.get("owner") in TOKEN_PROGRAMS:
        parsed = (val.get("data") or {}).get("parsed") if isinstance(val.get("data"), dict) else None
        if isinstance(parsed, dict) and parsed.get("type") == "mint":
            return "mint", parsed["info"].get("decimals")
    return "other", None


def looks_like_ccat(info):
    sym = (info.get("symbol") or "").upper().replace("$", "")
    name = (info.get("name") or "").lower()
    return sym in ("CCAT", "CCATS") or "costco pussy" in name or "costco cat" in name


def check_other(mint, side, amount, unit, refresh=False):
    info = token_info(mint)
    dec = info.get("decimals")
    if dec is None:
        try:
            _k, dec = address_kind(mint)
        except Exception:  # noqa: BLE001
            dec = None
    prices = _prices([WSOL, mint])
    res = {"mint": mint, "side": side, "amount": amount, "unit": unit, "info": info, "decimals": dec,
           "sol_price_usd": prices.get(WSOL), "token_price_usd": prices.get(mint), "quote": None,
           "copycat": mint != official_ca() and looks_like_ccat(info), "official": mint == official_ca(),
           "in_ui": None, "pools": [], "problem": None}
    if side == "buy":
        sol = amount
        if unit == "usd":
            sol = amount / prices[WSOL] if prices.get(WSOL) else None
        elif unit == "token":
            # A token amount on a buy is never SOL. Convert with the live prices.
            if prices.get(mint) and prices.get(WSOL):
                sol = amount * prices[mint] / prices[WSOL]
            else:
                sol, res["problem"] = None, "convert"
        if sol is not None and sol > MAX_SOL:
            sol, res["problem"] = None, "too_big"
        res["in_ui"] = sol
        raw = _raw(sol, 9)
        if raw:
            res["quote"] = jup_quote(WSOL, mint, raw, refresh=refresh)
    else:
        tok = amount
        if unit == "usd":
            tok = amount / prices[mint] if prices.get(mint) else None
        elif unit == "sol":
            tok = amount * prices[WSOL] / prices[mint] if prices.get(WSOL) and prices.get(mint) else None
        res["in_ui"] = tok
        raw = _raw(tok, dec)
        if raw:
            res["quote"] = jup_quote(mint, WSOL, raw, refresh=refresh)
    if res["quote"] and res["quote"]["status"] != "ok":
        res["pools"] = _gt_pools(mint)[:3]
    return res


# ---------------- formatting ----------------
def fmt_usd(x):
    if x is None:
        return "unavailable"
    if abs(x) >= 1000:
        return "$%s" % format(x, ",.2f")
    if abs(x) >= 0.01 or x == 0:
        return "$%.2f" % x
    return "$%.8f" % x


def fmt_num(x, big=2):
    if x is None:
        return "unavailable"
    if abs(x) >= 1000:
        return format(x, ",.0f")
    if abs(x) >= 1:
        t = format(x, ",.%df" % big)
        return t.rstrip("0").rstrip(".") if "." in t else t
    if x == 0:
        return "0"
    return ("%.9f" % x).rstrip("0")


def fmt_pct(x):
    if x is None:
        return "unavailable"
    if 0 < x < 0.01:
        return "under 0.01%"
    return "%.2f%%" % x


def short(addr):
    return addr[:4] + "\u2026" + addr[-4:] if addr and len(addr) > 10 else str(addr)


def impact_note(x):
    if x is None:
        return ""
    if x >= 15:
        return " \U0001F6D1 very high: you would lose a big part of the value to price impact"
    if x >= 5:
        return " \u26A0\uFE0F high: a smaller amount would get a better rate"
    if x >= 1:
        return " (noticeable)"
    return " (low)"


def _clean_label(s):
    return re.sub(r"[^\w .+\-/]", "", str(s or "?"))[:24] or "?"


def route_text(hops):
    if not hops:
        return "unavailable"
    parts = []
    for label, pct in hops:
        label = _clean_label(label)
        parts.append(label + (" (%d%%)" % pct if pct is not None and pct != 100 else ""))
    return " \u2192 ".join(parts)


def _btn(text, data):
    return {"text": text, "callback_data": CALLBACK_PREFIX + data}


def _copy(text, value):
    return {"text": text, "copy_text": {"text": value}}


# ---------------- screens ----------------
def home_screen():
    text = "\n".join([
        ICON + " Safe Swap Route Checker",
        "",
        "Before you swap, see the real path your trade takes, about what comes back, and the price impact.",
        "",
        "\u2022 $CCAT trades in a pool priced in COST, not SOL. A SOL buy is normally two steps: SOL \u2192 COST, then "
        "COST \u2192 $CCAT on the official pool.",
        "\u2022 Many fake tokens use the CCAT name. Always match the contract address.",
        "",
        "Pick one below. This tool never asks you to connect a wallet or sign anything.",
        "",
        FOOTER])
    kb = {"inline_keyboard": [
        [_btn("\U0001F7E2 Buy official $CCAT", "buy")],
        [_btn("\U0001F534 Sell official $CCAT", "sell")],
        [_btn("\U0001F50E Check another token", "other")],
        [_btn("\u2753 How to read the result", "how")]]}
    return text, kb


def how_screen():
    text = "\n".join([
        ICON + " How to read the result",
        "",
        "\u2022 Route: the pools the swap passes through, in order.",
        "\u2022 Price impact: how much your own trade moves the price. Under 1% is low. Over 5% is high.",
        "\u2022 Minimum received: the least you get with 1% slippage before the swap fails.",
        "\u2022 Jupiter quote: a live quote from Jupiter, the main Solana swap router.",
        "\u2022 Pool estimate: worked out from the official pool's live price, fee and liquidity. The trading page "
        "shows the real amount.",
        "",
        "Before you sign: check the contract address, the amount and what the wallet asks you to approve. "
        "Never type your seed phrase.",
        "",
        FOOTER])
    return text, {"inline_keyboard": [[_btn("\u2B05\uFE0F Back", "home")]]}


def amount_screen(side):
    if side == "buy":
        text = "\n".join([ICON + " Buy official $CCAT", "",
                          "How much SOL do you want to spend? Tap an amount, or type one like 0.3 SOL or $25.",
                          "", FOOTER])
        rows = [[_btn(a + " SOL", k) for a, k in SOL_PRESETS[:2]], [_btn(a + " SOL", k) for a, k in SOL_PRESETS[2:]]]
    else:
        text = "\n".join([ICON + " Sell official $CCAT", "",
                          "How many $CCAT do you want to sell? Tap an amount, or type one like 500,000 CCAT or $25.",
                          "", FOOTER])
        rows = [[_btn(a + " CCAT", k) for a, k in CCAT_PRESETS]]
    rows.append([_btn("\u2328\uFE0F Type an amount", "custom")])
    rows.append([_btn("\u2B05\uFE0F Back", "home")])
    return text, {"inline_keyboard": rows}


def other_mint_screen():
    text = "\n".join([ICON + " Check another token", "",
                      "Paste the token's contract address (or a Solscan, DexScreener or GeckoTerminal link).",
                      "You can add an amount, like: <address> 0.5 SOL",
                      "", "Never paste a seed phrase or private key.", "", FOOTER])
    return text, {"inline_keyboard": [[_btn("\u2B05\uFE0F Back", "home")]]}


def other_side_screen(mint, info):
    sym = info.get("symbol") or short(mint)
    lines = [ICON + " Token " + short(mint), "", "Name: %s (%s)" % (info.get("name") or "unavailable", sym)]
    if mint != official_ca() and looks_like_ccat(info):
        lines += ["", "\U0001F6D1 COPYCAT WARNING: this token uses the CCAT name but it is NOT the official $CCAT.",
                  "Official $CCAT: " + official_ca()]
    elif mint == official_ca():
        lines += ["", "\u2705 This is the official $CCAT."]
    lines += ["", "Do you want to buy it with SOL, or sell it for SOL?", "", FOOTER]
    kb = {"inline_keyboard": [[_btn("\U0001F7E2 Buy with SOL", "obuy"), _btn("\U0001F534 Sell for SOL", "osell")],
                              [_btn("\u2B05\uFE0F Back", "other")]]}
    return "\n".join(lines), kb


def other_amount_screen(mint, side, info):
    sym = (info or {}).get("symbol") or "tokens"
    if side == "buy":
        text = "\n".join([ICON + " Buy %s with SOL" % sym, "",
                          "How much SOL? Tap an amount, or type one like 0.3 SOL or $25.", "", FOOTER])
        rows = [[_btn(a + " SOL", k) for a, k in SOL_PRESETS[:2]], [_btn(a + " SOL", k) for a, k in SOL_PRESETS[2:]]]
    else:
        text = "\n".join([ICON + " Sell %s for SOL" % sym, "",
                          "How many %s? Type an amount, like 1000 or $25." % sym, "", FOOTER])
        rows = []
    rows.append([_btn("\u2B05\uFE0F Back", "other")])
    return text, {"inline_keyboard": rows}


def _direct_line(status, side):
    if status == "no_route":
        return "\u2022 Jupiter has no direct SOL \u2194 $CCAT route, so the trade goes through COST."
    if status == "ok":
        return "\u2022 Jupiter now also shows a direct SOL \u2194 $CCAT route. Compare it, and still match the official contract address."
    return "\u2022 Direct SOL \u2194 $CCAT route on Jupiter: unavailable right now."


def _fee_text(leg, mk):
    t = fmt_pct(leg.get("fee_pct"))
    if leg.get("fee_pct") is not None:
        t += " base fee (at least; a volatility fee can add more)"
    return t


def _impact_label(leg):
    return "Price impact" if leg.get("model") == "curve" else "Rough price impact"


def _pool_depth_line(mk):
    if mk.get("quote_depth") is not None:
        q = mk.get("quote_symbol") or "COST"
        usd = mk["quote_depth"] * mk["quote_price_usd"] if mk.get("quote_price_usd") else None
        return "\u2022 Pool depth (%s side, from the curve): %s %s%s" % (
            q, fmt_num(mk["quote_depth"], 4), q, " (about %s)" % fmt_usd(usd) if usd is not None else "")
    return "\u2022 Pool value (includes unsold tokens): %s" % fmt_usd(mk.get("liquidity_usd"))


def _out_text(leg, sym_fmt):
    t = sym_fmt(leg.get("out"))
    if leg.get("before_impact") and leg.get("out") is not None:
        t += " (before price impact)"
    return t


def _worst_buy(res):
    """Leg-1 minimum received, run through the pool leg, minus the 1% slippage buffer."""
    l1 = res.get("leg1") or {}
    mk = res["mk"]
    if l1.get("status") != "ok" or not l1.get("min_raw"):
        return None
    leg = pool_leg_buy(_ui(l1["min_raw"], mk.get("quote_decimals")), mk)
    if leg.get("out") is None:
        return None
    return leg["out"] * (1.0 - SLIPPAGE_BPS / 10000.0)


def _worst_sell(res):
    """Pool-leg output minus the 1% buffer, then the Jupiter leg's minimum-received ratio."""
    l1, l2 = res.get("leg1") or {}, res.get("leg2") or {}
    if l1.get("out") is None or l2.get("status") != "ok" or not l2.get("out_raw"):
        return None
    worst_cost = l1["out"] * (1.0 - SLIPPAGE_BPS / 10000.0)
    ratio = (l2["min_raw"] / l2["out_raw"]) if l2.get("min_raw") else (1.0 - SLIPPAGE_BPS / 10000.0)
    return _ui(l2["out_raw"], 9) * (worst_cost / l1["out"]) * ratio if l1["out"] else None


def _problem_lines(res, side):
    p = res.get("problem")
    if p == "too_big":
        return ["\u26A0\uFE0F That amount is too large to check (over %s SOL). Try a smaller amount." % fmt_num(MAX_SOL)]
    if p == "convert":
        return ["\u26A0\uFE0F The live price is unavailable right now, so I can't turn a token amount into SOL. "
                "For buys, type a SOL or $ amount."]
    return []


def _paused_lines(mk):
    if mk.get("paused") is True:
        return ["", "\U0001F6D1 The official $CCAT market is PAUSED right now. Swaps may fail."]
    return []


def buy_result_screen(res):
    mk = res["mk"]
    q = mk.get("quote_symbol") or "COST"
    l1, l2 = res.get("leg1") or {}, res.get("leg2") or {}
    sol = res.get("sol")
    lines = [ICON + " Buy $CCAT with %s" % (fmt_num(sol, 4) + " SOL" if sol is not None else "your amount"), ""]
    if res.get("unit") == "token" and sol is not None:
        lines += ["(%s $CCAT at the live price)" % fmt_num(res.get("amount")), ""]
    prob = _problem_lines(res, "buy")
    if prob:
        lines += prob + [""]
    elif sol is None:
        lines += ["\u26A0\uFE0F The SOL price is unavailable right now, so I can't turn dollars into SOL. Try a SOL amount.", ""]
    lines += ["Official $CCAT: " + mk["ca"], _direct_line(res.get("direct"), "buy")]
    lines += _paused_lines(mk)
    lines += ["", "Step 1 \u00B7 SOL \u2192 %s (live Jupiter quote)" % q]
    if l1.get("status") == "ok":
        cost = res.get("cost")
        lines += ["\u2022 You get about: %s %s" % (fmt_num(cost, 6), q),
                  "\u2022 Minimum received at 1%% slippage: %s %s" % (fmt_num(_ui(l1.get("min_raw"), mk.get("quote_decimals")), 6), q),
                  "\u2022 Price impact: %s%s" % (fmt_pct(l1.get("impact_pct")), impact_note(l1.get("impact_pct"))),
                  "\u2022 Route: " + route_text(l1.get("hops"))]
    elif l1.get("status") == "no_route":
        lines.append("\u2022 Jupiter found no route from SOL to %s right now." % q)
    else:
        lines.append("\u2022 Jupiter quote unavailable right now.")
    lines += ["", "Step 2 \u00B7 %s \u2192 $CCAT on the official pool (estimate)" % q]
    lines += ["\u2022 Pool fee: %s" % _fee_text(l2, mk),
              "\u2022 About: %s $CCAT" % _out_text(l2, fmt_num),
              "\u2022 %s: %s%s" % (_impact_label(l2), fmt_pct(l2.get("impact_pct")), impact_note(l2.get("impact_pct"))),
              _pool_depth_line(mk),
              "\u2022 Price used: %s" % (mk.get("price_source") or "unavailable")]
    lines += ["", "Together: about %s $CCAT" % _out_text(l2, fmt_num)]
    worst = _worst_buy(res)
    if worst is not None:
        lines.append("Worst case with 1%% slippage: about %s $CCAT" % fmt_num(worst))
    if l2.get("out") and mk.get("price_usd"):
        lines.append("Worth about %s at the live price." % fmt_usd(l2["out"] * mk["price_usd"]))
    lines += ["", "Before you sign:",
              "\u2610 The contract address matches the official one, every character",
              "\u2610 You are on the official trading page: " + official_buy_url(),
              "\u2610 Keep a little SOL for fees",
              "\u2610 Read what your wallet asks you to approve",
              "", FOOTER]
    kb = {"inline_keyboard": [[_copy("\U0001F4CB Copy official CA", mk["ca"])],
                              [{"text": "\U0001F517 Official trading page", "url": official_buy_url()}],
                              [_btn("\U0001F504 Refresh", "refresh"), _btn("\U0001F501 Another amount", "buy")],
                              [_btn("\U0001F3E0 Start", "home")]]}
    return "\n".join(lines), kb


def sell_result_screen(res):
    mk = res["mk"]
    q = mk.get("quote_symbol") or "COST"
    l1, l2 = res.get("leg1") or {}, res.get("leg2") or {}
    ccat = res.get("ccat")
    lines = [ICON + " Sell %s" % (fmt_num(ccat) + " $CCAT" if ccat is not None else "$CCAT"), ""]
    if res.get("problem"):
        lines += _problem_lines(res, "sell") + [""]
    if ccat is None:
        lines += ["\u26A0\uFE0F The live $CCAT price is unavailable right now, so I can't turn that amount into $CCAT. "
                  "Try a $CCAT amount.", ""]
    lines += ["Official $CCAT: " + mk["ca"], _direct_line(res.get("direct"), "sell")]
    lines += _paused_lines(mk)
    lines += ["", "Step 1 \u00B7 $CCAT \u2192 %s on the official pool (estimate)" % q,
              "\u2022 Pool fee: %s" % _fee_text(l1, mk),
              "\u2022 About: %s %s" % (_out_text(l1, lambda x: fmt_num(x, 6)), q),
              "\u2022 %s: %s%s" % (_impact_label(l1), fmt_pct(l1.get("impact_pct")), impact_note(l1.get("impact_pct"))),
              _pool_depth_line(mk)]
    lines += ["", "Step 2 \u00B7 %s \u2192 SOL (live Jupiter quote)" % q]
    if l2.get("status") == "ok":
        lines += ["\u2022 You get about: %s SOL" % fmt_num(res.get("sol"), 6),
                  "\u2022 Minimum received at 1%% slippage: %s SOL" % fmt_num(_ui(l2.get("min_raw"), 9), 6),
                  "\u2022 Price impact: %s%s" % (fmt_pct(l2.get("impact_pct")), impact_note(l2.get("impact_pct"))),
                  "\u2022 Route: " + route_text(l2.get("hops"))]
    elif l2.get("status") == "no_route":
        lines.append("\u2022 Jupiter found no route from %s to SOL right now." % q)
    elif l2:
        lines.append("\u2022 Jupiter quote unavailable right now.")
    else:
        lines.append("\u2022 Not quoted: the pool estimate is unavailable.")
    lines += ["", "Together: about %s SOL" % fmt_num(res.get("sol"), 6)]
    worst = _worst_sell(res)
    if worst is not None:
        lines.append("Worst case with 1%% slippage: about %s SOL" % fmt_num(worst, 6))
    if res.get("sol") and mk.get("sol_price_usd"):
        lines.append("Worth about %s at the live SOL price." % fmt_usd(res["sol"] * mk["sol_price_usd"]))
    lines += ["", "Before you sign: match the official contract address, check the amount, and never type your seed phrase.",
              "", FOOTER]
    kb = {"inline_keyboard": [[_copy("\U0001F4CB Copy official CA", mk["ca"])],
                              [_btn("\U0001F504 Refresh", "refresh"), _btn("\U0001F501 Another amount", "sell")],
                              [_btn("\U0001F3E0 Start", "home")]]}
    return "\n".join(lines), kb


def other_result_screen(res):
    info = res.get("info") or {}
    sym = info.get("symbol") or short(res["mint"])
    qt = res.get("quote") or {}
    side = res["side"]
    lines = []
    if res.get("copycat"):
        lines += ["\U0001F6D1 COPYCAT WARNING",
                  "This token calls itself %s but it is NOT the official $CCAT." % (info.get("symbol") or "CCAT"),
                  "Official $CCAT: " + official_ca(), ""]
    title = "Buy %s with SOL" % sym if side == "buy" else "Sell %s for SOL" % sym
    lines += [ICON + " " + title, "", "Token: %s (%s)" % (short(res["mint"]), info.get("name") or "name unavailable")]
    if res.get("official"):
        lines.append("\u2705 This is the official $CCAT." + (" It trades against COST, so use Buy official $CCAT for the full two-step path." if side == "buy" else ""))
    if res.get("problem"):
        lines += _problem_lines(res, side)
    if side == "buy":
        lines.append("You pay: %s" % (fmt_num(res.get("in_ui"), 4) + " SOL" if res.get("in_ui") is not None else "unavailable"))
        if res.get("unit") == "token" and res.get("in_ui") is not None:
            lines.append("(about %s %s at the live price)" % (fmt_num(res.get("amount")), sym))
    else:
        lines.append("You sell: %s" % (fmt_num(res.get("in_ui")) + " " + sym if res.get("in_ui") is not None else "unavailable"))
    lines.append("")
    if qt.get("status") == "ok":
        if side == "buy":
            out = _ui(qt["out_raw"], res.get("decimals"))
            mn = _ui(qt.get("min_raw"), res.get("decimals"))
            lines += ["Live Jupiter quote:",
                      "\u2022 You get about: %s %s" % (fmt_num(out), sym),
                      "\u2022 Minimum received at 1%% slippage: %s %s" % (fmt_num(mn), sym)]
        else:
            lines += ["Live Jupiter quote:",
                      "\u2022 You get about: %s SOL" % fmt_num(_ui(qt["out_raw"], 9), 6),
                      "\u2022 Minimum received at 1%% slippage: %s SOL" % fmt_num(_ui(qt.get("min_raw"), 9), 6)]
        lines += ["\u2022 Price impact: %s%s" % (fmt_pct(qt.get("impact_pct")), impact_note(qt.get("impact_pct"))),
                  "\u2022 Route: " + route_text(qt.get("hops"))]
        if qt.get("usd") is not None:
            lines.append("\u2022 Trade value: about %s" % fmt_usd(qt["usd"]))
    elif qt.get("status") == "no_route":
        lines.append("\u26A0\uFE0F Jupiter has no route for this swap right now. That can mean the token is not tradable "
                     "on the main routers, or has very little liquidity.")
        if res.get("pools"):
            lines.append("Pools found on GeckoTerminal:")
            for p in res["pools"]:
                lines.append("\u2022 %s (%s), liquidity %s" % (p["name"] or "pool", p["dex"] or "?", fmt_usd(p["liquidity_usd"])))
    else:
        lines.append("\u26A0\uFE0F The Jupiter quote is unavailable right now. Please try again in a minute.")
    flags = []
    if info.get("mint_auth_off") is False:
        flags.append("\u26A0\uFE0F Mint authority is still on: more tokens can be created.")
    if info.get("freeze_auth_off") is False:
        flags.append("\u26A0\uFE0F Freeze authority is still on: your tokens could be frozen.")
    if info.get("top_holders_pct") is not None and info["top_holders_pct"] >= 50:
        flags.append("\u26A0\uFE0F Top holders own about %.0f%%." % info["top_holders_pct"])
    if flags:
        lines += [""] + flags
    lines += ["", "A route quote is not a safety check. Run /safescan on the contract address before buying, "
              "and never type your seed phrase.", "", FOOTER]
    kb = {"inline_keyboard": [[_btn("\U0001F504 Refresh", "refresh"),
                               _btn("\U0001F501 Switch buy/sell", "osell" if side == "buy" else "obuy")],
                              [_btn("\U0001F50E Another token", "other"), _btn("\U0001F3E0 Start", "home")]]}
    return "\n".join(lines), kb


# ---------------- per-user state ----------------
def _sweep():
    now = CLOCK()
    with _LOCK:
        for k in [k for k, v in _STATE.items() if now - v["t"] > STATE_TTL]:
            _STATE.pop(k, None)


def state(uid):
    _sweep()
    with _LOCK:
        s = _STATE.get(int(uid))
        return dict(s) if s else {"screen": "home", "side": None, "mint": None, "last": None}


def set_state(uid, **kw):
    with _LOCK:
        s = _STATE.setdefault(int(uid), {"screen": "home", "side": None, "mint": None, "last": None})
        s.update(kw)
        s["t"] = CLOCK()
        if len(_STATE) > 5000:
            for k in sorted(_STATE, key=lambda k: _STATE[k]["t"])[:2500]:
                _STATE.pop(k, None)


def _wait(uid):
    try:
        import dm_waiting
        dm_waiting.set_waiting(uid, KEY, 600)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("route check wait failed: %s\n" % type(e).__name__)


# ---------------- handlers ----------------
def _cooldown(B, msg, uid):
    try:
        cd = float(cfg().get("user_cooldown_seconds", 10))
    except (TypeError, ValueError):
        cd = 10.0
    try:
        if B.is_privileged(msg):
            return False
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("route check privilege check failed: %s\n" % type(e).__name__)
    return COOL.hit("u:%s" % uid, cd)


def _send(B, chat_id, text, kb, why):
    B.send(text, why, chat_id=chat_id, reply_markup=kb)


def run(B, msg, rest, private):
    """/routecheck [buy|sell] [amount] | [token address] [amount], /swaproute, /start routecheck, or a pasted reply."""
    frm = msg.get("from") or {}
    if not allowed(B, frm):
        return False
    rest = (rest or "").strip()
    if rest and _pasted_secret(rest):
        return run_secret_refusal(B, msg, private)
    if not private:
        markup = {"inline_keyboard": [[{"text": ICON + " Open Safe Swap Route Checker", "url": deep_link()}]]}
        GB.send(B, msg, ICON + " Tap below to open the Safe Swap Route Checker in a private chat with me.",
                False, "command:/routecheck:group", markup=markup)
        return True
    uid = frm.get("id")
    if not uid:
        return False
    chat_id = (msg.get("chat") or {}).get("id") or uid
    if not rest:
        set_state(uid, screen="home", side=None, mint=None)
        _send(B, chat_id, *home_screen(), why="private:/routecheck")
        _wait(uid)
        return True
    return _handle_input(B, msg, uid, chat_id, rest)


def _bad(B, uid, chat_id, hint, kb):
    _send(B, chat_id, ICON + " " + hint + "\n\nOr tap a button below. /cancel to stop.", kb, "private:/routecheck:bad")
    _wait(uid)
    return True


def _handle_input(B, msg, uid, chat_id, rest):
    st = state(uid)
    side_word, body = split_side(rest)
    addr, amt = None, None
    parts = body.split()
    if len(parts) == 3 and parse_amount(" ".join(parts[1:])) is not None and (parse_address(parts[0]) or split_side(parts[0])[0]):
        parts = [parts[0], " ".join(parts[1:])]   # "<address> 0.5 SOL"
    elif len(parts) == 3 and parse_amount(" ".join(parts[:2])) is not None and parse_address(parts[2]):
        parts = [" ".join(parts[:2]), parts[2]]   # "0.5 SOL <address>"
    if len(parts) == 2 and parse_amount(body) is not None:
        parts = [body]   # "0.5 SOL", "500,000 CCAT": one amount with its unit
    if len(parts) == 2:
        if parse_address(parts[0]):
            addr, amt = parse_address(parts[0]), parse_amount(parts[1])
        elif parse_address(parts[1]):
            addr, amt = parse_address(parts[1]), parse_amount(parts[0])
    elif len(parts) == 1:
        addr = parse_address(parts[0])
        if not addr:
            amt = parse_amount(parts[0])
    if addr:
        if addr == official_ca():
            side = side_word or "buy"
            if amt:
                return _start_job(B, msg, uid, chat_id, ("ccat", side, amt))
            set_state(uid, screen=side, side=side, mint=None)
            _send(B, chat_id, *amount_screen(side), why="private:/routecheck:amount")
            _wait(uid)
            return True
        return _start_job(B, msg, uid, chat_id, ("mint", addr, side_word, amt))
    if amt is not None:
        screen = st.get("screen")
        if side_word in ("buy", "sell"):
            return _start_job(B, msg, uid, chat_id, ("ccat", side_word, amt))
        if screen == "other_amount" and st.get("mint"):
            return _start_job(B, msg, uid, chat_id, ("other", st["mint"], st.get("side") or "buy", amt))
        if screen == "sell":
            return _start_job(B, msg, uid, chat_id, ("ccat", "sell", amt))
        return _start_job(B, msg, uid, chat_id, ("ccat", "buy", amt))
    screen = st.get("screen")
    if screen in ("other", "other_side"):
        hint = "Please paste ONE token contract address (or a Solscan / DexScreener link)."
        kb = other_mint_screen()[1]
    elif screen == "sell":
        hint = "Please type a $CCAT amount, like 500,000 CCAT or $25."
        kb = amount_screen("sell")[1]
    else:
        hint = "Please type an amount like 0.5 SOL or $25, or paste a token contract address."
        kb = home_screen()[1]
    return _bad(B, uid, chat_id, hint, kb)


def _start_job(B, msg, uid, chat_id, job):
    if _cooldown(B, msg, uid):
        _send(B, chat_id, "One moment, please. Try again in a few seconds.", None, "private:/routecheck:cooldown")
        _wait(uid)
        return True
    if not JOBS.try_start(_work, (B, uid, chat_id, job, False), sync=SYNC):
        _send(B, chat_id, ICON + " The checker is busy right now. Please try again in a minute.", None,
              "private:/routecheck:busy")
        _wait(uid)
    return True


def _ccat_usd(res):
    mk = res.get("mk") or {}
    if res.get("side") == "buy":
        return res["sol"] * mk["sol_price_usd"] if res.get("sol") is not None and mk.get("sol_price_usd") else None
    return res["ccat"] * mk["price_usd"] if res.get("ccat") is not None and mk.get("price_usd") else None


def _other_usd(res):
    if res.get("side") == "buy":
        return res["in_ui"] * res["sol_price_usd"] if res.get("in_ui") is not None and res.get("sol_price_usd") else None
    return res["in_ui"] * res["token_price_usd"] if res.get("in_ui") is not None and res.get("token_price_usd") else None


def _work(B, uid, chat_id, job, refresh):
    kind = job[0]
    try:
        if kind == "ccat":
            _side, (v, unit) = job[1], job[2]
            unit = unit or ("token" if _side == "sell" else "sol")
            if _side == "sell":
                res = check_sell_ccat(v, unit, refresh=refresh)
                text, kb = sell_result_screen(res)
                set_state(uid, screen="sell_result", side="sell", last=job, last_usd=_ccat_usd(res))
            else:
                res = check_buy_ccat(v, unit, refresh=refresh)
                text, kb = buy_result_screen(res)
                set_state(uid, screen="buy_result", side="buy", last=job, last_usd=_ccat_usd(res))
        elif kind == "mint":
            addr, side_word, amt = job[1], job[2], job[3]
            try:
                k, _dec = address_kind(addr)
            except Exception:  # noqa: BLE001
                _send(B, chat_id, "\u26A0\uFE0F I couldn't read Solana right now. Please try again in a few minutes.",
                      home_screen()[1], "private:/routecheck:rpc_error")
                _wait(uid)
                return
            if k != "mint":
                set_state(uid, screen="other")
                _send(B, chat_id, ICON + " That address is not a token contract address (it may be a wallet). "
                      "Please paste the token's contract address.", other_mint_screen()[1], "private:/routecheck:not_mint")
                _wait(uid)
                return
            info = token_info(addr)
            if amt is None and side_word is None:
                set_state(uid, screen="other_side", mint=addr, side=None)
                _send(B, chat_id, *other_side_screen(addr, info), why="private:/routecheck:token")
                _wait(uid)
                return
            side = side_word or "buy"
            if amt is None:
                set_state(uid, screen="other_amount", mint=addr, side=side)
                _send(B, chat_id, *other_amount_screen(addr, side, info), why="private:/routecheck:amount")
                _wait(uid)
                return
            job = ("other", addr, side, amt)
            kind = "other"
        if kind == "other":
            addr, side, (v, unit) = job[1], job[2], job[3]
            unit = unit or ("sol" if side == "buy" else "token")
            res = check_other(addr, side, v, unit, refresh=refresh)
            text, kb = other_result_screen(res)
            set_state(uid, screen="other_result", mint=addr, side=side, last=job, last_usd=_other_usd(res))
    except Exception as e:  # noqa: BLE001
        B.log("route_check_error", error=type(e).__name__)
        _send(B, chat_id, "\u26A0\uFE0F Something went wrong checking that route. Please try again in a minute.",
              home_screen()[1], "private:/routecheck:error")
        _wait(uid)
        return
    _send(B, chat_id, text, kb, "private:/routecheck:result")
    B.log("route_check_done", kind=kind)
    _wait(uid)


def _answer_cb(B, cb, text=None):
    try:
        p = {"callback_query_id": cb.get("id")}
        if text:
            p["text"] = text
        B.act("answerCallbackQuery", "route_check_tap", **p)
    except Exception:  # noqa: BLE001
        sys.stderr.write("route check: could not answer tap\n")


def _show(B, cb, text, markup):
    msg = cb.get("message") or {}
    chat_id = (msg.get("chat") or {}).get("id")
    mid = msg.get("message_id")
    if chat_id and mid:
        try:
            res = B.act("editMessageText", "route_check_screen", chat_id=chat_id, message_id=mid, text=text,
                        reply_markup=markup)
            if res and res.get("ok"):
                return
            if "not modified" in str((res or {}).get("description") or "").lower():
                return
        except Exception as e:  # noqa: BLE001
            sys.stderr.write("route check edit failed: %s\n" % type(e).__name__)
    B.send(text, "private:routecheck:screen", chat_id=chat_id, reply_markup=markup)


def _cb_cooldown(B, cb, uid, chat_id):
    """Per-user cooldown for taps that start a quote (presets, Refresh, switch buy/sell). True = blocked."""
    if _cooldown(B, {"from": cb.get("from") or {}}, uid):
        B.send("One moment, please. Try again in a few seconds.", "private:/routecheck:cooldown", chat_id=chat_id)
        return True
    return False


def _too_fast(uid):
    now = CLOCK()
    last = _TAP.get(uid, 0)
    _TAP[uid] = now
    if len(_TAP) > 5000:
        _TAP.clear()
    return now - last < 0.6


def on_callback(B, cb):
    data = str(cb.get("data") or "")
    m = _CB_RE.match(data)
    if not m:
        if data.startswith(CALLBACK_PREFIX):
            _answer_cb(B, cb)
            return True
        return False
    frm = cb.get("from") or {}
    uid = frm.get("id")
    if not uid:
        return False
    if not allowed(B, frm):
        _answer_cb(B, cb, "The Safe Swap Route Checker is switched off right now.")
        return True
    msg = cb.get("message") or {}
    if (msg.get("chat") or {}).get("type") != "private":
        try:
            B.act("answerCallbackQuery", "route_check_open_private", callback_query_id=cb.get("id"), url=deep_link())
        except Exception:  # noqa: BLE001
            sys.stderr.write("route check: could not answer tap\n")
        return True
    if _too_fast(uid):
        _answer_cb(B, cb)
        return True
    _answer_cb(B, cb)
    chat_id = (msg.get("chat") or {}).get("id") or uid
    action = m.group(1)
    st = state(uid)
    if action in ("home", "again"):
        set_state(uid, screen="home", side=None, mint=None)
        _show(B, cb, *home_screen())
    elif action == "how":
        _show(B, cb, *how_screen())
    elif action in ("buy", "sell"):
        set_state(uid, screen=action, side=action, mint=None)
        _show(B, cb, *amount_screen(action))
        _wait(uid)
    elif action == "other":
        set_state(uid, screen="other", mint=None, side=None)
        _show(B, cb, *other_mint_screen())
        _wait(uid)
    elif action == "custom":
        side = st.get("side") or "buy"
        if st.get("screen") == "other_amount" and st.get("mint"):
            text = ICON + " Type an amount, like 0.3 SOL or $25.\n\n" + FOOTER
            kb = {"inline_keyboard": [[_btn("\u2B05\uFE0F Back", "other")]]}
        else:
            text = ICON + (" Type a $CCAT amount, like 500,000 CCAT or $25." if side == "sell"
                           else " Type a SOL amount, like 0.3 SOL or $25.") + "\n\n" + FOOTER
            kb = {"inline_keyboard": [[_btn("\u2B05\uFE0F Back", side)]]}
            set_state(uid, screen=side)
        _show(B, cb, text, kb)
        _wait(uid)
    elif action in PRESET_VALUES:
        amt = PRESET_VALUES[action]
        if st.get("screen") == "other_amount" and st.get("mint"):
            job = ("other", st["mint"], "buy", amt)
        elif action.startswith("c") or st.get("side") == "sell":
            job = ("ccat", "sell", amt if action.startswith("c") else (amt[0], "token"))
        else:
            job = ("ccat", "buy", amt)
        if _cb_cooldown(B, cb, uid, chat_id):
            return True
        set_state(uid, last=job)
        if not JOBS.try_start(_work, (B, uid, chat_id, job, False), sync=SYNC):
            B.send(ICON + " The checker is busy right now. Please try again in a minute.", "private:/routecheck:busy",
                   chat_id=chat_id)
    elif action in ("obuy", "osell"):
        mint = st.get("mint")
        if not mint:
            set_state(uid, screen="other")
            _show(B, cb, *other_mint_screen())
        else:
            side = "buy" if action == "obuy" else "sell"
            last = st.get("last")
            if st.get("screen") == "other_result" and last and last[0] == "other" and last[1] == mint:
                if side == last[2]:
                    job = ("other", mint, side, last[3])
                elif st.get("last_usd"):
                    # Carry the USD value of the last trade, so a token count never becomes that many SOL (or back).
                    job = ("other", mint, side, (float(st["last_usd"]), "usd"))
                else:
                    set_state(uid, screen="other_amount", side=side, mint=mint)
                    _show(B, cb, *other_amount_screen(mint, side, token_info_cached_only(mint)))
                    _wait(uid)
                    return True
                if _cb_cooldown(B, cb, uid, chat_id):
                    return True
                set_state(uid, side=side)
                if not JOBS.try_start(_work, (B, uid, chat_id, job, False), sync=SYNC):
                    B.send(ICON + " The checker is busy right now. Please try again in a minute.",
                           "private:/routecheck:busy", chat_id=chat_id)
            else:
                set_state(uid, screen="other_amount", side=side, mint=mint)
                _show(B, cb, *other_amount_screen(mint, side, token_info_cached_only(mint)))
        _wait(uid)
    elif action == "refresh":
        last = st.get("last")
        if last:
            if _cb_cooldown(B, cb, uid, chat_id):
                return True
            if not JOBS.try_start(_work, (B, uid, chat_id, last, True), sync=SYNC):
                B.send(ICON + " The checker is busy right now. Please try again in a minute.",
                       "private:/routecheck:busy", chat_id=chat_id)
        else:
            _show(B, cb, *home_screen())
    return True


def token_info_cached_only(mint):
    with _LOCK:
        hit = _CACHE.get("tok:" + mint)
    return hit[1] if hit else {}
