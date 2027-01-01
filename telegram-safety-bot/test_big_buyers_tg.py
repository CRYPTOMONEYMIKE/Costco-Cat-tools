#!/usr/bin/env python3
"""Offline checks for /bigbuyers /buyercheck (Big Buyers Check) inside bot.py.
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
tmp = tempfile.mkdtemp(prefix="big_buyers_tg_test_")
SC = os.environ.get("BIG_BUYERS_DIR") or "/workspace/tools/big-buyers"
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
import big_buyers_tg as QF_TG  # noqa: E402

QF_TG.SYNC = True
MODE = {"mode": "public", "user_cooldown_seconds": 0}
QF_TG.cfg = lambda: dict(MODE)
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


chk("bot imported big_buyers_tg", getattr(bot, "big_buyers_tg", None) is not None)

t = reply(run("/bigbuyers")).get("text", "")
chk("/bigbuyers alone -> usage", "Big Buyers Check" in t and "/bigbuyers demo many" in t, t[:300])
t = reply(run("/buyercheck")).get("text", "")
chk("/buyercheck alias -> usage", "Big Buyers Check" in t and "Alias: /buyercheck" in t, t[:300])
t = reply(run("/bigbuyers@CostcopussycatCCAT_bot")).get("text", "")
chk("/bigbuyers@bot -> usage", "Big Buyers Check" in t, t[:200])
t = reply(run("/BIGBUYERS")).get("text", "")
chk("/BIGBUYERS uppercase -> usage", "Big Buyers Check" in t, t[:200])
t = reply(run("/BuyerCheck help")).get("text", "")
chk("/BuyerCheck help -> usage", "Big Buyers Check" in t, t[:200])

t = reply(run("/bigbuyers demo")).get("text", "")
chk("/bigbuyers demo -> demo list", all(x in t for x in ("demo many", "demo some", "demo few", "demo thin")), t)
DEMOS = (("demo many", "MANY DIFFERENT BUYERS"), ("demo some", "SOME BUYING IS CONCENTRATED"),
         ("demo few", "A FEW WALLETS ARE DOING MOST OF THE BUYING"), ("demo thin", "TOO FEW TRADES"))
for arg, want in DEMOS:
    p = reply(run("/bigbuyers " + arg))
    t = p.get("text", "")
    chk("/bigbuyers %s -> %s" % (arg, want), "DEMO" in t and want in t and label_safe(t) and u16(t) <= 4096, t[:400])
    chk("/bigbuyers %s read-only + NFA" % arg, "Read-only" in t and "NFA" in t and "not a buy or sell signal" in t,
        t[-300:])
    if arg != "demo thin":
        chk("/bigbuyers %s plain verdict before breakdown and details" % arg,
            "Who made the buys" in t and "Details:" in t and t.index(want) < t.index("Who made the buys")
            < t.index("Details:"), t[:400])
        chk("/bigbuyers %s shows window length" % arg, "last 300 trades, about" in t, t[:600])
        chk("/bigbuyers %s shows buyers, buys per buyer and top 3 share" % arg,
            "Buying wallets:" in t and "Buys per buying wallet:" in t and "Top 3 buying wallets:" in t, t[:900])
        chk("/bigbuyers %s shows cross-check" % arg, "GeckoTerminal last hour" in t and "Jupiter last hour" in t,
            t[:1500])
    chk("/bigbuyers %s never accuses (no wash / scam / manipulation wording)" % arg,
        "wash" not in t.lower() and "scam" not in t.lower() and "manipulat" not in t.lower(), t)
t = reply(run("/bigbuyers demo thin")).get("text", "")
chk("thin demo is never green", "🟢" not in t and "MANY DIFFERENT BUYERS" not in t, t[:500])
t = reply(run("/bigbuyers demo few")).get("text", "")
chk("few demo is YANG-style and red", "YANG" in t and "🔴" in t and "only 21 wallets made the buys" in t,
    t[:600])
chk("few demo labels repeat buyers", "buys over and over" in t, t[:1500])
t = reply(run("/bigbuyers demo many")).get("text", "")
chk("many demo times are in PT", " PT" in t, t[:1500])
chk("many demo says lots of different wallets", "came from lots of different wallets" in t, t[:600])
t = reply(run("/buyercheck demo few")).get("text", "")
chk("alias demo few works", "DEMO" in t and "A FEW WALLETS ARE DOING MOST OF THE BUYING" in t, t[:400])
t = reply(run("/bigbuyers demo-some")).get("text", "")
chk("demo-some dash form works", "DEMO" in t and "SOME BUYING IS CONCENTRATED" in t, t[:300])
t = reply(run("/bigbuyers demo nope")).get("text", "")
chk("unknown demo -> demo list", "demo many" in t, t[:200])

t = reply(run("/bigbuyers not-an-address")).get("text", "")
chk("invalid input -> friendly message", "not a Solana token address" in t and "LEFT" not in t, t[:300])
t = reply(run("/bigbuyers https://example.com/claim")).get("text", "")
chk("unknown link -> friendly message", "not a Solana token address" in t and "LEFT" not in t, t[:300])
t = reply(run("/bigbuyers 0xd8dA6BF26964aF9D7eEd9e03E53415D37aA96045")).get("text", "")
chk("EVM address -> friendly message", "not a Solana token address" in t and "LEFT" not in t, t[:300])

src = open(os.path.join(HERE, "bot.py"), encoding="utf-8").read()
chk("BIG_BUYERS regex present once", src.count("BIG_BUYERS_CMD_RE = re.compile") == 1)
chk("FROM_PEAK regex still present once", src.count("FROM_PEAK_CMD_RE = re.compile") == 1)
chk("PAIRED_WITH regex still present once", src.count("PAIRED_WITH_CMD_RE = re.compile") == 1)
chk("HIJACK regex still present once", src.count("HIJACK_CMD_RE = re.compile") == 1)
for other in ("social_match_tg", "from_peak_tg", "what_address_tg", "paired_with_tg", "handed_out_tg", "pool_cash_tg", "hijack_check_tg", "sweeper_check_tg", "entry_map_tg",
              "pnl_helper_tg", "same_dev_tg", "excess_rent_tg", "crypto_first_aid_tg", "safety_hub_tg",
              "sol_name_check_tg"):
    mod = __import__(other) if os.path.exists(os.path.join(HERE, other + ".py")) else None
    if mod is not None and hasattr(mod, "handles"):
        chk("%s does not claim /bigbuyers or /buyercheck" % other,
            not mod.handles("bigbuyers") and not mod.handles("buyercheck"))
chk("Big Buyers Check claims only its commands", QF_TG.handles("bigbuyers") and QF_TG.handles("buyercheck")
    and not QF_TG.handles("pairedwith") and not QF_TG.handles("solname") and not QF_TG.handles("liqdrain"))
t = any_text(run("/pairedwith demo sol"))
chk("/pairedwith still Paired-With Check", "Paired-With Check" in t and "Big Buyers Check" not in t, t[:300])
t = any_text(run("/solname"))
chk("/solname still answered by .SOL Name Check", ".SOL NAME CHECK" in t and "Big Buyers Check" not in t, t[:300])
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
    sent = run("/bigbuyers " + s)
    t = any_text(sent)
    chk("secret refused: %s..." % s[:14], "STOP" in t and "seed phrase or private key" in t, t[:200])
    chk("secret not echoed: %s..." % s[:14], s[:20] not in t and SEED not in t, t[:200])
    chk("secret: delete attempted: %s..." % s[:14],
        any(a == "WOULD_deleteMessage" and kw.get("why") == "big_buyers_secret_paste" for a, kw in LOGS)
        or any(c["method"] == "deleteMessage" for c in sent), LOGS[-5:])
    red = QF_TG.redact_for_log("/bigbuyers " + s)
    chk("secret redacted for log: %s..." % s[:14], red == "/bigbuyers [redacted potential secret]", red)
sent = run("/buyercheck " + SEED)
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
chk("public mint is not a secret", not QF_TG.is_secret(MINT))
chk("solscan link is not a secret", not QF_TG.is_secret("https://solscan.io/account/" + MINT))
chk(".sol name is not a secret", not QF_TG.is_secret("bonfida.sol"))
chk("redact leaves public mint alone", QF_TG.redact_for_log("/buyercheck " + MINT) == "/buyercheck " + MINT)
chk("redact ignores other commands", QF_TG.redact_for_log("/entrymap " + SEED) is None)
chk("alias secret redacted", QF_TG.redact_for_log("/buyercheck " + SEED) == "/buyercheck [redacted potential secret]")

MODE["mode"] = "admins"
t = any_text(run("/bigbuyers demo few"))
chk("admins mode: normal member ignored", "Big Buyers Check" not in t, t[:200])
t = any_text(run("/bigbuyers demo few", user=ADMIN))
chk("admins mode: admin answered", "DEMO" in t, t[:200])
MODE["mode"] = "off"
t = any_text(run("/bigbuyers demo few", user=ADMIN))
chk("off mode: /bigbuyers not answered by Big Buyers Check", "Big Buyers Check" not in t, t[:200])


def tap(user, data):
    SENT.clear()
    bot.process(bot.load_state(), {"callback_query": {
        "id": "cbq%d" % mid[0], "from": {"id": user, "first_name": "Tester", "is_bot": False},
        "data": data, "message": gmsg("/tools", user, 55)}})
    return list(SENT)


sent = tap(779302, "bigbuyers:how")
chk("menu tap ignored while off", "Big Buyers Check" not in any_text(sent), [c["method"] for c in sent])
MODE["mode"] = "public"
uid[0] += 1
sent = tap(uid[0], "bigbuyers:how")
chk("menu tap -> usage", "Big Buyers Check" in any_text(sent) and "/bigbuyers" in any_text(sent),
    any_text(sent)[:200])
chk("menu tap acknowledged", any(c["method"] == "answerCallbackQuery" for c in sent), [c["method"] for c in sent])
sent = tap(uid[0] + 5000, "pairedwith:how")
chk("paired-with menu tap still works", "Paired-With Check" in any_text(sent), any_text(sent)[:200])

p = reply(run("/tools"))
kb = __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", []))
flat = [b for row_ in kb for b in row_]
chk("/tools shows Big Buyers Check button", any(b.get("callback_data") == "bigbuyers:how" for b in flat), flat)
chk("/tools Big Buyers Check button label",
    any(b.get("text") == "🛒 Are a Few Wallets Doing the Buying? (/bigbuyers <CA>)" for b in flat), flat)
for name, data in (("Coin Age Check", "coinage:how"), ("Quick-Flip Check", "quickflip:how"), ("Sold-and-Gone Check", "soldgone:how"), ("Social Links Match Check", "socialmatch:how"), ("From-the-Peak Check", "frompeak:how"), ("What Is This Address?", "whataddress:how"), ("Paired-With Check", "pairedwith:how"), ("Handed-Out Supply Check", "handedout:how"),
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
chk("/tools text has no bigbuyers line (button only)", "bigbuyers" not in mt and "Few Wallets" not in mt,
    mt[-700:])
chk("/tools text was not lengthened (button only)", len(mt) <= 3889 and u16(mt) <= 3916, (len(mt), u16(mt)))
print("INFO /tools text length: %d chars, %d UTF-16 units, spare %d" % (len(mt), u16(mt), 4096 - u16(mt)))
MODE["mode"] = "off"
p = reply(run("/tools"))
flat = [b for row_ in __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", [])) for b in row_]
chk("Big Buyers Check button hidden while big_buyers is off",
    not any(b.get("callback_data") == "bigbuyers:how" for b in flat), flat)
MODE["mode"] = "public"

t = reply(run("/help")).get("text", "")
chk("/help still answered", bool(t), t[:100])
live = json.load(open(os.path.join(HERE, "config.json")))
chk("config big_buyers.mode is public", live.get("big_buyers", {}).get("mode") == "public")
for key in ("coin_age", "quick_flip", "sold_gone", "social_match", "from_peak", "paired_with", "pool_cash", "handed_out", "meta_check", "dev_cashout", "lp_owners", "gift_check",
            "pair_check", "grad_check", "lp_watch", "hijack_check"):
    chk("config %s.mode is public" % key, live.get(key, {}).get("mode") == "public")
chk("config dry_run is false", live.get("dry_run") is False)

if os.environ.get("BIG_BUYERS_LIVE") == "1":
    VERDICTS_OK = ("MANY DIFFERENT BUYERS", "SOME BUYING IS CONCENTRATED",
                   "A FEW WALLETS ARE DOING MOST OF THE BUYING", "TOO FEW TRADES", "COULD NOT CHECK")
    VERDICTS = VERDICTS_OK
    LIVE = (
        ("JESUS mint", "5gXkGQd3oEagc7gkRi2m19gpn9zNnkJyxqu5k2w6pump", VERDICTS_OK, "Who made the buys"),
        ("JESUS PumpSwap pool address", "6RNuG2Pzfr5qHA5JUzXBqLn5m2MdfKHdJLCdnrpGFKN", ("You pasted pool",), None),
        ("JOB mint", "9Pq7aLAbhDG2tTnS22cm6kuysZVcZpLFE368HWuypump", VERDICTS_OK, "last 300 trades"),
        ("BIRB mint", "G7vQWurMkMMm2dU3iZpXYFTHT9Biio4F4gZCrwFpKNwG", VERDICTS_OK, None),
        ("ARRAKEEN mint", "3oUZobaFH3gdcfTYG6vswQVBYtqpNBDj1faf3Mofpump", VERDICTS_OK, None),
        ("TAPP mint", "2DJHA6raumg7j1t5GFxzyYLij3sGoEBBsvs1wSs3pump", VERDICTS_OK, None),
        ("USELESS mint", "Dz9mQ9NzkBcCsuGPFJ3r1bS4wgqKMHBPiVuniW8Mbonk", VERDICTS_OK, None),
        ("BONK mint", "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263", VERDICTS_OK, None),
        ("ticker BONK", "BONK", ("Ticker $BONK matched",), "Bonk"),
        ("DexScreener link", "https://dexscreener.com/solana/6RNuG2Pzfr5qHA5JUzXBqLn5m2MdfKHdJLCdnrpGFKN",
         ("JESUS",), None),
        ("Solscan link", "https://solscan.io/token/5gXkGQd3oEagc7gkRi2m19gpn9zNnkJyxqu5k2w6pump", ("JESUS",), None),
        ("alias JESUS", "/buyercheck 5gXkGQd3oEagc7gkRi2m19gpn9zNnkJyxqu5k2w6pump", ("JESUS",), None),
        ("USDC stablecoin refused", "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v", ("stablecoin",), None),
        ("wallet is not a coin", "4GUgVRftPkeqTNFc7nwZVRjqheBPMVToAhNYdkQVUz3e", ("looks like a wallet",), None),
    )
    for label, arg, want, extra in LIVE:
        t0 = time.time()
        t = reply(run(arg if arg.startswith("/") else "/bigbuyers " + arg)).get("text", "")
        dt = time.time() - t0
        chk("live %s -> %s" % (label, " / ".join(want)), ("Big Buyers Check" in t or "looks like" in t) and any(w in t for w in want),
            t[:500])
        if extra:
            chk("live %s shows %s" % (label, extra), extra in t, t[:900])
        chk("live %s reply label-safe and short" % label, label_safe(t) and u16(t) <= 4096, (u16(t), t[:200]))
        chk("live %s under 90 s" % label, dt < 90, dt)
        vl = [x for x in t.splitlines() if any(v in x for v in VERDICTS)]
        print("INFO live %s %.1fs: %s" % (label, dt, vl[0][:220] if vl else t[:220]))
        if "COULD NOT CHECK" in t:
            chk("live %s never green when it could not check" % label, "🟢" not in t, t[:300])
    for cmd, name in (("/coinage demo old", "Coin Age Check"), ("/quickflip demo mixed", "Quick-Flip Check"), ("/soldgone demo thin", "Sold-and-Gone Check"), ("/socialmatch demo match", "Social Links Match Check"), ("/frompeak demo near-peak", "From-the-Peak Check"), ("/whataddress demo mint", "What Is This Address?"), ("/pairedwith demo sol", "Paired-With Check"), ("/handedout demo all-bought", "Handed-Out Supply Check"),
                      ("/poolcash demo healthy", "Pool Cash Check"), ("/holderbreadth demo spread", "Holder Breadth Check"),
                      ("/metacheck demo immutable", "Name & Logo Change Check")):
        t = reply(run(cmd)).get("text", "")
        chk("%s still %s" % (cmd.split()[0], name), name in t, t[:200])

print("RESULT: %s (%d checks, %d failed)" % ("ALL PASS" if not fails else "FAILED: " + ", ".join(fails),
                                           checks[0], len(fails)))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fails else 0)
