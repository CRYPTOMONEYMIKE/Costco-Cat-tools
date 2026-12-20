"""/evm <0xAddress> - EVM token safety scan from free public APIs (GoPlus Security + DexScreener).

Read-only, standard library only, no API keys.
"""
import math
import re
import threading
import time
from dataclasses import dataclass, field

from .net import DEFAULT_TIMEOUT, FetchError, get_json

GOPLUS_URL = "https://api.gopluslabs.io/api/v1/token_security/{chain_id}?contract_addresses={addr}"
DEXSCREENER_URL = "https://api.dexscreener.com/latest/dex/tokens/{addr}"

EVM_ADDRESS_RE = re.compile(r"^0x[a-fA-F0-9]{40}$")
SOLANA_LIKE_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")

# chain_id -> info. dex = DexScreener chainId slug.
CHAINS = {
    "1": {"name": "Ethereum", "short": "ETH", "dex": "ethereum", "explorer": "etherscan.io"},
    "8453": {"name": "Base", "short": "Base", "dex": "base", "explorer": "basescan.org"},
    "56": {"name": "BNB Smart Chain", "short": "BSC", "dex": "bsc", "explorer": "bscscan.com"},
    "42161": {"name": "Arbitrum", "short": "Arbitrum", "dex": "arbitrum", "explorer": "arbiscan.io"},
}
DEX_TO_CHAIN_ID = {v["dex"]: k for k, v in CHAINS.items()}
CHAIN_HINTS = {
    "eth": "1", "ethereum": "1", "mainnet": "1", "1": "1",
    "base": "8453", "8453": "8453",
    "bsc": "56", "bnb": "56", "binance": "56", "56": "56",
    "arb": "42161", "arbitrum": "42161", "42161": "42161",
}
# Auto-detect probe order when DexScreener can't tell us the chain.
AUTO_PROBE_ORDER = ["1", "8453", "56", "42161"]

BURN_ADDRESSES = {
    "0x0000000000000000000000000000000000000000",
    "0x000000000000000000000000000000000000dead",
    "0x0000000000000000000000000000000000000001",
}

TAX_RED_PCT = 25.0        # buy or sell tax >= 25% -> red
TAX_YELLOW_PCT = 5.0      # tax >= 5% (and < 25%) -> yellow
LP_LOCKED_YELLOW_PCT = 50.0   # less than 50% of LP locked or burned -> yellow
TOP_HOLDER_YELLOW_PCT = 20.0  # one wallet holding >= 20% -> yellow
LOW_LIQUIDITY_USD = 1000.0     # DEX liquidity under $1,000 -> yellow

DEFAULT_CACHE_TTL = 600.0  # seconds

# GoPlus fields that every complete token report should carry (missing -> partial -> yellow).
CORE_FIELDS = ("is_open_source", "is_proxy", "is_honeypot")


@dataclass
class EvmScanResult:
    ok: bool = False
    address: str = ""
    chain_id: str = None
    chain_name: str = None
    chain_source: str = None          # "hint", "dexscreener", "goplus_probe", None
    status: str = "yellow"            # green / yellow / red
    verdict: str = ""                 # short badge text
    partial: bool = True              # True = some data missing/degraded -> never cached, never green
    cached: bool = False
    error: str = None
    error_kind: str = None            # invalid_address, unknown_chain, not_found, rate_limited, timeout, ...
    token_name: str = None
    token_symbol: str = None
    security: dict = field(default_factory=dict)   # parsed GoPlus fields
    market: dict = field(default_factory=dict)     # parsed DexScreener fields
    red_flags: list = field(default_factory=list)
    info: list = field(default_factory=list)       # neutral notes that don't change the verdict
    yellow_flags: list = field(default_factory=list)
    notes: list = field(default_factory=list)      # partial/degraded reasons
    sources: dict = field(default_factory=dict)    # {"goplus": "ok"/"error kind", "dexscreener": ...}
    checked_at: float = 0.0

    def to_dict(self):
        from dataclasses import asdict
        return asdict(self)


