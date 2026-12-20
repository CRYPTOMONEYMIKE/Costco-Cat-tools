"""Phase 12A #9 - Message / DM / Email / Post Checker (/scamcheck).

Local rule engine, 0-100 score, plain-English verdict first and technical breakdown below.
Includes the Secret-Paste Stop! guard: if the pasted text contains what looks like the user's
OWN seed phrase or private key, it warns and NEVER echoes any part of the input.
"""

import importlib
import os
import re
import sys
import unicodedata

from .safety import SECRET_WARNING, find_bip39_run, looks_like_secret, mask_banned_words

MAX_INPUT_CHARS = 4000
NFA = "Read-only message check. Not financial advice (NFA). Not affiliated with Costco Wholesale. 🛡️🐈"

# Words people use for tricks. Member-facing text says "trick" / "fake"; the command name itself
# is typed by the member, but replies avoid the standing banned words.
_RULES = [
    # (id, title, weight, [regexes])
    ("seed_request", "Asks for your seed phrase, recovery phrase or private key", 85, [
        r"\b(seed|recovery|secret|backup|mnemonic)\s*(phrase|words?|key)\b",
        r"\bprivate\s*key",
        r"\b12\s*(or|\/)\s*24\s*words?\b",
        r"\b(enter|type|paste|send|share|provide|input|confirm|verify|validate)\b[^.\n]{0,40}\b(seed|phrase|mnemonic|private key|secret key|recovery words)\b",
        r"\b(seed|phrase)\b[^.\n]{0,30}\b(to|for)\b[^.\n]{0,20}\b(verify|validate|restore|recover|sync|unlock|claim)\b",
    ]),
    ("wallet_verify", "Wants you to 'validate / verify / sync / rectify' your wallet or connect it to claim", 45, [
        r"\b(validate|verify|verification|sync|synchroni[sz]e|rectify|restore|reconnect|re-?activate|unlock|update)\b[^.\n]{0,25}\bwallet\b",
        r"\bwallet\b[^.\n]{0,25}\b(validate|verify|verification|sync|synchroni[sz]e|rectify|restore|reconnect)\b",
        r"\bconnect\b[^.\n]{0,20}\bwallet\b[^.\n]{0,40}\b(claim|receive|verify|eligible|reward|airdrop|mint)\b",
        r"\b(claim|receive)\b[^.\n]{0,40}\bconnect\b[^.\n]{0,15}\bwallet\b",
        r"\b(dapp|support)\s*portal\b",
        r"\bwallet\b[^.\n]{0,20}\b(suspended|locked|restricted|compromised|unusual activity)\b",
    ]),
    ("recovery_offer", "Offers paid 'recovery' of lost or drained funds (a common second trick)", 50, [
        r"\brecover(y|ing)?\b[^.\n]{0,40}\b(funds?|crypto|assets?|wallet|tokens?|lost|stolen|drained|hacked)\b",
        r"\b(lost|stolen|drained|hacked)\b[^.\n]{0,40}\brecover",
        r"\b(asset|fund|crypto)\s*recovery\s*(specialist|expert|service|team|agent)",
        r"\b(ethical\s*)?hacker\b[^.\n]{0,40}\b(recover|retrieve|dm|help)\b",
        r"\bdm\s*@?\w+[^.\n]{0,40}\brecover",
        r"\brecovery\s*fee\b",
        r"\b(trace|tracing)\b[^.\n]{0,30}\b(funds|blockchain)\b[^.\n]{0,40}\b(dm|contact|telegram|whatsapp)\b",
    ]),
    ("guaranteed_returns", "Promises guaranteed returns, doubling, or 'send 1 SOL get 2 SOL'", 50, [
        r"\bguarantee[sd]?\b[^.\n]{0,30}\b(profit|returns?|roi|income|gains?)\b",
        r"\b(double|triple|2x|3x|10x)\b[^.\n]{0,20}\b(your|the)?\s*(sol|eth|btc|crypto|money|coins?|investment|tokens?)\b",
        r"\bsend\b[^.\n]{0,20}\b\d+(\.\d+)?\s*(sol|eth|btc|usdt|usdc)\b[^.\n]{0,30}\b(get|receive|back)\b[^.\n]{0,15}\b\d+",
        r"\b(giveaway|airdrop)\b[^.\n]{0,50}\bsend\b",
        r"\brisk[- ]free\b",
        r"\b\d{2,4}\s*%\s*(daily|weekly|monthly|profit|returns?|roi)\b",
        r"\bflip\b[^.\n]{0,20}\b(sol|eth|btc)\b",
    ]),
    ("recruiter_malware", "Fake recruiter / 'take-home assignment' asking you to run code, install software, or paste a terminal command", 55, [
        r"\b(npm|yarn|pnpm)\s+(install|i|run|start)\b",
        r"\b(pip3?|python3?)\s+(-m\s+)?\S+",
        r"\bgit\s+clone\b",
        r"\b(curl|wget)\b[^\n]{0,80}\|\s*(ba)?sh\b",
        r"\bpowershell\b|\biex\s*\(|invoke-expression",
        r"\b(take[- ]home|coding|technical)\s*(assignment|task|test|assessment|challenge)\b",
        r"\b(clone|download|run)\b[^.\n]{0,30}\b(repo|repository|project)\b",
        r"\b(install|download)\b[^.\n]{0,30}\b(app|software|extension|plugin|client|tool|update|wallet)\b",
        r"\b(paste|run|type|execute)\b[^.\n]{0,30}\b(command|terminal|cmd|powershell|script)\b",
        r"\b(we are|we're)\s*(hiring|recruiting)\b|\bjob\s*offer\b|\brecruiter\b",
        r"\b(anydesk|teamviewer|remote\s*desktop|screen\s*shar)",
    ]),
    ("urgency", "Pushes you to hurry or threatens that your account will be suspended", 20, [
        r"\b(within|in)\s*\d+\s*(minutes?|mins?|hours?|hrs?)\b",
        r"\b(urgent|urgently|immediately|right away|asap|last chance|final notice|act now|limited time|expires? (today|soon))\b",
        r"\b(account|wallet)\b[^.\n]{0,25}\b(suspend|suspended|closed|terminated|deactivat|locked|frozen)",
        r"\b(suspend|suspended|termination|deactivat)\w*\b",
        r"\b24\s*hours?\b",
    ]),
    ("dm_first", "A stranger or 'support' reaching out first and asking you to DM / contact them", 15, [
        r"\b(dm|message|contact|reach out to|text)\s*(me|us|our)?\s*(support|admin|team|agent|helpdesk)?\b[^.\n]{0,10}(@\w+)?",
        r"\b(support|admin|help\s*desk|customer\s*(care|service))\b[^.\n]{0,30}\b(here|team|agent)\b",
        r"\bcongratulations\b|\byou('ve| have) been (selected|chosen)\b|\byou (are|'re) eligible\b",
    ]),
    ("remote_access", "Asks for remote access, codes, or 2FA / login codes", 40, [
        r"\b(2fa|two[- ]factor|verification|one[- ]time|otp|login)\s*code\b",
        r"\b(send|share|tell)\b[^.\n]{0,20}\bcode\b",
    ]),
    ("payment_request", "Asks you to pay a fee, gas, or tax up front to receive something", 30, [
        r"\b(pay|send)\b[^.\n]{0,25}\b(fee|gas|tax|deposit|activation|unlock)\b",
        r"\b(processing|withdrawal|release|unlock)\s*fee\b",
    ]),
]
_COMPILED = [(rid, title, w, [re.compile(p, re.I) for p in pats]) for rid, title, w, pats in _RULES]

