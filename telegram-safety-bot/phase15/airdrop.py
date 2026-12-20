"""Phase 15: /airdrop — Fake Airdrop / Claim-Site Lookalike, Fresh-Domain & EIP-712 Drain Signature Checker.

Pure Python stdlib only, zero paid API keys.
"""

from __future__ import annotations

import json
import re
import urllib.parse
from datetime import datetime, timezone
from typing import Any, Callable

from .net import HttpError, _ip_literal_kind, fetch_json
from .safety import (
    MAX_AIRDROP_INPUT_CHARS,
    MAX_TELEGRAM_CHARS,
    NFA_LINE,
    SECRET_WARNING,
    detect_secret_paste,
    enforce_telegram_cap,
    defang_host,
    sanitize_display_text,
    short_addr,
)

OFFICIAL_PROTOCOLS: dict[str, tuple[str, ...]] = {
    "jupiter": ("jup.ag", "jupuary.jup.ag"),
    "hyperliquid": ("hyperliquid.xyz", "app.hyperliquid.xyz", "hyperfoundation.org"),
    "polymarket": ("polymarket.com",),
    "phantom": ("phantom.app", "phantom.com"),
    "solflare": ("solflare.com",),
    "pumpfun": ("pump.fun",),
    "raydium": ("raydium.io",),
    "uniswap": ("uniswap.org", "app.uniswap.org"),
    "aave": ("aave.com", "app.aave.com"),
    "lido": ("lido.fi", "stake.lido.fi"),
    "base": ("base.org", "bridge.base.org"),
    "arbitrum": ("arbitrum.io", "arbitrum.foundation", "bridge.arbitrum.io"),
    "optimism": ("optimism.io", "app.optimism.io"),
    "wormhole": ("wormhole.com", "portalbridge.com"),
    "layerzero": ("layerzero.network", "stargate.finance"),
    "solana": ("solana.com", "solana.org"),
    "ethereum": ("ethereum.org",),
    "metamask": ("metamask.io", "portfolio.metamask.io"),
    "ledger": ("ledger.com",),
    "blur": ("blur.io",),
    "opensea": ("opensea.io",),
    "magiceden": ("magiceden.io", "magiceden.us"),
    "tensor": ("tensor.trade",),
    "costcocat": ("costcocat.com",),
    "ethena": ("ethena.fi", "app.ethena.fi"),
    "eigenlayer": ("eigenlayer.xyz", "app.eigenlayer.xyz"),
    "starknet": ("starknet.io",),
    "zksync": ("zksync.io", "zknation.io"),
    "berachain": ("berachain.com",),
    "monad": ("monad.xyz",),
}

BRAND_KEYWORDS: dict[str, str] = {
    "jupiter": "jupiter",
    "jupuary": "jupiter",
    "hyperliquid": "hyperliquid",
    "hyperfoundation": "hyperliquid",
    "polymarket": "polymarket",
    "phantom": "phantom",
    "solflare": "solflare",
    "pumpfun": "pumpfun",
    "raydium": "raydium",
    "uniswap": "uniswap",
    "aave": "aave",
    "lido": "lido",
    "arbitrum": "arbitrum",
    "optimism": "optimism",
    "wormhole": "wormhole",
    "layerzero": "layerzero",
    "stargate": "layerzero",
    "solana": "solana",
    "ethereum": "ethereum",
    "metamask": "metamask",
    "ledger": "ledger",
    "opensea": "opensea",
    "magiceden": "magiceden",
    "tensor": "tensor",
    "costcocat": "costcocat",
    "ethena": "ethena",
    "eigenlayer": "eigenlayer",
    "starknet": "starknet",
    "zksync": "zksync",
    "berachain": "berachain",
    "monad": "monad",
}

BAIT_WORDS = (
    "claim", "airdrop", "eligibility", "eligible", "rewards", "reward",
    "season2", "season3", "s2", "allocation", "verify", "checker",
    "drop", "bonus", "refund", "migrate", "snapshot", "redeem", "mint",
    "bonusclaim", "freeclaim", "airdrops", "claims",
)

