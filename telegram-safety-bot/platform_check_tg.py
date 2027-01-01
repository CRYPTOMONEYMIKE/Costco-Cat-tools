#!/usr/bin/env python3
"""/platformcheck (alias /legitcheck) Is This Platform Legit? for the Costco Cat ($CCAT) group bot (Dec 30 2026).

Fake investment and trading platforms ("pig butchering": a new online friend or mentor, a slick trading site or app,
big fake profits, then a 'tax' or 'unfreeze fee' to withdraw) cause the biggest crypto losses for beginners. This tool
answers the question people actually ask: "Is this platform / app / site I'm being told to use legit?"

1. Red-flag check (private chat, one-tap): first "have you already sent money?", then 14 Yes / No / Not sure
   questions (15 questions in all) about how they found it, the promised returns, withdrawals, fees, support, app install, deposits,
   pressure, secrecy, remote access and wallet "validation". Result: a verdict (RED: matches a known scam pattern,
   ORANGE: high risk, YELLOW: be careful, GREEN: few warning signs, still verify), the red flags it saw, explained.
2. What to do now: a plan tailored to whether money was already sent (stop sending, never pay a withdrawal fee, save
   evidence, tell your bank / exchange, report, beware "recovery" scams), linking /firstaid and the report sites.
3. Check registration: one tap per country (Canada, US, UK, Australia, EU, other) opens the official regulator
   register / warning list as buttons.
4. Website name check: /platformcheck <site name or link> compares the site's domain with the official domains of
   well-known exchanges and wallets (offline list) and flags lookalikes (brand name in a different domain, 1-2 letter
   typos, punycode / non-Latin letters, scammy words), then points to /linkxray for the domain-age check.

Stateless and private: answers travel only inside the member's own button data, nothing is saved on disk and nothing
about a member is written to logs except counts. In a group, /platformcheck only replies with a button that opens the
private chat (per-user and per-chat cooldown, the button deletes itself). Fully offline (no network calls).
Seed phrases and private keys pasted after the command are refused (bip39_ratio.pasted_secret = dm_secret_guard +
BIP39 ratio, then guided_tools._secret), deleted when possible and never echoed or logged.
Moderation: never exempts anything from moderation (mod_input_ok is always False).
Config: config.json -> "platform_check": {"mode": "off|admins|public", "group_user_cooldown_seconds": 60,
"group_chat_cooldown_seconds": 60, "group_delete_seconds": 120}. Edit live, no restart.
"""
import json
import os
import re
import sys
import threading
import time
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = "platformcheck"
COMMANDS = ("platformcheck", "legitcheck")
CALLBACK_PREFIX = "plchk:"
CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "group_user_cooldown_seconds": 60, "group_chat_cooldown_seconds": 60,
            "group_delete_seconds": 120}
MOD_EXEMPT = False
RUN_ON_OPEN = True
BOT_USERNAME = "CostcopussycatCCAT_bot"
ICON = "\U0001F3E6"
NAME = "Is This Platform Legit?"
MENU_BUTTON = {"text": ICON + " Is This Platform Legit?", "callback_data": KEY + ":open"}
FOOTER = "Education only, not legal or financial advice. NFA, DYOR. Not affiliated with Costco Wholesale."
TAP_GAP_SECONDS = 0.6
ANS = {"y": "Yes", "n": "No", "u": "Not sure"}

# (id, weight, critical, question, why). Critical = on its own it matches a known scam pattern.
FLAGS = (
    ("met_online", 6, False,
     "Did you hear about this platform from someone you met online (a dating app, a 'wrong number' text, a DM on "
     "Telegram / WhatsApp / Instagram, a 'mentor' or a trading signal group)?",
     "Most fake platforms are pushed by a friendly stranger who spends weeks building trust first."),
    ("guaranteed", 10, True,
     "Does it promise guaranteed, fixed or very high returns (like 1-5% a day, 'can't lose', 'AI arbitrage', "
     "'quant bot')?",
     "Real investments can lose money. Guaranteed high returns are the #1 sign of a scam."),
    ("withdraw_fee", 10, True,
     "To withdraw, are you being asked to pay a fee, 'tax', 'deposit', 'margin', 'unlock' or 'verification' "
     "payment first?",
     "Real platforms take fees out of your balance. 'Pay first to withdraw' means the balance is fake and the next "
     "payment is lost too."),
    ("frozen", 10, True,
     "Has your account been 'frozen' or flagged (AML, risk control, 'abnormal activity', credit score too low) with a "
     "payment needed to fix it?",
     "A made-up freeze is how scammers squeeze one more deposit out before they disappear."),
    ("seed_ask", 10, True,
     "Did the platform, or anyone 'helping' you with it, ask for your wallet's recovery phrase, or to 'connect and "
     "validate' or 'sync' your wallet?",
     "No real platform ever needs your recovery phrase. Whoever has it can empty your wallet."),
    ("app_link", 8, False,
     "Did you install its app from a link, a 'profile' download, TestFlight or an APK file, instead of finding it "
     "yourself in the official App Store or Google Play?",
     "Fake trading apps avoid the stores because the stores remove them. A link-only app is a huge red flag."),
    ("not_registered", 8, False,
     "Is the company missing from your country's regulator register, or does it only claim a license from a "
     "far-away place (like St. Vincent, Seychelles or a 'US MSB' certificate)?",
     "Real platforms that serve you are registered where you live. Scam sites flash fake or meaningless licenses."),
    ("remote", 8, True,
     "Did anyone ask you to install a screen-sharing or remote-access app (AnyDesk, TeamViewer...) or to share your "
     "screen while you use it?",
     "With remote access they can move your money themselves. See /remoteaccess."),
    ("pay_wallet", 6, False,
     "Do you deposit by sending crypto to a wallet address they give you (sometimes a new one each time) instead of "
     "buying on the platform with your bank?",
     "Sending crypto to 'their' address is a one-way trip: it lands straight in the scammer's wallet."),
    ("pressure", 6, False,
     "Is someone pushing you to deposit more: a 'limited window', a 'VIP level' upgrade, a matching bonus, or "
     "'borrow if you have to'?",
     "Pressure and urgency stop you from thinking it through or asking anyone."),
    ("small_win", 6, False,
     "Did they let you withdraw a small amount at first, and then push you to deposit a lot more?",
     "A small early payout is bait. It's paid with your own money to make the big deposit feel safe."),
    ("chat_support", 6, False,
     "Is support only through WhatsApp, Telegram or an in-app chat, with no real company address, phone or legal "
     "name you can check?",
     "Real platforms have a registered company you can look up. Chat-only 'customer service' is a common sign."),
    ("secrecy", 5, False,
     "Were you told to keep it secret from family or your bank, or coached on what to say if the bank asks?",
     "Scammers coach victims because banks and families spot these scams quickly."),
    ("new_site", 5, False,
     "Is the website new or unknown to you: nothing about it before this year, only perfect reviews, or a name that "
     "looks like a big exchange?",
     "Scam sites are spun up and dropped every few weeks. Check the domain age with /linkxray."),
)
NQ = len(FLAGS) + 1   # question 0 = "already sent money?" (not scored)
FLAG_IDS = tuple(f[0] for f in FLAGS)
TOTAL_W = sum(f[1] for f in FLAGS)

