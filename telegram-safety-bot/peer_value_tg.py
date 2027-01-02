#!/usr/bin/env python3
"""/peervalue (alias /fairvalue) Peer Value Check for the Costco Cat ($CCAT) group bot (Dec 30 2026).

"Is this coin cheap or expensive next to coins like it?" Compares a coin with its peer group: the top 100 coins by
market cap in its CoinGecko category (e.g. Solana Meme, Meme, Smart Contract Platform, AI Agents).

  /peervalue bonk              BONK vs its most specific category (Solana Meme)
  /peervalue bonk in meme      choose the peer group yourself (matched against CoinGecko category names)
  /peervalue ccat              official $CCAT (priced from its pool on GeckoTerminal) vs Solana Meme coins
  /peervalue <solana mint>     any Solana token from its biggest GeckoTerminal pool, vs Solana Meme coins
  /peervalue sol vs eth        what-if: SOL's price if it had ETH's market cap (and FDV)

It shows the coin's rank in the group, market cap vs the group median, FDV / market cap (supply still to unlock)
vs the median peer, 24h volume / market cap (how actively it trades) vs the median peer, distance from its
all-time high vs the median peer, and the coin's price if it had the market cap of the median peer, the #10 coin and
the group leader. It ends with a plain-English read and a reminder that market caps are not "fair value" and
peers can all be overvalued together. Not advice.

Free public APIs only: CoinGecko (search, coin, categories list, category markets) through the shared
coingecko_cache (paced, 429 backoff) plus this tool's own longer cache, and GeckoTerminal for Solana tokens that
are not on CoinGecko. No Helius, no keys. Downloads are bounded (host allow-list incl. redirects, size cap, one
overall deadline). Missing or implausible numbers are shown as "unknown", never made up. Coin names from the APIs
are cleaned and no links are posted. Stores nothing on disk and no member data.

Works in the group and in a private chat. Group answers are rate-limited per chat (group_cooldown_seconds); during
the window the bot replies once with a short "just answered, open it in private" note and then stays quiet.
Seed phrases, private keys and other secrets are refused before any network call (dm_secret_guard + BIP39 wordlist
ratio), deleted when possible, never echoed or logged. Valid Solana mint addresses are not treated as secrets.
Moderation: this tool never exempts anything from moderation (mod_input_ok is always False).
Hooks into guided_tools.py (KEY, COMMANDS, MENU_BUTTON, mode(), run(), prompt_text()).
v2 (Dec 30 2026, Kepler #2 review): no price / multiplier "target" lines for $CCAT or for coins below the median or
outside the group (market cap gap lines instead); whole-word category matching with aliases; #10 / leader lines use
the full ranked list; plain-decimal tiny prices; Solana mints deduplicated against their CoinGecko entry; partial
seed phrases refused; group window recorded only when a real answer starts; cache capped at 100 entries.

Config: config.json -> "peer_value": {"mode": "off|admins|public", "user_cooldown_seconds": 15,
"cache_seconds": 600, "group_cooldown_seconds": 120}.
"""
import json
import math
import os
import re
import statistics
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import guided_base as GB
import coingecko_cache as CGC

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = "peervalue"
CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 15, "cache_seconds": 600, "group_cooldown_seconds": 120}
LIMITS = {"user_cooldown_seconds": (0.0, 3600.0), "cache_seconds": (60.0, 7200.0),
          "group_cooldown_seconds": (30.0, 86400.0)}
MOD_EXEMPT = False
RUN_ON_OPEN = False
COMMANDS = ("peervalue", "fairvalue")
MENU_BUTTON = {"text": "\u2696\uFE0F Peer Value Check", "callback_data": "peervalue:open"}
ICON = "\u2696\uFE0F"
NFA = "NFA \u00B7 DYOR \U0001F431\U0001F6E1\uFE0F"
BOT_USERNAME = "CostcopussycatCCAT_bot"

CCAT_MINT = "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH"
SOL_PEER_CATEGORY = ("solana-meme-coins", "Solana Meme")
CG = "https://api.coingecko.com/api/v3"
GT = "https://api.geckoterminal.com/api/v2/networks/solana"
URL_SEARCH = CG + "/search?query=%s"
URL_COIN = CG + "/coins/%s?localization=false&tickers=false&market_data=true&community_data=false&developer_data=false&sparkline=false"
URL_CATS = CG + "/coins/categories/list"
URL_MARKETS = CG + "/coins/markets?vs_currency=usd&category=%s&order=market_cap_desc&per_page=100&page=1"
URL_IDS = CG + "/coins/markets?vs_currency=usd&ids=%s&order=market_cap_desc&per_page=10&page=1"
URL_GT_POOLS = GT + "/tokens/%s/pools?page=1"
URL_CONTRACT = CG + "/coins/solana/contract/%s"
CACHE_MAX = 100
HOSTS = ("api.coingecko.com", "api.geckoterminal.com")
MAX_BYTES = 900_000
CHECK_DEADLINE = 30.0
CHUNK = 65536
GT_GAP = 1.2
PART_FAIL_TTL = 60.0
CATS_TTL = 86400.0
MIN_PEERS = 5