RISKY_TLDS = frozenset({
    "xyz", "top", "click", "site", "online", "live", "vip", "icu",
    "buzz", "win", "cfd", "sbs", "shop", "club", "info", "pro", "pw",
    "tk", "ml", "ga", "cf", "gq", "work", "support", "cc",
})

SHORTENERS = frozenset({
    "bit.ly", "tinyurl.com", "t.co", "rb.gy", "cutt.ly", "shorturl.at",
    "is.gd", "rebrand.ly", "ow.ly", "buff.ly", "tiny.cc", "soo.gd",
})

_URL_RE = re.compile(
    r"(?:https?://)?(?:[a-zA-Z0-9\u00a1-\uffff_-]+(?:\.[a-zA-Z0-9\u00a1-\uffff_-]+)+|\[[0-9a-fA-F:]+\])(?::\d{1,5})?(?:/[^\s<>\"'\)]*)?",
    re.IGNORECASE,
)

DRAIN_PRIMARY_TYPES: dict[str, str] = {
    "permit": "ERC-20 gasless Permit — lets a spender move your tokens WITHOUT an on-chain approval tx!",
    "permitsingle": "Permit2 PermitSingle — grants a spender gasless permission to transfer your tokens!",
    "permitbatch": "Permit2 PermitBatch — lets a spender sweep MULTIPLE tokens in one signature!",
    "permittransferfrom": "Permit2 PermitTransferFrom — immediately authorizes pulling tokens out of your wallet!",
    "permitwitnesstransferfrom": "Permit2 Witness Transfer — immediately authorizes pulling tokens out of your wallet!",
    "permitbatchtransferfrom": "Permit2 Batch Transfer — sweeps MULTIPLE tokens out of your wallet at once!",
    "ordercomponents": "Seaport NFT OrderComponents — commonly abused by drainers to steal NFTs for 0 ETH!",
    "bulkorder": "Seaport BulkOrder — can list ALL your NFTs for free in a single signature!",
    "order": "Marketplace Order signature — can sell your NFTs or tokens for almost nothing!",
    "listing": "NFT Listing signature — can list your NFTs for a drainer price!",
    "setapprovalforall": "SetApprovalForAll — gives an attacker full control over an entire NFT collection!",
    "delegation": "Wallet/Token Delegation — can hand control of voting or spending to another address!",
    "safetx": "Safe/Multisig Transaction — check carefully for delegatecall!",
    "metatransaction": "MetaTransaction — executes arbitrary actions on your behalf!",
    "forwardrequest": "ForwardRequest — executes arbitrary calls on your behalf!",
}

_UINT160_WARN = 1 << 140
_UINT256_WARN = 1 << 200

_CONFUSABLES = str.maketrans({
    "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "х": "x", "у": "y", "і": "i", "ј": "j", "ѕ": "s",
    "0": "o", "1": "l", "3": "e", "4": "a", "5": "s", "7": "t",
})

_CLAIM_TEXT_PATTERNS: list[tuple[re.Pattern[str], int, str]] = [
    (re.compile(r"\b(?:seed\s*phrase|recovery\s*phrase|private\s*key|12\s*words|24\s*words|mnemonic)\b", re.I), 90, "Asks for your seed phrase or private key — 100% scam!"),
    (re.compile(r"\b(?:send|pay|deposit|requires?|need)\s+(?:at\s+least\s+)?\d+(?:\.\d+)?\s*(?:sol|eth|bnb|usdc|usdt|btc)\b.{0,45}\b(?:gas|fee|unlock|verify|activate|claim)\b", re.I), 85, "Demands you send crypto/gas first to unlock an airdrop — classic advance-fee scam!"),
    (re.compile(r"\b(?:verify|validate|sync|synchronize|rectify|authenticate)\s+(?:your\s+)?(?:wallet|balance|node|dapp|account)\b", re.I), 70, "Uses fake verify/sync/validate wallet drainer lingo!"),
    (re.compile(r"\b(?:urgent|hurry|last\s+chance|expires?\s+in\s+\d+\s*(?:min|minute|hour|hr)|15\s*min|fcfs|first\s+come|limited\s+slots?)\b", re.I), 35, "Uses high-pressure urgency (expires in 15 mins / FCFS) to make you rush and sign blindly."),
    (re.compile(r"\b(?:dm|message)\s+(?:admin|support|mod|moderator|helpdesk)\s+(?:to\s+claim|for\s+airdrop|for\s+reward)\b", re.I), 65, "Tells you to DM an admin/support to claim — real protocols NEVER require DMs to claim."),
    (re.compile(r"\b(?:minimum\s+balance|must\s+hold\s+at\s+least|active\s+wallet\s+with\s+funds|empty\s+wallets?\s+(?:not\s+eligible|ineligible))\b", re.I), 60, "Says empty wallets are ineligible / demands a funded wallet — classic drainer bait!"),
]

