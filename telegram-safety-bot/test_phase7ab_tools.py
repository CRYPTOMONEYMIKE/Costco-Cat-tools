#!/usr/bin/env python3
"""Automated test suite for Kepler #2 Audit Fixes + Phase 7A & 7B Costco Cat Telegram Tools.

Covers:
  0. Kepler #2 Audit Fixes (TOKEN_2022_PROGRAM, CCAT Red-Flag & /scan guards, 4096-char send guard, /link banned-word echo, config.json clean)
  1. Wave 7A #2: Stronger /link with 493k+ local phishing/drainer domain blocklist
  2. Wave 7A #5: Caller Receipt PNG Cards (1200x675) + group/DM attachment + fallback
  3. Wave 7A #6: Paper-Trade PnL PNG Cards (1200x675) + /paper me attachment + fallback
  4. Wave 7B #1: Dev Funding Trace (/fund <CA>) — shared funder, clean funder, RPC 429, invalid CA
  5. Wave 7B #4: Holder Cluster Map PNG Card (/map <CA>) — bubble map 1200x675, clusters, group/DM attachment + fallback
  6. Wave 7B #10: Address Poisoning Check (/poison <wallet>) — lookalike dust detection, clean wallet, mint-rejection, RPC 429
  7. /help & /tools listing + zero banned words across all outputs
"""
import json
import os
import sys
import tempfile
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
PREVIEWS_DIR = "/workspace/costco_cat_tools/previews"
os.makedirs(PREVIEWS_DIR, exist_ok=True)

import bot
bot.DRY_RUN = True
import features
features.SYNC = True
import safety_tools as ST
import watch_bot as WB
import phase7_tools as P7
import phase7_cards as P7C
import caller_history as CH

BANNED = ST.BANNED
passed = 0
failed = 0
all_outputs = []


def chk(cond, label, detail=""):
    global passed, failed
    if cond:
        passed += 1
        print(f"PASS {label}")
    else:
        failed += 1
        print(f"FAIL {label} :: {detail}")


def clean(txt):
    # Phase 12: "/scamcheck" is a command name, not an accusation
    import re as _re
    return not bool(BANNED.search(_re.sub(r"(?i)/?scamcheck\b", "messagecheck", str(txt or ""))))


# ==============================================================================
# 0. Kepler #2 Audit Fixes
# ==============================================================================
chk(WB.TOKEN_2022_PROGRAM == "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb" and ST.valid_pubkey(WB.TOKEN_2022_PROGRAM),
    "audit P0-1: watch_bot.TOKEN_2022_PROGRAM is valid 44-char pubkey")
chk("TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb" in features.TOKEN_PROGRAMS,
    "audit P0-1b: features.TOKEN_PROGRAMS has fixed Token-2022 pubkey")

# Test fetch_wallet_snapshot queries both SPL and Token-2022
orig_wb_rpc = WB._rpc
rpc_calls = []
def _mock_wb_rpc(method, params, timeout=12, tries=3):
    rpc_calls.append((method, params))
    if method == "getBalance":
        return {"value": 2_500_000_000}, None
    if method == "getSignaturesForAddress":
        return [{"signature": "5TestSig111"}], None
    if method == "getTokenAccountsByOwner":
        pid = params[1].get("programId")
        if pid == WB.TOKEN_PROGRAM:
            return {"value": [{"account": {"data": {"parsed": {"info": {"mint": "MintSPL111", "tokenAmount": {"uiAmount": 100.0}}}}}}]}, None
        if pid == WB.TOKEN_2022_PROGRAM:
            return {"value": [{"account": {"data": {"parsed": {"info": {"mint": "Mint2022", "tokenAmount": {"uiAmount": 50.0}}}}}}]}, None
    return None, "unexpected"

WB._rpc = _mock_wb_rpc
try:
    snap = WB.fetch_wallet_snapshot("7xKXtg2CW87d97TXJSDpbD5jBkheTqA83TZRuJosgAsU")
    chk(snap.get("ok") and "MintSPL111" in snap["tokens"] and "Mint2022" in snap["tokens"],
        "audit P0-1: fetch_wallet_snapshot includes both SPL and Token-2022 tokens", snap)