COUNTRIES = (
    ("ca", "\U0001F1E8\U0001F1E6 Canada", [
        ("Are they registered? (CSA National Registration Search)",
         "https://www.securities-administrators.ca/registration/are-they-registered"),
        ("Report: Canadian Anti-Fraud Centre", "https://antifraudcentre-centreantifraude.ca/")]),
    ("us", "\U0001F1FA\U0001F1F8 United States", [
        ("FINRA BrokerCheck", "https://brokercheck.finra.org/"),
        ("NMLS Consumer Access (money transmitters)", "https://www.nmlsconsumeraccess.org/"),
        ("Report: FBI IC3", "https://www.ic3.gov/"),
        ("Report: FTC", "https://reportfraud.ftc.gov/")]),
    ("uk", "\U0001F1EC\U0001F1E7 United Kingdom", [
        ("FCA Financial Services Register", "https://register.fca.org.uk/"),
        ("FCA Warning List (unauthorised firms)", "https://www.fca.org.uk/consumers/warning-list-unauthorised-firms"),
        ("FCA: protect yourself from scams", "https://www.fca.org.uk/consumers/protect-yourself-scams"),
        ("Report: Report Fraud (was Action Fraud)", "https://www.reportfraud.police.uk/")]),
    ("au", "\U0001F1E6\U0001F1FA Australia", [
        ("Moneysmart Investor Alert List", "https://moneysmart.gov.au/check-and-report-scams/investor-alert-list"),
        ("Report: Scamwatch", "https://www.scamwatch.gov.au/")]),
    ("eu", "\U0001F1EA\U0001F1FA European Union", [
        ("ESMA: MiCA crypto-asset providers", "https://www.esma.europa.eu/esmas-activities/digital-finance-and-innovation/markets-crypto-assets-regulation-mica")]),
    ("other", "\U0001F30D Anywhere else", [
        ("IOSCO I-SCAN (warnings from 130+ regulators)", "https://www.iosco.org/i-scan/")]),
)
COUNTRY_BY_ID = {c[0]: c for c in COUNTRIES}

# Official domains of well-known platforms (registrable domain). Brand label -> (display name, domains).
OFFICIAL = {
    "coinbase": ("Coinbase", ("coinbase.com",)), "kraken": ("Kraken", ("kraken.com",)),
    "binance": ("Binance", ("binance.com", "binance.us")), "gemini": ("Gemini", ("gemini.com",)),
    "crypto": ("Crypto.com", ("crypto.com",)), "bitstamp": ("Bitstamp", ("bitstamp.net",)),
    "okx": ("OKX", ("okx.com",)), "bybit": ("Bybit", ("bybit.com",)), "kucoin": ("KuCoin", ("kucoin.com",)),
    "bitget": ("Bitget", ("bitget.com",)), "mexc": ("MEXC", ("mexc.com",)), "htx": ("HTX", ("htx.com",)),
    "bitfinex": ("Bitfinex", ("bitfinex.com",)), "gateio": ("Gate", ("gate.io", "gate.com")),
    "newton": ("Newton", ("newton.co",)), "wealthsimple": ("Wealthsimple", ("wealthsimple.com",)),
    "shakepay": ("Shakepay", ("shakepay.com",)), "ndax": ("NDAX", ("ndax.io",)), "bitbuy": ("Bitbuy", ("bitbuy.ca",)),
    "coinsquare": ("Coinsquare", ("coinsquare.com",)), "robinhood": ("Robinhood", ("robinhood.com",)),
    "etoro": ("eToro", ("etoro.com",)), "uphold": ("Uphold", ("uphold.com",)), "bitpanda": ("Bitpanda", ("bitpanda.com",)),
    "revolut": ("Revolut", ("revolut.com",)), "paypal": ("PayPal", ("paypal.com", "paypal.me")),
    "phantom": ("Phantom", ("phantom.com", "phantom.app")), "solflare": ("Solflare", ("solflare.com",)),
    "metamask": ("MetaMask", ("metamask.io",)), "ledger": ("Ledger", ("ledger.com",)), "trezor": ("Trezor", ("trezor.io",)),
    "trustwallet": ("Trust Wallet", ("trustwallet.com",)), "exodus": ("Exodus", ("exodus.com",)),
    "jupiter": ("Jupiter", ("jup.ag",)), "raydium": ("Raydium", ("raydium.io",)), "meteora": ("Meteora", ("meteora.ag",)),
    "pumpfun": ("pump.fun", ("pump.fun",)), "dexscreener": ("DEX Screener", ("dexscreener.com",)),
    "costcocat": ("Costco Cat", ("costcocat.com",)),
}
OFFICIAL_DOMAINS = {d: v[0] for v in OFFICIAL.values() for d in v[1]}
SCAM_WORDS = ("secure", "login", "verify", "wallet", "support", "claim", "bonus", "invest", "profit", "vip", "mining",
              "airdrop", "reward", "unlock", "validate", "sync", "recovery", "help", "pro", "trade", "earn", "yield")
# Brand names that are also everyday words: only flagged as lookalikes together with a bait word.
GENERIC_BRANDS = ("newton", "gemini", "uphold", "exodus", "meteora", "jupiter", "phantom", "ledger", "trezor", "kraken",
                  "revolut", "ndax", "okx", "htx", "mexc")
TWO_LEVEL = ("co.uk", "org.uk", "gov.uk", "ac.uk", "me.uk", "ltd.uk", "plc.uk", "nhs.uk", "police.uk",
             "com.au", "net.au", "org.au", "gov.au", "edu.au", "asn.au", "id.au",
             "co.nz", "org.nz", "govt.nz", "ac.nz", "co.jp", "or.jp", "ne.jp", "ac.jp", "go.jp",
             "com.br", "gov.br", "co.in", "gov.in", "net.in", "org.in", "com.cn", "gov.cn", "com.sg", "gov.sg",
             "com.hk", "gov.hk", "co.za", "gov.za", "com.mx", "gob.mx", "com.tr", "gov.tr", "co.kr", "go.kr",
             "com.tw", "gov.tw", "com.ar", "gob.ar", "com.my", "gov.my", "com.ph", "gov.ph", "co.id", "go.id",
             "com.ng", "gov.ng", "co.il", "gov.il", "com.ua", "gov.ua", "com.pk", "gov.pk", "gc.ca", "qc.ca",
             "on.ca", "bc.ca", "ab.ca", "eu.com", "uk.com", "us.com")
