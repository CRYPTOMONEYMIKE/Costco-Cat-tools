#!/usr/bin/env python3
"""Offline checks for /supplygap /notcirculating (Supply Gap Check) inside bot.py.
Telegram API mocked, DRY_RUN forced, temp state files. Nothing is posted. Live lookups (SUPPLY_GAP_LIVE=1) are read-only."""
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
tmp = tempfile.mkdtemp(prefix="supply_gap_tg_test_")
SC = os.environ.get("SUPPLY_GAP_DIR") or "/workspace/tools/supply-gap"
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
import supply_gap_tg as SG_TG  # noqa: E402
from supplygap import scan as S  # noqa: E402
from supplygap import net as NET  # noqa: E402

SG_TG.SYNC = True
MODE = {"mode": "public", "user_cooldown_seconds": 0}
SG_TG.cfg = lambda: dict(MODE)
SENT, LOGS = [], []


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


chk("bot imported supply_gap_tg", getattr(bot, "supply_gap_tg", None) is not None)

for cmd in ("/supplygap", "/notcirculating", "/supplygap@CostcopussycatCCAT_bot", "/SUPPLYGAP", "/NotCirculating help"):
    t = reply(run(cmd)).get("text", "")
    chk("%s -> usage" % cmd, "Supply Gap Check" in t and "/supplygap demo all" in t, t[:300])

t = reply(run("/supplygap demo")).get("text", "")
chk("/supplygap demo -> demo list", all(x in t for x in ("demo all", "demo some", "demo most", "demo missing")), t)
for arg, want in (("demo all", "ALMOST ALL SUPPLY IS CIRCULATING"), ("demo some", "SOME SUPPLY IS NOT CIRCULATING"),
                  ("demo most", "MOST SUPPLY IS NOT CIRCULATING"), ("demo missing", "COULD NOT CHECK")):
    t = reply(run("/supplygap " + arg)).get("text", "")
    chk("/supplygap %s -> %s" % (arg, want), "DEMO" in t and want in t and label_safe(t) and u16(t) <= 4096, t[:400])
    chk("/supplygap %s verdict before numbers" % arg, t.index(want) < t.index("Circulating:"), t[:400])
t = reply(run("/supplygap demo missing")).get("text", "")
chk("missing demo says unknown, not safe", "unknown, not safe" in t and "ALMOST ALL" not in t, t[:400])
t = reply(run("/supplygap demo most")).get("text", "")
chk("most demo shows 72% and FDV ratio", "About 72%" in t and "3.5x the market cap" in t, t[:600])
t = reply(run("/notcirculating demo some")).get("text", "")
chk("alias demo some works", "SOME SUPPLY IS NOT CIRCULATING" in t, t[:300])
t = reply(run("/supplygap demo-most")).get("text", "")
chk("demo-most dash form works", "MOST SUPPLY IS NOT CIRCULATING" in t, t[:300])
t = reply(run("/supplygap demo nope")).get("text", "")
chk("unknown demo -> demo list", "demo all" in t, t[:200])

t = reply(run("/supplygap not-an-address")).get("text", "")
chk("invalid not-an-address -> friendly message", "not a Solana token address" in t and "/supplygap" in t, t[:300])
# Dec 31 2026 fix check M1: a link or EVM address that is not a supported input is no longer exempt from moderation
for bad in ("https://example.com/claim", "0xd8dA6BF26964aF9D7eEd9e03E53415D37aA96045"):
    chk("invalid %s -> not exempt from moderation" % bad[:20], not SG_TG.mod_exempt(bot, gmsg("/supplygap " + bad, 991200), bad))
    t = reply(run("/supplygap " + bad, user=ADMIN)).get("text", "")
    chk("invalid %s from admin -> friendly message" % bad[:20], "not a Solana token address" in t, t[:300])

# ---- engine unit checks with fake transports (no network)
MINT = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"


def rpc_mint(supply_raw="1000000000000000", kind="mint"):
    def tr(method, params):
        if kind == "mint":
            return {"value": {"owner": "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA", "executable": False,
                              "data": {"parsed": {"type": "mint", "info": {"decimals": 6, "supply": supply_raw}},
                                       "program": "spl-token"}}}
        if kind == "wallet":
            return {"value": {"owner": S.SYSTEM, "executable": False, "data": ["", "base64"]}}
        return {"value": None}
    return tr


