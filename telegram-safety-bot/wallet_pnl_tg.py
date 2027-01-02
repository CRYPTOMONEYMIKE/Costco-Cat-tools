#!/usr/bin/env python3
"""/walletpnl (alias /walletprofit) Wallet Profit & Loss Tracker for the Costco Cat bot (Dec 30 2026).

A holder pastes ONE PUBLIC Solana wallet address (or a Solscan / Solana Explorer account link) in a private chat.
The bot reads that wallet's public on-chain history (read-only public RPC) and works out, per coin:
  - buys and sells (a coin came in and SOL / USDC / USDT went out, or the reverse)
  - transfers in / out (no payment seen: airdrops, moves between own wallets) -> cost unknown, never counted as profit
  - average-cost basis, realized profit/loss on sells, unrealized profit/loss at today's price
  - a $CCAT section: held, average buy price, break-even price, realized + unrealized
SOL paid is valued in USD with SOL's hourly price at the time of the trade (GeckoTerminal SOL/USDC candles).
Stablecoins count as $1. Network fees paid by the wallet are included in the cost of a buy. Refundable account rent
(deposits) that THIS wallet paid or got back is left out of buys and sells. In a coin-to-coin swap the new coin takes
over the cost of the coin given up (plus any SOL / stablecoin also paid), so nothing is realized until a sale for SOL
or a stablecoin.

Buttons: Summary, $CCAT, All coins, Trade history (paged), How it's calculated, Refresh, Check another wallet.
In a group, /walletpnl only replies with one button that opens the private chat (a wallet's P&L is never shown in the group).
Privacy: nothing is written to disk. Results are cached in memory per Telegram user id for a few minutes so the buttons
work, then dropped. Wallet addresses are never logged.
Config: config.json -> "wallet_pnl": {"mode": "off|admins|public", "user_cooldown_seconds": 15, "max_transactions": 90}.
"""
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from decimal import Decimal, InvalidOperation

import guided_base as GB

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = "walletpnl"
CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 15, "max_transactions": 90, "refresh_cooldown_seconds": 60}
MOD_EXEMPT = False
RUN_ON_OPEN = True
SYNC = False
COMMANDS = ("walletpnl", "walletprofit")
CALLBACK_PREFIX = "wpnl:"
MENU_BUTTON = {"text": "\U0001F4C8 Wallet Profit & Loss", "callback_data": "walletpnl:open"}
ICON = "\U0001F4C8"
NAME = "Wallet Profit & Loss"
NFA = "Estimate only \u00B7 not tax advice \u00B7 NFA \u00B7 DYOR \U0001F431\U0001F6E1\uFE0F"
BOT_USERNAME = "CostcopussycatCCAT_bot"
JOBS = GB.Jobs(max_running=2, max_waiting=4)
COOL = GB.Cooldown()
CLOCK = time.time
SLEEP = time.sleep

SOL_RPCS = ("https://api.mainnet-beta.solana.com",)   # publicnode returns empty history, so it is not a backup
GT = "https://api.geckoterminal.com/api/v2/networks/solana"
JUP_PRICE = "https://lite-api.jup.ag/price/v3?ids="
JUP_SEARCH = "https://lite-api.jup.ag/tokens/v2/search?query="
SOL_USDC_POOL = "Czfq3xZZDmsdGdUyrNLtRhGc47cXcZtLG4crryfu44zE"
WSOL = "So11111111111111111111111111111111111111112"
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
USDT = "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB"
STABLES = {USDC: "USDC", USDT: "USDT"}
FALLBACK_CCAT = "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH"
UA = {"User-Agent": "CostcoCatBot/wallet-pnl (+https://costcocat.com)", "Accept": "application/json",
      "Content-Type": "application/json"}
RPC_IMPL = None    # tests: (url, payload dict) -> parsed JSON (raise for network errors)
GET_IMPL = None    # tests: (url) -> parsed JSON or None
SESSION_TTL = 900
CACHE_TTL = 180
PAGE = 6
MAX_SIG_PAGES = 8
# N2: SOL / stablecoins coming back in a coin-to-coin swap count as proceeds only above this share of the carried cost
SWAP_DUST_SHARE = Decimal("0.02")
SWAP_DUST_USD = Decimal("0.05")
SWAP_DUST_SOL = Decimal("0.0001")    # used when there is no SOL price
OTHER_RENT_MAX_LAMPORTS = 50_000_000   # N6: a wallet-funded account above 0.05 SOL is not treated as rent
# N4: symbol / fallback-price lookups are batched and capped per report
SYMBOL_BATCH = 50
MAX_SYMBOL_COINS = 100
MAX_PRICE_COINS = 200
MAX_GT_FALLBACKS = 10
LOOKUP_BUDGET_S = 25.0
SYM_CACHE_TTL = 6 * 3600
MONO = time.monotonic

_B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_ADDR_RE = re.compile(r"[%s]{32,44}" % _B58)
_LINK_RE = re.compile(
    r"(?i)^(?:https?://)?(?:www\.)?(?:solscan\.io/account|explorer\.solana\.com/address|solana\.fm/address)/"
    r"([%s]{32,44})/?(?:[?#]\S*)?$" % _B58)
_CB_RE = re.compile(r"^wpnl:(sum|ccat|coins|hist|how|refresh|again)(?::(\d{1,3}))?$")


# ---------------- config ----------------
def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            top = json.load(f)
        section = top.get("wallet_pnl") if isinstance(top, dict) else None
        if isinstance(section, dict):
            c.update(section)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("wallet pnl config read failed: %s\n" % type(e).__name__)
    return c


def mode():
    m = str(cfg().get("mode", "off")).lower()
    return m if m in ("off", "admins", "public") else "off"


def is_on():
    return mode() == "public"


def max_transactions():
    try:
        n = int(cfg().get("max_transactions", 90))
    except (TypeError, ValueError):
        n = 90
    return max(10, min(400, n))


def ccat_mint():
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            ca = str(json.load(f).get("contract_address") or "").strip()
        if _ADDR_RE.fullmatch(ca):
            return ca
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("wallet pnl CA read failed: %s\n" % type(e).__name__)
    return FALLBACK_CCAT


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
    return home_text()[0]


def deep_link():
    return "https://t.me/%s?start=%s" % (BOT_USERNAME, KEY)


def redact_for_log(text):
    s = str(text or "").strip()
    m = re.match(r"(?i)^/(walletpnl|walletprofit)(?:@\w+)?(?![A-Za-z0-9_])(.*)$", s, re.S)
    if m and m.group(2).strip():
        return "/" + m.group(1).lower() + " [wallet not logged]"
    # M6: the usual flow is /walletpnl, then the bare address (or account link) as the next DM.
    if s and not s.startswith("/") and parse_input(s)[0]:
        return "[wallet address not logged]"
    return None


def mod_input_ok(rest):
    return False   # group use only ever gets the DM button, so nothing needs a moderation exemption


# ---------------- input ----------------
def _b58_len(s):
    n = 0
    for ch in s:
        n = n * 58 + _B58.index(ch)
    size = (n.bit_length() + 7) // 8
    pad = len(s) - len(s.lstrip("1"))
    return size + pad


def valid_address(s):
    return bool(_ADDR_RE.fullmatch(s or "")) and _b58_len(s) == 32


def parse_input(text):
    """Return (address, None) or (None, reason)."""
    s = str(text or "").strip()
    if not s:
        return None, "empty"
    m = _LINK_RE.match(s)
    if m:
        s = m.group(1)
    elif len(s.split()) != 1:
        return None, "many"
    if not valid_address(s):
        return None, "bad"
    return s, None


def _pasted_secret(rest):
    s = str(rest or "").strip()
    if not s:
        return False
    if parse_input(s)[0]:
        return False
    failed = False   # N5: if any detector is unavailable, fail closed below
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        failed = True
        sys.stderr.write("wallet pnl strict secret check failed: %s\n" % type(e).__name__)
    try:
        import bip39_ratio
        if bip39_ratio.bip39_ratio_secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        failed = True
        sys.stderr.write("wallet pnl bip39 secret check failed: %s\n" % type(e).__name__)
    try:
        import dm_secret_guard
        if dm_secret_guard._last_resort(s):
            return True
    except Exception as e:  # noqa: BLE001
        failed = True
        sys.stderr.write("wallet pnl last-resort secret check failed: %s\n" % type(e).__name__)
    # Dec 30 2026: dm_secret_guard no longer treats a plain 12-word list as a secret. A wallet address is one
    # token, so a paste of 12/15/18/21/24 words that is not an address is treated as a possible seed phrase.
    words = s.split()
    if len(words) in (12, 15, 18, 21, 24) and all(w.isalpha() for w in words):
        return True
    if failed:
        # N5: a detector failed, so refuse anything multiword or key-like rather than treating it as a bad address
        if len(re.findall(r"[A-Za-z]{3,}", s)) >= 12:
            return True
        compact = re.sub(r"[\s,\[\]]", "", s)
        if re.fullmatch(r"(?i)(?:0x)?[0-9a-f]{64,128}", compact) or re.fullmatch(r"[%s]{64,100}" % _B58, compact):
            return True
        if re.fullmatch(r"\[?\s*\d{1,3}(?:\s*,\s*\d{1,3}){31,}\s*\]?", s):
            return True
    return False


