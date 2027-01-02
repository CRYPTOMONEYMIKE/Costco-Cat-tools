#!/usr/bin/env python3
"""Offline checks for /excessrent /rentexcess (Excess Rent Finder) inside bot.py.
Telegram API and Solana/DexScreener network mocked, DRY_RUN forced, temp state files. Nothing is posted."""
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
tmp = tempfile.mkdtemp(prefix="excessrent_tg_test_")
XR = os.environ.get("EXCESS_RENT_DIR") or "/workspace/tools/excess-rent"
sys.path.insert(0, XR)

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
import excess_rent_tg as XR_TG  # noqa: E402
from xrent import net  # noqa: E402
from xrent.constants import SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM  # noqa: E402

XR_TG.SYNC = True
MODE = {"mode": "public", "user_cooldown_seconds": 20}
XR_TG.cfg = lambda: dict(MODE)
SENT, LOGS, CALLS = [], [], []

OWNER = "39HzkK84tjWpv82YSz4j68toZcUwLArd87aBnxFFUEPw"
EMPTY_WALLET = "EV7gjd3N4xNGZwhgZshWg88owoN6mT5UHh38NRMFqrVg"
OLD = 2_039_280
MINS = {165: 754_475, 170: 767_350, 182: 798_250}


def row(pk, lamports, amount, space=165, program=SPL_TOKEN_PROGRAM, native=False, state="initialized"):
    info = {"mint": "Mint111111111111111111111111111111111111111", "owner": OWNER, "state": state,
            "tokenAmount": {"amount": str(amount), "decimals": 6, "uiAmount": amount / 1e6}}
    if native:
        info["isNative"] = True
    return {"pubkey": pk, "space": space, "account": {"lamports": lamports, "owner": program, "space": space,
                                                      "data": {"program": "spl-token",
                                                               "parsed": {"info": info, "type": "account"}}}}


SCENARIO = {"fail": False, "t22_fail": False}


def fake_rpc(method, params):
    CALLS.append((method, params))
    if SCENARIO["fail"]:
        raise net.RpcError("all endpoints failed", True)
    if method == "getMinimumBalanceForRentExemption":
        return MINS[params[0]]
    owner, flt = params[0], params[1]
    if owner == EMPTY_WALLET:
        return {"value": []}
    if flt["programId"] == SPL_TOKEN_PROGRAM:
        return {"value": [
            row("E4doDx78Ze7NDj8qQ7hCk3tQAfHqLKaH5zQyPc9gBQ4F", OLD, 0),
            row("E1ckgZdRukTaPQxnq3Jwu9pzALyTBa6QincjvKYJc6G2", 754_475, 0),
            row("6VaYcdtXdewXSJego7eiJov4kMG58WYBDMwLdbHqtAwh", OLD, 700, state="frozen"),
            row("9CNqG4a1EmZabXKZmPRzygjfG1Ab1bRMGgv1KmAJeb9x", 1_488_440, 250),
            row("BmRWtBQbrFWKLmvfSZCckMse4y74GoyACfDr4CK6rqto", 5_000_000_000, 4_997_960_720, native=True),
        ]}
    if SCENARIO["t22_fail"]:
        raise net.RpcError("token2022 down")
    return {"value": [row("ytHNQbN43ZwVJ5CQne8idJEc5argL8yRBFdQbgp1czn", 1_513_840, 0, space=170,
                          program=TOKEN_2022_PROGRAM),
                      row("ztHNQbN43ZwVJ5CQne8idJEc5argL8yRBFdQbgp1czn", 1_574_800, 12, space=182,
                          program=TOKEN_2022_PROGRAM)]}


def fake_price(url):
    CALLS.append(("GET", url))
    return {"pairs": [{"chainId": "solana", "dexId": "raydium", "priceUsd": "150", "liquidity": {"usd": 9e6},
                       "quoteToken": {"symbol": "USDC"}}]}


XR_TG.RPC_TRANSPORT = fake_rpc
XR_TG.PRICE_TRANSPORT = fake_price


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


