#!/usr/bin/env python3
"""Bag Watch live read-only check. Real Solana RPC, DexScreener and RugCheck reads; bot handlers run in-process with
sends captured (nothing is posted to Telegram). Uses a scratch database."""
import json, os, sys, tempfile
sys.path.insert(0, "/workspace/telegram")
os.environ["BAG_WATCH_DB"] = os.path.join(tempfile.mkdtemp(prefix="bw_live_"), "bw.sqlite")
import requests
import bag_watch_tg as BW
BW.SYNC = True   # run setup and passes in-process so results can be checked

res = []
def chk(name, ok, detail=""):
    res.append(bool(ok))
    print(("PASS" if ok else "FAIL") + " " + name + (("  " + str(detail)) if detail else ""))

tok = os.environ.get("TELEGRAM_BOT_TOKEN", "")
me = requests.post("https://api.telegram.org/bot%s/getMe" % tok, timeout=15).json()
chk("live Telegram getMe", me.get("ok"), "@" + str((me.get("result") or {}).get("username")))
cfg = json.load(open("/workspace/telegram/config.json")).get("bag_watch") or {}
chk("live config bag_watch.mode = public", cfg.get("mode") == "public", cfg.get("mode"))
chk("holder gate on (holders_only)", cfg.get("holders_only") is True, "min_ccat=%s" % cfg.get("min_ccat"))

import bot
chk("live bot.py imports bag_watch_tg", getattr(bot, "bag_watch_tg", None) is not None)
import free_tools_menu as M
rows = [b for row in M.menu_buttons()["inline_keyboard"] for b in row]
chk("/tools menu has the Watch My Bags button", any(b.get("callback_data") == "bagwatch:open" for b in rows))
src = open("/workspace/telegram/watch_bot.py").read()
chk("Watch Bot loop calls Bag Watch", "bag_watch_tg.maybe_cycle(b)" in src)

HOLDER = "DKFdBbuYwcgVtuxRM3tvAMXUdnYwZDRmcx6cRtBso5Ko"      # public wallet holding > 1M CCAT (RugCheck top holders)
NONHOLDER = "DmxEUYwgTX2qYnsf29LXBBScxYkKp1yn1Doodqf95SP7"   # public wallet from earlier tool tests, 0 CCAT
bal = BW.ccat_balance(HOLDER)
chk("live $CCAT balance read for holder wallet", bal is not None and bal >= 1_000_000, "{:,.0f} CCAT".format(bal or 0))
coins, err = BW.read_bags(HOLDER, BW.cfg())
chk("live holdings read + dust/spam filter", err is None and coins is not None, "coins=%s" % json.dumps(coins))
if coins:
    rc = BW.fetch_rug(coins[0]["mint"])
    chk("live RugCheck read (authorities as text, top-10 concentration)", rc.get("ok") and isinstance(rc.get("mint_auth"), str),
        json.dumps(rc))

class B:
    DRY_RUN = True
    sent = []
    acts = []
    @staticmethod
    def send(text, why, reply_to=None, thread=None, chat_id=None, reply_markup=None):
        B.sent.append((why, text)); return {"ok": True}
    @staticmethod
    def act(method, why, **kw):
        B.acts.append((method, kw)); return {"ok": True}
    @staticmethod
    def log(a, **k): pass
    @staticmethod
    def admin_ids(): return set()
    @staticmethod
    def msg_thread(m): return None
    @staticmethod
    def redact(s): return str(s)

def dm(uid, t):
    return {"message_id": 1, "from": {"id": uid}, "chat": {"id": uid, "type": "private"}, "text": t}

handled = bot.bag_watch_tg.handle_private(B, dm(900001, "/start bagwatch"))
chk("DM /start bagwatch prompts for the address", handled and "PUBLIC" in B.sent[-1][1])
bot.bag_watch_tg.handle_private(B, dm(900001, HOLDER))
st = BW.user_state(900001)
chk("holder wallet starts watching", bool(st and st.get("active")), B.sent[-1][1].split("\n")[0])
bot.bag_watch_tg.handle_private(B, dm(900002, "/bagwatch " + NONHOLDER))
chk("non-holder wallet is refused", "holder perk" in B.sent[-1][1])
bot.bag_watch_tg.handle_private(B, dm(900001, "/bagwatch"))
bot.bag_watch_tg.handle_private(B, dm(900001, "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"))
chk("seed phrase refused", "STOP" in B.sent[-1][1] )  # dry-run logs WOULD_deleteMessage instead of deleting; deletion is covered by unit tests
out = BW.run_cycle(B, dry=True)
chk("live baseline cycle runs with no false alert", out == [], "alerts=%d" % len(out))
base = BW.watched_coins(900001)
chk("baseline stored for watched coins", all(c.get("base_liq") is not None or c.get("auth_known") for c in base) if base else True,
    "%d coin(s)" % len(base))
bot.bag_watch_tg.handle_private(B, dm(900001, "/bagwatch status"))
chk("/bagwatch status", "Bag Watch is on" in B.sent[-1][1])
bot.bag_watch_tg.handle_private(B, dm(900001, "/bagwatch stop"))
chk("/bagwatch stop deletes the stored wallet", BW.user_state(900001) is None)
print("RESULT:", "ALL PASS" if all(res) else "FAILED")
