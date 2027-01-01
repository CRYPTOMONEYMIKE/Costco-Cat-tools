#!/usr/bin/env python3
"""Costco Cat ($CCAT) Phase 8 Wave 8A Tools:
  1. /hype <CA or ticker>    — Paid Promotion vs Organic Demand (+ shareable card payload)
  2. /socials <CA or ticker> — Project X-Account & Website Check

Free public APIs only (DexScreener, Jupiter Tokens v2, RDAP, fxtwitter/oEmbed, TLS/SSL).
Read-only; never asks for private keys or wallet connects.
All timestamps use America/Los_Angeles. Zero banned words in member-facing text.
"""
import datetime as dt
import os
import re
import ipaddress
import socket
import sqlite3
import ssl
import time
from email.utils import parsedate_to_datetime
from urllib.parse import urlparse, urljoin
from zoneinfo import ZoneInfo

import requests

import safety_tools as ST

PT_TZ = ZoneInfo("America/Los_Angeles")
CCAT_MINT = getattr(ST, "CCAT_MINT", "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH")
STATE_DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "prepump_system", "data", "state.db")

_UA = {"User-Agent": "CostcoCatSafetyBot/1.0 (+https://costcocat.com)"}
_BANNED_RE = re.compile(r"(?i)\b(scam\w*|rug|rugs|rugged|rugpull\w*|fraud\w*|paid shill\w*|avoid\w*)\b")
_X_HANDLE_RE = re.compile(r"^(?:https?://)?(?:www\.|mobile\.)?(?:x\.com|twitter\.com)/@?([A-Za-z0-9_]{1,15})(?:[/?#].*)?$", re.I)

NFA_LINE = "Not financial advice. DYOR. Not affiliated with Costco."


def _pt_now_str(ts=None):
    d = dt.datetime.fromtimestamp(ts if ts is not None else time.time(), tz=PT_TZ)
    return d.strftime("%b %-d, %Y · %-I:%M %p PT")


def _pt_date_str(ts):
    if ts is None:
        return "unknown"
    d = dt.datetime.fromtimestamp(ts, tz=PT_TZ)
    return d.strftime("%b %-d, %Y")


def _clean(text, fallback=""):
    s = str(text or fallback)
    s = _BANNED_RE.sub("high-risk", s)
    return re.sub(r"\s+", " ", s).strip()


def _short(a, n=4):
    a = str(a or "")
    return f"{a[:n]}…{a[-n:]}" if len(a) > 2 * n + 3 else a


