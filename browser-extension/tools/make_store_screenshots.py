#!/usr/bin/env python3
"""Compose 3 crisp 1280x800 store screenshots from the real rendered popups."""
import os
from PIL import Image, ImageDraw, ImageFont, ImageFilter

KIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(KIT, "source_popup_previews")
OUT = os.path.join(KIT, "screenshots")
os.makedirs(OUT, exist_ok=True)
ICON = os.path.join(KIT, "chrome_build/icons/icon128.png")

F = "/usr/share/fonts/truetype/sand-box/google/"
def font(kind, size):
    paths = {
        "bold": "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "reg": "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "mono": "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    }
    return ImageFont.truetype(paths[kind], size)

INK = (43, 33, 24)
MUTED = (110, 92, 76)

def gradient(w, h, top, bot):
    im = Image.new("RGB", (w, h), top)
    d = ImageDraw.Draw(im)
    for y in range(h):
        t = y / (h - 1)
        d.line([(0, y), (w, y)], fill=tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3)))
    return im

def rounded_shadow(canvas, box, radius, blur=18, alpha=70, offset=(0, 10)):
    sh = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(sh)
    x0, y0, x1, y1 = box
    d.rounded_rectangle([x0 + offset[0], y0 + offset[1], x1 + offset[0], y1 + offset[1]], radius, fill=(60, 30, 0, alpha))
    sh = sh.filter(ImageFilter.GaussianBlur(blur))
    canvas.paste(sh, (0, 0), sh)

def wrap(draw, text, fnt, maxw):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if draw.textlength(t, font=fnt) <= maxw:
            cur = t
        else:
            lines.append(cur); cur = w
    if cur: lines.append(cur)
    return lines

