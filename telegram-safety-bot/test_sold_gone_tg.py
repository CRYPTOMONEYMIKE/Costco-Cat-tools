#!/usr/bin/env python3
"""Offline checks for /soldgone /exitedsellers (Sold-and-Gone Check) inside bot.py.
Telegram API mocked, DRY_RUN forced, temp state files. Nothing is posted. Live lookups are read-only."""
import base64
import json
import os
import re
import shutil
import sys
import tempfile
import time

os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
tmp = tempfile.mkdtemp(prefix="sold_gone_tg_test_")
SC = os.environ.get("SOLD_GONE_DIR") or "/workspace/tools/sold-gone"
sys.path.insert(0, SC)

import bot  # noqa: E402
for k in ("LOG_PATH", "STATE_PATH", "MOD_PATH", "QUEUE_PATH", "RECENT_PATH", "LOCK_PATH", "LADDER_PATH", "TOPICS_PATH"):
    if hasattr(bot, k):
        src = getattr(bot, k)
        setattr(bot, k, os.path.join(tmp, os.path.basename(src)))
        if k == "TOPICS_PATH" and os.path.exists(src):
            shutil.copy(src, getattr(bot, k))
import features as F  # noqa: E402
for k in ("CHECK_CACHE", "CHECK_STATE", "EXEMPT_PATH", "PAPER_PATH", "PAPER_HIST", "POINTS_PATH", "WATCH_PATH"):
    if hasattr(F, k):
        setattr(F, k, os.path.join(tmp, os.path.basename(getattr(F, k))))
F.SYNC = True
bot.DRY_RUN = True
import sold_gone_tg as SG_TG  # noqa: E402

SG_TG.SYNC = True
MODE = {"mode": "public", "user_cooldown_seconds": 0}
SG_TG.cfg = lambda: dict(MODE)
SENT, LOGS = [], []


def fake_act(method, why, **params):
    SENT.append({"method": method, "why": why, "params": params})
    return {"ok": True, "dry_run": True, "result": {"message_id": 1}}


bot.act = fake_act
bot.api = lambda method, **p: {"ok": True, "result": []}
_orig_log = bot.log


def spy_log(action, **kw):
    LOGS.append((action, kw))
    return _orig_log(action, **kw)


bot.log = spy_log
ADMIN = 424242
bot.admin_ids = lambda: {ADMIN}
mid = [700]
uid = [997000]


def gmsg(text, user, thread=None):
    mid[0] += 1
    m = {"message_id": mid[0], "date": int(time.time()), "chat": {"id": bot.CHAT_ID, "type": "supergroup"},
         "from": {"id": user, "first_name": "Tester", "is_bot": False}, "text": text}
    if thread:
        m["message_thread_id"] = thread
        m["is_topic_message"] = True
    return m


fails = []
checks = [0]


def chk(name, cond, detail=""):
    checks[0] += 1
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else "  %s" % (detail,)))
    if not cond:
        fails.append(name)


def run(text, user=None, thread=None):
    if user is None:
        uid[0] += 1
        user = uid[0]
    SENT.clear()
    bot.process(bot.load_state(), {"message": gmsg(text, user, thread)})
    return list(SENT)


def reply(sent):
    s = [c for c in sent if c["method"] == "sendMessage" and str(c["why"]).startswith("command:/")]
    return s[-1]["params"] if s else {}


def any_text(sent):
    return " | ".join(c["params"].get("text", "") for c in sent if c["method"] == "sendMessage")


def label_safe(t):
    return not re.search(r"@[A-Za-z0-9_]", t) and "http" not in t and "NFA" in t


def u16(s):
    return len(s.encode("utf-16-le")) // 2


chk("bot imported sold_gone_tg", getattr(bot, "sold_gone_tg", None) is not None)

t = reply(run("/soldgone")).get("text", "")
chk("/soldgone alone -> usage", "Sold-and-Gone Check" in t and "/soldgone demo still-hold" in t, t[:300])
t = reply(run("/exitedsellers")).get("text", "")
chk("/exitedsellers alias -> usage", "Sold-and-Gone Check" in t and "Alias: /exitedsellers" in t, t[:300])
t = reply(run("/soldgone@CostcopussycatCCAT_bot")).get("text", "")
chk("/soldgone@bot -> usage", "Sold-and-Gone Check" in t, t[:200])
t = reply(run("/SOLDGONE")).get("text", "")
chk("/SOLDGONE uppercase -> usage", "Sold-and-Gone Check" in t, t[:200])
t = reply(run("/ExitedSellers help")).get("text", "")
chk("/ExitedSellers help -> usage", "Sold-and-Gone Check" in t, t[:200])

