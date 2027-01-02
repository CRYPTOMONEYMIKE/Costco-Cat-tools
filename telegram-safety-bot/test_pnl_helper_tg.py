#!/usr/bin/env python3
"""Offline checks for /taxpnl /costbasis (Year-End PnL Helper) inside bot.py.
Telegram API and Solana / Jupiter / DexScreener network mocked, DRY_RUN forced, temp state files.
Nothing is posted."""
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
tmp = tempfile.mkdtemp(prefix="pnl_tg_test_")
PH = os.environ.get("PNL_HELPER_DIR") or "/workspace/tools/pnl-helper"
sys.path.insert(0, PH)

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
import pnl_helper_tg as PH_TG  # noqa: E402
from pnlhelper import ledger, net  # noqa: E402

PH_TG.SYNC = True
MODE = {"mode": "public", "user_cooldown_seconds": 30}
PH_TG.cfg = lambda: dict(MODE)
SENT, LOGS, CALLS, DOCS = [], [], [], []

WALLET = "3N2hGTkj2n5fvcg7nJbLVt3RRaLQkNs4Wv4Mon35n91H"
BUSY = "39HzkK84tjWpv82YSz4j68toZcUwLArd87aBnxFFUEPw"
MINT_A = "BeE2fepAq5JrovCruxGXQd5aHfbPFtk1JKS4a1M9pump"
YS = 1767254400
SCENARIO = {"rpc_fail": False, "mint": False}


def tb(mint, owner, amt):
    return {"mint": mint, "owner": owner, "uiTokenAmount": {"uiAmountString": str(amt)}}


def tx(t, pre, post, pre_tok=(), post_tok=(), wallet=WALLET):
    return {"blockTime": t, "slot": 1, "version": 1,
            "transaction": {"message": {"accountKeys": [{"pubkey": wallet}, {"pubkey": "E7qDNxgBiNMGmnbY9CHVw3bHGz3JQimt1z4FSCXRqmpS"}]}},
            "meta": {"err": None, "fee": 5000, "preBalances": pre, "postBalances": post,
                     "preTokenBalances": list(pre_tok), "postTokenBalances": list(post_tok)}}


TXS = {
    "buy": tx(YS + 1000, [5_000_000_000, 0], [2_999_995_000, 0], [], [tb(MINT_A, WALLET, 1000)]),
    "sell": tx(YS + 5000, [3_000_000_000, 0], [5_999_995_000, 0], [tb(MINT_A, WALLET, 1000)], []),
}


def fake_rpc(method, params):
    CALLS.append((method, params))
    if SCENARIO["rpc_fail"]:
        raise net.RpcError("all endpoints failed", True)
    if method == "getAccountInfo":
        if SCENARIO["mint"]:
            return {"value": {"owner": "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA", "data": {"parsed": {"type": "mint"}}}}
        return {"value": {"owner": "11111111111111111111111111111111", "data": ["", "base64"]}}
    if method == "getSignaturesForAddress":
        if params[0] == BUSY:
            return [{"signature": "b%d" % i, "blockTime": YS + 900000 - i, "err": None} for i in range(1000)]
        return [{"signature": "sell", "blockTime": YS + 5000, "err": None},
                {"signature": "buy", "blockTime": YS + 1000, "err": None}]
    if method == "getTransaction":
        if params[0] in TXS:
            return TXS[params[0]]
        return tx(YS + 800000, [1_000_000_000, 0], [999_995_000, 0], wallet=BUSY)
    raise net.RpcError("unexpected method")


def fake_get(url):
    CALLS.append(("GET", url))
    if "dexscreener" in url:
        return {"pairs": [{"baseToken": {"address": ledger.WSOL}, "priceUsd": "100", "liquidity": {"usd": 1e9}}]}
    if "jup.ag" in url:
        return [{"id": MINT_A, "symbol": "XRP1000"}]
    raise net.RpcError("unexpected url")


PH_TG.RPC_TRANSPORT = fake_rpc
PH_TG.GET_TRANSPORT = fake_get


def fake_act(method, why, **params):
    SENT.append({"method": method, "why": why, "params": params})
    return {"ok": True, "dry_run": True, "result": {"message_id": 1}}


bot.act = fake_act
bot.api = lambda method, **p: {"ok": True, "result": []}
_orig_doc = bot.send_document


def fake_doc(path, why, caption=None, thread=None, reply_to=None, chat_id=None):
    body = open(path, encoding="utf-8").read() if os.path.exists(path) else None
    DOCS.append({"path": path, "why": why, "body": body, "thread": thread})
    return {"ok": True, "dry_run": True}


bot.send_document = fake_doc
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
    DOCS.clear()
    bot.process(bot.load_state(), {"message": gmsg(text, user, thread)})
    return list(SENT)