def _fmt_usd(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return "n/a"
    if v >= 1_000_000_000:
        return f"${v / 1_000_000_000:.2f}B"
    if v >= 1_000_000:
        return f"${v / 1_000_000:.2f}M"
    if v >= 1_000:
        return f"${v / 1_000:.1f}K"
    return f"${v:,.0f}"


def _fmt_int(x):
    try:
        return f"{int(x):,}"
    except (TypeError, ValueError):
        return "n/a"


def _http_get_json(url, timeout=9, headers=None, retries=2):
    hdrs = dict(_UA)
    if headers:
        hdrs.update(headers)
    for attempt in range(max(1, retries)):
        try:
            r = requests.get(url, timeout=timeout, headers=hdrs)
            if r.status_code == 200:
                return r.json(), 200
            if r.status_code in (429, 500, 502, 503, 504) and attempt + 1 < retries:
                time.sleep(0.5 * (attempt + 1))
                continue
            return None, r.status_code
        except Exception:
            if attempt + 1 < retries:
                time.sleep(0.4)
                continue
            return None, 0
    return None, 0


def _parse_iso_ts(val):
    if val is None or val == "":
        return None
    if isinstance(val, (int, float)):
        return float(val) / 1000.0 if val > 1e12 else float(val)
    s = str(val).strip()
    try:
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        return dt.datetime.fromisoformat(s).timestamp()
    except Exception:
        pass
    try:
        return parsedate_to_datetime(s).timestamp()
    except Exception:
        return None


def _base_domain(host):
    h = (host or "").strip().lower().rstrip(".")
    if h.startswith("www."):
        h = h[4:]
    parts = [p for p in h.split(".") if p]
    if len(parts) <= 2:
        return h
    # Handle common two-part public suffixes (.co.uk, .com.au, .org.uk, etc.)
    if len(parts[-1]) == 2 and parts[-2] in ("co", "com", "org", "net", "gov", "edu", "ac"):
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


def _extract_x_handle(raw):
    s = (raw or "").strip()
    if not s:
        return None
    m = _X_HANDLE_RE.match(s)
    if m:
        h = m.group(1)
        if h.lower() in ("i", "intent", "search", "home", "explore", "share", "hashtag", "status"):
            return None
        return h
    if re.match(r"^@?[A-Za-z0-9_]{1,15}$", s):
        return s.lstrip("@")
    return None


def _resolve_target(raw, resolver=None):
    """Resolve raw input into (address, chain_hint, note, err)."""
    a = (raw or "").strip()
    if not a:
        return None, None, None, None
    tok = a.split()[0].strip()
    if tok.upper().lstrip("$") == "CCAT" or tok == CCAT_MINT:
        return CCAT_MINT, "solana", None, None
    if ST.EVM_ADDR.match(tok):
        return tok, "evm", None, None
    mint, note = ST.resolve(a, resolver)
    if not mint:
        return None, None, None, note or "❌ Couldn't find that token. Try the full contract address."
    if ST.EVM_ADDR.match(mint):
        return mint, "evm", note, None
    if not ST.valid_pubkey(mint):
        return None, None, None, "❌ That doesn't look like a valid Solana or EVM (0x…) contract address."
    return mint, "solana", note, None


def _fetch_dex_pairs(addr, chain_hint="solana"):
    """Fetch DexScreener pairs for a Solana or EVM token; returns (best_pair, chain_id, ok)."""
    if chain_hint == "solana":
        data, code = _http_get_json(f"https://api.dexscreener.com/tokens/v1/solana/{addr}")
        if isinstance(data, list) and data:
            best = max(data, key=lambda p: float(((p.get("liquidity") or {}).get("usd") or 0)))
            return best, (best.get("chainId") or "solana"), True
        if code == 200:
            return None, "solana", True
    # Multi-chain fallback (EVM or unknown chain)
    data, code = _http_get_json(f"https://api.dexscreener.com/latest/dex/tokens/{addr}")
    if isinstance(data, dict):
        pairs = data.get("pairs") or []
        if pairs:
            best = max(pairs, key=lambda p: float(((p.get("liquidity") or {}).get("usd") or 0)))
            return best, (best.get("chainId") or "ethereum"), True
        if code == 200:
            return None, (chain_hint if chain_hint != "evm" else "ethereum"), True
    return None, (chain_hint if chain_hint != "evm" else "ethereum"), False


def _fetch_dex_orders(chain_id, addr):
    """Fetch DexScreener paid orders & boosts for a token: orders/v1/{chain}/{ca}."""
    data, code = _http_get_json(f"https://api.dexscreener.com/orders/v1/{chain_id}/{addr}")
    if code != 200 or data is None:
        return None, False
    # API may return a dict {"orders": [...], "boosts": [...]} or a list of order dicts
    if isinstance(data, list):
        return {"orders": data, "boosts": []}, True
    if isinstance(data, dict):
        return {
            "orders": data.get("orders") if isinstance(data.get("orders"), list) else [],
            "boosts": data.get("boosts") if isinstance(data.get("boosts"), list) else [],
        }, True
    return None, False


def _fetch_dex_boosts_lists():
    """Fetch live DexScreener latest/top boost lists (cached briefly in ST.cached)."""
    def _load():
        out = {}
        ok_any = False
        for ep in ("latest", "top"):
            data, code = _http_get_json(f"https://api.dexscreener.com/token-boosts/{ep}/v1", timeout=7, retries=1)
            if code == 200 and isinstance(data, list):
                ok_any = True
                for item in data:
                    ca = (item.get("tokenAddress") or "").strip()
                    ch = (item.get("chainId") or "").strip().lower()
                    if not ca:
                        continue
                    key = f"{ch}:{ca.lower()}"
                    amt = float(item.get("totalAmount") or item.get("amount") or 0)
                    prev = out.get(key)
                    if not prev or amt > prev["total_amount"]:
                        out[key] = {"total_amount": amt, "amount": float(item.get("amount") or 0), "list": ep}
        return {"ok": ok_any, "map": out} if ok_any else {"ok": False, "map": {}}
    return ST.cached("p8a:dex_boosts_lists", _load)


def _fetch_jup_v2(mint):
    """Fetch Jupiter Tokens v2 search entry for a Solana mint (includes organicScore)."""
    data, code = _http_get_json(f"https://lite-api.jup.ag/tokens/v2/search?query={mint}", timeout=9)
    if code != 200 or not isinstance(data, list):
        return None, False
    for item in data:
        if (item.get("id") or "") == mint:
            return item, True
    return (data[0], True) if data else (None, True)


def _lookup_local_organic_share(mint, state_db_path=None):
    """Read-only lookup of collector trades_sum organic_share for a mint in state.db."""
    path = state_db_path or STATE_DB_PATH
    if not path or not os.path.exists(path):
        return None
    try:
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=2.0)
        cur = con.cursor()
        row = cur.execute(
            """
            SELECT ts.organic_share, ts.buys, ts.sells, ts.total_usd, ts.bot_usd, ts.ts
            FROM trades_sum ts
            JOIN pools p ON p.pool = ts.pool
            WHERE p.mint = ?
            ORDER BY ts.ts DESC
            LIMIT 1
            """,
            (mint,),
        ).fetchone()
        con.close()
        if not row:
            return None
        return {
            "organic_share": float(row[0]) if row[0] is not None else None,
            "buys": int(row[1] or 0),
            "sells": int(row[2] or 0),
            "total_usd": float(row[3] or 0),
            "bot_usd": float(row[4] or 0),
            "ts": float(row[5] or 0),
        }
    except Exception:
        return None


# ==============================================================================
# TOOL 1: /hype <CA or ticker> — Paid Promotion vs Organic Demand
# ==============================================================================

