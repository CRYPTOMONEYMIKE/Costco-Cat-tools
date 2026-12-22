#!/usr/bin/env python3
"""Branded Costco Cat Safety Scorecard PNG renderer (1200x675, 16:9 X-ready).

Generates a crisp, high-contrast PNG card for any /scan <CA> result (Solana or EVM).
Zero overlapping text, zero banned words, 100% offline Pillow rendering.
"""
import os
import re
import time
from PIL import Image, ImageDraw, ImageFont

W, H = 1200, 675

FONT_DIR = "/usr/share/fonts/truetype/dejavu"
FONT_BOLD = os.path.join(FONT_DIR, "DejaVuSans-Bold.ttf")
FONT_REG = os.path.join(FONT_DIR, "DejaVuSans.ttf")
FONT_MONO_BOLD = os.path.join(FONT_DIR, "DejaVuSansMono-Bold.ttf")
FONT_MONO = os.path.join(FONT_DIR, "DejaVuSansMono.ttf")

MASCOT_PATH = "/workspace/costco_cat_tools/escape_room/assets/ccat_mascot.jpg"

try:
    import redflags as RF
    BANNED = RF.BANNED_WORDS
except Exception:  # pragma: no cover
    BANNED = re.compile(r"(?i)\b(scam\w*|rug|rugs|rugged|rugpull\w*|fraud\w*|paid shill\w*|avoid\w*)\b")

# Palette
BG = (11, 18, 32)          # #0B1220 deep navy
PANEL = (19, 29, 49)       # #131D31 slate card
PANEL_ALT = (24, 37, 62)   # #18253E subtle highlight
BORDER = (38, 55, 89)      # #263759 crisp border
TEXT_MAIN = (248, 250, 252)
TEXT_MUTED = (148, 163, 184)
GOLD = (245, 158, 11)      # #F59E0B Costco Cat accent
GREEN = (16, 185, 129)     # #10B981
AMBER = (245, 158, 11)     # #F59E0B
RED = (239, 68, 68)        # #EF4444
CYAN = (56, 189, 248)      # #38BDF8
BAR_BG = (30, 41, 59)


def _font(path, size):
    try:
        return ImageFont.truetype(path, size)
    except Exception:
        return ImageFont.load_default()


def _clean_text(s):
    """Strip non-BMP emoji (DejaVu lacks color emoji) and sanitize any banned word."""
    if not s:
        return ""
    # Replace common status icons with clean ASCII equivalents for crisp DejaVu rendering
    s = str(s)
    s = s.replace("—", "-").replace("–", "-").replace("…", "...")
    # Keep standard printable ASCII + Latin-1 + middle dot (·)
    s = "".join(ch for ch in s if (32 <= ord(ch) <= 126) or ch in ("·", "•", "°", "±", "×", "÷"))
    s = re.sub(r"\s+", " ", s).strip()
    if BANNED.search(s):
        s = BANNED.sub("high-risk", s)
    return s


def _fit_text(draw, text, font, max_w):
    """Ellipsize text cleanly so it never overflows max_w pixels."""
    text = _clean_text(text)
    if draw.textlength(text, font=font) <= max_w:
        return text
    ell = "..."
    lo, hi = 0, len(text)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if draw.textlength(text[:mid].rstrip() + ell, font=font) <= max_w:
            lo = mid
        else:
            hi = mid - 1
    return text[:lo].rstrip() + ell


def _wrap_lines(draw, text, font, max_w, max_lines=2):
    """Wrap text into at most max_lines fitting within max_w pixels."""
    words = _clean_text(text).split()
    if not words:
        return [""]
    lines = []
    cur = ""
    for w in words:
        cand = (cur + " " + w).strip()
        if draw.textlength(cand, font=font) <= max_w:
            cur = cand
        else:
            if cur:
                lines.append(cur)
                if len(lines) >= max_lines:
                    break
            cur = w
    if len(lines) < max_lines and cur:
        lines.append(cur)
    # Ellipsize last line if overflowed
    if lines:
        lines[-1] = _fit_text(draw, lines[-1], font, max_w)
    return lines[:max_lines]


def _score_color(score, max_score=100):
    pct = (score / max_score) if max_score else 0
    if pct >= 0.78:
        return GREEN
    if pct >= 0.50:
        return AMBER
    return RED


