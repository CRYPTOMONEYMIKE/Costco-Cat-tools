"""Punycode decoding, ported from the Link X-Ray web app src/lib/punycode.ts."""

BASE = 36
TMIN = 1
TMAX = 26
SKEW = 38
DAMP = 700
INITIAL_BIAS = 72
INITIAL_N = 128


def _adapt(delta, num_points, first_time):
    d = delta // DAMP if first_time else delta >> 1
    d += d // num_points
    k = 0
    while d > ((BASE - TMIN) * TMAX) >> 1:
        d = d // (BASE - TMIN)
        k += BASE
    return k + ((BASE - TMIN + 1) * d) // (d + SKEW)


def _decode_digit(cp):
    if cp - 48 < 10:
        return cp - 22
    if cp - 65 < 26:
        return cp - 65
    if cp - 97 < 26:
        return cp - 97
    return BASE


def decode_punycode_body(text):
    output = []
    n = INITIAL_N
    i = 0
    bias = INITIAL_BIAS
    basic = text.rfind("-")
    start = basic + 1 if basic > 0 else 0
    if basic > 0:
        for j in range(basic):
            output.append(ord(text[j]))
    index = start
    while index < len(text):
        oldi = i
        w = 1
        k = BASE
        while True:
            if index >= len(text):
                raise ValueError("Invalid punycode")
            digit = _decode_digit(ord(text[index]))
            index += 1
            if digit >= BASE:
                raise ValueError("Invalid punycode")
            i += digit * w
            t = TMIN if k <= bias else (TMAX if k >= bias + TMAX else k - bias)
            if digit < t:
                break
            w *= BASE - t
            k += BASE
        out_len = len(output) + 1
        bias = _adapt(i - oldi, out_len, oldi == 0)
        n += i // out_len
        i %= out_len
        output.insert(i, n)
        i += 1
    return "".join(chr(c) for c in output)


def decode_punycode_label(label):
    lower = label.lower()
    if not lower.startswith("xn--"):
        return label
    try:
        return decode_punycode_body(label[4:])
    except Exception:
        return label


def hostname_to_unicode(hostname):
    return ".".join(decode_punycode_label(label) for label in hostname.split("."))