def _hype_info_uncached(addr, chain_hint="solana", state_db_path=None):
    is_ccat = (addr == CCAT_MINT)
    sources_ok = 0

    pair, chain_id, dex_pair_ok = _fetch_dex_pairs(addr, chain_hint)
    if dex_pair_ok and pair:
        sources_ok += 1

    orders_data, orders_ok = _fetch_dex_orders(chain_id, addr)
    if orders_ok:
        sources_ok += 1

    boosts_lists = _fetch_dex_boosts_lists()
    boost_list_entry = None
    if boosts_lists and boosts_lists.get("ok"):
        boost_list_entry = (boosts_lists.get("map") or {}).get(f"{chain_id.lower()}:{addr.lower()}")

    jup = None
    jup_ok = False
    if chain_id == "solana":
        jup, jup_ok = _fetch_jup_v2(addr)
        if jup_ok and jup:
            sources_ok += 1

    local_org = _lookup_local_organic_share(addr, state_db_path=state_db_path) if chain_id == "solana" else None
    if local_org:
        sources_ok += 1

    if sources_ok == 0 and not is_ccat:
        return {
            "ok": False,
            "ca": addr,
            "chain": chain_id,
            "error": "Couldn't reach DexScreener or Jupiter right now. Please try again in a minute.",
            "checked_at": _pt_now_str(),
        }

    # Token identity
    base_tok = (pair or {}).get("baseToken") or {}
    symbol = _clean(base_tok.get("symbol") or (jup or {}).get("symbol") or ("CCAT" if is_ccat else _short(addr)))
    name = _clean(base_tok.get("name") or (jup or {}).get("name") or ("Costco Cat" if is_ccat else symbol))

    # Paid promotion signals from DexScreener
    orders = (orders_data or {}).get("orders") or []
    boosts_arr = (orders_data or {}).get("boosts") or []
    approved_orders = [o for o in orders if str(o.get("status") or "").lower() in ("approved", "active", "processing", "")]
    paid_profile = any(str(o.get("type") or "").lower() == "tokenprofile" for o in approved_orders)
    paid_ads = [o for o in approved_orders if "ad" in str(o.get("type") or "").lower() or "banner" in str(o.get("type") or "").lower()]
    paid_cto = any("takeover" in str(o.get("type") or "").lower() or "cto" in str(o.get("type") or "").lower() for o in approved_orders)

    active_boosts_pair = float(((pair or {}).get("boosts") or {}).get("active") or 0)
    boost_orders_total = sum(float(b.get("amount") or b.get("totalAmount") or 0) for b in boosts_arr if isinstance(b, dict))
    boost_list_total = float((boost_list_entry or {}).get("total_amount") or 0)
    boosts_total = max(active_boosts_pair, boost_orders_total, boost_list_total)
    boosts_count = len(boosts_arr) if boosts_arr else (1 if boosts_total > 0 else 0)

    has_paid_promo = paid_profile or bool(paid_ads) or boosts_total > 0

    # Organic demand signals
    jup_org_score = None
    jup_org_label = None
    if jup and jup.get("organicScore") is not None:
        try:
            jup_org_score = round(float(jup["organicScore"]), 1)
            jup_org_label = str(jup.get("organicScoreLabel") or "").strip().lower() or (
                "high" if jup_org_score >= 70 else ("medium" if jup_org_score >= 40 else "low")
            )
        except (TypeError, ValueError):
            jup_org_score = None

    tx24 = ((pair or {}).get("txns") or {}).get("h24") or {}
    buys_24h = int(tx24.get("buys") or 0)
    sells_24h = int(tx24.get("sells") or 0)
    vol_24h = float(((pair or {}).get("volume") or {}).get("h24") or 0)
    liq_usd = float(((pair or {}).get("liquidity") or {}).get("usd") or 0)
    mc_usd = float((pair or {}).get("marketCap") or (pair or {}).get("fdv") or (jup or {}).get("mcap") or 0)
    holder_count = (jup or {}).get("holderCount")

    local_org_share = local_org.get("organic_share") if local_org else None

    # Verdict logic (never green if 0 organic & 0 orders checks succeeded)
    if is_ccat:
        verdict_level = "official"
        verdict_label = "OFFICIAL $CCAT"
        plain = (
            "Official Costco Cat ($CCAT) contract. Showing live DexScreener promotion status and Jupiter organic activity "
            "for transparency — always verify the official CA before trading."
        )
    elif not orders_ok and jup_org_score is None and local_org_share is None:
        verdict_level = "unknown"
        verdict_label = "INCOMPLETE DATA"
        plain = (
            "We couldn't pull DexScreener paid-order records or Jupiter's organic score for this coin right now, "
            "so we can't tell if the attention is paid or organic. Treat hype with extra care."
        )
    elif has_paid_promo and (
        (jup_org_score is not None and jup_org_score < 45)
        or (local_org_share is not None and local_org_share < 0.50)
        or boosts_total >= 500
    ):
        verdict_level = "paid_push"
        verdict_label = "PAID PUSH"
        plain = (
            "This coin has paid promotion on DexScreener, while organic buyer signals look weak. "
            "Trending coins with paid boosts often cool off fast once the boost runs out."
        )
    elif has_paid_promo:
        verdict_level = "mixed"
        verdict_label = "MIXED SIGNALS"
        plain = (
            "There is paid promotion on DexScreener (like a paid profile or boosts), alongside real organic trading. "
            "Paid promo isn't automatically bad, but separate paid attention from real holder demand."
        )
    elif (jup_org_score is not None and jup_org_score < 40) or (local_org_share is not None and local_org_share < 0.45):
        verdict_level = "mixed"
        verdict_label = "LOW ORGANIC SCORE"
        plain = (
            "No paid DexScreener orders showed up, but organic trading signals look low (heavy bot or thin real-buyer activity). "
            "Volume alone can look busier than real community demand."
        )
    elif (jup_org_score is not None and jup_org_score >= 55) or (local_org_share is not None and local_org_share >= 0.70):
        verdict_level = "organic"
        verdict_label = "MOSTLY ORGANIC"
        plain = (
            "No paid DexScreener boosts or ads were found, and organic trading signals look healthy. "
            "That means current attention looks driven by real buyers rather than paid promo."
        )
    elif orders_ok and not has_paid_promo and (buys_24h + sells_24h) >= 20:
        verdict_level = "organic"
        verdict_label = "NO PAID BOOSTS FOUND"
        plain = (
            "No paid DexScreener profile, ads, or boosts were found for this coin. "
            "Jupiter didn't publish an organic score for it yet, so still check /scan and /fresh before trusting volume."
        )
    else:
        verdict_level = "unknown"
        verdict_label = "INCOMPLETE DATA"
        plain = (
            "Not enough live organic-score or promotion history yet to call this clearly paid or organic. "
            "Run /scan and /fresh to check holders and launch quality."
        )

    return {
        "ok": True,
        "ca": addr,
        "chain": chain_id,
        "symbol": symbol,
        "name": name,
        "is_ccat": is_ccat,
        "sources_ok": sources_ok,
        "verdict_level": verdict_level,
        "verdict_label": verdict_label,
        "plain": plain,
        "paid_profile": paid_profile,
        "paid_ads_count": len(paid_ads),
        "paid_cto": paid_cto,
        "orders_count": len(approved_orders),
        "boosts_total": boosts_total,
        "boosts_count": boosts_count,
        "boost_trending_list": (boost_list_entry or {}).get("list"),
        "orders_ok": orders_ok,
        "jup_org_score": jup_org_score,
        "jup_org_label": jup_org_label,
        "local_org_share": local_org_share,
        "local_bot_usd": local_org.get("bot_usd") if local_org else None,
        "buys_24h": buys_24h,
        "sells_24h": sells_24h,
        "vol_24h": vol_24h,
        "liq_usd": liq_usd,
        "mc_usd": mc_usd,
        "holder_count": holder_count,
        "checked_at": _pt_now_str(),
    }


def hype_info(addr, chain_hint="solana", state_db_path=None):
    return ST.cached(f"hype:{chain_hint}:{addr}", lambda: _hype_info_uncached(addr, chain_hint, state_db_path))


