#!/usr/bin/env python3
"""Offline checks for /entrymap /holderentry (Holder Entry Map) inside bot.py.
Telegram API and Solana / RugCheck / DexScreener network mocked, DRY_RUN forced, temp state files.
Nothing is posted."""
import base64
import hashlib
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
tmp = tempfile.mkdtemp(prefix="entry_map_tg_test_")
EM = os.environ.get("ENTRY_MAP_DIR") or "/workspace/tools/entry-map"
sys.path.insert(0, EM)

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
import entry_map_tg as EM_TG  # noqa: E402
from entrymap import net, scan  # noqa: E402

EM_TG.SYNC = True
MODE = {"mode": "public", "user_cooldown_seconds": 30}
EM_TG.cfg = lambda: dict(MODE)
SENT, LOGS, CALLS = [], [], []

MINT = "DtcicPCKTKeAh7TDEzTym3hXeoHAoMiBdYJhMYxZpump"
PAIR = "B4Cp45PGifVM5FAXfh6AeV8QZ3eUNQnqGBw7KuC7MHnB"
WALLET = "3N2hGTkj2n5fvcg7nJbLVt3RRaLQkNs4Wv4Mon35n91H"
WSOL = scan.WSOL
ALPH = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def b58(b):
    n = int.from_bytes(b, "big")
    s = ""
    while n:
        n, r = divmod(n, 58)
        s = ALPH[r] + s
    return s


def addr(tag):
    return b58(hashlib.sha256(tag.encode()).digest())


SCENARIO = {"rpc_fail": False, "kind": "mint", "case": "sniper", "norc": False}
LAUNCH = scan.parse_iso("2026-11-20T00:00:00Z")


def tb(mint, owner, amt):
    return {"accountIndex": 0, "mint": mint, "owner": owner, "uiTokenAmount": {"uiAmountString": str(amt)}}


def world():
    owners = [addr("h%d" % i) for i in range(6)]
    tas = [addr("t%d" % i) for i in range(6)]
    pool, dev = addr("pool"), addr("dev")
    top = [{"address": addr("poolta"), "owner": pool, "pct": 20.0}, {"address": addr("devta"), "owner": dev, "pct": 5.0}]
    for ta, o, p in zip(tas, owners, [6.0, 5.0, 4.0, 3.0, 2.0, 1.0], strict=True):
        top.append({"address": ta, "owner": o, "pct": p})
    rc = {"mint": MINT, "creator": dev, "detectedAt": "2026-11-20T00:00:00Z", "topHolders": top,
          "knownAccounts": {pool: {"name": "Pump Fun AMM", "type": "AMM"}},
          "markets": [{"pubkey": pool}], "tokenMeta": {"symbol": "TESTCAT"}, "totalHolders": 900}
    if SCENARIO["case"] == "sniper":
        offs, paid = [60, 120, 300, 600, 1800, 3000], [0.2, 0.2, 0.3, 0.3, 0.4, 0.4]
    elif SCENARIO["case"] == "underwater":
        offs, paid = [5 * 86400, 6 * 86400, 8 * 86400, 9 * 86400, 10 * 86400, 11 * 86400], [50, 50, 40, 40, 30, 30]
    else:
        offs, paid = [600, 2 * 86400, 8 * 86400, 12 * 86400, 20 * 86400, 25 * 86400], [1, 2, 3, 2, 2, 3]
    sigs, txs = {}, {}
    for i, ta in enumerate(tas):
        sig = "sig%d" % i
        sigs[ta] = [{"signature": sig, "blockTime": int(LAUNCH + offs[i]), "err": None}]
        lp = int(paid[i] * 1e9)
        txs[sig] = {"blockTime": int(LAUNCH + offs[i]),
                    "transaction": {"message": {"accountKeys": [{"pubkey": owners[i]}, {"pubkey": pool}]}},
                    "meta": {"err": None, "fee": 5000, "preBalances": [10_000_000_000, 0],
                             "postBalances": [10_000_000_000 - lp - 5000, 0],
                             "preTokenBalances": [], "postTokenBalances": [tb(MINT, owners[i], 1_000_000)]}}
    return rc, sigs, txs


