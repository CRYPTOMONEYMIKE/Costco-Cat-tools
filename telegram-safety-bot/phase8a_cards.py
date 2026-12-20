#!/usr/bin/env python3
"""Costco Cat ($CCAT) Phase 8 Wave 8A Branded PNG Card Renderers (1200x675).

Matches the dark-navy + Costco Cat gold/emerald/amber/red visual language of scan_card.py and phase7_cards.py:
  1. render_hype_card(info, out_path)            — T3-E: "Is this hype paid?" Card (/hype)
  2. render_track_record_card(summary, out_path) — T3-A: Weekly Safety Track Record Card (/trackrecord)

Zero banned words (all text sanitized via scan_card._clean_text). Timestamps in America/Los_Angeles.
"""
from datetime import datetime
from zoneinfo import ZoneInfo
from PIL import Image, ImageDraw

import scan_card as SC

W, H = SC.W, SC.H  # 1200 x 675

BG_TOP = SC.BG
CARD_BG = SC.PANEL
CARD_BORDER = SC.BORDER
GOLD = SC.GOLD
TEXT_MAIN = SC.TEXT_MAIN
TEXT_SUB = (203, 213, 225)
TEXT_MUTED = SC.TEXT_MUTED
GREEN = SC.GREEN
AMBER = SC.AMBER
RED = SC.RED
CYAN = SC.CYAN


def _font(size, bold=False):
    return SC._font(SC.FONT_BOLD if bold else SC.FONT_REG, size)


def _pt_stamp():
    return datetime.now(ZoneInfo("America/Los_Angeles")).strftime("%b %-d, %Y · %-I:%M %p PT")


def _short(a, n=5):
    a = str(a or "")
    return f"{a[:n]}...{a[-n:]}" if len(a) > 2 * n + 3 else a


def _fmt_usd(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return "n/a"
    if v >= 1_000_000_000:
        return "$" + f"{v / 1_000_000_000:.2f}B"
    if v >= 1_000_000:
        return "$" + f"{v / 1_000_000:.2f}M"
    if v >= 1_000:
        return "$" + f"{v / 1_000:.1f}K"
    return "$" + f"{v:,.0f}"


def _wrap_lines(draw, text, font, max_w, max_lines=3):
    words = SC._clean_text(text).split()
    if not words:
        return []
    lines = []
    cur = words[0]
    for w in words[1:]:
        cand = cur + " " + w
        if draw.textlength(cand, font=font) <= max_w:
            cur = cand
        else:
            lines.append(cur)
            cur = w
            if len(lines) >= max_lines - 1:
                break
    if len(lines) < max_lines:
        lines.append(SC._fit_text(draw, cur, font, max_w))
    return lines[:max_lines]


def _base_canvas():
    img = Image.new("RGB", (W, H), BG_TOP)
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 0, W, 5], fill=GOLD)
    return img, draw


def _draw_header(draw, badge_text, badge_color, right_text=None):
    f_brand = _font(20, bold=True)
    f_pill = _font(15, bold=True)
    f_right = _font(15, bold=False)

    draw.rounded_rectangle([40, 24, 58, 46], radius=5, fill=GOLD)
    draw.text((68, 24), "COSTCO CAT ($CCAT)", font=f_brand, fill=GOLD)

    bt = SC._clean_text(badge_text)
    bw = int(draw.textlength(bt, font=f_pill)) + 26
    bx = 326
    draw.rounded_rectangle([bx, 22, bx + bw, 50], radius=14, fill=(22, 34, 56), outline=badge_color, width=2)
    draw.text((bx + 13, 27), bt, font=f_pill, fill=badge_color)

    rt = SC._clean_text(right_text or _pt_stamp())
    rw = draw.textlength(rt, font=f_right)
    draw.text((W - 40 - rw, 28), rt, font=f_right, fill=TEXT_MUTED)
    draw.line([(40, 64), (W - 40, 64)], fill=CARD_BORDER, width=1)


def _draw_footer(draw, text):
    f_foot = _font(14, bold=False)
    draw.line([(40, H - 46), (W - 40, H - 46)], fill=CARD_BORDER, width=1)
    ft = SC._fit_text(draw, SC._clean_text(text), f_foot, W - 80)
    draw.text((40, H - 34), ft, font=f_foot, fill=TEXT_MUTED)


