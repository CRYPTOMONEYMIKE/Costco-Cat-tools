#!/usr/bin/env python3
"""Phase 6 comprehensive unit & integration tests (Costco Cat Telegram bot).

Covers:
  1. Multi-chain EVM /scan (unit + live Base $DGUY + live Solana $CCAT)
  2. Branded 1200x675 PNG Scan Cards (rendering, dimensions, banned-word sanitization, bot sendPhoto + fallback)
  3. Caller Track-Record (/caller <handle> normalization, local logs, dedupe, unknown handle, DM handler)
  4. Wallet Exposure & Token-Health Radar (/wallet v2 synthetic multi-bucket + top holdings + banned-word audit)

100% read-only; Telegram is mocked (DRY_RUN=1); zero live group messages ever sent.
"""
import os
import re
import sys
import tempfile
import shutil

os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from PIL import Image
import safety_tools as ST
import scan_card
import caller_history
import bot
import features
import watch_bot

BANNED = re.compile(r"(?i)\b(scam\w*|rug|rugs|rugged|rugpull\w*|fraud\w*|paid shill\w*|avoid\w*)\b")
CCAT = "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH"
DGUY = "0xe34356DCD3d7bb991248F322E4ec31B5d60Bc54e"

RESULTS = []


def chk(cond, name, extra=""):
    RESULTS.append((bool(cond), name))
    print(("PASS " if cond else "FAIL ") + name + (f" [{extra}]" if not cond and extra else ""))


def clean(txt):
    return not bool(BANNED.search(txt or ""))


# =====================================================================
# 1. Multi-chain EVM /scan (unit + live)
# =====================================================================
chk(bool(ST.EVM_ADDR.match(DGUY)), "EVM_ADDR matches 0x40-hex address")
chk(not ST.EVM_ADDR.match(CCAT), "EVM_ADDR rejects Solana base58 mint")

# Synthetic clean EVM token
clean_evm = {
    "addr": "0x" + "1" * 40,
    "chain": "evm",
    "chain_id": "base",
    "chain_label": "BASE",
    "dex": {
        "chain_id": "base", "symbol": "CLEAN", "name": "Clean Token", "quote_symbol": "USDC",
        "mc": 2_000_000, "liquidity_usd": 250_000, "volume_24h": 80_000, "pair_created_at": ST.now() - 86400 * 60,
    },
    "gp": {
        "is_open_source": "1", "is_proxy": "0", "is_mintable": "0", "is_honeypot": "0",
        "cannot_sell_all": "0", "buy_tax": "0", "sell_tax": "0", "hidden_owner": "0",
        "can_take_back_ownership": "0", "owner_address": "0x0000000000000000000000000000000000000000",
        "creator_percent": "0.01", "holder_count": "2500",
        "holders": [{"address": f"0x{i:040x}", "percent": "0.02", "is_locked": "0"} for i in range(1, 11)],
        "lp_holders": [{"address": "0x" + "9" * 40, "percent": "0.95", "is_locked": "1"}],
    },
    "elapsed": 0.4,
}
sc_clean = ST.evm_scan_score(clean_evm)
chk(sc_clean["total"] == 100, "evm_scan_score: clean EVM token scores 100/100", sc_clean["total"])

# Synthetic risky EVM token (honeypot, high tax, non-std quote, 0% LP lock, concentrated)
risky_evm = {
    "addr": "0x" + "2" * 40,
    "chain": "evm",
    "chain_id": "bsc",
    "chain_label": "BSC",
    "dex": {
        "chain_id": "bsc", "symbol": "RISKY", "name": "Risky Token", "quote_symbol": "WEIRD",
        "mc": 50_000, "liquidity_usd": 2_000, "volume_24h": 500, "pair_created_at": ST.now() - 3600,
    },
    "gp": {
        "is_open_source": "0", "is_proxy": "1", "is_mintable": "1", "is_honeypot": "1",
        "cannot_sell_all": "1", "buy_tax": "0.15", "sell_tax": "0.25", "hidden_owner": "1",
        "can_take_back_ownership": "1", "owner_address": "0x" + "a" * 40,
        "creator_percent": "0.35", "holder_count": "25",
        "holders": [{"address": "0x" + "b" * 40, "percent": "0.80", "is_locked": "0"}],
        "lp_holders": [{"address": "0x" + "c" * 40, "percent": "1.0", "is_locked": "0"}],
    },
    "elapsed": 0.5,
}
sc_risky = ST.evm_scan_score(risky_evm)
chk(sc_risky["total"] <= 20, "evm_scan_score: risky EVM token scores <=20/100", sc_risky["total"])
txt_risky = ST.format_evm_scan_report(risky_evm, scored=sc_risky)
chk(clean(txt_risky), "risky EVM report passes banned-word audit")
chk("Not financial advice. DYOR. Not affiliated with Costco." in txt_risky, "risky EVM report includes required disclaimer")
chk("WEIRD" in txt_risky, "risky EVM report flags non-standard quote token")