t = reply(run("/soldgone demo")).get("text", "")
chk("/soldgone demo -> demo list", all(x in t for x in ("demo still-hold", "demo some-left", "demo all-left",
                                                     "demo bots", "demo thin")), t)
DEMOS = (("demo still-hold", "BIG SELLERS STILL HOLD"), ("demo some-left", "SOME BIG SELLERS LEFT"),
         ("demo all-left", "BIG SELLERS SOLD OUT AND LEFT"), ("demo bots", "TRADERS / BOTS ARE THE BIG SELLERS"),
         ("demo thin", "TOO FEW TRADES"))
for arg, want in DEMOS:
    p = reply(run("/soldgone " + arg))
    t = p.get("text", "")
    chk("/soldgone %s -> %s" % (arg, want), "DEMO" in t and want in t and label_safe(t) and u16(t) <= 4096, t[:400])
    chk("/soldgone %s read-only + NFA" % arg, "Read-only" in t and "NFA" in t and "not a buy or sell signal" in t,
        t[-300:])
    if arg != "demo thin":
        chk("/soldgone %s plain verdict before sellers and details" % arg,
            "Biggest recent net sellers" in t and "Details:" in t and t.index(want) < t.index("Biggest recent net sellers")
            < t.index("Details:"), t[:400])
    chk("/soldgone %s never calls it a scam" % arg, "is a scam" not in t.lower(), t)
t = reply(run("/soldgone demo thin")).get("text", "")
chk("thin demo is never green", "🟢" not in t and "STILL HOLD" not in t, t[:500])
t = reply(run("/soldgone demo all-left")).get("text", "")
chk("all-left demo marks the dev and points to /devcashout", "DEV / creator" in t and "/devcashout" in t, t[:1500])
chk("all-left demo labels the trader / bot and does not count it", "TRADER / BOT" in t and "not counted" in t, t[:1500])
chk("all-left demo says sellers sold coins they got earlier", "got earlier" in t, t[:1500])
chk("all-left demo times are in PT", " PT" in t, t[:1500])
t = reply(run("/soldgone demo some-left")).get("text", "")
chk("some-left demo says token account closed for a seller who left", "token account closed" in t, t[:1500])
t = reply(run("/exitedsellers demo all-left")).get("text", "")
chk("alias demo all-left works", "DEMO" in t and "BIG SELLERS SOLD OUT AND LEFT" in t, t[:400])
t = reply(run("/soldgone demo-some-left")).get("text", "")
chk("demo-some-left dash form works", "DEMO" in t and "SOME BIG SELLERS LEFT" in t, t[:300])
t = reply(run("/soldgone demo nope")).get("text", "")
chk("unknown demo -> demo list", "demo still-hold" in t, t[:200])

t = reply(run("/soldgone not-an-address")).get("text", "")
chk("invalid input -> friendly message", "not a Solana token address" in t and "LEFT" not in t, t[:300])
t = reply(run("/soldgone https://example.com/claim")).get("text", "")
chk("unknown link -> friendly message", "not a Solana token address" in t and "LEFT" not in t, t[:300])
t = reply(run("/soldgone 0xd8dA6BF26964aF9D7eEd9e03E53415D37aA96045")).get("text", "")
chk("EVM address -> friendly message", "not a Solana token address" in t and "LEFT" not in t, t[:300])

src = open(os.path.join(HERE, "bot.py"), encoding="utf-8").read()
chk("SOLD_GONE regex present once", src.count("SOLD_GONE_CMD_RE = re.compile") == 1)
chk("FROM_PEAK regex still present once", src.count("FROM_PEAK_CMD_RE = re.compile") == 1)
chk("PAIRED_WITH regex still present once", src.count("PAIRED_WITH_CMD_RE = re.compile") == 1)
chk("HIJACK regex still present once", src.count("HIJACK_CMD_RE = re.compile") == 1)
for other in ("social_match_tg", "from_peak_tg", "what_address_tg", "paired_with_tg", "handed_out_tg", "pool_cash_tg", "hijack_check_tg", "sweeper_check_tg", "entry_map_tg",
              "pnl_helper_tg", "same_dev_tg", "excess_rent_tg", "crypto_first_aid_tg", "safety_hub_tg",
              "sol_name_check_tg"):
    mod = __import__(other) if os.path.exists(os.path.join(HERE, other + ".py")) else None
    if mod is not None and hasattr(mod, "handles"):
        chk("%s does not claim /soldgone or /exitedsellers" % other,
            not mod.handles("soldgone") and not mod.handles("exitedsellers"))
