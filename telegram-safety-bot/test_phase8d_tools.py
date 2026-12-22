#!/usr/bin/env python3
"""Unit tests for Phase 8 Wave 8D: Safety Lab Deep Report (deep_report.py + HTML template + CLI + /report)."""
import json
import os
import re
import subprocess
import sys
import tempfile
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import bot
import deep_report as DR
import features
import phase8b_tools as E8B
import safety_tools as ST
import watch_bot as WB

PASS = 0
FAIL = 0
BANNED_RE = re.compile(r"(?i)\b(scam\w*|rug|rugs|rugged|rugpull\w*|fraud\w*|paid shill\w*|avoid\w*)\b")
BONK = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"
CCAT = "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH"


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
    else:
        FAIL += 1
        print("FAIL:", name, detail)


def visible(html_text):
    return re.sub(r"(?s)<style>.*?</style>", "", html_text or "")


def runners_from(table):
    out = []
    for key, title, _ in DR.SECTIONS:
        val = table.get(key)
        def mk(v):
            def run(mint):
                if isinstance(v, Exception):
                    raise v
                return dict(v)
            return run
        out.append((key, title, mk(val)))
    return out


def ok_text(verdict, plain="Looks fine."):
    return {"text": "Tool · $X\n" + verdict + "\n\nPlain English: " + plain + "\n\n── Technical Details ──\n• detail", "ok": True}


