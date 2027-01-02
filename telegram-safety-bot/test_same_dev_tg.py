#!/usr/bin/env python3
"""Offline checks for /samedev /devbag (Same-Dev Bag Check) inside bot.py.
Telegram API and Solana / RugCheck / Jupiter / DexScreener network mocked, DRY_RUN forced, temp state files.
Nothing is posted."""
import base64
import json
import os
import re
import shutil
import sys
import tempfile
import time
import urllib.parse

os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
tmp = tempfile.mkdtemp(prefix="samedev_tg_test_")
SD = os.environ.get("SAME_DEV_DIR") or "/workspace/tools/same-dev"
sys.path.insert(0, SD)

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
import same_dev_tg as SD_TG  # noqa: E402
from samedev import net  # noqa: E402
from samedev.scan import SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM  # noqa: E402

SD_TG.SYNC = True
MODE = {"mode": "public", "user_cooldown_seconds": 20}
SD_TG.cfg = lambda: dict(MODE)
SENT, LOGS, CALLS = [], [], []

MINT = "E6LZCrWqJTCG9ap3hFe956PRNkMgZ2Jyx2Btx3fBpump"
DEV = "7v4m97iB6kmVejmSvL32kRE9bK19GGRA3deAKE6QjjDR"
SIB1 = "GNXCgQ9FZGFrzYd9TfiJCJJxxuk1Zk9uELvWp9rcpump"
SIB2 = "9TKbd3VFaMSXsEAicD9JVQWpWwAoLi4fSgWmZL2cpump"
FUNDER = "AYjX7q4qoAxF5UqpFW75RCVWAeZjvac4gqkEPuyhAYi4"
WALLET = "4MUizXRtKDg2cNaLnVX4pfWaqhcMiYqh4BW7Gsggjzhe"
PAIR = "GBMoNx84HsFdVK63t8BZuDgyZhSBaeKWB4pHHpoeRM9z"
DEV2 = "9AhKqLR67hwapvG8SA2JFXaCshXc9nALJjpKaHZrsbkw"
HELD_A = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"
HELD_B = "4nmCqF3MP2pD5t8WJnv3DU2UxA2hL3AwHhRqGfCHpump"

SCENARIO = {"rpc_fail": False, "no_list": False}


def fake_rpc(method, params):
    CALLS.append((method, params))
    if SCENARIO["rpc_fail"]:
        raise net.RpcError("all endpoints failed", True)
    if method == "getAccountInfo":
        a = params[0]
        if a in (MINT, SIB1, SIB2, HELD_A, HELD_B):
            return {"value": {"owner": TOKEN_2022_PROGRAM, "data": {"parsed": {"type": "mint", "info": {}}}}}
        return {"value": {"owner": "11111111111111111111111111111111", "data": ["", "base64"]}}
    if method == "getSignaturesForAddress":
        return [{"signature": "sigNew", "err": None}, {"signature": "sigOld", "err": None}]
    if method == "getTransaction":
        if params[0] == "sigOld":
            return {"transaction": {"message": {"accountKeys": [{"pubkey": FUNDER}, {"pubkey": DEV}],
                                                "instructions": [{"program": "system", "parsed": {
                                                    "type": "transfer",
                                                    "info": {"source": FUNDER, "destination": DEV,
                                                             "lamports": 1_900_000_000}}}]}},
                    "meta": {"preBalances": [5_000_000_000, 0], "postBalances": [3_100_000_000, 1_900_000_000]}}
        return {"transaction": {"message": {"accountKeys": [{"pubkey": DEV}], "instructions": []}},
                "meta": {"preBalances": [1], "postBalances": [1]}}
    if method == "getTokenAccountsByOwner":
        owner, prog = params[0], params[1]["programId"]
        if owner != WALLET or prog != SPL_TOKEN_PROGRAM:
            return {"value": []}
        def acct(m):
            return {"account": {"data": {"parsed": {"info": {"mint": m, "tokenAmount": {"uiAmount": 5.0}}}}}}
        return {"value": [acct(HELD_A), acct(HELD_B), acct(SIB1)]}
    raise net.RpcError("unexpected method")


