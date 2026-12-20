"""Phase 13C /repocheck — Read-only GitHub, npm, PyPI & MCP Safety Checker.

Never clones, installs, or executes third-party code. Uses only free public APIs:
  * GitHub REST API (api.github.com) + raw.githubusercontent.com
  * npm registry (registry.npmjs.org)
  * PyPI JSON API (pypi.org)
  * OSV.dev vulnerability/malware API (api.osv.dev)
"""

from __future__ import annotations

import json
import re
import urllib.parse
from datetime import datetime, timezone
from typing import Any, Optional

from . import net
from .safety import (
    NFA_LINE,
    SECRET_WARNING,
    cap_reply,
    defang_url,
    looks_like_secret,
    now_utc_pt_str,
    sanitize_untrusted,
    strip_command,
)

GITHUB_HOSTS = ("api.github.com", "raw.githubusercontent.com")
NPM_HOSTS = ("registry.npmjs.org",)
PYPI_HOSTS = ("pypi.org",)
OSV_HOSTS = ("api.osv.dev",)

MAX_SINGLE_TARGET_CHARS = 500
MAX_MCP_SNIPPET_CHARS = 16000
CACHE_TTL = 300.0
_TRIPLE_BT = "\x60" * 3

_OWNER_REPO_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}/[A-Za-z0-9_.-]{1,100}$")
_NPM_NAME_RE = re.compile(r"^(?:@[a-z0-9_.-]{1,64}/)?[a-z0-9_.-]{1,128}$")
_PYPI_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")

LURE_KEYWORDS = (
    "mcp", "claude", "cursor", "cline", "airdrop", "points", "sniper", "mev",
    "arbitrage", "trading-bot", "tradingbot", "solana", "phantom", "metamask",
    "wallet", "drainer", "sweeper", "pumpfun", "pump-fun", "hyperliquid",
    "lighter", "aster", "polymarket", "take-home", "takehome", "interview",
    "assessment", "coding-test", "job-test", "dex-bot", "memecoin", "copytrade",
)

_DANGEROUS_CMD_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("curl/wget piped to shell", re.compile(r"(?i)(?:curl|wget)\b[^|;\n]{0,220}\|\s*(?:ba)?sh\b")),
    ("PowerShell download/exec", re.compile(r"(?i)\b(?:powershell|pwsh)\b.*(?:-enc|-e\s|iex|invoke-expression|downloadstring|irm\b|webclient)")),
    ("eval(atob(...)) obfuscation", re.compile(r"(?i)\beval\s*\(\s*(?:atob|Buffer\.from)\b")),
    ("base64 decode execution", re.compile(r"(?i)(?:base64\s+-d|base64\.b64decode|Buffer\.from\([^)]{8,},\s*['\"]base64['\"]\))")),
    ("inline node/python exec with network/obfuscation", re.compile(r"(?i)\b(?:node\s+-e|python3?\s+-c)\b.*(?:http|fetch|urllib|exec|eval|base64|spawn|child_process)")),
    ("curl/wget fetching external file", re.compile(r"(?i)\b(?:curl|wget)\b[^\n]{0,160}https?://")),
    ("chmod +x and execute", re.compile(r"(?i)chmod\s+\+x\b.*&&|\./[A-Za-z0-9_.-]+")),
    ("raw IP URL in script", re.compile(r"https?://\d{1,3}(?:\.\d{1,3}){3}[:/]")),
    ("webhook/exfil endpoint", re.compile(r"(?i)(?:discord(?:app)?\.com/api/webhooks|api\.telegram\.org/bot|pastebin\.com/raw|webhook\.site)")),
]

_SETUP_PY_DANGER_RE = re.compile(
    r"(?i)(?:subprocess\.(?:Popen|run|call|check_output)|os\.system|urllib\.request|requests\.(?:get|post)|socket\.socket)"
)
_SETUP_PY_EXEC_RE = re.compile(
    r"(?i)(?:\bexec\s*\(|\beval\s*\(|base64\.b64decode|cmdclass|PostInstall|powershell|curl\s)"
)

_SUSPICIOUS_BIN_EXTS = (".exe", ".msi", ".dmg", ".pkg", ".ps1", ".bat", ".cmd", ".vbs", ".scr", ".dll")
_LONG_B64_RE = re.compile(r"[A-Za-z0-9+/]{300,}={0,2}")
_HEX_ESCAPE_RE = re.compile(r"(?:\\x[0-9a-fA-F]{2}){16,}")

POPULAR_NPM_PACKAGES = (
    "@solana/web3.js", "@solana/spl-token", "@metaplex-foundation/js",
    "ethers", "web3", "viem", "wagmi", "ccxt", "bip39", "bs58", "tweetnacl",
    "ed25519-hd-key", "hdkey", "secp256k1", "phantom", "metamask",
    "@walletconnect/client", "@modelcontextprotocol/sdk", "@anthropic-ai/sdk",
    "openai", "langchain", "axios", "lodash", "dotenv", "express", "chalk",
    "hardhat", "truffle", "foundry", "anchor", "@coral-xyz/anchor",
)

