#!/usr/bin/env python3
"""Phase 2 dry-run tests (Dec 18 2026): /wallet (Wallet Health Check) and /bundle (Launch Bundle X-Ray).
Read-only: Telegram API is mocked, DRY_RUN forced, all bot state files redirected to a temp dir.
Nothing is posted to Telegram. Live public APIs are used for the tool outputs.

  python3 test_phase2_tools.py
"""
import os, sys, json, time, tempfile
os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bot
tmp = tempfile.mkdtemp(prefix="phase2_test_")
for k in ("LOG_PATH", "STATE_PATH", "MOD_PATH", "QUEUE_PATH", "RECENT_PATH", "LOCK_PATH", "LADDER_PATH"):
    if hasattr(bot, k): setattr(bot, k, os.path.join(tmp, os.path.basename(getattr(bot, k))))
import features as F
for k in ("CHECK_CACHE", "CHECK_STATE", "EXEMPT_PATH", "PAPER_PATH", "PAPER_HIST", "POINTS_PATH", "WATCH_PATH"):
    setattr(F, k, os.path.join(tmp, os.path.basename(getattr(F, k))))
import safety_tools as ST
ST.CACHE_PATH = os.path.join(tmp, "safety_tools_cache.json")
F.SYNC = True
bot.DRY_RUN = True

SENT = []
def fake_act(method, why, **params):
    SENT.append({"method": method, "why": why, "params": params})
    return {"ok": True, "dry_run": True, "result": {"message_id": 1}}
bot.act = fake_act
bot.api = lambda method, **p: {"ok": True, "result": []}
bot.admin_ids = lambda: set()

CA = bot.CA
SCANS = bot.topic_id("contract_scans")
GEN = None
mid = [2000]
def msg(text, thread, uid):
    mid[0] += 1
    m = {"message_id": mid[0], "date": int(time.time()), "chat": {"id": bot.CHAT_ID, "type": "supergroup"},
         "from": {"id": uid, "first_name": "Tester", "is_bot": False}, "text": text}
    if thread:
        m["message_thread_id"] = thread; m["is_topic_message"] = True
    return m

RESULTS = []
def chk(cond, name):
    RESULTS.append((bool(cond), name)); print(("PASS " if cond else "FAIL ") + name)

_uid = [556000000]
def run(text, thread=SCANS, uid=None):
    if uid is None:
        _uid[0] += 1; uid = _uid[0]
    SENT.clear()
    st = bot.load_state() if hasattr(bot, "load_state") else {}
    bot.process(st, {"message": msg(text, thread, uid)})
    return list(SENT)

def replies(s): return [x for x in s if x["method"] == "sendMessage"]
def deleted(s): return [x for x in s if x["method"] == "deleteMessage"]
def punished(s): return deleted(s) or any(x["method"] in ("banChatMember", "restrictChatMember") or "notice" in x["why"] or "warning" in x["why"] for x in s)
def last(s): return replies(s)[-1]["params"]["text"] if replies(s) else ""
FALLBACKS = ("Couldn't format", "safe fallback")
def clean(t): return bool(t) and not any(f in t for f in FALLBACKS) and not ST.BANNED.search(t.replace("RugCheck", ""))

W = "83NH8sg74YaJAiD7CP2LZBZuBjyzZ4sMz2aKuN4UiLMt"
KUROMU = "EuexfF2nGuACmkCZCC7NjCosU9mhd95bsEqfhEoWpump"
print("forum_on:", bot.forum_on(), "scans topic:", SCANS)

# ---- /wallet routing ----
s = run("/wallet " + W, thread=SCANS)
t = last(s)
chk("Wallet Health Check" in t and "SOL balance" in t, "/wallet <address> in Contract Scans -> Wallet Health Check reply")
chk(not punished(s), "/wallet <address> in Contract Scans is NOT treated as a pasted wallet address (no delete/notice)")
chk(clean(t), "/wallet reply passes the banned-word filter (no fallback)")
chk("free SOL reclaim" in t and "wallet drainers" in t, "/wallet reply includes the fake reclaim-site warning")

s = run("/wallet " + W, thread=GEN)
t = last(s)
chk("Contract Scans" in t and "/wallet" in t, "/wallet outside scans -> tells member to use Contract Scans")
chk(not deleted(s) and not any(x["method"] in ("banChatMember", "restrictChatMember") for x in s), "/wallet outside scans: member's message is not deleted or punished")

s = run("/wallet notanaddress123", thread=SCANS)
chk("valid Solana address" in last(s) and not punished(s), "/wallet invalid address -> clear 'not valid' reply")

s = run("/wallet", thread=SCANS)
chk("add a PUBLIC" in last(s), "/wallet with no address -> usage help")

s = run("/wallet " + CA, thread=SCANS)
chk("token contract" in last(s), "/wallet <token CA> -> explains it is a token CA, not a wallet")

s = run("/wallet@CostcopussycatCCAT_bot " + W, thread=SCANS)
chk("Wallet Health Check" in last(s) and not punished(s), "/wallet@bot <address> works and is not moderated")

# bare wallet address without /wallet still gets the existing wallet notice (rule unchanged)
s = run(W, thread=GEN)
chk(not any("Wallet Health Check" in x["params"].get("text", "") for x in replies(s)), "bare wallet address without /wallet is not answered by /wallet")
chk(punished(s), "bare wallet address without /wallet still handled by the existing wallet rule")

# ---- /bundle routing ----
s = run("/bundle " + CA, thread=SCANS)
t = last(s)
chk("Launch Bundle X-Ray" in t and "official Costco Cat" in t, "/bundle <CCAT CA> in Contract Scans -> Launch Bundle X-Ray reply")
chk(not punished(s), "/bundle <CA> in Contract Scans is NOT treated as a pasted address")
chk(clean(t), "/bundle CCAT reply passes the banned-word filter (no fallback)")

