"""Port of src/lib/punycode.ts (RFC 3492 punycode decode, Safety Hub web app)."""
import math

BASE = 36
TMIN = 1
TMAX = 26
SKEW = 38
DAMP = 700
INITIAL_BIAS = 72
INITIAL_N = 128
MAX_INT = 2 ** 53 - 1


def _decode_digit(cp):
    if 48 <= cp <= 57:
        return cp - 22
    if 65 <= cp <= 90:
        return cp - 65
    if 97 <= cp <= 122:
        return cp - 97
    return BASE


def _adapt(delta, num_points, first_time):
    nxt = math.floor(delta / DAMP) if first_time else delta >> 1
    nxt += math.floor(nxt / num_points)
    k = 0
    while nxt > ((BASE - TMIN) * TMAX) >> 1:
        nxt = math.floor(nxt / (BASE - TMIN))
        k += BASE
    return k + math.floor(((BASE - TMIN + 1) * nxt) / (nxt + SKEW))


def _u16_codes(s):
    b = s.encode("utf-16-le", "surrogatepass")
    return [int.from_bytes(b[i:i + 2], "little") for i in range(0, len(b), 2)]


def decode_punycode(text):
    output = []
    n = INITIAL_N
    i = 0
    bias = INITIAL_BIAS
    basic = text.rfind("-")
    start = basic + 1 if basic > 0 else 0
    codes = _u16_codes(text)
    if basic > 0:
        for j in range(basic):
            code = codes[j] if j < len(codes) else None
            if code is None or code >= 0x80:
                return None
            output.append(code)
    index = start
    length = len(codes)
    while index < length:
        oldi = i
        w = 1
        k = BASE
        while True:
            if index >= length:
                return None
            digit = _decode_digit(codes[index])
            index += 1
            if digit >= BASE:
                return None
            i += digit * w
            if i > MAX_INT:
                return None
            t = TMIN if k <= bias else (TMAX if k >= bias + TMAX else k - bias)
            if digit < t:
                break
            w *= BASE - t
            k += BASE
        out_len = len(output) + 1
        bias = _adapt(i - oldi, out_len, oldi == 0)
        n += math.floor(i / out_len)
        i %= out_len
        if n > 0x10FFFF:
            return None
        output.insert(i, n)
        i += 1
    try:
        b = "".join(chr(c) for c in output).encode("utf-16-le", "surrogatepass")
        return b.decode("utf-16-le", "surrogatepass")  # JS keeps lone surrogates
    except (UnicodeDecodeError, OverflowError, ValueError):
        return None


def decode_punycode_label(label):
    lower = label.lower()
    if not lower.startswith("xn--"):
        return label
    decoded = decode_punycode(lower[4:])
    return label if decoded is None else decoded