def fake_get(url):
    CALLS.append(("GET", url))
    if "rugcheck" in url:
        m = url.split("/tokens/")[1].split("/")[0]
        if m == MINT:
            ct = None if SCENARIO["no_list"] else [
                {"mint": MINT, "marketCap": 14000, "createdAt": "2026-12-01T00:00:00Z"},
                {"mint": SIB1, "marketCap": 4800, "createdAt": "2026-11-19T00:00:00Z"},
                {"mint": SIB2, "marketCap": 90000, "createdAt": "2026-11-01T00:00:00Z"}]
            return {"mint": MINT, "creator": DEV, "creatorTokens": ct, "risks": [], "creatorBalance": 0,
                    "token": {"supply": 1000}, "tokenMeta": {"symbol": "ZC", "name": "ZC"},
                    "launchpad": {"name": "Pump.Fun"}, "rugged": False}
        return {"error": "invalid token mint"}
    if "jup.ag" in url:
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)["query"][0].split(",")
        db = {
            MINT: {"id": MINT, "symbol": "ZC", "name": "ZC", "dev": DEV, "mcap": 14200, "liquidity": 7200,
                   "audit": {"devMints": 3, "devMigrations": 1}},
            SIB1: {"id": SIB1, "symbol": "Alyra", "dev": DEV, "mcap": 4800, "liquidity": 1400},
            SIB2: {"id": SIB2, "symbol": "Snowball", "dev": DEV, "mcap": 90000, "liquidity": 20000},
            HELD_A: {"id": HELD_A, "symbol": "Bonk", "dev": DEV2, "mcap": 1.7e8, "liquidity": 5e6},
            HELD_B: {"id": HELD_B, "symbol": "JellyStocks", "dev": DEV2, "mcap": 600000, "liquidity": 26000},
        }
        return [db[m] for m in q if m in db]
    if "dexscreener" in url and "/pairs/" in url:
        return {"pairs": [{"baseToken": {"address": MINT}}]}
    if "dexscreener" in url:
        return {"pairs": []}
    raise net.RpcError("unexpected url")


SD_TG.RPC_TRANSPORT = fake_rpc
SD_TG.GET_TRANSPORT = fake_get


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
    return not re.search(r"@[A-Za-z0-9_]", t) and "http" not in t and "Not financial advice" in t


def u16(s):
    return len(s.encode("utf-16-le")) // 2


chk("bot imported same_dev_tg", getattr(bot, "same_dev_tg", None) is not None)

p = reply(run("/samedev", thread=55))
t = p.get("text", "")
chk("/samedev -> usage", "Same-Dev Bag Check" in t and "/samedev <token mint" in t, t[:300])
chk("/samedev usage label-safe", label_safe(t), t)
chk("/samedev usage says read-only, never asks for keys", "never asks for keys" in t, t)
chk("/samedev replies in same topic", p.get("message_thread_id") == 55, p)
chk("/samedev replies to the asker", (p.get("reply_parameters") or {}).get("message_id") == mid[0], p)
t = reply(run("/samedev@CostcopussycatCCAT_bot")).get("text", "")
chk("/samedev@bot -> usage", "Same-Dev Bag Check" in t, t[:200])
t = reply(run("/devbag")).get("text", "")
chk("/devbag alias -> usage", "Same-Dev Bag Check" in t, t[:200])

# no clash with existing dev commands
chk("command names do not clash", not ({"samedev", "devbag"} & {"dev", "copycat", "copycatradar", "twins"}))
src = open(os.path.join(HERE, "bot.py"), encoding="utf-8").read()
chk("SAMEDEV regex present once", src.count("SAMEDEV_CMD_RE = re.compile") == 1)
for other in ("excess_rent_tg", "red_flag_wall_tg", "copycat_radar_tg"):
    mod = __import__(other) if os.path.exists(os.path.join(HERE, other + ".py")) else None
    if mod is not None and hasattr(mod, "handles"):
        chk("%s does not claim /samedev or /devbag" % other, not mod.handles("samedev") and not mod.handles("devbag"))
t = any_text(run("/dev " + MINT))
chk("/dev still handled by Dev Detective (not Same-Dev)", "Same-Dev Bag Check" not in t, t[:200])

# token lookup (mocked network)
CALLS.clear()
p = reply(run("/samedev " + MINT))
t = p.get("text", "")
chk("token lookup answered", "Same-Dev Bag Check: $ZC" in t, t[:400])
chk("creator wallet shown", ("Creator / dev wallet: " + DEV) in t, t)
chk("other coins listed with symbol + mint", "$Alyra" in t and SIB1 in t and "$Snowball" in t and SIB2 in t, t)
chk("queried coin not listed as its own 'other'", t.count(MINT) == 1, t)
chk("status shown: dead and alive", "rugged/dead" in t and "alive" in t, t)
chk("market cap + liquidity shown", "mcap $4.8K" in t and "liq $1.4K" in t, t)
chk("Jupiter all-time launches shown", "all time (Jupiter): 3" in t, t)
chk("funding wallet found", ("Funding wallet (first SOL sent to the dev): " + FUNDER) in t and "1.900 SOL" in t, t)
chk("plain-English verdict", "This dev launched 2 other coins" in t, t)
chk("read-only reminder", "No wallet connect" in t and "never asks for keys" in t, t)
chk("token reply label-safe and short", label_safe(t) and u16(t) <= 4096, (u16(t), t))
methods = {c[0] for c in CALLS}
chk("only read-only RPC methods used",
    methods <= {"getAccountInfo", "getSignaturesForAddress", "getTransaction", "getTokenAccountsByOwner", "GET"}, methods)