finally:
    WB._rpc = orig_wb_rpc

# P0-2: official CCAT never queued to red flags
rf_ccat = WB.maybe_queue_red_flag(
    {"mint": ST.CA, "symbol": "CCAT", "base_liq": 100000, "last_liq": 100000},
    {"found": True, "liq": 10000, "price": 0.001},
    {},
    [("liq_drop", "liq dropped 90%")],
    dry=True,
)
chk(rf_ccat is None, "audit P0-2: official $CCAT is never auto-queued into Red Flags")

# P0-3: official CCAT never scores High/Extreme Risk in /scan even with empty/outage pillars
sc_ccat = ST.scan_score({"mint": ST.CA, "dev": None, "twins": None, "traps": None, "bundle": None})
chk(sc_ccat["score"] >= 85 and sc_ccat["band_icon"] == "🟢",
    "audit P0-3: official $CCAT protected in scan_score (>=85)", sc_ccat)

# P0-4: bot.send 4096-char guard
orig_act = bot.act
sent_lengths = []
def _mock_act(method, why, **params):
    if method == "sendMessage":
        sent_lengths.append(len(params.get("text") or ""))
    return {"ok": True, "result": {"message_id": 1}}
bot.act = _mock_act
try:
    bot.send("A\n" * 3000, "test:long")
    chk(len(sent_lengths) == 1 and sent_lengths[0] <= 4096, "audit P0-4: bot.send trims >4096 char messages cleanly", sent_lengths)
finally:
    bot.act = orig_act

# P1-2: /link with banned word in malicious URL still emits DANGER
orig_gp = ST.goplus_phishing
ST.goplus_phishing = lambda url: {"phishing_site": "1"}
try:
    l_bad = ST.link_reply("https://free-scam-airdrop.xyz/claim")
    all_outputs.append(l_bad)
    chk("🚩 DANGER" in l_bad and clean(l_bad), "audit P1-2: /link with banned word in URL still outputs DANGER cleanly", l_bad[:200])
finally:
    ST.goplus_phishing = orig_gp

# P1-3: config.json user-facing texts clean of banned words
with open(os.path.join(HERE, "config.json"), encoding="utf-8") as fh:
    cfg = json.load(fh)
for k in ("rules", "help", "help_previous", "learn_menu", "notice_wallet"):
    chk(clean(cfg["text"].get(k, "")), f"audit P1-3: config.json text.{k} has zero banned words")
for lk, lv in (cfg.get("lessons") or {}).items():
    chk(clean(lv), f"audit P1-3: config.json lessons.{lk} has zero banned words")


# ==============================================================================
# 1. Wave 7A #2: Stronger /link with 493k+ local phishing list
# ==============================================================================
phish_set = ST._get_phish_set()
chk(len(phish_set) >= 490000, f"Wave 7A #2: local phishing blocklist loaded ({len(phish_set):,} domains)")

ST.goplus_phishing = lambda url: None  # Simulate GoPlus offline!
try:
    sample_bad = "collab-land-query.com"
    chk(sample_bad in phish_set, "Wave 7A #2: sample drainer domain present in blocklist")
    r_local = ST.link_reply(f"https://{sample_bad}/connect")
    all_outputs.append(r_local)
    chk("🚩 DANGER" in r_local and "LISTED AS KNOWN FAKE/DRAINER SITE" in r_local and clean(r_local),
        "Wave 7A #2: /link flags local blocklist domain as DANGER even when GoPlus is offline", r_local[:240])

    r_ccat1 = ST.link_reply("https://costcocat.com")
    r_ccat2 = ST.link_reply("https://costcopussycat.com")
    r_typo = ST.link_reply("https://costco-cat-airdrop.xyz")
    all_outputs.extend([r_ccat1, r_ccat2, r_typo])
    chk("✅" in r_ccat1 and "✅" in r_ccat2, "Wave 7A #2: official costcocat.com & costcopussycat.com pass")
    chk("🚩 DANGER" in r_typo, "Wave 7A #2: Costco Cat typosquat flagged as DANGER")
