#!/usr/bin/env python3
"""/cryptotax (alias /taxbasics) Crypto Tax Basics for Canada, for the Costco Cat ($CCAT) group bot (Dec 30 2026).

EDUCATION ONLY, NOT TAX ADVICE. A plain-English walk-through of how the Canada Revenue Agency (CRA) says crypto-asset
transactions are taxed, in a private chat with the bot. Every point cites the official CRA page it comes from; every
page was fetched and checked on Dec 30, 2026 (CHECKED_ON), and each screen shows that date stamp and the CRA page dates.
Facts that could not be verified on a CRA page were left out (for example airdrops, lost or stolen crypto, DeFi).

Topics (one-tap menu): when crypto is taxable (dispositions, own-wallet transfers, crypto-to-crypto, paying with
crypto, gifts), capital gain vs business income (the CRA factors), calculating a capital gain (with CRA's own example
and the Schedule 3 lines), adjusted cost base and average cost for identical properties, capital losses (half
deductible against gains only, carry back 3 years / forward indefinitely, superficial loss 30-day rule), staking and
mining rewards, valuing in Canadian dollars, records to keep (6 years), and a quick 5-question check.
Each topic has the CRA sources as buttons. Links to /buyjournal, /selljournal and /realizedgain for tracking.

Stateless: nothing is saved; logs hold only the topic name. In a group, /cryptotax replies with one button that opens
the private chat (per-user and per-chat cooldown, the button deletes itself). Fully offline (no network calls).
Seed phrases and private keys pasted after the command are refused (bip39_ratio.pasted_secret = dm_secret_guard +
BIP39 ratio, then guided_tools._secret), deleted when possible and never echoed or logged.
Moderation: never exempts anything from moderation (mod_input_ok is always False).
Config: config.json -> "crypto_tax_basics": {"mode": "off|admins|public", "group_user_cooldown_seconds": 60,
"group_chat_cooldown_seconds": 60, "group_delete_seconds": 120}. Edit live, no restart.
"""
import json
import os
import re
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = "cryptotax"
COMMANDS = ("cryptotax", "taxbasics")
CALLBACK_PREFIX = "ctax:"
CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "group_user_cooldown_seconds": 60, "group_chat_cooldown_seconds": 60,
            "group_delete_seconds": 120}
MOD_EXEMPT = False
RUN_ON_OPEN = True
BOT_USERNAME = "CostcopussycatCCAT_bot"
ICON = "\U0001F1E8\U0001F1E6"
NAME = "Crypto Tax Basics (Canada)"
MENU_BUTTON = {"text": "\U0001F9FE Crypto Tax Basics (Canada)", "callback_data": KEY + ":open"}
TAP_GAP_SECONDS = 0.6
LETTERS = "ABC"
CHECKED_ON = "Dec 30, 2026"
TAX_YEAR_NOTE = "Rules as published by the CRA for the 2025 tax year (the latest CRA guides on that date)."
DISCLAIMER = ("\u26A0\uFE0F Education only, NOT tax advice. Your situation may differ. Check with the CRA or a qualified "
              "tax professional before you file. Not affiliated with the CRA or Costco Wholesale.")
STAMP = "\U0001F4C5 Checked against official CRA pages on %s." % CHECKED_ON

_G = "https://www.canada.ca/en/revenue-agency/programs/about-canada-revenue-agency-cra/compliance/"
_L = ("https://www.canada.ca/en/revenue-agency/services/tax/individuals/topics/about-your-tax-return/tax-return/"
      "completing-a-tax-return/personal-income/line-12700-capital-gains/")
