#!/usr/bin/env python3
"""Costco Cat ($CCAT) Impersonation Watch (T1-B — Private Review Only).

Monitors Certificate Transparency logs (crt.sh, with retry/backoff + local cache),
our local ~493k phishing/drainer domain list, and targeted lookalike DNS variants
for domains imitating Costco Cat / $CCAT.

IMPORTANT: Private review only (CLI or admin-only DM /brandwatch). NEVER auto-posts
to the Telegram group or X.

All timestamps use America/Los_Angeles. Zero banned words in output.
"""
import argparse
import datetime as dt
import json
import os
import re
import socket
import sqlite3
import sys
import time
from zoneinfo import ZoneInfo

import requests

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DB_PATH = os.path.join(HERE, "data", "impersonation_watch.db")
CRTSH_CACHE_PATH = os.path.join(HERE, "data", "crtsh_brand_cache.json")
PHISH_FEED_PATH = os.path.join(HERE, "job2a_phishing_drainer_domains.json")

PT_TZ = ZoneInfo("America/Los_Angeles")
_UA = {"User-Agent": "CostcoCatBrandWatch/1.0 (+https://costcocat.com)"}
_BANNED_RE = re.compile(r"(?i)\b(scam\w*|rug|rugs|rugged|rugpull\w*|fraud\w*|paid shill\w*|avoid\w*)\b")

OFFICIAL_DOMAINS = {
    "costcocat.com",
    "www.costcocat.com",
    "pay.costcocat.com",
    "app.costcocat.com",
    "docs.costcocat.com",
    "shop.costcocat.com",
    "mail.costcocat.com",
    "blog.costcocat.com",
}

CRTSH_QUERIES = [
    "%costcocat%",
    "%costco-cat%",
    "%costc0cat%",
    "%costcopussycat%",
]

LOOKALIKE_STEMS = [
    "costcocat",
    "costco-cat",
    "costc0cat",
    "c0stcocat",
    "costcocats",
    "costcocatt",
    "costcocat-sol",
    "costcocat-claim",
    "claim-costcocat",
    "airdrop-costcocat",
    "verify-costcocat",
    "costcopussycat",
    "ccat-claim",
    "ccat-airdrop",
    "ccat-verify",
]

LOOKALIKE_TLDS = ["com", "xyz", "io", "net", "org", "app", "site", "fun", "co", "top"]

_LURE_WORDS = (
    "claim", "airdrop", "verify", "wallet", "connect", "mint", "drop",
    "swap", "presale", "bonus", "reward", "support", "sol", "token",
    "coin", "nft", "official", "app", "portal", "stake", "migrate",
)

CRTSH_CACHE_TTL = 20 * 60  # 20 minutes


def _pt_now_str(ts=None):
    d = dt.datetime.fromtimestamp(ts if ts is not None else time.time(), tz=PT_TZ)
    return d.strftime("%b %-d, %Y · %-I:%M %p PT")


def _clean(text, fallback=""):
    s = str(text or fallback)
    s = _BANNED_RE.sub("high-risk", s)
    return re.sub(r"\s+", " ", s).strip()


def _norm_domain(d):
    s = (d or "").strip().lower().rstrip(".")
    if s.startswith("*."):
        s = s[2:]
    if "://" in s:
        s = s.split("://", 1)[1]
    s = s.split("/", 1)[0].split(":", 1)[0]
    return s


def _deleet(s):
    return (
        s.lower()
        .replace("0", "o")
        .replace("1", "l")
        .replace("3", "e")
        .replace("5", "s")
        .replace("@", "a")
        .replace("-", "")
        .replace("_", "")
    )


def _levenshtein(a, b):
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cost = 0 if ca == cb else 1
            cur.append(min(cur[-1] + 1, prev[j] + 1, prev[j - 1] + cost))
        prev = cur
    return prev[-1]


def is_official_domain(domain, allowlist=None):
    d = _norm_domain(domain)
    if not d:
        return False
    if d == "costcocat.com" or d.endswith(".costcocat.com"):
        return True
    if d in OFFICIAL_DOMAINS:
        return True
    if allowlist and d in allowlist:
        return True
    return False