def browser_frame(canvas, x, y, w, h, url, badge_text, badge_color, page_tint):
    d = ImageDraw.Draw(canvas)
    rounded_shadow(canvas, (x, y, x + w, y + h), 16)
    d = ImageDraw.Draw(canvas)
    d.rounded_rectangle([x, y, x + w, y + h], 16, fill=(255, 255, 255), outline=(225, 214, 202), width=2)
    bar_h = 46
    d.rounded_rectangle([x, y, x + w, y + bar_h + 16], 16, fill=(241, 236, 230))
    d.rectangle([x, y + bar_h, x + w, y + bar_h + 1], fill=(222, 212, 201))
    for i, c in enumerate([(255, 95, 87), (254, 188, 46), (40, 200, 64)]):
        cx = x + 24 + i * 22
        d.ellipse([cx - 7, y + bar_h // 2 - 7, cx + 7, y + bar_h // 2 + 7], fill=c)
    ax0, ax1 = x + 96, x + w - 70
    d.rounded_rectangle([ax0, y + 9, ax1, y + bar_h - 9], 14, fill=(255, 255, 255), outline=(214, 204, 193))
    # lock
    lx = ax0 + 16
    d.rounded_rectangle([lx, y + 22, lx + 11, y + 31], 2, fill=(120, 110, 100))
    d.arc([lx + 2, y + 15, lx + 9, y + 25], 180, 360, fill=(120, 110, 100), width=2)
    d.text((lx + 20, y + bar_h // 2), url, font=font("reg", 17), fill=(60, 52, 44), anchor="lm")
    # toolbar extension icon with badge
    icon = Image.open(ICON).convert("RGBA").resize((28, 28), Image.LANCZOS)
    ix, iy = x + w - 50, y + bar_h // 2 - 14
    canvas.paste(icon, (ix, iy), icon)
    if badge_text:
        bf = font("bold", 10)
        bw = int(d.textlength(badge_text, font=bf)) + 10
        bx1 = x + w - 8
        bx0 = bx1 - bw
        by0 = iy + 16
        d.rounded_rectangle([bx0, by0, bx1, by0 + 14], 4, fill=badge_color, outline=(255, 255, 255), width=1)
        d.text(((bx0 + bx1) / 2, by0 + 7), badge_text, font=bf, fill=(255, 255, 255), anchor="mm")
    # page area
    d.rectangle([x + 2, y + bar_h + 2, x + w - 2, y + h - 16], fill=page_tint)
    d.pieslice([x, y + h - 32, x + 32, y + h], 90, 180, fill=(255, 255, 255))
    d.rectangle([x + 16, y + h - 16, x + w - 16, y + h - 2], fill=(255, 255, 255))
    return (ix, iy)

def paste_popup(canvas, name, right, top, target_h):
    p = Image.open(os.path.join(SRC, f"popup_full_{name}.png")).convert("RGB")
    # crop trailing empty background
    W, H = p.size
    bg = p.getpixel((5, H - 1))
    last = max(yy for yy in range(H) if any(p.getpixel((xx, yy)) != bg for xx in range(0, W, 3)))
    p = p.crop((0, 0, W, min(H, last + 24)))
    scale = target_h / p.size[1]
    p = p.resize((round(p.size[0] * scale), target_h), Image.LANCZOS)
    x = right - p.size[0]
    # border + shadow
    rounded_shadow(canvas, (x, top, x + p.size[0], top + p.size[1]), 10, blur=16, alpha=90, offset=(0, 8))
    mask = Image.new("L", p.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, p.size[0] - 1, p.size[1] - 1], 10, fill=255)
    canvas.paste(p, (x, top), mask)
    ImageDraw.Draw(canvas).rounded_rectangle([x, top, x + p.size[0] - 1, top + p.size[1] - 1], 10, outline=(200, 188, 176), width=2)
    return (x, top, p.size)

def chip(d, x, y, text, fill, fg=(255, 255, 255), size=20):
    f = font("bold", size)
    w = int(d.textlength(text, font=f)) + 28
    h = size + 18
    d.rounded_rectangle([x, y, x + w, y + h], h // 2, fill=fill)
    d.text((x + w / 2, y + h / 2), text, font=f, fill=fg, anchor="mm")
    return w

SHOTS = [
    dict(name="scam", out="screenshot_1_scam_warning_1280x800.png",
         kicker="RED = SCAM", kicker_color=(217, 48, 37),
         title=["Land on a known", "scam site?", "You'll see it fast."],
         body="If the site in your tab is on our local list of known crypto phishing and wallet-drainer domains, the badge turns red SCAM and the popup says: do not connect.",
         url="0-chain.com", badge="SCAM", badge_color=(217, 48, 37), tint=(255, 241, 240),
         foot="Example phishing domain from the bundled list."),
    dict(name="safe", out="screenshot_2_safe_costcocat_1280x800.png",
         kicker="GREEN = SAFE", kicker_color=(30, 142, 62),
         title=["Green SAFE means", "the official", "Costco Cat site."],
         body="SAFE is only shown for costcocat.com and a short trusted allowlist. The popup also shows the official $CCAT contract address so you can double-check.",
         url="costcocat.com", badge="SAFE", badge_color=(30, 142, 62), tint=(240, 250, 243),
         foot="Official site: costcocat.com"),
    dict(name="notlisted", out="screenshot_3_not_listed_readonly_1280x800.png",
         kicker="GRAY = NOT LISTED", kicker_color=(100, 116, 139),
         title=["Unknown site?", "It says NOT LISTED,", "never a false SAFE."],
         body="A site that isn't on our scam list or allowlist gets a neutral gray NOT LISTED, with a reminder to double-check the URL before connecting a wallet.",
         url="example.com", badge="INFO", badge_color=(100, 116, 139), tint=(246, 247, 249),
         foot="100% Read-Only  /  No Wallet Connect", highlight_foot=True),
]

for s in SHOTS:
    c = gradient(1280, 800, (255, 246, 234), (255, 232, 208))
    d = ImageDraw.Draw(c)
    # brand row
    icon = Image.open(ICON).convert("RGBA").resize((56, 56), Image.LANCZOS)
    c.paste(icon, (64, 52), icon)
    d.text((132, 66), "Costco Cat Safety Check", font=font("bold", 26), fill=INK, anchor="lm")
    d.text((132, 96), "Read-only browser extension", font=font("reg", 18), fill=MUTED, anchor="lm")
    chip(d, 64, 150, s["kicker"], s["kicker_color"], size=18)
    y = 215
    for line in s["title"]:
        d.text((64, y), line, font=font("bold", 50), fill=INK)
        y += 62
    y += 14
    for line in wrap(d, s["body"], font("reg", 23), 540):
        d.text((64, y), line, font=font("reg", 23), fill=(70, 56, 44))
        y += 34
    # footer line
    if s.get("highlight_foot"):
        fy = 712
        f = font("bold", 24)
        w = int(d.textlength(s["foot"], font=f)) + 40
        d.rounded_rectangle([64, fy, 64 + w, fy + 52], 26, fill=(43, 33, 24))
        d.text((64 + w / 2, fy + 26), s["foot"], font=f, fill=(255, 255, 255), anchor="mm")
    else:
        d.text((64, 736), s["foot"], font=font("reg", 19), fill=MUTED, anchor="lm")
    d.text((64, 786), "Not affiliated with Costco. Not financial advice.", font=font("reg", 15), fill=(150, 130, 112), anchor="lm")

    # browser mock on right
    bx, by, bw, bh = 660, 56, 580, 700
    browser_frame(c, bx, by, bw, bh, s["url"], s["badge"], s["badge_color"], s["tint"])
    paste_popup(c, s["name"], bx + bw - 22, by + 46 + 8, 628)
    c.save(os.path.join(OUT, s["out"]), optimize=True)
    print(s["out"], c.size)