# Live Base $DGUY scan
txt_dguy, card_dguy = ST.scan_full(DGUY)
chk(card_dguy is not None and card_dguy["chain_label"] == "BASE", "live Base $DGUY scan_full returns BASE card payload")
chk("Safety Score:" in txt_dguy and "── Technical Breakdown ──" in txt_dguy, "live Base $DGUY report has score + technical breakdown")
chk("AMZN" in txt_dguy.upper(), "live Base $DGUY report flags AMZNc quote pair")
chk("LP locked shows 0%" in txt_dguy or "LP locked 0%" in txt_dguy, "live Base $DGUY report notes 0% LP lock")
chk(clean(txt_dguy), "live Base $DGUY report passes banned-word audit")
chk("Not financial advice. DYOR. Not affiliated with Costco." in txt_dguy, "live Base $DGUY report has required disclaimer")

# Live Solana $CCAT scan (backward compatibility)
txt_ccat, card_ccat = ST.scan_full(CCAT, features.resolve)
chk(card_ccat is not None and card_ccat["chain_label"] == "SOLANA", "live Solana $CCAT scan_full returns SOLANA card payload")
chk("100/100" in txt_ccat and "$CCAT" in txt_ccat, "live Solana $CCAT scan remains 100/100")
chk(clean(txt_ccat), "live Solana $CCAT report passes banned-word audit")

# Invalid CA
txt_bad, card_bad = ST.scan_full("not_a_real_address_at_all")
chk(card_bad is None and clean(txt_bad), "invalid CA returns helpful error and no card")


# =====================================================================
# 2. Branded 1200x675 PNG Scan Cards
# =====================================================================
prev_dir = "/workspace/costco_cat_tools/previews"
os.makedirs(prev_dir, exist_ok=True)
p_dguy = os.path.join(prev_dir, "scan_card_base_dguy.png")
p_ccat = os.path.join(prev_dir, "scan_card_solana_ccat.png")
scan_card.render_scan_card(card_dguy, p_dguy)
scan_card.render_scan_card(card_ccat, p_ccat)

for label, pth in (("Base $DGUY PNG", p_dguy), ("Solana $CCAT PNG", p_ccat)):
    chk(os.path.exists(pth) and os.path.getsize(pth) > 20_000, f"{label} exists and >20KB")
    with Image.open(pth) as im:
        chk(im.size == (1200, 675), f"{label} is exact 1200x675", im.size)

# Banned-word sanitization in scan_card._clean_text
san = scan_card._clean_text("Possible scam rugpull fraud avoid this!")
chk(clean(san), "scan_card._clean_text strips all banned words", san)

# Mocked bot delivery: features._run_tool("scan", ...) sends photo + fallback
orig_sp, orig_send = bot.send_photos, bot.send
sent_photos, sent_msgs = [], []
bot.send_photos = lambda imgs, why, caption=None, thread=None, reply_to=None, chat_id=None: (
    sent_photos.append((why, len(imgs), caption, reply_to, chat_id)) or {"ok": True}
)
bot.send = lambda text, why, reply_to=None, thread=None, chat_id=None, reply_markup=None: (
    sent_msgs.append((why, text, reply_to, chat_id)) or {"ok": True}
)
orig_sf = ST.scan_full
ST.scan_full = lambda arg, features_resolve=None, safety_lab_url=None: (txt_dguy, card_dguy)
try:
    features._run_tool("scan", DGUY, 9001)
    chk(len(sent_photos) == 1 and sent_photos[0][0].startswith("command:/scan"), "features /scan calls send_photos with PNG card")
    chk(len(sent_msgs) == 1 and sent_msgs[0][0] == "command:/scan", "features /scan follows with full text when >1024 chars")
    # Fallback when send_photos raises
    sent_photos.clear(); sent_msgs.clear()
    bot.send_photos = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom"))
    features._run_tool("scan", DGUY, 9002)
    chk(len(sent_msgs) == 1 and sent_msgs[0][0] == "command:/scan", "features /scan falls back cleanly to text-only on PNG error")
    # DM /scan via watch_bot.handle_private
    sent_photos.clear(); sent_msgs.clear()
    bot.send_photos = lambda imgs, why, caption=None, thread=None, reply_to=None, chat_id=None: (
        sent_photos.append((why, chat_id)) or {"ok": True}
    )
    dm_msg = {"message_id": 10, "date": int(ST.now()), "chat": {"id": 888111, "type": "private"},
              "from": {"id": 888111, "first_name": "Test"}, "text": f"/scan {DGUY}"}
    ok_dm = watch_bot.handle_private(bot, dm_msg)
    chk(ok_dm and len(sent_photos) == 1 and sent_photos[0][1] == 888111, "DM /scan sends PNG card to private chat_id")
