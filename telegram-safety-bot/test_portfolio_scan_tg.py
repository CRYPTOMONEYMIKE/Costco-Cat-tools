#!/usr/bin/env python3
"""Offline checks for /portscan /rugscan (Portfolio Rug-Exposure Scan) inside bot.py.
Telegram API and Solana/DexScreener/RugCheck network mocked, DRY_RUN forced, temp state files. Nothing is posted."""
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
tmp = tempfile.mkdtemp(prefix="portscan_tg_test_")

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
import portfolio_scan_tg as PS  # noqa: E402
from pscan.constants import TOKEN_2022_PROGRAM_ID, TOKEN_PROGRAM_ID  # noqa: E402
from pscan.errors import ScanHttpError  # noqa: E402

PS.SYNC = True
MODE = {"mode": "public", "user_cooldown_seconds": 20}
PS.cfg = lambda: dict(MODE)
SENT, LOGS, CALLS = [], [], []

OWNER = "4ob5vsWSvoA8CVJX7V5TjZXT9HeHyTeBVTCgtnjVQQrS"
EMPTY = "EV7gjd3N4xNGZwhgZshWg88owoN6mT5UHh38NRMFqrVg"
WSOL = "So11111111111111111111111111111111111111112"
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
DEAD = "DeadMint11111111111111111111111111111111112"[:44]
RISKY = "RiskyMint1111111111111111111111111111111112"[:44]
T22M = "T22Mint111111111111111111111111111111111112"[:44]


def acct(mint, amount, decimals=6):
    return {"account": {"data": {"parsed": {"info": {"mint": mint, "tokenAmount": {
        "amount": str(amount), "decimals": decimals, "uiAmountString": str(amount / 10 ** decimals)}}}}}}


SCENARIO = {"fail": False}


def fake_rpc(method, params):
    CALLS.append(("RPC", method))
    if SCENARIO["fail"]:
        raise ScanHttpError("all endpoints failed", 503)
    if method == "getBalance":
        return {"value": 0 if params[0] == EMPTY else 10_000_000_000}
    if params[0] == EMPTY:
        return {"value": []}
    if params[1]["programId"] == TOKEN_PROGRAM_ID:
        return {"value": [acct(USDC, 500_000_000), acct(DEAD, 2_000_000_000_000), acct(RISKY, 900_000_000_000)]}
    return {"value": [acct(T22M, 75_000_000_000)]}


def pair(mint, sym, price, liq, name=None):
    return {"chainId": "solana", "dexId": "raydium", "url": "https://dexscreener.com/solana/p",
            "baseToken": {"address": mint, "symbol": sym, "name": name or sym}, "quoteToken": {"address": USDC},
            "priceUsd": str(price), "liquidity": {"usd": liq}}


PAIRS = [pair(WSOL, "SOL", 150, 18_000_000), pair(USDC, "USDC", 1, 22_000_000),
         pair(DEAD, "ASH", 0.0001, 40), pair(RISKY, "MINTY", 0.012, 18_000),
         pair(T22M, "FEE2", 0.04, 7_800)]


def fake_dex(url):
    CALLS.append(("DEX", url))
    mints = url.rsplit("/", 1)[1].split(",")
    return [p for p in PAIRS if p["baseToken"]["address"] in mints]


RUGS = {
    USDC: {"token": {"mintAuthority": USDC}},
    DEAD: {"rugged": True, "topHolders": [{"pct": 61}]},
    RISKY: {"mintAuthority": OWNER, "markets": [{"lp": {"lpLockedPct": 4, "baseUSD": 9000}}]},
    T22M: {"tokenProgram": TOKEN_2022_PROGRAM_ID, "mintAuthority": OWNER, "transferFee": {"feeBps": 800},
           "token_extensions": {"permanentDelegate": OWNER, "transferHook": {"programId": OWNER}}},
}


def fake_rug(url):
    CALLS.append(("RUG", url))
    mint = url.split("/")[5]
    if mint not in RUGS:
        raise ScanHttpError("Request failed (404).", 404)
    return RUGS[mint]


PS.RPC_TRANSPORT = fake_rpc
PS.DEX_TRANSPORT = fake_dex
PS.RUG_TRANSPORT = fake_rug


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
    return not re.search(r"@[A-Za-z0-9_]", t) and "http" not in t and "NFA" in t


def u16(s):
    return len(s.encode("utf-16-le")) // 2