def get_src(jup=None, dex=None):
    def tr(url):
        if "jup.ag" in url:
            return jup if jup is not None else []
        if "token-pairs" in url:
            return dex if dex is not None else []
        return None
    return tr


rep = S.scan_token(MINT, None, rpc_mint(), get_src([{"id": MINT, "symbol": "TST", "circSupply": 500_000_000,
                                                    "totalSupply": 1_000_000_000, "mcap": 5e6, "fdv": 1e7}]))
chk("engine: 50% not circulating -> most", rep["verdict"] == "most" and abs(rep["pct"] - 50) < 0.01, rep)
rep = S.scan_token(MINT, None, rpc_mint(), get_src([{"id": MINT, "symbol": "TST", "circSupply": 850_000_000,
                                                    "totalSupply": 1_000_000_000}]))
chk("engine: 15% not circulating -> some", rep["verdict"] == "some", rep)
rep = S.scan_token(MINT, None, rpc_mint(), get_src([{"id": MINT, "symbol": "TST", "circSupply": 1_000_000_000,
                                                    "totalSupply": 1_000_000_000}]))
chk("engine: all circulating -> all", rep["verdict"] == "all" and rep["pct"] == 0, rep)
rep = S.scan_token(MINT, None, rpc_mint(), get_src([{"id": MINT, "symbol": "TST", "circSupply": 950_000_000}]))
chk("engine: exactly 5% -> some (boundary)", rep["verdict"] == "some", rep)
rep = S.scan_token(MINT, None, rpc_mint(), get_src([{"id": MINT, "symbol": "TST", "circSupply": 700_000_000}]))
chk("engine: exactly 30% -> some (boundary)", rep["verdict"] == "some", rep)
rep = S.scan_token(MINT, None, rpc_mint(), get_src([{"id": MINT, "symbol": "TST", "circSupply": 699_000_000}]))
chk("engine: 30.1% -> most", rep["verdict"] == "most", rep)
rep = S.scan_token(MINT, None, rpc_mint(), get_src([{"id": MINT, "symbol": "TST"}]))
chk("engine: no circulating supply -> unknown", rep["verdict"] == "unknown", rep)
rep = S.scan_token(MINT, None, rpc_mint(), get_src([], [{"baseToken": {"address": MINT, "symbol": "TST"},
                                                        "marketCap": 4e6, "fdv": 1e7, "liquidity": {"usd": 1e5}}]))
chk("engine: DexScreener fallback estimate", rep["circ_basis"] == "dexscreener" and rep["verdict"] == "most"
    and abs(rep["pct"] - 60) < 0.01, rep)
rep = S.scan_token(MINT, None, rpc_mint("2000000000000000"), get_src([{"id": MINT, "symbol": "TST",
                                                                   "circSupply": 1_000_000_000,
                                                                   "totalSupply": 1_000_000_000}]))
# Dec 31 2026 fix check M5: the gap comes from ONE consistent source (Jupiter's) and is never green on a mismatch
chk("engine: on-chain vs Jupiter supply mismatch flagged", rep["supply_mismatch"] and rep["total_basis"] == "jupiter_mismatch"
    and rep["verdict"] != "all", rep)
rep = S.scan_token(MINT, None, rpc_mint(), get_src([{"id": MINT, "symbol": "TST", "circSupply": 1_200_000_000}]))
chk("engine: circulating above total -> unknown", rep["verdict"] == "unknown", rep)
rep = S.scan_token(MINT, None, rpc_mint(), get_src([{"id": MINT, "symbol": "@evil http://x.io", "circSupply": 5e8}]))
from supplygap import render as R  # noqa: E402
txt = R.render_report(rep)
chk("engine: hostile symbol sanitised", "@evil" not in txt and "http" not in txt, txt[:300])
try:
    S.scan_token(MINT, None, rpc_mint(kind="wallet"), get_src())
    chk("engine: wallet refused", False)
except S.NotToken as e:
    chk("engine: wallet refused", e.kind == "wallet", e.kind)
chk("no Helius in RPC endpoints", not any("helius" in u for u in NET.rpc_endpoints()), NET.rpc_endpoints())

# ---- command clashes
src = open(os.path.join(HERE, "bot.py"), encoding="utf-8").read()
chk("SUPPLY_GAP regex present once", src.count("SUPPLY_GAP_CMD_RE = re.compile") == 1)
chk("COIN_AGE regex still present once", src.count("COIN_AGE_CMD_RE = re.compile") == 1)
for other in ("coin_age_tg", "unlock_watch_tg", "tokenomics_lab_tg", "from_peak_tg", "paired_with_tg"):
    if os.path.exists(os.path.join(HERE, other + ".py")):
        mod = __import__(other)
        if hasattr(mod, "handles"):
            chk("%s does not claim /supplygap or /notcirculating" % other,
                not mod.handles("supplygap") and not mod.handles("notcirculating"))