# ------------------------------------------------------------------ TTL cache
class TTLCache:
    """Small thread-safe in-memory TTL cache. Callers decide what may be stored."""

    def __init__(self, ttl=DEFAULT_CACHE_TTL, clock=time.time):
        self.ttl = float(ttl)
        self.clock = clock
        self._data = {}
        self._lock = threading.Lock()

    def get(self, key):
        with self._lock:
            item = self._data.get(key)
            if not item:
                return None
            expires, value = item
            if self.clock() >= expires:
                self._data.pop(key, None)
                return None
            return value

    def set(self, key, value):
        with self._lock:
            self._data[key] = (self.clock() + self.ttl, value)

    def clear(self):
        with self._lock:
            self._data.clear()

    def __len__(self):
        with self._lock:
            return len(self._data)


_CACHE = TTLCache()


def clear_cache():
    _CACHE.clear()


# ------------------------------------------------------------------ secret-like input (Phase 10A review fix)
MAX_INPUT_CHARS = 400
SECRET_WARNING = ("Stop! That looks like a private key or seed phrase. NEVER paste a private key or seed phrase "
                  "anywhere, not even to this bot. If you already shared it, move your funds to a new wallet right "
                  "away. /evm only needs a PUBLIC 0x token address.")
_HEX_SECRET_RE = re.compile(r"(?<![0-9A-Za-z])(?:0x)?(?:[a-fA-F0-9]{64}|[a-fA-F0-9]{128})(?![0-9A-Za-z])")
_B58_SECRET_RE = re.compile(r"(?<![1-9A-HJ-NP-Za-km-z])[1-9A-HJ-NP-Za-km-z]{80,100}(?![1-9A-HJ-NP-Za-km-z])")
_JSON_BYTES_RE = re.compile(r"\[\s*\d{1,3}(?:\s*,\s*\d{1,3}){31,}")
_KEY_WORDS_RE = re.compile(r"(?i)\b(private[ _-]?key|secret[ _-]?key|seed(?:[ _-]?phrase)?|mnemonic|recovery[ _-]?phrase)\b")
_XPRV_RE = re.compile(r"\b(?:xprv|yprv|zprv|tprv)[1-9A-HJ-NP-Za-km-z]{50,120}\b")


def _seed_words(text, minimum):
    words = [w for w in re.split(r"[\s,;]+", str(text or "")) if w]
    if words and words[0].startswith("/"):
        words = words[1:]
    alpha = [w for w in words if re.fullmatch(r"[A-Za-z]{2,10}", w)]
    return len(alpha) >= minimum and len(alpha) >= 0.8 * len(words)


def looks_like_secret(text):
    """True if the /evm input looks like a private key, seed phrase or key file. Never echo such input."""
    s = str(text or "")
    if not s.strip():
        return False
    if _HEX_SECRET_RE.search(s) or _JSON_BYTES_RE.search(s) or _B58_SECRET_RE.search(s) or _XPRV_RE.search(s):
        return True
    if _seed_words(s, 12):
        return True
    if _KEY_WORDS_RE.search(s):
        rest = _KEY_WORDS_RE.sub(" ", s)
        if _seed_words(rest, 6) or re.search(r"[0-9a-fA-F]{32,}|[1-9A-HJ-NP-Za-km-z]{40,}", rest):
            return True
        # "my seed phrase" style mention with no address at all: still refuse politely
        if not re.search(r"0x[a-fA-F0-9]{40}(?![a-fA-F0-9])", s):
            return True
    # 6+ seed-style words with no valid 0x address (partial seed paste)
    if _seed_words(s, 6) and not re.search(r"0x[a-fA-F0-9]{40}(?![a-fA-F0-9])", s):
        return True
    return False


def _secret_result():
    return _invalid("", SECRET_WARNING, "secret_like_input")


