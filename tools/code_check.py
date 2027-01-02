#!/usr/bin/env python3
"""
Costco Cat local code & security checker (free, open-source, no paid keys).

Usage:
  python3 /workspace/tools/code_check.py <target_dir> [--offline] [--json OUT.json]
          [--include-dev-audit] [--timeout SECONDS] [--verbose]

Checks (each picked automatically based on what the target contains):
  JS/TS : TypeScript typecheck (tsc --noEmit, if tsconfig.json), ESLint (only if the
          project has its own ESLint config), npm audit --omit=dev (if package-lock.json)
  All   : Semgrep security/bug rules (local rule packs in /workspace/tools/semgrep-rules,
          works offline, metrics off)
  Python: Ruff (lint/bug checks incl. flake8-bandit S rules) + Bandit (security)
          Pyright in basic mode: error diagnostics are reported as WARN (top 50 kept)
  Deps  : pip-audit on requirements*.txt; without one, --include-dev-audit audits the
          installed Python environment. High/critical vulnerabilities FAIL, others WARN.
          GuardDog verifies requirements*.txt packages; skipped when there is no such file.
  All   : Gitleaks (redacted; any finding is FAIL) + quick regex secret-leak scan
          (values are always masked in the report)

--offline skips npm audit, pip-audit and GuardDog, which need the network.
Missing tools and scan errors are reported as warnings where possible; the remaining
checks continue. Semgrep uses one job and /tmp/code_check_semgrep.lock. Pyright uses
/tmp/code_check_pyright.lock, and all additional checks share /tmp/code_check_extra.lock.

Result: PASS / WARN / FAIL per check and overall. Exit code 0 = PASS or WARN, 1 = FAIL,
        2 = usage error.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

TOOLS = Path("/workspace/tools")
NODE_TOOLS = TOOLS / "codecheck-node" / "node_modules" / ".bin"
RULES_DIR = TOOLS / "semgrep-rules"
LOCAL_BIN = Path.home() / ".local" / "bin"

SKIP_DIRS = {
    "node_modules", ".next", "dist", "build", "out", "coverage", ".git", "__pycache__",
    ".venv", "venv", ".turbo", ".cache", ".vercel", "tests_browser",
}
JS_EXT = {".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".mts", ".cts"}
PY_EXT = {".py"}
TEXT_EXT = JS_EXT | PY_EXT | {
    ".json", ".env", ".txt", ".md", ".yml", ".yaml", ".toml", ".ini", ".cfg", ".sh",
    ".html", ".htm", ".css", ".xml",
}
ESLINT_CONFIGS = [
    "eslint.config.js", "eslint.config.mjs", "eslint.config.cjs", "eslint.config.ts",
    ".eslintrc", ".eslintrc.js", ".eslintrc.cjs", ".eslintrc.json", ".eslintrc.yml",
    ".eslintrc.yaml",
]

PASS, WARN, FAIL, SKIP = "PASS", "WARN", "FAIL", "SKIP"


def which(name):
    p = shutil.which(name)
    if p:
        return p
    cand = TOOLS / "bin" / name
    if cand.exists():
        return str(cand)
    cand = LOCAL_BIN / name
    return str(cand) if cand.exists() else None


def run(cmd, cwd=None, timeout=600, env=None):
    e = dict(os.environ)
    e["PATH"] = f"{LOCAL_BIN}:{e.get('PATH', '')}"
    if env:
        e.update(env)
    try:
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout, env=e)
        return p.returncode, p.stdout, p.stderr, False
    except subprocess.TimeoutExpired as ex:
        out = ex.stdout.decode() if isinstance(ex.stdout, bytes) else (ex.stdout or "")
        err = ex.stderr.decode() if isinstance(ex.stderr, bytes) else (ex.stderr or "")
        return None, out, err, True
    except FileNotFoundError as ex:
        return None, "", str(ex), False


def walk_files(root: Path):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for f in filenames:
            yield Path(dirpath) / f


def rel(p, root):
    try:
        return str(Path(p).resolve().relative_to(root.resolve()))
    except Exception:
        return str(p)


class Check:
    def __init__(self, name):
        self.name = name
        self.status = SKIP
        self.summary = ""
        self.findings = []  # list of (severity, location, message)
        self.seconds = 0.0

    def add(self, sev, loc, msg):
        self.findings.append((sev, scrub_secrets(loc), scrub_secrets(str(msg).strip()).replace("\n", " ")[:300]))


# ---------------------------------------------------------------- JS / TS checks
def find_tsconfigs(root: Path):
    out = []
    for f in walk_files(root):
        if f.name == "tsconfig.json" or (f.name.startswith("tsconfig.") and f.suffix == ".json"
                                         and "test" not in f.name and "node" not in f.name):
            if f.name in ("tsconfig.json",):
                out.append(f)
    # only top-most per subtree
    out.sort(key=lambda p: len(p.parts))
    keep = []
    for p in out:
        if not any(str(p).startswith(str(k.parent) + os.sep) for k in keep):
            keep.append(p)
    return keep


def check_tsc(root: Path, timeout):
    c = Check("TypeScript typecheck")
    t0 = time.time()
    cfgs = find_tsconfigs(root)
    if not cfgs:
        c.summary = "no tsconfig.json found"
        return c
    worst = PASS
    notes = []
    for cfg in cfgs:
        proj = cfg.parent
        local_tsc = proj / "node_modules" / ".bin" / "tsc"
        tsc = str(local_tsc) if local_tsc.exists() else str(NODE_TOOLS / "tsc")
        if not Path(tsc).exists():
            c.status, c.summary = WARN, "tsc not installed"
            return c
        rc, out, err, to = run([tsc, "--noEmit", "-p", str(cfg), "--pretty", "false"], cwd=proj, timeout=timeout)
        label = rel(cfg, root)
        if to:
            worst = FAIL; notes.append(f"{label}: timed out"); continue
        text = (out or "") + (err or "")
        errs = [l for l in text.splitlines() if re.search(r"error TS\d+", l)]
        if rc == 0 and not errs:
            notes.append(f"{label}: 0 errors")
            continue
        if errs:
            worst = FAIL
            notes.append(f"{label}: {len(errs)} type error(s)")
            for l in errs[:40]:
                c.add("ERROR", label, l)
        else:
            worst = WARN
            notes.append(f"{label}: tsc exit {rc} without TS errors")
            c.add("WARN", label, text.strip()[-300:] or "unknown tsc failure")
    c.status = worst
    c.summary = "; ".join(notes)
    c.seconds = time.time() - t0
    return c


def has_eslint_config(d: Path):
    for n in ESLINT_CONFIGS:
        if (d / n).exists():
            return True
    pj = d / "package.json"
    if pj.exists():
        try:
            return "eslintConfig" in json.loads(pj.read_text())
        except Exception:
            return False
    return False


def check_eslint(root: Path, timeout):
    c = Check("ESLint (project config)")
    t0 = time.time()
    dirs = []
    if has_eslint_config(root):
        dirs.append(root)
    for f in walk_files(root):
        if f.name == "package.json" and f.parent != root and has_eslint_config(f.parent):
            dirs.append(f.parent)
    if not dirs:
        c.summary = "no ESLint config in project (skipped; Semgrep still covers JS/TS security)"
        return c
    worst = PASS
    notes = []
    for d in dirs:
        eslint = d / "node_modules" / ".bin" / "eslint"
        if not eslint.exists():
            eslint = NODE_TOOLS / "eslint"
        if not Path(eslint).exists():
            worst = WARN; notes.append("eslint binary not found"); continue
        rc, out, err, to = run([str(eslint), ".", "-f", "json", "--no-error-on-unmatched-pattern"], cwd=d, timeout=timeout)
        label = rel(d, root) if d != root else "."
        if to:
            worst = FAIL; notes.append(f"{label}: timed out"); continue
        try:
            data = json.loads(out)
        except Exception:
            worst = WARN
            notes.append(f"{label}: eslint could not run")
            c.add("WARN", label, (err or out)[-300:])
            continue
        ne = sum(x.get("errorCount", 0) for x in data)
        nw = sum(x.get("warningCount", 0) for x in data)
        notes.append(f"{label}: {ne} error(s), {nw} warning(s)")
        if ne:
            worst = FAIL
        elif nw and worst == PASS:
            worst = WARN
        for x in data:
            for m in x.get("messages", []):
                sev = "ERROR" if m.get("severity") == 2 else "WARN"
                c.add(sev, f"{rel(x.get('filePath', ''), root)}:{m.get('line', '?')}",
                      f"{m.get('ruleId') or ''} {m.get('message', '')}")
    c.status = worst
    c.summary = "; ".join(notes)
    c.seconds = time.time() - t0
    return c


def check_npm_audit(root: Path, timeout, offline, include_dev):
    c = Check("npm audit" + ("" if include_dev else " --omit=dev"))
    t0 = time.time()
    locks = [f for f in walk_files(root) if f.name in ("package-lock.json", "npm-shrinkwrap.json")]
    if not locks:
        c.summary = "no package-lock.json (nothing to audit)"
        return c
    if offline:
        c.status, c.summary = SKIP, "--offline given (npm audit needs the npm registry)"
        return c
    worst = PASS
    notes = []
    for lock in locks:
        d = lock.parent
        cmd = ["npm", "audit", "--json"] + ([] if include_dev else ["--omit=dev"])
        rc, out, err, to = run(cmd, cwd=d, timeout=timeout)
        label = rel(d, root) if d != root else "."
        if to:
            worst = WARN if worst == PASS else worst; notes.append(f"{label}: timed out"); continue
        try:
            data = json.loads(out)
        except Exception:
            worst = WARN if worst == PASS else worst
            notes.append(f"{label}: audit unavailable")
            c.add("WARN", label, (err or out)[-300:])
            continue
        if "error" in data:
            worst = WARN if worst == PASS else worst
            notes.append(f"{label}: audit error")
            c.add("WARN", label, json.dumps(data["error"])[:300])
            continue
        v = data.get("metadata", {}).get("vulnerabilities", {})
        crit, high = v.get("critical", 0), v.get("high", 0)
        mod, low = v.get("moderate", 0), v.get("low", 0)
        notes.append(f"{label}: critical {crit}, high {high}, moderate {mod}, low {low}")
        if crit or high:
            worst = FAIL
        elif (mod or low) and worst == PASS:
            worst = WARN
        for name, info in (data.get("vulnerabilities") or {}).items():
            sev = info.get("severity", "")
            titles = [x.get("title") for x in info.get("via", []) if isinstance(x, dict)]
            tag = "ERROR" if sev in ("critical", "high") else "WARN"
            fix = info.get("fixAvailable")
            fixs = "fix available" if fix is True else (f"fix: {fix.get('name')}@{fix.get('version')}" if isinstance(fix, dict) else "no fix")
            c.add(tag, f"{label} dep {name}", f"{sev}: {'; '.join(t for t in titles if t) or 'advisory'} ({fixs})")
    c.status = worst
    c.summary = "; ".join(notes)
    c.seconds = time.time() - t0
    return c


# ---------------------------------------------------------------- Semgrep
def check_semgrep(root: Path, timeout, has_js, has_py):
    c = Check("Semgrep security scan")
    t0 = time.time()
    sg = which("semgrep")
    if not sg:
        c.status, c.summary = WARN, "semgrep not installed"
        return c
    packs = []
    if has_js or not has_py:
        packs += ["p_default.yml"]
    elif has_py:
        packs += ["p_python.yml"]
    packs += ["p_secrets.yml"]
    cmd = [sg, "scan"]
    used = []
    for p in packs:
        f = RULES_DIR / p
        if f.exists():
            cmd += ["--config", str(f)]
            used.append(p)
    if not used:
        c.status, c.summary = WARN, "no local semgrep rules in " + str(RULES_DIR)
        return c
    cmd += ["--metrics=off", "--disable-version-check", "--json", "--quiet", "--timeout", "20"]
    for d in sorted(SKIP_DIRS):
        cmd += ["--exclude", d]
    for pat in ["*.min.js", "*.map", "*.json"]:
        cmd += ["--exclude", pat]
    cmd.append(".")
    cmd.insert(2, "--jobs")
    cmd.insert(3, "1")
    # OOM safeguard (Dec 30 2026): parallel semgrep runs from many builders killed the bot.
    # Only one semgrep scan at a time on this machine.
    import fcntl
    with open("/tmp/code_check_semgrep.lock", "w") as _lk:
        fcntl.flock(_lk, fcntl.LOCK_EX)
        rc, out, err, to = run(cmd, cwd=root, timeout=max(timeout, 900), env={"SEMGREP_SEND_METRICS": "off"})
    if to:
        c.status, c.summary = WARN, "semgrep timed out"
        c.seconds = time.time() - t0
        return c
    try:
        data = json.loads(out)
    except Exception:
        c.status, c.summary = WARN, "semgrep output unreadable"
        c.add("WARN", ".", (err or out)[-300:])
        c.seconds = time.time() - t0
        return c
    res = data.get("results", [])
    all_errs = data.get("errors", [])
    partial = [e for e in all_errs if "PartialParsing" in str(e.get("type", ""))]
    errs = [e for e in all_errs if e not in partial]
    for e in partial:
        c.add("WARN", str(e.get("path", ".")), "Semgrep could only partially parse this file (some lines not scanned): "
              + str(e.get("message", "")).replace("\n", " "))
    n_err = n_warn = n_info = 0
    for r in res:
        sev = (r.get("extra", {}).get("severity") or "WARNING").upper()
        loc = f"{r.get('path')}:{r.get('start', {}).get('line', '?')}"
        msg = f"{r.get('check_id', '').split('.')[-1]}: {r.get('extra', {}).get('message', '')}"
        if sev == "ERROR":
            n_err += 1; c.add("ERROR", loc, msg)
        elif sev == "WARNING":
            n_warn += 1; c.add("WARN", loc, msg)
        else:
            n_info += 1; c.add("INFO", loc, msg)
    scanned = len(data.get("paths", {}).get("scanned", []))
    c.status = FAIL if n_err else (WARN if (n_warn or n_info) else PASS)
    c.summary = f"{scanned} files scanned with {', '.join(used)}: {n_err} error, {n_warn} warning, {n_info} info"
    if partial:
        n_warn += len(partial)
        c.summary += f", {len(partial)} partially parsed file(s)"
        if c.status == PASS:
            c.status = WARN
    if errs:
        c.summary += f", {len(errs)} scan error(s)"
        if c.status == PASS:
            c.status = WARN
    c.seconds = time.time() - t0
    return c


# ---------------------------------------------------------------- Python
def check_ruff(root: Path, timeout):
    c = Check("Ruff (Python lint/bugs)")
    t0 = time.time()
    ruff = which("ruff")
    if not ruff:
        c.status, c.summary = WARN, "ruff not installed"
        return c
    rc, out, err, to = run([ruff, "check", "--output-format", "json", "--no-cache",
                            "--select", "E9,F,B,S,PLE,PLW0602,PLW0603", "."], cwd=root, timeout=timeout)
    if to:
        c.status, c.summary = WARN, "ruff timed out"; return c
    try:
        data = json.loads(out or "[]")
    except Exception:
        c.status, c.summary = WARN, "ruff output unreadable"; c.add("WARN", ".", (err or out)[-300:]); return c
    serious = 0
    seen = set()
    uniq = []
    for it in data:
        k = (it.get("filename"), it.get("location", {}).get("row"), it.get("code"), it.get("message"))
        if k in seen:
            continue
        seen.add(k); uniq.append(it)
    data = uniq
    for it in data:
        code = it.get("code") or ""
        loc = f"{rel(it.get('filename', ''), root)}:{it.get('location', {}).get('row', '?')}"
        # syntax errors, undefined names, and high-risk security codes are failures
        is_fail = code.startswith(("E9",)) or code in ("F821", "F811", "F823") or code in (
            "S102", "S301", "S307", "S324", "S501", "S506", "S602", "S604", "S605", "S608", "S701")
        if is_fail:
            serious += 1; c.add("ERROR", loc, f"{code} {it.get('message')}")
        else:
            c.add("WARN", loc, f"{code} {it.get('message')}")
    c.status = FAIL if serious else (WARN if data else PASS)
    c.summary = f"{len(data)} finding(s), {serious} serious"
    c.seconds = time.time() - t0
    return c


def check_bandit(root: Path, timeout):
    c = Check("Bandit (Python security)")
    t0 = time.time()
    bandit = which("bandit")
    if not bandit:
        c.status, c.summary = WARN, "bandit not installed"
        return c
    excl = ",".join(f"./{d}" for d in sorted(SKIP_DIRS))
    rc, out, err, to = run([bandit, "-r", ".", "-f", "json", "-q", "-x", excl], cwd=root, timeout=timeout)
    if to:
        c.status, c.summary = WARN, "bandit timed out"; return c
    try:
        data = json.loads(out)
    except Exception:
        c.status, c.summary = WARN, "bandit output unreadable"; c.add("WARN", ".", (err or out)[-300:]); return c
    res = data.get("results", [])
    hi = med = low = 0
    for r in res:
        sev = r.get("issue_severity", "LOW").upper()
        loc = f"{rel(r.get('filename', ''), root)}:{r.get('line_number', '?')}"
        msg = f"{r.get('test_id')} {r.get('issue_text')} (severity {sev}, confidence {r.get('issue_confidence')})"
        if sev == "HIGH" and r.get("issue_confidence", "").upper() != "LOW":
            hi += 1; c.add("ERROR", loc, msg)
        elif sev == "HIGH":
            med += 1; c.add("WARN", loc, msg + " [low confidence]")
        elif sev == "MEDIUM":
            med += 1; c.add("WARN", loc, msg)
        else:
            low += 1; c.add("INFO", loc, msg)
    c.status = FAIL if hi else (WARN if (med or low) else PASS)
    c.summary = f"{hi} high, {med} medium, {low} low"
    c.seconds = time.time() - t0
    return c


# ---------------------------------------------------------------- secret scan
SECRET_PATTERNS = [
    ("AWS access key id", re.compile(r"\b(AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("Private key block", re.compile(r"-----BEGIN (RSA |EC |OPENSSH |DSA |ENCRYPTED )?PRIVATE KEY-----")),
    ("GitHub token", re.compile(r"\b(gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{40,})\b")),
    ("Slack token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    ("Telegram bot token", re.compile(r"\b\d{8,10}:AA[A-Za-z0-9_-]{33}\b")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("OpenAI/Anthropic-style key", re.compile(r"\bsk-(proj-|ant-)?[A-Za-z0-9_-]{32,}\b")),
    ("Stripe live secret key", re.compile(r"\b[sr]k_live_[A-Za-z0-9]{20,}\b")),
    ("npm token", re.compile(r"\bnpm_[A-Za-z0-9]{36}\b")),
    ("JWT", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b")),
    ("BIP39-style seed phrase assignment", re.compile(
        r"(?i)\b(seed|mnemonic|recovery)[\w -]{0,12}[:=]\s*['\"]([a-z]{3,8}(?:\s+[a-z]{3,8}){11,23})['\"]")),
    ("Hardcoded password/secret/token", re.compile(
        r"(?i)\b(password|passwd|pwd|secret|api[_-]?key|apikey|token|auth[_-]?token|client[_-]?secret|private[_-]?key)"
        r"\s*[:=]\s*['\"]([^'\"\s]{8,})['\"]")),
]
BASE58_ADDR = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")  # Solana public address / program id
BIP39_WORDS = set()
try:
    for _bp in Path("/workspace").glob("**/bip39_english.txt"):
        BIP39_WORDS = {w.strip() for w in _bp.read_text().split() if w.strip()}
        if len(BIP39_WORDS) == 2048:
            break
except Exception:
    pass
TEST_HINT = re.compile(r"(?i)(test vector|not a real|example|sample|dummy|fixture|abandon abandon)")
PLACEHOLDER = re.compile(
    r"(?i)(example|placeholder|your[_-]|<[^>]+>|\$\{|xxx+|\.\.\.|changeme|dummy|sample|redacted|process\.env|"
    r"os\.environ|import\.meta|undefined|null|replace|todo|test|fake|mock|here|string|\*\*\*|abcdef1234$|"
    r"^[A-Z_]+$|^\{|^\[)")
ENV_REF = re.compile(r"(process\.env|os\.environ|getenv|import\.meta\.env|\$\{|secrets?\.|Deno\.env)")


def mask(s):
    s = s.strip()
    if len(s) <= 6:
        return "*" * len(s)
    return s[:3] + "*" * min(12, len(s) - 5) + s[-2:]


def check_secrets(root: Path):
    c = Check("Secret-leak regex scan")
    t0 = time.time()
    n_files = 0
    hits = 0
    high = 0
    for f in walk_files(root):
        suf = f.suffix.lower()
        is_env = f.name.startswith(".env")
        if suf not in TEXT_EXT and not is_env:
            continue
        if f.name.endswith(".min.js"):
            continue
        try:
            if f.stat().st_size > 3_000_000:
                continue
            text = f.read_text(errors="ignore")
        except Exception:
            continue
        n_files += 1
        for ln, line in enumerate(text.splitlines(), 1):
            if len(line) > 5000:
                line = line[:5000]
            for label, rx in SECRET_PATTERNS:
                for m in rx.finditer(line):
                    val = m.group(0)
                    if label == "Hardcoded password/secret/token":
                        val = m.group(2)
                        if PLACEHOLDER.search(val) or ENV_REF.search(line) or len(set(val)) < 4:
                            continue
                        if BASE58_ADDR.match(val) or re.fullmatch(r"0x[0-9a-fA-F]{40}", val):
                            continue  # public address (Solana base58 / EVM 0x), not a secret  # public Solana address/program id, not a secret
                        if re.fullmatch(r"[a-z_]+", val) or re.fullmatch(r"[a-z-]+", val):
                            continue  # likely an identifier/enum, not a secret
                        sev = "WARN"
                    elif label == "BIP39-style seed phrase assignment":
                        words = m.group(2).split()
                        if len(words) not in (12, 15, 18, 21, 24):
                            continue
                        if BIP39_WORDS and not all(w in BIP39_WORDS for w in words):
                            continue
                        ctx = " ".join(text.splitlines()[max(0, ln - 3): ln + 1])
                        is_test = "test" in f.name.lower() or "tests" in f.parts or bool(TEST_HINT.search(ctx))
                        sev = "WARN" if is_test else "ERROR"
                        if is_test:
                            label = label + " (test fixture - confirm it is not a real wallet)"
                    else:
                        if PLACEHOLDER.search(m.group(0)) and label not in ("Private key block",):
                            continue
                        sev = "ERROR"
                    hits += 1
                    if sev == "ERROR":
                        high += 1
                    c.add(sev, f"{rel(f, root)}:{ln}", f"{label}: [REDACTED]")
    c.status = FAIL if high else (WARN if hits else PASS)
    c.summary = f"{n_files} files scanned: {high} likely secret(s), {hits - high} suspicious hardcoded value(s)"
    c.seconds = time.time() - t0
    return c


# ---------------------------------------------------------------- additional checks
import fcntl
import signal
import site
import sysconfig
import tempfile
import urllib.parse
import urllib.request
from contextlib import ExitStack, contextmanager

PYRIGHT_LIMIT = 50
EXTRA_LOCK = "/tmp/code_check_extra.lock"


def extra_which(name):
    cand = TOOLS / "bin" / name
    if cand.is_file() and os.access(cand, os.X_OK):
        return str(cand)
    return which(name)


def scrub_secrets(text):
    text = str(text)
    for label, rx in SECRET_PATTERNS:
        group = 2 if label in ("Hardcoded password/secret/token", "BIP39-style seed phrase assignment") else 0

        def repl(m, group=group):
            if group == 0:
                return "[REDACTED]"
            whole = m.group(0)
            start = m.start(group) - m.start()
            end = m.end(group) - m.start()
            return whole[:start] + "[REDACTED]" + whole[end:]

        text = rx.sub(repl, text)
    text = re.sub(r"(https?://)[^\s/@]+:[^\s/@]+@", r"\1[REDACTED]@", text)
    return text


def worsen(a, b):
    order = {SKIP: 0, PASS: 1, WARN: 2, FAIL: 3}
    return b if order.get(b, 0) > order.get(a, 0) else a


@contextmanager
def extra_lock(pyright=False):
    # Serialize additional scanners across builders as well, to keep memory low.
    with ExitStack() as stack:
        paths = [EXTRA_LOCK] + (["/tmp/code_check_pyright.lock"] if pyright else [])
        for p in paths:
            lk = stack.enter_context(open(p, "a"))
            fcntl.flock(lk, fcntl.LOCK_EX)
        yield


def extra_run(cmd, cwd, timeout, env=None):
    e = dict(os.environ)
    e["PATH"] = f"{TOOLS / 'bin'}:{LOCAL_BIN}:{e.get('PATH', '')}"
    if env:
        e.update(env)
    p = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         text=True, errors="replace", env=e, start_new_session=True)
    try:
        out, err = p.communicate(timeout=timeout)
        return p.returncode, out, err, False
    except subprocess.TimeoutExpired:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        out, err = p.communicate()
        return None, out, err, True
    except BaseException:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        p.wait()
        raise


def optional_check(name, fn, *args):
    t0 = time.time()
    try:
        c = fn(*args)
    except Exception as ex:
        c = Check(name)
        c.status = WARN
        c.summary = scrub_secrets(f"{name} could not run: {type(ex).__name__}: {ex}")[:300]
    c.seconds = time.time() - t0
    return c


def tool_error(c, loc, rc, out, err, to):
    c.status = worsen(c.status, WARN)
    if to:
        msg = f"{c.name} timed out"
    else:
        detail = scrub_secrets(err or out or "no output").strip()[-300:]
        msg = f"{c.name} error (exit {rc}): {detail}"
    c.add("WARN", loc, msg)
    return msg


def find_requirements(target: Path):
    files = [target] if target.is_file() else walk_files(target)
    return sorted(f for f in files if f.name.startswith("requirements") and f.name.endswith(".txt")
                  and f.is_file())


def project_python(root: Path):
    for name in (".venv", "venv"):
        py = root / name / "bin" / "python"
        if py.is_file():
            return str(py)
    return sys.executable


def installed_package_paths(root: Path):
    for name in (".venv", "venv"):
        paths = sorted((root / name).glob("lib/python*/site-packages"))
        if paths:
            return [str(p) for p in paths]
    candidates = list(sys.path[1:])
    candidates += [sysconfig.get_path("purelib"), sysconfig.get_path("platlib")]
    candidates += list(site.getsitepackages())
    if site.ENABLE_USER_SITE:
        candidates.append(site.getusersitepackages())
    out = []
    for p in candidates:
        if not p:
            continue
        path = Path(p)
        if path.is_dir() and path.name in ("site-packages", "dist-packages"):
            s = str(path.resolve())
            if s not in out:
                out.append(s)
    return out


def check_pyright(target: Path, timeout):
    c = Check("Pyright (Python types, basic)")
    exe = extra_which("pyright")
    if not exe:
        c.status, c.summary = WARN, "pyright not installed"
        return c
    root = target if target.is_dir() else target.parent
    with tempfile.TemporaryDirectory(prefix="code_check_pyright_") as tmp:
        td = Path(tmp)
        cfg = {
            "typeCheckingMode": "basic",
            "include": [os.path.relpath(target, td)],
            "exclude": [os.path.relpath(root, td) + "/**/" + d for d in sorted(SKIP_DIRS)]
                       + [os.path.relpath(root, td) + "/" + d for d in sorted(SKIP_DIRS)],
            "extraPaths": [str(root)],
        }
        # Preserve the project's import paths and settings, while forcing basic mode.
        existing = root / "pyrightconfig.json"
        if not existing.exists() and (root / "pyproject.toml").is_file():
            try:
                import tomllib
                with open(root / "pyproject.toml", "rb") as f:
                    if "pyright" in tomllib.load(f).get("tool", {}):
                        existing = root / "pyproject.toml"
            except Exception:
                pass
        if existing.is_file():
            cfg["extends"] = str(existing)
        config_path = td / "pyrightconfig.json"
        config_path.write_text(json.dumps(cfg))
        cmd = [exe, "-p", str(config_path), "--outputjson", "--level", "error",
               "--pythonpath", project_python(root)]
        node_opts = (os.environ.get("NODE_OPTIONS", "") + " --max-old-space-size=1024").strip()
        with extra_lock(pyright=True):
            rc, out, err, to = extra_run(cmd, root, timeout, {"NODE_OPTIONS": node_opts})
    if to:
        c.summary = tool_error(c, ".", rc, "", "", True)
        return c
    try:
        data = json.loads(out)
        diags = data["generalDiagnostics"]
        if not isinstance(diags, list):
            raise ValueError("invalid diagnostics")
    except Exception:
        c.summary = tool_error(c, ".", rc, out, err, False)
        return c
    errors = [d for d in diags if d.get("severity") == "error"]
    for d in errors[:PYRIGHT_LIMIT]:
        f = d.get("file", "")
        line = d.get("range", {}).get("start", {}).get("line")
        loc = rel(f, root) if f else "."
        if line is not None:
            loc += f":{line + 1}"
        c.add("WARN", loc, scrub_secrets(f"{d.get('rule') or 'error'}: {d.get('message', '')}"))
    summary = data.get("summary", {})
    c.status = WARN if errors else PASS
    c.summary = (f"{summary.get('filesAnalyzed', '?')} files analyzed: {len(errors)} error-level diagnostic(s)"
                 " reported as warnings")
    if len(errors) > PYRIGHT_LIMIT:
        c.summary += f"; showing first {PYRIGHT_LIMIT} ({len(errors) - PYRIGHT_LIMIT} omitted)"
    if rc not in (0, 1) or (rc == 1 and not errors) or not summary.get("filesAnalyzed", 0):
        c.status = WARN
        c.summary += f"; analysis incomplete (exit {rc})"
        if err.strip():
            c.add("WARN", ".", scrub_secrets(err)[-300:])
    c.findings = c.findings[:PYRIGHT_LIMIT]
    return c


def cvss3_score(vector):
    if not isinstance(vector, str):
        return None
    try:
        return float(vector)
    except ValueError:
        pass
    if not vector.startswith(("CVSS:3.0/", "CVSS:3.1/")):
        return None
    try:
        m = dict(p.split(":", 1) for p in vector.split("/")[1:])
        changed = m["S"] == "C"
        vals = {"N": 0.0, "L": 0.22, "H": 0.56}
        iss = 1 - (1 - vals[m["C"]]) * (1 - vals[m["I"]]) * (1 - vals[m["A"]])
        impact = (7.52 * (iss - 0.029) - 3.25 * ((iss - 0.02) ** 15)) if changed else 6.42 * iss
        pr = {"N": 0.85, "L": 0.68 if changed else 0.62, "H": 0.5 if changed else 0.27}[m["PR"]]
        expl = (8.22 * {"N": 0.85, "A": 0.62, "L": 0.55, "P": 0.2}[m["AV"]]
                * {"L": 0.77, "H": 0.44}[m["AC"]] * pr * {"N": 0.85, "R": 0.62}[m["UI"]])
        if impact <= 0:
            return 0.0
        raw = min((1.08 if changed else 1) * (impact + expl), 10)
        integer = round(raw * 100000)
        return integer / 100000.0 if integer % 10000 == 0 else (integer // 10000 + 1) / 10.0
    except (KeyError, ValueError, TypeError):
        return None


def advisory_severity(data):
    labels = []
    db = data.get("database_specific") or {}
    if isinstance(db, dict) and isinstance(db.get("severity"), str):
        labels.append(db["severity"].lower())
    entries = list(data.get("severity") or [])
    for aff in data.get("affected") or []:
        if isinstance(aff, dict):
            entries += aff.get("severity") or []
            adb = aff.get("ecosystem_specific") or {}
            if isinstance(adb, dict) and isinstance(adb.get("severity"), str):
                labels.append(adb["severity"].lower())
    for entry in entries:
        if isinstance(entry, dict):
            score = cvss3_score(entry.get("score"))
            if score is not None:
                labels.append("critical" if score >= 9 else "high" if score >= 7 else
                              "medium" if score >= 4 else "low" if score > 0 else "none")
    labels = ["medium" if x == "moderate" else x for x in labels]
    rank = ["none", "low", "medium", "high", "critical"]
    labels = [x for x in labels if x in rank]
    return max(labels, key=rank.index) if labels else None


def lookup_severity(vuln, deadline):
    ids = [vuln.get("id", "")] + list(vuln.get("aliases") or [])
    # GitHub advisories usually carry a plain-language severity label.
    ids = sorted(dict.fromkeys(i for i in ids if isinstance(i, str) and i),
                 key=lambda i: (not i.startswith("GHSA-"), i.startswith("CVE-")))
    for vid in ids[:3]:
        remaining = deadline - time.time()
        if remaining <= 0:
            break
        url = "https://api.osv.dev/v1/vulns/" + urllib.parse.quote(vid, safe="")
        try:
            with urllib.request.urlopen(url, timeout=min(10, max(1, remaining))) as resp:
                data = json.loads(resp.read(2_000_000))
            severity = advisory_severity(data)
            if severity:
                return severity
        except Exception:
            continue
    return "unknown"


def check_pip_audit(target: Path, timeout, offline, include_dev):
    c = Check("pip-audit (Python dependencies)")
    root = target if target.is_dir() else target.parent
    reqs = find_requirements(target)
    has_py = target.suffix == ".py" if target.is_file() else any(f.suffix == ".py" for f in walk_files(root))
    if not reqs and not include_dev:
        c.summary = "no requirements*.txt (use --include-dev-audit to audit the installed environment)"
        return c
    if not reqs and not has_py:
        c.summary = "no Python code or requirements*.txt"
        return c
    if offline:
        c.status, c.summary = SKIP, "--offline given (pip-audit needs network)"
        return c
    exe = extra_which("pip-audit")
    if not exe:
        c.status, c.summary = WARN, "pip-audit not installed"
        return c

    jobs = [(rel(r, root), ["-r", str(r)], r.parent) for r in reqs]
    if not jobs:
        paths = installed_package_paths(root)
        if not paths:
            c.status, c.summary = WARN, "could not locate the installed Python environment"
            return c
        args = []
        for p in paths:
            args += ["--path", p]
        jobs = [("installed environment", args, root)]

    notes = []
    cache = {}
    c.status = PASS
    high = unknown = 0
    for label, args, cwd in jobs:
        with tempfile.TemporaryDirectory(prefix="code_check_pipaudit_") as tmp:
            output = Path(tmp) / "audit.json"
            cmd = [exe, *args, "-f", "json", "--desc", "off", "--progress-spinner", "off", "-o", str(output)]
            with extra_lock():
                rc, out, err, to = extra_run(cmd, cwd, timeout)
            try:
                data = {} if to else json.loads(output.read_text())
                deps = data["dependencies"]
                if not isinstance(deps, list):
                    raise ValueError("invalid audit data")
            except Exception:
                c.status = worsen(c.status, WARN)
                tool_error(c, label, rc, out, err, to)
                notes.append(f"{label}: " + ("timed out" if to else "audit unavailable"))
                continue

        vulns = []
        seen = set()
        skipped = 0
        for dep in deps:
            if dep.get("skip_reason"):
                skipped += 1
            for v in dep.get("vulns") or []:
                key = (dep.get("name"), dep.get("version"), v.get("id"))
                if key not in seen:
                    seen.add(key)
                    vulns.append((dep, v))

        pending = {}
        for _, v in vulns:
            if v.get("id") not in cache:
                pending[v.get("id")] = v
        if pending:
            from concurrent.futures import ThreadPoolExecutor
            deadline = time.time() + min(timeout, 120)
            with ThreadPoolExecutor(max_workers=4) as pool:
                results = pool.map(lambda v, d=deadline: lookup_severity(v, d), pending.values())
                cache.update(zip(pending.keys(), results, strict=True))

        for dep, v in vulns:
            sev = cache.get(v.get("id"), "unknown")
            serious = sev in ("high", "critical")
            high += int(serious)
            unknown += int(sev == "unknown")
            tag = "ERROR" if serious else "WARN"
            c.status = worsen(c.status, FAIL if serious else WARN)
            fixes = ", ".join(v.get("fix_versions") or [])
            c.add(tag, f"{label} dep {dep.get('name')}=={dep.get('version')}",
                  f"{sev}: {v.get('id')} (" + (f"fix: {fixes}" if fixes else "no fix listed") + ")")
        if skipped or rc not in (0, 1) or (rc == 1 and not any(d.get("vulns") for d in deps)):
            c.status = worsen(c.status, WARN)
            c.add("WARN", label, scrub_secrets(
                f"audit incomplete (exit {rc}, {skipped} skipped package(s)): {(err or out).strip()[-200:]}"))
        notes.append(f"{label}: {len(deps) - skipped} package(s), {len(vulns)} known vulnerability(ies)")
    c.findings.sort(key=lambda x: 0 if x[0] == "ERROR" else 1)
    c.summary = "; ".join(notes) + f"; {high} high/critical"
    if unknown:
        c.summary += f", {unknown} with unknown severity"
    if len(c.findings) > 50:
        c.summary += f"; showing top 50 of {len(c.findings)} findings"
        c.findings = c.findings[:50]
    return c


def check_gitleaks(target: Path, timeout):
    c = Check("Gitleaks (secret leaks)")
    exe = extra_which("gitleaks")
    if not exe:
        c.status, c.summary = WARN, "gitleaks not installed"
        return c
    root = target if target.is_dir() else target.parent
    with tempfile.TemporaryDirectory(prefix="code_check_gitleaks_") as tmp:
        td = Path(tmp)
        report = td / "report.json"
        config = td / "gitleaks.toml"
        lines = ["[extend]", "useDefault = true"]
        if target.is_dir():
            # Skip the same generated directories as the other checks.
            names = "|".join(re.escape(d).replace("\\-", "-") for d in sorted(SKIP_DIRS))
            pattern = "^" + re.escape(str(root).rstrip("/") + "/").replace("\\-", "-") + "(?:.*/)?(?:" + names + ")/.*"
            lines += ["", "[[allowlists]]", 'description = "Generated and dependency directories"',
                      "paths = [" + json.dumps(pattern) + "]"]
        config.write_text("\n".join(lines) + "\n")
        cmd = [exe, "dir", str(target), "--config", str(config), "--redact=100", "--no-banner",
               "--no-color", "--log-level", "error", "--report-format", "json",
               "--report-path", str(report), "--exit-code", "10", "--max-target-megabytes", "10",
               "--timeout", str(max(1, int(timeout)))]
        with extra_lock():
            rc, out, err, to = extra_run(cmd, td, timeout + 5 if timeout else timeout,
                                         {"GOMAXPROCS": "2", "GOMEMLIMIT": "512MiB"})
        # Never forward raw Gitleaks output: it may contain source lines.
        try:
            data = json.loads(report.read_text()) if not to else None
            if not isinstance(data, list):
                raise ValueError("invalid report")
        except Exception:
            c.status = WARN
            c.summary = "gitleaks timed out" if to else f"gitleaks error or unreadable report (exit {rc})"
            return c
    for item in data:
        f = item.get("File", "")
        path = Path(f)
        if not path.is_absolute():
            path = root / path
        loc = f"{rel(path, root)}:{item.get('StartLine', '?')}"
        c.add("ERROR", scrub_secrets(loc), f"{item.get('RuleID', 'secret')}: potential secret [REDACTED]")
    if data:
        c.status = FAIL
        c.summary = f"{len(data)} potential secret(s) found; values redacted"
        if len(c.findings) > 50:
            c.summary += "; showing first 50"
            c.findings = c.findings[:50]
    elif rc == 0:
        c.status, c.summary = PASS, "0 potential secrets found"
    else:
        c.status, c.summary = WARN, f"gitleaks error (exit {rc})"
    return c


def check_guarddog(target: Path, timeout, offline):
    c = Check("GuardDog (malicious PyPI packages)")
    root = target if target.is_dir() else target.parent
    reqs = find_requirements(target)
    if not reqs:
        c.summary = "skipped: no requirements*.txt found"
        return c
    if offline:
        c.status, c.summary = SKIP, "--offline given (GuardDog downloads packages from PyPI)"
        return c
    exe = extra_which("guarddog")
    if not exe:
        c.status, c.summary = WARN, "guarddog not installed"
        return c
    c.status = PASS
    notes = []
    for req in reqs:
        label = rel(req, root)
        cmd = [exe, "pypi", "verify", str(req), "--output-format", "json"]
        with extra_lock():
            rc, out, err, to = extra_run(cmd, req.parent, timeout, {"GUARDDOG_PARALLELISM": "1"})
        try:
            data = json.loads(out) if not to else None
            if not isinstance(data, list):
                raise ValueError("invalid report")
        except Exception:
            tool_error(c, label, rc, out, err, to)
            notes.append(f"{label}: " + ("timed out" if to else "scan unavailable"))
            continue

        errors = [l for l in err.splitlines() if re.match(r"\s*(ERROR|CRITICAL)\b", l)]
        high = 0
        suspicious = 0
        for item in data:
            result = item.get("result") or {}
            pkg = f"{item.get('dependency')}=={item.get('version')}"
            loc = f"{label} dep {pkg}"
            risk = result.get("risk_score") or {}
            risk_label = str(risk.get("label") or "")
            results = result.get("results") or {}
            hits = [k for k, v in results.items() if v]
            threats = [k for k in hits if k.startswith("threat-")]
            if risk_label == "high_risk":
                high += 1
                c.status = FAIL
                c.add("ERROR", loc, f"high-risk package; signals: {', '.join(threats or hits) or 'see GuardDog'}")
            elif risk_label in ("low", "suspicious") or threats or (hits and not risk_label):
                # Ordinary package capabilities rated no-risk by GuardDog are not findings.
                if risk_label == "no_risks_detected" and not threats:
                    continue
                suspicious += 1
                c.status = worsen(c.status, WARN)
                c.add("WARN", loc, f"{risk_label or 'review'}: {', '.join(threats or hits)}")
            if result.get("errors"):
                errors.append(f"{pkg}: " + ", ".join(str(k) for k in result["errors"]))

        has_content = any(l.strip() and not l.strip().startswith("#")
                          for l in req.read_text(errors="ignore").splitlines())
        if not data and has_content and not errors:
            errors.append("no dependency results returned")
        if rc != 0 and not errors:
            errors.append(f"GuardDog exit {rc}")
        for e in errors[:10]:
            c.add("WARN", label, scrub_secrets(e))
        if errors:
            c.status = worsen(c.status, WARN)
        notes.append(f"{label}: {len(data)} package(s), {high} high-risk, {suspicious} to review"
                     + (f", {len(errors)} error(s)" if errors else ""))
    c.findings.sort(key=lambda x: 0 if x[0] == "ERROR" else 1)
    c.summary = "; ".join(notes)
    if len(c.findings) > 50:
        c.summary += f"; showing top 50 of {len(c.findings)} findings"
        c.findings = c.findings[:50]
    return c


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description="Free local code & security checker for Costco Cat builds")
    ap.add_argument("target", help="target directory (or single file)")
    ap.add_argument("--offline", action="store_true", help="skip npm audit, pip-audit and GuardDog (need network)")
    ap.add_argument("--include-dev-audit", action="store_true", help="audit npm devDependencies too; with no requirements*.txt, audit the installed Python environment")
    ap.add_argument("--json", dest="json_out", help="also write the full report as JSON to this path")
    ap.add_argument("--timeout", type=int, default=600, help="per-tool timeout in seconds (default 600)")
    ap.add_argument("--max-per-check", type=int, default=25, help="max findings printed per check")
    ap.add_argument("--verbose", action="store_true", help="print all findings")
    a = ap.parse_args()

    target = Path(a.target).expanduser().resolve()
    if not target.exists():
        print(f"error: target not found: {target}", file=sys.stderr)
        return 2
    root = target if target.is_dir() else target.parent

    files = list(walk_files(root))
    if target.is_file():
        files = [target]
    has_js = any(f.suffix.lower() in JS_EXT for f in files)
    has_ts = any(f.suffix.lower() in {".ts", ".tsx", ".mts", ".cts"} for f in files) or bool(find_tsconfigs(root))
    has_py = any(f.suffix.lower() in PY_EXT for f in files)
    has_pkg = any(f.name == "package.json" for f in files)

    checks = []
    if has_ts:
        checks.append(check_tsc(root, a.timeout))
    if has_js:
        checks.append(check_eslint(root, a.timeout))
    if has_pkg or any(f.name == "package-lock.json" for f in files):
        checks.append(check_npm_audit(root, a.timeout, a.offline, a.include_dev_audit))
    if has_js or has_py:
        checks.append(check_semgrep(root, a.timeout, has_js, has_py))
    if has_py:
        checks.append(check_ruff(root, a.timeout))
        checks.append(check_bandit(root, a.timeout))
    checks.append(check_secrets(root))
    if has_py:
        checks.append(optional_check("Pyright (Python types, basic)", check_pyright, target, a.timeout))
    checks.append(optional_check("pip-audit (Python dependencies)", check_pip_audit,
                                 target, a.timeout, a.offline, a.include_dev_audit))
    checks.append(optional_check("Gitleaks (secret leaks)", check_gitleaks, target, a.timeout))
    checks.append(optional_check("GuardDog (malicious PyPI packages)", check_guarddog,
                                 target, a.timeout, a.offline))

    for c in checks:
        c.summary = scrub_secrets(c.summary)
        c.findings = [(sev, scrub_secrets(loc), scrub_secrets(msg)) for sev, loc, msg in c.findings]

    statuses = [c.status for c in checks if c.status != SKIP]
    overall = FAIL if FAIL in statuses else (WARN if WARN in statuses else PASS)

    kinds = ", ".join(k for k, v in [("JS/TS", has_js), ("TypeScript project", has_ts and not has_js),
                                     ("Python", has_py)] if v) or "no JS/TS/Python code found"
    print("=" * 72)
    print(f"Costco Cat code & security check: {root}")
    print(f"Detected: {kinds}   ({len(files)} files, skipping {', '.join(sorted(SKIP_DIRS)[:6])}, ...)")
    print("=" * 72)
    for c in checks:
        t = f" ({c.seconds:.1f}s)" if c.seconds else ""
        print(f"[{c.status:4}] {c.name}: {c.summary}{t}")
    for c in checks:
        if not c.findings:
            continue
        print()
        print(f"--- {c.name} findings ---")
        order = {"ERROR": 0, "WARN": 1, "INFO": 2}
        fs = sorted(c.findings, key=lambda x: order.get(x[0], 3))
        limit = len(fs) if a.verbose else a.max_per_check
        if c.name.startswith("Pyright"):
            limit = min(len(fs), PYRIGHT_LIMIT) if (a.verbose or a.max_per_check == 25) else min(limit, PYRIGHT_LIMIT)
        for sev, loc, msg in fs[:limit]:
            print(f"  {sev:5} {loc}  {msg}")
        if len(fs) > limit:
            if c.name.startswith("Pyright"):
                print(f"  ... {len(fs) - limit} more (Pyright output is capped at {PYRIGHT_LIMIT})")
            else:
                print(f"  ... {len(fs) - limit} more (use --verbose to see all)")
    print()
    print("=" * 72)
    print(f"OVERALL: {overall}" + {
        PASS: "  - no issues found",
        WARN: "  - review warnings before shipping",
        FAIL: "  - fix the ERROR findings before shipping",
    }[overall])
    print("=" * 72)

    if a.json_out:
        rep = {
            "target": str(root), "overall": overall,
            "checks": [{"name": c.name, "status": c.status, "summary": c.summary, "seconds": round(c.seconds, 2),
                        "findings": [{"severity": s, "location": l, "message": m} for s, l, m in c.findings]}
                       for c in checks],
        }
        jp = Path(a.json_out).expanduser()
        if jp.parent and not jp.parent.exists():
            jp.parent.mkdir(parents=True, exist_ok=True)
        jp.write_text(json.dumps(rep, indent=2))
        print(f"JSON report: {a.json_out}")
    return 1 if overall == FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
