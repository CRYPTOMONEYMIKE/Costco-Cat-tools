#!/usr/bin/env python3
"""Offline checks for /frompeak /peakcheck (From-the-Peak Check) inside bot.py.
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
tmp = tempfile.mkdtemp(prefix="from_peak_tg_test_")
SC = os.environ.get("FROM_PEAK_DIR") or "/workspace/tools/from-peak"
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
import from_peak_tg as FP_TG  # noqa: E402

FP_TG.SYNC = True
MODE = {"mode": "public", "user_cooldown_seconds": 0}
FP_TG.cfg = lambda: dict(MODE)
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


chk("bot imported from_peak_tg", getattr(bot, "from_peak_tg", None) is not None)

t = reply(run("/frompeak")).get("text", "")
chk("/frompeak alone -> usage", "From-the-Peak Check" in t and "/frompeak demo near-peak" in t, t[:300])
t = reply(run("/peakcheck")).get("text", "")
chk("/peakcheck alias -> usage", "From-the-Peak Check" in t and "Alias: /peakcheck" in t, t[:300])
t = reply(run("/frompeak@CostcopussycatCCAT_bot")).get("text", "")
chk("/frompeak@bot -> usage", "From-the-Peak Check" in t, t[:200])
t = reply(run("/FROMPEAK")).get("text", "")
chk("/FROMPEAK uppercase -> usage", "From-the-Peak Check" in t, t[:200])
t = reply(run("/PeakCheck help")).get("text", "")
chk("/PeakCheck help -> usage", "From-the-Peak Check" in t, t[:200])

t = reply(run("/frompeak demo")).get("text", "")
chk("/frompeak demo -> demo list", all(x in t for x in ("demo near-peak", "demo below", "demo collapsed", "demo dead",
                                                        "demo spike-ignored", "demo too-new")), t)
DEMOS = (("demo near-peak", "NEAR ITS PEAK"), ("demo below", "WELL BELOW ITS PEAK"),
         ("demo collapsed", "COLLAPSED FROM ITS PEAK"), ("demo dead", "trading is almost dead"),
         ("demo spike-ignored", "WELL BELOW ITS PEAK"), ("demo too-new", "TOO NEW"))
for arg, want in DEMOS:
    p = reply(run("/frompeak " + arg))
    t = p.get("text", "")
    chk("/frompeak %s -> %s" % (arg, want), "DEMO" in t and want in t and label_safe(t) and u16(t) <= 4096, t[:400])
    chk("/frompeak %s read-only + NFA" % arg, "Read-only" in t and "NFA" in t and "not a buy or sell signal" in t,
        t[-300:])
    chk("/frompeak %s plain verdict before details" % arg, "Details:" in t and t.index(want) < t.index("Details:"),
        t[:400])
    chk("/frompeak %s times in PT" % arg, " PT" in t, t[:600])
    low = t.lower().replace("does not say the coin is cheap", "")
    chk("/frompeak %s no buy/sell wording" % arg, not any(w in low for w in ("cheap", "will recover", "good buy")), t)
t = reply(run("/frompeak demo collapsed")).get("text", "")
chk("collapsed demo (still trading) does not say dead", "almost dead" not in t, t[:500])
t = reply(run("/peakcheck demo below")).get("text", "")
chk("alias demo below works", "DEMO" in t and "WELL BELOW ITS PEAK" in t, t[:400])
t = reply(run("/frompeak demo-spike-ignored")).get("text", "")
chk("demo-spike-ignored dash form works", "Single-candle spike ignored" in t, t[:300])
t = reply(run("/frompeak demo spike-ignored")).get("text", "")
chk("spike demo peak is the real peak, not the spike", "Peak price: $0.002500" in t and "$0.050000" in t, t[:900])
t = reply(run("/frompeak demo dead")).get("text", "")
chk("dead demo shows tiny volume and old last trade", "$120.00" in t and "days ago" in t, t[:900])
t = reply(run("/frompeak demo nope")).get("text", "")
chk("unknown demo -> demo list", "demo near-peak" in t, t[:200])

t = reply(run("/frompeak not-an-address")).get("text", "")
chk("invalid input -> friendly message", "not a Solana token address" in t and "PEAK" not in t, t[:300])
t = reply(run("/frompeak https://example.com/claim")).get("text", "")
chk("unknown link -> friendly message", "not a Solana token address" in t and "PEAK" not in t, t[:300])
t = reply(run("/frompeak 0xd8dA6BF26964aF9D7eEd9e03E53415D37aA96045")).get("text", "")
chk("EVM address -> friendly message", "not a Solana token address" in t and "PEAK" not in t, t[:300])

src = open(os.path.join(HERE, "bot.py"), encoding="utf-8").read()
chk("FROM_PEAK regex present once", src.count("FROM_PEAK_CMD_RE = re.compile") == 1)
chk("PAIRED_WITH regex still present once", src.count("PAIRED_WITH_CMD_RE = re.compile") == 1)
chk("HIJACK regex still present once", src.count("HIJACK_CMD_RE = re.compile") == 1)
for other in ("what_address_tg", "paired_with_tg", "handed_out_tg", "pool_cash_tg", "hijack_check_tg", "sweeper_check_tg", "entry_map_tg",
              "pnl_helper_tg", "same_dev_tg", "excess_rent_tg", "crypto_first_aid_tg", "safety_hub_tg",
              "sol_name_check_tg"):
    mod = __import__(other) if os.path.exists(os.path.join(HERE, other + ".py")) else None
    if mod is not None and hasattr(mod, "handles"):
        chk("%s does not claim /frompeak or /peakcheck" % other,
            not mod.handles("frompeak") and not mod.handles("peakcheck"))
chk("From-the-Peak Check claims only its commands", FP_TG.handles("frompeak") and FP_TG.handles("peakcheck")
    and not FP_TG.handles("pairedwith") and not FP_TG.handles("solname") and not FP_TG.handles("liqdrain"))
t = any_text(run("/pairedwith demo sol"))
chk("/pairedwith still Paired-With Check", "Paired-With Check" in t and "From-the-Peak Check" not in t, t[:300])
t = any_text(run("/solname"))
chk("/solname still answered by .SOL Name Check", ".SOL NAME CHECK" in t and "From-the-Peak Check" not in t, t[:300])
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
    sent = run("/frompeak " + s)
    t = any_text(sent)
    chk("secret refused: %s..." % s[:14], "STOP" in t and "seed phrase or private key" in t, t[:200])
    chk("secret not echoed: %s..." % s[:14], s[:20] not in t and SEED not in t, t[:200])
    chk("secret: delete attempted: %s..." % s[:14],
        any(a == "WOULD_deleteMessage" and kw.get("why") == "from_peak_secret_paste" for a, kw in LOGS)
        or any(c["method"] == "deleteMessage" for c in sent), LOGS[-5:])
    red = FP_TG.redact_for_log("/frompeak " + s)
    chk("secret redacted for log: %s..." % s[:14], red == "/frompeak [redacted potential secret]", red)
sent = run("/peakcheck " + SEED)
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
chk("public mint is not a secret", not FP_TG.is_secret(MINT))
chk("solscan link is not a secret", not FP_TG.is_secret("https://solscan.io/account/" + MINT))
chk(".sol name is not a secret", not FP_TG.is_secret("bonfida.sol"))
chk("redact leaves public mint alone", FP_TG.redact_for_log("/peakcheck " + MINT) == "/peakcheck " + MINT)
chk("redact ignores other commands", FP_TG.redact_for_log("/entrymap " + SEED) is None)
chk("alias secret redacted", FP_TG.redact_for_log("/peakcheck " + SEED) == "/peakcheck [redacted potential secret]")

MODE["mode"] = "admins"
t = any_text(run("/frompeak demo below"))
chk("admins mode: normal member ignored", "From-the-Peak Check" not in t, t[:200])
t = any_text(run("/frompeak demo below", user=ADMIN))
chk("admins mode: admin answered", "DEMO" in t, t[:200])
MODE["mode"] = "off"
t = any_text(run("/frompeak demo below", user=ADMIN))
chk("off mode: /frompeak not answered by From-the-Peak Check", "From-the-Peak Check" not in t, t[:200])


def tap(user, data):
    SENT.clear()
    bot.process(bot.load_state(), {"callback_query": {
        "id": "cbq%d" % mid[0], "from": {"id": user, "first_name": "Tester", "is_bot": False},
        "data": data, "message": gmsg("/tools", user, 55)}})
    return list(SENT)


sent = tap(779302, "frompeak:how")
chk("menu tap ignored while off", "From-the-Peak Check" not in any_text(sent), [c["method"] for c in sent])
MODE["mode"] = "public"
uid[0] += 1
sent = tap(uid[0], "frompeak:how")
chk("menu tap -> usage", "From-the-Peak Check" in any_text(sent) and "/frompeak" in any_text(sent),
    any_text(sent)[:200])
chk("menu tap acknowledged", any(c["method"] == "answerCallbackQuery" for c in sent), [c["method"] for c in sent])
sent = tap(uid[0] + 5000, "pairedwith:how")
chk("paired-with menu tap still works", "Paired-With Check" in any_text(sent), any_text(sent)[:200])

p = reply(run("/tools"))
kb = __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", []))
flat = [b for row_ in kb for b in row_]
chk("/tools shows From-the-Peak Check button", any(b.get("callback_data") == "frompeak:how" for b in flat), flat)
chk("/tools From-the-Peak Check button label",
    any(b.get("text") == "\U0001F3D4 How Far From the Peak? (/frompeak <CA>)" for b in flat), flat)
for name, data in (("What Is This Address?", "whataddress:how"), ("Paired-With Check", "pairedwith:how"), ("Handed-Out Supply Check", "handedout:how"),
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
chk("/tools text has no frompeak line (button only)", "frompeak" not in mt and "From-the-Peak" not in mt,
    mt[-700:])
chk("/tools text was not lengthened (button only)", len(mt) <= 3889 and u16(mt) <= 3916, (len(mt), u16(mt)))
print("INFO /tools text length: %d chars, %d UTF-16 units, spare %d" % (len(mt), u16(mt), 4096 - u16(mt)))
MODE["mode"] = "off"
p = reply(run("/tools"))
flat = [b for row_ in __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", [])) for b in row_]
chk("From-the-Peak Check button hidden while from_peak is off",
    not any(b.get("callback_data") == "frompeak:how" for b in flat), flat)
MODE["mode"] = "public"

t = reply(run("/help")).get("text", "")
chk("/help still answered", bool(t), t[:100])
live = json.load(open(os.path.join(HERE, "config.json")))
chk("config from_peak.mode is public", live.get("from_peak", {}).get("mode") == "public")
for key in ("paired_with", "pool_cash", "handed_out", "meta_check", "dev_cashout", "lp_owners", "gift_check",
            "pair_check", "grad_check", "lp_watch", "hijack_check"):
    chk("config %s.mode is public" % key, live.get(key, {}).get("mode") == "public")
chk("config dry_run is false", live.get("dry_run") is False)

if os.environ.get("FROM_PEAK_LIVE") == "1":
    LIVE = (
        ("BONK mint", "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263", ("NEAR ITS PEAK", "WELL BELOW ITS PEAK",
                                                                      "COLLAPSED FROM ITS PEAK"), "Bonk"),
        ("young pump coin Clara", "CYeX1v1jRLzZ4dEnfkNznc6XiyGucAAL3LrJqMK9pump", ("NEAR ITS PEAK", "WELL BELOW ITS PEAK",
                                                                              "COLLAPSED FROM ITS PEAK", "TOO NEW"),
         "5-minute candles"),
        ("PumpSwap pool address", "H5WcPXNEVcSCYN3qZ4bKPwLkCySjwVVhamY9i1dGHzKj", ("pasted a pool address",), None),
        ("Meteora DLMM pool (BONK/USDC)", "31p1hptjhFo6ZD8oBqkfutNXQKGGPyi7YcEAfsyKW777", ("pasted a pool address",),
         "Bonk"),
        ("ticker BONK", "BONK", ("Ticker $BONK matched",), "Bonk"),
        ("DexScreener link", "https://dexscreener.com/solana/DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263",
         ("Bonk",), None),
        ("Solscan link", "https://solscan.io/token/DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263", ("Bonk",), None),
        ("alias BONK", "/peakcheck DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263", ("Bonk",), None),
        ("wallet is not a coin", "4GUgVRftPkeqTNFc7nwZVRjqheBPMVToAhNYdkQVUz3e", ("looks like a wallet",), None),
    )
    for label, arg, want, extra in LIVE:
        t0 = time.time()
        t = reply(run(arg if arg.startswith("/") else "/frompeak " + arg)).get("text", "")
        dt = time.time() - t0
        chk("live %s -> %s" % (label, " / ".join(want)), ("From-the-Peak Check" in t or "looks like" in t) and any(w in t for w in want),
            t[:500])
        if extra:
            chk("live %s shows %s" % (label, extra), extra in t, t[:900])
        chk("live %s reply label-safe and short" % label, label_safe(t) and u16(t) <= 4096, (u16(t), t[:200]))
        chk("live %s under 90 s" % label, dt < 90, dt)
        vl = [x for x in t.splitlines() if x[1:2] == " " and x[:1] in (
            "\U0001FA99", "\U0001F3CA", "\U0001F45B", "\U0001F4E6", "\U0001F9FE", "\u2699", "\u26AA")]
        print("INFO live %s %.1fs: %s" % (label, dt, vl[0][:220] if vl else t[:220]))
    for cmd, name in (("/whataddress demo mint", "What Is This Address?"), ("/pairedwith demo sol", "Paired-With Check"), ("/handedout demo all-bought", "Handed-Out Supply Check"),
                      ("/poolcash demo healthy", "Pool Cash Check"), ("/holderbreadth demo spread", "Holder Breadth Check"),
                      ("/metacheck demo immutable", "Name & Logo Change Check")):
        t = reply(run(cmd)).get("text", "")
        chk("%s still %s" % (cmd.split()[0], name), name in t, t[:200])

print("RESULT: %s (%d checks, %d failed)" % ("ALL PASS" if not fails else "FAILED: " + ", ".join(fails),
                                           checks[0], len(fails)))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fails else 0)