chk("Supply Gap claims only its commands", SG_TG.handles("supplygap") and SG_TG.handles("notcirculating")
    and not SG_TG.handles("coinage") and not SG_TG.handles("unlockwatch"))
t = any_text(run("/coinage demo old"))
chk("/coinage still Coin Age Check", "Coin Age Check" in t and "Supply Gap" not in t, t[:300])

# ---- secrets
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
           "https://solscan.io/token/" + plus, "https://solscan.io/token/" + plus.replace("/", "%2F")]
for s in secrets:
    LOGS.clear()
    sent = run("/supplygap " + s)
    t = any_text(sent)
    # Group Scam Guard may delete a pasted seed / key before the command runs (same as /coinage today);
    # either reply is a refusal, and the secret must never be echoed or stored.
    chk("secret refused: %s..." % s[:14], "seed phrase or private key" in t and ("STOP" in t or "deleted your message" in t), t[:200])
    chk("secret not echoed: %s..." % s[:14], s[:20] not in t and SEED not in t, t[:200])
    chk("secret: delete attempted: %s..." % s[:14],
        any(a == "WOULD_deleteMessage" and kw.get("why") == "supply_gap_secret_paste" for a, kw in LOGS)
        or any(c["method"] == "deleteMessage" for c in sent), LOGS[-5:])
    red = SG_TG.redact_for_log("/supplygap " + s)
    chk("secret redacted for log: %s..." % s[:14], red == "/supplygap [redacted potential secret]", red)
_at = any_text(run("/notcirculating " + SEED))
chk("alias secret refused", "seed phrase or private key" in _at and ("STOP" in _at or "deleted your message" in _at) and SEED not in _at, _at[:200])
recent = bot.RECENT_PATH
if os.path.exists(recent):
    blob = open(recent, encoding="utf-8").read()
    chk("recent.jsonl has no seed phrase", SEED not in blob)
    chk("recent.jsonl has no base64 keypair", kp not in blob)
    chk("recent.jsonl has no plus keypair", plus not in blob)
    chk("recent.jsonl has no hex key", "a3" * 32 not in blob)
    chk("recent.jsonl recorded the redacted marker", "[redacted potential secret]" in blob)
else:
    chk("recent.jsonl exists for secret check", False, recent)
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
chk("public mint is not a secret", not SG_TG.is_secret(MINT))
chk("solscan link is not a secret", not SG_TG.is_secret("https://solscan.io/token/" + MINT))
chk("redact leaves public mint alone", SG_TG.redact_for_log("/notcirculating " + MINT) == "/notcirculating " + MINT)
chk("redact ignores other commands", SG_TG.redact_for_log("/coinage " + SEED) is None)


def flat_tools():
    p = reply(run("/tools"))
    kb = __import__("tools_menu_testutil").expand((p.get("reply_markup") or {}).get("inline_keyboard", []))
    return p, [b for row_ in kb for b in row_]


# ---- modes
MODE["mode"] = "admins"
t = any_text(run("/supplygap demo most"))
chk("admins mode: normal member ignored", "Supply Gap Check" not in t, t[:200])
t = any_text(run("/supplygap demo most", user=ADMIN))
chk("admins mode: admin answered", "DEMO" in t, t[:200])
MODE["mode"] = "off"
t = any_text(run("/supplygap demo most", user=ADMIN))
chk("off mode: /supplygap not answered by Supply Gap Check", "Supply Gap Check" not in t, t[:200])


def tap(user, data):
    SENT.clear()
    bot.process(bot.load_state(), {"callback_query": {
        "id": "cbq%d" % mid[0], "from": {"id": user, "first_name": "Tester", "is_bot": False},
        "data": data, "message": gmsg("/tools", user, 55)}})
    return list(SENT)


