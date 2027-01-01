"""Render one question card per bank entry (does NOT reveal the answer). Output: cards/qNN.png (1080x1080)."""
import json, sys, textwrap
sys.path.insert(0, "/workspace/telegram/growth_plan_2026-12-09")
from PIL import Image, ImageDraw, ImageFont
import importlib.util
src = open("/workspace/telegram/growth_plan_2026-12-09/make_growth_plan_graphics.py").read().split("# 1) Cat Safety Quiz")[0]
ns = {"__name__": "g"}; exec(src.replace('OUT="graphics/"', 'OUT=""'), ns)
inter, anton, base, card, header, footer, mascot_img, fit_font = (ns[k] for k in ["inter","anton","base","card","header","footer","mascot_img","fit_font"])
CREAM, GOLD, RED = ns["CREAM"], ns["GOLD"], ns["RED"]
bank = json.load(open("/workspace/telegram/safety_quiz/bank.json"))
for q in bank:
    W = H = 1080; im, d = base(W, H); header(d, W, f"CAT SAFETY QUIZ  ·  #{q['id']}", "One tap to answer")
    topic = q["topic"]; words = topic.split()
    lines = [topic] if len(topic) <= 12 else [" ".join(words[:len(words)//2 or 1]), " ".join(words[len(words)//2 or 1:])]
    y = 125
    for i, l in enumerate(lines[:2]):
        f = fit_font(d, l, anton, 120, 620 if i < 2 else 900)
        d.text((48, y), l, font=f, fill=CREAM if i == 0 else GOLD); y += f.size + 8
    m = mascot_img(300); im.paste(m, (W - m.width - 30, 115), m)
    qy = max(y + 10, 400)
    for ln in textwrap.wrap(q["q"], 52)[:4]:
        d.text((48, qy), ln, font=inter(34, "Bold"), fill=CREAM); qy += 44
    oy = max(qy + 24, 560)
    for L, t in zip("ABCD", q["options"]):
        card(d, 48, oy, W - 48, oy + 84)
        d.ellipse([68, oy + 12, 128, oy + 72], fill=RED); lf = anton(36); d.text((98 - d.textlength(L, font=lf) / 2, oy + 16), L, font=lf, fill=CREAM)
        f = fit_font(d, t, lambda z: inter(z, "Bold"), 32, W - 48 - 160 - 24); d.text((156, oy + 22), t, font=f, fill=CREAM)
        oy += 98
    footer(d, W, H, "Answer in the poll below  ·  Admins never DM first  ·  NFA  ·  Not affiliated with Costco Wholesale")
    assert oy < H - 90, (q["id"], oy)
    im.save(f"/workspace/telegram/safety_quiz/cards/q{q['id']:02d}.png")
print("cards", len(bank))
