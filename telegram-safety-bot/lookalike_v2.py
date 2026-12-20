#!/usr/bin/env python3
"""Costco Cat Phase 11A: Lookalike Engine v2 (drop-in upgrade for Telegram /link).

Built Dec 19, 2026. Stdlib only (no requests needed). Never posts, never opens the pasted
site: the only network call is the OPTIONAL, read-only RDAP age lookup (rdap.org), which is
off unless asked for and always uses a short timeout.

Why: the live /link checker (safety_tools.link_checks) said "No phishing or lookalike tricks
found" for pumps.fan and pumpp.fun, fake pump.fun sites used by search-ad drainers.

What v2 adds on top of the v1 checks:
  1. Expanded protected brand list (pump.fun, Hyperliquid, major Solana/EVM wallets,
     DEXes, trackers, NFT markets, exchanges) with each brand's official domain(s).
  2. Confusable skeleton: IDN/Punycode decoding, NFKD + combining-mark strip, a
     Cyrillic/Greek/Latin/fullwidth lookalike map, leet-speak (0->o, 1/l/|->i, 3->e, 4->a,
     5->s, 7->t, @->a, $->s), rn->m, vv->w.
  3. Plural / doubled-letter / extra-letter / missing-letter / 1-edit / 2-edit matching on
     the registrable name, even when the ending (TLD) is different: pumps.fan, pumpp.fun.
  4. Brand + ending mashups with the ending swapped: pump-fun.io, pumpdotfun.com.
  5. Combosquats: brand + bait word (metamask-verify.com, phantom-wallet-verify.com).
  6. Optional RDAP newly-registered check (< 30 days -> caution "needs a look").

Drop-in API (matches safety_tools style: plain dicts, "flags" = red, "warn" = yellow):
  lookalike_v2(raw)                  -> dict
  augment_link_checks(c, ...)        -> the same safety_tools.link_checks() dict, with v2
                                        flags/warns/notes appended (drop-in, in place)
  link_reply_v2(raw, ..., rdap=False) -> full /link reply text, same layout as
                                        safety_tools.link_reply, using v2 checks
See DROP_IN_PATCH.md for the exact wiring steps (NOT applied: /workspace/telegram is untouched).
"""
import functools
import json
import re
import socket
import unicodedata
import urllib.request
from datetime import datetime, timezone
from urllib.parse import urlsplit

VERSION = "11A.2"

