#!/usr/bin/env python3
"""1080x1350 'how it works' explainer card for Cat Predictions (draft graphic, not posted)."""
from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1350
NAVY = (11, 16, 32); CARD = (20, 28, 50); STROKE = (42, 51, 72); RED = (227, 28, 35)
GOLD = (245, 180, 0); CREAM = (255, 248, 240); DIM = (170, 180, 200); GREEN = (95, 211, 141); SOFTRED = (243, 201, 201)
ANTON = "/usr/share/fonts/truetype/sand-box/google/Anton/Anton-Regular.ttf"
INTER = "/usr/share/fonts/truetype/sand-box/google/Inter/Inter-VariableFont_opsz,wght.ttf"
MASCOT = "/workspace/creative/remotion_test/public/mascot.png"
OUT = "/workspace/telegram/predict_bot/howitworks_card.png"

def inter(size, weight="Regular"):
    f = ImageFont.truetype(INTER, size)
    try: f.set_variation_by_name(weight)
    except Exception: pass
    return f
def anton(size): return ImageFont.truetype(ANTON, size)

im = Image.new("RGB", (W, H), NAVY); d = ImageDraw.Draw(im)
# faint CCAT pattern
pf = inter(22, "Bold")
for y in range(140, H, 120):
    for x in range(-20, W, 150):
        d.text((x + (60 if (y // 120) % 2 else 0), y), "$CCAT", font=pf, fill=(17, 23, 42))

# header
d.rectangle([0, 0, W, 118], fill=RED)
d.text((48, 26), "COSTCO CAT TELEGRAM  ·  FREE PREDICTION GAME", font=inter(24, "SemiBold"), fill=SOFTRED)
d.text((48, 60), "Play points only  ·  no money  ·  no purchase needed to play", font=inter(24, "Medium"), fill=CREAM)
badge = "TEST"; bf = inter(26, "Bold"); bw = d.textlength(badge, font=bf)
d.rounded_rectangle([W - 48 - bw - 36, 36, W - 48, 84], radius=24, fill=GOLD)
d.text((W - 48 - bw - 18, 44), badge, font=bf, fill=(26, 18, 0))

# title
d.text((48, 150), "CAT PREDICTIONS", font=anton(104), fill=CREAM)
d.text((48, 262), "HOW IT WORKS", font=anton(104), fill=GOLD)
d.text((48, 384), "Predict what happens next with free points.", font=inter(34, "Medium"), fill=DIM)

def card(x0, y0, x1, y1):
    d.rounded_rectangle([x0, y0, x1, y1], radius=26, fill=CARD, outline=STROKE, width=2)

# steps
steps = [("1", "PICK A MARKET", "/markets shows what's open"),
         ("2", "PUT FREE POINTS ON IT", "/predict 1 1 100"),
         ("3", "RIGHT CALLS", "split the points pool")]
y = 450; cw = 312; gap = 24
for i, (n, t, s) in enumerate(steps):
    x = 48 + i * (cw + gap)
    card(x, y, x + cw, y + 210)
    d.ellipse([x + 22, y + 22, x + 78, y + 78], fill=RED)
    nf = anton(40); nw = d.textlength(n, font=nf)
    d.text((x + 50 - nw / 2, y + 28), n, font=nf, fill=CREAM)
    d.text((x + 22, y + 100), t, font=inter(25, "Bold"), fill=CREAM)
    d.text((x + 22, y + 146), s, font=inter(23, "Medium"), fill=GOLD if s.startswith("/") else DIM)

# two boards
y2 = 690
card(48, y2, W - 48, y2 + 290)
d.text((76, y2 + 22), "TWO BOARDS", font=inter(24, "Bold"), fill=SOFTRED)
half = (W - 96) // 2
d.text((76, y2 + 66), "WEEKLY", font=anton(58), fill=CREAM)
d.text((76, y2 + 136), "/predictweek", font=inter(30, "Bold"), fill=GOLD)
d.text((76, y2 + 184), "Resets every Monday.", font=inter(26, "Medium"), fill=DIM)
d.text((76, y2 + 222), "A fresh race each week.", font=inter(26, "Medium"), fill=DIM)
x2 = 76 + half
d.line([x2 - 24, y2 + 60, x2 - 24, y2 + 260], fill=STROKE, width=2)
d.text((x2, y2 + 66), "ALL-TIME", font=anton(58), fill=CREAM)
d.text((x2, y2 + 136), "/predictall", font=inter(30, "Bold"), fill=GOLD)
d.text((x2, y2 + 184), "Never resets. Watch your", font=inter(26, "Medium"), fill=DIM)
d.text((x2, y2 + 222), "points grow.", font=inter(26, "Medium"), fill=DIM)

# badges + prizes
y3 = 1008
card(48, y3, 600, y3 + 170)
d.text((76, y3 + 20), "ALL-TIME BADGES", font=inter(24, "Bold"), fill=SOFTRED)
for i, (lab, col) in enumerate([("100", (205, 127, 50)), ("500", (192, 192, 192)), ("1,000", GOLD)]):
    cx = 120 + i * 170; cy = y3 + 100
    d.ellipse([cx - 40, cy - 40, cx + 40, cy + 40], fill=col, outline=CREAM, width=3)
    lf = inter(26, "Bold"); lw = d.textlength(lab, font=lf)
    d.text((cx - lw / 2, cy - 17), lab, font=lf, fill=(20, 20, 20))
card(624, y3, W - 48, y3 + 170)
d.text((652, y3 + 20), "PRIZES", font=inter(24, "Bold"), fill=SOFTRED)
d.text((652, y3 + 52), "Weekly top 3 win", font=anton(34), fill=GOLD)
d.text((652, y3 + 92), "CCAT NFTs", font=anton(34), fill=GOLD)
d.text((652, y3 + 132), "(hold 1M CCAT to win)", font=inter(22, "SemiBold"), fill=CREAM)

# mascot
m = Image.open(MASCOT).convert("RGBA")
bbox = m.getbbox(); m = m.crop(bbox)
mh = 250; mw = int(m.width * mh / m.height); m = m.resize((mw, mh))
im.paste(m, (W - mw - 20, 150), m)

# footer
d.rectangle([0, H - 92, W, H - 86], fill=GOLD)
d.text((48, H - 72), "NFA  ·  Points only  ·  No purchase needed to play", font=inter(28, "Bold"), fill=CREAM)
d.text((48, H - 36), "Free play points have no cash value and can't be bought, sold or exchanged.", font=inter(21, "Medium"), fill=DIM)
im.save(OUT); print(OUT, im.size)
