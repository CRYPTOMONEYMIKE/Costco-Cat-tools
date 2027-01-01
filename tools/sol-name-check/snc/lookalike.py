"""Lookalike .sol name generation (kept small: a handful of on-chain reads)."""

SWAP = {"o": "0", "0": "o", "l": "1", "1": "l", "i": "l", "s": "5", "5": "s", "e": "3", "3": "e",
        "a": "4", "4": "a", "b": "6", "6": "b"}
PRIORITY_SWAP = {("o", "0"), ("0", "o"), ("l", "1"), ("1", "l")}
MAX_CANDIDATES = 36


def variants(domain, limit=MAX_CANDIDATES):
    """Return [(candidate, why)] of lookalike spellings for a TLD-trimmed domain, excluding the domain itself."""
    out = []
    seen = {domain}

    def add(c, why):
        if c and c not in seen and not c.startswith(".") and not c.endswith(".") and ".." not in c:
            seen.add(c)
            out.append((c, why))

    # only vary the left-most label (the part people misread); keep parent for subdomains
    if "." in domain:
        head, tail = domain.split(".", 1)
        suffix = "." + tail
    else:
        head, suffix = domain, ""

    # 1. character swaps (0/o, 1/l first)
    swaps = []
    for i, ch in enumerate(head):
        if ch in SWAP:
            swaps.append((0 if (ch, SWAP[ch]) in PRIORITY_SWAP else 1, i, ch))
    for _, i, ch in sorted(swaps):
        add(head[:i] + SWAP[ch] + head[i + 1:] + suffix, "'%s' swapped with '%s'" % (ch, SWAP[ch]))
    # 2. missing letter
    for i in range(len(head)):
        if len(head) > 1:
            add(head[:i] + head[i + 1:] + suffix, "missing the '%s'" % head[i])
    # 3. doubled (extra) letter
    for i in range(len(head)):
        add(head[:i + 1] + head[i] + head[i + 1:] + suffix, "extra '%s'" % head[i])
    # 4. added digits
    for dgt in ("1", "2", "0", "3"):
        add(head + dgt + suffix, "added '%s' at the end" % dgt)
    for dgt in ("1", "0"):
        add(dgt + head + suffix, "added '%s' at the start" % dgt)
    # 5. neighbour swap (transposed letters)
    for i in range(len(head) - 1):
        if head[i] != head[i + 1]:
            add(head[:i] + head[i + 1] + head[i] + head[i + 2:] + suffix, "two letters swapped")
    # 6. hyphens
    if "-" in head:
        add(head.replace("-", "") + suffix, "missing dash")
    elif len(head) > 2:
        add(head[:1] + "-" + head[1:] + suffix, "added dash")
    return out[:limit]