# ---------------------------------------------------------------- brand list
# official: exact official registrable domains (host == d or subdomain of d => official for that brand)
# extra_official: official hosts that live under a shared parent (matched exactly or as subdomain)
# tokens: brand names matched on the skeleton (homoglyph-normalised) form
# weak: ordinary-English-word names. For these, an EXACT use of the word on another site
#       (jupiter.com, drift.com) is not enough by itself; a typo/plural/bait/ending swap is needed.
# guard_prefix / guard_suffix: benign words that start/end with the token (pumpkin, phantomjs).
BRANDS = [
    {"brand": "pump.fun", "official": ["pump.fun"], "tokens": ["pumpfun", "pump"], "weak": ["pump"],
     "guard_prefix": ["pumpkin", "pumpspot", "pumpingiron"], "guard_suffix": ["waterpump", "heatpump", "fuelpump", "sumppump"]},
    {"brand": "Hyperliquid", "official": ["hyperliquid.xyz"], "tokens": ["hyperliquid"]},
    {"brand": "Phantom", "official": ["phantom.app", "phantom.com"], "tokens": ["phantom"], "weak": ["phantom"],
     "guard_prefix": ["phantomjs", "phantomopera", "phantomoftheopera"]},
    {"brand": "Solflare", "official": ["solflare.com"], "tokens": ["solflare"]},
    {"brand": "Backpack", "official": ["backpack.app", "backpack.exchange"], "tokens": ["backpack"], "weak": ["backpack"],
     "guard_prefix": ["backpacker", "backpacking", "backpacks"]},
    {"brand": "MetaMask", "official": ["metamask.io"], "tokens": ["metamask"]},
    {"brand": "Rabby", "official": ["rabby.io"], "tokens": ["rabbywallet", "rabby"]},
    {"brand": "Ledger", "official": ["ledger.com"], "tokens": ["ledgerwallet", "ledgerlive", "ledger"], "weak": ["ledger"],
     "guard_prefix": ["ledgergate", "ledgerstone"]},
    {"brand": "Trezor", "official": ["trezor.io"], "tokens": ["trezor"]},
    {"brand": "Coinbase", "official": ["coinbase.com", "coinbase wallet".replace(" ", "") + ".com", "base.org"], "tokens": ["coinbasewallet", "coinbase"]},
    {"brand": "Trust Wallet", "official": ["trustwallet.com"], "tokens": ["trustwallet"]},
    {"brand": "Jupiter", "official": ["jup.ag", "jupiter.ag"], "tokens": ["jupiter", "jup"], "weak": ["jupiter"],
     "guard_prefix": ["jupiterplus"]},
    {"brand": "Raydium", "official": ["raydium.io"], "tokens": ["raydium"]},
    {"brand": "Orca", "official": ["orca.so"], "tokens": ["orca"], "weak": ["orca"],
     "guard_prefix": ["orcas", "orcacard", "orcasound", "orcamedia"]},
    {"brand": "Meteora", "official": ["meteora.ag"], "tokens": ["meteora"]},
    {"brand": "Birdeye", "official": ["birdeye.so"], "tokens": ["birdeye"]},
    {"brand": "DexScreener", "official": ["dexscreener.com"], "tokens": ["dexscreener"]},
    {"brand": "Tensor", "official": ["tensor.trade"], "tokens": ["tensor"], "weak": ["tensor"],
     "guard_prefix": ["tensorflow", "tensorwave", "tensors"]},
    {"brand": "Magic Eden", "official": ["magiceden.io", "magiceden.us"], "tokens": ["magiceden"]},
    {"brand": "Drift", "official": ["drift.trade"], "tokens": ["drift"], "weak": ["drift"],
     "guard_prefix": ["driftwood", "drifters", "drifting", "driftaway", "drifts"]},
    {"brand": "Kamino", "official": ["kamino.finance"], "tokens": ["kamino"]},
    {"brand": "marginfi", "official": ["marginfi.com"], "tokens": ["marginfi"]},
    {"brand": "Axiom", "official": ["axiom.trade"], "tokens": ["axiom"], "weak": ["axiom"],
     "guard_prefix": ["axioms", "axiomatic"]},
    {"brand": "Photon", "official": [], "extra_official": ["photon-sol.tinyastro.io"], "tokens": ["photon"], "weak": ["photon"],
     "guard_prefix": ["photonics", "photonic", "photons", "photonstar"]},
    {"brand": "BullX", "official": ["bullx.io"], "tokens": ["bullx"]},
    {"brand": "GMGN", "official": ["gmgn.ai"], "tokens": ["gmgn"]},
    {"brand": "Uniswap", "official": ["uniswap.org"], "tokens": ["uniswap"]},
    {"brand": "Aave", "official": ["aave.com"], "tokens": ["aave"]},
    {"brand": "OpenSea", "official": ["opensea.io", "opensea.com"], "tokens": ["opensea"]},
    {"brand": "Binance", "official": ["binance.com", "binance.us"], "tokens": ["binance"]},
    {"brand": "OKX", "official": ["okx.com"], "tokens": ["okxwallet", "okx"]},
    {"brand": "Bybit", "official": ["bybit.com"], "tokens": ["bybit"]},
    {"brand": "Kraken", "official": ["kraken.com"], "tokens": ["kraken"], "weak": ["kraken"],
     "guard_prefix": ["krakens"]},
    {"brand": "Solscan", "official": ["solscan.io"], "tokens": ["solscan"]},
    {"brand": "RugCheck", "official": ["rugcheck.xyz"], "tokens": ["rugcheck"]},
    {"brand": "Costco Cat", "official": ["costcocat.com", "costcopussycat.com"], "tokens": ["costcopussycat", "costcocat"]},
]
try:
    from phase13b_meet.brands import lookalike_v2_entries as _meet_lookalike_entries
    _existing_brands = {b["brand"] for b in BRANDS}
    for _e in _meet_lookalike_entries():
        if _e["brand"] in _existing_brands:
            continue
        _e = dict(_e)
        # Keep short 4-char 't.me' in extra_official (official recognition without 3-letter 'tme' substring FP)
        if _e["brand"] == "Telegram":
            _e["official"] = [d for d in _e.get("official", []) if d != "t.me"]
            _e["extra_official"] = list(_e.get("extra_official", [])) + ["t.me"]
        elif _e["brand"] == "Discord":
            if "discordapp.net" not in _e.get("official", []):
                _e["official"] = list(_e.get("official", [])) + ["discordapp.net"]
        elif _e["brand"] == "Webex":
            _e["weak"] = list(set(_e.get("weak", [])) | {"webex"})
            _e["guard_prefix"] = list(set(_e.get("guard_prefix", [])) | {"webexperiments"})
        elif _e["brand"] == "Microsoft Teams":
            _e["guard_suffix"] = list(set(_e.get("guard_suffix", [])) | {"steamstatic"})
        elif _e["brand"] == "LinkedIn":
            _e["weak"] = list(set(_e.get("weak", [])) | {"linkedin"})
        BRANDS.append(_e)
except Exception:
    pass
for _b in BRANDS:
    _b["official"] = [d for d in _b["official"] if " " not in d]
BRANDS[[b["brand"] for b in BRANDS].index("Coinbase")]["official"] = ["coinbase.com", "wallet.coinbase.com", "base.org"]

OFFICIAL_ALL = {d for b in BRANDS for d in b["official"]}
EXTRA_OFFICIAL = {h: b["brand"] for b in BRANDS for h in b.get("extra_official", [])}

# Real sites whose names legitimately contain or resemble a brand word (never flagged by v2).
BENIGN_DOMAINS = {
    "pumpkin.com", "waterpump.org", "phantomjs.org", "jupiter.com", "phantom.com",
    "backpacker.com", "tensorflow.org", "drift.com", "axiom.com", "ledger.com",
    "orca.com", "kraken.com", "tensor.com", "photon.com",
    "tenor.com", "tremorhub.com", "ledger-enquirer.com", "orca-sound.org",
    "cloudflare.net", "msedge.net",
}