chk("GET calls only to RugCheck / Jupiter / DexScreener",
    all(any(h in c[1] for h in ("api.rugcheck.xyz", "lite-api.jup.ag", "api.dexscreener.com"))
        for c in CALLS if c[0] == "GET"), [c for c in CALLS if c[0] == "GET"])

for link in ("https://solscan.io/token/" + MINT, "https://pump.fun/coin/" + MINT, "pump.fun/" + MINT,
             "https://explorer.solana.com/address/" + MINT.replace("address", ""),
             "https://solscan.io/account/" + MINT, "https://dexscreener.com/solana/" + PAIR,
             "https://dexscreener.com/solana/" + MINT):
    if "/address/" in link:
        continue
    t = reply(run("/devbag " + link)).get("text", "")
    chk("link %s -> token report" % link[:48], "Same-Dev Bag Check: $ZC" in t, t[:300])

SCENARIO["no_list"] = True
t = reply(run("/samedev " + MINT)).get("text", "")
chk("missing RugCheck list -> says so, still uses Jupiter count",
    "did not provide one" in t and "all time (Jupiter): 3" in t, t)
SCENARIO["no_list"] = False

# wallet grouping
CALLS.clear()
t = reply(run("/samedev " + WALLET)).get("text", "")
chk("wallet -> grouped by dev", "Same-Dev Bag Check: wallet" in t and "share a dev" in t, t[:500])
chk("wallet groups Bonk + JellyStocks under one dev", "made 2 of them" in t and "$Bonk" in t and "$JellyStocks" in t, t)
chk("wallet reply label-safe", label_safe(t), t)
t = reply(run("/samedev https://solscan.io/account/" + WALLET)).get("text", "")
chk("Solscan account link of a wallet -> wallet grouping", "Same-Dev Bag Check: wallet" in t, t[:300])

SCENARIO["rpc_fail"] = True
t = reply(run("/samedev " + MINT)).get("text", "")
chk("RPC failure -> friendly error", "did not answer" in t and "try again" in t, t[:300])
SCENARIO["rpc_fail"] = False

t = reply(run("/samedev not-an-address")).get("text", "")
chk("invalid input -> friendly message", "not a Solana token or wallet" in t, t[:300])
t = reply(run("/samedev https://example.com/claim")).get("text", "")
chk("unknown link -> friendly message", "not a Solana token or wallet" in t, t[:300])

# demos (offline)
CALLS.clear()
t = reply(run("/samedev demo")).get("text", "")
chk("/samedev demo -> demo list", "demos" in t and "demo serialrug" in t and "demo clean" in t and "demo fresh" in t, t)
for arg, want in (("demo serialrug", "makes lots of coins"), ("demo clean", "launched 2 other coins"),
                  ("demo fresh", "No other coins found"), ("demo wallet", "share a dev")):
    t = reply(run("/samedev " + arg)).get("text", "")
    chk("/samedev %s" % arg, "DEMO" in t and want in t and label_safe(t) and u16(t) <= 4096, t[:300])
t = reply(run("/devbag demo serial")).get("text", "")
chk("demo alias serial", "DEMO" in t and "makes lots of coins" in t, t[:200])
chk("demos made no network calls", not CALLS, CALLS)

# Secret Guard
SEED = " ".join(["abandon"] * 11 + ["about"])  # standard BIP39 test-vector words, not a real wallet
kp = base64.b64encode(bytes(range(64))).decode()
hexkey = "a3" * 32
secrets = [SEED, ",".join(SEED.split()), kp, hexkey,
           "https://solscan.io/account/" + kp.replace("+", "%2B")]
for s in secrets:
    CALLS.clear()
    LOGS.clear()
    sent = run("/samedev " + s)
    t = any_text(sent)
    chk("secret refused: %s..." % s[:14], "STOP" in t and "seed phrase or private key" in t, t[:200])
    chk("secret not echoed: %s..." % s[:14], s[:20] not in t, t[:200])
    chk("secret: no network call: %s..." % s[:14], not CALLS, CALLS)
    chk("secret: delete attempted (dry-run logs WOULD_deleteMessage): %s..." % s[:14],
        any(a == "WOULD_deleteMessage" and kw.get("why") == "same_dev_secret_paste" for a, kw in LOGS)
        or any(c["method"] == "deleteMessage" for c in sent), LOGS[-5:])
    red = SD_TG.redact_for_log("/samedev " + s)
    chk("secret redacted for log: %s..." % s[:14], red == "/samedev [redacted potential secret]", red)
