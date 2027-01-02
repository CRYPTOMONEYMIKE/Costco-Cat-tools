#!/usr/bin/env python3
"""/rewards $COST Rewards Check for Costco Cat ($CCAT) holders (Dec 30 2026).

Answers the question every holder asks: "Am I getting $COST rewards, and how safe is my spot?"
Rules (costcocat.com): $COST rewards go only to the top 2,000 wallets that hold at least 0.005% of supply
(50,000 $CCAT), in proportion to how much they hold. The creator wallet is excluded. Rewards come from the 2% tax and
depend on trading, so they are never guaranteed.

A holder sends their PUBLIC wallet address in a private chat (never a key) and gets:
- Eligible or not, their rank among reward-counting wallets, and their balance / % of supply.
- The live "rewards line": 50,000 $CCAT, or the balance of wallet #2,000 if more than 2,000 wallets are above 50,000.
- Not eligible: exactly how much more $CCAT is needed (and roughly what that costs at the live price).
- Eligible: the cushion (how much they could move and stay in), and their estimated share of each payout.
- Optional "Rewards line alert": a private message if their wallet drops near (within 10%) or below the line, or gets
  back in. The wallet is stored per Telegram user id only (file chmod 600), checked about hourly, and deleted with
  one tap. Alerts only fire on a change, with a cooldown.
Group: /rewards only replies with a button to the private chat; a wallet or secret typed in the group is deleted and
never echoed. /rewardsline posts only group-wide numbers (line, wallets in, holders), rate-limited per user and for
the whole group. No address is ever posted in the group; private replies show a shortened address only.
Data: the $CCAT holder list from holder_rank_tg.holders() (Solana public RPC getProgramAccounts, owners grouped, pools /
lockers / burn / program-owned removed, cached, last good list reused up to 30 min); creator wallet(s) from RugCheck's
labels (cached 6 h) plus config "excluded_wallets"; price from DexScreener (cached 5 min). No Helius. Read-only.
Hooks into guided_tools.py (KEY, COMMANDS, MENU_BUTTON, mode(), run(), RUN_ON_OPEN) plus CALLBACK_PREFIX/on_callback.
"""
import bisect
import glob
import json
import os
import re
import sys
import tempfile
import threading
import time
import urllib.request

try:
    import fcntl
except ImportError:  # pragma: no cover
    fcntl = None

import guided_base as GB

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = "rewards"
COMMANDS = ("rewards", "costrewards", "rewardscheck", "rewardsline")
CALLBACK_PREFIX = "rwd:"
CFG_PATH = os.path.join(HERE, "config.json")
STATE_PATH = os.path.join(HERE, "data", "rewards_check.json")
CCAT_MINT = "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH"
DECIMALS = 6
UNIT = 10 ** DECIMALS
SUPPLY_RAW = 1_000_000_000 * UNIT
MIN_RAW = 50_000 * UNIT          # 0.005% of supply
TOP_N = 2000
NEAR_FRACTION = 0.10
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 20, "group_button_cooldown_seconds": 20,
            "line_user_cooldown_seconds": 120, "line_group_cooldown_seconds": 900, "alert_check_seconds": 3600,
            "alert_cooldown_seconds": 43200, "excluded_wallets": []}
MOD_EXEMPT = False
RUN_ON_OPEN = True
BOT_USERNAME = "CostcopussycatCCAT_bot"
ICON = "\U0001F4B0"
NAME = "$COST Rewards Check"
MENU_BUTTON = {"text": ICON + " $COST Rewards Check", "callback_data": KEY + ":open"}
FOOTER = ("Estimate from public on-chain data. Rewards come from the 2% tax and depend on trading, so they are not "
          "guaranteed. NFA, DYOR. Not affiliated with Costco Wholesale.")
WAIT_SECONDS = 600
MAX_WATCHERS = 3000
CREATOR_TTL = 6 * 3600
CREATOR_RETRY = 600        # after a failed RugCheck lookup, reuse the last good list this long before retrying
CREATOR_CACHE_PATH = os.path.join(HERE, "data", "rewards_creator_cache.json")   # last good RugCheck answer (M2)
# Always excluded, even if RugCheck is down on a cold start: RugCheck's CREATOR for the CCAT mint (checked Dec 30 2026).
FALLBACK_EXCLUDED = frozenset({"GPSn5yrQYnXfpWBi4jNLPkihzE92SuJtick6uL2o12a7"})
FIRST_CHECK_SECONDS = 120  # first alert pass this long after startup, then every alert_check_seconds
CORRUPT_KEEP = 3           # unreadable state files kept (chmod 600), newest first
PRICE_TTL = 300
SYNC = False
JOBS = GB.Jobs(max_running=2, max_waiting=6)
COOL = GB.Cooldown()
PRICE_FN = None     # test hook: () -> float or None
CREATOR_FN = None   # test hook: () -> set of wallets
_CB_RE = re.compile(r"^rwd:(again|watch|unwatch|unwatchyes|status)$")
_lock = threading.RLock()
_last_checked = {}
_creator_cache = {"at": 0.0, "set": None, "fail": 0.0}
_price_cache = {"at": 0.0, "v": None}
_line_last = {}   # chat id -> monotonic time of the last group /rewardsline post (L8)
_loop = {"thread": None, "B": None}


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            top = json.load(f)
        section = top.get("rewards_check") if isinstance(top, dict) else None
        if isinstance(section, dict):
            c.update(section)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("rewards check config read failed: %s\n" % type(e).__name__)
    return c