# Free website / app hosts: anyone can make name.<host> in minutes, so the real "domain" is the full subdomain.
FREE_HOSTS = ("vercel.app", "netlify.app", "github.io", "gitlab.io", "pages.dev", "workers.dev", "web.app",
              "firebaseapp.com", "herokuapp.com", "glitch.me", "repl.co", "replit.app", "replit.dev", "onrender.com",
              "fly.dev", "surge.sh", "ngrok.io", "ngrok-free.app", "ngrok.app", "trycloudflare.com", "wixsite.com",
              "weebly.com", "blogspot.com", "wordpress.com", "webflow.io", "framer.website", "framer.app", "carrd.co",
              "godaddysites.com", "square.site", "mystrikingly.com", "gitbook.io", "notion.site", "azurewebsites.net",
              "cloudfront.net", "s3.amazonaws.com", "appspot.com", "000webhostapp.com", "netlify.com", "telegra.ph",
              "sites.google.com", "myshopify.com", "bubbleapps.io", "softr.app", "glide.page", "tilda.ws",
              "site123.me", "jimdosite.com", "webnode.page", "ipfs.io", "dweb.link", "fleek.co", "on-fleek.app",
              "4everland.app", "pinata.cloud", "lovable.app", "bolt.host", "base44.app")
# Common lookalike letters (Cyrillic / Greek / Latin variants and digits) -> the Latin letter they imitate.
CONFUSABLE = {"а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "у": "y", "х": "x",
              "і": "i", "ј": "j", "ѕ": "s", "ԁ": "d", "ɡ": "g", "ո": "n", "ν": "v",
              "ο": "o", "α": "a", "κ": "k", "ρ": "p", "τ": "t", "ι": "i", "т": "t",
              "к": "k", "м": "m", "н": "h", "в": "b", "ґ": "r", "һ": "h", "ı": "i",
              "ɑ": "a", "ǃ": "!", "ɩ": "i", "ʏ": "y", "ɴ": "n", "ᴏ": "o"}
HOMOGLYPH_ASCII = (("rn", "m"), ("vv", "w"), ("0", "o"), ("1", "l"), ("3", "e"), ("5", "s"), ("4", "a"), ("7", "t"),
                   ("8", "b"), ("9", "g"), ("cl", "d"))
BAD_TLDS = ("top", "xyz", "icu", "cyou", "vip", "shop", "online", "site", "live", "click", "buzz", "cc", "pro",
            "fun", "app", "store", "monster", "sbs", "bond", "cfd")

_CB_RE = re.compile(r"^plchk:(home|go|regmenu|q:(\d{1,2}):([ynu]{0,15})|r:([ynu]{15})|p:([ynu]{15})"
                    r"|g:([ynu]{15})|c:(ca|us|uk|au|eu|other):([ynu]{15})?|cc:(ca|us|uk|au|eu|other))$")


def _bot_module():
    m = sys.modules.get("bot")
    if m is not None and hasattr(m, "log"):
        return m
    m = sys.modules.get("__main__")
    if m is not None and hasattr(m, "log") and hasattr(m, "process") and hasattr(m, "CHAT_ID"):
        return m
    return None


_lock = threading.RLock()
_last_tap = {}
_group_user_hits = {}
_group_chat_hits = {}


# ---------- config ----------
def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            top = json.load(f)
        section = top.get("platform_check") if isinstance(top, dict) else None
        if isinstance(section, dict):
            c.update(section)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("platform_check config read failed: %s\n" % type(e).__name__)
    for k in ("group_user_cooldown_seconds", "group_chat_cooldown_seconds", "group_delete_seconds"):
        try:
            c[k] = min(3600.0, max(0.0, float(c.get(k, DEFAULTS[k]))))
        except (TypeError, ValueError):
            c[k] = float(DEFAULTS[k])
    return c


def mode():
    m = str(cfg().get("mode", "off")).lower()
    return m if m in ("off", "admins", "public") else "off"


def is_on():
    return mode() == "public"


def handles(cmd):
    return cmd in COMMANDS and mode() in ("admins", "public")


def allowed(B, frm):
    m = mode()
    if m == "public":
        return True
    if m == "admins":
        try:
            return bool(B.is_privileged({"from": frm or {}}))
        except Exception:  # noqa: BLE001
            return False
    return False


def prompt_text():
    return ICON + " " + NAME + ": tap /platformcheck to start."


def redact_for_log(text):
    s = str(text or "").strip()
    m = re.match(r"(?i)^/(platformcheck|legitcheck)(?:@\w+)?(?![A-Za-z0-9_])(.*)$", s, re.S)
    if m and m.group(2).strip():
        return "/" + m.group(1).lower() + " [input not logged]"
    return None


def mod_input_ok(rest):
    return False


# ---------- scoring ----------
def flags_hit(ans):
    """ans: 15 chars, [0] = already sent money, [1..] = the flags. Returns (yes flags, not-sure flags)."""
    yes = [f for i, f in enumerate(FLAGS) if ans[i + 1] == "y"]
    unsure = [f for i, f in enumerate(FLAGS) if ans[i + 1] == "u"]
    return yes, unsure


def risk(ans):
    yes, unsure = flags_hit(ans)
    pts = sum(f[1] for f in yes) + 0.5 * sum(f[1] for f in unsure)
    return int(round(100.0 * pts / TOTAL_W))


def verdict(ans):
    """('red'|'orange'|'yellow'|'green', title, line)."""
    yes, unsure = flags_hit(ans)
    r = risk(ans)
    ids = {f[0] for f in yes}
    # M1: classic pig-butchering combos match a known scam pattern even without a 'critical' answer.
    combo = ("met_online" in ids and ids & {"app_link", "pay_wallet", "small_win", "not_registered", "pressure",
                                            "secrecy", "chat_support"}) or \
        ("app_link" in ids and "pay_wallet" in ids) or ("small_win" in ids and "pressure" in ids)
    if any(f[2] for f in yes) or combo:
        return ("red", "\U0001F534 This matches a known scam pattern",
                "At least one answer is something real platforms never do. Treat it as a scam: don't send more.")
    if r >= 15 or len(yes) >= 3 or any(f[2] for f in unsure):
        return ("orange", "\U0001F7E0 High risk",
                "Several classic scam signs. Don't send more until you've checked registration and talked to someone "
                "you trust offline.")
    if r >= 6 or yes:
        return ("yellow", "\U0001F7E1 Be careful",
                "Some warning signs. Check the registration links below before you send anything.")
    return ("green", "\U0001F7E2 Few warning signs",
            "Nothing obvious from your answers. That's not a guarantee: check it's registered where you live, and "
            "find the app yourself in the official store.")


