#!/usr/bin/env python3
"""/radar (alias /rugradar) Copycat & Rug Radar for Costco Cat admins (Dec 30 2026).

A background sweep (every ~10 min, paced) pulls newly listed and promoted Solana tokens from free public feeds:
  - DexScreener token-profiles/latest, token-boosts/latest, token-boosts/top, community-takeovers/latest
  - GeckoTerminal solana new_pools (newly created pairs; DexScreener has no free "new pairs" endpoint)
  - GeckoTerminal solana trending_pools + DexScreener top boosts (the "trending" set copycats imitate)
  - DexScreener search for "CCAT" and "costco cat" ($CCAT impersonators)
Each new token is checked for copycat signs (big brand / celebrity name, the ticker or name of a trending token,
$CCAT itself, RugCheck's own copycat flag) and run through the Token Safety Scanner (/safescan, token_scanner_tg:
gather -> facts_from -> score, reused, not duplicated). Copycats and high-risk results (mint or freeze on, unlocked LP,
concentrated holders, very new, low safescan score) are kept in a capped flagged list.

Admins only, private chat: /radar shows the latest flagged list with scores. Buttons: Refresh, Sweep now, a DM digest
toggle (off by default, per admin) and one-tap "Draft Red Flag", which writes a PRIVATE draft in the Red Flags post
style to research_work/redflags_radar_drafts.jsonl. Nothing is ever posted to the group by this module.
Already-posted Red Flags (research_work/redflags_posted.json) are never flagged again or re-drafted.

Reuses: token_scanner_tg (scan + pacing + cache), safety_tools.dex_tokens_batch (names), prepump_system/
copycat_ticker_watch.py (brand list + ticker matcher, loaded by file path so prepump modules never shadow bot modules),
redflags.safe_label / short_ca (label-safe names).
Data on disk (capped): data/copycat_rug_radar/state.json (seen, pending, digest prefs, last sweep),
data/copycat_rug_radar/flagged.json (newest first, keep_flagged), research_work/redflags_radar_drafts.jsonl (keep_drafts).
Config: config.json -> "copycat_rug_radar": {"mode": "off|admins", ...}. "public" is treated as admins. Edit live.
"""
import atexit
import fcntl
import importlib.util
import json
import os
import re
import sys
import tempfile
import threading
import time
from datetime import datetime
from zoneinfo import ZoneInfo

import guided_base as GB
import token_scanner_tg as TS

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = "radar"
SECTION = "copycat_rug_radar"
COMMANDS = ("radar", "rugradar")
CALLBACK_PREFIX = "rradar:"
ICON = "\U0001F6F0\uFE0F"
NAME = "Copycat & Rug Radar"
MENU_BUTTON = {"text": ICON + " Copycat & Rug Radar", "callback_data": KEY + ":open"}
RUN_ON_OPEN = True
MOD_EXEMPT = False
SYNC = False
CFG_PATH = os.path.join(HERE, "config.json")
DATA_DIR = os.path.join(HERE, "data", "copycat_rug_radar")
STATE_PATH = os.path.join(DATA_DIR, "state.json")
FLAGGED_PATH = os.path.join(DATA_DIR, "flagged.json")
DRAFTS_PATH = os.path.join(HERE, "research_work", "redflags_radar_drafts.jsonl")
POSTED_PATH = os.path.join(HERE, "research_work", "redflags_posted.json")
COPYCAT_DRAFTS_PATH = os.path.join(HERE, "research_work", "redflags_copycat_drafts.jsonl")
BRANDS_PATH = os.path.join(HERE, "prepump_system", "copycat_brand_tickers.json")
WATCH_PATH = os.path.join(HERE, "prepump_system", "copycat_ticker_watch.py")
PT = ZoneInfo("America/Dawson_Creek")   # fixed UTC-7 all year, same as the Red Flags posts ("MST / UTC-7")
CLOCK = time.time
DEFAULTS = {"mode": "off", "interval_seconds": 600, "max_scans_per_cycle": 15, "max_new_age_hours": 24,
            "keep_flagged": 300, "keep_seen": 4000, "seen_ttl_hours": 72, "keep_pending": 150, "pending_ttl_hours": 6,
            "keep_drafts": 200, "digest_min_gap_seconds": 1800, "list_size": 8, "manual_sweep_gap_seconds": 120,
            "extra_names": [],
            # v4 (Kepler #2 v3 review)
            "user_cooldown_seconds": 3, "group_pointer_cooldown_seconds": 30, "max_digest_subscribers": 200,
            "digest_send_gap_seconds": 0.1, "digest_batch_per_sweep": 40}
LIMITS = {"interval_seconds": (300, 3600), "max_scans_per_cycle": (1, 25), "max_new_age_hours": (1, 168),
          "keep_flagged": (20, 2000), "keep_seen": (200, 20000), "seen_ttl_hours": (6, 336), "keep_pending": (10, 1000),
          "pending_ttl_hours": (1, 48), "keep_drafts": (20, 2000), "digest_min_gap_seconds": (300, 86400),
          "list_size": (3, 10), "manual_sweep_gap_seconds": (30, 3600),
          "user_cooldown_seconds": (0, 120), "group_pointer_cooldown_seconds": (0, 3600),
          "max_digest_subscribers": (1, 5000), "digest_batch_per_sweep": (1, 500)}
# Celebrities / brands not in the maintained brand file (copycat_brand_tickers.json covers ELON, GEMINI, STARLINK, ...).
EXTRA_NAMES = ("MUSK", "TRUMP", "MELANIA", "BARRON", "SAYLOR", "VITALIK", "BUTERIN", "BEZOS", "ZUCKERBERG", "KANYE",
               "MRBEAST", "BLACKROCK", "COINBASE", "BINANCE", "ROBINHOOD", "PAYPAL", "OPENSEA", "PHANTOM", "TAYLORSWIFT")
WORD_EXACT_ONLY = {"PUMP", "META", "AMD", "XAI", "SAM", "INTEL", "NIKE", "APPLE", "GROK"}   # too common inside meme names
CCAT_TICKERS = {"CCAT", "COSTCOCAT", "COSTCOPUSSYCAT", "COSTCOPUSSY"}
DS = "https://api.dexscreener.com"
GT = "https://api.geckoterminal.com/api/v2/networks/solana"
DS_FEEDS = (("ds_profiles", DS + "/token-profiles/latest/v1"), ("ds_boosts", DS + "/token-boosts/latest/v1"),
            ("ds_top_boosts", DS + "/token-boosts/top/v1"), ("ds_cto", DS + "/community-takeovers/latest/v1"))
GT_NEW = GT + "/new_pools?page=1&include=base_token"
GT_TREND = GT + "/trending_pools?page=1&include=base_token"
CCAT_SEARCHES = ("CCAT", "costco cat")
SOL_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")
_CB_RE = re.compile(r"^rradar:(home|run|dig|d:([1-9A-HJ-NP-Za-km-z]{32,44}))$")
FOOT_ADMINS = "Admins only. Nothing here is posted anywhere. NFA, DYOR."
FOOT_PUBLIC = "Nothing here is posted anywhere. NFA, DYOR."


def foot():
    return FOOT_PUBLIC if mode() == "public" else FOOT_ADMINS


FOOT = FOOT_ADMINS   # kept for callers; texts use foot()

SOURCES = {}   # tests replace fetchers here
TS.PACERS.setdefault("api.geckoterminal.com", TS.Pacer(2.5, max_wait=12.0))

_run_lock = threading.Lock()
_io_lock = threading.RLock()
_started = [False]
_last_manual = [0.0]
_brand_cache = {"mtime": None, "map": None}
_watch_mod = [None]
# K2 fixes (Dec 30 2026)
SWEEP_LOCK_NAME = ".sweep.lock"
BACKOFF_CAP_SECONDS = 3600      # H1: failed sweeps back off 1x, 2x, 4x ... the interval, capped here
PROGRESS_EVERY = 5              # L1: save seen/flagged progress every N scans
TMP_STALE_SECONDS = 3600        # L3: orphan temp files older than this are removed at sweep start
_sched = {"last_attempt": 0.0, "fails": 0, "next_ok": 0.0}   # H1: in-memory schedule of the background loop
_stop = threading.Event()       # L1: set at interpreter exit so a running sweep stops quietly
_bot = [None]
# v4 fixes (Dec 30 2026, Kepler #2 v3 review)
PRIVATE_MODE = 0o600            # M4: state.json (+ .bak) and the drafts file hold member ids / private drafts
_user_cd = GB.Cooldown()        # M2: per-user cooldown for /radar and buttons
_group_cd = GB.Cooldown()       # M2: one shared cooldown for the group pointer
SLEEP = time.sleep              # digest pacing (tests replace it)
DISCLAIMER = ("\u2139\uFE0F These are automated warning signs, not proof of copying or of a rug pull. "
              "An empty list does not mean a coin is safe.")   # L2


class StateCorrupt(Exception):
    """L4: state.json exists but cannot be read/parsed (and no good backup): never overwrite it."""


atexit.register(_stop.set)
try:   # v2 L2: threading's own exit hooks run before concurrent.futures refuses new work
    threading._register_atexit(_stop.set)   # noqa: SLF001
