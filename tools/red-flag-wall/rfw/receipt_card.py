"""1200x675 PNG receipt card, a Pillow redraw of the Red-Flag Wall web app canvas in src/lib/receiptCard.ts
(same layout, colours and text). `record_draw` replays the same drawing steps into a call log so the layout can be
compared with the TypeScript canvas calls (parity_ref.mjs uses the same fixed text-width metric)."""
import io
import re

from PIL import Image, ImageDraw, ImageFont

from .share import build_receipt_card_model

_BOLD = ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]
_REG = ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
_MED = ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]


def _font(paths, size):
    for p in paths:
        try:
            return ImageFont.truetype(p, size)
        except OSError:
            continue
    return ImageFont.load_default()


def severity_color(severity):
    if severity == "Critical":
        return "#ff4d5e"
    if severity == "High":
        return "#ffbf3c"
    return "#79b8ff"


def _hex(c):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def _metric_width(text, font_spec):
    """Fixed text metric shared with parity_ref.mjs (not real font metrics)."""
    m = re.search(r"(\d+)px", font_spec)
    size = int(m.group(1)) if m else 16
    bold = 0.58 if re.match(r"^(700|800)", font_spec) else 0.52
    return len(text) * size * bold


class _Recorder:
    def __init__(self):
        self.log = []
        self.font = ""
        self.fill = ""
        self.align = "left"
        self.gradient = None

    def measure(self, t):
        return _metric_width(t, self.font)


def wrap_text(measure, text, max_width):
    words = [w for w in re.split("[" + re.escape(_ws()) + "]+", text) if w]
    lines, current = [], ""
    for word in words:
        nxt = current + " " + word if current else word
        if measure(nxt) <= max_width:
            current = nxt
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines[:2]


def _ws():
    from .jsutil import JS_WS_CHARS
    return JS_WS_CHARS


def draw_steps(model, measure, emit):
    """Run drawReceiptCard. emit(kind, *args) receives canvas calls; measure(text) gives width in current font."""
    width, height = model["width"], model["height"]
    emit("font", "")
    emit("fillStyle", "#0d1117")
    emit("fillRect", 0, 0, width, height)
    emit("gradient", 0, 0, width, 0)
    for stop in ((0, "#e31837"), (0.55, "#8c1024"), (1, "#005daa")):
        emit("stop", *stop)
    emit("fillRect", 0, 0, width, 92)
    emit("fillStyle", "#ffffff")
    emit("font", "700 28px system-ui, Segoe UI, sans-serif")
    emit("fillText", model["brand"], 48, 56)
    emit("fillStyle", "#161b22")
    emit("fillRect", 36, 116, width - 72, height - 168)
    emit("strokeStyle", "#30363d")
    emit("lineWidth", 2)
    emit("strokeRect", 36, 116, width - 72, height - 168)
    emit("fillStyle", "#e31837")
    emit("font", "700 18px system-ui, Segoe UI, sans-serif")
    emit("fillText", model["badge"], 64, 158)
    emit("fillStyle", "#e6edf3")
    emit("font", "800 40px system-ui, Segoe UI, sans-serif")
    title_lines = wrap_text(measure, model["title"], 860)
    for index, line in enumerate(title_lines):
        emit("fillText", line, 64, 214 + index * 46)
    meta_y = 292 if len(title_lines) > 1 else 258
    emit("font", "700 22px system-ui, Segoe UI, sans-serif")
    emit("fillStyle", severity_color(model["severity"]))
    emit("fillText", model["severity"].upper(), 64, meta_y)
    sev_w = measure(model["severity"].upper())
    emit("fillStyle", "#9da7b3")
    emit("fillText", "  \u00b7  %s  \u00b7  %s" % (model["chain"], model["ticker"]), 64 + sev_w, meta_y)
    emit("fillStyle", "#e6edf3")
    emit("font", "700 22px system-ui, Segoe UI, sans-serif")
    emit("fillText", "Top red flags", 64, meta_y + 52)
    emit("font", "500 22px system-ui, Segoe UI, sans-serif")
    for index, flag in enumerate(model["flags"]):
        y = meta_y + 96 + index * 58
        emit("fillStyle", "#e31837")
        emit("fillRect", 64, y - 18, 8, 28)
        emit("fillStyle", "#e6edf3")
        for line_index, line in enumerate(wrap_text(measure, flag, 980)):
            emit("fillText", line, 88, y + line_index * 26)
    emit("fillStyle", "#161b22")
    emit("fillRect", 0, height - 52, width, 52)
    emit("fillStyle", "#ffbf3c")
    emit("font", "700 18px system-ui, Segoe UI, sans-serif")
    emit("fillText", model["nfa"], 48, height - 20)
    emit("fillStyle", "#9da7b3")
    emit("align", "right")
    emit("fillText", model["site"], width - 48, height - 20)
    emit("align", "left")