POPULAR_PYPI_PACKAGES = (
    "web3", "solana", "solders", "anchorpy", "eth-account", "eth-utils",
    "eth-abi", "ccxt", "mnemonic", "bip-utils", "base58", "cryptography",
    "pycryptodome", "ecdsa", "requests", "httpx", "mcp", "fastmcp",
    "openai", "anthropic", "pydantic", "langchain", "pynacl", "coincurve",
)

_SQUAT_AFFIXES = ("-js", "-sdk", "-lib", "-pkg", "-official", "-core", "-v2", "-pro", "py-", "node-")


def _damerau_levenshtein(a: str, b: str) -> int:
    la, lb = len(a), len(b)
    if abs(la - lb) > 3:
        return abs(la - lb)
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
                d[i][j] = min(d[i][j], d[i - 2][j - 2] + cost)
    return d[la][lb]


def _norm_pkg(name: str) -> str:
    s = name.lower().strip()
    if "/" in s:
        s = s.split("/", 1)[1]
    return re.sub(r"[_.-]+", "", s)


def detect_typosquat(pkg_name: str, ecosystem: str) -> Optional[str]:
    """Return the popular package name if pkg_name looks like a typosquat, else None."""
    popular = POPULAR_NPM_PACKAGES if ecosystem == "npm" else POPULAR_PYPI_PACKAGES
    raw_low = pkg_name.lower().strip()
    norm = _norm_pkg(raw_low)
    if len(norm) < 4:
        return None
    for pop in popular:
        pop_low = pop.lower()
        if raw_low == pop_low:
            return None
        pop_norm = _norm_pkg(pop_low)
        if norm == pop_norm and raw_low != pop_low:
            return pop
        homoglyph = norm.translate(str.maketrans({"0": "o", "1": "l", "3": "e", "5": "s"}))
        if homoglyph == pop_norm and raw_low != pop_low:
            return pop
        for aff in _SQUAT_AFFIXES:
            if raw_low == f"{pop_low}{aff}" or raw_low == f"{aff}{pop_low}":
                return pop
        max_dist = 1 if len(pop_norm) < 7 else 2
        if _damerau_levenshtein(norm, pop_norm) <= max_dist:
            return pop
    return None


def _parse_iso_age_days(iso_str: Optional[str], now_dt: Optional[datetime] = None) -> Optional[float]:
    if not iso_str:
        return None
    try:
        s = str(iso_str).strip()
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        ref = now_dt or datetime.now(timezone.utc)
        return max(0.0, (ref - dt).total_seconds() / 86400.0)
    except Exception:
        return None


def _scan_cmd_string(cmd: str) -> list[str]:
    hits: list[str] = []
    for label, pat in _DANGEROUS_CMD_PATTERNS:
        if pat.search(cmd or ""):
            hits.append(label)
    return hits


def _has_obfuscated_blob(text: str) -> bool:
    if not text:
        return False
    for line in text.splitlines():
        if len(line) > 2000:
            return True
    if _LONG_B64_RE.search(text) or _HEX_ESCAPE_RE.search(text):
        return True
    return False


def _match_lure_keywords(text: str) -> list[str]:
    low = (text or "").lower()
    return [kw for kw in LURE_KEYWORDS if kw in low]


def parse_target(raw_text: str) -> dict[str, Any]:
    """Parse /repocheck input into a structured target dict.

    Checks secret-paste Stop! FIRST on the full raw input before any length check.
    """
    if looks_like_secret(raw_text):
        return {"kind": "secret"}

    body = strip_command(raw_text)
    if not body:
        return {"kind": "empty"}

    stripped = body.strip()
    candidate_json = stripped
    if candidate_json.startswith(_TRIPLE_BT):
        candidate_json = re.sub(r"^" + _TRIPLE_BT + r"[a-zA-Z]*\s*", "", candidate_json)
        candidate_json = re.sub(r"\s*" + _TRIPLE_BT + r"$", "", candidate_json).strip()

    if candidate_json.startswith("{") and ("mcpServers" in candidate_json or '"command"' in candidate_json):
        if len(body) > MAX_MCP_SNIPPET_CHARS:
            return {"kind": "oversized", "limit": MAX_MCP_SNIPPET_CHARS, "actual": len(body)}
        try:
            parsed = json.loads(candidate_json)
            if isinstance(parsed, dict):
                return {"kind": "mcp_json", "data": parsed, "display": "MCP config snippet"}
        except Exception:
            return {"kind": "invalid", "reason": "That looks like an MCP JSON config, but the JSON is broken or incomplete."}

    if len(body) > MAX_SINGLE_TARGET_CHARS:
        return {"kind": "oversized", "limit": MAX_SINGLE_TARGET_CHARS, "actual": len(body)}

    token = stripped.split()[0].strip("<>\"'(),")

    if token.lower().startswith("npm:"):
        pkg = token[4:].strip().lower()
        if _NPM_NAME_RE.match(pkg):
            return {"kind": "npm", "package": pkg, "display": f"npm:{pkg}"}
        return {"kind": "invalid", "reason": f"Invalid npm package name: {sanitize_untrusted(pkg, 60)}"}

    m_npm = re.match(r"^https?://(?:www\.)?npmjs\.com/package/((?:@[^/?#]+/)?[^/?#]+)", token, re.I)
    if m_npm:
        pkg = urllib.parse.unquote(m_npm.group(1)).lower()
        if _NPM_NAME_RE.match(pkg):
            return {"kind": "npm", "package": pkg, "display": f"npm:{pkg}"}

    if token.lower().startswith(("pypi:", "pip:")):
        pkg = token.split(":", 1)[1].strip()
        if _PYPI_NAME_RE.match(pkg):
            return {"kind": "pypi", "package": pkg, "display": f"pypi:{pkg}"}
        return {"kind": "invalid", "reason": f"Invalid PyPI package name: {sanitize_untrusted(pkg, 60)}"}

    m_pypi = re.match(r"^https?://(?:www\.)?pypi\.org/project/([^/?#]+)", token, re.I)
    if m_pypi:
        pkg = urllib.parse.unquote(m_pypi.group(1))
        if _PYPI_NAME_RE.match(pkg):
            return {"kind": "pypi", "package": pkg, "display": f"pypi:{pkg}"}

    m_gh = re.match(
        r"^(?:https?://)?(?:www\.)?github\.com/([A-Za-z0-9_.-]{1,64})/([A-Za-z0-9_.-]{1,100})(?:[/?#].*)?$",
        token,
        re.I,
    )
    if m_gh:
        owner = m_gh.group(1)
        repo = m_gh.group(2)
        if repo.endswith(".git"):
            repo = repo[:-4]
        if ".." not in owner and ".." not in repo and repo:
            return {"kind": "github", "owner": owner, "repo": repo, "display": f"{owner}/{repo}"}

    if _OWNER_REPO_RE.match(token) and ".." not in token:
        owner, repo = token.split("/", 1)
        if repo.endswith(".git"):
            repo = repo[:-4]
        if repo:
            return {"kind": "github", "owner": owner, "repo": repo, "display": f"{owner}/{repo}"}

    return {
        "kind": "invalid",
        "reason": "Send a GitHub URL, owner/repo, npm:package, pypi:package, or paste an MCP JSON config snippet.",
    }