def format_hype_report(info, note=None):
    if not info or not info.get("ok"):
        err = _clean((info or {}).get("error") or "Couldn't check hype signals right now. Please try again in a minute.")
        return f"🟡 Hype Check unavailable\n{err}\n\n{NFA_LINE}"

    badge = {
        "official": "🛡️",
        "paid_push": "🔴",
        "mixed": "🟡",
        "organic": "🟢",
        "unknown": "🟡",
    }.get(info["verdict_level"], "🟡")

    lines = [
        f"📣 Hype Check · ${info['symbol']} ({info['chain'].upper()})",
        f"{badge} Verdict: {info['verdict_label']}",
        "",
        f"Plain English: {info['plain']}",
        "",
        "── Technical Details ──",
    ]
    if note:
        lines.append(f"• Note: {_clean(note)}")
    # Paid promo lines
    if info["orders_ok"]:
        prof_s = "Yes (paid)" if info["paid_profile"] else "No"
        ads_s = f"{info['paid_ads_count']} active/approved" if info["paid_ads_count"] else "None"
        boost_s = f"{int(info['boosts_total']):,} boost points" if info["boosts_total"] > 0 else "None"
        if info.get("boost_trending_list"):
            boost_s += f" (on DexScreener {info['boost_trending_list']} boosts)"
        lines.append(f"• DexScreener Paid Profile: {prof_s} · Paid Ads: {ads_s}")
        lines.append(f"• DexScreener Boosts: {boost_s}" + (" · CTO order seen" if info.get("paid_cto") else ""))
    else:
        lines.append("• DexScreener Paid Orders: couldn't read right now")

    # Organic lines
    if info["jup_org_score"] is not None:
        lbl = (info["jup_org_label"] or "").upper()
        lines.append(f"• Jupiter Organic Score: {info['jup_org_score']}/100 ({lbl})")
    else:
        lines.append("• Jupiter Organic Score: not listed")

    if info.get("local_org_share") is not None:
        lines.append(f"• Costco Cat Collector Organic Share: {info['local_org_share'] * 100:.0f}%")

    tx_total = info["buys_24h"] + info["sells_24h"]
    if tx_total > 0:
        buy_pct = (info["buys_24h"] / tx_total) * 100.0
        lines.append(
            f"• 24h Flow: {_fmt_int(info['buys_24h'])} buys / {_fmt_int(info['sells_24h'])} sells "
            f"({buy_pct:.0f}% buys) · Vol {_fmt_usd(info['vol_24h'])}"
        )
    lines.append(
        f"• Market: MC {_fmt_usd(info['mc_usd'])} · Liq {_fmt_usd(info['liq_usd'])}"
        + (f" · Holders {_fmt_int(info['holder_count'])}" if info.get("holder_count") else "")
    )
    lines.append(f"• CA: {info['ca']}")
    lines.append(f"• Checked: {info['checked_at']}")
    lines.append("")
    lines.append(NFA_LINE)
    out = "\n".join(lines)
    return out[:4000]


def hype_full(raw, resolver=None):
    a = (raw or "").strip()
    if not a:
        return (
            "📣 Hype Check: see if a coin's attention is paid promo or organic demand.\n"
            "Usage: /hype <CA or $TICKER>  (e.g. /hype $CCAT)\n\n" + NFA_LINE
        ), None
    addr, chain_hint, note, err = _resolve_target(a, resolver)
    if err or not addr:
        return (err or "❌ Usage: /hype <CA or $TICKER>"), None
    info = hype_info(addr, chain_hint=chain_hint)
    txt = format_hype_report(info, note=note)
    return txt, (info if info and info.get("ok") else None)


def hype_reply(raw, resolver=None):
    txt, _ = hype_full(raw, resolver)
    return txt


# ==============================================================================
# TOOL 2: /socials <CA or ticker> — Project X-Account & Website Check
# ==============================================================================

def _fetch_rdap_registration(domain):
    """Return (reg_ts, registrar_or_None, ok) from free public RDAP."""
    if not domain:
        return None, None, False
    data, code = _http_get_json(
        f"https://rdap.org/domain/{domain}",
        timeout=8,
        headers={"Accept": "application/rdap+json"},
        retries=1,
    )
    if code != 200 or not isinstance(data, dict):
        return None, None, False
    reg_ts = None
    for ev in data.get("events") or []:
        if str(ev.get("eventAction") or "").lower() in ("registration", "registered"):
            reg_ts = _parse_iso_ts(ev.get("eventDate"))
            if reg_ts:
                break
    return reg_ts, None, True


_BLOCKED_HOST_SUFFIXES = (".localhost", ".local", ".internal", ".lan", ".home", ".corp")
_CGNAT_NET = ipaddress.ip_network("100.64.0.0/10")


def _ip_is_public(ip_str):
    """False for private, loopback, link-local, multicast, unspecified, reserved, CGNAT and metadata IPs."""
    try:
        ip = ipaddress.ip_address(str(ip_str).split("%")[0])
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    if (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_unspecified
            or ip.is_reserved):
        return False
    if ip.version == 4 and ip in _CGNAT_NET:
        return False
    if str(ip) in ("169.254.169.254", "fd00:ec2::254"):
        return False
    if hasattr(ip, "is_global") and not ip.is_global:
        return False
    return True


def _host_is_public(host, port=443):
    """Resolve host and require EVERY resolved IP to be public. Literal IPs are checked directly."""
    host = (host or "").strip().lower().rstrip(".")
    if not host or host == "localhost" or host.endswith(_BLOCKED_HOST_SUFFIXES):
        return False
    try:
        ipaddress.ip_address(host.strip("[]"))
        return _ip_is_public(host.strip("[]"))
    except ValueError:
        pass
    try:
        infos = socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)
    except Exception:
        return False
    ips = {i[4][0] for i in infos}
    return bool(ips) and all(_ip_is_public(ip) for ip in ips)