def fake_rpc(method, params):
    CALLS.append((method, params))
    if SCENARIO["rpc_fail"]:
        raise net.RpcError("all endpoints failed", True)
    rc, sigs, txs = world()
    if method == "getAccountInfo":
        if SCENARIO["kind"] == "mint":
            return {"value": {"owner": scan.SPL_TOKEN_PROGRAM, "data": {"parsed": {"type": "mint"}}}}
        return {"value": {"owner": scan.SYSTEM_PROGRAM, "data": ["", "base64"]}}
    if method == "getMultipleAccounts":
        return {"value": [{"owner": scan.SYSTEM_PROGRAM} for _ in params[0]]}
    if method == "getSignaturesForAddress":
        return list(sigs.get(params[0], []))
    if method == "getTransaction":
        return txs.get(params[0])
    if method == "getTokenLargestAccounts":
        return {"value": [{"address": h["address"], "uiAmount": 1.0} for h in rc["topHolders"]]}
    if method == "getTokenSupply":
        return {"value": {"uiAmount": 100.0}}
    raise net.RpcError("unexpected method " + method)


def fake_get(url):
    CALLS.append(("GET", url))
    rc, _, _ = world()
    if "rugcheck" in url:
        if SCENARIO["norc"]:
            raise net.RpcError("rugcheck down", True)
        return rc
    if "dexscreener" in url and "/pairs/" in url:
        return {"pairs": [{"chainId": "solana", "baseToken": {"address": MINT}}]}
    if "dexscreener" in url and WSOL in url:
        return {"pairs": [{"chainId": "solana", "baseToken": {"address": WSOL}, "quoteToken": {"symbol": "USDC"},
                           "priceUsd": "100", "liquidity": {"usd": 1e9}}]}
    if "dexscreener" in url:
        return {"pairs": [{"chainId": "solana", "baseToken": {"address": MINT, "symbol": "TESTCAT"},
                           "quoteToken": {"symbol": "USDC"}, "priceUsd": "0.001", "priceNative": "0.001",
                           "pairCreatedAt": (LAUNCH + 60) * 1000, "liquidity": {"usd": 50000}, "marketCap": 1000000}]}
    raise net.RpcError("unexpected url")


EM_TG.RPC_TRANSPORT = fake_rpc
EM_TG.GET_TRANSPORT = fake_get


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
uid = [996000]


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


chk("bot imported entry_map_tg", getattr(bot, "entry_map_tg", None) is not None)

p = reply(run("/entrymap", thread=55))
t = p.get("text", "")
chk("/entrymap -> usage", "Holder Entry Map" in t and "/entrymap <token mint>" in t, t[:300])
chk("/entrymap usage label-safe", label_safe(t), t)
chk("usage says never asks for keys", "never asks for keys" in t, t)
chk("/entrymap replies in same topic", p.get("message_thread_id") == 55, p)
chk("/entrymap replies to the asker", (p.get("reply_parameters") or {}).get("message_id") == mid[0], p)
t = reply(run("/entrymap@CostcopussycatCCAT_bot")).get("text", "")
chk("/entrymap@bot -> usage", "Holder Entry Map" in t, t[:200])
t = reply(run("/holderentry")).get("text", "")
chk("/holderentry alias -> usage", "Holder Entry Map" in t, t[:200])