# ---------- website name check (offline) ----------
def _lev(a, b, cap=3):
    if abs(len(a) - len(b)) > cap:
        return cap + 1
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb_ in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb_)))
        prev = cur
    return prev[-1]


def parse_host(text):
    """Host from a pasted name or link, lower-case, without port / path / credentials. None if not domain-like."""
    return _parse(text)[0]


def _parse(text):
    """(host or None, the text hidden before an '@' in the address, or '')."""
    s = str(text or "").strip().split()[0] if str(text or "").strip() else ""
    # H1: browsers treat "\" like "/" and decode %40 / %5C / %2F, so do the same BEFORE finding the host:
    # https://evil.xyz\@coinbase.com really goes to evil.xyz.
    for _ in range(3):   # double-encoded tricks (%255C)
        s2 = re.sub(r"%25", "%", s)
        s2 = re.sub(r"%40", "@", s2, flags=re.I)
        s2 = re.sub(r"%5c", lambda _m: "\\", s2, flags=re.I)
        s2 = re.sub(r"%2f", "/", s2, flags=re.I)
        s2 = re.sub(r"%3a", ":", s2, flags=re.I)
        s2 = re.sub(r"%2e", ".", s2, flags=re.I)
        if s2 == s:
            break
        s = s2
    s = s.replace("\\", "/")
    s = re.sub(r"^[a-z][a-z0-9+.-]*:/*", "", s, flags=re.I) if re.match(r"^[a-z][a-z0-9+.-]*:/", s, re.I) else s
    s = s.lstrip("/")
    s = s.split("/")[0].split("?")[0].split("#")[0]
    at = ""
    if "@" in s:
        at, s = s.rsplit("@", 1)
        at = at.lower() or "@"
    s = s.split(":")[0].strip(".").lower()
    s = s.replace("\u3002", ".").replace("\uff0e", ".").replace("\uff61", ".")
    if not s or "." not in s or len(s) > 253:
        return None, at
    if not all(re.fullmatch(r"[^\s.]{1,63}", lab) for lab in s.split(".")):
        return None, at
    return s, at


def free_host(host):
    """The free-hosting suffix the host sits on (like 'vercel.app'), or None."""
    for fh in FREE_HOSTS:
        if host == fh or host.endswith("." + fh):
            return fh
    return None


def registrable(host):
    """The part of the name someone actually registers: example.com, example.co.uk, example.gov.au, or for free
    hosts the whole 'name.vercel.app' (anyone can make one, so 'vercel.app' alone says nothing)."""
    labels = host.split(".")
    fh = free_host(host)
    if fh:
        n = fh.count(".") + 1
        return ".".join(labels[-(n + 1):]) if len(labels) > n else host
    if len(labels) >= 3 and ".".join(labels[-2:]) in TWO_LEVEL:
        return ".".join(labels[-3:])
    return ".".join(labels[-2:])


def tokens(host):
    """Whole words in a host name (M3: bait words match whole tokens only, not 'pro' inside 'proton')."""
    return [t for t in re.split(r"[^a-z0-9]+", host.lower()) if t]


def _split_brand(tok):
    """For a token that contains a brand (like 'coinbasesupport'), the brand and the leftover pieces."""
    for b in OFFICIAL:
        needle = "cryptocom" if b == "crypto" else b
        if len(needle) >= 3 and needle in tok and tok != needle:
            left, _sep, right = tok.partition(needle)
            return b, [x for x in (left, right) if x]
    return None, []


def bait_words(host):
    toks = tokens(host)
    out = [t for t in toks if t in SCAM_WORDS]
    for t in toks:
        _b, rest = _split_brand(t)
        out += [x for x in rest if x in SCAM_WORDS]
        for x in rest:     # 'coinbasesecurelogin' -> 'securelogin' -> secure + login
            out += [w for w in SCAM_WORDS if len(w) >= 4 and x.startswith(w) and x[len(w):] in SCAM_WORDS + ("",)]
    seen = []
    for w in out:
        if w not in seen:
            seen.append(w)
    return seen


def _brand_in(host, b):
    """Is brand b used in the host name? Distinctive brands: anywhere. 'crypto' (an everyday word): only as
    'crypto.com' / 'cryptocom' style, not inside cryptocompare."""
    toks = tokens(host)
    if b == "crypto":
        for i, t in enumerate(toks):
            if t == "cryptocom" or (t == "crypto" and i + 1 < len(toks) and toks[i + 1] == "com" and i + 2 < len(toks)):
                return True
            if t.startswith("cryptocom") or t.endswith("cryptocom"):
                rest = t.replace("cryptocom", "", 1)
                if rest in SCAM_WORDS or rest.isdigit():
                    return True
        return False
    full = "".join(toks)
    return b in full


def _typo_kind(core, b):
    """How 'core' imitates brand b: 'homoglyph', 'swap', 'double', or 'other' (a plain one/two letter change)."""
    norm = core
    for a, z in HOMOGLYPH_ASCII:
        norm = norm.replace(a, z)
    if norm == b and core != b:
        return "homoglyph"
    if len(core) == len(b):
        diff = [i for i in range(len(b)) if core[i] != b[i]]
        if len(diff) == 2 and diff[1] == diff[0] + 1 and core[diff[0]] == b[diff[1]] and core[diff[1]] == b[diff[0]]:
            return "swap"
    if len(core) == len(b) + 1:
        for i in range(1, len(core)):
            if core[i] == core[i - 1] and core[:i] + core[i + 1:] == b:
                return "double"
    if len(core) + 1 == len(b):
        for i in range(1, len(b)):
            if b[i] == b[i - 1] and b[:i] + b[i + 1:] == core:
                return "double"
    return "other"


def _scripts(label):
    out = set()
    for ch in label:
        if ch.isdigit() or ch == "-":
            continue
        try:
            sc = unicodedata.name(ch).split()[0]
            out.add("CJK" if sc in ("CJK", "HIRAGANA", "KATAKANA", "IDEOGRAPHIC", "HANGUL") else sc)
        except ValueError:
            out.add("UNKNOWN")
    return out


def _skeleton(host):
    s = "".join(CONFUSABLE.get(ch, ch) for ch in host)
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")


