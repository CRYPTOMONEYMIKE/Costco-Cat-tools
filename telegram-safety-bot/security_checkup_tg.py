#!/usr/bin/env python3
"""/checkup (alias /securitycheckup) Security Checkup for the Costco Cat ($CCAT) group bot (Dec 30 2026).

An interactive self-audit that tells a beginner how safe their crypto setup really is, and walks them through fixing
the weak spots one at a time, in a private chat with the bot:
- 18 one-tap Yes / No / Not sure questions in 4 areas: seed phrase & wallet, accounts & phone, Telegram, habits.
  Nothing is ever typed: no seed phrase, key, address, email or phone number is asked for.
- Result: a 0-100 score and an A-F grade, a score per area, an urgent red alert when a seed phrase was ever typed into
  a site or chat, and the top fixes ranked by how much damage each gap can do.
- Every fix has exact tap-by-tap steps (Telegram, Phantom/Solflare, email, carrier PIN...) and an "I fixed it"
  button that re-scores on the spot, so members climb from an F to an A.
- Links to the existing deeper tools (/firstaid, /simswap, /fakeapp, /walletcheck, /approvalhelp, /clipboard,
  /beforesend, /firstbuy, /cryptoacademy) instead of repeating them.
- Progress is saved per Telegram user id only in data/security_checkup.json (answers, fixed items, score history;
  no names, no messages, no wallets). "Delete my checkup data" removes the whole record.
- "Share my score" sends a ready-to-forward line with the score only (never answers or weak spots).

Hooks into guided_tools.py (KEY, COMMANDS, MENU_BUTTON, mode(), run(), RUN_ON_OPEN) plus CALLBACK_PREFIX/on_callback
for its buttons. In a group, /checkup only replies with a button that opens the private chat (per-user and per-chat
cooldown, the button message deletes itself). Fully offline: no network calls besides Telegram messages.

Seed phrases and private keys pasted after the command are refused (dm_secret_guard + bip39_ratio), deleted when
possible and never echoed or logged.
Moderation: this tool never exempts anything from moderation (mod_input_ok is always False).
Config: config.json -> "security_checkup": {"mode": "off|admins|public", "group_user_cooldown_seconds": 60,
"group_chat_cooldown_seconds": 60, "group_delete_seconds": 120}. Edit live, no restart.
"""
import json
import os
import re
import sys
import tempfile
import threading
import time

try:
    import fcntl
except ImportError:  # pragma: no cover - non-POSIX
    fcntl = None

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = "checkup"
COMMANDS = ("checkup", "securitycheckup")
CALLBACK_PREFIX = "secup:"
CFG_PATH = os.path.join(HERE, "config.json")
STATE_PATH = os.path.join(HERE, "data", "security_checkup.json")
DEFAULTS = {"mode": "off", "group_user_cooldown_seconds": 60, "group_chat_cooldown_seconds": 60,
            "group_delete_seconds": 120}
MOD_EXEMPT = False
RUN_ON_OPEN = True
BOT_USERNAME = "CostcopussycatCCAT_bot"
ICON = "\U0001F6E1\uFE0F"
NAME = "Security Checkup"
MENU_BUTTON = {"text": ICON + " Security Checkup", "callback_data": KEY + ":open"}
FOOTER = "Education only. NFA, DYOR. Not affiliated with Costco Wholesale."
TAP_GAP_SECONDS = 0.6
SHARE_GAP_SECONDS = 30.0
HISTORY_KEEP = 10
ANSWERS = {"y": "Yes", "n": "No", "u": "Not sure", "x": "Doesn't apply"}

AREAS = (
    ("wallet", "\U0001F511", "Seed phrase & wallet"),
    ("accounts", "\U0001F4F1", "Accounts & phone"),
    ("telegram", "\u2708\uFE0F", "Telegram"),
    ("habits", "\U0001F9E0", "Safe habits"),
)
AREA_BY_ID = {a[0]: a for a in AREAS}

