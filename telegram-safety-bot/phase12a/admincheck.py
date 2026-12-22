"""Phase 12A #4 - Fake Admin / Impersonation Checker (/admincheck) + review-only group guard.

Zero API keys, stdlib only, fully offline. Never bans, mutes or deletes anything: the group
guard only returns a structured alert dict for admins to review.
"""

import re
import unicodedata

from . import scamcheck as _sc
from .safety import SECRET_WARNING, looks_like_secret, mask_banned_words

MAX_INPUT_CHARS = 4000

# Configurable default roster. Display names / @usernames / brand identities that impersonators copy.
# Pass live getChatAdministrators output to override with the real, current admin list.
DEFAULT_ADMIN_ROSTER = [
    {"name": "Costco Cat", "username": None, "id": None, "kind": "brand"},
    {"name": "Costco Pussy Cat", "username": "CostcoPussyCat", "id": None, "kind": "brand"},
    {"name": "Costco Cat Bot", "username": "CostcopussycatCCAT_bot", "id": None, "kind": "bot"},
    {"name": "Primeking001", "username": "Primeking001", "id": None, "kind": "admin"},
]

INVISIBLE_CHARS = {
    "\u200b": "zero-width space",
    "\u200c": "zero-width non-joiner",
    "\u200d": "zero-width joiner",
    "\u2060": "word joiner",
    "\u2061": "invisible function",
    "\u2062": "invisible times",
    "\u2063": "invisible separator",
    "\u2064": "invisible plus",
    "\ufeff": "zero-width no-break space (BOM)",
    "\u00ad": "soft hyphen",
    "\u180e": "Mongolian vowel separator",
    "\u034f": "combining grapheme joiner",
    "\ufe0e": "variation selector-15",
    "\ufe0f": "variation selector-16",
    "\u115f": "Hangul filler",
    "\u1160": "Hangul filler",
    "\u3164": "Hangul filler",
    "\uffa0": "halfwidth Hangul filler",
}
BIDI_CHARS = {
    "\u202a": "left-to-right embedding",
    "\u202b": "right-to-left embedding",
    "\u202c": "pop directional formatting",
    "\u202d": "left-to-right override",
    "\u202e": "right-to-left override",
    "\u2066": "left-to-right isolate",
    "\u2067": "right-to-left isolate",
    "\u2068": "first strong isolate",
    "\u2069": "pop directional isolate",
    "\u200e": "left-to-right mark",
    "\u200f": "right-to-left mark",
    "\u061c": "Arabic letter mark",
}