def reply(sent):
    s = [c for c in sent if c["method"] == "sendMessage" and str(c["why"]).startswith("command:/")]
    return s[-1]["params"] if s else {}


def any_text(sent):
    return " | ".join(c["params"].get("text", "") for c in sent if c["method"] == "sendMessage")


def label_safe(t):
    return not re.search(r"@[A-Za-z0-9_]", t) and "http" not in t and "not tax advice" in t


def u16(s):
    return len(s.encode("utf-16-le")) // 2


chk("bot imported pnl_helper_tg", getattr(bot, "pnl_helper_tg", None) is not None)

p = reply(run("/taxpnl", thread=55))
t = p.get("text", "")
chk("/taxpnl -> usage", "Year-End PnL" in t and "/taxpnl <public wallet" in t, t[:300])
chk("/taxpnl usage label-safe", label_safe(t), t)
chk("usage says never asks for keys", "never asks for keys" in t, t)
chk("usage says not tax advice", "not tax advice" in t, t)
chk("/taxpnl replies in same topic", p.get("message_thread_id") == 55, p)
chk("/taxpnl replies to the asker", (p.get("reply_parameters") or {}).get("message_id") == mid[0], p)
t = reply(run("/taxpnl@CostcopussycatCCAT_bot")).get("text", "")
chk("/taxpnl@bot -> usage", "Year-End PnL" in t, t[:200])
t = reply(run("/costbasis")).get("text", "")
chk("/costbasis alias -> usage", "Year-End PnL" in t, t[:200])

src = open(os.path.join(HERE, "bot.py"), encoding="utf-8").read()
chk("TAXPNL regex present once", src.count("TAXPNL_CMD_RE = re.compile") == 1)
for other in ("same_dev_tg", "excess_rent_tg", "copy_audit_tg", "red_flag_wall_tg"):
    mod = __import__(other) if os.path.exists(os.path.join(HERE, other + ".py")) else None
    if mod is not None and hasattr(mod, "handles"):
        chk("%s does not claim /taxpnl or /costbasis" % other, not mod.handles("taxpnl") and not mod.handles("costbasis"))
chk("pnl helper claims only its commands", PH_TG.handles("taxpnl") and PH_TG.handles("costbasis") and not PH_TG.handles("pnl")
    and not PH_TG.handles("samedev") and not PH_TG.handles("copyaudit"))
t = any_text(run("/samedev demo clean"))
chk("/samedev still Same-Dev (not PnL)", "Same-Dev Bag Check" in t and "Year-End PnL" not in t, t[:200])
t = any_text(run("/copyaudit demo swing"))
chk("/copyaudit still Copy Audit (not PnL)", "Year-End PnL" not in t, t[:200])

CALLS.clear()
p = reply(run("/taxpnl " + WALLET))
t = p.get("text", "")
chk("wallet lookup answered", "Year-End PnL Helper: wallet" in t, t[:400])
chk("realized result shown", "Estimated realized result: +1.0000 SOL" in t and "(up)" in t, t)
chk("USD estimate shown", "+$100.00" in t, t)
chk("wins and swaps shown", "winning sell" in t and "Swaps: 2 (1 buys, 1 sells)" in t, t)
chk("fees shown", "Network fees paid" in t, t)
chk("top winner symbol", "$XRP1000" in t, t)
chk("scan window shown", "Scan window:" in t and "Transactions read: 2 of 2" in t, t)
chk("full history not marked partial", "PARTIAL" not in t, t)
chk("tax pro note", "needs a tax pro" in t, t)
chk("read-only reminder", "No wallet connect" in t and "never asks for keys" in t, t)
chk("wallet reply label-safe and short", label_safe(t) and u16(t) <= 4096, (u16(t), t))
methods = {c[0] for c in CALLS}
chk("only read-only RPC methods used", methods <= {"getAccountInfo", "getSignaturesForAddress", "getTransaction", "GET"}, methods)
chk("GET calls only to Jupiter / DexScreener",
    all(any(h in c[1] for h in ("lite-api.jup.ag", "api.dexscreener.com")) for c in CALLS if c[0] == "GET"),
    [c for c in CALLS if c[0] == "GET"])
chk("no CSV unless asked", not DOCS, DOCS)

for link in ("https://solscan.io/account/" + WALLET, "https://explorer.solana.com/address/" + WALLET,
             "solscan.io/account/" + WALLET, "https://solana.fm/account/" + WALLET):
    t = reply(run("/costbasis " + link)).get("text", "")
    chk("link %s -> wallet report" % link[:50], "Estimated realized result: +1.0000 SOL" in t, t[:300])

