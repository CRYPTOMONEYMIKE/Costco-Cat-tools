#!/usr/bin/env python3
"""Costco Cat ($CCAT) Phase 7 Branded PNG Card Renderers (1200x675).

Uses the same dark-navy + Costco Cat gold/emerald/amber/red visual language as scan_card.py:
  1. render_caller_card(info, out_path)       — Wave 7A #5: Caller Receipt Card (/caller)
  2. render_paper_card(payload, out_path)     — Wave 7A #6: Paper-Trade PnL Card (/paper)
  3. render_cluster_map_card(info, out_path)  — Wave 7B #4: Holder Cluster Map Card (/map)

Zero banned words (all user/external text sanitized via scan_card._clean_text).
"""
import math
import os
import time
from datetime import datetime
from zoneinfo import ZoneInfo
from PIL import Image, ImageDraw

import scan_card as SC

W, H = SC.W, SC.H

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
ORANGE = (251, 146, 60)
TEAL = (20, 184, 166)
CLUSTER_COLORS = [RED, ORANGE, PURPLE, (244, 114, 182), (250, 204, 21)]


def _font(size, bold=False):
    return SC._font(SC.FONT_BOLD if bold else SC.FONT_REG, size)


def _pt_stamp():
    return datetime.now(ZoneInfo("America/Los_Angeles")).strftime("%b %-d, %Y · %-I:%M %p PT")


def _short(a, n=4):
    a = str(a or "")
    return f"{a[:n]}...{a[-n:]}" if len(a) > 2 * n + 3 else a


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
    ft = SC._fit_text(draw, text, f_foot, W - 80)
    draw.text((40, H - 34), ft, font=f_foot, fill=TEXT_MUTED)