def run_secret_refusal(B, msg, private):
    GB.delete(B, msg, private, "wallet_pnl_secret_paste")
    B.log("wallet_pnl_secret_refused", private=private)
    GB.send(B, msg, "\U0001F6D1 STOP. That looks like a seed phrase or private key. I deleted it if I could. "
            "Never share it with anyone, not even a bot. If you pasted it anywhere online, move your funds to a new "
            "wallet. Wallet Profit & Loss only needs a PUBLIC wallet address.", private, "wallet_pnl_secret_warning")
    return True


# ---------------- network ----------------
class DataError(Exception):
    pass


def _rpc_once(url, payload, timeout=25):
    if RPC_IMPL is not None:
        return RPC_IMPL(url, payload)
    req = urllib.request.Request(url, json.dumps(payload).encode(), UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310  # nosec B310 - fixed https RPC hosts
        return json.loads(r.read(30_000_000))


def rpc(method, params, tries=3):
    last = None
    for i in range(tries):
        for url in SOL_RPCS:
            try:
                d = _rpc_once(url, {"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
                if isinstance(d, dict) and "error" in d:
                    err = d.get("error") or {}
                    if method == "getTransaction" and err.get("code") == -32015 and \
                            params[1].get("maxSupportedTransactionVersion") != 0:
                        params = [params[0], dict(params[1], maxSupportedTransactionVersion=0)]
                    last = DataError("rpc error %s" % err.get("code"))
                    continue
                if isinstance(d, dict) and "result" in d:
                    return d["result"]
                last = DataError("bad rpc reply")
            except Exception as e:  # noqa: BLE001
                last = e
        SLEEP(1.2 * (i + 1))
    raise DataError("%s failed: %s" % (method, type(last).__name__))


def get_json(url):
    if GET_IMPL is not None:
        try:
            return GET_IMPL(url)
        except Exception:  # noqa: BLE001
            return None
    for i in range(2):
        try:
            req = urllib.request.Request(url, headers={k: v for k, v in UA.items() if k != "Content-Type"})
            with urllib.request.urlopen(req, timeout=20) as r:  # noqa: S310  # nosec B310 - fixed https API hosts
                return json.loads(r.read(10_000_000))
        except urllib.error.HTTPError as e:
            if e.code == 429:
                SLEEP(2.0 * (i + 1))
                continue
            return None
        except Exception:  # noqa: BLE001
            SLEEP(1.0)
    return None


def _dec(x):
    try:
        d = Decimal(str(x))
        return d if d.is_finite() else None
    except (InvalidOperation, ValueError, TypeError):
        return None


# ---------------- history ----------------
def fetch_signatures(addr, cap):
    """Newest-first successful signatures, up to cap. Returns (sigs, truncated).

    L4: pages are sized to the cap, and truncated is True only when older signatures exist beyond the ones read."""
    out, before, truncated = [], None, False
    limit = max(1, min(1000, cap + 50))
    for _page in range(MAX_SIG_PAGES):
        opts = {"limit": limit}
        if before:
            opts["before"] = before
        res = [x for x in (rpc("getSignaturesForAddress", [addr, opts]) or []) if isinstance(x, dict)]
        full_page = len(res) >= limit
        stop_idx = None
        for i, x in enumerate(res):
            if x.get("err") is None and x.get("signature"):
                out.append(x)
                if len(out) >= cap:
                    stop_idx = i
                    break
        if stop_idx is not None:
            truncated = stop_idx < len(res) - 1 or full_page
            break
        if not full_page or not res:
            break
        before = res[-1].get("signature")
        if not before:
            break
        limit = 1000   # N9: the first page is sized to the cap; later pages (many failed txs) read the maximum
    else:
        truncated = True
    return out[:cap], truncated


def fetch_transactions(sigs):
    def one(s):
        try:
            t = rpc("getTransaction", [s["signature"], {"encoding": "jsonParsed", "maxSupportedTransactionVersion": 1}])
        except DataError:
            t = None
        if not t or not isinstance(t, dict) or not t.get("meta"):
            return None
        t["_sig"] = s["signature"]
        return t

    txs, missing = [], 0
    if len(sigs) > 3 and RPC_IMPL is None:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(3) as ex:
            results = list(ex.map(one, sigs))
    else:
        results = [one(s) for s in sigs]
    for t in results:
        if t is None:
            missing += 1
        else:
            txs.append(t)
    return txs, missing


def _keys(tx):
    ks = ((tx.get("transaction") or {}).get("message") or {}).get("accountKeys") or []
    out = []
    for k in ks:
        out.append(k.get("pubkey") if isinstance(k, dict) else str(k))
    return out


def wallet_changes(tx, wallet):
    """Token deltas (Decimal, ui units) by mint for this wallet, and its SOL delta incl. wSOL (Decimal)."""
    meta = tx.get("meta") or {}
    keys = _keys(tx)
    sol = Decimal(0)
    if wallet in keys:
        i = keys.index(wallet)
        pre, post = meta.get("preBalances") or [], meta.get("postBalances") or []
        if i < len(pre) and i < len(post):
            sol += Decimal(int(post[i]) - int(pre[i])) / Decimal(10 ** 9)
    deltas = {}
    for sign, lab in ((-1, "preTokenBalances"), (1, "postTokenBalances")):
        for b in meta.get(lab) or []:
            if b.get("owner") != wallet:
                continue
            amt = (b.get("uiTokenAmount") or {})
            raw = _dec(amt.get("amount"))
            dec = amt.get("decimals")
            if raw is None or not isinstance(dec, int):
                continue
            v = raw / Decimal(10 ** dec)
            mint = b.get("mint")
            if mint == WSOL:
                sol += sign * v
            else:
                deltas[mint] = deltas.get(mint, Decimal(0)) + sign * v
    deltas = {m: v for m, v in deltas.items() if v != 0}
    return deltas, sol


def _parsed_ixs(tx):
    """(program, type, info) for every parsed top-level and inner instruction."""
    msg = (tx.get("transaction") or {}).get("message") or {}
    raw = list(msg.get("instructions") or [])
    for grp in (tx.get("meta") or {}).get("innerInstructions") or []:
        if isinstance(grp, dict):
            raw.extend(grp.get("instructions") or [])
    out = []
    for ix in raw:
        p = ix.get("parsed") if isinstance(ix, dict) else None
        if isinstance(p, dict) and isinstance(p.get("info"), dict):
            out.append((str(ix.get("program") or ""), str(p.get("type") or ""), p["info"]))
    return out


def _account_flows(tx):
    """N3: {new account: who funded it} and {closed token account: where its lamports went}, from the instructions."""
    funded, closed_to = {}, {}
    for prog, typ, info in _parsed_ixs(tx):
        if prog == "system" and typ in ("createAccount", "createAccountWithSeed"):
            if info.get("newAccount") and info.get("source"):
                funded.setdefault(str(info["newAccount"]), str(info["source"]))
        elif prog == "spl-associated-token-account" and typ in ("create", "createIdempotent"):
            if info.get("account") and info.get("source"):
                funded.setdefault(str(info["account"]), str(info["source"]))
        elif prog.startswith("spl-token") and typ == "closeAccount":
            if info.get("account") and info.get("destination"):
                closed_to[str(info["account"])] = str(info["destination"])
    return funded, closed_to


def rent_flows(tx, wallet):
    """(rent paid, rent refunded) in SOL that THIS wallet paid or got back for accounts opened / closed in tx.

    Token-account rent is a refundable deposit, not a cost (M2), and paying or receiving it is not a buy or sell
    (H2, M1). For wrapped-SOL accounts the wrapped amount is not rent.
    N3: rent counts only when the parsed instructions show this wallet funded the account (createAccount /
    associated-token create) or got the closeAccount lamports. With no such instruction it counts only when this
    wallet is the fee payer. A token balance that disappears is a close only if the account's lamports are gone too.
    N6: rent this wallet paid to open other accounts (someone else's token account, a claim record) is also left out."""
    meta = tx.get("meta") or {}
    pre_b, post_b = meta.get("preBalances") or [], meta.get("postBalances") or []
    keys = _keys(tx)
    signer = bool(keys) and keys[0] == wallet
    funded, closed_to = _account_flows(tx)

    def key_at(i):
        return keys[i] if 0 <= i < len(keys) else None

    def owned(lab):
        out = {}
        for b in meta.get(lab) or []:
            if b.get("owner") == wallet and isinstance(b.get("accountIndex"), int):
                amt = b.get("uiTokenAmount") or {}
                raw = _dec(amt.get("amount")) or Decimal(0)
                wsol = raw if b.get("mint") == WSOL else Decimal(0)
                out[b["accountIndex"]] = wsol
        return out

    pre_acc, post_acc = owned("preTokenBalances"), owned("postTokenBalances")
    paid = refunded = Decimal(0)
    for i, wsol in post_acc.items():
        if i not in pre_acc and i < len(pre_b) and i < len(post_b) and int(pre_b[i]) == 0:
            payer = funded.get(key_at(i))
            if payer == wallet or (payer is None and signer):
                paid += max(Decimal(0), Decimal(int(post_b[i])) - wsol) / Decimal(10 ** 9)
    for i, wsol in pre_acc.items():
        if i >= len(pre_b):
            continue
        lam_after = int(post_b[i]) if i < len(post_b) else 0
        if lam_after != 0:
            continue   # still open (or just changed owner): no refund
        dest = closed_to.get(key_at(i))
        if dest == wallet or (dest is None and signer):
            refunded += max(Decimal(0), Decimal(int(pre_b[i])) - wsol) / Decimal(10 ** 9)
    for acct, payer in funded.items():
        if payer != wallet or acct == wallet or acct not in keys:
            continue
        i = keys.index(acct)
        if i in pre_acc or i in post_acc or i >= len(pre_b) or i >= len(post_b):
            continue
        lam = int(post_b[i])
        if int(pre_b[i]) == 0 and 0 < lam <= OTHER_RENT_MAX_LAMPORTS:
            paid += Decimal(lam) / Decimal(10 ** 9)
    return paid, refunded


def classify(tx, wallet):
    """One event dict or None if the wallet's coins didn't change."""
    meta = tx.get("meta") or {}
    if meta.get("err") is not None:
        return None
    deltas, sol = wallet_changes(tx, wallet)
    coins = {m: v for m, v in deltas.items() if m not in STABLES}
    stables = {m: v for m, v in deltas.items() if m in STABLES}
    if not coins and not stables:
        return None
    keys = _keys(tx)
    signer = bool(keys) and keys[0] == wallet
    fee_sol = Decimal(int(meta.get("fee") or 0)) / Decimal(10 ** 9) if signer else Decimal(0)
    rent_paid, rent_back = rent_flows(tx, wallet)
    # M2: take refundable token-account rent out of the wallet's SOL change
    sol_trade = sol + rent_paid - rent_back
    ev = {"sig": tx.get("_sig"), "time": tx.get("blockTime") or 0, "coins": coins, "sol": sol_trade,
          "stables": stables, "signer": signer, "fee_sol": fee_sol, "rent_paid": rent_paid, "rent_back": rent_back}
    ups = [m for m, v in coins.items() if v > 0]
    downs = [m for m, v in coins.items() if v < 0]
    paid_sol = -sol_trade if sol_trade < 0 else Decimal(0)
    got_sol = sol_trade if sol_trade > 0 else Decimal(0)
    paid_st = sum((-v for v in stables.values() if v < 0), Decimal(0))
    got_st = sum((v for v in stables.values() if v > 0), Decimal(0))
    # ignore tiny SOL moves that are only fees when deciding direction
    noise = fee_sol + Decimal("0.00001")
    paid_real = paid_sol > noise or paid_st > Decimal("0.000001")
    got_real = got_sol > Decimal("0.00001") or got_st > Decimal("0.000001")
    if ups and not downs and paid_real:
        ev["kind"] = "buy" if len(ups) == 1 else "multi"
    elif downs and not ups and got_real:
        ev["kind"] = "sell" if len(downs) == 1 else "multi"
    elif ups and downs:
        # H1: a coin-to-coin swap. Only a real SOL/stable payment or receipt changes the cost.
        ev["kind"] = "swap"
        ev["swap_paid"] = paid_real
        ev["swap_got"] = got_real
    elif ups and not downs:
        ev["kind"] = "transfer_in"
    elif downs and not ups:
        ev["kind"] = "transfer_out"
    elif stables and not coins:
        ev["kind"] = "stable"
    else:
        ev["kind"] = "other"
    ev["paid_sol"], ev["got_sol"], ev["paid_st"], ev["got_st"] = paid_sol, got_sol, paid_st, got_st
    return ev


# ---------------- prices ----------------
_SOL_CANDLES = {"rows": {}, "fetched": 0.0}
_SOL_LOCK = threading.Lock()
_CANDLE_FETCH = threading.Lock()   # N10: one job fetches candles, a second job waits and reuses the result


def _candle_rows(before=None):
    url = GT + "/pools/%s/ohlcv/hour?aggregate=1&limit=1000&currency=usd" % SOL_USDC_POOL
    if before:
        url += "&before_timestamp=%d" % int(before)
    d = get_json(url)
    rows = (((d or {}).get("data") or {}).get("attributes") or {}).get("ohlcv_list") or []
    out = {}
    for r in rows:
        try:
            out[int(r[0])] = float(r[4])
        except (TypeError, ValueError, IndexError):
            continue
    return out


def sol_price_at(ts):
    """SOL/USD close of the hour containing ts, or None. L7: network fetches happen outside _SOL_LOCK."""
    if not ts:
        return None
    hour = int(ts) // 3600 * 3600
    with _SOL_LOCK:
        rows = _SOL_CANDLES["rows"]
        need_recent = hour not in rows and CLOCK() - _SOL_CANDLES["fetched"] > 600
    if need_recent:
        with _CANDLE_FETCH:
            with _SOL_LOCK:
                still = hour not in rows and CLOCK() - _SOL_CANDLES["fetched"] > 600
            if still:
                new_rows = _candle_rows()
                with _SOL_LOCK:
                    rows.update(new_rows)
                    _SOL_CANDLES["fetched"] = CLOCK()
    with _SOL_LOCK:
        missing = hour not in rows
        before = min(rows) if rows else None
    if missing and before is not None and hour < before:
        with _CANDLE_FETCH:
            with _SOL_LOCK:
                before = min(rows) if rows else before
            for _ in range(4):
                if hour >= before:
                    break
                older = _candle_rows(before)
                if not older:
                    break
                with _SOL_LOCK:
                    rows.update(older)
                    before = min(rows)
    with _SOL_LOCK:
        if hour in rows:
            return rows[hour]
        older_h = [h for h in rows if h <= hour]
        if older_h and hour - max(older_h) <= 6 * 3600:
            return rows[max(older_h)]
    return None


_SYM_CACHE = {}   # N4: mint -> (time, symbol), shared across reports


def _cached_symbol(m):
    hit = _SYM_CACHE.get(m)
    if hit and CLOCK() - hit[0] < SYM_CACHE_TTL:
        return hit[1]
    return None


def _cache_symbol(m, sym):
    if len(_SYM_CACHE) > 5000:
        _SYM_CACHE.clear()
    _SYM_CACHE[m] = (CLOCK(), sym)


def current_prices(mints):
    """{mint: Decimal usd or None} and {mint: symbol}.

    mints are in priority order (coins this wallet traded first). N4: prices are read 40 per request, symbols 50 per
    request (cached for hours, never for the official $CCAT), and the GeckoTerminal one-coin fallback is capped. All
    lookups share a time budget, so a wallet full of spam tokens can't hold a job slot for long."""
    prices, symbols = {}, {}
    mints = [m for m in dict.fromkeys(mints) if m][:MAX_PRICE_COINS]
    start = MONO()

    def out_of_time():
        return MONO() - start > LOOKUP_BUDGET_S

    for i in range(0, len(mints), 40):
        if out_of_time():
            break
        chunk = mints[i:i + 40]
        d = get_json(JUP_PRICE + ",".join(chunk + [WSOL]))
        if isinstance(d, dict):
            for m in chunk:
                p = _dec((d.get(m) or {}).get("usdPrice")) if isinstance(d.get(m), dict) else None
                if p is not None and p > 0:
                    prices[m] = p
            sp = (d.get(WSOL) or {}).get("usdPrice") if isinstance(d.get(WSOL), dict) else None
            if sp:
                prices[WSOL] = _dec(sp)
    cc = ccat_mint()
    for m in mints:
        sym = _cached_symbol(m)
        if sym:
            symbols[m] = sym
    # priced coins first (they are the ones shown with a value), then the rest, keeping the priority order
    need = [m for m in mints if m not in symbols and (m != cc or m not in prices)]
    need = ([m for m in need if m in prices] + [m for m in need if m not in prices])[:MAX_SYMBOL_COINS]
    for i in range(0, len(need), SYMBOL_BATCH):
        if out_of_time():
            break
        chunk = need[i:i + SYMBOL_BATCH]
        d = get_json(JUP_SEARCH + urllib.parse.quote(",".join(chunk), safe=","))
        for row in d if isinstance(d, list) else []:
            if not isinstance(row, dict) or row.get("id") not in chunk:
                continue
            m = row["id"]
            if row.get("symbol") and m != cc:
                symbols[m] = str(row["symbol"])[:12]
                _cache_symbol(m, symbols[m])
            p = _dec(row.get("usdPrice"))
            if m not in prices and p is not None and p > 0:
                prices[m] = p
    fallbacks = 0
    for m in mints:
        if m in prices:
            continue
        if fallbacks >= MAX_GT_FALLBACKS or out_of_time():
            break
        fallbacks += 1
        d = get_json(GT + "/tokens/%s/pools?page=1" % urllib.parse.quote(m))
        best = None
        for p in (d or {}).get("data") or []:
            a = p.get("attributes") or {}
            base = (((p.get("relationships") or {}).get("base_token") or {}).get("data") or {}).get("id")
            if base != "solana_" + m:
                continue
            res = _dec(a.get("reserve_in_usd")) or Decimal(0)
            px = _dec(a.get("base_token_price_usd"))
            if px and (best is None or res > best[0]):
                best = (res, px)
                nm = str(a.get("name") or "")
                if "/" in nm and m not in symbols:
                    symbols[m] = nm.split("/")[0].strip()[:12]
        if best:
            prices[m] = best[1]
    if cc in mints:
        symbols[cc] = "CCAT"
    symbols[WSOL] = "SOL"
    return prices, symbols


def current_balances(wallet):
    """({mint: Decimal}, sol Decimal). Raises DataError if the chain can't be read."""
    bal = {}
    for prog in ("TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA", "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"):
        res = rpc("getTokenAccountsByOwner", [wallet, {"programId": prog}, {"encoding": "jsonParsed"}])
        for a in (res or {}).get("value") or []:
            info = (((a.get("account") or {}).get("data") or {}).get("parsed") or {}).get("info") or {}
            amt = info.get("tokenAmount") or {}
            raw, dec = _dec(amt.get("amount")), amt.get("decimals")
            if raw is None or not isinstance(dec, int):
                continue
            v = raw / Decimal(10 ** dec)
            mint = info.get("mint")
            if mint == WSOL:
                bal[WSOL] = bal.get(WSOL, Decimal(0)) + v
            elif v > 0:
                bal[mint] = bal.get(mint, Decimal(0)) + v
    lamports = (rpc("getBalance", [wallet]) or {}).get("value")
    if lamports is None:
        raise DataError("no balance")
    sol = Decimal(int(lamports)) / Decimal(10 ** 9) + bal.pop(WSOL, Decimal(0))
    return bal, sol


# ---------------- accounting (average cost) ----------------
def _new_pos():
    return {"qty": Decimal(0), "known_qty": Decimal(0), "cost": Decimal(0), "realized": Decimal(0),
            "realized_known": True, "bought": Decimal(0), "sold": Decimal(0), "spent_usd": Decimal(0),
            "proceeds_usd": Decimal(0), "buys": 0, "sells": 0, "tin": Decimal(0), "tout": Decimal(0),
            "unknown_proceeds": False}


def _remove(p, qty):
    """Remove qty from the position proportionally; returns the cost removed."""
    if p["qty"] <= 0 or qty <= 0:
        return Decimal(0), Decimal(0), Decimal(0)   # L1: always a 3-tuple
    qty = min(qty, p["qty"])
    frac = qty / p["qty"]
    cost_removed = p["cost"] * frac
    known_removed = p["known_qty"] * frac
    p["qty"] -= qty
    p["known_qty"] -= known_removed
    p["cost"] -= cost_removed
    if p["qty"] <= Decimal("1e-12"):
        p["qty"] = p["known_qty"] = p["cost"] = Decimal(0)
    return cost_removed, known_removed, qty


def _dedupe_symbols(coins):
    """L5: if two coins share a symbol, or a coin pretends to be CCAT, add the short mint."""
    cc = ccat_mint()
    counts = {}
    for c in coins:
        counts[c["sym"].upper()] = counts.get(c["sym"].upper(), 0) + 1
    for c in coins:
        fake_ccat = c["mint"] != cc and c["sym"].upper().lstrip("$") == "CCAT"
        dup = counts.get(c["sym"].upper(), 0) > 1 and c["mint"] != cc
        if (dup or fake_ccat) and c.get("sym_known", True):   # N11: unknown symbols already show the short mint
            c["sym"] = "%s (%s)" % (c["sym"], short(c["mint"]))
        if fake_ccat:
            c["sym"] += " not the official $CCAT"


def build_report(wallet, events, truncated, missing, balances, sol_balance, prices, symbols, sol_usd_now):
    """events: oldest first. Returns a report dict used by the screens."""
    pos = {}
    hist = []
    unpriced_trades = 0
    for ev in events:
        kind = ev["kind"]
        sp = sol_price_at(ev["time"]) if (ev["paid_sol"] or ev["got_sol"]) else None
        sp = Decimal(str(sp)) if sp else None
        row = {"time": ev["time"], "sig": ev["sig"], "kind": kind, "items": []}
        if kind == "buy":
            mint = next(m for m, v in ev["coins"].items() if v > 0)
            qty = ev["coins"][mint]
            usd = None
            if (ev["paid_sol"] == 0 or sp is not None):
                usd = ev["paid_sol"] * (sp or 0) + ev["paid_st"]
            p = pos.setdefault(mint, _new_pos())
            p["qty"] += qty
            p["bought"] += qty
            p["buys"] += 1
            if usd is not None:
                p["known_qty"] += qty
                p["cost"] += usd
                p["spent_usd"] += usd
            else:
                unpriced_trades += 1
            row["items"].append((mint, qty, usd))
        elif kind == "sell":
            mint = next(m for m, v in ev["coins"].items() if v < 0)
            qty = -ev["coins"][mint]
            usd = None
            if (ev["got_sol"] == 0 or sp is not None):
                usd = ev["got_sol"] * (sp or 0) + ev["got_st"]
            p = pos.setdefault(mint, _new_pos())
            p["sells"] += 1
            p["sold"] += qty
            held_before = p["qty"]
            if held_before > 0:
                cost_removed, known_removed, removed = _remove(p, qty)
                share = removed / qty if qty else Decimal(1)
            else:
                cost_removed, known_removed, removed, share = Decimal(0), Decimal(0), Decimal(0), Decimal(0)
            if usd is None:
                p["unknown_proceeds"] = True
                p["realized_known"] = False
                unpriced_trades += 1
            else:
                p["proceeds_usd"] += usd
                if removed >= qty * Decimal("0.999999") and known_removed >= removed * Decimal("0.999999"):
                    p["realized"] += usd * share - cost_removed
                else:
                    # sold more than the wallet held in the history read: count only the part with a known cost
                    p["realized_known"] = False
                    if removed > 0 and known_removed >= removed * Decimal("0.999999"):
                        p["realized"] += usd * share - cost_removed
            row["items"].append((mint, -qty, usd))
        elif kind in ("transfer_in", "multi"):
            for mint, v in ev["coins"].items():
                p = pos.setdefault(mint, _new_pos())
                if v > 0:
                    p["qty"] += v
                    p["tin"] += v
                else:
                    if p["qty"] > 0:
                        _remove(p, -v)
                    p["tout"] += -v
                row["items"].append((mint, v, None))
        elif kind == "transfer_out":
            for mint, v in ev["coins"].items():
                p = pos.setdefault(mint, _new_pos())
                if p["qty"] > 0:
                    _remove(p, -v)
                p["tout"] += -v
                row["items"].append((mint, v, None))
        elif kind == "swap":
            # N1/N2: a coin-to-coin swap. The coin received takes over the cost of the coin(s) given up, plus any SOL /
            # stablecoin also paid (tips, platform fees, top-ups). Nothing is realized here, so a tip can't give the
            # new coin a near-zero cost and a dust refund can't turn the whole outgoing coin into a sale. If a real
            # amount of SOL / stablecoin also came back, the split is unknown: the outgoing realized P&L is marked
            # partial and the new coin's cost is unknown.
            paid_any = ev["paid_sol"] > 0 or ev["paid_st"] > 0
            got_any = ev["got_sol"] > 0 or ev["got_st"] > 0
            paid_usd = ev["paid_sol"] * sp + ev["paid_st"] if sp is not None else (
                ev["paid_st"] if ev["paid_sol"] == 0 else None)
            got_usd = ev["got_sol"] * sp + ev["got_st"] if sp is not None else (
                ev["got_st"] if ev["got_sol"] == 0 else None)
            if (paid_any and paid_usd is None) or (got_any and got_usd is None):
                unpriced_trades += 1   # N7
            ups = [(m, v) for m, v in ev["coins"].items() if v > 0]
            downs = [(m, v) for m, v in ev["coins"].items() if v < 0]
            carried = Decimal(0)
            all_known = True
            for mint, v in downs:
                p = pos.setdefault(mint, _new_pos())
                qty = -v
                if p["qty"] > 0:
                    cost_removed, known_removed, removed = _remove(p, qty)
                else:
                    cost_removed, known_removed, removed = Decimal(0), Decimal(0), Decimal(0)
                if not (removed >= qty * Decimal("0.999999") and known_removed >= removed * Decimal("0.999999")):
                    all_known = False
                carried += cost_removed
                p["tout"] += qty
                row["items"].append((mint, v, None))
            if not got_any:
                dust = True
            elif got_usd is not None:
                dust = got_usd <= max(carried * SWAP_DUST_SHARE, SWAP_DUST_USD)
            else:
                dust = ev["got_sol"] <= SWAP_DUST_SOL and ev["got_st"] <= SWAP_DUST_USD
            if not dust:
                for mint, _v in downs:
                    p = pos[mint]
                    p["realized_known"] = False
                    p["unknown_proceeds"] = True
                    if got_usd is not None and len(downs) == 1:
                        p["proceeds_usd"] += got_usd
            carry = all_known and dust and len(ups) == 1 and bool(downs) and (paid_usd is not None or not paid_any)
            for mint, v in ups:
                p = pos.setdefault(mint, _new_pos())
                p["qty"] += v
                if carry:
                    new_cost = carried + (paid_usd or Decimal(0)) - (got_usd or Decimal(0))
                    p["known_qty"] += v
                    p["cost"] += max(Decimal(0), new_cost)
                else:
                    p["tin"] += v
                row["items"].append((mint, v, None))
        if row["items"]:
            hist.append(row)

    # reconcile with on-chain balances: anything unaccounted for has unknown cost
    notes = []
    for mint, bal in balances.items():
        if mint in STABLES:
            continue
        p = pos.setdefault(mint, _new_pos())
        if bal > p["qty"] * Decimal("1.000001") + Decimal("1e-9"):
            extra = bal - p["qty"]
            p["qty"] = bal
            p["tin"] += extra
        elif p["qty"] > bal * Decimal("1.000001") + Decimal("1e-9"):
            _remove(p, p["qty"] - bal)
    for mint, p in pos.items():
        if mint not in balances and p["qty"] > 0:
            p["qty"] = p["known_qty"] = p["cost"] = Decimal(0)

    coins = []
    for mint, p in pos.items():
        price = prices.get(mint)
        value = p["qty"] * price if price is not None else None
        avg = (p["cost"] / p["known_qty"]) if p["known_qty"] > 0 else None
        unreal = None
        if price is not None and p["known_qty"] > 0:
            unreal = p["known_qty"] * price - p["cost"]
        coins.append({"mint": mint, "sym": symbols.get(mint) or (mint[:4] + "\u2026" + mint[-4:]),
                      "sym_known": bool(symbols.get(mint)), "qty": p["qty"],
                      "known_qty": p["known_qty"], "cost": p["cost"], "avg": avg, "price": price, "value": value,
                      "unreal": unreal, "realized": p["realized"], "realized_known": p["realized_known"],
                      "buys": p["buys"], "sells": p["sells"], "bought": p["bought"], "sold": p["sold"],
                      "spent": p["spent_usd"], "proceeds": p["proceeds_usd"], "tin": p["tin"], "tout": p["tout"],
                      "unknown_proceeds": p["unknown_proceeds"]})
    coins.sort(key=lambda c: (-(c["value"] or Decimal(0)), -c["qty"]))
    _dedupe_symbols(coins)
    return {"wallet": wallet, "coins": coins, "history": list(reversed(hist)), "truncated": truncated,
            "missing": missing, "sol": sol_balance, "sol_usd": sol_usd_now, "unpriced_trades": unpriced_trades,
            "events": len(events), "notes": notes, "built": CLOCK(), "stables": {STABLES[m]: v for m, v in balances.items() if m in STABLES}}


def analyze(wallet):
    cap = max_transactions()
    sigs, truncated = fetch_signatures(wallet, cap)
    txs, missing = fetch_transactions(sigs)
    events = []
    for t in txs:
        ev = classify(t, wallet)
        if ev:
            events.append(ev)
    events.sort(key=lambda e: e["time"])
    balances, sol = current_balances(wallet)
    # N4: coins this wallet traded come first (most events first), then the other current balances
    seen = {}
    for e in events:
        for m in e["coins"]:
            seen[m] = seen.get(m, 0) + 1
    ordered = sorted(seen, key=lambda m: (-seen[m], m)) + sorted(m for m in balances if m not in seen)
    ordered = [m for m in ordered if m != WSOL and m not in STABLES]
    prices, symbols = current_prices(ordered)
    sol_now = prices.get(WSOL)
    if sol_now is None:
        sp = sol_price_at(CLOCK())
        sol_now = Decimal(str(sp)) if sp else None
    return build_report(wallet, events, truncated, missing, balances, sol, prices, symbols, sol_now)


# ---------------- formatting ----------------
def fmt_usd(x, signed=False):
    if x is None:
        return "?"
    x = Decimal(x)
    sign = ""
    if signed:
        sign = "+" if x > 0 else ("\u2212" if x < 0 else "")
    a = abs(x)
    if a == 0:
        return "$0.00"
    if a >= Decimal("0.01"):
        return "%s$%s" % (sign, format(a.quantize(Decimal("0.01")), ",f"))
    s = format(a, "f")
    m = re.match(r"0\.(0*)(\d{1,4})", s)
    if m:
        return "%s$0.%s%s" % (sign, m.group(1), m.group(2))
    return "%s$%s" % (sign, s[:10])


def fmt_qty(x):
    x = Decimal(x)
    a = abs(x)
    if a >= 1000:
        return format(a.quantize(Decimal(1)), ",f")
    if a >= 1:
        return format(a.quantize(Decimal("0.01")).normalize(), ",f")
    if a == 0:
        return "0"
    return format(a.normalize(), "f")[:12]


def fmt_pct(part, base):
    if base is None or base == 0 or part is None:
        return ""
    p = Decimal(part) / Decimal(base) * 100
    return " (%s%s%%)" % ("+" if p > 0 else ("\u2212" if p < 0 else ""), format(abs(p).quantize(Decimal("0.1")), ",f"))


def short(addr):
    return addr[:4] + "\u2026" + addr[-4:]


def _when(ts):
    try:
        from zoneinfo import ZoneInfo
        import datetime as dt
        return dt.datetime.fromtimestamp(ts, ZoneInfo("America/Los_Angeles")).strftime("%b %-d, %Y")
    except Exception:  # noqa: BLE001
        return ""


def _btn(text, data):
    return {"text": text, "callback_data": CALLBACK_PREFIX + data}


def _nav(active):
    row1 = [_btn(("\u2022 " if active == k else "") + t, k) for k, t in
            (("sum", "\U0001F4CA Summary"), ("ccat", "\U0001F431 $CCAT"))]
    row2 = [_btn(("\u2022 " if active == k else "") + t, k) for k, t in
            (("coins", "\U0001FA99 All coins"), ("hist", "\U0001F9FE History"))]
    row3 = [_btn("\u2753 How it's calculated", "how"), _btn("\U0001F504 Refresh", "refresh")]
    row4 = [_btn("\U0001F50D Check another wallet", "again")]
    return [row1, row2, row3, row4]


def home_text():
    text = "\n".join([
        ICON + " " + NAME,
        "",
        "Paste ONE public Solana wallet address (or a Solscan account link) and I'll work out its profit and loss:",
        "",
        "\u2022 \U0001F431 $CCAT: how much is held, average buy price, break-even price, profit or loss",
        "\u2022 \U0001FA99 Every other coin in the wallet: cost, value now, realized and unrealized P&L",
        "\u2022 \U0001F9FE Trade history: buys, sells and transfers, with USD values",
        "",
        "\U0001F512 Public address only. Never send a seed phrase or private key. I don't save the address.",
        "",
        "(/cancel to stop)",
    ])
    rows = [[_btn("\u2753 How it's calculated", "how")]]
    return text, {"inline_keyboard": rows}


def _totals(rep):
    val = cost = unreal = real = Decimal(0)
    val_known = True
    partial = False
    for c in rep["coins"]:
        if c["qty"] > 0:
            if c["value"] is None:
                val_known = False
            else:
                val += c["value"]
        if c["unreal"] is not None:
            unreal += c["unreal"]
            cost += c["cost"]
        if c["qty"] > c["known_qty"] * Decimal("1.000001") + Decimal("1e-12") and c["qty"] > 0 and not _is_dust(c):   # noqa: E501
            partial = True
        real += c["realized"]
    real_partial = any(not c["realized_known"] for c in rep["coins"])
    return val, val_known, unreal, cost, real, partial, real_partial


def summary_screen(rep):
    val, val_known, unreal, cost, real, partial, real_partial = _totals(rep)
    held = [c for c in rep["coins"] if c["qty"] > 0 and not _is_dust(c)]
    lines = [ICON + " " + NAME + " \u00B7 " + short(rep["wallet"]), ""]
    sol_line = "\u25CE SOL balance: %s SOL" % fmt_qty(rep["sol"])
    if rep["sol_usd"] is not None:
        sol_line += " (%s)" % fmt_usd(rep["sol"] * rep["sol_usd"])
    lines.append(sol_line)
    lines.append("\U0001FA99 Coins held: %d" % len(held))
    lines.append("\U0001F4B5 Value of coins now: %s%s" % (fmt_usd(val), "" if val_known else " + some coins with no price"))
    lines.append("")
    lines.append("\U0001F4C9 Unrealized P&L (coins still held, known cost): %s%s" % (fmt_usd(unreal, True), fmt_pct(unreal, cost)))
    ptag = " (partial)" if real_partial else ""
    lines.append("\u2705 Realized P&L (from sells): %s%s" % (fmt_usd(real, True), ptag))
    lines.append("\U0001F9EE Total P&L: %s%s" % (fmt_usd(unreal + real, True), ptag))
    cc = next((c for c in rep["coins"] if c["mint"] == ccat_mint()), None)
    lines.append("")
    if cc:
        lines.append("\U0001F431 $CCAT: %s held%s" % (fmt_qty(cc["qty"]), (", worth " + fmt_usd(cc["value"])) if cc["value"] is not None else ""))
        if cc["unreal"] is not None:
            lines.append("   Unrealized: %s%s \u00B7 Realized: %s" % (fmt_usd(cc["unreal"], True), fmt_pct(cc["unreal"], cc["cost"]), fmt_usd(cc["realized"], True)))
    else:
        lines.append("\U0001F431 $CCAT: none found in this wallet's history.")
    warn = _warnings(rep, partial)
    if warn:
        lines += [""] + warn
    lines += ["", NFA]
    return "\n".join(lines), {"inline_keyboard": _nav("sum")}


def _screen_partial(rep):
    return _totals(rep)[5]


def _caveat(rep):
    """M4: one-line caveat for the $CCAT and All coins screens."""
    w = _warnings(rep, _screen_partial(rep))
    sold_unknown = _totals(rep)[6]   # N7: also coins already sold whose cost or proceeds were unknown
    if not w and not sold_unknown:
        return []
    bits = []
    if rep["truncated"]:
        bits.append("only the last %d transactions were read" % max_transactions())
    if rep["missing"]:
        bits.append("%d transaction(s) couldn't be read" % rep["missing"])
    if _screen_partial(rep):
        bits.append("some coins have unknown cost")
    if sold_unknown:
        bits.append("some sold coins had unknown cost, so realized P&L is partial")
    if rep["unpriced_trades"]:
        bits.append("%d trade(s) have no USD value" % rep["unpriced_trades"])
    return ["\u26A0\uFE0F Heads up: " + "; ".join(bits) + ". See Summary for details."]


def _warnings(rep, partial=False):
    w = []
    if rep["truncated"]:
        w.append("\u26A0\uFE0F This wallet has more history than I read (last %d transactions), so older buys may be missing and some cost is marked unknown." % max_transactions())
    if rep["missing"]:
        w.append("\u26A0\uFE0F %d transaction(s) couldn't be read, so some numbers may be incomplete." % rep["missing"])
    if partial:
        w.append("\u2139\uFE0F Some coins were received by transfer or airdrop, or bought before the history I read. Their cost is unknown, so they're left out of the unrealized P&L.")
    if rep["unpriced_trades"]:
        w.append("\u2139\uFE0F %d trade(s) had no SOL price available, so their USD value is unknown." % rep["unpriced_trades"])
    return w


def ccat_screen(rep):
    cc = next((c for c in rep["coins"] if c["mint"] == ccat_mint()), None)
    lines = ["\U0001F431 $CCAT Profit & Loss \u00B7 " + short(rep["wallet"]), ""]
    if not cc:
        lines.append("No $CCAT found in this wallet or its recent history.")
    else:
        lines.append("Held now: %s $CCAT" % fmt_qty(cc["qty"]))
        if cc["price"] is not None:
            lines.append("Price now: %s per $CCAT" % fmt_usd(cc["price"]))
        if cc["value"] is not None:
            lines.append("Value now: %s" % fmt_usd(cc["value"]))
        lines.append("")
        if cc["buys"]:
            lines.append("Bought: %s $CCAT in %d buy(s), for %s" % (fmt_qty(cc["bought"]), cc["buys"], fmt_usd(cc["spent"])))
        if cc["avg"] is not None:
            lines.append("Average buy price: %s" % fmt_usd(cc["avg"]))
        if cc["known_qty"] > 0 and cc["qty"] > cc["known_qty"] * Decimal("1.000001") + Decimal("1e-12"):
            # L8: only worth a separate line when part of the holding has unknown cost
            lines.append("Break-even price for the coins with a known cost: %s" % fmt_usd(cc["cost"] / cc["known_qty"]))
        if cc["sells"]:
            lines.append("Sold: %s $CCAT in %d sell(s), for %s" % (fmt_qty(cc["sold"]), cc["sells"], fmt_usd(cc["proceeds"])))
        if cc["tin"] > 0:
            lines.append("Received by transfer/airdrop or before the history read: %s $CCAT (cost unknown)" % fmt_qty(cc["tin"]))
        if cc["tout"] > 0:
            lines.append("Sent out or swapped: %s $CCAT" % fmt_qty(cc["tout"]))
        lines.append("")
        if cc["unreal"] is not None:
            lines.append("Unrealized P&L: %s%s" % (fmt_usd(cc["unreal"], True), fmt_pct(cc["unreal"], cc["cost"])))
        elif cc["qty"] > 0:
            lines.append("Unrealized P&L: unknown (no known buy cost or no price)")
        lines.append("Realized P&L: %s%s" % (fmt_usd(cc["realized"], True), "" if cc["realized_known"] else " (partial: some sold coins had unknown cost)"))
        if cc["price"] is not None and cc["avg"] is not None and cc["qty"] > 0:
            if cc["price"] >= cc["avg"]:
                lines.append("")
                lines.append("\U0001F7E2 $CCAT is above this wallet's average buy price.")
            else:
                need = (cc["avg"] / cc["price"] - 1) * 100
                lines.append("")
                lines.append("\U0001F534 $CCAT is below this wallet's average buy price. It would need to rise about %s%% to break even." % format(need.quantize(Decimal("0.1")), ",f"))
    cav = _caveat(rep)
    if cav:
        lines += [""] + cav
    lines += ["", NFA]
    return "\n".join(lines), {"inline_keyboard": _nav("ccat")}


def _is_dust(c):
    """Tiny leftovers / spam: under $0.01 now, nothing sold, and no known cost."""
    return (c["qty"] > 0 and c["value"] is not None and c["value"] < Decimal("0.01") and not c["sells"]
            and c["known_qty"] == 0 and c["mint"] != ccat_mint())


def coins_screen(rep):
    lines = ["\U0001FA99 All coins \u00B7 " + short(rep["wallet"]), ""]
    shown = 0
    dust = 0
    for c in rep["coins"]:
        if c["qty"] <= 0 and c["sells"] == 0 and c["realized"] == 0:
            continue
        if _is_dust(c):
            dust += 1
            continue
        shown += 1
        if shown > 12:
            lines.append("\u2026 and more coins not shown.")
            break
        head = "%s %s: %s" % ("\U0001F431" if c["mint"] == ccat_mint() else "\u2022", c["sym"], fmt_qty(c["qty"]))
        if c["value"] is not None:
            head += " \u00B7 " + ("<$0.01" if Decimal(0) < c["value"] < Decimal("0.01") else fmt_usd(c["value"]))
        elif c["qty"] > 0:
            head += " \u00B7 no price found"
        lines.append(head)
        bits = []
        if c["avg"] is not None:
            bits.append("avg buy " + fmt_usd(c["avg"]))
        if c["unreal"] is not None:
            bits.append("unrealized " + fmt_usd(c["unreal"], True) + fmt_pct(c["unreal"], c["cost"]))
        if c["sells"]:
            bits.append("realized " + fmt_usd(c["realized"], True))
        if c["qty"] > c["known_qty"] * Decimal("1.000001") + Decimal("1e-12") and c["qty"] > 0:
            bits.append("some cost unknown")
        if bits:
            lines.append("   " + " \u00B7 ".join(bits))
    if dust:
        lines.append("🧹 %d dust or spam token(s) worth under $0.01 hidden." % dust)
    if not shown and not dust:
        lines.append("No coins found in this wallet.")
    for s, v in sorted(rep["stables"].items()):
        if v > 0:
            lines.append("\u2022 %s: %s (cash, not counted as profit)" % (s, fmt_qty(v)))
    cav = _caveat(rep)
    if cav:
        lines += [""] + cav
    lines += ["", NFA]
    return "\n".join(lines), {"inline_keyboard": _nav("coins")}


KIND_LABEL = {"buy": "\U0001F7E2 Buy", "sell": "\U0001F534 Sell", "transfer_in": "\u2B07\uFE0F Received",
              "transfer_out": "\u2B06\uFE0F Sent", "swap": "\U0001F501 Swap", "multi": "\U0001F500 Several coins",
              "stable": "\U0001F4B5 Stablecoin", "other": "\u2022"}


def history_screen(rep, page=0):
    hist = rep["history"]
    pages = max(1, (len(hist) + PAGE - 1) // PAGE)
    page = max(0, min(page, pages - 1))
    lines = ["\U0001F9FE Trade history \u00B7 " + short(rep["wallet"]), ""]
    syms = {c["mint"]: c["sym"] for c in rep["coins"]}
    if not hist:
        lines.append("No coin activity found in the history I read.")
    for row in hist[page * PAGE:(page + 1) * PAGE]:
        lines.append("%s \u00B7 %s" % (KIND_LABEL.get(row["kind"], "\u2022"), _when(row["time"])))
        for mint, v, usd in row["items"][:4]:
            s = "   %s%s %s" % ("+" if v > 0 else "\u2212", fmt_qty(v), syms.get(mint) or short(mint))
            if usd is not None:
                s += " \u00B7 " + fmt_usd(usd)
            lines.append(s)
    if pages > 1:
        lines += ["", "Page %d of %d" % (page + 1, pages)]
    lines += ["", NFA]
    rows = _nav("hist")
    if pages > 1:
        nav = []
        if page > 0:
            nav.append(_btn("\u2B05\uFE0F Newer", "hist:%d" % (page - 1)))
        if page < pages - 1:
            nav.append(_btn("Older \u27A1\uFE0F", "hist:%d" % (page + 1)))
        rows = [nav] + rows
    return "\n".join(lines), {"inline_keyboard": rows}


def how_screen(has_report):
    lines = [
        "\u2753 How Wallet Profit & Loss works",
        "",
        "1. I read the wallet's public transaction history on Solana (read-only).",
        "2. Buy = a coin came in and SOL, USDC or USDT went out. Sell = the reverse.",
        "3. SOL is valued in USD at SOL's price in the hour of the trade. USDC and USDT count as $1.",
        "4. Network fees paid by the wallet are part of the cost. Token-account rent is left out, because it is a deposit you get back when the account is closed (only rent this wallet itself paid or got back).",
        "5. Cost uses the average buy price. Realized P&L = what sells brought in minus the cost of the coins sold.",
        "6. Unrealized P&L = value now minus the cost of the coins still held.",
        "7. Coins received by transfer or airdrop have no known cost, so they aren't counted as profit.",
        "8. Swapping one coin for another moves the old coin's cost to the new coin (plus any SOL or stablecoin also paid). Profit or loss is counted when you sell for SOL or a stablecoin.",
        "",
        "Limits: very busy wallets are read up to the most recent transactions only. Prices are estimates.",
        "",
        NFA,
    ]
    rows = [[_btn("\u2B05\uFE0F Back to summary", "sum")]] if has_report else []
    return "\n".join(lines), {"inline_keyboard": rows}


# ---------------- sessions (memory only, per Telegram user id) ----------------
_SESS = {}
_CACHE = {}
_LOCK = threading.Lock()
_TAP = {}
_BUSY = set()          # M5: user ids with a wallet check running
_LAST_REFRESH = {}     # M5: user id -> last refresh time


def _sweep():
    now = CLOCK()
    for d, ttl in ((_SESS, SESSION_TTL), (_CACHE, CACHE_TTL)):
        for k in [k for k, v in d.items() if now - v["t"] > ttl]:
            d.pop(k, None)


def session(uid):
    with _LOCK:
        _sweep()
        s = _SESS.get(int(uid))
        return s["rep"] if s else None


def set_session(uid, rep):
    with _LOCK:
        _SESS[int(uid)] = {"rep": rep, "t": CLOCK()}


def cached(wallet):
    with _LOCK:
        _sweep()
        c = _CACHE.get(wallet)
        return c["rep"] if c else None


def put_cache(wallet, rep):
    with _LOCK:
        if len(_CACHE) > 200:
            _CACHE.clear()
        _CACHE[wallet] = {"rep": rep, "t": CLOCK()}


def _wait_for_wallet(uid):
    try:
        import dm_waiting
        dm_waiting.set_waiting(uid, KEY, 600)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("wallet pnl wait failed: %s\n" % type(e).__name__)


# ---------------- handlers ----------------
def _bad_input_text(reason):
    if reason == "many":
        return ICON + " Please send just ONE public wallet address (or one Solscan account link)."
    return ICON + " That doesn't look like a Solana wallet address. Send the PUBLIC wallet address (32 to 44 letters and numbers), or a Solscan account link."


def _cooldown_seconds(key, default):
    try:
        return max(0.0, float(cfg().get(key, default)))
    except (TypeError, ValueError):
        return float(default)


def _claim_user(uid):
    """M5: only one running wallet check per user id."""
    with _LOCK:
        if uid in _BUSY:
            return False
        _BUSY.add(uid)
        return True


def _claim_refresh(uid, rcd):
    """N10: atomically check the refresh cooldown and claim the user. Returns (ok, wait_seconds, prev_time)."""
    now = CLOCK()
    with _LOCK:
        last = _LAST_REFRESH.get(uid, 0)
        wait = rcd - (now - last)
        if wait > 0:
            return False, wait, last
        if uid in _BUSY:
            return False, 0, last
        _BUSY.add(uid)
        if len(_LAST_REFRESH) > 5000:
            _LAST_REFRESH.clear()
        _LAST_REFRESH[uid] = now
        return True, 0, last


def _mark_refresh(uid):
    with _LOCK:
        if len(_LAST_REFRESH) > 5000:
            _LAST_REFRESH.clear()
        _LAST_REFRESH[uid] = CLOCK()


def _release_user(uid):
    with _LOCK:
        _BUSY.discard(uid)


def _compute(wallet, refresh=False):
    rep = None if refresh else cached(wallet)
    if rep is None:
        rep = analyze(wallet)
        put_cache(wallet, rep)
    return rep


def run(B, msg, rest, private):
    """/walletpnl [address], /walletprofit, /start walletpnl, the menu button, or the pasted address."""
    frm = msg.get("from") or {}
    if not allowed(B, frm):
        return False
    rest = (rest or "").strip()
    if rest and _pasted_secret(rest):
        return run_secret_refusal(B, msg, private)
    if not private:
        markup = {"inline_keyboard": [[{"text": ICON + " Open Wallet Profit & Loss", "url": deep_link()}]]}
        GB.send(B, msg, ICON + " Tap below to open Wallet Profit & Loss in a private chat with me. "
                "A wallet's profit and loss is only shown in private.", False, "command:/walletpnl:group", markup=markup)
        return True
    uid = frm.get("id")
    if not uid:
        return False
    chat_id = (msg.get("chat") or {}).get("id") or uid
    if not rest:
        text, kb = home_text()
        B.send(text, "private:/walletpnl", chat_id=chat_id, reply_markup=kb)
        _wait_for_wallet(uid)
        return True
    wallet, reason = parse_input(rest)
    if not wallet:
        B.send(_bad_input_text(reason) + "\n\nTry again, or /cancel to stop.", "private:/walletpnl:bad", chat_id=chat_id)
        _wait_for_wallet(uid)
        return True
    try:
        cd = float(cfg().get("user_cooldown_seconds", 15))
    except (TypeError, ValueError):
        cd = 15.0
    if COOL.hit("u:%s" % uid, cd):   # M5: also for admins, to protect the shared public RPC
        B.send("One moment, please. Try again in a few seconds.", "private:/walletpnl:cooldown", chat_id=chat_id)
        return True
    if not _claim_user(uid):
        B.send(ICON + " I'm still working on your last wallet check. Please wait for it to finish.",
               "private:/walletpnl:already_running", chat_id=chat_id)
        return True
    _mark_refresh(uid)   # N10: a fresh check also starts the refresh cooldown
    if not JOBS.try_start(_work, (B, uid, chat_id, wallet), sync=SYNC):
        _release_user(uid)
        B.send(ICON + " Wallet Profit & Loss is busy right now. Please try again in a minute.",
               "private:/walletpnl:busy", chat_id=chat_id)
    return True


def _work(B, uid, chat_id, wallet):
    try:
        _work_inner(B, uid, chat_id, wallet)
    finally:
        _release_user(uid)


def _work_inner(B, uid, chat_id, wallet):
    B.send(ICON + " Reading the public history of " + short(wallet) + "\u2026 this can take up to a minute.",
           "private:/walletpnl:working", chat_id=chat_id)
    try:
        rep = _compute(wallet)
    except DataError:
        B.send("\u26A0\uFE0F I couldn't read Solana right now. Please try again in a few minutes.",
               "private:/walletpnl:rpc_error", chat_id=chat_id)
        B.log("wallet_pnl_rpc_error")
        return
    except Exception as e:  # noqa: BLE001
        B.send("\u26A0\uFE0F Something went wrong working that out. Please try again in a few minutes.",
               "private:/walletpnl:error", chat_id=chat_id)
        B.log("wallet_pnl_error", error=type(e).__name__)
        return
    set_session(uid, rep)
    text, kb = summary_screen(rep)
    B.send(text, "private:/walletpnl:result", chat_id=chat_id, reply_markup=kb)
    B.log("wallet_pnl_done", events=rep["events"], truncated=rep["truncated"])


def _answer_cb(B, cb, text=None):
    try:
        p = {"callback_query_id": cb.get("id")}
        if text:
            p["text"] = text
        B.act("answerCallbackQuery", "wallet_pnl_tap", **p)
    except Exception:  # noqa: BLE001
        sys.stderr.write("wallet pnl: could not answer tap\n")


def _show(B, cb, text, markup):
    msg = cb.get("message") or {}
    chat_id = (msg.get("chat") or {}).get("id")
    mid = msg.get("message_id")
    if chat_id and mid:
        try:
            res = B.act("editMessageText", "wallet_pnl_screen", chat_id=chat_id, message_id=mid, text=text,
                        reply_markup=markup)
            if res and res.get("ok"):
                return
            desc = str((res or {}).get("description") or "").lower()
            if "not modified" in desc:
                return
        except Exception as e:  # noqa: BLE001
            sys.stderr.write("wallet pnl edit failed: %s\n" % type(e).__name__)
    B.send(text, "private:walletpnl:screen", chat_id=chat_id, reply_markup=markup)


def _too_fast(uid):
    now = CLOCK()
    last = _TAP.get(uid, 0)
    _TAP[uid] = now
    if len(_TAP) > 5000:
        _TAP.clear()
    return now - last < 0.7


def on_callback(B, cb):
    data = str(cb.get("data") or "")
    frm = cb.get("from") or {}
    uid = frm.get("id")
    m = _CB_RE.match(data)
    if not m or not uid:
        _answer_cb(B, cb, "That button has expired. Type /walletpnl.")
        return True
    if not allowed(B, frm):
        _answer_cb(B, cb, "Wallet Profit & Loss is switched off right now.")
        return True
    msg = cb.get("message") or {}
    if (msg.get("chat") or {}).get("type") != "private":
        try:
            B.act("answerCallbackQuery", "wallet_pnl_open_private", callback_query_id=cb.get("id"), url=deep_link())
        except Exception:  # noqa: BLE001
            sys.stderr.write("wallet pnl: could not answer tap\n")
        return True
    if _too_fast(uid):
        _answer_cb(B, cb)
        return True
    _answer_cb(B, cb)
    action, arg = m.group(1), m.group(2)
    rep = session(uid)
    if action == "again":
        text, kb = home_text()
        B.send(text, "private:walletpnl:again", chat_id=(msg.get("chat") or {}).get("id") or uid, reply_markup=kb)
        _wait_for_wallet(uid)
        return True
    if action == "how":
        text, kb = how_screen(rep is not None)
        _show(B, cb, text, kb)
        return True
    if rep is None:
        text, kb = home_text()
        B.send("\u23F3 That result expired. Paste the public wallet address again.\n\n" + text,
               "private:walletpnl:expired", chat_id=(msg.get("chat") or {}).get("id") or uid, reply_markup=kb)
        _wait_for_wallet(uid)
        return True
    if action == "refresh":
        chat_id = (msg.get("chat") or {}).get("id") or uid
        rcd = _cooldown_seconds("refresh_cooldown_seconds", 60)
        ok, wait, prev = _claim_refresh(uid, rcd)
        if not ok and wait > 0:   # M5: refresh cooldown
            B.send("\U0001F504 Please wait %d more second(s) before refreshing." % max(1, int(wait + 0.999)),
                   "private:walletpnl:refresh_cooldown", chat_id=chat_id)
            return True
        if not ok:
            B.send(ICON + " I'm still working on your last wallet check. Please wait for it to finish.",
                   "private:walletpnl:already_running", chat_id=chat_id)
            return True
        if not JOBS.try_start(_refresh, (B, cb, uid, rep["wallet"]), sync=SYNC):
            with _LOCK:   # N10: a rejected refresh does not start the cooldown
                if prev:
                    _LAST_REFRESH[uid] = prev
                else:
                    _LAST_REFRESH.pop(uid, None)
            _release_user(uid)
            B.send(ICON + " Wallet Profit & Loss is busy right now. Please try again in a minute.",
                   "private:walletpnl:busy", chat_id=chat_id)
        return True
    if action == "ccat":
        text, kb = ccat_screen(rep)
    elif action == "coins":
        text, kb = coins_screen(rep)
    elif action == "hist":
        text, kb = history_screen(rep, int(arg or 0))
    else:
        text, kb = summary_screen(rep)
    _show(B, cb, text, kb)
    return True


def _refresh(B, cb, uid, wallet):
    try:
        _refresh_inner(B, cb, uid, wallet)
    finally:
        _release_user(uid)


def _refresh_inner(B, cb, uid, wallet):
    try:
        rep = _compute(wallet, refresh=True)
    except Exception as e:  # noqa: BLE001
        B.log("wallet_pnl_refresh_error", error=type(e).__name__)
        _show(B, cb, "\u26A0\uFE0F I couldn't refresh from Solana right now. Please try again in a few minutes.",
              {"inline_keyboard": _nav("sum")})
        return
    set_session(uid, rep)
    text, kb = summary_screen(rep)
    _show(B, cb, text, kb)