except Exception:  # noqa: BLE001 - older Python without threading exit hooks: atexit + message check still apply
    sys.stderr.write("copycat_rug_radar: threading exit hook unavailable\n")


# ---------------- config ----------------
def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            c.update(json.load(f).get(SECTION) or {})
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("copycat_rug_radar config read failed: %s\n" % type(e).__name__)
    try:
        c["digest_send_gap_seconds"] = max(0.0, min(2.0, float(c.get("digest_send_gap_seconds", DEFAULTS["digest_send_gap_seconds"]))))
    except (TypeError, ValueError):
        c["digest_send_gap_seconds"] = DEFAULTS["digest_send_gap_seconds"]
    for k, (lo, hi) in LIMITS.items():
        try:
            c[k] = int(max(lo, min(hi, float(c.get(k, DEFAULTS[k])))))
        except (TypeError, ValueError):
            c[k] = DEFAULTS[k]
    return c


def mode():
    m = str(cfg().get("mode", "off")).lower()
    return m if m in ("admins", "public") else "off"   # Dec 30 2026 v3: public = everyone, private chat only


def is_on():
    return False   # never shown on the public /tools menu


def handles(cmd):
    return cmd in COMMANDS and mode() != "off"


def prompt_text():
    return ICON + " " + NAME + ": type /radar to see the latest flagged tokens."


def _pasted_secret(rest):
    """L8a: guided_tools.on_command asks this before dropping an admins-only command from a non-admin."""
    return bool(rest) and TS.is_secret(rest)


def run_secret_refusal(B, msg, private):
    GB.delete(B, msg, private, "copycat_rug_radar_secret_paste")
    B.log("copycat_rug_radar_secret_refused", private=private)
    GB.send(B, msg, "\U0001F6D1 STOP. That looks like a seed phrase or private key. I deleted it if I could. Never share it "
            "with anyone, not even a bot.", private, "copycat_rug_radar_secret_warning", reply=False)
    return True


def redact_for_log(text):
    s = str(text or "")
    if GB.cmd_re(COMMANDS).match(s) and TS.is_secret(s):
        return "/radar [secret removed]"
    return None


def mod_input_ok(rest):
    return not str(rest or "").strip()


def _admin(B, frm):
    """May this user open /radar? admins mode: group admins only. public mode: everyone. off: nobody."""
    m = mode()
    if m == "off":
        return False
    if m == "public":
        return bool((frm or {}).get("id"))
    try:
        return bool(B.is_privileged({"from": frm or {}}))
    except Exception:  # noqa: BLE001
        return False


# ---------------- small helpers ----------------
def _src(name, fn):
    return SOURCES.get(name, fn)


def ptime(ts, with_day=False):
    try:
        d = datetime.fromtimestamp(float(ts), PT)
    except (TypeError, ValueError, OSError):
        return "?"
    t = d.strftime("%I:%M %p").lstrip("0")
    return (d.strftime("%b ") + str(d.day) + ", " + t) if with_day else t


def norm(s):
    s = str(s or "").strip().lstrip("$")
    return "".join(ch for ch in s.upper() if ch.isalnum())


def words(text):
    s = re.sub(r"([a-z])([A-Z])", r"\1 \2", str(text or ""))
    return [w for w in re.split(r"[^A-Za-z0-9]+", s.upper()) if w]


def _redflags():
    try:
        import redflags
        return redflags
    except Exception:  # noqa: BLE001
        return None


def short_ca(m):
    rf = _redflags()
    if rf is not None:
        return rf.short_ca(m)
    m = str(m or "")
    return "%s\u2026%s" % (m[:6], m[-4:]) if len(m) > 12 else m


def safe_name(sym, name):
    """(label, symbol) that is safe for a Red Flags post: banned words / links / disrespect hidden."""
    rf = _redflags()
    if rf is not None:
        try:
            return rf.safe_label(sym, name)
        except Exception:  # noqa: BLE001
            sys.stderr.write("copycat_rug_radar: safe_label failed\n")
    s = re.sub(r"[^\w]", "", str(sym or ""))[:14] or "?"
    if TS.BANNED.search(s):
        s = "(ticker hidden)"
    return "$" + s, s


def _atomic_write(path, obj, mode=0o644):
    """L3: unique temp file in the same folder (tempfile), removed if the write fails.
    v4 M4: state.json and the drafts file are written 0600 (mkstemp already creates 0600)."""
    d = os.path.dirname(path)
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix="." + os.path.basename(path) + ".", suffix=".tmp", dir=d)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _clean_stale_tmp(now=None):
    """L3: remove orphan temp files (old "<path>.tmp<pid>" or new ".name.xxxx.tmp") left by a killed process."""
    now = time.time() if now is None else now
    removed = 0
    for d, bases in ((DATA_DIR, ("state.json", "flagged.json")), (os.path.dirname(DRAFTS_PATH), (os.path.basename(DRAFTS_PATH),))):
        try:
            names = os.listdir(d)
        except OSError:
            continue
        for n in names:
            if not any((n.startswith(b + ".tmp") or (n.startswith("." + b + ".") and n.endswith(".tmp"))) for b in bases):
                continue
            p = os.path.join(d, n)
            try:
                if os.path.isfile(p) and now - os.path.getmtime(p) > TMP_STALE_SECONDS:
                    os.unlink(p)
                    removed += 1
            except OSError:
                pass
    return removed


def _read_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("copycat_rug_radar: could not read %s: %s\n" % (os.path.basename(path), type(e).__name__))
        return default


def _state_bak():
    return STATE_PATH + ".bak"


def _read_state_file(path):
    """(status, dict). status: missing | ok | bad."""
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
    except FileNotFoundError:
        return "missing", None
    except Exception:  # noqa: BLE001
        return "bad", None
    return ("ok", d) if isinstance(d, dict) else ("bad", None)


def _tighten(path):
    """v4 M4: files already on disk from v3 are 0644; make them private (0600)."""
    try:
        if os.path.exists(path) and (os.stat(path).st_mode & 0o777) != PRIVATE_MODE:
            os.chmod(path, PRIVATE_MODE)
    except OSError:
        pass


def load_state():
    """v4 L4: a damaged state.json is NOT silently replaced by defaults. Use state.json.bak when it is good,
    otherwise raise StateCorrupt so nothing overwrites the damaged file."""
    with _io_lock:
        status, st = _read_state_file(STATE_PATH)
        if status == "bad":
            bstatus, bst = _read_state_file(_state_bak())
            sys.stderr.write("copycat_rug_radar: state.json unreadable; backup %s\n" % ("used" if bstatus == "ok" else "unavailable"))
            if bstatus != "ok":
                raise StateCorrupt("state.json unreadable")
            st = bst
        elif status == "missing":
            st = {}
        _tighten(STATE_PATH)
        _tighten(_state_bak())
    st = dict(st)
    for k, d in (("seen", {}), ("pending", {}), ("digest", {}), ("digest_queue", []), ("attempts", {})):
        if not isinstance(st.get(k), type(d)):
            st[k] = d
    st["digest"] = {u: True for u, on in st["digest"].items() if on}   # v4 M3: OFF entries are not kept
    return st


def save_state(st):
    """v4 L4: keep the last good state.json as state.json.bak; refuse to overwrite a damaged state.json
    unless the backup is good (then the damaged copy is kept as state.json.corrupt)."""
    with _io_lock:
        status, cur = _read_state_file(STATE_PATH)
        if status == "bad":
            bstatus, _b = _read_state_file(_state_bak())
            if bstatus != "ok":
                sys.stderr.write("copycat_rug_radar: refusing to overwrite unreadable state.json\n")
                raise StateCorrupt("state.json unreadable")
            try:
                os.replace(STATE_PATH, STATE_PATH + ".corrupt")
                os.chmod(STATE_PATH + ".corrupt", PRIVATE_MODE)
            except OSError:
                pass
        elif status == "ok":
            _atomic_write(_state_bak(), cur, PRIVATE_MODE)
        _atomic_write(STATE_PATH, st, PRIVATE_MODE)


def load_flagged():
    with _io_lock:
        d = _read_json(FLAGGED_PATH, [])
    return [x for x in d if isinstance(x, dict) and x.get("mint")] if isinstance(d, list) else []


def save_flagged(rows, keep):
    with _io_lock:
        _atomic_write(FLAGGED_PATH, rows[:keep])


def posted_mints():
    """Mints already posted as Red Flags. Never flagged again, never re-drafted."""
    d = _read_json(POSTED_PATH, {})
    out = set(d.keys()) if isinstance(d, dict) else set()
    return out


def copycat_watch_mints():
    """Mints already in the twice-daily copycat ticker watch drafts (shown as a note, not skipped)."""
    out = set()
    try:
        with open(COPYCAT_DRAFTS_PATH, encoding="utf-8") as f:
            for line in f:
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                for dd in rec.get("decisions") or []:
                    if dd.get("mint"):
                        out.add(dd["mint"])
    except FileNotFoundError:
        return out
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("copycat_rug_radar: copycat drafts read failed: %s\n" % type(e).__name__)
    return out


def ccat_ca():
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            return str(json.load(f).get("contract_address") or "")
    except Exception:  # noqa: BLE001
        return ""