def keypair_b58():
    from cryptography.hazmat.primitives import serialization as ser
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from pscan.base58 import encode_base58
    k = Ed25519PrivateKey.generate()
    seed = k.private_bytes(ser.Encoding.Raw, ser.PrivateFormat.Raw, ser.NoEncryption())
    pub = k.public_key().public_bytes(ser.Encoding.Raw, ser.PublicFormat.Raw)
    return encode_base58(seed + pub), list(seed + pub)


chk("bot imported portfolio_scan_tg", getattr(bot, "portfolio_scan_tg", None) is not None)

p = reply(run("/portscan", thread=55))
t = p.get("text", "")
chk("/portscan -> usage", "Portfolio Rug-Exposure Scan" in t and "/portscan <public wallet address>" in t, t[:300])
chk("/portscan usage label-safe", label_safe(t), t)
chk("/portscan replies in same topic", p.get("message_thread_id") == 55, p)
chk("/portscan replies to the asker", (p.get("reply_parameters") or {}).get("message_id") == mid[0], p)
t = reply(run("/portscan@CostcopussycatCCAT_bot")).get("text", "")
chk("/portscan@bot -> usage", "Portfolio Rug-Exposure Scan" in t, t[:200])
t = reply(run("/rugscan")).get("text", "")
chk("/rugscan alias -> usage", "Portfolio Rug-Exposure Scan" in t, t[:200])
t = any_text(run("/paper portfolio"))
chk("/paper portfolio still handled by the paper game (not Portfolio Scan)", "Portfolio Rug-Exposure Scan" not in t, t[:200])

# live scan (mocked network)
CALLS.clear()
p = reply(run("/portscan " + OWNER))
t = p.get("text", "")
chk("wallet scan answered", "Portfolio Rug-Exposure Scan" in t and "Wallet Health Grade" in t, t[:400])
chk("wallet shortened in reply", "4ob5\u2026QQrS" in t and OWNER not in t, t[:200])
chk("dead rugged coin flagged", "ASH" in t and "Rugged" in t, t)
chk("mint authority flagged", "Mint authority active" in t, t)
chk("Token-2022 controls flagged", "Permanent delegate" in t and "Transfer hook" in t, t)
chk("lives left shown", "/ 9 Lives Left" in t, t)
chk("exposure line shown", "Exposure: Safe" in t and "High-risk" in t, t)
chk("coins checked list shown", "Coins checked:" in t, t)
chk("telegram live note (no proxy wording)", "Read-only: nothing is signed" in t and "proxy" not in t, t)
chk("wallet scan label-safe and short", label_safe(t) and u16(t) <= 4096, (u16(t), t))
chk("only read-only RPC methods used", {c[1] for c in CALLS if c[0] == "RPC"} <= {"getBalance", "getTokenAccountsByOwner"},
    CALLS)
chk("DexScreener and RugCheck queried", any(c[0] == "DEX" for c in CALLS) and any(c[0] == "RUG" for c in CALLS), CALLS)
LIVE_TEXT = t

for link in ("https://solscan.io/account/%s" % OWNER, "https://solscan.io/account/%s?cluster=mainnet" % OWNER,
             "solscan.io/account/%s#tokens" % OWNER, "https://explorer.solana.com/account/%s" % OWNER,
             "https://solana.fm/account/%s" % OWNER):
    t = reply(run("/rugscan " + link)).get("text", "")
    chk("Solscan/explorer link %s -> scan" % link[:45], "Wallet Health Grade" in t and "4ob5\u2026QQrS" in t, t[:300])

t = reply(run("/portscan " + EMPTY)).get("text", "")
chk("empty wallet -> no priced tokens message", "no priced tokens left after dust filtering" in t, t[:400])

SCENARIO["fail"] = True
t = reply(run("/portscan " + OWNER)).get("text", "")
chk("RPC failure -> friendly error", "did not answer" in t and "try again" in t, t[:300])
SCENARIO["fail"] = False

# demos
t = reply(run("/portscan demo")).get("text", "")
chk("/portscan demo -> demo list", "demos" in t and "demo degen" in t and "demo clean" in t and "demo risky" in t, t[:300])
for arg, want in (("demo degen", "Demo: Degen Trench Survivor"), ("demo clean", "Demo: Clean Blue-Chip Portfolio"),
                  ("demo risky", "Demo: High-Risk Red-Flag Bag"), ("demo blue-chip", "Demo: Clean Blue-Chip Portfolio"),
                  ("demo red flag", "Demo: High-Risk Red-Flag Bag"), ("demo trench", "Demo: Degen Trench Survivor")):
    t = reply(run("/portscan " + arg)).get("text", "")
    chk("/portscan %s" % arg, want in t, t[:300])
    chk("/portscan %s label-safe" % arg, label_safe(t), t[:200])
