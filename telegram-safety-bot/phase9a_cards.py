#!/usr/bin/env python3
"""Costco Cat ($CCAT) Phase 9A shareable PNG card renderer (1200x675).

Renders the 2026 Wallet Wrapped card for /wrapped <public Solana wallet>.
Matches the dark/gold/teal Costco Cat visual system from scan_card.py.
"""
import os
import sys
from datetime import datetime
from zoneinfo import ZoneInfo
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import scan_card as SC

W, H = SC.W, SC.H  # 1200 x 675

BG = SC.BG
PANEL = SC.PANEL
PANEL_DARK = (13, 21, 36)
BORDER = SC.BORDER
GOLD = SC.GOLD
TEXT_MAIN = SC.TEXT_MAIN
TEXT_SUB = (203, 213, 225)
TEXT_MUTED = SC.TEXT_MUTED
GREEN = SC.GREEN
AMBER = SC.AMBER
RED = SC.RED
CYAN = SC.CYAN
TEAL = (20, 184, 166)


def _font(size, bold=False):
    return SC._font(SC.FONT_BOLD if bold else SC.FONT_REG, size)


def _pt_stamp():
    return datetime.now(ZoneInfo("America/Los_Angeles")).strftime("%b %-d, %Y · %-I:%M %p PT")


def _wrap_lines(draw, text, font, max_w, max_lines=2):
    words = SC._clean_text(text).split()
    if not words:
        return []
    lines = []
    cur = ""
    i = 0
    while i < len(words):
        w = words[i]
        cand = (cur + " " + w).strip()
        if not cur or draw.textlength(cand, font=font) <= max_w:
            cur = cand
            i += 1
            continue
        if len(lines) == max_lines - 1:
            # Last allowed line: keep ALL remaining words, ellipsize only if too wide
            rest = " ".join([cur] + words[i:])
            lines.append(SC._fit_text(draw, rest, font, max_w))
            return lines[:max_lines]
        lines.append(cur)
        cur = ""
    if cur:
        lines.append(SC._fit_text(draw, cur, font, max_w))
    return lines[:max_lines]


def _tone_colors(tone):
    if tone == "green":
        return GREEN, (16, 46, 36)
    if tone == "cyan":
        return TEAL, (15, 42, 48)
    if tone == "red":
        return RED, (56, 20, 26)
    return AMBER, (52, 38, 16)


def _grade_display(grade):
    g = str(grade or "Partial").strip()
    if g == "Needs Cleanup":
        return "CLEANUP", 40
    if g == "Partial":
        return "PARTIAL", 40
    return g, 64


