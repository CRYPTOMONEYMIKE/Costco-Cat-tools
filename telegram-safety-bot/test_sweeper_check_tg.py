#!/usr/bin/env python3
"""Offline checks for /sweepcheck /solsweep (Sweeper-Bot Detector) inside bot.py.
Telegram API and Solana RPC mocked, DRY_RUN forced, temp state files. Nothing is posted."""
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
tmp = tempfile.mkdtemp(prefix="sweeper_check_tg_test_")
SC = os.environ.get("SWEEPER_CHECK_DIR") or "/workspace/tools/sweeper-check"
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
import sweeper_check_tg as SC_TG  # noqa: E402
from sweepercheck import net, scan  # noqa: E402

SC_TG.SYNC = True
MODE = {"mode": "public", "user_cooldown_seconds": 30}
SC_TG.cfg = lambda: dict(MODE)
SENT, LOGS, CALLS = [], [], []

ALPH = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
S = 1_000_000_000


def b58(b):
    n = int.from_bytes(b, "big")
    s = ""
    while n:
        n, r = divmod(n, 58)
        s = ALPH[r] + s
    return s


def addr(tag):
    return b58(hashlib.sha256(("tg-" + tag).encode()).digest())


W, THIEF, A, B = addr("wallet"), addr("thief"), addr("a"), addr("b")
MINT = "DtcicPCKTKeAh7TDEzTym3hXeoHAoMiBdYJhMYxZpump"
SCENARIO = {"rpc_fail": False, "kind": "wallet", "case": "compromised", "delegate": False}


def raw_tx(wallet, slot, t, pre, post, transfers=(), fee_payer=None):
    fp = fee_payer or wallet
    keys = [fp]
    for k in [wallet] + [x for tr in transfers for x in tr[:2]]:
        if k not in keys:
            keys.append(k)
    pre_b = {k: 5 * S for k in keys}
    post_b = dict(pre_b)
    pre_b[wallet], post_b[wallet] = pre, post
    ins = [{"program": "system", "programId": scan.SYSTEM_PROGRAM, "parsed": {
        "type": "transfer", "info": {"source": s_, "destination": d_, "lamports": l_}}} for s_, d_, l_ in transfers]
    return {"slot": slot, "blockTime": t,
            "meta": {"err": None, "fee": 5000, "preBalances": [pre_b[k] for k in keys],
                     "postBalances": [post_b[k] for k in keys], "preTokenBalances": [], "postTokenBalances": [],
                     "innerInstructions": []},
            "transaction": {"message": {"accountKeys": [{"pubkey": k, "signer": k in (fp, wallet)} for k in keys],
                                        "instructions": ins}}}


def world():
    if SCENARIO["case"] == "compromised":
        txs, bal, t, slot = {}, 900_000, 1_798_200_000, 390_000_000
        for i, amt in enumerate((1.2, 0.5, 2.0)):
            lam = int(amt * S)
            txs["in%d" % i] = raw_tx(W, slot, t, bal, bal + lam, [(A, W, lam)], fee_payer=A)
            txs["out%d" % i] = raw_tx(W, slot + 8, t + 4, bal + lam, 890_880, [(W, THIEF, bal + lam - 895_880)])
            bal = 890_880
            t, slot = t + 7200, slot + 18000
        return txs
    if SCENARIO["case"] == "watch":
        return {"a": raw_tx(W, 100, 1000, S, 2 * S, [(A, W, S)], fee_payer=A),
                "b": raw_tx(W, 150, 1020, 2 * S, 100_000, [(W, B, 2 * S - 105_000)])}
    return {"a": raw_tx(W, 100, 1000, 2 * S, 3 * S, [(A, W, S)], fee_payer=A),
            "b": raw_tx(W, 50000, 20000, 3 * S, 2 * S, [(W, B, S)]),
            "c": raw_tx(W, 90000, 40000, 2 * S, 3 * S, [(B, W, S)], fee_payer=B)}