# Cyrillic / Greek / other lookalikes -> Latin
_CONFUSABLES = {
    "а": "a", "ɑ": "a", "α": "a", "à": "a", "á": "a", "â": "a", "ä": "a", "ã": "a", "å": "a", "ạ": "a",
    "ь": "b", "б": "b", "в": "b", "ʙ": "b", "β": "b", "ḃ": "b",
    "с": "c", "ϲ": "c", "ς": "c", "ć": "c", "č": "c", "ç": "c", "ⅽ": "c",
    "ԁ": "d", "ɗ": "d", "đ": "d", "ḋ": "d",
    "е": "e", "ё": "e", "ε": "e", "ҽ": "e", "є": "e", "℮": "e", "é": "e", "è": "e", "ê": "e", "ë": "e",
    "ɡ": "g", "ɢ": "g", "ğ": "g", "ġ": "g", "ԍ": "g",
    "һ": "h", "ʜ": "h", "н": "h", "ḣ": "h",
    "і": "i", "ї": "i", "ι": "i", "ӏ": "i", "í": "i", "ì": "i", "î": "i", "ï": "i", "ı": "i", "ɪ": "i", "ɩ": "i",
    "ј": "j", "ʝ": "j", "ϳ": "j",
    "к": "k", "κ": "k", "ĸ": "k", "ǩ": "k",
    "ʟ": "l", "ɭ": "l", "ł": "l", "ḷ": "l", "ӏ": "l",
    "м": "m", "ϻ": "m", "ṃ": "m", "ʍ": "m",
    "п": "n", "ո": "n", "η": "n", "ñ": "n", "ń": "n", "ṅ": "n",
    "о": "o", "ο": "o", "օ": "o", "ө": "o", "ǿ": "o", "ø": "o", "ó": "o", "ò": "o", "ô": "o", "ö": "o", "õ": "o", "σ": "o", "ο": "o",
    "р": "p", "ρ": "p", "ҏ": "p", "ṗ": "p",
    "ԛ": "q", "գ": "q",
    "г": "r", "ʀ": "r", "ɼ": "r", "ѓ": "r",
    "ѕ": "s", "ʂ": "s", "ś": "s", "š": "s", "ş": "s",
    "т": "t", "τ": "t", "ţ": "t", "ť": "t", "ṫ": "t",
    "υ": "u", "ц": "u", "ú": "u", "ù": "u", "û": "u", "ü": "u", "ս": "u", "μ": "u",
    "ν": "v", "ѵ": "v", "ʋ": "v", "ⅴ": "v",
    "ԝ": "w", "ѡ": "w", "ω": "w", "ɯ": "w", "ш": "w",
    "х": "x", "χ": "x", "ҳ": "x", "ẋ": "x",
    "у": "y", "ұ": "y", "γ": "y", "ү": "y", "ý": "y", "ÿ": "y", "ӯ": "y",
    "ʐ": "z", "ż": "z", "ž": "z", "ź": "z", "ζ": "z",
    # leetspeak digits often used in fake handles
    "0": "o", "1": "l", "3": "e", "4": "a", "5": "s", "7": "t", "$": "s",
}
# Capital Cyrillic letters that look like Latin capitals
for _k, _v in {"А": "a", "В": "b", "С": "c", "Е": "e", "Н": "h", "І": "i", "Ј": "j", "К": "k", "М": "m",
               "О": "o", "Р": "p", "Ѕ": "s", "Т": "t", "У": "y", "Х": "x", "Ԛ": "q", "Ԝ": "w", "Ԍ": "g"}.items():
    _CONFUSABLES.setdefault(_k, _v)

FAKE_ROLE_WORDS = [
    "support", "admin", "admins", "administrator", "official", "helpdesk", "mod", "mods",
    "moderator", "team", "staff", "service", "services", "helpcenter", "customer", "verify",
    "verification", "manager", "agent", "assist", "assistance",
]
_ROLE_RE = re.compile(
    r"(?:^|[_\W\d]|\A)(" + "|".join(sorted(FAKE_ROLE_WORDS, key=len, reverse=True)) + r")(?:$|[_\W\d])"
)

GOLDEN_RULE = "🐱 Golden rule: real Costco Cat admins NEVER DM you first, and nobody real ever asks for your seed phrase."
NFA = "Read-only name check. Not financial advice (NFA). Not affiliated with Costco Wholesale. 🛡️🐈"


# ------------------------------------------------------------------ normalization
def find_invisible(text):
    """Return list of (codepoint like 'U+200B', description) for invisible / bidi chars present."""
    out = []
    seen = set()
    for ch in str(text or ""):
        if ch in seen:
            continue
        if ch in INVISIBLE_CHARS or ch in BIDI_CHARS:
            seen.add(ch)
            out.append((f"U+{ord(ch):04X}", INVISIBLE_CHARS.get(ch) or BIDI_CHARS.get(ch)))
        elif unicodedata.category(ch) == "Cf" and ch not in seen:
            seen.add(ch)
            out.append((f"U+{ord(ch):04X}", "invisible format character"))
    return out


def strip_invisible(text):
    return "".join(
        ch for ch in str(text or "")
        if ch not in INVISIBLE_CHARS and ch not in BIDI_CHARS and unicodedata.category(ch) != "Cf"
    )


