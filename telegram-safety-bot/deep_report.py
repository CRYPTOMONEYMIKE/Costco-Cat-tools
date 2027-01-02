#!/usr/bin/env python3
"""Costco Cat ($CCAT) Phase 8 Wave 8D: Safety Lab Deep Report.

Stacks the existing safety checks for one coin into ONE shareable, print-to-PDF-ready HTML page:
  /scan (dev, copycats, Token-2022 traps, launch bundle, 0-100 score), /check, /bundle, /dev,
  /fund, /early, /hype, /socials, /exit, /fresh, plus Safety Track Record context.

Every section gets one of four labels (from the T1-D spec):
  checked          = read fine, nothing worrying showed up
  noted            = read fine, something worth knowing
  needs a look     = a warning sign
  couldn't be read = data unavailable  (never counted as safe)

Plain 13-year-old-friendly verdict at the top, technical evidence below.
Free public data only; read-only; America/Los_Angeles timestamps; official $CCAT protected.
CLI:  python3 deep_report.py <CA or $TICKER> [--out report.html] [--json]
Telegram: /report <CA or $TICKER>  (summary text + the HTML file as a document)
"""
import argparse
import datetime as dt
import html
import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import safety_tools as ST

PT_TZ = ZoneInfo("America/Los_Angeles")
CCAT_MINT = "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH"
NFA_LINE = "Not financial advice. DYOR. Not affiliated with Costco."
TEMPLATE_PATH = os.path.join(HERE, "deep_report_template.html")
REPORT_DIR = "/workspace/costco_cat_tools/deep_reports"
SECTION_TIMEOUT = 45

CHECKED, NOTED, LOOK, UNREAD = "checked", "noted", "needs a look", "couldn't be read"
LABEL_CLASS = {CHECKED: "checked", NOTED: "noted", LOOK: "look", UNREAD: "unread"}
LABEL_ICON = {CHECKED: "✅", NOTED: "🟡", LOOK: "🚩", UNREAD: "❔"}

_BANNED_RE = re.compile(r"(?i)\b(scam\w*|rug|rugs|rugged|rugpull\w*|fraud\w*|paid shill\w*|avoid\w*)\b")
_RUGCHECK_RE = re.compile(r"(?i)rugcheck(\.xyz)?")

UNREAD_PATTERNS = re.compile(
    r"(?i)(couldn't (load|find|check|read|get|run|trace|build|format)|could not (be )?(load|read)|unavailable|"
    r"try again|retry|rpc is busy|not enough data|no current top holders could be checked|couldn't be checked)"
)
LOOK_PATTERNS = re.compile(r"(🚩|🔴|🚫|\bcareful\b|\bdanger\b|can't-sell trap|possible sell trap|heads up!)", re.I)
NOTED_PATTERNS = re.compile(r"(⚠️|🟡|🟠|heads up|partial|couldn't be replayed|not every check could run)", re.I)
OK_PATTERNS = re.compile(r"(🟢|✅|good news|looks smooth|none of our red-flag checks tripped|no big early grab)", re.I)


def _pt_now_str(ts=None):
    d = dt.datetime.fromtimestamp(ts if ts is not None else time.time(), tz=PT_TZ)
    return d.strftime("%b %-d, %Y · %-I:%M %p PT")


def clean_text(text):
    """Remove banned member-facing words, keeping the RugCheck source name intact."""
    s = str(text or "")
    holds = []

    def _hold(m):
        holds.append(m.group(0))
        return "\x00%d\x00" % (len(holds) - 1)

    s = _RUGCHECK_RE.sub(_hold, s)
    s = _BANNED_RE.sub("high-risk", s)
    for i, h in enumerate(holds):
        s = s.replace("\x00%d\x00" % i, h)
    return s


def _headline(text):
    """The tool's own verdict/plain-English lines (first ~6 non-empty lines), where its verdict icon lives."""
    out = []
    for l in str(text or "").splitlines():
        l = l.strip()
        if not l:
            continue
        if l.startswith("──") or l.lower().startswith("details:") or l.lower().startswith("technical"):
            break
        out.append(l)
        if len(out) >= 6:
            break
    return "\n".join(out)