def fake_rpc(method, params):
    CALLS.append((method, params))
    if SCENARIO["rpc_fail"]:
        raise net.RpcError("all endpoints failed", True)
    if method == "getAccountInfo":
        if SCENARIO["kind"] == "mint":
            return {"value": {"owner": scan.SPL_TOKEN_PROGRAM, "lamports": 1, "data": {"parsed": {"type": "mint"}}}}
        return {"value": {"owner": scan.SYSTEM_PROGRAM, "lamports": 900_000, "executable": False,
                          "data": ["", "base64"]}}
    if method == "getSignaturesForAddress":
        rows = [{"signature": s, "slot": r["slot"], "blockTime": r["blockTime"], "err": None}
                for s, r in world().items()]
        return sorted(rows, key=lambda r: -r["slot"])
    if method == "getTransaction":
        return world().get(params[0])
    if method == "getTokenAccountsByOwner":
        if SCENARIO["delegate"] and params[1]["programId"] == scan.SPL_TOKEN_PROGRAM:
            return {"value": [{"pubkey": addr("ta"), "account": {"data": {"parsed": {"info": {
                "mint": MINT, "delegate": THIEF, "tokenAmount": {"uiAmountString": "10"}}}}}}]}
        return {"value": []}
    raise net.RpcError("unexpected method " + method)


SC_TG.RPC_TRANSPORT = fake_rpc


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


chk("bot imported sweeper_check_tg", getattr(bot, "sweeper_check_tg", None) is not None)

p = reply(run("/sweepcheck", thread=55))
t = p.get("text", "")
chk("/sweepcheck -> usage", "Sweeper-Bot Detector" in t and "/sweepcheck <public wallet address>" in t, t[:300])
chk("/sweepcheck usage label-safe", label_safe(t), t)
chk("usage says never asks for keys", "never asks for keys" in t, t)
chk("/sweepcheck replies in same topic", p.get("message_thread_id") == 55, p)
chk("/sweepcheck replies to the asker", (p.get("reply_parameters") or {}).get("message_id") == mid[0], p)
t = reply(run("/sweepcheck@CostcopussycatCCAT_bot")).get("text", "")
chk("/sweepcheck@bot -> usage", "Sweeper-Bot Detector" in t, t[:200])
t = reply(run("/solsweep")).get("text", "")
chk("/solsweep alias -> usage", "Sweeper-Bot Detector" in t, t[:200])

src = open(os.path.join(HERE, "bot.py"), encoding="utf-8").read()
chk("SWEEPER regex present once", src.count("SWEEPER_CMD_RE = re.compile") == 1)
for other in ("entry_map_tg", "pnl_helper_tg", "same_dev_tg", "excess_rent_tg", "crypto_first_aid_tg",
              "safety_hub_tg"):
    mod = __import__(other) if os.path.exists(os.path.join(HERE, other + ".py")) else None
    if mod is not None and hasattr(mod, "handles"):
        chk("%s does not claim /sweepcheck or /solsweep" % other,
            not mod.handles("sweepcheck") and not mod.handles("solsweep"))
chk("sweeper check claims only its commands", SC_TG.handles("sweepcheck") and SC_TG.handles("solsweep")
    and not SC_TG.handles("sweeper") and not SC_TG.handles("drainercheck") and not SC_TG.handles("entrymap")
    and not SC_TG.handles("sweep"))
t = any_text(run("/sweeper"))
chk("/sweeper still the EVM EIP-7702 check (not Sweeper-Bot Detector)", "Sweeper-Bot Detector" not in t, t[:300])
t = any_text(run("/entrymap demo organic"))
chk("/entrymap still Holder Entry Map", "Holder Entry Map" in t and "Sweeper-Bot Detector" not in t, t[:200])
t = any_text(run("/taxpnl demo profit"))
chk("/taxpnl still Year-End PnL", "Year-End PnL" in t and "Sweeper-Bot Detector" not in t, t[:200])
t = any_text(run("/firstaid"))
chk("/firstaid still Crypto First-Aid", "Sweeper-Bot Detector" not in t, t[:200])

CALLS.clear()
p = reply(run("/sweepcheck " + W))
t = p.get("text", "")
chk("wallet lookup answered", "Sweeper-Bot Detector: wallet" in t, t[:400])
chk("compromised verdict", "LIKELY COMPROMISED" in t, t[:600])
chk("urgent steps shown", "DO NOT send more SOL" in t and "brand-new wallet on a clean device" in t
    and "Never share your seed phrase" in t, t)
chk("rapid sweeps listed", "Rapid sweeps" in t and "after 4 seconds" in t, t)
chk("recurring destination shown", "Recurring destination" in t and "3 of the 3" in t, t)
chk("near empty shown", "Left near empty" in t, t)
chk("read-only reminder", "No wallet connect" in t and "never asks for keys" in t, t)
chk("wallet reply label-safe and short", label_safe(t) and u16(t) <= 4096, (u16(t), t))
chk("full addresses not printed", W not in t and THIEF not in t, t)
methods = {c[0] for c in CALLS}
chk("only read-only RPC methods used",
    methods <= {"getAccountInfo", "getSignaturesForAddress", "getTransaction", "getTokenAccountsByOwner"}, methods)