# Shared hosting: anyone can publish here, so the registrable domain is the platform, and the
# subdomain labels are what a scammer controls.
SHARED_HOSTING_ROOTS = {
    "4everland.app", "azurewebsites.net", "bitbucket.io", "blogspot.com", "carrd.co", "cf-ipfs.com",
    "cloudflare-ipfs.com", "cloudfront.net", "discord.gg", "docs.google.com", "drive.google.com",
    "script.google.com", "colab.research.google.com", "dweb.link", "firebaseapp.com", "fleek.co",
    "fly.dev", "forms.gle", "framer.website", "gitbook.io", "github.io", "gitlab.io", "glitch.me",
    "godaddysites.com", "herokuapp.com", "ic0.app", "icp0.io", "ipfs.dweb.link", "ipfs.io",
    "linktr.ee", "myshopify.com", "netlify.app", "nftstorage.link", "ngrok-free.app", "ngrok.io",
    "notion.site", "onrender.com", "pages.dev", "r2.dev", "railway.app", "repl.co", "replit.app",
    "s3.amazonaws.com", "sites.google.com", "squarespace.com", "storage.googleapis.com", "surge.sh",
    "t.me", "typedream.app", "vercel.app", "web.app", "webflow.io", "weebly.com", "wixsite.com",
    "wordpress.com", "workers.dev",
}

BAIT_WORDS = ["claim", "airdrop", "connect", "verify", "validate", "reward", "rewards", "bonus", "gift",
              "giveaway", "restore", "recover", "recovery", "unlock", "sync", "support", "whitelist",
              "presale", "drainer", "wallet", "login", "signin", "secure", "security", "update",
              "migrate", "migration", "auth", "kyc", "refund", "mint", "download", "extension", "app",
              "official", "portal", "help", "fix", "bridge", "swap", "staking", "stake", "promo",
              "live", "web", "online", "desktop", "mobile", "apk", "ios", "android"]
# Strong bait words turn an otherwise-ambiguous exact brand word on a strange ending into a flag.
STRONG_BAIT = [w for w in BAIT_WORDS if w not in ("app", "web", "live", "online", "swap", "mint", "mobile", "desktop", "ios")]

RISKY_TLDS = {"zip", "mov", "xyz", "top", "click", "bond", "rest", "quest", "cfd", "sbs", "icu", "cyou",
              "lol", "fun", "site", "online", "live", "buzz", "monster", "fit", "cam", "work"}

MULTI_SUFFIXES = {
    "co.uk", "org.uk", "me.uk", "ac.uk", "gov.uk", "com.au", "net.au", "org.au", "co.nz", "org.nz",
    "co.jp", "ne.jp", "or.jp", "com.br", "net.br", "com.mx", "com.ar", "com.tr", "com.cn", "net.cn",
    "org.cn", "co.in", "net.in", "org.in", "co.za", "org.za", "com.sg", "com.hk", "com.tw", "co.kr",
    "co.id", "com.my", "com.ph", "com.vn", "com.ua", "com.pl", "co.il", "com.co", "com.pe", "com.ng",
    "co.ke", "com.pk", "com.bd", "com.eg", "com.sa", "com.ve", "com.ec",
}

# ---------------------------------------------------------------- skeleton
_CONFUSABLES_RAW = {
    # Cyrillic -> Latin
    "а": "a", "ɑ": "a", "α": "a", "à": "a", "á": "a", "â": "a", "ä": "a", "ã": "a", "å": "a",
    "Ь": "b", "ь": "b", "б": "b", "в": "b", "ʙ": "b", "β": "b",
    "с": "c", "ϲ": "c", "ς": "c", "ć": "c", "č": "c", "ç": "c",
    "ԁ": "d", "ɗ": "d", "đ": "d",
    "е": "e", "ё": "e", "ε": "e", "ҽ": "e", "є": "e", "℮": "e", "é": "e", "è": "e", "ê": "e", "ë": "e",
    "ɡ": "g", "ɢ": "g", "ğ": "g",
    "һ": "h", "ʜ": "h", "н": "h",
    "і": "i", "ї": "i", "ι": "i", "ӏ": "i", "í": "i", "ì": "i", "î": "i", "ï": "i", "ı": "i", "ɪ": "i",
    "ј": "j", "ʝ": "j",
    "к": "k", "κ": "k", "ĸ": "k",
    "ӏ": "i", "ʟ": "l", "ɭ": "l", "ł": "l",
    "м": "m", "ϻ": "m", "ṃ": "m",
    "п": "n", "ո": "n", "η": "n", "ñ": "n", "ń": "n",
    "о": "o", "ο": "o", "օ": "o", "ө": "o", "ǿ": "o", "ø": "o", "ó": "o", "ò": "o", "ô": "o", "ö": "o", "õ": "o", "σ": "o",
    "р": "p", "ρ": "p", "ҏ": "p",
    "ԛ": "q", "գ": "q",
    "г": "r", "ʀ": "r", "ɼ": "r",
    "ѕ": "s", "ʂ": "s", "ś": "s", "š": "s", "ş": "s",
    "т": "t", "τ": "t", "ţ": "t", "ť": "t",
    "υ": "u", "ц": "u", "ú": "u", "ù": "u", "û": "u", "ü": "u", "ս": "u",
    "ν": "v", "ѵ": "v", "ʋ": "v",
    "ԝ": "w", "ѡ": "w", "ω": "w", "ɯ": "w",
    "х": "x", "χ": "x", "ҳ": "x",
    "у": "y", "ұ": "u", "γ": "y", "ү": "y", "ý": "y", "ÿ": "y", "ӯ": "y",
    "ʐ": "z", "ż": "z", "ž": "z", "ź": "z",
}
CONFUSABLES = {k.lower(): v for k, v in _CONFUSABLES_RAW.items()}
LEET = {"0": "o", "1": "i", "l": "i", "|": "i", "!": "i", "3": "e", "4": "a", "5": "s", "7": "t",
        "@": "a", "$": "s", "€": "e", "£": "l"}