chk("Sold-and-Gone Check claims only its commands", SG_TG.handles("soldgone") and SG_TG.handles("exitedsellers")
    and not SG_TG.handles("pairedwith") and not SG_TG.handles("solname") and not SG_TG.handles("liqdrain"))
t = any_text(run("/pairedwith demo sol"))
chk("/pairedwith still Paired-With Check", "Paired-With Check" in t and "Sold-and-Gone Check" not in t, t[:300])
t = any_text(run("/solname"))
chk("/solname still answered by .SOL Name Check", ".SOL NAME CHECK" in t and "Sold-and-Gone Check" not in t, t[:300])
t = any_text(run("/hijackcheck demo clean"))
chk("/hijackcheck still Token-Account Hijack Check", "Token-Account Hijack Check" in t, t[:300])

SEED = " ".join(["abandon"] * 11 + ["about"])
kp = base64.b64encode(bytes(range(64))).decode()
plus = None
for i in range(2000):
    cand = base64.b64encode(bytes([(i * 7 + j * 13) % 256 for j in range(64)])).decode()
    if "+" in cand and "/" in cand:
        plus = cand
        break
secrets = [SEED, ",".join(SEED.split()), kp, "a3" * 32,
           "https://solscan.io/account/" + kp.replace("+", "%2B"),
           "https://solscan.io/token/" + plus, "https://solscan.io/token/" + plus.replace("+", "%2B"),
           "https://solscan.io/token/" + plus.replace("/", "%2F")]
for s in secrets:
    LOGS.clear()
    sent = run("/soldgone " + s)
    t = any_text(sent)
    chk("secret refused: %s..." % s[:14], "STOP" in t and "seed phrase or private key" in t, t[:200])
    chk("secret not echoed: %s..." % s[:14], s[:20] not in t and SEED not in t, t[:200])
    chk("secret: delete attempted: %s..." % s[:14],
        any(a == "WOULD_deleteMessage" and kw.get("why") == "sold_gone_secret_paste" for a, kw in LOGS)
        or any(c["method"] == "deleteMessage" for c in sent), LOGS[-5:])
    red = SG_TG.redact_for_log("/soldgone " + s)
    chk("secret redacted for log: %s..." % s[:14], red == "/soldgone [redacted potential secret]", red)
sent = run("/exitedsellers " + SEED)
chk("alias secret refused", "STOP" in any_text(sent), any_text(sent)[:200])
recent = bot.RECENT_PATH
if os.path.exists(recent):
    blob = open(recent, encoding="utf-8").read()
    chk("recent.jsonl has no seed phrase", SEED not in blob)
    chk("recent.jsonl has no base64 keypair", kp not in blob)
    chk("recent.jsonl has no plus keypair", plus not in blob)
    chk("recent.jsonl has no hex key", "a3" * 32 not in blob)
    chk("recent.jsonl recorded the redacted marker", "[redacted potential secret]" in blob)
else:
    chk("recent.jsonl exists for secret check", False, recent)
MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
chk("public mint is not a secret", not SG_TG.is_secret(MINT))
chk("solscan link is not a secret", not SG_TG.is_secret("https://solscan.io/account/" + MINT))
chk(".sol name is not a secret", not SG_TG.is_secret("bonfida.sol"))
chk("redact leaves public mint alone", SG_TG.redact_for_log("/exitedsellers " + MINT) == "/exitedsellers " + MINT)
chk("redact ignores other commands", SG_TG.redact_for_log("/entrymap " + SEED) is None)
chk("alias secret redacted", SG_TG.redact_for_log("/exitedsellers " + SEED) == "/exitedsellers [redacted potential secret]")

