#!/usr/bin/env python3
"""Costco Cat Safety Certificate generator (Pillow) for server / bot-side use.

Examples:
    python3 generate_certificate.py --name "@yourname" --score 6 --out cert.png
    python3 generate_certificate.py --name "Cat Lover" --score 4 --date 2026-12-19 --out cert.png

Creates a 1200x1500 RGB PNG with the display name, score, rank, date,
Costco Cat mascot, costcocat.com, the official $CCAT contract address,
and the NFA / not affiliated with Costco Wholesale line.
No network access is used.
"""
import argparse
import datetime as dt
import os
import re
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
MASCOT = os.path.join(HERE, "assets", "ccat_mascot.jpg")
OFFICIAL_CA = "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH"
BOT = "@CostcopussycatCCAT_bot"
TOTAL = 6
W, H = 1200, 1500

ORANGE = (252, 137, 28)
RED = (227, 39, 43)
WHITE = (255, 255, 255)
CREAM = (255, 217, 168)
GREY = (207, 207, 207)
DIM = (154, 154, 154)

FONT_DIRS = ["/usr/share/fonts/truetype/dejavu", "/usr/share/fonts/truetype/liberation", "/usr/share/fonts"]


def _font(bold, size):
    names = ["DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf"] if bold else ["DejaVuSans.ttf", "LiberationSans-Regular.ttf"]
    for d in FONT_DIRS:
        for n in names:
            p = os.path.join(d, n)
            if os.path.exists(p):
                return ImageFont.truetype(p, size)
    for root, _, files in os.walk("/usr/share/fonts"):
        for f in files:
            if f.lower().endswith((".ttf", ".otf")) and (("bold" in f.lower()) == bold):
                return ImageFont.truetype(os.path.join(root, f), size)
    return ImageFont.load_default()


def _mono(size):
    for p in ["/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", "/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf"]:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return _font(True, size)


def clean_name(name):
    name = re.sub(r"[\x00-\x1f\x7f]", "", str(name or "")).strip()[:24]
    return name or "Costco Cat Member"


def rank_for(score):
    if score == TOTAL:
        return "Costco Cat Safety Certified"
    if score >= 4:
        return "Costco Cat Safety Trained"
    return "Costco Cat Safety Learner"


def _center(draw, text, y, font, fill):
    w = draw.textlength(text, font=font)
    draw.text(((W - w) / 2, y), text, font=font, fill=fill)


def _fit(draw, text, max_w, start, bold=True):
    size = start
    while size > 18:
        f = _font(bold, size)
        if draw.textlength(text, font=f) <= max_w:
            return f
        size -= 2
    return _font(bold, 18)


def make_certificate(name, score, date=None, out="certificate.png", mascot=MASCOT):
    score = int(score)
    if not 0 <= score <= TOTAL:
        raise ValueError("score must be between 0 and %d" % TOTAL)
    name = clean_name(name)
    if date is None:
        d = dt.date.today()
    elif isinstance(date, dt.date):
        d = date
    else:
        d = dt.date.fromisoformat(str(date))
    date_str = "%s %d, %d" % (d.strftime("%B"), d.day, d.year)

    img = Image.new("RGB", (W, H), (5, 5, 5))
    px = img.load()
    for y in range(H):  # vertical gradient #141414 -> #050505
        v = int(20 - 15 * y / (H - 1))
        for x in range(W):
            px[x, y] = (v, v, v)
    dr = ImageDraw.Draw(img)
    dr.rectangle([30, 30, W - 31, H - 31], outline=ORANGE, width=14)
    dr.rectangle([56, 56, W - 57, H - 57], outline=RED, width=4)

    _center(dr, "COSTCO CAT", 100, _font(True, 40), ORANGE)
    _center(dr, "SAFETY CERTIFICATE", 160, _font(True, 78), WHITE)
    _center(dr, "Safety Escape Room", 255, _font(False, 34), CREAM)

    if mascot and os.path.exists(mascot):
        m = Image.open(mascot).convert("RGB")
        mh = 380
        mw = int(m.width * mh / m.height)
        m = m.resize((mw, mh), Image.LANCZOS)
        img.paste(m, ((W - mw) // 2, 305))

    _center(dr, "This certifies that", 715, _font(False, 32), GREY)
    _center(dr, name, 760, _fit(dr, name, 980, 84), ORANGE)
    dr.line([200, 865, 1000, 865], fill=ORANGE, width=3)

    _center(dr, rank_for(score), 895, _font(True, 52), WHITE)
    _center(dr, "Score: %d / %d rooms escaped safely" % (score, TOTAL), 965, _font(True, 44), CREAM)

    # star row drawn as shapes (font-independent)
    def star(cx, cy, r, fill, outline=None):
        import math
        pts = []
        for i in range(10):
            ang = -math.pi / 2 + i * math.pi / 5
            rr = r if i % 2 == 0 else r * 0.45
            pts.append((cx + rr * math.cos(ang), cy + rr * math.sin(ang)))
        if fill:
            dr.polygon(pts, fill=fill)
        else:
            dr.line(pts + [pts[0]], fill=outline, width=3)

    gap = 80
    x0 = W / 2 - gap * (TOTAL - 1) / 2
    for i in range(TOTAL):
        if i < score:
            star(x0 + i * gap, 1055, 30, ORANGE)
        else:
            star(x0 + i * gap, 1055, 30, None, ORANGE)

    _center(dr, "Completed on " + date_str, 1110, _font(False, 32), GREY)

    dr.rectangle([110, 1175, W - 110, 1295], fill=(29, 29, 29), outline=ORANGE, width=2)
    _center(dr, "Official $CCAT contract address (always verify!)", 1190, _font(True, 28), WHITE)
    _center(dr, OFFICIAL_CA, 1236, _mono(30), ORANGE)

    _center(dr, "costcocat.com", 1325, _font(True, 36), WHITE)
    _center(dr, "Free safety tools in Telegram: " + BOT, 1372, _font(False, 24), DIM)
    _center(dr, "Not financial advice. Not affiliated with Costco Wholesale.", 1408, _font(False, 22), DIM)

    out_dir = os.path.dirname(os.path.abspath(out))
    os.makedirs(out_dir, exist_ok=True)
    img.save(out, "PNG", optimize=True)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="Generate a Costco Cat Safety Certificate PNG.")
    ap.add_argument("--name", default="Costco Cat Member", help="display name or handle (max 24 chars)")
    ap.add_argument("--score", type=int, required=True, help="score from 0 to 6")
    ap.add_argument("--date", default=None, help="YYYY-MM-DD (default: today)")
    ap.add_argument("--out", default="certificate.png", help="output PNG path")
    a = ap.parse_args(argv)
    try:
        p = make_certificate(a.name, a.score, a.date, a.out)
    except (ValueError, TypeError) as e:
        print("Error: %s" % e, file=sys.stderr)
        return 2
    print(p)
    return 0


if __name__ == "__main__":
    sys.exit(main())