def check_site(text):
    """Return dict(host, reg, official, brand, issues[list of str], level 'ok'|'warn'|'bad'|'unknown', note)."""
    host, at_trick = _parse(text)
    if host is None:
        return None
    issues = []
    note = None
    at_msg = ("The link hides text before an '@'. Browsers ignore everything before the '@', so the real site is %s. "
              "Scammers use this to make a link look like a different site." % host) if at_trick else None
    non_ascii = any(ord(ch) > 127 for ch in host)
    homograph = False
    if non_ascii:
        try:
            host_ascii = host.encode("idna").decode("ascii")
        except Exception:  # noqa: BLE001
            host_ascii = unicodedata.normalize("NFKD", host).encode("ascii", "ignore").decode("ascii") or host
    else:
        host_ascii = host
    if not non_ascii and "xn--" in host_ascii:
        try:
            host = host_ascii.encode("ascii").decode("idna")
            non_ascii = any(ord(ch) > 127 for ch in host)
        except Exception:  # noqa: BLE001
            issues.append("It's a punycode (xn--) name that doesn't decode cleanly, which often hides lookalike "
                          "letters.")
            homograph = True
    if non_ascii:
        # L5: non-Latin letters are normal for sites in other languages. It's only a trick when the name mixes
        # scripts in one word, or looks like a well-known brand once lookalike letters are swapped for Latin ones.
        skel = _skeleton(host)
        mixed = any(len(_scripts(lab) - {"UNKNOWN"}) > 1 for lab in host.split(".") if any(ord(c) > 127 for c in lab))
        skel_reg = registrable(skel) if skel and "." in skel else ""
        skel_brand = next((v[0] for b, v in OFFICIAL.items() if len(b) >= 4 and b != "crypto"
                           and b in re.sub(r"[^a-z0-9]", "", skel)), None)
        skel_core = re.sub(r"[^a-z0-9]", "", (skel_reg or skel).split(".")[0])
        if not skel_brand:
            skel_brand = next((v[0] for b, v in OFFICIAL.items() if len(b) >= 5 and b not in GENERIC_BRANDS
                               and 0 < _lev(skel_core, b, 2) <= (1 if len(b) < 8 else 2)), None)
        if skel_reg in OFFICIAL_DOMAINS or skel_brand:
            homograph = True
            issues.append("It uses lookalike non-Latin letters to imitate %s. That's a homograph trick: the real site "
                          "only uses normal letters." % (OFFICIAL_DOMAINS.get(skel_reg) or skel_brand))
        elif mixed:
            homograph = True
            issues.append("It mixes letters from different alphabets in one word, a common homograph trick.")
        else:
            note = ("It uses non-Latin letters. That's normal for sites in other languages, but check the address "
                    "carefully and confirm the company is registered where you live.")
    reg = registrable(host_ascii)
    fh = free_host(host_ascii)
    if reg in OFFICIAL_DOMAINS and not non_ascii and not homograph and not at_trick:
        return {"host": host_ascii, "reg": reg, "official": OFFICIAL_DOMAINS[reg], "brand": None, "issues": [],
                "level": "ok", "note": None}
    label_host = host_ascii if not non_ascii else _skeleton(host)
    toks = tokens(label_host)
    core = re.sub(r"[^a-z0-9]", "", reg.split(".")[0])
    baits = bait_words(label_host)
    tld = reg.rsplit(".", 1)[-1]
    cheap = tld in BAD_TLDS
    brand = None
    if at_trick and reg not in OFFICIAL_DOMAINS:
        hidden = re.sub(r"[^a-z0-9]", "", at_trick)
        for b, (disp, _doms) in OFFICIAL.items():
            if len(b) >= 4 and b != "crypto" and b in hidden:
                brand = disp
                issues.append("It puts '%s' before the '@' to look like %s, but it really opens %s." % (b, disp, host))
                break
    if brand is None and not homograph and reg not in OFFICIAL_DOMAINS:
        raw = str(text or "").lower()
        for d, disp in OFFICIAL_DOMAINS.items():
            if re.search(r"(?<![a-z0-9-])" + re.escape(d) + r"(?![a-z0-9-])", raw) and d not in host_ascii:
                brand = disp
                issues.append("It mentions %s later in the link to look official, but it really opens %s." % (d, host))
                break
    if not homograph and brand is None and reg not in OFFICIAL_DOMAINS:
        for b, (disp, _doms) in OFFICIAL.items():
            if b in GENERIC_BRANDS and not baits:
                continue
            if len(b) >= 3 and _brand_in(label_host, b):
                brand = disp
                issues.append("It contains '%s' but it is NOT %s's official site (%s)." % (b, disp, ", ".join(_doms)))
                break
    if brand is None and not homograph and reg not in OFFICIAL_DOMAINS:
        for b, (disp, _doms) in OFFICIAL.items():
            if b in ("crypto", "jupiter", "newton", "gemini", "uphold", "exodus"):
                continue   # everyday words (jupyter, newtons...) would give false alarms
            if len(b) < 5:
                continue
            for cand in [core] + toks:
                d = _lev(cand, b, 2)
                if not (0 < d <= (1 if len(b) < 7 else 2)):
                    continue
                kind = _typo_kind(cand, b)
                # M2: a plain one-letter change hits real words (finance/binance, radium/raydium, trevor/trezor),
                # so it only counts as a typosquat with another sign: a typo trick, a bait word or a cheap ending.
                if kind != "other" or baits or cheap or fh or (len(b) >= 8 and d == 1):
                    brand = disp
                    issues.append("'%s' is one or two letters away from %s (%s). That's a typosquat trick."
                                  % (reg, disp, ", ".join(_doms)))
                elif note is None:
                    note = ("The name is close to %s. If you meant %s, its only official site is %s."
                            % (disp, disp, ", ".join(_doms)))
                break
            if brand:
                break
    if at_msg:
        issues.append(at_msg)
    words = [w for w in baits if not (brand and w in re.sub(r"[^a-z]", "", brand.lower()))]
    if words:
        issues.append("It uses bait words often seen on fake sites: %s." % ", ".join(words[:4]))
    if fh:
        issues.append("It's on a free hosting service (%s): anyone can make one in minutes and no real exchange "
                      "or wallet runs its site there." % fh)
    if host_ascii.count(".") >= 3 and not fh:
        issues.append("It has many dots, which can bury the real domain at the end.")
    if cheap:
        issues.append("Its ending (.%s) is cheap and common on scam sites." % tld)
    if reg in OFFICIAL_DOMAINS and at_trick and not brand and not homograph:
        level = "warn"
        note = "The site after the '@' is %s's official domain, but real messages from them don't use '@' links. " \
               "Type the address yourself." % OFFICIAL_DOMAINS[reg]
    elif brand or homograph:
        level = "bad"
    elif issues:
        level = "warn"
    elif note and non_ascii:
        level = "warn"
    else:
        level = "unknown"
    return {"host": host_ascii, "reg": reg, "official": None, "brand": brand, "issues": issues, "level": level,
            "note": note}