def score_lookalike(domain, allowlist=None):
    """Return (is_suspicious, risk_level, reason) for a candidate domain."""
    d = _norm_domain(domain)
    if not d or "." not in d or is_official_domain(d, allowlist=allowlist):
        return False, "clean", ""
    parts = [p for p in d.split(".") if p]
    if len(parts) < 2:
        return False, "clean", ""
    stem = parts[-2]
    full_no_tld = ".".join(parts[:-1])
    norm = _deleet(full_no_tld)
    stem_norm = _deleet(stem)

    if "costcopussycat" in norm:
        return True, "HIGH", "Contains full CostcoPussyCat brand string"
    if "costcocat" in norm:
        has_lure = any(w in full_no_tld for w in _LURE_WORDS)
        if has_lure:
            return True, "HIGH", "CostcoCat lookalike with lure keyword"
        return True, "HIGH", "CostcoCat brand lookalike domain"
    if _levenshtein(stem_norm, "costcocat") <= 2 and len(stem_norm) >= 7:
        return True, "HIGH", "Close typo-squat of costcocat"
    if "ccat" in stem_norm and any(w in full_no_tld for w in _LURE_WORDS):
        return True, "MEDIUM", "CCAT combined with crypto/claim keyword"
    return False, "clean", ""


def generate_lookalike_candidates():
    """Generate targeted lookalike domains (excluding official costcocat.com)."""
    out = []
    seen = set()
    for stem in LOOKALIKE_STEMS:
        for tld in LOOKALIKE_TLDS:
            dom = f"{stem}.{tld}"
            if is_official_domain(dom) or dom in seen:
                continue
            seen.add(dom)
            out.append(dom)
    return out


def _connect(db_path=None):
    path = db_path or DEFAULT_DB_PATH
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    con = sqlite3.connect(path, timeout=5.0)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute(
        """
        CREATE TABLE IF NOT EXISTS allowlist (
            domain TEXT PRIMARY KEY,
            note TEXT DEFAULT '',
            added_at REAL NOT NULL
        )
        """
    )
    con.execute(
        """
        CREATE TABLE IF NOT EXISTS seen_domains (
            domain TEXT PRIMARY KEY,
            source TEXT NOT NULL,
            first_seen_at REAL NOT NULL,
            last_seen_at REAL NOT NULL,
            cert_not_before TEXT,
            dns_resolves INTEGER DEFAULT 0,
            in_phish_list INTEGER DEFAULT 0,
            risk_level TEXT NOT NULL DEFAULT 'MEDIUM',
            reason TEXT DEFAULT '',
            reviewed INTEGER DEFAULT 0
        )
        """
    )
    now_t = time.time()
    for dom in OFFICIAL_DOMAINS:
        con.execute(
            "INSERT OR IGNORE INTO allowlist (domain, note, added_at) VALUES (?, 'official', ?)",
            (dom, now_t),
        )
    con.commit()
    return con


def load_allowlist(db_path=None):
    con = _connect(db_path)
    try:
        rows = con.execute("SELECT domain FROM allowlist").fetchall()
        return {r["domain"] for r in rows} | set(OFFICIAL_DOMAINS)
    finally:
        con.close()


def add_allowlist(domain, note="manual", db_path=None):
    d = _norm_domain(domain)
    if not d:
        return False
    con = _connect(db_path)
    try:
        con.execute(
            "INSERT OR REPLACE INTO allowlist (domain, note, added_at) VALUES (?, ?, ?)",
            (d, _clean(note)[:80], time.time()),
        )
        con.commit()
        return True
    finally:
        con.close()


def first_seen_domain(domain, db_path=None):
    """Return seen_domains row dict if domain is in the impersonation ledger, else None."""
    d = _norm_domain(domain)
    if not d:
        return None
    path = db_path or DEFAULT_DB_PATH
    if not os.path.exists(path):
        return None
    try:
        con = _connect(path)
        row = con.execute("SELECT * FROM seen_domains WHERE domain = ?", (d,)).fetchone()
        con.close()
        return dict(row) if row else None
    except Exception:
        return None