# id -> (title, url, CRA "page details" date as shown on the page when checked)
SOURCES = {
    "guide": ("CRA: Information for crypto-asset users and tax professionals", _G + "cryptocurrency-guide.html", "2025-10-29"),
    "oblig": ("CRA: Understanding crypto-assets and your tax obligations",
              _G + "cryptocurrency-guide/crypto-assets-tax-obligations.html", "2025-11-10"),
    "income": ("CRA: Reporting income from crypto-asset transactions",
               _G + "cryptocurrency-guide/income-crypto-transactions.html", "2025-12-02"),
    "value": ("CRA: Determining the value of crypto-assets for tax filing",
              _G + "cryptocurrency-guide/value-crypto.html", "2025-11-10"),
    "records": ("CRA: Keeping books and records of crypto-assets",
                _G + "cryptocurrency-guide/books-records-crypto.html", "2025-11-10"),
    "mining": ("CRA: Reporting income from crypto-asset mining and staking",
               _G + "cryptocurrency-guide/income-crypto-mining-staking-activities.html", "2025-11-10"),
    "t4037": ("CRA Guide T4037, Capital Gains 2025",
              "https://www.canada.ca/en/revenue-agency/services/forms-publications/publications/t4037/capital-gains.html",
              "T4037(E) Rev. 25"),
    "losses": ("CRA: Capital losses (line 12700)", _L + "capital-losses-deductions.html", "2026-02-05"),
}