finally:
    ST.goplus_phishing = orig_gp


# ==============================================================================
# 2. Wave 7A #5: Caller Receipt PNG Cards
# ==============================================================================
sample_caller_info = {
    "ok": True,
    "handle": "SolWhale1000X",
    "has_records": True,
    "total_appearances": 8,
    "repeat_log_count": 5,
    "score_entry": {"n": 6, "median_pct_since_post": -64.2, "late_share": 0.83, "early_share": 0.17},
    "in_early_cohort": False,
    "in_late_cohort": True,
    "steep_drawdowns": 4,
    "thin_liq_count": 3,
    "appearances": [
        {"symbol": "PUMPTRACK", "mint": "4nmmAX1111111111111111111111111111111111pump", "date": "2026-12-19", "pct_move": -98.8, "liq_usd": 2800},
        {"symbol": "KUROMU", "mint": "7kRm999999999999999999999999999999999999pump", "date": "2026-12-19", "pct_move": -81.4, "liq_usd": 4100},
        {"symbol": "ANTHROPIC", "mint": "9aNt888888888888888888888888888888888888pump", "date": "2026-12-18", "pct_move": -72.0, "liq_usd": 3200},
        {"symbol": "MOONCAT", "mint": "3mCt777777777777777777777777777777777777pump", "date": "2026-12-17", "pct_move": -44.5, "liq_usd": 14000},
        {"symbol": "SOLDOG", "mint": "5sDg666666666666666666666666666666666666pump", "date": "2026-12-15", "pct_move": 18.2, "liq_usd": 45000},
    ],
}
p_caller = os.path.join(PREVIEWS_DIR, "caller_receipt_preview.png")
P7C.render_caller_card(sample_caller_info, p_caller)
with Image.open(p_caller) as im:
    chk(im.size == (1200, 675), "Wave 7A #5: Caller Receipt PNG card renders at 1200x675", im.size)

# Test DM /caller sends photo card + fallback
orig_sp, orig_send, orig_cf = bot.send_photos, bot.send, ST.caller_full
photos_sent, msgs_sent = [], []
bot.send_photos = lambda imgs, why, caption=None, thread=None, reply_to=None, chat_id=None: (photos_sent.append((why, imgs, caption)), {"ok": True})[1]
bot.send = lambda txt, why, **kw: (msgs_sent.append((why, txt)), {"ok": True})[1]
ST.caller_full = lambda arg: (CH.format_caller_report(sample_caller_info), sample_caller_info)
try:
    WB.handle_private(bot, {"chat": {"id": 900101, "type": "private"}, "from": {"id": 900101}, "text": "/caller @SolWhale1000X"})
    chk(len(photos_sent) == 1 and photos_sent[0][0].startswith("private:/caller"), "Wave 7A #5: DM /caller attaches PNG card")
    # Fallback when send_photos raises
    photos_sent.clear(); msgs_sent.clear()
    bot.send_photos = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("upload_fail"))
    WB.handle_private(bot, {"chat": {"id": 900102, "type": "private"}, "from": {"id": 900102}, "text": "/caller @SolWhale1000X"})
    chk(len(msgs_sent) == 1 and "SolWhale1000X" in msgs_sent[0][1], "Wave 7A #5: DM /caller falls back cleanly to text")
finally:
    bot.send_photos, bot.send, ST.caller_full = orig_sp, orig_send, orig_cf