def skeleton(text, drop_separators=True):
    """Confusable skeleton: names that LOOK the same to a person map to the same string."""
    s = strip_invisible(text).strip().lstrip("@").strip()
    s = unicodedata.normalize("NFKC", s)  # fullwidth, math bold/italic/script, circled -> ASCII
    s = s.casefold()
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = "".join(_CONFUSABLES.get(c, c) for c in s)
    # second NFKC pass for compatibility chars produced by mapping
    s = unicodedata.normalize("NFKC", s)
    if drop_separators:
        s = re.sub(r"[\s_\-.\u00b7\u2022|]+", "", s)
    else:
        s = re.sub(r"\s+", " ", s).strip()
    return s


def plain_form(text):
    """Visible text with invisibles removed, NFKC-normalized and casefolded (keeps real letters)."""
    return unicodedata.normalize("NFKC", strip_invisible(text)).casefold().strip()


def levenshtein(a, b, cap=8):
    if a == b:
        return 0
    if abs(len(a) - len(b)) > cap:
        return cap + 1
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def damerau(a, b):
    la, lb = len(a), len(b)
    d = [[0] * (lb + 1) for _ in range(la + 1)]
    for i in range(la + 1):
        d[i][0] = i
    for j in range(lb + 1):
        d[0][j] = j
    for i in range(1, la + 1):
        for j in range(1, lb + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            d[i][j] = min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + cost)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                d[i][j] = min(d[i][j], d[i - 2][j - 2] + 1)
    return d[la][lb]


# ------------------------------------------------------------------ roster
def normalize_admins(real_admins):
    """Accept None, list of strings, list of dicts, or raw getChatAdministrators output.

    Returns a list of {"id", "name", "username", "kind"}.
    """
    if real_admins is None:
        real_admins = DEFAULT_ADMIN_ROSTER
    if isinstance(real_admins, dict):
        real_admins = real_admins.get("result", real_admins.get("admins", [real_admins]))
    if isinstance(real_admins, (str, bytes)):
        real_admins = [real_admins]
    out = []
    for item in list(real_admins)[:200]:
        if isinstance(item, str):
            s = item.strip()
            if not s:
                continue
            if s.startswith("@"):
                out.append({"id": None, "name": None, "username": s[1:], "kind": "admin"})
            else:
                out.append({"id": None, "name": s, "username": None, "kind": "admin"})
            continue
        if not isinstance(item, dict):
            continue
        user = item.get("user") if isinstance(item.get("user"), dict) else item
        uid = user.get("id", user.get("user_id"))
        uname = user.get("username")
        name = user.get("name") or user.get("display_name")
        if not name:
            parts = [user.get("first_name") or "", user.get("last_name") or ""]
            name = " ".join(p for p in parts if p).strip() or None
        if isinstance(uname, str):
            uname = uname.lstrip("@") or None
        if name or uname or uid is not None:
            out.append({"id": uid, "name": name, "username": uname,
                        "kind": item.get("kind", "admin"), "is_bot": bool(user.get("is_bot"))})
    return out


def _admin_labels(admin):
    labels = []
    if admin.get("name"):
        labels.append(("name", admin["name"]))
    if admin.get("username"):
        labels.append(("username", admin["username"]))
    return labels


def _admin_display(admin):
    if admin.get("username"):
        base = "@" + admin["username"]
        if admin.get("name") and skeleton(admin["name"]) != skeleton(admin["username"]):
            base += f" ({admin['name']})"
        return base
    return admin.get("name") or f"id {admin.get('id')}"


def _edit_limit(n):
    if n <= 4:
        return 0
    if n <= 7:
        return 1
    return 2