# ---------------- brand list (reused from copycat_ticker_watch) ----------------
def _watch():
    if _watch_mod[0] is None:
        spec = importlib.util.spec_from_file_location("ccat_copycat_ticker_watch", WATCH_PATH)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _watch_mod[0] = mod
    return _watch_mod[0]


def brand_map():
    """{normalized ticker/alias: brand} from the maintained brand file; reloaded when the file changes."""
    try:
        mt = os.path.getmtime(BRANDS_PATH)
        if _brand_cache["map"] is None or _brand_cache["mtime"] != mt:
            w = _watch()
            _data, brands = w.load_brands(BRANDS_PATH)
            _brand_cache["map"], _brand_cache["mtime"] = w.ticker_map(brands), mt
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("copycat_rug_radar: brand list failed: %s\n" % type(e).__name__)
        return _brand_cache["map"] or {}
    return _brand_cache["map"]


def _word_hit(target, ws, grams):
    if target in grams:
        return True
    if target in WORD_EXACT_ONLY or len(target) < 4:
        return False
    return any(w.startswith(target) for w in ws)


def brand_hit(symbol, name, mint, bmap=None, extras=()):
    """(brand_key, label, official) when the ticker or name copies a big brand / celebrity, else None.
    official: a mint, None (brand file says "none official") or "" (extra name list: official token unknown)."""
    bmap = brand_map() if bmap is None else bmap
    key = norm(symbol)
    b = bmap.get(key) if key else None
    if b is not None:
        try:
            ok = _watch().name_hints_ok(b, symbol, name, key)
        except Exception:  # noqa: BLE001
            ok = True
        if ok and b.get("_official") != mint:
            return b["_ticker"], b.get("label") or b["_ticker"], b.get("_official")
    ws = words(name) + words(symbol) + ([key] if key else [])
    grams = set(ws) | {ws[i] + ws[i + 1] for i in range(len(ws) - 1)}
    for t, bb in bmap.items():
        if t != bb.get("_ticker") or t in WORD_EXACT_ONLY:   # word matching only on primary tickers
            continue
        if _word_hit(t, ws, grams) and bb.get("_official") != mint:
            return t, bb.get("label") or t, bb.get("_official")
    for e in tuple(EXTRA_NAMES) + tuple(extras or ()):
        t = norm(e)
        if t in bmap:
            continue   # L5: now on the verified brand list (e.g. TRUMP, MELANIA): the brand-file rules above decide
        if t and _word_hit(t, ws, grams):
            return t, t.title(), ""   # "" = not on the verified brand list (official token unknown here)
    return None


def ccat_hit(symbol, name, mint, ca):
    if not mint or mint == ca:
        return False
    key = norm(symbol)
    if key in CCAT_TICKERS:
        return True
    blob = "".join(words(name) + words(symbol))
    return "COSTCO" in blob and ("CAT" in blob.replace("COSTCO", "") or "PUSSY" in blob)


def ccat_strong(symbol, name):
    """True when the name itself points at Costco Cat (not just a shared $CCAT ticker on some other cat coin)."""
    return "COSTCO" in "".join(words(name) + words(symbol))


def trend_hit(cand, tindex):
    """The trending token this candidate copies (same ticker or same name, different mint), else None.
    L4: a ticker-only hit needs a ticker of 4+ characters that is not all digits ($2027, $2028, $Max were noise),
    unless the candidate's name matches the trending token too. An all-digit name never counts as a name match.
    v2 L1: symbol and name indexes are separate. A name match means the candidate's name equals a trending token's
    NAME; it equals a trending TICKER only when that name is 4+ characters and not all digits."""
    key = norm(cand.get("symbol"))
    nm = norm(cand.get("name"))
    mint = cand.get("mint")
    syms, names = tindex.get("symbols") or {}, tindex.get("names") or {}
    name_match = None
    if len(nm) >= 3 and not nm.isdigit():
        t = names.get(nm)
        if t and t.get("mint") != mint:
            name_match = t
        elif len(nm) >= 4:
            t = syms.get(nm)
            if t and t.get("mint") != mint:
                name_match = t
    if name_match is not None:
        return name_match
    if len(key) < 4 or key.isdigit():
        return None
    hits = [idx.get(key) for idx in (syms, names)]
    if any(t and t.get("mint") == mint for t in hits):
        return None   # the candidate is itself the trending token for this ticker
    for t in hits:
        if t:
            return t
    return None


def trending_index(rows):
    """{"symbols": {normalized symbol: trending token}, "names": {normalized name: trending token}},
    each keeping the trending token with the most liquidity. Kept separate (v2 L1)."""
    idx = {"symbols": {}, "names": {}}
    for r in rows:
        for part, k in (("symbols", norm(r.get("symbol"))), ("names", norm(r.get("name")))):
            if len(k) < 3:
                continue
            cur = idx[part].get(k)
            if cur is None or (r.get("liq") or 0) > (cur.get("liq") or 0):
                idx[part][k] = r
    return idx


def copycat_reasons(cand, tindex, ca, bmap=None, extras=(), facts=None):
    """List of (kind, text) copycat reasons. kind: ccat | brand | trending | rugcheck."""
    out = []
    sym, nm, mint = cand.get("symbol") or "", cand.get("name") or "", cand.get("mint") or ""
    if ccat_hit(sym, nm, mint, ca):
        if ccat_strong(sym, nm):
            out.append(("ccat", "May be using the Costco Cat ($CCAT) name. Our only CA is %s" % short_ca(ca)))
        else:
            out.append(("ccat_ticker", "May be using the $CCAT ticker but is not Costco Cat. Our only CA is %s" % short_ca(ca)))
    bh = brand_hit(sym, nm, mint, bmap, extras)
    if bh and not (bh[0] == "COSTCO" and out and out[0][0] == "ccat"):
        official = bh[2]
        if official == "":
            out.append(("name", "May be using the %s name. Nothing ties this mint to the real person or brand; check their official links." % bh[1]))
        else:
            out.append(("brand", "May be using the %s name. %s" % (bh[1], ("Official Solana contract: " + short_ca(official)) if official
                                                           else "No verified official Solana token for it.")))
    th = trend_hit(cand, tindex)
    if th:
        out.append(("trending", "Shares a ticker or name with trending $%s (%s)" % (re.sub(r"[^\w]", "", th.get("symbol") or "?")[:14],
                                                                      short_ca(th.get("mint")))))
    for r in ((facts or {}).get("risks") or []):
        if TS.COPYCAT.search(str(r.get("name") or "")):
            out.append(("rugcheck", "RugCheck flags it as a copycat token"))
            break
    return out


# ---------------- fetchers (free public, paced through token_scanner_tg.http_json) ----------------
def _get(url):
    status, d = TS.http_json(url, timeout=15)
    if status == -1:   # paced out by a member scan; one short retry
        time.sleep(2.0)
        status, d = TS.http_json(url, timeout=15)
    return status, d


def fetch_ds_feed(url):
    st, d = _get(url)
    return [x for x in (d or []) if isinstance(x, dict) and x.get("chainId") == "solana"] if st == 200 and isinstance(d, list) else None


def _gt_rows(d):
    inc = {i.get("id"): (i.get("attributes") or {}) for i in (d or {}).get("included") or [] if isinstance(i, dict)}
    rows = []
    for p in (d or {}).get("data") or []:
        a = p.get("attributes") or {}
        bid = (((p.get("relationships") or {}).get("base_token") or {}).get("data") or {}).get("id") or ""
        mint = bid.replace("solana_", "", 1)
        if not SOL_RE.match(mint):
            continue
        b = inc.get(bid) or {}
        created = None
        try:
            created = datetime.fromisoformat(str(a.get("pool_created_at")).replace("Z", "+00:00")).timestamp()
        except (TypeError, ValueError):
            created = None
        rows.append({"mint": mint, "symbol": b.get("symbol") or str(a.get("name") or "").split(" / ")[0],
                     "name": b.get("name") or "", "created": created, "liq": TS.fnum(a.get("reserve_in_usd"), 0)})
    return rows


def fetch_gt(url):
    st, d = _get(url)
    return _gt_rows(d) if st == 200 and isinstance(d, dict) else None


def fetch_ds_search(q):
    st, d = _get(DS + "/latest/dex/search?q=" + q.replace(" ", "%20"))
    if st != 200 or not isinstance(d, dict):
        return None
    rows = []
    for p in d.get("pairs") or []:
        if p.get("chainId") != "solana":
            continue
        b = p.get("baseToken") or {}
        rows.append({"mint": b.get("address") or "", "symbol": b.get("symbol") or "", "name": b.get("name") or "",
                     "liq": TS.fnum((p.get("liquidity") or {}).get("usd"), 0),
                     "created": (TS.fnum(p.get("pairCreatedAt")) or 0) / 1000.0 or None})
    return rows


def fetch_names(mints):
    """{mint: {symbol, name, liquidity_usd, ...}} via safety_tools.dex_tokens_batch (30 per call, max 90)."""
    try:
        import safety_tools
        return safety_tools.dex_tokens_batch(list(mints)[:90]) or {}
    except Exception:  # noqa: BLE001
        return {}