def mode():
    m = str(cfg().get("mode", "off")).lower()
    return m if m in ("off", "admins", "public") else "off"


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
    return (ICON + " " + NAME + ": send your PUBLIC Solana wallet address (the one you receive $CCAT to). "
            "Never send a seed phrase or private key.")


def redact_for_log(text):
    s = str(text or "").strip()
    m = re.match(r"(?i)^/(rewards|costrewards|rewardscheck|rewardsline)(?:@\w+)?(?![A-Za-z0-9_])(.*)$", s, re.S)
    if m and m.group(2).strip():
        return "/" + m.group(1).lower() + " [input not logged]"
    return None


def mod_input_ok(rest):
    return False


def deep_link():
    return "https://t.me/%s?start=%s" % (BOT_USERNAME, KEY)


def _num(key, lo, hi):
    try:
        v = float(cfg().get(key, DEFAULTS[key]))
    except (TypeError, ValueError):
        v = float(DEFAULTS[key])
    return max(lo, min(v, hi))


# ---------- secrets / input ----------
def _secret(text):
    s = str(text or "").strip()
    if not s:
        return False
    try:
        import dm_secret_guard
        fb = getattr(dm_secret_guard, "_bip39_fallback", None)   # L5: older copies only have _strict_secret
        if dm_secret_guard._strict_secret(s) or (fb is not None and fb(s)):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("rewards secret check failed: %s\n" % type(e).__name__)
    try:
        import holder_rank_tg as HR
        if HR.is_secret(s):
            return True
    except Exception:  # noqa: BLE001
        sys.stderr.write("rewards: holder_rank secret check unavailable\n")
    try:
        import guided_tools
        return bool(guided_tools._secret(s))
    except Exception:  # noqa: BLE001
        return len(s.split()) >= 12 or len(s) >= 64


_pasted_secret = _secret


def classify(text):
    """('secret'|'empty'|'wallet'|'invalid', wallet). Secrets are checked first."""
    t = str(text or "").strip()
    if not t:
        return "empty", None
    if _secret(t):
        return "secret", None
    try:
        import holder_rank_tg as HR
        kind, w = HR.classify(t)
    except Exception:  # noqa: BLE001
        return "invalid", None
    if kind == "secret":
        return "secret", None
    return (kind, w) if kind in ("wallet", "invalid", "empty") else ("invalid", None)


def short(a):
    a = str(a or "")
    return a if len(a) <= 10 else "%s...%s" % (a[:4], a[-4:])


def fmt(raw):
    v = raw / UNIT
    if v >= 1_000_000:
        return format(v / 1e6, ",.2f") + "M"
    return format(v, ",.0f")


def money(x):
    if x is None:
        return None
    if x >= 100:
        return "$" + format(x, ",.0f")
    if x >= 1:
        return "$" + format(x, ",.2f")
    return "$" + format(x, ",.4f")


# ---------- data ----------
def holder_table():
    """(owners {wallet: raw}, stale_age or None). Raises when no list is available."""
    import holder_rank_tg as HR
    if HR.CCAT_MINT != CCAT_MINT:
        raise RuntimeError("mint mismatch")
    return HR.holders()


def resolve_wallet(wallet, owners):
    """A pasted $CCAT token account maps to the wallet that owns it."""
    if wallet in owners:
        return wallet, False
    try:
        import holder_rank_tg as HR
        mapped = HR.owner_of_token_account(wallet)
    except Exception:  # noqa: BLE001
        mapped = None
    if mapped and mapped in owners:
        return mapped, True
    return wallet, False


def _read_creator_disk():
    try:
        with open(CREATOR_CACHE_PATH, encoding="utf-8") as f:
            d = json.load(f)
        ws = {w for w in (d.get("wallets") or []) if isinstance(w, str) and 32 <= len(w) <= 44}
        return ws or None
    except Exception:  # noqa: BLE001
        return None


