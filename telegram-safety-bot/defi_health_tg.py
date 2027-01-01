#!/usr/bin/env python3
"""/protocolhealth (alias /defihealth) DeFi Protocol Health for the Costco Cat group (Dec 29 2026).

Before depositing in a DeFi protocol, shows money held (TVL), 7- and 30-day changes, fees, and recorded hacks.
/protocolhealth <name, DefiLlama protocol link, or the protocol's public address>. The /tools button asks for the name.
Free public DefiLlama data only, no Helius, read-only, stores no member data.
Missing or failed data is shown as "couldn't check", never as safe.
Borrowed, staking, pool2 and double-counted TVL are shown separately from the main TVL.
Config: config.json -> "defi_health": {"mode": "off|admins|public", "user_cooldown_seconds": 10}.
"""
import json
import math
import os
import re
import sys
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

import guided_base as GB

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = "protocolhealth"
CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 10, "cache_seconds": 1800, "detail_cache_seconds": 1800}
MOD_EXEMPT = True
RUN_ON_OPEN = False
COMMANDS = ("protocolhealth", "defihealth")
MENU_BUTTON = {"text": "\U0001F3E6 DeFi Protocol Health", "callback_data": "protocolhealth:open"}
ICON = "\U0001F3E6"
NFA = "NFA \u00B7 DYOR \U0001F431\U0001F6E1\uFE0F"
API = "https://api.llama.fi"
PROTOCOLS_URL = API + "/protocols"
HACKS_URL = API + "/hacks"
FEES_URL = API + "/overview/fees?excludeTotalDataChart=true&excludeTotalDataChartBreakdown=true"
MAX_BYTES = 60_000_000
JOBS = GB.Jobs(max_running=2, max_waiting=6)
COOL = GB.Cooldown()
SYNC = False
FETCH_FN = None      # test hook: FETCH_FN(url) -> parsed JSON
POPULAR = ("Aave", "Lido", "Jupiter", "Kamino", "Raydium", "Uniswap")
_cache = {}
_lock = threading.Lock()

INPUT_RE = re.compile(r"^[A-Za-z0-9 ._:\-/&'()+#]{1,120}$")
LLAMA_LINK_RE = re.compile(
    r"^(?:https?://)?(?:www\.)?defillama\.com/protocol/([A-Za-z0-9._\-]{1,80})/?(?:[?#]\S*)?$", re.I)
EVM_ADDR_RE = re.compile(r"^(?:[a-z0-9\-]{2,20}:)?0x[0-9a-fA-F]{40}$")
SOL_ADDR_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")
EXPLORER_LINK_RE = re.compile(
    r"^https://(?:www\.)?(?:etherscan\.io|basescan\.org|arbiscan\.io|solscan\.io|explorer\.solana\.com|solana\.fm)"
    r"/(?:address|account|token)/(0x[0-9a-fA-F]{40}|[1-9A-HJ-NP-Za-km-z]{32,44})/?(?:[?#]\S*)?$", re.I)
SLUG_RE = re.compile(r"^[A-Za-z0-9._\-]{1,80}$")


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            c.update(json.load(f).get("defi_health") or {})
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("defi_health config read failed: %s\n" % type(e).__name__)
    return c


def mode():
    return str(cfg().get("mode", "off")).lower()


def is_on():
    return mode() == "public"


def handles(cmd):
    return cmd in COMMANDS and mode() in ("admins", "public")


def prompt_text():
    return (ICON + " DeFi Protocol Health\n\nSend a DeFi protocol name, like Aave, Jupiter or Kamino. "
            "A DefiLlama protocol link also works.\n\nPopular: " + ", ".join(POPULAR))


def redact_for_log(text):
    return None


DOTTED_NAMES_PATH = os.path.join(HERE, "defi_known_dotted_names.json")
_dotted = {"names": None}
DOMAIN_TOKEN_RE = re.compile(r"(?i)^(?:www\.)?(?:[a-z0-9-]+\.)+[a-z]{2,24}$")


def known_dotted_names():
    """DH-H1: exact known protocol names that contain a dot (ether.fi, pump.fun, ...), from DefiLlama names, slugs and
    brand sites. Loaded once from defi_known_dotted_names.json. If the file can't be read, no dotted name is exempt."""
    if _dotted["names"] is None:
        try:
            with open(DOTTED_NAMES_PATH, encoding="utf-8") as f:
                _dotted["names"] = {str(x).strip().lower() for x in json.load(f) if str(x).strip()}
        except Exception as e:  # noqa: BLE001
            sys.stderr.write("defi_health dotted names read failed: %s\n" % type(e).__name__)
            _dotted["names"] = set()
    return _dotted["names"]