def scan_token(mint):
    """Token Safety Scanner pipeline, reused as is: (facts, score) or (facts, None) when nothing could be read."""
    data = TS.gather("sol", mint)
    f = TS.facts_from(data)
    if f.get("not_a_token") or f.get("unknown_token") or not f.get("sources"):
        return f, None
    sc = TS.score(f)
    core = [s for s in f["sources"] if s != "DexScreener"]
    if core and not f.get("errors"):
        TS.cache_put("sol:%s:" % mint, (f, sc))   # an admin's /safescan of the same CA answers from cache
    return f, sc


def _tri(v):
    """Fresh review MEDIUM: keep the three states: True (on), False (revoked), None (unknown / not read)."""
    return None if v is None else bool(v)


def _auth_word(v):
    if v is None:
        return "not checked"
    return "ON" if v else "revoked"


# ---------------- risk rules ----------------
def risk_flags(f, sc, now):
    out = []
    if f.get("flagged_dead"):
        out.append("RugCheck marks it drained / dead")
    if f.get("mint_auth"):
        out.append("mint authority ON")
    if f.get("freeze_auth"):
        out.append("freeze authority ON")
    lp = f.get("lp_locked")
    if lp is not None and lp < 50 and not f.get("on_curve"):
        out.append("LP not locked (%d%% locked/burned)" % round(lp))
    t10 = f.get("top10")
    if t10 is not None and t10 >= 50:
        out.append("top 10 hold %d%%" % round(t10))
    cr = f.get("creator_pct")
    if cr is not None and cr >= 10:
        out.append("creator holds %d%%" % round(cr))
    created = f.get("created")
    if created and now - created < 3600:
        out.append("very new (%s)" % TS.age_text(max(0, now - created)))
    if sc and sc.get("total") is not None and sc["total"] < 40:
        out.append("safescan %d/100" % sc["total"])
    return out


def high_risk(f, sc):
    lp = f.get("lp_locked")
    unlocked = lp is not None and lp < 50 and not f.get("on_curve")
    t10 = f.get("top10")
    return bool(f.get("flagged_dead") or f.get("mint_auth") or f.get("freeze_auth")
                or (sc and sc.get("total", 100) < 40) or (unlocked and t10 is not None and t10 >= 50))


KIND_RANK = {"ccat": 0, "brand": 1, "name": 1, "trending": 2, "ccat_ticker": 2, "rugcheck": 3}


def priority(rec):
    kinds = [k for k, _ in rec.get("copycat") or []]
    best = min([KIND_RANK.get(k, 4) for k in kinds] or [9])
    return (best, rec.get("score") if rec.get("score") is not None else 50, -(rec.get("flagged_at") or 0))


# ---------------- sweep ----------------
def collect(max_age_s=86400.0, now=None):
    """(candidates {mint: info}, trending rows, source status). Never raises."""
    cands, status, trending = {}, {}, []

    def add(mint, src, **info):
        if not mint or not SOL_RE.match(mint):
            return
        c = cands.setdefault(mint, {"mint": mint, "sources": [], "symbol": "", "name": "", "created": None, "liq": None})
        if src not in c["sources"]:
            c["sources"].append(src)
        for k, v in info.items():
            if v and not c.get(k):
                c[k] = v

    for name, url in DS_FEEDS:
        rows = _src(name, fetch_ds_feed)(url)
        status[name] = -1 if rows is None else len(rows)
        for x in rows or []:
            add(x.get("tokenAddress"), name)
            if name == "ds_top_boosts":
                trending.append({"mint": x.get("tokenAddress"), "symbol": "", "name": "", "liq": None, "src": name})
    rows = _src("gt_new", fetch_gt)(GT_NEW)
    status["gt_new_pools"] = -1 if rows is None else len(rows)
    for x in rows or []:
        add(x["mint"], "gt_new_pools", symbol=x.get("symbol"), name=x.get("name"), created=x.get("created"), liq=x.get("liq"))
    rows = _src("gt_trend", fetch_gt)(GT_TREND)
    status["gt_trending"] = -1 if rows is None else len(rows)
    for x in rows or []:
        trending.append(dict(x, src="gt_trending"))
    for q in CCAT_SEARCHES:
        rows = _src("ds_search", fetch_ds_search)(q)
        status["ds_search:" + q] = -1 if rows is None else len(rows)
        for x in rows or []:
            fresh = x.get("created") and (now or CLOCK()) - x["created"] <= max_age_s
            if ccat_hit(x.get("symbol"), x.get("name"), x.get("mint"), ccat_ca()) and (ccat_strong(x.get("symbol"), x.get("name")) or fresh):
                add(x["mint"], "ds_search_ccat", symbol=x.get("symbol"), name=x.get("name"), created=x.get("created"), liq=x.get("liq"))
    return cands, trending, status


def _trim_seen(seen, now, ttl_h, keep):
    seen = {m: t for m, t in seen.items() if isinstance(t, (int, float)) and now - t < ttl_h * 3600}
    if len(seen) > keep:
        seen = dict(sorted(seen.items(), key=lambda kv: kv[1], reverse=True)[:keep])
    return seen


def _shutdown_error(e):
    """v2 L2: concurrent.futures raises RuntimeError("cannot schedule new futures after interpreter shutdown") during
    threading._shutdown(), which runs BEFORE normal atexit hooks and before sys.is_finalizing() turns True."""
    return isinstance(e, RuntimeError) and "interpreter shutdown" in str(e).lower()


def _stopping(B=None):
    """L1: True when this process is shutting down (exit hook, interpreter finalizing, or the bot's RUNNING flag off)."""
    if _stop.is_set() or sys.is_finalizing():
        return True
    for b in (B, _bot[0]):
        if b is not None and getattr(b, "RUNNING", True) is False:
            return True
    return False


def _detail(B, e):
    s = "%s: %s" % (type(e).__name__, e)
    try:
        if B is not None and hasattr(B, "redact"):
            s = B.redact(s)
    except Exception:  # noqa: BLE001
        s = "%s: %s" % (type(e).__name__, e)
    return s[:120]


def run_cycle(B=None, now=None):
    """One sweep. Returns a stats dict. Never raises; never posts.
    L2: besides the in-process _run_lock, a non-blocking fcntl.flock on data/copycat_rug_radar/.sweep.lock keeps a
    hand-run "sweep" or an overlapping old/new process from writing state.json / flagged.json at the same time."""
    if not _run_lock.acquire(blocking=False):
        return {"busy": True}
    fh = None
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        fh = open(os.path.join(DATA_DIR, SWEEP_LOCK_NAME), "a+")
        try:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return {"busy": True, "locked_elsewhere": True}
        if _stopping(B):
            _log(B, "copycat_rug_radar_stopped", where="before sweep")
            return {"stopped": True}
        _clean_stale_tmp()
        return _cycle(B, now)
    except Exception as e:  # noqa: BLE001
        if _stopping(B) or _shutdown_error(e):   # L1/v2 L2: shutdown is not an error
            _log(B, "copycat_rug_radar_stopped", detail=_detail(B, e))
            return {"stopped": True}
        _log(B, "copycat_rug_radar_error", error=type(e).__name__, detail=_detail(B, e))   # L1: message too
        return {"error": type(e).__name__}
    finally:
        if fh is not None:
            try:
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
            except OSError:
                pass
            fh.close()
        _run_lock.release()