for link in ("https://solscan.io/account/" + W, "https://explorer.solana.com/address/" + W,
             "solscan.io/account/" + W, "https://solana.fm/address/" + W):
    tt = reply(run("/solsweep " + link)).get("text", "")
    chk("link %s -> sweeper check" % link[:45], "LIKELY COMPROMISED" in tt, tt[:300])

SCENARIO["case"] = "watch"
t = reply(run("/sweepcheck " + W)).get("text", "")
chk("watch case verdict", "WATCH" in t and "LIKELY" not in t, t[:500])
SCENARIO["case"] = "clean"
t = reply(run("/sweepcheck " + W)).get("text", "")
chk("clean case verdict", "NO SWEEPER SIGNS" in t, t[:500])
SCENARIO["delegate"] = True
t = reply(run("/sweepcheck " + W)).get("text", "")
chk("delegate on clean history -> WATCH", "WATCH" in t and "delegate" in t, t[:600])
SCENARIO["delegate"] = False
SCENARIO["case"] = "compromised"

SCENARIO["kind"] = "mint"
t = reply(run("/sweepcheck " + MINT)).get("text", "")
chk("mint -> says not a wallet", "not a wallet" in t, t[:300])
SCENARIO["kind"] = "wallet"

SCENARIO["rpc_fail"] = True
t = reply(run("/sweepcheck " + W)).get("text", "")
chk("RPC down -> friendly message", "did not answer" in t, t[:300])
SCENARIO["rpc_fail"] = False

t = reply(run("/sweepcheck not-an-address")).get("text", "")
chk("invalid input -> friendly message", "not a Solana wallet" in t, t[:300])
t = reply(run("/sweepcheck https://example.com/claim")).get("text", "")
chk("unknown link -> friendly message", "not a Solana wallet" in t, t[:300])

CALLS.clear()
t = reply(run("/sweepcheck demo")).get("text", "")
chk("/sweepcheck demo -> demo list", "demo compromised" in t and "demo watch" in t and "demo clean" in t, t)
for arg, want in (("demo compromised", "LIKELY COMPROMISED"), ("demo watch", "WATCH"),
                  ("demo clean", "NO SWEEPER SIGNS")):
    t = reply(run("/sweepcheck " + arg)).get("text", "")
    chk("/sweepcheck %s" % arg, "DEMO" in t and want in t and label_safe(t) and u16(t) <= 4096, t[:300])
t = reply(run("/solsweep demo swept")).get("text", "")
chk("demo alias swept", "DEMO" in t and "LIKELY COMPROMISED" in t, t[:200])
t = reply(run("/sweepcheck demo nope")).get("text", "")
chk("unknown demo -> demo list", "demo compromised" in t, t[:200])
chk("demos made no network calls", not CALLS, CALLS)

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
           "https://solscan.io/account/" + plus, "https://solscan.io/account/" + plus.replace("+", "%2B"),
           "https://solscan.io/account/" + plus.replace("/", "%2F")]
for s in secrets:
    CALLS.clear()
    LOGS.clear()
    sent = run("/sweepcheck " + s)
    t = any_text(sent)
    chk("secret refused: %s..." % s[:14], "STOP" in t and "seed phrase or private key" in t, t[:200])
    chk("secret not echoed: %s..." % s[:14], s[:20] not in t and SEED not in t, t[:200])
    chk("secret: no network call: %s..." % s[:14], not CALLS, CALLS)
    chk("secret: delete attempted: %s..." % s[:14],
        any(a == "WOULD_deleteMessage" and kw.get("why") == "sweeper_check_secret_paste" for a, kw in LOGS)
        or any(c["method"] == "deleteMessage" for c in sent), LOGS[-5:])
    red = SC_TG.redact_for_log("/sweepcheck " + s)
    chk("secret redacted for log: %s..." % s[:14], red == "/sweepcheck [redacted potential secret]", red)
recent = bot.RECENT_PATH
if os.path.exists(recent):
    blob = open(recent, encoding="utf-8").read()
    chk("recent.jsonl has no seed phrase", SEED not in blob)
    chk("recent.jsonl has no base64 keypair", kp not in blob)
    chk("recent.jsonl has no plus keypair", plus not in blob)
    chk("recent.jsonl has no hex key", "a3" * 32 not in blob)