def classify(text, ok=True, mint=None):
    """Map one tool's report to a Deep Report label using its verdict lines. Conservative: unknown -> noted."""
    t = str(text or "")
    if not ok or not t.strip():
        return UNREAD
    head = _headline(t)
    if LOOK_PATTERNS.search(head):
        return LOOK
    if UNREAD_PATTERNS.search(head):
        return UNREAD
    if NOTED_PATTERNS.search(head):
        return NOTED
    # full code audit (Jan 1 2027): the official shortcut only for the real scanned $CCAT mint, after warnings
    if mint == ST.CA and ("OFFICIAL $CCAT" in head.upper() or "official costco cat" in head.lower()):
        return CHECKED
    if OK_PATTERNS.search(head):
        return CHECKED
    return NOTED


def _plain_line(text):
    """Pick the plain-English sentence(s) from a tool report for the section summary."""
    lines = [l.strip() for l in str(text or "").splitlines() if l.strip()]
    for l in lines:
        if l.lower().startswith("plain english:"):
            return l.split(":", 1)[1].strip()
    for l in lines:
        if "plain-english take:" in l.lower():
            return l.split(":", 1)[1].strip()
    skip = re.compile(r"(^(CA:|usage:|──|•|🔎|💰|🔗|⚠️ checked|checked )|details:|^\d+\.)", re.I)
    for l in lines[1:]:
        if skip.search(l) or "usage:" in l.lower():
            continue
        if len(l) > 12:
            return l
    return lines[0] if lines else ""


# ---------------------------------------------------------------- section runners
def _run_scan(mint):
    data = ST.scan_info(mint)
    scored = ST.scan_score(data)
    txt = ST.format_scan_report(data, scored=scored)
    readable = any(data.get(k) for k in ("dev", "twins", "traps", "bundle", "dex"))
    return {"text": txt, "ok": readable, "score": scored.get("score"), "band": scored.get("band_label"),
            "plain": scored.get("plain_verdict"), "band_icon": scored.get("band_icon"),
            "symbol": (data.get("dev") or {}).get("symbol") or (data.get("bundle") or {}).get("symbol")}


def _run_check(mint):
    import features
    t, mk, at, _ = features.scan(mint)
    txt = features.check_text(t, mk, at)
    ok = bool(mk) or bool(((t or {}).get("data") or {}).get("rugcheck"))
    return {"text": txt, "ok": ok}


def _run_bundle(mint):
    d = ST.bundle_info(mint)
    icon, _ = ST.bundle_verdict(d)
    txt = ST.bundle_reply(mint)
    return {"text": txt, "ok": icon != "❓"}


def _run_dev(mint):
    d = ST.dev_info(mint)
    icon, _ = ST.dev_verdict(d)
    return {"text": ST.dev_reply(mint), "ok": icon != "❓"}


def _run_fund(mint):
    import phase7_tools
    info = phase7_tools.fund_info(mint)
    return {"text": phase7_tools.format_fund_report(info), "ok": bool(info and info.get("ok")) and bool(info.get("creator"))}


def _run_early(mint):
    import phase8b_tools as E
    info = E.early_info(mint)
    return {"text": E.format_early_report(info), "ok": bool(info and info.get("ok"))}


def _run_hype(mint):
    import phase8a_tools as A
    info = A.hype_info(mint)
    return {"text": A.format_hype_report(info), "ok": bool(info and info.get("ok"))}


def _run_socials(mint):
    import phase8a_tools as A
    info = A.socials_info(mint)
    return {"text": A.format_socials_report(info), "ok": bool(info and info.get("ok"))}


def _run_exit(mint):
    import phase7c_tools as C
    info = C.exit_info(mint)
    return {"text": C.format_exit_report(info), "ok": bool(info and info.get("ok"))}


def _run_fresh(mint):
    import phase7c_tools as C
    info = C.fresh_info(mint)
    ok = bool(info and info.get("ok")) and (int(info.get("checked") or 0) > 0 or mint == CCAT_MINT)
    return {"text": C.format_fresh_report(info), "ok": ok}


