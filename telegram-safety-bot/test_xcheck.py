#!/usr/bin/env python3
"""Offline checks for /xcheck (X CA Receipt Vault). Telegram API mocked, DRY_RUN forced, temp vault DB. Nothing is posted."""
import json
import os
import sys
import tempfile
import time

os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
tmp = tempfile.mkdtemp(prefix="xcheck_test_")
VAULT = os.path.join(tmp, "vault")
os.makedirs(VAULT)
sys.path.insert(0, "/workspace/tools/x-ca-vault")
import vault  # noqa: E402

import bot  # noqa: E402
for k in ("LOG_PATH", "STATE_PATH", "MOD_PATH", "QUEUE_PATH", "RECENT_PATH", "LOCK_PATH", "LADDER_PATH"):
    if hasattr(bot, k):
        setattr(bot, k, os.path.join(tmp, os.path.basename(getattr(bot, k))))
import features as F  # noqa: E402
for k in ("CHECK_CACHE", "CHECK_STATE", "EXEMPT_PATH", "PAPER_PATH", "PAPER_HIST", "POINTS_PATH", "WATCH_PATH"):
    if hasattr(F, k):
        setattr(F, k, os.path.join(tmp, os.path.basename(getattr(F, k))))
F.SYNC = True
bot.DRY_RUN = True
SENT = []


def fake_act(method, why, **params):
    SENT.append({"method": method, "why": why, "params": params})
    return {"ok": True, "dry_run": True, "result": {"message_id": 1}}


bot.act = fake_act
bot.api = lambda method, **p: {"ok": True, "result": []}
ADMIN = 424242
bot.admin_ids = lambda: {ADMIN}

import xcheck  # noqa: E402
xcheck.SYNC = True
xcheck.vault.DEFAULT_DB = os.path.join(VAULT, "v.sqlite")
LIVE = {"tweets": None}
xcheck.vault.fetch_live_timeline = lambda h, timeout=20: (LIVE["tweets"], False)

BONK = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"
PUMP = "7GCihgDB8fe6KNjn2MYtkzZcRjQy3t9GHdC8uHYmW2hr"
conn = vault.connect(xcheck.vault.DEFAULT_DB)
vault.ingest_tweet({"id": "9001", "text": "early call " + BONK, "author_id": "31", "username": "promo_old",
                    "created_at": "2026-12-01T00:00:00Z"}, source="redflags", conn=conn)
vault.ingest_tweet({"id": "9002", "text": "next one " + PUMP, "author_id": "31", "username": "promo_new",
                    "created_at": "2026-12-21T20:36:09.000Z"}, source="launch-radar", conn=conn)
vault.apply_id_lookup({"9001": False}, conn=conn)
conn.execute("INSERT INTO token_snapshots(ca, chain, symbol, name, peak_mcap, latest_mcap, liquidity_usd, rugcheck_score,"
             " verdict, details, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
             (BONK, "solana", "BONK", "Bonk", 2e9, 1.7e9, 2e6, 1, "alive", "{}", vault.now_iso()))
conn.execute("INSERT INTO token_snapshots(ca, chain, symbol, name, peak_mcap, latest_mcap, liquidity_usd, rugcheck_score,"
             " verdict, details, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
             (PUMP, "solana", "PUMPX", "Pump X", 5e5, 2000, 40, 80, "rugged", "{}", vault.now_iso()))
conn.commit()
conn.close()

CFG = os.path.join(tmp, "config.json")
xcheck.CFG_PATH = CFG
xcheck.STATE_DIR = os.path.join(tmp, "xcheck_state")
xcheck.QUEUE = os.path.join(xcheck.STATE_DIR, "requests.jsonl")
xcheck.POSTS_DIR = os.path.join(xcheck.STATE_DIR, "posts")
FEED_STATE = os.path.join(tmp, "feed_state.json")


def set_mode(mode):
    with open(CFG, "w") as f:
        json.dump({"xcheck": {"mode": mode, "live_grade": False}}, f)


mid = [100]