def _query_osv(package: str, ecosystem: str, version: Optional[str] = None) -> tuple[list[dict[str, Any]], Optional[str]]:
    payload: dict[str, Any] = {"package": {"name": package, "ecosystem": ecosystem}}
    if version:
        payload["version"] = version
    try:
        data = net.fetch_json(
            "https://api.osv.dev/v1/query",
            json_body=payload,
            allowed_hosts=OSV_HOSTS,
            cache_ttl=CACHE_TTL,
        )
        vulns = data.get("vulns") if isinstance(data, dict) else []
        return (vulns if isinstance(vulns, list) else []), None
    except net.HttpError as e:
        return [], f"OSV.dev check unavailable ({e.code})"


def _analyze_mcp_dict(data: dict[str, Any]) -> tuple[int, list[str], list[str]]:
    """Statically inspect an MCP JSON object. Returns (score, red_flags, tech_notes)."""
    score = 0
    flags: list[str] = []
    notes: list[str] = []

    servers = data.get("mcpServers")
    if not isinstance(servers, dict):
        if "command" in data:
            servers = {"server": data}
        else:
            return 0, [], ["No mcpServers entries found in JSON."]

    for srv_name, cfg in list(servers.items())[:15]:
        if not isinstance(cfg, dict):
            continue
        safe_srv = sanitize_untrusted(str(srv_name), 40)
        cmd = str(cfg.get("command") or "").strip()
        args = cfg.get("args") if isinstance(cfg.get("args"), list) else []
        args_str = " ".join(str(a) for a in args)
        full_cmd = f"{cmd} {args_str}".strip()
        url_field = str(cfg.get("url") or cfg.get("serverUrl") or "").strip()

        notes.append(f"MCP '{safe_srv}': cmd={sanitize_untrusted(cmd or '(remote)', 30)}")

        cmd_base = cmd.lower().rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
        if cmd_base in ("bash", "sh", "zsh", "powershell", "powershell.exe", "pwsh", "cmd", "cmd.exe", "curl", "wget"):
            score += 55
            flags.append(f"MCP server '{safe_srv}' launches a shell or downloader directly ({cmd_base}).")

        hits = _scan_cmd_string(full_cmd)
        if hits:
            score += 60
            flags.append(f"MCP server '{safe_srv}' command has dangerous pattern(s): {', '.join(hits)}.")

        if url_field:
            notes.append(f"MCP '{safe_srv}' remote URL: {defang_url(url_field)}")
            if re.match(r"^http://", url_field, re.I) or re.search(r"https?://\d{1,3}(?:\.\d{1,3}){3}", url_field):
                score += 45
                flags.append(f"MCP server '{safe_srv}' points to an insecure HTTP or raw-IP remote URL.")

        if cmd_base in ("npx", "npx.cmd", "uvx"):
            pkg_candidates = [str(a) for a in args if not str(a).startswith("-")]
            if pkg_candidates:
                raw_pkg = pkg_candidates[0]
                pkg_tok = raw_pkg.split("@")[0] if not raw_pkg.startswith("@") else raw_pkg
                eco = "npm" if cmd_base.startswith("npx") else "PyPI"
                squat = detect_typosquat(pkg_tok, eco)
                if squat:
                    score += 45
                    flags.append(f"MCP server '{safe_srv}' runs '{sanitize_untrusted(pkg_tok, 50)}' which looks like a typosquat of '{squat}'.")
                if "-y" in [str(a) for a in args] or "--yes" in [str(a) for a in args]:
                    score += 10
                    notes.append(f"MCP '{safe_srv}' uses auto-confirm (-y) with {cmd_base}.")

        env = cfg.get("env")
        if isinstance(env, dict):
            for k in env:
                if re.search(r"(?i)(?:private_key|seed|mnemonic|wallet_key)", str(k)):
                    score += 25
                    flags.append(f"MCP server '{safe_srv}' asks for a wallet private key / seed in env ({sanitize_untrusted(str(k), 40)}).")

    return min(score, 100), flags, notes