def _write_creator_disk(ws):
    folder = os.path.dirname(CREATOR_CACHE_PATH)
    try:
        os.makedirs(folder, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".rewards_creator_", dir=folder)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"wallets": sorted(ws), "at": int(time.time())}, f)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, 0o600)
        os.replace(tmp, CREATOR_CACHE_PATH)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("rewards creator cache not saved: %s\n" % type(e).__name__)


def creator_wallets():
    """Creator wallets from RugCheck (memory cache 6 h). The last good answer is also kept on disk, so a RugCheck outage
    on a cold start still excludes the creator (M2). excluded_wallets() adds FALLBACK_EXCLUDED and config on top."""
    if CREATOR_FN is not None:
        return set(CREATOR_FN())
    now = time.time()
    with _lock:
        if _creator_cache["set"] is not None and (now - _creator_cache["at"] < CREATOR_TTL
                                                 or now - _creator_cache["fail"] < CREATOR_RETRY):
            return set(_creator_cache["set"])
    found = set()
    try:
        import holder_tracker_tg as HT
        rc = HT.rugcheck(CCAT_MINT) or {}
        c = rc.get("creator")
        if isinstance(c, str) and 32 <= len(c) <= 44:
            found.add(c)
        for addr, info in (rc.get("knownAccounts") or {}).items():
            if isinstance(info, dict) and str(info.get("type") or "").upper() == "CREATOR":
                found.add(addr)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("rewards creator lookup failed: %s\n" % type(e).__name__)
    if found:
        with _lock:
            _creator_cache.update(at=time.time(), set=set(found), fail=0.0)
        if _read_creator_disk() != found:
            _write_creator_disk(found)
        return set(found)
    with _lock:
        _creator_cache["fail"] = time.time()
        cached = _creator_cache["set"]
    if cached is None:
        cached = _read_creator_disk()
        if cached is not None:
            with _lock:
                if _creator_cache["set"] is None:
                    _creator_cache["set"] = set(cached)   # "at" stays old, so RugCheck is retried after CREATOR_RETRY
    return set(cached or ())


def excluded_wallets():
    ex = set(FALLBACK_EXCLUDED) | set(creator_wallets())
    extra = cfg().get("excluded_wallets") or []
    if isinstance(extra, list):
        ex |= {str(x) for x in extra if isinstance(x, str)}
    return ex


def price_usd():
    if PRICE_FN is not None:
        return PRICE_FN()
    with _lock:
        if _price_cache["v"] is not None and time.time() - _price_cache["at"] < PRICE_TTL:
            return _price_cache["v"]
    try:
        req = urllib.request.Request("https://api.dexscreener.com/latest/dex/tokens/" + CCAT_MINT,
                                     headers={"User-Agent": "CostcoCat-rewards-check/1.0"})
        with urllib.request.urlopen(req, timeout=15) as r:  # noqa: S310  # nosec B310 - fixed https host
            d = json.loads(r.read(3_000_000))
        pairs = [p for p in (d.get("pairs") or []) if isinstance(p, dict)
                 and (p.get("baseToken") or {}).get("address") == CCAT_MINT and p.get("priceUsd")]
        pairs.sort(key=lambda p: -float((p.get("liquidity") or {}).get("usd") or 0))
        v = float(pairs[0]["priceUsd"]) if pairs else None
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("rewards price failed: %s\n" % type(e).__name__)
        v = None
    if v is not None and v > 0:
        with _lock:
            _price_cache.update(at=time.time(), v=v)
        return v
    return None


# ---------- the rules ----------
def line_stats(owners, excluded):
    """Group-wide numbers: line, competing, wallets_in, above_min, holders, eligible_total."""
    pool = {o: b for o, b in owners.items() if o not in excluded and b > 0}
    above = sorted((b for b in pool.values() if b >= MIN_RAW), reverse=True)
    competing = len(above) >= TOP_N
    line = max(MIN_RAW, above[TOP_N - 1]) if competing else MIN_RAW
    inside = above[:TOP_N]
    return {"line": line, "competing": competing, "wallets_in": len(inside), "above_min": len(above),
            "holders": len(pool), "eligible_total": sum(inside)}


def prepare(owners, excluded):
    """Line numbers plus a sorted balance list, built once and shared by every wallet in an alert pass (L4)."""
    asc = sorted(b for o, b in owners.items() if o not in excluded and b > 0)
    return line_stats(owners, excluded), asc