def run_tests():
    tmp = tempfile.TemporaryDirectory()
    orig_cache = ST.CACHE_PATH
    ST.CACHE_PATH = os.path.join(tmp.name, "cache.json")
    try:
        # ---------- classification ----------
        check("classify green -> checked", DR.classify("X\n🟢 Good news on the quick trace") == DR.CHECKED)
        check("classify red flag -> needs a look", DR.classify("X\n🚩 4 red flags:") == DR.LOOK)
        check("classify warning -> noted", DR.classify("X\n⚠️ Heads up: creator launched 10 coins") == DR.NOTED)
        check("classify unavailable -> couldn't be read", DR.classify("X\nCouldn't load data right now. Try again.") == DR.UNREAD)
        check("classify ok False -> couldn't be read", DR.classify("🟢 fine", ok=False) == DR.UNREAD)
        check("classify ignores technical legend icons",
              DR.classify("👀 Early Buyers\n🟡 Verdict: SMALL SAMPLE\n\nPlain English: small sample\n\n── Technical Details ──\n• 🔴 Exited Fully: 0") == DR.NOTED)
        check("classify ignores 'unavailable' in technical details",
              DR.classify("🌐 Socials\n🟡 Verdict: MIXED\n\nPlain English: review\n\n── Technical Details ──\n• metadata unavailable right now") == DR.NOTED)
        check("classify unknown -> noted (never green)", DR.classify("Tool\nSomething happened") == DR.NOTED)

        # ---------- banned words ----------
        c = DR.clean_text("This is a scam rug fraud, avoid it. See rugcheck.xyz/tokens/abc and RugCheck.")
        check("clean_text removes banned words", BANNED_RE.search(c.replace("rugcheck.xyz", "").replace("RugCheck", "")) is None, c)
        check("clean_text keeps RugCheck source name", "rugcheck.xyz" in c and "RugCheck" in c)

        # ---------- all-good report ----------
        good = {k: ok_text("🟢 Looks smooth") for k, _, _ in DR.SECTIONS}
        good["scan"].update({"score": 92, "band": "Strong Safety Signals", "symbol": "GOOD"})
        rep = DR.build_deep_report(BONK, runners=runners_from(good))
        check("all-good report ok", rep["ok"] is True)
        check("all-good verdict is ok level", rep["level"] == "ok", rep["level"])
        check("all-good counts 10 checked", rep["counts"][DR.CHECKED] == 10, rep["counts"])
        html_good = DR.render_html(rep)
        check("html has no leftover placeholders", "{{" not in html_good)
        check("html has print CSS", "@media print" in html_good)
        check("html has 10 sections", html_good.count('<section class="check">') == 10)
        summ = DR.format_summary(rep)
        check("summary plain english first", "Plain English:" in summ and summ.index("Plain English:") < summ.index("Technical Breakdown"))
        check("summary PT timestamp", "PT" in rep["generated_at"])
        check("summary <= 4096", len(summ) <= 4096)

        # ---------- warning report ----------
        warn = dict(good)
        warn["check"] = ok_text("🚩 4 red flags:")
        warn["dev"] = ok_text("⚠️ Heads up: serial launcher")
        warn["bundle"] = ok_text("🔴 Careful! bundled launch")
        rep_w = DR.build_deep_report(BONK, runners=runners_from(warn))
        check("warning report -> look level", rep_w["level"] == "look", rep_w["level"])
        check("warning report counts needs a look", rep_w["counts"][DR.LOOK] == 2, rep_w["counts"])

        # ---------- zero coverage: never green, never cached ----------
        dead = {k: {"text": "Couldn't load data right now.", "ok": False} for k, _, _ in DR.SECTIONS}
        rep_d = DR.build_deep_report(BONK, runners=runners_from(dead))
        check("zero coverage -> ok False", rep_d["ok"] is False)
        check("zero coverage -> unread level", rep_d["level"] == "unread")
        check("zero coverage verdict not green", "✅" not in rep_d["verdict_title"] and rep_d["level"] != "ok")
        check("zero coverage says NOT a clean result", "NOT a clean result" in rep_d["plain"])
        check("zero coverage all sections unread", rep_d["counts"][DR.UNREAD] == 10)
        crashed = {k: RuntimeError("boom") for k, _, _ in DR.SECTIONS}
        rep_c = DR.build_deep_report(BONK, runners=runners_from(crashed))
        check("all sections raising -> ok False", rep_c["ok"] is False and rep_c["level"] == "unread")

        if os.path.exists(ST.CACHE_PATH):
            os.remove(ST.CACHE_PATH)
        with mock.patch.object(DR, "_build_uncached", return_value=dict(rep_d)):
            DR.build_deep_report(BONK)
        check("ok False deep report not cached", ("deepreport:" + BONK) not in ST._cache_load())
        with mock.patch.object(DR, "_build_uncached", return_value=dict(rep)):
            DR.build_deep_report(BONK)
        check("ok True deep report cached", ("deepreport:" + BONK) in ST._cache_load())

        # partial: some unread -> says not counted as safe
        part = dict(good)
        part["early"] = {"text": "Couldn't read this check right now.", "ok": False}
        rep_p = DR.build_deep_report(BONK, runners=runners_from(part))
        check("partial unread noted in plain text", "couldn't be read" in rep_p["plain"], rep_p["plain"])
        check("partial unread counted", rep_p["counts"][DR.UNREAD] == 1)

        # ---------- official CCAT protection ----------
        bad_ccat = {k: ok_text("🚩 Careful! warning") for k, _, _ in DR.SECTIONS}
        bad_ccat["scan"].update({"score": 100, "band": "Strong Safety Signals", "symbol": "CCAT"})
        rep_o = DR.build_deep_report(CCAT, runners=runners_from(bad_ccat))
        check("official CCAT -> official level", rep_o["level"] == "official")
        check("official CCAT never 'needs a look'", rep_o["counts"][DR.LOOK] == 0, rep_o["counts"])
        check("official CCAT symbol", rep_o["symbol"] == "CCAT")
        check("resolve $CCAT -> official CA", DR.resolve_target("$CCAT")[0] == CCAT)
        check("resolve official CA -> official CA", DR.resolve_target(CCAT)[0] == CCAT)

        # ---------- input handling ----------
        txt, path, rep_u = DR.report_full("")
        check("empty input -> usage", "/report <CA or $TICKER>" in txt and path is None and rep_u is None)
        txt, path, _ = DR.report_full("0x1234567890123456789012345678901234567890")
        check("EVM address -> Solana-only note", "Solana" in txt and path is None)
        with mock.patch.object(ST, "resolve", return_value=(None, "Couldn't find a Solana token for ZZZ.")):
            txt, path, _ = DR.report_full("ZZZ")
            check("unknown ticker -> error text", "Couldn't find" in txt and path is None)

        # zero coverage through report_full: no HTML file saved
        with mock.patch.object(DR, "resolve_target", return_value=(BONK, None, None)), \
             mock.patch.object(DR, "build_deep_report", return_value=dict(rep_d)):
            out = os.path.join(tmp.name, "zero.html")
            txt, path, _ = DR.report_full(BONK, out_path=out)
            check("zero coverage saves no HTML file", path is None and not os.path.exists(out))

        # HTML escaping
        evil = dict(good)
        evil["dev"] = {"text": "Dev\n🟢 ok\n<script>alert(1)</script>", "ok": True}
        rep_e = DR.build_deep_report(BONK, runners=runners_from(evil))
        check("html escapes tool text", "<script>alert(1)</script>" not in DR.render_html(rep_e))

        # ---------- save + CLI ----------
        out = os.path.join(tmp.name, "cli.html")
        with mock.patch.object(DR, "report_full", wraps=DR.report_full):
            p = DR.save_report(rep, out)
        check("save_report writes HTML", os.path.exists(p) and os.path.getsize(p) > 5000)
        cli = subprocess.run([sys.executable, os.path.join(HERE, "deep_report.py"), "--help"], cwd=HERE, capture_output=True, text=True, timeout=30)
        check("CLI --help exits 0", cli.returncode == 0 and "--out" in cli.stdout)

        # ---------- /early regression fix ----------
        check("safety_tools._tx_deltas exists (/early fix)", hasattr(ST, "_tx_deltas"))
        if hasattr(ST, "_tx_deltas"):
            tx = {"meta": {"preTokenBalances": [{"mint": BONK, "owner": "W1", "uiTokenAmount": {"amount": "5"}}],
                           "postTokenBalances": [{"mint": BONK, "owner": "W1", "uiTokenAmount": {"amount": "25"}}]}}
            check("_tx_deltas computes owner delta", E8B.ST._tx_deltas(tx, BONK).get("W1") == 20)

        # ---------- wiring ----------
        check("CMD_SHAPE matches /report", bool(bot.CMD_SHAPE.match("/report " + BONK)))
        check("CMD_SHAPE matches /report ticker", bool(bot.CMD_SHAPE.match("/report $CCAT")))
        check("features.NET_CMDS has report", "report" in features.NET_CMDS)
        check("features.TOOL_CMDS has report", "report" in features.TOOL_CMDS)
        check("bot.send_document exists", hasattr(bot, "send_document"))
        check("safety_tools.report_full exists", hasattr(ST, "report_full"))
        with open(os.path.join(HERE, "watch_bot.py"), encoding="utf-8") as f:
            wb_src = f.read()
        check("watch_bot DM handles /report", 'if cmd == "report":' in wb_src)
        check("watch_bot usage lists /report", "/report <CA or $TICKER>" in wb_src)
        with open(os.path.join(HERE, "features.py"), encoding="utf-8") as f:
            ft_src = f.read()
        check("features _run_tool handles report", 'elif cmd == "report":' in ft_src)
        cfg = json.load(open(os.path.join(HERE, "config.json"), encoding="utf-8"))
        check("config help mentions /report", "/report" in cfg["text"]["help"])
        check("config scan_redirect mentions /report", "/report" in cfg["text"]["scan_redirect"])

        # DM wiring sends summary + document
        sent = []
        fake_bot = mock.MagicMock()
        fake_bot.DRY_RUN = True
        fake_bot.send.side_effect = lambda txt, why, **kw: sent.append((why, txt))
        fake_bot.send_document.side_effect = lambda path, why, **kw: (sent.append((why, path)), {"ok": True})[1]
        fake_bot.redact.side_effect = lambda s: s
        sample_html = os.path.join(tmp.name, "sample.html")
        DR.save_report(rep, sample_html)
        with mock.patch.object(WB, "mark_dm"), mock.patch.object(WB, "_rate_ok", return_value=True), \
             mock.patch.object(ST, "report_full", return_value=(summ, sample_html, rep)):
            handled = WB.handle_private(fake_bot, {"chat": {"id": 555, "type": "private"}, "from": {"id": 555}, "text": "/report BONK"})
        check("DM /report handled", handled is True)
        check("DM /report sends summary", any(w == "private:/report" for w, _ in sent), sent)
        check("DM /report sends HTML document", any(w == "private:/report:file" for w, _ in sent), sent)

        # group wiring sends summary + document
        gsent = []
        gb = mock.MagicMock()
        gb.send.side_effect = lambda txt, why, **kw: gsent.append((why, txt))
        gb.send_document.side_effect = lambda path, why, **kw: (gsent.append((why, path)), {"ok": True})[1]
        with mock.patch.object(features, "bot", return_value=gb), \
             mock.patch.object(ST, "report_full", return_value=(summ, sample_html, rep)):
            features._run_tool("report", "BONK", 42)
        check("group /report sends summary", any(w == "command:/report" for w, _ in gsent), gsent)
        check("group /report sends HTML document", any(w == "command:/report:file" for w, _ in gsent), gsent)

        # banned words in member-facing outputs
        for name, text in (("summary good", summ), ("summary warn", DR.format_summary(rep_w)), ("summary zero", DR.format_summary(rep_d)),
                           ("html good", visible(html_good)), ("html warn", visible(DR.render_html(rep_w))), ("html official", visible(DR.render_html(rep_o)))):
            m = BANNED_RE.search(text.replace("rugcheck.xyz", "").replace("RugCheck", ""))
            check(name + ": no banned words", m is None, m.group(0) if m else "")
    finally:
        ST.CACHE_PATH = orig_cache
        tmp.cleanup()

    print("\nSUMMARY: %d/%d passed, FAILS: %d" % (PASS, PASS + FAIL, FAIL))
    sys.exit(1 if FAIL else 0)


if __name__ == "__main__":
    run_tests()