KNOWN_NAMES_PATH = os.path.join(HERE, "defi_known_names.json")
# DF2-L2: dotted protocol brands that may be exempt in public mode. Any other dotted name goes through
# normal moderation, so domain-like names such as crypto.com or cex.io are not protected by the command.
DOTTED_BRAND_ALLOWLIST = frozenset({"ether.fi", "pump.fun", "li.fi"})
_known_names = {"names": None}
LLAMA_EXEMPT_RE = re.compile(
    r"^(?:https?://)?(?:www\.)?defillama(?:\.|%2e|．|。|｡)com/protocol/[A-Za-z0-9_\-]{1,80}/?$", re.I)
EXPLORER_EXEMPT_RE = re.compile(
    r"^https://(?:www\.)?(?:etherscan\.io|basescan\.org|arbiscan\.io|solscan\.io|explorer\.solana\.com|solana\.fm)"
    r"/(?:address|account|token)/(0x[0-9a-fA-F]{40}|[1-9A-HJ-NP-Za-km-z]{32,44})/?$", re.I)


def known_names():
    """DF-H1: exact known protocol names, slugs and parent labels (lowercase), from defi_known_names.json.
    If the file can't be read, no name is exempt."""
    if _known_names["names"] is None:
        try:
            with open(KNOWN_NAMES_PATH, encoding="utf-8") as f:
                _known_names["names"] = {re.sub(r"\s+", " ", str(x).strip().lower()) for x in json.load(f) if str(x).strip()}
        except Exception as e:  # noqa: BLE001
            sys.stderr.write("defi_health known names read failed: %s\n" % type(e).__name__)
            _known_names["names"] = set()
    return _known_names["names"]


def mod_input_ok(rest):
    """DF-H1: while defi_health is not public, nothing is exempt; every /protocolhealth or /defihealth message goes
    through normal moderation. When it is public, exempt only an exact known protocol name or slug, one public
    address, or an exact DefiLlama protocol / official explorer address link with no query or fragment."""
    if mode() != "public":
        return False
    r = str(rest or "").strip()
    if not r or "\n" in r:
        return False
    if "?" in r or "#" in r:
        return False
    if LLAMA_EXEMPT_RE.match(r) or EXPLORER_EXEMPT_RE.match(r) or EVM_ADDR_RE.match(r):
        return True
    if SOL_ADDR_RE.match(r) and not r.isalpha():
        return True
    if "://" in r or "/" in r:
        return False
    name = re.sub(r"\s+", " ", r.lower())
    if name not in known_names():
        return False
    # DF2-L2: a name with a dot is exempt only if it is a short allowlisted dotted brand.
    return "." not in name or name in DOTTED_BRAND_ALLOWLIST