JOBS = GB.Jobs(max_running=2, max_waiting=6)
COOL = GB.Cooldown()
GROUP_COOL = GB.Cooldown()
SYNC = False
FETCH_FN = None      # test hook: FETCH_FN(url) -> JSON text
NOW_FN = time.time
_deadline = threading.local()
_cache = {}
_fail = {}
_lock = threading.Lock()
_gt_last = [0.0]
_gt_lock = threading.Lock()

_MINT_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")
_NAME_RE = re.compile(r"^\$?[A-Za-z0-9][A-Za-z0-9 .-]{0,39}$")
_CID_RE = re.compile(r"^[a-z0-9-]{1,80}$")

KNOWN = {
    "btc": "bitcoin", "bitcoin": "bitcoin", "eth": "ethereum", "ethereum": "ethereum", "sol": "solana",
    "solana": "solana", "xrp": "ripple", "ada": "cardano", "doge": "dogecoin", "dogecoin": "dogecoin",
    "bnb": "binancecoin", "avax": "avalanche-2", "link": "chainlink", "ltc": "litecoin", "dot": "polkadot",
    "trx": "tron", "bonk": "bonk", "wif": "dogwifcoin", "pepe": "pepe", "shib": "shiba-inu", "jup": "jupiter-exchange-solana",
    "sui": "sui", "ton": "the-open-network", "pengu": "pudgy-penguins", "trump": "official-trump", "hype": "hyperliquid",
}
SKIP_CAT = re.compile(r"(?i)ecosystem|index|portfolio|holdings|made in|alleged|launchpad|binance|coinbase|gmci|"
                      r"listing|proof of|fan token|world liberty|tokenized|stablecoin|top 100|alpha")

USAGE = (ICON + " Peer Value Check\n\nIs a coin cheap or expensive next to coins like it?\n\n"
         "/peervalue bonk\n/peervalue bonk in meme  (pick the peer group)\n/peervalue ccat\n"
         "/peervalue <Solana token address>\n/peervalue sol vs eth  (price if SOL had ETH's market cap)\n\n" + NFA)
PROMPT = (ICON + " Peer Value Check\n\nSend a coin name or ticker (like bonk), ccat, a Solana token address, "
          "or two coins like: sol vs eth\n\n/cancel to stop.")
UNKNOWN = ICON + " I couldn't reach the market data right now, so this is unknown. Please try again in a few minutes.\n\n" + NFA


# ------------------------------------------------------------------------------------------------ config / access
def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            top = json.load(f)
        section = top.get("peer_value") if isinstance(top, dict) else None
        if isinstance(section, dict):
            c.update(section)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("peer_value config read failed: %s\n" % type(e).__name__)
    for key, (lo, hi) in LIMITS.items():
        v = c.get(key)
        ok = isinstance(v, (int, float)) and not isinstance(v, bool)
        try:
            ok = ok and math.isfinite(v)
        except OverflowError:
            ok = False
        c[key] = min(hi, max(lo, float(v))) if ok else float(DEFAULTS[key])
    return c


def mode():
    return str(cfg().get("mode", "off")).lower()


def is_on():
    return mode() == "public"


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
    return PROMPT


def redact_for_log(text):
    return None


def mod_input_ok(rest):
    """Never exempt."""
    return False


def deep_link():
    return "https://t.me/%s?start=%s" % (BOT_USERNAME, KEY)


# ------------------------------------------------------------------------------------------------ fetching
class InvalidData(ValueError):
    pass


class FetchFailed(Exception):
    pass


class DeadlineHit(TimeoutError):
    pass


class NotFound(Exception):
    pass


def _remaining():
    d = getattr(_deadline, "at", None)
    return CHECK_DEADLINE if d is None else d - time.monotonic()


def _ok_url(url):
    try:
        parts = urllib.parse.urlsplit(url)
        if parts.scheme != "https" or (parts.hostname or "").lower() not in HOSTS:
            return False
        if parts.username is not None or parts.password is not None or "@" in parts.netloc:
            return False
        return parts.port in (None, 443)
    except ValueError:
        return False


class _SameHostRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        old = (urllib.parse.urlsplit(req.full_url).hostname or "").lower()
        if not _ok_url(newurl) or (urllib.parse.urlsplit(newurl).hostname or "").lower() != old:
            raise urllib.error.HTTPError(newurl, code, "redirect to another host refused", headers, fp)
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        left = _remaining()
        if left <= 0:
            raise DeadlineHit("peer value deadline")
        if new is not None:
            new.timeout = min(10.0, left)
        return new


_OPENER = urllib.request.build_opener(_SameHostRedirect)


def _fetch_raw(url):
    if FETCH_FN is not None:
        return FETCH_FN(url)
    if not _ok_url(url):
        raise ValueError("unexpected url")
    req = urllib.request.Request(url, headers={"User-Agent": "CostcoCat-peer-value/1.0", "Accept": "application/json"})
    deadline = time.monotonic() + max(0.0, min(CHECK_DEADLINE, _remaining()))
    left = deadline - time.monotonic()
    if left <= 0:
        raise DeadlineHit("peer value deadline")
    buf = bytearray()
    with _OPENER.open(req, timeout=min(10.0, left)) as r:  # noqa: S310 - fixed https hosts, redirects checked first
        if not _ok_url(r.geturl()):
            raise ValueError("redirected")
        while True:
            if time.monotonic() > deadline:
                raise DeadlineHit("peer value download deadline")
            chunk = r.read1(CHUNK) if hasattr(r, "read1") else r.read(CHUNK)
            if not chunk:
                break
            buf += chunk
            if len(buf) > MAX_BYTES:
                raise ValueError("too big")
    return bytes(buf).decode("utf-8", errors="replace")


