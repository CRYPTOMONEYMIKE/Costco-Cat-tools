#!/usr/bin/env python3
"""Costco Cat ($CCAT) Phase 8 Wave 8B Branded PNG Card Renderer (1200x675).

  render_early_card(info, out_path) — T3-D: Early Buyers 50-Dot Card (/early)
    Green  = Still Holding (>=75% remaining)
    Amber  = Trimmed (1–74% remaining)
    Red/Slate = Exited Fully (0% left)
    Hollow = Unchecked / not reached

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
EXITED_DOT = (185, 62, 74)
EMPTY_DOT_BG = (24, 34, 52)
EMPTY_DOT_OUT = (64, 80, 108)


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


def render_early_card(info, out_path):
    """Render a 1200x675 branded Early Buyers dot-grid PNG card from phase8b_tools.early_info() dict."""
    img = Image.new("RGB", (W, H), BG_TOP)
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 0, W, 5], fill=GOLD)

    sym = SC._clean_text(info.get("symbol") or "TOKEN")
    name = SC._clean_text(info.get("name") or sym)
    ca = str(info.get("ca") or "")
    v_level = info.get("verdict_level") or "partial"
    v_label = SC._clean_text(info.get("verdict_label") or "EARLY BUYERS")
    checked_at = SC._clean_text(info.get("checked_at") or _pt_stamp())

    v_color = {
        "official": GOLD,
        "exited": RED,
        "mixed": AMBER,
        "partial": AMBER,
        "holding": GREEN,
    }.get(v_level, AMBER)

    # Header
    f_brand = _font(20, bold=True)
    f_pill = _font(15, bold=True)
    f_right = _font(15, bold=False)
    draw.rounded_rectangle([40, 24, 58, 46], radius=5, fill=GOLD)
    draw.text((68, 24), "COSTCO CAT ($CCAT)", font=f_brand, fill=GOLD)
    bt = "EARLY BUYERS"
    bw = int(draw.textlength(bt, font=f_pill)) + 26
    draw.rounded_rectangle([326, 22, 326 + bw, 50], radius=14, fill=(22, 34, 56), outline=GOLD, width=2)
    draw.text((339, 27), bt, font=f_pill, fill=GOLD)
    rw = draw.textlength(checked_at, font=f_right)
    draw.text((W - 40 - rw, 28), checked_at, font=f_right, fill=TEXT_MUTED)
    draw.line([(40, 64), (W - 40, 64)], fill=CARD_BORDER, width=1)

    # Title + Verdict Pill
    f_h1 = _font(36, bold=True)
    f_sub = _font(16, bold=False)
    f_vp = _font(16, bold=True)
    f_sec = _font(14, bold=True)
    f_lbl = _font(14, bold=False)
    f_row = _font(18, bold=True)
    f_body = _font(16, bold=False)

    title = SC._fit_text(draw, "$" + f"{sym}  ·  {name}", f_h1, 700)
    draw.text((40, 78), title, font=f_h1, fill=TEXT_MAIN)
    draw.text((40, 122), f"SOLANA  ·  CA: {_short(ca, 6)}", font=f_sub, fill=TEXT_MUTED)

    vw = int(draw.textlength(v_label, font=f_vp)) + 34
    vx = W - 40 - vw
    draw.rounded_rectangle([vx, 82, vx + vw, 124], radius=19, fill=(24, 34, 54), outline=v_color, width=2)
    draw.text((vx + 17, 92), v_label, font=f_vp, fill=v_color)

    # Left Panel: 50-Dot Grid (10 cols x 5 rows)
    py1, py2 = 154, 474
    lx1, lx2 = 40, 670
    draw.rounded_rectangle([lx1, py1, lx2, py2], radius=14, fill=CARD_BG, outline=CARD_BORDER, width=1)
    draw.text((lx1 + 22, py1 + 16), "FIRST 50 EARLY BUYERS  (WHO STAYED VS WHO LEFT)", font=f_sec, fill=CYAN)
    draw.line([(lx1 + 22, py1 + 40), (lx2 - 22, py1 + 40)], fill=CARD_BORDER, width=1)

    dots = list(info.get("dots") or [])
    while len(dots) < 50:
        dots.append("empty")

    cols, rows = 10, 5
    gx0, gy0 = lx1 + 48, py1 + 66
    step_x, step_y = 58, 42
    rad = 14
    for idx in range(50):
        r = idx // cols
        c = idx % cols
        cx = gx0 + c * step_x
        cy = gy0 + r * step_y
        st = dots[idx]
        if st == "holding":
            draw.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], fill=GREEN, outline=(134, 239, 172), width=2)
        elif st == "trimmed":
            draw.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], fill=AMBER, outline=(253, 224, 71), width=2)
        elif st == "exited":
            draw.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], fill=EXITED_DOT, outline=RED, width=2)
        else:
            draw.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], fill=EMPTY_DOT_BG, outline=EMPTY_DOT_OUT, width=1)

    # Legend inside bottom of left panel
    draw.line([(lx1 + 22, py2 - 48), (lx2 - 22, py2 - 48)], fill=CARD_BORDER, width=1)
    leg_y = py2 - 30
    legends = [
        (GREEN, "Still Holding"),
        (AMBER, "Trimmed"),
        (EXITED_DOT, "Exited (0%)"),
        (EMPTY_DOT_OUT, "Unchecked"),
    ]
    leg_x = lx1 + 24
    for col, txt in legends:
        draw.ellipse([leg_x, leg_y - 6, leg_x + 12, leg_y + 6], fill=col)
        draw.text((leg_x + 18, leg_y - 9), txt, font=f_lbl, fill=TEXT_SUB)
        leg_x += int(draw.textlength(txt, font=f_lbl)) + 42

    # Right Panel: Stats Breakdown
    rx1, rx2 = 694, W - 40
    draw.rounded_rectangle([rx1, py1, rx2, py2], radius=14, fill=CARD_BG, outline=CARD_BORDER, width=1)
    draw.text((rx1 + 22, py1 + 16), "EARLY BUYER BREAKDOWN", font=f_sec, fill=GOLD)
    draw.line([(rx1 + 22, py1 + 40), (rx2 - 22, py1 + 40)], fill=CARD_BORDER, width=1)

    ch_n = int(info.get("checked_count") or 0)
    disc_n = int(info.get("discovered_count") or 0)
    hold_n = int(info.get("holding_count") or 0)
    trim_n = int(info.get("trimmed_count") or 0)
    exit_n = int(info.get("exited_count") or 0)
    med = info.get("median_remaining_pct")

    stat_rows = [
        ("Still Holding (>=75%)", f"{hold_n}  ({info.get('holding_pct', 0):.0f}%)", GREEN),
        ("Trimmed (1-74% left)", f"{trim_n}  ({info.get('trimmed_pct', 0):.0f}%)", AMBER),
        ("Exited Fully (0%)", f"{exit_n}  ({info.get('exited_pct', 0):.0f}%)", RED),
        ("Coverage", f"{ch_n} of {disc_n} checked", CYAN),
        ("Median Bag Left", f"{med:.0f}%" if med is not None else "n/a", TEXT_MAIN),
    ]
    ry = py1 + 56
    for lbl, val, col in stat_rows:
        draw.text((rx1 + 22, ry), lbl, font=f_body, fill=TEXT_SUB)
        vw2 = draw.textlength(val, font=f_row)
        draw.text((rx2 - 22 - vw2, ry - 1), val, font=f_row, fill=col)
        ry += 42

    draw.line([(rx1 + 22, py2 - 48), (rx2 - 22, py2 - 48)], fill=CARD_BORDER, width=1)
    mc_s = _fmt_usd(info.get("mc_usd"))
    liq_s = _fmt_usd(info.get("liq_usd"))
    draw.text((rx1 + 22, py2 - 34), f"MC: {mc_s}   ·   Liq: {liq_s}", font=f_lbl, fill=TEXT_MUTED)

    # Bottom Plain-English Box
    sy1, sy2 = 492, 612
    draw.rounded_rectangle([40, sy1, W - 40, sy2], radius=14, fill=(19, 30, 50), outline=v_color, width=2)
    draw.text((62, sy1 + 14), "PLAIN-ENGLISH TAKEAWAY", font=f_sec, fill=v_color)
    wrapped = _wrap_lines(draw, info.get("plain") or "", f_body, W - 124, max_lines=3)
    wy = sy1 + 40
    for ln in wrapped:
        draw.text((62, wy), ln, font=f_body, fill=TEXT_MAIN)
        wy += 24

    # Footer
    f_foot = _font(14, bold=False)
    draw.line([(40, H - 46), (W - 40, H - 46)], fill=CARD_BORDER, width=1)
    ft = SC._fit_text(draw, "costcocat.com  ·  t.me/costcocat  ·  Data: Solana RPC + Costco Cat Collector  ·  Not financial advice. DYOR. Not affiliated with Costco.", f_foot, W - 80)
    draw.text((40, H - 34), ft, font=f_foot, fill=TEXT_MUTED)

    img.save(out_path, "PNG")
    return out_path