# ==============================================================================
# 1. Wave 7A #5: Caller Receipt Card (1200x675)
# ==============================================================================
def render_caller_card(info, out_path):
    """Render a 1200x675 branded Caller Receipt PNG card from caller_history.lookup_caller() dict."""
    img, draw = _base_canvas()
    handle = SC._clean_text(info.get("handle") or "unknown")
    has_rec = bool(info.get("has_records"))
    n_app = int(info.get("total_appearances") or 0)
    n_rep = int(info.get("repeat_log_count") or 0)
    sc = info.get("score_entry") or {}
    sc_n = int(sc.get("n") or 0)
    med = sc.get("median_pct_since_post")
    late_share = sc.get("late_share")
    early_share = sc.get("early_share")
    dd = int(info.get("steep_drawdowns") or 0)
    thin = int(info.get("thin_liq_count") or 0)
    apps = info.get("appearances") or []

    if not has_rec:
        v_label, v_color = "NO LOCAL RECORDS", CYAN
    elif n_rep >= 3 or dd >= 2 or (isinstance(med, (int, float)) and med <= -30):
        v_label, v_color = "HIGH CAUTION · LOG HIT", RED
    elif n_rep >= 1 or dd >= 1 or (isinstance(med, (int, float)) and med < 0):
        v_label, v_color = "CAUTION · LOG HIT", AMBER
    else:
        v_label, v_color = "TRACKED CALLER", GREEN

    _draw_header(draw, "CALLER RECEIPT", GOLD)

    f_h1 = _font(38, bold=True)
    f_h2 = _font(20, bold=True)
    f_lbl = _font(14, bold=True)
    f_val = _font(24, bold=True)
    f_body = _font(16, bold=False)
    f_row = _font(16, bold=True)
    f_small = _font(14, bold=False)

    title = SC._fit_text(draw, f"@{handle}", f_h1, 700)
    draw.text((40, 78), title, font=f_h1, fill=TEXT_MAIN)

    vw = int(draw.textlength(v_label, font=f_lbl)) + 28
    vx = W - 40 - vw
    draw.rounded_rectangle([vx, 84, vx + vw, 118], radius=16, fill=(24, 34, 54), outline=v_color, width=2)
    draw.text((vx + 14, 93), v_label, font=f_lbl, fill=v_color)

    lx, ly = 40, 142
    tw, th, gap = 230, 102, 16

    med_str = f"{med:+.1f}%" if isinstance(med, (int, float)) else "N/A"
    med_col = RED if (isinstance(med, (int, float)) and med <= -30) else (AMBER if (isinstance(med, (int, float)) and med < 0) else (GREEN if isinstance(med, (int, float)) else TEXT_SUB))

    timing_str, timing_col = "N/A", TEXT_SUB
    if info.get("in_late_cohort") or (isinstance(late_share, (int, float)) and late_share >= 0.6 and sc_n >= 2):
        timing_str, timing_col = "LATE ENTRY", RED
    elif info.get("in_early_cohort") or (isinstance(early_share, (int, float)) and early_share >= 0.6 and sc_n >= 2):
        timing_str, timing_col = "EARLY COHORT", GREEN
    elif sc_n >= 1:
        timing_str, timing_col = "MIXED", AMBER

    tiles = [
        ("OBSERVED CALLS", str(n_app), f"{n_rep} in Red Flags log", GOLD if n_app else TEXT_SUB),
        ("MEDIAN POST MOVE", med_str, f"Across {sc_n} scored post(s)" if sc_n else "No scored moves yet", med_col),
        ("STEEP DRAWDOWNS", str(dd), "-50% or worse after post", RED if dd > 0 else GREEN),
        ("TIMING PATTERN", timing_str, f"{thin} thin-liq (<$5K) coin(s)", timing_col),
    ]
    for idx, (lbl, val, sub, col) in enumerate(tiles):
        r, c = divmod(idx, 2)
        x0 = lx + c * (tw + gap)
        y0 = ly + r * (th + gap)
        draw.rounded_rectangle([x0, y0, x0 + tw, y0 + th], radius=14, fill=CARD_BG, outline=CARD_BORDER, width=1)
        draw.text((x0 + 16, y0 + 12), lbl, font=f_lbl, fill=TEXT_MUTED)
        draw.text((x0 + 16, y0 + 34), SC._fit_text(draw, val, f_val, tw - 32), font=f_val, fill=col)
        draw.text((x0 + 16, y0 + 74), SC._fit_text(draw, sub, f_small, tw - 32), font=f_small, fill=TEXT_SUB)

    py = ly + 2 * (th + gap) + 8
    pw = 2 * tw + gap
    ph = H - 64 - py
    draw.rounded_rectangle([lx, py, lx + pw, py + ph], radius=14, fill=(17, 29, 49), outline=v_color, width=1)
    draw.text((lx + 16, py + 12), "PLAIN-ENGLISH TAKEAWAY", font=f_lbl, fill=v_color)
    if not has_rec:
        take = f"No local records for @{handle} in Costco Cat logs yet. Always scan the token contract yourself with /scan <CA> before trusting any call."
    elif n_rep > 0:
        take = f"@{handle} appeared {n_rep} time(s) in our Red Flags / repeat-caller logs. Check the receipts on the right and always run /scan <CA> first."
    else:
        take = f"@{handle} has {n_app} tracked call(s) in our local logs. Past calls never guarantee future results - always inspect the token contract yourself."
    for i, ln in enumerate(SC._wrap_lines(draw, take, f_body, pw - 32, max_lines=5)):
        draw.text((lx + 16, py + 38 + i * 24), ln, font=f_body, fill=TEXT_MAIN)

    rx = lx + pw + 24
    rw = W - 40 - rx
    rh = H - 64 - ly
    draw.rounded_rectangle([rx, ly, rx + rw, ly + rh], radius=14, fill=CARD_BG, outline=CARD_BORDER, width=1)
    draw.text((rx + 20, ly + 16), "RECENT OBSERVED CALLS (LOCAL LOGS)", font=f_h2, fill=GOLD)
    draw.line([(rx + 20, ly + 48), (rx + rw - 20, ly + 48)], fill=CARD_BORDER, width=1)

    if not apps:
        msg = f"No observed token calls stored locally for @{handle} yet. Run /scan <CA> on any token they mention to inspect dev history, traps, and bundles."
        for i, ln in enumerate(SC._wrap_lines(draw, msg, f_body, rw - 44, max_lines=4)):
            draw.text((rx + 20, ly + 80 + i * 28), ln, font=f_body, fill=TEXT_SUB)
    else:
        hy = ly + 58
        draw.text((rx + 20, hy), "DATE", font=f_lbl, fill=TEXT_MUTED)
        draw.text((rx + 150, hy), "TOKEN", font=f_lbl, fill=TEXT_MUTED)
        draw.text((rx + 330, hy), "CONTRACT", font=f_lbl, fill=TEXT_MUTED)
        draw.text((rx + rw - 135, hy), "POST MOVE", font=f_lbl, fill=TEXT_MUTED)

        row_y = hy + 28
        row_h = 58
        for idx, app in enumerate(apps[:6]):
            y0 = row_y + idx * row_h
            bg = (21, 33, 55) if idx % 2 == 0 else (16, 26, 44)
            draw.rounded_rectangle([rx + 14, y0, rx + rw - 14, y0 + row_h - 8], radius=10, fill=bg)
            dt = SC._fit_text(draw, str(app.get("date") or "n/a")[:10], f_small, 118)
            sym = SC._fit_text(draw, "$" + str(app.get("symbol") or "?"), f_row, 165)
            ca = _short(app.get("mint") or "-", 4) if app.get("mint") else "-"
            mv = app.get("pct_move")
            if isinstance(mv, (int, float)):
                mv_str = f"{mv:+.1f}%"
                mv_col = RED if mv <= -30 else (AMBER if mv < 0 else GREEN)
            else:
                mv_str, mv_col = "n/a", TEXT_MUTED

            draw.text((rx + 24, y0 + 16), dt, font=f_small, fill=TEXT_SUB)
            draw.text((rx + 150, y0 + 14), sym, font=f_row, fill=TEXT_MAIN)
            draw.text((rx + 330, y0 + 16), ca, font=f_small, fill=TEXT_MUTED)
            mw = draw.textlength(mv_str, font=f_row)
            draw.text((rx + rw - 26 - mw, y0 + 14), mv_str, font=f_row, fill=mv_col)

        if len(apps) > 6:
            more = f"+ {len(apps) - 6} more observed call(s) in local Costco Cat logs"
            draw.text((rx + 20, ly + rh - 30), more, font=f_small, fill=TEXT_MUTED)

    _draw_footer(draw, "costcocat.com · Verified local log receipts only · Automated data, not financial advice · DYOR · Not affiliated with Costco.")
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    img.save(out_path, "PNG")
    return out_path


