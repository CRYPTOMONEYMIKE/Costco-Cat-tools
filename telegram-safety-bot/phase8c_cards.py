#!/usr/bin/env python3
"""Costco Cat ($CCAT) Phase 8 Wave 8C Branded PNG Card Renderers (1200x675).

  1. render_walletstory_card(info, out_path)         — T3-B: Solana Wallet Wrapped / Story Card
  2. render_community_weekly_card(summary, out_path) — T3-C: Community Weekly Safety Report Card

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
PURPLE = (168, 85, 247)


def _font(size, bold=False):
    return SC._font(SC.FONT_BOLD if bold else SC.FONT_REG, size)


def _pt_stamp():
    return datetime.now(ZoneInfo("America/Los_Angeles")).strftime("%b %-d, %Y · %-I:%M %p PT")


def _short(a, n=6):
    a = str(a or "")
    return f"{a[:n]}...{a[-n:]}" if len(a) > 2 * n + 3 else a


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


def _draw_chrome(draw, badge_text, right_text=None):
    draw.rectangle([0, 0, W, 5], fill=GOLD)
    f_brand = _font(20, bold=True)
    f_pill = _font(15, bold=True)
    f_right = _font(15, bold=False)
    draw.rounded_rectangle([40, 24, 58, 46], radius=5, fill=GOLD)
    draw.text((68, 24), "COSTCO CAT ($CCAT)", font=f_brand, fill=GOLD)
    bt = SC._clean_text(badge_text)
    bw = int(draw.textlength(bt, font=f_pill)) + 26
    draw.rounded_rectangle([326, 22, 326 + bw, 50], radius=14, fill=(22, 34, 56), outline=GOLD, width=2)
    draw.text((339, 27), bt, font=f_pill, fill=GOLD)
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
# 1. T3-B: Solana Wallet Wrapped / Story Card (1200x675)
# ==============================================================================
def render_walletstory_card(info, out_path):
    """Render a 1200x675 branded Solana Wallet Story / Wrapped PNG card."""
    img = Image.new("RGB", (W, H), BG_TOP)
    draw = ImageDraw.Draw(img)
    checked_at = SC._clean_text(info.get("checked_at") or _pt_stamp())
    _draw_chrome(draw, "WALLET WRAPPED · STORY", right_text=checked_at)

    f_h1 = _font(36, bold=True)
    f_sub = _font(16, bold=False)
    f_vp = _font(16, bold=True)
    f_sec = _font(14, bold=True)
    f_kpi = _font(32, bold=True)
    f_lbl = _font(14, bold=False)
    f_row = _font(17, bold=True)
    f_body = _font(16, bold=False)

    wallet = str(info.get("wallet") or "")
    archetype = SC._clean_text(info.get("archetype") or "WALLET PROFILE")
    acol = {
        "gold": GOLD,
        "green": GREEN,
        "amber": AMBER,
        "cyan": CYAN,
        "red": RED,
    }.get(info.get("arch_color") or "gold", GOLD)

    draw.text((40, 78), f"Wallet {_short(wallet, 6)}", font=f_h1, fill=TEXT_MAIN)
    draw.text((40, 122), "SOLANA PUBLIC WALLET  ·  RECENT ACTIVITY SNAPSHOT", font=f_sub, fill=TEXT_MUTED)

    vw = int(draw.textlength(archetype, font=f_vp)) + 34
    vx = W - 40 - vw
    draw.rounded_rectangle([vx, 82, vx + vw, 124], radius=19, fill=(24, 34, 54), outline=acol, width=2)
    draw.text((vx + 17, 92), archetype, font=f_vp, fill=acol)

    # 3 KPI Tiles
    ky1, ky2 = 154, 272
    tile_w = (W - 80 - 32) // 3
    sol_b = info.get("sol_balance")
    kpis = [
        ("SOL BALANCE", f"{sol_b:.3f} SOL" if sol_b is not None else "n/a", "Current liquid SOL", GOLD),
        ("TOKENS HELD", f"{int(info.get('held_tokens') or 0):,}", f"Empty accounts: {int(info.get('empty_accounts') or 0)}", CYAN),
        ("RECENT TXS INSPECTED", f"{int(info.get('recent_tx_count') or 0):,}", f"Across {int(info.get('active_days') or 0)} active day(s)", GREEN),
    ]
    for idx, (kt, kv, ks, kc) in enumerate(kpis):
        x1 = 40 + idx * (tile_w + 16)
        x2 = x1 + tile_w
        draw.rounded_rectangle([x1, ky1, x2, ky2], radius=14, fill=CARD_BG, outline=CARD_BORDER, width=1)
        draw.text((x1 + 20, ky1 + 14), kt, font=f_sec, fill=kc)
        draw.text((x1 + 20, ky1 + 44), kv, font=f_kpi, fill=TEXT_MAIN)
        draw.text((x1 + 20, ky1 + 88), SC._fit_text(draw, ks, f_lbl, tile_w - 40), font=f_lbl, fill=TEXT_MUTED)

    # Middle Two Panels
    my1, my2 = 290, 480
    lx1, lx2 = 40, 586
    draw.rounded_rectangle([lx1, my1, lx2, my2], radius=14, fill=CARD_BG, outline=CARD_BORDER, width=1)
    draw.text((lx1 + 22, my1 + 16), "ACTIVITY & TURNOVER", font=f_sec, fill=CYAN)
    draw.line([(lx1 + 22, my1 + 40), (lx2 - 22, my1 + 40)], fill=CARD_BORDER, width=1)

    l_rows = [
        ("Active Days (Recent Window)", f"{int(info.get('active_days') or 0)} day(s)", TEXT_MAIN),
        ("Recent Window Span", f"{int(info.get('span_days') or 0)} day(s)", TEXT_SUB),
        ("Failed Transactions", f"{int(info.get('failed_tx_count') or 0)}", AMBER if info.get("failed_tx_count") else GREEN),
    ]
    ry = my1 + 56
    for lbl, val, col in l_rows:
        draw.text((lx1 + 22, ry), lbl, font=f_body, fill=TEXT_SUB)
        vw2 = draw.textlength(val, font=f_row)
        draw.text((lx2 - 22 - vw2, ry - 1), val, font=f_row, fill=col)
        ry += 40

    rx1, rx2 = 614, W - 40
    draw.rounded_rectangle([rx1, my1, rx2, my2], radius=14, fill=CARD_BG, outline=CARD_BORDER, width=1)
    draw.text((rx1 + 22, my1 + 16), "DEEP TRANSACTION SAMPLE", font=f_sec, fill=GOLD)
    draw.line([(rx1 + 22, my1 + 40), (rx2 - 22, my1 + 40)], fill=CARD_BORDER, width=1)

    dexs = ", ".join((info.get("dex_used") or [])[:2]) or "None seen"
    r_rows = [
        ("DEX Swaps in Sample", f"{int(info.get('swaps_sampled') or 0)} / {int(info.get('sampled_txs') or 0)}", GOLD),
        ("Unique Mints Sampled", f"{int(info.get('unique_mints_sampled') or 0)}", CYAN),
        ("Top Venues Seen", SC._fit_text(draw, dexs, f_row, 260), TEXT_MAIN),
    ]
    ry = my1 + 56
    for lbl, val, col in r_rows:
        draw.text((rx1 + 22, ry), lbl, font=f_body, fill=TEXT_SUB)
        vw2 = draw.textlength(val, font=f_row)
        draw.text((rx2 - 22 - vw2, ry - 1), val, font=f_row, fill=col)
        ry += 40

    # Plain-English Story Box
    sy1, sy2 = 498, 612
    draw.rounded_rectangle([40, sy1, W - 40, sy2], radius=14, fill=(19, 30, 50), outline=acol, width=2)
    draw.text((62, sy1 + 12), "PLAIN-ENGLISH WALLET STORY", font=f_sec, fill=acol)
    wrapped = _wrap_lines(draw, info.get("plain") or "", f_body, W - 124, max_lines=3)
    wy = sy1 + 38
    for ln in wrapped:
        draw.text((62, wy), ln, font=f_body, fill=TEXT_MAIN)
        wy += 22

    _draw_footer(draw, "costcocat.com  ·  t.me/costcocat  ·  Read-only public wallet story  ·  Not financial advice. DYOR. Not affiliated with Costco.")
    img.save(out_path, "PNG")
    return out_path


# ==============================================================================
# 2. T3-C: Community Weekly Safety Report Card (1200x675)
# ==============================================================================
def render_community_weekly_card(summary, out_path):
    """Render a 1200x675 branded Community Weekly Safety Report PNG card."""
    img = Image.new("RGB", (W, H), BG_TOP)
    draw = ImageDraw.Draw(img)
    days = int(summary.get("days") or 7)
    lw = summary.get("live_window") or {}
    bt = summary.get("backtest") or {}
    checked_at = SC._clean_text(summary.get("checked_at") or _pt_stamp())
    _draw_chrome(draw, "COMMUNITY WEEKLY REPORT", right_text=checked_at)

    f_h1 = _font(34, bold=True)
    f_sub = _font(16, bold=False)
    f_sec = _font(14, bold=True)
    f_kpi = _font(34, bold=True)
    f_lbl = _font(14, bold=False)
    f_row = _font(17, bold=True)
    f_body = _font(16, bold=False)

    draw.text((40, 76), f"Costco Cat Community Safety Recap (Last {days} Days)", font=f_h1, fill=TEXT_MAIN)
    draw.text((40, 118), "Real safety checks, warnings logged, and community protection highlights.", font=f_sub, fill=TEXT_MUTED)

    # 3 KPI Tiles
    ky1, ky2 = 152, 268
    tile_w = (W - 80 - 32) // 3
    cnts = lw.get("counts") or {}
    kpis = [
        ("SAFETY CHECKS RUN", f"{int(summary.get('total_cmds') or 0):,}", f"Moderation saves: {int(summary.get('mod_saves') or 0):,}", CYAN),
        ("LIVE /SCAN VERDICTS", f"{int(lw.get('total') or 0):,}", f"High-Risk warnings: {int(cnts.get('HIGH') or 0):,}", RED if cnts.get("HIGH") else GOLD),
        ("HISTORICAL PROOF DB", f"{int(bt.get('universe_total') or 0):,}", f"Brand watch tracked: {int(summary.get('impersonation_tracked') or 0)}", GOLD),
    ]
    for idx, (kt, kv, ks, kc) in enumerate(kpis):
        x1 = 40 + idx * (tile_w + 16)
        x2 = x1 + tile_w
        draw.rounded_rectangle([x1, ky1, x2, ky2], radius=14, fill=CARD_BG, outline=CARD_BORDER, width=1)
        draw.text((x1 + 20, ky1 + 14), kt, font=f_sec, fill=kc)
        draw.text((x1 + 20, ky1 + 42), kv, font=f_kpi, fill=TEXT_MAIN)
        draw.text((x1 + 20, ky1 + 88), SC._fit_text(draw, ks, f_lbl, tile_w - 40), font=f_lbl, fill=TEXT_MUTED)

    # Middle Two Panels
    my1, my2 = 286, 486
    lx1, lx2 = 40, 586
    draw.rounded_rectangle([lx1, my1, lx2, my2], radius=14, fill=CARD_BG, outline=CARD_BORDER, width=1)
    draw.text((lx1 + 22, my1 + 16), "MOST-USED COMMUNITY TOOLS", font=f_sec, fill=CYAN)
    draw.line([(lx1 + 22, my1 + 40), (lx2 - 22, my1 + 40)], fill=CARD_BORDER, width=1)

    top_tools = summary.get("top_tools") or []
    ry = my1 + 54
    if top_tools:
        for tname, tcnt in top_tools[:4]:
            draw.text((lx1 + 22, ry), SC._clean_text(tname), font=f_row, fill=TEXT_MAIN)
            vs = f"{int(tcnt):,} runs"
            vw2 = draw.textlength(vs, font=f_row)
            draw.text((lx2 - 22 - vw2, ry), vs, font=f_row, fill=CYAN)
            ry += 34
    else:
        draw.text((lx1 + 22, ry + 10), "Tool usage log is warming up this week.", font=f_body, fill=TEXT_MUTED)

    rx1, rx2 = 614, W - 40
    draw.rounded_rectangle([rx1, my1, rx2, my2], radius=14, fill=CARD_BG, outline=CARD_BORDER, width=1)
    draw.text((rx1 + 22, my1 + 16), "SAFETY TRACK RECORD HIGHLIGHTS", font=f_sec, fill=GOLD)
    draw.line([(rx1 + 22, my1 + 40), (rx2 - 22, my1 + 40)], fill=CARD_BORDER, width=1)

    hi_ev = (lw.get("eval_24h") or {}).get("HIGH", 0)
    hi_cr = (lw.get("crashed_24h") or {}).get("HIGH", 0)
    hi_pct = lw.get("high_hit_pct")
    tr_rows = [
        ("Live Risk Split", f"H:{cnts.get('HIGH', 0)} · M:{cnts.get('MEDIUM', 0)} · L:{cnts.get('LOW', 0)}", TEXT_MAIN),
        ("High-Risk 24h Crashes", f"{hi_cr}/{hi_ev} ({hi_pct}%)" if hi_ev else "Ripening (24h)", RED if hi_ev else TEXT_MUTED),
        ("Honest Misses (Low Crashed)", f"{int(lw.get('low_misses') or 0)}", AMBER),
        ("Backtest Severe Drops", f"{bt.get('universe_severe_pct', 0)}% of {int(bt.get('universe_total') or 0):,}", GOLD),
    ]
    ry = my1 + 54
    for lbl, val, col in tr_rows:
        draw.text((rx1 + 22, ry), lbl, font=f_lbl, fill=TEXT_SUB)
        vw2 = draw.textlength(val, font=f_row)
        draw.text((rx2 - 22 - vw2, ry - 2), val, font=f_row, fill=col)
        ry += 34

    # Bottom Plain-English Box
    sy1, sy2 = 504, 612
    draw.rounded_rectangle([40, sy1, W - 40, sy2], radius=14, fill=(19, 30, 50), outline=GOLD, width=2)
    draw.text((62, sy1 + 12), "WEEKLY TAKEAWAY", font=f_sec, fill=GOLD)
    wrapped = _wrap_lines(draw, summary.get("plain") or "", f_body, W - 124, max_lines=3)
    wy = sy1 + 36
    for ln in wrapped:
        draw.text((62, wy), ln, font=f_body, fill=TEXT_MAIN)
        wy += 22

    _draw_footer(draw, "costcocat.com  ·  t.me/costcocat  ·  Community safety recap  ·  Not financial advice. DYOR. Not affiliated with Costco.")
    img.save(out_path, "PNG")
    return out_path