def _levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        curr = [i]
        for j, cb in enumerate(b, 1):
            cost = 0 if ca == cb else 1
            curr.append(min(curr[j - 1] + 1, prev[j] + 1, prev[j - 1] + cost))
        prev = curr
    return prev[-1]

def _registrable_domain(host: str) -> str:
    parts = [p for p in host.lower().strip(".").split(".") if p]
    if len(parts) <= 2:
        return ".".join(parts)
    if parts[-1] in ("uk", "au", "jp", "nz", "br", "in") and parts[-2] in ("co", "com", "org", "net", "gov"):
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])

def _is_official_host(host: str) -> tuple[bool, str | None]:
    h = host.lower().strip(".")
    for proto, domains in OFFICIAL_PROTOCOLS.items():
        for d in domains:
            if h == d or h.endswith("." + d):
                return True, proto
    return False, None

def _extract_hosts(text: str) -> list[str]:
    hosts: list[str] = []
    seen: set[str] = set()
    raw_url_re = re.compile(r"https?://([^/\s<>\"'\)?#]+)", re.I)  # Phase 15.1 [L-2]: stop at ? and #
    for m in raw_url_re.finditer(text):
        netloc = m.group(1)
        if "@" in netloc:
            netloc = netloc.rsplit("@", 1)[-1]
        if netloc.startswith("["):
            host = netloc.split("]", 1)[0] + "]"
        else:
            host = netloc.split(":", 1)[0]
        h = host.strip().lower().rstrip(".")
        if h and h not in seen:
            seen.add(h)
            hosts.append(h)
    for m in _URL_RE.finditer(text):
        cand = m.group(0).strip(".,;:!?()[]<>\"'")
        if not cand or "@" in cand.split("/")[0]:
            continue
        if re.match(r"^\d+\.\d+$", cand):
            continue
        parsed = urllib.parse.urlparse(cand if "://" in cand else "https://" + cand)
        host = (parsed.hostname or "").strip().lower().rstrip(".")
        if not host or "." not in host:
            continue
        tld = host.rsplit(".", 1)[-1]
        if tld in ("json", "txt", "png", "jpg", "jpeg", "gif", "pdf", "py", "js", "sol", "eth"):
            continue
        if host not in seen:
            seen.add(host)
            hosts.append(host)
    return hosts[:5]

# Phase 15.1 [M-1]: rdap.org answers 302 to the registry RDAP server. Redirect hops are allowed ONLY to
# RDAP servers published in the IANA bootstrap file (https://data.iana.org/rdap/dns.json), fetched over
# HTTPS from data.iana.org and cached. If the bootstrap cannot be loaded, a small built-in list of
# well-known registry RDAP hosts/suffixes is used. Every hop still goes through validate_url:
# HTTPS only, no credentials, no private / loopback / link-local / CGNAT / non-canonical IPs, DNS re-checked.
IANA_RDAP_BOOTSTRAP_URL = "https://data.iana.org/rdap/dns.json"
RDAP_BOOTSTRAP_TTL_SEC = 24 * 3600
RDAP_BOOTSTRAP_RETRY_SEC = 600
_FALLBACK_RDAP_HOSTS = frozenset({
    "rdap.org", "rdap.verisign.com", "tld-rdap.verisign.com", "rdap.publicinterestregistry.org",
    "rdap.centralnic.com", "rdap.identitydigital.services", "pubapi.registry.google", "rdap.radix.host",
    "rdap.nominet.uk", "rdap.nic.fr", "rdap.eu", "rdap.dns.pl", "rdap.sidn.nl",
})
_FALLBACK_RDAP_SUFFIXES = (".verisign.com", ".centralnic.com", ".identitydigital.services", ".registry.google")
_RDAP_BOOTSTRAP_CACHE: dict[str, Any] = {"tld_base": None, "hosts": None, "loaded_at": 0.0, "failed_at": 0.0}