def evaluate(wallet, owners, excluded, ctx=None):
    """Everything the private reply needs, as a dict. status: in | near | out | none | excluded.

    Rank = 1 + number of wallets holding strictly more, so tied wallets share a rank. If wallets tie exactly at the
    2,000th balance, more than 2,000 could show IN; those get "tie" (how many others share the balance) and the reply
    says the payout's own tie-break decides (L1)."""
    st, asc = ctx if ctx is not None else prepare(owners, excluded)
    bal = owners.get(wallet, 0)
    out = dict(st, wallet=wallet, balance=bal, pct=bal * 100.0 / SUPPLY_RAW)
    if wallet in excluded:
        out["status"] = "excluded"
        return out
    if bal <= 0:
        out["status"] = "none"
        return out
    hi = bisect.bisect_right(asc, bal)
    lo = bisect.bisect_left(asc, bal)
    rank = 1 + len(asc) - hi
    out["rank"] = rank
    eligible = bal >= MIN_RAW and rank <= TOP_N
    if not eligible:
        need = max(0, st["line"] - bal) + (1 if st["competing"] and bal <= st["line"] else 0)
        out.update(status="out", need=need)
        return out
    cushion = bal - st["line"]
    share = bal / st["eligible_total"] if st["eligible_total"] else 0.0
    near = cushion < st["line"] * NEAR_FRACTION
    out.update(status="near" if near else "in", cushion=cushion, share=share)
    if st["competing"] and bal == st["line"] and (rank - 1) + (hi - lo) > TOP_N:
        out["tie"] = (hi - lo) - 1
    return out