# ==============================================================================
# 1. T3-E: "Is this hype paid?" Card (1200x675)
# ==============================================================================
def render_hype_card(info, out_path):
    """Render a 1200x675 branded 'Is this hype paid?' PNG card from phase8a_tools.hype_info() dict."""
    img, draw = _base_canvas()
    sym = SC._clean_text(info.get("symbol") or "TOKEN")
    name = SC._clean_text(info.get("name") or sym)
    chain = SC._clean_text((info.get("chain") or "solana").upper())
    ca = str(info.get("ca") or "")
    v_level = info.get("verdict_level") or "unknown"
    v_label = SC._clean_text(info.get("verdict_label") or "INCOMPLETE DATA")
    checked_at = SC._clean_text(info.get("checked_at") or _pt_stamp())

    v_color = {
        "official": GOLD,
        "paid_push": RED,
        "mixed": AMBER,
        "organic": GREEN,
        "unknown": AMBER,
    }.get(v_level, AMBER)

    _draw_header(draw, "IS THIS HYPE PAID?", GOLD, right_text=checked_at)

    f_h1 = _font(36, bold=True)
    f_sub = _font(16, bold=False)
    f_pill = _font(17, bold=True)
    f_sec = _font(15, bold=True)
    f_lbl = _font(14, bold=False)
    f_val = _font(26, bold=True)
    f_row = _font(17, bold=True)
    f_body = _font(16, bold=False)

    # Title + Verdict Pill
    title = SC._fit_text(draw, "$" + f"{sym}  ·  {name}", f_h1, 740)
    draw.text((40, 78), title, font=f_h1, fill=TEXT_MAIN)
    draw.text((40, 122), f"{chain}  ·  CA: {_short(ca, 6)}", font=f_sub, fill=TEXT_MUTED)

    vw = int(draw.textlength(v_label, font=f_pill)) + 36
    vx = W - 40 - vw
    draw.rounded_rectangle([vx, 82, vx + vw, 126], radius=20, fill=(24, 34, 54), outline=v_color, width=2)
    draw.text((vx + 18, 93), v_label, font=f_pill, fill=v_color)

    # Two side-by-side panels: Left = Paid Promotion, Right = Organic Demand
    py1, py2 = 156, 466
    lx1, lx2 = 40, 586
    draw.rounded_rectangle([lx1, py1, lx2, py2], radius=14, fill=CARD_BG, outline=CARD_BORDER, width=1)
    draw.text((lx1 + 22, py1 + 18), "PAID PROMOTION SIGNALS (DEXSCREENER)", font=f_sec, fill=AMBER)
    draw.line([(lx1 + 22, py1 + 44), (lx2 - 22, py1 + 44)], fill=CARD_BORDER, width=1)

    orders_ok = bool(info.get("orders_ok"))
    paid_prof = bool(info.get("paid_profile"))
    paid_ads = int(info.get("paid_ads_count") or 0)
    boosts_tot = float(info.get("boosts_total") or 0)
    paid_cto = bool(info.get("paid_cto"))

    rows_left = [
        ("Paid Token Profile", "YES (PAID)" if paid_prof else ("NO" if orders_ok else "UNAVAILABLE"), RED if paid_prof else (GREEN if orders_ok else TEXT_MUTED)),
        ("Paid Ads / Banners", f"{paid_ads} ACTIVE" if paid_ads > 0 else ("NONE" if orders_ok else "UNAVAILABLE"), RED if paid_ads > 0 else (GREEN if orders_ok else TEXT_MUTED)),
        ("DexScreener Boosts", f"{int(boosts_tot):,} PTS" if boosts_tot > 0 else ("NONE" if orders_ok else "UNAVAILABLE"), RED if boosts_tot >= 500 else (AMBER if boosts_tot > 0 else (GREEN if orders_ok else TEXT_MUTED))),
        ("CTO Order Listed", "YES" if paid_cto else ("NO" if orders_ok else "N/A"), AMBER if paid_cto else TEXT_SUB),
    ]
    ry = py1 + 64
    for lbl, val, col in rows_left:
        draw.text((lx1 + 22, ry), lbl, font=f_body, fill=TEXT_SUB)
        vw2 = draw.textlength(val, font=f_row)
        draw.text((lx2 - 22 - vw2, ry), val, font=f_row, fill=col)
        ry += 50

    mc_s = _fmt_usd(info.get("mc_usd"))
    liq_s = _fmt_usd(info.get("liq_usd"))
    vol_s = _fmt_usd(info.get("vol_24h"))
    draw.line([(lx1 + 22, py2 - 48), (lx2 - 22, py2 - 48)], fill=CARD_BORDER, width=1)
    draw.text((lx1 + 22, py2 - 34), f"MC: {mc_s}   ·   Liq: {liq_s}   ·   24h Vol: {vol_s}", font=f_lbl, fill=TEXT_MUTED)

    rx1, rx2 = 614, W - 40
    draw.rounded_rectangle([rx1, py1, rx2, py2], radius=14, fill=CARD_BG, outline=CARD_BORDER, width=1)
    draw.text((rx1 + 22, py1 + 18), "ORGANIC DEMAND SIGNALS (JUPITER + FLOW)", font=f_sec, fill=CYAN)
    draw.line([(rx1 + 22, py1 + 44), (rx2 - 22, py1 + 44)], fill=CARD_BORDER, width=1)

    j_score = info.get("jup_org_score")
    j_lbl = SC._clean_text((info.get("jup_org_label") or "").upper())
    draw.text((rx1 + 22, py1 + 60), "Jupiter Organic Score", font=f_body, fill=TEXT_SUB)
    if j_score is not None:
        sc_col = GREEN if j_score >= 65 else (AMBER if j_score >= 40 else RED)
        sc_txt = f"{j_score:.1f} / 100  ({j_lbl})"
        draw.text((rx1 + 22, py1 + 88), sc_txt, font=f_val, fill=sc_col)
        bx1, bx2, by1, by2 = rx1 + 22, rx2 - 22, py1 + 128, py1 + 144
        draw.rounded_rectangle([bx1, by1, bx2, by2], radius=8, fill=(28, 40, 62))
        fill_w = max(8, int((bx2 - bx1) * max(0.0, min(100.0, float(j_score))) / 100.0))
        draw.rounded_rectangle([bx1, by1, bx1 + fill_w, by2], radius=8, fill=sc_col)
    else:
        draw.text((rx1 + 22, py1 + 88), "Not listed on Jupiter v2", font=_font(20, bold=True), fill=TEXT_MUTED)

    buys = int(info.get("buys_24h") or 0)
    sells = int(info.get("sells_24h") or 0)
    tot_tx = buys + sells
    draw.text((rx1 + 22, py1 + 168), "24h Transaction Split (Buys vs Sells)", font=f_body, fill=TEXT_SUB)
    if tot_tx > 0:
        buy_pct = (buys / tot_tx) * 100.0
        draw.text((rx1 + 22, py1 + 194), f"{buys:,} buys ({buy_pct:.0f}%)   /   {sells:,} sells ({100 - buy_pct:.0f}%)", font=f_row, fill=TEXT_MAIN)
        bx1, bx2, by1, by2 = rx1 + 22, rx2 - 22, py1 + 224, py1 + 238
        draw.rounded_rectangle([bx1, by1, bx2, by2], radius=7, fill=RED)
        bw = max(6, int((bx2 - bx1) * (buy_pct / 100.0)))
        draw.rounded_rectangle([bx1, by1, bx1 + bw, by2], radius=7, fill=GREEN)
    else:
        draw.text((rx1 + 22, py1 + 194), "No 24h DexScreener trades found", font=f_lbl, fill=TEXT_MUTED)

    loc_org = info.get("local_org_share")
    draw.line([(rx1 + 22, py2 - 48), (rx2 - 22, py2 - 48)], fill=CARD_BORDER, width=1)
    if loc_org is not None:
        draw.text((rx1 + 22, py2 - 34), f"Costco Cat Collector Organic Share: {loc_org * 100:.0f}%", font=f_lbl, fill=CYAN)
    else:
        hc = info.get("holder_count")
        extra = f"Jupiter Holders: {int(hc):,}" if hc else "Free public read-only check"
        draw.text((rx1 + 22, py2 - 34), extra, font=f_lbl, fill=TEXT_MUTED)

    sy1, sy2 = 486, 610
    draw.rounded_rectangle([40, sy1, W - 40, sy2], radius=14, fill=(19, 30, 50), outline=v_color, width=2)
    draw.text((62, sy1 + 14), "PLAIN-ENGLISH TAKEAWAY", font=f_sec, fill=v_color)
    wrapped = _wrap_lines(draw, info.get("plain") or "", f_body, W - 124, max_lines=3)
    wy = sy1 + 40
    for ln in wrapped:
        draw.text((62, wy), ln, font=f_body, fill=TEXT_MAIN)
        wy += 24

    _draw_footer(draw, "costcocat.com  ·  t.me/costcocat  ·  Data: DexScreener & Jupiter v2  ·  Not financial advice. DYOR. Not affiliated with Costco.")
    img.save(out_path, "PNG")
    return out_path