def site_text(res):
    if res is None:
        return (ICON + " That doesn't look like a website name. Try: /platformcheck example-trade.com\n\n"
                "Or tap /platformcheck on its own for the red-flag check.")
    lines = [ICON + " Website check: %s" % res["reg"], ""]
    if res["level"] == "ok":
        lines += ["\u2705 This is the official domain of %s." % res["official"],
                  "Still: type it yourself or use a bookmark, and make sure the address bar shows exactly %s "
                  "(anything before it must end with a dot, like www.%s)." % (res["reg"], res["reg"]),
                  "A real site can still be misused by a scammer 'coaching' you. Run the red-flag check: /platformcheck"]
    else:
        head = {"bad": "\U0001F534 Looks like a FAKE / lookalike site.",
                "warn": ("\U0001F7E0 Warning signs in the name." if res["issues"] else
                         "\U0001F7E1 Check this one carefully."),
                "unknown": "\u2753 Not one of the well-known platforms I know."}[res["level"]]
        lines.append(head)
        lines += ["\u2022 " + i for i in res["issues"]]
        if res.get("note"):
            lines.append("\u2139\uFE0F " + res["note"])
        if res["level"] == "unknown":
            lines.append("That alone doesn't make it a scam, but check that it's registered where you live before "
                         "sending money.")
        lines += ["", "Next steps:", "1. /linkxray %s checks the domain age and redirects." % res["reg"],
                  "2. /platformcheck on its own runs the red-flag questions.",
                  "3. Find the company on your regulator's register (button in /platformcheck > Check registration)."]
    lines += ["", FOOTER]
    return "\n".join(lines)


# ---------- screens ----------
def deep_link():
    return "https://t.me/%s?start=%s" % (BOT_USERNAME, KEY)


def _btn(text, data):
    return {"text": text, "callback_data": CALLBACK_PREFIX + data}


def home_screen(first_name=None):
    lines = [ICON + " " + NAME, "",
             "Someone told you to use a trading site, app or 'investment platform'? Fake platforms show big fake "
             "profits, then ask for a fee or 'tax' to withdraw. This check takes about 2 minutes.", "",
             "\U0001F50E Red-flag check: %d quick questions, then a verdict and a plan." % NQ,
             "\U0001F3DB\uFE0F Check registration: official regulator lists by country.",
             "\U0001F310 Website check: type /platformcheck followed by the site name, like /platformcheck "
             "coinbase-pro-trade.com", "",
             "\U0001F512 Private: nothing you tap is saved. Never type a recovery phrase or password here.", "", FOOTER]
    rows = [[_btn("\U0001F50E Start the red-flag check", "go")],
            [_btn("\U0001F3DB\uFE0F Check registration", "regmenu")]]
    return "\n".join(lines), {"inline_keyboard": rows}


def question_screen(k, ans):
    """k = 0..NQ-1, ans = answers so far (len k)."""
    rows = []
    if k == 0:
        lines = [ICON + " Question 1 of %d" % NQ, "",
                 "Have you already sent money or crypto to this platform (or to someone for it)?", "",
                 "This only changes the plan at the end. No judging, these scams fool smart people every day."]
        rows.append([_btn("\u2705 Yes", "q:1:y"), _btn("\u274C No", "q:1:n")])
    else:
        fid, _w, _c, q, why = FLAGS[k - 1]
        lines = [ICON + " Question %d of %d" % (k + 1, NQ), "", q, "", "\U0001F4A1 " + why]
        rows.append([_btn("\u2705 Yes", "q:%d:%sy" % (k + 1, ans)), _btn("\u274C No", "q:%d:%sn" % (k + 1, ans))])
        rows.append([_btn("\U0001F914 Not sure", "q:%d:%su" % (k + 1, ans))])
        rows.append([_btn("\u2B05\uFE0F Back", "q:%d:%s" % (k - 1, ans[:k - 1])), _btn("\u274C Stop", "home")])
    return "\n".join(lines), {"inline_keyboard": rows}


FIRSTAID_LINE = ("\U0001F198 If you shared your phrase, connected your wallet or let them control your screen: open "
                 "/firstaid NOW.")


def danger(ans):
    """H2: True when the wallet itself may be at risk (recovery phrase / wallet 'validation' or remote access answered
    Yes or Not sure), whatever the money question said."""
    return any(ans[FLAG_IDS.index(f) + 1] in ("y", "u") for f in ("seed_ask", "remote"))


def result_screen(ans):
    lvl, title, line = verdict(ans)
    yes, unsure = flags_hit(ans)
    lines = [ICON + " Result", ""]
    if danger(ans):
        lines += [FIRSTAID_LINE, ""]
    lines += [title, line, "", "Risk score: %d/100" % risk(ans)]
    if yes:
        lines += ["", "\U0001F6A9 Red flags you said Yes to:"]
        crit = sorted(yes, key=lambda f: (not f[2], -f[1]))
        for f in crit:
            lines.append("\u2022 %s%s" % ("\u203C\uFE0F " if f[2] else "", f[4]))
    if unsure:
        lines += ["", "\U0001F914 Worth checking (you weren't sure): %d. Tap 'Check registration' and ask the platform "
                  "for its legal company name and license number." % len(unsure)]
    if lvl in ("red", "orange") and ans[0] == "y":
        lines += ["", "\u26A0\uFE0F You've already sent money: open 'What to do now' first. Do NOT pay any withdrawal "
                  "fee or tax."]
    lines += ["", FOOTER]
    rows = [[_btn("\U0001F6DF What to do now", "p:" + ans)],
            [_btn("\U0001F3DB\uFE0F Check registration", "g:" + ans)],
            [_btn("\U0001F501 Check another platform", "go"), _btn("\U0001F3E0 Menu", "home")]]
    return "\n".join(lines), {"inline_keyboard": rows}