def compare_to_admin(candidate, admin_label):
    """Compare one candidate name to one admin label. Returns match kind or None.

    kinds: 'exact' (identical visible text), 'twin' (looks identical after confusable/invisible
    normalization but text differs), 'similar' (small edit distance on the skeleton).
    """
    cand_plain = plain_form(candidate).lstrip("@")
    adm_plain = plain_form(admin_label).lstrip("@")
    if not cand_plain or not adm_plain:
        return None
    cand_sk = skeleton(candidate).lstrip("@")
    adm_sk = skeleton(admin_label).lstrip("@")
    if not cand_sk or not adm_sk:
        return None
    cand_nosep = re.sub(r"[\s_\-.\u00b7\u2022|]+", "", cand_plain)
    adm_nosep = re.sub(r"[\s_\-.\u00b7\u2022|]+", "", adm_plain)
    if cand_sk == adm_sk:
        raw_c = strip_invisible(candidate).strip().lstrip("@").strip()
        raw_a = strip_invisible(admin_label).strip().lstrip("@").strip()
        if raw_c == raw_a:
            return "exact"
        if raw_c.casefold() == raw_a.casefold():
            return "exact"  # only letter case differs
        if cand_nosep == adm_nosep and raw_c.replace(" ", "") == raw_a.replace(" ", ""):
            return "exact"  # only spaces / separators differ
        return "twin"  # different code points (styled fonts, fullwidth, confusables) that look the same
    # candidate has the admin name inside it plus extra role words, e.g. costcocat_support
    if len(adm_sk) >= 5 and adm_sk in cand_sk and cand_sk != adm_sk:
        rest = cand_sk.replace(adm_sk, "", 1)
        if rest:
            return "contains"
    lim = _edit_limit(len(adm_sk))
    if lim and len(cand_sk) >= 4:
        dist = min(levenshtein(cand_sk, adm_sk, lim), damerau(cand_sk, adm_sk))
        if 0 < dist <= lim:
            return "similar"
    return None


def role_suffix_hits(text):
    """Return role words (support/admin/official/...) found in a handle or name."""
    s = skeleton(text, drop_separators=False)
    hits = []
    toks = [t for t in re.split(r"[\s_\-.\u00b7\u2022|]+", s) if t]
    for i, t in enumerate(toks):
        # separated role words count at the start/end of a name, inside @handles, or next to separators
        if t in FAKE_ROLE_WORDS and t not in hits:
            if len(toks) <= 2 or i in (0, len(toks) - 1) or str(text).strip().startswith("@") or re.search(r"[_\-.]", s):
                hits.append(t)
    # also glued suffixes without separator: costcocatsupport
    flat = skeleton(text)
    for w in FAKE_ROLE_WORDS:
        if len(w) < 4 or w in hits:
            continue
        if flat.endswith(w) and len(flat) > len(w) + 2:
            hits.append(w)
        elif flat.startswith(w) and len(flat) > len(w) + 2:
            hits.append(w)
        else:
            # glued role word right before/after a known admin/brand name, e.g. costcocatsupportteam
            for adm in ("costcocat", "costcopussycat", "primekingool", "primeking"):
                i = flat.find(adm)
                if i < 0:
                    continue
                before, after = flat[:i], flat[i + len(adm):]
                if (before.endswith(w) or after.startswith(w)):
                    hits.append(w)
                    break
    return hits


def _safe_show(text, max_len=80):
    """Show untrusted name safely: reveal invisible chars as [U+200B] markers, mask banned words."""
    s = str(text or "")
    out = []
    for ch in s:
        if ch in INVISIBLE_CHARS or ch in BIDI_CHARS or unicodedata.category(ch) == "Cf":
            out.append(f"[U+{ord(ch):04X}]")
        elif unicodedata.category(ch) == "Cc":
            out.append(" ")
        else:
            out.append(ch)
    s = "".join(out)
    s = re.sub(r"(?i)(https?://)", "hxxps://", s)
    s = mask_banned_words(s)
    if len(s) > max_len:
        s = s[: max_len - 1] + "…"
    return s


_HANDLE_RE = re.compile(r"(?<![\w@])@([A-Za-z0-9_\u0080-\uffff]{3,64})")


def _looks_like_message(text):
    s = text.strip()
    words = s.split()
    return len(words) >= 4 or "\n" in s


