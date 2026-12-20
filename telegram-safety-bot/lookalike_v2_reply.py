#!/usr/bin/env python3
"""Phase 11A drop-in /link reply using Lookalike Engine v2.

Wraps the CURRENT safety_tools.link_checks / link_reply (read-only import) and adds v2 results.
Same output layout and wording as safety_tools.link_reply, plus v2 lookalike lines and the
optional RDAP "newly registered" caution. Never posts. Nothing in /workspace/telegram is modified.

CLI (read-only):  PYTHONDONTWRITEBYTECODE=1 python3 lookalike_v2_reply.py <url> [--rdap]
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TELEGRAM_DIR = os.environ.get("CCAT_TELEGRAM_DIR", "/workspace/telegram")
sys.dont_write_bytecode = True  # never leave __pycache__ in /workspace/telegram
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import lookalike_v2 as L  # noqa: E402


def _st():
    if TELEGRAM_DIR not in sys.path:
        sys.path.append(TELEGRAM_DIR)
    import safety_tools
    return safety_tools


def link_checks_v2(raw, rdap=False, rdap_timeout=3.0, fetcher=None, now=None, st=None):
    """safety_tools.link_checks(raw) + v2 lookalike findings. Same dict shape."""
    st = st or _st()
    c = st.link_checks(raw)
    return L.augment_link_checks(c, rdap=rdap, rdap_timeout=rdap_timeout, fetcher=fetcher, now=now)


def link_reply_v2(raw, rdap=False, rdap_timeout=3.0, fetcher=None, now=None, st=None, gp_override="__call__"):
    """Drop-in replacement text for safety_tools.link_reply(raw).

    gp_override is for offline tests: pass a dict (GoPlus answer) or None (no answer) to skip the network.
    """
    st = st or _st()
    raw = (raw or "").strip()
    if not raw:
        return "🔗 Link Check: add the link.\nExample: /link costcocat.com\nWorks in any topic. We don't open the link; we only check its address and reputation."
    c = link_checks_v2(raw.split()[0], rdap=rdap, rdap_timeout=rdap_timeout, fetcher=fetcher, now=now, st=st)
    if not c or c.get("bad"):
        return "🔗 That doesn't look like a website link. Example: /link costcocat.com"
    target = c["input"] if "://" in c["input"] else "https://" + c["input"]
    local_hit = st.check_local_phish(c["host"], c["base"]) and not c["official"]
    gp = st.goplus_phishing(target) if gp_override == "__call__" else gp_override
    gp_hit = bool(gp) and str(gp.get("phishing_site", 0)) == "1"
    gp_bad = [x for x in ((gp or {}).get("website_contract_security") or []) if x]
    danger = local_hit or gp_hit or (bool(c["flags"]) and not c["official"]) or (c["official"] and c["userinfo"])
    show = st.defang if (danger or c["warn"] or gp_bad) else (lambda x: x)

    def _safe_url_label(s):
        s2 = show(s)
        return "(link hidden — flagged text)" if st.BANNED.search(s2) else s2

    lines = [f"🔗 Link Check: {_safe_url_label(c['input'][:120])}", f"Website: {_safe_url_label(c['host'])}", ""]
    if danger:
        lines.append("🚩 DANGER: this looks like a fake or phishing site. Do NOT connect your wallet and NEVER type your seed phrase.")
    elif c["warn"] or gp_bad:
        young = any("Newly registered" in w for w in c["warn"])
        if young and not gp_bad:
            lines.append("⚠️ Needs a look: this link has warning signs. Don't connect your wallet unless you are 100% sure it's real.")
        else:
            lines.append("⚠️ Be careful: this link has warning signs. Don't connect your wallet unless you are 100% sure it's real.")
    elif c["official"]:
        lines.append(f"✅ This is the real {c['official']} website ({c['base']}), and no phishing warnings came up.")
    elif gp is None:
        lines.append("🟡 No lookalike tricks found in the address, but the phishing database didn't answer. Stay careful.")
    else:
        lines.append("🟡 No phishing or lookalike tricks found. Still, only connect your wallet on sites you know and typed yourself.")
    lines += ["", "Why:"]
    if c["official"]:
        lines.append(f"• Domain {c['base']} is the official {c['official']} site.")
    for x in c["flags"]:
        lines.append("• 🚩 " + x)
    for x in c["warn"]:
        lines.append("• ⚠️ " + x)
    for x in c["notes"]:
        lines.append("• ℹ️ " + x)
    phish_n = len(st._get_phish_set())
    if phish_n:
        lines.append(f"• Local drainer/phishing blocklist ({phish_n:,} domains): " + ("🚩 LISTED AS KNOWN FAKE/DRAINER SITE" if local_hit else "not listed"))
    lines.append("• GoPlus phishing database: " + ("no answer right now" if gp is None else ("🚩 LISTED AS PHISHING" if gp_hit else "not listed as phishing")))
    if gp_bad:
        lines.append(f"• GoPlus: the site interacts with {len(gp_bad)} risky contract(s)")
    lines += ["", "Rules: real teams never DM you links. Type costcocat.com yourself. Never share your seed phrase.",
              f"Checked {st.pt_time()}. A clean check is not a guarantee. NFA, DYOR."]
    return st.safe_reply("\n".join(lines), "Couldn't format that link check safely. When unsure, don't connect your wallet.")


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--rdap"]
    print(link_reply_v2(args[0] if args else "", rdap="--rdap" in sys.argv[1:]))