# ---------- fetching ----------
def _fetch(url):
    if FETCH_FN is not None:
        return FETCH_FN(url)
    req = urllib.request.Request(url, headers={"User-Agent": "CostcoCat-defi-health/1.0", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=25) as r:  # noqa: S310 - fixed https host
        if r.geturl().split("/")[2] != "api.llama.fi":
            raise ValueError("redirected")
        raw = r.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("too big")
    return json.loads(raw)


FAIL_TTL = 60.0
_key_locks = {}
_fail = {}          # key -> time of last failure (DH-L2: cache failures briefly)


class FetchFailed(Exception):
    """A recent failure is cached; don't download again yet."""


def _cached(key, url, ttl, slim):
    now = time.time()
    with _lock:
        hit = _cache.get(key)
        if hit and now - hit[0] < ttl:
            return hit[1], hit[0]
        kl = _key_locks.setdefault(key, threading.Lock())
    with kl:   # DH-L2: concurrent cold calls for the same key share one download
        now = time.time()
        with _lock:
            hit = _cache.get(key)
            if hit and now - hit[0] < ttl:
                return hit[1], hit[0]
            failed_at = _fail.get(key)
            if failed_at and now - failed_at < FAIL_TTL:
                raise FetchFailed(key)
        try:
            data = slim(_fetch(url))
        except Exception:
            with _lock:
                _fail[key] = time.time()
                if len(_fail) > 200:
                    for k in sorted(_fail, key=_fail.get)[:100]:
                        _fail.pop(k, None)
            raise
        with _lock:
            _fail.pop(key, None)
            _cache[key] = (now, data)
            if len(_cache) > 60:
                for k in sorted(_cache, key=lambda k: _cache[k][0])[:20]:
                    _cache.pop(k, None)
                    _key_locks.pop(k, None)
        return data, now


def _num(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    try:
        if not math.isfinite(v):
            return None
    except OverflowError:
        return None
    return float(v)


def _slim_protocols(data):
    if not isinstance(data, list) or not data:
        raise ValueError("bad protocols list")
    out = []
    for p in data:
        if not isinstance(p, dict) or not p.get("slug"):
            continue
        addr = str(p.get("address") or "").lower()
        if ":" in addr:
            addr = addr.split(":", 1)[1]
        out.append({"name": str(p.get("name") or ""), "slug": str(p["slug"]), "id": str(p.get("id") or ""),
                    "parent": str(p.get("parentProtocol") or ""), "tvl": _num(p.get("tvl")),
                    "category": str(p.get("category") or ""), "address": addr,
                    "chains": [str(c) for c in (p.get("chains") or []) if c][:40]})
    if not out:
        raise ValueError("no protocols")
    return out


def protocols():
    return _cached("protocols", PROTOCOLS_URL, float(cfg().get("cache_seconds", 1800)), _slim_protocols)


def _slim_hacks(data):
    if not isinstance(data, list) or not data:
        raise ValueError("bad hacks list")   # DH-M5: an empty global feed is a failed fetch
    out = []
    for h in data:
        if not isinstance(h, dict):
            continue
        try:
            d = int(h.get("date"))
        except Exception:  # noqa: BLE001
            continue
        out.append({"date": d, "name": str(h.get("name") or ""), "id": str(h.get("defillamaId") or ""),
                    "parent": str(h.get("parentProtocolId") or ""), "amount": _num(h.get("amount")),
                    "returned": _num(h.get("returnedFunds")), "kind": str(h.get("classification") or "")})
    return out


def hacks():
    return _cached("hacks", HACKS_URL, float(cfg().get("cache_seconds", 1800)), _slim_hacks)[0]


def _slim_fees(data):
    ps = data.get("protocols") if isinstance(data, dict) else None
    if not isinstance(ps, list) or not ps:
        raise ValueError("bad fees list")   # DH-M5: an empty global feed is a failed fetch
    out = []
    for p in ps:
        if isinstance(p, dict):
            out.append({"name": str(p.get("name") or ""), "slug": str(p.get("slug") or ""),
                        "id": str(p.get("defillamaId") or ""), "parent": str(p.get("parentProtocol") or ""),
                        "total24h": _num(p.get("total24h")), "total7d": _num(p.get("total7d")),
                        "total30d": _num(p.get("total30d"))})
    return out


def fees():
    return _cached("fees", FEES_URL, float(cfg().get("cache_seconds", 1800)), _slim_fees)[0]


def _slim_detail(d):
    if not isinstance(d, dict) or not d.get("name"):
        raise ValueError("bad detail")
    series = []
    for pt in d.get("tvl") or []:
        if isinstance(pt, dict):
            t, v = _num(pt.get("date")), _num(pt.get("totalLiquidityUSD"))
            if t is not None and v is not None:
                series.append((t, v))
    series.sort()
    cur = {}
    for k, v in (d.get("currentChainTvls") or {}).items():
        v = _num(v)
        if v is not None:
            cur[str(k)] = v
    dh = []
    for h in d.get("hacks") or []:
        if isinstance(h, dict):
            try:
                hd = int(h.get("date"))
            except Exception:  # noqa: BLE001
                continue
            dh.append({"date": hd, "name": str(h.get("name") or ""), "id": str(h.get("defillamaId") or ""),
                       "parent": str(h.get("parentProtocolId") or ""), "amount": _num(h.get("amount")),
                       "returned": _num(h.get("returnedFunds")), "kind": str(h.get("classification") or "")})
    return {"name": str(d.get("name")), "series": series, "current": cur,
            "children": [str(x) for x in (d.get("otherProtocols") or []) if x],
            "is_parent": bool(d.get("isParentProtocol")) or bool(d.get("otherProtocols")),
            "hacks": dh, "fetched": time.time()}


def detail(slug):
    if not SLUG_RE.match(slug):
        raise ValueError("bad slug")
    return _cached("detail:" + slug, API + "/protocol/" + urllib.parse.quote(slug),
                   float(cfg().get("detail_cache_seconds", 1800)), _slim_detail)[0]


# ---------- matching ----------
def _norm(s):
    return re.sub(r"[^a-z0-9]+", "", str(s or "").lower())


def parse_input(rest):
    """('name'|'address'|'empty'|'bad', value)"""
    r = str(rest or "").strip()
    if not r:
        return "empty", ""
    r = r.translate({0xFF0E: ".", 0x3002: ".", 0xFF61: "."})
    m = LLAMA_LINK_RE.match(r)
    if m:
        return "link", m.group(1)   # DH-L1: links need an exact slug
    m = EXPLORER_LINK_RE.match(r)
    if m:
        return "address", m.group(1).lower()
    if EVM_ADDR_RE.match(r):
        return "address", r.lower()   # DH-L1: keep a supplied chain prefix, e.g. "ethereum:0x..."
    if SOL_ADDR_RE.match(r) and not r.isalpha() and any(ch.isdigit() for ch in r):
        return "address", r.lower()
    if not INPUT_RE.match(r) or "://" in r:
        return "bad", r
    return "name", r


def _parent_label(parent, kids):
    suf = parent.split("#", 1)[-1]
    # brand shared by the biggest children, e.g. "Aave V3"/"Aave V2" -> "Aave"; "Sky Lending"/"SkyLink" -> "Sky".
    # Small children (under 0.1% of the group's TVL) are ignored so a side product can't hide the brand.
    total = sum(max(k["tvl"] or 0, 0) for k in kids)
    big = [k for k in kids if total <= 0 or max(k["tvl"] or 0, 0) >= 0.001 * total] or list(kids)
    bnames = [k["name"] for k in big]
    words = bnames[0].split() if bnames else []
    common = []
    for i, w in enumerate(words):
        if all(len(n.split()) > i and n.split()[i].lower() == w.lower() for n in bnames):
            common.append(w)
        else:
            break
    label = " ".join(common).strip(" -:")
    if not label and bnames:
        pre = bnames[0]
        for n in bnames[1:]:
            i = 0
            while i < min(len(pre), len(n)) and pre[i].lower() == n[i].lower():
                i += 1
            pre = pre[:i]
        pre = pre.strip(" -.:")
        # only a whole word counts ("Jupiter"/"JupUSD" must not become "Jup")
        if len(pre) >= 3 and all(len(n) == len(pre) or not n[len(pre)].isalnum() for n in bnames):
            label = pre
    return label or suf.replace("-", " ").title(), suf


def find(query, plist):
    """Returns ('one', target) | ('many', [labels]) | ('none', None).
    target: {"label", "slugs_to_try", "ids", "parents", "names", "children": [...], "list_tvl"}"""
    q = _norm(query)
    if not q:
        return "none", None
    groups = {}
    for p in plist:
        if p["parent"]:
            groups.setdefault(p["parent"], []).append(p)

    def target_parent(parent):
        kids = groups[parent]
        label, suf = _parent_label(parent, kids)
        big = sorted(kids, key=lambda k: -(k["tvl"] or 0))
        # DH-M1: also try the brand label as a parent page slug (e.g. "kamino", "sky")
        lslug = re.sub(r"[^a-z0-9.]+", "-", label.lower()).strip("-")
        tries = [suf] + ([lslug] if lslug and lslug != suf else []) + [k["slug"] for k in big[:2]]
        return {"label": label, "try": tries, "parent_detail": True,
                "ids": {k["id"] for k in kids} | {parent}, "parents": {parent},
                "names": {label.lower()} | {k["name"].lower() for k in kids},
                "children": big, "slugs": {k["slug"].lower() for k in kids} | {suf.lower()}, "parent_id": parent}

    def target_child(p):
        return {"label": p["name"], "try": [p["slug"]], "parent_detail": False, "ids": {p["id"]},
                "parents": set(), "names": {p["name"].lower()}, "children": [p], "slugs": {p["slug"].lower()},
                "parent": p["parent"]}

    def parent_by_suffix(slug):
        for parent in groups:
            if parent.split("#", 1)[-1].lower() == slug:
                return parent
        return None

    # exact slug (from a DefiLlama link) or exact name
    for p in plist:
        if p["slug"].lower() == query.lower().strip():
            return "one", target_child(p)
    for parent, kids in groups.items():
        label, suf = _parent_label(parent, kids)
        if suf.lower() == query.lower().strip():
            return "one", target_parent(parent)
    exact = [p for p in plist if _norm(p["name"]) == q]
    parent_hits = []
    for parent, kids in groups.items():
        label, suf = _parent_label(parent, kids)
        if q in (_norm(label), _norm(suf)):
            parent_hits.append(parent)
    if len(parent_hits) == 1:
        return "one", target_parent(parent_hits[0])
    if len(exact) == 1:
        return "one", target_child(exact[0])
    if len(exact) > 1:
        return "one", target_child(sorted(exact, key=lambda p: -(p["tvl"] or 0))[0])
    # prefix / contains
    cands = []
    for parent, kids in groups.items():
        label, suf = _parent_label(parent, kids)
        if _norm(label).startswith(q) or _norm(suf).startswith(q):
            cands.append((sum(k["tvl"] or 0 for k in kids), ("p", parent), label))
    for p in plist:
        if not p["parent"] and _norm(p["name"]).startswith(q):
            cands.append((p["tvl"] or 0, ("c", p["slug"]), p["name"]))
    if not cands:
        for p in plist:
            if q in _norm(p["name"]):
                cands.append((p["tvl"] or 0, ("c", p["slug"]), p["name"]))
    if not cands:
        return "none", None
    cands.sort(key=lambda c: -c[0])
    starts = [c for c in cands if _norm(c[2]).startswith(q)]
    if starts:
        cands = starts
    top = cands[0]
    if len(cands) > 1 and (cands[1][0] or 0) > 0.25 * (top[0] or 0) and _norm(cands[1][2]) != _norm(top[2]):
        labels = []
        for c in cands[:6]:
            if c[2] not in labels:
                labels.append(c[2])
        return "many", labels
    kind, key = top[1]
    if kind == "p":
        return "one", target_parent(key)
    return "one", target_child(next(p for p in plist if p["slug"] == key))


def find_link(slug, plist):
    """DH-L1: a DefiLlama link must match an exact slug; when a child slug equals a parent slug, the parent wins."""
    sl = str(slug or "").lower().strip()
    groups = {}
    for p in plist:
        if p["parent"]:
            groups.setdefault(p["parent"], []).append(p)
    for parent, kids in groups.items():
        if parent.split("#", 1)[-1].lower() == sl:
            label, suf = _parent_label(parent, kids)
            big = sorted(kids, key=lambda k: -(k["tvl"] or 0))
            lslug = re.sub(r"[^a-z0-9.]+", "-", label.lower()).strip("-")
            tries = [suf] + ([lslug] if lslug and lslug != suf else []) + [k["slug"] for k in big[:2]]
            return "one", {"label": label, "try": tries, "parent_detail": True,
                           "ids": {k["id"] for k in kids} | {parent}, "parents": {parent},
                           "names": {label.lower()} | {k["name"].lower() for k in kids},
                           "children": big, "slugs": {k["slug"].lower() for k in kids} | {suf.lower()}, "parent_id": parent}
    for p in plist:
        if p["slug"].lower() == sl:
            return "one", {"label": p["name"], "try": [p["slug"]], "parent_detail": False, "ids": {p["id"]},
                           "parents": set(), "names": {p["name"].lower()}, "children": [p], "slugs": {p["slug"].lower()},
                           "parent": p["parent"]}
    return "none", None


CHAIN_PREFIX = {"eth": "ethereum", "bsc": "bsc", "arb": "arbitrum", "avax": "avalanche", "matic": "polygon",
                "op": "optimism", "sol": "solana"}


def find_address(addr, plist):
    chain = ""
    addr = addr.lower()
    if ":" in addr:
        chain, addr = addr.split(":", 1)
        chain = CHAIN_PREFIX.get(chain, chain)
    hits = [p for p in plist if p["address"] and p["address"] == addr]
    if chain and hits:
        # DH-L1: use the supplied chain prefix when it matches a listed chain
        want = chain.replace("-", " ")
        on = [p for p in hits if any(str(c).lower().replace("-", " ") == want for c in p["chains"])]
        if on:
            hits = on
    if not hits:
        return "none", None
    groups_of = {(p["parent"] or "id:" + p["id"]) for p in hits}
    if len(groups_of) > 1:
        # DH-L1: the same token address is listed by unrelated protocols; ask instead of picking the biggest
        labels = []
        for p in sorted(hits, key=lambda p: -(p["tvl"] or 0)):
            if p["name"] not in labels:
                labels.append(p["name"])
        return "many", labels
    p = sorted(hits, key=lambda p: -(p["tvl"] or 0))[0]
    if p["parent"]:
        groups = {}
        for x in plist:
            if x["parent"]:
                groups.setdefault(x["parent"], []).append(x)
        kids = groups.get(p["parent"]) or []
        label, suf = _parent_label(p["parent"], kids)
        big = sorted(kids, key=lambda k: -(k["tvl"] or 0))
        lslug = re.sub(r"[^a-z0-9.]+", "-", label.lower()).strip("-")
        tries = [suf] + ([lslug] if lslug and lslug != suf else []) + [k["slug"] for k in big[:2]]
        return "one", {"label": label, "try": tries, "parent_detail": True,
                       "ids": {k["id"] for k in kids} | {p["parent"]}, "parents": {p["parent"]},
                       "names": {label.lower()} | {k["name"].lower() for k in kids},
                       "children": big, "slugs": {k["slug"].lower() for k in kids} | {suf.lower()}, "parent_id": p["parent"]}
    return "one", {"label": p["name"], "try": [p["slug"]], "parent_detail": False, "ids": {p["id"]}, "parents": set(),
                   "names": {p["name"].lower()}, "children": [p], "slugs": {p["slug"].lower()}, "parent": p["parent"]}


# ---------- report ----------
def money(v):
    if v is None:
        return "couldn't check"
    v = float(v)
    sign = "-" if v < 0 else ""
    v = abs(v)
    if v >= 1e9:
        return "%s$%.2fB" % (sign, v / 1e9)
    if v >= 1e6:
        return "%s$%.2fM" % (sign, v / 1e6)
    if v >= 1e3:
        return "%s$%.1fK" % (sign, v / 1e3)
    return "%s$%.0f" % (sign, v)


def _clean(s, n=50):
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    s = "".join(ch for ch in s if ch.isprintable() and ch not in "<>")
    s = re.sub(r"(?i)(?:https?://|www\.)", "", s)
    s = re.sub(r"(?i)\b([a-z0-9-]+)\.([a-z]{2,24})\b", lambda m: m.group(1) + ".\u200b" + m.group(2), s)
    return s[:n].replace("@", "")


def _at(series, when):
    best = None
    for t, v in series:
        if t <= when:
            best = (t, v)
        else:
            break
    if best is None or when - best[0] > 3 * 86400:
        return None
    return best[1]


def change_line(series, days, now):
    if not series:
        return "couldn't check"
    latest_t, latest_v = series[-1]
    if now - latest_t > 3 * 86400:
        return "couldn't check (data is old)"
    old = _at(series, latest_t - days * 86400)
    if old is None or old <= 0:
        return "couldn't check"
    pct = (latest_v - old) / old * 100
    arrow = "\u2B06\uFE0F" if pct > 1 else ("\u2B07\uFE0F" if pct < -1 else "\u27A1\uFE0F")
    return "%s %+.1f%% (was %s)" % (arrow, pct, money(old))


AGGREGATE_KEYS = ("borrowed", "staking", "pool2", "doublecounted", "liquidstaking", "vesting", "offers",
                  "owntokens", "treasury")
CATEGORY_SUFFIXES = ("-borrowed", "-staking", "-pool2", "-doublecounted", "-liquidstaking", "-vesting", "-offers",
                     "-owntokens", "-treasury")


def tvl_parts(cur):
    """(main, borrowed, staking, pool2, double counted, own tokens). DH-M2: aggregate keys are never added to main,
    and per-chain -OwnTokens is kept apart as the protocol's own tokens."""
    main = borrowed = staking = pool2 = dbl = own = 0.0
    seen = False
    for k, v in cur.items():
        kl = k.lower()
        if kl in AGGREGATE_KEYS:
            continue   # totals across chains; counted per chain below
        seen = True
        if kl.endswith("-borrowed"):
            borrowed += v
        elif kl.endswith("-staking"):
            staking += v
        elif kl.endswith("-pool2"):
            pool2 += v
        elif kl.endswith("-owntokens"):
            own += v
        elif kl.endswith("-doublecounted") or kl.endswith("-liquidstaking") or kl.endswith("-vesting"):
            dbl += v
        elif kl.endswith("-offers") or kl.endswith("-treasury"):
            continue
        else:
            main += v
    return (main if seen else None), borrowed, staking, pool2, dbl, own


def fees_for(target):
    rows = fees()
    ids, parents, slugs = target["ids"], target["parents"], target["slugs"]
    hit = [f for f in rows if (f["id"] and f["id"] in ids) or (f["parent"] and f["parent"] in parents)
           or (f["slug"] and f["slug"].lower() in slugs)]
    if not hit:
        return None
    out = {}
    for k in ("total24h", "total7d", "total30d"):
        vals = [f[k] for f in hit if f[k] is not None]
        out[k] = sum(vals) if vals else None
        out[k + "_partial"] = bool(vals) and len(vals) < len(hit)   # DH-M5
    return out


_HACK_SUFFIX = re.compile(r"(?:\s+(?:protocol|finance|dao|exchange|network))+$", re.I)


def _hack_name(n):
    """DH-M4: normalized hack name without a trailing ' Protocol' / ' Finance' etc."""
    n = re.sub(r"\s+", " ", str(n or "").strip().lower())
    return _HACK_SUFFIX.sub("", n).strip()


def _same_hack(a, b):
    return a["date"] == b["date"] and _hack_name(a["name"]) == _hack_name(b["name"])


def hacks_for(target, det=None):
    """(hacks for this protocol, related parent-wide hacks). Merges the hacks listed in the detail response."""
    rows = list(hacks())
    for h in (det or {}).get("hacks") or []:
        if not any(_same_hack(h, r) for r in rows):
            rows.append(h)
    ids, parents = target["ids"], set(target["parents"])
    names = {_hack_name(n) for n in target["names"]} | {str(n).lower() for n in target["names"]}
    hit = [h for h in rows if (h["id"] and h["id"] in ids) or (h["parent"] and h["parent"] in parents)
           or h["name"].lower() in names or _hack_name(h["name"]) in names]
    related = []
    if not target.get("parent_detail") and target.get("parent"):
        pid = target["parent"]
        related = [h for h in rows if h not in hit and (h["id"] == pid or h["parent"] == pid)
                   and not (h["id"] and h["id"] in ids)]
    return sorted(hit, key=lambda h: -h["date"]), sorted(related, key=lambda h: -h["date"])


def report(target, det, fetched, now=None, partial=None):
    now = time.time() if now is None else now
    # DH-L1: use the detail response's name as the title when we have it
    if partial or (det is None):
        label = _clean(target["label"])
    else:
        label = _clean(det["name"]) if det.get("name") else _clean(target["label"])
    lines = [ICON + " DeFi Protocol Health: %s" % label, ""]
    if partial:
        lines.append("\u26A0\uFE0F Partial: DefiLlama's page for the whole protocol didn't load, so this covers only %s."
                     % _clean(partial, 40))
        lines.append("")
    series = det["series"] if det else []
    main, borrowed, staking, pool2, dbl, own = tvl_parts(det["current"]) if det else (None, 0, 0, 0, 0, 0)
    if series:
        main = series[-1][1]   # DH-M2: the latest TVL history point matches the 7d/30d changes
    if main is None:
        lt = [c["tvl"] for c in target["children"] if c["tvl"] is not None]
        main = sum(lt) if lt else None
    lines.append("\U0001F4B0 Money held (TVL): %s" % (money(main) if main is not None else "couldn't check"))
    if borrowed:
        lines.append("\U0001F4B3 Borrowed from it: %s (not counted in TVL)" % money(borrowed))
    if staking:
        lines.append("\U0001F512 Staked in it: %s (listed separately)" % money(staking))
    if pool2:
        lines.append("\U0001F501 Its own token in its pools: %s (listed separately)" % money(pool2))
    if own:
        lines.append("\U0001FA99 Its own tokens it holds: %s (not counted in TVL)" % money(own))
    if dbl:
        lines.append("\u267B\uFE0F Counted twice elsewhere: %s (listed separately)" % money(dbl))
    lines.append("\U0001F4C5 7-day change: %s" % change_line(series, 7, now))
    lines.append("\U0001F5D3\uFE0F 30-day change: %s" % change_line(series, 30, now))
    kids = target["children"]
    if len(kids) > 1:
        parts = ["%s %s" % (_clean(k["name"], 30), money(k["tvl"])) for k in kids[:4] if (k["tvl"] or 0) > 0]
        if parts:
            lines.append("\U0001F9E9 Parts: " + ", ".join(parts) + (" ..." if len(kids) > 4 else ""))
    chains = []
    for k in kids:
        for c in k["chains"]:
            if c not in chains:
                chains.append(c)
    if not chains and det:
        for key in det["current"]:
            base = key.split("-", 1)[0] if key.lower().endswith(CATEGORY_SUFFIXES) else key
            if base.lower() not in AGGREGATE_KEYS and base not in chains:
                chains.append(base)
    if chains:
        lines.append("\u26D3\uFE0F Chains: " + ", ".join(_clean(c, 20) for c in chains[:6]) + (" ..." if len(chains) > 6 else ""))
    else:
        lines.append("\u26D3\uFE0F Chains: couldn't check")
    if det is None or not det.get("current"):
        lines.append("\U0001F9FE Breakdown (borrowed, staked, own tokens): couldn't check")
    try:
        f = fees_for(target)
        if f is None:
            lines.append("\U0001F4B5 Fees: couldn't check (no DefiLlama fee data matched)")
        else:
            def fee_txt(k):
                t = money(f[k])
                return t + (" (partial)" if f.get(k + "_partial") else "")
            lines.append("\U0001F4B5 Fees: %s last 24h \u00B7 %s last 7 days \u00B7 %s last 30 days" % (
                fee_txt("total24h"), fee_txt("total7d"), fee_txt("total30d")))
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("defi_health fees failed: %s\n" % type(e).__name__)
        lines.append("\U0001F4B5 Fees: couldn't check")
    try:
        hs, related = hacks_for(target, det)
        if not hs:
            lines.append("\U0001F6A8 Recorded hacks: none listed on DefiLlama (the list can lag behind the news)")
        else:
            lines.append("\U0001F6A8 Recorded hacks: %d" % len(hs))
            for h in hs[:3]:
                day = time.strftime("%b %-d, %Y", time.gmtime(h["date"]))
                ret = ""
                if h["returned"]:
                    ret = ", %s returned" % money(h["returned"])
                lines.append("   \u2022 %s \u00B7 %s \u00B7 %s%s" % (day, _clean(h["name"], 30), money(h["amount"]), ret))
        if related:
            lines.append("\U0001F517 Related incidents listed for the whole %s group: %d" % (
                _clean(target["parent"].split("#", 1)[-1].replace("-", " ").title(), 30), len(related)))
            for h in related[:3]:
                day = time.strftime("%b %-d, %Y", time.gmtime(h["date"]))
                lines.append("   \u2022 %s \u00B7 %s \u00B7 %s" % (day, _clean(h["name"], 30), money(h["amount"])))
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("defi_health hacks failed: %s\n" % type(e).__name__)
        lines.append("\U0001F6A8 Recorded hacks: couldn't check")
    lines.append("")
    lines.append("Dollar TVL also moves when token prices move. A healthy-looking TVL is not proof a protocol is safe: "
                 "check audits, who can upgrade it, and recent news.")
    shown_at = det["fetched"] if det and det.get("fetched") else fetched   # DH-L2: detail time when we have it
    lines.append("Data: DefiLlama, fetched %s PT." % datetime.fromtimestamp(shown_at, ZoneInfo("America/Vancouver")).strftime("%b %-d, %-I:%M %p"))
    lines.append("")
    lines.append(NFA)
    text = "\n".join(lines)
    if len(text.encode("utf-16-le")) // 2 > 4000:
        text = text[:1800] + "\n...\n" + NFA
    return text


UNKNOWN = ICON + " I couldn't check that protocol right now, so this is unknown, not a clean bill of health. " \
          "Please try again in a few minutes.\n\n" + NFA


def _short_name(val):
    """DH-M3: only echo short, harmless unknown inputs."""
    v = str(val or "").strip()
    if len(v) > 40 or len(v.split()) > 4 or not re.match(r"^[\w .\-&'()+]+$", v):
        return None
    return v


def answer(rest):
    kind, val = parse_input(rest)
    if kind == "empty":
        return prompt_text()
    if kind == "bad":
        return ICON + " Send just a protocol name, like /protocolhealth aave, or a DefiLlama protocol link."
    try:
        plist, fetched = protocols()
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("defi_health protocols failed: %s\n" % type(e).__name__)
        return UNKNOWN
    if kind == "address":
        status, res = find_address(val, plist)
        if status == "none":
            return (ICON + " I couldn't match that address to a DeFi protocol on DefiLlama. "
                    "This tool checks protocols by name, like /protocolhealth aave. Unknown, not safe.")
        if status == "many":
            return (ICON + " That address is listed for more than one protocol. Send the exact name:\n\n"
                    + "\n".join("\u2022 " + _clean(x) for x in res[:6]))
    elif kind == "link":
        status, res = find_link(val, plist)
        if status == "none":
            return (ICON + " I couldn't find that DefiLlama protocol link. Check the link, or send the protocol name, "
                    "like /protocolhealth aave. Not finding it does not mean it is safe.")
    else:
        status, res = find(val, plist)
        if status == "none":
            shown = _short_name(val)
            if shown is None:
                return (ICON + " I couldn't find that DeFi protocol on DefiLlama. Send just the protocol name, "
                        "like /protocolhealth aave. Not finding it does not mean it is safe.")
            return (ICON + " I couldn't find a DeFi protocol called \"%s\" on DefiLlama. Check the spelling, "
                    "or try the DefiLlama protocol link. Not finding it does not mean it is safe." % _clean(shown, 40))
        if status == "many":
            shown = _short_name(val) or "that"
            return (ICON + " Several protocols match \"%s\". Send the exact name:\n\n" % _clean(shown, 40)
                    + "\n".join("\u2022 " + _clean(x) for x in res))
    det = None
    partial = None
    child_fallback = None
    if res.get("parent_detail"):
        for slug in res["try"]:
            try:
                d = detail(slug)
            except Exception as e:  # noqa: BLE001
                sys.stderr.write("defi_health detail %s failed: %s\n" % (slug, type(e).__name__))
                continue
            if d.get("is_parent") or d["children"]:
                det = d
                break
            if child_fallback is None:
                child_fallback = (slug, d)
        if det is None and child_fallback is not None:
            det = child_fallback[1]
            partial = det.get("name") or child_fallback[0]
    else:
        for slug in res["try"]:
            try:
                det = detail(slug)
                break
            except Exception as e:  # noqa: BLE001
                sys.stderr.write("defi_health detail %s failed: %s\n" % (slug, type(e).__name__))
                continue
    return report(res, det, fetched, partial=partial)


def _work(B, msg, rest, private):
    try:
        text = answer(rest)
    except Exception as e:  # noqa: BLE001
        B.log("defi_health_error", error=type(e).__name__)
        text = UNKNOWN
    GB.send(B, msg, text, private, "command:/protocolhealth")


def _pasted_secret(rest):
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(str(rest)):
            return True
    except Exception:  # noqa: BLE001
        pass
    try:
        return bool(GB.is_secret(str(rest)))
    except Exception:  # noqa: BLE001
        return len(str(rest).split()) >= 12


def run_secret_refusal(B, msg, private):
    GB.delete(B, msg, private, "defi_health_secret_paste")
    B.log("defi_health_secret_refused", private=private)
    GB.send(B, msg, "STOP. That looks like a seed phrase or private key. I deleted it if I could. "
            "Never share it with anyone, not even a bot. DeFi Protocol Health only needs a protocol name.",
            private, "command:/protocolhealth", reply=False)
    return True


def run(B, msg, rest, private):
    m = mode()
    if m not in ("admins", "public") or (m == "admins" and not B.is_privileged(msg)):
        return False
    # DH-M3: never fetch or echo a pasted secret; delete it and warn, in groups and DMs, admins included.
    if rest and _pasted_secret(rest):
        return run_secret_refusal(B, msg, private)
    uid = (msg.get("from") or {}).get("id")
    if COOL.hit("u:%s" % uid, float(cfg().get("user_cooldown_seconds", 10))) and not B.is_privileged(msg):
        # DH-L2: repeated cooldown hits are silent
        if not COOL.hit("c:%s" % uid, float(cfg().get("user_cooldown_seconds", 10))):
            GB.send(B, msg, "One moment, please. Try again in a few seconds.", private, "defi_health_cooldown")
        return True
    if not JOBS.try_start(_work, (B, msg, rest, private), sync=SYNC):
        GB.send(B, msg, ICON + " DeFi Protocol Health is busy right now. Please try again in a minute.", private, "defi_health_busy")
    return True