# ------------------------------------------------------------------ main analysis
def analyze_admincheck(text, real_admins=None, url_checker=None):
    """Analyze a pasted display name, @username or DM text against the admin roster."""
    raw = "" if text is None else str(text)
    if looks_like_secret(raw, context="admincheck"):
        return {"secret": True, "reply": SECRET_WARNING}
    body = raw.strip()
    if body.lower().startswith("/admincheck"):
        body = body[len("/admincheck"):].strip()
    # K2 Bundle 1 [H-1]: the secret check on the FULL raw input already ran above, before any slicing.
    # Then keep head + tail of oversized input (mirrors scamcheck Fix #1) so front padding cannot
    # push a phishing tail past a prefix-only cut.
    truncated = False
    full_body = body
    if len(body) > MAX_INPUT_CHARS:
        half = MAX_INPUT_CHARS // 2
        body = body[:half - 1] + "\n" + body[-half:]
        truncated = True
    admins = normalize_admins(real_admins)
    res = {
        "secret": False, "input_kind": None, "candidates": [], "findings": [], "flags": [],
        "risk": "low", "admins_compared": len(admins), "message_score": None, "truncated": truncated,
    }
    if not body:
        res["input_kind"] = "empty"
        res["reply"] = usage_admincheck()
        return res

    is_msg = _looks_like_message(body)
    res["input_kind"] = "message" if is_msg else ("username" if body.startswith("@") else "display_name")

    candidates = []
    if is_msg:
        for m in _HANDLE_RE.finditer(body):
            candidates.append(("@" + m.group(1), "mentioned @username"))
        # first line is often the sender display name in a forwarded DM
        first = body.splitlines()[0].strip()
        if first and len(first.split()) <= 4 and not first.startswith("@"):
            candidates.append((first, "first line (possible sender name)"))
        # "this is <name>" / "I'm <name>" style self-introductions
        for m in re.finditer(r"(?i)\b(?:this is|i am|i'm|im|from)\s+([^,.!\n]{3,40})", body):
            intro = m.group(1).strip()
            intro = re.split(r"(?i)\b(?:and|your|the)\b", intro)[0].strip()
            if intro:
                candidates.append((intro, "self-introduction in message"))
        # admin names embedded anywhere in the message (with or without support words)
        body_sk = skeleton(body)
        for adm in admins:
            for _kl, label in _admin_labels(adm):
                lsk = skeleton(label)
                if len(lsk) >= 5 and lsk in body_sk:
                    for m in re.finditer(r"(?i)\b(" + "|".join(FAKE_ROLE_WORDS) + r")\b", skeleton(body, drop_separators=False)):
                        candidates.append((label + " " + m.group(1), "admin name + role word inside message"))
                        break
                    else:
                        candidates.append((label, "admin name mentioned in message"))
                    break
    else:
        candidates.append((body, "pasted name"))

    findings = []
    seen_c = set()
    for cand, src in candidates[:20]:
        key = skeleton(cand) or cand
        if key in seen_c:
            continue
        seen_c.add(key)
        f = _check_candidate(cand, admins)
        f["source"] = src
        if is_msg and not f["flags"] and src != "mentioned @username":
            continue  # don't clutter message reports with harmless lines
        findings.append(f)
    res["findings"] = findings
    res["candidates"] = [c for c, _ in candidates[:20]]

    msg_res = None
    if is_msg:
        # Pass the FULL body so analyze_scamcheck applies its own head + tail truncation handling.
        msg_res = _sc.analyze_scamcheck(full_body if truncated else body, url_checker=url_checker)
        res["message_score"] = msg_res.get("score")
        res["message_result"] = msg_res

    flags = []
    for f in findings:
        flags.extend(f["flags"])
    res["flags"] = flags

    level = 0
    for f in findings:
        level = max(level, f["level"])
    if msg_res is not None:
        level = max(level, {"low": 0, "caution": 1, "high": 2, "critical": 3}.get(msg_res.get("risk"), 0))
    if truncated:
        level = max(level, 1)  # never a false-clean verdict on input too long to check fully
    res["risk"] = ["low", "caution", "high", "critical"][level]
    res["reply"] = format_admincheck_report(body, res)
    return res