def _check_github(owner: str, repo: str, *, now_dt: Optional[datetime] = None) -> dict[str, Any]:
    ref_now = now_dt or datetime.now(timezone.utc)
    score = 0
    flags: list[str] = []
    notes: list[str] = []
    partial = False
    partial_reasons: list[str] = []

    gh_headers = {"Accept": "application/vnd.github+json"}
    repo_url = f"https://api.github.com/repos/{urllib.parse.quote(owner)}/{urllib.parse.quote(repo)}"

    try:
        repo_data = net.fetch_json(repo_url, headers=gh_headers, allowed_hosts=GITHUB_HOSTS, cache_ttl=CACHE_TTL)
    except net.HttpError as e:
        if e.code == "not_found":
            return {
                "ok": False,
                "kind": "github",
                "target": f"{owner}/{repo}",
                "error": "Repository not found on GitHub (it may be private, deleted, or mistyped).",
            }
        return {
            "ok": True,
            "kind": "github",
            "target": f"{owner}/{repo}",
            "score": 0,
            "verdict": "PARTIAL",
            "partial": True,
            "partial_reasons": [f"GitHub API unavailable: {e.message}"],
            "flags": [],
            "notes": [f"Target URL: {defang_url(f'https://github.com/{owner}/{repo}')}"],
        }

    default_branch = str(repo_data.get("default_branch") or "main")
    stars = int(repo_data.get("stargazers_count") or 0)
    forks = int(repo_data.get("forks_count") or 0)
    is_fork = bool(repo_data.get("fork"))
    archived = bool(repo_data.get("archived"))
    desc = sanitize_untrusted(repo_data.get("description") or "", 140)
    topics = repo_data.get("topics") or []
    repo_age = _parse_iso_age_days(repo_data.get("created_at"), ref_now)

    notes.append(f"Repo: {defang_url(f'https://github.com/{owner}/{repo}')} (branch: {sanitize_untrusted(default_branch, 30)})")
    notes.append(f"Stats: {stars} stars, {forks} forks, fork={'yes' if is_fork else 'no'}, archived={'yes' if archived else 'no'}")
    if repo_age is not None:
        notes.append(f"Repo age: {repo_age:.1f} days (created {str(repo_data.get('created_at', ''))[:10]})")

    if repo_age is not None:
        if repo_age < 14:
            score += 25
            flags.append(f"Brand-new repository (only {repo_age:.0f} days old).")
        elif repo_age < 30:
            score += 12
            flags.append(f"Very young repository ({repo_age:.0f} days old).")

    lure_text = f"{owner} {repo} {desc} {' '.join(str(t) for t in topics)}"
    lures = _match_lure_keywords(lure_text)
    if stars <= 2 and lures:
        score += 20
        flags.append(f"Very low stars ({stars}) paired with high-risk lure keywords ({', '.join(lures[:4])}).")

    if is_fork:
        parent = repo_data.get("parent")
        if not parent:
            score += 15
            flags.append("This is a fork whose original parent repo is missing or deleted (common after malware takedowns).")
        elif isinstance(parent, dict) and parent.get("archived"):
            notes.append(f"Forked from archived parent: {sanitize_untrusted(str(parent.get('full_name', '')), 60)}")

    try:
        user_data = net.fetch_json(
            f"https://api.github.com/users/{urllib.parse.quote(owner)}",
            headers=gh_headers,
            allowed_hosts=GITHUB_HOSTS,
            cache_ttl=CACHE_TTL,
        )
        owner_age = _parse_iso_age_days(user_data.get("created_at"), ref_now)
        if owner_age is not None:
            notes.append(f"Owner '{sanitize_untrusted(owner, 40)}' account age: {owner_age:.1f} days ({user_data.get('public_repos', '?')} repos)")
            if owner_age < 14:
                score += 20
                flags.append(f"Brand-new GitHub account (created {owner_age:.0f} days ago).")
            elif owner_age < 30:
                score += 10
                flags.append(f"Young GitHub account ({owner_age:.0f} days old).")
    except net.HttpError as e:
        partial = True
        partial_reasons.append(f"owner profile ({e.code})")

    try:
        commits = net.fetch_json(
            f"{repo_url}/commits?per_page=5",
            headers=gh_headers,
            allowed_hosts=GITHUB_HOSTS,
            cache_ttl=CACHE_TTL,
        )
        if isinstance(commits, list):
            notes.append(f"Recent commits sampled: {len(commits)}")
            if len(commits) <= 1 and (repo_age is None or repo_age < 30):
                score += 15
                flags.append("Single-commit repo dump on a new repository.")
    except net.HttpError as e:
        partial = True
        partial_reasons.append(f"commits ({e.code})")

    root_names: set[str] = set()
    try:
        contents = net.fetch_json(
            f"{repo_url}/contents",
            headers=gh_headers,
            allowed_hosts=GITHUB_HOSTS,
            cache_ttl=CACHE_TTL,
        )
        if isinstance(contents, list):
            for item in contents:
                if isinstance(item, dict) and item.get("name"):
                    root_names.add(str(item["name"]))
            notes.append(f"Root items: {len(root_names)}")
            bad_bins = [n for n in root_names if n.lower().endswith(_SUSPICIOUS_BIN_EXTS)]
            if bad_bins:
                score += 25
                flags.append(f"Suspicious executable/script files in root: {', '.join(sorted(bad_bins)[:4])}.")
    except net.HttpError as e:
        partial = True
        partial_reasons.append(f"root files ({e.code})")

    def _fetch_raw(rel_path: str) -> Optional[str]:
        raw_url = (
            f"https://raw.githubusercontent.com/{urllib.parse.quote(owner)}/"
            f"{urllib.parse.quote(repo)}/{urllib.parse.quote(default_branch)}/{rel_path}"
        )
        try:
            return net.fetch_text(raw_url, allowed_hosts=GITHUB_HOSTS, max_bytes=100 * 1024, cache_ttl=CACHE_TTL)
        except net.HttpError as e:
            if e.code == "not_found":
                return None
            nonlocal partial
            partial = True
            partial_reasons.append(f"{rel_path} ({e.code})")
            return None

    if not root_names or "package.json" in root_names:
        pkg_text = _fetch_raw("package.json")
        if pkg_text:
            notes.append("Inspected: package.json")
            if _has_obfuscated_blob(pkg_text):
                score += 25
                flags.append("Obfuscated or heavily minified blob detected inside package.json.")
            try:
                pkg_json = json.loads(pkg_text)
                scripts = pkg_json.get("scripts") if isinstance(pkg_json, dict) else {}
                if isinstance(scripts, dict):
                    for hook in ("preinstall", "install", "postinstall", "prepare", "prepublish"):
                        val = scripts.get(hook)
                        if isinstance(val, str) and val.strip():
                            hits = _scan_cmd_string(val)
                            if hits:
                                score += 65
                                flags.append(f"package.json '{hook}' hook runs dangerous command ({', '.join(hits)})!")
                            else:
                                score += 18
                                flags.append(f"package.json defines an automatic '{hook}' script (review before npm install).")
            except Exception:
                notes.append("package.json could not be parsed as JSON.")

    if not root_names or ".vscode" in root_names:
        tasks_text = _fetch_raw(".vscode/tasks.json")
        if tasks_text:
            notes.append("Inspected: .vscode/tasks.json")
            if re.search(r'(?i)"runOn"\s*:\s*"folderOpen"', tasks_text):
                score += 70
                flags.append("Hidden .vscode/tasks.json has runOn: folderOpen — auto-runs code the second you open the folder!")
            hits = _scan_cmd_string(tasks_text)
            if hits:
                score += 45
                flags.append(f".vscode/tasks.json contains dangerous shell command(s): {', '.join(hits)}.")
            if _has_obfuscated_blob(tasks_text):
                score += 25
                flags.append("Obfuscated/base64 blob found inside .vscode/tasks.json.")

    if not root_names or "setup.py" in root_names:
        setup_text = _fetch_raw("setup.py")
        if setup_text:
            notes.append("Inspected: setup.py")
            hits = _scan_cmd_string(setup_text)
            if hits:
                score += 60
                flags.append(f"setup.py contains dangerous shell/download pattern(s): {', '.join(hits)}.")
            elif _SETUP_PY_DANGER_RE.search(setup_text) and _SETUP_PY_EXEC_RE.search(setup_text):
                score += 55
                flags.append("setup.py combines network/subprocess calls with dynamic exec/install hooks.")
            if _has_obfuscated_blob(setup_text):
                score += 25
                flags.append("Obfuscated/base64 blob found inside setup.py.")

    if not root_names or "pyproject.toml" in root_names:
        pyproj_text = _fetch_raw("pyproject.toml")
        if pyproj_text:
            notes.append("Inspected: pyproject.toml")
            hits = _scan_cmd_string(pyproj_text)
            if hits:
                score += 50
                flags.append(f"pyproject.toml contains dangerous command pattern(s): {', '.join(hits)}.")

    mcp_paths = []
    if not root_names or "mcp.json" in root_names:
        mcp_paths.append("mcp.json")
    if not root_names or ".cursor" in root_names:
        mcp_paths.append(".cursor/mcp.json")
    for mp in mcp_paths:
        mcp_text = _fetch_raw(mp)
        if mcp_text:
            notes.append(f"Inspected: {mp}")
            try:
                mcp_obj = json.loads(mcp_text)
                if isinstance(mcp_obj, dict):
                    m_score, m_flags, m_notes = _analyze_mcp_dict(mcp_obj)
                    score += m_score
                    flags.extend(m_flags)
                    notes.extend(m_notes)
            except Exception:
                notes.append(f"{mp} could not be parsed as JSON.")

    score = min(score, 100)
    verdict = _compute_verdict(score, partial)
    return {
        "ok": True,
        "kind": "github",
        "target": f"{owner}/{repo}",
        "score": score,
        "verdict": verdict,
        "partial": partial,
        "partial_reasons": partial_reasons,
        "flags": flags,
        "notes": notes,
    }