def _check_website_ssl_and_redirect(url, max_hops=5):
    """Inspect TLS certificate validity/dates and final redirect host (read-only HEAD).
    K2 review fix: refuses private/loopback/link-local/reserved hosts before connecting, follows redirects
    manually, and validates every redirect hop the same way."""
    out = {"https": False, "ssl_ok": False, "cert_not_before": None, "cert_not_after": None, "final_host": None,
           "redirected": False, "ok": False, "blocked_private": False}
    try:
        parsed = urlparse(url if "://" in url else "https://" + url)
        host = (parsed.hostname or "").strip().lower().rstrip(".")
        if not host:
            return out
        if parsed.scheme not in ("http", "https"):
            out["blocked_private"] = True
            return out
        if not _host_is_public(host, parsed.port or (443 if parsed.scheme == "https" else 80)):
            out["blocked_private"] = True
            return out
        out["https"] = (parsed.scheme == "https")
        # 1. TLS certificate check
        try:
            ctx = ssl.create_default_context()
            with socket.create_connection((host, 443), timeout=4) as sock:
                with ctx.wrap_socket(sock, server_hostname=host) as ssock:
                    cert = ssock.getpeercert() or {}
                    out["ssl_ok"] = True
                    out["cert_not_before"] = _parse_iso_ts(cert.get("notBefore"))
                    out["cert_not_after"] = _parse_iso_ts(cert.get("notAfter"))
                    out["ok"] = True
        except Exception:
            pass
        # 2. Lightweight HEAD redirect check (never downloads page body), hop by hop
        try:
            cur = parsed.geturl() if "://" in url else "https://" + url
            for _ in range(max_hops + 1):
                cp = urlparse(cur)
                chost = (cp.hostname or "").strip().lower().rstrip(".")
                if cp.scheme not in ("http", "https") or not _host_is_public(chost, cp.port or (443 if cp.scheme == "https" else 80)):
                    out["blocked_private"] = True
                    out["final_host"] = None
                    out["redirected"] = False
                    break
                r = requests.head(cur, timeout=5, allow_redirects=False, headers=_UA)
                loc = r.headers.get("Location") if r.status_code in (301, 302, 303, 307, 308) else None
                if not loc:
                    out["final_host"] = chost
                    out["redirected"] = (_base_domain(chost) != _base_domain(host))
                    out["ok"] = True
                    break
                cur = urljoin(cur, loc)
            else:
                out["final_host"] = None
        except Exception:
            pass
    except Exception:
        pass
    return out


_NO_PROOF_HOSTS = {   # FULLAUDIT_R6: shared / user-content / explorer / launchpad hosts never prove ownership
    "dexscreener.com", "pump.fun", "solscan.io", "birdeye.so", "jup.ag", "rugcheck.xyz", "coingecko.com",
    "coinmarketcap.com", "geckoterminal.com", "dextools.io", "x.com", "twitter.com", "t.me", "telegram.me",
    "linktr.ee", "medium.com", "github.com", "github.io", "google.com", "gitbook.io", "notion.site", "vercel.app",
    "netlify.app", "pages.dev", "wixsite.com", "carrd.co", "substack.com", "reddit.com", "youtube.com", "tiktok.com",
    "instagram.com", "facebook.com", "discord.gg", "discord.com", "raydium.io", "letsbonk.fun", "bonk.fun",
    "believe.app", "moonshot.cc", "etherscan.io", "bscscan.com", "basescan.org", "gmgn.ai", "axiom.trade",
    "bullx.io", "photon-sol.tinyastro.io", "solana.fm", "explorer.solana.com", "blogspot.com", "wordpress.com",
    "weebly.com", "webflow.io", "framer.website", "framer.app", "herokuapp.com", "fly.dev", "onrender.com",
    "replit.app", "glitch.me", "firebaseapp.com", "web.app", "neocities.org", "000webhostapp.com", "apps.grok.bot",
}


def _no_proof_host(host):
    h = (host or "").lower().rstrip(".")
    return any(h == x or h.endswith("." + x) for x in _NO_PROOF_HOSTS)


_PROOF_SEM = __import__("threading").BoundedSemaphore(4)   # FULLAUDIT_R7: at most 4 proof fetches at once
PROOF_MIN_AGE_DAYS = 90   # FULLAUDIT_R7: the asset that lists the CA must itself be at least this old


def _site_mentions_ca(url, addr, total_deadline=8.0):
    """FULLAUDIT_R7 wrapper: proof is read ONLY from the homepage of the linked site's registrable domain
    (https://<base>/ or https://www.<base>/), redirects must stay on that domain, and a hard wall-clock
    deadline applies (a slow server can't hold the caller). -> True / False / None (couldn't verify)."""
    import threading as _th
    if not url or not addr:
        return None
    p = urlparse(url if "://" in url else "https://" + url)
    host = (p.hostname or "").strip().lower().rstrip(".")
    base = _base_domain(host)
    if not host or not base or host not in (base, "www." + base) or _no_proof_host(host):
        return None
    if not _PROOF_SEM.acquire(blocking=False):
        return None
    box = {}

    def _run():
        try:
            box["r"] = _site_mentions_ca_inner("https://" + host + "/", addr, base)
        finally:
            _PROOF_SEM.release()
    t = _th.Thread(target=_run, name="socials_proof", daemon=True)
    try:   # FULLAUDIT_R8: a failed thread start must not leak the permit
        t.start()
    except RuntimeError:
        _PROOF_SEM.release()
        return None
    t.join(total_deadline)
    return box.get("r") if not t.is_alive() else None


def _site_mentions_ca_inner(url, addr, base, max_hops=3, max_bytes=400_000, total_deadline=8.0):
    """FULLAUDIT_SOC: True when the linked website's page text contains this exact contract address,
    False when the page loaded without it, None when it could not be loaded. Public hosts only, every hop checked."""
    if not url or not addr or addr in url:   # FULLAUDIT_R6: a URL that carries the CA would just reflect it
        return None
    t_end = time.time() + total_deadline
    try:
        cur = url if "://" in url else "https://" + url
        for _ in range(max_hops + 1):
            cp = urlparse(cur)
            chost = (cp.hostname or "").strip().lower().rstrip(".")
            if _base_domain(chost) != base:   # FULLAUDIT_R7: no cross-domain redirects
                return None
            if cp.scheme not in ("http", "https") or not chost or                     not _host_is_public(chost, cp.port or (443 if cp.scheme == "https" else 80)) or \
                    _no_proof_host(chost) or addr in cur or time.time() > t_end:
                return None
            r = requests.get(cur, timeout=(3, 3), allow_redirects=False, headers=_UA, stream=True)
            try:
                if r.status_code in (301, 302, 303, 307, 308) and r.headers.get("Location"):
                    cur = urljoin(cur, r.headers.get("Location"))
                    continue
                if r.status_code != 200:
                    return None
                buf = b""
                for chunk in r.iter_content(4096):
                    buf += chunk
                    if len(buf) >= max_bytes:
                        break
                    if time.time() > t_end:   # FULLAUDIT_R6: total deadline, not just per-read
                        return None
                page = buf.decode("utf-8", "ignore")
                # FULLAUDIT_R8: a homepage listing many different contracts (tracker / launchpad) proves nothing
                others = set(re.findall(r"(?<![A-Za-z0-9])(?:0x[0-9a-fA-F]{40}|[1-9A-HJ-NP-Za-km-z]{32,44})(?![A-Za-z0-9])", page))
                others.discard(addr)
                if len(others) > 3:
                    return None
                if addr.startswith("0x"):
                    return addr.lower() in page.lower()
                return addr in page
            finally:
                r.close()
        return None
    except Exception:  # noqa: BLE001 - network / parse problems = could not verify
        return None