SECTIONS = [
    ("scan", "🛡️ Full Safety Scan (/scan)", _run_scan),
    ("check", "🔍 Red-Flag Check (/check)", _run_check),
    ("dev", "🕵️ Dev Detective (/dev)", _run_dev),
    ("bundle", "📦 Launch Bundle X-Ray (/bundle)", _run_bundle),
    ("fund", "💸 Dev Funding Trace (/fund)", _run_fund),
    ("early", "👀 Early Buyers (/early)", _run_early),
    ("hype", "📣 Paid vs Organic Hype (/hype)", _run_hype),
    ("socials", "🌐 X Account & Website (/socials)", _run_socials),
    ("exit", "🚪 Sell & Exit Check (/exit)", _run_exit),
    ("fresh", "🐣 Fresh-Wallet Radar (/fresh)", _run_fresh),
]


def _track_context():
    try:
        import track_record as TR
        s = TR.get_track_record_summary(days=7, include_backtest=True)
        return clean_text(s.get("plain") or "")
    except Exception:
        return "Safety Track Record data isn't available right now."


def resolve_target(raw, resolver=None):
    a = (raw or "").strip()
    if not a:
        return None, None, "usage"
    tok = a.split()[0].strip()
    if tok.upper().lstrip("$") == "CCAT" or tok == CCAT_MINT:
        return CCAT_MINT, None, None
    if tok.lower().startswith("0x"):
        return None, None, "📄 The Deep Report currently covers Solana coins. For EVM coins use /scan <0x address>."
    mint, note = ST.resolve(tok, resolver)
    if not mint:
        return None, None, note or "❌ Couldn't find that token. Try the full Solana contract address."
    if not ST.valid_pubkey(mint):
        return None, None, "❌ That doesn't look like a valid Solana contract address.\nUsage: /report <CA or $TICKER>"
    return mint, note, None


def _build_uncached(mint, runners=None, note=None):
    t0 = time.time()
    runners = runners or SECTIONS
    results = {}
    ex = ThreadPoolExecutor(max_workers=6)
    futs = {key: ex.submit(fn, mint) for key, _, fn in runners}
    for key, fut in futs.items():
        try:
            results[key] = fut.result(timeout=SECTION_TIMEOUT)
        except Exception as e:
            results[key] = {"text": "Couldn't read this check right now (%s)." % type(e).__name__, "ok": False}
    ex.shutdown(wait=False, cancel_futures=True)

    sections = []
    scan_meta = {}
    for key, title, _ in runners:
        r = results.get(key) or {"text": "", "ok": False}
        txt = clean_text(r.get("text") or "")
        label = classify(txt, ok=bool(r.get("ok")), mint=mint)
        if key == "check" and label == CHECKED and "not every check could run" in txt.lower():
            label = NOTED
        if key == "scan":
            scan_meta = {k: r.get(k) for k in ("score", "band", "plain", "band_icon", "symbol")}
            if r.get("ok") and r.get("score") is not None and mint != CCAT_MINT:
                sc = r["score"]
                label = CHECKED if sc >= 80 else (NOTED if sc >= 60 else LOOK)
        sections.append({
            "key": key, "title": title, "label": label,
            "plain": clean_text(_plain_line(txt)), "text": txt,
        })

    if mint == CCAT_MINT:
        for s in sections:
            if s["label"] == LOOK:
                s["label"] = NOTED

    counts = {CHECKED: 0, NOTED: 0, LOOK: 0, UNREAD: 0}
    for s in sections:
        counts[s["label"]] += 1
    read = len(sections) - counts[UNREAD]
    ok = read > 0

    sym = scan_meta.get("symbol") or "?"
    score = scan_meta.get("score")
    if mint == CCAT_MINT:
        level, title = "official", "🛡️ Official Costco Cat ($CCAT) contract"
        plain = ("This is the official Costco Cat ($CCAT) contract address. Every check below is shown for "
                 "transparency. Always match the full CA before trusting any coin that uses the Costco Cat name.")
        sym = "CCAT"
    elif not ok:
        level, title = "unread", "❔ Couldn't read this coin right now"
        plain = ("None of our checks could load data for this coin right now, so we can't say anything about it yet. "
                 "That is NOT a clean result. Try again in a few minutes and double-check the contract address.")
    elif counts[LOOK] >= 2 or (score is not None and score < 40):
        level, title = "look", "🚩 Needs a close look"
        plain = ("%d of the %d checks we could read show warning signs. "
                 "Read each warning below before putting any money in." % (counts[LOOK], read))
    elif counts[LOOK] == 1 or counts[NOTED] >= 2 or counts[UNREAD] > 0 or (score is not None and score < 80):
        # K2 review fix: any section that couldn't be read keeps the headline at yellow, never green.
        level, title = "note", "🟡 Some things to check first"
        plain = ("Most checks ran, but a few things are worth knowing. "
                 "Look at the yellow and red sections below before deciding.")
    else:
        level, title = "ok", "✅ Few warning signs found"
        plain = ("The checks we could read didn't show big warning signs. "
                 "That is not a guarantee, so still read the details below.")
    if ok and counts[UNREAD] and mint != CCAT_MINT:
        plain += " %d check(s) couldn't be read, so they are not counted as safe." % counts[UNREAD]

    return {
        "ok": ok,
        "mint": mint,
        "symbol": sym,
        "note": note,
        "level": level,
        "verdict_title": title,
        "plain": plain,
        "score": score,
        "band": scan_meta.get("band"),
        "sections": sections,
        "counts": counts,
        "read_count": read,
        "section_count": len(sections),
        "track": _track_context(),
        "generated_at": _pt_now_str(),
        "elapsed": round(time.time() - t0, 2),
    }