finally:
    bot.send_photos, bot.send, ST.scan_full = orig_sp, orig_send, orig_sf


# =====================================================================
# 3. Caller Track-Record (/caller <handle>)
# =====================================================================
# K2 [M-1]: if neither the live caller datasets nor the bundled fixture exist, skip these 4 checks cleanly.
_caller_data_ok = all(os.path.exists(p) for p in (caller_history.REPEAT_CALLERS_PATH, caller_history.CALLER_SCORES_PATH)) or \
    os.path.isdir(os.path.join(HERE, "test_fixtures", "caller_dev_call11"))
if not _caller_data_ok:
    print("SKIP  /caller Dev_Call11 checks: caller datasets and bundled fixture not present")
else:
    chk(caller_history.normalize_handle("@Dev_Call11") == "Dev_Call11", "normalize_handle strips @")
    chk(caller_history.normalize_handle("https://x.com/Dev_Call11/status/123") == "Dev_Call11", "normalize_handle parses x.com URL")
    chk(caller_history.normalize_handle("!!!bad!!!") is None, "normalize_handle rejects invalid handle")

    # K2 [M-1]: the caller datasets live outside the release zip. When they are absent (standalone zip), use the
    # bundled Dev_Call11 fixture so these checks still run; on the box the full live datasets are used.
    _fx_dir = os.path.join(HERE, "test_fixtures", "caller_dev_call11")
    if not os.path.exists(caller_history.REPEAT_CALLERS_PATH) and os.path.exists(os.path.join(_fx_dir, "repeat_callers.json")):
        caller_history.REPEAT_CALLERS_PATH = os.path.join(_fx_dir, "repeat_callers.json")
        print("INFO  repeat_callers.json not present; using bundled Dev_Call11 fixture")
    if not os.path.exists(caller_history.CALLER_SCORES_PATH) and os.path.exists(os.path.join(_fx_dir, "caller_scores.json")):
        caller_history.CALLER_SCORES_PATH = os.path.join(_fx_dir, "caller_scores.json")
        print("INFO  caller_scores.json not present; using bundled Dev_Call11 fixture")
    info_dev = caller_history.lookup_caller("@dev_call11")
    chk(info_dev["ok"] and info_dev["has_records"], "lookup_caller finds Dev_Call11 case-insensitively")
    chk(info_dev["total_appearances"] == 3, "lookup_caller deduplicates Dev_Call11 across repeat_callers & caller_scores", info_dev["total_appearances"])
    rep_dev = ST.caller_reply("@Dev_Call11")
    chk("── Technical Breakdown ──" in rep_dev and "Not financial advice. DYOR. Not affiliated with Costco." in rep_dev, "caller_reply formats Dev_Call11 with breakdown & disclaimer")
    chk(clean(rep_dev), "caller_reply Dev_Call11 passes banned-word audit")

    rep_unk = ST.caller_reply("@NoSuchCaller99999")
    chk("No records found" in rep_unk and clean(rep_unk) and "Not financial advice. DYOR. Not affiliated with Costco." in rep_unk, "caller_reply unknown handle is neutral & never fabricates")

    # DM /caller via watch_bot.handle_private
    orig_send2 = bot.send
    dm_out = []
    bot.send = lambda text, why, reply_to=None, thread=None, chat_id=None, reply_markup=None: dm_out.append((why, text, chat_id)) or {"ok": True}
    try:
        dm_caller = {"message_id": 11, "date": int(ST.now()), "chat": {"id": 888222, "type": "private"},
                     "from": {"id": 888222, "first_name": "Test"}, "text": "/caller @Dev_Call11"}
        ok_c = watch_bot.handle_private(bot, dm_caller)
        chk(ok_c and len(dm_out) == 1 and dm_out[0][0] == "private:/caller" and "Dev_Call11" in dm_out[0][1], "DM /caller returns instant local track-record")
    finally:
        bot.send = orig_send2


    # =====================================================================