def _load_rdap_bootstrap() -> tuple[dict[str, str] | None, frozenset[str] | None]:
    import time
    c = _RDAP_BOOTSTRAP_CACHE
    now = time.time()
    if c["hosts"] is not None and now - c["loaded_at"] < RDAP_BOOTSTRAP_TTL_SEC:
        return c["tld_base"], c["hosts"]
    if c["failed_at"] and now - c["failed_at"] < RDAP_BOOTSTRAP_RETRY_SEC:
        return c["tld_base"], c["hosts"]
    try:
        data = fetch_json(IANA_RDAP_BOOTSTRAP_URL, timeout=5, allowed_hosts={"data.iana.org"})
    except Exception:
        data = None
    tld_base: dict[str, str] = {}
    hosts: set[str] = {"rdap.org"}
    if isinstance(data, dict) and isinstance(data.get("services"), list):
        for svc in data["services"]:
            if not (isinstance(svc, list) and len(svc) == 2 and isinstance(svc[0], list) and isinstance(svc[1], list)):
                continue
            https_bases = [u for u in svc[1] if isinstance(u, str) and u.lower().startswith("https://")]
            for u in https_bases:
                h = (urllib.parse.urlparse(u).hostname or "").lower().rstrip(".")
                if h and _ip_literal_kind(h) == "hostname":
                    hosts.add(h)
            for tld in svc[0]:
                if isinstance(tld, str) and https_bases:
                    tld_base[tld.lower().rstrip(".")] = https_bases[0]
    if len(hosts) > 1:
        c.update(tld_base=tld_base, hosts=frozenset(hosts), loaded_at=now, failed_at=0.0)
        return c["tld_base"], c["hosts"]
    c["failed_at"] = now
    return c["tld_base"], c["hosts"]