def gmsg(text, uid, thread=None):
    mid[0] += 1
    m = {"message_id": mid[0], "date": int(time.time()), "chat": {"id": bot.CHAT_ID, "type": "supergroup"},
         "from": {"id": uid, "first_name": "Tester", "is_bot": False}, "text": text}
    if thread:
        m["message_thread_id"] = thread
        m["is_topic_message"] = True
    return m


fails = []


def chk(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else "  " + repr(detail)[:400]))
    if not cond:
        fails.append(name)


def run(text, uid, thread=None):
    SENT.clear()
    bot.process(bot.load_state(), {"message": gmsg(text, uid, thread)})
    return [c["params"].get("text", "") for c in SENT if c["method"] == "sendMessage"]


chk("bot imported xcheck module", getattr(bot, "xcheck", None) is xcheck)

# default config (no xcheck key) -> off
with open(CFG, "w") as f:
    json.dump({}, f)
out = run("/xcheck @promo_new", 1001)
chk("mode off (default): /xcheck is not handled by xcheck", not any("X CA History" in t for t in out), out)

set_mode("admins")
out = run("/xcheck @promo_new", 1002)
chk("mode admins: normal member gets no xcheck reply", not any("X CA History" in t for t in out), out)
out = run("/xcheck @promo_new", ADMIN)
chk("mode admins: admin gets the CA history", any("X CA History for @promo_new" in t for t in out), out)

set_mode("public")
out = run("/xcheck @promo_new", 1003)
res = [t for t in out if "X CA History" in t]
chk("public: ack sent", any("Checking the X CA history for @promo_new" in t for t in out), out)
chk("public: result sent", len(res) == 1, out)
txt = res[0] if res else ""
chk("result lists token outcomes", "alive 1" in txt and "rugged 1" in txt, txt)
chk("result counts archived posts incl. old handle via user id", "Archived CA posts: 2" in txt, txt)
chk("free reply notes holder features", "Holders unlock the Deleted-Receipt Vault" in txt, txt)
chk("free reply does NOT reveal deleted receipts", "Deleted CA receipts:" not in txt and "9001" not in txt, txt)
chk("free reply does NOT reveal username history", "Username history" not in txt and "promo_old" not in txt, txt)
chk("live X read queued note (X connector queue, no embed endpoint)", "Live X read queued" in txt, txt)
pend = xcheck.pending()
chk("pending lists the queued handle with x.search_posts_all query",
    isinstance(pend, list) and any(p["handle"] == "promo_new" and p["queries"][0]["tool"] == "x.search_posts_all"
                                   and p["queries"][0]["query"].startswith("from:promo_new") for p in pend), pend)
chk("pending lists archived active ids for optional deletion verify",
    any("9002" in p["archived_tweet_ids_to_verify"] for p in pend) and not any("9001" in p["archived_tweet_ids_to_verify"] for p in pend), pend)
chk("reply under 4096", len(txt) <= 4096, len(txt))
chk("no banned wording", not any(w in txt.lower() for w in ("doxxed", "doxed", "zero minimum")), txt)

live_file = os.path.join(tmp, "live_promo.json")
json.dump({"data": [{"id": "9003", "text": "fresh call " + BONK, "author_id": "31", "created_at": "2026-12-21T20:36:09.000Z"}],
           "includes": {"users": [{"id": "31", "username": "promo_new"}]}},
          open(live_file, "w"))
ing = xcheck.ingest("promo_new", live_file)
chk("ingest archives live CA post and marks request ready", ing["live_posts"] == 1 and ing["with_ca"] == 1 and ing["requests_ready"] >= 1, ing)
chk("complete live read marks archived 9002 (inside search window, missing) deleted", ing["newly_deleted"] == ["9002"], ing)
chk("archived 9001 outside/already deleted stays deleted, not re-flagged", "9001" not in ing["newly_deleted"], ing)
part = os.path.join(tmp, "live_part.json")
json.dump({"data": [], "meta": {"next_token": "abc"}}, open(part, "w"))
ing2 = xcheck.ingest("promo_old", part)
chk("partial live read (next_token left) never marks deletions", ing2["newly_deleted"] == [] and not ing2["complete"], ing2)
SENT.clear()
xcheck.tick(bot)
live_posts = [c["params"].get("text", "") for c in SENT if c["method"] == "sendMessage"]
chk("tick posts the updated live result in the thread", any("Updated" in t and "X CA History for @promo_new" in t for t in live_posts), live_posts)
chk("tick does not repost after sending", (SENT.clear() or xcheck.tick(bot) or not [c for c in SENT if c["method"] == "sendMessage"]))
out = run("/xcheck https://x.com/promo_new", ADMIN)   # admins are exempt from link moderation
res = [t for t in out if "X CA History" in t]
chk("profile URL accepted", bool(res), out)
chk("recent live read is not queued again", res and "were read in the last" in res[0], res)