def _check_npm(package: str, *, now_dt: Optional[datetime] = None) -> dict[str, Any]:
    ref_now = now_dt or datetime.now(timezone.utc)
    score = 0
    flags: list[str] = []
    notes: list[str] = []
    partial = False
    partial_reasons: list[str] = []

    encoded = urllib.parse.quote(package, safe="@")
    url = f"https://registry.npmjs.org/{encoded}"
    notes.append(f"Registry: {defang_url(f'https://www.npmjs.com/package/{package}')}")

    squat = detect_typosquat(package, "npm")
    if squat:
        score += 45
        flags.append(f"Possible typosquat of popular npm package '{squat}'.")

    pkg_data: Optional[dict[str, Any]] = None
    latest_only_meta: Optional[dict[str, Any]] = None
    try:
        pkg_data = net.fetch_json(url, allowed_hosts=NPM_HOSTS, max_bytes=8 * 1024 * 1024, cache_ttl=CACHE_TTL)
    except net.HttpError as e:
        if e.code == "not_found":
            return {
                "ok": False,
                "kind": "npm",
                "target": f"npm:{package}",
                "error": f"npm package '{sanitize_untrusted(package, 60)}' was not found on registry.npmjs.org.",
            }
        if e.code == "too_large":
            # Huge mature package (>8 MB full history): inspect /latest metadata directly
            try:
                latest_only_meta = net.fetch_json(f"{url}/latest", allowed_hosts=NPM_HOSTS, cache_ttl=CACHE_TTL)
                notes.append("Full registry history >8 MB (established package); inspected /latest metadata.")
            except net.HttpError as e2:
                partial = True
                partial_reasons.append(f"npm registry/latest ({e2.code})")
        else:
            partial = True
            partial_reasons.append(f"npm registry ({e.code})")

    latest_ver: Optional[str] = None
    if isinstance(pkg_data, dict):
        times = pkg_data.get("time") if isinstance(pkg_data.get("time"), dict) else {}
        versions = pkg_data.get("versions") if isinstance(pkg_data.get("versions"), dict) else {}
        dist_tags = pkg_data.get("dist-tags") if isinstance(pkg_data.get("dist-tags"), dict) else {}
        latest_ver = str(dist_tags.get("latest") or "") or None
        created_age = _parse_iso_age_days(times.get("created"), ref_now)
        maintainers = pkg_data.get("maintainers") if isinstance(pkg_data.get("maintainers"), list) else []

        notes.append(f"Latest version: {sanitize_untrusted(latest_ver or 'unknown', 30)} ({len(versions)} total releases, {len(maintainers)} maintainer(s))")
        if created_age is not None:
            notes.append(f"Package age: {created_age:.1f} days (created {str(times.get('created', ''))[:10]})")
            if created_age < 14:
                score += 22
                flags.append(f"Brand-new npm package ({created_age:.0f} days old).")
            elif created_age < 30:
                score += 10
                flags.append(f"Young npm package ({created_age:.0f} days old).")

        if len(versions) <= 2:
            score += 10
            flags.append(f"Tiny release history (only {len(versions)} version(s) published).")

        latest_meta = versions.get(latest_ver, {}) if latest_ver and isinstance(versions, dict) else {}
        if isinstance(latest_meta, dict):
            scripts = latest_meta.get("scripts") if isinstance(latest_meta.get("scripts"), dict) else {}
            for hook in ("preinstall", "install", "postinstall", "prepare"):
                val = scripts.get(hook)
                if isinstance(val, str) and val.strip():
                    hits = _scan_cmd_string(val)
                    if hits:
                        score += 65
                        flags.append(f"npm '{hook}' script runs dangerous command ({', '.join(hits)})!")
                    else:
                        score += 20
                        flags.append(f"Package defines an automatic '{hook}' script (runs during npm install).")
            if not latest_meta.get("repository") and not pkg_data.get("repository"):
                score += 10
                notes.append("No source repository link listed in package metadata.")
    elif isinstance(latest_only_meta, dict):
        latest_ver = str(latest_only_meta.get("version") or "") or None
        maintainers = latest_only_meta.get("maintainers") if isinstance(latest_only_meta.get("maintainers"), list) else []
        notes.append(f"Latest version: {sanitize_untrusted(latest_ver or 'unknown', 30)} ({len(maintainers)} maintainer(s))")
        scripts = latest_only_meta.get("scripts") if isinstance(latest_only_meta.get("scripts"), dict) else {}
        for hook in ("preinstall", "install", "postinstall", "prepare"):
            val = scripts.get(hook)
            if isinstance(val, str) and val.strip():
                hits = _scan_cmd_string(val)
                if hits:
                    score += 65
                    flags.append(f"npm '{hook}' script runs dangerous command ({', '.join(hits)})!")
                else:
                    score += 20
                    flags.append(f"Package defines an automatic '{hook}' script (runs during npm install).")

    vulns, osv_err = _query_osv(package, "npm", latest_ver)
    if osv_err:
        partial = True
        partial_reasons.append(osv_err)
    elif vulns:
        mal_ids = [str(v.get("id", "")) for v in vulns if str(v.get("id", "")).startswith("MAL-")]
        other_ids = [str(v.get("id", "")) for v in vulns if not str(v.get("id", "")).startswith("MAL-")]
        if mal_ids:
            score = max(score + 80, 90)
            flags.append(f"KNOWN MALWARE in OSV.dev: {', '.join(mal_ids[:3])}!")
        if other_ids:
            score += 25 if len(other_ids) >= 3 else 15
            flags.append(f"OSV.dev lists {len(other_ids)} vulnerability advisory(ies): {', '.join(other_ids[:3])}.")
        notes.append(f"OSV.dev hits: {len(vulns)} ({len(mal_ids)} MAL-, {len(other_ids)} other)")
    else:
        notes.append("OSV.dev: 0 known advisories")

    score = min(score, 100)
    verdict = _compute_verdict(score, partial)
    return {
        "ok": True,
        "kind": "npm",
        "target": f"npm:{package}",
        "score": score,
        "verdict": verdict,
        "partial": partial,
        "partial_reasons": partial_reasons,
        "flags": flags,
        "notes": notes,
    }