DOT_CHARS = {"\u3002": ".", "\uff0e": ".", "\uff61": "."}


def decode_host(host):
    """Lower-case, map unicode dots, decode Punycode labels. Returns (unicode_host, had_punycode, undecodable)."""
    h = (host or "").strip().lower().rstrip(".")
    for k, v in DOT_CHARS.items():
        h = h.replace(k, v)
    had_puny = "xn--" in h
    bad = False
    out = []
    for label in h.split("."):
        if label.startswith("xn--"):
            try:
                label = label.encode("ascii").decode("idna")
            except Exception:
                try:
                    label = label[4:].encode("ascii").decode("punycode")
                except Exception:
                    bad = True
        out.append(label)
    return ".".join(out), had_puny, bad


@functools.lru_cache(maxsize=200000)
def skeleton(s):
    """Confusable skeleton: same output for strings that look alike to a person."""
    s = (s or "").lower()
    s = unicodedata.normalize("NFKC", s)  # fullwidth letters/digits -> ASCII
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = "".join(CONFUSABLES.get(c, c) for c in s)
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = "".join(LEET.get(c, c) for c in s)
    s = s.replace("vv", "w").replace("rn", "m")
    return s


def has_non_ascii(s):
    return any(ord(c) > 127 for c in s or "")


@functools.lru_cache(maxsize=100000)
def lev(a, b, max_d=None):
    if a == b:
        return 0
    if abs(len(a) - len(b)) > (max_d if max_d is not None else 99):
        return (max_d + 1) if max_d is not None else abs(len(a) - len(b))
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


@functools.lru_cache(maxsize=400000)
def damerau(a, b):
    """Optimal string alignment distance (counts a swap of two neighbours as 1 edit)."""
    la, lb = len(a), len(b)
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
                d[i][j] = min(d[i][j], d[i - 2][j - 2] + 1)
    return d[la][lb]


def base_domain(host):
    parts = (host or "").lower().strip(".").split(".")
    if len(parts) >= 3 and ".".join(parts[-2:]) in MULTI_SUFFIXES:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


def shared_root_of(host):
    h = (host or "").lower().strip(".")
    best = None
    for r in SHARED_HOSTING_ROOTS:
        if (h == r or h.endswith("." + r)) and (best is None or len(r) > len(best)):
            best = r
    return best


def split_registrable(host):
    """Return (registrable, name, suffix, subdomain_labels, shared_root)."""
    h = host.lower().strip(".")
    sr = shared_root_of(h)
    if sr:
        if h == sr:
            return h, h.split(".")[0], ".".join(h.split(".")[1:]), [], sr
        sub = h[: -(len(sr) + 1)]
        labels = [x for x in sub.split(".") if x]
        # On shared hosting the LAST subdomain label is the one the publisher controls.
        return labels[-1] + "." + sr, labels[-1], sr, labels[:-1], sr
    base = base_domain(h)
    bp = base.split(".")
    name = bp[0]
    suffix = ".".join(bp[1:])
    sub = h[: -(len(base) + 1)] if h != base and h.endswith("." + base) else ""
    return base, name, suffix, [x for x in sub.split(".") if x], None


# ---------------------------------------------------------------- matching helpers
@functools.lru_cache(maxsize=100000)
def _collapse_doubles(s):
    return _DBL_RE.sub(r"\1", s)


_DBL_RE = re.compile(r"(.)\1+")


def _collapse_runs(s):
    return re.sub(r"(.)\1+", r"\1", s)


def _is_doubled(cand, tok):
    """pumpp vs pump, puump vs pump: cand is tok with one letter typed twice.
    Phase 11A wiring: also repeated-letter copies with the same letter typed 3+ times (pumppp.fun)."""
    if len(cand) > len(tok) + 1 and _collapse_runs(cand) == _collapse_runs(tok) and len(tok) >= 3:
        return True
    if len(cand) != len(tok) + 1:
        return False
    for i in range(len(cand)):
        if (i > 0 and cand[i] == cand[i - 1]) or (i + 1 < len(cand) and cand[i] == cand[i + 1]):
            if cand[:i] + cand[i + 1:] == tok:
                return True
    return False


def _guarded(b, name_flat, raw_flat):
    gl = b.get("guard_prefix", []) + b.get("guard_suffix", [])
    if not gl:
        return False
    for g in gl:
        gs = skeleton(g)
        if gs in name_flat or g in raw_flat:
            return True
    return False


def _strip_guard_words(b, s):
    gl = b.get("guard_prefix", []) + b.get("guard_suffix", [])
    if not gl:
        return s
    for g in gl:
        s = s.replace(skeleton(g), "#")
    return s