def plan_screen(ans):
    lvl, title, _l = verdict(ans)
    sent = ans[0] == "y"
    lines = [ICON + " What to do now", title, ""]
    if danger(ans):
        lines += [FIRSTAID_LINE, ""]
    if sent and lvl in ("red", "orange"):
        steps = [
            "Stop. Don't send another cent, not for fees, taxes, 'unfreezing', VIP levels or 'last chance' offers. "
            "The balance on screen is fake.",
            "Don't argue or tell them you know. Quietly save evidence: screenshots of chats, the website and app "
            "name, your deposit receipts, and every wallet address and transaction ID.",
            "Call your bank or card company now (number on the back of your card) and say it's investment fraud. "
            "Fast reports sometimes stop transfers. If you bought crypto on an exchange, contact its support "
            "from inside the official app.",
            "If you shared a recovery phrase, installed a remote-access app or 'connected' your wallet: open "
            "/firstaid right away.",
            "Report it to the police and your national fraud centre (tap 'Check registration' for your country's "
            "report links).",
            "\U0001F6A8 Beware of 'recovery' services, 'blockchain lawyers' or 'hackers' who promise to get the money "
            "back for a fee. They are the same scammers coming back. Nobody can reverse a blockchain transfer.",
            "Talk to someone you trust. Losing money this way is not your fault; these are professional crime groups.",
        ]
    elif lvl in ("red", "orange"):
        steps = [
            "Stop here. Don't deposit, don't pay any fee, and don't install anything else they send you.",
            "Don't argue or tell them you know. Quietly save evidence: screenshots of chats, the website and app name, "
            "and any wallet addresses they gave you.",
            "If you installed a remote-access app, uninstall it and change your exchange and email passwords from "
            "another device.",
            "Report it to your national fraud centre (tap 'Check registration' for your country's report links).",
            "\U0001F6A8 Beware of anyone who later offers to 'recover' money for a fee. They are the same scammers.",
            "Block the person who suggested it. If it's someone you've only met online, see /romancescam and /taskscam.",
        ]
    elif sent:
        steps = [
            "Hold off on any new deposits until you've checked the platform is registered where you live.",
            "Try a small withdrawal to your own exchange or wallet. A real platform lets you withdraw without paying "
            "a fee up front.",
            "Save your deposit receipts and the platform's legal name and license number.",
            "Any 'Yes' or 'Not sure' in the result is worth checking before you send more. Go 'Back to result' to "
            "read why each one matters, or ask an admin in the group (never in DMs).",
        ]
    else:
        steps = [
            "Don't send anything yet. Real opportunities don't disappear in an hour.",
            "Find the company on your regulator's register (tap 'Check registration'). No registration where you "
            "live = no deposit.",
            "Search the platform name plus the word 'scam', and check the domain with /linkxray.",
            "Only install apps you find yourself in the official App Store or Google Play.",
            "Never send crypto to an address someone gives you in a chat to 'fund your account'.",
            "If the person who suggested it is someone you've only met online, that's the biggest red flag of all. "
            "See /romancescam and /taskscam.",
        ]
    lines += ["%d. %s" % (i, s) for i, s in enumerate(steps, 1)]
    lines += ["", FOOTER]
    rows = [[_btn("\U0001F3DB\uFE0F Check registration & report", "g:" + ans)],
            [_btn("\u2B05\uFE0F Back to result", "r:" + ans), _btn("\U0001F3E0 Menu", "home")]]
    return "\n".join(lines), {"inline_keyboard": rows}


def reg_menu_screen(ans=None):
    lines = [ICON + " Check registration", "",
             "Pick where you live. You'll get the official register and warning lists as buttons.",
             "Search the platform's LEGAL company name, not just its brand. Not listed = don't deposit."]
    rows = []
    row = []
    for cid, label, _links in COUNTRIES:
        row.append(_btn(label, ("c:%s:%s" % (cid, ans)) if ans else ("cc:%s" % cid)))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([_btn("\u2B05\uFE0F Back to result", "r:" + ans)] if ans else [_btn("\U0001F3E0 Menu", "home")])
    return "\n".join(lines), {"inline_keyboard": rows}


def country_screen(cid, ans=None):
    _c, label, links = COUNTRY_BY_ID[cid]
    lines = [ICON + " " + label, "", "Official sites (tap to open):"]
    lines += ["\u2022 " + t for t, _u in links]
    lines += ["", "Tips:", "\u2022 Type the company's exact legal name. Scam sites copy real company names, so also "
              "check that the website on the register matches the site you're using.",
              "\u2022 A license from another country usually doesn't allow them to serve you.",
              "\u2022 On a warning list = scam. Not on the register = don't deposit.", "", FOOTER]
    rows = [[{"text": t, "url": u}] for t, u in links]
    rows.append([_btn("\u2B05\uFE0F Countries", ("g:" + ans) if ans else "regmenu")])
    return "\n".join(lines), {"inline_keyboard": rows}


# ---------- Telegram helpers ----------
def _answer_cb(B, cb, text=None):
    try:
        p = {"callback_query_id": cb.get("id")}
        if text:
            p["text"] = text
        B.act("answerCallbackQuery", "platformcheck_tap", **p)
    except Exception:  # noqa: BLE001
        sys.stderr.write("platform_check: could not answer tap\n")


def _show(B, cb, text, markup, why):
    msg = cb.get("message") or {}
    chat_id = (msg.get("chat") or {}).get("id")
    mid = msg.get("message_id")
    if chat_id is not None and mid is not None:
        try:
            res = B.act("editMessageText", why, chat_id=chat_id, message_id=int(mid), text=text, reply_markup=markup,
                        link_preview_options={"is_disabled": True})
            if res and (res.get("ok") or "not modified" in str(res.get("description") or "").lower()):
                return res
        except Exception:  # noqa: BLE001
            sys.stderr.write("platform_check: edit failed, sending new\n")
    uid = (cb.get("from") or {}).get("id")
    return B.send(text, why, chat_id=chat_id if chat_id is not None else uid, reply_markup=markup)