sent = tap(779302, "supplygap:how")
chk("menu tap ignored while off", "Supply Gap Check" not in any_text(sent), [c["method"] for c in sent])
MODE["mode"] = "public"
uid[0] += 1
sent = tap(uid[0], "supplygap:how")
chk("menu tap -> usage", "Supply Gap Check" in any_text(sent) and "/supplygap" in any_text(sent), any_text(sent)[:200])
chk("menu tap acknowledged", any(c["method"] == "answerCallbackQuery" for c in sent), [c["method"] for c in sent])
sent = tap(uid[0] + 5000, "coinage:how")
chk("coin age menu tap still works", "Coin Age Check" in any_text(sent), any_text(sent)[:200])

p, flat = flat_tools()
chk("/tools shows Supply Gap Check button", any(b.get("callback_data") == "supplygap:how" for b in flat),
    [b.get("callback_data") for b in flat])
chk("/tools Supply Gap button label",
    any(b.get("text") == "\U0001F4E6 How Much Supply Is Not Circulating? (/supplygap <CA>)" for b in flat), flat)
import free_tools_menu as FTM  # noqa: E402
cats = {cid: [b.get("callback_data") for b in btns] for cid, _l, btns in FTM.grouped()}
chk("Supply Gap button is in 'Is This Coin Safe?' category", "supplygap:how" in cats.get("coin", []), cats.get("coin"))
for name, data in (("Coin Age Check", "coinage:how"), ("Quick-Flip Check", "quickflip:how"),
                   ("Graduation Health Check", "gradcheck:how"), ("Unlock Watch", "unlockwatch:how")):
    chk("/tools still shows %s button" % name, any(b.get("callback_data") == data for b in flat),
        [b.get("callback_data") for b in flat])
mt = p.get("text", "")
chk("/tools text has no supplygap line (button only)", "supplygap" not in mt, mt[-300:])
chk("/tools text under 4096", u16(mt) < 4096, u16(mt))
print("INFO /tools text length: %d chars, %d UTF-16 units, spare %d" % (len(mt), u16(mt), 4096 - u16(mt)))
MODE["mode"] = "off"
_p, flat = flat_tools()
chk("Supply Gap button hidden while off", not any(b.get("callback_data") == "supplygap:how" for b in flat))
MODE["mode"] = "public"

live = json.load(open(os.path.join(HERE, "config.json")))
chk("config supply_gap.mode is public", live.get("supply_gap", {}).get("mode") == "public", live.get("supply_gap"))
chk("config coin_age.mode is public", live.get("coin_age", {}).get("mode") == "public")

# ================= Dec 31 2026 Claude fix check =================
from supplygap import check as CHK  # noqa: E402
from supplygap import inputs as INP  # noqa: E402

# H1: ReDoS in the secret guard byte-list regex (any mode, logging path included)
for attack in ("[" + "1  " * 60 + "x", "[" + "1  " * 1300 + "x", "[" + '"1"  ' * 700 + "x", "[" + " 1 , " * 800 + "x"):
    t0 = time.time()
    SG_TG.is_secret(attack)
    SG_TG.redact_for_log("/supplygap " + attack)
    dt = time.time() - t0
    chk("H1 ReDoS input handled in < 0.5 s (%d chars)" % len(attack), dt < 0.5, dt)
t0 = time.time()
run("/supplygap [" + "1  " * 60 + "x")
chk("H1 ReDoS message through bot.process in < 3 s", time.time() - t0 < 3, time.time() - t0)
chk("H1 real 64-byte JSON key still refused", SG_TG.is_secret("[" + ",".join(["12"] * 64) + "]"))
chk("H1 space-separated 64-byte key still refused", SG_TG.is_secret("[" + " ".join(["12"] * 64) + "]"))


class _FB:
    DRY_RUN = True
    CHAT_ID = bot.CHAT_ID

    def __init__(self, admin=False):
        self.admin = admin

    def is_privileged(self, msg):
        return self.admin

    def log(self, action, **kw):
        LOGS.append((action, kw))

    def act(self, *a, **k):
        return {"ok": True}