def _fetch_json(url):
    return json.loads(_fetch_raw(url))


def _gt_pace():
    with _gt_lock:
        gap = GT_GAP - (time.monotonic() - _gt_last[0])
        if gap > 0:
            if gap >= _remaining():
                raise DeadlineHit("peer value deadline")
            time.sleep(gap)
        _gt_last[0] = time.monotonic()


def _get(url, ttl=None):
    """JSON for url through this tool's cache (ttl) and, for CoinGecko, the shared paced coingecko_cache."""
    ttl = float(cfg()["cache_seconds"]) if ttl is None else ttl
    now = NOW_FN()
    with _lock:
        hit = _cache.get(url)
        if hit and now - hit[0] < ttl:
            return hit[1]
        failed = _fail.get(url)
        if failed and now - failed < PART_FAIL_TTL:
            raise FetchFailed("cached failure")
    if _remaining() <= 0:
        raise DeadlineHit("peer value deadline")
    try:
        if (urllib.parse.urlsplit(url).hostname or "") == "api.coingecko.com":
            data = CGC.cached(url, _fetch_json) if FETCH_FN is None else _fetch_json(url)
        else:
            if FETCH_FN is None:
                _gt_pace()
            data = _fetch_json(url)
        if not isinstance(data, (dict, list)):
            raise InvalidData("not json")
        if isinstance(data, dict) and ("error" in data or "errors" in data or "status" in data and "data" not in data
                                       and "coins" not in data and "id" not in data):
            raise InvalidData("api error")
    except Exception:
        with _lock:
            _fail[url] = NOW_FN()
        raise
    with _lock:
        _fail.pop(url, None)
        while len(_cache) >= CACHE_MAX:
            oldest = min(_cache, key=lambda k: _cache[k][0])
            del _cache[oldest]
        _cache[url] = (NOW_FN(), data)
    return data


def clear_cache():
    with _lock:
        _cache.clear()
        _fail.clear()


# ------------------------------------------------------------------------------------------------ parsing helpers
def _num(v, lo=0.0, hi=1e16):
    if isinstance(v, bool) or v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError, OverflowError):
        return None
    return f if math.isfinite(f) and lo <= f <= hi else None


def clean_sym(s):
    return re.sub(r"[^A-Za-z0-9]", "", str(s or "")).upper()[:12] or "?"


def clean_name(s):
    return re.sub(r"[^A-Za-z0-9 .()'&-]", "", str(s or "")).strip()[:40] or "?"


def parse_query(rest):
    """-> ("one", ref, category_query) | ("vs", ref_a, ref_b) | None. A ref is ("sol", mint) or ("cg", key)."""
    s = re.sub(r"\s+", " ", str(rest or "").strip())
    if not s or len(s) > 120:
        return None
    m = re.match(r"(?i)^(.+?) (?:vs\.?|versus|v) (.+)$", s)
    if m:
        right = re.sub(r"(?i)\s+in\s+.+$", "", m.group(2)).strip()   # "sol vs eth in meme": ignore the "in meme"
        a, b = _ref(m.group(1)), _ref(right)
        return ("vs", a, b) if a and b and a != b else None
    m = re.match(r"(?i)^(.+?) in (.+)$", s)
    if m:
        a = _ref(m.group(1))
        cq = re.sub(r"[^A-Za-z0-9 ()&-]", "", m.group(2)).strip()[:40]
        return ("one", a, cq) if a and cq else None
    a = _ref(s)
    return ("one", a, None) if a else None


def _ref(tok):
    t = str(tok or "").strip()
    if t.lower().lstrip("$") == "ccat":
        return ("sol", CCAT_MINT)
    if _MINT_RE.match(t):
        return ("sol", t)
    if _NAME_RE.match(t):
        return ("cg", t.lstrip("$").strip().lower().replace(" ", "-"))
    return None


def resolve_cg(key):
    if key in KNOWN:
        return KNOWN[key]
    d = _get(URL_SEARCH % urllib.parse.quote(key))
    coins = d.get("coins") if isinstance(d, dict) else None
    exact = []
    for c in coins if isinstance(coins, list) else []:
        if not isinstance(c, dict):
            continue
        cid = str(c.get("id") or "")
        if not _CID_RE.match(cid):
            continue
        if key in (str(c.get("symbol") or "").lower(), cid, str(c.get("name") or "").lower().replace(" ", "-")):
            rank = c.get("market_cap_rank")
            exact.append((rank if isinstance(rank, int) and not isinstance(rank, bool) else 10 ** 9, cid))
    if not exact:
        raise NotFound(key)
    exact.sort()
    return exact[0][1]


