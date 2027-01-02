#!/usr/bin/env python3
"""/holders (aliases /bigbuys, /holdertracker) $CCAT Holder & Big-Buy Tracker for Costco Cat admins (Dec 30 2026).

Admins only, private chat. Read-only: it never posts to the group unless an admin turns group alerts ON (OFF by default).

What it shows:
  - Top 20 $CCAT holders with % of supply. Pools, lockers, burn, creator, known exchanges and program-owned accounts are
    labelled (RugCheck knownAccounts + markets, holder_rank_tg's pool/locker list, bubble-xray's well-known exchanges).
  - Holder count = wallets with a balance above zero, pools/lockers/burn/program-owned left out (same basis as
    /holderrank). It is an EXACT count from Solana public RPC getProgramAccounts (the whole token-account list),
    cross-checked with GeckoTerminal's holder count. If getProgramAccounts fails, the top 20 come from
    getTokenLargestAccounts and the count is GeckoTerminal's, labelled as an estimate.
  - Holder-count trend from snapshots saved on disk (data/holder_tracker/snapshots.jsonl), and changes since the last
    snapshot: new whales, big reductions, wallets that sold out.
  - Big buys / sells: a background loop (default every 10 min, paced) reads new signatures on the $CCAT pool
    (getSignaturesForAddress) and parses each with getTransaction jsonParsed: the pool vault's $CCAT change gives the
    side and size. USD = GeckoTerminal trade value when it has the trade, otherwise the pool-side quote amount x
    current quote price (labelled "approx").
  - Admin-set USD "big trade" threshold, optional per-admin DM digest (opt-in), optional group alerts (OFF by default).

Mint: config.json "contract_address" (the bot's existing constant), and it must equal holder_rank_tg.CCAT_MINT, else the
tool refuses to run. Never hardcoded here.
Sources (all free, no keys, no Helius): Solana public RPC (getProgramAccounts via holder_rank_tg, getMultipleAccounts,
getTokenSupply, getTokenLargestAccounts, getSignaturesForAddress, getTransaction), GeckoTerminal, DexScreener, RugCheck.
Config: config.json -> "holder_tracker": {"mode": "off|admins", ...}. "public" is treated as admins. Edit live.
v3 (Dec 30 2026, Kepler #2 v2 review): burst catch-up with bounded paging + rate-limit-aware pacing, backlog kept
across cycles, "big" judged by the trade's block time, lag indicator on the trades screen (M5); unreadable tx skipped
after repeated nulls (L10); pool refresh keeps known vaults (L11); partial top-10 labelled (L12); diff ignores wallets
outside the stored top 300 (L13); 7-day trend window sized from the interval, quote vault discovery (L14).
v2 (Dec 30 2026, Kepler #2 review): partial owner checks never claim 'exact' or fake changes (H1); secrets refused for
everyone (M1); up to 1000 signatures per light call, no gaps (M2); vault-less pools not tracked silently (M3);
small latest.json + slim trend.jsonl (M4); real PST/PDT (L1); old trades never 'big' (L2); null tx retried (L3);
digest queue kept until sent (L4); unknown RugCheck types counted (L5); rpc retry rules (L6); first-open waits (L7).
"""
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

import guided_base as GB
import holder_rank_tg as HR
import token_scanner_tg as TS

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = "holdertrack"
SECTION = "holder_tracker"
COMMANDS = ("holders", "bigbuys", "holdertracker")
CALLBACK_PREFIX = "htrack:"
ICON = "\U0001F40B"
NAME = "Holder & Big-Buy Tracker"
MENU_BUTTON = {"text": ICON + " $CCAT Holder & Big-Buy Tracker", "callback_data": KEY + ":open"}
RUN_ON_OPEN = True
MOD_EXEMPT = False
SYNC = False
CFG_PATH = os.path.join(HERE, "config.json")
DATA_DIR = os.path.join(HERE, "data", "holder_tracker")
STATE_PATH = os.path.join(DATA_DIR, "state.json")
SNAP_PATH = os.path.join(DATA_DIR, "snapshots.jsonl")   # v1 format, migrated once to latest.json + trend.jsonl (M4)
LATEST_PATH = os.path.join(DATA_DIR, "latest.json")     # {"latest": full snapshot, "last_exact": full snapshot}
TREND_PATH = os.path.join(DATA_DIR, "trend.jsonl")      # slim rows: ts, holders, basis, gt
TRADES_PATH = os.path.join(DATA_DIR, "trades.jsonl")
BX_DIR = "/workspace/tools/bubble-xray"
PT = ZoneInfo("America/Vancouver")   # L1: real Pacific time (PST/PDT), labelled with its own zone name
CLOCK = time.time
SLEEP = time.sleep
RPC = "https://api.mainnet-beta.solana.com"
GT = "https://api.geckoterminal.com/api/v2/networks/solana"
DS = "https://api.dexscreener.com"
RC = "https://api.rugcheck.xyz/v1/tokens/%s/report"
UA = {"User-Agent": "CostcoCatBot/holder-tracker (+https://costcocat.com)", "Accept": "application/json",
      "Content-Type": "application/json"}
SYSTEM_PROGRAM = "11111111111111111111111111111111"
DEFAULTS = {"mode": "off", "big_trade_usd": 100, "trade_interval_seconds": 600, "snapshot_interval_seconds": 3600,
            "whale_pct": 1.0, "reduction_pct": 25, "max_tx_per_cycle": 20, "rpc_gap_seconds": 1.2,
            "digest_min_gap_seconds": 1800, "keep_snapshots": 2000, "keep_trades": 500, "manual_gap_seconds": 120,
            "backfill_alert_hours": 2, "max_signatures": 1000, "catchup_budget_seconds": 150,
            "catchup_interval_seconds": 60, "stale_price_hours": 24, "null_skip_cycles": 6}
LIMITS = {"big_trade_usd": (1, 1_000_000), "trade_interval_seconds": (600, 3600),
          "snapshot_interval_seconds": (900, 86400), "whale_pct": (0.1, 50), "reduction_pct": (5, 100),
          "max_tx_per_cycle": (1, 40), "rpc_gap_seconds": (0.5, 10), "digest_min_gap_seconds": (300, 86400),
          "keep_snapshots": (10, 20000), "keep_trades": (20, 5000), "manual_gap_seconds": (30, 3600),
          "backfill_alert_hours": (0, 48), "max_signatures": (25, 1000), "catchup_budget_seconds": (30, 240),
          "catchup_interval_seconds": (30, 600), "stale_price_hours": (2, 168), "null_skip_cycles": (2, 50)}
THRESHOLDS = (25, 50, 100, 250, 500, 1000, 5000)
_CB_RE = re.compile(r"^htrack:(home|trades|refresh|thr|thr:(\d{1,7})|dig|grp|grp:on|grp:off|owncheck)$")
FOOT = "Admins only. Read-only, nothing is posted to the group. NFA, DYOR."
SOURCES = {}   # tests replace fetchers here by name
_io_lock = threading.RLock()
_cycle_lock = threading.Lock()
_snap_lock = threading.Lock()
_started = [False]
_digest_lock = threading.Lock()
FIRST_WAIT_SECONDS = 240
_last_manual = [0.0]
MAX_SIG_PAGES = 3          # M5: bounded paging of getSignaturesForAddress (up to 3 x max_signatures per listing)
NULL_SKIP_SECONDS = 3600   # L10: an unreadable tx is skipped after null_skip_cycles cycles or 1 hour
MONO = time.monotonic
_pace = {"gap": 0.0, "limited": False, "last_call": 0.0}   # M5: adaptive RPC pacing (grows after 429, eases back)


# ---------------- config ----------------
def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            c.update(json.load(f).get(SECTION) or {})
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("holder_tracker config read failed: %s\n" % type(e).__name__)
    for k, (lo, hi) in LIMITS.items():
        try:
            v = max(lo, min(hi, float(c.get(k, DEFAULTS[k]))))
            c[k] = v if isinstance(DEFAULTS[k], float) else int(v)
        except (TypeError, ValueError):
            c[k] = DEFAULTS[k]
    return c


def mode():
    m = str(cfg().get("mode", "off")).lower()
    return "admins" if m in ("admins", "public") else "off"   # admin tool: "public" still means admins only


def is_on():
    return False   # never on the public /tools menu


def handles(cmd):
    return cmd in COMMANDS and mode() != "off"


def prompt_text():
    return ICON + " " + NAME + ": type /holders for the $CCAT holder board or /bigbuys for big trades."


def redact_for_log(text):
    s = str(text or "")
    if GB.cmd_re(COMMANDS).match(s) and TS.is_secret(s):
        return "/holders [secret removed]"
    return None


def mod_input_ok(rest):
    return not str(rest or "").strip()


def ccat_mint():
    """The official mint from config.json "contract_address". Must equal holder_rank_tg.CCAT_MINT (the holder list
    source), otherwise '' so nothing runs on a mismatched mint."""
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            ca = str(json.load(f).get("contract_address") or "").strip()
    except Exception:  # noqa: BLE001
        return ""
    return ca if ca and ca == HR.CCAT_MINT else ""


def _admin(B, frm):
    if mode() == "off":
        return False
    try:
        return bool(B.is_privileged({"from": frm or {}}))
    except Exception:  # noqa: BLE001
        return False


# ---------------- holder access (KEP-607, Dec 30 2026) ----------------
# Verified $CCAT holders can open the tracker in a private chat too. There is no Telegram-to-wallet link in the bot,
# so a holder verifies the same way the holder-only Bag Watch perk does: they send their PUBLIC wallet and its $CCAT
# balance is checked (bag_watch_tg.holder_check: at least bag_watch min_ccat, 1,000,000 $CCAT). The creator wallet
# GPSn5yrQYnXfpWBi4jNLPkihzE92SuJtick6uL2o12a7 never counts. Verified holders get a read-only view: no alert level,
# DM digest or group alert controls. Group alerts are never changed by a holder.
CREATOR_WALLET = "GPSn5yrQYnXfpWBi4jNLPkihzE92SuJtick6uL2o12a7"
HOLDER_RECHECK_SECONDS = 6 * 3600
HOLDER_VERIFY_GAP_SECONDS = 15
HOLDER_MAX_FAILS = 5
HOLDER_LOCK_SECONDS = 600
HOLDER_FOOT = "For verified $CCAT holders. Read-only, nothing is posted to the group. NFA, DYOR."
HOLDER_BALANCE_FN = None     # test hook: (wallet) -> ui balance or None
_holder_tries = {}           # uid -> [last attempt monotonic, fails, locked_until]


def holders_path():
    return os.path.join(DATA_DIR, "verified_holders.json")