def _fuzzy_short_ok(cand, tok):
    """Tokens shorter than 5 letters: only plural / doubled letter / homoglyph-equal count."""
    if cand == tok:
        return "same"
    if cand in (tok + "s", tok + "es", tok + "z"):
        return "plural"
    if _is_doubled(cand, tok):
        return "doubled"
    return None


def _edit_limit(tok_len):
    if tok_len >= 8:
        return 2
    if tok_len >= 5:
        return 1
    return 0


def _token_vs_name(tok, name_sk, weak):
    """Compare a skeleton token to the skeleton registrable name. Returns reason or None."""
    if not name_sk:
        return None
    short = len(tok) < 5
    if name_sk == tok:
        return "same"
    if short:
        return _fuzzy_short_ok(name_sk, tok)
    d = damerau(name_sk, tok)
    lim = _edit_limit(len(tok))
    if d == 1:
        if len(tok) == 5 and not (len(name_sk) == len(tok) + 1 and (_is_doubled(name_sk, tok) or name_sk in (tok + "s", "s" + tok))):
            return None
        if len(name_sk) == len(tok) + 1 and name_sk in (tok + "s", "s" + tok):
            return "plural"
        if _is_doubled(name_sk, tok):
            return "doubled"
        return "typo"
    if d == 2 and lim >= 2:
        return "typo2"
    # collapsed doubles: pumpp.fun is covered above; puumpfun vs pumpfun for long tokens
    if len(tok) >= 6 and _collapse_doubles(name_sk) == _collapse_doubles(tok):
        return "doubled"
    return None


def _contains_token(hay, tok):
    return tok in hay


def _official_for(host, b):
    h = host.lower().strip(".")
    for d in b["official"]:
        if h == d or h.endswith("." + d):
            return True
    for d in b.get("extra_official", []):
        if h == d or h.endswith("." + d):
            return True
    return False


def _official_any(host):
    h = host.lower().strip(".")
    for d in OFFICIAL_ALL:
        if h == d or h.endswith("." + d):
            return d
    for d in EXTRA_OFFICIAL:
        if h == d or h.endswith("." + d):
            return d
    return None


def _bait_hits(text):
    t = text.lower()
    return [w for w in BAIT_WORDS if w in t]


def _reason_text(brand, official, kind, shown):
    off = ", ".join(official) if official else "the official site"
    what = {
        "homoglyph": "uses lookalike letters or symbols to copy",
        "plural": "is a plural / extra-letter copy of",
        "doubled": "is a doubled-letter copy of",
        "typo": "is a one-letter typo copy of",
        "typo2": "is a near-copy (two letter changes) of",
        "combo": "uses the name of",
        "mashup": "joins the name and ending of",
        "embedded": "hides the real name of",
        "tldswap": "copies the name of",
    }.get(kind, "looks like")
    return f"Lookalike: '{shown}' {what} {brand} but is NOT official. Official: {off}."



_BAIT_SK = None


def _bait_skeletons():
    global _BAIT_SK
    if _BAIT_SK is None:
        _BAIT_SK = [skeleton(w) for w in BAIT_WORDS]
    return _BAIT_SK



def _dashed_bounded(uni, dashed):
    """'pump-fun' inside the host, not continuing into a longer word: pump-fun.io yes, orca-sound.org no."""
    i = uni.find(dashed)
    while i != -1:
        before = uni[i - 1] if i > 0 else "."
        j = i + len(dashed)
        after = uni[j] if j < len(uni) else "."
        if not before.isalnum() and not after.isalnum():
            return True
        i = uni.find(dashed, i + 1)
    return False

def _affix_ok(rest, allow_short):
    """True if 'rest' looks like a scam add-on: digits, or starts/ends with a bait word."""
    if rest == "":
        return True
    if rest.isdigit():
        return True
    for ws in _bait_skeletons():
        if rest == ws or rest.startswith(ws) or rest.endswith(ws):
            return True
    if allow_short and len(rest) <= 2:
        return True
    return False


def _pieces_with_affix(piece, tsk, allow_short):
    """piece contains tsk (or a 1-edit copy for long tokens) at the start or end, with a scam-like rest."""
    if len(piece) <= len(tsk):
        return False
    if piece.startswith(tsk) and _affix_ok(piece[len(tsk):], allow_short):
        return True
    if piece.endswith(tsk) and _affix_ok(piece[: -len(tsk)], allow_short):
        return True
    if len(tsk) >= 7:
        for L in (len(tsk) - 1, len(tsk), len(tsk) + 1):
            if L >= len(piece) or L < 5:
                continue
            head, tail = piece[:L], piece[-L:]
            if damerau(head, tsk) <= 1 and _affix_ok(piece[L:], allow_short):
                return True
            if damerau(tail, tsk) <= 1 and _affix_ok(piece[:-L], allow_short):
                return True
    return False


def host_scan_for(b, host_flat_sk):
    return _strip_guard_words(b, host_flat_sk)