def coin_cg(cid):
    if not _CID_RE.match(cid):
        raise NotFound(cid)
    d = _get(URL_COIN % urllib.parse.quote(cid))
    if not isinstance(d, dict) or not isinstance(d.get("market_data"), dict):
        raise InvalidData("coin")
    md = d["market_data"]

    def usd(k, lo=0.0, hi=1e16):
        v = md.get(k)
        return _num(v.get("usd"), lo, hi) if isinstance(v, dict) else None
    price = usd("current_price", 0.0, 1e9)
    mcap = usd("market_cap")
    fdv = usd("fully_diluted_valuation")
    if not price or price <= 0:
        raise InvalidData("no price")
    cats = [clean_name(c) for c in (d.get("categories") or []) if isinstance(c, str)]
    return {"id": cid, "sym": clean_sym(d.get("symbol")), "name": clean_name(d.get("name")), "price": price,
            "mcap": mcap if mcap else None, "fdv": fdv if fdv else None, "vol": usd("total_volume"),
            "ath_chg": usd("ath_change_percentage", -100.0, 1e6), "c30": _num(md.get("price_change_percentage_30d"), -100.0, 1e6),
            "cats": cats, "src": "CoinGecko", "fdv_only": False}


def coin_sol(mint):
    d = _get(URL_GT_POOLS % mint)
    pools = d.get("data") if isinstance(d, dict) else None
    best, vol = None, 0.0
    for x in pools if isinstance(pools, list) else []:
        try:
            a = x["attributes"]
            if x["relationships"]["base_token"]["data"]["id"] != "solana_" + mint:
                continue
        except (KeyError, TypeError):
            continue
        liq = _num(a.get("reserve_in_usd")) or 0.0
        vol += _num((a.get("volume_usd") or {}).get("h24")) or 0.0
        if best is None or liq > best[0]:
            best = (liq, a)
    if best is None:
        raise NotFound(mint)
    a = best[1]
    price = _num(a.get("base_token_price_usd"), 0.0, 1e9)
    fdv = _num(a.get("fdv_usd"))
    mcap = _num(a.get("market_cap_usd"))
    if not price or not (fdv or mcap):
        raise InvalidData("no price")
    sym = str(a.get("name") or "?").split(" / ")[0]
    coin = {"id": "sol:" + mint, "mint": mint, "sym": clean_sym(sym), "name": clean_sym(sym), "price": price,
            "mcap": mcap or fdv, "fdv": fdv, "vol": vol, "ath_chg": None, "c30": None, "cats": [SOL_PEER_CATEGORY[1]],
            "src": "GeckoTerminal", "fdv_only": not mcap, "liq": best[0]}
    cg_id = cg_id_for_mint(mint)
    if cg_id:
        coin["cg_id"] = cg_id
    return coin


def cg_id_for_mint(mint):
    """CoinGecko id for a Solana mint, or None (not listed, e.g. $CCAT, or lookup failed). Never raises."""
    if not _MINT_RE.match(str(mint or "")):
        return None
    try:
        d = _get(URL_CONTRACT % mint)
    except Exception:  # noqa: BLE001 - 404 / failure: fall back to the symbol + market cap match
        return None
    cid = str(d.get("id") or "") if isinstance(d, dict) else ""
    return cid if _CID_RE.match(cid) else None


def categories():
    d = _get(URL_CATS, CATS_TTL)
    out = {}
    for c in d if isinstance(d, list) else []:
        if isinstance(c, dict) and _CID_RE.match(str(c.get("category_id") or "")):
            out[clean_name(c.get("name"))] = str(c["category_id"])
    if not out:
        raise InvalidData("categories")
    return out


CAT_ALIASES = {
    "dex": "Decentralized Exchange (DEX)", "dexes": "Decentralized Exchange (DEX)",
    "game": "Gaming (GameFi)", "games": "Gaming (GameFi)", "gaming": "Gaming (GameFi)", "gamefi": "Gaming (GameFi)",
    "ai": "Artificial Intelligence (AI)", "defi": "Decentralized Finance (DeFi)",
    "l1": "Layer 1 (L1)", "layer 1": "Layer 1 (L1)", "l2": "Layer 2 (L2)", "layer 2": "Layer 2 (L2)",
    "rwa": "Real World Assets (RWA)",
}
_CHAIN_MEME_RE = re.compile(r"(?i)\bmeme\b")
_CHAIN_RE = re.compile(r"(?i)\b(solana|base|ethereum|bnb|sui|ton|tron|bitcoin|arbitrum|polygon|avalanche)\b")


def _whole_word(needle, hay):
    """True if needle appears in hay as whole word(s), not inside another word ("ai" is not in "chain")."""
    needle = str(needle or "").strip()
    if not needle:
        return False
    return re.search(r"(?<![A-Za-z0-9])" + re.escape(needle) + r"(?![A-Za-z0-9])", str(hay or ""), re.I) is not None


def _chain_meme(name):
    return bool(_CHAIN_MEME_RE.search(name) and _CHAIN_RE.search(name))