def _check_candidate(cand, admins):
    f = {"candidate": cand, "shown": _safe_show(cand), "skeleton": skeleton(cand), "flags": [],
         "matches": [], "level": 0, "invisible": find_invisible(cand), "role_words": role_suffix_hits(cand)}
    non_ascii = [ch for ch in strip_invisible(cand) if ord(ch) > 127]
    if f["invisible"]:
        names = ", ".join(f"{cp} ({desc})" for cp, desc in f["invisible"])
        f["flags"].append(f"Hidden / invisible characters in the name: {names}. These can make a fake name look exactly like a real one.")
        f["level"] = max(f["level"], 2)
    best = None
    for adm in admins:
        for kind_label, label in _admin_labels(adm):
            m = compare_to_admin(cand, label)
            if not m:
                continue
            f["matches"].append({"admin": _admin_display(adm), "admin_id": adm.get("id"),
                                 "matched_on": kind_label, "match": m})
    kinds = {m["match"] for m in f["matches"]}
    if "twin" in kinds:
        mm = next(m for m in f["matches"] if m["match"] == "twin")
        f["flags"].append(f"Look-alike copy of real admin {mm['admin']}: the letters are different code points but look the same (confusable / invisible-character twin).")
        f["level"] = 3
    elif "exact" in kinds:
        mm = next(m for m in f["matches"] if m["match"] == "exact")
        f["flags"].append(f"This name is exactly the same as real admin {mm['admin']}. Display names can be copied by anyone — only the @username / user ID proves who it is.")
        f["level"] = max(f["level"], 1)
    if "contains" in kinds:
        mm = next(m for m in f["matches"] if m["match"] == "contains")
        f["flags"].append(f"Uses real admin name {mm['admin']} with extra words added (classic fake-support pattern).")
        f["level"] = max(f["level"], 2)
    if "similar" in kinds and "twin" not in kinds and "exact" not in kinds:
        mm = next(m for m in f["matches"] if m["match"] == "similar")
        f["flags"].append(f"Very close spelling to real admin {mm['admin']} (small edit distance).")
        f["level"] = max(f["level"], 2)
    if f["role_words"]:
        f["flags"].append("Uses support/admin-style words often seen in fake helper accounts: " + ", ".join(f["role_words"]) + ".")
        f["level"] = max(f["level"], 2 if ({"twin", "contains", "similar", "exact"} & kinds) else 1)
    if non_ascii and not ({"twin"} & kinds):
        scripts = sorted({unicodedata.name(ch, "?").split()[0] for ch in non_ascii})
        f["non_ascii_scripts"] = scripts
    return f


def format_admincheck_report(body, res):
    lines = ["🕵️ Admin Name Check", ""]
    risk = res["risk"]
    if risk in ("critical", "high"):
        lines.append("🚨 This looks like a FAKE admin or helper. Don't reply, don't click links, and never share your seed phrase. 🛑")
    elif risk == "caution":
        lines.append("⚠️ Needs a careful look. A name alone never proves who someone is. Check the @username in the group's admin list. 🧐")
    else:
        lines.append("✅ No impersonation tricks found in what you pasted. Still remember: real admins never DM first. 🐾")
    lines.append("")
    for f in res["findings"]:
        shown_short = f["shown"][:120] + ("…" if len(f["shown"]) > 120 else "")
        lines.append(f"Checked ({f['source']}): {shown_short}")
        if f["flags"]:
            for fl in f["flags"]:
                lines.append(f"  🚩 {fl}")
        else:
            lines.append("  • No look-alike or fake-support tricks found.")
    if res.get("message_result") is not None:
        mr = res["message_result"]
        lines.append("")
        lines.append(f"📨 Message text score: {mr.get('score')}/100 — {mr.get('verdict_short')}")
        for fl in mr.get("flags", [])[:8]:
            lines.append(f"  🚩 {fl['title']}")
        if mr.get("urls"):
            for u in mr["urls"][:5]:
                lines.append(f"  🔗 {u['defanged']}" + (f" — {u['note']}" if u.get("note") else ""))
    if res.get("truncated"):
        lines.append("")
        lines.append("✂️ The pasted text was longer than 4,000 characters. I checked the first and last ~2,000 characters (the middle was skipped), so this cannot be called clean. Paste just the suspicious part (under 4,000 characters) for a complete check.")
    lines.append("")
    lines.append(GOLDEN_RULE)
    lines.append("")
    lines.append("—— Technical details ——")
    lines.append(f"Admins compared: {res['admins_compared']} (live admin list if provided, else configured roster)")
    for f in res["findings"]:
        shown_short = f["shown"][:80] + ("…" if len(f["shown"]) > 80 else "")
        skel_short = (mask_banned_words(f["skeleton"]) or "(empty)")[:80]
        lines.append(f"Skeleton of '{shown_short}': {skel_short}")
        for m in f["matches"]:
            lines.append(f"  match={m['match']} on admin {m['admin']} ({m['matched_on']})"
                         + (f", id {m['admin_id']}" if m["admin_id"] is not None else ""))
        if f["invisible"]:
            lines.append("  invisible code points: " + ", ".join(cp for cp, _ in f["invisible"]))
    lines.append("Method: strip zero-width/bidi chars → NFKC (fullwidth/math fonts) → confusable map (Cyrillic/Greek/leet) → skeleton compare + edit distance.")
    lines.append(NFA)
    out = "\n".join(lines)
    if len(out) > 3900:
        footer = "\n…(truncated)\n" + NFA
        out = out[:3900 - len(footer)] + footer
    return out


