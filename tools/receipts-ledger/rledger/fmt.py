"""Label-safe Telegram text for /ledger and /receipts.
Rules: callers named WITHOUT @, contract addresses truncated, no buy / DEX / chart links, NFA footer, plain text (no parse_mode)."""
import datetime
import re

from . import scoring as S

PT = datetime.timezone(datetime.timedelta(hours=-7))
NFA = "Paper receipts from saved public posts and pool data, not financial advice. NFA. DYOR."
MAX_LEN = 3900
BANNED_HOSTS = ("dexscreener", "pump.fun", "birdeye", "photon", "bullx", "gmgn", "axiom", "jup.ag", "raydium", "dextools", "geckoterminal")
MINT_RE = re.compile(r"(?<![1-9A-HJ-NP-Za-km-z])[1-9A-HJ-NP-Za-km-z]{32,44}(?![1-9A-HJ-NP-Za-km-z])")


def short_ca(m):
    m = str(m or "")
    return (m[:6] + "\u2026" + m[-4:]) if len(m) > 12 else m


def when(ts):
    if not ts:
        return "time unknown"
    d = datetime.datetime.fromtimestamp(float(ts), PT)
    return d.strftime("%b %-d %-I:%M %p") + " PT"


def pct(v):
    if v is None:
        return "n/a"
    return ("+" if v > 0 else "") + ("%.0f%%" % v if abs(v) >= 10 else "%.1f%%" % v)


def money(v):
    if v is None:
        return "n/a"
    v = float(v)
    for div, suf in ((1e9, "B"), (1e6, "M"), (1e3, "k")):
        if abs(v) >= div:
            return "$%.1f%s" % (v / div, suf)
    return "$%.0f" % v


def tick(t):
    t = re.sub(r"[^A-Za-z0-9_.\- ]", "", str(t or "")).strip()[:16]
    return "$" + t if t else "(no ticker)"


def safe(text):
    """Final guard: strip @ tags, full contract addresses, and any buy/DEX link that slipped in."""
    text = re.sub(r"@(?=[A-Za-z0-9_])", "", text)
    text = MINT_RE.sub(lambda m: short_ca(m.group(0)), text)
    lines = [ln for ln in text.split("\n") if not any(h in ln.lower() for h in BANNED_HOSTS)]
    text = "\n".join(lines)
    if len(text) > MAX_LEN:
        text = text[:MAX_LEN - 2].rsplit("\n", 1)[0] + "\n\u2026"
    return text


def outcome_bits(r):
    bits = []
    for k, lab in (("r1", "1h"), ("r24", "24h"), ("r7", "7d")):
        if r.get(k) is not None:
            bits.append("%s %s" % (lab, pct(r[k])))
    if not bits and r.get("rl") is not None:
        bits.append("later %s" % pct(r["rl"]))
    return ", ".join(bits)