def _fetch_crtsh_query(pattern, retries=2, timeout=14):
    """Query crt.sh JSON with retry/backoff for 502/503/429."""
    url = f"https://crt.sh/?q={requests.utils.quote(pattern)}&output=json"
    for attempt in range(max(1, retries)):
        try:
            r = requests.get(url, timeout=timeout, headers=_UA)
            if r.status_code == 200:
                data = r.json()
                if isinstance(data, list):
                    return data, True
            if r.status_code in (429, 500, 502, 503, 504) and attempt + 1 < retries:
                time.sleep(1.5 * (attempt + 1))
                continue
            return [], False
        except Exception:
            if attempt + 1 < retries:
                time.sleep(1.0 * (attempt + 1))
                continue
            return [], False
    return [], False


def fetch_crtsh_domains(queries=None, cache_path=None, fetcher=None):
    """Return (dict[domain -> cert_not_before], ok_bool) from crt.sh with local caching."""
    qs = queries or CRTSH_QUERIES
    cpath = cache_path or CRTSH_CACHE_PATH
    if fetcher is None and cpath and os.path.exists(cpath):
        try:
            with open(cpath, encoding="utf-8") as fh:
                c = json.load(fh)
            if time.time() - float(c.get("at", 0)) < CRTSH_CACHE_TTL and isinstance(c.get("domains"), dict):
                return c["domains"], True
        except Exception:
            pass

    fn = fetcher or _fetch_crtsh_query
    found = {}
    ok_any = False
    for pat in qs:
        rows, ok = fn(pat)
        if ok:
            ok_any = True
        for row in rows or []:
            nb = str(row.get("not_before") or row.get("entry_timestamp") or "")[:19]
            nv = str(row.get("name_value") or row.get("common_name") or "")
            for line in nv.splitlines():
                d = _norm_domain(line)
                if d and "." in d and " " not in d:
                    if d not in found or (nb and (not found[d] or nb < found[d])):
                        found[d] = nb

    if ok_any and fetcher is None and cpath:
        try:
            os.makedirs(os.path.dirname(os.path.abspath(cpath)), exist_ok=True)
            with open(cpath + ".tmp", "w", encoding="utf-8") as fh:
                json.dump({"at": time.time(), "domains": found}, fh)
            os.replace(cpath + ".tmp", cpath)
        except Exception:
            pass
    return found, ok_any


def scan_local_phish_feed(phish_path=None, allowlist=None):
    """Scan local ~493k phishing/drainer list for Costco Cat lookalike domains."""
    path = phish_path or PHISH_FEED_PATH
    if not path or not os.path.exists(path):
        return {}, False
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        doms = data.get("domains") if isinstance(data, dict) else data
        if not isinstance(doms, list):
            return {}, False
        hits = {}
        for raw in doms:
            d = _norm_domain(str(raw))
            if not d:
                continue
            if "costco" not in d and "c0stco" not in d and "ccat" not in d:
                continue
            susp, risk, reason = score_lookalike(d, allowlist=allowlist)
            if susp:
                hits[d] = {"risk_level": risk, "reason": reason}
        return hits, True
    except Exception:
        return {}, False


def _default_dns_check(domain):
    try:
        socket.getaddrinfo(domain, 443, type=socket.SOCK_STREAM)
        return True
    except Exception:
        return False


def check_dns_variants(candidates=None, dns_checker=None, max_checks=25):
    """Check targeted lookalike DNS variants (bounded so checks stay fast)."""
    cands = (candidates if candidates is not None else generate_lookalike_candidates())[:max_checks]
    fn = dns_checker or _default_dns_check
    live = {}
    checked = 0
    for dom in cands:
        checked += 1
        try:
            if fn(dom):
                live[dom] = True
        except Exception:
            pass
    return live, checked > 0


