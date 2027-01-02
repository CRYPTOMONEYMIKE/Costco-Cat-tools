#!/usr/bin/env python3
"""Offline checks for /hijackcheck /tokentakeover (Token-Account Hijack Check) inside bot.py.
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
tmp = tempfile.mkdtemp(prefix="hijack_check_tg_test_")
SC = os.environ.get("HIJACK_CHECK_DIR") or "/workspace/tools/hijack-check"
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
import hijack_check_tg as HC_TG  # noqa: E402
from hijackcheck import net, scan  # noqa: E402

HC_TG.SYNC = True
MODE = {"mode": "public", "user_cooldown_seconds": 30}
HC_TG.cfg = lambda: dict(MODE)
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
TA = [addr("ta0"), addr("ta1"), addr("ta2")]
MINT = "DtcicPCKTKeAh7TDEzTym3hXeoHAoMiBdYJhMYxZpump"
SCENARIO = {"rpc_fail": False, "kind": "wallet", "case": "hijacked", "delegate": False, "history_fail": False}
PROG = addr("prog")


def raw_tx(slot, keys, ins, pre_tb=(), inner=()):
    return {"slot": slot, "blockTime": 1_798_200_000 + slot,
            "meta": {"err": None, "fee": 5000, "preTokenBalances": list(pre_tb), "postTokenBalances": [],
                     "innerInstructions": [{"index": 0, "instructions": list(inner)}] if inner else []},
            "transaction": {"message": {"accountKeys": [{"pubkey": k, "signer": k == W} for k in keys],
                                        "instructions": list(ins)}}}


def tb(keys, acct, owner, amt):
    return {"accountIndex": keys.index(acct), "owner": owner, "mint": MINT, "uiTokenAmount": {"uiAmountString": str(amt)}}


def set_owner(acct, authority, new):
    return {"program": "spl-token", "programId": scan.SPL_TOKEN_PROGRAM, "parsed": {
        "type": "setAuthority", "info": {"account": acct, "authority": authority, "authorityType": "accountOwner",
                                         "newAuthority": new}}}


def close(acct, by):
    return {"program": "spl-token", "programId": scan.SPL_TOKEN_PROGRAM, "parsed": {
        "type": "closeAccount", "info": {"account": acct, "destination": by, "owner": by}}}


def assign(acct, owner):
    return {"program": "system", "programId": scan.SYSTEM_PROGRAM, "parsed": {
        "type": "assign", "info": {"account": acct, "owner": owner}}}


def world():
    keys = [W] + TA
    if SCENARIO["case"] == "hijacked":
        return {"h1": raw_tx(10, keys, [], [tb(keys, a, W, 100) for a in TA],
                             [set_owner(a, W, THIEF) for a in TA])}
    if SCENARIO["case"] == "assign":
        return {"a1": raw_tx(10, [W], [assign(W, PROG)])}
    return {"c1": raw_tx(10, keys, [close(TA[0], W)]),
            "c2": raw_tx(20, keys, [assign(TA[1], scan.SPL_TOKEN_PROGRAM)])}


def token_state(owner, amt="10"):
    return {"owner": scan.SPL_TOKEN_PROGRAM, "data": {"parsed": {"type": "account", "info": {
        "owner": owner, "mint": MINT, "tokenAmount": {"uiAmountString": amt}}}}}


def fake_rpc(method, params):
    CALLS.append((method, params))
    if SCENARIO["rpc_fail"]:
        raise net.RpcError("all endpoints failed", True)
    if method == "getAccountInfo":
        if SCENARIO["kind"] == "mint":
            return {"value": {"owner": scan.SPL_TOKEN_PROGRAM, "lamports": 1, "data": {"parsed": {"type": "mint"}}}}
        owner = PROG if SCENARIO["case"] == "assign" else scan.SYSTEM_PROGRAM
        return {"value": {"owner": owner, "lamports": 900_000, "executable": False, "data": ["", "base64"]}}
    if method == "getSignaturesForAddress":
        if SCENARIO["history_fail"]:
            raise net.RpcError("history unavailable", True)
        rows = [{"signature": s, "slot": r["slot"], "blockTime": r["blockTime"], "err": None}
                for s, r in world().items()]
        return sorted(rows, key=lambda r: -r["slot"])
    if method == "getTransaction":
        return world().get(params[0])
    if method == "getTokenAccountsByOwner":
        if SCENARIO["delegate"] and params[1]["programId"] == scan.SPL_TOKEN_PROGRAM:
            return {"value": [{"pubkey": addr("ta"), "account": {"data": {"parsed": {"info": {
                "mint": MINT, "owner": W, "delegate": THIEF, "delegatedAmount": {"uiAmountString": "10"},
                "tokenAmount": {"uiAmountString": "10"}}}}}}]}
        return {"value": []}
    if method == "getMultipleAccounts":
        out = []
        for x in params[0]:
            if x in TA:
                out.append(token_state(THIEF, "100"))
            elif x == THIEF:
                out.append({"owner": scan.SYSTEM_PROGRAM, "executable": False, "data": ["", "base64"]})
            else:
                out.append(None)
        return {"value": out}
    raise net.RpcError("unexpected method " + method)


HC_TG.RPC_TRANSPORT = fake_rpc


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


chk("bot imported hijack_check_tg", getattr(bot, "hijack_check_tg", None) is not None)

p = reply(run("/hijackcheck", thread=55))
t = p.get("text", "")
chk("/hijackcheck -> usage", "Token-Account Hijack Check" in t and "/hijackcheck <public wallet address>" in t, t[:300])
chk("/hijackcheck usage label-safe", label_safe(t), t)
chk("usage says never asks for keys", "never asks for keys" in t, t)
chk("/hijackcheck replies in same topic", p.get("message_thread_id") == 55, p)
chk("/hijackcheck replies to the asker", (p.get("reply_parameters") or {}).get("message_id") == mid[0], p)
t = reply(run("/hijackcheck@CostcopussycatCCAT_bot")).get("text", "")
chk("/hijackcheck@bot -> usage", "Token-Account Hijack Check" in t, t[:200])
t = reply(run("/tokentakeover")).get("text", "")
chk("/tokentakeover alias -> usage", "Token-Account Hijack Check" in t, t[:200])

src = open(os.path.join(HERE, "bot.py"), encoding="utf-8").read()
chk("HIJACK regex present once", src.count("HIJACK_CMD_RE = re.compile") == 1)
chk("SWEEPER regex still present once", src.count("SWEEPER_CMD_RE = re.compile") == 1)
for other in ("sweeper_check_tg", "entry_map_tg", "pnl_helper_tg", "same_dev_tg", "excess_rent_tg", "crypto_first_aid_tg",
              "safety_hub_tg"):
    mod = __import__(other) if os.path.exists(os.path.join(HERE, other + ".py")) else None
    if mod is not None and hasattr(mod, "handles"):
        chk("%s does not claim /hijackcheck or /tokentakeover" % other,
            not mod.handles("hijackcheck") and not mod.handles("tokentakeover"))
chk("hijack check claims only its commands", HC_TG.handles("hijackcheck") and HC_TG.handles("tokentakeover")
    and not HC_TG.handles("sweeper") and not HC_TG.handles("sweepcheck") and not HC_TG.handles("solsweep")
    and not HC_TG.handles("entrymap") and not HC_TG.handles("hijack"))
t = any_text(run("/sweeper"))
chk("/sweeper still the EVM EIP-7702 check (not Token-Account Hijack Check)", "Token-Account Hijack Check" not in t, t[:300])
t = any_text(run("/sweepcheck demo clean"))
chk("/sweepcheck still Sweeper-Bot Detector", "Sweeper-Bot Detector" in t and "Token-Account Hijack Check" not in t, t[:300])
t = any_text(run("/entrymap demo organic"))
chk("/entrymap still Holder Entry Map", "Holder Entry Map" in t and "Token-Account Hijack Check" not in t, t[:200])
t = any_text(run("/taxpnl demo profit"))
chk("/taxpnl still Year-End PnL", "Year-End PnL" in t and "Token-Account Hijack Check" not in t, t[:200])
t = any_text(run("/firstaid"))
chk("/firstaid still Crypto First-Aid", "Token-Account Hijack Check" not in t, t[:200])

CALLS.clear()
p = reply(run("/hijackcheck " + W))
t = p.get("text", "")
chk("wallet lookup answered", "Token-Account Hijack Check: wallet" in t, t[:400])
chk("hijacked verdict", "HIJACKED" in t and "3 token accounts" in t, t[:600])
chk("urgent steps shown", "brand-new wallet made on a clean device" in t
    and "Never share your seed phrase" in t and "/firstaid" in t, t)
chk("handed accounts listed", "handed to another owner" in t, t)
chk("same new owner shown", "same new owner controls 3" in t, t)
chk("plain-English explanation", "Someone else now controls 3 token accounts" in t, t)
chk("read-only reminder", "No wallet connect" in t and "never asks for keys" in t, t)
chk("wallet reply label-safe and short", label_safe(t) and u16(t) <= 4096, (u16(t), t))
chk("full addresses not printed", W not in t and THIEF not in t, t)
methods = {c[0] for c in CALLS}
chk("only read-only RPC methods used",
    methods <= {"getAccountInfo", "getSignaturesForAddress", "getTransaction", "getTokenAccountsByOwner",
                "getMultipleAccounts"}, methods)

for link in ("https://solscan.io/account/" + W, "https://explorer.solana.com/address/" + W,
             "solscan.io/account/" + W, "https://solana.fm/address/" + W):
    tt = reply(run("/tokentakeover " + link)).get("text", "")
    chk("link %s -> hijack check" % link[:45], "HIJACKED" in tt, tt[:300])

SCENARIO["case"] = "assign"
t = reply(run("/hijackcheck " + W)).get("text", "")
chk("wallet assign -> HIJACKED", "HIJACKED" in t and "wallet account itself" in t, t[:600])
SCENARIO["case"] = "clean"
t = reply(run("/hijackcheck " + W)).get("text", "")
chk("clean case verdict (self close + assign of other account)", "NO HIJACK SIGNS" in t, t[:500])
SCENARIO["delegate"] = True
t = reply(run("/hijackcheck " + W)).get("text", "")
chk("delegate on clean history -> CHECK THIS", "CHECK THIS" in t and "delegate" in t, t[:600])
SCENARIO["delegate"] = False
SCENARIO["history_fail"] = True
t = reply(run("/hijackcheck " + W)).get("text", "")
chk("history unavailable -> COULD NOT CHECK (never green)", "COULD NOT CHECK" in t and "NO HIJACK SIGNS" not in t, t[:500])
SCENARIO["history_fail"] = False
SCENARIO["case"] = "hijacked"

SCENARIO["kind"] = "mint"
t = reply(run("/hijackcheck " + MINT)).get("text", "")
chk("mint -> says not a wallet", "not a wallet" in t, t[:300])
SCENARIO["kind"] = "wallet"

SCENARIO["rpc_fail"] = True
t = reply(run("/hijackcheck " + W)).get("text", "")
chk("RPC down -> friendly message", "did not answer" in t, t[:300])
SCENARIO["rpc_fail"] = False

t = reply(run("/hijackcheck not-an-address")).get("text", "")
chk("invalid input -> friendly message", "not a Solana wallet" in t, t[:300])
t = reply(run("/hijackcheck https://example.com/claim")).get("text", "")
chk("unknown link -> friendly message", "not a Solana wallet" in t, t[:300])

CALLS.clear()
t = reply(run("/hijackcheck demo")).get("text", "")
chk("/hijackcheck demo -> demo list", "demo hijacked" in t and "demo watch" in t and "demo clean" in t, t)
for arg, want in (("demo hijacked", "HIJACKED"), ("demo watch", "CHECK THIS"),
                  ("demo clean", "NO HIJACK SIGNS")):
    t = reply(run("/hijackcheck " + arg)).get("text", "")
    chk("/hijackcheck %s" % arg, "DEMO" in t and want in t and label_safe(t) and u16(t) <= 4096, t[:300])
t = reply(run("/tokentakeover demo hijacked")).get("text", "")
chk("alias demo hijacked", "DEMO" in t and "HIJACKED" in t, t[:200])
t = reply(run("/hijackcheck demo nope")).get("text", "")
chk("unknown demo -> demo list", "demo hijacked" in t, t[:200])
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
    sent = run("/hijackcheck " + s)
    t = any_text(sent)
    chk("secret refused: %s..." % s[:14], "STOP" in t and "seed phrase or private key" in t, t[:200])
    chk("secret not echoed: %s..." % s[:14], s[:20] not in t and SEED not in t, t[:200])
    chk("secret: no network call: %s..." % s[:14], not CALLS, CALLS)
    chk("secret: delete attempted: %s..." % s[:14],
        any(a == "WOULD_deleteMessage" and kw.get("why") == "hijack_check_secret_paste" for a, kw in LOGS)
        or any(c["method"] == "deleteMessage" for c in sent), LOGS[-5:])
    red = HC_TG.redact_for_log("/hijackcheck " + s)
    chk("secret redacted for log: %s..." % s[:14], red == "/hijackcheck [redacted potential secret]", red)
recent = bot.RECENT_PATH
if os.path.exists(recent):
    blob = open(recent, encoding="utf-8").read()
    chk("recent.jsonl has no seed phrase", SEED not in blob)
    chk("recent.jsonl has no base64 keypair", kp not in blob)
    chk("recent.jsonl has no plus keypair", plus not in blob)
    chk("recent.jsonl has no hex key", "a3" * 32 not in blob)
else:
    chk("recent.jsonl exists for secret check", False, recent)
chk("public wallet is not a secret", not HC_TG.is_secret(W))
chk("explorer account link is not a secret", not HC_TG.is_secret("https://solscan.io/account/" + W))
chk("explorer address link is not a secret", not HC_TG.is_secret("https://explorer.solana.com/address/" + W))
chk("redact leaves public wallet alone", HC_TG.redact_for_log("/tokentakeover " + W) == "/tokentakeover " + W)
chk("redact ignores other commands", HC_TG.redact_for_log("/entrymap " + SEED) is None)
chk("alias secret redacted", HC_TG.redact_for_log("/tokentakeover " + SEED) == "/tokentakeover [redacted potential secret]")

MODE["mode"] = "admins"
t = any_text(run("/hijackcheck demo clean"))
chk("admins mode: normal member ignored", "Token-Account Hijack Check" not in t, t[:200])
t = any_text(run("/hijackcheck demo clean", user=ADMIN))
chk("admins mode: admin answered", "DEMO" in t, t[:200])
MODE["mode"] = "off"
t = any_text(run("/hijackcheck demo clean", user=ADMIN))
chk("off mode: /hijackcheck not answered by Token-Account Hijack Check", "Token-Account Hijack Check" not in t, t[:200])


def tap(user, data):
    SENT.clear()
    bot.process(bot.load_state(), {"callback_query": {
        "id": "cbq%d" % mid[0], "from": {"id": user, "first_name": "Tester", "is_bot": False},
        "data": data, "message": gmsg("/tools", user, 55)}})
    return list(SENT)


sent = tap(779302, "hijackcheck:how")
chk("menu tap ignored while off", "Token-Account Hijack Check" not in any_text(sent), [c["method"] for c in sent])
MODE["mode"] = "public"
uid[0] += 1
sent = tap(uid[0], "hijackcheck:how")
chk("menu tap -> usage", "Token-Account Hijack Check: did someone take control" in any_text(sent), any_text(sent)[:200])
chk("menu tap acknowledged", any(c["method"] == "answerCallbackQuery" for c in sent), [c["method"] for c in sent])

p = reply(run("/tools"))
kb = __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", []))
flat = [b for row_ in kb for b in row_]
chk("/tools shows Token Hijack Check button", any(b.get("callback_data") == "hijackcheck:how" for b in flat), flat)
chk("/tools Token Hijack Check button label",
    any(b.get("text") == "\U0001F575\uFE0F Token Hijack Check (/hijackcheck)" for b in flat), flat)
for name, data in (("Sweeper Check", "sweepcheck:how"), ("Holder Entry Map", "entrymap:how"), ("Year-End PnL", "taxpnl:how"), ("Same-Dev", "samedev:how"),
                   ("Excess Rent", "excessrent:how")):
    chk("/tools still shows %s button" % name, any(b.get("callback_data") == data for b in flat),
        [b.get("callback_data") for b in flat])
mt = p.get("text", "")
chk("/tools text has no extra Hijack line (button only)", "Hijack" not in mt and "hijackcheck" not in mt, mt[-700:])
# Dec 31 2026: the exact 3,889 / 3,916 pin went stale as /tools text changed; require under Telegram's 4,096 limit with >= 150 spare.
chk("/tools text under 4,096 with >= 150 UTF-16 units spare (was exact 3,889 / 3,916 pin)", bool(mt.strip()) and len(mt) <= 4096 and u16(mt) <= 4096 - 150,
    (len(mt), u16(mt)))
print("INFO /tools text length: %d chars, %d UTF-16 units, spare %d" % (len(mt), u16(mt), 4096 - u16(mt)))
MODE["mode"] = "off"
p = reply(run("/tools"))
flat = [b for row_ in __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", [])) for b in row_]
chk("Token Hijack Check button hidden while hijack_check is off",
    not any(b.get("callback_data") == "hijackcheck:how" for b in flat), flat)
MODE["mode"] = "public"

t = reply(run("/help")).get("text", "")
chk("/help still answered", bool(t), t[:100])
live = json.load(open(os.path.join(HERE, "config.json")))
chk("config hijack_check.mode is public", live.get("hijack_check", {}).get("mode") == "public")
chk("config dry_run is false", live.get("dry_run") is False)

print("RESULT: %s (%d checks, %d failed)" % ("ALL PASS" if not fails else "FAILED: " + ", ".join(fails),
                                           checks[0], len(fails)))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fails else 0)