def _rdap_domain_age_days(reg_domain: str, *, fetcher: Callable[..., Any] | None = None, now_dt: datetime | None = None) -> tuple[int | None, str | None]:
    if not reg_domain or not re.match(r"^[a-z0-9.-]+\.[a-z]{2,}$", reg_domain):
        return None, None
    fn = fetcher or fetch_json
    data = None
    tld = reg_domain.rsplit(".", 1)[-1].lower()
    tld_base, boot_hosts = (None, None)
    if fetcher is None:
        tld_base, boot_hosts = _load_rdap_bootstrap()
    # 1) Preferred: query the authoritative registry RDAP server from the IANA bootstrap directly (no redirect).
    base = (tld_base or {}).get(tld)
    if base:
        bhost = (urllib.parse.urlparse(base).hostname or "").lower()
        url = base.rstrip("/") + "/domain/" + urllib.parse.quote(reg_domain, safe="")
        try:
            data = fn(url, timeout=5, allowed_hosts={bhost},
                      redirect_allowed_hosts=set(boot_hosts or ()) | {bhost, "rdap.org"})
        except Exception:
            data = None
    # 2) Fallback: rdap.org redirector; its 302 may only land on verified IANA registry RDAP hosts.
    if not isinstance(data, dict):
        url = f"https://rdap.org/domain/{urllib.parse.quote(reg_domain, safe='')}"
        kwargs: dict[str, Any] = {"timeout": 5, "allowed_hosts": {"rdap.org"}}
        if fetcher is None:
            if boot_hosts:
                kwargs["redirect_allowed_hosts"] = set(boot_hosts)
            else:
                kwargs["redirect_allowed_hosts"] = set(_FALLBACK_RDAP_HOSTS)
                kwargs["redirect_host_suffixes"] = _FALLBACK_RDAP_SUFFIXES
        try:
            data = fn(url, **kwargs)
        except Exception:
            return None, None
    events = data.get("events") or []
    reg_iso = None
    for ev in events:
        if isinstance(ev, dict) and str(ev.get("eventAction", "")).lower() in ("registration", "registered"):
            reg_iso = ev.get("eventDate")
            break
    if not reg_iso or not isinstance(reg_iso, str):
        return None, None
    try:
        dt = datetime.fromisoformat(reg_iso.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        now = now_dt or datetime.now(timezone.utc)
        age_days = max(0, int((now - dt).total_seconds() // 86400))
        return age_days, reg_iso[:10]
    except Exception:
        return None, None

def _analyze_host(host: str, *, offline: bool = False, fetcher: Callable[..., Any] | None = None, now_dt: datetime | None = None) -> dict[str, Any]:
    flags: list[str] = []
    score = 0
    h = host.lower().strip(".")
    reg = _registrable_domain(h)
    official, proto = _is_official_host(h)
    ip_kind = _ip_literal_kind(h)
    if ip_kind in ("noncanonical_ipv4", "ipv4", "ipv6"):
        score = max(score, 95)
        flags.append(f"Disguised or raw IP address host ({sanitize_display_text(h, 40)}) — legitimate airdrops NEVER use raw or obfuscated IPs!")
        return {"host": h, "official": False, "protocol": None, "score": score, "flags": flags, "age_days": None, "created": None}
    if h in SHORTENERS or reg in SHORTENERS:
        score = max(score, 65)
        flags.append(f"Shortened link ({reg}) hides the real destination — never connect a wallet through a URL shortener!")
    if "xn--" in h or any(ord(c) > 127 for c in h):
        score = max(score, 85)
        flags.append("Punycode / non-ASCII lookalike characters detected — classic homoglyph phishing trick!")
    if official:
        return {"host": h, "official": True, "protocol": proto, "score": 0, "flags": [], "age_days": None, "created": None}
    norm = re.sub(r"[^a-z0-9]", "", h.translate(_CONFUSABLES))
    tokens = [t for t in re.split(r"[.-]+", h) if t]
    bait_hits = [b for b in BAIT_WORDS if b in tokens or any(t.startswith(b + "-") or t.endswith("-" + b) or b in t for t in tokens if len(b) >= 4)]
    matched_brand = None
    for kw, bproto in BRAND_KEYWORDS.items():
        if len(kw) >= 4 and kw in norm:
            matched_brand = bproto
            break
    if not matched_brand:
        sld = reg.split(".")[0]
        if len(sld) >= 4:
            for bproto, doms in OFFICIAL_PROTOCOLS.items():
                for d in doms:
                    stem = d.split(".")[0]
                    if len(stem) >= 4 and stem != sld:
                        dist = _levenshtein(sld, stem)
                        if dist == 1 or (len(stem) >= 7 and dist <= 2):
                            matched_brand = bproto
                            flags.append(f"Typosquat lookalike of official {bproto.title()} domain ({d})!")
                            score = max(score, 85)
                            break
                if matched_brand:
                    break
    if matched_brand and score < 85:
        official_str = ", ".join(OFFICIAL_PROTOCOLS[matched_brand][:2])
        if bait_hits:
            score = max(score, 95)
            flags.append(f"Fake {matched_brand.title()} airdrop/claim lookalike! Uses bait word(s) ({", ".join(bait_hits[:3])}) on unofficial domain {reg} (real: {official_str}).")
        else:
            score = max(score, 80)
            flags.append(f"Impersonates {matched_brand.title()} on unofficial domain {reg} (real: {official_str}).")
    elif bait_hits:
        score = max(score, 55)
        flags.append(f"Contains airdrop/claim bait wording ({", ".join(bait_hits[:3])}) on an unverified domain ({reg}).")
    tld = reg.rsplit(".", 1)[-1] if "." in reg else ""
    if tld in RISKY_TLDS and (bait_hits or matched_brand):
        score = min(100, score + 10)
        flags.append(f"Uses a cheap/high-abuse TLD (.{tld}) frequently used by drainer sites.")
    age_days, created = (None, None)
    if not offline:
        age_days, created = _rdap_domain_age_days(reg, fetcher=fetcher, now_dt=now_dt)
        if age_days is not None:
            if age_days < 30:
                score = max(score, 85)
                flags.append(f"Brand-new domain! Registered only {age_days} day(s) ago ({created}) — huge red flag for a fake claim site.")
            elif age_days < 90:
                score = max(score, 55)
                flags.append(f"Young domain ({age_days} days old, registered {created}) — treat with extra caution.")
    return {"host": h, "official": False, "protocol": matched_brand, "score": min(100, score), "flags": flags, "age_days": age_days, "created": created}

def _extract_eip712_json(text: str) -> dict[str, Any] | None:
    s = text.strip()
    start = s.find("{")
    end = s.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return None
    try:
        obj = json.loads(s[start : end + 1])
    except Exception:
        return None
    if not isinstance(obj, dict):
        return None
    keys = {k.lower() for k in obj.keys()}
    if "primarytype" in keys or ("domain" in keys and "message" in keys) or ("types" in keys and "message" in keys):
        return obj
    return None

def _parse_big_int(val: Any) -> int | None:
    if isinstance(val, int) and not isinstance(val, bool):
        return val
    if isinstance(val, str):
        v = val.strip().lower()
        try:
            if v.startswith("0x"):
                return int(v, 16)
            if v.isdigit():
                return int(v, 10)
        except ValueError:
            return None
    return None

def _analyze_eip712(obj: dict[str, Any], *, now_dt: datetime | None = None) -> dict[str, Any]:
    flags: list[str] = []
    score = 0
    primary_type = str(obj.get("primaryType") or obj.get("primary_type") or "").strip()
    domain = obj.get("domain") if isinstance(obj.get("domain"), dict) else {}
    message = obj.get("message") if isinstance(obj.get("message"), dict) else {}
    types = obj.get("types") if isinstance(obj.get("types"), dict) else {}
    pt_low = primary_type.lower()
    if pt_low in DRAIN_PRIMARY_TYPES:
        score = max(score, 85)
        flags.append(f"High-risk signature type {primary_type}: {DRAIN_PRIMARY_TYPES[pt_low]}")
    elif any(k in pt_low for k in ("permit", "order", "approval", "delegate", "transfer")):
        score = max(score, 70)
        flags.append(f"Risky signature type {primary_type} — this is NOT a simple login message; it can authorize moving assets!")
    op = _parse_big_int(message.get("operation"))
    if op == 1 or "delegatecall" in json.dumps(obj).lower():
        score = max(score, 95)
        flags.append("DELEGATECALL detected (operation: 1) — lets external code run with FULL control of your wallet!")
    inspect_dicts = [message]
    if isinstance(message.get("details"), dict):
        inspect_dicts.append(message["details"])
    if isinstance(message.get("details"), list):
        for item in message["details"][:5]:
            if isinstance(item, dict):
                inspect_dicts.append(item)
    now_ts = int((now_dt or datetime.now(timezone.utc)).timestamp())
    spender = None
    for d in inspect_dicts:
        for k in ("spender", "operator", "recipient", "to"):
            if isinstance(d.get(k), str) and d[k].startswith("0x") and not spender:
                spender = d[k]
        for k in ("value", "amount", "maxAmount", "wad"):
            num = _parse_big_int(d.get(k))
            if num is not None:
                if num >= _UINT256_WARN:
                    score = max(score, 95)
                    flags.append(f"UNLIMITED spending allowance ({k} ~= max uint256) — gives the spender permission to drain 100% of that token!")
                elif num >= _UINT160_WARN:
                    score = max(score, 90)
                    flags.append(f"UNLIMITED Permit2 allowance ({k} ~= max uint160) — lets the spender sweep your entire balance!")
        for k in ("deadline", "expiration", "sigDeadline", "endTime"):
            ts = _parse_big_int(d.get(k))
            if ts is not None:
                if ts >= _UINT160_WARN or ts > now_ts + 365 * 86400:
                    score = max(score, 80)
                    flags.append(f"Far-future or never-expiring {k} — attacker can drain your wallet months or years later!")
                elif ts > now_ts + 30 * 86400:
                    score = max(score, 55)
                    flags.append(f"Long {k} (> 30 days) — stays valid long after you leave the site.")
    if pt_low in ("ordercomponents", "bulkorder", "order"):
        cons = message.get("consideration")
        if isinstance(cons, list) and len(cons) == 0:
            score = max(score, 95)
            flags.append("Seaport order with ZERO consideration — you would be giving away your NFTs for FREE!")
    verifying_contract = domain.get("verifyingContract")
    domain_name = domain.get("name")
    chain_id = domain.get("chainId")
    if not verifying_contract:
        score = max(score, 60)
        flags.append("Missing verifyingContract in EIP-712 domain — unusual and harder to verify.")
    return {
        "primaryType": primary_type or "(unknown)",
        "domainName": sanitize_display_text(domain_name or "(none)", 60),
        "chainId": str(chain_id) if chain_id is not None else "(none)",
        "verifyingContract": sanitize_display_text(str(verifying_contract or "(none)"), 50),
        "spender": sanitize_display_text(spender or "(none)", 50),
        "typeCount": len(types),
        "score": min(100, score),
        "flags": flags,
    }

def check_airdrop(raw_input: str, *, offline: bool = False, fetcher: Callable[..., Any] | None = None, now_dt: datetime | None = None) -> dict[str, Any]:
    text = (raw_input or "").strip()
    if not text:
        return {"mode": "help", "verdict": "HELP", "score": 0, "flags": []}
    if detect_secret_paste(text, allow_eip712_hashes=True):
        return {"mode": "secret", "verdict": "SECRET_STOP", "score": 100, "flags": []}
    truncated = False
    work_text = text
    if len(text) > MAX_AIRDROP_INPUT_CHARS:
        truncated = True
        half = MAX_AIRDROP_INPUT_CHARS // 2
        work_text = text[:half] + "\n...\n" + text[-half:]
    score = 0
    flags: list[str] = []
    if truncated:
        score = max(score, 35)
        flags.append(f"Input was very long ({len(text):,} chars > {MAX_AIRDROP_INPUT_CHARS:,} limit) — checked head + tail only; cannot mark clean because hidden traps could sit in the middle!")
    eip712_obj = _extract_eip712_json(text if not truncated else work_text)
    eip712_info = None
    if eip712_obj is not None:
        eip712_info = _analyze_eip712(eip712_obj, now_dt=now_dt)
        score = max(score, eip712_info["score"])
        flags.extend(eip712_info["flags"])
    hosts = _extract_hosts(work_text)
    host_results = [_analyze_host(h, offline=offline, fetcher=fetcher, now_dt=now_dt) for h in hosts]
    for hr in host_results:
        score = max(score, hr["score"])
        flags.extend(hr["flags"])
    text_flags: list[str] = []
    for pat, pts, msg in _CLAIM_TEXT_PATTERNS:
        if pat.search(work_text):
            score = max(score, pts)
            text_flags.append(msg)
    flags.extend(text_flags)
    if score >= 80:
        verdict = "STOP"
    elif score >= 55:
        verdict = "DANGER"
    elif score >= 25 or truncated:
        verdict = "CAUTION"
    elif host_results and all(hr["official"] for hr in host_results) and not eip712_info and not text_flags:
        verdict = "LOOKS OFFICIAL"
    else:
        verdict = "CAUTION"
        if not flags:
            flags.append("No known official protocol domain matched — always double-check the link from the project verified X/Discord/website before connecting your wallet.")
    return {"mode": "analysis", "verdict": verdict, "score": min(100, score), "truncated": truncated, "flags": flags, "hosts": host_results, "eip712": eip712_info}

def format_airdrop_reply(res: dict[str, Any]) -> str:
    mode = res.get("mode")
    if mode == "secret":
        return SECRET_WARNING
    if mode == "help":
        return enforce_telegram_cap(
            "🪂 /airdrop — Airdrop, Claim-Site & EIP-712 Drain Checker 🛡️\n\n"
            "Paste any airdrop link, claim message, or wallet signature JSON and I will check if it is a trap before you click or sign!\n\n"
            "Examples:\n"
            "• /airdrop https://claim-jupiter-s2.xyz\n"
            "• /airdrop Send 0.1 SOL gas fee to unlock your allocation\n"
            "• /airdrop {\"primaryType\":\"Permit\",\"domain\":{...},\"message\":{...}}\n\n"
            "🔒 Never paste a seed phrase or private key.\n"
            + NFA_LINE
        )
    verdict = res.get("verdict", "CAUTION")
    score = int(res.get("score", 0))
    flags = res.get("flags") or []
    hosts = res.get("hosts") or []
    eip = res.get("eip712")
    if verdict == "STOP":
        header = f"🛑 STOP — HIGH-RISK AIRDROP / DRAINER TRAP ({score}/100) 🚨"
        simple = "Do NOT connect your wallet, do NOT sign this, and do NOT send any gas fee. This has strong signs of a wallet drainer or fake airdrop scam."
    elif verdict == "DANGER":
        header = f"🔴 DANGER — SUSPICIOUS AIRDROP / CLAIM ({score}/100) ⚠️"
        simple = "Multiple red flags popped up. Treat this as unsafe unless you independently verify it on the project official site."
    elif verdict == "LOOKS OFFICIAL":
        header = f"🟢 LOOKS OFFICIAL — NOT GUARANTEED ({score}/100) 🛡️"
        simple = "This domain matches an official protocol domain in our registry. Still double-check the exact URL bar and never sign blind Permit/Seaport approvals."
    else:
        header = f"🟡 CAUTION — UNVERIFIED AIRDROP / CLAIM ({score}/100) 🔎"
        simple = "We could not confirm this as an official claim site. Never rush into connecting your main wallet — verify from the project official channels first."
    lines = [header, "", f"🧒 Plain English: {simple}"]
    if flags:
        lines.append("")
        lines.append("🚩 Red Flags Found:")
        for fl in flags[:8]:
            lines.append(f"• {fl}")
    lines.append("")
    # Phase 15.1 [L-1]: defang unofficial hosts wherever they are echoed (flags included).
    for hr in hosts:
        if not hr.get("official") and hr.get("host") and "." in hr["host"]:
            dh = defang_host(hr["host"])
            flags = [f.replace(hr["host"], dh) if hr["host"] in f else f for f in flags]
            lines = [ln.replace(hr["host"], dh) if hr["host"] in ln else ln for ln in lines]
    lines.append("🔧 Technical Breakdown:")
    if hosts:
        for hr in hosts[:4]:
            tag = f"OFFICIAL ({hr['protocol']})" if hr["official"] else "UNOFFICIAL"
            age_str = f" | RDAP age: {hr['age_days']}d ({hr['created']})" if hr.get("age_days") is not None else ""
            # Phase 15.1 [L-1]: unofficial hosts are defanged so Telegram does not make them clickable.
            shown = sanitize_display_text(hr["host"], 60) if hr["official"] else defang_host(hr["host"])
            lines.append(f"• Host: {shown} — {tag}{age_str}")
    else:
        lines.append("• Host: No URL detected in input")
    if eip:
        lines.append(f"• EIP-712: primaryType={eip['primaryType']} | domain={eip['domainName']} | chainId={eip['chainId']}")
        lines.append(f"• VerifyingContract: {short_addr(eip['verifyingContract'])} | Spender: {short_addr(eip['spender'])}")
    if res.get("truncated"):
        lines.append("• Note: Oversized input was head+tail scanned; never treated as clean.")
    lines.append("")
    lines.append(NFA_LINE)
    return enforce_telegram_cap("\n".join(lines), MAX_TELEGRAM_CHARS)