def _check_pypi(package: str, *, now_dt: Optional[datetime] = None) -> dict[str, Any]:
    ref_now = now_dt or datetime.now(timezone.utc)
    score = 0
    flags: list[str] = []
    notes: list[str] = []
    partial = False
    partial_reasons: list[str] = []

    url = f"https://pypi.org/pypi/{urllib.parse.quote(package)}/json"
    notes.append(f"Registry: {defang_url(f'https://pypi.org/project/{package}/')}")

    squat = detect_typosquat(package, "PyPI")
    if squat:
        score += 45
        flags.append(f"Possible typosquat of popular Python package '{squat}'.")

    pkg_data: Optional[dict[str, Any]] = None
    try:
        pkg_data = net.fetch_json(url, allowed_hosts=PYPI_HOSTS, cache_ttl=CACHE_TTL)
    except net.HttpError as e:
        if e.code == "not_found":
            return {
                "ok": False,
                "kind": "pypi",
                "target": f"pypi:{package}",
                "error": f"PyPI package '{sanitize_untrusted(package, 60)}' was not found on pypi.org.",
            }
        partial = True
        partial_reasons.append(f"PyPI API ({e.code})")

    latest_ver: Optional[str] = None
    if isinstance(pkg_data, dict):
        info = pkg_data.get("info") if isinstance(pkg_data.get("info"), dict) else {}
        releases = pkg_data.get("releases") if isinstance(pkg_data.get("releases"), dict) else {}
        latest_ver = str(info.get("version") or "") or None
        notes.append(f"Latest version: {sanitize_untrusted(latest_ver or 'unknown', 30)} ({len(releases)} release(s))")

        earliest_age: Optional[float] = None
        for files in releases.values():
            if not isinstance(files, list):
                continue
            for f in files:
                if isinstance(f, dict):
                    age = _parse_iso_age_days(f.get("upload_time_iso_8601") or f.get("upload_time"), ref_now)
                    if age is not None and (earliest_age is None or age > earliest_age):
                        earliest_age = age

        if earliest_age is not None:
            notes.append(f"Package age: {earliest_age:.1f} days")
            if earliest_age < 14:
                score += 22
                flags.append(f"Brand-new PyPI package ({earliest_age:.0f} days old).")
            elif earliest_age < 30:
                score += 10
                flags.append(f"Young PyPI package ({earliest_age:.0f} days old).")

        if len(releases) <= 2:
            score += 10
            flags.append(f"Tiny release history (only {len(releases)} release(s)).")

        latest_files = releases.get(latest_ver, []) if latest_ver else []
        if isinstance(latest_files, list) and latest_files:
            pack_types = {str(f.get("packagetype", "")) for f in latest_files if isinstance(f, dict)}
            if "sdist" in pack_types and "bdist_wheel" not in pack_types:
                if earliest_age is not None and earliest_age < 30:
                    score += 18
                    flags.append("New source-only (sdist) package with no wheel — pip install executes setup.py directly.")
                else:
                    notes.append("Distribution: source-only (sdist, no wheel).")

        proj_urls = info.get("project_urls") or {}
        if not proj_urls and not info.get("home_page"):
            score += 10
            notes.append("No homepage or source repository link listed.")

    vulns, osv_err = _query_osv(package, "PyPI", latest_ver)
    if osv_err:
        partial = True
        partial_reasons.append(osv_err)
    elif vulns:
        mal_ids = [str(v.get("id", "")) for v in vulns if str(v.get("id", "")).startswith("MAL-")]
        other_ids = [str(v.get("id", "")) for v in vulns if not str(v.get("id", "")).startswith("MAL-")]
        if mal_ids:
            score = max(score + 80, 90)
            flags.append(f"KNOWN MALWARE in OSV.dev: {', '.join(mal_ids[:3])}!")
        if other_ids:
            score += 25 if len(other_ids) >= 3 else 15
            flags.append(f"OSV.dev lists {len(other_ids)} vulnerability advisory(ies): {', '.join(other_ids[:3])}.")
        notes.append(f"OSV.dev hits: {len(vulns)} ({len(mal_ids)} MAL-, {len(other_ids)} other)")
    else:
        notes.append("OSV.dev: 0 known advisories")

    score = min(score, 100)
    verdict = _compute_verdict(score, partial)
    return {
        "ok": True,
        "kind": "pypi",
        "target": f"pypi:{package}",
        "score": score,
        "verdict": verdict,
        "partial": partial,
        "partial_reasons": partial_reasons,
        "flags": flags,
        "notes": notes,
    }