sent = run("/taxpnl " + WALLET + " csv")
t = reply(sent).get("text", "")
chk("csv request still answers summary", "Estimated realized result" in t, t[:200])
chk("csv document uploaded", len(DOCS) == 1 and (DOCS[0]["body"] or "").startswith("time_utc,signature,type"), DOCS)
chk("csv has buy and sell rows", DOCS and ",buy," in DOCS[0]["body"] and ",sell," in DOCS[0]["body"], DOCS)
chk("csv temp file deleted after upload", DOCS and not os.path.exists(DOCS[0]["path"]), DOCS)

t = reply(run("/taxpnl " + BUSY)).get("text", "")
chk("busy wallet -> partial window note", "PARTIAL" in t and "more history than the scan window" in t, t[:600])

SCENARIO["mint"] = True
t = reply(run("/taxpnl " + MINT_A)).get("text", "")
chk("token mint -> says not a wallet", "not a wallet" in t, t[:300])
SCENARIO["mint"] = False

SCENARIO["rpc_fail"] = True
t = reply(run("/taxpnl " + WALLET)).get("text", "")
chk("RPC failure -> friendly error", "did not answer" in t and "try again" in t, t[:300])
SCENARIO["rpc_fail"] = False

t = reply(run("/taxpnl not-an-address")).get("text", "")
chk("invalid input -> friendly message", "not a Solana wallet" in t, t[:300])
t = reply(run("/taxpnl https://example.com/claim")).get("text", "")
chk("unknown link -> friendly message", "not a Solana wallet" in t, t[:300])

CALLS.clear()
t = reply(run("/taxpnl demo")).get("text", "")
chk("/taxpnl demo -> demo list", "demo profit" in t and "demo loss" in t and "demo active" in t, t)
for arg, want in (("demo profit", "(up)"), ("demo loss", "(down)"), ("demo active", "PARTIAL")):
    t = reply(run("/taxpnl " + arg)).get("text", "")
    chk("/taxpnl %s" % arg, "DEMO" in t and want in t and label_safe(t) and u16(t) <= 4096, t[:300])
t = reply(run("/costbasis demo win")).get("text", "")
chk("demo alias win", "DEMO" in t and "(up)" in t, t[:200])
run("/taxpnl demo profit csv")
chk("demo csv uploaded", len(DOCS) == 1 and "MOONCAT" in (DOCS[0]["body"] or ""), DOCS)
chk("demos made no network calls", not CALLS, CALLS)

SEED = " ".join(["abandon"] * 11 + ["about"])
kp = base64.b64encode(bytes(range(64))).decode()
plus = None
for i in range(500):
    cand = base64.b64encode(bytes([(i * 7 + j * 13) % 256 for j in range(64)])).decode()
    if "+" in cand and "/" in cand:
        plus = cand
        break
hexkey = "a3" * 32
secrets = [SEED, ",".join(SEED.split()), kp, hexkey,
           "https://solscan.io/account/" + kp.replace("+", "%2B"),
           "https://solscan.io/account/" + plus, "https://solscan.io/account/" + plus.replace("+", "%2B")]
for s in secrets:
    CALLS.clear()
    LOGS.clear()
    sent = run("/taxpnl " + s)
    t = any_text(sent)
    # KEP-591b (Dec 30 2026): in the group, Group Scam Guard now deletes a seed/key paste first and warns the
    # poster by private DM (gsg_seed_notice_dm); no STOP reply is posted in the group. The DM notice has no "STOP"
    # word, but it does say "seed phrase or private key". Same result with the pre-2:27 PM dm_secret_guard.
    gsg = (any(c["method"] == "deleteMessage" and "gsg_seed" in str(c["why"]) for c in sent)
           and any(c["method"] == "sendMessage" and "gsg_seed_notice" in str(c["why"]) for c in sent)
           and not any(c["method"] == "sendMessage" and str(c["why"]).startswith("command:") for c in sent))
    chk("secret refused: %s..." % s[:14], ("STOP" in t or gsg) and "seed phrase or private key" in t, t[:200])
    chk("secret not echoed: %s..." % s[:14], s[:20] not in t and SEED not in t, t[:200])
    chk("secret: no network call: %s..." % s[:14], not CALLS, CALLS)
    chk("secret: delete attempted: %s..." % s[:14],
        any(a == "WOULD_deleteMessage" and kw.get("why") == "pnl_helper_secret_paste" for a, kw in LOGS)
        or any(c["method"] == "deleteMessage" for c in sent), LOGS[-5:])
    red = PH_TG.redact_for_log("/taxpnl " + s)
    chk("secret redacted for log: %s..." % s[:14], red == "/taxpnl [redacted potential secret]", red)
    chk("secret: no csv: %s..." % s[:14], not DOCS, DOCS)