# Each item: id, area, weight (10 = can lose everything, 7 = serious, 5 = good hygiene), short label, question,
# why it matters, fix steps, na (True when "Doesn't apply" is a fair answer). Order = question order.
ITEMS = (
    {"id": "seed_offline", "area": "wallet", "w": 10, "short": "Seed phrase on paper only",
     "q": "Is your wallet's secret recovery phrase (the 12 or 24 words) written on paper or metal and kept somewhere "
          "safe at home, and NOT saved in your phone, notes app, photos, email, cloud or a password manager?",
     "why": "Anyone who sees those words owns your wallet. Phones and cloud accounts get hacked, synced and "
            "backed up in places you forget about.",
     "fix": ["Write the words on paper (or stamp them in metal), in order, and store it somewhere private at home.",
             "Delete every digital copy: screenshots (and Photos > Recently Deleted), Notes, Google Drive / iCloud, "
             "email drafts, chats with yourself.",
             "If a copy was ever in the cloud or email, make a brand-new wallet and move your coins to it. "
             "/firstaid walks you through it."],
     "na": False},
    {"id": "seed_never_typed", "area": "wallet", "w": 10, "short": "Seed phrase never typed into a site or chat",
     "q": "Have you EVER typed or pasted your recovery phrase into a website, form, DM, 'wallet sync / validate / "
          "rectify' page, support chat or bot?",
     # M2 (Kepler #2, Dec 30 2026): plain question with plain buttons. Stored the same way as before:
     # "No, never" = "y" (safe), "Yes, I have" = "n" (urgent).
     "buttons": {"y": "\u2705 No, never", "n": "\u274C Yes, I have"},
     "labels": {"y": "No, never", "n": "Yes, I have", "u": "Not sure"},
     "why": "This is how most wallets get drained. No real app, admin, exchange or bot ever needs your phrase.",
     "fix": ["\U0001F6A8 Treat that wallet as hacked, even if nothing has moved yet. Drainers often wait.",
             "Make a brand-new wallet (new recovery phrase) in Phantom or Solflare and write the new words on paper.",
             "Move everything from the old wallet to the new one right away, SOL last (it pays the fees).",
             "Never use the old phrase again. Open /firstaid for the full emergency checklist."],
     "na": False},
    {"id": "official_app", "area": "wallet", "w": 7, "short": "Wallet app from the official site",
     "q": "Did you install your wallet app from the official site or store listing (phantom.com for Phantom, "
          "solflare.com for Solflare) and check the developer name before installing?",
     "why": "Fake wallet apps and fake browser extensions look identical and steal your phrase the moment you "
            "import it.",
     "fix": ["Open your app store listing and check the developer: Phantom / Phantom Technologies, Inc. for "
             "Phantom, Solrise Research Ltd for Solflare (the name shown on both the App Store and Google Play).",
             "In a browser, only install extensions from the link on the official site, never from an ad or a "
             "search result at the top.",
             "If you're not sure, open /fakeapp for the checks. If the app was fake, treat the wallet as hacked "
             "(/firstaid)."],
     "na": False},
    {"id": "split_wallets", "area": "wallet", "w": 7, "short": "Burner wallet for new coins, savings kept apart",
     "q": "Do you use a separate 'burner' wallet for new coins, mints and airdrop claims, and keep your savings in a "
          "different wallet (ideally a hardware wallet like Ledger for bigger amounts)?",
     "why": "One bad click on a new site can only drain the burner. Your savings stay in a wallet that never "
            "connects to anything new.",
     "fix": ["Phantom / Solflare: tap your account name at the top > Add / Connect Wallet > Create New Account. "
             "Name it 'Burner'.",
             "Only connect the burner to new sites, mints and claims. Keep just what you're about to spend in it.",
             "Keep savings in your main account (or a hardware wallet) and never connect it to new sites."],
     "na": False},
    {"id": "app_lock", "area": "wallet", "w": 5, "short": "Wallet app lock and auto-lock",
     "q": "Does your wallet app ask for Face ID, a fingerprint or a password to open, with a short auto-lock timer?",
     "why": "If your phone is lost, stolen or borrowed, an open wallet app can be emptied in seconds.",
     "fix": ["Phantom: tap your account icon (top left) > Settings \u2699\uFE0F > Security & Privacy > Auto-Lock "
             "Timer: pick 1 minute or 5 minutes, and turn on Face ID / fingerprint unlock.",
             "Solflare: Settings \u2699\uFE0F > Security > turn on biometrics and set auto-lock.",
             "Also set a screen lock PIN on the phone itself."],
     "na": False},
    {"id": "exchange_2fa", "area": "accounts", "w": 10, "short": "Exchange 2FA with an app, not SMS",
     "q": "On your exchange account (Coinbase, Kraken, Newton, Binance...), is 2-step login done with an "
          "authenticator app, a passkey or a security key, NOT SMS text codes?",
     "why": "SMS codes can be stolen with a SIM swap. Exchange accounts are the #1 target because they hold cash "
            "and coins.",
     "fix": ["Install an authenticator app (Google Authenticator, Microsoft Authenticator or Authy) or use a passkey.",
             "On the exchange: Profile / Account > Security > 2-Step Verification (or 2FA) > pick Authenticator app "
             "or Passkey, then turn OFF SMS as a login method.",
             "Save the backup codes on paper with your other important papers, not in your phone.",
             "Turn on withdrawal address allowlisting if your exchange offers it."],
     "na": True},
    {"id": "email_secure", "area": "accounts", "w": 7, "short": "Email has 2-step and its own password",
     "q": "Does the email you use for crypto accounts have 2-Step Verification on, and a password you use nowhere "
          "else?",
     "why": "Whoever controls your email can reset your exchange password. It's the master key to your accounts.",
     "fix": ["Gmail: open myaccount.google.com > Security > 2-Step Verification (newer pages: Security > How you "
             "sign in to Google > 2-Step Verification) > turn it on (an authenticator app or passkey beats SMS).",
             "Outlook / Hotmail: account.microsoft.com > Security > Advanced security options > Two-step "
             "verification > Turn on (newer pages: Security > Manage how I sign in > Two-step verification).",
             "Change the email password to a long one you've never used anywhere else."],
     "na": False},
    {"id": "password_manager", "area": "accounts", "w": 5, "short": "Different password on every account",
     "q": "Does every crypto-related account have its own different password (for example saved in Google Password "
          "Manager, iCloud Keychain, Bitwarden or 1Password)?",
     "why": "When one site leaks, scammers try the same email and password everywhere else within hours.",
     "fix": ["Turn on a password manager: Android: Settings > Passwords & accounts (or Google > Autofill > "
             "Google Password Manager). Samsung: Settings > General management > Passwords, passkeys and autofill "
             "(older phones: Passwords and autofill). iPhone: Settings > Passwords.",
             "Change the passwords on your exchange and email first, then any other crypto site.",
             "Use the manager's Password Checkup to find reused or leaked passwords.",
             "Never store your wallet's recovery phrase in it. Paper only."],
     "na": False},
    {"id": "carrier_pin", "area": "accounts", "w": 7, "short": "Carrier PIN against SIM swaps",
     "q": "Have you set an account PIN / port-out protection with your phone carrier, so nobody can move your "
          "number to their SIM card?",
     "why": "A SIM swap gives a scammer your texts and calls, including login codes and password resets.",
     "fix": ["Open your carrier's app or website > Account > Security (or Profile), and set an account PIN / "
             "passcode. In the US: T-Mobile 'SIM Protection' (T-Life app > Manage > gear icon > Security > SIM "
             "Protection) and 'Port Out Protection', Verizon 'SIM Protection' and 'Number Lock', AT&T 'Wireless "
             "Account Lock'.",
             "In Canada: Rogers lets you set an account PIN (plus a secret question) for when you contact them. "
             "Bell: bell.ca > Log in to MyBell > My profile > Edit next to Personal Identification number (PIN). "
             "TELUS: add a PIN or password to your account. Freedom Mobile: My Account > My Profile > Login PIN. "
             "Fido, Koodo or Virgin Plus: call your carrier and ask to add an account PIN / port-out PIN.",
             "Or call your carrier (use the number on its website or your bill) and ask: 'Please add a PIN to my "
             "account and block port-outs and SIM changes without it.'",
             "Open /simswap for the warning signs and what to do if your phone suddenly loses signal."],
     "na": False},
    {"id": "phone_updated", "area": "accounts", "w": 5, "short": "Phone updated, apps from the official store",
     "q": "Is your phone's system software up to date, and do you only install apps from the official app store?",
     "why": "Updates fix holes that malware uses to read your screen and clipboard. Side-loaded apps skip all "
            "store checks.",
     "fix": ["iPhone: Settings > General > Software Update > Download and Install, and turn on Automatic Updates.",
             "Android: Settings > System > Software update (Samsung: Settings > Software update > Download and "
             "install).",
             "Delete apps you don't use, and never install an app from a link someone sent you."],
     "na": False},
    {"id": "tg_2sv", "area": "telegram", "w": 10, "short": "Telegram Two-Step Verification on",
     "q": "Is Telegram Two-Step Verification (a cloud password) turned on for your account?",
     "why": "Without it, anyone who gets a Telegram login code (from a SIM swap or a 'verify your account' trick) "
            "takes over your Telegram and messages your friends as you.",
     "fix": ["Telegram: Settings > Privacy and Security > Two-Step Verification > Set Password.",
             "Pick a password you don't use anywhere else, and add a recovery email.",
             "Never send anyone a Telegram login code. Telegram itself never asks for it in a chat."],
     "na": False},
    {"id": "tg_phone_hidden", "area": "telegram", "w": 5, "short": "Telegram phone number hidden",
     "q": "Is your phone number hidden from people in groups (Who can see my phone number: Nobody)?",
     "why": "Scammers scrape crypto groups for phone numbers, then try SIM swaps, scam calls and texts.",
     "fix": ["Telegram: Settings > Privacy and Security > Phone Number.",
             "Set 'Who can see my phone number' to Nobody.",
             "Set 'Who can find me by my number' to My Contacts."],
     "na": False},
    {"id": "tg_invites", "area": "telegram", "w": 5, "short": "Only contacts can add you to groups",
     "q": "Can only your contacts add you to groups and channels?",
     "why": "Scammers add people to fake 'support' or 'Costco Cat VIP' groups full of fake admins and fake links.",
     "fix": ["Telegram: Settings > Privacy and Security > Groups & Channels (called 'Invites' in some versions).",
             "Set 'Who can add me' to My Contacts.",
             "If you get added to a group you don't know, leave it and report it. Don't click anything in it."],
     "na": False},
    {"id": "tg_sessions", "area": "telegram", "w": 5, "short": "Checked Telegram's logged-in devices",
     "q": "In the last month, have you checked Telegram's list of logged-in devices and ended any you don't "
          "recognize?",
     "why": "A stolen session keeps reading your chats even after you change your password.",
     "fix": ["Telegram: Settings > Devices (on desktop: Settings > Privacy and Security > Active Sessions).",
             "Tap any device you don't recognize > Terminate Session, or tap Terminate All Other Sessions.",
             "While you're there, set 'Automatically terminate old sessions' to 1 week or 1 month."],
     "na": False},
    {"id": "no_dm_support", "area": "habits", "w": 10, "short": "Never trust 'support' DMs",
     "q": "Do you ignore anyone who DMs you first offering help, support, a refund, a giveaway or an investment, "
          "even if their name looks like a Costco Cat admin?",
     "why": "Real Costco Cat admins and real support never DM you first. Fake 'support' is the most common way "
            "people in crypto groups lose money.",
     "fix": ["Rule: if they DM you first, it's a scam. Don't reply, don't click, block and report.",
             "Telegram: open the chat > tap their name at the top > \u22EE (More) > Block User. Then report it to "
             "the group admins in the "
             "group, not in DMs.",
             "Paste anything suspicious into /scammsg (in a private chat with me) to see the warning signs."],
     "na": False},
    {"id": "verify_ca", "area": "habits", "w": 7, "short": "Always check the official contract address",
     "q": "Before you buy $CCAT (or any coin), do you check the contract address against the official one from the "
          "bot (/ca or /firstbuy), instead of a link or address someone posted?",
     "why": "There are many copycat CCAT tokens with the same name and logo. Only the contract address tells them "
            "apart.",
     "fix": ["Get the address from the bot: type /ca, or follow /firstbuy for a safe step-by-step first buy.",
             "Compare the first 4 and last 4 characters in your wallet before you confirm.",
             "Never buy from a contract address in a DM, a reply or a 'new $CCAT v2' announcement."],
     "na": False},
    {"id": "approvals", "area": "habits", "w": 5, "short": "Old approvals checked and revoked",
     "q": "Every month or two, do you check your wallet for old token approvals or delegates and remove the ones you "
          "don't use?",
     "why": "An old approval to a site that later gets hacked can let it move your tokens without asking again.",
     "fix": ["Paste your PUBLIC wallet address into /walletcheck to see risky approvals and delegates "
             "(never your recovery phrase).",
             "Read /approvalhelp for what approvals are and how revoking works.",
             "Revoke only from a site you reached yourself (typed or bookmarked), never from a link in a DM."],
     "na": False},
    {"id": "address_check", "area": "habits", "w": 5, "short": "Check addresses and test-send big amounts",
     "q": "When you paste an address to send crypto, do you check the first AND last 4-6 characters, and send a small "
          "test amount first for big sends?",
     "why": "Clipboard malware swaps the address you copied, and 'address poisoning' plants lookalike addresses in "
            "your history.",
     "fix": ["Always compare the first and last 4-6 characters on screen before you hit Send.",
             "For big amounts, send a small test first and confirm it arrived.",
             "Never copy an address from your transaction history. Use a saved contact. See /clipboard and "
             "/beforesend."],
     "na": False},
)
TOTAL = len(ITEMS)
IDS = tuple(i["id"] for i in ITEMS)
BY_ID = {i["id"]: i for i in ITEMS}
GRADES = ((90, "A", "Excellent. Scammers will have a hard time with you."),
          (75, "B", "Good. A few gaps left to close."),
          (60, "C", "OK, but some gaps could cost you."),
          (40, "D", "Risky. Please work through the fixes below."),
          (0, "F", "High risk. Start with fix #1 today."))