_URL_RE = re.compile(
    r"(?i)\b(?:(?:h(?:tt|xx)ps?|hxxp)://|www\.)[^\s<>\"'\)\]]+"
    r"|\b(?:[a-z0-9\u0080-\uffff](?:[a-z0-9\u0080-\uffff-]{0,61}[a-z0-9\u0080-\uffff])?\.)+(?:com|net|org|io|xyz|app|fun|so|ag|finance|trade|live|site|online|top|click|link|co|me|ly|gg|to|info|dev|pro|cc|vip|club|shop|store|icu|cfd|sbs|bond|rest|quest|lol|cam|work|zip|mov|ai|one|world|space|website|support|help|claims?)\b(?:/[^\s<>\"'\)\]]*)?"
    r"|\bt\.me/[^\s<>\"'\)\]]+"
)
_ADDR_RE = re.compile(r"(?<![1-9A-HJ-NP-Za-km-z])[1-9A-HJ-NP-Za-km-z]{32,44}(?![1-9A-HJ-NP-Za-km-z])")

_LOCAL_BRANDS = ["phantom", "solflare", "backpack", "metamask", "ledger", "trezor", "coinbase", "jupiter",
                 "raydium", "pumpfun", "pump", "magiceden", "tensor", "costcocat", "costcopussycat", "binance"]
