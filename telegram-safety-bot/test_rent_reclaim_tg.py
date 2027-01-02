#!/usr/bin/env python3
"""Offline checks for /rentreclaim /reclaim (Rent Reclaim) inside bot.py.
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
tmp = tempfile.mkdtemp(prefix="rentreclaim_tg_test_")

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
import rent_reclaim_tg as RR  # noqa: E402
from rrec import net  # noqa: E402
from rrec.constants import SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM  # noqa: E402

RR.SYNC = True
MODE = {"mode": "public", "user_cooldown_seconds": 20}
RR.cfg = lambda: dict(MODE)
SENT, LOGS, CALLS = [], [], []

OWNER = "4ob5vsWSvoA8CVJX7V5TjZXT9HeHyTeBVTCgtnjVQQrS"
OTHER = "EV7gjd3N4xNGZwhgZshWg88owoN6mT5UHh38NRMFqrVg"
MINT = "6yS4gcNnhoYoBm4WxDrEDFHgvFhoHGi3syAh95Z5xdk4"
DUST_MINT = "2dPRNE3WJUN7x2cZv3YLHoCQr61hsbaGbRPhCVaWCh57"


def row(pk, amount, state="initialized", program=SPL_TOKEN_PROGRAM, mint=MINT, close=None, lamports=2039280,
        native=False, ui=None):
    info = {"mint": mint, "owner": OWNER, "state": state,
            "tokenAmount": {"amount": amount, "decimals": 6,
                            "uiAmount": ui if ui is not None else int(amount) / 1e6}}
    if close:
        info["closeAuthority"] = close
    if native:
        info["isNative"] = True
    return {"pubkey": pk, "account": {"lamports": lamports, "owner": program, "data": {"program": "spl-token",
                                                                                     "parsed": {"info": info}}}}


SCENARIO = {"fail": False}


def fake_rpc(method, params):
    CALLS.append((method, params))
    if SCENARIO["fail"]:
        raise net.RpcError("all endpoints failed", True)
    if method == "getBalance":
        return {"value": 2_500_000_000}
    owner, flt = params[0], params[1]
    if owner == OTHER:
        return {"value": []}
    if flt["programId"] == SPL_TOKEN_PROGRAM:
        return {"value": [
            row("E4doDx78Ze7NDj8qQ7hCk3tQAfHqLKaH5zQyPc9gBQ4F", "0"),
            row("E1ckgZdRukTaPQxnq3Jwu9pzALyTBa6QincjvKYJc6G2", "0", lamports=2074080),
            row("6VaYcdtXdewXSJego7eiJov4kMG58WYBDMwLdbHqtAwh", "0", state="frozen"),
            row("6cwRp1x5DP6F3xkdMya1GMWH74yWVfkRCAeKrGSCqxf5", "0", close=OTHER),
            row("J6xx64DLUY1BTTkHTmbhBgnhfCLG6JhDC1Wb9L22NQX6", "0", close=OWNER),
            row("8G3ooGCi5k3Co39fNTcZFeHHwwMinrieGrGYufcvDnEM", "1200", mint=DUST_MINT, ui=0.0012),
            row("9CNqG4a1EmZabXKZmPRzygjfG1Ab1bRMGgv1KmAJeb9x", "250000000", ui=250),
            row("BmRWtBQbrFWKLmvfSZCckMse4y74GoyACfDr4CK6rqto", "500000000", native=True, ui=0.5),
        ]}
    return {"value": [row("ytHNQbN43ZwVJ5CQne8idJEc5argL8yRBFdQbgp1czn", "0", program=TOKEN_2022_PROGRAM)]}


def fake_price(url):
    CALLS.append(("GET", url))
    if "So11111111111111111111111111111111111111112" in url:
        return {"pairs": [{"chainId": "solana", "dexId": "raydium", "priceUsd": "150", "liquidity": {"usd": 9e6},
                          "quoteToken": {"symbol": "USDC"}}]}
    return {"pairs": [{"chainId": "solana", "baseToken": {"address": DUST_MINT}, "priceUsd": "0.02",
                      "liquidity": {"usd": 1000}},
                     {"chainId": "solana", "baseToken": {"address": MINT}, "priceUsd": "0.04",
                      "liquidity": {"usd": 1000}}]}


RR.RPC_TRANSPORT = fake_rpc
RR.PRICE_TRANSPORT = fake_price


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
    from rrec.base58 import encode_base58
    k = Ed25519PrivateKey.generate()
    seed = k.private_bytes(ser.Encoding.Raw, ser.PrivateFormat.Raw, ser.NoEncryption())
    pub = k.public_key().public_bytes(ser.Encoding.Raw, ser.PublicFormat.Raw)
    return encode_base58(seed + pub), list(seed + pub)


chk("bot imported rent_reclaim_tg", getattr(bot, "rent_reclaim_tg", None) is not None)

p = reply(run("/rentreclaim", thread=55))
t = p.get("text", "")
chk("/rentreclaim -> usage", "Rent Reclaim" in t and "/rentreclaim <public wallet address>" in t, t[:300])
chk("/rentreclaim usage label-safe", label_safe(t), t)
chk("/rentreclaim replies in same topic", p.get("message_thread_id") == 55, p)
chk("/rentreclaim replies to the asker", (p.get("reply_parameters") or {}).get("message_id") == mid[0], p)
t = reply(run("/rentreclaim@CostcopussycatCCAT_bot")).get("text", "")
chk("/rentreclaim@bot -> usage", "Rent Reclaim" in t, t[:200])
t = reply(run("/reclaim")).get("text", "")
chk("/reclaim alias -> usage", "Rent Reclaim" in t, t[:200])
t = any_text(run("/rent"))
chk("/rent still opens the existing web rent checker shortcut", "Solana Rent & Dust Checker" in t
    and "Rent Reclaim" not in t, t[:200])

# live scan (mocked network)
CALLS.clear()
p = reply(run("/rentreclaim " + OWNER))
t = p.get("text", "")
chk("wallet scan answered", "Rent Reclaim" in t and "Empty accounts ready to close" in t, t[:400])
chk("wallet scan counts 4 closeable empty (3 SPL incl. self close-authority + 1 Token-2022)",
    "Empty accounts ready to close: 4 (3 SPL Token / 1 Token-2022)" in t, t)
lamports = 2039280 + 2074080 + 2039280 + 2039280
chk("wallet scan exact recoverable lamports",
    "Recoverable rent: %.6f SOL" % (lamports / 1e9) in t, t)
chk("wallet scan USD uses live SOL price", "(~$%.2f)" % (lamports / 1e9 * 150) in t, t)
chk("frozen empty excluded and listed", "Frozen accounts that cannot be closed: 1" in t and "Frozen empty accounts:" in t, t)
chk("close-authority restricted excluded and listed",
    "Empty accounts with a different close authority (not counted): 1" in t and "Close-authority restricted" in t, t)
chk("dust listed separately", "Dust accounts that need a burn first: 1" in t, t)
chk("wrapped SOL noted", "Wrapped SOL accounts" in t, t)
chk("held accounts noted", "Accounts that still hold tokens: 1" in t, t)
chk("wallet balance shown", "Wallet SOL balance: 2.5000 SOL" in t and "SOL $150.00" in t, t)
chk("wallet shortened in reply", "4ob5\u2026QQrS" in t and OWNER not in t, t[:200])
chk("before-you-sign checklist present", "ONLY contains CloseAccount instructions" in t and "/signdecoder" in t, t)
chk("wallet scan label-safe and short", label_safe(t) and u16(t) <= 4096, (u16(t), t))
chk("only read-only RPC methods used", {c[0] for c in CALLS} <= {"getBalance", "getTokenAccountsByOwner", "GET"}, CALLS)
chk("both token programs queried",
    {c[1][1]["programId"] for c in CALLS if c[0] == "getTokenAccountsByOwner"} == {SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM})

for link in ("https://solscan.io/account/%s" % OWNER, "https://solscan.io/account/%s?cluster=mainnet" % OWNER,
             "solscan.io/account/%s#tokens" % OWNER, "https://explorer.solana.com/account/%s" % OWNER):
    t = reply(run("/reclaim " + link)).get("text", "")
    chk("Solscan/explorer link %s -> scan" % link[:45], "Empty accounts ready to close: 4" in t, t[:300])

t = reply(run("/rentreclaim " + OTHER)).get("text", "")
chk("wallet with no token accounts -> nothing to reclaim", "0 empty token accounts" in t, t[:300])

SCENARIO["fail"] = True
t = reply(run("/rentreclaim " + OWNER)).get("text", "")
chk("RPC failure -> friendly error", "could not finish" in t and "try again" in t, t[:300])
SCENARIO["fail"] = False

# demos
t = reply(run("/rentreclaim demo")).get("text", "")
chk("/rentreclaim demo -> demo list", "Rent Reclaim demos" in t and "demo big-bag" in t and "demo frozen" in t, t[:300])
for arg, want in (("demo clean", "Clean Minimal Wallet: This wallet has 0 empty token accounts"),
                  ("demo big-bag", "Active Memecoin Trader: You have 82 empty token accounts"),
                  ("demo bigbag", "82 empty token accounts"),
                  ("demo trader", "82 empty token accounts"),
                  ("demo frozen", "Frozen-Trap Wallet: You have 7 empty token accounts")):
    t = reply(run("/rentreclaim " + arg)).get("text", "")
    chk("/rentreclaim %s" % arg, want in t and "(demo)" in t, t[:300])
    chk("/rentreclaim %s label-safe" % arg, label_safe(t), t[:200])
t = reply(run("/rentreclaim demo nope")).get("text", "")
chk("unknown demo -> demo list, not echoed", "Rent Reclaim demos" in t and "nope" not in t, t[:200])

# URL checker
for arg, verdict in (("https://sol-incinerator-claim.xyz/reclaim", "STOP"),
                     ("url https://phantom.app", "OFFICIAL"),
                     ("check sol-incinerator.com", "CAUTION"),
                     ("https://xn--sl-incinerator-vzl.com", "STOP")):
    t = reply(run("/rentreclaim " + arg)).get("text", "")
    chk("/rentreclaim %s -> %s" % (arg, verdict), "fake-incinerator link check" in t and (" " + verdict + " ") in t, t[:300])
    chk("/rentreclaim %s label-safe (host defanged)" % arg, label_safe(t), t[:300])

t = reply(run("/rentreclaim hello world")).get("text", "")
chk("invalid input -> hint", "not a public Solana wallet address" in t, t[:200])
t = reply(run("/rentreclaim 0x52908400098527886E0F7030069857D2E4169EE7")).get("text", "")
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
    "base58 keypair": kp_b58,
    "base58 keypair inside prose": "here is my key " + kp_b58,
    "base64 keypair": base64.b64encode(bytes(kp_list)).decode(),
    "PEM private key": "-" * 5 + "BEGIN PRIVATE KEY" + "-" * 5 + " MIIEvQIBADANBg " + "-" * 5 + "END PRIVATE KEY" + "-" * 5,
    "xprv": "xprv9s21ZrQH143K3QTDL4LXw2F7HEK3wJUD2nW2nRk4stbPy6cq3jPPqjiChkVvvNKmPGJxWUtg6LnF5kejMRNNU3TGtRBeJgk33yuGBxrMPHi",
    "WIF key": "5HueCGU8rMjxEXxiPuD5BDku4MkFqeZyd4dZ1jvhTVqvbTLvyTJ",
    "JSON byte array": json.dumps(kp_list),
    "JSON secretKey object": json.dumps({"secretKey": kp_list}),
}
for cmdname in ("rentreclaim", "reclaim"):
    for label, secret in secrets.items():
        LOGS.clear()
        CALLS.clear()
        sent = run("/%s %s" % (cmdname, secret))
        t = any_text(sent)
        tag = "/%s %s" % (cmdname, label)
        chk(tag + " -> STOP refusal", "STOP" in t, t[:200] or [(c["method"], c["why"]) for c in sent])
        words = [w for w in re.split(r"[\s,\"\[\]{}:]+", secret) if len(w) >= 8]
        chk(tag + " never echoed", not any(w in t for w in words), t[:200])
        chk(tag + " never logged", not any(w in json.dumps(LOGS, default=str) for w in words))
        chk(tag + " no network call", not CALLS, CALLS)
        chk(tag + " refusal not a reply quoting the paste",
            (reply(sent).get("reply_parameters") or {}).get("message_id") is None, reply(sent))
        chk(tag + " delete attempted or logged in dry run",
            any(a == "WOULD_deleteMessage" and kw.get("why") == "rentreclaim_secret_paste" for a, kw in LOGS)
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
    bot._recent_safe_text("/rentreclaim " + OWNER) == "/rentreclaim " + OWNER,
    bot._recent_safe_text("/rentreclaim " + OWNER))
chk("Solscan link kept in recent log", "solscan" in bot._recent_safe_text("/rentreclaim https://solscan.io/account/" + OWNER))
chk("Crypto First-Aid log redaction still works", "abandon" not in bot._recent_safe_text("/firstaid " + SEED))
chk("Sign Decoder log redaction still works", "abandon" not in bot._recent_safe_text("/signdecoder " + SEED))
chk("Wallet Radar log redaction still works", "abandon" not in bot._recent_safe_text("/walletradar " + SEED))
chk("other commands' log text unchanged", bot._recent_safe_text("/feemeter 1 2") == "/feemeter 1 2")

# moderation bypass: a public wallet after the command is not treated as off-topic address
m = gmsg("/rentreclaim " + OWNER, 5)
chk("moderation lets /rentreclaim <wallet> through", bot.classify(m) == (None, None), bot.classify(m))
m = gmsg("/reclaim " + OWNER, 5)
chk("moderation lets /reclaim <wallet> through", bot.classify(m) == (None, None), bot.classify(m))

u = 559302
run("/rentreclaim demo clean", user=u)
sent = run("/rentreclaim " + SEED, user=u)
chk("secret during per-user cooldown still gets STOP", "STOP" in any_text(sent), any_text(sent)[:200])
u3 = 559303
run("/rentreclaim demo clean", user=u3)
sent = run("/rentreclaim demo frozen", user=u3)
chk("per-user cooldown applies to repeats", "Frozen-Trap" not in any_text(sent), any_text(sent)[:200])

t = any_text(run("/firstaid"))
chk("/firstaid still answered by Crypto First-Aid", "Crypto First-Aid" in t, t[:200])

MODE["mode"] = "off"
t = any_text(run("/rentreclaim demo clean"))
chk("mode off -> not handled by Rent Reclaim", "Clean Minimal Wallet" not in t, t[:200])
MODE["mode"] = "admins"
t = any_text(run("/rentreclaim demo clean", user=123456))
chk("admins mode -> non-admin not handled", "Clean Minimal Wallet" not in t, t[:200])
t = reply(run("/rentreclaim demo clean", user=ADMIN)).get("text", "")
chk("admins mode -> admin gets the tool", "Clean Minimal Wallet" in t, t[:200])
MODE["mode"] = "public"

cb_id = [0]


def tap(user, data):
    cb_id[0] += 1
    SENT.clear()
    bot.process(bot.load_state(), {"callback_query": {"id": "cb%d" % cb_id[0], "from": {"id": user, "first_name": "T"},
                                   "data": data, "message": gmsg("/tools", user, 55)}})
    return list(SENT)


sent = tap(779301, "rentreclaim:how")
t = reply(sent).get("text", "")
chk("menu tap -> Rent Reclaim usage", "/rentreclaim <public wallet address>" in t, t[:200] or [c["method"] for c in sent])
chk("menu tap answered", any(c["method"] == "answerCallbackQuery" for c in sent), [c["method"] for c in sent])
chk("menu tap reply in same topic", reply(sent).get("message_thread_id") == 55, reply(sent))
chk("menu tap offers copy button", any((b.get("copy_text") or {}).get("text") == "/rentreclaim "
                                      for b in buttons(reply(sent))), buttons(reply(sent)))
MODE["mode"] = "off"
sent = tap(779302, "rentreclaim:how")
chk("menu tap ignored while off", not reply(sent), [c["method"] for c in sent])
MODE["mode"] = "public"

p = reply(run("/tools"))
kb = __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", []))
flat = [b for row_ in kb for b in row_]
chk("/tools shows Rent Reclaim button", any(b.get("callback_data") == "rentreclaim:how" for b in flat), flat)
chk("/tools Rent Reclaim button label",
    any(b.get("text") == "\U0001F4B0 Rent Reclaim (/rentreclaim)" for b in flat), flat)
for name, data in (("Crypto First-Aid", "firstaid:how"), ("Sign Decoder", "signdecoder:how"),
                   ("Wallet Radar", "walletradar:how"), ("Fee Meter in chat", "feemeter:how"),
                   ("Sandwich Check", "sandwichcheck:how"), ("Unlock Watch", "unlockwatch:how"),
                   ("Nonce Guard", "nonceguard:how"), ("Exit Ladder", "exitladder:how"),
                   ("Fee Trail", "feetrail:how")):
    if data == "nonceguard:how":   # Dec 31 2026: Nonce Guard button shows only while nonce_guard is public (off live)
        _ng_public = json.load(open(os.path.join(HERE, "config.json"))).get("nonce_guard", {}).get("mode") == "public"
        _has = any(b.get("callback_data") == data for b in flat)
        chk("/tools still shows Nonce Guard button (only while nonce_guard is public)", (not _ng_public) or _has, (_ng_public, flat))
        chk("/tools hides Nonce Guard button while nonce_guard is not public", _ng_public or not _has, (_ng_public, flat))
        continue
    chk("/tools still shows %s button" % name, any(b.get("callback_data") == data for b in flat), flat)
web = [b.get("url") for b in flat if b.get("url")]
chk("/tools still has the 6 web tool buttons", len(web) == 6, web)
mt = p.get("text", "")
chk("/tools text has no extra Rent Reclaim line (button only)", "Rent Reclaim" not in mt, mt[-700:])
chk("/tools text under 4,096 (chars)", len(mt) <= 4096, len(mt))
chk("/tools text under 4,096 (UTF-16 units, Telegram's count)", u16(mt) <= 4096, u16(mt))
chk("/tools text cleanly under limit (>= 150 UTF-16 units spare, <= 3,916)", u16(mt) <= 3916, u16(mt))
# Dec 31 2026: the exact 3,889 / 3,916 pin went stale as /tools text changed; require under Telegram's 4,096 limit with >= 150 spare.
chk("/tools text under 4,096 with >= 150 UTF-16 units spare (was exact 3,889 / 3,916 pin)", bool(mt.strip()) and len(mt) <= 4096 and u16(mt) <= 4096 - 150,
    (len(mt), u16(mt)))
chk("/tools header keeps the seed-phrase warning", "never share your seed phrase" in mt, mt[:300])
print("INFO /tools text length: %d chars, %d UTF-16 units, spare %d" % (len(mt), u16(mt), 4096 - u16(mt)))
MODE["mode"] = "off"
p = reply(run("/tools"))
flat = [b for row_ in __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", [])) for b in row_]
chk("Rent Reclaim button hidden while rent_reclaim is off",
    not any(b.get("callback_data") == "rentreclaim:how" for b in flat), flat)
MODE["mode"] = "public"

t = reply(run("/help")).get("text", "")
chk("/help still answered", bool(t), t[:100])
live = json.load(open(os.path.join(HERE, "config.json")))
chk("config rent_reclaim.mode is public", live.get("rent_reclaim", {}).get("mode") == "public")
chk("config dry_run is false", live.get("dry_run") is False)

print("RESULT: %s (%d checks, %d failed)" % ("ALL PASS" if not fails else "FAILED: " + ", ".join(fails),
                                           checks[0], len(fails)))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fails else 0)