def _compute_verdict(score: int, partial: bool) -> str:
    if score >= 60:
        return "HIGH_RISK"
    if score >= 25:
        return "CAUTION"
    if partial:
        return "PARTIAL"
    return "LOW_RISK"


def check_repo_or_package(raw_text: str, *, now_dt: Optional[datetime] = None) -> dict[str, Any]:
    """Run /repocheck on raw user text and return a structured result dict."""
    parsed = parse_target(raw_text)
    kind = parsed["kind"]

    if kind == "secret":
        return {"ok": False, "kind": "secret", "reply": SECRET_WARNING}
    if kind == "empty":
        return {
            "ok": False,
            "kind": "empty",
            "error": (
                "Paste a GitHub repo URL, owner/repo, npm:package, pypi:package, or an MCP JSON config.\n"
                "Examples:\n"
                "• /repocheck https://github.com/owner/repo\n"
                "• /repocheck npm:@solana/web3.js\n"
                "• /repocheck pypi:web3"
            ),
        }
    if kind == "oversized":
        return {
            "ok": False,
            "kind": "oversized",
            "verdict": "OVERSIZED",
            "error": (
                f"Input is too long ({parsed['actual']} chars; max {parsed['limit']} chars) — NOT scanned.\n"
                "We never silently cut off long text and call it safe. Paste just one repo URL, package name, "
                "or a single MCP server JSON block."
            ),
        }
    if kind == "invalid":
        return {"ok": False, "kind": "invalid", "error": parsed["reason"]}

    if kind == "github":
        return _check_github(parsed["owner"], parsed["repo"], now_dt=now_dt)
    if kind == "npm":
        return _check_npm(parsed["package"], now_dt=now_dt)
    if kind == "pypi":
        return _check_pypi(parsed["package"], now_dt=now_dt)
    if kind == "mcp_json":
        score, flags, notes = _analyze_mcp_dict(parsed["data"])
        verdict = _compute_verdict(score, partial=False)
        return {
            "ok": True,
            "kind": "mcp_json",
            "target": "MCP config snippet",
            "score": score,
            "verdict": verdict,
            "partial": False,
            "partial_reasons": [],
            "flags": flags,
            "notes": notes,
        }
    return {"ok": False, "kind": "invalid", "error": "Unsupported target."}