_LOCAL_BAIT = ["claim", "airdrop", "verify", "validate", "support", "wallet", "connect", "recover", "reward",
               "gift", "giveaway", "sync", "unlock", "secure", "login", "portal", "mint"]
_RISKY_TLDS = {"zip", "mov", "xyz", "top", "click", "bond", "rest", "quest", "cfd", "sbs", "icu", "cyou",
              "lol", "site", "online", "live", "buzz", "monster", "fit", "cam", "work", "support", "help"}


def _normalize_text(text):
    s = str(text or "")
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Cf")
    return unicodedata.normalize("NFKC", s)


def defang_url(url):
    s = str(url or "")
    s = re.sub(r"(?i)^http", "hxxp", s)
    s = s.replace(".", "[.]")
    return s


def extract_urls(text):
    out = []
    for m in _URL_RE.finditer(text or ""):
        u = m.group(0).rstrip(".,;:!?")
        if u and u not in out:
            out.append(u)
    return out[:25]


def _host_of(url):
    u = url
    u = re.sub(r"(?i)^h(?:tt|xx)ps?://", "", u)
    u = u.split("/", 1)[0].split("?", 1)[0]
    if "@" in u:
        u = u.rsplit("@", 1)[1]
    return u.split(":")[0].lower().strip(".")


def local_url_check(url):
    """Fallback local lookalike / phishing heuristics (no network)."""
    host = _host_of(url)
    flat = host.replace("-", "").replace(".", "")
    notes = []
    level = "none"
    if "xn--" in host:
        notes.append("punycode (encoded look-alike letters)")
        level = "caution"
    if "@" in re.sub(r"(?i)^h(?:tt|xx)ps?://", "", url).split("/", 1)[0]:
        notes.append("'@' in the address can hide the real site")
        level = "caution"
    tld = host.rsplit(".", 1)[-1] if "." in host else ""
    for b in _LOCAL_BRANDS:
        if b in flat:
            official = any(host == d or host.endswith("." + d) for d in
                           (b + ".com", b + ".app", b + ".io", b + ".so", "pump.fun", "jup.ag", "magiceden.io",
                            "costcocat.com", "costcopussycat.com"))
            if not official:
                bait = [w for w in _LOCAL_BAIT if w in flat.replace(b, "", 1)]
                if bait or tld in _RISKY_TLDS or "-" in host:
                    notes.append(f"looks like a copy of {b}")
                    level = "high"
    if tld in _RISKY_TLDS and level == "none":
        notes.append(f".{tld} endings are often used for throwaway sites")
        level = "caution"
    return {"level": level, "note": "; ".join(notes), "source": "local"}


_LOOKALIKE = {"tried": False, "mod": None}


def _load_lookalike():
    if _LOOKALIKE["tried"]:
        return _LOOKALIKE["mod"]
    _LOOKALIKE["tried"] = True
    sys.dont_write_bytecode = True
    here = os.path.dirname(os.path.abspath(__file__))
    cands = [os.environ.get("CCAT_LOOKALIKE_DIR"), os.path.dirname(here),
             os.path.join(os.path.dirname(os.path.dirname(here)), "phase11a_lookalike"),
             "/workspace/telegram"]
    for d in cands:
        if d and os.path.isfile(os.path.join(d, "lookalike_v2.py")) and d not in sys.path:
            sys.path.append(d)
    try:
        _LOOKALIKE["mod"] = importlib.import_module("lookalike_v2")
    except Exception:
        _LOOKALIKE["mod"] = None
    return _LOOKALIKE["mod"]


