#!/usr/bin/env python3
"""Phase 1 dry-run tests (Dec 18 2026). Read-only: Telegram API is mocked, DRY_RUN forced, all bot state
files redirected to a temp dir. Nothing is posted to Telegram. Live public APIs are used for the tool outputs.

  python3 test_phase1_tools.py            routing + live tool checks
"""
import os, sys, json, time, tempfile, io, contextlib
os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bot
tmp = tempfile.mkdtemp(prefix="phase1_test_")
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
mid = [1000]
def msg(text, thread=SCANS, uid=555000111):
    mid[0] += 1
    m = {"message_id": mid[0], "date": int(time.time()), "chat": {"id": bot.CHAT_ID, "type": "supergroup"},
         "from": {"id": uid, "first_name": "Tester", "is_bot": False}, "text": text}
    if thread:
        m["message_thread_id"] = thread; m["is_topic_message"] = True
    ents = []
    return m

RESULTS = []
def chk(cond, name):
    RESULTS.append((bool(cond), name)); print(("PASS " if cond else "FAIL ") + name)

_uid=[555000000]
def run(text, thread=SCANS, uid=None):
    if uid is None:
        _uid[0]+=1; uid=_uid[0]
    SENT.clear()
    st = bot.load_state() if hasattr(bot, "load_state") else {}
    bot.process(st, {"message": msg(text, thread, uid)})
    return list(SENT)

def replies(s): return [x for x in s if x["method"] == "sendMessage"]
def deleted(s): return [x for x in s if x["method"] == "deleteMessage"]

print("forum_on:", bot.forum_on(), "scans topic:", SCANS)

# ---- routing ----
s = run("/link https://phantom-wallet-verify.xyz/claim", thread=GEN)
r = replies(s)
chk(r and "DANGER" in r[-1]["params"]["text"], "/link suspicious URL in General gets a DANGER verdict")
chk(not deleted(s) and not any("warning" in x["why"] for x in s), "/link suspicious URL is NOT deleted/warned/banned")
chk(not any(x["method"] in ("banChatMember", "restrictChatMember") for x in s), "/link never triggers a ban")

s = run("/link https://jup.ag/airdrop-claim", thread=GEN)
chk(replies(s) and not deleted(s), "/link with bait words in path is answered, not moderated")

s = run("/link https://costcocat.com", thread=SCANS)
chk(replies(s) and "real Costco Cat" in replies(s)[-1]["params"]["text"], "/link clean official URL -> real Costco Cat")

s = run("/link", thread=GEN)
chk(replies(s) and "add the link" in replies(s)[-1]["params"]["text"], "/link with no URL -> usage help")

s = run("https://phantom-wallet-verify.xyz", thread=GEN)
chk(not replies(s) or "Link Check" not in replies(s)[-1]["params"]["text"], "plain suspicious link without /link still moderated as before")
chk(deleted(s) or any("warning" in x["why"] or "ban" in x["why"].lower() for x in s), "plain suspicious link still deleted/warned (existing rule unchanged)")

s = run("/dev 5RtkkiYQXM2Nvo8oFpRihYEy9AsMo86P1z4ff2ysE2m", thread=SCANS)
chk(replies(s) and "Dev Detective" in replies(s)[-1]["params"]["text"], "/dev <CA> in Contract Scans -> Dev Detective reply")

s = run("/dev 5RtkkiYQXM2Nvo8oFpRihYEy9AsMo86P1z4ff2ysE2m", thread=GEN, uid=555000222)
r = replies(s)
chk(r and "Contract Scans" in r[-1]["params"]["text"] and "/dev" in r[-1]["params"]["text"], "/dev outside scans -> tells member to use Contract Scans")
chk(not deleted(s), "/dev outside scans: member's message is not deleted")

s = run("/dev $CCAT", thread=GEN, uid=555000333)
chk(replies(s) and "Dev Detective: $CCAT" in replies(s)[-1]["params"]["text"], "/dev $CCAT works in any topic")

s = run("/twins $CCAT", thread=SCANS)
t = replies(s)[-1]["params"]["text"] if replies(s) else ""
chk("OFFICIAL Costco Cat" in t and t.find(CA) < t.find("NOT official"), "/twins $CCAT pins official CA above lookalikes")

s = run("/twins CCAT", thread=GEN, uid=555000444)
chk(replies(s) and "OFFICIAL Costco Cat" in replies(s)[-1]["params"]["text"], "/twins CCAT works in any topic")

s = run("/twins BONK", thread=GEN, uid=555000555)
chk(replies(s) and "Contract Scans" in replies(s)[-1]["params"]["text"], "/twins BONK outside scans -> guidance to Contract Scans")

s = run("/check " + CA, thread=SCANS)
t = replies(s)[-1]["params"]["text"] if replies(s) else ""
chk("Dev check:" in t and "Token traps:" in t, "/check reply includes dev history + Token-2022 trap sections")

s = run("/help", thread=GEN)
t = replies(s)[-1]["params"]["text"] if replies(s) else ""
chk(all(c in t for c in ("/dev", "/twins", "/link")), "/help lists /dev, /twins, /link")

# ---- link heuristics (offline) ----
for u, want in [("https://costcocat.com", "official"), ("jup.ag", "official"), ("https://raydium.io", "official"),
                ("https://jup-ag-claim.xyz", "flag"), ("https://phantom-wallet-verify.xyz", "flag"),
                ("http://xn--phtom-jva.com", "flag"), ("https://jup.ag@claim-bonus.xyz/airdrop", "flag"),
                ("https://rndium.io", "flag"), ("https://costcocatt.com", "flag"), ("https://costco-cat-airdrop.xyz", "flag"),
                ("https://bit.ly/abc", "warn"), ("https://solana.com", "clean")]:
    c = ST.link_checks(u)
    got = "official" if c.get("official") else ("flag" if c["flags"] else ("warn" if c["warn"] else "clean"))
    chk(got == want, f"link heuristic {u} -> {got} (want {want})")

fails = [n for ok, n in RESULTS if not ok]
print(f"\n{len(RESULTS) - len(fails)}/{len(RESULTS)} passed; FAILS: {len(fails)}")
sys.exit(1 if fails else 0)
