"""1200x675 "Costco Cat Certified Rug-Proof" PNG badge, a Pillow redraw of the web app canvas in
src/lib/certificate.ts (same layout, colours and text). Data is normalized with normalize_certificate_data."""
import io

from PIL import Image, ImageDraw, ImageFont

from .data import CERT_HEIGHT, CERT_WIDTH
from .scoring import js_num_str
from .share import normalize_certificate_data

_BOLD = ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]
_REG = ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]


def _font(paths, size):
    for p in paths:
        try:
            return ImageFont.truetype(p, size)
        except OSError:
            continue
    return ImageFont.load_default()


def rank_color(rank):
    if rank == "Rug-Proof Legend":
        return "#3fd17a"
    if rank == "Sharp Scout":
        return "#ffbf3c"
    return "#ff4d5e"


def _hex(c):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def _gradient(width, height, stops, horizontal):
    img = Image.new("RGB", (width, height))
    px = img.load()
    cols = [_hex(c) for _, c in stops]
    pos = [p for p, _ in stops]
    n = width if horizontal else width + height
    line = []
    for i in range(n):
        t = i / max(1, n - 1)
        k = 0
        while k < len(pos) - 2 and t > pos[k + 1]:
            k += 1
        span = pos[k + 1] - pos[k]
        f = 0 if span == 0 else min(1, max(0, (t - pos[k]) / span))
        line.append(tuple(int(round(cols[k][j] + (cols[k + 1][j] - cols[k][j]) * f)) for j in range(3)))
    for y in range(height):
        for x in range(width):
            px[x, y] = line[x if horizontal else x + y]
    return img


def _fit(draw, text, paths, size, max_width):
    while size > 12:
        font = _font(paths, size)
        if draw.textlength(text, font=font) <= max_width:
            return font
        size -= 2
    return _font(paths, size)


def render_certificate(data):
    d = normalize_certificate_data(data)
    w, h = CERT_WIDTH, CERT_HEIGHT
    img = _gradient(w, h, [(0, "#0d1117"), (1, "#121820")], False)
    img.paste(_gradient(w, 92, [(0, "#e31837"), (0.55, "#8c1024"), (1, "#005daa")], True), (0, 0))
    draw = ImageDraw.Draw(img)
    base = "ls"  # left, baseline (canvas fillText default)

    draw.text((48, 56), "COSTCO CAT  \u00b7  RUG-PROOF SIMULATOR", font=_font(_BOLD, 28), fill="#ffffff", anchor=base)
    draw.rectangle((24, 116, 24 + w - 48, 116 + h - 148), outline="#30363d", width=3)
    draw.text((56, 156), "CERTIFICATE OF COMPLETION", font=_font(_BOLD, 18), fill="#9da7b3", anchor=base)
    draw.text((56, 214), "Costco Cat Certified Rug-Proof", font=_font(_BOLD, 40), fill="#e6edf3", anchor=base)
    draw.text((56, 268), "Awarded to", font=_font(_REG, 22), fill="#9da7b3", anchor=base)
    draw.text((56, 318), d["handle"], font=_fit(draw, d["handle"], _BOLD, 40, 880), fill="#ffffff", anchor=base)

    draw.rounded_rectangle((56, 352, 306, 470), radius=16, fill="#161b22", outline="#30363d", width=2)
    draw.text((76, 386), "FIRST-TRY SCORE", font=_font(_BOLD, 16), fill="#9da7b3", anchor=base)
    draw.text((76, 440), "%s / %s" % (js_num_str(d["score"]), js_num_str(d["total"])), font=_font(_BOLD, 42),
              fill="#e6edf3", anchor=base)

    color = rank_color(d["rank"])
    draw.rounded_rectangle((328, 352, 748, 470), radius=16, fill="#161b22", outline=color, width=2)
    draw.text((348, 386), "RANK", font=_font(_BOLD, 16), fill="#9da7b3", anchor=base)
    draw.text((348, 436), d["rank"], font=_font(_BOLD, 32), fill=color, anchor=base)

    draw.text((56, 512), "Completed " + str(d["completedOn"]), font=_font(_REG, 20), fill="#9da7b3", anchor=base)
    draw.text((56, 546), "EDUCATIONAL SIMULATION", font=_font(_BOLD, 18), fill="#ffbf3c", anchor=base)
    small = _font(_BOLD, 18)
    draw.text((56, 574), "NFA \u00b7 Research aid only", font=small, fill="#9da7b3", anchor=base)
    draw.text((56, 602), "costcocat.com", font=small, fill="#9da7b3", anchor=base)
    draw.text((56, 630), "Not affiliated with Costco Wholesale.", font=small, fill="#9da7b3", anchor=base)

    draw.ellipse((1048 - 78, 430 - 78, 1048 + 78, 430 + 78), fill="#1f2630", outline="#e31837", width=6)
    draw.text((1048, 424), js_num_str(d["total"]), font=_font(_BOLD, 22), fill="#e6edf3", anchor="ms")
    draw.text((1048, 448), "MISSIONS", font=_font(_BOLD, 14), fill="#e6edf3", anchor="ms")

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()