recent = bot.RECENT_PATH
if os.path.exists(recent):
    blob = open(recent, encoding="utf-8").read()
    chk("recent.jsonl has no seed phrase", SEED not in blob)
    chk("recent.jsonl has no base64 keypair", kp not in blob)
    chk("recent.jsonl has no hex key", hexkey not in blob)
chk("public mint is not a secret", not SD_TG.is_secret(MINT))
chk("public wallet is not a secret", not SD_TG.is_secret(WALLET))
chk("explorer token link is not a secret", not SD_TG.is_secret("https://solscan.io/token/" + MINT))
chk("pump.fun link is not a secret", not SD_TG.is_secret("https://pump.fun/coin/" + MINT))
chk("dexscreener link is not a secret", not SD_TG.is_secret("https://dexscreener.com/solana/" + MINT))
chk("redact leaves public mint alone", SD_TG.redact_for_log("/devbag " + MINT) == "/devbag " + MINT)
chk("redact ignores other commands", SD_TG.redact_for_log("/excessrent " + SEED) is None)
chk("alias secret redacted", SD_TG.redact_for_log("/devbag " + SEED) == "/devbag [redacted potential secret]")

# modes
MODE["mode"] = "admins"
t = any_text(run("/samedev demo fresh"))
chk("admins mode: normal member ignored", "Same-Dev" not in t, t[:200])
t = any_text(run("/samedev demo fresh", user=ADMIN))
chk("admins mode: admin answered", "DEMO" in t, t[:200])
MODE["mode"] = "off"
t = any_text(run("/samedev demo fresh", user=ADMIN))
chk("off mode: /samedev not answered by Same-Dev", "Same-Dev Bag Check" not in t, t[:200])


def tap(user, data):
    SENT.clear()
    bot.process(bot.load_state(), {"callback_query": {
        "id": "cbq%d" % mid[0], "from": {"id": user, "first_name": "Tester", "is_bot": False},
        "data": data, "message": gmsg("/tools", user, 55)}})
    return list(SENT)


sent = tap(779302, "samedev:how")
chk("menu tap ignored while off", "Same-Dev Bag Check" not in any_text(sent), [c["method"] for c in sent])
MODE["mode"] = "public"
uid[0] += 1
sent = tap(uid[0], "samedev:how")
chk("menu tap -> usage", "Same-Dev Bag Check: what else" in any_text(sent), any_text(sent)[:200])
chk("menu tap acknowledged", any(c["method"] == "answerCallbackQuery" for c in sent), [c["method"] for c in sent])

p = reply(run("/tools"))
kb = __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", []))
flat = [b for row_ in kb for b in row_]
chk("/tools shows Same-Dev button", any(b.get("callback_data") == "samedev:how" for b in flat), flat)
chk("/tools Same-Dev button label", any(b.get("text") == "\U0001F9EC Same-Dev Check (/samedev)" for b in flat), flat)
for name, data in (("Excess Rent", "excessrent:how"), ("Red Flag Wall", "rfw:menu"), ("Rent Reclaim", "rentreclaim:how")):
    chk("/tools still shows %s button" % name, any(b.get("callback_data") == data for b in flat),
        [b.get("callback_data") for b in flat])
mt = p.get("text", "")
chk("/tools text has no extra Same-Dev line (button only)", "Same-Dev" not in mt, mt[-700:])
# Dec 29 2026: /tools now opens with category buttons, so the old fixed length no longer applies.
chk("/tools opens with the category menu", all(str(b.get("callback_data") or "").startswith("tools:cat:") for row_ in (p.get("reply_markup") or {}).get("inline_keyboard", []) for b in row_),
    (p.get("reply_markup") or {}).get("inline_keyboard"))
chk("/tools text is shorter than the old flat menu and under the limit", u16(mt) <= 3916,
    (len(mt), u16(mt)))
print("INFO /tools text length: %d chars, %d UTF-16 units, spare %d" % (len(mt), u16(mt), 4096 - u16(mt)))
MODE["mode"] = "off"
p = reply(run("/tools"))
flat = [b for row_ in __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", [])) for b in row_]
chk("Same-Dev button hidden while same_dev is off", not any(b.get("callback_data") == "samedev:how" for b in flat), flat)
MODE["mode"] = "public"

t = reply(run("/help")).get("text", "")
chk("/help still answered", bool(t), t[:100])
live = json.load(open(os.path.join(HERE, "config.json")))
chk("config same_dev.mode is public", live.get("same_dev", {}).get("mode") == "public")
chk("config dry_run is false", live.get("dry_run") is False)

print("RESULT: %s (%d checks, %d failed)" % ("ALL PASS" if not fails else "FAILED: " + ", ".join(fails),
                                           checks[0], len(fails)))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fails else 0)