def _cycle(B, now):
    c = cfg()
    now = CLOCK() if now is None else now
    ca = ccat_ca()
    bmap = brand_map()
    extras = [norm(x) for x in (c.get("extra_names") or []) if norm(x)]
    st = load_state()
    st["seen"] = _trim_seen(st["seen"], now, c["seen_ttl_hours"], c["keep_seen"])
    posted = posted_mints()
    cands, trending_rows, status = collect(c["max_new_age_hours"] * 3600.0, now)
    # pending: tokens found earlier but not scanned yet (scan budget), kept a few hours
    pend = {m: p for m, p in st["pending"].items() if isinstance(p, dict) and now - (p.get("at") or 0) < c["pending_ttl_hours"] * 3600}
    for m, p in pend.items():
        if m not in cands:
            cands[m] = dict(p.get("info") or {}, mint=m)
    new = [m for m in cands if m not in st["seen"] and m not in posted and m != ca]
    skipped_posted = sum(1 for m in cands if m in posted)
    missing = [m for m in new if not cands[m].get("symbol")]
    trend_need = [t["mint"] for t in trending_rows if not t.get("symbol") and t.get("mint")]
    if missing or trend_need:
        names = _src("names", fetch_names)(list(dict.fromkeys(missing + trend_need)))
        for m in missing:
            n = names.get(m) or {}
            cands[m]["symbol"] = cands[m].get("symbol") or n.get("symbol") or ""
            cands[m]["name"] = cands[m].get("name") or n.get("name") or ""
            if cands[m].get("liq") is None:
                cands[m]["liq"] = n.get("liquidity_usd")
        for t in trending_rows:
            n = names.get(t.get("mint")) or {}
            t["symbol"] = t.get("symbol") or n.get("symbol") or ""
            t["name"] = t.get("name") or n.get("name") or ""
            t["liq"] = t.get("liq") or n.get("liquidity_usd")
    tindex = trending_index([t for t in trending_rows if t.get("mint")])
    trend_mints = {t.get("mint") for t in trending_rows}
    max_age = c["max_new_age_hours"] * 3600
    order = []
    for m in new:
        cc = copycat_reasons(cands[m], tindex, ca, bmap, extras)
        cands[m]["_cc"] = cc
        created = cands[m].get("created")
        too_old = created is not None and now - created > max_age
        if too_old and not any(k in ("ccat", "brand", "name") for k, _ in cc) and m not in trend_mints:
            st["seen"][m] = now   # old, not copying anything: not this tool's job
            continue
        order.append(m)
    order.sort(key=lambda m: (0 if cands[m]["_cc"] else 1, -(cands[m].get("created") or 0)))
    budget = c["max_scans_per_cycle"]
    flagged = load_flagged()
    by_mint = {r["mint"]: r for r in flagged}
    cw = copycat_watch_mints()
    scanned, new_flags, errors = 0, [], 0
    stopped = False
    for m in order:
        if scanned >= budget:
            break
        if _stopping(B):   # L1: shut down quietly, keep what was scanned so far
            stopped = True
            break
        scanned += 1
        try:
            f, sc = _src("scan", scan_token)(m)
        except Exception as e:
            if _stopping(B) or _shutdown_error(e):   # v2 L2
                stopped = True
                scanned -= 1
                break
            raise
        if scanned % PROGRESS_EVERY == 0:
            _save_progress(st, by_mint, posted, c, new_flags)
        if sc is None:
            if f.get("not_a_token") or f.get("unknown_token"):
                st["seen"][m] = now
            else:
                errors += 1
                st["attempts"][m] = int(st["attempts"].get(m, 0)) + 1
                if st["attempts"][m] >= 3:
                    st["seen"][m] = now
            continue
        st["seen"][m] = now
        st["attempts"].pop(m, None)
        info = cands[m]
        info["symbol"] = f.get("symbol") or info.get("symbol") or ""
        info["name"] = f.get("name") or info.get("name") or ""
        cc = copycat_reasons(info, tindex, ca, bmap, extras, facts=f)
        risks = risk_flags(f, sc, now)
        established = (f.get("liquidity") or 0) >= 500_000 and f.get("created") and now - f["created"] > 30 * 86400
        if established:
            cc = [x for x in cc if x[0] in ("ccat", "rugcheck")]
        if not cc and not high_risk(f, sc):
            continue
        rec = {"mint": m, "symbol": info["symbol"], "name": info["name"], "score": sc["total"],
               "verdict": sc["verdict"][1], "verdict_icon": sc["verdict"][0], "copycat": cc, "risks": risks,
               "liq": f.get("liquidity"), "mc": f.get("mc"), "vol24": f.get("vol24"), "created": f.get("created"),
               "mint_auth": _tri(f.get("mint_auth")), "freeze_auth": _tri(f.get("freeze_auth")),
               "lp_locked": f.get("lp_locked"), "on_curve": bool(f.get("on_curve")), "top10": f.get("top10"),
               "creator_pct": f.get("creator_pct"), "holders": f.get("holders"), "insiders": f.get("insiders"),
               "dex_id": f.get("dex_id"), "launchpad": f.get("launchpad"), "sources": info.get("sources") or [],
               "scan_sources": f.get("sources") or [], "red": (sc.get("red") or [])[:5],
                "in_copycat_watch": m in cw, "flagged_at": now}
        bh = brand_hit(info["symbol"], info["name"], m, bmap, extras) if any(k in ("brand", "name") for k, _ in cc) else None
        if bh:   # M2: remember the brand and its official contract (mint, None = none official, "" = unknown)
            rec["brand_key"], rec["brand_label"], rec["brand_official"] = bh[0], bh[1], bh[2]
        by_mint[m] = rec
        new_flags.append(m)
    if stopped:
        _save_progress(st, by_mint, posted, c, new_flags)   # v2 L4: queue its new flags for the digest
        _log(B, "copycat_rug_radar_stopped", where="during sweep", scanned=scanned)
        return {"stopped": True, "scanned": scanned}
    # unscanned budget overflow -> pending for the next sweep
    left = [m for m in order if m not in st["seen"]]
    pend = {m: p for m, p in pend.items() if m in left}
    for m in left:
        if m not in pend:
            pend[m] = {"at": now, "info": {k: v for k, v in cands[m].items() if not k.startswith("_")}}
    if len(pend) > c["keep_pending"]:
        pend = dict(sorted(pend.items(), key=lambda kv: kv[1].get("at") or 0, reverse=True)[:c["keep_pending"]])
    st["pending"] = pend
    st["attempts"] = {m: n for m, n in st["attempts"].items() if m in pend}
    rows = sorted(by_mint.values(), key=lambda r: r.get("flagged_at") or 0, reverse=True)
    rows = [r for r in rows if r["mint"] not in posted]
    save_flagged(rows, c["keep_flagged"])
    stats = {"at": now, "candidates": len(cands), "new": len(new), "scanned": scanned, "flagged_new": len(new_flags),
             "pending": len(pend), "errors": errors, "skipped_posted": skipped_posted, "sources": status}
    st["last_run"] = now
    st["last_stats"] = stats
    q = [m for m in (st["digest_queue"] + new_flags) if m in by_mint]
    st["digest_queue"] = list(dict.fromkeys(q))[-50:]
    # M1: merge into the CURRENT state under _io_lock, so a DM-digest tap made during the sweep is kept.
    # Only sweep-owned keys are copied over; digest prefs come from disk, plus turn-offs maybe_digest makes now.
    # v2 L3: snapshot under the lock, send the DMs OUTSIDE the lock, then lock again to merge the results.
    # v4 M3/L3: a delivery round can span several sweeps (batches, 429 pauses). digest_round keeps the mints of the
    # round and who already got it, so nobody is sent the same round twice and new flags wait for the next round.
    with _io_lock:
        fresh = load_state()
        for k in ("seen", "pending", "attempts", "last_run", "last_stats"):
            fresh[k] = st[k]
        prefs = dict(fresh["digest"])
        queue = list(dict.fromkeys(list(fresh["digest_queue"]) + list(st["digest_queue"])))
        queue = [m for m in queue if m in by_mint][-50:]
        fresh["digest_queue"] = queue if any(prefs.values()) else []   # L7c: no stale batch
        if not fresh["digest_queue"]:
            fresh.pop("digest_round", None)
        save_state(fresh)
        snap_prefs = dict(prefs)
        snap_queue = list(fresh["digest_queue"])
        snap_last = fresh.get("last_digest")
        snap_round = fresh.get("digest_round") if isinstance(fresh.get("digest_round"), dict) else None
        snap_retry = fresh.get("digest_retry_at")
    view = {"digest": snap_prefs, "digest_queue": snap_queue, "last_digest": snap_last,
            "digest_round": snap_round, "digest_retry_at": snap_retry}
    sent = maybe_digest(B, view, by_mint, now, c)   # B.send happens here, no lock held
    with _io_lock:
        fresh = load_state()
        removed = set(view.get("_removed") or [])
        for u in removed:   # L7b: no longer allowed, or 403 blocked the bot
            fresh["digest"].pop(u, None)
        rnd = view.get("digest_round")
        if isinstance(rnd, dict) and rnd.get("mints"):
            rm = set(rnd["mints"])
            fresh["digest_queue"] = [m for m in fresh["digest_queue"] if m not in rm] + list(rnd["mints"])
            fresh["digest_queue"] = fresh["digest_queue"][-50:]
            fresh["digest_round"] = rnd
        elif view.get("_round_done"):
            done = set(view.get("_round_mints") or snap_queue)
            fresh["digest_queue"] = [m for m in fresh["digest_queue"] if m not in done]
            fresh.pop("digest_round", None)
        if view.get("last_digest") is not None and view.get("last_digest") != snap_last:
            fresh["last_digest"] = view["last_digest"]
        if view.get("digest_retry_at"):
            fresh["digest_retry_at"] = view["digest_retry_at"]
        else:
            fresh.pop("digest_retry_at", None)
        if not any(fresh["digest"].values()):
            fresh["digest_queue"] = []
            fresh.pop("digest_round", None)
        save_state(fresh)
    stats["digest_sent"] = sent
    _log(B, "copycat_rug_radar_sweep", **{k: v for k, v in stats.items() if k != "sources"})
    return stats


def _save_progress(st, by_mint, posted, c, new_flags=()):
    """L1: checkpoint seen/attempts and flagged rows mid-sweep, without touching digest prefs or last_run.
    v2 L4: new flags are added to digest_queue (cap 50) when someone is subscribed, so a sweep cut off by a
    shutdown still gets its flags into opted-in admins' DM digest."""
    rows = sorted(by_mint.values(), key=lambda r: r.get("flagged_at") or 0, reverse=True)
    rows = [r for r in rows if r["mint"] not in posted]
    save_flagged(rows, c["keep_flagged"])
    with _io_lock:
        fresh = load_state()
        fresh["seen"] = dict(st["seen"])
        fresh["attempts"] = dict(st["attempts"])
        if new_flags and any(fresh["digest"].values()):
            live = {r["mint"] for r in rows}
            q = [m for m in list(fresh["digest_queue"]) + list(new_flags) if m in live and m not in posted]
            fresh["digest_queue"] = list(dict.fromkeys(q))[-50:]
        save_state(fresh)