def build_deep_report(mint, runners=None, note=None):
    if runners is not None:
        return _build_uncached(mint, runners=runners, note=note)
    return ST.cached("deepreport:" + mint, lambda: _build_uncached(mint, note=note))


# ---------------------------------------------------------------- rendering
def _esc(s):
    return html.escape(str(s if s is not None else ""), quote=True)


def _label_text(lab):
    return "Couldn't be read" if lab == UNREAD else lab.capitalize()


def render_html(rep):
    with open(TEMPLATE_PATH, encoding="utf-8") as fh:
        tpl = fh.read()
    counts_html = "".join(
        '<div class="count"><b>%d</b><span>%s %s</span></div>' % (rep["counts"][lab], LABEL_ICON[lab], _label_text(lab))
        for lab in (CHECKED, NOTED, LOOK, UNREAD)
    )
    secs = []
    for s in rep["sections"]:
        secs.append(
            '<section class="check">'
            '<div class="row"><h3>' + _esc(s["title"]) + '</h3>'
            '<span class="badge ' + LABEL_CLASS[s["label"]] + '">' + LABEL_ICON[s["label"]] + " " + _esc(_label_text(s["label"])) + '</span></div>'
            '<p class="plain">' + _esc(s["plain"] or "No summary available.") + '</p>'
            '<details open><summary>Technical evidence</summary><pre class="tech">' + _esc(s["text"]) + '</pre></details>'
            "</section>"
        )
    score_html = ""
    if rep.get("score") is not None:
        score_html = '<div class="score">/scan Safety Score: %d/100 · %s</div>' % (int(rep["score"]), _esc(rep.get("band") or ""))
    if rep.get("note") and rep["mint"] != CCAT_MINT:
        score_html += '<p style="margin-top:8px;color:#5d6478">ℹ️ ' + _esc(rep["note"]) + "</p>"
    sym = rep.get("symbol") or "?"
    out = tpl
    for k, v in {
        "{{TITLE}}": _esc("Costco Cat Deep Report · $" + str(sym)),
        "{{HEADING}}": _esc("$" + str(sym) + " Deep Report"),
        "{{MINT}}": _esc(rep["mint"]),
        "{{GENERATED}}": _esc(rep["generated_at"]),
        "{{READ_COUNT}}": str(rep["read_count"]),
        "{{SECTION_COUNT}}": str(rep["section_count"]),
        "{{VERDICT_CLASS}}": _esc(rep["level"]),
        "{{VERDICT_TITLE}}": _esc(rep["verdict_title"]),
        "{{PLAIN}}": _esc(rep["plain"]),
        "{{SCORE_HTML}}": score_html,
        "{{COUNTS_HTML}}": counts_html,
        "{{SECTIONS_HTML}}": "\n  ".join(secs),
        "{{TRACK_HTML}}": _esc(rep.get("track") or ""),
    }.items():
        out = out.replace(k, v)
    return out