# ------------------------------------------------------------------ validation
def is_valid_evm_address(addr):
    return isinstance(addr, str) and bool(EVM_ADDRESS_RE.match(addr.strip()))


def normalize_chain_hint(hint):
    """Return chain_id for a hint like 'base', 'BSC', 'eth', '42161', or None if unknown."""
    if hint is None:
        return None
    return CHAIN_HINTS.get(str(hint).strip().lower())


def _safe_hint(hint):
    """Unknown chain hints are echoed only if they look like a plain chain name (letters/digits, short)."""
    h = str(hint or "").strip()
    if re.fullmatch(r"[A-Za-z0-9 _-]{1,16}", h):
        return h
    return "(hidden)"


def _strip_link(token):
    """Accept explorer / DexScreener links and pull out the 0x address."""
    t = str(token or "").strip().strip("<>()[]{}.,;")
    m = re.search(r"(0x[a-fA-F0-9]{40})(?![a-fA-F0-9])", t)
    if m and ("/" in t or t.lower().startswith("0x")):
        return m.group(1)
    return t


def _chain_from_link(token):
    low = str(token or "").lower()
    m = re.search(r"dexscreener\.com/([a-z0-9]+)/", low)
    if m and m.group(1) in DEX_TO_CHAIN_ID:
        return DEX_TO_CHAIN_ID[m.group(1)]
    for host, cid in (("basescan.org", "8453"), ("bscscan.com", "56"), ("arbiscan.io", "42161"), ("etherscan.io", "1")):
        if host in low:
            return cid
    return None


# ------------------------------------------------------------------ parsing helpers
def _to_float(x):
    if x is None or isinstance(x, bool):
        return None
    if isinstance(x, str) and not x.strip():
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _flag(x):
    """GoPlus booleans come as '1'/'0' strings (sometimes ints). None = unknown/missing."""
    if x is None:
        return None
    if isinstance(x, bool):
        return x
    s = str(x).strip()
    if s == "1":
        return True
    if s == "0":
        return False
    return None


def tax_to_pct(x):
    """GoPlus tax is a decimal fraction string: '0.05' means 5%. Returns percent or None."""
    v = _to_float(x)
    if v is None or v < 0:
        return None
    return round(v * 100.0, 4)


def _pct_fraction(x):
    """GoPlus holder/LP 'percent' is a fraction string: '0.25' means 25%."""
    v = _to_float(x)
    if v is None or v < 0:
        return None
    return v * 100.0


def is_burn_address(addr):
    return str(addr or "").strip().lower() in BURN_ADDRESSES


def short(addr, n=6):
    a = str(addr or "")
    return a if len(a) <= 2 * n + 2 else a[: n + 2] + "…" + a[-n:]