def _log(B, action, **kw):
    try:
        if B is not None:
            B.log(action, **kw)
    except Exception:  # noqa: BLE001
        sys.stderr.write("copycat_rug_radar: %s\n" % action)


# ---------------- digest ----------------
def _uid_privileged(B, uid):
    """v4 M1/L1: real admin rights (B.is_privileged), whatever the mode."""
    try:
        return bool(B.is_privileged({"from": {"id": int(uid)}}))
    except Exception:  # noqa: BLE001
        return False


def _privileged(B, frm):
    try:
        return bool(B.is_privileged({"from": frm or {}}))
    except Exception:  # noqa: BLE001
        return False


def _uid_admin(B, uid):
    """L7b: the digest uses the same access test as commands and buttons (_admin). Public mode: any subscriber."""
    if mode() == "public":
        return True
    try:
        return bool(B.is_privileged({"from": {"id": int(uid)}}))
    except Exception:  # noqa: BLE001
        return False


def digest_on(st, uid):
    return bool(st["digest"].get(str(uid)))


def _send_result(res):
    """v4 L3: (status, retry_after). status: ok | blocked | limited | failed."""
    if res is None:
        return "ok", 0   # older send() returned nothing
    if not isinstance(res, dict):
        return "ok", 0
    if res.get("ok"):
        return "ok", 0
    code = res.get("error_code")
    desc = str(res.get("description") or "").lower()
    if code == 429 or "too many requests" in desc:
        try:
            ra = float((res.get("parameters") or {}).get("retry_after") or 0)
        except (TypeError, ValueError):
            ra = 0.0
        return "limited", ra
    if code == 403 or "blocked" in desc or "deactivated" in desc or "chat not found" in desc:
        return "blocked", 0
    return "failed", 0


def maybe_digest(B, st, by_mint, now, c):
    """DM opted-in users a short list of new flags. Off by default; at most one round per digest_min_gap_seconds.
    v4 M3: subscribers are capped, sends are paced (digest_send_gap_seconds) and batched (digest_batch_per_sweep per
    sweep; the rest continue on later sweeps), and sending stops if the tool is switched off or the bot is stopping.
    v4 L3: the Telegram result is checked: 429 pauses delivery for retry_after, 403 unsubscribes that user, other
    failures are retried next sweep (max 3 tries). Each user's current preference is rechecked right before their DM."""
    subs = [u for u, on in st["digest"].items() if on]
    if B is None or getattr(B, "DRY_RUN", False) or not subs or not st["digest_queue"]:
        return 0
    rnd = st.get("digest_round") if isinstance(st.get("digest_round"), dict) else None
    if rnd is None:
        if now - float(st.get("last_digest") or 0) < c["digest_min_gap_seconds"]:
            return 0
        if now < float(st.get("digest_retry_at") or 0):
            return 0
    elif now < float(st.get("digest_retry_at") or 0):
        return 0
    if rnd is None:
        rnd = {"mints": list(st["digest_queue"]), "done": [], "tries": {}, "started": now}
        st["last_digest"] = now
    items = [by_mint[m] for m in rnd["mints"] if m in by_mint]
    items.sort(key=priority)
    if not items:
        st["digest_round"] = None
        st["_round_done"], st["_round_mints"] = True, list(rnd["mints"])
        return 0
    text = ICON + " Radar digest: %d new flag%s\n\n" % (len(items), "" if len(items) == 1 else "s")
    text += "\n\n".join(item_text(i + 1, r, now) for i, r in enumerate(items[:6]))
    if len(items) > 6:
        text += "\n\n+%d more in /radar" % (len(items) - 6)
    text += "\n\n" + DISCLAIMER + "\n\nTurn this off with the bell button in /radar. " + foot()
    text = fit(text)   # L7a
    cap = c["max_digest_subscribers"]
    done = set(rnd.get("done") or [])
    tries = dict(rnd.get("tries") or {})
    removed = list(st.get("_removed") or [])
    batch = c["digest_batch_per_sweep"]
    sent = attempted = 0
    gap = c["digest_send_gap_seconds"]
    paused = False
    for u in subs[:cap]:
        if u in done:
            continue
        if attempted >= batch or paused:
            break
        if mode() == "off" or _stopping(B):   # M3: stop this loop if the tool is switched off / bot stopping
            break
        try:
            uid = int(u)
        except ValueError:
            done.add(u)
            continue
        if not _uid_admin(B, uid):   # L7b: same check as _admin (is_privileged); no longer allowed: stop their digest
            removed.append(u)
            done.add(u)
            continue
        try:   # L3: recheck the current preference right before this user's DM
            if not load_state()["digest"].get(u):
                done.add(u)
                continue
        except StateCorrupt:
            break
        if attempted and gap > 0:
            SLEEP(gap)
        attempted += 1
        try:
            res = B.send(text, "radar_digest", chat_id=uid,
                         reply_markup=list_markup(items[:6], st, uid, admin=_uid_privileged(B, uid)))
        except Exception as e:  # noqa: BLE001
            _log(B, "copycat_rug_radar_digest_failed", error=type(e).__name__)
            res = {"ok": False}
        status, ra = _send_result(res)
        if status == "ok":
            sent += 1
            done.add(u)
        elif status == "blocked":
            removed.append(u)
            done.add(u)
            _log(B, "copycat_rug_radar_digest_blocked")
        elif status == "limited":
            st["digest_retry_at"] = now + max(ra, 30.0)
            paused = True
            _log(B, "copycat_rug_radar_digest_limited", retry_after=int(max(ra, 30.0)))
        else:
            tries[u] = int(tries.get(u, 0)) + 1
            if tries[u] >= 3:
                done.add(u)
    for u in removed:
        st["digest"].pop(u, None)
    st["_removed"] = removed
    remaining = [u for u in subs[:cap] if u not in done and u not in removed]
    if remaining and not (mode() == "off"):
        rnd["done"], rnd["tries"] = sorted(done), tries
        st["digest_round"] = rnd
    else:
        st["digest_round"] = None
        st["_round_done"], st["_round_mints"] = True, list(rnd["mints"])
        st["digest_retry_at"] = None
    st["digest_queue"] = [] if st["digest_round"] is None else list(rnd["mints"])
    return sent


# ---------------- screens ----------------
def fit(text, limit=3900):
    """Trim to Telegram's limit at a line break, keeping the closing line."""
    text = str(text or "")
    if len(text) <= limit:
        return text
    tail = "\n\u2026 (trimmed) " + foot()
    cut = text[:limit - len(tail)]
    if "\n" in cut:
        cut = cut.rsplit("\n", 1)[0]
    return cut + tail


def _money(x):
    if x is None:
        return "?"
    return "<$1" if 0 <= x < 1 else TS.usd(x)


def item_text(i, r, now):
    label, _sym = safe_name(r.get("symbol"), r.get("name"))
    age = TS.age_text(max(0, now - r["created"])) if r.get("created") else "age ?"
    lines = ["%d. %s %s/100 \u00B7 %s \u00B7 %s old" % (i, r.get("verdict_icon") or "", r.get("score", "?"), label, age),
             "   CA: %s" % r["mint"]]
    for _k, t in (r.get("copycat") or [])[:2]:
        lines.append("   \U0001F46F " + t)
    if r.get("risks"):
        lines.append("   \U0001F6A9 " + " \u00B7 ".join(r["risks"][:4]))
    lines.append("   Liq %s \u00B7 MC %s \u00B7 flagged %s" % (_money(r.get("liq")), _money(r.get("mc")), ptime(r.get("flagged_at"))))
    return "\n".join(lines)


def list_markup(items, st, uid, admin=True):
    """v4 M1/L1: Draft and Sweep now are admin-only and hidden from members."""
    rows, pair = [], []
    for i, r in enumerate(items[:6] if admin else []):
        _l, sym = safe_name(r.get("symbol"), r.get("name"))
        pair.append({"text": "\U0001F6A9 Draft #%d %s" % (i + 1, ("$" + sym) if not sym.startswith("(") else ""),
                     "callback_data": CALLBACK_PREFIX + "d:" + r["mint"]})
        if len(pair) == 2:
            rows.append(pair)
            pair = []
    if pair:
        rows.append(pair)
    if admin:
        rows.append([{"text": "\U0001F504 Refresh", "callback_data": CALLBACK_PREFIX + "home"},
                     {"text": "\u25B6\uFE0F Sweep now", "callback_data": CALLBACK_PREFIX + "run"}])
    else:
        rows.append([{"text": "\U0001F504 Refresh", "callback_data": CALLBACK_PREFIX + "home"}])
    on = digest_on(st, uid)
    rows.append([{"text": ("\U0001F514 DM digest: ON (tap to turn off)" if on else "\U0001F515 DM digest: OFF (tap to turn on)"),
                  "callback_data": CALLBACK_PREFIX + "dig"}])
    return {"inline_keyboard": rows}


