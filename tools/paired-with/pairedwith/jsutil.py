"""JavaScript semantics helpers so the Python port behaves exactly like the Safety Hub web app."""
import re

# ECMAScript WhiteSpace + LineTerminator (String.prototype.trim, \s)
JS_WS_CHARS = "\t\n\v\f\r \u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000\ufeff"
JS_S = "[" + re.escape(JS_WS_CHARS) + "]"
JS_NOT_S = "[^" + re.escape(JS_WS_CHARS) + "]"


def js_trim(value):
    return str(value).strip(JS_WS_CHARS)


def js_len(s):
    """String.prototype.length (UTF-16 code units)."""
    return len(str(s).encode("utf-16-le", "surrogatepass")) // 2


def js_slice(s, start, end=None):
    """String.prototype.slice with non-negative indices, in UTF-16 code units."""
    b = str(s).encode("utf-16-le", "surrogatepass")
    n = len(b) // 2
    start = max(0, min(start, n))
    end = n if end is None else max(0, min(end, n))
    if end < start:
        end = start
    return b[start * 2:end * 2].decode("utf-16-le", "surrogatepass")


def js_lower(s):
    """String.prototype.toLowerCase (differs from Python for a few characters such as capital I with dot)."""
    return str(s).replace("\u0130", "i\u0307").lower()


def js_upper(s):
    """String.prototype.toUpperCase (differs from Python for sharp s)."""
    return str(s).replace("\u00df", "SS").replace("\u1e9e", "SS").upper()