# Each topic: title, icon, points [(text, [source ids])]. Every point cites at least one source.
TOPICS = (
    ("when", "\u2753", "When is crypto taxable?", [
        ("You 'dispose' of crypto (a taxable event) when you trade it for dollars or for another crypto, use it to buy "
         "goods or services, or give it away as a gift or donation. That list isn't complete; other situations can "
         "count too.", ["income"]),
        ("Swapping one crypto for another (for example SOL for $CCAT) is a disposition. Use the value of what you "
         "received or what you gave up, whichever is easier to value, convert it into Canadian dollars and report it.",
         ["income", "t4037", "value"]),
        ("Paying for something with crypto is treated as a barter transaction, so it's a disposition of that crypto.",
         ["income"]),
        ("Moving crypto between wallets that you own is NOT a taxable disposition.", ["income"]),
        ("The CRA's tax-obligations page lists common crypto transactions to know about: buying, selling, trading, "
         "barter, gifts and donations, gambling, and rewards such as mining or staking.", ["oblig"]),
    ]),
    ("kind", "\u2696\uFE0F", "Capital gain or business income?", [
        ("When you dispose of crypto, the result is either business income (or loss) or a capital gain (or loss). They "
         "are reported differently.", ["income", "oblig"]),
        ("CRA factors that may point to a business: frequent buying and selling, holding for short periods and turning "
         "coins over quickly, knowledge of crypto markets, spending a lot of time studying them, buying with borrowed "
         "money, and advertising.", ["income"]),
        ("It's decided case by case, looking at all the facts. Even a single transaction can be business income if it's "
         "an 'adventure or concern in the nature of trade'.", ["income"]),
        ("Business income (or loss) is reported in full (Guide T4002). For a capital gain, only part is taxable "
         "(next topic, Guide T4037).", ["income"]),
    ]),
    ("gain", "\U0001F9EE", "How a capital gain is calculated", [
        ("Capital gain = proceeds of disposition (usually the sale price) minus your adjusted cost base (usually what "
         "you paid plus costs to buy) minus the costs of selling. A negative result is a capital loss.", ["income"]),
        ("For 2025 the inclusion rate is 1/2: you include half of your capital gain in income (the 'taxable capital "
         "gain').", ["income", "t4037"]),
        ("CRA's example: bought in 2018 for $3,500, sold in 2025 for $4,000. Capital gain $500, taxable capital gain "
         "$250.", ["income"]),
        ("CRA's crypto-for-crypto example: units that cost $15,000 were traded for another crypto worth $20,600 that "
         "day. Capital gain $5,600, taxable $2,800.", ["income"]),
        ("Report in Canadian dollars on Schedule 3, line 7 (crypto-assets) in Part 3: total proceeds on line 15200 and "
         "total gain or loss on line 15301.", ["t4037"]),
    ]),
    ("acb", "\U0001F4CA", "Cost base and average cost", [
        ("Adjusted cost base (ACB) is usually the cost of the crypto plus the expenses to acquire it.", ["income"]),
        ("Each type of crypto is its own cost pool. For example, keep a separate average cost for SOL, for BTC and for "
         "$CCAT, and don't mix them together.", ["t4037", "value"]),
        ("CRA's general rule for identical properties: if you buy the same property several times at different prices, "
         "you work out the average cost of each one at the time of each purchase. Selling some doesn't change the "
         "average cost of the ones you keep: CRA Guide T4037 says, under 'Identical properties', that selling "
         "(disposing of) identical properties does not affect the ACB.", ["t4037"]),
        ("Example of that averaging rule (made-up numbers): buy 1,000 coins for $1,000, later 1,000 more for $3,000. "
         "Average cost = $4,000 / 2,000 = $2.00 each. Sell 500 for $1,500: ACB of those 500 = $1,000, gain = $500 "
         "(before selling costs). The 1,500 you keep still cost $2.00 each.", ["t4037", "income"]),
        ("Note: CRA's crypto pages don't give their own averaging example, so ask a tax professional if your "
         "situation is complicated. /buyjournal, /selljournal and /realizedgain can help you track buys and sells.",
         ["guide"]),
    ]),
    ("loss", "\U0001F4C9", "Capital losses", [
        ("You can deduct half of a capital loss (the 'allowable capital loss'), but only against taxable capital gains, "
         "not against other income like wages.", ["income"]),
        ("Unused losses become net capital losses. You can carry them back 3 years or forward indefinitely to reduce "
         "taxable capital gains in those years.", ["income", "t4037"]),
        ("Superficial loss rule (capital property in general): if you sell at a loss and either you or someone affiliated "
         "with you (like your spouse) buys (or has the right to buy) the same or identical property from 30 days before "
         "to 30 days after the sale and still owns it (or has the right to buy) 30 days after, you can't deduct that "
         "loss for the year. Usually it's added to the cost "
         "base of the property you bought back instead.", ["losses"]),
    ]),
    ("stake", "\u26CF\uFE0F", "Staking and mining rewards", [
        ("Rewards from staking crypto on a centralized exchange are generally income when they're credited to your "
         "account on that platform.", ["mining"]),
        ("If you're in the business of mining, the value of the crypto you receive is business income when it's "
         "earned. In most cases mining is considered a business because of the scale and resources involved.",
         ["mining"]),
        ("Mining equipment used in a mining business may qualify for capital cost allowance (CRA considers ASIC and "
         "GPU mining rigs can fall in class 50).", ["mining"]),
    ]),
    ("value", "\U0001F4B2", "Valuing crypto in Canadian dollars", [
        ("You need the value in Canadian dollars at the time of each transaction. The CRA generally accepts a "
         "crypto-asset's fair market value.", ["value", "records"]),
        ("Use a reasonable method and use it consistently every year, and record how you did it. CRA examples: the "
         "rate from the exchange you use, or an average of high/low/open/close across several high-volume exchanges.",
         ["value"]),
        ("If you hold more than one type of crypto, each type is a separate asset and is valued separately (for inventory).", ["value"]),
    ]),
    ("records", "\U0001F5C2\uFE0F", "Records to keep", [
        ("For each transaction: number of units and type, date and time, value in Canadian dollars, what it was and "
         "the other party (even just their address), your wallet addresses, and each year's starting and ending "
         "balance and cost.", ["records"]),
        ("Keep receipts for accounting, legal and third-party software costs. On exchanges, keep trade ledgers (buys, sells, "
         "swaps) and deposit and withdrawal ledgers.", ["records"]),
        ("Keep records for at least 6 years from the end of the last tax year they relate to.", ["records"]),
        ("Export your exchange history regularly, in case the exchange shuts down, stops serving Canada or you lose access. "
         "The CRA encourages electronic records.", ["records"]),
    ]),
)
TOPIC_BY_ID = {t[0]: t for t in TOPICS}

QUIZ = (
    ("You move SOL from your exchange account to your own Phantom wallet. Is that a taxable disposition?",
     ["Yes, always", "No, moving between wallets you own isn't a disposition", "Only if over $500"], 1, ["income"]),
    ("You swap SOL for $CCAT. For tax purposes that's...",
     ["Not taxable until you cash out to dollars", "A disposition of your SOL that you report in Canadian dollars",
      "Only taxable for businesses"], 1, ["income", "t4037"]),
    ("For 2025, how much of a capital gain is included in income?", ["All of it", "Half", "None"], 1,
     ["income", "t4037"]),
    ("An allowable capital loss can be deducted against...",
     ["Taxable capital gains only", "Your job income", "Anything"], 0, ["income"]),
    ("How long should you keep your crypto records?",
     ["1 year", "Until you sell", "At least 6 years from the end of the last tax year they relate to"], 2, ["records"]),
)