def pick_category(coin_cats, catmap, query=None):
    """(category_id, name) or None. A query picks the best name match from all categories (aliases like dex, games,
    ai, l1, defi, rwa first; whole words only); otherwise the coin's most specific usable category (one that contains
    another of its categories' names as whole words, e.g. Solana Meme > Meme). Ties prefer a chain-meme category
    (Solana Meme, Base Meme, ...) and then the longer (more specific) name."""
    if query:
        q = re.sub(r"\s+", " ", query.lower().strip())
        alias = CAT_ALIASES.get(q)
        if alias and alias in catmap:
            return catmap[alias], alias
        exact = [n for n in catmap if n.lower() == q]
        if exact:
            return catmap[exact[0]], exact[0]
        names = sorted(catmap, key=lambda n: (not _whole_word(q, n), not n.lower().startswith(q), len(n)))
        if names and _whole_word(q, names[0]):
            return catmap[names[0]], names[0]
        words = q.split()
        hits = [n for n in catmap if all(_whole_word(w, n) for w in words)]
        if hits:
            hits.sort(key=len)
            return catmap[hits[0]], hits[0]
        return None
    usable = [c for c in coin_cats if c in catmap and not SKIP_CAT.search(c)]
    if not usable:
        return None
    specific = [c for c in usable if any(o != c and _whole_word(o, c) for o in usable)]
    if specific:
        specific.sort(key=lambda c: (not _chain_meme(c), -len(c), usable.index(c)))
        return catmap[specific[0]], specific[0]
    return catmap[usable[0]], usable[0]


def parse_markets(d):
    out = []
    for x in d if isinstance(d, list) else []:
        if not isinstance(x, dict) or not _CID_RE.match(str(x.get("id") or "")):
            continue
        mcap = _num(x.get("market_cap"))
        price = _num(x.get("current_price"), 0.0, 1e9)
        if not mcap or not price:
            continue
        out.append({"id": x["id"], "sym": clean_sym(x.get("symbol")), "name": clean_name(x.get("name")), "price": price,
                    "mcap": mcap, "fdv": _num(x.get("fully_diluted_valuation")) or None, "vol": _num(x.get("total_volume")),
                    "ath_chg": _num(x.get("ath_change_percentage"), -100.0, 1e6)})
    out.sort(key=lambda p: -p["mcap"])
    return out


def peers(cat_id):
    return parse_markets(_get(URL_MARKETS % urllib.parse.quote(cat_id)))


# ------------------------------------------------------------------------------------------------ analysis
def _median(vals):
    vals = [v for v in vals if v is not None]
    return statistics.median(vals) if vals else None


def _same_coin(coin, p):
    """A peer row that is the coin itself: same id, the mint's resolved CoinGecko id, or (Solana mint) same symbol
    with a market cap within about 3%."""
    if p["id"] == coin["id"] or (coin.get("cg_id") and p["id"] == coin["cg_id"]):
        return True
    if coin.get("mint") and coin.get("mcap") and p.get("mcap") and p.get("sym") == coin.get("sym"):
        return abs(p["mcap"] - coin["mcap"]) <= 0.03 * coin["mcap"]
    return False


def analyze(coin, group):
    others = [p for p in group if not _same_coin(coin, p)]
    in_group = len(others) < len(group)
    others.sort(key=lambda p: -p["mcap"])
    mc = coin["mcap"]
    rank = 1 + sum(1 for p in others if p["mcap"] > mc)
    # full ranked list including the coin, so #10 and the leader are the real #10 and #1
    full = sorted(others + [{"id": coin["id"], "sym": coin["sym"], "mcap": mc, "_self": True}], key=lambda p: -p["mcap"])
    med = _median([p["mcap"] for p in others])
    fdv_mc = coin["fdv"] / mc if coin.get("fdv") and mc and not coin.get("fdv_only") else None
    med_fdv_mc = _median([p["fdv"] / p["mcap"] for p in others if p.get("fdv") and p["fdv"] >= p["mcap"] * 0.99])
    vol_mc = coin["vol"] / mc if coin.get("vol") is not None and mc else None
    med_vol_mc = _median([p["vol"] / p["mcap"] for p in others if p.get("vol") is not None])
    med_ath = _median([p.get("ath_chg") for p in others])
    targets = []
    if med:
        targets.append(("the median peer", med, None))
    if len(full) >= 10 and rank > 10 and not full[9].get("_self"):
        targets.append(("#10 in the group", full[9]["mcap"], full[9]["sym"]))
    if full and rank != 1 and not full[0].get("_self"):
        targets.append(("the group leader", full[0]["mcap"], full[0]["sym"]))
    return {"rank": rank, "n": len(others) + 1, "size": len(group), "in_group": in_group, "median": med,
            "fdv_mc": fdv_mc, "med_fdv_mc": med_fdv_mc,
            "vol_mc": vol_mc, "med_vol_mc": med_vol_mc, "med_ath": med_ath, "targets": targets,
            "pct_below": (100.0 * sum(1 for p in others if p["mcap"] < mc) / len(others)) if others else None}


def _money(v):
    if v is None:
        return "unknown"
    for d, s in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")):
        if v >= d:
            return "$%.2f%s" % (v / d, s)
    return "$%.0f" % v if v >= 1 else "$%.2f" % v