# M1: moderation exemption only when the tool will really answer
MODE.update(mode="public")
chk("M1 public + one mint -> exempt", SG_TG.mod_exempt(_FB(), {}, MINT))
chk("M1 public + demo all -> exempt", SG_TG.mod_exempt(_FB(), {}, "demo all"))
chk("M1 public + spam link text -> NOT exempt", not SG_TG.mod_exempt(_FB(), {}, "Claim your airdrop https://evil.example"))
chk("M1 public + mint plus link -> NOT exempt", not SG_TG.mod_exempt(_FB(), {}, MINT + " https://evil.example"))
chk("M1 public + bare bad link -> NOT exempt", not SG_TG.mod_exempt(_FB(), {}, "https://evil.example/claim"))
_cl = bot.classify(gmsg("/supplygap Claim your airdrop https://evil.example", 991234))
chk("M1 spam after /supplygap is moderated (not skipped)", _cl != (None, None), _cl)
MODE.update(mode="off")
chk("M1 off -> never exempt", not SG_TG.mod_exempt(_FB(), {}, MINT))
LOGS.clear()
_h = SG_TG.on_command(_FB(), {}, gmsg("/supplygap " + SEED, 991235), "supplygap", SEED)
chk("M1 off: pasted secret still deleted by the tool", _h is True and any(a == "WOULD_deleteMessage" for a, _k in LOGS), LOGS[-3:])
chk("M1 off: normal input still unknown command", SG_TG.on_command(_FB(), {}, gmsg("/supplygap " + MINT, 991236), "supplygap", MINT) is False)
MODE.update(mode="admins")
chk("M1 admins + non-admin -> not exempt", not SG_TG.mod_exempt(_FB(False), {}, MINT))
chk("M1 admins + admin -> exempt", SG_TG.mod_exempt(_FB(True), {}, MINT))
MODE.update(mode="public")

# round 2: demo prefix with a link is NOT exempt (parse_input returns demo_unknown, which is not an allowed kind)
for _d in ("demo https://evil.example", "demo:t.me/scam", "demo-evil.com", "demo t.me/scam"):
    chk("R2 %r not exempt from moderation" % _d, not SG_TG.mod_exempt(_FB(), {}, _d))
chk("R2 demo all still exempt", SG_TG.mod_exempt(_FB(), {}, "demo all"))
chk("R2 demo list still exempt", SG_TG.mod_exempt(_FB(), {}, "demo"))

# M2: DexScreener marketCap == fdv is missing data, never green
rep = S.scan_token(MINT, None, rpc_mint(), get_src([], [{"baseToken": {"address": MINT, "symbol": "TST"},
                                                        "marketCap": 1e7, "fdv": 1e7, "liquidity": {"usd": 1e5}}]))
chk("M2 dex mcap == fdv without Jupiter -> unknown", rep["verdict"] == "unknown" and rep["circ"] is None, rep)
chk("M2 note explains it", "same market cap and FDV" in R.render_report(rep))
rep = S.scan_token(MINT, None, rpc_mint(), get_src([], [{"baseToken": {"address": MINT, "symbol": "TST"},
                                                        "marketCap": 9.9e6, "fdv": 1e7, "liquidity": {"usd": 1e5}}]))
chk("M2 dex ratio 0.99 -> unknown too", rep["verdict"] == "unknown", rep)


def rpc_down(method, params):
    raise NET.RpcError("All RPC endpoints failed")


# M3: Jupiter fallback when RPC fails
rep = S.scan_token(MINT, None, rpc_down, get_src([{"id": MINT, "symbol": "TST", "circSupply": 5e8, "totalSupply": 1e9}]))
chk("M3 RPC down + Jupiter exact match -> real verdict", rep["verdict"] == "most" and rep["total_basis"] == "jupiter", rep)
_t = R.render_report(rep)
chk("M3 labelled as Jupiter total", "(from Jupiter)" in _t and "didn't answer" in _t, _t[:600])
_out = CHK.run(MINT, rpc_down, get_src([{"id": "OtherMint111", "symbol": "X"}]))[0]
chk("M3 RPC down + no exact match -> COULD NOT CHECK (not 'not found')", "COULD NOT CHECK" in _out and "not found" not in _out, _out[:300])

# M4: hostile symbols never become links
for evil in ("t.me/scam", "evil.com", "HTTP://X.IO", "Https://a.b", "x.co/claim"):
    rep = S.scan_token(MINT, None, rpc_mint(), get_src([{"id": MINT, "symbol": evil, "name": evil + " token", "circSupply": 5e8}]))
    _t = R.render_report(rep)
    chk("M4 symbol %r not linkable" % evil, not re.search(r"(?i)https?://|t\.me/|\b[a-z0-9-]+\.(?:com|me|io|co|b)\b", _t), _t[:200])

# M5: supply mismatch uses one consistent source and never shows green
rep = S.scan_token(MINT, None, rpc_mint("850000000000000"), get_src([{"id": MINT, "symbol": "TST", "circSupply": 850_000_000,
                                                                  "totalSupply": 1_000_000_000}]))