def parse_goplus(entry):
    """Turn one GoPlus token result dict into normalized security fields."""
    g = entry if isinstance(entry, dict) else {}
    sec = {
        "token_name": _label(g.get("token_name"), 80),
        "token_symbol": _label(g.get("token_symbol")),
        "is_honeypot": _flag(g.get("is_honeypot")),
        "cannot_buy": _flag(g.get("cannot_buy")),
        "cannot_sell_all": _flag(g.get("cannot_sell_all")),
        "trading_cooldown": _flag(g.get("trading_cooldown")),
        "transfer_pausable": _flag(g.get("transfer_pausable")),
        "is_blacklisted": _flag(g.get("is_blacklisted")),
        "slippage_modifiable": _flag(g.get("slippage_modifiable")),
        "buy_tax_pct": tax_to_pct(g.get("buy_tax")),
        "sell_tax_pct": tax_to_pct(g.get("sell_tax")),
        "transfer_tax_pct": tax_to_pct(g.get("transfer_tax")),
        "is_mintable": _flag(g.get("is_mintable")),
        "is_proxy": _flag(g.get("is_proxy")),
        "hidden_owner": _flag(g.get("hidden_owner")),
        "can_take_back_ownership": _flag(g.get("can_take_back_ownership")),
        "owner_change_balance": _flag(g.get("owner_change_balance")),
        "selfdestruct": _flag(g.get("selfdestruct")),
        "is_open_source": _flag(g.get("is_open_source")),
        "honeypot_with_same_creator": _flag(g.get("honeypot_with_same_creator")),
        "trust_list": _flag(g.get("trust_list")),
        "owner_address": (g.get("owner_address").strip()[:66] if isinstance(g.get("owner_address"), str) and g.get("owner_address").strip() else None),
        "creator_address": (g.get("creator_address").strip()[:66] if isinstance(g.get("creator_address"), str) and g.get("creator_address").strip() else None),
        "holder_count": None,
        "top_holder_pct": None,
        "top_holder_address": None,
        "top_holder_is_contract": None,
        "lp_holder_count": None,
        "lp_locked_pct": None,
        "lp_burned_pct": None,
        "lp_locked_or_burned_pct": None,
    }
    hc = _to_float(g.get("holder_count"))
    sec["holder_count"] = int(hc) if hc is not None else None
    lhc = _to_float(g.get("lp_holder_count"))
    sec["lp_holder_count"] = int(lhc) if lhc is not None else None
    sec["owner_renounced"] = is_burn_address(sec["owner_address"]) if sec["owner_address"] else None

    holders = g.get("holders")
    if isinstance(holders, list) and holders:
        best = None
        for h in holders:
            if not isinstance(h, dict):
                continue
            if is_burn_address(h.get("address")):
                continue  # burned supply isn't a whale
            p = _pct_fraction(h.get("percent"))
            if p is None:
                continue
            if best is None or p > best[0]:
                best = (p, h)
        if best is not None:
            sec["top_holder_pct"] = round(best[0], 4)
            sec["top_holder_address"] = _label(best[1].get("address"), 66)
            sec["top_holder_is_contract"] = _flag(best[1].get("is_contract"))
            tag = str(best[1].get("tag") or "").strip()
            sec["top_holder_tag"] = tag or None

    lp = g.get("lp_holders")
    if isinstance(lp, list) and lp:
        locked = burned = 0.0
        seen = False
        for h in lp:
            if not isinstance(h, dict):
                continue
            p = _pct_fraction(h.get("percent"))
            if p is None:
                continue
            seen = True
            if is_burn_address(h.get("address")):
                burned += p
            elif _flag(h.get("is_locked")) is True:
                locked += p
        if seen:
            sec["lp_burned_pct"] = round(min(burned, 100.0), 4)
            sec["lp_locked_pct"] = round(min(locked, 100.0), 4)
            sec["lp_locked_or_burned_pct"] = round(min(locked + burned, 100.0), 4)
    return sec


def _dict(x):
    return x if isinstance(x, dict) else {}


def _label(x, n=40):
    """Token names / symbols are attacker-controlled: keep short strings only."""
    if x is None or isinstance(x, (dict, list, bool)):
        return None
    s = str(x).strip()
    return s[:n] if s else None


