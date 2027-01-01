#!/usr/bin/env python3
"""/newhere New Member Onboarding Wizard for the Costco Cat ($CCAT) group bot (Dec 30 2026).

A 6-step guided walk-through in a private chat with the bot, one-tap buttons throughout:
  1. What Costco Cat is (facts from costcocat.com, checked on-chain: mint + freeze authority null, supply 1,000,000,000)
  2. Set up a Solana wallet safely (Phantom or Solflare) + seed phrase rules, then a "never share" checkpoint quiz
  3. Fund the wallet: buy SOL on an exchange, withdraw on the Solana network (reuses deposit_check_tg tips)
  4. Buy $CCAT safely: the OFFICIAL CA comes live from the bot (B.CA = config contract_address), never a copy in
     this file; copycat warning, slippage basics, "verify the CA" checkpoint
  5. Stay safe: admins never DM first + safety tools
  6. Join in: group rules (live /rules text), key commands, and a final checklist
Back / Skip / Next on every step. Progress is saved per Telegram user id ONLY (step numbers, quiz position, times) in
data/onboarding_progress.json, so /newhere always resumes where the member left off.

Tool links are mode-aware: a tool command (e.g. /slippagecalc) is only shown when that tool is switched on for this
member; otherwise the always-on /learn topic is shown instead, so nobody is sent to a command that won't answer.
Hooks into guided_tools.py (KEY, COMMANDS, MENU_BUTTON, mode(), run(), RUN_ON_OPEN) plus CALLBACK_PREFIX/on_callback.
In a group, /newhere only replies with one button that opens the private chat. Offline: no network calls.
"""
import json
import os
import random
import secrets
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
KEY = "newhere"
COMMANDS = ("newhere", "onboard")
CALLBACK_PREFIX = "onb:"
CFG_PATH = os.path.join(HERE, "config.json")
STATE_PATH = os.path.join(HERE, "data", "onboarding_progress.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 20}
COOLDOWN_LIMITS = (0.0, 3600.0)
PRUNE_AFTER_SECONDS = 90 * 86400   # L3: drop progress rows not updated in 90+ days
MOD_EXEMPT = False
RUN_ON_OPEN = True
BOT_USERNAME = "CostcopussycatCCAT_bot"
GROUP_URL = "https://t.me/costcopussycat"
SITE_URL = "https://costcocat.com"
ICON = "\U0001F44B"
NAME = "New Here? Start Guide"
MENU_BUTTON = {"text": ICON + " New here? Start", "callback_data": KEY + ":open"}
FOOTER = "Education only. NFA, DYOR. Not affiliated with Costco Wholesale."
TOTAL = 6
TAP_GAP_SECONDS = 0.6
_B58_CA_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")
_CB_RE = re.compile(r"^onb:(home|start|check|rules|reset|resetyes|"
                    r"go:([1-6])|nx:([1-6])|sk:([1-6])|bk:([1-6])|q:([1-6])|a:([1-6]):(\d):(\d):([0-9a-f]{6})|"
                    r"qn:([1-6]):(\d):([0-9a-f]{6})|rq:([1-6]))$")
_AID_RE = re.compile(r"^[0-9a-f]{6}$")

_lock = threading.RLock()
_user_locks = {}
_last_tap = {}

TITLES = {
    1: "What Costco Cat is",
    2: "Set up a Solana wallet safely",
    3: "Fund your wallet with SOL",
    4: "Buy $CCAT safely",
    5: "Stay safe",
    6: "Join in",
}
STEP_ICONS = {1: "\U0001F408", 2: "\U0001F45B", 3: "\U0001F4E5", 4: "\U0001F6D2", 5: "\U0001F6E1\uFE0F", 6: "\U0001F389"}

# Checkpoint quizzes: every answer must be right to pass. "answer" is the index of the right option.
QUIZZES = {
    2: [
        {"q": "Someone says they're a Costco Cat admin. They DM you offering to fix your wallet and ask for your "
              "seed phrase. What do you do?",
         "options": ["Don't reply, never share it, and warn the group",
                     "Send it, admins can be trusted",
                     "Send only half of the words",
                     "Type it into the website they send instead"],
         "answer": 0,
         "explain": "Admins never DM first, and nobody legit ever needs your seed phrase. Whoever has it owns your wallet."},
        {"q": "Where should your seed phrase be kept?",
         "options": ["A screenshot in my photos",
                     "Written on paper, kept offline somewhere safe",
                     "A note in my email",
                     "Pinned in a Telegram chat"],
         "answer": 1,
         "explain": "Screenshots, email and chats can be hacked or synced online. Paper, offline, somewhere safe."},
    ],
    4: [
        {"q": "Another token is called Costco Cat, uses the CCAT ticker and the same cat picture. How do you know "
              "which one is the real $CCAT?",
         "options": ["The one with the most volume",
                     "The one a stranger DMs you",
                     "Its full contract address matches /ca exactly, every character",
                     "The ticker says CCAT"],
         "answer": 2,
         "explain": "Anyone can copy a name, ticker and picture. Only the full contract address is unique."},
    ],
}

# The one-tap safety tools each step can point to: (command, what it does, fallback when that tool is off for this member)
STEP_TOOLS = {
    3: [("depositcheck", "check the network before you send (try: /depositcheck sol)", "/learn gas - Solana fees")],
    4: [("slippagecalc", "see the lowest amount a swap can return at your slippage", "/learn slippage - what slippage is"),
        ("safescan", "safety report for any token CA", "/learn verifyca - how to check a CA")],
    5: [("cryptoacademy", "12 short lessons with quizzes and a certificate", "/learn dms - why admins never DM first"),
        ("isitscam", "check a link, wallet or handle against our scam list", "/learn wallet - seed phrase safety"),
        ("safescan", "safety report for any token CA", None),
        ("walletcheck", "health check for your PUBLIC wallet address", None)],
}

# ---------- config ----------
def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            top = json.load(f)
        section = top.get("onboarding_wizard") if isinstance(top, dict) else None
        if isinstance(section, dict):
            c.update(section)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("onboarding config read failed: %s\n" % type(e).__name__)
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
    return ICON + " " + NAME + ": tap /newhere to start or continue."


def redact_for_log(text):
    s = str(text or "").strip()
    m = re.match(r"(?i)^/(newhere|onboard)(?:@\w+)?(?![A-Za-z0-9_])(.*)$", s, re.S)
    if m and m.group(2).strip():
        return "/" + m.group(1).lower() + " [input not logged]"
    return None


def mod_input_ok(rest):
    return False


def deep_link():
    return "https://t.me/%s?start=%s" % (BOT_USERNAME, KEY)


def welcome_markup():
    """One-button keyboard for the group welcome message, only while the wizard is public (else None)."""
    if mode() != "public":
        return None
    return {"inline_keyboard": [[{"text": ICON + " New here? Start", "url": deep_link()}]]}


# ---------- live facts from the bot (never a hardcoded CA) ----------
def _top_cfg(B):
    c = getattr(B, "CFG", None)
    if isinstance(c, dict):
        return c
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            top = json.load(f)
        return top if isinstance(top, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


def official_ca(B):
    """The bot's own CA constant (bot.CA, loaded from config contract_address). None if it is missing or malformed."""
    ca = getattr(B, "CA", None)
    if not ca:
        ca = _top_cfg(B).get("contract_address")
    ca = str(ca or "").strip()
    return ca if _B58_CA_RE.match(ca) else None


def official_buy_url(B):
    """The official EmberCurve page from config embercurve_url, only if it points at the official CA."""
    ca = official_ca(B)
    url = str(_top_cfg(B).get("embercurve_url") or "").strip()
    if ca and url.startswith("https://embercurve.fun/") and url.rstrip("/").endswith("/" + ca):
        return url
    return None


def rules_text(B):
    """The live /rules text (config text.rules), so the wizard always matches /rules."""
    texts = _top_cfg(B).get("text")
    t = texts.get("rules") if isinstance(texts, dict) else None
    if not t:
        txt = getattr(B, "TXT", None)
        t = txt.get("rules") if isinstance(txt, dict) else None
    return str(t or "Type /rules in the group for the full list.")


def _deposit_tips():
    """Reuse the /depositcheck SOL note and checklist so both tools always say the same thing."""
    try:
        import deposit_check_tg as DC
        title, fact, tip = DC.COINS["sol"]
        return [title + ": " + fact, tip], list(DC.CHECKLIST)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("onboarding: deposit tips unavailable: %s\n" % type(e).__name__)
        return [], ["Send a small test amount first.", "Check the whole address, not just the start and end."]


def _tool_allowed(B, frm, cmd):
    try:
        import guided_tools
        t = guided_tools._by_cmd(cmd)
        return t is not None and guided_tools._allowed(t, B, {"from": frm or {}})
    except Exception:  # noqa: BLE001
        return False


def tool_lines(B, frm, step):
    out = []
    for cmd, desc, fallback in STEP_TOOLS.get(step, []):
        if _tool_allowed(B, frm, cmd):
            out.append("/%s - %s" % (cmd, desc))
        elif fallback and fallback not in out:
            out.append(fallback)
    return out


# ---------- progress store (Telegram user id -> step numbers only) ----------
def _empty():
    return {"version": 1, "users": {}}


def _load():
    try:
        with open(STATE_PATH, encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d, dict) and isinstance(d.get("users"), dict):
            return d
        raise ValueError("bad shape")
    except FileNotFoundError:
        return _empty()
    except Exception as e:  # noqa: BLE001 - keep the broken file for inspection, never overwrite it silently
        bad = STATE_PATH + ".corrupt-%d" % int(time.time())
        try:
            os.replace(STATE_PATH, bad)
        except OSError:
            pass
        sys.stderr.write("onboarding: progress file unreadable (%s), moved aside\n" % type(e).__name__)
        return _empty()


def _prune(d, now=None):
    """L3: remove progress rows not updated in PRUNE_AFTER_SECONDS. Returns how many were removed."""
    now = int(time.time()) if now is None else now
    users = d.get("users") or {}
    old = [k for k, u in users.items()
           if not isinstance(u, dict) or not isinstance(u.get("updated"), int) or now - u["updated"] > PRUNE_AFTER_SECONDS]
    for k in old:
        users.pop(k, None)
    return len(old)


def delete_user(uid):
    """L3: 'Start over' removes the member's row entirely (user id and timestamps included)."""
    with _lock, _FileLock():
        d = _load()
        d["users"].pop(str(int(uid)), None)
        _prune(d)
        _save(d)


def _save(d):
    folder = os.path.dirname(STATE_PATH)
    os.makedirs(folder, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".onboarding_", dir=folder)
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


class _FileLock:
    def __enter__(self):
        os.makedirs(os.path.dirname(STATE_PATH), exist_ok=True)
        self.f = open(STATE_PATH + ".lock", "a")  # noqa: SIM115
        if fcntl is not None:
            fcntl.flock(self.f, fcntl.LOCK_EX)
        return self

    def __exit__(self, *a):
        try:
            if fcntl is not None:
                fcntl.flock(self.f, fcntl.LOCK_UN)
        finally:
            self.f.close()


def _new_user():
    now = int(time.time())
    return {"step": 0, "done": [], "skipped": [], "quiz": None, "finished": False, "started": now, "updated": now}


def _clean_user(u):
    if not isinstance(u, dict):
        return _new_user()
    out = _new_user()
    st = u.get("step")
    out["step"] = st if isinstance(st, int) and 0 <= st <= TOTAL else 0
    for k in ("done", "skipped"):
        v = u.get(k) if isinstance(u.get(k), list) else []
        out[k] = sorted({x for x in v if isinstance(x, int) and 1 <= x <= TOTAL})
    out["skipped"] = [x for x in out["skipped"] if x not in out["done"]]
    qz = u.get("quiz")
    if (isinstance(qz, dict) and qz.get("s") in QUIZZES and isinstance(qz.get("qi"), int)
            and 0 <= qz["qi"] < len(QUIZZES[qz["s"]]) and qz.get("picked") in (None, 0, 1, 2, 3)):
        out["quiz"] = {"s": qz["s"], "qi": qz["qi"], "picked": qz.get("picked")}
        n = len(QUIZZES[qz["s"]][qz["qi"]]["options"])
        o = qz.get("order")
        if isinstance(o, list) and len(o) == n and sorted(x for x in o if isinstance(x, int)) == list(range(n)):
            out["quiz"]["order"] = list(o)
        a = qz.get("aid")
        if isinstance(a, str) and _AID_RE.match(a):
            out["quiz"]["aid"] = a
    out["finished"] = bool(u.get("finished"))
    for k in ("started", "updated"):
        if isinstance(u.get(k), int):
            out[k] = u[k]
    return out


def get_user(uid):
    with _lock:
        return _clean_user(_load()["users"].get(str(int(uid))))


def update_user(uid, fn):
    with _lock, _FileLock():
        d = _load()
        u = _clean_user(d["users"].get(str(int(uid))))
        res = fn(u)
        u["updated"] = int(time.time())
        d["users"][str(int(uid))] = u
        _prune(d)
        _save(d)
        return res


def new_order(step, qi):
    """L2: a fresh random display order for one question's options (original option indexes)."""
    order = list(range(len(QUIZZES[step][qi]["options"])))
    random.SystemRandom().shuffle(order)
    return order


def new_aid():
    """N1: a short id for one shuffle, put in that question message's answer / next buttons."""
    return secrets.token_hex(3)


def quiz_aid(qz):
    a = (qz or {}).get("aid")
    return a if isinstance(a, str) and _AID_RE.match(a) else None


def quiz_order(qz, step, qi):
    """The stored display order for this question, or the original order if none is stored (older rows)."""
    n = len(QUIZZES[step][qi]["options"])
    o = (qz or {}).get("order")
    if isinstance(o, list) and len(o) == n and sorted(o) == list(range(n)):
        return list(o)
    return list(range(n))


def _mark(u, step, how):
    if how == "done":
        if step not in u["done"]:
            u["done"].append(step)
        u["skipped"] = [x for x in u["skipped"] if x != step]
    elif step not in u["done"] and step not in u["skipped"]:
        u["skipped"].append(step)
    u["done"].sort()
    u["skipped"].sort()


# ---------- screens ----------
def _btn(text, data):
    return {"text": text, "callback_data": CALLBACK_PREFIX + data}


def _bar(u, current=None):
    cells = []
    for s in range(1, TOTAL + 1):
        if s in u["done"]:
            cells.append("\U0001F7E9")
        elif s == current:
            cells.append("\U0001F7E8")
        else:
            cells.append("\u2B1C")
    return "".join(cells)


def _nav(step, next_label=None, next_data=None):
    back = _btn("\u2B05\uFE0F Back", "bk:%d" % step) if step > 1 else _btn("\u2B05\uFE0F Back", "home")
    nxt = _btn(next_label or "Next \u27A1\uFE0F", next_data or "nx:%d" % step)
    return [[back, _btn("\u23ED\uFE0F Skip", "sk:%d" % step), nxt]]


def home_screen(u):
    lines = [ICON + " Welcome to Costco Cat ($CCAT)!", ""]
    rows = []
    if not u["step"] and not u["done"] and not u["skipped"]:
        lines += ["New to crypto or to Costco Cat? This guide walks you through it in 6 short steps, one tap at a time:", ""]
        lines += ["%s %d. %s" % (STEP_ICONS[s], s, TITLES[s]) for s in range(1, TOTAL + 1)]
        lines += ["", "About 5 minutes. Your progress is saved, so you can stop and come back any time with /newhere.",
                  "You never need to type anything here. Never send anyone your seed phrase."]
        rows.append([_btn("\u25B6\uFE0F Start", "start")])
    else:
        nxt = resume_step(u)
        lines += ["Progress: %d/%d steps done" % (len(u["done"]), TOTAL), _bar(u, nxt), ""]
        if u.get("quiz"):
            lines.append("\u23F8\uFE0F You were in the Step %d checkpoint." % u["quiz"]["s"])
            rows.append([_btn("\u25B6\uFE0F Resume the checkpoint", "q:%d" % u["quiz"]["s"])])
        if nxt:
            lines.append("Pick up at Step %d: %s" % (nxt, TITLES[nxt]))
            if not (u.get("quiz") and u["quiz"]["s"] == nxt):
                rows.append([_btn("\u25B6\uFE0F Continue: Step %d" % nxt, "go:%d" % nxt)])
        else:
            skipped = [s for s in u["skipped"] if s not in u["done"]]
            if skipped:
                s0 = min(skipped)
                lines.append("You skipped %d step%s. Want to go back to %s?" % (
                    len(skipped), "" if len(skipped) == 1 else "s",
                    "it" if len(skipped) == 1 else "the first one"))
                lines.append("Skipped: Step %d: %s" % (s0, TITLES[s0]))
                rows.append([_btn("\u21A9\uFE0F Go to Step %d" % s0, "go:%d" % s0)])
            else:
                lines.append("\U0001F389 You've been through every step.")
        rows.append([_btn("\u2705 My checklist", "check")])
        rows.append([_btn("\U0001F501 Start over", "reset")])
    lines += ["", FOOTER]
    return "\n".join(lines), {"inline_keyboard": rows}


def resume_step(u):
    """The step to continue from: the saved step, else the first step not done/skipped, else None."""
    if 1 <= u["step"] <= TOTAL and not u.get("finished"):
        return u["step"]
    for s in range(1, TOTAL + 1):
        if s not in u["done"] and s not in u["skipped"]:
            return s
    return None


def _head(u, step):
    return ["%s Step %d of %d \u00B7 %s" % (STEP_ICONS[step], step, TOTAL, TITLES[step]), _bar(u, step), ""]


def step_screen(B, frm, u, step):
    lines = _head(u, step)
    extra_rows = []
    next_label = next_data = None
    if step == 1:
        lines += [
            "Costco Cat ($CCAT) is a community meme coin on the Solana blockchain.", "",
            "\u2022 On-chain name: Costco Pussy Cat \u00B7 ticker: CCAT",
            "\u2022 Total supply: 1,000,000,000",
            "\u2022 Launched on the EmberCurve (Ember) launchpad",
            "\u2022 Mint and freeze authority are both disabled, so no new $CCAT can be created and no wallet can be "
            "frozen. Anyone can check this on a Solana explorer.",
            "\u2022 The lead developer, Mike Graham, is publicly named.",
            "\u2022 Rewards: wallets in the top 2,000 holding at least 0.005% of supply (50,000 $CCAT) earn $COST "
            "rewards automatically, in proportion to how much they hold. The creator wallet is excluded. Rewards "
            "come from the 2% tax and depend on trading activity, so they are not guaranteed.", "",
            "Official website: " + SITE_URL,
            "Meme coins are high risk. Only use money you can afford to lose.",
        ]
        extra_rows.append([{"text": "\U0001F310 costcocat.com", "url": SITE_URL}])
    elif step == 2:
        lines += [
            "A wallet app holds your crypto. Two popular Solana wallets are Phantom and Solflare.", "",
            "1. Get it only from the official site (phantom.com or solflare.com) or your phone's official app "
            "store. Type the address yourself. Fake wallet apps and fake ads exist.",
            "2. Create a new wallet and set a strong password.",
            "3. The app shows you a recovery phrase (seed phrase) of 12 or 24 words. Write it on paper.",
            "4. Your public address (the Receive button) is safe to share. Your seed phrase never is.", "",
            "\U0001F510 Seed phrase rules:",
            "\u2022 Whoever has your seed phrase owns your wallet.",
            "\u2022 Never share it, screenshot it, or type it into any website, bot or form.",
            "\u2022 Nobody legit will ever ask for it. Not admins, not \"support\", not your wallet app.",
            "\u2022 Keep it offline somewhere safe. If you lose it and your device, nobody can get your wallet back.", "",
            "Next: a quick 2-question \"never share\" checkpoint.",
        ]
        next_label, next_data = "\U0001F9E9 Checkpoint \u27A1\uFE0F", "q:2"
    elif step == 3:
        facts, checklist = _deposit_tips()
        lines += [
            "You need SOL (Solana's coin) in your wallet to pay Solana network fees. The $CCAT pool on EmberCurve "
            "is priced in COST (a tokenized Costco stock), not SOL, so a buy is paid in COST. If you start with "
            "only SOL, swap some SOL for COST first, for example with the swap in your wallet, and keep some SOL "
            "for fees. Always check the trade screen to see exactly what you will pay with before you confirm.", "",
            "1. Buy SOL on a well-known exchange that is allowed where you live.",
            "2. In your wallet, tap Receive, pick Solana, and copy your address.",
            "3. On the exchange, choose Withdraw \u2192 SOL. For the network, pick Solana (SOL).",
            "4. Paste your address (see the tips below before you send).",
            "5. Keep a little extra SOL in your wallet. Solana fees are tiny, but you can't move or sell anything "
            "without some SOL. The first time you hold a new token, a small deposit (about 0.002 SOL) opens a "
            "token account. It is refundable if you later close that token account.", "",
            "\U0001F4E5 Deposit Network Check tips:",
        ]
        lines += ["\u2022 " + x for x in facts + checklist]
    elif step == 4:
        ca = official_ca(B)
        buy = official_buy_url(B)
        if ca:
            lines += ["\u2705 Official $CCAT contract address (Solana):", ca, ""]
            extra_rows.append([{"text": "\U0001F4CB Copy the official CA", "copy_text": {"text": ca}}])
        else:
            lines += ["\u2705 Get the official contract address with /ca.", ""]
        lines += [
            "\u26A0\uFE0F Copycats: other tokens use the CCAT ticker, the name and the cat picture. Only the full "
            "contract address (CA) is unique. Match every character, not just the first and last few.", "",
            "How to buy:",
            "1. Only take the CA from /ca, the pinned post or costcocat.com. Never from a DM.",
            "2. Open the official EmberCurve page" + (" (same link as /ca): " + buy if buy else " from /ca."),
            "3. Connect your wallet and check the token's address matches the CA above.",
            "4. Before you confirm, check slippage and price impact. Slippage is the gap between the price you "
            "expect and the price you get. Too low and the swap can fail; too high and you can get a bad fill, "
            "and bots can sandwich your trade.",
            "5. Read what your wallet asks you to sign, then approve.",
        ]
        if buy:
            extra_rows.append([{"text": "\U0001F4C8 Official EmberCurve page", "url": buy}])
        next_label, next_data = "\U0001F9E9 Checkpoint \u27A1\uFE0F", "q:4"
    elif step == 5:
        lines += [
            "\U0001F6AB Admins never DM first. Anyone who DMs you offering \"support\", an \"airdrop claim\" or a "
            "wallet fix is an impersonator.",
            "\u2022 Check the @username, not just the display name.",
            "\u2022 Never click links or connect your wallet because of a DM.",
            "\u2022 If a site asks you to \"pay gas\" to claim something, it's a wallet-drainer.",
            "\u2022 Got a weird DM? Don't reply. Report it and tell the group so others are warned.",
        ]
    elif step == 6:
        lines += [
            "You're ready! Say hi in the group and tell us what brought you to Costco Cat \U0001F44B", "",
            "Handy commands:",
            "/ca - official contract address",
            "/rules - group rules",
            "/socials - official links",
            "/learn - quick crypto lessons",
            "/tools - free safety tools",
            "/help - every command",
        ]
        extra_rows.append([_btn("\U0001F4CC Show the group rules", "rules")])
        extra_rows.append([{"text": "\U0001F4AC Open the Costco Cat group", "url": GROUP_URL}])
        next_label, next_data = "\u2705 Finish: my checklist", "nx:6"
    tools = tool_lines(B, frm, step)
    if tools:
        lines += ["", "\U0001F9F0 One-tap help:"] + tools
    lines += ["", FOOTER]
    return "\n".join(lines), {"inline_keyboard": extra_rows + _nav(step, next_label, next_data)}


def question_screen(step, qi, order=None, aid=None):
    """Options are shown in the stored display order; each button carries its display position and the
    shuffle id (N1), so a tap on an older question message can't be scored against a newer shuffle."""
    q = QUIZZES[step][qi]
    order = quiz_order({"order": order}, step, qi)
    aid = quiz_aid({"aid": aid}) or "000000"
    n = len(QUIZZES[step])
    lines = ["\U0001F9E9 Step %d checkpoint \u00B7 question %d of %d" % (step, qi + 1, n), "", q["q"], ""]
    lines += ["%s. %s" % ("ABCD"[i], q["options"][o]) for i, o in enumerate(order)]
    rows = [[_btn("ABCD"[i], "a:%d:%d:%d:%s" % (step, qi, i, aid)) for i in range(len(order))]]
    rows.append([_btn("\u2B05\uFE0F Back to Step %d" % step, "go:%d" % step)])
    return "\n".join(lines), {"inline_keyboard": rows}


def feedback_screen(step, qi, picked, order=None, aid=None):
    """picked is the display position tapped. L2: a wrong answer does not reveal the right one."""
    q = QUIZZES[step][qi]
    order = quiz_order({"order": order}, step, qi)
    right_pos = order.index(q["answer"])
    right = picked == right_pos
    if right:
        lines = ["\u2705 Right!", "", "Answer: %s. %s" % ("ABCD"[right_pos], q["options"][q["answer"]]), q["explain"]]
    else:
        lines = ["\u274C Not quite.", "", q["explain"], "",
                 "Re-read it, then try the checkpoint again. The answers will be in a new order."]
    if right and qi + 1 < len(QUIZZES[step]):
        rows = [[_btn("Next question \u27A1\uFE0F", "qn:%d:%d:%s" % (step, qi, quiz_aid({"aid": aid}) or "000000"))]]
    elif right:
        nxt = step + 1
        lines += ["", "\U0001F389 Checkpoint passed!"]
        rows = [[_btn("Next: Step %d \u27A1\uFE0F" % nxt, "go:%d" % nxt)]]
    else:
        rows = [[_btn("\U0001F501 Try the checkpoint again", "rq:%d" % step)],
                [_btn("\u2B05\uFE0F Re-read Step %d" % step, "go:%d" % step)]]
    return "\n".join(lines), {"inline_keyboard": rows}


CHECKLIST_ITEMS = [
    "Seed phrase written on paper and kept offline. Never shared, never screenshotted.",
    "Wallet app installed from the official site or app store only.",
    "SOL withdrawn on the Solana network, small test first.",
    "Official CA from /ca or costcocat.com, matched character by character.",
    "Admins never DM first. Any DM offering help is a scam.",
    "Rules read, and you said hi in the group.",
]


def checklist_screen(u, B=None, frm=None):
    lines = ["\u2705 Your Costco Cat starter checklist", "", "Guide steps:"]
    for s in range(1, TOTAL + 1):
        mark = "\u2705" if s in u["done"] else ("\u23ED\uFE0F skipped" if s in u["skipped"] else "\u2B1C")
        lines.append("%s %d. %s" % (mark, s, TITLES[s]))
    lines += ["", "Before you buy, make sure:"] + ["\u2610 " + x for x in CHECKLIST_ITEMS]
    more = "/cryptoacademy, /learn and /tools" if B is not None and _tool_allowed(B, frm, "cryptoacademy") else "/learn and /tools"
    lines += ["", "Keep learning: %s. Welcome to the warehouse \U0001F431" % more, "", FOOTER]
    rows = []
    open_steps = [s for s in range(1, TOTAL + 1) if s not in u["done"]]
    if open_steps:
        rows.append([_btn("\u21A9\uFE0F Go to Step %d" % open_steps[0], "go:%d" % open_steps[0])])
    rows.append([{"text": "\U0001F4AC Open the Costco Cat group", "url": GROUP_URL}])
    rows.append([_btn("\U0001F3E0 Guide home", "home")])
    return "\n".join(lines), {"inline_keyboard": rows}


def rules_screen(B):
    return rules_text(B), {"inline_keyboard": [[_btn("\u2B05\uFE0F Back to Step 6", "go:6")]]}


# ---------- Telegram helpers ----------
def _answer_cb(B, cb, text=None):
    try:
        p = {"callback_query_id": cb.get("id")}
        if text:
            p["text"] = text
        B.act("answerCallbackQuery", "onboarding_tap", **p)
    except Exception:  # noqa: BLE001
        sys.stderr.write("onboarding: could not answer tap\n")


_EDIT_GONE = ("message to edit not found", "message can't be edited", "message can\u2019t be edited",
              "message_id_invalid", "message to be edited not found", "message identifier is not specified")


def _show(B, cb, text, markup, why):
    """Edit the message the button was on. L9: send a new message only if that message is gone or can't be
    edited; on other failures (e.g. a 429 rate limit) do nothing, so screens never stack up as duplicates."""
    msg = cb.get("message") or {}
    chat_id = (msg.get("chat") or {}).get("id")
    mid = msg.get("message_id")
    if chat_id is not None and mid is not None:
        try:
            res = B.act("editMessageText", why, chat_id=chat_id, message_id=int(mid), text=text, reply_markup=markup,
                        link_preview_options={"is_disabled": True})
        except Exception as e:  # noqa: BLE001
            sys.stderr.write("onboarding: edit failed (%s), no new message sent\n" % type(e).__name__)
            return None
        if not isinstance(res, dict) or not res:   # N2: empty result = failure, never stack a new screen
            try:
                B.log("onboarding_edit_failed", error="empty response")
            except Exception as e:  # noqa: BLE001
                sys.stderr.write("onboarding: could not log edit failure (%s)\n" % type(e).__name__)
            return res
        desc = str(res.get("description") or "").lower()
        if res.get("ok") or "not modified" in desc:
            return res
        if not any(g in desc for g in _EDIT_GONE):
            try:
                B.log("onboarding_edit_failed", error=desc[:80])
            except Exception as e:  # noqa: BLE001
                sys.stderr.write("onboarding: could not log edit failure (%s)\n" % type(e).__name__)
            return res
    uid = (cb.get("from") or {}).get("id")
    return B.send(text, why, chat_id=chat_id if chat_id is not None else uid, reply_markup=markup)


# L1: per-user cooldown for the group /newhere button reply
_group_last = {}


def group_cooldown_seconds():
    try:
        v = float(cfg().get("user_cooldown_seconds", 20))
    except (TypeError, ValueError):
        v = 20.0
    return max(COOLDOWN_LIMITS[0], min(v, COOLDOWN_LIMITS[1]))


def group_cooldown_hit(uid):
    """True if this user got the group button reply less than the cooldown ago (then nothing new is posted)."""
    secs = group_cooldown_seconds()
    if secs <= 0 or not uid:
        return False
    now = time.monotonic()
    with _lock:
        last = _group_last.get(uid)
        if last is not None and now - last < secs:
            return True
        if len(_group_last) > 5000:
            for k in [k for k, t in _group_last.items() if now - t >= secs]:
                _group_last.pop(k, None)
        _group_last[uid] = now
    return False


def _user_lock(uid):
    with _lock:
        lk = _user_locks.get(uid)
        if lk is None:
            if len(_user_locks) > 5000:
                _user_locks.clear()
            lk = _user_locks[uid] = threading.Lock()
        return lk


def _too_fast(uid, data):
    now = time.monotonic()
    with _lock:
        last = _last_tap.get(uid)
        _last_tap[uid] = (data, now)
        if len(_last_tap) > 5000:
            _last_tap.clear()
    return bool(last and last[0] == data and now - last[1] < TAP_GAP_SECONDS)


def _secret(rest):
    s = str(rest or "").strip()
    if not s:
        return False
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("onboarding strict secret check failed: %s\n" % type(e).__name__)
    try:
        import guided_tools
        return bool(guided_tools._secret(s))
    except Exception:  # noqa: BLE001
        return len(s.split()) >= 12 or len(s) >= 64


_pasted_secret = _secret


def run_secret_refusal(B, msg, private):
    try:
        import guided_base as GB
        GB.delete(B, msg, private, "onboarding_secret_paste")
        GB.send(B, msg, "\U0001F6D1 STOP. That looks like a seed phrase or private key. I deleted it if I could. Never "
                "share it with anyone, not even a bot. This guide never needs anything typed, just tap the buttons.",
                private, "onboarding_secret_warning")
    except Exception as e:  # noqa: BLE001
        B.log("onboarding_error", error=type(e).__name__)
    B.log("onboarding_secret_refused", private=private)
    return True


# ---------- entry points ----------
def run(B, msg, rest, private):
    """/newhere, /onboard, /start newhere or the menu button. Group: one button to the private chat, nothing else."""
    frm = msg.get("from") or {}
    if not allowed(B, frm):
        return False
    if rest and _secret(rest):
        return run_secret_refusal(B, msg, private)
    if not private:
        if group_cooldown_hit(frm.get("id")):   # L1
            B.log("onboarding_group_cooldown")
            return True
        markup = {"inline_keyboard": [[{"text": ICON + " New here? Start", "url": deep_link()}]]}
        try:
            import guided_base as GB
            GB.send(B, msg, ICON + " Tap below to open the Costco Cat starter guide in a private chat with me.",
                    False, "command:/newhere:group", markup=markup)
        except Exception as e:  # noqa: BLE001
            B.log("onboarding_error", error=type(e).__name__)
        return True
    uid = frm.get("id")
    if not uid:
        return False
    with _user_lock(uid):
        text, kb = home_screen(get_user(uid))
    B.send(text, "private:/newhere", chat_id=(msg.get("chat") or {}).get("id") or uid, reply_markup=kb)
    B.log("onboarding_open")
    return True


def on_callback(B, cb):
    data = str(cb.get("data") or "")
    frm = cb.get("from") or {}
    uid = frm.get("id")
    m = _CB_RE.match(data)
    if not m or not uid:
        _answer_cb(B, cb, "That button has expired. Type /newhere.")
        return True
    if not allowed(B, frm):
        _answer_cb(B, cb, "The starter guide is switched off right now.")
        return True
    msg = cb.get("message") or {}
    if (msg.get("chat") or {}).get("type") != "private":
        try:
            B.act("answerCallbackQuery", "onboarding_open_private", callback_query_id=cb.get("id"), url=deep_link())
        except Exception:  # noqa: BLE001
            sys.stderr.write("onboarding: could not answer tap\n")
        return True
    if _too_fast(uid, data):
        _answer_cb(B, cb)
        return True
    with _user_lock(uid):
        try:
            return _handle(B, cb, m, uid, frm)
        except Exception as e:  # noqa: BLE001
            B.log("onboarding_error", error=type(e).__name__)
            _answer_cb(B, cb, "Something went wrong. Please try /newhere again.")
            return True


def _go(B, cb, frm, uid, step, why):
    def _set(u):
        u["step"] = step
        u["finished"] = False
        if u.get("quiz") and u["quiz"]["s"] != step:
            u["quiz"] = None
        return dict(u)
    u = _clean_user(update_user(uid, _set))
    _answer_cb(B, cb)
    text, kb = step_screen(B, frm, u, step)
    _show(B, cb, text, kb, why)
    return True


def _finish(B, cb, uid):
    def _fin(u):
        u["step"] = 0
        u["finished"] = True
        u["quiz"] = None
        return dict(u)
    u = _clean_user(update_user(uid, _fin))
    _answer_cb(B, cb, "Guide complete!")
    text, kb = checklist_screen(u, B, (cb.get("from") or {}))
    _show(B, cb, text, kb, "onboarding:checklist")
    B.log("onboarding_finished", done=len(u["done"]))
    return True


def _handle(B, cb, m, uid, frm):
    act = m.group(1)
    if act == "home":
        _answer_cb(B, cb)
        text, kb = home_screen(get_user(uid))
        _show(B, cb, text, kb, "onboarding:home")
        return True
    if act == "start":
        return _go(B, cb, frm, uid, 1, "onboarding:step")
    if act == "check":
        _answer_cb(B, cb)
        text, kb = checklist_screen(get_user(uid), B, frm)
        _show(B, cb, text, kb, "onboarding:checklist")
        return True
    if act == "rules":
        _answer_cb(B, cb)
        text, kb = rules_screen(B)
        _show(B, cb, text, kb, "onboarding:rules")
        return True
    if act == "reset":
        _answer_cb(B, cb)
        kb = {"inline_keyboard": [[_btn("\u2705 Yes, start over", "resetyes"), _btn("\u274C No, keep it", "home")]]}
        _show(B, cb, "\U0001F501 Start the guide over? This clears your saved steps.", kb, "onboarding:reset")
        return True
    if act == "resetyes":
        delete_user(uid)   # L3
        _answer_cb(B, cb, "Progress cleared")
        text, kb = home_screen(get_user(uid))
        _show(B, cb, text, kb, "onboarding:reset_done")
        return True
    if m.group(2):   # go to step
        return _go(B, cb, frm, uid, int(m.group(2)), "onboarding:step")
    if m.group(3) or m.group(4):   # next (done) / skip
        step = int(m.group(3) or m.group(4))
        how = "done" if m.group(3) else "skip"
        if how == "done" and step in QUIZZES:   # a checkpoint step is only "done" by passing its checkpoint
            return _start_quiz(B, cb, uid, step)
        update_user(uid, lambda u: _mark(u, step, how))
        if step >= TOTAL:
            return _finish(B, cb, uid)
        return _go(B, cb, frm, uid, step + 1, "onboarding:step")
    if m.group(5):   # back
        step = int(m.group(5))
        return _go(B, cb, frm, uid, max(1, step - 1), "onboarding:step")
    if m.group(6):   # start or resume checkpoint
        step = int(m.group(6))
        if step not in QUIZZES:
            _answer_cb(B, cb, "That step has no checkpoint.")
            return True
        return _start_quiz(B, cb, uid, step)
    if m.group(14):   # L2: retry after a wrong answer, always with a fresh shuffle
        step = int(m.group(14))
        if step not in QUIZZES:
            _answer_cb(B, cb, "That step has no checkpoint.")
            return True
        update_user(uid, lambda u: u.__setitem__("quiz", None))
        return _start_quiz(B, cb, uid, step)
    if m.group(7):   # answer
        step, qi, picked, aid = int(m.group(7)), int(m.group(8)), int(m.group(9)), m.group(10)
        if step not in QUIZZES or not (0 <= qi < len(QUIZZES[step])) or not (0 <= picked < len(QUIZZES[step][qi]["options"])):
            _answer_cb(B, cb, "That button has expired.")
            return True
        shown = {}

        def _answer(u):
            qz = u.get("quiz")
            if not (qz and qz["s"] == step and qz["qi"] == qi):
                return "stale"
            if quiz_aid(qz) != aid:
                return "oldshuffle"   # N1: tap belongs to an older question message
            if qz.get("picked") is not None:
                return "dup"
            order = quiz_order(qz, step, qi)
            qz["order"] = order
            qz["picked"] = picked
            shown["order"] = order
            shown["aid"] = quiz_aid(qz)
            right = order[picked] == QUIZZES[step][qi]["answer"]
            if not right:
                u["quiz"] = None   # a wrong answer restarts the checkpoint
            elif qi + 1 >= len(QUIZZES[step]):
                u["quiz"] = None
                _mark(u, step, "done")
                u["step"] = min(step + 1, TOTAL)
            return "right" if right else "wrong"
        r = update_user(uid, _answer)
        if r == "stale":
            _answer_cb(B, cb, "That question is closed.")
            text, kb = home_screen(get_user(uid))
            _show(B, cb, text, kb, "onboarding:stale")
            return True
        if r == "oldshuffle":
            _answer_cb(B, cb, "That button has expired.")
            return True
        if r == "dup":
            _answer_cb(B, cb, "Already answered")
            return True
        _answer_cb(B, cb)
        text, kb = feedback_screen(step, qi, picked, shown.get("order"), shown.get("aid"))
        _show(B, cb, text, kb, "onboarding:feedback")
        B.log("onboarding_quiz_answer", step=step, q=qi, right=(r == "right"))
        return True
    if m.group(11):   # next question
        step, qi, aid = int(m.group(11)), int(m.group(12)), m.group(13)

        def _nq(u):
            qz = u.get("quiz")
            if not (qz and qz["s"] == step and qz["qi"] == qi and qz.get("picked") is not None):
                return None
            if quiz_aid(qz) != aid:
                return "oldshuffle"
            qz["qi"], qz["picked"] = qi + 1, None
            qz["order"] = new_order(step, qi + 1)
            qz["aid"] = new_aid()
            return dict(qz)
        nq = update_user(uid, _nq)
        if nq == "oldshuffle":
            _answer_cb(B, cb, "That button has expired.")
            return True
        if nq is None or step not in QUIZZES or nq["qi"] >= len(QUIZZES[step]):
            _answer_cb(B, cb, "Already done")
            return True
        _answer_cb(B, cb)
        text, kb = question_screen(step, nq["qi"], nq.get("order"), nq.get("aid"))
        _show(B, cb, text, kb, "onboarding:question")
        return True
    _answer_cb(B, cb)
    return True


def _start_quiz(B, cb, uid, step):
    def _start(u):
        qz = u.get("quiz")
        if not (qz and qz["s"] == step):
            u["quiz"] = qz = {"s": step, "qi": 0, "picked": None, "order": new_order(step, 0), "aid": new_aid()}
        elif not qz.get("order"):
            qz["order"] = new_order(step, qz["qi"])
        if not quiz_aid(qz):
            qz["aid"] = new_aid()
        u["step"] = step
        return dict(qz)
    qz = update_user(uid, _start)
    _answer_cb(B, cb)
    if qz.get("picked") is not None:
        text, kb = feedback_screen(step, qz["qi"], qz["picked"], qz.get("order"), qz.get("aid"))
    else:
        text, kb = question_screen(step, qz["qi"], qz.get("order"), qz.get("aid"))
    _show(B, cb, text, kb, "onboarding:question")
    return True


on_menu_callback = on_callback