chk("M5 burned-supply case not green", rep["verdict"] != "all" and rep["supply_mismatch"], rep)
chk("M5 gap from Jupiter's own numbers (15%)", abs(rep["pct"] - 15) < 0.01 and rep["total_basis"] == "jupiter_mismatch", rep)
chk("M5 note says green is never shown", "never shown" in R.render_report(rep))
rep = S.scan_token(MINT, None, rpc_mint("980000000000000"), get_src([{"id": MINT, "symbol": "TST", "circSupply": 1_000_000_000,
                                                                  "totalSupply": 1_000_000_000}]))
chk("M5 mismatch + 0% gap -> COULD NOT CHECK", rep["verdict"] == "unknown", rep)

# L1: a null account from one endpoint is not final
_calls = []
_o_ep, _o_req = NET.rpc_endpoints, NET.rpc_request
NET.rpc_endpoints = lambda: ["https://a.example", "https://b.example"]


def _req(url, method, params, retries=1):
    _calls.append(url)
    if "a.example" in url:
        return {"value": None}
    return {"value": {"owner": "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA", "data": {"parsed": {"type": "mint", "info": {}}}}}


NET.rpc_request = _req
try:
    _v = S.account_info(MINT)
finally:
    NET.rpc_endpoints, NET.rpc_request = _o_ep, _o_req
chk("L1 second endpoint tried after a null answer", _v is not None and len(_calls) == 2, (_v, _calls))

# L2: zero circulating supply is missing data
rep = S.scan_token(MINT, None, rpc_mint(), get_src([{"id": MINT, "symbol": "TST", "circSupply": 0, "totalSupply": 1e9}]))
chk("L2 circSupply 0 -> unknown, not 100%", rep["verdict"] == "unknown" and rep["pct"] is None, rep)

# L3: ticker that resolves to a stablecoin names the ticker
_o_scan = S.scan_token


def _quote(*a, **k):
    raise S.NotToken("quote")


S.scan_token = _quote
try:
    _t = CHK.run("$USDC")[0]
finally:
    S.scan_token = _o_scan
chk("L3 $USDC message names the ticker, not 'unknown'", "$USDC" in _t and "unknown is" not in _t, _t[:200])

# L4: tickers starting with demo are tickers
chk("L4 DEMOCRACY is a ticker", INP.parse_input("DEMOCRACY")["kind"] == "ticker")
chk("L4 demo all still a demo", INP.parse_input("demo all")["kind"] == "demo")
chk("L4 demo-most still a demo", INP.parse_input("demo-most")["kind"] == "demo")
chk("L4 demo still the list", INP.parse_input("demo")["kind"] == "demo_list")


if os.environ.get("SUPPLY_GAP_LIVE") == "1":
    LIVE = (
        ("JUP mint", "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN", ("MOST SUPPLY IS NOT CIRCULATING",), "JUP"),
        ("ticker TRUMP", "$TRUMP", ("MOST SUPPLY IS NOT CIRCULATING",), "TRUMP"),
        ("CCAT official", "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH", ("ALMOST ALL SUPPLY IS CIRCULATING",), "CCAT"),
        ("Solscan link JUP", "https://solscan.io/token/JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN", ("JUP",), None),
        ("alias CLAUDIA", "/notcirculating 2j5SaS7xy776qCBpyPQbZjyQSAtKiFgrwjfErthnW2ZM", ("CLAUDIA",), None),
        ("USDC refused", USDC, ("stablecoin",), None),
    )
    for label, arg, want, extra in LIVE:
        t0 = time.time()
        t = reply(run(arg if arg.startswith("/") else "/supplygap " + arg)).get("text", "")
        dt = time.time() - t0
        chk("live %s -> %s" % (label, " / ".join(want)), "Supply Gap Check" in t and any(w in t for w in want), t[:500])
        if extra:
            chk("live %s shows %s" % (label, extra), extra in t, t[:600])
        chk("live %s label-safe and short" % label, label_safe(t) and u16(t) <= 4096, (u16(t), t[:200]))
        chk("live %s under 90 s" % label, dt < 90, dt)
        print("INFO live %s %.1fs: %s" % (label, dt, " / ".join(x for x in t.splitlines() if "SUPPLY" in x or "CHECK" in x)[:220]))

print("RESULT: %s (%d checks, %d failed)" % ("ALL PASS" if not fails else "FAILED: " + ", ".join(fails),
                                           checks[0], len(fails)))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fails else 0)