# ==============================================================================
# 2. T3-A: Weekly Safety Track Record Card (1200x675)
# ==============================================================================
def render_track_record_card(summary, out_path):
    """Render a 1200x675 branded Weekly Safety Track Record PNG card from track_record.get_track_record_summary()."""
    img, draw = _base_canvas()
    days = int(summary.get("days") or 7)
    lw = summary.get("live_window") or {}
    la = summary.get("live_all") or {}
    bt = summary.get("backtest") or {}
    checked_at = SC._clean_text(summary.get("checked_at") or _pt_stamp())

    _draw_header(draw, "SAFETY TRACK RECORD", GOLD, right_text=checked_at)

    f_h1 = _font(34, bold=True)
    f_sub = _font(16, bold=False)
    f_sec = _font(14, bold=True)
    f_kpi = _font(34, bold=True)
    f_lbl = _font(14, bold=False)
    f_row = _font(17, bold=True)
    f_body = _font(16, bold=False)

    draw.text((40, 76), f"Did Our Warnings Come True?  (Last {days} Days)", font=f_h1, fill=TEXT_MAIN)
    draw.text((40, 118), "Real accuracy tracking — hits AND honest misses published openly.", font=f_sub, fill=TEXT_MUTED)

    ky1, ky2 = 152, 268
    tile_w = (W - 80 - 32) // 3
    hi_ev = (lw.get("eval_24h") or {}).get("HIGH", 0)
    hi_cr = (lw.get("crashed_24h") or {}).get("HIGH", 0)
    hi_pct = lw.get("high_hit_pct")

    kpis = [
        (
            "LIVE /SCAN VERDICTS",
            f"{lw.get('total', 0):,}",
            f"All-time logged: {la.get('total', 0):,}",
            CYAN,
        ),
        (
            "HIGH-RISK 24H ACCURACY",
            f"{hi_pct:.0f}%" if hi_pct is not None else "RIPENING",
            f"{hi_cr}/{hi_ev} lost 80%+ in 24h" if hi_ev else "Awaiting first 24h evals",
            RED if (hi_pct is not None and hi_pct >= 50) else AMBER,
        ),
        (
            "HISTORICAL BACKTEST DB",
            f"{bt.get('universe_total', 0):,}",
            f"{bt.get('universe_severe_pct', 0)}% crashed 80-90%+ (Nov-Dec)",
            GOLD,
        ),
    ]
    for idx, (k_title, k_val, k_sub, k_col) in enumerate(kpis):
        x1 = 40 + idx * (tile_w + 16)
        x2 = x1 + tile_w
        draw.rounded_rectangle([x1, ky1, x2, ky2], radius=14, fill=CARD_BG, outline=CARD_BORDER, width=1)
        draw.text((x1 + 20, ky1 + 14), k_title, font=f_sec, fill=k_col)
        draw.text((x1 + 20, ky1 + 42), k_val, font=f_kpi, fill=TEXT_MAIN)
        draw.text((x1 + 20, ky1 + 88), SC._fit_text(draw, k_sub, f_lbl, tile_w - 40), font=f_lbl, fill=TEXT_MUTED)

    my1, my2 = 286, 486
    lx1, lx2 = 40, 586
    draw.rounded_rectangle([lx1, my1, lx2, my2], radius=14, fill=CARD_BG, outline=CARD_BORDER, width=1)
    draw.text((lx1 + 22, my1 + 16), f"LIVE /SCAN OUTCOMES (LAST {days}D)", font=f_sec, fill=CYAN)
    draw.line([(lx1 + 22, my1 + 40), (lx2 - 22, my1 + 40)], fill=CARD_BORDER, width=1)

    cnts = lw.get("counts") or {}
    lo_ev = (lw.get("eval_24h") or {}).get("LOW", 0)
    lo_hd = (lw.get("held_24h") or {}).get("LOW", 0)
    lo_pct = lw.get("low_held_pct")

    live_rows = [
        ("Verdicts Logged", f"High: {cnts.get('HIGH', 0)}  ·  Med: {cnts.get('MEDIUM', 0)}  ·  Low: {cnts.get('LOW', 0)}", TEXT_MAIN),
        ("High-Risk -> Crashed 80%+", f"{hi_cr}/{hi_ev} ({hi_pct}%)" if hi_ev else "Pending 24h mark", RED if hi_ev else TEXT_MUTED),
        ("Low-Risk -> Held Up 24h", f"{lo_hd}/{lo_ev} ({lo_pct}%)" if lo_ev else "Pending 24h mark", GREEN if lo_ev else TEXT_MUTED),
        ("Honest Misses (Low Crashed)", f"{lw.get('low_misses', 0)}   ·   High Held Up: {lw.get('high_held', 0)}", AMBER),
    ]
    ry = my1 + 54
    for lbl, val, col in live_rows:
        draw.text((lx1 + 22, ry), lbl, font=f_lbl, fill=TEXT_SUB)
        vw2 = draw.textlength(val, font=f_row)
        draw.text((lx2 - 22 - vw2, ry - 2), val, font=f_row, fill=col)
        ry += 34

    rx1, rx2 = 614, W - 40
    draw.rounded_rectangle([rx1, my1, rx2, my2], radius=14, fill=CARD_BG, outline=CARD_BORDER, width=1)
    draw.text((rx1 + 22, my1 + 16), "HISTORICAL BACKTEST (COLLECTOR DATA)", font=f_sec, fill=GOLD)
    draw.line([(rx1 + 22, my1 + 40), (rx2 - 22, my1 + 40)], fill=CARD_BORDER, width=1)

    if bt.get("available"):
        bt_rows = [
            ("Tracked Solana Launches", f"{bt.get('universe_total', 0):,}", TEXT_MAIN),
            ("Severe Drops (80-90%+)", f"{bt.get('universe_severe_drops', 0):,} ({bt.get('universe_severe_pct', 0)}%)", RED),
            ("Collector Risk Evals", f"{bt.get('evals_total', 0):,} ({bt.get('evals_flagged', 0):,} flagged)", CYAN),
        ]
        if bt.get("flagged_severe_pct") is not None and bt.get("unflagged_severe_pct") is not None:
            bt_rows.append((
                "Flagged vs Unflagged Drops",
                f"{bt['flagged_severe_pct']}% vs {bt['unflagged_severe_pct']}%",
                AMBER,
            ))
        ry = my1 + 54
        for lbl, val, col in bt_rows:
            draw.text((rx1 + 22, ry), lbl, font=f_lbl, fill=TEXT_SUB)
            vw2 = draw.textlength(val, font=f_row)
            draw.text((rx2 - 22 - vw2, ry - 2), val, font=f_row, fill=col)
            ry += 34
    else:
        draw.text((rx1 + 22, my1 + 80), "Historical collector database not mounted.", font=f_body, fill=TEXT_MUTED)

    sy1, sy2 = 504, 612
    draw.rounded_rectangle([40, sy1, W - 40, sy2], radius=14, fill=(19, 30, 50), outline=GOLD, width=2)
    draw.text((62, sy1 + 12), "PLAIN-ENGLISH SUMMARY", font=f_sec, fill=GOLD)
    wrapped = _wrap_lines(draw, summary.get("plain") or "", f_body, W - 124, max_lines=3)
    wy = sy1 + 36
    for ln in wrapped:
        draw.text((62, wy), ln, font=f_body, fill=TEXT_MAIN)
        wy += 22

    _draw_footer(draw, "costcocat.com  ·  t.me/costcocat  ·  Live /scan verdicts + historical backtest  ·  Not financial advice. DYOR. Not affiliated with Costco.")
    img.save(out_path, "PNG")
    return out_path