def screen(uid, now=None, admin=True):
    now = CLOCK() if now is None else now
    c = cfg()
    st = load_state()
    posted = posted_mints()
    rows = [r for r in load_flagged() if r["mint"] not in posted and now - (r.get("flagged_at") or 0) < 48 * 3600]
    rows.sort(key=priority)
    items = rows[:c["list_size"]]
    ls = st.get("last_stats") or {}
    head = [ICON + " " + NAME + ("" if mode() == "public" else " (admins only)")]
    if st.get("last_run"):
        head.append("Last sweep %s MST: %s tokens seen, %s new, %s scanned, %s new flags%s." % (
            ptime(st["last_run"], True), ls.get("candidates", 0), ls.get("new", 0), ls.get("scanned", 0),
            ls.get("flagged_new", 0), (", %s waiting" % ls["pending"]) if ls.get("pending") else ""))
    else:
        head.append("No sweep has finished yet. The first one runs a minute or two after the bot starts.")
    head.append("Auto-sweep every %d min. DM digest: %s." % (c["interval_seconds"] // 60, "ON" if digest_on(st, uid) else "OFF"))
    if not items:
        body = "Nothing flagged in the last 48 hours."
    else:
        body = "Flagged in the last 48h (copycats first, then lowest score):\n\n" + "\n\n".join(
            item_text(i + 1, r, now) for i, r in enumerate(items))
        if len(rows) > len(items):
            body += "\n\n+%d more flagged (older or lower priority)." % (len(rows) - len(items))
    text = "\n".join(head) + "\n\n" + body + "\n\n" + DISCLAIMER
    if admin:
        text += "\n\nTap \U0001F6A9 Draft to save a private Red Flags draft."
    text += " " + foot()
    return fit(text), list_markup(items, st, uid, admin=admin)


# ---------------- Red Flags draft ----------------
def _brand_official(r):
    """M2: (official mint or None, brand label) for a flagged record. Uses the stored brand_official; for records saved
    before this fix, reads "Official Solana contract: <short CA>" from the stored copycat reason."""
    label = r.get("brand_label")
    official = r.get("brand_official") or None
    for k, t in r.get("copycat") or []:
        if k != "brand":
            continue
        mm = re.match(r"(?:May be using|Uses) the (.+?) name\. (.*)$", str(t))
        if mm and not label:
            label = mm.group(1)
        if not official and mm and mm.group(2).startswith("Official Solana contract: "):
            official = mm.group(2)[len("Official Solana contract: "):].strip() or None
    return official, (label or "brand")


def draft_text(r, now=None):
    """Red Flags post style (see research_work/redflags_posted.json + content_log). Label-safe, short CA, NFA footer."""
    now = CLOCK() if now is None else now
    label, sym = safe_name(r.get("symbol"), r.get("name"))
    nm = (r.get("name") or "").strip()
    rf = _redflags()
    name_ok = nm and not TS.BANNED.search(nm) and not (rf and rf.URLISH.search(nm))
    title = ("$%s \"%s\"" % (sym, nm[:28])) if name_ok and nm.lower() != sym.lower() else ("$" + sym if not sym.startswith("(") else label)
    kinds = [k for k, _ in r.get("copycat") or []]
    if "ccat" in kinds:
        head = "may be using the $CCAT name; it is NOT Costco Cat"
    elif "brand" in kinds:
        official, blabel = _brand_official(r)
        if official:   # M2: the brand HAS an official token: never say it has none
            head = "may be using the %s name; the real token is %s" % (blabel, short_ca(official))
        else:
            head = "borrows a famous name with no verified official Solana token behind it"
    elif "name" in kinds:
        head = "borrows a famous name; nothing on-chain ties it to the real person or brand"
    elif "ccat_ticker" in kinds:
        head = "may be using the $CCAT ticker but is NOT Costco Cat"
    elif "trending" in kinds:
        head = "shares a ticker or name with a trending coin"
    else:
        head = "on-chain warning signs on our safety scan"
    lines = ["\U0001F6A9 Red Flag: %s (%s) \u2014 %s" % (title, short_ca(r["mint"]), head), "",
             "\U0001F4CA On-chain receipts (verified %s MST / UTC-7):" % ptime(r.get("flagged_at") or now, True)]
    if r.get("created"):
        lines.append("\u2022 Launched: %s MST (~%s old at check)%s" % (
            ptime(r["created"], True), TS.age_text(max(0, (r.get("flagged_at") or now) - r["created"])),
            (" \u00B7 " + str(r.get("dex_id"))) if r.get("dex_id") else ""))
    lines.append("\u2022 Controls: mint authority %s \u00B7 freeze authority %s" % (
        _auth_word(r.get("mint_auth")), _auth_word(r.get("freeze_auth"))))
    if r.get("on_curve"):
        lines.append("\u2022 LP: still on the launchpad bonding curve")
    elif r.get("lp_locked") is not None:
        lines.append("\u2022 LP: %d%% locked or burned" % round(r["lp_locked"]))
    hp = []
    thin = r.get("holders") is not None and r["holders"] < 2   # bonding-curve / unindexed: holder numbers mean nothing yet
    if r.get("top10") is not None and not thin:
        hp.append("top 10 hold %d%%" % round(r["top10"]))
    if r.get("creator_pct") is not None and not thin:
        hp.append("creator %s%%" % (("%.1f" % r["creator_pct"]).rstrip("0").rstrip(".")))
    if r.get("holders"):
        hp.append("%s holders" % r["holders"])
    if hp:
        lines.append("\u2022 Holders: " + " \u00B7 ".join(hp))
    mk = ["%s ~%s" % (k, _money(r.get(f))) for k, f in (("MC", "mc"), ("Liq", "liq"), ("24h vol", "vol24")) if r.get(f) is not None]
    if mk:
        lines.append("\u2022 Market: " + " \u00B7 ".join(mk) + " (DexScreener)")
    lines.append("\u2022 Safety scan: %s/100 (%s)" % (r.get("score", "?"), r.get("verdict") or "?"))
    cc = r.get("copycat") or []
    if cc:
        lines += ["", "\U0001F46F Copycat check:"] + ["\u2022 " + t for _k, t in cc]
    lines += ["", DISCLAIMER]
    lines += ["", "NFA \u2014 on-chain receipts only, not financial advice. Always verify CA, LP & creator history "
              "before touching any launch."]
    text = "\n".join(lines)
    # v4 L2: clean token-derived text, but keep our own fixed disclaimer readable ("rug" is a BANNED word)
    return "\n".join(l if l == DISCLAIMER else TS.BANNED.sub("[hidden]", l) for l in text.split("\n"))


def _load_drafts():
    out = []
    try:
        with open(DRAFTS_PATH, encoding="utf-8") as f:
            for line in f:
                try:
                    out.append(json.loads(line))
                except ValueError:
                    continue
    except FileNotFoundError:
        return out
    _tighten(DRAFTS_PATH)
    return out


def save_draft(r, uid, now=None):
    """(draft record, created_new). One draft per mint; the file is capped at keep_drafts lines."""
    now = CLOCK() if now is None else now
    with _io_lock:
        drafts = _load_drafts()
        for d in drafts:
            if d.get("mint") == r["mint"]:
                return d, False
        rec = {"queued_at": datetime.fromtimestamp(now, PT).isoformat(timespec="seconds"), "reason": "copycat_rug_radar",
               "mint": r["mint"], "symbol": r.get("symbol"), "section": "red_flags", "private_draft": True,
               "do_not_publish": True, "draft_only": True, "paper_only": True, "requested_by_admin": int(uid or 0),
               "score": r.get("score"), "copycat": r.get("copycat"), "risks": r.get("risks"),
               "note": "PRIVATE DRAFT from /radar. Not written to redflags_queue.jsonl. Nothing is posted without Mike's OK.",
               "text": draft_text(r, now)}
        drafts.append(rec)
        drafts = drafts[-cfg()["keep_drafts"]:]
        ddir = os.path.dirname(DRAFTS_PATH)
        os.makedirs(ddir, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix="." + os.path.basename(DRAFTS_PATH) + ".", suffix=".tmp", dir=ddir)   # L3
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                for d in drafts:
                    f.write(json.dumps(d, ensure_ascii=False) + "\n")
            os.chmod(tmp, PRIVATE_MODE)   # v4 M4
            os.replace(tmp, DRAFTS_PATH)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise
    return rec, True


# ---------------- Telegram ----------------
def run(B, msg, rest, private):
    """/radar, /rugradar, /start radar or the admin menu button. v4 L4: errors get a short reply."""
    try:
        return _run(B, msg, rest, private)
    except Exception as e:  # noqa: BLE001
        _log(B, "copycat_rug_radar_error", error=type(e).__name__, detail=_detail(B, e))
        try:
            if _admin(B, msg.get("from") or {}):
                GB.send(B, msg, ICON + " The radar list can't be loaded right now. Please try again later.",
                        bool(private), "copycat_rug_radar_error_reply")
        except Exception:  # noqa: BLE001
            sys.stderr.write("copycat_rug_radar: could not send error reply\n")
        return True


def _run(B, msg, rest, private):
    frm = msg.get("from") or {}
    if not _admin(B, frm):
        return False
    if rest and TS.is_secret(rest):   # M2: secrets are refused/deleted before any rate-limit drop
        return TS.run_secret_refusal(B, msg, private)
    start_loop(B)
    chat_type = (msg.get("chat") or {}).get("type")
    if chat_type is not None and chat_type != "private":   # v3 note: trust the message's own chat type
        private = False
    c = cfg()
    uid = frm.get("id")
    if not private:
        if _group_cd.hit("radar_group", c["group_pointer_cooldown_seconds"]):   # M2: shared group limit
            return True
        GB.send(B, msg, ICON + " /radar works in a private chat with me " + ("" if mode() == "public" else "(admins only) ") + "so the list never lands in the group.",
                False, "command:/radar:group")
        return True
    if _user_cd.hit("u:%s" % uid, c["user_cooldown_seconds"]):   # M2: per-user limit
        return True
    text, markup = screen(uid, admin=_privileged(B, frm))
    GB.send(B, msg, text, True, "command:/radar", markup=markup)
    return True


def _answer(B, cb, text=None):
    try:
        p = {"callback_query_id": cb.get("id")}
        if text:
            p["text"] = text
        B.act("answerCallbackQuery", "radar_tap", **p)
    except Exception:  # noqa: BLE001
        sys.stderr.write("copycat_rug_radar: could not answer tap\n")


def _show(B, cb, text, markup, why):
    msg = cb.get("message") or {}
    chat_id = (msg.get("chat") or {}).get("id")
    mid = msg.get("message_id")
    if chat_id is not None and mid is not None:
        try:
            res = B.act("editMessageText", why, chat_id=chat_id, message_id=int(mid), text=text, reply_markup=markup,
                        link_preview_options={"is_disabled": True})
            if res and (res.get("ok") or "not modified" in str(res.get("description") or "").lower()):
                return res
        except Exception:  # noqa: BLE001
            sys.stderr.write("copycat_rug_radar: edit failed, sending new\n")
    return B.send(text, why, chat_id=chat_id if chat_id is not None else (cb.get("from") or {}).get("id"), reply_markup=markup)


def on_callback(B, cb):
    data = str(cb.get("data") or "")
    frm = cb.get("from") or {}
    uid = frm.get("id")
    m = _CB_RE.match(data)
    if not m or not uid:
        _answer(B, cb, "That button has expired. Type /radar.")
        return True
    if not _admin(B, frm):   # access check on every callback
        _answer(B, cb, "This tool is for admins only." if mode() != "off" else "This tool is switched off.")
        return True
    msg = cb.get("message") or {}
    if (msg.get("chat") or {}).get("type") != "private":
        _answer(B, cb, "Open /radar in a private chat with me.")
        return True
    act = m.group(1)
    is_adm = _privileged(B, frm)
    if (act == "run" or act.startswith("d:")) and not is_adm:   # v4 M1 + L1: admin rights checked on every callback
        _answer(B, cb, "Drafts are for admins only." if act.startswith("d:") else "Sweep now is for admins only.")
        return True
    if _user_cd.hit("u:%s" % uid, cfg()["user_cooldown_seconds"]):   # v4 M2
        _answer(B, cb, "Please wait a few seconds between taps.")
        return True
    try:
        if act == "home":
            _answer(B, cb)
            text, markup = screen(uid, admin=is_adm)
            _show(B, cb, text, markup, "radar:home")
        elif act == "dig":
            note = None
            with _io_lock:
                st = load_state()
                if digest_on(st, uid):
                    st["digest"].pop(str(uid), None)   # v4 M3: turning off removes the entry
                    on = False
                elif sum(1 for on_ in st["digest"].values() if on_) >= cfg()["max_digest_subscribers"] and not is_adm:
                    on = None
                    note = "The DM digest is full right now. Try again later."
                else:
                    st["digest"][str(uid)] = True
                    on = True
                if on is not None:
                    save_state(st)
            if on is None:
                _answer(B, cb, note)
                return True
            _answer(B, cb, "DM digest is now %s." % ("ON" if on else "OFF"))
            text, markup = screen(uid, admin=is_adm)
            _show(B, cb, text, markup, "radar:digest")
        elif act == "run":
            now = CLOCK()
            if _run_lock.locked():
                _answer(B, cb, "A sweep is already running. Tap Refresh in a minute.")
            elif now - _last_manual[0] < cfg()["manual_sweep_gap_seconds"]:
                _answer(B, cb, "A sweep just ran. Try again in a couple of minutes.")
            else:
                _last_manual[0] = now
                _answer(B, cb, "Sweep started. Tap Refresh in about a minute.")
                _spawn(run_cycle, (B,))
        else:
            mint = m.group(2)
            if mint in posted_mints():
                _answer(B, cb, "Already posted as a Red Flag. No new draft.")
                return True
            r = next((x for x in load_flagged() if x["mint"] == mint), None)
            if r is None:
                _answer(B, cb, "That token is no longer on the radar list.")
                return True
            rec, created = save_draft(r, uid)
            _answer(B, cb, "Draft saved (private)." if created else "A draft already exists for this token.")
            note = ("\U0001F4DD Private Red Flags draft %s. It is NOT posted anywhere; it waits in the drafts file for "
                    "Mike's OK.%s\n\n" % ("saved" if created else "already saved earlier",
                                         "\n(Also in the copycat ticker watch drafts.)" if r.get("in_copycat_watch") else ""))
            B.send(fit(note + rec["text"]), "radar:draft", chat_id=(msg.get("chat") or {}).get("id"))
            B.log("copycat_rug_radar_draft", mint=mint, created=created)
    except Exception as e:  # noqa: BLE001
        B.log("copycat_rug_radar_error", error=type(e).__name__)
        _answer(B, cb, "Something went wrong. Try /radar again.")
    return True


# ---------------- background loop ----------------
def _spawn(fn, args):
    if SYNC:
        return fn(*args)
    threading.Thread(target=fn, args=args, name="copycat_rug_radar_sweep", daemon=True).start()
    return None


def backoff_seconds(interval, fails):
    """H1: wait after N failed sweeps in a row: interval, 2x, 4x ... capped at BACKOFF_CAP_SECONDS."""
    if fails <= 0:
        return interval
    return min(BACKOFF_CAP_SECONDS, interval * (2 ** min(fails - 1, 10)))


def loop_tick(B, now=None):
    """One background-loop check. Returns what it did: off | wait | busy | stopped | error | swept.
    H1: the next sweep is timed from the last ATTEMPT (success or failure), never only from the last success, and
    failed sweeps in a row back off (interval, 2x, 4x, up to 1 h), so a stuck failure never retries every 30 s."""
    now = CLOCK() if now is None else now
    if mode() == "off" or _stopping(B):
        return "off"
    interval = cfg()["interval_seconds"]
    if now < _sched["next_ok"]:
        return "wait"
    try:
        last_run = float(load_state().get("last_run") or 0)
    except (TypeError, ValueError):
        last_run = 0.0
    anchor = max(last_run, _sched["last_attempt"])
    if now - anchor < backoff_seconds(interval, _sched["fails"]):
        return "wait"
    prev_attempt = _sched["last_attempt"]
    _sched["last_attempt"] = now
    res = run_cycle(B, now) or {}
    if res.get("busy"):   # another sweep (Sweep now / CLI) holds the lock: not an attempt, look again next tick
        _sched["last_attempt"] = prev_attempt
        return "busy"
    if res.get("stopped"):
        return "stopped"
    if res.get("error"):
        _sched["fails"] += 1
        wait = backoff_seconds(interval, _sched["fails"])
        _sched["next_ok"] = now + wait
        _log(B, "copycat_rug_radar_backoff", fails=_sched["fails"], next_try_seconds=int(wait), error=res.get("error"))
        return "error"
    _sched["fails"] = 0
    _sched["next_ok"] = 0.0
    return "swept"


def _loop(B):
    time.sleep(90)   # let the bot settle after a restart
    while not _stopping(B):
        try:
            loop_tick(B)
        except Exception as e:  # noqa: BLE001
            _sched["fails"] += 1
            _sched["last_attempt"] = CLOCK()
            _sched["next_ok"] = CLOCK() + backoff_seconds(cfg()["interval_seconds"], _sched["fails"])
            _log(B, "copycat_rug_radar_loop_error", error=type(e).__name__, detail=_detail(B, e))
        time.sleep(30)
    _log(B, "copycat_rug_radar_stopped", where="loop exit")


def start_loop(B):
    """Start the background sweep once per process. No-op in dry-run and for test bots."""
    if _started[0] or getattr(B, "DRY_RUN", False) or not hasattr(B, "admin_ids"):
        return False
    _started[0] = True
    _bot[0] = B
    threading.Thread(target=_loop, args=(B,), name="copycat_rug_radar", daemon=True).start()
    return True


def _main(argv):
    """python3 copycat_rug_radar_tg.py sweep  -> one real sweep without Telegram (prints stats + top flags)."""
    if argv[:1] != ["sweep"]:
        print(__doc__)
        return 0
    stats = run_cycle(None)
    print(json.dumps(stats, indent=1, default=str))
    now = CLOCK()
    rows = sorted([r for r in load_flagged() if now - (r.get("flagged_at") or 0) < 48 * 3600], key=priority)
    for i, r in enumerate(rows[:12]):
        print(item_text(i + 1, r, now))
    return 0


if __name__ == "__main__":
    sys.exit(_main(sys.argv[1:]))