MODE["mode"] = "admins"
t = any_text(run("/soldgone demo all-left"))
chk("admins mode: normal member ignored", "Sold-and-Gone Check" not in t, t[:200])
t = any_text(run("/soldgone demo all-left", user=ADMIN))
chk("admins mode: admin answered", "DEMO" in t, t[:200])
MODE["mode"] = "off"
t = any_text(run("/soldgone demo all-left", user=ADMIN))
chk("off mode: /soldgone not answered by Sold-and-Gone Check", "Sold-and-Gone Check" not in t, t[:200])


def tap(user, data):
    SENT.clear()
    bot.process(bot.load_state(), {"callback_query": {
        "id": "cbq%d" % mid[0], "from": {"id": user, "first_name": "Tester", "is_bot": False},
        "data": data, "message": gmsg("/tools", user, 55)}})
    return list(SENT)


sent = tap(779302, "soldgone:how")
chk("menu tap ignored while off", "Sold-and-Gone Check" not in any_text(sent), [c["method"] for c in sent])
MODE["mode"] = "public"
uid[0] += 1
sent = tap(uid[0], "soldgone:how")
chk("menu tap -> usage", "Sold-and-Gone Check" in any_text(sent) and "/soldgone" in any_text(sent),
    any_text(sent)[:200])
chk("menu tap acknowledged", any(c["method"] == "answerCallbackQuery" for c in sent), [c["method"] for c in sent])
sent = tap(uid[0] + 5000, "pairedwith:how")
chk("paired-with menu tap still works", "Paired-With Check" in any_text(sent), any_text(sent)[:200])

p = reply(run("/tools"))
kb = __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", []))
flat = [b for row_ in kb for b in row_]
chk("/tools shows Sold-and-Gone Check button", any(b.get("callback_data") == "soldgone:how" for b in flat), flat)
chk("/tools Sold-and-Gone Check button label",
    any(b.get("text") == "🚪 Did the Big Sellers Leave? (/soldgone <CA>)" for b in flat), flat)
for name, data in (("Social Links Match Check", "socialmatch:how"), ("From-the-Peak Check", "frompeak:how"), ("What Is This Address?", "whataddress:how"), ("Paired-With Check", "pairedwith:how"), ("Handed-Out Supply Check", "handedout:how"),
                   ("Pool Cash Check", "poolcash:how"), ("Holder Breadth Check", "holderbreadth:how"),
                   ("Name & Logo Change Check", "metacheck:how"), ("Dev Cash-Out Trace", "devcashout:how"),
                   ("LP Owner Check", "lpowners:how"), ("Bought or Gifted Check", "giftcheck:how"),
                   ("Liquidity Drain Watch", "lpwatch:how"), ("Token Hijack Check", "hijackcheck:how"),
                   ("Sweeper Check", "sweepcheck:how"), ("Graduation Health Check", "gradcheck:how"),
                   ("Holder Entry Map", "entrymap:how"), ("Year-End PnL", "taxpnl:how"), ("Same-Dev", "samedev:how"),
                   ("Excess Rent", "excessrent:how")):
    chk("/tools still shows %s button" % name, any(b.get("callback_data") == data for b in flat),
        [b.get("callback_data") for b in flat])
mt = p.get("text", "")
chk("/tools text has no soldgone line (button only)", "soldgone" not in mt and "Big Sellers" not in mt,
    mt[-700:])
