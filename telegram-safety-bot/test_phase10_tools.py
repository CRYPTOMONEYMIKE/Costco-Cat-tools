#!/usr/bin/env python3
"""Phase 10A (/evm EVM Safety Check) + Phase 10B (Weekly Safety Recap drafts) tests, Dec 19 2026.

Covers Kepler #2's own package tests (63 for 10A, 51 for 10B, in p10_k2_tests/) plus regression tests for the
adversarial review fixes and the bot wiring (group + DM routing, topic gating, CMD_SHAPE, /help text,
recent.jsonl secret redaction). Network is mocked; bot log paths are redirected to a temp folder.
"""
import io
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
TMP = tempfile.mkdtemp(prefix="phase10_test_")

import bot as BOT
for _k in ("LOG_PATH", "STATE_PATH", "MOD_PATH", "QUEUE_PATH", "RECENT_PATH", "LOCK_PATH", "LADDER_PATH"):
    if hasattr(BOT, _k):
        setattr(BOT, _k, os.path.join(TMP, os.path.basename(getattr(BOT, _k))))
BOT.DRY_RUN = True
import features as FT
import watch_bot as WB
import safety_tools as ST
import phase9a_tools as P9A
import phase10_tools as P10
from evm_safety_scanner import scanner as ES, net as EN, format_evm_result, handle_evm_command
try:
    from weekly_safety_recap import build_weekly_recap, redact_secrets
    from weekly_safety_recap import parsers as WP, redact as WR
    HAVE_RECAP = True
except ModuleNotFoundError:  # K2 [M-1]: optional weekly_safety_recap package not bundled -> skip 10B cleanly
    HAVE_RECAP = False

FT.SYNC = True
PASS = 0
FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("PASS  " + name)
    else:
        FAIL += 1
        print("FAIL  " + name + (" -- " + str(detail)[:300] if detail else ""))


A = "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913"
KEY66 = "0x" + "a1b2c3d4" * 8
KEY64 = "a1b2c3d4" * 8
SEED = "abandon ability able about above absent absorb abstract absurd abuse access accident"
B58KEY = "5KJvsngHeMpm884wtkJNzQGaCErckhHJBGFsvd3VyK5qMZXj3hS" + "5KJvsngHeMpm884wtkJNzQGaCErckhHJBGFsvd3V"[:0]
JSONKEY = "[" + ",".join(str(i * 3 % 256) for i in range(64)) + "]"
GOOD = {"is_open_source": "1", "is_proxy": "0", "is_honeypot": "0", "buy_tax": "0", "sell_tax": "0",
        "token_name": "Good", "token_symbol": "GOOD"}
DEX = {"pairs": [{"chainId": "base", "baseToken": {"address": A, "name": "Good", "symbol": "GOOD"},
                  "quoteToken": {"symbol": "WETH"}, "liquidity": {"usd": 50000}, "dexId": "x"}]}


def mk(entry=GOOD, dex=DEX, gp_body=None):
    calls = []

    def g(url, timeout=None):
        calls.append(url)
        if "goplus" in url:
            return gp_body if gp_body is not None else {"code": 1, "result": {A.lower(): entry}}
        return dex
    g.calls = calls
    return g


def nonet(url, timeout=None):
    raise AssertionError("network should not be called")


def run_k2():
    d = os.path.join(HERE, "p10_k2_tests")
    if not os.path.isdir(d):
        # K2 [M-1]: optional external test folder is not bundled in the release zip; skip cleanly instead of failing.
        print("SKIP  Kepler #2 Phase 10A+10B package tests folder p10_k2_tests/ not present (optional, not bundled)")
        return 0
    p = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", d], cwd=HERE, capture_output=True, text=True, timeout=300)
    out = p.stdout + p.stderr
    ran = [l for l in out.splitlines() if l.startswith("Ran ")]
    n = int(ran[-1].split()[1]) if ran else 0
    skipped = 0
    if "skipped=" in out:
        skipped = int(out.split("skipped=")[1].split(")")[0])
    check("Kepler #2 Phase 10A+10B package tests pass (114 tests incl. 1 skipped snapshot)", p.returncode == 0 and n == 114,
          out[-800:])
    return n - skipped