# 4. Wallet Exposure & Token-Health Radar (/wallet v2)
# =====================================================================
W = "11111111111111111111111111111111"
fake_accs = [
    {"pubkey": "A1", "account": {"lamports": 2039280, "data": {"parsed": {"info": {
        "mint": "MintLiquid1", "owner": W, "state": "initialized", "tokenAmount": {"amount": "100000000", "decimals": 6, "uiAmount": 100.0}}}}}},
    {"pubkey": "A2", "account": {"lamports": 2039280, "data": {"parsed": {"info": {
        "mint": "MintThin2", "owner": W, "state": "initialized", "tokenAmount": {"amount": "500000000", "decimals": 6, "uiAmount": 500.0}}}}}},
    {"pubkey": "A3", "account": {"lamports": 2039280, "data": {"parsed": {"info": {
        "mint": "MintDead3", "owner": W, "state": "initialized", "tokenAmount": {"amount": "999000000", "decimals": 6, "uiAmount": 999.0}}}}}},
    {"pubkey": "A4", "account": {"lamports": 2039280, "data": {"parsed": {"info": {
        "mint": "MintEmpty4", "owner": W, "state": "initialized", "tokenAmount": {"amount": "0", "decimals": 6, "uiAmount": 0.0}}}}}},
]
fake_dex = {
    "MintLiquid1": {"symbol": "GOOD", "name": "Good Coin", "price_usd": 1.5, "liquidity_usd": 85_000, "mc": 2_000_000, "volume_24h": 40_000},
    "MintThin2": {"symbol": "THIN", "name": "Thin Coin", "price_usd": 0.02, "liquidity_usd": 1_800, "mc": 15_000, "volume_24h": 300},
    "MintDead3": {"symbol": "DEAD", "name": "Collapsed Coin", "price_usd": 0.0, "liquidity_usd": 12, "mc": 100, "volume_24h": 0},
}
orig_ta, orig_rpc2, orig_jup, orig_dexb = ST._token_accounts, ST.rpc2, ST.jup_tokens_batch, ST.dex_tokens_batch
ST._token_accounts = lambda owner, program, deadline: ((fake_accs, None) if program == ST.TOKEN_CLASSIC else ([], None))
ST.rpc2 = lambda method, params, timeout=8, deadline=None, tries=3: (({"value": 2_500_000_000}, None) if method == "getBalance" else ({"value": None}, None))
ST.jup_tokens_batch = lambda mints: {}
ST.dex_tokens_batch = lambda mints: fake_dex
try:
    w_txt = ST.wallet_reply(W)
finally:
    ST._token_accounts, ST.rpc2, ST.jup_tokens_batch, ST.dex_tokens_batch = orig_ta, orig_rpc2, orig_jup, orig_dexb

chk("Token Health Radar (3 held): 1 active/liquid" in w_txt, "/wallet v2 counts 1 active/liquid token")
chk("1 thin liquidity" in w_txt and "1 collapsed/zero-liquidity" in w_txt, "/wallet v2 counts thin and collapsed/zero-liquidity tokens")
chk("$GOOD: ~$150" in w_txt and "$THIN: ~$10" in w_txt, "/wallet v2 shows Top Priced Holdings with USD estimates")
chk("NEVER connect your main wallet" in w_txt, "/wallet v2 preserves reclaim safety warning")
chk("Not financial advice. DYOR. Not affiliated with Costco." in w_txt, "/wallet v2 includes required disclaimer")
chk(clean(w_txt), "/wallet v2 passes banned-word audit")

fails = [n for ok, n in RESULTS if not ok]
print(f"\n{len(RESULTS) - len(fails)}/{len(RESULTS)} passed; FAILS: {len(fails)}")
if fails:
    print("Failed:", fails)
sys.exit(1 if fails else 0)