def _combosquat(b, parts_all, name_pieces, ctrl_labels, host_scan, bait, strong_bait, subs_present):
    parts_scan = [_strip_guard_words(b, x) for x in parts_all]
    name_scan = [_strip_guard_words(b, x) for x in name_pieces]
    ctrl_scan = [_strip_guard_words(b, x) for x in ctrl_labels]
    for tok in b["tokens"]:
        tsk = skeleton(tok)
        weak = tok in b.get("weak", [])
        if len(tsk) >= 5:
            if not weak:
                # distinctive brand: anywhere in the host
                if tsk in host_scan:
                    return "combo"
                # brand as prefix/suffix of a piece with any rest >= ... require rest not empty handled by contains
                for piece in ctrl_scan:
                    if _pieces_with_affix(piece, tsk, allow_short=True):
                        return "combo"
            else:
                # ordinary-word brand: exact piece, piece + scam add-on, or piece + bait somewhere
                for piece in parts_scan:
                    if piece == tsk and bait:
                        return "combo"
                    if _pieces_with_affix(piece, tsk, allow_short=False):
                        return "combo"
                if tsk in host_scan and strong_bait:
                    return "combo"
        else:
            # short token (pump, jup, okx): exact piece, plural/doubled piece, or piece/name glued to bait
            for piece in parts_scan:
                if piece == tsk and not (weak and not bait):
                    return "combo"
                if _fuzzy_short_ok(piece, tsk) in ("plural", "doubled"):
                    return "combo"
                if len(piece) > len(tsk) and (piece.startswith(tsk) or piece.endswith(tsk)):
                    rest = piece[len(tsk):] if piece.startswith(tsk) else piece[: -len(tsk)]
                    if any(rest == skeleton(w) or rest.startswith(skeleton(w)) or rest.endswith(skeleton(w)) for w in BAIT_WORDS):
                        return "combo"
                    if bait and rest in ("s", "es"):
                        return "combo"
            for w in STRONG_BAIT:
                wsk = skeleton(w)
                if (tsk + wsk) in host_scan or (wsk + tsk) in host_scan:
                    return "combo"
    return None


# ---------------------------------------------------------------- main analysis
def _parse_input(raw):
    u = (raw or "").strip().strip("<>()[]{}\"'")
    if not u:
        return None
    u2 = u if re.match(r"(?i)^[a-z][a-z0-9+.-]*://", u) else "https://" + u
    try:
        sp = urlsplit(u2)
        host = (sp.hostname or "").lower().rstrip(".")
    except Exception:
        return {"input": u, "bad": True}
    return {"input": u, "host": host, "path": sp.path or "", "query": sp.query or "",
            "userinfo": bool(sp.username or sp.password), "scheme": (sp.scheme or "").lower()}