def caller_card(d):
    if d is None:
        return "\U0001F9FE Usage: /ledger handle   (example: /ledger SomeCaller)\nShows a caller's logged calls, crash rate and coordinated-push flags.\n\n" + NFA
    h = d["handle"]
    if not d.get("found"):
        return safe("\U0001F9FE CALLER LEDGER: %s\n\nNo logged calls for this account yet. The ledger only holds callers our Red Flags scans have saved "
                    "receipts for, so no record does not mean safe or unsafe.\n\n%s" % (h, NFA))
    n = d["total_calls"] or 0
    lines = ["\U0001F9FE CALLER LEDGER: %s" % h, ""]
    lines.append("\U0001F4CB Logged calls: %d token%s (%d post%s), first seen %s" % (
        n, "" if n == 1 else "s", d["total_posts"], "" if d["total_posts"] == 1 else "s", when_iso(d.get("first_seen"))))
    rate = (100.0 * d["rug_count"] / n) if n else 0
    lines.append("\U0001F4C9 Tokens they posted that crashed (down 80-90%%+ in our checks): %d of %d (%.0f%%)" % (d["rug_count"], n, rate))
    if d.get("post_crash_claims"):
        lines.append("\U0001F6A9 Gain claims posted AFTER the chart had already crashed: %d" % d["post_crash_claims"])
    avg = [(lab, d.get(k)) for k, lab in (("avg_1h_return", "1h"), ("avg_24h_return", "24h"), ("avg_7d_return", "7d")) if d.get(k) is not None]
    if avg:
        lines.append("\u23F1 Avg move after first call: " + ", ".join("%s %s" % (lab, pct(v)) for lab, v in avg))
    if d.get("coordinated_cluster_count"):
        lines.append("\U0001F91D Coordinated-push flags: in %d group burst%s (3+ accounts posting one token within 60 min)" % (
            d["coordinated_cluster_count"], "" if d["coordinated_cluster_count"] == 1 else "s"))
    rs = d.get("risk_score")
    lines.append("\u26A0\uFE0F Ledger risk score: %s/100 (%s)%s" % ("n/a" if rs is None else "%.0f" % rs, S.risk_label(rs),
                                                                     " - small sample" if n < 3 else ""))
    if d.get("receipts"):
        lines += ["", "\U0001F9FE Notable receipts:"]
        for r in d["receipts"]:
            tag = "claim after crash" if r["claim_kind"] == "post_crash_claim" else ("crashed after call" if r.get("crashed") else "call")
            mult = (" (claimed %gx)" % r["claimed_multiple"]) if r.get("claimed_multiple") else ""
            mc = (" at %s MC" % money(r["mc_at_call"])) if r.get("mc_at_call") else ""
            ob = outcome_bits(r)
            lines.append("\u2022 %s %s, %s%s: %s%s%s" % (tick(r.get("ticker")), short_ca(r["mint"]), when(r.get("posted_ts")), mc, tag, mult,
                                                     (" | " + ob) if ob else ""))
    lines += ["", "Check any token yourself with /receipts $TICKER. " + NFA]
    return safe("\n".join(lines))


def when_iso(s):
    from . import db as D
    return when(D.parse_ts(s)) if s else "n/a"


def receipts_card(d):
    if not d.get("found"):
        return safe("\U0001F9FE RECEIPTS: %s\n\nNothing logged for that token yet. Try the ticker with $ (example: /receipts $alivo) "
                    "or the full contract address.\n\n%s" % (str(d.get("query"))[:24], NFA))
    t = d["token"]
    lines = ["\U0001F9FE RECEIPTS: %s  (CA %s)" % (tick(d.get("ticker")), short_ca(d["mint"])), ""]
    if d.get("other_matches"):
        lines.append("(%d other token%s share this ticker; showing the most-called one. Use the CA to pick another.)" % (
            d["other_matches"], "" if d["other_matches"] == 1 else "s"))
    tl = []
    from . import db as D
    if t.get("launched_at"):
        tl.append("\U0001F680 Launched %s" % when(D.parse_ts(t["launched_at"])))
    if t.get("peak_mc"):
        tl.append("\U0001F4C8 Peak about %s MC%s" % (money(t["peak_mc"]), (" at " + when(D.parse_ts(t["peak_at"]))) if t.get("peak_at") else ""))
    if t.get("crash_at"):
        drop = t.get("crash_drop_pct")
        tl.append("\U0001F4A5 Crashed %s%s" % (when(D.parse_ts(t["crash_at"])), (" (%s)" % pct(-abs(float(drop)))) if drop is not None else ""))
    elif t.get("seen_down_pct") is not None and t["seen_down_pct"] <= -90:
        tl.append("\U0001F4A5 Seen down %s in a saved check" % pct(t["seen_down_pct"]))
    if t.get("redflag_posted_at"):
        tl.append("\U0001F6A9 Costco Cat Red Flag posted %s" % when(D.parse_ts(t["redflag_posted_at"])))
    if tl:
        lines += ["\u23F3 Timeline:"] + tl + [""]
    lines.append("\U0001F4CB %d logged post%s from %d account%s" % (d["total_posts"], "" if d["total_posts"] == 1 else "s",
                                                                   d["callers"], "" if d["callers"] == 1 else "s"))
    if d.get("post_crash_claims"):
        lines.append("\U0001F6A9 %d gain claim%s posted after the crash" % (d["post_crash_claims"], "" if d["post_crash_claims"] == 1 else "s"))
    for c in d.get("clusters") or []:
        lines.append("\U0001F91D Coordinated push: %s (%s)" % (c.get("notes") or "", when(D.parse_ts(c.get("window_start")))))
    if d.get("first_calls"):
        lines += ["", "\U0001F5E3 Callers (first post each):"]
        for c in d["first_calls"]:
            tag = " - claim after crash" if c["claim_kind"] == "post_crash_claim" else ""
            mult = (" claimed %gx" % c["claimed_multiple"]) if c.get("claimed_multiple") else ""
            ob = outcome_bits(c)
            lines.append("\u2022 %s, %s%s%s%s" % (c["caller_handle"], when(c.get("posted_ts")), mult, tag, (" | " + ob) if ob else ""))
        if d["callers"] > len(d["first_calls"]):
            lines.append("\u2026 and %d more" % (d["callers"] - len(d["first_calls"])))
    lines += ["", "See any caller's record with /ledger handle. " + NFA]
    return safe("\n".join(lines))