def default_url_checker(url):
    """Use lookalike_v2 if importable, else local heuristics. Never raises, never opens the URL."""
    mod = _load_lookalike()
    clean = re.sub(r"(?i)^hxxp", "http", url)
    if mod is not None and hasattr(mod, "lookalike_v2"):
        try:
            r = mod.lookalike_v2(clean)
            if isinstance(r, dict) and not r.get("bad"):
                if r.get("official"):
                    return {"level": "official", "note": f"official {r.get('official')} site", "source": "lookalike_v2"}
                if r.get("lookalike") or r.get("level") == "high":
                    flags = r.get("flags") or []
                    note = "; ".join(str(x) for x in flags[:2]) or f"look-alike of {r.get('brand') or 'a known brand'}"
                    return {"level": "high", "note": mask_banned_words(note), "source": "lookalike_v2"}
                loc = local_url_check(url)
                loc["source"] = "lookalike_v2+local"
                return loc
        except Exception:
            pass
    return local_url_check(url)


def _verdict(score):
    if score >= 80:
        return "critical", "🚨 VERY LIKELY A TRICK", "Stop right here. This message is trying to trick you. Don't click, don't reply, don't send anything, and NEVER type your seed phrase."
    if score >= 50:
        return "high", "🛑 HIGH RISK", "This message has big warning signs. Treat it as a trick: don't click links, don't connect your wallet, and don't reply."
    if score >= 25:
        return "caution", "⚠️ BE CAREFUL", "Some warning signs showed up. Slow down and check who sent it before you do anything."
    return "low", "✅ NO BIG WARNING SIGNS", "No big warning signs found, but a clean score is not a promise that it's safe. Real admins never DM first."


def analyze_scamcheck(text, url_checker=None):
    raw = "" if text is None else str(text)
    if looks_like_secret(raw, context="scamcheck") or find_bip39_run(raw, 12):
        return {"secret": True, "score": None, "flags": [], "urls": [], "reply": SECRET_WARNING}
    body = raw.strip()
    if body.lower().startswith("/scamcheck"):
        body = body[len("/scamcheck"):].strip()
        if looks_like_secret(body, context="scamcheck"):
            return {"secret": True, "score": None, "flags": [], "urls": [], "reply": SECRET_WARNING}
    if not body:
        return {"secret": False, "score": 0, "flags": [], "urls": [], "risk": "low",
                "reply": "📨 Message Check: paste the DM, email or post you want checked (up to 4,000 characters).\nExample: /scamcheck <paste the message here>\n🐱 Tip: never paste your seed phrase or private key anywhere."}
    orig_len = len(body)
    truncated = orig_len > MAX_INPUT_CHARS
    if truncated:
        half = MAX_INPUT_CHARS // 2
        body = body[:half - 1] + "\n" + body[-half:]
    norm = _normalize_text(body)
    checker = url_checker or default_url_checker

    flags = []
    score = 0
    for rid, title, weight, pats in _COMPILED:
        hits = []
        for p in pats:
            for m in p.finditer(norm):
                snippet = m.group(0).strip()
                if snippet and snippet.lower() not in [h.lower() for h in hits]:
                    hits.append(snippet[:60])
        if hits:
            flags.append({"id": rid, "title": title, "weight": weight, "matches": hits[:4]})
            score += weight

    urls = []
    for u in extract_urls(norm):
        try:
            info = checker(u) or {}
        except Exception:
            info = {"level": "unknown", "note": "link checker unavailable", "source": "error"}
        lvl = str(info.get("level", "none"))
        urls.append({"url": u, "defanged": defang_url(u), "level": lvl,
                     "note": mask_banned_words(str(info.get("note", "") or "")), "source": info.get("source", "callback")})
    if urls:
        bad = [u for u in urls if u["level"] in ("high", "danger")]
        caut = [u for u in urls if u["level"] in ("caution", "warn")]
        if bad:
            flags.append({"id": "bad_links", "title": "Contains link(s) that look like fake copies of real sites", "weight": 35,
                          "matches": [u["defanged"] for u in bad[:4]]})
            score += 35
        elif caut:
            flags.append({"id": "odd_links", "title": "Contains link(s) that need a closer look", "weight": 12,
                          "matches": [u["defanged"] for u in caut[:4]]})
            score += 12
        else:
            flags.append({"id": "has_links", "title": "Contains link(s) — check where they really go before tapping", "weight": 5,
                          "matches": [u["defanged"] for u in urls[:4]]})
            score += 5

    addrs = [a for a in _ADDR_RE.findall(norm) if not a.isalpha()]
    if addrs and any(f["id"] in ("guaranteed_returns", "recovery_offer", "payment_request") for f in flags):
        flags.append({"id": "wallet_address", "title": "Includes a wallet address to send funds to", "weight": 10,
                      "matches": [a[:4] + "…" + a[-4:] for a in addrs[:3]]})
        score += 10

    # combinations: urgency + anything else is worse
    ids = {f["id"] for f in flags}
    if "urgency" in ids and len(ids) >= 2:
        score += 5
    if "seed_request" in ids:
        score = max(score, 90)
    if truncated:
        flags.append({
            "id": "truncated_input",
            "title": "Message was too long to verify completely (middle section was skipped)",
            "weight": 25,
            "matches": [f"{orig_len} chars total"],
        })
        score = max(score, 25)
    score = max(0, min(100, score))
    risk, short, plain = _verdict(score)
    if truncated and score < 50:
        risk = "caution"
        short = "⚠️ TOO LONG TO VERIFY COMPLETELY"
        plain = ("This message was too long to check every word, so I cannot call it clean. "
                 "Paste just the suspicious part (under 4,000 characters) to get a complete check.")
    res = {"secret": False, "score": score, "risk": risk, "verdict_short": short, "plain": plain,
           "flags": flags, "urls": urls, "addresses": addrs[:5], "truncated": truncated,
           "chars_checked": len(body), "orig_len": orig_len}
    res["reply"] = format_scamcheck_report(res)
    return res