_CB_RE = re.compile(r"^secup:(home|go|res|fixes|share|redo|redoyes|del|delyes|q:(\d{1,2})|a:(\d{1,2}):([ynux])"
                    r"|fx:(\d{1,2})|ok:(\d{1,2}))$")
_NO_SAVE = object()


def _bot_module():
    """The already-loaded bot module, without importing it (the live bot runs as __main__)."""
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
_share_sent = {}


# ---------- config ----------
def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            top = json.load(f)
        section = top.get("security_checkup") if isinstance(top, dict) else None
        if isinstance(section, dict):
            c.update(section)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("security_checkup config read failed: %s\n" % type(e).__name__)
    for k in ("group_user_cooldown_seconds", "group_chat_cooldown_seconds", "group_delete_seconds"):
        try:
            c[k] = min(3600.0, max(0.0, float(c.get(k, DEFAULTS[k]))))
        except (TypeError, ValueError):
            c[k] = float(DEFAULTS[k])
    # L6: the group button must stay visible at least as long as the cooldown, or a member could get silence with
    # no button showing. 0 keeps its meaning "never auto-delete".
    if c["group_delete_seconds"] > 0:
        c["group_delete_seconds"] = max(c["group_delete_seconds"], c["group_user_cooldown_seconds"],
                                        c["group_chat_cooldown_seconds"])
    return c


def _admin_log(action, **kw):
    try:
        b = _bot_module()
        if b is not None:
            b.log(action, **kw)
            return
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("security_checkup: admin log failed: %s\n" % type(e).__name__)
    sys.stderr.write("security_checkup: %s %s\n" % (action, kw))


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
    return ICON + " " + NAME + ": tap /checkup to start or continue."