def render_wrapped_card(info, out_path):
    """Render a 1200x675 Costco Cat 2026 Wallet Wrapped PNG card."""
    img = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(img)

    # Top gold accent stripe
    draw.rectangle([0, 0, W, 6], fill=GOLD)

    # Header chrome
    f_brand = _font(21, bold=True)
    f_pill = _font(15, bold=True)
    f_right = _font(15, bold=False)

    draw.rounded_rectangle([40, 24, 58, 46], radius=5, fill=GOLD)
    draw.text((68, 24), "COSTCO CAT ($CCAT)", font=f_brand, fill=GOLD)

    badge_txt = "2026 WALLET WRAPPED"
    bw = int(draw.textlength(badge_txt, font=f_pill)) + 28
    draw.rounded_rectangle([318, 22, 318 + bw, 50], radius=14, fill=(20, 34, 56), outline=TEAL, width=2)
    draw.text((332, 27), badge_txt, font=f_pill, fill=TEAL)

    rt = SC._clean_text(info.get("checked_at") or _pt_stamp())
    rw = draw.textlength(rt, font=f_right)
    draw.text((W - 40 - rw, 28), rt, font=f_right, fill=TEXT_MUTED)
    draw.line([(40, 64), (W - 40, 64)], fill=BORDER, width=1)

    # Hero card (y: 80..236)
    accent, tint = _tone_colors(info.get("grade_tone"))
    draw.rounded_rectangle([40, 80, W - 40, 236], radius=16, fill=PANEL, outline=BORDER, width=2)

    # Left side of hero
    f_kicker = _font(14, bold=True)
    f_title = _font(32, bold=True)
    f_sub = _font(17, bold=False)

    wallet_short = SC._clean_text(info.get("wallet_short") or "Solana Wallet")
    persona = SC._clean_text(info.get("persona") or "Solana Explorer")
    reason = SC._clean_text(info.get("grade_reason") or "")

    draw.text((66, 98), f"PUBLIC WALLET  ·  {wallet_short}", font=f_kicker, fill=GOLD)
    draw.text((66, 122), SC._fit_text(draw, f"2026 Persona: {persona}", f_title, 760), font=f_title, fill=TEXT_MAIN)

    reason_lines = _wrap_lines(draw, reason, f_sub, 760, max_lines=2)
    ry = 168
    for ln in reason_lines:
        draw.text((66, ry), ln, font=f_sub, fill=TEXT_SUB)
        ry += 24

    # Right side of hero: 2026 Safety Grade Box
    gx1, gy1, gx2, gy2 = W - 310, 96, W - 58, 220
    draw.rounded_rectangle([gx1, gy1, gx2, gy2], radius=14, fill=tint, outline=accent, width=2)

    f_ghead = _font(13, bold=True)
    ghead = "2026 SAFETY GRADE"
    ghw = draw.textlength(ghead, font=f_ghead)
    draw.text(((gx1 + gx2 - ghw) / 2, gy1 + 12), ghead, font=f_ghead, fill=TEXT_SUB)

    g_txt, g_size = _grade_display(info.get("grade"))
    f_gbig = _font(g_size, bold=True)
    gbw = draw.textlength(g_txt, font=f_gbig)
    y_big = gy1 + (30 if g_size >= 60 else 42)
    draw.text(((gx1 + gx2 - gbw) / 2, y_big), g_txt, font=f_gbig, fill=accent)

    # 6-tile grid (2 rows x 3 cols)
    sol_val = f"{info['sol_balance']:.4f} SOL" if info.get("sol_balance") is not None else "RPC Busy"
    sol_sub = "Live public balance" if info.get("balance_ok") else "Rate-limited"

    tok_val = f"{info['active_tokens']} Active" if info.get("active_tokens") is not None else "RPC Busy"
    dust_n = info.get("spam_dust_count")
    tok_sub = f"{dust_n} dust / tiny balance(s)" if dust_n is not None else "Token check partial"

    emp_n = info.get("empty_accounts")
    rent_s = info.get("locked_rent_sol")
    emp_val = f"{emp_n} Empty" if emp_n is not None else "RPC Busy"
    emp_sub = f"~{rent_s:.4f} SOL locked in rent" if rent_s is not None else "Rent check partial"

    del_n = info.get("delegate_count")
    if del_n is None:
        del_val, del_sub, del_col = "RPC Busy", "Could not verify delegates", AMBER
    elif del_n == 0:
        del_val, del_sub, del_col = "0 Active", "No open token approvals", GREEN
    else:
        del_val, del_sub, del_col = f"{del_n} ACTIVE!", "Review & revoke unknown", RED

    tx_n = info.get("tx_count")
    if tx_n is None:
        act_val = "RPC Busy"
        act_sub = "History rate-limited"
    else:
        act_val = f"{tx_n} Txs" + (" (Cap)" if info.get("tx_capped") else "")
        act_sub = info.get("date_span_label") or f"Last {tx_n} transactions"

    keys = ("acc_ok", "balance_ok", "spl_ok", "t22_ok", "sigs_ok") if "acc_ok" in info else ("balance_ok", "spl_ok", "t22_ok", "sigs_ok")
    ok_cnt = sum(1 for k in keys if info.get(k))
    if ok_cnt == len(keys) and not info.get("partial_rpc"):
        rpc_val, rpc_sub, rpc_col = f"{len(keys)} / {len(keys)} Full", "All public RPC checks passed", TEAL
    else:
        rpc_val, rpc_sub, rpc_col = f"{ok_cnt} / {len(keys)} Partial", "Grade capped (never A)", AMBER

    tiles = [
        ("SOL BALANCE", sol_val, sol_sub, GOLD),
        ("ACTIVE TOKENS", tok_val, tok_sub, CYAN),
        ("EMPTY ACCOUNTS", emp_val, emp_sub, AMBER if (emp_n or 0) >= 5 else TEXT_MAIN),
        ("TOKEN APPROVALS", del_val, del_sub, del_col),
        ("ACTIVITY CHECKED", act_val, act_sub, TEXT_MAIN),
        ("DATA COVERAGE", rpc_val, rpc_sub, rpc_col),
    ]

    col_w = 356
    row_h = 132
    gap_x = 26
    gap_y = 20
    start_x = 40
    start_y = 258

    f_tlabel = _font(13, bold=True)
    f_tval = _font(28, bold=True)
    f_tsub = _font(15, bold=False)

    for idx, (label, val, sub, val_col) in enumerate(tiles):
        r = idx // 3
        c = idx % 3
        x1 = start_x + c * (col_w + gap_x)
        y1 = start_y + r * (row_h + gap_y)
        x2 = x1 + col_w
        y2 = y1 + row_h

        draw.rounded_rectangle([x1, y1, x2, y2], radius=14, fill=PANEL_DARK, outline=BORDER, width=2)
        # Subtle left accent bar
        draw.rounded_rectangle([x1 + 10, y1 + 18, x1 + 15, y2 - 18], radius=3, fill=val_col)
        draw.text((x1 + 28, y1 + 18), label, font=f_tlabel, fill=TEXT_MUTED)
        draw.text((x1 + 28, y1 + 46), SC._fit_text(draw, val, f_tval, col_w - 44), font=f_tval, fill=val_col)
        draw.text((x1 + 28, y1 + 90), SC._fit_text(draw, sub, f_tsub, col_w - 44), font=f_tsub, fill=TEXT_SUB)

    # Footer bar (y: 568..645)
    draw.line([(40, 568), (W - 40, 568)], fill=BORDER, width=1)
    f_foot = _font(14, bold=False)
    f_foot_b = _font(14, bold=True)

    left_f = "Read-only public check  ·  Never share seed phrases"
    right_f = "costcocat.com  ·  NFA, DYOR  ·  Not affiliated with Costco Wholesale"
    draw.text((40, 594), left_f, font=f_foot, fill=TEXT_MUTED)
    rfw = draw.textlength(right_f, font=f_foot_b)
    draw.text((W - 40 - rfw, 594), right_f, font=f_foot_b, fill=GOLD)

    # Bottom accent bar
    draw.rectangle([0, H - 6, W, H], fill=TEAL)

    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    img.save(out_path, "PNG", optimize=True)
    return out_path