_CB_RE = re.compile(r"^ctax:(home|t:(when|kind|gain|acb|loss|stake|value|records)|q:(\d):(\d)|qa:(\d):([0-2]):(\d)"
                    r"|qd:(\d)|src)\Z", re.ASCII)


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
        section = top.get("crypto_tax_basics") if isinstance(top, dict) else None
        if isinstance(section, dict):
            c.update(section)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("crypto_tax_basics config read failed: %s\n" % type(e).__name__)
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
    return "\U0001F9FE " + NAME + ": tap /cryptotax to start."


def redact_for_log(text):
    s = str(text or "").strip()
    m = re.match(r"(?i)^/(cryptotax|taxbasics)(?:@\w+)?(?![A-Za-z0-9_])(.*)$", s, re.S)
    if m and m.group(2).strip():
        return "/" + m.group(1).lower() + " [input not logged]"
    return None


def mod_input_ok(rest):
    return False


# ---------- screens ----------
def deep_link():
    return "https://t.me/%s?start=%s" % (BOT_USERNAME, KEY)


def _btn(text, data):
    return {"text": text, "callback_data": CALLBACK_PREFIX + data}


def _cite_order(points):
    order = []
    for _t, ids in points:
        for s in ids:
            if s not in order:
                order.append(s)
    return order


def home_screen():
    lines = ["\U0001F9FE " + NAME, "",
             "How the Canada Revenue Agency says crypto is taxed, in plain English. Every point links to the official "
             "CRA page it comes from.", "", STAMP, TAX_YEAR_NOTE, "", DISCLAIMER]
    rows = []
    row = []
    for tid, icon, title, _pts in TOPICS:
        row.append(_btn("%s %s" % (icon, title), "t:" + tid))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([_btn("\U0001F4DD Quick check (5 questions)", "q:0:0")])
    rows.append([_btn("\U0001F4DA All CRA sources", "src")])
    return "\n".join(lines), {"inline_keyboard": rows}


def topic_screen(tid):
    _tid, icon, title, points = TOPIC_BY_ID[tid]
    order = _cite_order(points)
    lines = ["%s %s" % (icon, title), ""]
    for text, ids in points:
        lines.append("\u2022 %s %s" % (text, "".join("[%d]" % (order.index(s) + 1) for s in ids)))
    lines += ["", "Sources (official CRA pages, page date in brackets):"]
    for n, s in enumerate(order, 1):
        t, _u, d = SOURCES[s]
        lines.append("[%d] %s (%s)" % (n, t, d))
    lines += ["", STAMP, DISCLAIMER]
    rows = [[{"text": "[%d] %s" % (n, SOURCES[s][0][:56]), "url": SOURCES[s][1]}] for n, s in enumerate(order, 1)]
    idx = [t[0] for t in TOPICS].index(tid)
    nav = []
    if idx > 0:
        nav.append(_btn("\u2B05\uFE0F Previous", "t:" + TOPICS[idx - 1][0]))
    if idx + 1 < len(TOPICS):
        nav.append(_btn("Next \u27A1\uFE0F", "t:" + TOPICS[idx + 1][0]))
    rows.append(nav)
    rows.append([_btn("\U0001F3E0 Topics", "home")])
    return "\n".join(lines), {"inline_keyboard": rows}


def sources_screen():
    lines = ["\U0001F4DA All CRA sources", "", "Every point in this tool comes from one of these official pages:", ""]
    for n, (t, _u, d) in enumerate(SOURCES.values(), 1):
        lines.append("%d. %s (%s)" % (n, t, d))
    lines += ["", STAMP, "Rules change. If a CRA page has a newer date than shown here, the CRA page wins.", "",
              DISCLAIMER]
    rows = [[{"text": t[:60], "url": u}] for t, u, _d in SOURCES.values()]
    rows.append([_btn("\U0001F3E0 Topics", "home")])
    return "\n".join(lines), {"inline_keyboard": rows}