def _price(v):
    if v is None:
        return "unknown"
    if v >= 1:
        return "${:,.2f}".format(v)
    if v <= 0:
        return "$0"
    if v >= 0.0001:
        return "$%.6f" % v
    # tiny prices: plain decimals, never scientific notation, about 4 significant digits
    decimals = min(18, max(4, 3 - int(math.floor(math.log10(v)))))
    out = ("%.*f" % (decimals, v)).rstrip("0")
    if out.endswith("."):
        out += "0"
    if float(out) == 0:
        out = ("%.18f" % v).rstrip("0")
    return "$" + out


def _pct(v):
    if v is None:
        return "unknown"
    return "{:+,.0f}%".format(v) if abs(v) >= 1000 else "%+.1f%%" % v


def _mult(v):
    if v < 0.01:
        return "under 0.01x"
    if v >= 100:
        return "{:,.0f}x".format(v)
    return "%.1fx" % v if v >= 1 else "%.2fx" % v


def _is_ccat(coin):
    return coin.get("mint") == CCAT_MINT or coin.get("sym") == "CCAT"


def gap_only(coin, a):
    """True when hypothetical price lines must not be shown: $CCAT, a coin outside the peer group, or a coin below
    the median peer."""
    if _is_ccat(coin):
        return True
    if not a.get("in_group", True):
        return True
    return bool(a.get("median")) and coin["mcap"] < a["median"]


def _times(r):
    if r >= 100:
        return "{:,.0f}".format(r)
    if r >= 10:
        return "%.0f" % r
    return "%.1f" % r


def gap_line(coin, cat_name, a, label, cap, sym):
    mc = coin["mcap"]
    if label == "the median peer":
        who = "The median top-%d %s coin" % (a["size"], cat_name)
    elif label == "#10 in the group":
        who = "The #10 %s coin%s" % (cat_name, " ($%s)" % sym if sym else "")
    else:
        who = "The %s group leader%s" % (cat_name, " ($%s)" % sym if sym else "")
    if cap >= mc:
        r = cap / mc
        if r < 1.05:
            return "%s is worth about the same as $%s." % (who, coin["sym"])
        return "%s is worth about %s times more than $%s." % (who, _times(r), coin["sym"])
    r = mc / cap if cap else 0
    if r < 1.05:
        return "%s is worth about the same as $%s." % (who, coin["sym"])
    return "$%s is worth about %s times more than %s." % (coin["sym"], _times(r), who[0].lower() + who[1:])


def _growth_note(coin, a):
    med = a.get("median")
    if med and med > coin["mcap"]:
        return ("Reaching the median peer's market cap would mean its market cap growing by %s. "
                % _money(med - coin["mcap"]))
    return "A higher market cap would mean its market cap growing by the difference. "


def render(coin, cat_name, a):
    a = dict(a, cat_name=cat_name)
    L = ["%s Peer Value Check: $%s vs %s (top %d by market cap)" % (ICON, coin["sym"], cat_name, a["size"]), ""]
    cap_word = "Value (FDV)" if coin.get("fdv_only") else "Market cap"
    L.append("Price %s \u00B7 %s %s \u00B7 #%d of %d %s" % (_price(coin["price"]), cap_word, _money(coin["mcap"]),
                                                          a["rank"], a["n"],
                                                          "in the group" if a.get("in_group", True) else "compared with the group"))
    if a["median"]:
        L.append("vs median peer (%s): %s" % (_money(a["median"]), _mult(coin["mcap"] / a["median"])))
    if a["fdv_mc"] is not None:
        extra = "" if a["med_fdv_mc"] is None else " (median peer %s)" % _mult(a["med_fdv_mc"])
        if a["fdv_mc"] < 1.15:
            word = "little supply left to unlock"
        elif coin.get("mint"):
            word = "more coins still to come, watch unlocks (/unlockwatch %s)" % coin["mint"]
        else:
            word = "more coins still to come, watch unlocks (for Solana tokens: /unlockwatch <token address>)"
        L.append("FDV / market cap: %s%s \u2192 %s" % (_mult(a["fdv_mc"]), extra, word))
    elif coin.get("fdv_only"):
        L.append("FDV / market cap: unknown (no circulating supply published, so the full value is used)")
    if a["vol_mc"] is not None:
        extra = "" if a["med_vol_mc"] is None else " (median peer %.1f%%)" % (100 * a["med_vol_mc"])
        L.append("24h volume / market cap: %.1f%%%s" % (100 * a["vol_mc"], extra))
    if coin.get("ath_chg") is not None:
        extra = "" if a["med_ath"] is None else " (median peer %s)" % _pct(a["med_ath"])
        L.append("From all-time high: %s%s" % (_pct(coin["ath_chg"]), extra))
    if coin.get("liq") is not None:
        L.append("Pool cash (biggest pool): %s" % _money(coin["liq"]))
    if a["targets"]:
        if gap_only(coin, a):
            # H1: no hypothetical price and no price multiplier; market cap gap lines only
            L += ["", "Market cap gap:"]
            for label, cap, sym in a["targets"]:
                L.append("  " + gap_line(coin, cat_name, a, label, cap, sym))
        else:
            L += ["", "Price if $%s had the market cap of:" % coin["sym"]]
            for label, cap, sym in a["targets"]:
                p = coin["price"] * cap / coin["mcap"]
                who = label + (" $%s" % sym if sym else "")
                L.append("  %s (%s): %s (%s)" % (who, _money(cap), _price(p), _mult(cap / coin["mcap"])))
            L.append("  (math only, not a prediction)")
    L += ["", "Simple read: " + read_text(coin, a)]
    L += ["", "Market cap is not \"fair value\". A whole group can be overvalued, and a coin can stay cheap or go to zero. "
          + _growth_note(coin, a) + "Not advice.",
          "Source: %s%s \u00B7 peers: CoinGecko" % (coin["src"], " (official $CCAT mint)" if coin.get("mint") == CCAT_MINT else ""),
          "", NFA]
    return "\n".join(L)