t = reply(run("/portscan demo clean")).get("text", "")
chk("clean demo is Grade A, 9 lives", "Wallet Health Grade: A" in t and "9 / 9 Lives Left" in t, t)
t = reply(run("/portscan demo risky")).get("text", "")
chk("risky demo is Grade F, 2 lives", "Wallet Health Grade: F" in t and "2 / 9 Lives Left" in t, t)
t = reply(run("/portscan demo degen")).get("text", "")
chk("degen demo is Grade C, 5 lives", "Wallet Health Grade: C" in t and "5 / 9 Lives Left" in t, t)
t = reply(run("/portscan demo nope")).get("text", "")
chk("unknown demo -> demo list, not echoed", "demos" in t and "nope" not in t, t[:200])
CALLS.clear()
run("/portscan demo risky")
chk("demo makes no network call", not CALLS, CALLS)

t = reply(run("/portscan hello world")).get("text", "")
chk("invalid input -> hint", "not a public Solana wallet address" in t, t[:200])
t = reply(run("/portscan 0x52908400098527886E0F7030069857D2E4169EE7")).get("text", "")
chk("EVM address -> hint", "not a public Solana wallet address" in t, t[:200])
t = reply(run("/portscan https://example.com/claim")).get("text", "")
chk("random link -> hint, not echoed", "not a public Solana wallet address" in t and "example" not in t, t[:200])

# secrets
kp_b58, kp_list = keypair_b58()
SEED = " ".join(["abandon"] * 11 + ["about"])  # standard BIP39 test-vector words, not a real wallet
secrets = {
    "12-word seed": SEED,
    "24-word seed": " ".join(["abandon"] * 23 + ["art"]),
    "numbered seed": " ".join("%d. %s" % (i + 1, w) for i, w in enumerate(SEED.split())),
    "comma seed": ", ".join(SEED.split()),
    "seed with leading prose": "my seed phrase is " + SEED,
    "seed with zero-width chars": SEED.replace(" ", "\u200b ", 3),
    "hex private key": "a" * 64,
    "0x hex private key": "0x" + "c" * 64,
    "colon hex private key": ":".join(["ab"] * 32),
    "base58 keypair": kp_b58,
    "base58 keypair inside prose": "here is my key " + kp_b58,
    "base64 keypair": base64.b64encode(bytes(kp_list)).decode(),
    "PEM private key": "-" * 5 + "BEGIN PRIVATE KEY" + "-" * 5 + " MIIEvQIBADANBg " + "-" * 5 + "END PRIVATE KEY" + "-" * 5,
    "xprv": "xprv9s21ZrQH143K3QTDL4LXw2F7HEK3wJUD2nW2nRk4stbPy6cq3jPPqjiChkVvvNKmPGJxWUtg6LnF5kejMRNNU3TGtRBeJgk33yuGBxrMPHi",
    "WIF key": "5HueCGU8rMjxEXxiPuD5BDku4MkFqeZyd4dZ1jvhTVqvbTLvyTJ",
    "JSON byte array": json.dumps(kp_list),
    "JSON secretKey object": json.dumps({"secretKey": kp_list}),
    "prefixed JSON secretKey": "exported " + json.dumps({"secretKey": kp_list}),
}
for cmdname in ("portscan", "rugscan"):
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
            any(a == "WOULD_deleteMessage" and kw.get("why") == "portscan_secret_paste" for a, kw in LOGS)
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
    bot._recent_safe_text("/portscan " + OWNER) == "/portscan " + OWNER,
    bot._recent_safe_text("/portscan " + OWNER))
chk("pubkey containing xprv kept (not treated as secret)",
    not PS.is_secret("BP6yjffUDcZJv3HDZwZFxprvgG27oiDEXEXCyzyW3KaN"))
chk("Solscan link kept in recent log", "solscan" in bot._recent_safe_text("/portscan https://solscan.io/account/" + OWNER))
chk("Rent Reclaim log redaction still works", "abandon" not in bot._recent_safe_text("/rentreclaim " + SEED))
chk("Crypto First-Aid log redaction still works", "abandon" not in bot._recent_safe_text("/firstaid " + SEED))
chk("Sign Decoder log redaction still works", "abandon" not in bot._recent_safe_text("/signdecoder " + SEED))
chk("other commands' log text unchanged", bot._recent_safe_text("/feemeter 1 2") == "/feemeter 1 2")

for c in ("/portscan", "/rugscan"):
    m = gmsg(c + " " + OWNER, 5)
    chk("moderation lets %s <wallet> through" % c, bot.classify(m) == (None, None), bot.classify(m))

