#!/usr/bin/env python3
"""/firstbuy (alias /buyccat) Safe First Buy of $CCAT for the Costco Cat group (Dec 30 2026).

A step-by-step guided flow in a private chat with the bot, one-tap buttons throughout, for a beginner who wants to
buy $CCAT for the first time without getting caught by a copycat, a fake site or a bad fill:

  Step 1  Get the real contract address: the OFFICIAL CA comes live from config contract_address (never a copy in
          this file), with a copy button and the copycat warning.
  Step 2  Open the official trading page: the EmberCurve link from config embercurve_url, only if it points at the
          official CA. Fake-site and "admins never DM first" warnings.
  Step 3  Know what you pay with: live pool facts (which token $CCAT is paired with, e.g. COST), live prices, the
          trading fee, and why to keep a little SOL for fees and the refundable token-account deposit.
  Step 4  Pick an amount: tap $10 / $25 / $50 / $100 or type a dollar amount. Shows about how many $CCAT that buys
          at the live price, the trading fee, a rough price-impact estimate from the pool's liquidity, and a warning
          when the amount is large compared with the pool.
  Step 5  Before you confirm: a checklist (CA matches every character, official page, slippage, price impact, read
          what the wallet asks you to sign, never a seed phrase).
  Step 6  After you buy, check it: paste a PUBLIC wallet address. The bot reads the wallet's balance of the OFFICIAL
          $CCAT mint and its SOL balance (read-only public RPC). If a token CONTRACT address is pasted instead, it
          says whether that mint is the official $CCAT or not.

Live data: GeckoTerminal public API (pool price, liquidity, name), Jupiter public price API (SOL and the paired
token), EmberCurve public market JSON (paired token, fee, paused), public Solana RPC. No Helius. Missing data is
shown as "unavailable", never as a made-up number. Nothing is stored on disk; per-user screen state lives in memory
for a short time only.

Never asks for, stores or echoes a seed phrase or private key. Seed phrases, private keys, JSON keypairs and secrets
inside links are refused before any network call, the pasted message is deleted when possible, and wallet addresses
are never written to the log.
Hooks into guided_tools.py (KEY, COMMANDS, MENU_BUTTON, mode(), run(), RUN_ON_OPEN) plus CALLBACK_PREFIX/on_callback.
In a group, /firstbuy only replies with one button that opens the private chat.
Config: config.json -> "first_buy": {"mode": "off|admins|public", "user_cooldown_seconds": 10, "cache_seconds": 120}.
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
KEY = "firstbuy"
CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 10, "cache_seconds": 120}
MOD_EXEMPT = False
RUN_ON_OPEN = True
SYNC = False
COMMANDS = ("firstbuy", "buyccat")
CALLBACK_PREFIX = "fbuy:"
ICON = "\U0001F6D2"
NAME = "Safe First Buy of $CCAT"
MENU_BUTTON = {"text": ICON + " Safe First Buy of $CCAT", "callback_data": "firstbuy:open"}
BOT_USERNAME = "CostcopussycatCCAT_bot"
GROUP_URL = "https://t.me/costcopussycat"
SITE_URL = "https://costcocat.com"
FOOTER = "Education only, never a buy or sell signal. NFA, DYOR. Not affiliated with Costco Wholesale."
FALLBACK_CCAT = "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH"
TOTAL = 6

SOL_RPC = "https://api.mainnet-beta.solana.com"
GT_POOLS = "https://api.geckoterminal.com/api/v2/networks/solana/tokens/%s/pools?page=1"
GT_POOL = "https://api.geckoterminal.com/api/v2/networks/solana/pools/%s"
JUP_PRICE = "https://lite-api.jup.ag/price/v3?ids="
EMBER = "https://embercurve.fun/api/solana/market/%s"
WSOL = "So11111111111111111111111111111111111111112"
TOKEN_PROGRAMS = ("TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA", "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb")
TOKEN_ACCOUNT_SOL = 0.00204   # refundable rent for one SPL token account, about 0.002 SOL
ALLOWED_HOSTS = ("api.geckoterminal.com", "lite-api.jup.ag", "embercurve.fun", "api.mainnet-beta.solana.com")
MAX_BYTES = 4_000_000
UA = {"User-Agent": "CostcoCatBot/first-buy (+https://costcocat.com)", "Accept": "application/json",
      "Content-Type": "application/json"}
RPC_IMPL = None    # tests: (url, payload dict) -> parsed JSON (raise for network errors)
GET_IMPL = None    # tests: (url) -> parsed JSON or None
CLOCK = time.time
SLEEP = time.sleep
JOBS = GB.Jobs(max_running=2, max_waiting=4)
COOL = GB.Cooldown()
STATE_TTL = 1800
MAX_USD = 1_000_000.0
PRESET_AMOUNTS = (10, 25, 50, 100)
SYSTEM_PROGRAM = "11111111111111111111111111111111"
GET_TIMEOUT = 6.0          # Dec 30 2026 (Kepler #2 M1): per-request timeout for market data (was 15 s)
MARKET_BUDGET = 12.0       # overall time budget for one market() refresh; past it, remaining sources are skipped
REFRESH_GAP = 30.0         # minimum seconds between live refreshes started by the Refresh button (global)
STALE_MAX_AGE = 1800.0     # a cached market may be shown as a fallback for up to 30 minutes

_B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_ADDR_RE = re.compile(r"[%s]{32,44}" % _B58)
_LINK_RE = re.compile(
    r"(?i)^(?:https?://)?(?:www\.)?(?:solscan\.io/(?:account|token)|explorer\.solana\.com/address|"
    r"solana\.fm/address)/([%s]{32,44})/?(?:[?#]\S*)?$" % _B58)
_AMOUNT_RE = re.compile(r"(?i)^\s*\$?\s*(\d{1,7}(?:[.,]\d{1,2})?|\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?)\s*"
                        r"(?:\$|usd|dollars?|bucks)?\s*$")
_CB_RE = re.compile(r"^fbuy:(home|start|s[1-6]|amt|a(?:10|25|50|100)|custom|check|refresh|again)$")

_LOCK = threading.RLock()
_STATE = {}     # uid -> {"expect": "amount"|"check"|None, "amount": float|None, "t": ts}
_TAP = {}
_CACHE = {"market": None, "t": 0.0}
_REFRESH = {"t": -1e18}          # last time a Refresh tap started a live fetch
_FETCH_LOCK = threading.Lock()   # one live market fetch at a time; others reuse its result
_FAIL = {"t": -1e18}             # Dec 31 2026 fix check M4: last time a live fetch got no market data
FAIL_BACKOFF = 45.0              # after a failed fetch, serve the cached / empty result this long before retrying
_NAV = {}                        # Dec 31 2026 fix check M2: (chat_id, message_id) -> navigation token
_NAV_SEQ = [0]                   # round 2 L3: global token counter, never reset
WALLET_BUDGET = 25.0             # Dec 31 2026 fix check L4: overall time limit for one wallet check
RPC_TIMEOUT = 10.0               # per-request RPC timeout (was 20 s)


# ---------------- config ----------------
def _top_cfg():
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            top = json.load(f)
        return top if isinstance(top, dict) else {}
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("first buy config read failed: %s\n" % type(e).__name__)
        return {}


def cfg():
    c = dict(DEFAULTS)
    section = _top_cfg().get("first_buy")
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
    """The official EmberCurve page from config embercurve_url, only if it points at the official CA."""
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
    m = re.match(r"(?i)^/(firstbuy|buyccat)(?:@\w+)?(?![A-Za-z0-9_])(.*)$", s, re.S)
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


def parse_amount(text):
    """Dollar amount from '25', '$25', '25 usd', '1,000'. Returns float or None."""
    s = str(text or "").strip()
    m = _AMOUNT_RE.match(s)
    if not m:
        return None
    raw = m.group(1)
    if re.fullmatch(r"\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?", raw):
        raw = raw.replace(",", "")
    else:
        raw = raw.replace(",", ".")
    try:
        v = float(raw)
    except ValueError:
        return None
    if not math.isfinite(v) or v <= 0 or v > MAX_USD:
        return None
    return v


def _pasted_secret(rest):
    s = str(rest or "").strip()
    if not s:
        return False
    if parse_address(s) or parse_amount(s) is not None:
        return False
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("first buy strict secret check failed: %s\n" % type(e).__name__)
    try:
        import dm_secret_guard
        return bool(dm_secret_guard._last_resort(s))
    except Exception:  # noqa: BLE001
        return len(s.split()) >= 12


def run_secret_refusal(B, msg, private):
    GB.delete(B, msg, private, "first_buy_secret_paste")
    B.log("first_buy_secret_refused", private=private)
    GB.send(B, msg, "\U0001F6D1 STOP. That looks like a seed phrase or private key. I deleted it if I could. "
            "Never share it with anyone, not even a bot, and never type it into a website to \"buy\" or \"claim\". "
            "If you pasted it anywhere online, move your funds to a new wallet. The Safe First Buy guide never needs it.",
            private, "first_buy_secret_warning")
    return True


# ---------------- network ----------------
class _SameHostRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new = urllib.parse.urlparse(newurl)
        if new.scheme != "https" or new.hostname not in ALLOWED_HOSTS:
            raise urllib.error.URLError("redirect to another host refused")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_OPENER = urllib.request.build_opener(_SameHostRedirects)


def get_json(url, deadline=None):
    host = urllib.parse.urlparse(url).hostname
    if host not in ALLOWED_HOSTS:
        return None
    if GET_IMPL is not None:
        try:
            return GET_IMPL(url)
        except Exception:  # noqa: BLE001
            return None
    for i in range(2):
        timeout = GET_TIMEOUT
        if deadline is not None:
            left = deadline - time.monotonic()
            if left <= 0.5:
                return None
            timeout = min(timeout, left)
        try:
            req = urllib.request.Request(url, headers={k: v for k, v in UA.items() if k != "Content-Type"})  # noqa: S310  # nosec B310 - host checked against ALLOWED_HOSTS above
            with _OPENER.open(req, timeout=timeout) as r:  # noqa: S310  # nosec B310 - fixed https API hosts, same-host redirects only
                return json.loads(r.read(MAX_BYTES))
        except urllib.error.HTTPError as e:
            if e.code == 429:
                SLEEP(1.5 * (i + 1))
                continue
            return None
        except Exception:  # noqa: BLE001
            SLEEP(0.8)
    return None


def rpc(method, params, tries=3, deadline=None):
    """Public Solana RPC. Returns result, or raises RuntimeError. deadline (time.monotonic()) caps the total time."""
    last = None
    for i in range(tries):
        timeout = RPC_TIMEOUT
        if deadline is not None:
            left = deadline - time.monotonic()
            if left <= 0.5:
                last = last or "deadline"
                break
            timeout = min(timeout, left)
        try:
            payload = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
            if RPC_IMPL is not None:
                d = RPC_IMPL(SOL_RPC, payload)
            else:
                req = urllib.request.Request(SOL_RPC, json.dumps(payload).encode(), UA)
                with _OPENER.open(req, timeout=timeout) as r:  # noqa: S310  # nosec B310 - fixed https RPC host
                    d = json.loads(r.read(MAX_BYTES))
            if isinstance(d, dict) and "result" in d:
                return d["result"]
            last = "rpc error"
        except Exception as e:  # noqa: BLE001
            last = type(e).__name__
        if i + 1 < tries and (deadline is None or deadline - time.monotonic() > 1.0 * (i + 1) + 0.5):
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
        return max(0.0, min(3600.0, float(cfg().get("cache_seconds", 120))))
    except (TypeError, ValueError):
        return 120.0


def _fresh_locked(refresh):
    c = _CACHE["market"]
    return c is not None and not refresh and CLOCK() - _CACHE["t"] < _cache_ttl()


def cached_market(max_age=STALE_MAX_AGE):
    """The last cached market if it is younger than max_age, else None. Never touches the network."""
    with _LOCK:
        c = _CACHE["market"]
        if c is None or CLOCK() - _CACHE["t"] > max_age:
            return None
        out = dict(c)
        out["cache_age"] = max(0.0, CLOCK() - _CACHE["t"])
        if out["cache_age"] > _cache_ttl():   # fix check M3: older than the cache TTL is never shown as live
            out["stale"] = True
        return out


def _backoff_result_locked():
    """fix check M4: during the backoff after a failed fetch, the last good numbers (marked stale) or an empty market."""
    c = _CACHE["market"]
    if c is not None and CLOCK() - _CACHE["t"] <= STALE_MAX_AGE and             any(c.get(k) is not None for k in ("price_usd", "liquidity_usd")):
        out = dict(c)
        out["cache_age"] = max(0.0, CLOCK() - _CACHE["t"])
        if out["cache_age"] > _cache_ttl():
            out["stale"] = True
        return out
    out = {k: None for k in ("price_usd", "liquidity_usd", "pool", "pool_name", "quote_symbol", "quote_mint",
                             "quote_price_usd", "sol_price_usd", "fee_pct", "paused", "pay_in_quote", "price_change_h24")}
    out.update({"ca": official_ca(), "sources": [], "unavailable": True})
    return out


def market(refresh=False):
    """Live $CCAT market facts. Every field may be None when its source is unavailable.
    Only one live fetch runs at a time; a caller that waited gets the result of the fetch it waited for."""
    with _LOCK:
        if _fresh_locked(refresh):
            return dict(_CACHE["market"])
        if CLOCK() - _FAIL["t"] < FAIL_BACKOFF:   # fix check M4: a fetch just failed; don't pile up 12 s retries
            return _backoff_result_locked()
        started = CLOCK()
    with _FETCH_LOCK:
        with _LOCK:
            if _fresh_locked(refresh) or (refresh and _CACHE["market"] is not None and _CACHE["t"] >= started):
                return dict(_CACHE["market"])
            if _FAIL["t"] >= started:   # the fetch we waited for failed: reuse its (stale / empty) result
                return _backoff_result_locked()
        return _market_fetch()


def _market_fetch():
    deadline = time.monotonic() + MARKET_BUDGET
    ca = official_ca()
    out = {"ca": ca, "price_usd": None, "liquidity_usd": None, "pool": None, "pool_name": None,
           "quote_symbol": None, "quote_mint": None, "quote_price_usd": None, "sol_price_usd": None,
           "fee_pct": None, "paused": None, "pay_in_quote": None, "price_change_h24": None, "sources": []}
    pools = get_json(GT_POOLS % ca, deadline)
    best = None
    for p in ((pools or {}).get("data") or []) if isinstance(pools, dict) else []:
        a = p.get("attributes") or {}
        rel = p.get("relationships") or {}
        base = (((rel.get("base_token") or {}).get("data") or {}).get("id") or "")
        liq = _num(a.get("reserve_in_usd")) or 0.0
        if not base.endswith(ca):   # L2: skip pools with no base token, or where $CCAT is the quote token
            continue
        if best is None or liq > best[0]:
            best = (liq, a, rel)
    if best is not None:
        _liq, a, rel = best
        out["pool"] = a.get("address")
        out["pool_name"] = a.get("name")
        out["price_usd"] = _num(a.get("base_token_price_usd"))
        out["liquidity_usd"] = _num(a.get("reserve_in_usd"))
        out["price_change_h24"] = _num((a.get("price_change_percentage") or {}).get("h24"))
        q = (((rel.get("quote_token") or {}).get("data") or {}).get("id") or "")
        if q.startswith("solana_") and valid_address(q[len("solana_"):]):   # L2: only a valid mint
            out["quote_mint"] = q[len("solana_"):]
        name = str(a.get("name") or "")
        if "/" in name:
            out["quote_symbol"] = name.split("/", 1)[1].strip().split(" ")[0][:12] or None
        out["sources"].append("GeckoTerminal")
    ember = get_json(EMBER % ca, deadline)
    mk = (ember or {}).get("market") if isinstance(ember, dict) else None
    ember_pool = str((mk or {}).get("pool") or (mk or {}).get("poolAddress") or "") if isinstance(mk, dict) else ""
    ember_quote = str((mk or {}).get("quoteMint") or "") if isinstance(mk, dict) else ""
    same_market = best is None or (
        (not ember_pool or ember_pool == out["pool"]) and (not ember_quote or ember_quote == out["quote_mint"]))
    if isinstance(mk, dict) and mk.get("mint") == ca and not same_market:
        # fix check M5: EmberCurve describes a different market than the deepest pool; don't mix its fee / pay token
        # into this pool's numbers. Keep GeckoTerminal's pair and show the fee as unavailable.
        out["ember_other_market"] = str(mk.get("quoteTicker") or "")[:12] or "another token"
        out["sources"].append("EmberCurve (other market)")
    if isinstance(mk, dict) and mk.get("mint") == ca and same_market:
        if mk.get("quoteTicker"):
            out["quote_symbol"] = str(mk.get("quoteTicker"))[:12]
        if mk.get("quoteMint") and valid_address(str(mk.get("quoteMint"))):
            out["quote_mint"] = str(mk.get("quoteMint"))
        fee = _num(mk.get("feeBps"))
        if fee is not None and 0 <= fee <= 5000:
            out["fee_pct"] = fee / 100.0
        if isinstance(mk.get("paused"), bool):
            out["paused"] = mk.get("paused")
        if isinstance(mk.get("payInQuote"), bool):   # L3
            out["pay_in_quote"] = mk.get("payInQuote")
        out["sources"].append("EmberCurve")
    ids = [WSOL] + ([out["quote_mint"]] if out["quote_mint"] and out["quote_mint"] != WSOL else [])
    prices = get_json(JUP_PRICE + ",".join(urllib.parse.quote(i, safe="") for i in ids), deadline)   # L2
    if isinstance(prices, dict):
        out["sol_price_usd"] = _num((prices.get(WSOL) or {}).get("usdPrice"))
        if out["quote_mint"] and out["quote_mint"] != WSOL:
            out["quote_price_usd"] = _num((prices.get(out["quote_mint"]) or {}).get("usdPrice"))
        elif out["quote_mint"] == WSOL:
            out["quote_price_usd"] = out["sol_price_usd"]
        out["sources"].append("Jupiter")
    got_market = any(out.get(k) is not None for k in ("price_usd", "liquidity_usd", "quote_symbol", "fee_pct"))
    with _LOCK:
        old = _CACHE["market"]
        if best is None or out.get("price_usd") is None:
            _FAIL["t"] = CLOCK()   # fix check M4: price source failed; back off before the next live attempt
        old_ok = old is not None and CLOCK() - _CACHE["t"] <= STALE_MAX_AGE and old.get("price_usd") is not None
        if out.get("price_usd") is None and old_ok and (best is None or out.get("pool") == old.get("pool")):
            # fix check L2 / round 2: the price source failed (or gave no price) but something else answered: keep the
            # last good pool numbers (marked stale); the good cache is never replaced by a priceless result.
            merged = dict(out)
            for k in ("price_usd", "liquidity_usd", "pool", "pool_name", "price_change_h24"):
                merged[k] = old.get(k)
            if merged.get("quote_mint") != old.get("quote_mint") and "EmberCurve" in out.get("sources", []):
                # round 2 M2: EmberCurve describes another market than the cached pool - don't mix them
                for k in ("fee_pct", "paused", "pay_in_quote"):
                    merged[k] = None
                merged["ember_other_market"] = merged.get("quote_symbol") or "another token"
                merged["quote_mint"] = old.get("quote_mint")
                merged["quote_symbol"] = old.get("quote_symbol")
                merged["quote_price_usd"] = old.get("quote_price_usd")
            merged["stale"] = True
            merged["cache_age"] = max(0.0, CLOCK() - _CACHE["t"])
            return merged
        if not got_market and old is not None and CLOCK() - _CACHE["t"] <= STALE_MAX_AGE and \
                any(old.get(k) is not None for k in ("price_usd", "liquidity_usd", "quote_symbol", "fee_pct")):
            # M1 cached fallback: the live sources failed, so keep and show the last good numbers (marked stale)
            stale = dict(old)
            stale["stale"] = True
            stale["cache_age"] = max(0.0, CLOCK() - _CACHE["t"])
            return stale
        if out.get("price_usd") is None:
            return out   # round 2 L2: an empty / priceless result is never stored or timestamped as a successful fetch
        _CACHE["market"] = dict(out)
        _CACHE["t"] = CLOCK()
    return out


def estimate(usd, mk):
    """Rough buy estimate. Returns dict with tokens, fee_usd, impact_pct, after_usd, share_pct (all may be None)."""
    price = mk.get("price_usd")
    fee_pct = mk.get("fee_pct")
    liq = mk.get("liquidity_usd")
    res = {"usd": usd, "tokens": None, "fee_usd": None, "impact_pct": None, "after_usd": None, "share_pct": None}
    if fee_pct is not None:
        res["fee_usd"] = usd * fee_pct / 100.0
    spend = usd - (res["fee_usd"] or 0.0)
    if liq and liq > 0:
        side = liq / 2.0   # rough: about half the pool's liquidity sits on the side you pay with
        res["impact_pct"] = spend / (side + spend) * 100.0
        res["share_pct"] = usd / liq * 100.0
    if price and price > 0:
        tokens = spend / price
        if res["impact_pct"] is not None:
            tokens *= (1.0 - res["impact_pct"] / 100.0)
        res["tokens"] = tokens
    return res


def _amount_of(ta):
    ta = ta if isinstance(ta, dict) else {}
    amt = _num(ta.get("uiAmountString"))
    if amt is None:
        try:
            amt = float(ta.get("amount") or 0) / (10 ** int(ta.get("decimals") or 0))
        except (TypeError, ValueError, ZeroDivisionError):
            amt = 0.0
    return amt


def _token_account(addr, pinfo, ca, deadline=None):
    """M2: the pasted address is a token account (e.g. from Solscan). Report what it holds and resolve its owner."""
    mint = str(pinfo.get("mint") or "")
    holder = str(pinfo.get("owner") or "")
    out = {"kind": "token_account", "address": addr, "mint": mint, "official": mint == ca,
           "amount": _amount_of(pinfo.get("tokenAmount")), "owner": holder if valid_address(holder) else None,
           "owner_ccat": None}
    if out["owner"] and not out["official"]:
        # the token account holds something else; still check whether its owner wallet holds official $CCAT
        try:
            w = _wallet_ccat(out["owner"], ca, deadline)
            out["owner_ccat"] = w
        except Exception as e:  # noqa: BLE001
            sys.stderr.write("first buy owner check failed: %s\n" % type(e).__name__)
    return out


def _wallet_ccat(addr, ca, deadline=None):
    total = 0.0
    accs = rpc("getTokenAccountsByOwner", [addr, {"mint": ca}, {"encoding": "jsonParsed"}], deadline=deadline)
    for a in ((accs or {}).get("value") or []) if isinstance(accs, dict) else []:
        try:
            total += _amount_of(a["account"]["data"]["parsed"]["info"]["tokenAmount"])
        except Exception as e:  # noqa: BLE001
            sys.stderr.write("first buy token account parse failed: %s\n" % type(e).__name__)
    return total


def check_address(addr):
    """Read-only. Returns dict: kind = 'official_mint' | 'other_mint' | 'wallet' | 'token_account' | 'not_wallet',
    plus balances."""
    ca = official_ca()
    if addr == ca:   # L1: needs no network, so it still answers when RPC is down
        return {"kind": "official_mint", "address": addr}
    dl = time.monotonic() + WALLET_BUDGET   # fix check L4: one overall time limit for the whole check
    info = rpc("getAccountInfo", [addr, {"encoding": "jsonParsed"}], deadline=dl)
    val = (info or {}).get("value") if isinstance(info, dict) else None
    if isinstance(val, dict):
        owner = val.get("owner")
        data = val.get("data")
        parsed = data.get("parsed") if isinstance(data, dict) else None
        if owner in TOKEN_PROGRAMS and isinstance(parsed, dict) and parsed.get("type") == "mint":
            return {"kind": "other_mint", "address": addr}
        if owner in TOKEN_PROGRAMS and isinstance(parsed, dict) and parsed.get("type") == "account":
            return _token_account(addr, parsed.get("info") or {}, ca, dl)
        if owner in TOKEN_PROGRAMS:
            return {"kind": "not_wallet", "address": addr, "what": "token"}
        if owner != SYSTEM_PROGRAM:
            # M2: a pool, program or other non-wallet account is not a wallet
            return {"kind": "not_wallet", "address": addr, "what": "other"}
    out = {"kind": "wallet", "address": addr, "ccat": 0.0, "ccat_accounts": 0, "sol": None,
           "exists": isinstance(val, dict)}
    lamports = (info or {}).get("value") if isinstance(info, dict) else None
    if isinstance(lamports, dict):
        out["sol"] = (lamports.get("lamports") or 0) / 1e9
    elif lamports is None:
        out["sol"] = 0.0
    accs = rpc("getTokenAccountsByOwner", [addr, {"mint": ca}, {"encoding": "jsonParsed"}], deadline=dl)
    total = 0.0
    n = 0
    for a in ((accs or {}).get("value") or []) if isinstance(accs, dict) else []:
        try:
            ta = a["account"]["data"]["parsed"]["info"]["tokenAmount"]
            amt = _num(ta.get("uiAmountString"))
            if amt is None:
                amt = float(ta.get("amount") or 0) / (10 ** int(ta.get("decimals") or 0))
            total += amt
            n += 1
        except Exception as e:  # noqa: BLE001
            sys.stderr.write("first buy token account parse failed: %s\n" % type(e).__name__)
            continue
    out["ccat"] = total
    out["ccat_accounts"] = n
    return out


# ---------------- formatting ----------------
def fmt_usd(x, digits=2):
    if x is None:
        return "unavailable"
    if abs(x) >= 1000:
        return "$%s" % format(x, ",.%df" % digits)
    return "$%s" % format(x, ".%df" % digits)


def fmt_price(x):
    if x is None:
        return "unavailable"
    if x >= 1:
        return "$%s" % format(x, ",.2f")
    return "$%.10f" % x if x < 0.0001 else "$%.6f" % x


def fmt_tokens(x):
    if x is None:
        return "unavailable"
    if x >= 1000:
        return format(x, ",.0f")
    if x >= 1:
        return format(x, ",.2f")
    if x <= 0:
        return "0"   # fix check L3: was "0."
    if x < 0.000001:
        return "<0.000001"
    return format(x, ".6f").rstrip("0").rstrip(".")


def fmt_pct(x):
    return "unavailable" if x is None else "%.2f%%" % x


def short(addr):
    return addr[:4] + "\u2026" + addr[-4:] if addr and len(addr) > 10 else str(addr)


def _btn(text, data):
    return {"text": text, "callback_data": CALLBACK_PREFIX + data}


def _copy(text, value):
    return {"text": text, "copy_text": {"text": value}}


def _nav(step):
    row = []
    if step > 1:
        row.append(_btn("\u2B05\uFE0F Back", "s%d" % (step - 1)))
    row.append(_btn("\U0001F3E0 Start", "home"))
    if step < TOTAL:
        row.append(_btn("Next \u27A1\uFE0F", "s%d" % (step + 1)))
    return row


def _head(step, title):
    return "%s Safe First Buy of $CCAT \u00B7 Step %d of %d\n%s" % (ICON, step, TOTAL, title)


# ---------------- screens ----------------
def home_screen():
    lines = [
        ICON + " Safe First Buy of $CCAT", "",
        "A step-by-step guide for buying $CCAT for the first time, so you don't get caught by a copycat coin, "
        "a fake site or a bad price.", "",
        "6 short steps:",
        "1\uFE0F\u20E3 Get the real contract address",
        "2\uFE0F\u20E3 Open the $CCAT trading page",
        "3\uFE0F\u20E3 Know what you pay with",
        "4\uFE0F\u20E3 Pick an amount and see a rough estimate",
        "5\uFE0F\u20E3 Check everything before you confirm",
        "6\uFE0F\u20E3 After you buy, check your wallet", "",
        "\U0001F512 I never ask you to connect a wallet, and never ask for a seed phrase or private key. "
        "You can also paste a dollar amount, a contract address, or a PUBLIC wallet address here.", "",
        FOOTER,
    ]
    kb = {"inline_keyboard": [
        [_btn("\u25B6\uFE0F Start: Step 1", "start")],
        [_btn("\U0001F4B5 Estimate an amount", "amt"), _btn("\u2705 Check after buying", "check")],
    ]}
    return "\n".join(lines), kb


def step1():
    ca = official_ca()
    lines = [_head(1, "\U0001F4CC Get the real contract address"), "",
             "\u2705 Official $CCAT contract address (Solana):", ca, "",
             "\u26A0\uFE0F Copycats use the same ticker, name and cat picture. Only the full contract address (CA) is "
             "unique. Match every character, not just the first and last few.", "",
             "Only take the CA from this bot (/ca), the pinned post in the group, or " + SITE_URL + ". "
             "Never from a DM, a reply, or a search result ad.", "",
             FOOTER]
    kb = {"inline_keyboard": [[_copy("\U0001F4CB Copy the official CA", ca)], _nav(1)]}
    return "\n".join(lines), kb


RETIRED_NOTICE = ("\u26A0\uFE0F Note: EmberCurve has retired $CCAT, so this page may show a \"Retired\" notice. "
                  "$CCAT can still trade on chain. Whatever page you use, always match the official contract "
                  "address from Step 1, every character.")


def step2():
    url = official_buy_url()
    lines = [_head(2, "\U0001F517 Open the $CCAT trading page"), "",
             "The EmberCurve page for $CCAT:", url, "",
             RETIRED_NOTICE, "",
             "\u2022 Type or tap the link from here, /ca, or " + SITE_URL + ". Don't use links from DMs or ads.",
             "\u2022 Check the address bar shows embercurve.fun and the page shows the official CA from Step 1.",
             "\u2022 A real site never asks for your seed phrase or private key. Connecting a wallet only shares your "
             "PUBLIC address.",
             "\u2022 Admins never DM first. Anyone who DMs you offering to \"help you buy\" is an impersonator.", "",
             FOOTER]
    kb = {"inline_keyboard": [[{"text": "\U0001F4C8 EmberCurve page for $CCAT", "url": url}], _nav(2)]}
    return "\n".join(lines), kb


def step3(mk):
    q = mk.get("quote_symbol")
    lines = [_head(3, "\U0001F4B1 Know what you pay with"), ""]
    if q and q.upper() != "SOL":
        lines += ["\u26A0\uFE0F $CCAT's main pool is paired with %s, not SOL. That means the pool prices $CCAT in %s, "
                  "so the trading page %s." % (q, q, ("asks you to pay with %s" % q) if mk.get("pay_in_quote") is True
                                               else ("may ask you to pay with %s" % q)),
                  "Check which token the page says you are paying with before you confirm. If you need %s first, "
                  "only get it through a well-known exchange or swap, never from a DM link." % q, ""]
    elif q:
        lines += ["$CCAT's main pool is paired with SOL.", ""]
    else:
        lines += ["I couldn't read which token $CCAT is paired with right now. Check which token the trading page "
                  "says you are paying with before you confirm.", ""]
    lines += ["Live numbers:"]
    lines.append("\u2022 $CCAT price: " + fmt_price(mk.get("price_usd")))
    if q:
        lines.append("\u2022 %s price: %s" % (q, fmt_usd(mk.get("quote_price_usd")) if mk.get("quote_price_usd") else "unavailable"))
    lines.append("\u2022 SOL price: " + (fmt_usd(mk.get("sol_price_usd")) if mk.get("sol_price_usd") else "unavailable"))
    lines.append("\u2022 Pool liquidity: " + fmt_usd(mk.get("liquidity_usd"), 0))
    lines.append("\u2022 Trading fee: " + fmt_pct(mk.get("fee_pct")))
    if mk.get("paused") is True:
        lines += ["", "\u23F8\uFE0F The EmberCurve page marks this market as paused. EmberCurve has retired $CCAT, so it "
                  "may not reopen there. Never send funds to anyone who says they can get around this."]
    lines += _other_market_note(mk)
    lines += _stale_note(mk)
    lines += ["", "\U0001F4A1 Keep a little extra SOL in your wallet. Solana fees are paid in SOL, and the first time "
              "you hold a new token a small deposit (about %s SOL) opens its token account. That deposit comes back "
              "if you later close the empty token account." % ("%.3f" % TOKEN_ACCOUNT_SOL), "",
              FOOTER]
    kb = {"inline_keyboard": [[_btn("\U0001F504 Refresh live numbers", "refresh")], _nav(3)]}
    return "\n".join(lines), kb


def amount_screen():
    lines = [_head(4, "\U0001F4B5 Pick an amount"), "",
             "Tap an amount, or type a dollar amount here (for example 25 or $25).", "",
             "Only spend what you can afford to lose. Prices can drop a lot.", "", FOOTER]
    row = [_btn("$%d" % a, "a%d" % a) for a in PRESET_AMOUNTS]
    kb = {"inline_keyboard": [row[:2], row[2:], [_btn("\u2328\uFE0F Type my own amount", "custom")], _nav(4)]}
    return "\n".join(lines), kb


def estimate_screen(usd, mk):
    e = estimate(usd, mk)
    lines = [_head(4, "\U0001F4B5 Rough estimate for " + fmt_usd(usd)), ""]
    if e["tokens"] is not None:
        lines.append("About %s $CCAT at the live price of %s." % (fmt_tokens(e["tokens"]), fmt_price(mk.get("price_usd"))))
    else:
        lines.append("The live $CCAT price is unavailable right now, so I can't estimate how many you'd get.")
    lines.append("")
    lines.append("\u2022 Trading fee: %s%s" % (fmt_pct(mk.get("fee_pct")),
                                              " (about %s)" % fmt_usd(e["fee_usd"]) if e["fee_usd"] is not None else ""))
    lines.append("\u2022 Rough price impact: " + fmt_pct(e["impact_pct"]))
    lines.append("\u2022 Pool liquidity: " + fmt_usd(mk.get("liquidity_usd"), 0))
    if e["share_pct"] is not None and e["share_pct"] >= 5:
        lines += ["", "\u26A0\uFE0F This amount is about %.0f%% of the pool's liquidity. A buy that big moves the price "
                  "against you. Consider a smaller amount, or split it into smaller buys." % e["share_pct"]]
    elif e["impact_pct"] is not None and e["impact_pct"] >= 3:
        lines += ["", "\u26A0\uFE0F The price impact is noticeable. A smaller amount gets a better average price."]
    lines += _other_market_note(mk)
    lines += _stale_note(mk)
    lines += ["", "This is a rough estimate from public pool data, not a quote. The trading page shows the real "
              "amount before you confirm. Price impact is the gap between the current price and the average price "
              "your buy gets. Slippage is the most the price may move before your swap fails.", "", FOOTER]
    kb = {"inline_keyboard": [[_btn("$%d" % a, "a%d" % a) for a in PRESET_AMOUNTS],
                              [_btn("\u2328\uFE0F Another amount", "custom")], _nav(4)]}
    return "\n".join(lines), kb


def step5():
    ca = official_ca()
    lines = [_head(5, "\u2705 Check everything before you confirm"), "",
             "\u2610 The token's contract address matches the official CA, every character:",
             ca,
             "\u2610 If you use the EmberCurve page, you opened it from this bot, /ca or " + SITE_URL + ", and you"
             " know EmberCurve has retired $CCAT.",
             "\u2610 You know which token you are paying with, and the amount is what you meant.",
             "\u2610 Slippage is sensible (often around 1 to 3% for a small buy) and price impact is small.",
             "\u2610 Your wallet shows a swap, not a request to give someone control of your tokens or wallet.",
             "\u2610 Nobody is rushing you, and nobody asked for your seed phrase.", "",
             "If anything looks different, stop and ask in the group first.", "", FOOTER]
    kb = {"inline_keyboard": [[_copy("\U0001F4CB Copy the official CA", ca)], _nav(5)]}
    return "\n".join(lines), kb


def step6():
    lines = [_head(6, "\U0001F50E After you buy, check it"), "",
             "Paste your PUBLIC wallet address (or a Solscan account link). I'll check that it holds the OFFICIAL "
             "$CCAT, and show your SOL balance.", "",
             "You can also paste a contract address to see whether it is the official $CCAT or a copycat.", "",
             "\U0001F512 Public address only. Never paste a seed phrase or private key.", "", FOOTER]
    kb = {"inline_keyboard": [_nav(6)]}
    return "\n".join(lines), kb


def result_screen(res, mk):
    ca = official_ca()
    kind = res.get("kind")
    addr = res.get("address") or ""
    if kind == "official_mint":
        lines = ["\u2705 That is the OFFICIAL $CCAT contract address.", "", addr]
    elif kind == "token_account":
        amt = res.get("amount") or 0.0
        owner = res.get("owner")
        if res.get("official"):
            lines = ["\U0001F4E6 That is a $CCAT TOKEN ACCOUNT, not a wallet address.", "",
                     "It holds %s of the OFFICIAL $CCAT." % fmt_tokens(amt)]
            price = mk.get("price_usd") if mk else None
            if price and amt > 0:
                lines.append("Worth about %s at the live price of %s." % (fmt_usd(amt * price), fmt_price(price)))
        else:
            lines = ["\U0001F4E6 That is a TOKEN ACCOUNT, not a wallet address.", "",
                     "It holds %s of a different token (mint %s), not the official $CCAT." % (
                         fmt_tokens(amt), short(res.get("mint") or "?"))]
        lines += ["", "A token account is the small account inside a wallet that stores one token. Solscan shows "
                  "token accounts too, so it's easy to copy one by mistake."]
        if owner:
            lines += ["", "It belongs to this wallet:", owner]
            oc = res.get("owner_ccat")
            if not res.get("official") and oc is not None:
                if oc > 0:
                    lines.append("\u2705 That wallet holds %s of the OFFICIAL $CCAT." % fmt_tokens(oc))
                else:
                    lines.append("\u2753 I found no OFFICIAL $CCAT in that wallet.")
            lines += ["", "To check the whole wallet, paste that wallet address."]
    elif kind == "not_wallet":
        lines = ["\u2753 That address is not a wallet address, so I can't check it for $CCAT.", "",
                 "You pasted: " + addr, "",
                 "It looks like a %s. Paste your own PUBLIC wallet address instead (the one your wallet app shows "
                 "under Receive, or the address at the top of your Solscan page)." % (
                     "token program account" if res.get("what") == "token" else
                     "program, pool or other account")]
    elif kind == "other_mint":
        lines = ["\u26A0\uFE0F That is a token contract, but it is NOT the official $CCAT.", "",
                 "You pasted: " + addr, "Official $CCAT: " + ca, "",
                 "Copycats reuse the CCAT name and picture. Don't buy a token unless its full address matches."]
    else:
        ccat = res.get("ccat") or 0.0
        lines = ["\U0001F50E Wallet check \u00B7 " + short(addr), ""]
        if ccat > 0:
            lines.append("\u2705 This wallet holds %s of the OFFICIAL $CCAT." % fmt_tokens(ccat))
            price = mk.get("price_usd") if mk else None
            if price:
                lines.append("Worth about %s at the live price of %s." % (fmt_usd(ccat * price), fmt_price(price)))
        else:
            lines.append("\u2753 I found no OFFICIAL $CCAT in this wallet.")
            lines.append("If you just bought, wait a minute and check again. If you bought a token called CCAT that "
                         "doesn't show here, it may be a copycat. Compare its contract address with the official one:")
            lines.append(ca)
        sol = res.get("sol")
        if sol is not None:
            lines.append("")
            lines.append("SOL balance: %.4f SOL" % sol)
            if sol < 0.005:
                lines.append("\u26A0\uFE0F That is very little SOL. Keep a little SOL for fees so you can move or sell later.")
        lines += ["", "Tip: you can see every transaction in this wallet on Solscan: https://solscan.io/account/" + addr]
    lines += ["", FOOTER]
    kb = {"inline_keyboard": [[_btn("\U0001F50E Check another", "check"), _btn("\U0001F4B5 Estimate an amount", "amt")],
                              [_btn("\u2B05\uFE0F Back to Step 6", "s6"), _btn("\U0001F3E0 Start", "home")]]}
    return "\n".join(lines), kb


def _other_market_note(mk):
    o = (mk or {}).get("ember_other_market")
    if not o:
        return []
    return ["", "\u2139\uFE0F The EmberCurve page uses a different market (paired with %s) than the pool these numbers "
            "come from, so its fee isn't shown here. Check the fee and the token you pay with on the page itself." % o]


def _stale_note(mk):
    if not mk or not mk.get("stale"):
        return []
    age = mk.get("cache_age") or 0
    return ["", "\u2139\uFE0F Live data isn't answering right now, so these are the last numbers I loaded, about %d "
            "minute%s ago." % (max(1, int(round(age / 60.0))), "" if int(round(age / 60.0)) == 1 else "s")]


def loading_screen(step):
    return (_head(step, "\u23F3 Loading live numbers\u2026") + "\n\nThis usually takes a few seconds.\n\n" + FOOTER,
            {"inline_keyboard": [[_btn("\U0001F3E0 Start", "home")]]})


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
        return dict(s) if s else {"expect": None, "amount": None}


def set_state(uid, **kw):
    with _LOCK:
        s = _STATE.setdefault(int(uid), {"expect": None, "amount": None})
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
        sys.stderr.write("first buy wait failed: %s\n" % type(e).__name__)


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
        sys.stderr.write("first buy privilege check failed: %s\n" % type(e).__name__)
    return COOL.hit("u:%s" % uid, cd)


def run(B, msg, rest, private):
    """/firstbuy [amount | address], /buyccat, /start firstbuy, the menu button, or a pasted reply."""
    frm = msg.get("from") or {}
    if not allowed(B, frm):
        return False
    rest = (rest or "").strip()
    if rest and _pasted_secret(rest):
        return run_secret_refusal(B, msg, private)
    if not private:
        markup = {"inline_keyboard": [[{"text": ICON + " Open Safe First Buy", "url": deep_link()}]]}
        GB.send(B, msg, ICON + " Tap below to open the Safe First Buy of $CCAT guide in a private chat with me.",
                False, "command:/firstbuy:group", markup=markup)
        return True
    uid = frm.get("id")
    if not uid:
        return False
    chat_id = (msg.get("chat") or {}).get("id") or uid
    if not rest:
        text, kb = home_screen()
        set_state(uid, expect=None)
        B.send(text, "private:/firstbuy", chat_id=chat_id, reply_markup=kb)
        _wait(uid)
        return True
    amt = parse_amount(rest)
    addr = None if amt is not None else parse_address(rest)
    expect = state(uid).get("expect")
    if amt is None and addr is None:
        if expect == "amount":
            hint = "Please type a dollar amount, like 25 or $25 (up to $1,000,000)."
        else:
            hint = ("Please send a dollar amount (like 25), a contract address, or ONE PUBLIC wallet address "
                    "(or a Solscan link).")
        B.send(ICON + " " + hint + "\n\nOr tap a button below. /cancel to stop.", "private:/firstbuy:bad",
               chat_id=chat_id, reply_markup=home_screen()[1])
        _wait(uid)
        return True
    if _cooldown(B, msg, uid):
        B.send("One moment, please. Try again in a few seconds.", "private:/firstbuy:cooldown", chat_id=chat_id)
        _wait(uid)
        return True
    if amt is not None:
        set_state(uid, expect=None, amount=amt)
        if not JOBS.try_start(_work_estimate, (B, uid, chat_id, amt), sync=SYNC):
            B.send(ICON + " The guide is busy right now. Please try again in a minute.", "private:/firstbuy:busy",
                   chat_id=chat_id)
        return True
    set_state(uid, expect=None)
    if not JOBS.try_start(_work_check, (B, uid, chat_id, addr), sync=SYNC):
        B.send(ICON + " The guide is busy right now. Please try again in a minute.", "private:/firstbuy:busy",
               chat_id=chat_id)
    return True


def _work_estimate(B, uid, chat_id, usd):
    try:
        mk = market()
    except Exception as e:  # noqa: BLE001
        B.log("first_buy_market_error", error=type(e).__name__)
        mk = {}
    text, kb = estimate_screen(usd, mk)
    B.send(text, "private:/firstbuy:estimate", chat_id=chat_id, reply_markup=kb)
    _wait(uid)


def _work_check(B, uid, chat_id, addr):
    B.send(ICON + " Checking " + short(addr) + " on Solana\u2026", "private:/firstbuy:working", chat_id=chat_id)
    try:
        res = check_address(addr)
    except Exception as e:  # noqa: BLE001
        B.log("first_buy_check_error", error=type(e).__name__)
        B.send("\u26A0\uFE0F I couldn't read Solana right now, so I can't say what this wallet holds. "
               "Please try again in a few minutes.", "private:/firstbuy:rpc_error", chat_id=chat_id,
               reply_markup={"inline_keyboard": [[_btn("\U0001F50E Try again", "check"), _btn("\U0001F3E0 Start", "home")]]})
        _wait(uid)
        return
    mk = None
    if (res.get("kind") == "wallet" and (res.get("ccat") or 0) > 0) or \
            (res.get("kind") == "token_account" and res.get("official") and (res.get("amount") or 0) > 0):
        try:
            mk = market()
        except Exception:  # noqa: BLE001
            mk = None
    text, kb = result_screen(res, mk)
    B.send(text, "private:/firstbuy:result", chat_id=chat_id, reply_markup=kb)
    B.log("first_buy_check_done", kind=res.get("kind"))
    _wait(uid)


def _answer_cb(B, cb, text=None):
    try:
        p = {"callback_query_id": cb.get("id")}
        if text:
            p["text"] = text
        B.act("answerCallbackQuery", "first_buy_tap", **p)
    except Exception:  # noqa: BLE001
        sys.stderr.write("first buy: could not answer tap\n")


def _show(B, cb, text, markup):
    msg = cb.get("message") or {}
    chat_id = (msg.get("chat") or {}).get("id")
    mid = msg.get("message_id")
    if chat_id and mid:
        try:
            res = B.act("editMessageText", "first_buy_screen", chat_id=chat_id, message_id=mid, text=text,
                        reply_markup=markup)
            if res and res.get("ok"):
                return
            if "not modified" in str((res or {}).get("description") or "").lower():
                return
        except Exception as e:  # noqa: BLE001
            sys.stderr.write("first buy edit failed: %s\n" % type(e).__name__)
    B.send(text, "private:firstbuy:screen", chat_id=chat_id, reply_markup=markup)


def _too_fast(uid):
    now = CLOCK()
    with _LOCK:   # L5
        last = _TAP.get(uid, 0)
        _TAP[uid] = now
        if len(_TAP) > 5000:
            _TAP.clear()
    return now - last < 0.6


def _safe_market(refresh=False):
    try:
        return market(refresh=refresh)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("first buy market failed: %s\n" % type(e).__name__)
        return {}


def on_callback(B, cb):
    data = str(cb.get("data") or "")
    frm = cb.get("from") or {}
    uid = frm.get("id")
    m = _CB_RE.match(data)
    if not m or not uid:
        _answer_cb(B, cb, "That button has expired. Type /firstbuy.")
        return True
    if not allowed(B, frm):
        _answer_cb(B, cb, "The Safe First Buy guide is switched off right now.")
        return True
    msg = cb.get("message") or {}
    if (msg.get("chat") or {}).get("type") != "private":
        try:
            B.act("answerCallbackQuery", "first_buy_open_private", callback_query_id=cb.get("id"), url=deep_link())
        except Exception:  # noqa: BLE001
            sys.stderr.write("first buy: could not answer tap\n")
        return True
    if _too_fast(uid):
        _answer_cb(B, cb)
        return True
    _answer_cb(B, cb)
    action = m.group(1)
    chat_id = msg.get("chat")
    chat_id = chat_id.get("id") if isinstance(chat_id, dict) else chat_id
    mid = msg.get("message_id")
    job = None   # (screen, usd, refresh) for screens that need market data
    if action in ("home", "again"):
        set_state(uid, expect=None)
        text, kb = home_screen()
    elif action in ("start", "s1"):
        text, kb = step1()
    elif action == "s2":
        text, kb = step2()
    elif action in ("s3", "refresh"):
        job = ("s3", None, action == "refresh")
    elif action in ("s4", "amt"):
        amt = state(uid).get("amount")
        if action == "s4" and amt:
            job = ("est", amt, False)
        else:
            set_state(uid, expect="amount")
            text, kb = amount_screen()
        _wait(uid)
    elif action.startswith("a") and action[1:].isdigit():
        usd = float(action[1:])
        set_state(uid, expect=None, amount=usd)
        job = ("est", usd, False)
        _wait(uid)
    elif action == "custom":
        set_state(uid, expect="amount")
        text = _head(4, "\U0001F4B5 Type your amount") + "\n\nType a dollar amount, like 25 or $25.\n\n" + FOOTER
        kb = {"inline_keyboard": [[_btn("\u2B05\uFE0F Back", "amt")]]}
        _wait(uid)
    elif action == "s5":
        text, kb = step5()
    elif action in ("s6", "check"):
        set_state(uid, expect="check")
        text, kb = step6()
        _wait(uid)
    else:
        text, kb = home_screen()
    tok = _nav_bump(chat_id, mid)   # fix check M2: any newer tap invalidates a pending worker's screen
    if job is not None:
        _market_tap(B, cb, uid, chat_id, mid, job, msg, tok)
        return True
    _show(B, cb, text, kb)
    return True


def _render_job(job, mk):
    screen, usd, _refresh = job
    return step3(mk) if screen == "s3" else estimate_screen(usd, mk)


def _show_at(B, chat_id, mid, text, markup):
    if chat_id and mid:
        try:
            res = B.act("editMessageText", "first_buy_screen", chat_id=chat_id, message_id=mid, text=text,
                        reply_markup=markup)
            if res and res.get("ok"):
                return
            if "not modified" in str((res or {}).get("description") or "").lower():
                return
        except Exception as e:  # noqa: BLE001
            sys.stderr.write("first buy edit failed: %s\n" % type(e).__name__)
    B.send(text, "private:firstbuy:screen", chat_id=chat_id, reply_markup=markup)


def _privileged(B, frm):
    try:
        return bool(B.is_privileged({"from": frm or {}}))
    except Exception:  # noqa: BLE001
        return False


def _nav_bump(chat_id, mid):
    """fix check M2: every accepted tap on a guide message gets a new navigation token."""
    key = (chat_id, mid)
    with _LOCK:
        if len(_NAV) > 5000:   # round 2 L3: drop only the oldest half; tokens come from a counter that never resets
            for k in list(_NAV)[:2500]:
                _NAV.pop(k, None)
        _NAV_SEQ[0] += 1
        _NAV.pop(key, None)
        _NAV[key] = _NAV_SEQ[0]
        return _NAV[key]


def _nav_current(chat_id, mid, tok):
    with _LOCK:
        return tok is None or _NAV.get((chat_id, mid)) == tok


def _market_tap(B, cb, uid, chat_id, mid, job, msg, tok=None):
    """M1: market-backed taps never fetch on the bot's update thread.
    Fresh cache -> show it right away. Otherwise show the cached numbers (or Loading) and fetch in a JOBS worker.
    Dec 31 2026 fix check: a rejected job never leaves Loading on screen (M1), the Refresh slot is used only when a
    fetch really starts (M1), old numbers are marked stale (M3) and a late worker never overwrites a newer screen (M2)."""
    screen, _usd, refresh = job
    if refresh:
        with _LOCK:
            gap_ok = CLOCK() - _REFRESH["t"] >= REFRESH_GAP
            just_fetched = _CACHE["market"] is not None and CLOCK() - _CACHE["t"] < REFRESH_GAP
        if not gap_ok or just_fetched:
            refresh = False
            job = (screen, _usd, False)
            if just_fetched:
                note = "Live numbers were refreshed less than %d seconds ago, so here are the latest ones I have." \
                    % int(REFRESH_GAP)
            else:
                note = "A refresh was just tried. Here are the latest numbers I have; try Refresh again in a minute."
            c = cached_market()
            if c is not None:
                text, kb = _render_job(job, c)
                _show_at(B, chat_id, mid, note + "\n\n" + text, kb)
                return
    else:
        try:
            if not _privileged(B, cb.get("from")) and COOL.hit("tap:%s" % uid, float(cfg().get("user_cooldown_seconds", 10))):
                c = cached_market()
                if c is not None:
                    text, kb = _render_job(job, c)
                    _show_at(B, chat_id, mid, text, kb)
                    return
        except (TypeError, ValueError):
            pass
    with _LOCK:
        fresh = _fresh_locked(refresh)
        mk = dict(_CACHE["market"]) if fresh else None
    if mk is not None:
        text, kb = _render_job(job, mk)
        _show_at(B, chat_id, mid, text, kb)
        return
    c = cached_market()
    if not SYNC and _nav_current(chat_id, mid, tok):
        # round 2 M1: the interim screen is drawn BEFORE the worker starts, so it can never overwrite the final one
        if c is not None and not refresh:
            text, kb = _render_job(job, c)   # show the cached numbers while the worker refreshes them
        else:
            text, kb = loading_screen(3 if screen == "s3" else 4)
        _show_at(B, chat_id, mid, text, kb)
    if not JOBS.try_start(_work_market_tap, (B, chat_id, mid, job, refresh, tok), sync=SYNC):
        # fix check M1: rejected -> always replace the screen: cached numbers (marked stale) or the busy message
        if c is not None:
            text, kb = _render_job(job, c)
            _show_at(B, chat_id, mid, "The guide is busy, so these are the last numbers I loaded.\n\n" + text, kb)
        else:
            _show_at(B, chat_id, mid, ICON + " The guide is busy right now. Please try again in a minute.",
                     {"inline_keyboard": [[_btn("\U0001F501 Try again", "s3" if screen == "s3" else "s4")],
                                          [_btn("\U0001F3E0 Start", "home")]]})
        return
    if refresh:
        with _LOCK:
            _REFRESH["t"] = CLOCK()   # fix check M1: the Refresh slot is used only once a fetch really starts


def _work_market_tap(B, chat_id, mid, job, refresh, tok=None):
    mk = _safe_market(refresh=refresh)
    if not mk:
        mk = cached_market() or {}
    if not _nav_current(chat_id, mid, tok):
        return   # fix check M2: the user has moved on; don't put them back on this screen
    text, kb = _render_job(job, mk)
    _show_at(B, chat_id, mid, text, kb)