def record_draw(model):
    rec = _Recorder()
    log = rec.log

    def emit(kind, *a):
        if kind == "font":
            rec.font = a[0]
        elif kind == "fillStyle":
            rec.fill = a[0]
            if a[0] == "" and False:
                pass
        elif kind == "align":
            rec.align = a[0]
        elif kind == "gradient":
            rec.fill = "gradient"
            log.append(["createLinearGradient", *a])
        elif kind == "stop":
            log.append(["addColorStop", *a])
        elif kind in ("fillRect", "strokeRect"):
            log.append([kind, rec.font, rec.fill, rec.align, *a])
        elif kind == "fillText":
            log.append(["fillText", rec.font, rec.fill, rec.align, *a])

    draw_steps(model, rec.measure, emit)
    return log


def _gradient(width, height, stops):
    img = Image.new("RGB", (width, height))
    px = img.load()
    cols = [_hex(c) for _, c in stops]
    pos = [p for p, _ in stops]
    line = []
    for x in range(width):
        t = x / max(1, width - 1)
        k = 0
        while k < len(pos) - 2 and t > pos[k + 1]:
            k += 1
        span = pos[k + 1] - pos[k]
        f = 0 if span == 0 else min(1, max(0, (t - pos[k]) / span))
        line.append(tuple(int(round(cols[k][j] + (cols[k + 1][j] - cols[k][j]) * f)) for j in range(3)))
    for y in range(height):
        for x in range(width):
            px[x, y] = line[x]
    return img


_FONT_FOR = {
    "700 28px system-ui, Segoe UI, sans-serif": (_BOLD, 28),
    "700 18px system-ui, Segoe UI, sans-serif": (_BOLD, 18),
    "800 40px system-ui, Segoe UI, sans-serif": (_BOLD, 40),
    "700 22px system-ui, Segoe UI, sans-serif": (_BOLD, 22),
    "500 22px system-ui, Segoe UI, sans-serif": (_REG, 22),
}


def render_receipt_card(study):
    model = build_receipt_card_model(study)
    width, height = model["width"], model["height"]
    img = Image.new("RGB", (width, height), "#0d1117")
    state = {"font": "", "fill": "#000000", "align": "left", "stroke": "#000000", "lw": 1}

    def measure(t):
        paths, size = _FONT_FOR.get(state["font"], (_REG, 16))
        return ImageDraw.Draw(img).textlength(t, font=_font(paths, size))

    draw = ImageDraw.Draw(img)

    def emit(kind, *a):
        if kind == "font":
            state["font"] = a[0]
        elif kind == "fillStyle":
            state["fill"] = a[0]
        elif kind == "strokeStyle":
            state["stroke"] = a[0]
        elif kind == "lineWidth":
            state["lw"] = a[0]
        elif kind == "align":
            state["align"] = a[0]
        elif kind == "gradient":
            img.paste(_gradient(width, 92, [(0, "#e31837"), (0.55, "#8c1024"), (1, "#005daa")]), (0, 0))
        elif kind == "fillRect":
            x, y, w, h = a
            if state["fill"] != "<gradient>":
                draw.rectangle((x, y, x + w - 1, y + h - 1), fill=state["fill"])
        elif kind == "strokeRect":
            x, y, w, h = a
            draw.rectangle((x, y, x + w, y + h), outline=state["stroke"], width=int(state["lw"]))
        elif kind == "fillText":
            text, x, y = a
            paths, size = _FONT_FOR.get(state["font"], (_REG, 16))
            anchor = "rs" if state["align"] == "right" else "ls"
            draw.text((x, y), text, font=_font(paths, size), fill=state["fill"], anchor=anchor)

    # header gradient fill sets fillStyle to gradient in canvas; emulate by marking
    def emit2(kind, *a):
        if kind == "gradient":
            emit("gradient", *a)
            state["fill"] = "<gradient>"
            return
        if kind == "stop":
            return
        emit(kind, *a)

    draw_steps(model, measure, emit2)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()