def _load_holders():
    try:
        with open(holders_path(), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except FileNotFoundError:
        return {}
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("holder_tracker verified holders read failed: %s\n" % type(e).__name__)
        return {}


def _min_ccat():
    try:
        import bag_watch_tg
        return float(bag_watch_tg.cfg().get("min_ccat", 1000000)) if hasattr(bag_watch_tg, "cfg") else \
            float(bag_watch_tg.DEFAULTS.get("min_ccat", 1000000))
    except Exception:  # noqa: BLE001
        return 1000000.0


def _holder_balance(wallet):
    if HOLDER_BALANCE_FN is not None:
        return HOLDER_BALANCE_FN(wallet)
    import bag_watch_tg
    if bag_watch_tg.CCAT_MINT != HR.CCAT_MINT:
        return None
    return bag_watch_tg.ccat_balance(wallet)


def _bag_holder_check(wallet):
    """(ok, message) from Bag Watch's own holder gate (holders_only + min_ccat)."""
    import bag_watch_tg
    c = dict(bag_watch_tg.DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            c.update(json.load(f).get("bag_watch") or {})
    except Exception:  # noqa: BLE001
        sys.stderr.write("holder_tracker: bag_watch config unreadable, using defaults\n")
    if HOLDER_BALANCE_FN is not None:
        old = bag_watch_tg.CCAT_FN
        bag_watch_tg.CCAT_FN = HOLDER_BALANCE_FN
        try:
            return bag_watch_tg.holder_check(wallet, False, c)
        finally:
            bag_watch_tg.CCAT_FN = old
    return bag_watch_tg.holder_check(wallet, False, c)


def _excluded_holder_wallet(wallet):
    if wallet == CREATOR_WALLET:
        return True
    try:
        if wallet in HR.EXCLUDED_OWNERS or wallet in HR.EXCLUDED_TOKEN_ACCOUNTS:
            return True
        mapped = HR.owner_of_token_account(wallet)
        if mapped and (mapped == CREATOR_WALLET or mapped in HR.EXCLUDED_OWNERS):
            return True
    except Exception:  # noqa: BLE001
        return True   # cannot rule out an excluded wallet: fail closed
    return False


def is_verified_holder(uid):
    """True if this Telegram user verified a holder wallet and the last good check is recent enough. When a recheck
    is due, the wallet balance is read again; if it dropped below the minimum the verification is removed. If the
    balance can't be read, the earlier verification stands (a temporary RPC failure doesn't lock holders out)."""
    if mode() == "off" or uid is None:
        return False
    key = str(uid)
    with _io_lock:
        rec = _load_holders().get(key)
    if not isinstance(rec, dict) or not rec.get("wallet"):
        return False
    wallet = rec["wallet"]
    if _excluded_holder_wallet(wallet):
        return False
    now = CLOCK()
    if now - float(rec.get("checked_at") or 0) < HOLDER_RECHECK_SECONDS:
        return True
    try:
        bal = _holder_balance(wallet)
    except Exception:  # noqa: BLE001
        bal = None
    if bal is None:
        return True
    with _io_lock:
        d = _load_holders()
        if bal < _min_ccat():
            d.pop(key, None)
            _atomic_write(holders_path(), d)
            return False
        if key in d:
            d[key]["checked_at"] = now
            _atomic_write(holders_path(), d)
    return True


def holder_wallet_in(rest):
    """The public wallet in the text after /holders, or None."""
    words = str(rest or "").split()
    if words and words[0].lower() in ("verify", "wallet"):
        words = words[1:]
    if not words:
        return None
    try:
        kind, wallet = HR.classify(" ".join(words))
    except Exception:  # noqa: BLE001
        return None
    return wallet if kind == "wallet" else None


def guest_allowed(B, msg, rest, private):
    """Used by guided_tools: may this non-admin reach the tracker? Group: only an already verified holder (plain
    /holders from others stays an unknown command). Private: a verified holder, or /holders <public wallet>."""
    if mode() == "off":
        return False
    frm = msg.get("from") or {}
    uid = frm.get("id")
    if not uid or frm.get("is_bot"):
        return False
    if _pasted_secret(rest):
        return False
    if not private:
        return is_verified_holder(uid)
    if is_verified_holder(uid):
        return True
    words = str(rest or "").split()
    if words and words[0].lower() in ("threshold", "alert", "level"):
        return False
    return bool(words)


def _verify_holder(B, msg, uid, rest):
    """Private chat: check the public wallet after /holders and remember a passing holder. Returns True (handled)."""
    wallet = holder_wallet_in(rest)
    if not wallet:
        GB.send(B, msg, ICON + " The $CCAT Holder & Big-Buy Tracker is for verified $CCAT holders. To verify, type "
                "/holders followed by your PUBLIC Solana wallet address (the one you share to receive coins), like "
                "/holders <public wallet>. Never send a seed phrase or private key.", True,
                "command:/holders:verify_help")
        return True
    mono = MONO()
    t = _holder_tries.get(uid) or [0.0, 0, 0.0]
    if mono < t[2]:
        GB.send(B, msg, ICON + " Too many tries. Please try again in a few minutes.", True, "command:/holders:verify_locked")
        return True
    if mono - t[0] < HOLDER_VERIFY_GAP_SECONDS and t[0]:
        GB.send(B, msg, "\u23F3 One check at a time, please. Try again in a few seconds.", True,
                "command:/holders:verify_cooldown")
        return True
    t[0] = mono
    _holder_tries[uid] = t
    if len(_holder_tries) > 5000:
        _holder_tries.clear()
    if not ccat_mint():
        GB.send(B, msg, ICON + " The $CCAT tracker is paused right now. Please try again later.", True,
                "command:/holders:mint")
        return True
    if _excluded_holder_wallet(wallet):
        ok, why = False, ICON + " That address is the creator wallet, a pool, a locker or a burn address, not a holder " \
            "wallet, so it can't be used to verify."
    else:
        lookup = wallet
        try:
            mapped = HR.owner_of_token_account(wallet)
        except Exception:  # noqa: BLE001
            mapped = None
        if mapped:
            lookup = mapped
            if _excluded_holder_wallet(mapped):
                lookup = None
        if lookup is None:
            ok, why = False, ICON + " That address belongs to a pool, a locker, a burn address or the creator wallet, " \
                "so it can't be used to verify."
        else:
            try:
                ok, why = _bag_holder_check(lookup)
            except Exception:  # noqa: BLE001
                ok, why = False, None
            wallet = lookup
            if not ok and not why:
                why = ICON + " I couldn't check that wallet's $CCAT balance right now. Please try again in a minute."
    if not ok:
        t[1] += 1
        if t[1] >= HOLDER_MAX_FAILS:
            t[2] = mono + HOLDER_LOCK_SECONDS
            t[1] = 0
        _log(B, "holder_tracker_holder_verify_failed")
        GB.send(B, msg, why, True, "command:/holders:verify_failed")
        return True
    t[1] = 0
    if not OWNERSHIP_CHECK:
        return _mark_verified(B, msg, uid, wallet)
    return _start_ownership(B, msg, uid, wallet)


def _mark_verified(B, msg, uid, wallet):
    with _io_lock:
        d = _load_holders()
        d[str(uid)] = {"wallet": wallet, "checked_at": CLOCK()}
        _atomic_write(holders_path(), d)
    _log(B, "holder_tracker_holder_verified")
    GB.send(B, msg, "\u2705 Verified: that wallet holds $CCAT. Opening the $CCAT Holder & Big-Buy Tracker\u2026", True,
            "command:/holders:verified")
    return None   # verified: caller shows the board


# ---------------- wallet ownership check (KEP-607c, Dec 30 2026) ----------------
# A public wallet address alone doesn't prove the person controls it, so after the balance check passes the user gets a
# short one-time code and sends a tiny self-transfer (for example 0.000001 SOL) from that wallet to itself with the code
# as a Solana Memo. Verification happens only when they tap "I sent it" or send /holders check. Codes expire after
# 30 minutes. Uses the public RPC already used by the tracker (https://api.mainnet-beta.solana.com), with its retries.
OWNERSHIP_CHECK = True
OWNER_CODE_TTL = 30 * 60
OWNER_CHECK_GAP_SECONDS = 10
OWNER_SIG_LIMIT = 25
MEMO_PROGRAMS = ("MemoSq4gqABAXKb96qnH8TysNcWxMyWCqXgDLGmfcHr", "Memo1UhkJRfHyvLMcVucJwxXeuD728EqVDDwQDxFMNo")
_owner_checks = {}   # uid -> last check monotonic


def pending_path():
    return os.path.join(DATA_DIR, "pending_ownership.json")


def _load_pending():
    try:
        with open(pending_path(), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except FileNotFoundError:
        return {}
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("holder_tracker pending ownership read failed: %s\n" % type(e).__name__)
        return {}


def _save_pending(d):
    _atomic_write(pending_path(), d)
    try:
        os.chmod(pending_path(), 0o600)
    except OSError:
        pass


def _new_code():
    import secrets
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "CCAT-" + "".join(secrets.choice(alphabet) for _ in range(6))


def _owncheck_markup():
    return {"inline_keyboard": [[{"text": "\u2705 I sent it", "callback_data": "htrack:owncheck"}]]}


def _start_ownership(B, msg, uid, wallet):
    now = CLOCK()
    with _io_lock:
        d = _load_pending()
        rec = d.get(str(uid))
        if not (isinstance(rec, dict) and rec.get("wallet") == wallet and now - float(rec.get("created_at") or 0) < OWNER_CODE_TTL):
            rec = {"wallet": wallet, "code": _new_code(), "created_at": now}
        d[str(uid)] = rec
        for k in [k for k, v in d.items() if not isinstance(v, dict) or now - float(v.get("created_at") or 0) > 86400]:
            d.pop(k, None)
        _save_pending(d)
    left = max(1, int((OWNER_CODE_TTL - (now - float(rec["created_at"]))) // 60))
    text = ("\u2705 That wallet holds enough $CCAT. One more step to prove it's your wallet:\n\n"
            "1. From that same wallet, send a tiny amount of SOL to itself (for example 0.000001 SOL).\n"
            "2. Add this memo to that transaction (Solana Memo):\n%s\n"
            "3. Then tap \"I sent it\" below, or send /holders check.\n\n"
            "This code expires in %d minutes. Use your public wallet address only. Never send a seed phrase or "
            "private key, and never approve anything else." % (rec["code"], left))
    GB.send(B, msg, text, True, "command:/holders:ownership_code", markup=_owncheck_markup())
    _log(B, "holder_tracker_ownership_code_issued")
    return True


def _memo_texts(tx):
    out = []
    m = ((tx or {}).get("transaction") or {}).get("message") or {}
    ins = list(m.get("instructions") or [])
    for grp in ((tx or {}).get("meta") or {}).get("innerInstructions") or []:
        ins += list(grp.get("instructions") or [])
    for ix in ins:
        if not isinstance(ix, dict) or ix.get("programId") not in MEMO_PROGRAMS:
            continue
        p = ix.get("parsed")
        if isinstance(p, str):
            out.append(p)
        elif isinstance(p, dict):
            out.append(str(p.get("memo") or ""))
        elif ix.get("data"):
            out.append(_b58_text(ix.get("data")))
    for line in ((tx or {}).get("meta") or {}).get("logMessages") or []:
        mm = re.search(r'Memo \(len \d+\): "(.*)"\s*$', str(line))
        if mm:
            out.append(mm.group(1))
    return out


def _b58_text(data):
    alpha = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
    n = 0
    try:
        for ch in str(data):
            n = n * 58 + alpha.index(ch)
        raw = n.to_bytes((n.bit_length() + 7) // 8, "big")
        raw = b"\x00" * (len(str(data)) - len(str(data).lstrip("1"))) + raw
        return raw.decode("utf-8", "replace")
    except Exception:  # noqa: BLE001
        return ""


def _signed_by(tx, wallet):
    keys = (((tx or {}).get("transaction") or {}).get("message") or {}).get("accountKeys") or []
    for k in keys:
        if isinstance(k, dict) and k.get("pubkey") == wallet and k.get("signer"):
            return True
        if isinstance(k, str) and k == wallet:
            hdr = (((tx or {}).get("transaction") or {}).get("message") or {}).get("header") or {}
            return keys.index(wallet) < int(hdr.get("numRequiredSignatures") or 1)
    return False


def find_ownership_memo(wallet, code, since):
    """True if a successful transaction signed by wallet, no older than since, carries the code in a Memo.
    Raises on RPC failure."""
    sigs = rpc("getSignaturesForAddress", [wallet, {"limit": OWNER_SIG_LIMIT}]) or []
    for s in sigs:
        if not isinstance(s, dict) or s.get("err") is not None:
            continue
        bt = s.get("blockTime")
        if bt is not None and bt < since - 120:
            continue
        tx = rpc("getTransaction", [s.get("signature"), {"encoding": "jsonParsed", "maxSupportedTransactionVersion": 0}])
        if not tx or (tx.get("meta") or {}).get("err") is not None:
            continue
        bt = tx.get("blockTime")
        if bt is not None and bt < since - 120:
            continue
        if not _signed_by(tx, wallet):
            continue
        if any(code.upper() in t.upper() for t in _memo_texts(tx)):
            return True
    return False


OWNERSHIP_FIND_FN = None   # test hook


def _check_ownership(B, msg, uid):
    now = CLOCK()
    mono = MONO()
    if mono - _owner_checks.get(uid, 0) < OWNER_CHECK_GAP_SECONDS and _owner_checks.get(uid):
        GB.send(B, msg, "\u23F3 One check at a time, please. Try again in a few seconds.", True,
                "command:/holders:ownership_cooldown")
        return True
    _owner_checks[uid] = mono
    if len(_owner_checks) > 5000:
        _owner_checks.clear()
    with _io_lock:
        rec = _load_pending().get(str(uid))
    if not isinstance(rec, dict) or not rec.get("wallet") or not rec.get("code"):
        GB.send(B, msg, ICON + " There's no pending wallet check. Send /holders <your public wallet> to start. "
                "Use your public wallet address only. Never send a seed phrase or private key.", True,
                "command:/holders:ownership_none")
        return True
    if now - float(rec.get("created_at") or 0) >= OWNER_CODE_TTL:
        with _io_lock:
            d = _load_pending()
            d.pop(str(uid), None)
            _save_pending(d)
        GB.send(B, msg, ICON + " That code expired (codes last 30 minutes). Send /holders <your public wallet> again "
                "to get a new code.", True, "command:/holders:ownership_expired")
        return True
    wallet = rec["wallet"]
    try:
        found = (OWNERSHIP_FIND_FN or find_ownership_memo)(wallet, rec["code"], float(rec["created_at"]))
    except Exception as e:  # noqa: BLE001
        _log(B, "holder_tracker_ownership_rpc_failed", error=type(e).__name__)
        GB.send(B, msg, ICON + " The free public Solana data source is busy right now, so I couldn't check yet. "
                "Your code is still valid: wait a minute, then tap \"I sent it\" or send /holders check again.", True,
                "command:/holders:ownership_busy", markup=_owncheck_markup())
        return True
    if not found:
        GB.send(B, msg, ICON + " I couldn't find a transaction from that wallet with the memo %s yet. If you just sent "
                "it, wait about 30 seconds and check again. Make sure the memo is exactly the code and the transaction "
                "was sent from that wallet." % rec["code"], True, "command:/holders:ownership_not_found",
                markup=_owncheck_markup())
        return True
    if _excluded_holder_wallet(wallet):
        return True
    try:
        ok, _why = _bag_holder_check(wallet)
    except Exception:  # noqa: BLE001
        ok = None
    if ok is False:
        GB.send(B, msg, ICON + " That wallet no longer holds at least 1,000,000 $CCAT, so it can't unlock the tracker.",
                True, "command:/holders:ownership_below_min")
        return True
    with _io_lock:
        d = _load_pending()
        d.pop(str(uid), None)
        _save_pending(d)
    _log(B, "holder_tracker_ownership_verified")
    _mark_verified(B, msg, uid, wallet)
    return run(B, dict(msg, text="/holders"), "", True)


def _src(name, fn):
    return SOURCES.get(name, fn)


def _log(B, action, **kw):
    try:
        if B is not None:
            B.log(action, **kw)
    except Exception:  # noqa: BLE001
        sys.stderr.write("holder_tracker: %s\n" % action)


# ---------------- disk ----------------
def _atomic_write(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, separators=(",", ":"))
    os.replace(tmp, path)
    if os.path.basename(path) == "verified_holders.json":
        try:
            os.chmod(path, 0o600)   # KEP-607: user-to-wallet links are private
        except OSError:
            pass


def load_state():
    st = {}
    try:
        with open(STATE_PATH, encoding="utf-8") as f:
            st = json.load(f)
    except FileNotFoundError:
        st = {}
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("holder_tracker state read failed: %s\n" % type(e).__name__)
        st = {}
    if not isinstance(st, dict):
        st = {}
    st.setdefault("threshold_usd", None)
    st.setdefault("group_alerts", False)
    st.setdefault("digest", {})
    st.setdefault("digest_queue", [])
    st.setdefault("last_sig", None)
    st.setdefault("last_trade_run", 0)
    st.setdefault("last_snapshot", 0)
    st.setdefault("last_digest", 0)
    st.setdefault("pool", None)
    st.setdefault("last_errors", [])
    return st


def save_state(st):
    st["digest_queue"] = st.get("digest_queue", [])[-50:]
    _atomic_write(STATE_PATH, st)


def _tail_lines(path, n):
    """Last n non-empty lines of a text file, read backwards in blocks (never the whole big file)."""
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            pos, buf = f.tell(), b""
            while pos > 0 and buf.count(b"\n") <= n:
                step = min(65536, pos)
                pos -= step
                f.seek(pos)
                buf = f.read(step) + buf
    except FileNotFoundError:
        return []
    lines = [ln for ln in buf.decode("utf-8", "replace").split("\n") if ln.strip()]
    if pos > 0 and lines:
        lines = lines[1:]   # first line may be cut
    return lines[-n:]


def _read_jsonl(path, limit=None):
    out = []
    if limit:
        src = _tail_lines(path, limit)
    else:
        try:
            with open(path, encoding="utf-8") as f:
                src = f.read().split("\n")
        except FileNotFoundError:
            return []
    for line in src:
        line = line.strip()
        if not line:
            continue
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    return out[-limit:] if limit else out


def _append_jsonl(path, rows, keep, key=None):
    """Append rows (skipping ones whose key is already stored), keeping the last keep rows."""
    with _io_lock:
        old = _read_jsonl(path, keep)
        if key:
            have = {r.get(key) for r in old}
            rows = [r for r in rows if r.get(key) not in have]
        old.extend(rows)
        old = old[-keep:]
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            for r in old:
                f.write(json.dumps(r, separators=(",", ":")) + "\n")
        os.replace(tmp, path)
        return rows


def _append_trend(row, keep):
    """Append one slim trend row; trim the file to keep rows only when it has grown to twice that."""
    with _io_lock:
        os.makedirs(os.path.dirname(TREND_PATH), exist_ok=True)
        with open(TREND_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, separators=(",", ":")) + "\n")
        try:
            big = os.path.getsize(TREND_PATH) > keep * 2 * 120
        except OSError:
            big = False
        if big:
            _append_jsonl(TREND_PATH, [], keep)


def _slim(snap):
    return {"ts": snap.get("ts"), "holders": snap.get("holders"), "basis": snap.get("basis"),
            "gt": snap.get("gt_holders")}


def load_latest():
    """{"latest": snap or None, "last_exact": snap or None}. Migrates a v1 snapshots.jsonl once."""
    with _io_lock:
        try:
            with open(LATEST_PATH, encoding="utf-8") as f:
                d = json.load(f)
            if isinstance(d, dict):
                return {"latest": d.get("latest"), "last_exact": d.get("last_exact")}
        except FileNotFoundError:
            pass
        except Exception as e:  # noqa: BLE001
            sys.stderr.write("holder_tracker latest read failed: %s\n" % type(e).__name__)
            return {"latest": None, "last_exact": None}
        old = _read_jsonl(SNAP_PATH) if os.path.exists(SNAP_PATH) else []
        d = {"latest": old[-1] if old else None,
             "last_exact": next((x for x in reversed(old) if x.get("basis") == "exact"), None)}
        if old:
            _atomic_write(LATEST_PATH, d)
            for x in old:
                _append_trend(_slim(x), cfg()["keep_snapshots"])
            os.replace(SNAP_PATH, SNAP_PATH + ".migrated")
        return d


def threshold(st=None):
    st = st if st is not None else load_state()
    try:
        v = float(st.get("threshold_usd"))
        if 1 <= v <= 1_000_000:
            return v
    except (TypeError, ValueError):
        pass
    return float(cfg()["big_trade_usd"])


# ---------------- HTTP ----------------
def _http(url, body=None, timeout=25):
    data = json.dumps(body).encode() if body is not None else None
    if not str(url).startswith("https://"):
        raise ValueError("https only")
    req = urllib.request.Request(url, data=data, headers=UA)  # noqa: S310 # nosec B310 - https only, fixed API hosts
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 # nosec B310 - https only, fixed API hosts
        return json.loads(r.read(20_000_000))


def rpc(method, params, tries=3):
    """One Solana public RPC call. Retries 429 / network errors with backoff (Retry-After honoured, max 30 s), never
    sleeps after the last try, and fails fast on other 4xx errors. Raises on failure."""
    fn = SOURCES.get("rpc")
    if fn is not None:
        return fn(method, params)
    last = None
    for i in range(tries):
        last_try = i == tries - 1
        try:
            d = _http(RPC, {"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
            if isinstance(d, dict) and "error" in d:
                code = (d["error"] or {}).get("code")
                last = RuntimeError("rpc error %s" % code)
                if code in (429, -32005, -32429):
                    _note_limited()
                    if not last_try:
                        SLEEP(2.5 * (i + 1))
                        continue
                raise last
            _note_ok()
            return d["result"]
        except urllib.error.HTTPError as e:
            last = e
            if e.code == 429:
                _note_limited()
            if e.code != 429 and 400 <= e.code < 500:
                break   # 400/403/404 won't recover
            if last_try:
                break
            wait = 2.5 * (i + 1)
            try:
                ra = (e.headers or {}).get("Retry-After")
                if ra is not None:
                    wait = max(0.0, min(30.0, float(ra)))
            except (TypeError, ValueError, AttributeError):
                pass
            SLEEP(wait)
        except (urllib.error.URLError, TimeoutError, ValueError, KeyError) as e:
            last = e
            if last_try:
                break
            SLEEP(1.5 * (i + 1))
    raise RuntimeError("rpc %s failed: %s" % (method, type(last).__name__))


def _note_limited():
    _pace["limited"] = True
    _pace["gap"] = min(8.0, max(2.0, _pace["gap"] * 2))


def _note_ok():
    if _pace["gap"] > 0:
        _pace["gap"] = max(0.0, _pace["gap"] * 0.9 - 0.05)


def tx_gap(c):
    """Seconds to wait between getTransaction calls: the configured gap, or more while RPC is rate limiting."""
    return max(float(c["rpc_gap_seconds"]), _pace["gap"])


def get_json(name, url):
    fn = SOURCES.get(name)
    if fn is not None:
        return fn(url)
    try:
        return _http(url)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("holder_tracker %s failed: %s\n" % (name, type(e).__name__))
        return None


# ---------------- market data ----------------
def _f(x):
    try:
        v = float(x)
        return v if v == v else None
    except (TypeError, ValueError):
        return None


def rugcheck(mint):
    d = get_json("rugcheck", RC % mint)
    return d if isinstance(d, dict) else {}


def find_pool(mint, rc=None):
    """Main pool: RugCheck markets (with vaults) first, GeckoTerminal biggest-reserve pool, then DexScreener."""
    rc = rc if rc is not None else rugcheck(mint)
    pool = None
    for m in rc.get("markets") or []:
        if isinstance(m, dict) and m.get("pubkey"):
            pool = {"address": m["pubkey"], "dex": str(m.get("marketType") or "pool"),
                    "vaults": [v for v in (m.get("liquidityA"), m.get("liquidityB")) if v], "src": "RugCheck"}
            break
    if pool is None:
        gt = get_json("gt_pools", GT + "/tokens/%s/pools" % mint)
        rows = []
        for p in (gt or {}).get("data") or []:
            a = p.get("attributes") or {}
            rows.append((_f(a.get("reserve_in_usd")) or 0, a.get("address") or "",
                         str((((p.get("relationships") or {}).get("dex") or {}).get("data") or {}).get("id") or "pool")))
        rows.sort(reverse=True)
        if rows and rows[0][1]:
            pool = {"address": rows[0][1], "dex": rows[0][2], "vaults": [], "src": "GeckoTerminal"}
    if pool is None:
        ds = get_json("ds_pairs", DS + "/token-pairs/v1/solana/%s" % mint)
        if isinstance(ds, list) and ds:
            ds.sort(key=lambda p: -((_f((p.get("liquidity") or {}).get("usd")) or 0)))
            if ds[0].get("pairAddress"):
                pool = {"address": ds[0]["pairAddress"], "dex": str(ds[0].get("dexId") or "pool"), "vaults": [],
                        "src": "DexScreener"}
    return pool


def market(mint, pool_addr):
    """Price, FDV, liquidity, quote price and 24h numbers. GeckoTerminal pool first, DexScreener as backup."""
    out = {"price": None, "fdv": None, "liq": None, "quote_price": None, "vol24": None, "buys24": None,
           "sells24": None, "src": None}
    if pool_addr:
        d = get_json("gt_pool", GT + "/pools/%s" % pool_addr)
        a = ((d or {}).get("data") or {}).get("attributes") or {}
        if a:
            tx = ((a.get("transactions") or {}).get("h24")) or {}
            out.update(price=_f(a.get("base_token_price_usd")), fdv=_f(a.get("fdv_usd")),
                       liq=_f(a.get("reserve_in_usd")), quote_price=_f(a.get("quote_token_price_usd")),
                       vol24=_f((a.get("volume_usd") or {}).get("h24")), buys24=tx.get("buys"),
                       sells24=tx.get("sells"), src="GeckoTerminal")
    if out["price"] is None:
        d = get_json("ds_tokens", DS + "/latest/dex/tokens/%s" % mint)
        pairs = [p for p in (d or {}).get("pairs") or [] if (p.get("baseToken") or {}).get("address") == mint]
        if pairs:
            p = max(pairs, key=lambda x: _f((x.get("liquidity") or {}).get("usd")) or 0)
            out.update(price=_f(p.get("priceUsd")), fdv=_f(p.get("fdv")), liq=_f((p.get("liquidity") or {}).get("usd")),
                       vol24=_f((p.get("volume") or {}).get("h24")), src="DexScreener")
    return out


def gt_trades(pool_addr):
    """{tx_hash: trade} from GeckoTerminal's last-24h trade list (exact USD per trade)."""
    out = {}
    if not pool_addr:
        return out
    d = get_json("gt_trades", GT + "/pools/%s/trades" % pool_addr)
    for t in (d or {}).get("data") or []:
        a = t.get("attributes") or {}
        if a.get("tx_hash"):
            out[a["tx_hash"]] = {"usd": _f(a.get("volume_in_usd")), "kind": a.get("kind"),
                                 "from": a.get("tx_from_address")}
    return out


WSOL = "So11111111111111111111111111111111111111112"
QUOTE_MINTS = (WSOL, "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v", "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB")


def discover_vaults(mint, pool_addr):
    """M3: $CCAT token accounts owned by the pool address or by a known pool authority (public RPC).
    L14: also the same owner's quote vault (a SOL / USDC / USDT or COST token account), so trades can be priced from
    the pool's quote amount instead of $CCAT x price."""
    owners = [pool_addr] + [o for o, n in HR.EXCLUDED_OWNERS.items() if "pool" in n.lower()]
    out = []
    for o in owners:
        try:
            res = rpc("getTokenAccountsByOwner", [o, {"mint": mint}, {"encoding": "jsonParsed"}])
        except Exception as e:  # noqa: BLE001
            print("holder_tracker vault lookup failed for %s: %s" % (o[:6], e), file=sys.stderr)
            continue
        for a in (res or {}).get("value") or []:
            if a.get("pubkey") and a["pubkey"] not in out:
                out.append(a["pubkey"])
        if out:
            out.extend(q for q in _quote_vaults(o, mint) if q not in out)
            break
    return out


def _quote_vaults(owner, mint):
    """L14: token accounts of the pool owner holding something other than $CCAT (best effort, [] on failure)."""
    found = []
    try:
        res = rpc("getTokenAccountsByOwner", [owner, {"programId": "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"},
                                              {"encoding": "jsonParsed"}])
    except Exception as e:  # noqa: BLE001
        print("holder_tracker quote vault lookup failed for %s: %s" % (owner[:6], e), file=sys.stderr)
        return []
    for a in (res or {}).get("value") or []:
        try:
            m = a["account"]["data"]["parsed"]["info"]["mint"]
        except (KeyError, TypeError):
            continue
        if a.get("pubkey") and m and m != mint:
            found.append((0 if m in QUOTE_MINTS else 1, a["pubkey"]))
    found.sort()
    return [p for _k, p in found[:3]]


# ---------------- holders ----------------
def _bx_known():
    try:
        if BX_DIR not in sys.path:
            sys.path.insert(0, BX_DIR)
        from bxray import known_accounts as KA
        return dict(KA.WELL_KNOWN)
    except Exception:  # noqa: BLE001
        return {}


def label_map(rc, pool):
    """{address: (label, kind)} for token accounts and owner wallets. kind: pool | locker | burn | exchange | creator."""
    lab = {}
    for addr, name in HR.EXCLUDED_TOKEN_ACCOUNTS.items():
        lab[addr] = (name, "locker" if "locker" in name.lower() else "pool")
    for addr, name in HR.EXCLUDED_OWNERS.items():
        lab[addr] = (name, "burn" if "burn" in name.lower() else "pool")
    for addr, info in _bx_known().items():
        t = str(info.get("type") or "").upper()
        lab.setdefault(addr, (str(info.get("name") or "known"), "burn" if t == "BURN" else "exchange"))
    for addr, info in ((rc or {}).get("knownAccounts") or {}).items():
        if not isinstance(info, dict):
            continue
        t = str(info.get("type") or "").upper()
        kind = {"AMM": "pool", "LOCKER": "locker", "BURN": "burn", "CREATOR": "creator", "CEX": "exchange",
                "EXCHANGE": "exchange"}.get(t)
        name = str(info.get("name") or t.title() or "known")
        if kind is None:   # L5: unknown type -> counted as a person, label kept
            kind, name = "other", "%s (RugCheck: %s)" % (name, t or "?")
            sys.stderr.write("holder_tracker: unknown RugCheck account type %r\n" % t[:20])
        lab[addr] = (name, kind)
    if pool:
        for v in pool.get("vaults") or []:
            lab.setdefault(v, ("%s pool vault" % pool.get("dex", "pool"), "pool"))
        lab.setdefault(pool["address"], ("%s pool" % pool.get("dex", "pool"), "pool"))
    return lab


PEOPLE = (None, "creator", "exchange", "unverified", "other")   # H1/L5: unchecked + unknown-type owners count as people


def take_snapshot(mint, rc=None, pool=None):
    """Full holder snapshot. Returns dict; raises only if neither the full list nor the top-20 fallback works."""
    rc = rc if rc is not None else rugcheck(mint)
    labels = label_map(rc, pool)
    sup = rpc("getTokenSupply", [mint])["value"]
    supply, dec = int(sup["amount"]), int(sup["decimals"])
    snap = {"ts": CLOCK(), "mint": mint, "supply": supply, "decimals": dec, "basis": "exact", "errors": []}
    try:
        accounts = _src("accounts", HR.fetch_accounts)()
        per_owner, per_acct_owner, n_accts = {}, {}, 0
        for a in accounts:
            info = a["account"]["data"]["parsed"]["info"]
            if info.get("mint") != mint:
                continue
            n_accts += 1
            amount = int(info["tokenAmount"]["amount"])
            if amount <= 0:
                continue
            owner = info["owner"]
            per_owner[owner] = per_owner.get(owner, 0) + amount
            per_acct_owner.setdefault(owner, []).append(a.get("pubkey"))
        if not per_owner:
            raise ValueError("empty holder list")
        try:
            programs = _src("owner_programs", HR._owner_programs)(list(per_owner))
        except Exception as e:  # noqa: BLE001 - H1: a failed owner check makes the snapshot partial, not wrong
            programs = {}
            snap["errors"].append("owner type check failed (%s)" % type(e).__name__)
        if not isinstance(programs, dict):
            programs = {}
        unverified = 0
        rows = []
        for owner, amount in per_owner.items():
            lb = labels.get(owner)
            if lb is None:
                for acct in per_acct_owner.get(owner, []):
                    if acct in labels:
                        lb = labels[acct]
                        break
            if lb is None and owner not in programs:   # H1: unchecked -> counted as a person, snapshot partial
                unverified += 1
                lb = ("owner type unchecked", "unverified")
            elif lb is None and programs[owner] not in (None, SYSTEM_PROGRAM):
                lb = ("program-owned account (pool/vault?)", "program")
            rows.append({"owner": owner, "amt": amount, "label": lb[0] if lb else None, "kind": lb[1] if lb else None})
        rows.sort(key=lambda r: -r["amt"])
        snap["token_accounts"] = n_accts
        snap["holders"] = sum(1 for r in rows if r["kind"] in PEOPLE)
        snap["rows"] = rows[:300]
        if unverified:
            snap["basis"] = "partial"
            snap["unverified"] = unverified
            snap["errors"].append("owner type check failed for %d wallet%s: counted as holders, so the count may be "
                                  "slightly high; holder changes not compared this time"
                                  % (unverified, "" if unverified == 1 else "s"))
    except Exception as e:  # noqa: BLE001 - fall back to the top-20 token accounts + GeckoTerminal count
        snap["errors"].append("full holder list failed (%s)" % type(e).__name__)
        res = rpc("getTokenLargestAccounts", [mint])["value"]
        rows = []
        for r in res:
            addr = r.get("address")
            lb = labels.get(addr)
            rows.append({"owner": addr, "amt": int(r.get("amount") or 0), "label": lb[0] if lb else None,
                         "kind": lb[1] if lb else None, "token_account": True})
        snap["rows"] = rows
        snap["basis"] = "top20_only"
        snap["holders"] = None
    info = get_json("gt_info", GT + "/tokens/%s/info" % mint)
    h = ((((info or {}).get("data") or {}).get("attributes") or {}).get("holders") or {})
    snap["gt_holders"] = h.get("count") if isinstance(h.get("count"), int) else None
    snap["rc_total_holders"] = rc.get("totalHolders") if isinstance(rc.get("totalHolders"), int) else None
    if snap["holders"] is None and snap["gt_holders"] is not None:
        snap["holders_estimate"] = snap["gt_holders"]
    return snap


def diff(prev, cur, whale_pct=1.0, reduction_pct=25):
    """Changes between two snapshots: new whales, big reductions, sold out, big adds. People only (no pools)."""
    out = {"new_whales": [], "reductions": [], "sold_out": [], "increases": [], "holders_delta": None}
    if not prev or not cur or prev.get("basis") != "exact" or cur.get("basis") != "exact":
        return out
    sup = cur.get("supply") or 1
    whale = sup * whale_pct / 100.0

    def people(s):
        return {r["owner"]: r["amt"] for r in s.get("rows") or [] if r.get("kind") in PEOPLE}

    def floor(s):
        """L13: only the top 300 rows are stored. If a snapshot is cut at 300, a wallet missing from it may simply sit
        below the 300th row, so amounts at or under that row's amount can't be judged."""
        rows = s.get("rows") or []
        return min((r.get("amt") or 0) for r in rows) if len(rows) >= 300 else None

    p, c = people(prev), people(cur)
    p_floor, c_floor = floor(prev), floor(cur)
    for o, now_amt in c.items():
        before = p.get(o, 0)
        if o not in p and p_floor is not None and now_amt <= p_floor:
            continue   # L13: wasn't stored last time, not necessarily new
        if now_amt >= whale and before < whale:
            out["new_whales"].append({"owner": o, "amt": now_amt, "before": before})
        elif before and now_amt > before and (now_amt - before) >= whale / 2:
            out["increases"].append({"owner": o, "amt": now_amt, "before": before})
    for o, before in p.items():
        now_amt = c.get(o, 0)
        if o not in c and c_floor is not None and before <= c_floor:
            continue   # L13: dropped out of the stored top 300, not necessarily sold
        if before >= whale / 10 and now_amt < before * (1 - reduction_pct / 100.0):
            (out["sold_out"] if now_amt == 0 else out["reductions"]).append({"owner": o, "amt": now_amt,
                                                                               "before": before})
    if isinstance(prev.get("holders"), int) and isinstance(cur.get("holders"), int):
        out["holders_delta"] = cur["holders"] - prev["holders"]
    for k in ("new_whales", "reductions", "sold_out", "increases"):
        out[k].sort(key=lambda r: -max(r["amt"], r["before"]))
    return out


def snapshots(limit=None):
    """The latest full snapshot as a one-item list (or []). Full rows are only kept for the latest one (M4)."""
    snap = load_latest()["latest"]
    return [snap] if snap else []


def trend_limit():
    """L14: enough slim rows to cover 7 days at the configured snapshot interval (at least 500)."""
    iv = max(1, int(cfg()["snapshot_interval_seconds"]))
    return max(500, int(7 * 86400 / iv) + 20)


def trend_rows(limit=None):
    return _read_jsonl(TREND_PATH, limit or trend_limit())


def trend(snaps, now=None):
    """[(label, holders, ts)] for now, ~1h, ~24h, ~7d ago, from slim trend rows (exact ones only)."""
    now = now or CLOCK()
    ex = [x for x in snaps if isinstance(x.get("holders"), int) and x.get("basis", "exact") == "exact"]
    if not ex:
        return []
    out = [("now", ex[-1]["holders"], ex[-1]["ts"])]
    for label, ago in (("1h ago", 3600), ("24h ago", 86400), ("7d ago", 7 * 86400)):
        older = [x for x in ex if x["ts"] <= now - 0.75 * ago]
        if older and older[-1]["ts"] < ex[-1]["ts"]:
            x = older[-1]
            out.append((label, x["holders"], x["ts"]))
    return out


def run_snapshot(B=None, force=False):
    """Take and save one snapshot, diffed against the last EXACT one. Returns (snapshot, changes) or (None, None)."""
    mint = ccat_mint()
    if not mint:
        return None, None
    if not _snap_lock.acquire(blocking=False):
        return None, None
    try:
        c = cfg()
        st = load_state()
        if not force and CLOCK() - float(st.get("last_snapshot") or 0) < c["snapshot_interval_seconds"]:
            return None, None
        rc = rugcheck(mint)
        pool = st.get("pool") or find_pool(mint, rc)
        t0 = time.monotonic()
        try:
            snap = take_snapshot(mint, rc, pool)
            snap["seconds"] = round(time.monotonic() - t0, 1)
        except Exception as e:  # noqa: BLE001 - try again next loop, don't hammer
            with _io_lock:
                st = load_state()
                st["last_snapshot"] = CLOCK() - c["snapshot_interval_seconds"] + 600
                save_state(st)
            _log(B, "holder_tracker_snapshot_failed", error=type(e).__name__)
            return None, None
        lat = load_latest()
        prev = lat["last_exact"]
        ch = diff(prev, snap, c["whale_pct"], c["reduction_pct"])   # empty unless BOTH are exact (H1)
        snap["changes"] = ch
        snap["compared_to"] = prev.get("ts") if prev and snap.get("basis") == "exact" else None
        with _io_lock:
            _atomic_write(LATEST_PATH, {"latest": snap,
                                        "last_exact": snap if snap.get("basis") == "exact" else prev})
            _append_trend(_slim(snap), c["keep_snapshots"])
            st = load_state()
            st["last_snapshot"] = snap["ts"]
            if any(ch[k] for k in ("new_whales", "reductions", "sold_out")):
                st["digest_queue"].append({"type": "changes", "ts": snap["ts"],
                                           "lines": change_lines(ch, snap.get("supply") or 0)[:10]})
            save_state(st)
        _log(B, "holder_tracker_snapshot", holders=snap.get("holders"), basis=snap.get("basis"),
             errors=len(snap.get("errors") or []))
        return snap, ch
    finally:
        _snap_lock.release()


# ---------------- trades ----------------
def _raw(b):
    try:
        return int((b.get("uiTokenAmount") or {}).get("amount") or 0)
    except (TypeError, ValueError):
        return 0


def parse_trade(tx, mint, pool_accounts, pool_owners=()):
    """A swap through the pool, from a getTransaction jsonParsed result, or None if the pool's $CCAT didn't move.
    Pool vault $CCAT down = someone bought; up = someone sold."""
    if not isinstance(tx, dict) or not tx.get("meta") or tx["meta"].get("err"):
        return None
    meta = tx["meta"]
    try:
        keys = [k["pubkey"] if isinstance(k, dict) else k for k in tx["transaction"]["message"]["accountKeys"]]
    except (KeyError, TypeError):
        return None
    pre = {b["accountIndex"]: b for b in meta.get("preTokenBalances") or []}
    post = {b["accountIndex"]: b for b in meta.get("postTokenBalances") or []}
    pool_ccat, quote, owners = 0, {}, {}
    for i in set(pre) | set(post):
        b = post.get(i) or pre.get(i)
        d = _raw(post.get(i) or {}) - _raw(pre.get(i) or {})
        if not d:
            continue
        acct = keys[i] if i < len(keys) else None
        is_pool = acct in pool_accounts or b.get("owner") in pool_owners
        dec = int((b.get("uiTokenAmount") or {}).get("decimals") or 0)
        if b.get("mint") == mint:
            if is_pool:
                pool_ccat += d
            else:
                owners[b.get("owner")] = owners.get(b.get("owner"), 0) + d
        elif is_pool:
            q = quote.setdefault(b.get("mint"), [0, dec])
            q[0] += d
    if pool_ccat == 0:
        return None
    kind = "buy" if pool_ccat < 0 else "sell"
    want = 1 if kind == "buy" else -1
    cands = [(abs(v), o) for o, v in owners.items() if o and v * want > 0]
    trader = max(cands)[1] if cands else (keys[0] if keys else None)
    qm, qv = None, None
    if quote:
        qm, (qraw, qdec) = max(quote.items(), key=lambda kv: abs(kv[1][0]))
        qv = abs(qraw) / (10 ** qdec)
    sigs = (tx.get("transaction") or {}).get("signatures") or [None]
    return {"sig": sigs[0], "ts": tx.get("blockTime"), "kind": kind, "ccat_raw": abs(pool_ccat), "trader": trader,
            "quote_mint": qm, "quote_amt": qv}


def price_trade(t, mk, gtt, decimals):
    """USD value: GeckoTerminal trade value, else quote amount x quote price, else $CCAT amount x price."""
    g = gtt.get(t.get("sig") or "")
    if g and g.get("usd") is not None:
        t["usd"], t["usd_src"] = g["usd"], "GeckoTerminal"
    elif t.get("quote_amt") is not None and mk.get("quote_price"):
        t["usd"], t["usd_src"] = t["quote_amt"] * mk["quote_price"], "approx (quote x current price)"
    elif mk.get("price"):
        t["usd"], t["usd_src"] = t["ccat_raw"] / (10 ** decimals) * mk["price"], "approx ($CCAT x current price)"
    else:
        t["usd"], t["usd_src"] = None, "no price"
    return t


def is_old(t):
    """L2: a trade priced at today's price long after it happened (backfill) is never a 'big trade'."""
    if "old_price" in t:
        return bool(t["old_price"])
    return t.get("usd_src") != "GeckoTerminal"   # v1 rows were all backfill / today's price


def list_signatures(pool_addr, last_sig, limit, stats, before=None):
    """M2/M5: new pool signatures since last_sig, newest first, paged with 'before' (bounded to MAX_SIG_PAGES pages).
    Returns (sigs, complete) or (None, False) if the first call failed. complete=False means even older signatures
    exist beyond the last page."""
    out, complete = [], True
    seen = set()
    oldest = before
    for page in range(MAX_SIG_PAGES):
        params = {"limit": limit, "until": last_sig}
        if before:
            params["before"] = before
        try:
            got = rpc("getSignaturesForAddress", [pool_addr, params])
        except Exception as e:  # noqa: BLE001
            if page == 0:
                stats["errors"].append("signatures: %s" % type(e).__name__)
                return None, False, None
            stats["errors"].append("signature page %d: %s" % (page + 1, type(e).__name__))
            complete = False
            break
        got = [x for x in got or [] if isinstance(x, dict) and x.get("signature")]
        for x in got:
            if x["signature"] not in seen:
                seen.add(x["signature"])
                out.append(x)
        if len(got) < limit:
            break
        before = got[-1]["signature"]
        oldest = before
    else:
        complete = False
    if not complete:
        stats["errors"].append("over %d new pool signatures since the last check; older ones are read on the next "
                               "catch-up" % (limit * MAX_SIG_PAGES))
    return out, complete, oldest


def run_trades(B=None, force=False, now=None):
    """One big-trade check. Returns stats. Lists new pool signatures (paged, bounded), then parses them oldest first,
    rpc_gap apart, in batches of max_tx_per_cycle. M5: while a backlog remains and the time budget
    (catchup_budget_seconds) allows, it keeps going with the next batch straight away, and anything still unread is
    kept in state["backlog"] and continued on the next loop pass (about a minute later) instead of a full interval."""
    stats = {"new_sigs": 0, "parsed": 0, "trades": 0, "big": 0, "errors": [], "skipped": None, "pending": 0}
    t0 = MONO()
    mint = ccat_mint()
    if not mint:
        stats["skipped"] = "mint mismatch or missing"
        return stats
    if not _cycle_lock.acquire(blocking=False):
        stats["skipped"] = "already running"
        return stats
    try:
        c = cfg()
        now = now or CLOCK()
        st = load_state()
        behind = bool(st.get("backlog")) or int(st.get("pending_sigs") or 0) > 0
        due_after = min(c["trade_interval_seconds"], c["catchup_interval_seconds"]) if behind \
            else c["trade_interval_seconds"]
        if not force and now - float(st.get("last_trade_run") or 0) < due_after:
            stats["skipped"] = "not due"
            return stats
        pool = st.get("pool")
        if not pool or not pool.get("vaults") or now - float(pool.get("found_at") or 0) > 6 * 3600:
            old_pool = pool
            p = find_pool(mint)
            if p:
                if (old_pool and old_pool.get("vaults") and p.get("address") == old_pool.get("address")
                        and not p.get("vaults")):   # L11: a refresh without vaults keeps the known vaults
                    p["vaults"] = list(old_pool["vaults"])
                    if old_pool.get("vault_src"):
                        p["vault_src"] = old_pool["vault_src"]
                p["found_at"] = now
                pool = p
        if pool and not pool.get("vaults"):
            v = discover_vaults(mint, pool["address"])
            if v:
                pool["vaults"], pool["vault_src"] = v, "Solana RPC"
        if not pool or not pool.get("vaults"):
            stats["errors"].append("no pool found" if not pool else "pool vaults unknown, trades not tracked")
            with _io_lock:   # M3: a vault-less pool is never cached and last_sig never moves
                st = load_state()
                st.update(last_trade_run=now, pool=None, last_errors=stats["errors"])
                save_state(st)
            _log(B, "holder_tracker_no_vaults", pool=bool(pool))
            return stats
        mk = market(mint, pool["address"])
        gtt = gt_trades(pool["address"])
        backfill = not st.get("last_sig")
        complete = True
        if backfill:
            try:
                sigs = rpc("getSignaturesForAddress", [pool["address"], {"limit": 25}])
            except Exception as e:  # noqa: BLE001
                stats["errors"].append("signatures: %s" % type(e).__name__)
                sigs = None
        else:
            # M5: unread signatures from earlier cycles come first (oldest), then anything newly listed
            backlog = [x for x in st.get("backlog") or [] if isinstance(x, dict) and x.get("signature")]
            listed_until = st.get("backlog_until") or st["last_sig"]
            was_complete = bool(st.get("backlog_complete", True))
            before = st.get("backlog_before") if (backlog or not was_complete) else None
            fresh, complete, oldest_listed = list_signatures(pool["address"], listed_until, c["max_signatures"],
                                                             stats, before=before)
            if fresh is None and not backlog:
                sigs = None
            else:
                known = {x["signature"] for x in backlog}
                # fresh is newest first; older pages (after 'before') are older than the saved backlog
                sigs = list(backlog) + [x for x in (fresh or []) if x["signature"] not in known]   # newest first
                if fresh is None:
                    complete, oldest_listed = was_complete, st.get("backlog_before")
        if sigs is None:
            with _io_lock:
                st = load_state()
                st.update(last_trade_run=now, pool=pool, market=mk, last_errors=stats["errors"])
                save_state(st)
            return stats
        sigs = [x for x in sigs if not x.get("err") and x.get("signature")]
        stats["new_sigs"] = len(sigs)
        if not backfill and not complete:
            # M5: the listing didn't reach last_sig yet. Keep what was listed and page further back next pass
            # (about a minute later) before reading, so trades are still read oldest first with no gap.
            with _io_lock:
                st = load_state()
                st.update(last_trade_run=now, pool=pool, market=mk, last_errors=stats["errors"])
                st["backlog"] = [{"signature": x["signature"], "blockTime": x.get("blockTime")} for x in sigs]
                st["backlog_until"] = listed_until
                st["backlog_before"] = oldest_listed
                st["backlog_complete"] = False
                st["pending_sigs"] = len(sigs)
                st["pending_oldest_ts"] = min((x.get("blockTime") for x in sigs if x.get("blockTime")), default=None)
                st["pending_more"] = True
                save_state(st)
            stats["pending"] = len(sigs)
            stats["listing_incomplete"] = True
            return stats
        if backfill:   # first run: read the NEWEST trades, then follow on from the newest signature
            order = sigs[: c["max_tx_per_cycle"]]
        else:          # later runs: oldest first, so last_sig only moves past what was read
            order = list(reversed(sigs))
        try:
            dec = int(((snapshots(1) or [{}])[-1]).get("decimals") or 6)
        except (TypeError, ValueError):
            dec = 6
        pool_accounts = set(pool.get("vaults") or []) | set(HR.EXCLUDED_TOKEN_ACCOUNTS) | {pool["address"]}
        pool_owners = {o for o, n in HR.EXCLUDED_OWNERS.items() if "pool" in n.lower()}
        have = {t.get("sig") for t in trades(c["keep_trades"])}
        new, last_ok, failed = [], st.get("last_sig"), False
        old_cut = now - c["backfill_alert_hours"] * 3600
        stale_cut = now - max(c["stale_price_hours"], c["backfill_alert_hours"]) * 3600
        thr = threshold(st)
        nulls = dict(st.get("null_retries") or {}) if isinstance(st.get("null_retries"), dict) else {}
        budget = float(c["catchup_budget_seconds"])
        per_batch = c["max_tx_per_cycle"]
        idx, in_batch, done_sigs = 0, 0, set()
        _pace["limited"] = False
        while idx < len(order):
            if not backfill and idx > 0 and in_batch >= per_batch:
                # M5: next batch straight away while there is time left and RPC isn't pushing back
                if MONO() - t0 >= budget or _pace["limited"]:
                    break
                in_batch = 0
            x = order[idx]
            sig = x["signature"]
            if sig in have:
                if not backfill:
                    last_ok = sig
                done_sigs.add(sig)
                idx += 1
                continue
            try:
                tx = rpc("getTransaction", [sig, {"encoding": "jsonParsed", "maxSupportedTransactionVersion": 1}])
            except Exception as e:  # noqa: BLE001
                stats["errors"].append("transaction: %s" % type(e).__name__)
                failed = True
                break
            in_batch += 1
            if tx is None:
                # L3: not indexed yet -> retry next cycle, don't move past it. L10: unless it keeps coming back null.
                rec = nulls.get(sig) if isinstance(nulls.get(sig), dict) else {"n": 0, "first": now}
                rec["n"] = int(rec.get("n") or 0) + 1
                rec.setdefault("first", now)
                if rec["n"] >= c["null_skip_cycles"] or now - float(rec.get("first") or now) >= NULL_SKIP_SECONDS:
                    stats["errors"].append("skipped unreadable tx %s (public RPC kept returning nothing)" % sig[:8])
                    nulls.pop(sig, None)
                    if not backfill:
                        last_ok = sig
                    done_sigs.add(sig)
                    idx += 1
                    stats["skipped_unreadable"] = stats.get("skipped_unreadable", 0) + 1
                    continue
                nulls[sig] = rec
                stats["errors"].append("a pool transaction isn't available from public RPC yet; will retry")
                failed = True
                break
            nulls.pop(sig, None)
            if not backfill:
                last_ok = sig
            done_sigs.add(sig)
            idx += 1
            stats["parsed"] += 1
            t = parse_trade(tx, mint, pool_accounts, pool_owners)
            if t:
                t["sig"] = t.get("sig") or sig
                t["ts"] = t.get("ts") or x.get("blockTime")
                price_trade(t, mk, gtt, dec)
                t["priced_at"] = now
                ts = t.get("ts") or 0
                if backfill:   # first run reads history: old trades priced at today's price are never big
                    t["old_price"] = bool(ts < old_cut and t["usd_src"] != "GeckoTerminal")
                else:
                    # M5: judged by the trade's own block time. A trade read late only because the tracker was behind
                    # keeps its big flag; only a price that is really stale (older than stale_price_hours) is "old".
                    t["old_price"] = bool(ts < stale_cut and t["usd_src"] != "GeckoTerminal")
                    if ts < old_cut:
                        t["late_read"] = True
                t["big"] = bool(t["usd"] is not None and t["usd"] >= thr and not t["old_price"])
                new.append(t)
            if idx < len(order):
                SLEEP(tx_gap(c))
        if backfill:
            last_ok = sigs[0]["signature"] if sigs and not failed else None
            new.reverse()   # store oldest first like later runs
            remaining = []
        else:
            remaining = [x for x in order if x["signature"] not in done_sigs]
        if stats["parsed"] >= 10 and not new:
            stats["errors"].append("read %d pool transactions but found no swaps; pool vault detection may be wrong"
                                   % stats["parsed"])
            _log(B, "holder_tracker_no_swaps_warning", parsed=stats["parsed"])
        if new:
            new = _append_jsonl(TRADES_PATH, new, c["keep_trades"], key="sig")
        stats["trades"] = len(new)
        # digest gets every big trade; group alerts (OFF by default) only get big buys from the last 2 h
        bigs = [t for t in new if t["big"]]
        alert_bigs = [t for t in bigs if (t.get("ts") or 0) >= old_cut]
        stats["big"] = len(bigs)
        stats["pending"] = len(remaining)
        stats["seconds"] = round(MONO() - t0, 1)
        with _io_lock:
            st = load_state()
            st.update(last_trade_run=now, pool=pool, market=mk, last_sig=last_ok, last_errors=stats["errors"])
            if not backfill:
                st["backlog"] = [{"signature": x["signature"], "blockTime": x.get("blockTime")}
                                 for x in reversed(remaining)]   # newest first, like the RPC list
                st["backlog_until"] = sigs[0]["signature"] if sigs else listed_until
                st["backlog_complete"] = True
                st["backlog_before"] = None
                st["pending_more"] = False
                if not remaining:
                    st["backlog_until"] = last_ok
            st["pending_sigs"] = len(remaining)
            oldest = min((x.get("blockTime") for x in remaining if x.get("blockTime")), default=None)
            st["pending_oldest_ts"] = oldest
            st["null_retries"] = dict(list(nulls.items())[-20:])
            for t in bigs:
                st["digest_queue"].append({"type": "trade", "sig": t["sig"], "ts": t.get("ts")})
            save_state(st)
        if alert_bigs:
            group_alert(B, alert_bigs, st)
        maybe_digest(B)
        _log(B, "holder_tracker_trades", **{k: (len(v) if isinstance(v, list) else v) for k, v in stats.items()})
        return stats
    finally:
        _cycle_lock.release()


def trades(limit=200):
    return _read_jsonl(TRADES_PATH, limit)


# ---------------- formatting ----------------
def ptime(ts, with_day=True):
    """Vancouver time with its real zone name (PST in winter, PDT in summer)."""
    try:
        d = datetime.fromtimestamp(float(ts), PT)
    except (TypeError, ValueError, OSError):
        return "?"
    t = d.strftime("%I:%M %p").lstrip("0") + " " + d.strftime("%Z")
    return (d.strftime("%b ") + str(d.day) + ", " + t) if with_day else t


def short(a):
    a = str(a or "?")
    return a if len(a) <= 10 else a[:4] + "\u2026" + a[-4:]


def money(x):
    if x is None:
        return "?"
    if x >= 1e6:
        return "$%.2fM" % (x / 1e6)
    if x >= 100:
        return "$" + "{:,.0f}".format(x)
    if x >= 1:
        return "$%.2f" % x
    if x >= 0.01:
        return "$%.3f" % x
    if x > 0:
        s = "%.12f" % x
        lead = len(s.split(".")[1]) - len(s.split(".")[1].lstrip("0"))
        return "$" + ("%." + str(lead + 4) + "f") % x
    if x < 0:
        return "-" + money(-x)
    return "$0"


def amt(raw, dec=6):
    v = (raw or 0) / (10 ** dec)
    if v >= 1e9:
        return "%.2fB" % (v / 1e9)
    if v >= 1e6:
        return "%.2fM" % (v / 1e6)
    if v >= 1e3:
        return "%.1fK" % (v / 1e3)
    return "%.2f" % v


def pct(raw, supply):
    return 100.0 * (raw or 0) / supply if supply else 0.0


def fit(text, limit=3900):
    text = str(text or "")
    if len(text) <= limit:
        return text
    cut = text[: limit - 60].rsplit("\n", 1)[0]
    return cut + "\n\u2026 (trimmed)\n" + FOOT


def trade_line(t, dec=6):
    side = "\U0001F7E2 BUY" if t.get("kind") == "buy" else "\U0001F534 SELL"
    usd = money(t.get("usd"))
    if t.get("usd_src") and t["usd_src"] != "GeckoTerminal":
        usd = "\u2248" + usd
    tag = " [old, today's price]" if is_old(t) else ""
    return "%s %s $CCAT (%s%s) by %s, %s" % (side, amt(t.get("ccat_raw"), dec), usd, tag, short(t.get("trader")),
                                             ptime(t.get("ts")))


def change_lines(ch, sup):
    lines = []
    if ch.get("holders_delta"):
        lines.append("Holders %+d" % ch["holders_delta"])
    for r in ch.get("new_whales") or []:
        lines.append("\U0001F40B New whale %s now %.2f%%" % (short(r["owner"]), pct(r["amt"], sup)))
    for r in ch.get("increases") or []:
        lines.append("\u2B06\uFE0F %s added: %.2f%% \u2192 %.2f%%" % (short(r["owner"]), pct(r["before"], sup),
                                                                     pct(r["amt"], sup)))
    for r in ch.get("reductions") or []:
        lines.append("\u2B07\uFE0F %s cut: %.2f%% \u2192 %.2f%%" % (short(r["owner"]), pct(r["before"], sup),
                                                                   pct(r["amt"], sup)))
    for r in ch.get("sold_out") or []:
        lines.append("\U0001F6AA %s sold out (had %.2f%%)" % (short(r["owner"]), pct(r["before"], sup)))
    return lines


def holders_text(snap, st, snaps=None, now=None):
    now = now or CLOCK()
    if not snap:
        return ICON + " $CCAT Holder & Big-Buy Tracker\n\nNo snapshot yet. Tap Refresh to take the first one.\n\n" + FOOT
    sup, dec = snap.get("supply") or 0, snap.get("decimals") or 6
    mk = st.get("market") or {}
    L = [ICON + " $CCAT Holder & Big-Buy Tracker", "Snapshot: " + ptime(snap["ts"])]
    if isinstance(snap.get("holders"), int) and snap.get("basis") == "partial":
        L.append("Holders: %d wallets (PARTIAL: the owner check failed for %d wallet%s, which are counted, so this may "
                 "be slightly high)" % (snap["holders"], snap.get("unverified") or 0,
                                        "" if snap.get("unverified") == 1 else "s"))
    elif isinstance(snap.get("holders"), int):
        L.append("Holders: %d wallets (exact count from Solana RPC; pools, lockers, burn and program accounts not "
                 "counted)" % snap["holders"])
    elif snap.get("holders_estimate") is not None:
        L.append("Holders: about %d (ESTIMATE from GeckoTerminal; the full list from Solana RPC failed this time)"
                 % snap["holders_estimate"])
    else:
        L.append("Holders: couldn't check this time")
    xs = []
    if snap.get("gt_holders") is not None:
        xs.append("GeckoTerminal says %d" % snap["gt_holders"])
    if snap.get("token_accounts") is not None:
        xs.append("%d token accounts incl. empty ones" % snap["token_accounts"])
    if xs:
        L.append("Cross-check: " + ", ".join(xs))
    tr = trend(snaps if snaps is not None else trend_rows(), now)
    if len(tr) > 1:
        L.append("Trend: " + " \u00B7 ".join("%s %d" % (lb, n) for lb, n, _ in tr))
    elif tr:
        L.append("Trend: first snapshot so far; it builds as snapshots are saved (every ~%d min)"
                 % (cfg()["snapshot_interval_seconds"] // 60))
    if mk.get("price"):
        L.append("Price %s \u00B7 FDV %s \u00B7 Liquidity %s (%s)" % (money(mk["price"]), money(mk.get("fdv")),
                                                                   money(mk.get("liq")), mk.get("src") or "?"))
    L.append("")
    L.append("Top 20 (%% of %s supply):" % amt(sup, dec))
    for i, r in enumerate((snap.get("rows") or [])[:20]):
        tag = " [%s]" % r["label"] if r.get("label") else ""
        L.append("%d. %.2f%% %s%s" % (i + 1, pct(r["amt"], sup), short(r["owner"]), tag))
    if snap.get("basis") == "top20_only":
        L.append("(Top 20 token accounts from getTokenLargestAccounts, not grouped by wallet.)")
    ppl = [r for r in snap.get("rows") or [] if r.get("kind") in PEOPLE]
    if ppl and sup and snap.get("basis") in ("exact", "partial"):
        top10 = "Top 10 real wallets hold %.1f%% of supply." % pct(sum(r["amt"] for r in ppl[:10]), sup)
        if snap.get("basis") == "partial":
            top10 += " (May include unchecked accounts.)"   # L12
        L.append(top10)
    ch = snap.get("changes") or {}
    L.append("")
    if snap.get("basis") != "exact":
        L.append("Holder changes: not compared this time (holder list incomplete).")
    elif not snap.get("compared_to"):
        L.append("Holder changes: none yet (this is the first full snapshot).")
    else:
        L.append("Since the previous full snapshot (%s):" % ptime(snap["compared_to"]))
        L.extend(change_lines(ch, sup)[:12] or ["No big holder changes."])
    L.append("")
    L.append("Big trade alert level: %s" % money(threshold(st)))
    if snap.get("errors"):
        L.append("Note: " + "; ".join(snap["errors"]))
    L.append(FOOT)
    return fit("\n".join(L))


def lag_line(st, now=None):
    """M5: tell admins when the tracker is behind, or '' when it is caught up."""
    now = now or CLOCK()
    try:
        pend = int(st.get("pending_sigs") or 0)
    except (TypeError, ValueError):
        pend = 0
    if pend <= 0 and not st.get("pending_more"):
        return ""
    more = "+" if st.get("pending_more") else ""
    txt = "⏳ Behind: %d%s pool transaction%s waiting to be read" % (pend, more, "" if pend == 1 and not more else "s")
    oldest = st.get("pending_oldest_ts")
    if oldest:
        mins = max(0, int((now - float(oldest)) / 60))
        txt += " (oldest from %s, about %s behind)" % (ptime(oldest), "%d min" % mins if mins < 120
                                                        else "%.1f h" % (mins / 60.0))
    return txt + ". Catching up about every minute."


def trades_text(st, now=None):
    rows = trades(500)
    snap = (snapshots(1) or [{}])[-1]
    dec = snap.get("decimals") or 6
    thr = threshold(st)
    mk = st.get("market") or {}
    pool = st.get("pool") or {}
    L = [ICON + " $CCAT big trades (\u2265 %s)" % money(thr)]
    if pool:
        L.append("Pool: %s %s (found via %s)" % (pool.get("dex"), short(pool.get("address")), pool.get("src")))
    if mk.get("vol24") is not None:
        L.append("24h: volume %s, %s buys / %s sells (%s)" % (money(mk["vol24"]), mk.get("buys24", "?"),
                                                             mk.get("sells24", "?"), mk.get("src")))
    L.append("Last check: %s" % (ptime(st["last_trade_run"]) if st.get("last_trade_run") else "not yet"))
    lag = lag_line(st, now)
    if lag:
        L.append(lag)
    big = [t for t in rows if t.get("usd") is not None and t["usd"] >= thr and not is_old(t)]
    L.append("")
    if big:
        L.append("Big trades:")
        L += [trade_line(t, dec) for t in big[-10:][::-1]]
    else:
        L.append("No trades at or above %s in what has been read so far." % money(thr))
    L.append("")
    L.append("Latest trades through the pool:")
    L += [trade_line(t, dec) for t in rows[-8:][::-1]] or ["None read yet."]
    if st.get("last_errors"):
        L.append("Last check had problems: " + "; ".join(st["last_errors"][:3]))
    L.append("\u2248 = estimated from the pool's quote amount at today's price. Old trades priced at today's price "
             "are tagged and never counted as big.")
    L.append(FOOT)
    return fit("\n".join(L))


def holder_markup(view="home"):
    """Read-only buttons for verified holders: no alert level, DM digest or group alerts."""
    first = ({"text": "\U0001F4CA Big trades", "callback_data": "htrack:trades"} if view == "home"
             else {"text": "\U0001F465 Holders", "callback_data": "htrack:home"})
    return {"inline_keyboard": [[first, {"text": "\U0001F504 Refresh now", "callback_data": "htrack:refresh"}]]}


def _for_holder(text):
    return text.replace(FOOT, HOLDER_FOOT) if isinstance(text, str) else text


def markup(st, uid, view="home"):
    dig = bool(st["digest"].get(str(uid)))
    grp = bool(st.get("group_alerts"))
    first = ({"text": "\U0001F4CA Big trades", "callback_data": "htrack:trades"} if view == "home"
             else {"text": "\U0001F465 Holders", "callback_data": "htrack:home"})
    return {"inline_keyboard": [
        [first, {"text": "\U0001F504 Refresh now", "callback_data": "htrack:refresh"}],
        [{"text": "\U0001F4B5 Alert level %s" % money(threshold(st)), "callback_data": "htrack:thr"}],
        [{"text": ("\U0001F514 DM digest: ON" if dig else "\U0001F515 DM digest: OFF"), "callback_data": "htrack:dig"},
         {"text": ("\U0001F4E2 Group alerts: ON" if grp else "Group alerts: OFF"), "callback_data": "htrack:grp"}]]}


def thr_markup(st):
    row = [{"text": ("\u2705 " if threshold(st) == v else "") + money(v), "callback_data": "htrack:thr:%d" % v}
           for v in THRESHOLDS]
    return {"inline_keyboard": [row[:4], row[4:], [{"text": "\u2B05\uFE0F Back", "callback_data": "htrack:home"}]]}


# ---------------- alerts ----------------
def group_alert(B, bigs, st):
    """Posts big BUYS to the group ONLY when an admin has turned group alerts ON (OFF by default)."""
    if B is None or getattr(B, "DRY_RUN", False) or not st.get("group_alerts"):
        return 0
    buys = [t for t in bigs if t.get("kind") == "buy"]
    if not buys:
        return 0
    text = "\U0001F431\U0001F6D2 Big $CCAT buy!\n" + "\n".join(trade_line(t) for t in buys[:5]) + "\nNFA, DYOR."
    try:
        B.send(text, "holder_tracker_group_alert")
        return 1
    except Exception as e:  # noqa: BLE001
        _log(B, "holder_tracker_group_alert_failed", error=type(e).__name__)
        return 0


def maybe_digest(B, now=None):
    """DM opted-in admins queued big trades and holder changes. Off by default; at most one per digest_min_gap_seconds.
    L4: the queue is only cleared after at least one DM went out."""
    if B is None or getattr(B, "DRY_RUN", False):
        return 0
    if not _digest_lock.acquire(blocking=False):
        return 0
    try:
        now = now or CLOCK()
        c = cfg()
        with _io_lock:
            st = load_state()
            subs = [u for u, on in st["digest"].items() if on]
            q = list(st.get("digest_queue") or [])
            if not subs or not q or now - float(st.get("last_digest") or 0) < c["digest_min_gap_seconds"]:
                return 0
        sigs = {i.get("sig") for i in q if i.get("type") == "trade"}
        tr = [t for t in trades(c["keep_trades"]) if t.get("sig") in sigs]
        snap = (snapshots(1) or [{}])[-1]
        dec, sup = snap.get("decimals") or 6, snap.get("supply") or 0
        L = [ICON + " $CCAT tracker digest"]
        if tr:
            L.append("Big trades (\u2265 %s):" % money(threshold(st)))
            L += [trade_line(t, dec) for t in tr[-8:]]
        for i in [x for x in q if x.get("type") == "changes"][-4:]:
            lines = i.get("lines")
            if lines is None:   # queued by v1: fall back to the latest snapshot's changes
                lines = change_lines(snap.get("changes") or {}, sup)
            if lines:
                L.append("Holder changes (%s):" % ptime(i.get("ts")))
                L += lines[:8]
        if len(L) == 1:   # nothing left to say (trades aged out of the file): drop these items
            _dequeue(q, now, sent=False)
            return 0
        L.append("Turn this off with the bell button in /holders. " + FOOT)
        try:
            admins = set(B.admin_ids())
        except Exception:  # noqa: BLE001 - keep the queue for next time
            return 0
        sent = 0
        for u in subs:
            try:
                uid = int(u)
            except ValueError:
                continue
            if uid not in admins:
                with _io_lock:
                    st = load_state()
                    st["digest"][u] = False
                    save_state(st)
                continue
            try:
                res = B.send(fit("\n".join(L)), "holder_tracker_digest", chat_id=uid)
                if res is None or (isinstance(res, dict) and res.get("ok") is False):
                    raise RuntimeError("send failed")
                sent += 1
            except Exception as e:  # noqa: BLE001
                _log(B, "holder_tracker_digest_failed", error=type(e).__name__)
        if sent:
            _dequeue(q, now, sent=True)
        return sent
    finally:
        _digest_lock.release()


def _dequeue(items, now, sent):
    with _io_lock:
        st = load_state()
        st["digest_queue"] = [i for i in st.get("digest_queue") or [] if i not in items]
        if sent:
            st["last_digest"] = now
        save_state(st)


# ---------------- Telegram ----------------
def screen(uid, view="home", admin=True):
    st = load_state()
    if view == "trades":
        text, mk = trades_text(st), markup(st, uid, "trades")
    else:
        snaps = snapshots(1)
        text, mk = holders_text(snaps[-1] if snaps else None, st, trend_rows()), markup(st, uid, "home")
    if not admin:
        text, mk = _for_holder(text), holder_markup(view)
    return text, mk


def _pasted_secret(rest):
    return bool(rest) and TS.is_secret(rest)


def run_secret_refusal(B, msg, private):
    """M1: anyone (admin or not) who pastes a seed phrase / private key after /holders gets it deleted + a warning."""
    GB.delete(B, msg, private, "holder_tracker_secret_paste")
    _log(B, "holder_tracker_secret_refused", private=bool(private))
    GB.send(B, msg, "\U0001F6D1 STOP. That looks like a seed phrase or private key. I deleted it if I could. Never share "
            "it with anyone, not even a bot. /holders never needs anything pasted.", private,
            "holder_tracker_secret_warning", reply=False)
    return True


def run(B, msg, rest, private):
    """/holders, /bigbuys, /holdertracker, /start holdertrack or the admin menu button."""
    if mode() == "off":
        return False
    private = private or (msg.get("chat") or {}).get("type") == "private"
    if _pasted_secret(rest):   # M1: before the admin check, for everyone
        return run_secret_refusal(B, msg, private)
    frm = msg.get("from") or {}
    admin = _admin(B, frm)
    uid0 = frm.get("id")
    if not admin and not (mode() != "off" and uid0 and not frm.get("is_bot")
                          and (is_verified_holder(uid0) or (private and str(rest or "").split()))):
        return False
    start_loop(B)
    if not private:
        GB.send(B, msg, ICON + " /holders works in a private chat with me%s, so it never lands in the group."
                % (" (admins only)" if admin else ""), False, "command:/holders:group")
        return True
    if OWNERSHIP_CHECK and not admin and private and str(rest or "").split()[:1] and \
            str(rest or "").split()[0].lower() == "check" and len(str(rest or "").split()) == 1:
        return _check_ownership(B, msg, uid0)
    if not admin and not is_verified_holder(uid0):
        words0 = str(rest or "").split()
        if words0 and words0[0].lower() in ("threshold", "alert", "level"):
            return False
        res = _verify_holder(B, msg, uid0, rest)
        if res is not None:
            return res
    if not ccat_mint():
        GB.send(B, msg, ICON + " The $CCAT contract address in config doesn't match the holder list source, so the "
                "tracker is paused. Ask Kepler to check it.", True, "command:/holders:mint")
        return True
    uid = frm.get("id")
    words = str(rest or "").split()
    if not admin and words and words[0].lower() in ("threshold", "alert", "level"):
        GB.send(B, msg, ICON + " Only admins can change the big trade alert level. Type /holders to see the board.",
                True, "command:/holders:thr_admin_only")
        return True
    if len(words) == 2 and words[0].lower() in ("threshold", "alert", "level"):
        try:
            v = float(words[1].replace("$", "").replace(",", ""))
        except ValueError:
            v = 0
        if not 1 <= v <= 1_000_000:
            GB.send(B, msg, "Pick a dollar amount from 1 to 1,000,000, like /holders threshold 250.", True,
                    "command:/holders:thr_bad")
            return True
        with _io_lock:
            st = load_state()
            st["threshold_usd"] = v
            save_state(st)
        _log(B, "holder_tracker_threshold", usd=v, by=uid)
    text0 = str(msg.get("text") or "").strip()
    cmd = text0.lstrip("/").split()[0].split("@")[0].lower() if text0.startswith("/") and text0[1:].strip() else ""
    view = "trades" if cmd == "bigbuys" else "home"
    if not snapshots(1):
        GB.send(B, msg, ICON + " Taking the first $CCAT holder snapshot. Free public data is slow, so this takes 1 to 3 "
                "minutes\u2026", True, "command:/holders:first")
        _spawn(_first_then_show, (B, (msg.get("chat") or {}).get("id"), uid, view, admin))
        return True
    text, mk = screen(uid, view, admin)
    GB.send(B, msg, text, True, "command:/holders", markup=mk)
    return True


def _first_then_show(B, chat_id, uid, view, admin=True):
    """L7: if the background loop is mid-run, wait for it (up to FIRST_WAIT_SECONDS) instead of showing 'no snapshot'."""
    waited = 0.0
    while (_snap_lock.locked() or _cycle_lock.locked()) and waited < FIRST_WAIT_SECONDS:
        SLEEP(3)
        waited += 3
    if not snapshots(1) and not (_snap_lock.locked() or _cycle_lock.locked()):
        try:
            run_snapshot(B, force=True)
            run_trades(B, force=True)
        except Exception as e:  # noqa: BLE001
            _log(B, "holder_tracker_error", error=type(e).__name__)
    if not snapshots(1):
        B.send(ICON + " A holder check is already running or the free data source is busy. Try /holders again in a "
               "minute.", "holder_tracker:busy", chat_id=chat_id)
        return
    text, mk = screen(uid, view, admin)
    B.send(text, "holder_tracker:first", chat_id=chat_id, reply_markup=mk)


def _answer(B, cb, text=None):
    try:
        p = {"callback_query_id": cb.get("id")}
        if text:
            p["text"] = text
        B.act("answerCallbackQuery", "holder_tracker_tap", **p)
    except Exception:  # noqa: BLE001
        sys.stderr.write("holder_tracker: could not answer tap\n")


def _show(B, cb, text, mk, why):
    msg = cb.get("message") or {}
    chat_id = (msg.get("chat") or {}).get("id")
    mid = msg.get("message_id")
    if chat_id is not None and mid is not None:
        try:
            res = B.act("editMessageText", why, chat_id=chat_id, message_id=int(mid), text=text, reply_markup=mk,
                        link_preview_options={"is_disabled": True})
            if res and (res.get("ok") or "not modified" in str(res.get("description") or "").lower()):
                return res
        except Exception:  # noqa: BLE001
            sys.stderr.write("holder_tracker: edit failed, sending new\n")
    return B.send(text, why, chat_id=chat_id if chat_id is not None else (cb.get("from") or {}).get("id"),
                  reply_markup=mk)


def _refresh_then_show(B, cb, uid, admin=True):
    try:
        run_snapshot(B, force=True)
        run_trades(B, force=True)
    except Exception as e:  # noqa: BLE001
        _log(B, "holder_tracker_error", error=type(e).__name__)
    text, mk = screen(uid, "home", admin)
    _show(B, cb, text, mk, "holder_tracker:refreshed")


# ---------------- /tools button for everyone (KEP-607b, Dec 30 2026) ----------------
UNLOCK_TEXT = (ICON + " The $CCAT Holder & Big-Buy Tracker is for verified $CCAT holders (at least 1,000,000 $CCAT).\n\n"
               "To unlock it, open a private chat with me and send:\n/holders <your public wallet>\n\n"
               "Use your public wallet address only. Never send a seed phrase or private key.")


def _unlock_markup():
    try:
        import guided_tools
        link = guided_tools.deep_link(KEY)
    except Exception:  # noqa: BLE001
        link = "https://t.me/CostcopussycatCCAT_bot?start=" + KEY
    return {"inline_keyboard": [[{"text": "\U0001F4AC Open a private chat with me", "url": link}]]}


def _menu_access(B, frm):
    """'admin', 'holder' or None for the person who tapped the /tools button or opened the deep link."""
    if _admin(B, frm):
        return "admin"
    uid = (frm or {}).get("id")
    if mode() != "off" and uid and not (frm or {}).get("is_bot") and is_verified_holder(uid):
        return "holder"
    return None


def _send_unlock(B, chat_id, reply_to=None):
    B.send(UNLOCK_TEXT, "holder_tracker:unlock_prompt", chat_id=chat_id, reply_markup=_unlock_markup())


def on_menu_open(B, cb):
    """Tap on the /tools Holder Tracker button (group or private chat)."""
    frm = cb.get("from") or {}
    msg = cb.get("message") or {}
    chat = msg.get("chat") or {}
    chat_id = chat.get("id")
    private = chat.get("type") == "private"
    who = _menu_access(B, frm)
    if who and private:
        _answer(B, cb)
        uid = frm.get("id")
        start_loop(B)
        if not ccat_mint():
            B.send(ICON + " The $CCAT contract address in config doesn't match the holder list source, so the "
                   "tracker is paused. Ask Kepler to check it.", "holder_tracker:mint", chat_id=chat_id)
            return True
        if not snapshots(1):
            B.send(ICON + " Taking the first $CCAT holder snapshot. Free public data is slow, so this takes 1 to 3 "
                   "minutes\u2026", "holder_tracker:first", chat_id=chat_id)
            _spawn(_first_then_show, (B, chat_id, uid, "home", who == "admin"))
            return True
        text, mk = screen(uid, "home", who == "admin")
        B.send(text, "holder_tracker:menu_open", chat_id=chat_id, reply_markup=mk)
        return True
    if who:   # admin or verified holder tapped in the group: the board stays in the private chat
        link = _unlock_markup()["inline_keyboard"][0][0]["url"]
        answered = False
        try:
            res = B.act("answerCallbackQuery", "holder_tracker:menu_dm", callback_query_id=cb.get("id"), url=link)
            answered = bool(res and res.get("ok"))
        except Exception:  # noqa: BLE001
            answered = False
        if not answered:
            _answer(B, cb, "Open it in a private chat with me.")
            B.send(ICON + " /holders works in a private chat with me, so it never lands in the group.",
                   "holder_tracker:menu_group", chat_id=chat_id, reply_markup=_unlock_markup())
        return True
    _answer(B, cb)
    _send_unlock(B, chat_id if chat_id is not None else frm.get("id"))
    return True


def on_start(B, msg):
    """/start holdertrack from the deep link, for a non-admin in a private chat."""
    frm = msg.get("from") or {}
    chat_id = (msg.get("chat") or {}).get("id")
    if _menu_access(B, frm) == "holder":
        return run(B, msg, "", True)
    _send_unlock(B, chat_id)
    return True


def on_callback(B, cb):
    data = str(cb.get("data") or "")
    frm = cb.get("from") or {}
    uid = frm.get("id")
    m = _CB_RE.match(data)
    if not m or not uid:
        _answer(B, cb, "That button has expired. Type /holders.")
        return True
    if OWNERSHIP_CHECK and m.group(1) == "owncheck":
        if mode() == "off" or frm.get("is_bot"):
            _answer(B, cb, "This tool is off right now.")
            return True
        if ((cb.get("message") or {}).get("chat") or {}).get("type") != "private":
            _answer(B, cb, "Please do this in a private chat with me.")
            return True
        _answer(B, cb, "Checking the blockchain\\u2026")
        pmsg = {"from": frm, "chat": {"id": uid, "type": "private"}, "message_id": None}
        _check_ownership(B, pmsg, uid)
        return True
    admin = _admin(B, frm)
    holder = (not admin) and mode() != "off" and not frm.get("is_bot") and is_verified_holder(uid)
    if not admin and not holder:
        _answer(B, cb, "This tool is for admins and verified $CCAT holders.")
        return True
    if ((cb.get("message") or {}).get("chat") or {}).get("type") != "private":
        _answer(B, cb, "Open /holders in a private chat with me.")
        return True
    act = m.group(1)
    if not admin and act not in ("home", "trades", "refresh"):
        _answer(B, cb, "Only admins can change the alert level, DM digest or group alerts.")
        return True
    try:
        if act in ("home", "trades"):
            _answer(B, cb)
            text, mk = screen(uid, act, admin)
            _show(B, cb, text, mk, "holder_tracker:" + act)
        elif act == "refresh":
            now = CLOCK()
            if _snap_lock.locked() or _cycle_lock.locked():
                _answer(B, cb, "A refresh is already running. Try again in a minute.")
            elif now - _last_manual[0] < cfg()["manual_gap_seconds"]:
                _answer(B, cb, "Just refreshed. Try again in a couple of minutes.")
            else:
                _last_manual[0] = now
                _answer(B, cb, "Refreshing. Free public data is slow, give it 1 to 3 minutes.")
                _spawn(_refresh_then_show, (B, cb, uid, admin))
        elif act == "thr":
            _answer(B, cb)
            st = load_state()
            _show(B, cb, ICON + " Big trade alert level\n\nTrades at or above this many US dollars count as big "
                  "(digest and group alerts). Now: %s.\nOr type /holders threshold 250." % money(threshold(st)),
                  thr_markup(st), "holder_tracker:thr")
        elif act.startswith("thr:"):
            v = int(m.group(2))
            if v not in THRESHOLDS:
                _answer(B, cb, "Pick one of the buttons.")
                return True
            with _io_lock:
                st = load_state()
                st["threshold_usd"] = float(v)
                save_state(st)
            _log(B, "holder_tracker_threshold", usd=v, by=uid)
            _answer(B, cb, "Alert level set to %s." % money(v))
            text, mk = screen(uid)
            _show(B, cb, text, mk, "holder_tracker:thr_set")
        elif act == "dig":
            with _io_lock:
                st = load_state()
                st["digest"][str(uid)] = not bool(st["digest"].get(str(uid)))
                save_state(st)
            _answer(B, cb, "DM digest is now %s." % ("ON" if st["digest"][str(uid)] else "OFF"))
            text, mk = screen(uid)
            _show(B, cb, text, mk, "holder_tracker:digest")
        elif act == "grp":
            _answer(B, cb)
            st = load_state()
            on = bool(st.get("group_alerts"))
            body = ("Big $CCAT BUYS at or above %s are posted to the group, at most once per check." % money(threshold(st))
                    if on else "If you turn them on, big $CCAT BUYS at or above %s will be posted to the main group "
                    "automatically. Sells are never posted." % money(threshold(st)))
            btn = ({"text": "Turn group alerts OFF", "callback_data": "htrack:grp:off"} if on
                   else {"text": "\u26A0\uFE0F Yes, turn group alerts ON", "callback_data": "htrack:grp:on"})
            _show(B, cb, ICON + " Group alerts are %s.\n\n%s" % ("ON" if on else "OFF", body),
                  {"inline_keyboard": [[btn], [{"text": "\u2B05\uFE0F Back", "callback_data": "htrack:home"}]]},
                  "holder_tracker:grp")
        elif act in ("grp:on", "grp:off"):
            with _io_lock:
                st = load_state()
                st["group_alerts"] = act == "grp:on"
                save_state(st)
            _log(B, "holder_tracker_group_alerts", on=act == "grp:on", by=uid)
            _answer(B, cb, "Group alerts are now %s." % ("ON" if act == "grp:on" else "OFF"))
            text, mk = screen(uid)
            _show(B, cb, text, mk, "holder_tracker:grp_set")
        else:
            _answer(B, cb)
    except Exception as e:  # noqa: BLE001
        _log(B, "holder_tracker_error", error=type(e).__name__)
        _answer(B, cb, "Something went wrong. Try /holders again.")
    return True


# ---------------- background loop ----------------
def _spawn(fn, args):
    if SYNC:
        return fn(*args)
    threading.Thread(target=fn, args=args, name="holder_tracker_job", daemon=True).start()
    return None


def _loop(B):
    SLEEP(30)   # let the bot settle after a restart (other tools restart the bot often, so keep this short)
    while True:
        try:
            if mode() != "off" and ccat_mint():
                run_snapshot(B)
                run_trades(B)
                maybe_digest(B)
        except Exception as e:  # noqa: BLE001
            _log(B, "holder_tracker_loop_error", error=type(e).__name__)
        SLEEP(60)


def start_loop(B):
    """Start the background loop once per process. No-op in dry-run and for test bots."""
    if _started[0] or getattr(B, "DRY_RUN", False) or not hasattr(B, "admin_ids"):
        return False
    _started[0] = True
    threading.Thread(target=_loop, args=(B,), name="holder_tracker", daemon=True).start()
    return True


def _main(argv):
    """python3 holder_tracker_tg.py live -> one real snapshot + trade check without Telegram (prints both screens)."""
    load_latest()   # migrate a v1 snapshots.jsonl first
    if argv[:1] != ["live"]:
        print(__doc__)
        return 0
    _snap, ch = run_snapshot(None, force=True)
    stats = run_trades(None, force=True)
    print(json.dumps({"trade_stats": stats, "changes": ch}, indent=1, default=str))
    print(screen(0)[0])
    print("\n" + screen(0, "trades")[0])
    return 0


if __name__ == "__main__":
    sys.exit(_main(sys.argv[1:]))