chk("fail closed when guard breaks",
    (lambda: (setattr(PS.I, "parse_input", lambda r: (_ for _ in ()).throw(RuntimeError("x"))),
              PS.is_secret("a b c d e f g h i j k l m"))[1])())
import importlib  # noqa: E402
importlib.reload(PS.I)

u = 559302
run("/portscan demo clean", user=u)
sent = run("/portscan " + SEED, user=u)
chk("secret during per-user cooldown still gets STOP", "STOP" in any_text(sent), any_text(sent)[:200])
u3 = 559303
run("/portscan demo clean", user=u3)
sent = run("/portscan demo risky", user=u3)
chk("per-user cooldown applies to repeats", "High-Risk Red-Flag Bag" not in any_text(sent), any_text(sent)[:200])

t = any_text(run("/rentreclaim"))
chk("/rentreclaim still answered by Rent Reclaim", "Rent Reclaim" in t, t[:200])
t = any_text(run("/firstaid"))
chk("/firstaid still answered by Crypto First-Aid", "Crypto First-Aid" in t, t[:200])

MODE["mode"] = "off"
t = any_text(run("/portscan demo clean"))
chk("mode off -> not handled by Portfolio Scan", "Clean Blue-Chip Portfolio" not in t, t[:200])
MODE["mode"] = "admins"
t = any_text(run("/portscan demo clean", user=123456))
chk("admins mode -> non-admin not handled", "Clean Blue-Chip Portfolio" not in t, t[:200])
t = reply(run("/portscan demo clean", user=ADMIN)).get("text", "")
chk("admins mode -> admin gets the tool", "Clean Blue-Chip Portfolio" in t, t[:200])
MODE["mode"] = "public"

cb_id = [0]


def tap(user, data):
    cb_id[0] += 1
    SENT.clear()
    bot.process(bot.load_state(), {"callback_query": {"id": "cb%d" % cb_id[0], "from": {"id": user, "first_name": "T"},
                                                      "data": data, "message": gmsg("/tools", user, 55)}})
    return list(SENT)


sent = tap(779301, "portscan:how")
t = reply(sent).get("text", "")
chk("menu tap -> Portfolio Scan usage", "/portscan <public wallet address>" in t, t[:200] or [c["method"] for c in sent])
chk("menu tap answered", any(c["method"] == "answerCallbackQuery" for c in sent), [c["method"] for c in sent])
chk("menu tap reply in same topic", reply(sent).get("message_thread_id") == 55, reply(sent))
chk("menu tap offers copy button", any((b.get("copy_text") or {}).get("text") == "/portscan "
                                      for b in buttons(reply(sent))), buttons(reply(sent)))
MODE["mode"] = "off"
sent = tap(779302, "portscan:how")
chk("menu tap ignored while off", not reply(sent), [c["method"] for c in sent])
MODE["mode"] = "public"

p = reply(run("/tools"))
kb = __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", []))
flat = [b for row_ in kb for b in row_]
chk("/tools shows Portfolio Rug Scan button", any(b.get("callback_data") == "portscan:how" for b in flat), flat)
chk("/tools Portfolio Rug Scan button label",
    any(b.get("text") == "\U0001F6E1\uFE0F Portfolio Rug Scan (/portscan)" for b in flat), flat)
for name, data in (("Rent Reclaim", "rentreclaim:how"), ("Crypto First-Aid", "firstaid:how"),
                   ("Sign Decoder", "signdecoder:how"), ("Wallet Radar", "walletradar:how"),
                   ("Fee Meter in chat", "feemeter:how"), ("Sandwich Check", "sandwichcheck:how"),
                   ("Unlock Watch", "unlockwatch:how"), ("Nonce Guard", "nonceguard:how"),
                   ("Exit Ladder", "exitladder:how"), ("Fee Trail", "feetrail:how")):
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
chk("/tools text has no extra Portfolio Scan line (button only)", "Portfolio" not in mt, mt[-700:])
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
chk("Portfolio Scan button hidden while portfolio_scan is off",
    not any(b.get("callback_data") == "portscan:how" for b in flat), flat)
MODE["mode"] = "public"

t = reply(run("/help")).get("text", "")
chk("/help still answered", bool(t), t[:100])
live = json.load(open(os.path.join(HERE, "config.json")))
chk("config portfolio_scan.mode is public", live.get("portfolio_scan", {}).get("mode") == "public")
chk("config dry_run is false", live.get("dry_run") is False)

print("RESULT: %s (%d checks, %d failed)" % ("ALL PASS" if not fails else "FAILED: " + ", ".join(fails),
                                           checks[0], len(fails)))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fails else 0)