def result_text(ev, price=None, stale=None, via_token_account=False):
    lines = [ICON + " " + NAME, "", "Wallet " + short(ev["wallet"])]
    if via_token_account:
        lines.append("(You sent a $CCAT token account; this is the wallet that owns it.)")
    line_txt = "%s $CCAT" % fmt(ev["line"])
    if ev["competing"]:
        line_txt += " (more than 2,000 wallets hold 50,000+, so the line is wallet #2,000's balance)"
    else:
        line_txt += " (the 50,000 minimum; fewer than 2,000 wallets are above it right now)"
    if ev["status"] == "excluded":
        lines += ["", "\U0001F6AB This wallet is excluded from $COST rewards (creator or a listed excluded wallet)."]
    elif ev["status"] == "none":
        lines += ["", "This wallet holds no $CCAT right now, so it isn't in the rewards.",
                  "If you sent an exchange deposit address, rewards only go to wallets you control."]
    else:
        lines += ["Holds: %s $CCAT (%.4f%% of supply)" % (fmt(ev["balance"]), ev["pct"]),
                  "Rank: #{:,} of {:,} holder wallets".format(ev["rank"], ev["holders"]), ""]
        if ev["status"] in ("in", "near"):
            lines.append("\u2705 IN: this wallet qualifies for $COST rewards.")
            lines.append("Cushion: %s $CCAT above the line." % fmt(ev["cushion"]))
            if ev["status"] == "near":
                lines.append("\u26A0\uFE0F That's within 10% of the line. A small sell or a rising line could push you out.")
            if ev.get("tie"):
                lines.append("\u2696\uFE0F Tied at the line with {:,} other wallet(s), so more than 2,000 wallets hold this "
                             "balance. The payout's own tie-break decides; 1 more $CCAT puts you clearly in.".format(ev["tie"]))
            lines.append("Estimated share of each payout: about %.3f%% (your balance / all qualifying balances)." % (ev["share"] * 100))
        else:
            lines.append("\u274C NOT YET: this wallet doesn't qualify for $COST rewards.")
            cost = money(ev["need"] / UNIT * price) if price else None
            lines.append("You need about %s more $CCAT%s to reach the line." % (
                fmt(ev["need"]), (" (~%s at today's price)" % cost) if cost else ""))
    lines += ["", "Rewards line: " + line_txt,
              "Wallets in: {:,} of 2,000 spots \u00B7 holder wallets: {:,}".format(ev["wallets_in"], ev["holders"])]
    if stale is not None:
        lines.append("\u23F1 Live holder list unavailable, using the one from %d min ago." % max(1, int(stale // 60)))
    lines += ["", "Rules: top 2,000 wallets holding at least 50,000 $CCAT (0.005% of supply), paid in proportion to "
              "holdings, creator excluded. Pools, lockers and burn addresses aren't counted.", "", FOOTER]
    return "\n".join(lines)


def line_text(st, stale=None):
    lines = [ICON + " $COST rewards line right now", "",
             "Line: %s $CCAT" % fmt(st["line"]),
             ("More than 2,000 wallets hold 50,000+, so the line is wallet #2,000's balance." if st["competing"]
              else "Fewer than 2,000 wallets hold 50,000+, so the line is the 50,000 minimum."),
             "Wallets in: {:,} of 2,000 spots".format(st["wallets_in"]),
             "Holder wallets: {:,}".format(st["holders"])]
    if not st["competing"]:
        lines.append("Open spots: {:,}".format(TOP_N - st["wallets_in"]))
    if stale is not None:
        lines.append("\u23F1 Holder list from %d min ago." % max(1, int(stale // 60)))
    lines += ["", "Check your own wallet privately: tap below. Never post your wallet in the group.", "", FOOTER]
    return "\n".join(lines)


# ---------- storage (alerts) ----------
def _empty():
    return {"version": 1, "watch": {}}


def _prune_corrupt():
    """Unreadable state copies may hold wallets: keep them private (600) and only the newest CORRUPT_KEEP."""
    try:
        old = sorted(glob.glob(glob.escape(STATE_PATH) + ".corrupt-*"), key=os.path.getmtime, reverse=True)
        for p in old[CORRUPT_KEEP:]:
            os.remove(p)
    except OSError:
        pass


def _load():
    try:
        with open(STATE_PATH, encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d, dict) and isinstance(d.get("watch"), dict):
            return d
        raise ValueError("bad shape")
    except FileNotFoundError:
        return _empty()
    except Exception as e:  # noqa: BLE001
        bad = STATE_PATH + ".corrupt-%d" % int(time.time())
        try:
            os.replace(STATE_PATH, bad)
            os.chmod(bad, 0o600)
        except OSError:
            pass
        _prune_corrupt()
        sys.stderr.write("rewards check: state unreadable (%s), moved aside\n" % type(e).__name__)
        return _empty()


def _save(d):
    folder = os.path.dirname(STATE_PATH)
    os.makedirs(folder, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".rewards_check_", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(d, f, separators=(",", ":"))
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, 0o600)
        os.replace(tmp, STATE_PATH)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


class _FileLock:
    def __enter__(self):
        os.makedirs(os.path.dirname(STATE_PATH), exist_ok=True)
        self.f = open(STATE_PATH + ".lock", "a")  # noqa: SIM115
        if fcntl is not None:
            fcntl.flock(self.f, fcntl.LOCK_EX)
        return self

    def __exit__(self, *a):
        try:
            if fcntl is not None:
                fcntl.flock(self.f, fcntl.LOCK_UN)
        finally:
            self.f.close()


def _valid_watch(v):
    return isinstance(v, dict) and isinstance(v.get("wallet"), str) and 32 <= len(v["wallet"]) <= 44


def transact(fn):
    with _lock, _FileLock():
        d = _load()
        d["watch"] = {k: v for k, v in d["watch"].items() if _valid_watch(v) and str(k).isdigit()}
        res = fn(d)
        _save(d)
        return res


def _watch_items():
    with _lock, _FileLock():
        return [(k, v) for k, v in _load()["watch"].items() if _valid_watch(v) and str(k).isdigit()]


def watching(uid):
    for k, v in _watch_items():
        if k == str(int(uid)):
            return v
    return None


def watching_count():
    return len(_watch_items())


def set_watch(uid, wallet, status):
    def _f(d):
        if str(int(uid)) not in d["watch"] and len(d["watch"]) >= MAX_WATCHERS:
            return False
        d["watch"][str(int(uid))] = {"wallet": wallet, "last": status, "sent": 0, "since": int(time.time())}
        return True
    return transact(_f)


def stop_watch(uid):
    return transact(lambda d: d["watch"].pop(str(int(uid)), None) is not None)


ALERT_TEXT = {
    "near": "\u26A0\uFE0F Heads up: wallet %s is now within 10%% of the $COST rewards line. A small sell or a rising line could push it out.",
    "out": "\u274C Wallet %s has dropped below the $COST rewards line, so it no longer qualifies.",
    "in": "\u2705 Good news: wallet %s is back above the $COST rewards line and qualifies again.",
    "none": "\u2139\uFE0F Wallet %s no longer holds any $CCAT, so it isn't in the rewards.",
    "excluded": "\U0001F6AB Wallet %s is now on the excluded list for $COST rewards (creator or a listed excluded wallet), "
                "so it can't qualify. I've stopped line alerts for it.",
}


def _gone(r):
    """True when Telegram says this member can't be messaged any more (blocked the bot, deleted account) (L3)."""
    if not isinstance(r, dict) or r.get("ok"):
        return False
    desc = str(r.get("description") or "").lower()
    return r.get("error_code") == 403 or any(x in desc for x in ("bot was blocked", "user is deactivated", "chat not found"))


def _send_alert(B, uid, text):
    try:
        return B.send(text, "rewards_alert", chat_id=int(uid))
    except Exception as e:  # noqa: BLE001
        B.log("rewards_alert_failed", error=type(e).__name__)
        return None


def check_alerts(B, owners=None, excluded=None, now=None):
    """One pass over saved wallets. Sends a private message only when the status changes into near/out/none, or back
    to in after one of those, and not more than once per alert_cooldown_seconds per member. A wallet that becomes
    excluded gets one message and its watch is removed (L2); a member who blocked the bot is removed (L3). The line
    numbers are computed once per pass (L4). Returns alerts sent."""
    now = time.time() if now is None else now
    if mode() == "off":
        return 0
    if owners is None:
        owners, _stale = holder_table()
    if excluded is None:
        excluded = excluded_wallets()
    ctx = prepare(owners, excluded)
    cool = _num("alert_cooldown_seconds", 0, 7 * 86400)
    sent = 0
    updates = {}
    drop = {}
    for uid, w in _watch_items():
        ev = evaluate(w["wallet"], owners, excluded, ctx)
        status = ev["status"]
        last = w.get("last")
        if status == "excluded":
            r = _send_alert(B, uid, ALERT_TEXT["excluded"] % short(w["wallet"]) + "\n\n" + FOOTER)
            if isinstance(r, dict) and r.get("ok"):
                sent += 1
            drop[uid] = w["wallet"]
            B.log("rewards_watch_dropped", reason="excluded")
            continue
        if status == last:
            continue
        alert = status in ("near", "out", "none") or (status == "in" and last in ("near", "out", "none"))
        if not alert:
            updates[uid] = (status, None)
            continue
        if now - float(w.get("sent") or 0) < cool:
            continue   # keep the old status so the change is reported once the cooldown is over
        text = (ALERT_TEXT[status] % short(w["wallet"]) + "\n\nDetails: /rewards \u00B7 Stop alerts: /rewards, then "
                "Stop line alerts.\n\n" + FOOTER)
        r = _send_alert(B, uid, text)
        if _gone(r):
            drop[uid] = w["wallet"]
            B.log("rewards_watch_dropped", reason="unreachable")
            continue
        if isinstance(r, dict) and r.get("ok"):
            sent += 1
            updates[uid] = (status, now)

    def _apply(d):
        for uid, wallet in drop.items():
            if (d["watch"].get(uid) or {}).get("wallet") == wallet:
                d["watch"].pop(uid, None)
        for uid, (status, ts) in updates.items():
            if uid in d["watch"]:
                d["watch"][uid]["last"] = status
                if ts is not None:
                    d["watch"][uid]["sent"] = ts
    if updates or drop:
        transact(_apply)
    return sent


def _alert_loop():
    first = True
    while True:
        time.sleep(FIRST_CHECK_SECONDS if first else _num("alert_check_seconds", 900, 86400))
        first = False
        B = _loop["B"]
        try:
            if B is not None and mode() != "off" and watching_count() > 0:
                check_alerts(B)
        except Exception as e:  # noqa: BLE001
            sys.stderr.write("rewards alert loop: %s\n" % type(e).__name__)


def ensure_loop(B):
    with _lock:
        _loop["B"] = B
        if _loop["thread"] is None and not SYNC:
            t = threading.Thread(target=_alert_loop, daemon=True, name="rewards-alerts")
            _loop["thread"] = t
            t.start()


def start_loop(B):
    """Called from bot.py at startup so saved watchers keep getting alerts after a restart or deploy (M1).
    No-op when the tool is off or in dry-run."""
    if mode() == "off" or getattr(B, "DRY_RUN", False):
        return False
    ensure_loop(B)
    return True


# ---------- Telegram ----------
def _btn(text, data):
    return {"text": text, "callback_data": CALLBACK_PREFIX + data}


def _result_kb(uid, ev):
    w = watching(uid)
    rows = [[_btn("\U0001F50E Check another wallet", "again")]]
    if ev.get("status") in ("in", "near", "out"):
        if w and w.get("wallet") == ev["wallet"]:
            rows.append([_btn("\U0001F515 Stop line alerts", "unwatch")])
        else:
            rows.append([_btn("\U0001F514 Alert me near or below the line", "watch")])
    elif w:
        rows.append([_btn("\U0001F515 Stop line alerts", "unwatch")])
    return {"inline_keyboard": rows}


def _answer_cb(B, cb, text=None):
    try:
        p = {"callback_query_id": cb.get("id")}
        if text:
            p["text"] = text
        B.act("answerCallbackQuery", "rewards_tap", **p)
    except Exception:  # noqa: BLE001
        sys.stderr.write("rewards: could not answer tap\n")


def _ask_wallet(B, uid, chat_id, why, note=None):
    try:
        import dm_waiting
        import guided_tools
        _had, ok = guided_tools.end_prompts(B, uid)
        if ok:
            dm_waiting.set_waiting(uid, KEY, WAIT_SECONDS)
    except Exception as e:  # noqa: BLE001
        B.log("rewards_error", error=type(e).__name__)
    B.send(((note + "\n\n") if note else "") + prompt_text() + "\n\n(/cancel to stop)", why, chat_id=chat_id)


def run_secret_refusal(B, msg, private):
    GB.delete(B, msg, private, "rewards_secret_paste")
    B.log("rewards_secret_refused", private=private)
    GB.send(B, msg, "\U0001F6D1 STOP. That looks like a seed phrase or private key. I deleted it if I could. Never share "
            "it with anyone, not even a bot. The rewards check only needs your PUBLIC wallet address.", private,
            "rewards_secret_warning", reply=False)
    return True


def _cmd_of(msg):
    m = re.match(r"^\s*/([A-Za-z_]+)", str(msg.get("text") or msg.get("caption") or ""))
    return m.group(1).lower() if m else ""


def _work_check(B, msg, wallet, uid):
    chat_id = (msg.get("chat") or {}).get("id") or uid
    try:
        owners, stale = holder_table()
        excluded = excluded_wallets()
    except Exception as e:  # noqa: BLE001
        B.log("rewards_error", error=type(e).__name__)
        B.send(ICON + " I couldn't read the $CCAT holder list right now, so I can't check rewards. Please try again "
               "in a few minutes. Nothing was saved.", "rewards_unavailable", chat_id=chat_id)
        return
    lookup, via = resolve_wallet(wallet, owners)
    ev = evaluate(lookup, owners, excluded)
    price = price_usd() if ev["status"] == "out" else None
    with _lock:
        if len(_last_checked) > 5000:
            _last_checked.clear()
        _last_checked[int(uid)] = (lookup, ev["status"])
    B.send(result_text(ev, price, stale, via), "private:/rewards", chat_id=chat_id, reply_markup=_result_kb(uid, ev))
    B.log("rewards_checked", status=ev["status"])


def _work_line(B, msg, private, reply=True):
    try:
        owners, stale = holder_table()
        st = line_stats(owners, excluded_wallets())
    except Exception as e:  # noqa: BLE001
        B.log("rewards_error", error=type(e).__name__)
        GB.send(B, msg, ICON + " I couldn't read the $CCAT holder list right now. Please try again later.", private,
                "rewards_line_unavailable", reply=reply)
        return
    markup = {"inline_keyboard": [[{"text": ICON + " Check my wallet privately", "url": deep_link()}]]}
    GB.send(B, msg, line_text(st, stale), private, "command:/rewardsline", reply=reply, markup=markup)


def line_cooldown_hit(uid, chat_key=None):
    """True = don't post. Per user, and per chat for the group-wide slot (L8). The chat slot is reserved here;
    release_line_slot() gives it back when the job queue was busy and nothing was posted."""
    if COOL.hit("line:%s" % uid, _num("line_user_cooldown_seconds", 0, 86400)):
        return True
    secs = _num("line_group_cooldown_seconds", 0, 86400)
    if secs <= 0:
        return False
    now = time.monotonic()
    with _lock:
        last = _line_last.get(chat_key)
        if last is not None and now - last < secs:
            return True
        if len(_line_last) > 1000:
            _line_last.clear()
        _line_last[chat_key] = now
    return False


def release_line_slot(chat_key):
    with _lock:
        _line_last.pop(chat_key, None)


_B58 = "1-9A-HJ-NP-Za-km-z"
_WALLET_TOKEN = re.compile("(?<![" + _B58 + "])[" + _B58 + "]{32,44}(?![" + _B58 + "])")


def has_wallet(text):
    """True when a Solana wallet appears anywhere in the text, not only as the whole argument (L6)."""
    for tok in _WALLET_TOKEN.findall(str(text or "")[:4000]):
        if classify(tok)[0] == "wallet":
            return True
    return False


def run(B, msg, rest, private):
    frm = msg.get("from") or {}
    text = str(msg.get("text") or msg.get("caption") or "")
    wiped = False
    if not private and not _secret(text or rest) and has_wallet(text or rest):
        # L6: a wallet anywhere in the message, and before the access check so non-admins' pastes go too
        GB.delete(B, msg, False, "rewards_wallet_in_group")
        B.log("rewards_wallet_in_group")
        wiped = True
    if not allowed(B, frm):
        return False
    ensure_loop(B)
    uid = frm.get("id")
    cmd = _cmd_of(msg)
    if (rest and _secret(rest)) or (text and not cmd and _secret(text)):
        return run_secret_refusal(B, msg, private)
    if not private:
        if cmd == "rewardsline":
            chat_key = (msg.get("chat") or {}).get("id")
            if line_cooldown_hit(uid, chat_key):
                B.log("rewards_line_cooldown")
                return True
            if not JOBS.try_start(_work_line, (B, msg, False, not wiped), sync=SYNC):   # L7: no reply to a deleted msg
                release_line_slot(chat_key)   # L8: nothing posted, so don't lock the group
                B.log("rewards_busy")
            return True
        if COOL.hit("btn:%s" % uid, _num("group_button_cooldown_seconds", 0, 86400)):
            B.log("rewards_group_cooldown")
            return True
        markup = {"inline_keyboard": [[{"text": ICON + " Check my $COST rewards", "url": deep_link()}]]}
        GB.send(B, msg, ICON + " Check if your wallet gets $COST rewards in a private chat with me. Never post your "
                "wallet or seed phrase in the group.", False, "command:/rewards:group", reply=not wiped, markup=markup)
        return True
    if not uid:
        return False
    chat_id = (msg.get("chat") or {}).get("id") or uid
    if cmd == "rewardsline":
        if COOL.hit("dmline:%s" % uid, 10):
            return True
        if not JOBS.try_start(_work_line, (B, msg, True), sync=SYNC):
            B.send(ICON + " Busy right now. Please try again in a minute.", "rewards_busy", chat_id=chat_id)
        return True
    kind, wallet = classify(rest)
    if kind == "empty":
        w = watching(uid)
        if w:
            B.send(ICON + " Line alerts are ON for wallet %s." % short(w["wallet"]), "private:/rewards:watching",
                   chat_id=chat_id, reply_markup={"inline_keyboard": [[_btn("\U0001F515 Stop line alerts", "unwatch")]]})
        _ask_wallet(B, uid, chat_id, "private:/rewards:prompt")
        return True
    if kind != "wallet":
        _ask_wallet(B, uid, chat_id, "private:/rewards:invalid", note="\u26A0\uFE0F That doesn't look like a Solana wallet address.")
        return True
    if COOL.hit("u:%s" % uid, _num("user_cooldown_seconds", 0, 3600)):
        B.send("\u23F3 One check at a time, please. Try again in a few seconds.", "rewards_cooldown", chat_id=chat_id)
        return True
    if not JOBS.try_start(_work_check, (B, msg, wallet, uid), sync=SYNC):
        B.send(ICON + " The rewards check is busy right now. Please try again in a minute.", "rewards_busy", chat_id=chat_id)
    return True


def on_callback(B, cb):
    data = str(cb.get("data") or "")
    frm = cb.get("from") or {}
    uid = frm.get("id")
    m = _CB_RE.match(data)
    if not m or not uid:
        _answer_cb(B, cb, "That button has expired. Type /rewards.")
        return True
    if not allowed(B, frm):
        _answer_cb(B, cb, "The rewards check is switched off right now.")
        return True
    msg = cb.get("message") or {}
    chat = msg.get("chat") or {}
    if chat.get("type") != "private":
        try:
            B.act("answerCallbackQuery", "rewards_open_private", callback_query_id=cb.get("id"), url=deep_link())
        except Exception:  # noqa: BLE001
            sys.stderr.write("rewards: could not answer tap\n")
        return True
    ensure_loop(B)
    what = m.group(1)
    chat_id = chat.get("id") or uid
    try:
        if what == "again":
            _answer_cb(B, cb)
            _ask_wallet(B, uid, chat_id, "rewards:again")
        elif what == "watch":
            with _lock:
                last = _last_checked.get(int(uid))
            if not last:
                _answer_cb(B, cb, "Check your wallet again first, then tap the alert button.")
                return True
            ok = set_watch(uid, last[0], last[1])
            _answer_cb(B, cb, "\U0001F514 Line alerts ON" if ok else "Alerts are full right now, sorry.")
            if ok:
                B.log("rewards_watch_on")
                B.send("\U0001F514 Line alerts ON for wallet %s. I'll message you here if it gets within 10%% of the "
                       "line, drops below it, or gets back in. Only this wallet is saved, with your Telegram id. Stop any "
                       "time: /rewards, then Stop line alerts." % short(last[0]), "rewards:watch", chat_id=chat_id,
                       reply_markup={"inline_keyboard": [[_btn("\U0001F515 Stop line alerts", "unwatch")]]})
        elif what == "unwatch":
            _answer_cb(B, cb)
            B.send("Stop line alerts and delete the saved wallet?", "rewards:unwatch", chat_id=chat_id,
                   reply_markup={"inline_keyboard": [[_btn("Yes, stop and delete", "unwatchyes")]]})
        elif what == "unwatchyes":
            had = stop_watch(uid)
            _answer_cb(B, cb, "Stopped and deleted" if had else "Alerts were already off")
            B.log("rewards_watch_off")
        else:
            w = watching(uid)
            _answer_cb(B, cb, ("Alerts ON for " + short(w["wallet"])) if w else "Alerts are off")
    except Exception as e:  # noqa: BLE001
        B.log("rewards_error", error=type(e).__name__)
        _answer_cb(B, cb, "Something went wrong. Please try /rewards again.")
    return True