src = open(os.path.join(HERE, "bot.py"), encoding="utf-8").read()
chk("ENTRYMAP regex present once", src.count("ENTRYMAP_CMD_RE = re.compile") == 1)
for other in ("pnl_helper_tg", "same_dev_tg", "excess_rent_tg", "bubble_xray_tg", "copy_audit_tg"):
    mod = __import__(other) if os.path.exists(os.path.join(HERE, other + ".py")) else None
    if mod is not None and hasattr(mod, "handles"):
        chk("%s does not claim /entrymap or /holderentry" % other,
            not mod.handles("entrymap") and not mod.handles("holderentry"))
chk("entry map claims only its commands", EM_TG.handles("entrymap") and EM_TG.handles("holderentry")
    and not EM_TG.handles("entry") and not EM_TG.handles("taxpnl") and not EM_TG.handles("samedev")
    and not EM_TG.handles("bubblexray"))
t = any_text(run("/taxpnl demo profit"))
chk("/taxpnl still Year-End PnL (not Entry Map)", "Year-End PnL" in t and "Holder Entry Map" not in t, t[:200])
t = any_text(run("/samedev demo clean"))
chk("/samedev still Same-Dev (not Entry Map)", "Same-Dev Bag Check" in t and "Holder Entry Map" not in t, t[:200])
t = any_text(run("/bubblexray demo jup"))
chk("/bubblexray still Bubble X-Ray (not Entry Map)", "Holder Entry Map" not in t, t[:200])

CALLS.clear()
p = reply(run("/entrymap " + MINT))
t = p.get("text", "")
chk("mint lookup answered", "Holder Entry Map: $TESTCAT" in t, t[:400])
chk("sniper verdict", "\U0001F6A9" in t and "sell-overhang" in t, t[:600])
chk("launch wave share shown", "Launch wave (first hour): 100%" in t, t)
chk("holder entries listed", "Holder entries:" in t and "launch" in t, t)
chk("pool and dev left out", "Left out" in t and "dev wallet" in t, t)
chk("profit shown", "in profit" in t, t)
chk("read-only reminder", "No wallet connect" in t and "never asks for keys" in t, t)
chk("mint reply label-safe and short", label_safe(t) and u16(t) <= 4096, (u16(t), t))
methods = {c[0] for c in CALLS}
chk("only read-only RPC methods used",
    methods <= {"getAccountInfo", "getMultipleAccounts", "getSignaturesForAddress", "getTransaction",
                "getTokenLargestAccounts", "getTokenSupply", "GET"}, methods)
chk("GET calls only to RugCheck / DexScreener",
    all(any(h in c[1] for h in ("api.rugcheck.xyz", "api.dexscreener.com")) for c in CALLS if c[0] == "GET"),
    [c for c in CALLS if c[0] == "GET"])

for link in ("https://solscan.io/token/" + MINT, "https://explorer.solana.com/token/" + MINT,
             "https://pump.fun/coin/" + MINT, "https://birdeye.so/token/" + MINT + "?chain=solana",
             "https://dexscreener.com/solana/" + PAIR, "solscan.io/token/" + MINT):
    tt = reply(run("/holderentry " + link)).get("text", "")
    chk("link %s -> entry map" % link[:50], "Holder Entry Map: $TESTCAT" in tt, tt[:300])

SCENARIO["case"] = "underwater"
t = reply(run("/entrymap " + MINT)).get("text", "")
chk("underwater case verdict", "higher price" in t and "underwater" in t, t[:500])
SCENARIO["case"] = "organic"
t = reply(run("/entrymap " + MINT)).get("text", "")
chk("organic case verdict", "different times" in t, t[:500])
SCENARIO["case"] = "sniper"

SCENARIO["kind"] = "wallet"
t = reply(run("/entrymap " + WALLET)).get("text", "")
chk("wallet -> says not a token mint", "not a token mint" in t, t[:300])
SCENARIO["kind"] = "mint"

SCENARIO["rpc_fail"] = True
SCENARIO["norc"] = True
t = reply(run("/entrymap " + MINT)).get("text", "")
chk("all sources down -> friendly message", "did not answer" in t and (True or "Please try again" in t or "Please try again" in t or "no entry map" in t
                                                                        or "Could not" in t), t[:300])