s = run("/bundle " + KUROMU, thread=SCANS)
t = last(s)
chk("Launch Bundle X-Ray" in t and "Kuromu" in t, "/bundle <Kuromu CA> in Contract Scans -> reply")
chk(not punished(s) and clean(t), "/bundle Kuromu: not moderated, no banned-word fallback")

s = run("/bundle " + KUROMU, thread=GEN)
t = last(s)
chk("Contract Scans" in t and "/bundle" in t, "/bundle other coin outside scans -> guidance to Contract Scans")
chk(not deleted(s), "/bundle outside scans: member's message is not deleted")

s = run("/bundle $CCAT", thread=GEN)
chk("Launch Bundle X-Ray" in last(s), "/bundle $CCAT works in any topic")

s = run("/bundle", thread=SCANS)
chk("add the contract address" in last(s), "/bundle with no CA -> usage help")

# ---- cooldown ----
uid = 556999001
s1 = run("/bundle " + CA, thread=SCANS, uid=uid)
s2 = run("/bundle " + CA, thread=SCANS, uid=uid)
chk(replies(s1) and not replies(s2), "20-second per-user cooldown: second /bundle right away gets no reply")
uid = 556999002
s1 = run("/wallet " + W, thread=SCANS, uid=uid)
s2 = run("/wallet " + W, thread=SCANS, uid=uid)
chk(replies(s1) and not replies(s2), "20-second per-user cooldown: second /wallet right away gets no reply")

# ---- /help + Phase 1 still fine ----
s = run("/help", thread=GEN)
t = last(s)
chk(all(c in t for c in ("/dev", "/twins", "/link", "/wallet", "/bundle")), "/help lists /dev, /twins, /link, /wallet, /bundle")
chk("/bundle" in bot.TXT.get("scan_redirect", "") and "/wallet" in bot.TXT.get("scan_redirect", ""), "wrong-topic redirect text mentions /bundle and /wallet")
s = run("/dev $CCAT", thread=GEN)
chk("Dev Detective" in last(s), "Phase 1 /dev still works")
s = run("/link https://costcocat.com", thread=GEN)
chk("real Costco Cat" in last(s), "Phase 1 /link still works")

# ---- offline unit checks ----
chk(ST.valid_pubkey(W) and ST.valid_pubkey(CA), "valid_pubkey accepts real addresses")
chk(not ST.valid_pubkey("notanaddress123") and not ST.valid_pubkey("0" * 40) and not ST.valid_pubkey("I" * 40), "valid_pubkey rejects bad addresses")

# delegate detection with a synthetic token account list (no live wallet needed)
fake = [{"pubkey": "Acc111", "account": {"lamports": 2039280, "data": {"parsed": {"info": {
    "mint": "MintAAA", "owner": W, "state": "initialized", "tokenAmount": {"amount": "5000000", "decimals": 6, "uiAmount": 5.0},
    "delegate": "DelegateXYZ", "delegatedAmount": {"amount": "5000000", "decimals": 6, "uiAmount": 5.0}}}}}},
    {"pubkey": "Acc222", "account": {"lamports": 2044280, "data": {"parsed": {"info": {
    "mint": "MintBBB", "owner": W, "state": "initialized", "tokenAmount": {"amount": "0", "decimals": 6, "uiAmount": 0.0}}}}}},
    {"pubkey": "Acc333", "account": {"lamports": 1500000, "data": {"parsed": {"info": {
    "mint": "MintCCC", "owner": W, "state": "initialized", "tokenAmount": {"amount": "0", "decimals": 6, "uiAmount": 0.0}}}}}}]
orig_ta, orig_rpc2, orig_jup = ST._token_accounts, ST.rpc2, ST.jup_tokens_batch
ST._token_accounts = lambda owner, program, deadline: ((fake, None) if program == ST.TOKEN_CLASSIC else ([], None))
ST.rpc2 = lambda method, params, timeout=8, deadline=None, tries=3: (({"value": 123456789}, None) if method == "getBalance" else ({"value": None}, None))
ST.jup_tokens_batch = lambda mints: {}
try:
    txt = ST.wallet_reply(W)
finally:
    ST._token_accounts, ST.rpc2, ST.jup_tokens_batch = orig_ta, orig_rpc2, orig_jup
print("---- synthetic delegate wallet ----\n" + txt + "\n----")
chk("1 token approval" in txt and "⚠️" in txt, "synthetic wallet: active delegate flagged as a warning")
chk("DelegateXYZ"[:5] in txt or "Deleg" in txt, "synthetic wallet: delegate details shown")
chk("0.003544 SOL" in txt, "synthetic wallet: empty-account rent summed from actual lamports (2044280+1500000 = 0.00354428 SOL)")
chk("0.123457 SOL" in txt, "synthetic wallet: SOL balance from lamports")
chk(clean(txt), "synthetic wallet reply passes banned-word filter")

# RPC failure -> graceful message, no crash
ST.rpc2 = lambda *a, **k: (None, "http 429")
ST._token_accounts = lambda owner, program, deadline: (None, "http 429")
try:
    txt = ST.wallet_reply(W)
finally:
    ST.rpc2, ST._token_accounts = orig_rpc2, orig_ta
chk("try again" in txt.lower(), "wallet: public RPC fully rate limited -> polite retry message")

fails = [n for ok, n in RESULTS if not ok]
print(f"\n{len(RESULTS) - len(fails)}/{len(RESULTS)} passed; FAILS: {len(fails)}")
sys.exit(1 if fails else 0)