# ==============================================================================
# 2. Wave 7A #6: Paper-Trade PnL Card (1200x675)
# ==============================================================================
def render_paper_card(payload, out_path):
    """Render a 1200x675 branded Paper-Trade PnL PNG card (clearly labeled play money)."""
    img, draw = _base_canvas()
    trader = SC._clean_text(payload.get("trader_name") or "Trader")
    mode = payload.get("mode") or "portfolio"
    start_cash = float(payload.get("start_cash") or 1000.0)
    cash = float(payload.get("cash") or 0.0)
    total_val = float(payload.get("total_value") or cash)
    pnl_usd = float(payload.get("pnl_usd") if payload.get("pnl_usd") is not None else (total_val - start_cash))
    pnl_pct = float(payload.get("pnl_pct") if payload.get("pnl_pct") is not None else ((pnl_usd / start_cash) * 100.0 if start_cash else 0.0))
    rank = payload.get("rank")
    total_traders = payload.get("total_traders")
    positions = payload.get("positions") or []
    trade = payload.get("trade")

    _draw_header(draw, "PAPER TRADE · PLAY MONEY ONLY", AMBER)

    f_h1 = _font(34, bold=True)
    f_h2 = _font(20, bold=True)
    f_giant = _font(62, bold=True)
    f_lbl = _font(14, bold=True)
    f_val = _font(26, bold=True)
    f_row = _font(17, bold=True)
    f_body = _font(16, bold=False)
    f_small = _font(14, bold=False)

    draw.rounded_rectangle([40, 76, W - 40, 114], radius=10, fill=(48, 34, 14), outline=AMBER, width=2)
    banner = "PAPER TRADE / PLAY MONEY - NOT REAL FUNDS - NO REAL MONEY AT RISK"
    bw = draw.textlength(banner, font=f_lbl)
    draw.text(((W - bw) / 2, 87), banner, font=f_lbl, fill=GOLD)

    lx, ly, lw, lh = 40, 130, 480, H - 196
    pnl_col = GREEN if pnl_pct > 0.05 else (RED if pnl_pct < -0.05 else TEXT_SUB)
    draw.rounded_rectangle([lx, ly, lx + lw, ly + lh], radius=16, fill=CARD_BG, outline=pnl_col, width=2)

    draw.text((lx + 24, ly + 20), "TRADER", font=f_lbl, fill=TEXT_MUTED)
    draw.text((lx + 24, ly + 40), SC._fit_text(draw, trader, f_h1, lw - 48), font=f_h1, fill=TEXT_MAIN)

    if rank and total_traders:
        rk_txt = f"WEEKLY RANK  #{rank} OF {total_traders}"
        rw_p = int(draw.textlength(rk_txt, font=f_lbl)) + 24
        draw.rounded_rectangle([lx + 24, ly + 90, lx + 24 + rw_p, ly + 118], radius=12, fill=(24, 38, 62), outline=GOLD, width=1)
        draw.text((lx + 36, ly + 96), rk_txt, font=f_lbl, fill=GOLD)

    hero_pct = trade.get("pnl_pct") if (mode == "sell" and trade and trade.get("pnl_pct") is not None) else pnl_pct
    hero_col = GREEN if hero_pct > 0.05 else (RED if hero_pct < -0.05 else TEXT_SUB)
    hero_lbl = "TRADE PNL (PLAY MONEY)" if mode == "sell" else "WEEKLY PORTFOLIO PNL"
    draw.text((lx + 24, ly + 140), hero_lbl, font=f_lbl, fill=TEXT_MUTED)
    draw.text((lx + 24, ly + 162), f"{hero_pct:+.1f}%", font=f_giant, fill=hero_col)

    usd_sign = "+" if pnl_usd >= 0 else "-"
    sub_line = f"Net Play PnL: {usd_sign}${abs(pnl_usd):,.2f}  (started with ${start_cash:,.0f})"
    draw.text((lx + 24, ly + 242), SC._fit_text(draw, sub_line, f_body, lw - 48), font=f_body, fill=TEXT_SUB)

    draw.line([(lx + 24, ly + 284), (lx + lw - 24, ly + 284)], fill=CARD_BORDER, width=1)
    by = ly + 302
    draw.rounded_rectangle([lx + 24, by, lx + lw // 2 - 8, by + 108], radius=12, fill=(14, 23, 40), outline=CARD_BORDER, width=1)
    draw.text((lx + 38, by + 14), "TOTAL EQUITY", font=f_lbl, fill=TEXT_MUTED)
    draw.text((lx + 38, by + 44), f"${total_val:,.2f}", font=f_val, fill=TEXT_MAIN)
    draw.text((lx + 38, by + 80), "Play money", font=f_small, fill=TEXT_MUTED)

    draw.rounded_rectangle([lx + lw // 2 + 8, by, lx + lw - 24, by + 108], radius=12, fill=(14, 23, 40), outline=CARD_BORDER, width=1)
    draw.text((lx + lw // 2 + 22, by + 14), "PLAY CASH", font=f_lbl, fill=TEXT_MUTED)
    draw.text((lx + lw // 2 + 22, by + 44), f"${cash:,.2f}", font=f_val, fill=GOLD)
    draw.text((lx + lw // 2 + 22, by + 80), "Available", font=f_small, fill=TEXT_MUTED)

    rx = lx + lw + 24
    rw = W - 40 - rx
    draw.rounded_rectangle([rx, ly, rx + rw, ly + lh], radius=16, fill=CARD_BG, outline=CARD_BORDER, width=1)

    cur_y = ly + 18
    if mode == "sell" and trade:
        draw.text((rx + 22, cur_y), "RECENT PLAY-MONEY SELL", font=f_h2, fill=GOLD)
        cur_y += 34
        t_col = GREEN if (trade.get("pnl_pct") or 0) >= 0 else RED
        draw.rounded_rectangle([rx + 18, cur_y, rx + rw - 18, cur_y + 104], radius=12, fill=(19, 32, 54), outline=t_col, width=2)
        sym = SC._clean_text("$" + str(trade.get("symbol") or "?"))
        frac = int(trade.get("frac_pct") or 100)
        proc = float(trade.get("proceeds") or 0.0)
        cost = float(trade.get("cost") or 0.0)
        tpct = float(trade.get("pnl_pct") or 0.0)
        draw.text((rx + 34, cur_y + 14), f"SOLD {frac}% OF {sym}", font=f_row, fill=TEXT_MAIN)
        draw.text((rx + 34, cur_y + 44), f"Proceeds: ${proc:,.2f}  ·  Cost basis: ${cost:,.2f}", font=f_body, fill=TEXT_SUB)
        draw.text((rx + 34, cur_y + 72), f"Trade Return: {tpct:+.1f}%  (play money)", font=f_row, fill=t_col)
        cur_y += 124

    draw.text((rx + 22, cur_y), f"OPEN PAPER POSITIONS ({len(positions)})", font=f_h2, fill=GOLD)
    cur_y += 34
    draw.line([(rx + 22, cur_y), (rx + rw - 22, cur_y)], fill=CARD_BORDER, width=1)
    cur_y += 12

    if not positions:
        msg = "All in play cash right now! Try /paper buy $CCAT 100 to open a practice position."
        for i, ln in enumerate(SC._wrap_lines(draw, msg, f_body, rw - 44, max_lines=3)):
            draw.text((rx + 22, cur_y + 16 + i * 26), ln, font=f_body, fill=TEXT_SUB)
    else:
        draw.text((rx + 24, cur_y), "TOKEN", font=f_lbl, fill=TEXT_MUTED)
        draw.text((rx + 220, cur_y), "VALUE", font=f_lbl, fill=TEXT_MUTED)
        draw.text((rx + 360, cur_y), "COST", font=f_lbl, fill=TEXT_MUTED)
        draw.text((rx + rw - 118, cur_y), "PNL", font=f_lbl, fill=TEXT_MUTED)
        cur_y += 26
        max_rows = 4 if (mode == "sell" and trade) else 6
        row_h = 54
        for idx, pos in enumerate(positions[:max_rows]):
            y0 = cur_y + idx * row_h
            bg = (21, 33, 55) if idx % 2 == 0 else (16, 26, 44)
            draw.rounded_rectangle([rx + 16, y0, rx + rw - 16, y0 + row_h - 8], radius=10, fill=bg)
            psym = SC._fit_text(draw, "$" + str(pos.get("symbol") or "?"), f_row, 180)
            pval = f"${float(pos.get('value') or 0):,.2f}"
            pcost = f"${float(pos.get('cost') or 0):,.2f}"
            pp = pos.get("pnl_pct")
            if isinstance(pp, (int, float)):
                pstr = f"{pp:+.1f}%"
                pcol = GREEN if pp >= 0 else RED
            else:
                pstr, pcol = "n/a", TEXT_MUTED
            draw.text((rx + 26, y0 + 13), psym, font=f_row, fill=TEXT_MAIN)
            draw.text((rx + 220, y0 + 14), pval, font=f_body, fill=TEXT_MAIN)
            draw.text((rx + 360, y0 + 14), pcost, font=f_body, fill=TEXT_SUB)
            pw_t = draw.textlength(pstr, font=f_row)
            draw.text((rx + rw - 26 - pw_t, y0 + 13), pstr, font=f_row, fill=pcol)

        if len(positions) > max_rows:
            draw.text((rx + 22, ly + lh - 28), f"+ {len(positions) - max_rows} more open position(s)", font=f_small, fill=TEXT_MUTED)

    _draw_footer(draw, "costcocat.com · PAPER TRADE / PLAY MONEY - NOT REAL FUNDS · Weekly reset · NFA, DYOR · Not affiliated with Costco.")
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    img.save(out_path, "PNG")
    return out_path


# ==============================================================================
# 3. Wave 7B #4: Holder Cluster Map PNG Card (1200x675)
# ==============================================================================
def render_cluster_map_card(info, out_path):
    """Render a 1200x675 branded Holder Cluster Map PNG card from phase7_tools.map_info() dict."""
    img, draw = _base_canvas()
    sym = SC._clean_text(info.get("symbol") or "TOKEN")
    mint = SC._clean_text(info.get("mint") or "")
    holders = info.get("holders") or []
    edges = info.get("edges") or []
    top10 = info.get("top10_pct")
    biggest = info.get("biggest_pct")
    n_clusters = int(info.get("cluster_count") or 0)
    cluster_pct = float(info.get("cluster_pct") or 0.0)
    verdict = SC._clean_text(info.get("verdict_label") or "HOLDER MAP")
    verdict_level = info.get("verdict_level") or "warn"
    plain = SC._clean_text(info.get("plain_summary") or "Inspect top holder concentration and linked wallets below.")

    v_col = GREEN if verdict_level == "clean" else (RED if verdict_level == "danger" else AMBER)
    _draw_header(draw, "HOLDER CLUSTER MAP", CYAN)

    f_h1 = _font(30, bold=True)
    f_h2 = _font(18, bold=True)
    f_lbl = _font(13, bold=True)
    f_val = _font(24, bold=True)
    f_body = _font(15, bold=False)
    f_bub = _font(13, bold=True)
    f_small = _font(13, bold=False)

    mx, my, mw, mh = 40, 80, 740, H - 140
    draw.rounded_rectangle([mx, my, mx + mw, my + mh], radius=16, fill=(10, 17, 32), outline=CARD_BORDER, width=2)

    cx, cy = mx + mw // 2, my + mh // 2 + 12
    for rad in (92, 168, 240):
        draw.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], outline=(24, 38, 62), width=1)
    draw.text((mx + 18, my + 14), f"${sym} TOP HOLDERS & LINKED CLUSTERS", font=f_h2, fill=GOLD)
    draw.text((mx + 18, my + 38), f"CA: {_short(mint, 6)}  ·  Bubble size = % of supply", font=f_small, fill=TEXT_MUTED)

    nodes = holders[:14]
    if nodes:
        ordered = sorted(
            enumerate(nodes),
            key=lambda kv: (0 if kv[1].get("cluster_id") is not None else 1, kv[1].get("cluster_id") or 99, -(kv[1].get("pct") or 0))
        )
        pos_by_orig = {}
        n_tot = len(ordered)
        for rank_i, (orig_i, h) in enumerate(ordered):
            pct_v = float(h.get("pct") or 0.0)
            r = max(21, min(50, int(18 + math.sqrt(max(pct_v, 0.2)) * 6.4)))
            if n_tot == 1:
                px, py = cx, cy
            elif rank_i < min(6, n_tot):
                ang = -math.pi / 2 + (2 * math.pi * rank_i) / min(6, n_tot)
                dist = 110 if n_tot > 3 else 95
                px = int(cx + math.cos(ang) * dist * 1.18)
                py = int(cy + math.sin(ang) * dist * 0.90)
            else:
                outer_i = rank_i - 6
                outer_n = max(1, n_tot - 6)
                ang = -math.pi / 2 + (2 * math.pi * outer_i) / outer_n + 0.25
                dist = 200
                px = int(cx + math.cos(ang) * dist * 1.24)
                py = int(cy + math.sin(ang) * dist * 0.86)
            px = max(mx + r + 18, min(mx + mw - r - 18, px))
            py = max(my + 68 + r, min(my + mh - r - 34, py))
            pos_by_orig[orig_i] = [float(px), float(py), r]

        keys = list(pos_by_orig.keys())
        for _ in range(35):
            for i in range(len(keys)):
                for j in range(i + 1, len(keys)):
                    a = pos_by_orig[keys[i]]
                    b = pos_by_orig[keys[j]]
                    dx, dy = b[0] - a[0], b[1] - a[1]
                    d = math.hypot(dx, dy) or 1.0
                    min_d = a[2] + b[2] + 14
                    if d < min_d:
                        push = (min_d - d) / 2.0
                        ux, uy = dx / d, dy / d
                        a[0] = max(mx + a[2] + 16, min(mx + mw - a[2] - 16, a[0] - ux * push))
                        a[1] = max(my + 68 + a[2], min(my + mh - a[2] - 34, a[1] - uy * push))
                        b[0] = max(mx + b[2] + 16, min(mx + mw - b[2] - 16, b[0] + ux * push))
                        b[1] = max(my + 68 + b[2], min(my + mh - b[2] - 34, b[1] + uy * push))

        coords = [pos_by_orig[i] for i in range(len(nodes))]

        for ia, ib, cid in edges:
            if ia < len(coords) and ib < len(coords):
                col = CLUSTER_COLORS[cid % len(CLUSTER_COLORS)]
                x1, y1, _ = coords[ia]
                x2, y2, _ = coords[ib]
                draw.line([(int(x1), int(y1)), (int(x2), int(y2))], fill=col, width=3)

        for i, h in enumerate(nodes):
            x, y, r = coords[i]
            x, y = int(x), int(y)
            cid = h.get("cluster_id")
            if h.get("is_lp"):
                fill_c, out_c = (15, 55, 65), TEAL
            elif h.get("is_creator"):
                fill_c, out_c = (68, 44, 14), GOLD
            elif cid is not None:
                out_c = CLUSTER_COLORS[cid % len(CLUSTER_COLORS)]
                fill_c = (52, 22, 34)
            else:
                fill_c, out_c = (24, 42, 72), CYAN

            draw.ellipse([x - r, y - r, x + r, y + r], fill=fill_c, outline=out_c, width=3)

            pct_txt = f"{float(h.get('pct') or 0):.1f}%"
            tw_p = draw.textlength(pct_txt, font=f_bub)
            if h.get("is_lp"):
                tag = "LP"
            elif h.get("is_creator"):
                tag = "DEV"
            elif cid is not None:
                tag = f"C{cid + 1}"
            else:
                tag = f"#{i + 1}"
            tw_t = draw.textlength(tag, font=f_small)
            if r >= 26:
                draw.text((x - tw_t / 2, y - 14), tag, font=f_small, fill=out_c)
                draw.text((x - tw_p / 2, y + 1), pct_txt, font=f_bub, fill=TEXT_MAIN)
            else:
                draw.text((x - tw_p / 2, y - 7), pct_txt, font=f_bub, fill=TEXT_MAIN)
    else:
        draw.text((cx - 140, cy - 10), "No holder data returned by RugCheck", font=f_body, fill=TEXT_MUTED)

    leg_y = my + mh - 24
    legend_items = [(RED, "Linked Cluster"), (CYAN, "Regular Holder"), (TEAL, "LP / Pool"), (GOLD, "Creator")]
    lx_cur = mx + 20
    for col, lbl in legend_items:
        draw.ellipse([lx_cur, leg_y + 2, lx_cur + 12, leg_y + 14], fill=col)
        draw.text((lx_cur + 18, leg_y), lbl, font=f_small, fill=TEXT_SUB)
        lx_cur += int(draw.textlength(lbl, font=f_small)) + 42

    rx = mx + mw + 20
    rw = W - 40 - rx
    draw.rounded_rectangle([rx, my, rx + rw, my + mh], radius=16, fill=CARD_BG, outline=CARD_BORDER, width=2)

    draw.text((rx + 20, my + 16), SC._fit_text(draw, f"${sym}", f_h1, rw - 40), font=f_h1, fill=TEXT_MAIN)
    vw = int(draw.textlength(verdict, font=f_lbl)) + 24
    draw.rounded_rectangle([rx + 20, my + 58, rx + 20 + vw, my + 86], radius=12, fill=(20, 32, 52), outline=v_col, width=2)
    draw.text((rx + 32, my + 65), verdict, font=f_lbl, fill=v_col)

    metrics = [
        ("TOP-10 NON-LP HOLDERS", f"{top10:.1f}%" if isinstance(top10, (int, float)) else "N/A",
         RED if (isinstance(top10, (int, float)) and top10 >= 50) else (AMBER if (isinstance(top10, (int, float)) and top10 >= 30) else GREEN)),
        ("BIGGEST SINGLE WALLET", f"{biggest:.1f}%" if isinstance(biggest, (int, float)) else "N/A",
         RED if (isinstance(biggest, (int, float)) and biggest >= 20) else (AMBER if (isinstance(biggest, (int, float)) and biggest >= 10) else GREEN)),
        ("LINKED INSIDER CLUSTERS", f"{n_clusters} ({cluster_pct:.1f}%)" if n_clusters else "0 detected",
         RED if n_clusters > 0 else GREEN),
    ]
    my_cur = my + 104
    for mlbl, mval, mcol in metrics:
        draw.rounded_rectangle([rx + 18, my_cur, rx + rw - 18, my_cur + 68], radius=10, fill=(14, 23, 40), outline=CARD_BORDER, width=1)
        draw.text((rx + 30, my_cur + 10), mlbl, font=f_lbl, fill=TEXT_MUTED)
        draw.text((rx + 30, my_cur + 31), SC._fit_text(draw, mval, f_val, rw - 60), font=f_val, fill=mcol)
        my_cur += 78

    draw.rounded_rectangle([rx + 18, my_cur + 4, rx + rw - 18, my + mh - 18], radius=10, fill=(17, 29, 49), outline=v_col, width=1)
    draw.text((rx + 30, my_cur + 14), "PLAIN-ENGLISH TAKE", font=f_lbl, fill=v_col)
    for i, ln in enumerate(SC._wrap_lines(draw, plain, f_body, rw - 60, max_lines=6)):
        draw.text((rx + 30, my_cur + 38 + i * 22), ln, font=f_body, fill=TEXT_MAIN)

    _draw_footer(draw, "costcocat.com · Free RugCheck on-chain holder map · Automated data, not financial advice · DYOR · Not affiliated with Costco.")
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    img.save(out_path, "PNG")
    return out_path