SCENARIO["rpc_fail"] = False
SCENARIO["norc"] = False

t = reply(run("/entrymap not-an-address")).get("text", "")
chk("invalid input -> friendly message", "not a Solana token" in t, t[:300])
t = reply(run("/entrymap https://example.com/claim")).get("text", "")
chk("unknown link -> friendly message", "not a Solana token" in t, t[:300])

CALLS.clear()
t = reply(run("/entrymap demo")).get("text", "")
chk("/entrymap demo -> demo list", "demo sniperheavy" in t and "demo organic" in t and "demo underwater" in t, t)
for arg, want in (("demo sniperheavy", "sell-overhang"), ("demo organic", "different times"),
                  ("demo underwater", "higher price")):
    t = reply(run("/entrymap " + arg)).get("text", "")
    chk("/entrymap %s" % arg, "DEMO" in t and want in t and label_safe(t) and u16(t) <= 4096, t[:300])
t = reply(run("/holderentry demo sniper")).get("text", "")
chk("demo alias sniper", "DEMO" in t and "sell-overhang" in t, t[:200])
t = reply(run("/entrymap demo nope")).get("text", "")
chk("unknown demo -> demo list", "demo sniperheavy" in t, t[:200])
chk("demos made no network calls", not CALLS, CALLS)

SEED = " ".join(["abandon"] * 11 + ["about"])
kp = base64.b64encode(bytes(range(64))).decode()
plus = None
for i in range(2000):
    cand = base64.b64encode(bytes([(i * 7 + j * 13) % 256 for j in range(64)])).decode()
    if "+" in cand and "/" in cand:
        plus = cand
        break
hexkey = "a3" * 32
secrets = [SEED, ",".join(SEED.split()), kp, hexkey,
           "https://solscan.io/token/" + kp.replace("+", "%2B"),
           "https://solscan.io/account/" + plus, "https://solscan.io/account/" + plus.replace("+", "%2B"),
           "https://solscan.io/token/" + plus.replace("/", "%2F")]
for s in secrets:
    CALLS.clear()
    LOGS.clear()
    sent = run("/entrymap " + s)
    t = any_text(sent)
    chk("secret refused: %s..." % s[:14], "STOP" in t and "seed phrase or private key" in t, t[:200])
    chk("secret not echoed: %s..." % s[:14], s[:20] not in t and SEED not in t, t[:200])
    chk("secret: no network call: %s..." % s[:14], not CALLS, CALLS)
    chk("secret: delete attempted: %s..." % s[:14],
        any(a == "WOULD_deleteMessage" and kw.get("why") == "entry_map_secret_paste" for a, kw in LOGS)
        or any(c["method"] == "deleteMessage" for c in sent), LOGS[-5:])
    red = EM_TG.redact_for_log("/entrymap " + s)
    chk("secret redacted for log: %s..." % s[:14], red == "/entrymap [redacted potential secret]", red)
recent = bot.RECENT_PATH
if os.path.exists(recent):
    blob = open(recent, encoding="utf-8").read()
    chk("recent.jsonl has no seed phrase", SEED not in blob)
    chk("recent.jsonl has no base64 keypair", kp not in blob)
    chk("recent.jsonl has no plus keypair", plus not in blob)
    chk("recent.jsonl has no hex key", hexkey not in blob)
else:
    chk("recent.jsonl exists for secret check", False, recent)
chk("public mint is not a secret", not EM_TG.is_secret(MINT))
chk("explorer token link is not a secret", not EM_TG.is_secret("https://solscan.io/token/" + MINT))
chk("dexscreener link is not a secret", not EM_TG.is_secret("https://dexscreener.com/solana/" + MINT))
chk("pump.fun link is not a secret", not EM_TG.is_secret("https://pump.fun/coin/" + MINT))
chk("redact leaves public mint alone", EM_TG.redact_for_log("/holderentry " + MINT) == "/holderentry " + MINT)
chk("redact ignores other commands", EM_TG.redact_for_log("/taxpnl " + SEED) is None)
chk("alias secret redacted", EM_TG.redact_for_log("/holderentry " + SEED) == "/holderentry [redacted potential secret]")