def format_scamcheck_report(res):
    lines = ["📨 Message Check", ""]
    lines.append(f"{res['verdict_short']} — score {res['score']}/100")
    lines.append(res["plain"])
    lines.append("")
    if res["flags"]:
        lines.append("🚩 Warning signs found:")
        for i, f in enumerate(res["flags"], 1):
            lines.append(f"{i}. {f['title']}")
    else:
        lines.append("No known warning patterns matched.")
    if res["urls"]:
        lines.append("")
        lines.append("🔗 Links found (shown safely, not clickable):")
        for u in res["urls"][:10]:
            tag = {"high": " ⛔ look-alike", "danger": " ⛔ look-alike", "caution": " ⚠️ needs a look",
                   "official": " ✅ official site"}.get(u["level"], "")
            lines.append(f"  • {u['defanged']}{tag}" + (f" — {u['note']}" if u["note"] else ""))
    lines.append("")
    lines.append("🐱 Remember: nobody real asks for your seed phrase, and real admins never DM you first. 🐾")
    if res.get("truncated"):
        lines.append("✂️ The message was longer than 4,000 characters, so only the first 2,000 and last 2,000 were checked — it cannot be marked clean.")
    lines.append("")
    lines.append("—— Technical details ——")
    lines.append(f"Characters checked: {res['chars_checked']} | Rules matched: {len(res['flags'])}")
    for f in res["flags"]:
        shown = ", ".join('"' + mask_banned_words(m) + '"' for m in f["matches"])
        lines.append(f"  [{f['id']}] +{f['weight']}: {shown}")
    for u in res["urls"][:10]:
        lines.append(f"  link {u['defanged']}: level={u['level']} via {u['source']}")
    lines.append("Score bands: 0–24 low · 25–49 caution · 50–79 high · 80–100 very likely a trick. Seed/private-key requests are floored at 90.")
    lines.append(NFA)
    out = "\n".join(lines)
    if len(out) > 3900:
        footer = "\n…(truncated)\n" + NFA
        out = out[:3900 - len(footer)] + footer
    return out


def scamcheck_reply(text, url_checker=None):
    return analyze_scamcheck(text, url_checker=url_checker)["reply"]
