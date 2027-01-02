#!/usr/bin/env python3
"""Offline checks for /whataddress /addresstype (What Is This Address?) inside bot.py.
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
tmp = tempfile.mkdtemp(prefix="what_address_tg_test_")
SC = os.environ.get("WHAT_ADDRESS_DIR") or "/workspace/tools/what-address"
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
import what_address_tg as WA_TG  # noqa: E402

WA_TG.SYNC = True
MODE = {"mode": "public", "user_cooldown_seconds": 0}
WA_TG.cfg = lambda: dict(MODE)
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


chk("bot imported what_address_tg", getattr(bot, "what_address_tg", None) is not None)

t = reply(run("/whataddress")).get("text", "")
chk("/whataddress alone -> usage", "What Is This Address?" in t and "/whataddress demo mint" in t, t[:300])
t = reply(run("/addresstype")).get("text", "")
chk("/addresstype alias -> usage", "What Is This Address?" in t and "Alias: /addresstype" in t, t[:300])
t = reply(run("/whataddress@CostcopussycatCCAT_bot")).get("text", "")
chk("/whataddress@bot -> usage", "What Is This Address?" in t, t[:200])
t = reply(run("/WHATADDRESS")).get("text", "")
chk("/WHATADDRESS uppercase -> usage", "What Is This Address?" in t, t[:200])

t = reply(run("/whataddress demo")).get("text", "")
chk("/whataddress demo -> demo list", all(x in t for x in ("demo mint", "demo pool", "demo wallet",
                                                        "demo token-account", "demo fee-account", "demo program",
                                                        "demo empty")), t)
DEMOS = (("demo mint", "THIS IS A COIN"), ("demo pool", "THIS IS A POOL, NOT THE COIN"),
         ("demo wallet", "THIS IS A WALLET"), ("demo token-account", "THIS IS A TOKEN ACCOUNT"),
         ("demo fee-account", "PUMP FEE ACCOUNT, NOT A DEV WALLET"), ("demo program", "THIS IS A PROGRAM"),
         ("demo empty", "THIS IS AN EMPTY WALLET"))
for arg, want in DEMOS:
    p = reply(run("/whataddress " + arg))
    t = p.get("text", "")
    chk("/whataddress %s -> %s" % (arg, want), "DEMO" in t and want in t and label_safe(t) and u16(t) <= 4096, t[:400])
    chk("/whataddress %s read-only + NFA" % arg, "Read-only" in t and "NFA" in t and "not a buy or sell signal" in t,
        t[-300:])
    chk("/whataddress %s plain verdict before details" % arg, "Details:" in t and t.index(want) < t.index("Details:"),
        t[:400])
t = reply(run("/addresstype demo pool")).get("text", "")
chk("alias demo pool works", "DEMO" in t and "THIS IS A POOL, NOT THE COIN" in t, t[:400])
t = reply(run("/whataddress demo-token-account")).get("text", "")
chk("demo-token-account dash form works", "THIS IS A TOKEN ACCOUNT" in t, t[:300])
t = reply(run("/whataddress demo pool")).get("text", "")
chk("pool demo says the coin's contract address is different", "contract address is different" in t, t[:600])
t = reply(run("/whataddress demo fee-account")).get("text", "")
chk("fee-account demo says not a dev wallet", "NOT A DEV WALLET" in t, t[:600])
t = reply(run("/whataddress demo nope")).get("text", "")
chk("unknown demo -> demo list", "demo mint" in t, t[:200])

t = reply(run("/whataddress not-an-address")).get("text", "")
chk("invalid input -> friendly message", "not a Solana address" in t and "THIS IS" not in t, t[:300])
t = reply(run("/whataddress https://example.com/claim")).get("text", "")
chk("unknown link -> friendly message", "not a Solana address" in t and "THIS IS" not in t, t[:300])
t = reply(run("/whataddress 0xd8dA6BF26964aF9D7eEd9e03E53415D37aA96045")).get("text", "")
chk("EVM address -> pointer to /evm", "EVM ADDRESS" in t and "/evm" in t, t[:300])

src = open(os.path.join(HERE, "bot.py"), encoding="utf-8").read()
chk("WHAT_ADDRESS regex present once", src.count("WHAT_ADDRESS_CMD_RE = re.compile") == 1)
chk("PAIRED_WITH regex still present once", src.count("PAIRED_WITH_CMD_RE = re.compile") == 1)
chk("HIJACK regex still present once", src.count("HIJACK_CMD_RE = re.compile") == 1)
for other in ("paired_with_tg", "handed_out_tg", "pool_cash_tg", "hijack_check_tg", "sweeper_check_tg", "entry_map_tg",
              "pnl_helper_tg", "same_dev_tg", "excess_rent_tg", "crypto_first_aid_tg", "safety_hub_tg",
              "sol_name_check_tg"):
    mod = __import__(other) if os.path.exists(os.path.join(HERE, other + ".py")) else None
    if mod is not None and hasattr(mod, "handles"):
        chk("%s does not claim /whataddress or /addresstype" % other,
            not mod.handles("whataddress") and not mod.handles("addresstype"))
chk("What Is This Address? claims only its commands", WA_TG.handles("whataddress") and WA_TG.handles("addresstype")
    and not WA_TG.handles("pairedwith") and not WA_TG.handles("solname") and not WA_TG.handles("liqdrain"))
t = any_text(run("/pairedwith demo sol"))
chk("/pairedwith still Paired-With Check", "Paired-With Check" in t and "What Is This Address?" not in t, t[:300])
t = any_text(run("/solname"))
chk("/solname still answered by .SOL Name Check", ".SOL NAME CHECK" in t and "What Is This Address?" not in t, t[:300])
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
    sent = run("/whataddress " + s)
    t = any_text(sent)
    chk("secret refused: %s..." % s[:14], "STOP" in t and "seed phrase or private key" in t, t[:200])
    chk("secret not echoed: %s..." % s[:14], s[:20] not in t and SEED not in t, t[:200])
    chk("secret: delete attempted: %s..." % s[:14],
        any(a == "WOULD_deleteMessage" and kw.get("why") == "what_address_secret_paste" for a, kw in LOGS)
        or any(c["method"] == "deleteMessage" for c in sent), LOGS[-5:])
    red = WA_TG.redact_for_log("/whataddress " + s)
    chk("secret redacted for log: %s..." % s[:14], red == "/whataddress [redacted potential secret]", red)
sent = run("/addresstype " + SEED)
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
chk("public mint is not a secret", not WA_TG.is_secret(MINT))
chk("solscan link is not a secret", not WA_TG.is_secret("https://solscan.io/account/" + MINT))
chk(".sol name is not a secret", not WA_TG.is_secret("bonfida.sol"))
chk("redact leaves public mint alone", WA_TG.redact_for_log("/addresstype " + MINT) == "/addresstype " + MINT)
chk("redact ignores other commands", WA_TG.redact_for_log("/entrymap " + SEED) is None)
chk("alias secret redacted", WA_TG.redact_for_log("/addresstype " + SEED) == "/addresstype [redacted potential secret]")

MODE["mode"] = "admins"
t = any_text(run("/whataddress demo mint"))
chk("admins mode: normal member ignored", "What Is This Address?" not in t, t[:200])
t = any_text(run("/whataddress demo mint", user=ADMIN))
chk("admins mode: admin answered", "DEMO" in t, t[:200])
MODE["mode"] = "off"
t = any_text(run("/whataddress demo mint", user=ADMIN))
chk("off mode: /whataddress not answered by What Is This Address?", "What Is This Address?" not in t, t[:200])


def tap(user, data):
    SENT.clear()
    bot.process(bot.load_state(), {"callback_query": {
        "id": "cbq%d" % mid[0], "from": {"id": user, "first_name": "Tester", "is_bot": False},
        "data": data, "message": gmsg("/tools", user, 55)}})
    return list(SENT)


sent = tap(779302, "whataddress:how")
chk("menu tap ignored while off", "What Is This Address?" not in any_text(sent), [c["method"] for c in sent])
MODE["mode"] = "public"
uid[0] += 1
sent = tap(uid[0], "whataddress:how")
chk("menu tap -> usage", "What Is This Address?" in any_text(sent) and "/whataddress" in any_text(sent),
    any_text(sent)[:200])
chk("menu tap acknowledged", any(c["method"] == "answerCallbackQuery" for c in sent), [c["method"] for c in sent])
sent = tap(uid[0] + 5000, "pairedwith:how")
chk("paired-with menu tap still works", "Paired-With Check" in any_text(sent), any_text(sent)[:200])

p = reply(run("/tools"))
kb = __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", []))
flat = [b for row_ in kb for b in row_]
chk("/tools shows What Is This Address? button", any(b.get("callback_data") == "whataddress:how" for b in flat), flat)
chk("/tools What Is This Address? button label",
    any(b.get("text") == "\U0001F9ED What Is This Address? (/whataddress)" for b in flat), flat)
for name, data in (("Paired-With Check", "pairedwith:how"), ("Handed-Out Supply Check", "handedout:how"),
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
chk("/tools text has no whataddress line (button only)", "whataddress" not in mt and "What Is This Address" not in mt,
    mt[-700:])
chk("/tools text was not lengthened (button only)", len(mt) <= 3889 and u16(mt) <= 3916, (len(mt), u16(mt)))
print("INFO /tools text length: %d chars, %d UTF-16 units, spare %d" % (len(mt), u16(mt), 4096 - u16(mt)))
MODE["mode"] = "off"
p = reply(run("/tools"))
flat = [b for row_ in __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", [])) for b in row_]
chk("What Is This Address? button hidden while what_address is off",
    not any(b.get("callback_data") == "whataddress:how" for b in flat), flat)
MODE["mode"] = "public"

t = reply(run("/help")).get("text", "")
chk("/help still answered", bool(t), t[:100])
live = json.load(open(os.path.join(HERE, "config.json")))
chk("config what_address.mode is public", live.get("what_address", {}).get("mode") == "public")
for key in ("paired_with", "pool_cash", "handed_out", "meta_check", "dev_cashout", "lp_owners", "gift_check",
            "pair_check", "grad_check", "lp_watch", "hijack_check"):
    chk("config %s.mode is public" % key, live.get(key, {}).get("mode") == "public")
chk("config dry_run is false", live.get("dry_run") is False)

if os.environ.get("WHAT_ADDRESS_LIVE") == "1":
    LIVE = (
        ("USDC mint", MINT, "THIS IS A COIN", "USD Coin (USDC)"),
        ("Token-2022 pump mint", "CYeX1v1jRLzZ4dEnfkNznc6XiyGucAAL3LrJqMK9pump", "THIS IS A COIN", "Clara"),
        ("PumpSwap pool", "H5WcPXNEVcSCYN3qZ4bKPwLkCySjwVVhamY9i1dGHzKj", "THIS IS A POOL, NOT THE COIN", "PumpSwap"),
        ("Raydium AMM v4 pool", "G7mw1d83ismcQJKkzt62Ug4noXCjVhu3eV7U5EMgge6Z", "THIS IS A POOL, NOT THE COIN",
         "Raydium AMM v4"),
        ("Raydium CPMM pool", "B4VFURUHHzyt8YzBGBV9jiarBvjh1EbMAbRNBnNqaxUD", "THIS IS A POOL, NOT THE COIN",
         "Raydium CPMM"),
        ("pump.fun curve", "3y4PBLDSEoyrW7nfXKtpR1sjV6NeKytkkV8VvYiiG3B1", "THIS IS A POOL, NOT THE COIN",
         "bonding curve"),
        ("Meteora DLMM pool", "31p1hptjhFo6ZD8oBqkfutNXQKGGPyi7YcEAfsyKW777", "THIS IS A POOL, NOT THE COIN",
         "Meteora DLMM"),
        ("Orca Whirlpool", "4fuUiYxTQ6QCrdSq9ouBYcTM7bqSwYTSyLueGZLTy4T4", "THIS IS A POOL, NOT THE COIN",
         "Orca Whirlpool"),
        ("wallet", "4GUgVRftPkeqTNFc7nwZVRjqheBPMVToAhNYdkQVUz3e", "THIS IS A WALLET", "SOL balance"),
        ("empty wallet", "3XYFzvMUjFDUSGFrzGtrEsVbJGKPsm8MRT8dPjZj3mqX", "THIS IS AN EMPTY WALLET", None),
        ("pool vault token account", "8Lvjer81KmgBzyyD4ws5mAFQPoHhzvsPBaT7LTtCBmk7", "THIS IS A TOKEN ACCOUNT",
         "trading pool"),
        ("wallet token account", "4kN58Bvdxszj2G3DyyKmbDuLxqWruaDSttGZdwLJAceB", "THIS IS A TOKEN ACCOUNT",
         "for wallet"),
        ("pump fee account", "4jSyQPsUrFY3UQ84KciyhfedWwBuAE9NYaBryR2VUT3i", "PUMP FEE ACCOUNT", "FYga\u2026pump"),
        ("program", "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA", "THIS IS A PROGRAM", "SPL Token Program"),
        ("metadata account", "5x38Kp4hvdomTCnCrAny4UtMUt5rQBdB6px2K1Ui45Wq", "METAPLEX METADATA ACCOUNT",
         "EPjF\u2026Dt1v"),
        ("alias wallet", "/addresstype 4GUgVRftPkeqTNFc7nwZVRjqheBPMVToAhNYdkQVUz3e", "THIS IS A WALLET", None),
        ("solscan pool link", "https://solscan.io/account/H5WcPXNEVcSCYN3qZ4bKPwLkCySjwVVhamY9i1dGHzKj",
         "THIS IS A POOL, NOT THE COIN", None),
        ("dexscreener mint link", "https://dexscreener.com/solana/EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
         "THIS IS A COIN", None),
        (".sol name", "bonfida.sol", "THIS IS A WALLET", "bonfida[.]sol"),
    )
    for label, arg, want, extra in LIVE:
        t0 = time.time()
        t = reply(run(arg if arg.startswith("/") else "/whataddress " + arg)).get("text", "")
        dt = time.time() - t0
        chk("live %s -> %s" % (label, want), "What Is This Address?" in t and want in t, t[:500])
        if extra:
            chk("live %s shows %s" % (label, extra), extra in t, t[:900])
        chk("live %s reply label-safe and short" % label, label_safe(t) and u16(t) <= 4096, (u16(t), t[:200]))
        chk("live %s under 90 s" % label, dt < 90, dt)
        vl = [x for x in t.splitlines() if x[1:2] == " " and x[:1] in (
            "\U0001FA99", "\U0001F3CA", "\U0001F45B", "\U0001F4E6", "\U0001F9FE", "\u2699", "\u26AA")]
        print("INFO live %s %.1fs: %s" % (label, dt, vl[0][:220] if vl else t[:220]))
    for cmd, name in (("/pairedwith demo sol", "Paired-With Check"), ("/handedout demo all-bought", "Handed-Out Supply Check"),
                      ("/poolcash demo healthy", "Pool Cash Check"), ("/holderbreadth demo spread", "Holder Breadth Check"),
                      ("/metacheck demo immutable", "Name & Logo Change Check")):
        t = reply(run(cmd)).get("text", "")
        chk("%s still %s" % (cmd.split()[0], name), name in t, t[:200])

print("RESULT: %s (%d checks, %d failed)" % ("ALL PASS" if not fails else "FAILED: " + ", ".join(fails),
                                           checks[0], len(fails)))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fails else 0)
