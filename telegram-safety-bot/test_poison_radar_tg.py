#!/usr/bin/env python3
"""Offline checks for /poisonradar /addrcheck (Poison Radar) inside bot.py.
Telegram API and the Solana RPC mocked, DRY_RUN forced, temp state files. Nothing is posted."""
import json
import os
import re
import shutil
import socket
import sys
import tempfile
import time

os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
tmp = tempfile.mkdtemp(prefix="poisonradar_tg_test_")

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
import poison_radar_tg as PR  # noqa: E402
from pradar import demos, rpc  # noqa: E402
from pradar.base58 import encode_base58  # noqa: E402

PR.SYNC = True
MODE = {"mode": "public", "user_cooldown_seconds": 20}
PR.cfg = lambda: dict(MODE)
SENT, LOGS, NET, RPC_CALLS = [], [], [], []


def _no_net(*a, **k):
    NET.append(a[:1])
    raise OSError("network disabled in test")


socket.create_connection = _no_net
socket.socket.connect = _no_net

FX = demos.FIXTURES
REAL = FX["paste"]["solanaReal"]
SPOOF = FX["paste"]["solanaSpoof"]
OTHER = FX["paste"]["solanaOther"]
EVM = FX["paste"]["evmReal"]
EVM_SPOOF = FX["paste"]["evmSpoof"]
CLEAN = FX["wallets"]["clean"]["wallet"]
XPRV_PUB = FX["xprvPubkey"]
SIGS = FX["signatures"]["clean"]


def fake_rpc(url, body, timeout_ms):
    RPC_CALLS.append((url, body))
    if isinstance(body, list):
        rows = []
        for _call in body:
            rows.append({"result": {"slot": 1, "blockTime": 1, "transaction": {"message": {
                "accountKeys": [CLEAN, FX["wallets"]["clean"]["friend"]], "instructions": [{"program": "system",
                "parsed": {"type": "transfer", "info": {"source": CLEAN,
                                                        "destination": FX["wallets"]["clean"]["friend"],
                                                        "lamports": 750000000}}}]}}, "meta": {"err": None}}})
        return 200, rows, False
    return 200, {"result": [{"signature": s} for s in SIGS[:2]]}, False


def failing_rpc(url, body, timeout_ms):
    RPC_CALLS.append((url, body))
    raise ConnectionError("down")


rpc.live_fetch = fake_rpc
rpc.time.sleep = lambda s: None

PHRASE = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
PHRASE24 = " ".join(["abandon"] * 23 + ["art"])
HEX_KEY = "0x4c0883a69102937d6231471b5dbb6204fe5129617082792ae468d01a3f362318"
JSON_KEY = "[" + ",".join(["7"] * 64) + "]"
B58_KEY = "5HueCGU8rMjxEXxiPuD5BDku4MkFqeZyd4dZ1jvhTVqvbTLvyTJ"
SOL_KEY = encode_base58(bytes((i * 5 + 1) % 256 for i in range(64)))
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"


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
uid = [887000]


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


def u16(s):
    return len(s.encode("utf-16-le")) // 2


def label_safe(t):
    return "https://" not in t and "http://" not in t and not re.search(r"@[A-Za-z0-9_]", t)


chk("bot imported poison_radar_tg", getattr(bot, "poison_radar_tg", None) is not None)

p = reply(run("/poisonradar", thread=55))
t = p.get("text", "")
chk("/poisonradar -> usage", "Poison Radar" in t and "/poisonradar <public Solana wallet>" in t, t[:300])
chk("/poisonradar usage label-safe", label_safe(t), t)
chk("/poisonradar replies in same topic", p.get("message_thread_id") == 55, p)
chk("/poisonradar replies to the asker", (p.get("reply_parameters") or {}).get("message_id") == mid[0], p)
chk("/poisonradar disables link previews", (p.get("link_preview_options") or {}).get("is_disabled") is True, p)
chk("/poisonradar@bot -> usage", "Poison Radar" in reply(run("/poisonradar@CostcopussycatCCAT_bot")).get("text", ""))
chk("/addrcheck alias -> usage", "Poison Radar" in reply(run("/addrcheck")).get("text", ""))
chk("/POISONRADAR uppercase -> usage", "Poison Radar" in reply(run("/POISONRADAR")).get("text", ""))

t = any_text(run("/poison " + CLEAN))
chk("/poison still the existing Address Poisoning Check (not Poison Radar)", "Poison Radar" not in t, t[:300])
print("INFO /poison reply starts:", t[:120].replace("\n", " "))
t = any_text(run("/safetyhub demo solana"))
chk("/safetyhub still Safety Hub", "Safety Hub" in t, t[:200])
t = any_text(run("/rugscore demo high"))
chk("/rugscore still Rug-Check Scorecard", "FAKEPUMP" in t, t[:200])

