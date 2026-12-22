#!/usr/bin/env python3
"""Regression tests for the 6 Telegram fixes from Kepler #2's Phase 7/8 code review (Dec 19, 2026)."""
import os
import sys
import tempfile
import time
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import deep_report as DR
import phase7_tools as P7
import phase7c_tools as P7C
import phase8a_tools as A
import phase8b_tools as B
import safety_tools as ST

PASS = 0
FAIL = 0
BONK = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"
CCAT = "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH"


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
    else:
        FAIL += 1
        print("FAIL:", name, detail)


def run_tests():
    # ================= 1. /early bought_raw None =================
    rows = B._check_buyer_balances(BONK, [
        {"wallet": "W_unknown_base", "bought_raw": None},
        {"wallet": "W_zero_base", "bought_raw": 0},
        {"wallet": "W_known_hold", "bought_raw": 1000},
        {"wallet": "W_sold_all", "bought_raw": None},
    ], time.time() + 10, balance_fn=lambda owner, m, dl: 0 if owner == "W_sold_all" else 1000)
    by = {r["wallet"]: r for r in rows}
    check("early: unknown baseline + positive balance -> unchecked", by["W_unknown_base"]["status"] == "unchecked", by["W_unknown_base"])
    check("early: unknown baseline never rem_pct 100", by["W_unknown_base"]["rem_pct"] is None)
    check("early: zero baseline + positive balance -> unchecked", by["W_zero_base"]["status"] == "unchecked")
    check("early: known baseline still holding", by["W_known_hold"]["status"] == "holding")
    check("early: zero balance still exited", by["W_sold_all"]["status"] == "exited")

    local = [{"wallet": "C%d" % i, "bought_raw": None, "usd": 10.0, "delay_s": i, "ts": None, "src": "collector"} for i in range(8)]
    with mock.patch.object(B, "_lookup_local_early_buys", return_value=local), \
         mock.patch.object(B, "_fetch_dex_solana", return_value={}), \
         mock.patch.object(ST, "rugcheck", return_value={}), \
         mock.patch.object(B, "_discover_rpc_early_buyers", return_value=([], False, None)), \
         mock.patch.object(ST, "_holder_now", return_value=12345):
        info = B._early_info_uncached(BONK)
        txt = B.format_early_report(info)
        check("early: all collector rows unknown baseline -> ok False", info.get("ok") is False, info)
        check("early: no false-green verdict", "🟢" not in txt and "HOLDING" not in txt.upper().replace("NOT COUNTED AS HOLDING", ""), txt[:200])
        check("early: explains unknown original buy", "originally bought" in txt or "couldn't" in txt.lower(), txt[:300])

    mixed_local = [{"wallet": "K%d" % i, "bought_raw": 1000, "src": "rpc"} for i in range(6)] + \
                  [{"wallet": "U%d" % i, "bought_raw": None, "src": "collector"} for i in range(3)]
    with mock.patch.object(B, "_lookup_local_early_buys", return_value=mixed_local), \
         mock.patch.object(B, "_fetch_dex_solana", return_value={}), \
         mock.patch.object(ST, "rugcheck", return_value={}), \
         mock.patch.object(B, "_discover_rpc_early_buyers", return_value=([], False, None)), \
         mock.patch.object(ST, "_holder_now", return_value=1000):
        info = B._early_info_uncached(BONK)
        check("early mixed: holding counts only known baselines", info.get("holding_count") == 6, info.get("holding_count"))
        check("early mixed: unknown baseline counted", info.get("unknown_baseline_count") == 3, info.get("unknown_baseline_count"))
        check("early mixed: summary mentions not counted", "not counted as holding" in info.get("plain", ""), info.get("plain"))

    # ================= 2. Deep Report partial unread -> yellow =================
    def runners_from(table):
        out = []
        for key, title, _ in DR.SECTIONS:
            v = table[key]
            out.append((key, title, (lambda vv: (lambda mint: dict(vv)))(v)))
        return out
    good = {k: {"text": "Tool\n🟢 Looks smooth\n\nPlain English: fine", "ok": True} for k, _, _ in DR.SECTIONS}
    good["scan"].update({"score": 92, "band": "Strong Safety Signals", "symbol": "GOOD"})
    rep_all = DR.build_deep_report(BONK, runners=runners_from(good))
    check("deep: all read and clean stays green", rep_all["level"] == "ok", rep_all["level"])
    part = dict(good)
    part["early"] = {"text": "Couldn't read this check right now.", "ok": False}
    rep_p = DR.build_deep_report(BONK, runners=runners_from(part))
    check("deep: one unread section -> yellow headline", rep_p["level"] == "note", rep_p["level"])
    check("deep: yellow headline text", rep_p["verdict_title"].startswith("🟡"), rep_p["verdict_title"])
    ccat = dict(part)
    rep_c = DR.build_deep_report(CCAT, runners=runners_from(ccat))
    check("deep: official CCAT stays official with unread", rep_c["level"] == "official", rep_c["level"])

    # ================= 3. /fresh RPC limited -> yellow =================
    base = {"ok": True, "mint": BONK, "symbol": "Bonk", "fresh": [], "fresh_pct": 0.0, "shared_funders": {},
            "creator_funded": [], "rows": [], "launch_ts": None}
    t_lim = P7C.format_fresh_report(dict(base, checked=3, sampled=8, rpc_limited=True))
    check("fresh: rpc_limited never green", "🟢" not in t_lim and "🟡 Partial check" in t_lim, t_lim[:300])
    t_short = P7C.format_fresh_report(dict(base, checked=2, sampled=8, rpc_limited=False))
    check("fresh: checked < 50% sample never green", "🟢" not in t_short and "Partial check" in t_short)
    t_part = P7C.format_fresh_report(dict(base, checked=6, sampled=8, rpc_limited=False))
    check("fresh: partial sample never green", "🟢" not in t_part)
    t_full = P7C.format_fresh_report(dict(base, checked=8, sampled=8, rpc_limited=False))
    check("fresh: full clean sample still green", "🟢" in t_full, t_full[:300])
    t_ccat = P7C.format_fresh_report(dict(base, mint=CCAT, checked=3, sampled=8, rpc_limited=True))
    check("fresh: official CCAT wording unchanged", "Official Costco Cat" in t_ccat)

    holders = [{"owner": "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB2" + c, "pct": 1.0} for c in "abcdef"]
    calls = {"n": 0}
    def fake_hist(w):
        calls["n"] += 1
        if calls["n"] >= 2:
            return {"ok": False, "error": "429 Too Many Requests"}
        return {"ok": True, "tx_count": 500, "truncated": True, "first_ts": None, "funder": None}
    with mock.patch.object(P7C, "_rc_holders", return_value={"topHolders": holders}), \
         mock.patch.object(ST, "rugcheck", return_value={"topHolders": holders}), \
         mock.patch.object(ST, "jup_token", return_value={}), \
         mock.patch.object(P7C, "_wallet_history", side_effect=fake_hist), \
         mock.patch.object(P7C.time, "sleep"), \
         mock.patch.object(ST, "cached", side_effect=lambda k, fn: fn()):
        fi = P7C.fresh_info("FreshK2Mint1111111111111111111111111111111")
    if fi.get("ok"):
        check("fresh: 429 marks rpc_limited", fi.get("rpc_limited") is True)
        check("fresh: sampled includes holders skipped after 429", fi.get("sampled") == len(fi.get("rows")) and fi.get("sampled", 0) >= 6, (fi.get("sampled"), len(fi.get("rows"))))
    else:
        check("fresh: info ok", False, fi)

    # ================= 4. /socials HTTPS-only not green =================
    src = open(os.path.join(HERE, "phase8a_tools.py"), encoding="utf-8").read()
    check("socials: established requires age signal", "verified_any_social = bool(x_age_days is not None or domain_age_days is not None)" in src)
    check("socials: HTTPS alone no longer counts", '(ssl_info and ssl_info.get("ssl_ok")))' not in src)

    # ================= 5. /socials SSRF =================
    for ip in ("127.0.0.1", "10.0.0.5", "192.168.1.1", "172.16.0.1", "169.254.169.254", "100.64.0.1",
               "0.0.0.0", "224.0.0.1", "::1", "fe80::1", "fc00::1", "::ffff:127.0.0.1"):
        check("ssrf: blocks " + ip, A._ip_is_public(ip) is False)
    check("ssrf: allows public IPv4", A._ip_is_public("8.8.8.8") is True)
    check("ssrf: blocks localhost name", A._host_is_public("localhost") is False)
    check("ssrf: blocks literal private IP host", A._host_is_public("127.0.0.1") is False)
    check("ssrf: blocks .internal suffix", A._host_is_public("metadata.internal") is False)

    with mock.patch.object(A.socket, "getaddrinfo", return_value=[(2, 1, 6, "", ("10.1.2.3", 443))]), \
         mock.patch.object(A.socket, "create_connection") as cc, \
         mock.patch.object(A.requests, "head") as hd:
        out = A._check_website_ssl_and_redirect("https://evil-rebind.example")
        check("ssrf: hostname resolving to private IP blocked", out.get("blocked_private") is True)
        check("ssrf: no TLS connection to private IP", cc.call_count == 0)
        check("ssrf: no HTTP request to private IP", hd.call_count == 0)

    def fake_resolve(host, port, proto=0):
        table = {"public.example": "8.8.8.8", "redir.example": "1.1.1.1", "internal.example": "192.168.0.10"}
        return [(2, 1, 6, "", (table.get(host, "9.9.9.9"), port))]

    resp_redirect = mock.MagicMock(status_code=302, headers={"Location": "http://internal.example/latest/meta-data"})
    resp_ok = mock.MagicMock(status_code=200, headers={})
    calls = []
    def fake_head(url, **kw):
        calls.append((url, kw.get("allow_redirects")))
        return resp_redirect if "public.example" in url else resp_ok
    with mock.patch.object(A.socket, "getaddrinfo", side_effect=fake_resolve), \
         mock.patch.object(A.socket, "create_connection", side_effect=OSError("no tls in test")), \
         mock.patch.object(A.requests, "head", side_effect=fake_head):
        out = A._check_website_ssl_and_redirect("https://public.example")
    check("ssrf: redirect to private host blocked", out.get("blocked_private") is True, out)
    check("ssrf: private redirect target never requested", not any("internal.example" in u for u, _ in calls), calls)
    check("ssrf: redirects not followed blindly", all(ar is False for _, ar in calls), calls)
    check("ssrf: blocked redirect has no final_host", out.get("final_host") is None)

    calls.clear()
    resp_redirect2 = mock.MagicMock(status_code=301, headers={"Location": "https://redir.example/"})
    def fake_head2(url, **kw):
        calls.append(url)
        return resp_redirect2 if "public.example" in url else resp_ok
    with mock.patch.object(A.socket, "getaddrinfo", side_effect=fake_resolve), \
         mock.patch.object(A.socket, "create_connection", side_effect=OSError("no tls in test")), \
         mock.patch.object(A.requests, "head", side_effect=fake_head2):
        out = A._check_website_ssl_and_redirect("https://public.example")
    check("ssrf: public redirect followed and recorded", out.get("final_host") == "redir.example" and out.get("redirected") is True, out)

    out = A._check_website_ssl_and_redirect("ftp://public.example/x")
    check("ssrf: non-http scheme blocked", out.get("blocked_private") is True)

    # ================= 6. /fund 0.000 SOL unknown =================
    rc = {"creator": "C" + "1" * 42, "tokenMeta": {"symbol": "TST"}, "topHolders": []}
    for sol, expect_funder in ((0.0, None), (0.0004, None), (0.5, "F" + "1" * 42)):
        with mock.patch.object(ST, "rugcheck", return_value=rc), mock.patch.object(ST, "jup_token", return_value={}), \
             mock.patch.object(P7, "trace_wallet_funder", return_value={"ok": True, "funder": "F" + "1" * 42, "sol": sol, "funded_at": None, "sig": None, "truncated": False}):
            fi = P7.fund_info.__wrapped__(BONK) if hasattr(P7.fund_info, "__wrapped__") else None
        if fi is None:
            # bypass cache by calling through a unique key path: call fund_info with cache disabled
            with mock.patch.object(ST, "cached", side_effect=lambda k, fn: fn()), \
                 mock.patch.object(ST, "rugcheck", return_value=rc), mock.patch.object(ST, "jup_token", return_value={}), \
                 mock.patch.object(P7, "trace_wallet_funder", return_value={"ok": True, "funder": "F" + "1" * 42, "sol": sol, "funded_at": None, "sig": None, "truncated": False}):
                fi = P7.fund_info(BONK)
        check("fund: sol %s funder %s" % (sol, "kept" if expect_funder else "unknown"), fi.get("funder") == expect_funder, fi.get("funder"))
        txt = P7.format_fund_report(fi)
        if expect_funder is None:
            check("fund: sol %s never green" % sol, "🟢" not in txt and "Good news" not in txt, txt[:300])

    print("\nSUMMARY: %d/%d passed, FAILS: %d" % (PASS, PASS + FAIL, FAIL))
    sys.exit(1 if FAIL else 0)


if __name__ == "__main__":
    run_tests()