def run_impersonation_check(
    db_path=None,
    crtsh_fetcher=None,
    phish_path=None,
    dns_checker=None,
    dns_candidates=None,
    cache_path=None,
    now_ts=None,
):
    """Run full Costco Cat Impersonation Watch check and persist genuinely NEW lookalikes."""
    now_t = float(now_ts if now_ts is not None else time.time())
    allowlist = load_allowlist(db_path)
    sources_ok = 0

    crt_doms, crt_ok = fetch_crtsh_domains(cache_path=cache_path, fetcher=crtsh_fetcher)
    if crt_ok:
        sources_ok += 1

    phish_hits, phish_ok = scan_local_phish_feed(phish_path=phish_path, allowlist=allowlist)
    if phish_ok:
        sources_ok += 1

    dns_hits, dns_ok = check_dns_variants(candidates=dns_candidates, dns_checker=dns_checker)
    if dns_ok:
        sources_ok += 1

    if sources_ok == 0:
        return {
            "ok": False,
            "error": "Couldn't reach crt.sh, local phishing feed, or DNS right now.",
            "sources_ok": 0,
            "new_findings": [],
            "total_seen": 0,
            "checked_at": _pt_now_str(now_t),
        }

    merged = {}
    for d, nb in crt_doms.items():
        susp, risk, reason = score_lookalike(d, allowlist=allowlist)
        if susp:
            merged[d] = {
                "domain": d,
                "source": "crt.sh",
                "cert_not_before": nb or None,
                "dns_resolves": 1 if d in dns_hits else 0,
                "in_phish_list": 1 if d in phish_hits else 0,
                "risk_level": "HIGH" if d in phish_hits else risk,
                "reason": reason,
            }

    for d, info in phish_hits.items():
        if d in merged:
            merged[d]["in_phish_list"] = 1
            merged[d]["source"] += "+phish_list"
            merged[d]["risk_level"] = "HIGH"
        else:
            merged[d] = {
                "domain": d,
                "source": "phish_list",
                "cert_not_before": None,
                "dns_resolves": 1 if d in dns_hits else 0,
                "in_phish_list": 1,
                "risk_level": "HIGH",
                "reason": info["reason"] + " (in 493k blocklist)",
            }

    for d in dns_hits:
        susp, risk, reason = score_lookalike(d, allowlist=allowlist)
        if not susp:
            continue
        if d in merged:
            merged[d]["dns_resolves"] = 1
            if "dns" not in merged[d]["source"]:
                merged[d]["source"] += "+dns"
        else:
            merged[d] = {
                "domain": d,
                "source": "dns_variant",
                "cert_not_before": None,
                "dns_resolves": 1,
                "in_phish_list": 0,
                "risk_level": risk,
                "reason": reason + " (active DNS)",
            }

    con = _connect(db_path)
    new_findings = []
    try:
        for d, item in sorted(merged.items()):
            row = con.execute("SELECT domain, first_seen_at FROM seen_domains WHERE domain = ?", (d,)).fetchone()
            if row is None:
                con.execute(
                    """
                    INSERT INTO seen_domains
                      (domain, source, first_seen_at, last_seen_at, cert_not_before,
                       dns_resolves, in_phish_list, risk_level, reason)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        d, item["source"], now_t, now_t, item["cert_not_before"],
                        item["dns_resolves"], item["in_phish_list"], item["risk_level"], item["reason"],
                    ),
                )
                new_findings.append(item)
            else:
                con.execute(
                    """
                    UPDATE seen_domains
                    SET last_seen_at = ?,
                        dns_resolves = MAX(dns_resolves, ?),
                        in_phish_list = MAX(in_phish_list, ?),
                        cert_not_before = COALESCE(cert_not_before, ?)
                    WHERE domain = ?
                    """,
                    (now_t, item["dns_resolves"], item["in_phish_list"], item["cert_not_before"], d),
                )
        con.commit()
        total_seen = int(con.execute("SELECT COUNT(*) FROM seen_domains").fetchone()[0])
        recent_rows = [
            dict(r) for r in con.execute(
                "SELECT * FROM seen_domains ORDER BY first_seen_at DESC LIMIT 10"
            ).fetchall()
        ]
    finally:
        con.close()

    return {
        "ok": True,
        "sources_ok": sources_ok,
        "crt_ok": crt_ok,
        "phish_ok": phish_ok,
        "dns_ok": dns_ok,
        "new_count": len(new_findings),
        "new_findings": new_findings,
        "total_seen": total_seen,
        "recent_seen": recent_rows,
        "checked_at": _pt_now_str(now_t),
    }


def format_impersonation_report(res):
    if not res or not res.get("ok"):
        err = _clean((res or {}).get("error") or "Impersonation Watch check couldn't complete right now.")
        return f"🟡 Costco Cat Impersonation Watch (Private Review)\n{err}\n\nPrivate admin review only — nothing is auto-posted."

    nc = int(res.get("new_count") or 0)
    tot = int(res.get("total_seen") or 0)
    if nc > 0:
        badge = "🔴"
        headline = f"{nc} NEW lookalike domain(s) spotted for private review"
    elif res.get("sources_ok", 0) >= 2:
        badge = "🟢"
        headline = "No new Costco Cat lookalike domains found on this check"
    else:
        badge = "🟡"
        headline = "Partial check complete — no new lookalikes seen in reachable sources"

    lines = [
        "🛡️ Costco Cat Impersonation Watch (Private Admin Review)",
        f"{badge} Status: {headline}",
        "",
        "── Technical Details ──",
        f"• Sources: crt.sh {'OK' if res.get('crt_ok') else 'unavailable'} · 493k blocklist {'OK' if res.get('phish_ok') else 'unavailable'} · DNS variants {'OK' if res.get('dns_ok') else 'unavailable'}",
        f"• New this run: {nc}  ·  Total tracked in ledger: {tot}",
    ]
    if res.get("new_findings"):
        lines.append("• New domains:")
        for item in res["new_findings"][:8]:
            extra = []
            if item.get("cert_not_before"):
                extra.append(f"cert {item['cert_not_before'][:10]}")
            if item.get("in_phish_list"):
                extra.append("in 493k blocklist")
            if item.get("dns_resolves"):
                extra.append("DNS live")
            ex_s = f" ({', '.join(extra)})" if extra else ""
            lines.append(f"  - [{item['risk_level']}] {item['domain']}{ex_s} — {_clean(item['reason'])}")
    elif res.get("recent_seen"):
        lines.append("• Most recent previously-seen ledger entries:")
        for r in res["recent_seen"][:5]:
            lines.append(f"  - [{r['risk_level']}] {r['domain']} (via {r['source']})")

    lines.append(f"• Checked: {res['checked_at']}")
    lines.append("")
    lines.append("Private admin review only — never auto-posted to Telegram or X.")
    return "\n".join(lines)[:4000]


def brandwatch_reply(db_path=None):
    res = run_impersonation_check(db_path=db_path)
    return format_impersonation_report(res)


def main(argv=None):
    p = argparse.ArgumentParser(description="Costco Cat Impersonation Watch CLI (Private Review Only)")
    sub = p.add_subparsers(dest="cmd")

    p_chk = sub.add_parser("check", help="Run CT/blocklist/DNS lookalike check")
    p_chk.add_argument("--db", default=DEFAULT_DB_PATH)
    p_chk.add_argument("--json", action="store_true", dest="as_json")
    p_chk.add_argument("--summary", action="store_true")

    p_ls = sub.add_parser("list", help="List tracked lookalike domains in ledger")
    p_ls.add_argument("--db", default=DEFAULT_DB_PATH)

    args = p.parse_args(argv)
    if args.cmd == "check":
        res = run_impersonation_check(db_path=args.db)
        if args.as_json:
            print(json.dumps(res, indent=2))
        else:
            print(format_impersonation_report(res))
        return 0 if res.get("ok") else 1
    if args.cmd == "list":
        con = _connect(args.db)
        rows = [dict(r) for r in con.execute("SELECT * FROM seen_domains ORDER BY first_seen_at DESC LIMIT 50").fetchall()]
        con.close()
        print(json.dumps(rows, indent=2))
        return 0
    p.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