def parse_dexscreener(body, address, chain_id=None):
    """Pick the deepest-liquidity pair for this token (as base token) on supported chains.

    Returns (market dict, per-chain liquidity dict {chain_id: usd})."""
    pairs = body.get("pairs") if isinstance(body, dict) else None
    if not isinstance(pairs, list):
        pairs = []
    addr_low = address.lower()
    per_chain = {}
    candidates = []
    for p in pairs:
        if not isinstance(p, dict):
            continue
        cid = DEX_TO_CHAIN_ID.get(str(p.get("chainId") or "").lower())
        if cid is None:
            continue
        base = (_dict(p.get("baseToken")).get("address") or "")
        base = base.lower() if isinstance(base, str) else ""
        liq = _to_float(_dict(p.get("liquidity")).get("usd")) or 0.0
        if base == addr_low:
            per_chain[cid] = per_chain.get(cid, 0.0) + liq
        if chain_id is not None and cid != chain_id:
            continue
        candidates.append((base == addr_low, liq, p, cid))
    if not candidates:
        return {}, per_chain
    candidates.sort(key=lambda c: (c[0], c[1]), reverse=True)
    _, liq, p, cid = candidates[0]
    bt, qt = _dict(p.get("baseToken")), _dict(p.get("quoteToken"))
    bt_addr = bt.get("address") if isinstance(bt.get("address"), str) else ""
    tok = bt if bt_addr.lower() == addr_low else qt
    other = qt if tok is bt else bt
    created = _to_float(p.get("pairCreatedAt"))
    age_days = None
    if created and created > 0:
        age_days = max(0.0, (time.time() * 1000.0 - created) / 86400000.0)
    market = {
        "chain_id": cid,
        "chain": CHAINS[cid]["name"],
        "dex": _label(p.get("dexId")),
        "pair_address": p.get("pairAddress") if isinstance(p.get("pairAddress"), str) else None,
        "quote_symbol": _label(other.get("symbol")),
        "token_name": _label(tok.get("name"), 80),
        "token_symbol": _label(tok.get("symbol")),
        "price_usd": _to_float(p.get("priceUsd")),
        "liquidity_usd": _to_float(_dict(p.get("liquidity")).get("usd")),
        "volume_24h_usd": _to_float(_dict(p.get("volume")).get("h24")),
        "price_change_24h_pct": _to_float(_dict(p.get("priceChange")).get("h24")),
        "pair_created_at_ms": int(created) if created else None,
        "pair_age_days": round(age_days, 2) if age_days is not None else None,
        "fdv_usd": _to_float(p.get("fdv")),
        "pairs_found": len(candidates),
    }
    return market, per_chain


# ------------------------------------------------------------------ fetching
def fetch_goplus(chain_id, address, timeout=DEFAULT_TIMEOUT, getter=None):
    """Returns (entry dict or None, error_kind or None, message or None)."""
    getter = getter or get_json
    url = GOPLUS_URL.format(chain_id=chain_id, addr=address.lower())
    try:
        body = getter(url, timeout=timeout)
    except FetchError as e:
        return None, e.kind, e.message
    except Exception as e:  # defensive: never let a fetch crash the bot
        return None, "network", "Couldn't reach GoPlus (%s)." % type(e).__name__
    if not isinstance(body, dict):
        return None, "bad_json", "GoPlus sent back an unexpected response."
    code = body.get("code")
    if str(code).strip() == "4029":
        return None, "rate_limited", "GoPlus is rate-limiting requests right now."
    if code not in (1, "1"):
        return None, "api_error", "GoPlus returned code %s (%s)." % (code, body.get("message") or "no message")
    result = body.get("result")
    if not isinstance(result, dict) or not result:
        return None, "not_found", "GoPlus has no security data for this address on this chain."
    for k, v in result.items():
        if str(k).lower() == address.lower() and isinstance(v, dict):
            return v, None, None
    return None, "not_found", "GoPlus has no security data for this address on this chain."


def fetch_dexscreener(address, timeout=DEFAULT_TIMEOUT, getter=None):
    getter = getter or get_json
    try:
        body = getter(DEXSCREENER_URL.format(addr=address.lower()), timeout=timeout)
    except FetchError as e:
        return None, e.kind, e.message
    except Exception as e:
        return None, "network", "Couldn't reach DexScreener (%s)." % type(e).__name__
    if not isinstance(body, dict):
        return None, "bad_json", "DexScreener sent back an unexpected response."
    return body, None, None