chk("/tools text was not lengthened (button only)", len(mt) <= 3889 and u16(mt) <= 3916, (len(mt), u16(mt)))
print("INFO /tools text length: %d chars, %d UTF-16 units, spare %d" % (len(mt), u16(mt), 4096 - u16(mt)))
MODE["mode"] = "off"
p = reply(run("/tools"))
flat = [b for row_ in __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", [])) for b in row_]
chk("Sold-and-Gone Check button hidden while sold_gone is off",
    not any(b.get("callback_data") == "soldgone:how" for b in flat), flat)
MODE["mode"] = "public"

t = reply(run("/help")).get("text", "")
chk("/help still answered", bool(t), t[:100])
live = json.load(open(os.path.join(HERE, "config.json")))
chk("config sold_gone.mode is public", live.get("sold_gone", {}).get("mode") == "public")
for key in ("social_match", "from_peak", "paired_with", "pool_cash", "handed_out", "meta_check", "dev_cashout", "lp_owners", "gift_check",
            "pair_check", "grad_check", "lp_watch", "hijack_check"):
    chk("config %s.mode is public" % key, live.get(key, {}).get("mode") == "public")
chk("config dry_run is false", live.get("dry_run") is False)

if os.environ.get("SOLD_GONE_LIVE") == "1":
    VERDICTS_OK = ("BIG SELLERS STILL HOLD", "SOME BIG SELLERS LEFT", "BIG SELLERS SOLD OUT AND LEFT",
                   "TRADERS / BOTS ARE THE BIG SELLERS", "TOO FEW TRADES", "COULD NOT CHECK")
    VERDICTS = VERDICTS_OK
    LIVE = (
        ("JESUS mint", "5gXkGQd3oEagc7gkRi2m19gpn9zNnkJyxqu5k2w6pump", VERDICTS_OK, "Biggest recent net sellers"),
        ("JESUS PumpSwap pool address", "6RNuG2Pzfr5qHA5JUzXBqLn5m2MdfKHdJLCdnrpGFKN", ("You pasted pool",), None),
        ("TAPP mint", "2DJHA6raumg7j1t5GFxzyYLij3sGoEBBsvs1wSs3pump", VERDICTS_OK, None),
        ("JELLYT mint", "FYgaJcuqXyL7RWdpgUHcxc2Lx74hDUyhuvEAAMv8pump", VERDICTS_OK, None),
        ("Freenet mint", "4fLuSiBTiMsJRmYqnY5sGuVsaDR7UwRt3cZTur4npump", VERDICTS_OK, None),
        ("USELESS mint", "Dz9mQ9NzkBcCsuGPFJ3r1bS4wgqKMHBPiVuniW8Mbonk", VERDICTS_OK, None),
        ("BONK mint", "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263", VERDICTS_OK, None),
        ("ticker BONK", "BONK", ("Ticker $BONK matched",), "Bonk"),
        ("DexScreener link", "https://dexscreener.com/solana/6RNuG2Pzfr5qHA5JUzXBqLn5m2MdfKHdJLCdnrpGFKN",
         ("JESUS",), None),
        ("Solscan link", "https://solscan.io/token/5gXkGQd3oEagc7gkRi2m19gpn9zNnkJyxqu5k2w6pump", ("JESUS",), None),
        ("alias JESUS", "/exitedsellers 5gXkGQd3oEagc7gkRi2m19gpn9zNnkJyxqu5k2w6pump", ("JESUS",), None),
        ("wallet is not a coin", "4GUgVRftPkeqTNFc7nwZVRjqheBPMVToAhNYdkQVUz3e", ("looks like a wallet",), None),
    )
    for label, arg, want, extra in LIVE:
        t0 = time.time()
        t = reply(run(arg if arg.startswith("/") else "/soldgone " + arg)).get("text", "")
        dt = time.time() - t0
        chk("live %s -> %s" % (label, " / ".join(want)), ("Sold-and-Gone Check" in t or "looks like" in t) and any(w in t for w in want),
            t[:500])
        if extra:
            chk("live %s shows %s" % (label, extra), extra in t, t[:900])
        chk("live %s reply label-safe and short" % label, label_safe(t) and u16(t) <= 4096, (u16(t), t[:200]))
        chk("live %s under 90 s" % label, dt < 90, dt)
        vl = [x for x in t.splitlines() if any(v in x for v in VERDICTS)]
        print("INFO live %s %.1fs: %s" % (label, dt, vl[0][:220] if vl else t[:220]))
        if "COULD NOT CHECK" in t:
            chk("live %s never green when it could not check" % label, "🟢" not in t, t[:300])
    for cmd, name in (("/socialmatch demo match", "Social Links Match Check"), ("/frompeak demo near-peak", "From-the-Peak Check"), ("/whataddress demo mint", "What Is This Address?"), ("/pairedwith demo sol", "Paired-With Check"), ("/handedout demo all-bought", "Handed-Out Supply Check"),
                      ("/poolcash demo healthy", "Pool Cash Check"), ("/holderbreadth demo spread", "Holder Breadth Check"),
                      ("/metacheck demo immutable", "Name & Logo Change Check")):
        t = reply(run(cmd)).get("text", "")
        chk("%s still %s" % (cmd.split()[0], name), name in t, t[:200])

print("RESULT: %s (%d checks, %d failed)" % ("ALL PASS" if not fails else "FAILED: " + ", ".join(fails),
                                           checks[0], len(fails)))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fails else 0)