# bare /xcheck (menu) shows usage with a copy button
out = run("/xcheck", 1020)
chk("bare /xcheck shows how-to", any("Type /xcheck followed by an X handle" in t for t in out), out)

# /tools menu includes the X CA History button while public
out_cb = run("/tools", 1021)
kb = [c["params"].get("reply_markup") for c in SENT if c["method"] == "sendMessage"]
flat = [b for k in kb if k for row in __import__("tools_menu_testutil").expand(k.get("inline_keyboard", [])) for b in row]
chk("/tools menu has X CA History button", any(b.get("callback_data") == "xcheck:how" for b in flat), flat)
chk("/tools menu text names /xcheck", any("/xcheck @handle" in t for t in out_cb), out_cb)
SENT.clear()
bot.process(bot.load_state(), {"callback_query": {"id": "cb1", "data": "xcheck:how", "from": {"id": 1022, "first_name": "T"},
                                                  "message": gmsg("/tools", 1022)}})
cb_sent = [c for c in SENT if c["method"] == "sendMessage"]
chk("menu button tap posts /xcheck how-to", any("Type /xcheck followed by an X handle" in c["params"].get("text", "") for c in cb_sent), SENT)
chk("menu button tap answered", any(c["method"] == "answerCallbackQuery" for c in SENT), SENT)
chk("/help lists /xcheck", "/xcheck <@handle>" in bot.TXT.get("help", ""))

# scanner feeder
import feed_scanners
fdir = os.path.join(tmp, "scan")
os.makedirs(fdir)
json.dump({"saved_at": "x", "posts": [{"id": "5001", "author_id": "77", "username": "scan_acct", "created_at": "2026-12-22T00:00:00Z",
                                     "text": "new gem " + PUMP}]},
          open(os.path.join(fdir, "x_posts_raw.json"), "w"))
fs = feed_scanners.run(db_path=xcheck.vault.DEFAULT_DB, state_path=FEED_STATE, sources=[("redflags", os.path.join(fdir, "*.json"))])
chk("scanner feeder archives CA posts from saved Red Flags X files", fs["files_fed"] == 1 and fs["receipts_stored"] == 1, fs)
fs2 = feed_scanners.run(db_path=xcheck.vault.DEFAULT_DB, state_path=FEED_STATE, sources=[("redflags", os.path.join(fdir, "*.json"))])
chk("scanner feeder skips unchanged files", fs2["files_fed"] == 0, fs2)

out = run("/xcheck", 1005)
chk("missing handle -> usage", any("Usage: /xcheck @handle" in t or "Type /xcheck followed by an X handle" in t for t in out), out)
out = run("/xcheck not a handle", 1006)
chk("bad handle -> usage", any("Usage: /xcheck @handle" in t for t in out), out)
out = run("/xcheck @nobody_here_yet", 1007)
chk("unknown account -> friendly empty message", any("No CA posts from this account are archived" in t for t in out), out)

out = run("/xcheck @promo_new", 1008)
out2 = run("/xcheck @promo_new", 1008)
chk("per-user cooldown drops immediate repeat", not any("X CA History" in t for t in out2), out2)

out = run("/xcheck@" + bot.CFG["bot_username"] + " @promo_new", 1009)
chk("/xcheck@botname works", any("X CA History" in t for t in out), out)

out = run("/tools", 1010)
chk("/tools still works", any("FREE COSTCO CAT TOOLS" in t for t in out), out)
out = run("/caller", 1011)
chk("/caller route not broken", isinstance(out, list))

print("\nRESULT:", "ALL PASS" if not fails else "%d FAILED: %s" % (len(fails), fails))
sys.exit(1 if fails else 0)