# ==============================================================================
# 3. Wave 7A #6: Paper-Trade PnL PNG Cards
# ==============================================================================
sample_paper = {
    "trader_name": "CostcoCatFan",
    "mode": "sell",
    "week": "2026-W51",
    "start_cash": 1000.0,
    "cash": 685.40,
    "total_value": 1342.80,
    "pnl_usd": 342.80,
    "pnl_pct": 34.3,
    "rank": 2,
    "total_traders": 18,
    "trade": {"action": "sell", "symbol": "CCAT", "frac_pct": 50, "proceeds": 248.50, "cost": 150.00, "pnl_pct": 65.7},
    "positions": [
        {"symbol": "CCAT", "value": 312.40, "cost": 150.00, "pnl_pct": 108.3},
        {"symbol": "BONK", "value": 215.00, "cost": 200.00, "pnl_pct": 7.5},
        {"symbol": "JUP", "value": 130.00, "cost": 150.00, "pnl_pct": -13.3},
    ],
}
p_paper = os.path.join(PREVIEWS_DIR, "paper_pnl_preview.png")
P7C.render_paper_card(sample_paper, p_paper)
with Image.open(p_paper) as im:
    chk(im.size == (1200, 675), "Wave 7A #6: Paper-Trade PnL PNG card renders at 1200x675", im.size)

# Test features._reply_paper sends photo card + fallback
photos_sent.clear(); msgs_sent.clear()
bot.send_photos = lambda imgs, why, caption=None, thread=None, reply_to=None, chat_id=None: (photos_sent.append((why, caption)), {"ok": True})[1]
bot.send = lambda txt, why, **kw: (msgs_sent.append((why, txt)), {"ok": True})[1]
try:
    features._reply_paper(("🎮 Play portfolio text", sample_paper), "command:/paper:me", 42)
    chk(len(photos_sent) == 1 and photos_sent[0][0] == "command:/paper:me", "Wave 7A #6: /paper me attaches PNG PnL card")
    photos_sent.clear(); msgs_sent.clear()
    bot.send_photos = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom"))
    features._reply_paper(("🎮 Play portfolio text", sample_paper), "command:/paper:me", 42)
    chk(len(msgs_sent) == 1 and "Play portfolio" in msgs_sent[0][1], "Wave 7A #6: /paper me falls back cleanly to text")
finally:
    bot.send_photos, bot.send = orig_sp, orig_send


# ==============================================================================
# 4. Wave 7B #1: Dev Funding Trace (/fund <CA>)
# ==============================================================================
W_FUNDER = "9xQeWvG816bUx9EPjHmaT23yvVM2ZWbrrpZb9PusVFin"
W_CREATOR = "7xKXtg2CW87d97TXJSDpbD5jBkheTqA83TZRuJosgAsU"
W_BUYER1 = "5Q544fKrFoe6tsEbD7S8EmxGTJYAKtTVhAW5Q5pge4j1"
W_BUYER2 = "3Katmm9dhvLQijAvomteYMo6rfVbY5NaCRNq9ZBqBgr6"
W_MINT = "So11111111111111111111111111111111111111112"

orig_rc, orig_rpc2, orig_cached = ST.rugcheck, ST.rpc2, ST.cached
ST.cached = lambda k, fn: fn()  # bypass disk cache for deterministic tests
ST.rugcheck = lambda m: {
    "tokenMeta": {"symbol": "TESTF"},
    "creator": W_CREATOR,
    "markets": [],
    "topHolders": [
        {"owner": W_BUYER1, "pct": 14.5},
        {"owner": W_BUYER2, "pct": 9.2},
    ],
}
def _mock_fund_rpc(method, params, timeout=12, tries=2):
    if method == "getSignaturesForAddress":
        w = params[0]
        return [{"signature": f"sig_{w[:6]}", "blockTime": 1766160000}], None
    if method == "getTransaction":
        sig = params[0]
        if sig == f"sig_{W_CREATOR[:6]}":
            dest = W_CREATOR
        elif sig == f"sig_{W_BUYER1[:6]}":
            dest = W_BUYER1
        else:
            dest = W_BUYER2
        src = W_FUNDER if dest in (W_CREATOR, W_BUYER1) else W_CREATOR
        return {
            "blockTime": 1766160000,
            "transaction": {"message": {"instructions": [
                {"parsed": {"type": "transfer", "info": {"source": src, "destination": dest, "lamports": 5_000_000_000}}}
            ]}},
            "meta": {"innerInstructions": []},
        }, None
    return None, "unexpected"