def format_summary(rep, filename=None):
    lines = [
        "📄 Safety Lab Deep Report · $" + str(rep.get("symbol") or "?"),
        rep["verdict_title"],
        "",
        "Plain English: " + rep["plain"],
    ]
    if rep.get("score") is not None:
        lines.append("/scan Safety Score: %d/100 · %s" % (int(rep["score"]), rep.get("band") or ""))
    lines += ["", "── Checks (label per section) ──"]
    for s in rep["sections"]:
        lines.append("%s %s: %s" % (LABEL_ICON[s["label"]], s["title"], s["label"]))
    c = rep["counts"]
    lines += [
        "",
        "── Technical Breakdown ──",
        "• Read: %d of %d checks · Checked %d · Noted %d · Needs a look %d · Couldn't be read %d"
        % (rep["read_count"], rep["section_count"], c[CHECKED], c[NOTED], c[LOOK], c[UNREAD]),
        "• CA: " + rep["mint"],
    ]
    if filename:
        lines.append("• Full printable report attached (open it, then Print → Save as PDF): " + filename)
    lines += ["• Generated: " + rep["generated_at"], "", NFA_LINE]
    return clean_text("\n".join(lines))[:4000]


def save_report(rep, out_path=None):
    if not out_path:
        os.makedirs(REPORT_DIR, exist_ok=True)
        stamp = dt.datetime.now(PT_TZ).strftime("%Y%m%d_%H%M")
        safe_sym = re.sub(r"[^A-Za-z0-9]", "", str(rep.get("symbol") or "token"))[:12] or "token"
        out_path = os.path.join(REPORT_DIR, "deep_report_%s_%s_%s.html" % (safe_sym, rep["mint"][:6], stamp))
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(render_html(rep))
    return out_path


def report_full(raw, resolver=None, out_path=None, save=True):
    """Return (summary_text, html_path_or_None, report_or_None)."""
    mint, note, err = resolve_target(raw, resolver)
    if err:
        if err == "usage":
            return ("📄 Safety Lab Deep Report: one printable page that stacks /scan, /check, /dev, /bundle, /fund, "
                    "/early, /hype, /socials, /exit and /fresh for one coin.\nUsage: /report <CA or $TICKER>\n\n" + NFA_LINE), None, None
        return err, None, None
    try:
        rep = build_deep_report(mint, note=note)
    except Exception:
        return "🛡️ Couldn't build the Deep Report right now. Please try again in a minute.", None, None
    path = None
    if save and rep.get("ok"):
        try:
            path = save_report(rep, out_path)
        except Exception:
            path = None
    return format_summary(rep, os.path.basename(path) if path else None), path, rep


def report_reply(raw, resolver=None):
    txt, _, _ = report_full(raw, resolver, save=False)
    return txt


def main(argv=None):
    p = argparse.ArgumentParser(description="Costco Cat Safety Lab Deep Report (printable HTML)")
    p.add_argument("target", help="Solana CA or $TICKER")
    p.add_argument("--out", default=None, help="Output HTML path")
    p.add_argument("--json", action="store_true", dest="as_json")
    a = p.parse_args(argv)
    txt, path, rep = report_full(a.target, out_path=a.out)
    if a.as_json and rep:
        print(json.dumps(rep, indent=2, ensure_ascii=False))
    else:
        print(txt)
    if path:
        print("HTML:", path)
    return 0 if rep else 1


if __name__ == "__main__":
    sys.exit(main())