def _fetch_x_profile(handle):
    """Free read-only X profile lookup via fxtwitter with oEmbed fallback."""
    if not handle:
        return None
    # Primary: api.fxtwitter.com/<handle>
    data, code = _http_get_json(f"https://api.fxtwitter.com/{handle}", timeout=8, retries=1)
    if code == 200 and isinstance(data, dict) and isinstance(data.get("user"), dict):
        u = data["user"]
        joined_ts = _parse_iso_ts(u.get("joined"))
        return {
            "ok": True,
            "source": "fxtwitter",
            "handle": u.get("screen_name") or handle,
            "name": _clean(u.get("name") or handle),
            "joined_ts": joined_ts,
            "followers": int(u.get("followers") or 0),
            "following": int(u.get("following") or 0),
            "tweets": int(u.get("tweets") or 0),
            "verified": bool((u.get("verification") or {}).get("verified")),
            "protected": bool(u.get("protected")),
            "exists": True,
            "bio": str(u.get("description") or "")[:2000],   # FULLAUDIT_SOC: used to verify the CA link-back
            "x_website": str(((u.get("website") or {}).get("url") if isinstance(u.get("website"), dict) else u.get("website")) or "")[:300],
        }
    # Fallback: publish.twitter.com/oembed (confirms existence when fxtwitter misses)
    oem, ocode = _http_get_json(f"https://publish.twitter.com/oembed?url=https://x.com/{handle}", timeout=7, retries=1)
    if ocode == 200 and isinstance(oem, dict):
        return {
            "ok": True,
            "source": "oembed",
            "handle": handle,
            "name": _clean(oem.get("author_name") or handle),
            "joined_ts": None,
            "followers": None,
            "following": None,
            "tweets": None,
            "verified": None,
            "protected": None,
            "exists": True,
        }
    if code == 404 and ocode == 404:
        return {"ok": True, "source": "not_found", "handle": handle, "exists": False}
    return {"ok": False, "source": "unavailable", "handle": handle, "exists": None}