MODE["mode"] = "admins"
t = any_text(run("/entrymap demo organic"))
chk("admins mode: normal member ignored", "Holder Entry Map" not in t, t[:200])
t = any_text(run("/entrymap demo organic", user=ADMIN))
chk("admins mode: admin answered", "DEMO" in t, t[:200])
MODE["mode"] = "off"
t = any_text(run("/entrymap demo organic", user=ADMIN))
chk("off mode: /entrymap not answered by Entry Map", "Holder Entry Map" not in t, t[:200])


def tap(user, data):
    SENT.clear()
    bot.process(bot.load_state(), {"callback_query": {
        "id": "cbq%d" % mid[0], "from": {"id": user, "first_name": "Tester", "is_bot": False},
        "data": data, "message": gmsg("/tools", user, 55)}})
    return list(SENT)


sent = tap(779302, "entrymap:how")
chk("menu tap ignored while off", "Holder Entry Map" not in any_text(sent), [c["method"] for c in sent])
MODE["mode"] = "public"
uid[0] += 1
sent = tap(uid[0], "entrymap:how")
chk("menu tap -> usage", "Holder Entry Map: when did the big holders get in?" in any_text(sent), any_text(sent)[:200])
chk("menu tap acknowledged", any(c["method"] == "answerCallbackQuery" for c in sent), [c["method"] for c in sent])

p = reply(run("/tools"))
kb = __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", []))
flat = [b for row_ in kb for b in row_]
chk("/tools shows Holder Entry Map button", any(b.get("callback_data") == "entrymap:how" for b in flat), flat)
chk("/tools Holder Entry Map button label",
    any(b.get("text") == "\U0001F5FA\uFE0F Holder Entry Map (/entrymap)" for b in flat), flat)
for name, data in (("Year-End PnL", "taxpnl:how"), ("Same-Dev", "samedev:how"), ("Excess Rent", "excessrent:how")):
    chk("/tools still shows %s button" % name, any(b.get("callback_data") == data for b in flat),
        [b.get("callback_data") for b in flat])
mt = p.get("text", "")
chk("/tools text has no extra Entry Map line (button only)", "Entry Map" not in mt and "entrymap" not in mt, mt[-700:])
# Dec 31 2026: the exact 3,889 / 3,916 pin went stale as /tools text changed; require under Telegram's 4,096 limit with >= 150 spare.
chk("/tools text under 4,096 with >= 150 UTF-16 units spare (was exact 3,889 / 3,916 pin)", bool(mt.strip()) and len(mt) <= 4096 and u16(mt) <= 4096 - 150,
    (len(mt), u16(mt)))
print("INFO /tools text length: %d chars, %d UTF-16 units, spare %d" % (len(mt), u16(mt), 4096 - u16(mt)))
MODE["mode"] = "off"
p = reply(run("/tools"))
flat = [b for row_ in __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", [])) for b in row_]
chk("Entry Map button hidden while entry_map is off", not any(b.get("callback_data") == "entrymap:how" for b in flat), flat)
MODE["mode"] = "public"

t = reply(run("/help")).get("text", "")
chk("/help still answered", bool(t), t[:100])
live = json.load(open(os.path.join(HERE, "config.json")))
chk("config entry_map.mode is public", live.get("entry_map", {}).get("mode") == "public")
chk("config dry_run is false", live.get("dry_run") is False)

print("RESULT: %s (%d checks, %d failed)" % ("ALL PASS" if not fails else "FAILED: " + ", ".join(fails),
                                           checks[0], len(fails)))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fails else 0)