def usage_admincheck():
    return ("🕵️ Admin Name Check: paste a display name, @username, or the DM you got.\n"
            "Example: /admincheck @costcocat_support\n" + GOLDEN_RULE)


def admincheck_reply(text, real_admins=None, url_checker=None):
    return analyze_admincheck(text, real_admins=real_admins, url_checker=url_checker)["reply"]


# ------------------------------------------------------------------ review-only group guard
def check_member_impersonation(user_id, display_name, username, real_admins):
    """Review-only group guard. NEVER bans/mutes/deletes. Returns an alert dict or None.

    Alert when a member whose user ID is NOT a real admin uses a display name or @username that
    imitates a real admin (exact copy, confusable twin, admin name + support words, near spelling,
    or hidden characters combined with an admin-like name).
    """
    admins = normalize_admins(real_admins)
    admin_ids = {a.get("id") for a in admins if a.get("id") is not None}
    try:
        uid_norm = int(user_id) if user_id is not None and str(user_id).strip() != "" else None
    except (TypeError, ValueError):
        uid_norm = user_id
    admin_ids_norm = set()
    for a in admin_ids:
        try:
            admin_ids_norm.add(int(a))
        except (TypeError, ValueError):
            admin_ids_norm.add(a)
    if uid_norm is not None and uid_norm in admin_ids_norm:
        return None  # the member IS a real admin

    reasons = []
    matches = []
    level = 0
    for field, value in (("display_name", display_name), ("username", username)):
        if not value:
            continue
        value = str(value)
        invis = find_invisible(value)
        f = _check_candidate(value, admins)
        kinds = {m["match"] for m in f["matches"]}
        hit = None
        if "twin" in kinds:
            hit, lvl = "confusable_twin", 3
        elif "exact" in kinds:
            hit, lvl = "exact_name_copy", 3
        elif "contains" in kinds:
            hit, lvl = "admin_name_plus_extra_words", 2
        elif "similar" in kinds:
            hit, lvl = "near_spelling", 2
        elif invis and f["role_words"]:
            hit, lvl = "hidden_chars_with_support_words", 2
        if hit:
            level = max(level, lvl)
            reasons.append({"field": field, "type": hit, "value_shown": _safe_show(value),
                            "invisible": [cp for cp, _ in invis]})
            matches.extend(dict(m, field=field) for m in f["matches"])
    if not reasons:
        return None
    return {
        "alert": True,
        "action": "review_only",
        "auto_ban": False,
        "auto_action": None,
        "severity": ["low", "caution", "high", "critical"][level],
        "user_id": uid_norm,
        "display_name_shown": _safe_show(display_name) if display_name else None,
        "username_shown": _safe_show(username) if username else None,
        "reasons": reasons,
        "matched_admins": matches,
        "admins_compared": len(admins),
        "note": "Review only. Nothing was banned, muted or deleted. An admin decides what to do.",
    }