def _trim(d, cap=5000):
    if len(d) > cap:
        for k in sorted(d, key=lambda x: d[x][1] if isinstance(d[x], tuple) else d[x])[:cap // 2]:
            d.pop(k, None)


def _too_fast(uid, data):
    now = time.monotonic()
    with _lock:
        last = _last_tap.get(uid)
        _last_tap[uid] = (data, now)
        _trim(_last_tap)
    return bool(last and last[0] == data and now - last[1] < TAP_GAP_SECONDS)


def _looks_like_url(s):
    """L6: one pasted link or domain (no spaces) is never a seed phrase; a long phishing URL must not be refused."""
    if not s or any(ch.isspace() for ch in s):
        return False
    if re.match(r"^(https?|ftp)://", s, re.I) or re.match(r"^www\.", s, re.I):
        return parse_host(s) is not None
    return parse_host(s) is not None and bool(re.search(r"\.[a-z]{2,24}(?:[/:?#]|$)", s, re.I))


def _secret(rest):
    s = str(rest or "").strip()
    if not s:
        return False
    if _looks_like_url(s):
        return False
    try:
        import bip39_ratio
        if bip39_ratio.pasted_secret(s, "platform_check"):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("platform_check secret check failed: %s\n" % type(e).__name__)
        try:
            import dm_secret_guard
            if dm_secret_guard._strict_secret(s):
                return True
        except Exception:  # noqa: BLE001
            return len(s.split()) >= 12 or len(s) >= 64   # fail closed
    try:
        import guided_tools
        return bool(guided_tools._secret(s))
    except Exception:  # noqa: BLE001
        return False


_pasted_secret = _secret


def run_secret_refusal(B, msg, private):
    try:
        import guided_base as GB
        GB.delete(B, msg, private, "platformcheck_secret_paste")
        GB.send(B, msg, "\U0001F6D1 STOP. That looks like a seed phrase or private key. I deleted it if I could. Never "
                "share it with anyone, not even a bot or a 'platform'. If a platform asked you for it, it's a scam: "
                "open /firstaid now.", private, "platformcheck_secret_warning")
    except Exception as e:  # noqa: BLE001
        B.log("platformcheck_error", error=type(e).__name__)
    B.log("platformcheck_secret_refused", private=private)
    return True


def group_cooldown_hit(chat_id, uid, now=None):
    c = cfg()
    now = time.monotonic() if now is None else now
    with _lock:
        lu = _group_user_hits.get((chat_id, uid))
        lc = _group_chat_hits.get(chat_id)
        if lu is not None and now - lu < c["group_user_cooldown_seconds"]:
            return True
        if lc is not None and now - lc < c["group_chat_cooldown_seconds"]:
            return True
        _group_user_hits[(chat_id, uid)] = now
        _group_chat_hits[chat_id] = now
        _trim(_group_user_hits)
        _trim(_group_chat_hits)
    return False


def _schedule_group_delete(B, chat_id, message_id, seconds):
    if not seconds or chat_id is None or not message_id:
        return None
    b = _bot_module()
    if b is not None and hasattr(b, "schedule_delete") and str(chat_id) == str(getattr(b, "CHAT_ID", None)):
        try:
            b.schedule_delete(int(message_id), float(seconds))
            return "pending_deletes"
        except Exception:  # noqa: BLE001
            sys.stderr.write("platform_check: could not queue group button delete, using timer\n")

    def _del():
        try:
            B.act("deleteMessage", "platformcheck_group_button_expired", chat_id=chat_id, message_id=int(message_id))
        except Exception:  # noqa: BLE001
            sys.stderr.write("platform_check: could not delete group button\n")
    t = threading.Timer(float(seconds), _del)
    t.daemon = True
    t.start()
    return t


# ---------- entry points ----------
def run(B, msg, rest, private):
    """/platformcheck [site], /start platformcheck or the menu button. Group: one button that opens the private chat."""
    frm = msg.get("from") or {}
    if not allowed(B, frm):
        return False
    if rest and _secret(rest):
        return run_secret_refusal(B, msg, private)
    if not private:
        chat_id = (msg.get("chat") or {}).get("id")
        if chat_id is None:
            chat_id = getattr(B, "CHAT_ID", None) or "group"
        if group_cooldown_hit(chat_id, frm.get("id")):
            B.log("platformcheck_group_cooldown")
            return True
        markup = {"inline_keyboard": [[{"text": ICON + " Open Is This Platform Legit?", "url": deep_link()}]]}
        try:
            import guided_base as GB
            res = GB.send(B, msg, ICON + " " + NAME + " runs in a private chat with me, so your answers stay private. "
                          "Tap below to check a trading site, app or 'investment platform'.", False,
                          "command:/platformcheck:group", markup=markup)
            mid = ((res or {}).get("result") or {}).get("message_id") if isinstance(res, dict) else None
            _schedule_group_delete(B, chat_id if chat_id != "group" else None, mid, cfg()["group_delete_seconds"])
        except Exception as e:  # noqa: BLE001
            B.log("platformcheck_error", error=type(e).__name__)
        return True
    uid = frm.get("id")
    if not uid:
        return False
    chat = (msg.get("chat") or {}).get("id") or uid
    arg = str(rest or "").strip()
    if arg and arg.lower() not in (KEY,):
        res = check_site(arg)
        B.log("platformcheck_site", level=(res or {}).get("level", "invalid"))
        B.send(site_text(res), "private:/platformcheck:site", chat_id=chat,
               reply_markup={"inline_keyboard": [[_btn("\U0001F50E Run the red-flag check", "go")]]})
        return True
    text, kb = home_screen(frm.get("first_name"))
    B.send(text, "private:/platformcheck", chat_id=chat, reply_markup=kb)
    return True


def on_callback(B, cb):
    data = str(cb.get("data") or "")
    frm = cb.get("from") or {}
    uid = frm.get("id")
    m = _CB_RE.match(data)
    if not m or not uid:
        _answer_cb(B, cb, "That button has expired. Type /platformcheck.")
        return True
    if not allowed(B, frm):
        _answer_cb(B, cb, "This check is switched off right now.")
        return True
    msg = cb.get("message") or {}
    if (msg.get("chat") or {}).get("type") != "private":
        try:
            B.act("answerCallbackQuery", "platformcheck_open_private", callback_query_id=cb.get("id"), url=deep_link())
        except Exception:  # noqa: BLE001
            sys.stderr.write("platform_check: could not answer tap\n")
        return True
    if _too_fast(uid, data):
        _answer_cb(B, cb)
        return True
    try:
        return _handle(B, cb, m, frm)
    except Exception as e:  # noqa: BLE001
        B.log("platformcheck_error", error=type(e).__name__)
        _answer_cb(B, cb, "Something went wrong. Please try /platformcheck again.")
        return True


def _handle(B, cb, m, frm):
    act = m.group(1)
    if act == "home":
        _answer_cb(B, cb)
        text, kb = home_screen(frm.get("first_name"))
        _show(B, cb, text, kb, "platformcheck:home")
        return True
    if act == "go":
        _answer_cb(B, cb)
        text, kb = question_screen(0, "")
        _show(B, cb, text, kb, "platformcheck:question")
        return True
    if act == "regmenu":
        _answer_cb(B, cb)
        text, kb = reg_menu_screen()
        _show(B, cb, text, kb, "platformcheck:regmenu")
        return True
    if act.startswith("q:"):
        k, ans = int(m.group(2)), m.group(3)
        if len(ans) != k or k > NQ or (k >= 1 and ans[0] not in "yn"):
            _answer_cb(B, cb, "That button has expired. Type /platformcheck.")
            return True
        _answer_cb(B, cb)
        if k == NQ:
            B.log("platformcheck_result", level=verdict(ans)[0], flags=len(flags_hit(ans)[0]))
            text, kb = result_screen(ans)
            _show(B, cb, text, kb, "platformcheck:result")
            return True
        text, kb = question_screen(k, ans)
        _show(B, cb, text, kb, "platformcheck:question")
        return True
    if act.startswith(("r:", "p:", "g:", "c:")):
        ans = m.group(4) or m.group(5) or m.group(6) or m.group(8)
        if act.startswith("c:") and ans is None:
            ans = ""
        if ans and ans[0] not in "yn":
            _answer_cb(B, cb, "That button has expired. Type /platformcheck.")
            return True
        _answer_cb(B, cb)
        if act.startswith("r:"):
            text, kb = result_screen(ans)
        elif act.startswith("p:"):
            text, kb = plan_screen(ans)
        elif act.startswith("g:"):
            text, kb = reg_menu_screen(ans)
        else:
            text, kb = country_screen(m.group(7), ans or None)
        _show(B, cb, text, kb, "platformcheck:" + act[0])
        return True
    if act.startswith("cc:"):
        _answer_cb(B, cb)
        text, kb = country_screen(m.group(9))
        _show(B, cb, text, kb, "platformcheck:country")
        return True
    _answer_cb(B, cb)
    return True


on_menu_callback = on_callback