def quiz_screen(i, score):
    q, opts, _a, _src = QUIZ[i]
    lines = ["\U0001F4DD Quick check \u00B7 Question %d of %d" % (i + 1, len(QUIZ)), "", q, ""]
    lines += ["%s) %s" % (LETTERS[k], o) for k, o in enumerate(opts)]
    rows = [[_btn(LETTERS[k], "qa:%d:%d:%d" % (i, k, score)) for k in range(3)], [_btn("\U0001F3E0 Topics", "home")]]
    return "\n".join(lines), {"inline_keyboard": rows}


def quiz_feedback(i, pick, score):
    q, opts, ans, src = QUIZ[i]
    right = pick == ans
    new = min(i + 1, score + (1 if right else 0))
    lines = [("\u2705 Correct!" if right else "\u274C Not quite. The answer is %s) %s" % (LETTERS[ans], opts[ans])), "",
             "Source: " + "; ".join(SOURCES[s][0] for s in src), "", "Score so far: %d/%d" % (new, i + 1)]
    if i + 1 < len(QUIZ):
        rows = [[_btn("Next question \u27A1\uFE0F", "q:%d:%d" % (i + 1, new))]]
    else:
        rows = [[_btn("\U0001F3C1 See my score", "qd:%d" % new)]]
    rows.append([{"text": SOURCES[src[0]][0][:60], "url": SOURCES[src[0]][1]}])
    return "\n".join(lines), {"inline_keyboard": rows}, new


def quiz_done(score):
    score = max(0, min(len(QUIZ), score))
    lines = ["\U0001F4DD Quick check done: %d/%d" % (score, len(QUIZ)), "",
             ("\U0001F3C5 Nice! You know the basics." if score == len(QUIZ) else
              "Review the topics and try again any time."), "",
             "Next step: keep good records (/buyjournal, /selljournal, /realizedgain) and ask a tax professional about "
             "your own situation.", "", DISCLAIMER]
    rows = [[_btn("\U0001F501 Try again", "q:0:0")], [_btn("\U0001F3E0 Topics", "home")]]
    return "\n".join(lines), {"inline_keyboard": rows}


# ---------- Telegram helpers ----------
def _answer_cb(B, cb, text=None):
    try:
        p = {"callback_query_id": cb.get("id")}
        if text:
            p["text"] = text
        B.act("answerCallbackQuery", "cryptotax_tap", **p)
    except Exception:  # noqa: BLE001
        sys.stderr.write("crypto_tax_basics: could not answer tap\n")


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
            sys.stderr.write("crypto_tax_basics: edit failed, sending new\n")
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


def _secret(rest):
    s = str(rest or "").strip()
    if not s:
        return False
    try:
        import bip39_ratio
        if bip39_ratio.pasted_secret(s, "crypto_tax_basics"):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("crypto_tax_basics secret check failed: %s\n" % type(e).__name__)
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
        GB.delete(B, msg, private, "cryptotax_secret_paste")
        GB.send(B, msg, "\U0001F6D1 STOP. That looks like a seed phrase or private key. I deleted it if I could. Never "
                "share it with anyone, not even a bot. This tool never needs anything typed, just tap the buttons.",
                private, "cryptotax_secret_warning")
    except Exception as e:  # noqa: BLE001
        B.log("cryptotax_error", error=type(e).__name__)
    B.log("cryptotax_secret_refused", private=private)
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
            sys.stderr.write("crypto_tax_basics: could not queue group button delete, using timer\n")

    def _del():
        try:
            B.act("deleteMessage", "cryptotax_group_button_expired", chat_id=chat_id, message_id=int(message_id))
        except Exception:  # noqa: BLE001
            sys.stderr.write("crypto_tax_basics: could not delete group button\n")
    t = threading.Timer(float(seconds), _del)
    t.daemon = True
    t.start()
    return t