ST.rpc2 = _mock_fund_rpc
try:
    fi = P7.fund_info(W_MINT)
    chk(fi["ok"] and fi["funder"] == W_FUNDER and len(fi["shared_funder_buyers"]) == 1 and len(fi["creator_funded_buyers"]) == 1,
        "Wave 7B #1: /fund detects both shared-funder buyer & creator-funded buyer", fi)
    fr = P7.format_fund_report(fi)
    all_outputs.append(fr)
    chk("🚩 Heads up!" in fr and W_FUNDER in fr and clean(fr), "Wave 7B #1: /fund report flags shared funding cleanly")

    # RPC 429 polite retry
    ST.rpc2 = lambda *a, **k: (None, "http_429")
    fr_429 = P7.format_fund_report(P7.fund_info(W_MINT))
    all_outputs.append(fr_429)
    chk("busy right now" in fr_429 and clean(fr_429), "Wave 7B #1: /fund returns polite retry on RPC 429")

    # Empty & invalid usage
    chk("Example: /fund" in P7.fund_reply(""), "Wave 7B #1: /fund usage help works")
    chk("valid Solana" in P7.fund_reply("not_a_ca"), "Wave 7B #1: /fund rejects invalid CA politely")
finally:
    ST.rugcheck, ST.rpc2, ST.cached = orig_rc, orig_rpc2, orig_cached


# ==============================================================================
# 5. Wave 7B #4: Holder Cluster Map PNG Card (/map <CA>)
# ==============================================================================
ST.cached = lambda k, fn: fn()
ST.rugcheck = lambda m: {
    "tokenMeta": {"symbol": "CLUSX"},
    "creator": W_CREATOR,
    "markets": [{"pubkey": "LPpool1111111111111111111111111111111111111"}],
    "insiderNetworks": [
        {"id": "net1", "nodes": [{"id": W_BUYER1}, {"id": W_BUYER2}, {"id": "Cluster333333333333333333333333333333333333"}], "pct": 28.4},
    ],
    "topHolders": [
        {"owner": "LPpool1111111111111111111111111111111111111", "pct": 22.0},
        {"owner": W_BUYER1, "pct": 12.1, "insider": True},
        {"owner": W_BUYER2, "pct": 9.4, "insider": True},
        {"owner": "Cluster333333333333333333333333333333333333", "pct": 6.9, "insider": True},
        {"owner": W_CREATOR, "pct": 5.5},
        {"owner": "Holder4444444444444444444444444444444444444", "pct": 4.2},
        {"owner": "Holder5555555555555555555555555555555555555", "pct": 3.8},
        {"owner": "Holder6666666666666666666666666666666666666", "pct": 3.1},
        {"owner": "Holder7777777777777777777777777777777777777", "pct": 2.6},
        {"owner": "Holder8888888888888888888888888888888888888", "pct": 2.1},
    ],
}
try:
    mi = P7.map_info(W_MINT)
    chk(mi["ok"] and mi["cluster_count"] == 1 and len(mi["edges"]) == 3 and mi["verdict_level"] == "danger",
        "Wave 7B #4: map_info builds cluster edges & flags high concentration", mi)
    mr = P7.format_map_report(mi)
    all_outputs.append(mr)
    chk("CLUSTER / WHALE WARNING" in mr and clean(mr), "Wave 7B #4: /map report formatted cleanly")
    p_map = os.path.join(PREVIEWS_DIR, "cluster_map_preview.png")
    P7C.render_cluster_map_card(mi, p_map)
    with Image.open(p_map) as im:
        chk(im.size == (1200, 675), "Wave 7B #4: Holder Cluster Map PNG renders at 1200x675", im.size)
finally:
    ST.rugcheck, ST.cached = orig_rc, orig_cached


# ==============================================================================
# 6. Wave 7B #10: Address Poisoning Check (/poison <public wallet>)
# ==============================================================================
# Unit test lookalike_match
W_USER = "7xKXtg2CW87d97TXJSDpbD5jBkheTqA83TZRuJosgAsU"
W_REAL = "9xQeWvG816bUx9EPjHmaT23yvVM2ZWbrrpZb9PusVFin"
W_FAKE = "9xQeFakeMiddle99999999999999999999999999VFin"  # matches first 4 + last 4 of W_REAL!
W_RAND = "22222222222222222222222222222222222222222222"