for demo, want in (("poisoned", "HIGH RISK"), ("dust", "CAUTION"), ("clean", "CLEAN")):
    RPC_CALLS.clear()
    t = reply(run("/poisonradar demo " + demo)).get("text", "")
    chk("demo %s -> %s" % (demo, want), "DEMO" in t and want in t, t[:300])
    chk("demo %s offline (no RPC)" % demo, RPC_CALLS == [], RPC_CALLS[:1])
    chk("demo %s label-safe + under limit" % demo, label_safe(t) and u16(t) <= 4096, u16(t))
t = reply(run("/addrcheck demo poisoned")).get("text", "")
chk("demo poisoned shows 3 spoofs with diff", "3 spoofs" in t and "Spot the spoof" in t and "Spoof :" in t, t[:800])
t = reply(run("/poisonradar demo solana")).get("text", "")
chk("demo solana -> spoof alert diff", "SPOOF ALERT" in t and "DEMO" in t and "Chain: solana" in t, t[:400])
t = reply(run("/poisonradar demo evm")).get("text", "")
chk("demo evm -> spoof alert diff", "SPOOF ALERT" in t and "Chain: evm" in t, t[:400])
t = reply(run("/poisonradar demo")).get("text", "")
chk("demo list", all(x in t for x in ("demo poisoned", "demo dust", "demo clean", "demo solana", "demo evm")), t)
t = reply(run("/poisonradar demo nope")).get("text", "")
chk("unknown demo shows demo list", "demo poisoned" in t, t[:300])

t = reply(run("/poisonradar %s %s" % (REAL, SPOOF))).get("text", "")
chk("two Solana addresses -> SPOOF ALERT", "SPOOF ALERT" in t and "Before-You-Paste" in t, t[:400])
t = reply(run("/addrcheck %s %s" % (REAL, REAL))).get("text", "")
chk("same address twice -> EXACT MATCH", "EXACT MATCH" in t, t[:300])
t = reply(run("/poisonradar %s vs %s" % (REAL, OTHER))).get("text", "")
chk("vs separator, unrelated -> DIFFERENT ADDRESS", "DIFFERENT ADDRESS" in t, t[:300])
t = reply(run("/poisonradar diff %s, %s" % (EVM, EVM_SPOOF))).get("text", "")
chk("EVM diff with comma -> SPOOF ALERT", "SPOOF ALERT" in t and "Chain: evm" in t, t[:300])
t = reply(run("/poisonradar %s %s" % (REAL, EVM))).get("text", "")
chk("cross-chain diff -> DIFFERENT ADDRESS", "different chains" in t, t[:300])
t = reply(run("/poisonradar %s hello" % REAL)).get("text", "")
chk("address + junk -> INVALID ADDRESS", "INVALID ADDRESS" in t, t[:300])
t = reply(run("/poisonradar https://solscan.io/account/%s https://explorer.solana.com/address/%s" % (REAL, SPOOF)))
t = t.get("text", "")
chk("two explorer links -> diff", "SPOOF ALERT" in t, t[:300])

RPC_CALLS.clear()
t = reply(run("/poisonradar " + CLEAN)).get("text", "")
chk("live scan of public wallet (mocked RPC) -> CLEAN", "CLEAN" in t and CLEAN in t, t[:400])
chk("live scan calls only public RPC read methods",
    # Dec 29 2026 health fix: mainnet-beta is first, PublicNode is the fallback. Both are public read-only RPC.
    RPC_CALLS and all(u in (rpc.MAINNET_RPC_URL, rpc.PUBLIC_RPC_URL) for u, _ in RPC_CALLS)
    and all((b["method"] if isinstance(b, dict) else b[0]["method"]) in ("getSignaturesForAddress", "getTransaction")
            for _, b in RPC_CALLS), RPC_CALLS[:2])
t = reply(run("/addrcheck https://solscan.io/account/" + CLEAN)).get("text", "")
chk("Solscan account link -> live scan", "CLEAN" in t and CLEAN in t, t[:300])
rpc.live_fetch = failing_rpc
t = reply(run("/poisonradar " + CLEAN)).get("text", "")
chk("RPC down -> friendly error", "Couldn't read" in t, t[:300])
rpc.live_fetch = fake_rpc
t = reply(run("/poisonradar " + EVM)).get("text", "")
chk("single EVM address -> explains diff usage", "EVM 0x address" in t, t[:300])
t = reply(run("/poisonradar hello")).get("text", "")
chk("junk -> invalid message", "does not look like" in t, t[:300])
t = reply(run("/poisonradar " + "x " * 600)).get("text", "")
chk("too long -> clear message", "too long" in t, t[:300])