def leaderboard_text(rows, title="Highest-risk callers in the ledger"):
    lines = ["\U0001F9FE " + title, ""]
    for i, r in enumerate(rows, 1):
        lines.append("%d. %s - risk %s, %d/%d crashed, %d post-crash claims" % (
            i, r["handle"], "n/a" if r["risk_score"] is None else "%.0f" % r["risk_score"], r["rug_count"], r["total_calls"], r["post_crash_claims"]))
    lines += ["", NFA]
    return safe("\n".join(lines))


def receipts_of_day_text(d):
    """Label-safe daily summary for Telegram or X."""
    d = d or {}
    window = d.get("window") or "all"
    scope = "calls logged in the last 24 hours" if window == "24h" else "the full saved ledger (no calls in the last 24 hours)"
    lines = ["\U0001F9FE RECEIPTS OF THE DAY", "", "Scope: %s." % scope, ""]
    lines.append("\U0001F501 Top repeat callers:" + (" (full ledger)" if (d.get("repeat_scope") == "all" and window == "24h") else ""))
    reps = d.get("repeat_callers") or []
    if not reps:
        lines.append("\u2022 None logged.")
    for i, r in enumerate(reps, 1):
        risk = "n/a" if r.get("risk_score") is None else "%.0f" % r["risk_score"]
        lines.append("%d. %s - %d tokens, %d/%d crashed, risk %s" % (
            i, r.get("handle"), r.get("tokens") or 0, r.get("rug_count") or 0, r.get("total_calls") or r.get("tokens") or 0, risk))
    lines += ["", "\U0001F4C9 Worst 24h-7d crash rates:"]
    worst = d.get("worst_crash_rates") or []
    if not worst:
        lines.append("\u2022 None scored yet.")
    for i, r in enumerate(worst, 1):
        lines.append("%d. %s - %.0f%% crashed (%d/%d), 24h %s, 7d %s" % (
            i, r.get("handle"), r.get("crash_rate") or 0, r.get("rug_count") or 0, r.get("total_calls") or 0,
            pct(r.get("avg_24h_return")), pct(r.get("avg_7d_return"))))
    lines += ["", "\U0001F91D Biggest coordinated-push clusters:"]
    clusters = d.get("clusters") or []
    if not clusters:
        lines.append("\u2022 None logged.")
    for i, c in enumerate(clusters, 1):
        lines.append("%d. %s %s - %d accounts%s" % (
            i, tick(c.get("ticker")), short_ca(c.get("mint")), c.get("caller_count") or 0,
            (" (%s)" % when(D_parse(c.get("window_start")))) if c.get("window_start") else ""))
    lines += ["", "Check a caller with /ledger handle, a token with /receipts $TICKER, or the board with /leaderboard.", NFA]
    return safe("\n".join(lines))


def D_parse(s):
    from . import db as D
    return D.parse_ts(s)