def read_text(coin, a):
    parts = []
    pb = a.get("pct_below")
    if pb is not None:
        if pb >= 90:
            parts.append("valued above about %d%% of its group (one of the leaders)" % round(pb))
        elif pb >= 50:
            parts.append("valued above the median coin in its group")
        elif pb > 0:
            parts.append("valued below the median coin in its group")
        elif not a.get("in_group", True):
            parts.append("smaller than all of the top %d %s coins" % (a["size"], a.get("cat_name") or "peer"))
        else:
            parts.append("the smallest coin by value in this group")
    if a.get("fdv_mc") and a.get("med_fdv_mc") and a["fdv_mc"] > max(1.5, a["med_fdv_mc"] * 1.5):
        parts.append("more future supply than most peers")
    if a.get("vol_mc") is not None and a.get("med_vol_mc"):
        if a["vol_mc"] < a["med_vol_mc"] / 3:
            parts.append("trades much less than its peers")
        elif a["vol_mc"] > a["med_vol_mc"] * 3:
            parts.append("trades much more than its peers")
    s = "$%s is " % coin["sym"] + "; ".join(parts) + "." if parts else "not enough data for a read."
    return s


def whatif(a, b):
    """Price of A if it had B's market cap (and FDV). For $CCAT as the subject, only the market cap gap is shown
    (no hypothetical $CCAT price and no multiplier)."""
    L = ["%s What if: $%s with $%s's value" % (ICON, a["sym"], b["sym"]), ""]
    for c in (a, b):
        L.append("$%s: price %s \u00B7 %s %s%s" % (c["sym"], _price(c["price"]), "value (FDV)" if c.get("fdv_only") else "market cap",
                                                 _money(c["mcap"]), (" \u00B7 FDV %s" % _money(c["fdv"])) if c.get("fdv") and not c.get("fdv_only") else ""))
    ratio = b["mcap"] / a["mcap"]
    if _is_ccat(a):
        L.append("")
        if ratio >= 1.05:
            L.append("$%s is worth about %s times more than $%s by market cap." % (b["sym"], _times(ratio), a["sym"]))
        elif ratio <= 1 / 1.05:
            L.append("$%s is worth about %s times more than $%s by market cap." % (a["sym"], _times(1 / ratio), b["sym"]))
        else:
            L.append("$%s and $%s are worth about the same by market cap." % (a["sym"], b["sym"]))
        L.append("Math only, not a prediction.")
    else:
        L += ["", "$%s at $%s's market cap: %s (%s)" % (a["sym"], b["sym"], _price(a["price"] * ratio), _mult(ratio))]
        if a.get("fdv") and b.get("fdv"):
            r2 = b["fdv"] / a["fdv"]
            L.append("$%s at $%s's FDV: %s (%s)" % (a["sym"], b["sym"], _price(a["price"] * r2), _mult(r2)))
        L.append("(math only, not a prediction)")
    grow = b["mcap"] - a["mcap"]
    if grow > 0:
        note = "$%s's market cap would have to grow by %s" % (a["sym"], _money(grow))
    else:
        note = "$%s's market cap is already at or above $%s's" % (a["sym"], b["sym"])
    L += ["", "This only shows the math. %s, and most coins never get there. Not advice." % note,
          "Source: %s" % " + ".join(sorted({a["src"], b["src"]})), "", NFA]
    return "\n".join(L)


def _coin(ref):
    kind, v = ref
    if kind == "sol":
        return coin_sol(v)
    return coin_cg(resolve_cg(v))


def answer(rest):
    q = parse_query(rest)
    if q is None:
        return USAGE
    _deadline.at = time.monotonic() + CHECK_DEADLINE
    try:
        if q[0] == "vs":
            a = _coin(q[1])
            b = _coin(q[2])
            if a["id"] == b["id"]:
                return USAGE
            if not a.get("mcap") or not b.get("mcap"):
                return ICON + " One of those coins has no market cap listed, so I can't compare them.\n\n" + NFA
            return whatif(a, b)
        coin = _coin(q[1])
        if not coin.get("mcap"):
            return ICON + " $%s has no market cap listed on CoinGecko, so I can't compare it with peers.\n\n%s" % (coin["sym"], NFA)
        if q[1][0] == "sol" and not q[2]:
            cat = SOL_PEER_CATEGORY
        else:
            cat = pick_category(coin["cats"], categories(), q[2])
            if cat is None:
                return (ICON + " I couldn't find a peer group for $%s%s. Try: /peervalue %s in meme  (or ai, gaming, "
                        "layer 1, defi, solana meme)\n\n%s") % (coin["sym"], " matching that name" if q[2] else "",
                                                               coin["sym"].lower(), NFA)
        group = peers(cat[0])
        if len([p for p in group if p["id"] != coin["id"]]) < MIN_PEERS:
            return ICON + " The %s group has too few coins with a market cap to compare.\n\n%s" % (cat[1], NFA)
        return render(coin, cat[1], analyze(coin, group))
    except NotFound:
        return ICON + " I couldn't find that coin. Check the spelling or paste its Solana token address.\n\n" + NFA
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("peer value failed: %s\n" % type(e).__name__)
        return UNKNOWN
    finally:
        _deadline.at = None