def _grade_text(score):
    if score >= 80:
        return "LOOKS CLEAN"
    if score >= 60:
        return "MIXED SIGNALS"
    if score >= 40:
        return "ELEVATED CAUTION"
    return "HIGH CAUTION"


def _paste_mascot(img, x, y, size=52):
    if not os.path.exists(MASCOT_PATH):
        return False
    try:
        m = Image.open(MASCOT_PATH).convert("RGBA")
        # Center-crop square
        side = min(m.size)
        left = (m.width - side) // 2
        top = (m.height - side) // 2
        m = m.crop((left, top, left + side, top + side)).resize((size, size), Image.LANCZOS)
        mask = Image.new("L", (size, size), 0)
        mdraw = ImageDraw.Draw(mask)
        mdraw.ellipse((0, 0, size - 1, size - 1), fill=255)
        img.paste(m, (x, y), mask)
        # Gold border ring
        d = ImageDraw.Draw(img)
        d.ellipse((x - 2, y - 2, x + size + 1, y + size + 1), outline=GOLD, width=2)
        return True
    except Exception:
        return False


def render_scan_card(payload, out_path):
    """Render a 1200x675 Costco Cat Safety Scorecard PNG and write it to out_path.

    payload keys:
      chain_label: str (e.g. "SOLANA", "BASE", "ETH", "BSC")
      symbol: str (e.g. "DGUY" or "CCAT")
      name: str (e.g. "Delivery Guy")
      ca: str (full contract address)
      score: int (0-100)
      mc_str: str (e.g. "$1.10M")
      liq_str: str (e.g. "$133.6K")
      vol_str: str (e.g. "$15.4K")
      pillars: list of 4 dicts: [{"title": str, "score": int, "max": int, "note": str}, ...]
      verdict: str (plain-English 1-2 line summary)
      checked_at: str (optional timestamp)
    """
    img = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(img)

    # Fonts
    f_brand = _font(FONT_BOLD, 24)
    f_sub = _font(FONT_REG, 15)
    f_badge = _font(FONT_BOLD, 16)
    f_score_big = _font(FONT_BOLD, 64)
    f_score_sub = _font(FONT_BOLD, 20)
    f_grade = _font(FONT_BOLD, 16)
    f_ticker = _font(FONT_BOLD, 28)
    f_name = _font(FONT_REG, 17)
    f_mono = _font(FONT_MONO, 15)
    f_metric_lbl = _font(FONT_REG, 13)
    f_metric_val = _font(FONT_BOLD, 19)
    f_sec_hdr = _font(FONT_BOLD, 15)
    f_pil_title = _font(FONT_BOLD, 18)
    f_pil_score = _font(FONT_MONO_BOLD, 18)
    f_pil_note = _font(FONT_REG, 14)
    f_verdict = _font(FONT_REG, 16)
    f_footer = _font(FONT_REG, 14)

    # Subtle top accent bar
    draw.rectangle((0, 0, W, 5), fill=GOLD)

    # ---------------- Header (y: 16..88) ----------------
    has_mascot = _paste_mascot(img, 36, 20, size=52)
    tx_brand = 104 if has_mascot else 36
    draw.text((tx_brand, 20), "COSTCO CAT SAFETY SCAN", font=f_brand, fill=TEXT_MAIN)
    draw.text((tx_brand, 50), "costcocat.com  ·  Automated On-Chain Token Scorecard", font=f_sub, fill=TEXT_MUTED)

    chain_label = _clean_text(payload.get("chain_label") or "SOLANA").upper()[:12]
    checked_at = _clean_text(payload.get("checked_at") or time.strftime("%b %-d, %Y · %-I:%M %p PT", time.localtime()))

    # Chain badge pill on top right
    badge_w = max(96, int(draw.textlength(chain_label, font=f_badge)) + 32)
    bx2 = W - 36
    bx1 = bx2 - badge_w
    chain_col = CYAN if chain_label == "BASE" else (GOLD if chain_label == "BSC" else GREEN if chain_label == "SOLANA" else (129, 140, 248))
    draw.rounded_rectangle((bx1, 20, bx2, 52), radius=16, fill=PANEL_ALT, outline=chain_col, width=2)
    btw = draw.textlength(chain_label, font=f_badge)
    draw.text((bx1 + (badge_w - btw) / 2, 26), chain_label, font=f_badge, fill=chain_col)

    # Timestamp right-aligned under badge
    ts_w = draw.textlength(checked_at, font=f_metric_lbl)
    draw.text((W - 36 - ts_w, 59), checked_at, font=f_metric_lbl, fill=TEXT_MUTED)

    # Header divider
    draw.line((36, 88, W - 36, 88), fill=BORDER, width=1)

    # ---------------- Left Hero Panel (x: 36..436, y: 106..580) ----------------
    lx1, ly1, lx2, ly2 = 36, 106, 436, 580
    draw.rounded_rectangle((lx1, ly1, lx2, ly2), radius=18, fill=PANEL, outline=BORDER, width=2)

    score = max(0, min(100, int(payload.get("score") or 0)))
    sc_col = _score_color(score, 100)
    grade_lbl = _clean_text(payload.get("grade_label") or _grade_text(score))

    # Score ring centered in top half of left panel
    cx, cy, r = 236, 214, 78
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=BG, outline=BAR_BG, width=12)
    # Draw progress arc (start at -90 deg = 12 o'clock)
    if score > 0:
        end_ang = -90 + int(360 * (score / 100.0))
        draw.arc((cx - r, cy - r, cx + r, cy + r), start=-90, end=end_ang, fill=sc_col, width=12)

    s_txt = str(score)
    sw = draw.textlength(s_txt, font=f_score_big)
    draw.text((cx - sw / 2, cy - 46), s_txt, font=f_score_big, fill=TEXT_MAIN)
    sub_txt = "/ 100"
    subw = draw.textlength(sub_txt, font=f_score_sub)
    draw.text((cx - subw / 2, cy + 22), sub_txt, font=f_score_sub, fill=TEXT_MUTED)

    # Grade pill under ring
    gw = min(340, int(draw.textlength(grade_lbl, font=f_grade)) + 34)
    gx1 = cx - gw / 2
    draw.rounded_rectangle((gx1, 306, gx1 + gw, 338), radius=16, fill=PANEL_ALT, outline=sc_col, width=2)
    gtw = draw.textlength(grade_lbl, font=f_grade)
    draw.text((cx - gtw / 2, 312), grade_lbl, font=f_grade, fill=sc_col)

    # Token ticker, name, CA
    sym = _clean_text(payload.get("symbol") or "TOKEN").lstrip("$")
    ticker_str = _fit_text(draw, f"${sym}", f_ticker, 360)
    tw_px = draw.textlength(ticker_str, font=f_ticker)
    draw.text((cx - tw_px / 2, 354), ticker_str, font=f_ticker, fill=TEXT_MAIN)

    name_str = _fit_text(draw, payload.get("name") or "", f_name, 360)
    if name_str and name_str.lower() != sym.lower():
        nw_px = draw.textlength(name_str, font=f_name)
        draw.text((cx - nw_px / 2, 389), name_str, font=f_name, fill=TEXT_MUTED)

    ca_full = _clean_text(payload.get("ca") or "")
    ca_short = f"{ca_full[:6]}...{ca_full[-6:]}" if len(ca_full) > 16 else ca_full
    caw = draw.textlength(ca_short, font=f_mono)
    draw.text((cx - caw / 2, 416), ca_short, font=f_mono, fill=CYAN)

    # 3 Metric Tiles (MC / Liquidity / 24h Vol) at bottom of left panel
    metrics = [
        ("MARKET CAP", _clean_text(payload.get("mc_str") or "N/A")),
        ("LIQUIDITY", _clean_text(payload.get("liq_str") or "N/A")),
        ("24H VOL", _clean_text(payload.get("vol_str") or "N/A")),
    ]
    tile_w = 114
    tile_gap = 11
    tx0 = lx1 + 18
    ty1, ty2 = 458, 558
    for idx, (mlbl, mval) in enumerate(metrics):
        mx1 = tx0 + idx * (tile_w + tile_gap)
        mx2 = mx1 + tile_w
        draw.rounded_rectangle((mx1, ty1, mx2, ty2), radius=12, fill=BG, outline=BORDER, width=1)
        lw = draw.textlength(mlbl, font=f_metric_lbl)
        draw.text((mx1 + (tile_w - lw) / 2, ty1 + 16), mlbl, font=f_metric_lbl, fill=TEXT_MUTED)
        val_fit = _fit_text(draw, mval, f_metric_val, tile_w - 10)
        vw = draw.textlength(val_fit, font=f_metric_val)
        draw.text((mx1 + (tile_w - vw) / 2, ty1 + 48), val_fit, font=f_metric_val, fill=TEXT_MAIN)

    # ---------------- Right 4-Pillar Panel (x: 458..1164, y: 106..464) ----------------
    rx1, ry1, rx2, ry2 = 458, 106, 1164, 464
    draw.rounded_rectangle((rx1, ry1, rx2, ry2), radius=18, fill=PANEL, outline=BORDER, width=2)
    draw.text((rx1 + 26, ry1 + 18), "FOUR-PILLAR SAFETY BREAKDOWN", font=f_sec_hdr, fill=GOLD)
    draw.line((rx1 + 26, ry1 + 46, rx2 - 26, ry1 + 46), fill=BORDER, width=1)

    pillars = (payload.get("pillars") or [])[:4]
    row_y0 = ry1 + 58
    row_h = 74
    bar_x1 = rx1 + 26
    bar_x2 = rx2 - 26
    bar_w = bar_x2 - bar_x1

    for i, p in enumerate(pillars):
        y = row_y0 + i * row_h
        ptitle = _fit_text(draw, p.get("title") or f"Pillar {i+1}", f_pil_title, bar_w - 100)
        pscore = int(p.get("score") or 0)
        pmax = int(p.get("max") or 25)
        pcol = _score_color(pscore, pmax)
        pnote = _fit_text(draw, p.get("note") or "", f_pil_note, bar_w)

        draw.text((bar_x1, y), ptitle, font=f_pil_title, fill=TEXT_MAIN)
        sc_str = f"{pscore}/{pmax}"
        scw = draw.textlength(sc_str, font=f_pil_score)
        draw.text((bar_x2 - scw, y), sc_str, font=f_pil_score, fill=pcol)

        # Progress bar
        by1, by2 = y + 27, y + 40
        draw.rounded_rectangle((bar_x1, by1, bar_x2, by2), radius=6, fill=BAR_BG)
        fill_w = max(10 if pscore > 0 else 0, int(bar_w * max(0.0, min(1.0, pscore / float(pmax or 25)))))
        if fill_w > 0:
            draw.rounded_rectangle((bar_x1, by1, bar_x1 + fill_w, by2), radius=6, fill=pcol)

        # Note line below bar
        draw.text((bar_x1, y + 46), pnote, font=f_pil_note, fill=TEXT_MUTED)

    # ---------------- Plain-English Verdict Strip (x: 458..1164, y: 480..580) ----------------
    vx1, vy1, vx2, vy2 = 458, 480, 1164, 580
    draw.rounded_rectangle((vx1, vy1, vx2, vy2), radius=16, fill=PANEL_ALT, outline=sc_col, width=2)
    draw.text((vx1 + 22, vy1 + 13), "PLAIN-ENGLISH TAKEAWAY", font=f_sec_hdr, fill=sc_col)
    verdict_lines = _wrap_lines(draw, payload.get("verdict") or "Automated on-chain check complete. Always verify on-chain before trading.", f_verdict, (vx2 - vx1) - 44, max_lines=2)
    for idx, vl in enumerate(verdict_lines):
        draw.text((vx1 + 22, vy1 + 38 + idx * 24), vl, font=f_verdict, fill=TEXT_MAIN)

    # ---------------- Footer (y: 604..675) ----------------
    draw.line((36, 602, W - 36, 602), fill=BORDER, width=1)
    footer_left = "Automated on-chain check  ·  Not financial advice. DYOR. Not affiliated with Costco."
    footer_right = "@CostcopussycatCCAT_bot  ·  costcocat.com"
    draw.text((36, 622), footer_left, font=f_footer, fill=TEXT_MUTED)
    frw = draw.textlength(footer_right, font=f_footer)
    draw.text((W - 36 - frw, 622), footer_right, font=f_footer, fill=GOLD)

    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    img.save(out_path, format="PNG", optimize=True)
    return out_path
