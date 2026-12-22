import json, re
B = "https://www.costcocat.com/post/"
CA = "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH"

def runs(text):
    out = []
    pat = re.compile(r"(\*\*[^*]+\*\*|\[[^\]]+\]\([^)]+\)|`[^`]+`)")
    for part in pat.split(text):
        if not part:
            continue
        dec = []
        if part.startswith("**"):
            part = part[2:-2]; dec.append({"type": "BOLD", "fontWeightValue": 700})
        elif part.startswith("["):
            m = re.match(r"\[([^\]]+)\]\(([^)]+)\)", part)
            part = m.group(1)
            dec.append({"type": "LINK", "linkData": {"link": {"url": m.group(2), "target": "SELF" if "costcocat.com" in m.group(2) else "BLANK"}}})
        elif part.startswith("`"):
            part = part[1:-1]; dec.append({"type": "BOLD", "fontWeightValue": 700})
        out.append({"type": "TEXT", "id": "", "nodes": [], "textData": {"text": part, "decorations": dec}})
    return out

def para(t=""):
    return {"type": "PARAGRAPH", "id": "", "nodes": runs(t) if t else [], "paragraphData": {"textStyle": {"textAlignment": "AUTO"}}}

def head(t, lvl=2):
    return {"type": "HEADING", "id": "", "nodes": runs(t), "headingData": {"level": lvl, "textStyle": {"textAlignment": "AUTO"}}}

def lst(items, ordered=False):
    return {"type": "ORDERED_LIST" if ordered else "BULLETED_LIST", "id": "", "nodes": [
        {"type": "LIST_ITEM", "id": "", "nodes": [para(i)]} for i in items]}

def quote(t):
    return {"type": "BLOCKQUOTE", "id": "", "nodes": [para(t)], "blockquoteData": {"indentation": 1}}

def divider():
    return {"type": "DIVIDER", "id": "", "nodes": [], "dividerData": {"lineStyle": "SINGLE", "width": "LARGE", "alignment": "CENTER"}}

def image(mid, w, h, alt):
    return {"type": "IMAGE", "id": "", "nodes": [], "imageData": {"containerData": {"width": {"size": "CONTENT"}, "alignment": "CENTER"}, "image": {"src": {"id": mid}, "width": w, "height": h}, "altText": alt}}

IMG = ("9d1798_7328f6b4e18f4ee0938adaa5450e62a9~mv2.jpg", 1518, 854, "Costco Cat ($CCAT) mascot in sunglasses and a red safety vest on a stack of boxes in a Warehouse, surrounded by gold coins")

def render(blocks):
    nodes = [image(*IMG), para()]
    for kind, *a in blocks:
        nodes.append({"p": para, "h2": lambda t: head(t, 2), "h3": lambda t: head(t, 3), "ul": lambda i: lst(i), "ol": lambda i: lst(i, True), "q": quote, "hr": divider}[kind](*a))
        if kind != "p":
            nodes.append(para())
    return {"nodes": nodes}