hit1, pre1, suf1 = P7.lookalike_match(W_FAKE, W_REAL)
chk(hit1 and pre1 == 4 and suf1 == 4, "Wave 7B #10: lookalike_match catches 4-char start + 4-char end spoof")
chk(not P7.lookalike_match(W_REAL, W_REAL)[0], "Wave 7B #10: lookalike_match ignores identical address")
chk(not P7.lookalike_match(W_RAND, W_REAL)[0], "Wave 7B #10: lookalike_match ignores unrelated address")

def _mock_poison_rpc(method, params, timeout=12, tries=2):
    if method == "getAccountInfo":
        return {"value": {"owner": "11111111111111111111111111111111", "data": ""}}, None
    if method == "getSignaturesForAddress":
        return [{"signature": "tx_real", "blockTime": 1766160000}, {"signature": "tx_dust", "blockTime": 1766160060}], None
    if method == "getTransaction":
        sig = params[0]
        if sig == "tx_real":
            return {"blockTime": 1766160000, "transaction": {"message": {"instructions": [
                {"parsed": {"type": "transfer", "info": {"source": W_USER, "destination": W_REAL, "lamports": 2_000_000_000}}}
            ]}}, "meta": {"innerInstructions": []}}, None
        if sig == "tx_dust":
            return {"blockTime": 1766160060, "transaction": {"message": {"instructions": [
                {"parsed": {"type": "transfer", "info": {"source": W_FAKE, "destination": W_USER, "lamports": 1000}}}
            ]}}, "meta": {"innerInstructions": []}}, None
    return None, "unexpected"

ST.rpc2 = _mock_poison_rpc
try:
    pi = P7.poison_info(W_USER)
    chk(pi["ok"] and len(pi["suspicious"]) == 1 and pi["suspicious"][0]["sender"] == W_FAKE,
        "Wave 7B #10: poison_info detects lookalike dust poisoning attack", pi)
    pr = P7.format_poison_report(pi)
    all_outputs.append(pr)
    chk("🚩 DANGER" in pr and W_FAKE in pr and "NEVER copy addresses" in pr and clean(pr),
        "Wave 7B #10: /poison DANGER report includes exact fake address + history warning")

    # Token mint pasted by mistake
    ST.rpc2 = lambda m, p, **k: ({"value": {"owner": "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA", "data": {"parsed": {"type": "mint"}}}}, None)
    pr_mint = P7.poison_reply(W_MINT)
    all_outputs.append(pr_mint)
    chk("token contract address" in pr_mint and clean(pr_mint), "Wave 7B #10: /poison politely redirects token mints to /scan")

    # Invalid address & empty usage
    chk("Read-only" in P7.poison_reply(""), "Wave 7B #10: /poison empty usage includes read-only notice")
    chk("Read-only" in P7.poison_reply("bad_addr"), "Wave 7B #10: /poison invalid address includes read-only notice")
finally:
    ST.rpc2 = orig_rpc2


# ==============================================================================
# 7. /help, /tools & Command Routing + Banned-Word Audit
# ==============================================================================
help_text = cfg["text"]["help"]
for cmd_tok in ("/fund", "/map", "/poison", "/caller", "/paper", "/link", "490,000+"):
    chk(cmd_tok in help_text, f"/help & /tools lists {cmd_tok}")

for cmd_name in ("fund", "map", "poison"):
    chk(features.handles(cmd_name), f"features.handles('/{cmd_name}') is True")

# Banned-word check across all generated outputs
chk(all(clean(x) for x in all_outputs), f"banned-word audit clean across all {len(all_outputs)} Phase 7A/7B outputs")

print(f"\n{passed}/{passed + failed} passed; FAILS: {failed}")
sys.exit(0 if failed == 0 else 1)