def redact_for_log(text):
    """Only our own command with extra text is redacted (the checkup never needs typed text)."""
    s = str(text or "").strip()
    m = re.match(r"(?i)^/(checkup|securitycheckup)(?:@\w+)?(?![A-Za-z0-9_])(.*)$", s, re.S)
    if m and m.group(2).strip():
        return "/" + m.group(1).lower() + " [input not logged]"
    return None


def mod_input_ok(rest):
    return False


# ---------- scoring ----------
def applicable(answers):
    return [i for i in ITEMS if answers.get(i["id"]) != "x"]


def score(answers):
    """0-100: weight earned (Yes) over weight of items that apply. Unanswered, No and Not sure earn nothing."""
    app = applicable(answers)
    total = sum(i["w"] for i in app)
    if not total:
        return 100
    got = sum(i["w"] for i in app if answers.get(i["id"]) == "y")
    return int(round(100.0 * got / total))


SEED_TYPED_CAP = 39     # F: the phrase was typed somewhere, treat the wallet as hacked
SEED_UNSURE_CAP = 59    # D: not sure whether the phrase was typed
SEED_ONLINE_CAP = 59    # D: a digital copy of the phrase exists


def score_cap(answers):
    """(cap, reason) for the displayed score, or (None, None). M1: a grade must never contradict the seed alerts."""
    typed = answers.get("seed_never_typed")
    if typed == "n":
        return SEED_TYPED_CAP, "your recovery phrase was typed into a site or chat"
    caps = []
    if typed == "u":
        caps.append((SEED_UNSURE_CAP, "you're not sure whether your recovery phrase was ever typed somewhere"))
    if answers.get("seed_offline") == "n":
        caps.append((SEED_ONLINE_CAP, "your recovery phrase has a digital copy"))
    return min(caps) if caps else (None, None)


def final_score(answers):
    """The score members see: the raw score, capped while a seed-phrase problem is open."""
    s = score(answers)
    cap, _why = score_cap(answers)
    return s if cap is None else min(s, cap)


def grade(s):
    for lo, g, msg in GRADES:
        if s >= lo:
            return g, msg
    return "F", GRADES[-1][2]


def area_scores(answers):
    out = []
    for aid, icon, title in AREAS:
        items = [i for i in ITEMS if i["area"] == aid and answers.get(i["id"]) != "x"]
        got = sum(i["w"] for i in items if answers.get(i["id"]) == "y")
        out.append((aid, icon, title, got, sum(i["w"] for i in items)))
    return out


def gaps(answers):
    """Items to fix (No or Not sure), most damaging first, then question order."""
    g = [i for i in ITEMS if answers.get(i["id"]) in ("n", "u")]
    return sorted(g, key=lambda i: (-i["w"], IDS.index(i["id"])))


def urgent(answers):
    return answers.get("seed_never_typed") == "n"


def seed_unsure(answers):
    return answers.get("seed_never_typed") == "u"


def next_unanswered(answers, after=-1):
    for k in range(after + 1, TOTAL):
        if IDS[k] not in answers:
            return k
    for k in range(0, TOTAL):
        if IDS[k] not in answers:
            return k
    return None


def complete(answers):
    return all(x in answers for x in IDS)


# ---------- store ----------
def _empty():
    return {"version": 1, "users": {}}


CORRUPT_KEEP_SECONDS = 7 * 86400   # L3: .corrupt-* copies hold everyone's answers; purge after 7 days
_CORRUPT_PREFIX = os.path.basename(STATE_PATH) + ".corrupt-"


class StoreCorrupt(Exception):
    """The saved checkups file exists but is not readable JSON of the right shape. Nothing is written over it."""


def _corrupt_copies():
    folder = os.path.dirname(STATE_PATH)
    prefix = os.path.basename(STATE_PATH) + ".corrupt-"
    try:
        return [os.path.join(folder, n) for n in os.listdir(folder) if n.startswith(prefix)]
    except OSError:
        return []


def purge_corrupt_copies(now=None):
    """L3: delete .corrupt-* copies older than 7 days. Returns how many were removed."""
    now = time.time() if now is None else now
    gone = 0
    for p in _corrupt_copies():
        try:
            if now - os.path.getmtime(p) > CORRUPT_KEEP_SECONDS:
                os.remove(p)
                gone += 1
        except OSError:
            pass
    if gone:
        _admin_log("checkup_corrupt_copies_purged", count=gone)
    return gone