recent = bot.RECENT_PATH
if os.path.exists(recent):
    blob = open(recent, encoding="utf-8").read()
    chk("recent.jsonl has no seed phrase", SEED not in blob)
    chk("recent.jsonl has no base64 keypair", kp not in blob)
    chk("recent.jsonl has no plus keypair", plus not in blob)
    chk("recent.jsonl has no hex key", hexkey not in blob)
else:
    chk("recent.jsonl exists for secret check", False, recent)
chk("public wallet is not a secret", not PH_TG.is_secret(WALLET))
chk("explorer account link is not a secret", not PH_TG.is_secret("https://solscan.io/account/" + WALLET))
chk("explorer address link is not a secret", not PH_TG.is_secret("https://explorer.solana.com/address/" + WALLET))
chk("redact leaves public wallet alone", PH_TG.redact_for_log("/costbasis " + WALLET) == "/costbasis " + WALLET)
chk("redact ignores other commands", PH_TG.redact_for_log("/samedev " + SEED) is None)
chk("alias secret redacted", PH_TG.redact_for_log("/costbasis " + SEED) == "/costbasis [redacted potential secret]")

MODE["mode"] = "admins"
t = any_text(run("/taxpnl demo profit"))
chk("admins mode: normal member ignored", "Year-End PnL" not in t, t[:200])
t = any_text(run("/taxpnl demo profit", user=ADMIN))
chk("admins mode: admin answered", "DEMO" in t, t[:200])
MODE["mode"] = "off"
t = any_text(run("/taxpnl demo profit", user=ADMIN))
chk("off mode: /taxpnl not answered by PnL helper", "Year-End PnL Helper" not in t, t[:200])


def tap(user, data):
    SENT.clear()
    bot.process(bot.load_state(), {"callback_query": {
        "id": "cbq%d" % mid[0], "from": {"id": user, "first_name": "Tester", "is_bot": False},
        "data": data, "message": gmsg("/tools", user, 55)}})
    return list(SENT)


sent = tap(779302, "taxpnl:how")
chk("menu tap ignored while off", "Year-End PnL Helper" not in any_text(sent), [c["method"] for c in sent])
MODE["mode"] = "public"
uid[0] += 1
sent = tap(uid[0], "taxpnl:how")
chk("menu tap -> usage", "Year-End PnL / Cost-Basis Helper" in any_text(sent), any_text(sent)[:200])
chk("menu tap acknowledged", any(c["method"] == "answerCallbackQuery" for c in sent), [c["method"] for c in sent])

p = reply(run("/tools"))
kb = __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", []))
flat = [b for row_ in kb for b in row_]
chk("/tools shows Year-End PnL button", any(b.get("callback_data") == "taxpnl:how" for b in flat), flat)
chk("/tools Year-End PnL button label", any(b.get("text") == "\U0001F4CA Year-End PnL (/taxpnl)" for b in flat), flat)
for name, data in (("Same-Dev", "samedev:how"), ("Excess Rent", "excessrent:how"), ("Red Flag Wall", "rfw:menu")):
    chk("/tools still shows %s button" % name, any(b.get("callback_data") == data for b in flat),
        [b.get("callback_data") for b in flat])
mt = p.get("text", "")
chk("/tools text has no extra PnL line (button only)", "Year-End" not in mt and "taxpnl" not in mt, mt[-700:])
# Dec 31 2026: the exact 3,889 / 3,916 pin went stale as /tools text changed; require under Telegram's 4,096 limit with >= 150 spare.
chk("/tools text under 4,096 with >= 150 UTF-16 units spare (was exact 3,889 / 3,916 pin)", bool(mt.strip()) and len(mt) <= 4096 and u16(mt) <= 4096 - 150,
    (len(mt), u16(mt)))
print("INFO /tools text length: %d chars, %d UTF-16 units, spare %d" % (len(mt), u16(mt), 4096 - u16(mt)))
MODE["mode"] = "off"
p = reply(run("/tools"))
flat = [b for row_ in __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", [])) for b in row_]
chk("PnL button hidden while pnl_helper is off", not any(b.get("callback_data") == "taxpnl:how" for b in flat), flat)
MODE["mode"] = "public"

t = reply(run("/help")).get("text", "")
chk("/help still answered", bool(t), t[:100])
live = json.load(open(os.path.join(HERE, "config.json")))
chk("config pnl_helper.mode is public", live.get("pnl_helper", {}).get("mode") == "public")
chk("config dry_run is false", live.get("dry_run") is False)

print("RESULT: %s (%d checks, %d failed)" % ("ALL PASS" if not fails else "FAILED: " + ", ".join(fails),
                                           checks[0], len(fails)))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fails else 0)