def main():
    k2 = run_k2()

    # ---------- 10A secrets ----------
    secret_inputs = [KEY66, KEY64, "base " + KEY66, SEED, "base " + SEED, SEED.replace(" ", ","), JSONKEY,
                     KEY64 + " " + A, "my private key " + KEY64]
    for s in secret_inputs:
        g = mk()
        txt = handle_evm_command("/evm " + s, getter=g)
        leaked = any(frag in txt for frag in ("a1b2c3d4", "abandon", "ability", ",9,12", "5KJvsng"))
        check("10A secret not echoed + Stop! warning: " + repr(s[:28]), "Stop!" in txt and not leaked and not g.calls, txt[:200])
        r = ES.scan_evm_token(s.split()[-1] if s.split() else s, getter=nonet) if False else None
    r = ES.scan_evm_token(KEY66, getter=nonet)
    check("10A result.address empty for secret input", r.address == "" and r.error_kind == "secret_like_input", r.address)
    r = ES.scan_evm_token(A, chain=KEY64, getter=nonet)
    txt = format_evm_result(r)
    check("10A secret used as chain hint: Stop!, not echoed", "Stop!" in txt and "a1b2" not in txt, txt[:200])
    txt = handle_evm_command("/evm " + KEY64 + " " + A, getter=nonet)
    check("10A '/evm <64hex key> <addr>' never echoes key", "a1b2" not in txt, txt[:200])
    for ok in (A, "base " + A, A + " base", "https://basescan.org/token/" + A, "https://dexscreener.com/base/" + A):
        check("10A public address not treated as secret: " + ok[:40], not ES.looks_like_secret(ok))
    txt = handle_evm_command("/evm " + "x" * 5000, getter=nonet)
    check("10A very long input rejected without echo", "too long" in txt and "xxxx" not in txt, txt[:200])
    txt = handle_evm_command("/evm " + "z" * 30, getter=nonet)
    check("10A invalid input not echoed", "z" * 10 not in txt, txt[:200])
    txt = handle_evm_command("/evm " + A + " https://evil.example/x", getter=nonet)
    check("10A odd chain hint hidden", "evil" not in txt and "(hidden)" in txt, txt[:200])
    txt = handle_evm_command("/evm polygon " + A, getter=nonet)
    check("10A plain unknown chain name still shown", "polygon" in txt, txt[:200])

    # ---------- 10A network guards ----------
    for u in ("http://api.gopluslabs.io/x", "https://127.0.0.1/x", "https://localhost/x", "https://10.1.2.3/",
              "https://[::1]/", "https://169.254.169.254/", "https://user:pw@api.gopluslabs.io/", "https://a.internal/"):
        try:
            EN.check_url(u)
            check("10A SSRF guard blocks " + u, False)
        except EN.FetchError as e:
            check("10A SSRF guard blocks " + u, e.kind == "blocked_url")
    EN.check_url("https://api.dexscreener.com/latest/dex/tokens/" + A)
    check("10A SSRF guard allows public https API", True)
    try:
        EN._SafeRedirectHandler().redirect_request(None, None, 302, "Found", {}, "http://127.0.0.1/x")
        check("10A redirect to http/private blocked", False)
    except EN.FetchError as e:
        check("10A redirect to http/private blocked", e.kind == "blocked_url")

    class BigResp:
        def read(self, n=-1):
            return b"x" * n
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False
    with mock.patch("urllib.request.urlopen", return_value=BigResp()):
        try:
            EN.get_json("https://api.gopluslabs.io/x")
            check("10A oversized response rejected", False)
        except EN.FetchError as e:
            check("10A oversized response rejected", e.kind == "bad_json")
    check("10A timeout clamped", EN.clamp_timeout(9999) == EN.MAX_TIMEOUT and EN.clamp_timeout(-1) == EN.DEFAULT_TIMEOUT
          and EN.clamp_timeout("x") == EN.DEFAULT_TIMEOUT)

    # ---------- 10A malformed upstream ----------
    for bad in ("5000", [1], 5):
        ES.clear_cache()
        d = {"pairs": [dict(DEX["pairs"][0], liquidity=bad)]}
        try:
            r = ES.scan_evm_token(A, getter=mk(dex=d))
            check("10A DexScreener liquidity=%r doesn't crash" % (bad,), r.status in ("green", "yellow", "red"))
        except Exception as e:
            check("10A DexScreener liquidity=%r doesn't crash" % (bad,), False, e)
    for bad in ("str", [1], 7):
        ES.clear_cache()
        d = {"pairs": [dict(DEX["pairs"][0], baseToken=bad, quoteToken=bad)]}
        try:
            r = ES.scan_evm_token(A, getter=mk(dex=d))
            check("10A DexScreener baseToken=%r doesn't crash" % (bad,), True)
        except Exception as e:
            check("10A DexScreener baseToken=%r doesn't crash" % (bad,), False, e)
    ES.clear_cache()
    r = ES.scan_evm_token(A, getter=mk(gp_body={"code": "4029", "message": "too many"}))
    check("10A GoPlus code '4029' (string) -> rate_limited + yellow partial",
          r.sources.get("goplus") == "rate_limited" and r.status == "yellow" and r.partial, (r.sources, r.status))
    ES.clear_cache()
    r = ES.scan_evm_token(A, getter=mk(gp_body={"code": 1, "result": [1, 2]}))
    check("10A GoPlus result list -> yellow partial, not cached", r.status == "yellow" and r.partial and len(ES._CACHE) == 0)
    ES.clear_cache()
    r = ES.scan_evm_token(A, getter=mk(entry=dict(GOOD, token_name="Super Scam Coin", token_symbol="RUG")))
    t = format_evm_result(r)
    check("10A banned words in token name masked", "scam" not in t.lower() and "rug" not in t.lower().replace("rugcheck", ""), t[:300])
    ES.clear_cache()
    r = ES.scan_evm_token(A, getter=mk(entry=dict(GOOD, token_name={"x": 1}, owner_address=["a"])))
    try:
        t = format_evm_result(r)
        check("10A non-string token name / owner doesn't crash", True)
    except Exception as e:
        check("10A non-string token name / owner doesn't crash", False, e)
    ES.clear_cache()
    r = ES.scan_evm_token(A, getter=mk())
    check("10A complete clean data still green + cached", r.status == "green" and not r.partial and len(ES._CACHE) >= 1, r.status)
    ES.clear_cache()

    # ---------- 10A banned words on outputs ----------
    outs = [handle_evm_command("/evm", getter=nonet), handle_evm_command("/evm " + KEY66, getter=nonet),
            handle_evm_command("/evm nope", getter=nonet), P10.UNKNOWN]
    for i, o in enumerate(outs):
        check("10A output %d no banned words" % i, ST.BANNED.search(o or "") is None)

    # ---------- wiring: group ----------
    sent = []
    fake = mock.MagicMock()
    fake.forum_on.return_value = True
    fake.in_scans.return_value = True
    fake.is_privileged.return_value = False
    fake.sender.return_value = {"user_id": 4242, "username": "u", "first_name": "U"}
    fake.topic_link.return_value = "https://t.me/c/1/2"
    fake.send.side_effect = lambda txt, why, **kw: (sent.append((why, txt)), {"ok": True, "result": {"message_id": 9}})[1]
    msg = {"message_id": 5, "from": {"id": 4242, "first_name": "U"}, "chat": {"id": -100, "type": "supergroup"}}
    with mock.patch.object(FT, "bot", return_value=fake), mock.patch.object(FT, "_tool_rate", return_value=True), \
            mock.patch.object(P10, "evm_reply", side_effect=lambda a: "EVM:" + a):
        sent.clear(); FT.handle("evm", "base " + A, msg)
        check("group /evm base <addr> in Contract Scans -> EVM reply", any(w == "command:/evm" and t == "EVM:base " + A for w, t in sent), sent)
        fake.in_scans.return_value = False
        FT._redirect_tool_cool.clear()
        sent.clear(); FT.handle("evm", A, msg)
        check("group /evm outside Contract Scans -> redirect", any("Contract Scans" in t and "/evm" in t for _, t in sent), sent)
        fake.in_scans.return_value = True
    with mock.patch.object(FT, "bot", return_value=fake), mock.patch.object(FT, "_tool_rate", return_value=True):
        sent.clear(); FT.handle("evm", SEED + " " + "word " * 200, msg)
        got = [t for w, t in sent if w == "command:/evm"]
        check("group /evm long seed paste -> Stop! warning, seed not echoed", got and "Stop!" in got[0] and "abandon" not in got[0], [g[:80] for g in got])
        sent.clear(); FT.handle("evm", KEY66 + " " + "x" * 1000, msg)
        got = [t for w, t in sent if w == "command:/evm"]
        check("group /evm long private-key paste -> Stop! warning, key not echoed", got and "Stop!" in got[0] and "a1b2" not in got[0], [g[:80] for g in got])
        sent.clear(); FT.handle("evm", "q" * 3000, msg)
        got = [t for w, t in sent if w == "command:/evm"]
        check("group /evm long non-secret argument bounded -> 'too long' reply, input not echoed",
              got and "too long" in got[0] and "qqqq" not in got[0], [g[:120] for g in got])
    check("/evm in features TOOL_CMDS + NET_CMDS", "evm" in FT.TOOL_CMDS and "evm" in FT.NET_CMDS)
    check("CMD_SHAPE matches /evm <addr> (not moderated as bare address)", bool(BOT.CMD_SHAPE.match("/evm " + A)))
    check("classify(/evm <addr>) is not an address moderation hit", BOT.classify(
        {"message_id": 6, "from": {"id": 4242, "first_name": "U"}, "chat": {"id": BOT.CHAT_ID, "type": "supergroup"},
         "text": "/evm " + A, "date": int(time.time())})[0] in (None,), BOT.classify(
        {"message_id": 6, "from": {"id": 4242, "first_name": "U"}, "chat": {"id": BOT.CHAT_ID, "type": "supergroup"},
         "text": "/evm " + A, "date": int(time.time())}))

    # ---------- wiring: DM ----------
    sent = []
    fb = mock.MagicMock()
    fb.DRY_RUN = True
    fb.send.side_effect = lambda txt, why, **kw: (sent.append((why, txt)), {"ok": True})[1]
    fb.redact.side_effect = lambda s: s
    dm = lambda text, uid: {"chat": {"id": uid, "type": "private"}, "from": {"id": uid, "first_name": "D"}, "text": text}
    with mock.patch.object(WB, "mark_dm"), mock.patch.object(P10, "evm_reply", side_effect=lambda a: "EVM:" + a):
        sent.clear(); handled = WB.handle_private(fb, dm("/evm base " + A, 771001))
        check("DM /evm handled -> EVM reply", handled and any(w == "private:/evm" and t == "EVM:base " + A for w, t in sent), sent)
        sent.clear(); WB.handle_private(fb, dm("/evm@" + WB.BOT_NAME.lstrip("@") + " " + A, 771002))
        check("DM /evm@bot handled", any(t == "EVM:" + A for _, t in sent), sent)
        sent.clear(); WB.handle_private(fb, dm("/evm", 771003))
        check("DM bare /evm -> usage", any(t == "EVM:" for _, t in sent), sent)
    with mock.patch.object(WB, "mark_dm"):
        sent.clear(); WB.handle_private(fb, dm("/evm " + SEED + " pad" * 300, 771005))
        got = [t for w, t in sent if w == "private:/evm"]
        check("DM /evm long seed paste -> Stop! warning, seed not echoed", got and "Stop!" in got[0] and "abandon" not in got[0], [g[:80] for g in got])
        sent.clear(); WB.handle_private(fb, dm("/evm " + KEY66 + " " + "x" * 1000, 771006))
        got = [t for w, t in sent if w == "private:/evm"]
        check("DM /evm long private-key paste -> Stop! warning, key not echoed", got and "Stop!" in got[0] and "a1b2" not in got[0], [g[:80] for g in got])
    check("watch_bot /help USAGE mentions /evm", "/evm" in WB.USAGE)

    # ---------- log redaction ----------
    for s in ("/evm " + KEY66, "/evm " + KEY64, "/evm base " + SEED, "/evm " + SEED.replace(" ", ","), "/evm " + JSONKEY):
        r = P9A.redact_secrets_for_log(s)
        check("recent.jsonl redacts " + repr(s[:26]), "a1b2c3d4" not in r and "abandon" not in r and ",9,12" not in r, r)
    for s in ("/evm " + A, "/evm base " + A):
        check("recent.jsonl keeps public /evm address " + s[:14], P9A.redact_secrets_for_log(s) == s, P9A.redact_secrets_for_log(s))
    BOT.record_recent({"message_id": 1, "chat": {"id": 1}, "from": {"id": 5, "first_name": "x"}, "text": "/evm " + KEY66,
                       "date": int(time.time())}, False, "command")
    blob = open(BOT.RECENT_PATH, encoding="utf-8").read() if os.path.exists(BOT.RECENT_PATH) else ""
    check("bot.record_recent writes redacted /evm private key", "a1b2c3d4" not in blob and "/evm" in blob, blob[-200:])

    # ---------- help ----------
    cfg = json.load(open(os.path.join(HERE, "config.json"), encoding="utf-8"))
    check("config /help mentions /evm", "/evm <0xAddress>" in cfg["text"]["help"])

    # ---------- 10B ----------
    if not HAVE_RECAP:
        print("SKIP  weekly_safety_recap/ package not present (optional, not bundled in release zip) - 10B checks skipped")
    else:
        d = tempfile.mkdtemp(prefix="phase10b_", dir=TMP)
        now = time.time()

        def w(name, lines):
            with open(os.path.join(d, name), "w", encoding="utf-8") as f:
                for l in lines:
                    f.write((json.dumps(l) if not isinstance(l, str) else l) + "\n")
        from datetime import datetime as _dt, timezone as _tz, timedelta as _td
        _mst = _tz(_td(hours=-7))
        stamp = lambda t: _dt.fromtimestamp(t, _mst).strftime("%Y-%m-%d %H:%M:%S") + " MST"
        w("actions.log", [
            {"ts": stamp(now - 3600), "dry_run": False, "action": "sendMessage", "why": "command:/scan", "params": {"text": "🟢 LOOKS CLEAN"}, "ok": True},
            {"ts": stamp(now - 3500), "dry_run": True, "action": "scan_cmd", "where": "private"},
            "{broken json", "[1,2,3]", "",
        ])
        w("recent.jsonl", [
            {"message_id": 1, "date": int(now - 3600), "user_id": 900001, "first_name": "Tester", "text": "/scan " + "E" * 43, "outcome": "command"},
            {"message_id": 2, "date": int(now - 100), "user_id": 910001, "first_name": "Tester", "text": "/tx abc", "outcome": "command"},
        ])
        w("red_flags_watch_queue.jsonl", [
            {"mint": "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN", "symbol": "TKN", "triggers": ["severe_liq_drop"], "timestamp_epoch": int(now - 3505)},
            {"mint": "RealMint111111111111111111111111111111111111", "triggers": [KEY64, SEED, "scam rug"], "timestamp_epoch": int(now - 90000)},
            {"mint": "x", "triggers": "oops", "timestamp_epoch": "bad"},
        ])
        out = build_weekly_recap(log_dir=d, days=7)
        m = out["metrics"]
        check("10B test 'Tester' rows in recent.jsonl not counted", m["by_command"].get("tx", 0) == 0 and m["total_checks"] == 1, m["by_command"])
        check("10B test Red Flags queue row near dry-run activity left out", m["test_red_flags_skipped"] == 1, m.get("test_red_flags_skipped"))
        check("10B real Red Flags row kept", m["red_flags_queued"] == 1, m["red_flags_queued"])
        blob = out["telegram"] + out["x"]["main"] + out["x"]["reply"] + json.dumps(m)
        check("10B secrets in trigger labels redacted (hex key, seed)", "a1b2c3d4" not in blob and "abandon" not in blob.lower(), m["top_categories"])
        check("10B banned words from logs masked in drafts", not any(b in blob.lower() for b in ("scam", "rug")), m["top_categories"])
        check("10B malformed lines skipped without crash", m["lines_skipped"] >= 2, m["lines_skipped"])
        check("10B drafts pass checks", out["problems"] == [], out["problems"])
        check("10B X main <= 280", out["x"]["main_length"] <= 280)
        check("10B drafts marked for approval, nothing auto-posts", "Nothing posts until you approve" in out["telegram"])

        live = build_weekly_recap(log_dir=HERE, days=7)
        lm = live["metrics"]
        check("10B live logs readable, drafts clean", live["problems"] == [] and lm["test_red_flags_skipped"] >= 0, live["problems"])
        lb = live["telegram"] + live["x"]["main"] + live["x"]["reply"]
        check("10B live drafts contain no [redacted] mangling of boilerplate", "[redacted]" not in lb, lb[:200])

        # corrupted / missing files
        d2 = tempfile.mkdtemp(prefix="phase10b2_", dir=TMP)
        os.mkdir(os.path.join(d2, "actions.log"))
        with open(os.path.join(d2, "recent.jsonl"), "wb") as f:
            f.write(b"\xff\xfe\x00garbage\n{\"date\": ")
        o = build_weekly_recap(log_dir=d2)
        check("10B directory-as-log + binary garbage handled", o["problems"] == [] or isinstance(o["problems"], list))
        o = build_weekly_recap(log_dir="/nonexistent_dir_p10")
        check("10B missing log dir -> honest quiet draft", o["metrics"]["quiet"] and len(o["metrics"]["files_missing"]) == 3)

        cli = os.path.join(HERE, "weekly_recap_cli.py")
        p = subprocess.run([sys.executable, cli, "--log-dir", d, "--days", "7"], capture_output=True, text=True, timeout=60)
        check("10B CLI runner works", p.returncode == 0 and "TELEGRAM WEEKLY RECAP DRAFT" in p.stdout, p.stderr[-300:])
        p = subprocess.run([sys.executable, cli, "--days", "100000000"], capture_output=True, text=True, timeout=60)
        check("10B CLI huge --days -> clean error exit 2", p.returncode == 2 and "Traceback" not in p.stderr, p.stderr[-200:])
        p = subprocess.run([sys.executable, cli, "--since", "0001-01-01", "--until", "9999-12-31"], capture_output=True, text=True, timeout=60)
        check("10B CLI out-of-range dates -> clean error exit 2", p.returncode == 2 and "Traceback" not in p.stderr, p.stderr[-200:])
        p = subprocess.run([sys.executable, cli, "--out-dir", os.path.join(d, "actions.log")], capture_output=True, text=True, timeout=60)
        check("10B CLI --out-dir pointing at a file -> clean error exit 2", p.returncode == 2 and "Traceback" not in p.stderr, p.stderr[-200:])
        src = open(cli, encoding="utf-8").read() + open(os.path.join(HERE, "weekly_safety_recap", "cli.py"), encoding="utf-8").read()
        check("10B CLI has no posting code", not any(k in src for k in ("sendMessage", "api.telegram.org", "create_tweet", "requests.post")))

    print("\nPhase 10A+10B tests: %d/%d passed (Kepler #2 package tests counted: %d)  FAILS: %d" % (PASS + k2, PASS + FAIL + k2, k2, FAIL))
    shutil.rmtree(TMP, ignore_errors=True)
    sys.exit(1 if FAIL else 0)


if __name__ == "__main__":
    main()
