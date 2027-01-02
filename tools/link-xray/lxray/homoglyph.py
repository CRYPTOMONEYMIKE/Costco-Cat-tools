"""Homoglyph folding, ported from the Link X-Ray web app src/lib/homoglyph.ts."""
import re
import unicodedata

from .punycode import hostname_to_unicode

CONFUSABLES = {
    "\u0430": "a", "\u0435": "e", "\u043e": "o", "\u0440": "p", "\u0441": "c", "\u0443": "y",
    "\u0445": "x", "\u0456": "i", "\u0458": "j", "\u0455": "s", "\u0501": "d", "\u051b": "q",
    "\u051d": "w",
    "\u0391": "a", "\u0392": "b", "\u0395": "e", "\u0396": "z", "\u0397": "h", "\u0399": "i",
    "\u039a": "k", "\u039c": "m", "\u039d": "n", "\u039f": "o", "\u03a1": "p", "\u03a4": "t",
    "\u03a5": "y", "\u03a7": "x",
    "\u03b1": "a", "\u03bf": "o", "\u03c1": "p", "\u03bd": "v", "\u03c4": "t", "\u03b9": "i",
    "\u03ba": "k",
    "\u00e0": "a", "\u00e1": "a", "\u00e2": "a", "\u00e3": "a", "\u00e4": "a", "\u00e5": "a",
    "\u00e8": "e", "\u00e9": "e", "\u00ea": "e", "\u00eb": "e",
    "\u00ec": "i", "\u00ed": "i", "\u00ee": "i", "\u00ef": "i",
    "\u00f2": "o", "\u00f3": "o", "\u00f4": "o", "\u00f5": "o", "\u00f6": "o",
    "\u00f9": "u", "\u00fa": "u", "\u00fb": "u", "\u00fc": "u",
    "\u00fd": "y", "\u00ff": "y", "\u00f1": "n", "\u00e7": "c",
    "\u0161": "s", "\u017e": "z", "\u0142": "l",
}

_MARKS = re.compile(r"\p{M}+") if False else None


def unicode_from_hostname(hostname):
    return hostname_to_unicode(hostname)


def _js_lower(s):
    # JS toLowerCase is locale-independent; Python lower is close. Special case capital I with dot is not needed.
    return s.lower()


def fold_homoglyphs(text):
    nfkc = unicodedata.normalize("NFKC", text).lower()
    stripped = "".join(ch for ch in unicodedata.normalize("NFD", nfkc) if not unicodedata.category(ch).startswith("M"))
    return "".join(CONFUSABLES.get(ch, ch) for ch in stripped)


def has_non_ascii(text):
    return any(ord(ch) > 0x7F for ch in text)


def has_punycode(hostname):
    return any(label.startswith("xn--") for label in hostname.lower().split("."))


def detect_homoglyphs(hostname, unicode_hostname):
    punycode = has_punycode(hostname)
    unicode = has_non_ascii(unicode_hostname) or has_non_ascii(hostname)
    folded = fold_homoglyphs(unicode_hostname or hostname)
    mixed_script = unicode and re.search(r"[a-z]", folded, re.IGNORECASE | re.ASCII) is not None
    return {"punycode": punycode, "unicode": unicode, "mixedScript": mixed_script, "folded": folded}