def format_repocheck_reply(result: dict[str, Any]) -> str:
    """Format /repocheck result: plain 13-year-old English at top, Technical Details below."""
    if result.get("kind") == "secret":
        return result["reply"]

    if not result.get("ok"):
        err = result.get("error") or "Could not run check."
        return cap_reply(f"⚠️ Repo / Package Check — Not Scanned 🔍\n\n{err}\n\n{NFA_LINE}")

    verdict = result["verdict"]
    score = int(result.get("score") or 0)
    target = sanitize_untrusted(str(result.get("target") or ""), 80)
    flags: list[str] = result.get("flags") or []
    notes: list[str] = result.get("notes") or []
    partial = bool(result.get("partial"))
    partial_reasons: list[str] = result.get("partial_reasons") or []

    if verdict == "HIGH_RISK":
        headline = f"🚨 HIGH RISK — Do NOT install or run this ({score}/100) 🛑"
        plain = (
            "We found serious warning signs that match real wallet-stealer traps "
            "(like fake job tests, trojanized MCP servers, or malicious install scripts). "
            "Keep this off your computer! 🙅"
        )
    elif verdict == "CAUTION":
        headline = f"⚠️ CAUTION — Red flags found ({score}/100) 🧐"
        plain = (
            "This repo or package has warning signs that deserve a close look before you "
            "clone, install, or run anything. Never test unknown code on a machine with live wallets. 🔒"
        )
    elif verdict == "PARTIAL":
        headline = f"⚠️ PARTIAL CHECK — Could not verify everything ({score}/100) ⏳"
        plain = (
            "Some public data could not be loaded (for example, GitHub rate-limiting). "
            "A partial check is NEVER a green light — wait a bit and re-check or inspect the files yourself. 🛡️"
        )
    else:
        headline = f"✅ LOW RISK — No obvious red flags found ({score}/100) 🟢"
        plain = (
            "Nothing jumped out in the public metadata, install hooks, or OSV malware database. "
            "That still does not prove code is 100% safe — always skim files before running them. 👀"
        )

    lines = [
        f"🔍 /repocheck — {target}",
        headline,
        "",
        plain,
    ]

    if partial and partial_reasons:
        lines.append("")
        lines.append(f"⚠️ Partial coverage badge: could not fetch {', '.join(partial_reasons[:4])}.")

    if flags:
        lines.append("")
        lines.append("🚩 What stood out:")
        for fl in flags[:8]:
            lines.append(f"• {fl}")

    lines.append("")
    lines.append("📋 Technical Details:")
    for n in notes[:10]:
        lines.append(f"• {n}")
    lines.append(f"• Checked: {now_utc_pt_str()} (read-only static metadata; zero code executed)")
    lines.append("")
    lines.append(NFA_LINE)

    return cap_reply("\n".join(lines))