def _socials_info_uncached(addr, chain_hint="solana"):
    is_ccat = (addr == CCAT_MINT)
    checks_ok = 0

    pair, chain_id, dex_ok = _fetch_dex_pairs(addr, chain_hint)
    if dex_ok and pair:
        checks_ok += 1

    jup = None
    jup_ok = False
    if chain_id == "solana":
        jup, jup_ok = _fetch_jup_v2(addr)
        if jup_ok and jup:
            checks_ok += 1

    if checks_ok == 0 and not is_ccat:
        return {
            "ok": False,
            "ca": addr,
            "chain": chain_id,
            "error": "Couldn't load token metadata from DexScreener or Jupiter right now. Please try again in a minute.",
            "checked_at": _pt_now_str(),
        }

    base_tok = (pair or {}).get("baseToken") or {}
    symbol = _clean(base_tok.get("symbol") or (jup or {}).get("symbol") or ("CCAT" if is_ccat else _short(addr)))
    name = _clean(base_tok.get("name") or (jup or {}).get("name") or ("Costco Cat" if is_ccat else symbol))

    launch_ts = _parse_iso_ts((pair or {}).get("pairCreatedAt")) or _parse_iso_ts((jup or {}).get("createdAt"))

    # Extract website + X handle + Telegram from DexScreener info & Jupiter
    info_blk = (pair or {}).get("info") or {}
    websites = [w.get("url") for w in (info_blk.get("websites") or []) if isinstance(w, dict) and w.get("url")]
    if (jup or {}).get("website") and jup["website"] not in websites:
        websites.append(jup["website"])
    if is_ccat and not websites:
        websites.append("https://costcocat.com")

    x_url = None
    tg_url = None
    for s in (info_blk.get("socials") or []):
        if not isinstance(s, dict):
            continue
        stype = str(s.get("type") or "").lower()
        surl = str(s.get("url") or "").strip()
        if not surl:
            continue
        if stype in ("twitter", "x") and not x_url:
            x_url = surl
        elif stype == "telegram" and not tg_url:
            tg_url = surl
    if not x_url and (jup or {}).get("twitter"):
        x_url = str(jup["twitter"]).strip()
    if is_ccat and not x_url:
        x_url = "https://x.com/costcopussycat"

    website_url = websites[0] if websites else None
    website_host = None
    website_base = None
    phish_hit = False
    redirect_phish_hit = False
    rdap_ts = None
    rdap_ok = False
    ssl_info = None

    if website_url:
        p = urlparse(website_url if "://" in website_url else "https://" + website_url)
        website_host = (p.hostname or "").strip().lower().rstrip(".")
        website_base = _base_domain(website_host)
        if website_host:
            phish_hit = bool(ST.check_local_phish(website_host, website_base))
            checks_ok += 1
            rdap_ts, _, rdap_ok = _fetch_rdap_registration(website_base)
            if rdap_ok:
                checks_ok += 1
            ssl_info = _check_website_ssl_and_redirect(website_url)
            if ssl_info.get("ok"):
                checks_ok += 1
            if ssl_info.get("final_host"):
                fbase = _base_domain(ssl_info["final_host"])
                redirect_phish_hit = bool(ST.check_local_phish(ssl_info["final_host"], fbase))

    x_handle = _extract_x_handle(x_url)
    x_profile = _fetch_x_profile(x_handle) if x_handle else None
    if x_profile and x_profile.get("ok"):
        checks_ok += 1

    # Compute age differences vs token launch
    now_ts = time.time()
    x_days_before_launch = None
    if x_profile and x_profile.get("joined_ts") and launch_ts:
        x_days_before_launch = (launch_ts - x_profile["joined_ts"]) / 86400.0
    x_age_days = ((now_ts - x_profile["joined_ts"]) / 86400.0) if (x_profile and x_profile.get("joined_ts")) else None

    domain_days_before_launch = None
    if rdap_ts and launch_ts:
        domain_days_before_launch = (launch_ts - rdap_ts) / 86400.0
    domain_age_days = ((now_ts - rdap_ts) / 86400.0) if rdap_ts else None

    # Risk flags & plain-English summary
    flags = []
    high_flags = []

    if phish_hit or redirect_phish_hit:
        high_flags.append("Website domain matches our ~493k phishing/drainer blocklist")
    if x_profile and x_profile.get("exists") is False:
        flags.append(f"Linked X handle @{x_handle} was not found or may be suspended")
    if x_days_before_launch is not None:
        if x_days_before_launch < 0:
            flags.append(f"X account @{x_handle} was created {abs(x_days_before_launch):.0f} day(s) AFTER the coin launched")
        elif x_days_before_launch <= 7:
            flags.append(f"X account @{x_handle} was made only {max(0, x_days_before_launch):.0f} day(s) before the coin launched")
    if x_profile and x_profile.get("tweets") is not None and x_profile["tweets"] < 10:
        flags.append(f"Very low X post history ({x_profile['tweets']} posts)")
    if domain_days_before_launch is not None:
        if domain_days_before_launch < 0:
            flags.append(f"Website {website_base} was registered after the coin launched")
        elif domain_days_before_launch <= 14:
            flags.append(f"Website {website_base} was registered only {max(0, domain_days_before_launch):.0f} day(s) before launch")
    if ssl_info and not ssl_info.get("ssl_ok") and website_host:
        flags.append("Website HTTPS certificate could not be verified")
    if ssl_info and ssl_info.get("redirected") and ssl_info.get("final_host"):
        flags.append(f"Website redirects to a different domain ({ssl_info['final_host']})")
    if not website_url and not x_handle:
        flags.append("No website or X account is listed on DexScreener/Jupiter")

    # Determine verdict (never green if nothing verified)
    # K2 review fix: HTTPS alone is not an age signal. Require X account age or domain (RDAP) age.
    verified_any_social = bool(x_age_days is not None or domain_age_days is not None)
    # FULLAUDIT_SOC: ownership = the linked site or X bio publishes this exact contract address
    ca_on_site = None
    ca_in_bio = None
    if not is_ccat and website_url and not high_flags:
        ca_on_site = _site_mentions_ca(website_url, addr)
    if not is_ccat and isinstance(x_profile, dict) and x_profile.get("exists"):
        _bio = str(x_profile.get("bio") or "") + " " + str(x_profile.get("x_website") or "")
        ca_in_bio = bool(addr and ((addr.lower() in _bio.lower()) if addr.startswith("0x") else (addr in _bio)))   # FULLAUDIT_R8
    # FULLAUDIT_R6: age and CA proof must come from the SAME asset; shared hosts never count
    site_proven = bool(ca_on_site and domain_age_days is not None and domain_age_days >= PROOF_MIN_AGE_DAYS
                       and not _no_proof_host(website_host))
    x_proven = bool(ca_in_bio and x_age_days is not None and x_age_days >= PROOF_MIN_AGE_DAYS)
    ownership_verified = site_proven or x_proven
    uses_official_links = bool(not is_ccat and (
        (website_base or "").lower() == "costcocat.com" or (x_handle or "").lower() == "costcopussycat"))
    if is_ccat:
        verdict_level = "official"
        verdict_label = "OFFICIAL $CCAT"
        plain = "Official Costco Cat ($CCAT) links verified (costcocat.com). Always watch out for fake lookalike accounts or sites."
    elif uses_official_links:
        verdict_level = "high"
        verdict_label = "COPIES OFFICIAL $CCAT LINKS"
        plain = ("This coin lists official Costco Cat links but it is NOT the official $CCAT contract. "
                 "Only trust the contract posted on costcocat.com and x.com/costcopussycat.")
    elif high_flags:
        verdict_level = "high"
        verdict_label = "HIGH RISK LINK"
        plain = "STOP: the linked website matched our phishing/drainer blocklist. Do NOT connect your wallet or sign anything there."
    elif not website_url and not x_handle:
        verdict_level = "caution"
        verdict_label = "NO LINKED SOCIALS"
        plain = "This coin has no website or X account listed on DexScreener or Jupiter. Anonymous coins carry higher risk."
    elif not verified_any_social:
        verdict_level = "unknown"
        verdict_label = "PARTIAL CHECK"
        plain = "We found social links, but couldn't confirm how old the X account or website is right now (working HTTPS alone doesn't show age). Double-check the links manually."
    elif len(flags) >= 2 or (x_days_before_launch is not None and x_days_before_launch <= 7) or (domain_days_before_launch is not None and domain_days_before_launch <= 7):
        verdict_level = "caution"
        verdict_label = "FRESH / CAUTION"
        plain = flags[0] + ". Brand-new socials or domains made right at launch are common on short-lived coins."
    elif flags:
        verdict_level = "caution"
        verdict_label = "MIXED / CHECK DETAILS"
        plain = flags[0] + ". Review the details below before trusting the project links."
    elif not ownership_verified:
        verdict_level = "caution"
        verdict_label = "OLD LINKS · OWNERSHIP NOT VERIFIED"
        plain = ("The linked X account / website are not brand-new, but neither one lists this exact contract address, "
                 "so we can't confirm they belong to this coin. Copycat coins often borrow a real project's old links.")
    else:
        verdict_level = "clean"
        verdict_label = "ESTABLISHED SOCIALS"
        parts = []
        if x_proven:
            parts.append(f"X account @{x_handle} is ~{int(x_age_days):,} days old and lists this contract")
        if site_proven:
            parts.append(f"domain {website_base} is ~{int(domain_age_days):,} days old and lists this contract")
        if website_url and x_handle and not (site_proven and x_proven):   # FULLAUDIT_R8: say what stayed unverified
            parts.append("the other linked " + ("website" if x_proven else "X account") + " could NOT be verified")
        plain = (
            (" and ".join(parts).capitalize() + " with no blocklist hits.")
            if parts else
            "Linked socials checked out with valid HTTPS and no blocklist hits."
        )

    return {
        "ok": True,
        "ca": addr,
        "chain": chain_id,
        "symbol": symbol,
        "name": name,
        "is_ccat": is_ccat,
        "checks_ok": checks_ok,
        "launch_ts": launch_ts,
        "website_url": website_url,
        "ca_on_site": ca_on_site,
        "ca_in_bio": ca_in_bio,
        "website_host": website_host,
        "website_base": website_base,
        "phish_hit": phish_hit or redirect_phish_hit,
        "rdap_ts": rdap_ts,
        "rdap_ok": rdap_ok,
        "domain_age_days": domain_age_days,
        "domain_days_before_launch": domain_days_before_launch,
        "ssl_info": ssl_info,
        "x_url": x_url,
        "x_handle": x_handle,
        "x_profile": x_profile,
        "x_age_days": x_age_days,
        "x_days_before_launch": x_days_before_launch,
        "tg_url": tg_url,
        "flags": high_flags + flags,
        "verdict_level": verdict_level,
        "verdict_label": verdict_label,
        "plain": plain,
        "checked_at": _pt_now_str(),
    }