# ------------------------------------------------------------------ verdict
def evaluate(sec, market, notes):
    """Return (status, red_flags, yellow_flags). Partial data is never green."""
    red, yellow = [], []
    f = sec.get

    if f("is_honeypot") is True:
        red.append("Honeypot: GoPlus says buyers can't sell this token.")
    if f("cannot_sell_all") is True:
        red.append("Can't sell all: holders can't sell their whole balance.")
    if f("cannot_buy") is True:
        red.append("Can't buy: buying is blocked.")
    if f("selfdestruct") is True:
        red.append("Self-destruct: the contract can destroy itself.")
    if f("owner_change_balance") is True:
        red.append("Owner can change balances: the owner can edit anyone's token balance.")
    if f("hidden_owner") is True:
        others = any(f(k) is True for k in ("is_mintable", "transfer_pausable", "is_blacklisted",
                                             "slippage_modifiable", "can_take_back_ownership", "is_proxy"))
        if others:
            red.append("Hidden owner plus other owner powers: control is hidden and can still be used.")
        else:
            yellow.append("Hidden owner: the contract has a hidden controller.")
    for key, label in (("buy_tax_pct", "Buy tax"), ("sell_tax_pct", "Sell tax")):
        t = f(key)
        if t is None:
            continue
        if t >= TAX_RED_PCT:
            red.append("%s is %s%% (25%% or more)." % (label, _fmt_pct(t)))
        elif t >= TAX_YELLOW_PCT:
            yellow.append("%s is %s%% (5%% to 25%%)." % (label, _fmt_pct(t)))
    tt = f("transfer_tax_pct")
    if tt is not None and tt >= TAX_YELLOW_PCT:
        (red if tt >= TAX_RED_PCT else yellow).append("Transfer tax is %s%%." % _fmt_pct(tt))

    if f("is_mintable") is True:
        yellow.append("Mintable: more tokens can be created.")
    if f("is_proxy") is True:
        yellow.append("Proxy contract: the code behind it can be upgraded or changed.")
    if f("is_open_source") is False:
        yellow.append("Not open source: the contract code isn't published, so it can't be checked.")
    if f("can_take_back_ownership") is True:
        yellow.append("Ownership can be taken back after it was renounced.")
    if f("transfer_pausable") is True:
        yellow.append("Transfers can be paused by the owner.")
    if f("is_blacklisted") is True:
        yellow.append("Blacklist function: some wallets can be blocked from trading.")
    if f("trading_cooldown") is True:
        yellow.append("Trading cooldown: sells can be delayed between trades.")
    if f("slippage_modifiable") is True:
        yellow.append("Tax/slippage can be changed by the owner.")
    if f("honeypot_with_same_creator") is True:
        yellow.append("The creator made honeypot tokens before.")
    # An active (non-renounced) owner is shown in Technical Details but is not a flag by itself.

    lob = f("lp_locked_or_burned_pct")
    if lob is not None and lob < LP_LOCKED_YELLOW_PCT:
        yellow.append("LP mostly unlocked: only %s%% of liquidity is locked or burned." % _fmt_pct(lob))
    top = f("top_holder_pct")
    if top is not None and top >= TOP_HOLDER_YELLOW_PCT:
        yellow.append("Top holder owns %s%% of supply (20%% or more)." % _fmt_pct(top))
    liq = (market or {}).get("liquidity_usd")
    if liq is not None and liq < LOW_LIQUIDITY_USD:
        yellow.append("Very low DEX liquidity ($%s)." % format(liq, ",.2f"))
    if market is not None and market != {} and liq is None:
        yellow.append("DEX liquidity wasn't reported.")

    if red:
        return "red", red, yellow
    if yellow or notes:
        return "yellow", red, yellow
    return "green", red, yellow


def _fmt_pct(v):
    if v is None:
        return "?"
    s = ("%.2f" % v).rstrip("0").rstrip(".")
    return s or "0"


def _missing_core(entry, sec):
    missing = [k for k in CORE_FIELDS if k not in entry or sec.get(k) is None]
    if sec.get("buy_tax_pct") is None and sec.get("sell_tax_pct") is None:
        missing.append("buy_tax/sell_tax")
    return missing


