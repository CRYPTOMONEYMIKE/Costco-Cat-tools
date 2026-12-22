"""Local, read-only secret / seed / private-key leak scanner. Never echoes matched secrets."""
import os
import re
import stat

from . import safety as S

MAX_FILE_BYTES = 20 * 1024 * 1024
MAX_FILES = 5000
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv"}

AWS_RE = re.compile(r"(?<![A-Z0-9])(?:AKIA|ASIA)[0-9A-Z]{16}(?![A-Z0-9])")
GENERIC_ASSIGN_RE = re.compile(
    r"(?i)\b(api[_-]?key|api[_-]?secret|secret[_-]?key|access[_-]?token|auth[_-]?token|bot[_-]?token|client[_-]?secret|password|passwd)"
    r"\b\s*[:=]\s*[\"']?([A-Za-z0-9_\-/+=.]{12,})")
TG_TOKEN_RE = re.compile(r"(?<!\d)\d{8,10}:[A-Za-z0-9_-]{35}(?![A-Za-z0-9_-])")
PLACEHOLDER_RE = re.compile(r"(?i)^(your|example|placeholder|changeme|xxx+|\*+|<|\$\{|redacted|dummy|sample)")


def _line_of(text, pos):
    return text.count("\n", 0, pos) + 1


def scan_text(text, source="<stdin>"):
    """Return findings [{source, line, kind, severity}]. Never includes matched text."""
    t = str(text or "")
    found = []
    seen = set()

    def add(pos, kind, sev="high"):
        ln = _line_of(t, pos)
        key = (ln, kind)
        if key not in seen:
            seen.add(key)
            found.append({"source": source, "line": ln, "kind": kind, "severity": sev})

    for m in S.JSON_ARRAY_RE.finditer(t):
        nums = [int(x) for x in re.findall(r"\d{1,3}", m.group(0))]
        if len(nums) in (32, 64) and all(n <= 255 for n in nums):
            add(m.start(), "json-keypair (%d bytes)" % len(nums))
    for m in S.PEM_PRIVATE_RE.finditer(t):
        add(m.start(), "pem-private-key")
    for m in S.XPRV_RE.finditer(t):
        add(m.start(), "extended-private-key (xprv)")
    for m in S.HEX_KEY_RE.finditer(t):
        if S._calldata_context(t, m):
            continue
        n = len(m.group(0).lower().replace("0x", "")) // 2
        add(m.start(), "hex-private-key (%d bytes)" % n, "high" if n == 32 else "medium")
    # BIP39 runs, line-aware: numbered lists allowed because we only look at letter tokens
    if S.BIP39_WORDS:
        words = [(m.group(0).lower(), m.start()) for m in re.finditer(r"[A-Za-z]+", t)]
        run, start = 0, 0
        for i, (w, pos) in enumerate(words + [(None, None)]):
            if w is not None and w in S.BIP39_WORDS:
                if run == 0:
                    start = i
                run += 1
            else:
                if run >= 12:
                    add(words[start][1], "seed-phrase (%d consecutive recovery words)" % run)
                run = 0
    toks = [(m.group(0), m.start()) for m in re.finditer(r"[^\s,;\"'\[\](){}]+", t)]
    for tok, pos in toks:
        if S._is_b58_64byte(tok):
            add(pos, "base58-private-key (64 bytes)")
        elif S._is_b64_64byte(tok) and not re.fullmatch(r"[0-9a-fA-F]+", tok):
            add(pos, "base64-private-key (64 bytes)", "medium")
    for m in S.WIF_RE.finditer(t):
        raw = S.b58decode(m.group(0))
        if raw is not None and len(raw) in (37, 38):
            add(m.start(), "bitcoin-wif-private-key")
    for m in AWS_RE.finditer(t):
        add(m.start(), "aws-access-key-id", "medium")
    for m in TG_TOKEN_RE.finditer(t):
        add(m.start(), "telegram-bot-token", "medium")
    for m in GENERIC_ASSIGN_RE.finditer(t):
        val = m.group(2)
        if PLACEHOLDER_RE.match(val):
            continue
        if len(set(val)) < 5:
            continue
        add(m.start(), "possible %s value" % m.group(1).lower().replace("-", "_"), "low")
    found.sort(key=lambda f: (f["line"], f["kind"]))
    return found


def _read(path):
    st = os.lstat(path)
    if stat.S_ISLNK(st.st_mode):
        st = os.stat(path)
    if not stat.S_ISREG(st.st_mode):
        return None, "not a regular file"
    if st.st_size > MAX_FILE_BYTES:
        return None, "file larger than %d MB (skipped)" % (MAX_FILE_BYTES // (1024 * 1024))
    with open(path, "rb") as f:
        raw = f.read(MAX_FILE_BYTES + 1)
    if b"\x00" in raw[:8192]:
        return None, "binary file (skipped)"
    return raw.decode("utf-8", errors="replace"), None


def scan_path(path, recursive=False):
    """Scan a file or directory read-only. Returns (findings, skipped, files_scanned)."""
    findings, skipped, count = [], [], 0
    if os.path.isdir(path):
        if not recursive:
            return [], [{"source": path, "reason": "is a directory (use --recursive)"}], 0
        for root, dirs, files in os.walk(path):
            dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
            for name in sorted(files):
                if count >= MAX_FILES:
                    skipped.append({"source": root, "reason": "file limit reached"})
                    return findings, skipped, count
                p = os.path.join(root, name)
                try:
                    txt, why = _read(p)
                except OSError as e:
                    txt, why = None, "cannot read (%s)" % e.__class__.__name__
                if txt is None:
                    skipped.append({"source": p, "reason": why})
                    continue
                count += 1
                findings.extend(scan_text(txt, p))
        return findings, skipped, count
    txt, why = _read(path)
    if txt is None:
        return [], [{"source": path, "reason": why}], 0
    return scan_text(txt, path), [], 1