# ---------- entry points ----------
def run(B, msg, rest, private):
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
            B.log("cryptotax_group_cooldown")
            return True
        markup = {"inline_keyboard": [[{"text": "\U0001F9FE Open Crypto Tax Basics", "url": deep_link()}]]}
        try:
            import guided_base as GB
            res = GB.send(B, msg, "\U0001F9FE " + NAME + " runs in a private chat with me, so the group stays tidy. "
                          "Learn how the CRA taxes crypto, with every point linked to the official CRA page. Education only, not tax advice.", False,
                          "command:/cryptotax:group", markup=markup)
            mid = ((res or {}).get("result") or {}).get("message_id") if isinstance(res, dict) else None
            _schedule_group_delete(B, chat_id if chat_id != "group" else None, mid, cfg()["group_delete_seconds"])
        except Exception as e:  # noqa: BLE001
            B.log("cryptotax_error", error=type(e).__name__)
        return True
    uid = frm.get("id")
    if not uid:
        return False
    text, kb = home_screen()
    B.send(text, "private:/cryptotax", chat_id=(msg.get("chat") or {}).get("id") or uid, reply_markup=kb)
    return True


def on_callback(B, cb):
    data = str(cb.get("data") or "")
    frm = cb.get("from") or {}
    uid = frm.get("id")
    m = _CB_RE.fullmatch(data)
    if not m or not uid:
        _answer_cb(B, cb, "That button has expired. Type /cryptotax.")
        return True
    if not allowed(B, frm):
        _answer_cb(B, cb, "Crypto Tax Basics is switched off right now.")
        return True
    msg = cb.get("message") or {}
    if (msg.get("chat") or {}).get("type") != "private":
        try:
            B.act("answerCallbackQuery", "cryptotax_open_private", callback_query_id=cb.get("id"), url=deep_link())
        except Exception:  # noqa: BLE001
            sys.stderr.write("crypto_tax_basics: could not answer tap\n")
        return True
    if _too_fast(uid, data):
        _answer_cb(B, cb)
        return True
    try:
        return _handle(B, cb, m)
    except Exception as e:  # noqa: BLE001
        B.log("cryptotax_error", error=type(e).__name__)
        _answer_cb(B, cb, "Something went wrong. Please try /cryptotax again.")
        return True


def _expired(B, cb):
    _answer_cb(B, cb, "That button has expired. Type /cryptotax.")
    return True


def _handle(B, cb, m):
    act = m.group(1)
    if act == "home":
        _answer_cb(B, cb)
        text, kb = home_screen()
        _show(B, cb, text, kb, "cryptotax:home")
        return True
    if act == "src":
        _answer_cb(B, cb)
        text, kb = sources_screen()
        _show(B, cb, text, kb, "cryptotax:sources")
        return True
    if act.startswith("t:"):
        tid = m.group(2)
        _answer_cb(B, cb)
        B.log("cryptotax_topic", topic=tid)
        text, kb = topic_screen(tid)
        _show(B, cb, text, kb, "cryptotax:topic")
        return True
    if act.startswith("q:"):
        i, score = int(m.group(3)), int(m.group(4))
        if i >= len(QUIZ) or score > i:
            return _expired(B, cb)
        _answer_cb(B, cb)
        text, kb = quiz_screen(i, score)
        _show(B, cb, text, kb, "cryptotax:quiz")
        return True
    if act.startswith("qa:"):
        i, pick, score = int(m.group(5)), int(m.group(6)), int(m.group(7))
        if i >= len(QUIZ) or score > i:
            return _expired(B, cb)
        text, kb, new = quiz_feedback(i, pick, score)
        _answer_cb(B, cb, "\u2705" if new > score else "\u274C")
        _show(B, cb, text, kb, "cryptotax:quiz_feedback")
        return True
    if act.startswith("qd:"):
        score = int(m.group(8))
        if score > len(QUIZ):
            return _expired(B, cb)
        _answer_cb(B, cb)
        B.log("cryptotax_quiz_done", score=score, total=len(QUIZ))
        text, kb = quiz_done(score)
        _show(B, cb, text, kb, "cryptotax:quiz_done")
        return True
    _answer_cb(B, cb)
    return True


on_menu_callback = on_callback