# ------------------------------------------------------------------------------------------------ bot hooks
def _work(B, msg, rest, private):
    try:
        text = answer(rest)
    except Exception as e:  # noqa: BLE001
        B.log("peer_value_error", error=type(e).__name__)
        text = UNKNOWN
    GB.send(B, msg, text, private, "command:/peervalue")


def _partial_seed(s):
    """True for a partial seed phrase: 4 to 11 words where at least 4 are BIP39 words, or at least 3 are and they
    are half or more of the words. Normal queries ("bonk in solana meme", "sol vs eth in meme") have none."""
    words = re.findall(r"[a-z]+", str(s or "").lower())
    if not 4 <= len(words) <= 11:
        return False
    try:
        import bip39_ratio
        wl = bip39_ratio.bip39_words()
    except Exception:  # noqa: BLE001
        wl = None
    if not wl:
        return False
    hits = sum(1 for w in words if w in wl)
    return hits >= 4 or (hits >= 3 and hits * 2 >= len(words))


def _pasted_secret(rest):
    s = str(rest or "").strip()
    if not s:
        return False
    words = s.split()
    bare_mint = bool(_MINT_RE.match(s))
    # Only a bare mint or a single token skips the secret checks. Anything with 4+ words is always checked,
    # even if it parses as a coin name (a partial seed phrase of ~6 words can look like a coin name).
    if not bare_mint and len(words) < 4 and parse_query(s) is not None and len(words) <= 8:
        return False
    if not bare_mint and len(words) >= 4 and _partial_seed(s):
        return True
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("peer value strict secret check failed: %s\n" % type(e).__name__)
    try:
        import bip39_ratio
        if bip39_ratio.bip39_ratio_secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("peer value bip39 check failed: %s\n" % type(e).__name__)
    try:
        import dm_secret_guard
        return bool(dm_secret_guard._last_resort(s))
    except Exception:  # noqa: BLE001
        return len(s.split()) >= 12


def run_secret_refusal(B, msg, private):
    GB.delete(B, msg, private, "peer_value_secret_paste")
    B.log("peer_value_secret_refused", private=private)
    GB.send(B, msg, "\U0001F6D1 STOP. That looks like a seed phrase or private key. I deleted it if I could. "
            "Never share it with anyone, not even a bot. If you pasted it anywhere online, move your funds to a new "
            "wallet. Peer Value Check only needs a coin name or a token address.", private, "peer_value_secret_warning")
    return True


def _group_window_active(chat, gsec):
    """True if this chat already got a group answer inside the window. Does not record anything."""
    with GROUP_COOL._lock:
        return time.monotonic() - GROUP_COOL._d.get("g:%s" % chat, -1e9) < gsec


def run(B, msg, rest, private):
    frm = msg.get("from") or {}
    if not allowed(B, frm):
        return False
    rest = str(rest or "").strip()
    if rest and _pasted_secret(rest):
        return run_secret_refusal(B, msg, private)
    if not rest:
        GB.send(B, msg, USAGE, private, "command:/peervalue:usage")
        return True
    uid = frm.get("id")
    chat = (msg.get("chat") or {}).get("id")
    gsec = float(cfg()["group_cooldown_seconds"])
    if not private and _group_window_active(chat, gsec):
        if not GROUP_COOL.hit("gn:%s" % chat, gsec):
            markup = {"inline_keyboard": [[{"text": ICON + " Open Peer Value Check", "url": deep_link()}]]}
            GB.send(B, msg, ICON + " I just answered one in the group. Open it in a private chat to check more coins.",
                    False, "peer_value_group_limited", markup=markup)
        B.log("peer_value_group_rate_limited")
        return True
    if COOL.hit("u:%s" % uid, float(cfg()["user_cooldown_seconds"])) and not B.is_privileged(msg):
        if not COOL.hit("c:%s" % uid, float(cfg()["user_cooldown_seconds"])):
            GB.send(B, msg, "One moment, please. Try again in a few seconds.", private, "peer_value_cooldown")
        return True
    if parse_query(rest) is None:
        # a typo / usage reply does not use up the group's window
        GB.send(B, msg, USAGE, private, "command:/peervalue:usage")
        return True
    if not JOBS.try_start(_work, (B, msg, rest, private), sync=SYNC):
        GB.send(B, msg, ICON + " Peer Value Check is busy right now. Please try again in a minute.", private, "peer_value_busy")
        return True
    if not private:
        # record the group window only once a real answer has started
        GROUP_COOL.hit("g:%s" % chat, gsec)
    return True