def socials_info(addr, chain_hint="solana"):
    try:   # full audit Jan 1 2027: pause switch while a safety fix is in progress
        import fullaudit_pause as _FAP
        if _FAP.paused("socials"):
            return {"ok": False, "error": _FAP.MSG}
    except ImportError:
        pass
    return ST.cached(f"socials:{chain_hint}:{addr}", lambda: _socials_info_uncached(addr, chain_hint))


def format_socials_report(info, note=None):
    if not info or not info.get("ok"):
        err = _clean((info or {}).get("error") or "Couldn't check project socials right now. Please try again in a minute.")
        return f"🟡 Socials Check unavailable\n{err}\n\n{NFA_LINE}"

    badge = {
        "official": "🛡️",
        "high": "🔴",
        "caution": "🟡",
        "unknown": "🟡",
        "clean": "🟢",
    }.get(info["verdict_level"], "🟡")

    lines = [
        f"🌐 Socials & Website Check · ${info['symbol']} ({info['chain'].upper()})",
        f"{badge} Verdict: {info['verdict_label']}",
        "",
        f"Plain English: {info['plain']}",
        "",
        "── Technical Details ──",
    ]
    if note:
        lines.append(f"• Note: {_clean(note)}")
    if info.get("launch_ts"):
        lines.append(f"• Token Launch (pair created): {_pt_date_str(info['launch_ts'])}")

    # X account section
    xh = info.get("x_handle")
    xp = info.get("x_profile")
    if xh:
        if xp and xp.get("exists") is False:
            lines.append(f"• X Account: @{xh} — not found / may be suspended")
        elif xp and xp.get("ok") and xp.get("source") == "fxtwitter":
            age_s = f"{_pt_date_str(xp['joined_ts'])} (~{int(info['x_age_days']):,}d old)" if xp.get("joined_ts") and info.get("x_age_days") is not None else "age unknown"
            vs_s = ""
            if info.get("x_days_before_launch") is not None:
                d = info["x_days_before_launch"]
                vs_s = f" ({abs(d):.0f}d after launch)" if d < 0 else f" ({d:.0f}d before launch)"
            lines.append(f"• X Account: @{xp['handle']} · Joined {age_s}{vs_s}")
            lines.append(
                f"• X Activity: {_fmt_int(xp['followers'])} followers · {_fmt_int(xp['following'])} following · {_fmt_int(xp['tweets'])} posts"
                + (" · Verified" if xp.get("verified") else "")
            )
        elif xp and xp.get("ok") and xp.get("source") == "oembed":
            lines.append(f"• X Account: @{xh} (active profile confirmed; full age/follower metadata unavailable right now)")
        else:
            lines.append(f"• X Account: @{xh} (profile lookup unavailable right now)")
    else:
        lines.append("• X Account: none listed on DexScreener/Jupiter")

    # Website section
    if info.get("website_base"):
        blk_s = "🔴 BLOCKLIST HIT" if info.get("phish_hit") else "Clean (493k local list)"
        reg_s = (
            f"Registered {_pt_date_str(info['rdap_ts'])} (~{int(info['domain_age_days']):,}d old)"
            if info.get("rdap_ts") and info.get("domain_age_days") is not None
            else "RDAP age unavailable"
        )
        ssl_i = info.get("ssl_info") or {}
        ssl_s = "Valid HTTPS" if ssl_i.get("ssl_ok") else "HTTPS unverified"
        lines.append(f"• Website: {info['website_host']} · {blk_s}")
        lines.append(f"• Domain Info: {reg_s} · {ssl_s}")
        if ssl_i.get("redirected") and ssl_i.get("final_host"):
            lines.append(f"• Redirects to: {ssl_i['final_host']}")
    else:
        lines.append("• Website: none listed on DexScreener/Jupiter")

    if info.get("flags"):
        lines.append("• Watch-outs:")
        for fl in info["flags"][:4]:
            lines.append(f"  - {_clean(fl)}")

    lines.append(f"• CA: {info['ca']}")
    lines.append(f"• Checked: {info['checked_at']}")
    lines.append("")
    lines.append(NFA_LINE)
    out = "\n".join(lines)
    return out[:4000]


def socials_reply(raw, resolver=None):
    a = (raw or "").strip()
    if not a:
        return (
            "🌐 Socials & Website Check: inspect a coin's X account age, activity, and website domain.\n"
            "Usage: /socials <CA or $TICKER>  (e.g. /socials $CCAT)\n"
            "Tip: official Costco Cat links are at costcocat.com · x.com/costcopussycat\n\n" + NFA_LINE
        )
    addr, chain_hint, note, err = _resolve_target(a, resolver)
    if err or not addr:
        return err or "❌ Usage: /socials <CA or $TICKER>"
    info = socials_info(addr, chain_hint=chain_hint)
    return format_socials_report(info, note=note)