else:
    chk("recent.jsonl exists for secret check", False, recent)
chk("public wallet is not a secret", not SC_TG.is_secret(W))
chk("explorer account link is not a secret", not SC_TG.is_secret("https://solscan.io/account/" + W))
chk("explorer address link is not a secret", not SC_TG.is_secret("https://explorer.solana.com/address/" + W))
chk("redact leaves public wallet alone", SC_TG.redact_for_log("/solsweep " + W) == "/solsweep " + W)
chk("redact ignores other commands", SC_TG.redact_for_log("/entrymap " + SEED) is None)
chk("alias secret redacted", SC_TG.redact_for_log("/solsweep " + SEED) == "/solsweep [redacted potential secret]")

MODE["mode"] = "admins"
t = any_text(run("/sweepcheck demo clean"))
chk("admins mode: normal member ignored", "Sweeper-Bot Detector" not in t, t[:200])
t = any_text(run("/sweepcheck demo clean", user=ADMIN))
chk("admins mode: admin answered", "DEMO" in t, t[:200])
MODE["mode"] = "off"
t = any_text(run("/sweepcheck demo clean", user=ADMIN))
chk("off mode: /sweepcheck not answered by Sweeper-Bot Detector", "Sweeper-Bot Detector" not in t, t[:200])


def tap(user, data):
    SENT.clear()
    bot.process(bot.load_state(), {"callback_query": {
        "id": "cbq%d" % mid[0], "from": {"id": user, "first_name": "Tester", "is_bot": False},
        "data": data, "message": gmsg("/tools", user, 55)}})
    return list(SENT)


sent = tap(779302, "sweepcheck:how")
chk("menu tap ignored while off", "Sweeper-Bot Detector" not in any_text(sent), [c["method"] for c in sent])
MODE["mode"] = "public"
uid[0] += 1
sent = tap(uid[0], "sweepcheck:how")
chk("menu tap -> usage", "Sweeper-Bot Detector: is a stolen wallet" in any_text(sent), any_text(sent)[:200])
chk("menu tap acknowledged", any(c["method"] == "answerCallbackQuery" for c in sent), [c["method"] for c in sent])

p = reply(run("/tools"))
kb = __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", []))
flat = [b for row_ in kb for b in row_]
chk("/tools shows Sweeper Check button", any(b.get("callback_data") == "sweepcheck:how" for b in flat), flat)
chk("/tools Sweeper Check button label",
    any(b.get("text") == "\U0001F9F9 Sweeper Check (/sweepcheck)" for b in flat), flat)
for name, data in (("Holder Entry Map", "entrymap:how"), ("Year-End PnL", "taxpnl:how"), ("Same-Dev", "samedev:how"),
                   ("Excess Rent", "excessrent:how")):
    chk("/tools still shows %s button" % name, any(b.get("callback_data") == data for b in flat),
        [b.get("callback_data") for b in flat])
mt = p.get("text", "")
chk("/tools text has no extra Sweeper line (button only)", "Sweeper" not in mt and "sweepcheck" not in mt, mt[-700:])
# Dec 31 2026: the exact 3,889 / 3,916 pin went stale as /tools text changed; require under Telegram's 4,096 limit with >= 150 spare.
chk("/tools text under 4,096 with >= 150 UTF-16 units spare (was exact 3,889 / 3,916 pin)", bool(mt.strip()) and len(mt) <= 4096 and u16(mt) <= 4096 - 150,
    (len(mt), u16(mt)))
print("INFO /tools text length: %d chars, %d UTF-16 units, spare %d" % (len(mt), u16(mt), 4096 - u16(mt)))
MODE["mode"] = "off"
p = reply(run("/tools"))
flat = [b for row_ in __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", [])) for b in row_]
chk("Sweeper Check button hidden while sweeper_check is off",
    not any(b.get("callback_data") == "sweepcheck:how" for b in flat), flat)
MODE["mode"] = "public"

t = reply(run("/help")).get("text", "")
chk("/help still answered", bool(t), t[:100])
live = json.load(open(os.path.join(HERE, "config.json")))
chk("config sweeper_check.mode is public", live.get("sweeper_check", {}).get("mode") == "public")
chk("config dry_run is false", live.get("dry_run") is False)

print("RESULT: %s (%d checks, %d failed)" % ("ALL PASS" if not fails else "FAILED: " + ", ".join(fails),
                                           checks[0], len(fails)))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fails else 0)