def _copy_corrupt_aside():
    """Copy (never move) the corrupt store aside once per distinct content, keeping the original in place."""
    try:
        with open(STATE_PATH, "rb") as f:
            raw = f.read()
    except OSError:
        return None
    for p in _corrupt_copies():
        try:
            with open(p, "rb") as f:
                if f.read() == raw:
                    return p
        except OSError:
            pass
    bad = STATE_PATH + ".corrupt-%d" % int(time.time())
    n = 0
    while os.path.exists(bad):
        n += 1
        bad = STATE_PATH + ".corrupt-%d-%d" % (int(time.time()), n)
    try:
        fd = os.open(bad, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
    except OSError:
        return None
    return bad


def _load():
    """Read the store. Missing file: empty store. Bad JSON / bad shape: StoreCorrupt (copy kept aside, original left
    in place, callers refuse to write). Any OSError (permissions, too many open files...) is re-raised."""
    try:
        with open(STATE_PATH, encoding="utf-8") as f:
            d = json.load(f)
    except FileNotFoundError:
        return _empty()
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        raise StoreCorrupt(type(e).__name__) from None
    if isinstance(d, dict) and isinstance(d.get("users"), dict):
        return d
    raise StoreCorrupt("bad shape")


def _load_checked():
    """_load, and on corruption copy the file aside under the file lock, then re-raise StoreCorrupt."""
    try:
        return _load()
    except StoreCorrupt as e:
        with _FileLock():
            try:
                return _load()   # someone fixed it meanwhile
            except StoreCorrupt:
                pass
            bad = _copy_corrupt_aside()
        _admin_log("checkup_store_corrupt", error=str(e), copied_to=os.path.basename(bad) if bad else None,
                   note="original left in place; writes refused until an admin repairs or removes it")
        raise


def _save(d):
    folder = os.path.dirname(STATE_PATH)
    os.makedirs(folder, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".checkup_", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(d, f, separators=(",", ":"))
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, 0o600)
        os.replace(tmp, STATE_PATH)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


_flock_depth = threading.local()   # flock is per open file, so a nested lock in the same thread would deadlock


class _FileLock:
    def __enter__(self):
        self.nested = getattr(_flock_depth, "n", 0) > 0
        if self.nested:
            _flock_depth.n += 1
            return self
        os.makedirs(os.path.dirname(STATE_PATH), exist_ok=True)
        self.f = open(STATE_PATH + ".lock", "a")  # noqa: SIM115
        if fcntl is not None:
            fcntl.flock(self.f, fcntl.LOCK_EX)
        _flock_depth.n = 1
        return self

    def __exit__(self, *a):
        if self.nested:
            _flock_depth.n -= 1
            return
        try:
            if fcntl is not None:
                fcntl.flock(self.f, fcntl.LOCK_UN)
        finally:
            self.f.close()
            _flock_depth.n = 0


def _new_user():
    now = int(time.time())
    return {"a": {}, "fixed": [], "started": now, "updated": now, "done_at": None, "hist": []}


def _clean_user(u):
    if not isinstance(u, dict):
        return _new_user()
    a = u.get("a") if isinstance(u.get("a"), dict) else {}
    clean = {}
    for k, v in a.items():
        if k in BY_ID and v in ANSWERS and (v != "x" or BY_ID[k]["na"]):
            clean[k] = v
    u["a"] = clean
    fx = u.get("fixed") if isinstance(u.get("fixed"), list) else []
    u["fixed"] = [k for k in dict.fromkeys(fx) if k in BY_ID]
    h = u.get("hist") if isinstance(u.get("hist"), list) else []
    u["hist"] = [[int(x[0]), int(x[1])] for x in h
                 if isinstance(x, list) and len(x) == 2 and all(isinstance(y, int) and not isinstance(y, bool) for y in x)
                 and 0 <= x[1] <= 100][-HISTORY_KEEP:]
    if not isinstance(u.get("done_at"), int) or isinstance(u.get("done_at"), bool):
        u["done_at"] = None
    u.setdefault("started", int(time.time()))
    return u


def get_user(uid):
    with _lock:
        return _clean_user(_load_checked()["users"].get(str(uid)))


def has_record(uid):
    with _lock:
        return str(uid) in _load_checked()["users"]


def update_user(uid, fn):
    with _lock, _FileLock():
        d = _load_checked()   # StoreCorrupt / OSError: nothing is written, the saved file is never overwritten
        u = _clean_user(d["users"].get(str(uid)))
        before = json.dumps(u, sort_keys=True)
        res = fn(u)
        if res is _NO_SAVE or json.dumps(u, sort_keys=True) == before:
            return res   # nothing changed: never write (and never create a stub record for a stale tap)
        u["updated"] = int(time.time())
        d["users"][str(uid)] = u
        _save(d)
        return res


def _forget_in_corrupt_copies(uid):
    """L3: 'Delete my checkup data' also removes this user from readable .corrupt-* copies."""
    key = str(uid)
    for p in _corrupt_copies():
        try:
            with open(p, encoding="utf-8") as f:
                d = json.load(f)
            if not (isinstance(d, dict) and isinstance(d.get("users"), dict) and key in d["users"]):
                continue
            d["users"].pop(key, None)
            tmp = p + ".tmp"
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(d, f, separators=(",", ":"))
            os.replace(tmp, p)
        except (OSError, ValueError):
            continue   # unreadable copy: purged after 7 days


def delete_user(uid):
    with _lock, _FileLock():
        d = _load_checked()
        existed = d["users"].pop(str(uid), None) is not None
        if existed:
            _save(d)
        _forget_in_corrupt_copies(uid)
        purge_corrupt_copies()
        return existed


# ---------- screens ----------
def deep_link():
    return "https://t.me/%s?start=%s" % (BOT_USERNAME, KEY)


def _btn(text, data):
    return {"text": text, "callback_data": CALLBACK_PREFIX + data}


def _bar(pct, width=10):
    k = max(0, min(width, int(round(pct * width / 100.0))))
    return "\U0001F7E9" * k + "\u2B1C" * (width - k)


def _safe_name(first_name):
    s = re.sub(r"[\x00-\x1f\x7f]", "", str(first_name or "")).strip()
    s = re.sub(r"\s+", " ", s)[:40]
    return s


def _when(ts):
    return time.strftime("%b %d, %Y", time.gmtime(ts))


def home_screen(u, first_name=None):
    a = u["a"]
    n = len([k for k in IDS if k in a])
    name = _safe_name(first_name)
    lines = [ICON + " Costco Cat " + NAME, "",
             ("Hi %s! " % name if name else "") +
             "%d quick Yes / No questions about your wallet, accounts, phone and Telegram. In about 3 minutes you get "
             "a safety score out of 100 and a step-by-step fix list for every gap." % TOTAL, "",
             "\U0001F512 Private: just tap buttons. I never ask for your recovery phrase, keys, address, email or "
             "phone number, and nobody else sees your answers."]
    rows = []
    if complete(a):
        s = final_score(a)
        g, _m = grade(s)
        lines += ["", "Your score: %d/100 (grade %s)" % (s, g), _bar(s)]
        if u.get("done_at"):
            days = max(0, int((time.time() - u["done_at"]) // 86400))
            lines.append("Last checkup: %s (%d day%s ago). Redo it every 3 months." % (_when(u["done_at"]), days,
                                                                                         "" if days == 1 else "s"))
        rows.append([_btn("\U0001F4CA My results & fixes", "res")])
        rows.append([_btn("\U0001F501 Retake the checkup", "redo")])
    elif n:
        k = next_unanswered(a)
        lines += ["", "\u23F8\uFE0F You're on question %d of %d." % (k + 1, TOTAL)]
        rows.append([_btn("\u25B6\uFE0F Continue (question %d)" % (k + 1), "q:%d" % k)])
        rows.append([_btn("\U0001F501 Start over", "redo")])
    else:
        rows.append([_btn("\u25B6\uFE0F Start the checkup", "go")])
    if n or u.get("hist") or u.get("fixed"):
        rows.append([_btn("\U0001F5D1\uFE0F Delete my checkup data", "del")])
    lines += ["", FOOTER]
    return "\n".join(lines), {"inline_keyboard": rows}


def question_screen(u, k):
    it = ITEMS[k]
    _aid, icon, title = AREA_BY_ID[it["area"]]
    cur = u["a"].get(it["id"])
    lines = ["%s Question %d of %d \u00B7 %s %s" % (ICON, k + 1, TOTAL, icon, title), _bar(100.0 * k / TOTAL), "",
             it["q"], "", "\U0001F4A1 Why it matters: " + it["why"]]
    labels = it.get("labels") or ANSWERS
    if cur:
        lines += ["", "Your answer: %s (tap to change)" % labels[cur]]
    custom = it.get("buttons")
    if custom:
        rows = [[_btn(custom["y"], "a:%d:y" % k), _btn(custom["n"], "a:%d:n" % k)]]
    else:
        rows = [[_btn("\u2705 Yes", "a:%d:y" % k), _btn("\u274C No", "a:%d:n" % k)]]
    r2 = [_btn("\U0001F914 Not sure", "a:%d:u" % k)]
    if it["na"]:
        r2.append(_btn("\u2796 Doesn't apply", "a:%d:x" % k))
    rows.append(r2)
    nav = []
    if k > 0:
        nav.append(_btn("\u2B05\uFE0F Back", "q:%d" % (k - 1)))
    nav.append(_btn("\u23F8\uFE0F Save & exit", "home"))
    rows.append(nav)
    return "\n".join(lines), {"inline_keyboard": rows}


def results_screen(u):
    a = u["a"]
    raw = score(a)
    s = final_score(a)
    g, msg = grade(s)
    lines = [ICON + " Your Security Checkup", "", "Score: %d/100 \u00B7 Grade %s" % (s, g), _bar(s), msg]
    cap, why = score_cap(a)
    if cap is not None and raw > cap:
        lines.append("Capped: fix #1 first (%s)." % why)
    hist = u.get("hist") or []
    # L4: history stores displayed (capped) scores. If the newest entry is the current score, compare with the one
    # before it; if the score changed after the last recorded result (an answer edited later), compare with it.
    prev = None
    if hist:
        if hist[-1][1] == s:
            prev = hist[-2][1] if len(hist) >= 2 else None
        else:
            prev = hist[-1][1]
    if prev is not None and prev != s:
        lines.append(("\U0001F4C8 Up %d points" if s > prev else "\U0001F4C9 Down %d points")
                     % abs(s - prev) + " since your last result.")
    if urgent(a):
        lines += ["", "\U0001F6A8 URGENT: you typed a recovery phrase into a site or chat. Treat that wallet as hacked "
                      "and move your coins to a brand-new wallet now. Tap fix #1 or open /firstaid."]
    elif seed_unsure(a):
        lines += ["", "\u26A0\uFE0F Check this soon: you're not sure whether your recovery phrase was ever typed into "
                      "a site or chat. If it was, treat that wallet as hacked and open /firstaid."]
    lines += ["", "By area:"]
    for _aid, icon, title, got, tot in area_scores(a):
        lines.append("%s %s: %s" % (icon, title, ("%d%%" % int(round(100.0 * got / tot))) if tot else "n/a"))
    gl = gaps(a)
    rows = []
    if gl:
        lines += ["", "\U0001F527 Fix these first (biggest risk first):"]
        for n, it in enumerate(gl[:3], 1):
            lines.append("%d. %s%s" % (n, it["short"], " (not sure)" if a.get(it["id"]) == "u" else ""))
        for n, it in enumerate(gl[:3], 1):
            rows.append([_btn("\U0001F527 Fix %d: %s" % (n, it["short"][:40]), "fx:%d" % IDS.index(it["id"]))])
        if len(gl) > 3:
            rows.append([_btn("\U0001F4CB All %d fixes" % len(gl), "fixes")])
    else:
        lines += ["", "\U0001F3C6 No gaps left. Keep it that way and redo the checkup every 3 months."]
    if u.get("fixed"):
        lines.append("\u2705 Fixed so far: %d" % len(u["fixed"]))
    lines += ["", "Go deeper: /cryptoacademy (12 short lessons) \u00B7 /firstaid if something already went wrong.",
              "", FOOTER]
    rows.append([_btn("\U0001F4E4 Share my score", "share"), _btn("\U0001F501 Retake", "redo")])
    rows.append([_btn("\U0001F3E0 Checkup menu", "home")])
    return "\n".join(lines), {"inline_keyboard": rows}


def fixes_screen(u):
    a = u["a"]
    gl = gaps(a)
    lines = [ICON + " All fixes (%d)" % len(gl), "", "Biggest risk first. Tap one for the exact steps.", ""]
    rows = []
    for n, it in enumerate(gl, 1):
        tag = "\U0001F534" if it["w"] >= 10 else ("\U0001F7E0" if it["w"] >= 7 else "\U0001F7E1")
        lines.append("%s %d. %s" % (tag, n, it["short"]))
        rows.append([_btn("%s %s" % (tag, it["short"][:48]), "fx:%d" % IDS.index(it["id"]))])
    if not gl:
        lines.append("\U0001F3C6 Nothing left to fix.")
    lines += ["", "\U0001F534 can lose everything \u00B7 \U0001F7E0 serious \u00B7 \U0001F7E1 good habit"]
    rows.append([_btn("\u2B05\uFE0F Back to results", "res")])
    return "\n".join(lines), {"inline_keyboard": rows}


def fix_screen(u, k):
    it = ITEMS[k]
    _aid, icon, title = AREA_BY_ID[it["area"]]
    a = u["a"]
    lines = ["\U0001F527 %s" % it["short"], "%s %s" % (icon, title), "", "\U0001F4A1 " + it["why"], "", "How to fix it:"]
    lines += ["%d. %s" % (n, step) for n, step in enumerate(it["fix"], 1)]
    if a.get(it["id"]) == "u":
        lines += ["", "\U0001F914 Not sure? Follow step 1 to check. If it's already set up, tap the button below."]
    rows = []
    if a.get(it["id"]) in ("n", "u"):
        if it["id"] == "seed_never_typed":
            rows.append([_btn("\u2705 Done, I moved everything to a new wallet", "ok:%d" % k)])
        else:
            rows.append([_btn("\u2705 Done, I fixed it", "ok:%d" % k)])
    else:
        lines += ["", "\u2705 You've got this one covered."]
    rows.append([_btn("\U0001F4CB All fixes", "fixes"), _btn("\U0001F4CA Results", "res")])
    return "\n".join(lines), {"inline_keyboard": rows}


def share_text(u):
    s = final_score(u["a"])
    g, _m = grade(s)
    return ("%s I scored %d/100 (grade %s) on the Costco Cat Security Checkup.\n\n"
            "%d quick Yes / No questions about your wallet, phone and Telegram, then exact steps to fix every gap. "
            "Private, no wallet or seed phrase needed.\n\nTry it: %s\n\nForward this message to share it. "
            "It only shows your score, never your answers." % (ICON, s, g, TOTAL, deep_link()))


# ---------- Telegram helpers ----------
def _answer_cb(B, cb, text=None):
    try:
        p = {"callback_query_id": cb.get("id")}
        if text:
            p["text"] = text
        B.act("answerCallbackQuery", "checkup_tap", **p)
    except Exception:  # noqa: BLE001
        sys.stderr.write("security_checkup: could not answer tap\n")


_screens = {}   # L2: uid -> (chat_id, message_id) of the latest checkup screen shown in this process


def _remember_screen(uid, chat_id, mid):
    if uid is None or mid is None:
        return
    with _lock:
        _screens[uid] = (chat_id, int(mid))
        _trim(_screens)


def _show(B, cb, text, markup, why):
    msg = cb.get("message") or {}
    chat_id = (msg.get("chat") or {}).get("id")
    mid = msg.get("message_id")
    uid = (cb.get("from") or {}).get("id")
    if chat_id is not None and mid is not None:
        _remember_screen(uid, chat_id, mid)
        try:
            res = B.act("editMessageText", why, chat_id=chat_id, message_id=int(mid), text=text, reply_markup=markup,
                        link_preview_options={"is_disabled": True})
            if res and (res.get("ok") or "not modified" in str(res.get("description") or "").lower()):
                return res
        except Exception:  # noqa: BLE001
            sys.stderr.write("security_checkup: edit failed, sending new\n")
    res = B.send(text, why, chat_id=chat_id if chat_id is not None else uid, reply_markup=markup)
    if isinstance(res, dict):
        _remember_screen(uid, chat_id if chat_id is not None else uid, (res.get("result") or {}).get("message_id"))
    return res


def _trim(d, cap=5000):
    if len(d) > cap:
        for k in sorted(d, key=lambda x: d[x] if not isinstance(d[x], tuple) else d[x][1])[:cap // 2]:
            d.pop(k, None)


def _too_fast(uid, data):
    now = time.monotonic()
    with _lock:
        last = _last_tap.get(uid)
        _last_tap[uid] = (data, now)
        _trim(_last_tap)
    return bool(last and last[0] == data and now - last[1] < TAP_GAP_SECONDS)


def _secret(rest):
    s = str(rest or "").strip()
    if not s:
        return False
    try:
        import bip39_ratio
        if bip39_ratio.pasted_secret(s, "security_checkup"):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("security_checkup secret check failed: %s\n" % type(e).__name__)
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
        GB.delete(B, msg, private, "checkup_secret_paste")
        GB.send(B, msg, "\U0001F6D1 STOP. That looks like a seed phrase or private key. I deleted it if I could. Never "
                "share it with anyone, not even a bot. The checkup never needs anything typed, just tap the buttons. "
                "If you pasted it anywhere else, open /firstaid now.", private, "checkup_secret_warning")
    except Exception as e:  # noqa: BLE001
        B.log("checkup_error", error=type(e).__name__)
    B.log("checkup_secret_refused", private=private)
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
    """Delete the group button message later: the bot's saved pending-deletes list for the main group (survives a
    restart), else an in-memory daemon timer."""
    if not seconds or chat_id is None or not message_id:
        return None
    b = _bot_module()
    if b is not None and hasattr(b, "schedule_delete") and str(chat_id) == str(getattr(b, "CHAT_ID", None)):
        try:
            b.schedule_delete(int(message_id), float(seconds))
            return "pending_deletes"
        except Exception:  # noqa: BLE001
            sys.stderr.write("security_checkup: could not queue group button delete, using timer\n")

    def _del():
        try:
            B.act("deleteMessage", "checkup_group_button_expired", chat_id=chat_id, message_id=int(message_id))
        except Exception:  # noqa: BLE001
            sys.stderr.write("security_checkup: could not delete group button\n")
    t = threading.Timer(float(seconds), _del)
    t.daemon = True
    t.start()
    return t


def _share_too_soon(uid):
    now = time.monotonic()
    with _lock:
        last = _share_sent.get(uid)
        if last is not None and now - last < SHARE_GAP_SECONDS:
            return True
        _share_sent[uid] = now
        _trim(_share_sent)
    return False


# ---------- entry points ----------
def run(B, msg, rest, private):
    """/checkup, /start checkup or the menu button. Group: one button that opens the private chat."""
    frm = msg.get("from") or {}
    # L1: the secret check runs first, as a backup for any entry point that skips guided_tools' own refusal.
    if rest and _secret(rest):
        return run_secret_refusal(B, msg, private)
    if not allowed(B, frm):
        return False
    if not private:
        chat_id = (msg.get("chat") or {}).get("id")
        if chat_id is None:
            chat_id = getattr(B, "CHAT_ID", None) or "group"
        if group_cooldown_hit(chat_id, frm.get("id")):
            B.log("checkup_group_cooldown")
            return True
        markup = {"inline_keyboard": [[{"text": ICON + " Open the Security Checkup", "url": deep_link()}]]}
        try:
            import guided_base as GB
            res = GB.send(B, msg, ICON + " The " + NAME + " runs in a private chat with me, so your answers stay "
                          "private. Tap below to get your safety score and fix list.", False, "command:/checkup:group",
                          markup=markup)
            mid = ((res or {}).get("result") or {}).get("message_id") if isinstance(res, dict) else None
            _schedule_group_delete(B, chat_id if chat_id != "group" else None, mid, cfg()["group_delete_seconds"])
        except Exception as e:  # noqa: BLE001
            B.log("checkup_error", error=type(e).__name__)
        return True
    uid = frm.get("id")
    if not uid:
        return False
    try:
        purge_corrupt_copies()
        text, kb = home_screen(get_user(uid), frm.get("first_name"))
    except (StoreCorrupt, OSError) as e:
        B.log("checkup_store_unavailable", error=type(e).__name__)
        B.send("Something went wrong reading saved checkups. Nothing was changed. Please try /checkup again later.",
               "private:/checkup:store_error", chat_id=(msg.get("chat") or {}).get("id") or uid)
        return True
    res = B.send(text, "private:/checkup", chat_id=(msg.get("chat") or {}).get("id") or uid, reply_markup=kb)
    _remember_screen(uid, (msg.get("chat") or {}).get("id") or uid,
                     ((res or {}).get("result") or {}).get("message_id") if isinstance(res, dict) else None)
    return True


def on_callback(B, cb):
    data = str(cb.get("data") or "")
    frm = cb.get("from") or {}
    uid = frm.get("id")
    m = _CB_RE.match(data)
    if not m or not uid:
        _answer_cb(B, cb, "That button has expired. Type /checkup.")
        return True
    if not allowed(B, frm):
        _answer_cb(B, cb, "The checkup is switched off right now.")
        return True
    msg = cb.get("message") or {}
    if (msg.get("chat") or {}).get("type") != "private":
        try:
            B.act("answerCallbackQuery", "checkup_open_private", callback_query_id=cb.get("id"), url=deep_link())
        except Exception:  # noqa: BLE001
            sys.stderr.write("security_checkup: could not answer tap\n")
        return True
    if _too_fast(uid, data):
        _answer_cb(B, cb)
        return True
    try:
        return _handle(B, cb, m, uid, frm)
    except Exception as e:  # noqa: BLE001
        B.log("checkup_error", error=type(e).__name__)
        _answer_cb(B, cb, "Something went wrong. Please try /checkup again.")
        return True


def _idx(s):
    k = int(s)
    return k if 0 <= k < TOTAL else None


def _handle(B, cb, m, uid, frm):
    act = m.group(1)
    first = frm.get("first_name")
    if act == "home":
        _answer_cb(B, cb)
        text, kb = home_screen(get_user(uid), first)
        _show(B, cb, text, kb, "checkup:home")
        return True
    if act == "go":
        u = get_user(uid)
        k = next_unanswered(u["a"])
        _answer_cb(B, cb)
        if k is None:
            text, kb = results_screen(u)
            _show(B, cb, text, kb, "checkup:results")
            return True
        text, kb = question_screen(u, k)
        _show(B, cb, text, kb, "checkup:question")
        return True
    if act.startswith("q:"):
        k = _idx(m.group(2))
        if k is None:
            _answer_cb(B, cb, "That button has expired. Type /checkup.")
            return True
        _answer_cb(B, cb)
        text, kb = question_screen(get_user(uid), k)
        _show(B, cb, text, kb, "checkup:question")
        return True
    if act.startswith("a:"):
        k, ans = _idx(m.group(3)), m.group(4)
        if k is None or (ans == "x" and not ITEMS[k]["na"]):
            _answer_cb(B, cb, "That button has expired. Type /checkup.")
            return True
        iid = IDS[k]
        # L2: after "Delete my checkup data", an answer tap on an OLD screen must not quietly create a new record.
        # Allowed only if a record exists, or the tap is on the latest screen this process showed that user.
        if not has_record(uid):
            seen = _screens.get(uid)
            tapped = ((cb.get("message") or {}).get("chat") or {}).get("id"), (cb.get("message") or {}).get("message_id")
            if seen is not None and (seen[0] != tapped[0] or seen[1] != tapped[1]):
                _answer_cb(B, cb, "That screen is old. Type /checkup to start.")
                return True

        def _ans(u):
            was_complete = complete(u["a"])
            u["a"][iid] = ans
            if ans != "y" and iid in u["fixed"]:
                u["fixed"].remove(iid)
            if complete(u["a"]) and not was_complete:
                now = int(time.time())
                u["done_at"] = now
                u["hist"] = (u["hist"] + [[now, final_score(u["a"])]])[-HISTORY_KEEP:]
                return ("done",)
            if was_complete:
                return ("edit",)
            return ("next", next_unanswered(u["a"], k))
        r = update_user(uid, _ans)
        _answer_cb(B, cb)
        u = get_user(uid)
        if r[0] == "next" and r[1] is not None:
            text, kb = question_screen(u, r[1])
            _show(B, cb, text, kb, "checkup:question")
            return True
        if r[0] == "done":
            B.log("checkup_complete", score=score(u["a"]), urgent=urgent(u["a"]))
        text, kb = results_screen(u)
        _show(B, cb, text, kb, "checkup:results")
        return True
    if act in ("res", "fixes", "share"):
        u = get_user(uid)
        if not complete(u["a"]):
            _answer_cb(B, cb, "Finish the questions first.")
            text, kb = home_screen(u, first)
            _show(B, cb, text, kb, "checkup:home")
            return True
        if act == "share":
            if _share_too_soon(uid):
                _answer_cb(B, cb, "Already sent, scroll down.")
                return True
            _answer_cb(B, cb, "Sent below. Forward it to share.")
            B.send(share_text(u), "checkup:share", chat_id=(cb.get("message") or {}).get("chat", {}).get("id") or uid)
            B.log("checkup_share")
            return True
        _answer_cb(B, cb)
        text, kb = results_screen(u) if act == "res" else fixes_screen(u)
        _show(B, cb, text, kb, "checkup:" + act)
        return True
    if act.startswith("fx:"):
        k = _idx(m.group(5))
        u = get_user(uid)
        if k is None or not complete(u["a"]):
            _answer_cb(B, cb, "That button has expired. Type /checkup.")
            return True
        _answer_cb(B, cb)
        text, kb = fix_screen(u, k)
        _show(B, cb, text, kb, "checkup:fix")
        return True
    if act.startswith("ok:"):
        k = _idx(m.group(6))
        if k is None:
            _answer_cb(B, cb, "That button has expired. Type /checkup.")
            return True
        iid = IDS[k]

        def _ok(u):
            if not complete(u["a"]) or u["a"].get(iid) not in ("n", "u"):
                return _NO_SAVE
            before = final_score(u["a"])
            u["a"][iid] = "y"
            if iid not in u["fixed"]:
                u["fixed"].append(iid)
            after = final_score(u["a"])
            u["hist"] = (u["hist"] + [[int(time.time()), after]])[-HISTORY_KEEP:]
            return (before, after)
        r = update_user(uid, _ok)
        if r is _NO_SAVE:
            _answer_cb(B, cb, "Already marked as fixed")
            return True
        _answer_cb(B, cb, "Nice! Score %d \u2192 %d" % r)
        B.log("checkup_fixed", item=iid, score=r[1])
        text, kb = results_screen(get_user(uid))
        _show(B, cb, text, kb, "checkup:results")
        return True
    if act == "redo":
        _answer_cb(B, cb)
        kb = {"inline_keyboard": [[_btn("\u2705 Yes, start over", "redoyes"), _btn("\u274C No, keep it", "home")]]}
        _show(B, cb, "\U0001F501 Start the checkup over?\n\nThis clears your answers. Your past scores are kept so you "
              "can see how much you improved.", kb, "checkup:redo")
        return True
    if act == "redoyes":
        def _redo(u):
            if not u["a"] and not u["fixed"]:
                return _NO_SAVE
            u["a"], u["fixed"], u["started"] = {}, [], int(time.time())
            return True
        update_user(uid, _redo)
        _answer_cb(B, cb)
        u = get_user(uid)
        text, kb = question_screen(u, 0)
        _show(B, cb, text, kb, "checkup:question")
        return True
    if act == "del":
        _answer_cb(B, cb)
        kb = {"inline_keyboard": [[_btn("\U0001F5D1\uFE0F Yes, delete it", "delyes"), _btn("\u274C No, keep it", "home")]]}
        _show(B, cb, "\U0001F5D1\uFE0F Delete your checkup data?\n\nThis removes your answers, fixes and score history "
              "for good. Old checkup screens in this chat stay until you clear the chat.", kb, "checkup:delete")
        return True
    if act == "delyes":
        existed = delete_user(uid)
        _answer_cb(B, cb, "Deleted" if existed else "Nothing saved")
        B.log("checkup_deleted", existed=existed)
        _show(B, cb, "\U0001F5D1\uFE0F Your checkup data is deleted. Type /checkup any time to start fresh.\n\n"
              "Old checkup screens already in this chat stay until you clear the chat (tap the chat name > "
              "\u22EE / More > Clear History).",
              {"inline_keyboard": [[_btn("\u25B6\uFE0F Start a new checkup", "go")]]}, "checkup:deleted")
        return True
    _answer_cb(B, cb)
    return True


on_menu_callback = on_callback