for cmdname in ("poisonradar", "addrcheck"):
    for secret, words in ((PHRASE, ["abandon"]), (PHRASE24, ["abandon"]), (HEX_KEY, [HEX_KEY[2:10]]),
                          (JSON_KEY, ["7,7,7"]), (B58_KEY, [B58_KEY[:12]]), (SOL_KEY, [SOL_KEY[:12]]),
                          ("https://solscan.io/account/" + SOL_KEY, [SOL_KEY[:12]]),
                          ("https://solscan.io/account/" + B58_KEY, [B58_KEY[:12]]),
                          ("https://explorer.solana.com/address/" + SOL_KEY, [SOL_KEY[:12]]),
                          (REAL + " " + SOL_KEY, [SOL_KEY[:12]]),
                          (",".join(PHRASE.split()), ["abandon,abandon"]),
                          ('{"secretKey":[' + ",".join(["9"] * 64) + "]}", ["9,9,9"]),
                          ("xprv9s21ZrQH143K3QTDL4LXw2F7HEK3wJUD2nW2nRk4stbPy6cq3jPPqjiChkVvvNKmPGJxWUtg6LnF5kejMRNNU3TGtRBeJgk33yuGBxrMPHi", ["xprv9s21"])):
        LOGS.clear()
        RPC_CALLS.clear()
        sent = run("/%s %s" % (cmdname, secret))
        t = any_text(sent)
        tag = "/%s secret %s" % (cmdname, secret[:14])
        chk(tag + " STOP", "STOP" in t and "seed phrase or private key" in t, t[:200])
        chk(tag + " never echoed", not any(w in t for w in words), t[:200])
        chk(tag + " never logged", not any(w in json.dumps(LOGS, default=str) for w in words))
        chk(tag + " no RPC call", RPC_CALLS == [], RPC_CALLS[:1])
        chk(tag + " refusal not a reply quoting the paste",
            (reply(sent).get("reply_parameters") or {}).get("message_id") is None, reply(sent))
        chk(tag + " delete attempted or logged in dry run",
            any(a == "WOULD_deleteMessage" and kw.get("why") == "poisonradar_secret_paste" for a, kw in LOGS)
            or any(c["method"] == "deleteMessage" for c in sent), LOGS[-3:])
        chk(tag + " not banned/moderated as something else",
            not any(c["method"] in ("banChatMember", "restrictChatMember") for c in sent),
            [(c["method"], c["why"]) for c in sent])
        stored = bot._recent_safe_text("/%s %s" % (cmdname, secret))
        chk(tag + " redacted before storing in recent log", not any(w in stored for w in words), stored[:80])
        stored2 = bot._recent_safe_text("/%s@CostcopussycatCCAT_bot %s" % (cmdname, secret))
        chk(tag + " redacted with @bot suffix too", not any(w in stored2 for w in words), stored2[:80])

for pub in ("/poisonradar " + REAL, "/addrcheck " + CLEAN, "/poisonradar " + USDC, "/poisonradar " + XPRV_PUB,
            "/poisonradar " + REAL + " " + SPOOF, "/poisonradar " + EVM + " " + EVM_SPOOF,
            "/poisonradar https://solscan.io/account/" + REAL,
            "/poisonradar https://explorer.solana.com/address/" + REAL,
            "/addrcheck https://solscan.io/account/%s https://explorer.solana.com/address/%s" % (REAL, SPOOF)):
    chk("public input kept in recent log: " + pub[:70], bot._recent_safe_text(pub) == pub, bot._recent_safe_text(pub))
    chk("public input not refused: " + pub[:70], "STOP" not in any_text(run(pub)), any_text(SENT)[:200])
chk("Safety Hub log redaction still works", "abandon" not in bot._recent_safe_text("/safetyhub " + PHRASE))
chk("Rug-Check Scorecard log redaction still works", "abandon" not in bot._recent_safe_text("/rugscore " + PHRASE))

for c in ("/poisonradar", "/addrcheck"):
    for arg in (REAL, REAL + " " + SPOOF, "https://solscan.io/account/" + REAL, EVM + " " + EVM_SPOOF):
        m = gmsg(c + " " + arg, 5)
        chk("moderation lets %s %s through" % (c, arg[:30]), bot.classify(m) == (None, None), bot.classify(m))