# ------------------------------------------------------------------ main scan
def _invalid(address, msg, kind="invalid_address"):
    return EvmScanResult(ok=False, address=str(address or ""), status="yellow", verdict="CHECK NOT RUN",
                         partial=True, error=msg, error_kind=kind, checked_at=time.time())


def scan_evm_token(address, chain=None, timeout=DEFAULT_TIMEOUT, use_cache=True, cache=None, getter=None):
    """Scan an EVM token. chain may be a hint ('base', 'bsc', 'eth', 'arb', or a chain id) or None for auto-detect.

    Never raises on API problems. Returns an EvmScanResult.
    """
    cache = cache if cache is not None else _CACHE
    raw = str(address or "").strip()
    chain_txt = "" if chain is None else str(chain).strip()
    if len(raw) > MAX_INPUT_CHARS or len(chain_txt) > MAX_INPUT_CHARS:
        if looks_like_secret(raw[:5000] + " " + chain_txt[:5000]):
            return _secret_result()
        return _invalid("", "That input is too long for /evm. Send just the token's 0x address (42 characters), "
                            "optionally with a chain like base, eth, bsc or arb.", "input_too_long")
    if looks_like_secret(raw) or (chain_txt and looks_like_secret(chain_txt) and normalize_chain_hint(chain_txt) is None):
        return _secret_result()
    link_chain = _chain_from_link(raw)
    addr = _strip_link(raw)
    if not is_valid_evm_address(addr):
        if SOLANA_LIKE_RE.match(raw):
            return _invalid(raw, "That looks like a Solana address. /evm only checks EVM addresses, which start with 0x "
                                "and are 42 characters long. For Solana tokens use /scan <CA>.")
        if len(raw.split()) >= 12:
            return _secret_result()
        # Phase 10A review fix: never keep or echo unvalidated input (it could be a mistyped secret).
        return _invalid("", "That isn't a valid EVM address. An EVM address starts with 0x and has 40 hex "
                                  "characters after it (42 characters total).")
    chain_id = None
    chain_source = None
    if chain is not None and str(chain).strip():
        chain_id = normalize_chain_hint(chain)
        if chain_id is None:
            return _invalid(addr, "Unknown chain '%s'. Use eth, base, bsc or arb." % _safe_hint(chain), "unknown_chain")
        chain_source = "hint"
    elif link_chain:
        chain_id, chain_source = link_chain, "hint"

    key = (addr.lower(), chain_id or "auto")
    if use_cache:
        hit = cache.get(key)
        if hit is not None:
            import copy
            res = copy.deepcopy(hit)
            res.cached = True
            return res

    res = EvmScanResult(address=addr, checked_at=time.time())
    notes = res.notes

    # 1) DexScreener (market context + chain detection)
    dex_body, dex_err, dex_msg = fetch_dexscreener(addr, timeout=timeout, getter=getter)
    per_chain = {}
    if dex_err:
        res.sources["dexscreener"] = dex_err
        notes.append("DexScreener market data unavailable: %s" % dex_msg)
    else:
        res.sources["dexscreener"] = "ok"

    # 2) Decide the chain
    if dex_body is not None:
        _, per_chain = parse_dexscreener(dex_body, addr, None)
    if chain_id is None:
        if per_chain:
            chain_id = max(per_chain.items(), key=lambda kv: kv[1])[0]
            chain_source = "dexscreener"
            if len(per_chain) > 1:
                others = ", ".join("%s ($%s liquidity)" % (CHAINS[c]["short"], format(v, ",.0f"))
                                   for c, v in sorted(per_chain.items(), key=lambda kv: -kv[1]) if c != chain_id)
                res.info.append("This address trades on more than one chain. Showing %s, the deepest pool. Also on: %s. "
                             "Add a chain hint to check another one, e.g. /evm base %s." % (CHAINS[chain_id]["short"], others, addr))
                res.multi_chain = True
        else:
            found = []
            probe_errors = []
            for cid in AUTO_PROBE_ORDER:
                entry, err, msg = fetch_goplus(cid, addr, timeout=timeout, getter=getter)
                if entry is not None:
                    found.append((cid, entry))
                elif err not in (None, "not_found"):
                    probe_errors.append(err)
            if len(found) == 1:
                chain_id, chain_source = found[0][0], "goplus_probe"
                res._probed_entry = found[0][1]
            elif len(found) > 1:
                chain_id, chain_source = found[0][0], "goplus_probe"
                res._probed_entry = found[0][1]
                res.info.append("GoPlus knows this address on more than one chain (%s). Showing %s. Add a chain hint to pick one."
                             % (", ".join(CHAINS[c]["short"] for c, _ in found), CHAINS[chain_id]["short"]))
            else:
                res.error_kind = probe_errors[0] if probe_errors else "not_found"
                res.error = ("Couldn't detect the chain because the security API had errors. Try again with a chain hint, "
                             "e.g. /evm base %s." % addr) if probe_errors else \
                            ("Couldn't find this address on Ethereum, Base, BSC or Arbitrum. Check the address, or add a "
                             "chain hint like /evm base %s." % addr)
                res.verdict = "CHECK INCOMPLETE"
                res.status = "yellow"
                res.partial = True
                return res

    res.chain_id = chain_id
    res.chain_name = CHAINS[chain_id]["name"]
    res.chain_source = chain_source

    if dex_body is not None:
        market, _ = parse_dexscreener(dex_body, addr, chain_id)
        res.market = market
        if not market:
            notes.append("DexScreener has no trading pair for this token on %s." % res.chain_name)

    # 3) GoPlus security
    entry = getattr(res, "_probed_entry", None)
    if entry is None:
        entry, gp_err, gp_msg = fetch_goplus(chain_id, addr, timeout=timeout, getter=getter)
        if gp_err:
            res.sources["goplus"] = gp_err
            notes.append("GoPlus security data unavailable: %s" % gp_msg)
    else:
        res.sources["goplus"] = "ok"
    if hasattr(res, "_probed_entry"):
        del res._probed_entry

    if entry is not None:
        res.sources["goplus"] = "ok"
        res.security = parse_goplus(entry)
        missing = _missing_core(entry, res.security)
        if missing:
            notes.append("GoPlus left out some security fields (%s), so this check is partial." % ", ".join(missing))
        res.token_name = res.security.get("token_name")
        res.token_symbol = res.security.get("token_symbol")
    if not res.token_name:
        res.token_name = res.market.get("token_name")
    if not res.token_symbol:
        res.token_symbol = res.market.get("token_symbol")

    multi = getattr(res, "multi_chain", False)
    status, red, yellow = evaluate(res.security, res.market if res.market else None, notes)
    if entry is None and not red:
        status = "yellow"
    res.status, res.red_flags, res.yellow_flags = status, red, yellow
    res.partial = bool(notes)
    if res.partial and res.status == "green":
        res.status = "yellow"  # belt and braces: never green when partial
    res.ok = entry is not None or bool(res.market)
    if not res.ok and not res.error:
        res.error_kind = res.sources.get("goplus") or "not_found"
        res.error = "Couldn't read safety data for this token right now."
    res.verdict = {"green": "LOWER RISK", "yellow": "CAUTION", "red": "HIGH RISK / DANGER"}[res.status]
    if res.partial and res.status == "yellow":
        res.verdict = "CAUTION / PARTIAL DATA"

    # Cache rules: only complete, non-partial results, and only when the chain choice is unambiguous.
    if use_cache and res.ok and not res.partial and not multi and entry is not None and res.market:
        cache.set(key, res)
        if chain_id:
            cache.set((addr.lower(), chain_id), res)
    return res