def lookalike_v2(raw):
    """Analyse a URL or domain. Returns a dict:
    {input, host, unicode_host, base, official, lookalike, level, brand, matches, flags, warn, notes, bad?}
    level: 'official' | 'high' | 'none'   (age-based caution is added separately by the RDAP hook)
    """
    p = _parse_input(raw)
    if not p:
        return None
    if p.get("bad"):
        return p
    host0 = p["host"]
    for _k, _v in DOT_CHARS.items():
        host0 = host0.replace(_k, _v)
    if not host0 or "." not in host0:
        return {"input": p["input"], "bad": True}
    for _k, _v in DOT_CHARS.items():
        host0 = host0.replace(_k, _v)
    uni, had_puny, undecodable = decode_host(host0)
    r = {"input": p["input"], "host": host0, "unicode_host": uni, "punycode": had_puny,
         "official": None, "lookalike": False, "level": "none", "brand": None, "matches": [],
         "flags": [], "warn": [], "notes": []}
    if re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", host0) or host0.startswith("["):
        r["base"] = host0
        return r
    base, name, suffix, subs, shared = split_registrable(uni)
    r["base"] = base_domain(uni) if not shared else base
    r["shared_root"] = shared

    off = _official_any(uni)
    if off and not p["userinfo"]:
        r["official"] = off
        r["level"] = "official"
        return r

    if had_puny:
        r["notes"].append(f"Punycode domain: written as {host0}, shown as {uni}.")
    if undecodable:
        r["warn"].append("This address has encoded letters that could not be decoded. Needs a look.")

    name_sk = skeleton(name).replace("-", "")
    name_raw_flat = name.replace("-", "")
    all_labels = subs + [name]
    labels_sk = [skeleton(x) for x in all_labels]
    parts_sk = []
    for x in all_labels:
        parts_sk.extend([skeleton(q) for q in x.split("-") if q])
    host_flat_sk = skeleton(uni).replace("-", "").replace(".", "")
    host_raw_flat = uni.replace("-", "").replace(".", "")
    suffix_sk = skeleton(suffix)
    words = uni + " " + p["path"] + " " + p["query"]
    bait = _bait_hits(words)
    strong_bait = [w for w in STRONG_BAIT if w in words.lower()]

    matches = []

    def add(b, kind, shown=None):
        matches.append({"brand": b["brand"], "kind": kind, "official": list(b["official"]) + list(b.get("extra_official", [])),
                        "text": _reason_text(b["brand"], list(b["official"]) + list(b.get("extra_official", [])), kind, shown or uni)})

    for b in BRANDS:
        if _official_for(uni, b):
            continue
        official_tlds = {skeleton(d.split(".", 1)[1]) for d in b["official"] if "." in d}
        official_names = {skeleton(d.split(".")[0]) for d in b["official"]}
        found = None

        # (a) the official full domain appears inside the host but the host is not official
        for d in list(b["official"]) + list(b.get("extra_official", [])):
            dsk = skeleton(d)
            dashed = dsk.replace(".", "-")
            flat_d = dsk.replace(".", "")
            _emb_hit = (
                (uni.startswith(d + ".") or ("." + d + ".") in uni)
                if len(d) < 6 else (d in uni)
            )
            if _emb_hit and not (uni == d or uni.endswith("." + d)):
                found = ("embedded", d); break
            if dashed in uni and d not in uni and _dashed_bounded(uni, dashed):
                found = ("mashup", dashed); break
            # skeleton version: e.g. pump.fun written with lookalike letters inside another domain
            # A lookalike-letter copy of the full official domain used as a SUBDOMAIN of another site,
            # e.g. pump.fun.evil-site.com written with lookalike letters.
            sub_flat = skeleton(".".join(subs)).replace(".", "").replace("-", "") if subs else ""
            if len(flat_d) >= 6 and sub_flat and flat_d in sub_flat:
                found = ("embedded", d); break
        if found:
            add(b, found[0], found[1]); continue

        # (b) brand name + its own ending mashed together, ending swapped: pumpfun.com, pump-fun.io
        mashed = False
        for d in b["official"]:
            if "." not in d:
                continue
            on, ot = d.split(".", 1)
            on_sk, ot_sk = skeleton(on), skeleton(ot.replace(".", ""))
            name_forms = (on_sk + ot_sk, on_sk + "dot" + ot_sk)
            for joiner_form in name_forms:
                if len(joiner_form) >= 6 and name_sk.startswith(joiner_form) and _affix_ok(name_sk[len(joiner_form):], allow_short=True):
                    mashed = True
                elif len(joiner_form) >= 6 and name_sk.endswith(joiner_form) and _affix_ok(name_sk[: -len(joiner_form)], allow_short=True):
                    mashed = True
            # the mashup written across labels, e.g. pumpfun.claim-site.com as a subdomain
            if len(on_sk + ot_sk) >= 6 and any((on_sk + ot_sk) in skeleton(x).replace("-", "") for x in subs):
                mashed = True
            # short brand like jup + ag -> jupag
            if len(on_sk) < 5 and (on_sk + ot_sk) in [x.replace("-", "") for x in parts_sk] :
                mashed = True
            # dotted brand name kept but ending swapped: pump.fan (name pump + tld close to fun)
            if on_sk in b.get("weak", []) or len(on_sk) < 5:
                if name_sk == on_sk and suffix_sk != skeleton(ot) and damerau(suffix_sk, skeleton(ot)) <= 1 and not shared:
                    found = ("tldswap", uni)
        if mashed and not found:
            found = ("mashup", uni)
        if found:
            add(b, found[0], found[1]); continue

        guarded = _guarded(b, name_sk, name_raw_flat)

        # (c) registrable name compared with each token
        for tok in b["tokens"]:
            tsk = skeleton(tok)
            weak = tok in b.get("weak", [])
            kind = _token_vs_name(tsk, name_sk, weak)
            if kind and not guarded:
                if kind == "same":
                    homoglyph_raw = name_raw_flat != tok and skeleton(name_raw_flat) == tsk
                    if homoglyph_raw or has_non_ascii(name):
                        found = ("homoglyph", uni); break
                    if not weak:
                        found = ("combo" if shared else "tldswap", uni); break
                    # weak (ordinary word) exact use on another ending: only with strong bait or
                    # an ending that is a near-copy of the official ending
                    if strong_bait:
                        found = ("combo", uni); break
                    if any(damerau(suffix_sk, ot) <= 1 for ot in official_tlds) and not shared:
                        found = ("tldswap", uni); break
                    continue
                if weak and kind in ("typo", "typo2"):
                    # Ordinary-word brands (tensor, drift, phantom...): a 1-letter typo on an
                    # unrelated ending (tenor.com) is not enough. Need the brand's own ending,
                    # a near-copy of it, a risky ending, or a bait word.
                    tld_last = suffix_sk.rsplit(".", 1)[-1]
                    near = any(suffix_sk == ot or damerau(suffix_sk, ot) <= 1 for ot in official_tlds)
                    if not (near or tld_last in RISKY_TLDS or bait):
                        continue
                found = (kind, uni); break
            # whole-domain skeleton equals official domain (homoglyph TLD too)
            for d in b["official"]:
                if skeleton(base).replace(".", "") == skeleton(d).replace(".", "") and base != d:
                    found = ("homoglyph", uni); break
            if found:
                break
        if found:
            add(b, found[0], found[1]); continue

        # (d) combosquat: brand name inside a longer name, or brand as a dash/dot separated part.
        #     parts_all: every label piece of the host. name_pieces: pieces of the registrable name only.
        #     Controlled labels: registrable name, plus subdomain labels (a scammer controls those too,
        #     unless the parent is shared hosting, where only the publisher label counts... still checked).
        parts_all = parts_sk
        name_pieces = [skeleton(q) for q in name.split("-") if q]
        ctrl_labels = [skeleton(x) for x in (subs + [name])]
        found = _combosquat(b, parts_all, name_pieces, ctrl_labels, host_scan_for(b, host_flat_sk), bait, strong_bait,
                            subs_present=bool(subs))
        if found:
            add(b, found, uni); continue

    # de-duplicate
    seen = set()
    uniq = []
    for m in matches:
        if m["text"] not in seen:
            seen.add(m["text"]); uniq.append(m)
    if uniq and base in BENIGN_DOMAINS:
        r["notes"].append("Known unrelated site with a similar word in its name (not flagged).")
        uniq = []
    r["matches"] = uniq
    r["benign"] = base in BENIGN_DOMAINS and not uniq
    if uniq:
        r["lookalike"] = True
        r["level"] = "high"
        r["brand"] = uniq[0]["brand"]
        r["flags"] = [m["text"] for m in uniq]
        if has_non_ascii(uni):
            r["flags"].append("Uses non-English letters that can look exactly like normal letters (lookalike-letter trick).")
    return r


# ---------------------------------------------------------------- RDAP age hook (optional)
RDAP_URL = "https://rdap.org/domain/{domain}"


def _default_rdap_fetch(domain, timeout):
    req = urllib.request.Request(RDAP_URL.format(domain=domain),
                                 headers={"Accept": "application/rdap+json", "User-Agent": "CostcoCatBot/phase11a"})
    old = socket.getdefaulttimeout()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status != 200:
                return None
            data = resp.read(512 * 1024)
        return json.loads(data.decode("utf-8", "replace"))
    finally:
        socket.setdefaulttimeout(old)


def domain_age_days(domain, timeout=3.0, fetcher=None, now=None):
    """Return (age_days or None, ok). Never raises. Short timeout. Read-only public RDAP."""
    try:
        d = base_domain(decode_host(domain)[0])
        if not d or "." not in d or not re.fullmatch(r"[a-z0-9.-]+", d.encode("idna").decode("ascii")):
            return None, False
        d_ascii = d.encode("idna").decode("ascii")
        data = (fetcher or _default_rdap_fetch)(d_ascii, timeout)
        if not isinstance(data, dict):
            return None, False
        for ev in data.get("events") or []:
            if str(ev.get("eventAction") or "").lower() in ("registration", "registered"):
                s = str(ev.get("eventDate") or "").replace("Z", "+00:00")
                dt = datetime.fromisoformat(s)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                now = now or datetime.now(timezone.utc)
                return max((now - dt).days, 0), True
        return None, False
    except Exception:
        return None, False


def age_check(result, timeout=3.0, fetcher=None, now=None, young_days=30):
    """Optional newly-registered-domain hook. Adds a yellow 'needs a look' warning when the
    registrable domain is younger than young_days and is not an official brand site.
    Never blocks, never raises, never turns anything green."""
    if not result or result.get("bad") or result.get("official") or result.get("shared_root"):
        return result
    age, ok = domain_age_days(result.get("base") or "", timeout=timeout, fetcher=fetcher, now=now)
    result["age_days"] = age
    result["age_ok"] = ok
    if ok and age is not None and age < young_days:
        result["warn"].append(f"Newly registered domain ({age} day{'s' if age != 1 else ''} old). Brand-new sites need a look before you connect a wallet.")
        if result["level"] == "none":
            result["level"] = "caution"
    elif not ok:
        result["notes"].append("Domain age could not be checked right now.")
    return result


# ---------------------------------------------------------------- drop-in for safety_tools
def _is_v1_lookalike_flag(f):
    f = str(f)
    return (f.startswith("Looks very similar to ") or f.startswith("Lookalike of ")
            or (f.startswith("Uses the ") and " name in a domain that " in f)
            or (f.startswith("Contains '") and "but the real website here is" in f)
            or "with a dash instead of a dot" in f)


def augment_link_checks(c, rdap=False, rdap_timeout=3.0, fetcher=None, now=None):
    """Drop-in: take the dict returned by safety_tools.link_checks(raw) and add v2 findings.
    Works in place and returns c. Safe on None / bad results."""
    if not c or c.get("bad") or not c.get("host"):
        return c
    v2 = lookalike_v2(c.get("input") or c["host"])
    if not v2 or v2.get("bad"):
        return c
    c["lookalike_v2"] = v2
    if c.get("official"):
        return c
    if v2.get("benign"):
        # Known unrelated real sites that the v1 checker flags only because a brand word is
        # inside their name (phantomjs.org, jupiter.com, tenor.com). Drop those v1 lookalike
        # flags, unless the site is on a phishing blocklist (checked by link_reply separately).
        keep = []
        for f in c["flags"]:
            if _is_v1_lookalike_flag(f):
                c.setdefault("v1_lookalike_flags_removed", []).append(f)
            else:
                keep.append(f)
        c["flags"] = keep
        if c.get("v1_lookalike_flags_removed"):
            note = "Known unrelated site with a similar word in its name (not a crypto lookalike)."
            if note not in c["notes"]:
                c["notes"].append(note)
    for f in v2["flags"]:
        if f not in c["flags"]:
            c["flags"].append(f)
    if rdap and not v2["lookalike"]:
        age_check(v2, timeout=rdap_timeout, fetcher=fetcher, now=now)
    for w in v2["warn"]:
        if w not in c["warn"]:
            c["warn"].append(w)
    for n in v2["notes"]:
        if n not in c["notes"] and not n.startswith("Punycode domain"):
            c["notes"].append(n)
    c["flags"] = list(dict.fromkeys(c["flags"]))
    return c