def buttons(p):
    return [b for row_ in __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", [])) for b in row_]


def label_safe(t):
    return not re.search(r"@[A-Za-z0-9_]", t) and "http" not in t and "Not financial advice" in t


def u16(s):
    return len(s.encode("utf-16-le")) // 2


def keypair_b58():
    from cryptography.hazmat.primitives import serialization as ser
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from xrent.base58 import encode_base58
    k = Ed25519PrivateKey.generate()
    seed = k.private_bytes(ser.Encoding.Raw, ser.PrivateFormat.Raw, ser.NoEncryption())
    pub = k.public_key().public_bytes(ser.Encoding.Raw, ser.PublicFormat.Raw)
    try:
        return encode_base58(seed + pub), list(seed + pub)
    except Exception:  # noqa: BLE001
        return None, list(seed + pub)


chk("bot imported excess_rent_tg", getattr(bot, "excess_rent_tg", None) is not None)

p = reply(run("/excessrent", thread=55))
t = p.get("text", "")
chk("/excessrent -> usage", "Excess Rent Finder" in t and "/excessrent <public wallet address>" in t, t[:300])
chk("/excessrent usage label-safe", label_safe(t), t)
chk("/excessrent replies in same topic", p.get("message_thread_id") == 55, p)
chk("/excessrent replies to the asker", (p.get("reply_parameters") or {}).get("message_id") == mid[0], p)
t = reply(run("/excessrent@CostcopussycatCCAT_bot")).get("text", "")
chk("/excessrent@bot -> usage", "Excess Rent Finder" in t, t[:200])
t = reply(run("/rentexcess")).get("text", "")
chk("/rentexcess alias -> usage", "Excess Rent Finder" in t, t[:200])

# no clash with existing rent commands
import rent_reclaim_tg  # noqa: E402
rent_reclaim_tg.SYNC = True
t = any_text(run("/rent"))
chk("/rent still opens the existing web rent checker shortcut", "Solana Rent & Dust Checker" in t
    and "Excess Rent Finder" not in t, t[:200])
t = any_text(run("/rentreclaim demo clean"))
chk("/rentreclaim still handled by Rent Reclaim", "Rent Reclaim" in t and "Excess Rent Finder" not in t, t[:200])
t = any_text(run("/reclaim demo clean"))
chk("/reclaim still handled by Rent Reclaim", "Rent Reclaim" in t and "Excess Rent Finder" not in t, t[:200])
chk("command names do not clash", not ({"excessrent", "rentexcess"} & {"rent", "rentreclaim", "reclaim"}))
chk("Rent Reclaim does not claim /excessrent or /rentexcess",
    not rent_reclaim_tg.handles("excessrent") and not rent_reclaim_tg.handles("rentexcess"))

# live scan (mocked network)
CALLS.clear()
p = reply(run("/excessrent " + OWNER))
t = p.get("text", "")
held_ex = (OLD - 754_475) + (1_488_440 - 754_475) + (1_574_800 - 798_250)
empty_ex = (OLD - 754_475) + (1_513_840 - 767_350)
total = held_ex + empty_ex
chk("wallet scan answered", "Excess Rent Finder" in t and "Token accounts checked" in t, t[:400])
chk("total excess exact", "About %.6f SOL" % (total / 1e9) in t, t)
chk("total USD uses live SOL price", "(~$%.2f)" % (total / 1e9 * 150) in t, t)
chk("held split", "Still holding tokens: %.6f SOL excess in 3 accounts" % (held_ex / 1e9) in t, t)
chk("empty split", "Empty (0 tokens): %.6f SOL excess in 2 accounts" % (empty_ex / 1e9) in t, t)
chk("empty full deposit shown separately, not double counted",
    "Or close all 3 accounts" in t and "%.6f SOL" % ((OLD + 754_475 + 1_513_840) / 1e9) in t and "Do NOT add" in t, t)
chk("both programs counted", "Token accounts checked: 6 (4 SPL Token / 2 Token-2022)" in t, t)
chk("wrapped SOL skipped", "Wrapped SOL accounts skipped" in t, t)
chk("frozen noted", "Frozen accounts included" in t, t)
chk("largest stuck listed", "Largest stuck excess:" in t, t)
chk("safe guidance", "WithdrawExcessLamports" in t and "/signdecoder" in t and "Never connect" in t, t)
chk("wallet shortened in reply", "39Hz\u2026UEPw" in t and OWNER not in t, t[:200])
chk("wallet scan label-safe and short", label_safe(t) and u16(t) <= 4096, (u16(t), t))
chk("only read-only RPC methods used",
    {c[0] for c in CALLS} <= {"getTokenAccountsByOwner", "getMinimumBalanceForRentExemption", "GET"}, CALLS)
chk("both token programs queried",
    {c[1][1]["programId"] for c in CALLS if c[0] == "getTokenAccountsByOwner"} == {SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM})
rent_sizes = sorted(c[1][0] for c in CALLS if c[0] == "getMinimumBalanceForRentExemption")
chk("rent minimum looked up once per byte length", rent_sizes == [165, 170, 182], rent_sizes)

for link in ("https://solscan.io/account/%s" % OWNER, "https://solscan.io/account/%s?cluster=mainnet" % OWNER,
             "solscan.io/account/%s#tokens" % OWNER, "https://explorer.solana.com/account/%s" % OWNER):
    t = reply(run("/rentexcess " + link)).get("text", "")
    chk("Solscan/explorer link %s -> scan" % link[:45], "Token accounts checked: 6" in t, t[:300])

t = reply(run("/excessrent " + EMPTY_WALLET)).get("text", "")
chk("wallet with no token accounts -> no excess", "No excess rent found" in t, t[:300])

SCENARIO["t22_fail"] = True
t = reply(run("/excessrent " + OWNER)).get("text", "")
chk("Token-2022 failure -> partial result note", "Token-2022 lookup failed" in t, t[:400])
SCENARIO["t22_fail"] = False

SCENARIO["fail"] = True
t = reply(run("/excessrent " + OWNER)).get("text", "")
chk("RPC failure -> friendly error", "could not finish" in t and "try again" in t, t[:300])
SCENARIO["fail"] = False

# demos
t = reply(run("/excessrent demo")).get("text", "")
chk("/excessrent demo -> demo list", "Excess Rent Finder demos" in t and "demo whale" in t and "demo held" in t
    and "demo scamlink" in t, t[:300])
for arg, want in (("demo whale", "Old Power-Trader Wallet"), ("demo held", "Still-Holding Wallet"),
                  ("demo scamlink", "STOP")):
    t = reply(run("/excessrent " + arg)).get("text", "")
    chk("/excessrent %s" % arg, want in t and "(demo)" in t, t[:300])
    chk("/excessrent %s label-safe" % arg, label_safe(t), t[:200])
t = reply(run("/excessrent demo held")).get("text", "")
chk("demo held shows held-account excess", "in 117 accounts" in t, t[:500])
t = reply(run("/excessrent demo nope")).get("text", "")
chk("unknown demo -> demo list, not echoed", "Excess Rent Finder demos" in t and "nope" not in t, t[:200])

# URL checker
for arg, verdict in (("https://claim-excess-sol.xyz/claim", "STOP"),
                     ("url https://phantom.app", "OFFICIAL"),
                     ("check randomsite.com", "CAUTION"),
                     ("https://rent-refund.app", "STOP"),
                     ("https://solana.com/developers/docs/tokens/advanced/withdraw-excess-lamports", "OFFICIAL")):
    t = reply(run("/excessrent " + arg)).get("text", "")
    chk("/excessrent %s -> %s" % (arg, verdict), "link check" in t and (" " + verdict + " ") in t, t[:300])
    chk("/excessrent %s label-safe (host defanged)" % arg, label_safe(t), t[:300])

t = reply(run("/excessrent hello world")).get("text", "")
chk("invalid input -> hint", "not a public Solana wallet address" in t, t[:200])
t = reply(run("/excessrent 0x52908400098527886E0F7030069857D2E4169EE7")).get("text", "")
chk("EVM address -> hint", "not a public Solana wallet address" in t, t[:200])

# secrets
kp_b58, kp_list = keypair_b58()
SEED = " ".join(["abandon"] * 11 + ["about"])  # standard BIP39 test-vector words, not a real wallet
secrets = {
    "12-word seed": SEED,
    "24-word seed": " ".join(["abandon"] * 23 + ["art"]),
    "numbered seed": " ".join("%d. %s" % (i + 1, w) for i, w in enumerate(SEED.split())),
    "comma seed": ", ".join(SEED.split()),
    "seed with leading prose": "my seed phrase is " + SEED,
    "hex private key": "a" * 64,
    "0x hex private key": "0x" + "c" * 64,
    "base64 keypair": base64.b64encode(bytes(kp_list)).decode(),
    "PEM private key": "-" * 5 + "BEGIN PRIVATE KEY" + "-" * 5 + " MIIEvQIBADANBg " + "-" * 5 + "END PRIVATE KEY" + "-" * 5,
    "xprv": "xprv9s21ZrQH143K3QTDL4LXw2F7HEK3wJUD2nW2nRk4stbPy6cq3jPPqjiChkVvvNKmPGJxWUtg6LnF5kejMRNNU3TGtRBeJgk33yuGBxrMPHi",
    "WIF key": "5HueCGU8rMjxEXxiPuD5BDku4MkFqeZyd4dZ1jvhTVqvbTLvyTJ",
    "JSON byte array": json.dumps(kp_list),
    "JSON secretKey object": json.dumps({"secretKey": kp_list}),
    "private key inside explorer link": "https://solscan.io/account/" + (kp_b58 or "4" * 88),
}
if kp_b58:
    secrets["base58 keypair"] = kp_b58
    secrets["base58 keypair inside prose"] = "here is my key " + kp_b58
for cmdname in ("excessrent", "rentexcess"):
    for label, secret in secrets.items():
        LOGS.clear()
        CALLS.clear()
        sent = run("/%s %s" % (cmdname, secret))
        t = any_text(sent)
        tag = "/%s %s" % (cmdname, label)
        chk(tag + " -> STOP refusal", "STOP" in t, t[:200] or [(c["method"], c["why"]) for c in sent])
        words = [w for w in re.split(r"[\s,\"\[\]{}:/?]+", secret) if len(w) >= 8 and w not in ("solscan", "account")]
        chk(tag + " never echoed", not any(w in t for w in words), t[:200])
        chk(tag + " never logged", not any(w in json.dumps(LOGS, default=str) for w in words))
        chk(tag + " no network call", not CALLS, CALLS)
        chk(tag + " refusal not a reply quoting the paste",
            (reply(sent).get("reply_parameters") or {}).get("message_id") is None, reply(sent))
        chk(tag + " delete attempted or logged in dry run",
            any(a == "WOULD_deleteMessage" and kw.get("why") == "excess_rent_secret_paste" for a, kw in LOGS)
            or any(c["method"] == "deleteMessage" for c in sent), LOGS[-3:])
        chk(tag + " not banned/moderated as something else",
            not any(c["method"] in ("banChatMember", "restrictChatMember") for c in sent)
            and not any(c["method"] == "deleteMessage" and "secret" not in str(c["why"]) for c in sent),
            [(c["method"], c["why"]) for c in sent])
        stored = bot._recent_safe_text("/%s %s" % (cmdname, secret))
        chk(tag + " redacted before storing in recent log", not any(w in stored for w in words), stored[:80])
        stored2 = bot._recent_safe_text("/%s@CostcopussycatCCAT_bot %s" % (cmdname, secret))
        chk(tag + " redacted with @bot suffix too", not any(w in stored2 for w in words), stored2[:80])

chk("public wallet kept in recent log (not treated as secret)",
    bot._recent_safe_text("/excessrent " + OWNER) == "/excessrent " + OWNER,
    bot._recent_safe_text("/excessrent " + OWNER))
chk("Solscan link kept in recent log",
    "solscan" in bot._recent_safe_text("/excessrent https://solscan.io/account/" + OWNER))
chk("Rent Reclaim log redaction still works", "abandon" not in bot._recent_safe_text("/rentreclaim " + SEED))
chk("Red Flag Wall log redaction still works", "abandon" not in bot._recent_safe_text("/redflagwall " + SEED))
chk("other commands' log text unchanged", bot._recent_safe_text("/feemeter 1 2") == "/feemeter 1 2")

for c in ("/excessrent " + OWNER, "/rentexcess " + OWNER, "/excessrent https://claim-excess-sol.xyz"):
    m = gmsg(c, 5)
    chk("moderation lets %s through" % c[:30], bot.classify(m) == (None, None), bot.classify(m))

u = 559302
run("/excessrent demo held", user=u)
sent = run("/excessrent " + SEED, user=u)
chk("secret during per-user cooldown still gets STOP", "STOP" in any_text(sent), any_text(sent)[:200])
u3 = 559303
run("/excessrent demo held", user=u3)
sent = run("/excessrent demo whale", user=u3)
chk("per-user cooldown applies to repeats", "Old Power-Trader" not in any_text(sent), any_text(sent)[:200])

MODE["mode"] = "off"
t = any_text(run("/excessrent demo held"))
chk("mode off -> not handled by Excess Rent Finder", "Still-Holding Wallet" not in t, t[:200])
MODE["mode"] = "admins"
t = any_text(run("/excessrent demo held", user=123456))
chk("admins mode -> non-admin not handled", "Still-Holding Wallet" not in t, t[:200])
t = reply(run("/excessrent demo held", user=ADMIN)).get("text", "")
chk("admins mode -> admin gets the tool", "Still-Holding Wallet" in t, t[:200])
MODE["mode"] = "public"

cb_id = [0]


def tap(user, data):
    cb_id[0] += 1
    SENT.clear()
    bot.process(bot.load_state(), {"callback_query": {"id": "cb%d" % cb_id[0], "from": {"id": user, "first_name": "T"},
                                   "data": data, "message": gmsg("/tools", user, 55)}})
    return list(SENT)


sent = tap(779301, "excessrent:how")
t = reply(sent).get("text", "")
chk("menu tap -> Excess Rent usage", "/excessrent <public wallet address>" in t,
    t[:200] or [c["method"] for c in sent])
chk("menu tap answered", any(c["method"] == "answerCallbackQuery" for c in sent), [c["method"] for c in sent])
chk("menu tap reply in same topic", reply(sent).get("message_thread_id") == 55, reply(sent))
chk("menu tap offers copy button", any((b.get("copy_text") or {}).get("text") == "/excessrent "
                                      for b in buttons(reply(sent))), buttons(reply(sent)))
MODE["mode"] = "off"
sent = tap(779302, "excessrent:how")
chk("menu tap ignored while off", not reply(sent), [c["method"] for c in sent])
MODE["mode"] = "public"

p = reply(run("/tools"))
kb = __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", []))
flat = [b for row_ in kb for b in row_]
chk("/tools shows Excess Rent button", any(b.get("callback_data") == "excessrent:how" for b in flat), flat)
chk("/tools Excess Rent button label",
    any(b.get("text") == "\U0001F4B8 Excess Rent (/excessrent)" for b in flat), flat)
for name, data in (("Red Flag Wall", "rfw:menu"), ("Rent Reclaim", "rentreclaim:how"),
                   ("Rug-Proof Sim", "rugsim:menu")):
    chk("/tools still shows %s button" % name, any(b.get("callback_data") == data for b in flat),
        [b.get("callback_data") for b in flat])
mt = p.get("text", "")
chk("/tools text has no extra Excess Rent line (button only)", "Excess Rent" not in mt, mt[-700:])
# Dec 31 2026: the exact 3,889 / 3,916 pin went stale as /tools text changed; require under Telegram's 4,096 limit with >= 150 spare.
chk("/tools text under 4,096 with >= 150 UTF-16 units spare (was exact 3,889 / 3,916 pin)", bool(mt.strip()) and len(mt) <= 4096 and u16(mt) <= 4096 - 150,
    (len(mt), u16(mt)))
print("INFO /tools text length: %d chars, %d UTF-16 units, spare %d" % (len(mt), u16(mt), 4096 - u16(mt)))
MODE["mode"] = "off"
p = reply(run("/tools"))
flat = [b for row_ in __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", [])) for b in row_]
chk("Excess Rent button hidden while excess_rent is off",
    not any(b.get("callback_data") == "excessrent:how" for b in flat), flat)
MODE["mode"] = "public"

t = reply(run("/help")).get("text", "")
chk("/help still answered", bool(t), t[:100])
live = json.load(open(os.path.join(HERE, "config.json")))
chk("config excess_rent.mode is public", live.get("excess_rent", {}).get("mode") == "public")
chk("config dry_run is false", live.get("dry_run") is False)

print("RESULT: %s (%d checks, %d failed)" % ("ALL PASS" if not fails else "FAILED: " + ", ".join(fails),
                                           checks[0], len(fails)))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fails else 0)