MODE["mode"] = "off"
t = any_text(run("/poisonradar demo poisoned"))
chk("mode off -> not handled by Poison Radar", "DEMO" not in t, t[:200])
MODE["mode"] = "admins"
t = any_text(run("/poisonradar demo poisoned", user=123456))
chk("admins mode -> non-admin not handled", "DEMO" not in t, t[:200])
t = reply(run("/poisonradar demo poisoned", user=ADMIN)).get("text", "")
chk("admins mode -> admin gets the tool", "DEMO" in t, t[:200])
MODE["mode"] = "public"

u = 991100
run("/poisonradar demo poisoned", user=u)
t = any_text(run("/poisonradar demo poisoned", user=u))
chk("per-user cooldown applies", "DEMO" not in t, t[:200])

cb_id = [0]


def tap(user, data):
    cb_id[0] += 1
    SENT.clear()
    bot.process(bot.load_state(), {"callback_query": {"id": "cb%d" % cb_id[0], "from": {"id": user, "first_name": "T"},
                                                      "data": data, "message": gmsg("/tools", user, 55)}})
    return list(SENT)


sent = tap(779401, "poisonradar:how")
t = reply(sent).get("text", "")
chk("menu tap -> Poison Radar usage", "/poisonradar <public Solana wallet>" in t, t[:200] or [c["method"] for c in sent])
chk("menu tap answered", any(c["method"] == "answerCallbackQuery" for c in sent), [c["method"] for c in sent])
chk("menu tap reply in same topic", reply(sent).get("message_thread_id") == 55, reply(sent))
chk("menu tap offers copy button", any((b.get("copy_text") or {}).get("text") == "/poisonradar "
                                      for b in buttons(reply(sent))), buttons(reply(sent)))
MODE["mode"] = "off"
sent = tap(779402, "poisonradar:how")
chk("menu tap ignored while off", not reply(sent), [c["method"] for c in sent])
MODE["mode"] = "public"

p = reply(run("/tools"))
kb = __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", []))
flat = [b for row_ in kb for b in row_]
chk("/tools shows Poison Radar button", any(b.get("callback_data") == "poisonradar:how" for b in flat), flat)
chk("/tools Poison Radar button label",
    any(b.get("text") == "\u2620\ufe0f Poison Radar (/poisonradar)" for b in flat), [b.get("text") for b in flat])
for name, data in (("Safety Hub", "safetyhub:how"), ("Rug Scorecard", "rugscore:how"),
                   ("Copy-Trader Audit", "copyaudit:how"), ("Launch Radar", "launchradar:how"),
                   ("Bubble X-Ray", "bubblexray:how"), ("Copycat Radar", "copycat:how"), ("Link X-Ray", "linkxray:how")):
    chk("/tools still shows %s button" % name, any(b.get("callback_data") == data for b in flat), flat)
mt = p.get("text", "")
chk("/tools text has no extra Poison Radar line (button only)", "Poison Radar" not in mt, mt[-400:])
chk("/tools text under 4,096 (chars)", len(mt) <= 4096, len(mt))
chk("/tools text under 4,096 (UTF-16 units, Telegram's count)", u16(mt) <= 4096, u16(mt))
# Dec 29 2026: /tools now opens with category buttons, so the old fixed length no longer applies.
chk("/tools opens with the category menu", all(str(b.get("callback_data") or "").startswith("tools:cat:") for row_ in (p.get("reply_markup") or {}).get("inline_keyboard", []) for b in row_),
    (p.get("reply_markup") or {}).get("inline_keyboard"))
chk("/tools text is shorter than the old flat menu and under the limit", u16(mt) <= 3916,
    (len(mt), u16(mt)))
print("INFO /tools text length: %d chars, %d UTF-16 units, spare %d" % (len(mt), u16(mt), 4096 - u16(mt)))
MODE["mode"] = "off"
p = reply(run("/tools"))
flat = [b for row_ in __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", [])) for b in row_]
chk("Poison Radar button hidden while poison_radar is off",
    not any(b.get("callback_data") == "poisonradar:how" for b in flat), flat)
MODE["mode"] = "public"

live = json.load(open(os.path.join(HERE, "config.json")))
chk("config poison_radar.mode is public", live.get("poison_radar", {}).get("mode") == "public")
chk("config dry_run is false", live.get("dry_run") is False)
chk("no unexpected network calls", NET == [], NET[:3])

print("RESULT: %s (%d checks, %d failed)" % ("ALL PASS" if not fails else "FAILED: " + ", ".join(fails),
                                           checks[0], len(fails)))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fails else 0)
