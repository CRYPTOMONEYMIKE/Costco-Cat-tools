#!/usr/bin/env python3
"""Unit tests for Phase 9A Costco Cat tools:
1. /tx <signature or Solscan URL> — Plain-English Solana Transaction Explainer
2. /wrapped <public Solana wallet> — 2026 Wallet Wrapped + 1200x675 PNG Card
3. Bot wiring, cooldowns, /help & /tools registration
4. Telegram Mini App wrapper (Safety Lab + Escape Room)
"""
import json
import os
import sys
import tempfile
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import safety_tools as ST
import phase9a_tools as P9A
import phase9a_cards as C9A
import features as FT
import watch_bot as WB

PASS = 0
FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"PASS  {name}")
    else:
        FAIL += 1
        print(f"FAIL  {name}" + (f" -- {detail}" if detail else ""))


def check_clean(name, text):
    m = ST.BANNED.search(text or "")
    check(f"{name}: no banned words", m is None, f"matched {m.group(0)!r}" if m else "")


VALID_WALLET = "7xKXtg2CW87d97TXJSDpbD5jBkheTqA83TZRuJosgAsU"
MINT_CCAT = "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH"
MINT_USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
DELEGATE_ADDR = "9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM"
VALID_SIG = "5" * 88
VALID_SIG_2 = "4" * 88
VALID_SIG_3 = "3" * 88
VALID_SIG_4 = "2" * 88


def _clear_cache():
    try:
        if os.path.exists(ST.CACHE_PATH):
            os.remove(ST.CACHE_PATH)
    except OSError:
        pass


def _find_mini_app_dir():
    candidates = [
        os.path.join(os.path.dirname(HERE), "website-and-seo", "telegram-mini-app"),
        os.path.join(os.path.dirname(HERE), "telegram_mini_app"),
        os.path.join("/workspace/costco_cat_tools", "telegram_mini_app"),
    ]
    for c in candidates:
        if os.path.isdir(c):
            return c
    return None


def main():
    orig_cache = ST.CACHE_PATH
    td_cache = tempfile.TemporaryDirectory()
    ST.CACHE_PATH = os.path.join(td_cache.name, "test_p9a_cache.json")

    try:
        # ============================================================
        # 1. /tx — URL parsing, swaps, transfers, approvals, errors, 429
        # ============================================================
        check("tx extract raw sig", P9A.extract_tx_signature(VALID_SIG) == VALID_SIG)
        check("tx extract Solscan URL", P9A.extract_tx_signature(f"https://solscan.io/tx/{VALID_SIG}?cluster=mainnet") == VALID_SIG)
        check("tx extract SolanaFM URL", P9A.extract_tx_signature(f"https://solana.fm/tx/{VALID_SIG}") == VALID_SIG)
        check("tx extract Explorer URL", P9A.extract_tx_signature(f"https://explorer.solana.com/tx/{VALID_SIG}") == VALID_SIG)
        check("tx reject invalid sig", P9A.extract_tx_signature("not-a-sig") is None)
        check("tx reject short token CA", P9A.extract_tx_signature(VALID_WALLET) is None)

        bad_tx = P9A.tx_reply("bad-sig")
        check("tx invalid input returns usage", "/tx <signature or Solscan URL>" in bad_tx and "🟢" not in bad_tx)
        check_clean("tx invalid", bad_tx)

        # Missing / not found tx -> yellow, not cached
        _clear_cache()
        with mock.patch.object(ST, "rpc2", return_value=(None, None)):
            nf = P9A.tx_info(VALID_SIG)
            check("tx not found ok:False", nf["ok"] is False and nf["status"] == "not_found")
            check("tx not found not cached", f"p9a_tx:{VALID_SIG}" not in ST._cache_load())
            nf_txt = P9A.format_tx_report(nf)
            check("tx not found yellow badge no green", "🟡" in nf_txt and "🟢" not in nf_txt)
            check_clean("tx not found", nf_txt)

        # RPC 429 rate-limited -> yellow, not cached
        _clear_cache()
        with mock.patch.object(ST, "rpc2", return_value=(None, "HTTP 429 (rate limited)")):
            rl = P9A.tx_info(VALID_SIG)
            check("tx 429 ok:False & rate_limited", rl["ok"] is False and rl["rate_limited"] is True)
            check("tx 429 not cached", f"p9a_tx:{VALID_SIG}" not in ST._cache_load())
            rl_txt = P9A.format_tx_report(rl)
            check("tx 429 yellow badge no green", "🟡" in rl_txt and "🟢" not in rl_txt and "429" in rl_txt)
            check_clean("tx 429", rl_txt)

        # Success DEX swap (SOL -> $CCAT via Jupiter)
        _clear_cache()
        swap_tx = {
            "slot": 310000123,
            "blockTime": 1766180000,
            "transaction": {
                "message": {
                    "accountKeys": [
                        {"pubkey": VALID_WALLET, "signer": True, "writable": True},
                        {"pubkey": "JUP6LkbZbjS1jKKwapdHNy74zcZ3tLUZoi5QNyVTaV4", "signer": False, "writable": False},
                    ],
                    "instructions": [],
                }
            },
            "meta": {
                "err": None,
                "fee": 5000,
                "preBalances": [2_000_000_000, 1_000_000],
                "postBalances": [1_499_995_000, 1_000_000],
                "preTokenBalances": [
                    {"owner": VALID_WALLET, "mint": MINT_CCAT, "uiTokenAmount": {"uiAmount": 1000.0}}
                ],
                "postTokenBalances": [
                    {"owner": VALID_WALLET, "mint": MINT_CCAT, "uiTokenAmount": {"uiAmount": 25000.0}}
                ],
                "innerInstructions": [],
            },
        }
        with mock.patch.object(ST, "rpc2", return_value=(swap_tx, None)):
            sw_txt = P9A.tx_reply(f"https://solscan.io/tx/{VALID_SIG}")
            check("tx swap verdict green", "🟢" in sw_txt and "TOKEN SWAP" in sw_txt)
            check("tx swap detects Jupiter", "Jupiter" in sw_txt)
            check("tx swap in->out summary", "SOL → 2.4e+04 $CCAT" in sw_txt or "→" in sw_txt and "$CCAT" in sw_txt)
            check("tx swap has Plain English + Technical", "Plain English" in sw_txt and "Technical Details" in sw_txt)
            check("tx swap cached", f"p9a_tx:{VALID_SIG}" in ST._cache_load())
            check_clean("tx swap", sw_txt)

        # Approval / delegate warning (approveChecked + setAuthority inside innerInstructions)
        _clear_cache()
        approval_tx = {
            "slot": 310000456,
            "blockTime": 1766180500,
            "transaction": {
                "message": {
                    "accountKeys": [{"pubkey": VALID_WALLET, "signer": True, "writable": True}],
                    "instructions": [
                        {
                            "parsed": {
                                "type": "approveChecked",
                                "info": {
                                    "delegate": DELEGATE_ADDR,
                                    "mint": MINT_USDC,
                                    "tokenAmount": {"uiAmountString": "5000"},
                                },
                            }
                        }
                    ],
                }
            },
            "meta": {
                "err": None,
                "fee": 5000,
                "preBalances": [1_000_000_000],
                "postBalances": [999_995_000],
                "preTokenBalances": [],
                "postTokenBalances": [],
                "innerInstructions": [
                    {
                        "instructions": [
                            {
                                "parsed": {
                                    "type": "setAuthority",
                                    "info": {
                                        "authorityType": "accountOwner",
                                        "newAuthority": DELEGATE_ADDR,
                                    },
                                }
                            }
                        ]
                    }
                ],
            },
        }
        with mock.patch.object(ST, "rpc2", return_value=(approval_tx, None)):
            ap_txt = P9A.tx_reply(VALID_SIG_2)
            check("tx approval red badge never green", "🔴" in ap_txt and "🟢" not in ap_txt)
            check("tx approval warning text", "delegate" in ap_txt.lower() and "authority" in ap_txt.lower())
            check_clean("tx approval", ap_txt)

        # Failed tx: slippage exceeded (Custom 6001) + other error decoders
        _clear_cache()
        failed_tx = {
            "slot": 310000789,
            "blockTime": 1766180900,
            "transaction": {
                "message": {
                    "accountKeys": [{"pubkey": VALID_WALLET, "signer": True, "writable": True}],
                    "instructions": [],
                }
            },
            "meta": {
                "err": {"InstructionError": [2, {"Custom": 6001}]},
                "fee": 10000,
                "preBalances": [1_000_000_000],
                "postBalances": [999_990_000],
                "preTokenBalances": [],
                "postTokenBalances": [],
                "logMessages": ["Program JUP6... failed: SlippageToleranceExceeded"],
            },
        }
        with mock.patch.object(ST, "rpc2", return_value=(failed_tx, None)):
            fl_txt = P9A.tx_reply(VALID_SIG_3)
            check("tx failed red badge no green", "🔴" in fl_txt and "🟢" not in fl_txt and "FAILED TRANSACTION" in fl_txt)
            check("tx failed decodes slippage", "slippage" in fl_txt.lower())
            check("tx failed shows tech code", "Custom(6001)" in fl_txt)
            check_clean("tx failed", fl_txt)

        r_insuff, t_insuff = P9A.decode_tx_error({"InstructionError": [0, "InsufficientFunds"]})
        check("decode InsufficientFunds", "insufficient" in r_insuff.lower() and "InsufficientFunds" in t_insuff)
        r_inuse, _ = P9A.decode_tx_error("AccountInUse")
        check("decode AccountInUse", "locked" in r_inuse.lower() or "in use" in r_inuse.lower())
        r_cust, t_cust = P9A.decode_tx_error({"InstructionError": [1, {"Custom": 9999}]})
        check("decode unknown custom error", "9999" in r_cust and "Custom(9999)" in t_cust)

        # Account closure + rent reclaimed
        _clear_cache()
        close_tx = {
            "slot": 310000900,
            "blockTime": 1766181200,
            "transaction": {
                "message": {
                    "accountKeys": [{"pubkey": VALID_WALLET, "signer": True, "writable": True}],
                    "instructions": [
                        {"parsed": {"type": "closeAccount", "info": {"destination": VALID_WALLET}}},
                        {"parsed": {"type": "closeAccount", "info": {"destination": VALID_WALLET}}},
                    ],
                }
            },
            "meta": {
                "err": None,
                "fee": 5000,
                "preBalances": [1_000_000_000],
                "postBalances": [1_004_073_560],
                "preTokenBalances": [],
                "postTokenBalances": [],
            },
        }
        with mock.patch.object(ST, "rpc2", return_value=(close_tx, None)):
            cl_txt = P9A.tx_reply(VALID_SIG_4)
            check("tx closure detects reclaimed rent", "Closed 2" in cl_txt and "reclaimed" in cl_txt.lower())
            check_clean("tx closure", cl_txt)

        # ============================================================
        # 2. /wrapped — Clean, Cluttered/Delegates, Partial RPC, Rejects, PNG
        # ============================================================
        r_emp, p_emp = P9A.wrapped_full("")
        check("wrapped empty usage", "/wrapped <public Solana wallet>" in r_emp and p_emp is None)
        check_clean("wrapped empty", r_emp)

        r_bad, p_bad = P9A.wrapped_full("not-a-valid-address")
        check("wrapped invalid addr rejected", p_bad is None and "valid public Solana wallet" in r_bad)
        check_clean("wrapped invalid", r_bad)

        r_seed, p_seed = P9A.wrapped_full("apple banana cherry dog elephant fox grape hat igloo jam kite lemon")
        check("wrapped seed phrase blocked", p_seed is None and "NEVER paste a seed phrase" in r_seed)
        check_clean("wrapped seed", r_seed)

        # Reject token mint CA
        _clear_cache()
        def fake_mint_rpc(method, params, **kw):
            if method == "getAccountInfo":
                return ({"value": {"owner": P9A.TOKEN_CLASSIC, "executable": False, "data": {"parsed": {"type": "mint"}}}}, None)
            return (None, "should not call")

        with mock.patch.object(ST, "rpc2", side_effect=fake_mint_rpc):
            r_mint, p_mint = P9A.wrapped_full(MINT_CCAT)
            check("wrapped rejects token CA mint", p_mint is None and "token contract address" in r_mint and "/scan" in r_mint)
            check_clean("wrapped mint reject", r_mint)

        # Clean wallet -> Grade A + PNG card
        _clear_cache()
        def fake_clean_wallet(method, params, **kw):
            if method == "getAccountInfo":
                return ({"value": {"owner": "11111111111111111111111111111111", "executable": False}}, None)
            if method == "getBalance":
                return ({"value": 12_500_000_000}, None)
            if method == "getTokenAccountsByOwner":
                prog = params[1]["programId"]
                if prog == P9A.TOKEN_CLASSIC:
                    return ({"value": [
                        {"account": {"lamports": 2039280, "data": {"parsed": {"info": {"mint": MINT_CCAT, "tokenAmount": {"uiAmount": 50000.0, "decimals": 6}}}}}},
                        {"account": {"lamports": 2039280, "data": {"parsed": {"info": {"mint": MINT_USDC, "tokenAmount": {"uiAmount": 0.0, "decimals": 6}}}}}},
                    ]}, None)
                return ({"value": []}, None)
            if method == "getSignaturesForAddress":
                return ([{"signature": "a"*88, "err": None, "blockTime": 1765000000}, {"signature": "b"*88, "err": None, "blockTime": 1766180000}], None)
            return (None, "unknown")

        with mock.patch.object(ST, "rpc2", side_effect=fake_clean_wallet):
            wr_txt, wr_info = P9A.wrapped_full(VALID_WALLET)
            check("wrapped clean wallet ok", wr_info is not None and wr_info["ok"] is True)
            check("wrapped clean wallet Grade A", wr_info["grade"] == "A" and "🟢" in wr_txt)
            check("wrapped clean wallet metrics", wr_info["active_tokens"] == 1 and wr_info["empty_accounts"] == 1 and wr_info["delegate_count"] == 0)
            check("wrapped clean wallet locked rent", abs(wr_info["locked_rent_sol"] - 0.00204) < 0.0001)
            check("wrapped clean wallet cached", f"p9a_wrapped:{VALID_WALLET}" in ST._cache_load())
            check_clean("wrapped clean", wr_txt)

            with tempfile.TemporaryDirectory() as td_png:
                out_png = os.path.join(td_png, "wrapped_a.png")
                C9A.render_wrapped_card(wr_info, out_png)
                check("wrapped Grade A PNG created", os.path.exists(out_png) and os.path.getsize(out_png) > 10000)
                from PIL import Image
                with Image.open(out_png) as im:
                    check("wrapped PNG 1200x675", im.size == (1200, 675), f"got {im.size}")

        # Wallet with delegates + empty accounts + dust -> Needs Cleanup
        _clear_cache()
        def fake_messy_wallet(method, params, **kw):
            if method == "getAccountInfo":
                return ({"value": {"owner": "11111111111111111111111111111111", "executable": False}}, None)
            if method == "getBalance":
                return ({"value": 500_000_000}, None)
            if method == "getTokenAccountsByOwner":
                prog = params[1]["programId"]
                if prog == P9A.TOKEN_CLASSIC:
                    vals = [
                        {"account": {"lamports": 2039280, "data": {"parsed": {"info": {"mint": MINT_USDC, "delegate": DELEGATE_ADDR, "delegatedAmount": {"uiAmountString": "1000"}, "tokenAmount": {"uiAmount": 250.0, "decimals": 6}}}}}},
                        {"account": {"lamports": 2039280, "data": {"parsed": {"info": {"mint": MINT_CCAT, "delegate": DELEGATE_ADDR, "delegatedAmount": {"uiAmountString": "500"}, "tokenAmount": {"uiAmount": 0.00001, "decimals": 6}}}}}},
                    ]
                    for _ in range(6):
                        vals.append({"account": {"lamports": 2039280, "data": {"parsed": {"info": {"mint": MINT_CCAT, "tokenAmount": {"uiAmount": 0.0, "decimals": 6}}}}}})
                    return ({"value": vals}, None)
                return ({"value": []}, None)
            if method == "getSignaturesForAddress":
                return ([{"signature": f"{i}"*88, "err": None, "blockTime": 1766000000 + i * 100} for i in range(100)], None)
            return (None, "unknown")

        with mock.patch.object(ST, "rpc2", side_effect=fake_messy_wallet):
            wm_txt, wm_info = P9A.wrapped_full(VALID_WALLET)
            check("wrapped messy wallet Needs Cleanup", wm_info["grade"] == "Needs Cleanup" and "🔴" in wm_txt and "🟢" not in wm_txt)
            check("wrapped messy delegates & dust", wm_info["delegate_count"] == 2 and wm_info["spam_dust_count"] == 1 and wm_info["empty_accounts"] == 6)
            check("wrapped messy honest 100-tx cap note", wm_info["tx_capped"] is True and "last 100 transactions" in wm_txt)
            check("wrapped messy reclaim safety tip", "free SOL reclaim" in wm_txt)
            check_clean("wrapped messy", wm_txt)

            with tempfile.TemporaryDirectory() as td_png:
                out_png = os.path.join(td_png, "wrapped_cleanup.png")
                C9A.render_wrapped_card(wm_info, out_png)
                check("wrapped Cleanup PNG created", os.path.exists(out_png) and os.path.getsize(out_png) > 10000)

        # Partial RPC (rate limited on getSignaturesForAddress) -> NEVER Grade A, NEVER green, NOT cached!
        _clear_cache()
        def fake_partial_wallet(method, params, **kw):
            if method == "getAccountInfo":
                return ({"value": {"owner": "11111111111111111111111111111111", "executable": False}}, None)
            if method == "getBalance":
                return ({"value": 5_000_000_000}, None)
            if method == "getTokenAccountsByOwner":
                return ({"value": []}, None)
            if method == "getSignaturesForAddress":
                return (None, "HTTP 429 (rate limited)")
            return (None, "unknown")

        with mock.patch.object(ST, "rpc2", side_effect=fake_partial_wallet):
            wp_txt, wp_info = P9A.wrapped_full(VALID_WALLET)
            check("wrapped partial RPC flag set", wp_info is not None and wp_info["partial_rpc"] is True)
            check("wrapped partial RPC NEVER Grade A", wp_info["grade"] != "A" and "🟢" not in wp_txt and "🟡" in wp_txt)
            check("wrapped partial RPC NOT cached", f"p9a_wrapped:{VALID_WALLET}" not in ST._cache_load())
            check_clean("wrapped partial", wp_txt)

        # All RPC failed -> ok:False, payload None
        _clear_cache()
        with mock.patch.object(ST, "rpc2", return_value=(None, "HTTP 429 (rate limited)")):
            wf_txt, wf_info = P9A.wrapped_full(VALID_WALLET)
            check("wrapped total RPC fail returns None payload", wf_info is None and "🟡" in wf_txt and "🟢" not in wf_txt)
            check_clean("wrapped total fail", wf_txt)

        # ============================================================
        # 3. Bot wiring, cooldowns, /help & /tools registration
        # ============================================================
        check("features.NET_CMDS has wrapped & tx", "wrapped" in FT.NET_CMDS and "tx" in FT.NET_CMDS)
        check("features.TOOL_CMDS has wrapped & tx", "wrapped" in FT.TOOL_CMDS and "tx" in FT.TOOL_CMDS)
        FT._tool_cool.clear()
        check("wrapped 20s cooldown first call ok", FT._tool_rate("wrapped", 999111) is True)
        check("wrapped 20s cooldown second call blocked", FT._tool_rate("wrapped", 999111) is False)
        check("tx 20s cooldown first call ok", FT._tool_rate("tx", 999111) is True)
        check("tx 20s cooldown second call blocked", FT._tool_rate("tx", 999111) is False)

        cfg = json.load(open(os.path.join(HERE, "config.json")))
        help_txt = next((v.get("help") for v in cfg.values() if isinstance(v, dict) and "help" in v), "")
        check("config.json /help includes /wrapped & /tx", "/wrapped" in help_txt and "/tx" in help_txt)
        check("watch_bot.USAGE includes /wrapped & /tx", "/wrapped" in WB.USAGE and "/tx" in WB.USAGE)
        check("safety_tools.tx_reply routes to phase9a_tools", "Plain-English Solana Transaction Explainer" in ST.tx_reply(""))
        check("safety_tools.wrapped_reply routes to phase9a_tools", "2026 Wallet Wrapped" in ST.wrapped_reply(""))

        # ============================================================
        # 4. Telegram Mini App wrapper checks
        # ============================================================
        ma_dir = _find_mini_app_dir()
        # K2 [M-1]: the mini-app lives outside the release zip; when it is absent, skip cleanly instead of failing.
        if ma_dir is None:
            print("SKIP  telegram_mini_app not present (external repo, not bundled) - mini-app checks skipped")
        else:
            check("telegram_mini_app directory present", ma_dir is not None)
        if ma_dir:
            idx_p = os.path.join(ma_dir, "index.html")
            man_p = os.path.join(ma_dir, "manifest.json")
            rd_p = os.path.join(ma_dir, "README.md")
            wg_p = os.path.join(ma_dir, "bot_wiring_guide.md")
            check("mini app all 4 files exist", all(os.path.exists(p) for p in (idx_p, man_p, rd_p, wg_p)))
            html = open(idx_p, encoding="utf-8").read()
            check("mini app loads telegram-web-app.js", "https://telegram.org/js/telegram-web-app.js" in html)
            check("mini app calls ready() & expand()", "tg.ready()" in html and "tg.expand()" in html)
            check("mini app has SAFETY_LAB_URL placeholder & fallback", "SAFETY_LAB_URL" in html and "https://costcocat.com" in html)
            check_clean("mini app index.html", html)
            man = json.load(open(man_p, encoding="utf-8"))
            check("mini app manifest valid & read_only", man.get("read_only") is True and man.get("wallet_connect_required") is False)
            check("mini app manifest has project id & SAFETY_LAB_URL", man.get("safety_lab_project_id") == "bc-171a423c-d12b-5fb4-b328-f30d99cd2e20" and "SAFETY_LAB_URL" in man)

    finally:
        try:
            run_k2_regressions()
        except Exception as e:
            check("K2 regression block ran without crash", False, f"{type(e).__name__}: {e}")
        ST.CACHE_PATH = orig_cache
        td_cache.cleanup()

    total = PASS + FAIL
    print(f"\nPhase 9A tests: {PASS}/{total} passed  FAILS: {FAIL}")
    sys.exit(1 if FAIL else 0)


# ======================================================================
# Kepler #2 review regression tests (Phase 9A patch, Dec 19 2026)
# ======================================================================
def _b58encode(b):
    alpha = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
    n = int.from_bytes(b, "big")
    s = ""
    while n:
        n, r = divmod(n, 58)
        s = alpha[r] + s
    pad = len(b) - len(b.lstrip(b"\x00"))
    return "1" * pad + s


def run_k2_regressions():
    SEED = "abandon ability able about above absent absorb abstract absurd abuse access accident"
    PRIVKEY = _b58encode(bytes(range(64)))          # 64-byte base58 => looks like a Solana private key
    HEXKEY = "a1" * 32
    JSONKEY = "[" + ",".join(str(i) for i in range(64)) + "]"

    # ---------------- H1 ----------------
    check("K2 H1 privkey fixture is 64 bytes", len(ST.b58decode(PRIVKEY)) == 64 and 86 <= len(PRIVKEY) <= 90)
    for label, secret in (("space seed", SEED), ("comma seed", SEED.replace(" ", ", ")), ("base58 privkey", PRIVKEY),
                          ("hex key", HEXKEY), ("json byte array", JSONKEY), ("0x hex key", "0x" + "b2" * 64)):
        txt, payload = P9A.wrapped_full(secret)
        check(f"K2 H1 /wrapped {label} -> Stop warning, no payload", payload is None and "Stop!" in txt and secret[:20] not in txt, txt[:160])
        check_clean(f"K2 H1 /wrapped {label}", txt)
    check("K2 H1 /wrapped normal wallet not flagged secret", not P9A.looks_like_secret(VALID_WALLET, context="wrapped"))
    check("K2 H1 /tx valid signature NOT treated as private key", not P9A.looks_like_secret(VALID_SIG, context="tx"))
    for label, secret in (("seed", SEED), ("hex key", HEXKEY), ("json byte array", JSONKEY)):
        t = P9A.tx_reply(secret)
        check(f"K2 H1 /tx {label} -> Stop warning", "Stop!" in t)
    try:
        import bot as BOT
        import tempfile as _tf
        with _tf.TemporaryDirectory() as td:
            old = BOT.RECENT_PATH
            BOT.RECENT_PATH = os.path.join(td, "recent.jsonl")
            try:
                msgs = ["/wrapped " + SEED, "/wrapped " + PRIVKEY, "/wrapped " + JSONKEY, SEED, HEXKEY,
                        "/wrapped@CostcoBot " + SEED.replace(" ", ",")]
                for i, t in enumerate(msgs):
                    BOT.record_recent({"message_id": i, "chat": {"id": 1}, "from": {"id": 5, "first_name": "x"}, "text": t}, False, None)
                BOT.record_recent({"message_id": 99, "chat": {"id": 1}, "from": {"id": 5, "first_name": "x"}, "text": "/tx " + VALID_SIG}, False, "command")
                BOT.record_recent({"message_id": 98, "chat": {"id": 1}, "from": {"id": 5, "first_name": "x"}, "text": "gm cats, wagmi fam"}, False, None)
                blob = open(BOT.RECENT_PATH, encoding="utf-8").read()
            finally:
                BOT.RECENT_PATH = old
        for frag in (SEED, PRIVKEY, JSONKEY, HEXKEY):
            check(f"K2 H1 recent.jsonl does not store secret {frag[:12]}...", frag not in blob)
        check("K2 H1 recent.jsonl redaction marker present", "[redacted potential secret]" in blob)
        check("K2 H1 recent.jsonl keeps /tx signature", "/tx " + VALID_SIG in blob)
        check("K2 H1 recent.jsonl keeps normal chat", "gm cats, wagmi fam" in blob)
    except Exception as e:
        check("K2 H1 bot.record_recent import/run", False, f"{type(e).__name__}: {e}")

    # ---------------- H2 ----------------
    def base_tx(ixs, inner=None, succeeded=True):
        return {
            "slot": 1, "blockTime": 1797700000,
            "transaction": {"message": {"accountKeys": [{"pubkey": VALID_WALLET, "signer": True, "writable": True}], "instructions": ixs}},
            "meta": {"err": None if succeeded else {"InstructionError": [0, {"Custom": 1}]}, "fee": 5000,
                     "preBalances": [1_000_000_000], "postBalances": [999_995_000],
                     "preTokenBalances": [], "postTokenBalances": [],
                     "innerInstructions": [{"instructions": inner}] if inner else [], "logMessages": []},
        }

    def tx_with(tx, sig):
        _clear_cache()
        with mock.patch.object(ST, "rpc2", return_value=(tx, None)):
            info = P9A.tx_info(sig)
        return info, P9A.format_tx_report(info)

    sys_assign_parsed = {"programId": P9A.SYSTEM_PROGRAM, "parsed": {"type": "assign", "info": {"account": VALID_WALLET, "owner": DELEGATE_ADDR}}}
    info, t = tx_with(base_tx([sys_assign_parsed]), "6" * 88)
    check("K2 H2 parsed SystemProgram.assign -> red, never green", info["badge"] == "🔴" and "🟢" not in t and len(info["auth_changes"]) == 1, t[:200])
    check_clean("K2 H2 assign", t)

    assign_unparsed = {"programId": P9A.SYSTEM_PROGRAM, "accounts": [VALID_WALLET], "data": _b58encode((1).to_bytes(4, "little") + b"\x00" * 32)}
    info, t = tx_with(base_tx([assign_unparsed]), "7" * 88)
    check("K2 H2 unparsed SystemProgram.assign decoded -> red", info["badge"] == "🔴" and "🟢" not in t, t[:200])

    aws_unparsed = {"programId": P9A.SYSTEM_PROGRAM, "accounts": [VALID_WALLET], "data": _b58encode((10).to_bytes(4, "little") + b"\x00" * 8)}
    info, t = tx_with(base_tx([], inner=[aws_unparsed]), "8" * 88)
    check("K2 H2 unparsed inner assignWithSeed decoded -> red", info["badge"] == "🔴" and "🟢" not in t, t[:200])

    approve_unparsed = {"programId": P9A.TOKEN_CLASSIC, "accounts": [], "data": _b58encode(bytes([4]) + (5).to_bytes(8, "little"))}
    info, t = tx_with(base_tx([approve_unparsed]), "9" * 88)
    check("K2 H2 unparsed SPL Approve decoded -> red", info["badge"] == "🔴" and "🟢" not in t, t[:200])

    setauth_unparsed = {"programId": P9A.TOKEN_2022, "accounts": [], "data": _b58encode(bytes([6, 2, 1]) + b"\x01" * 32)}
    info, t = tx_with(base_tx([setauth_unparsed]), "A" * 87)
    check("K2 H2 unparsed Token-2022 SetAuthority decoded -> red", info["badge"] == "🔴" and "🟢" not in t, t[:200])

    appc_unparsed = {"programId": P9A.TOKEN_CLASSIC, "accounts": [], "data": _b58encode(bytes([13]) + b"\x00" * 9)}
    info, t = tx_with(base_tx([appc_unparsed]), "B" * 87)
    check("K2 H2 unparsed SPL ApproveChecked decoded -> red", info["badge"] == "🔴" and "🟢" not in t, t[:200])

    perm_unparsed = {"programId": P9A.TOKEN_2022, "accounts": [], "data": _b58encode(bytes([35]) + b"\x01" * 32)}
    info, t = tx_with(base_tx([perm_unparsed]), "C" * 87)
    check("K2 H2 unparsed Token-2022 InitializePermanentDelegate -> red", info["badge"] == "🔴" and "🟢" not in t, t[:200])

    other_unparsed = {"programId": P9A.TOKEN_CLASSIC, "accounts": [], "data": _b58encode(bytes([17]))}
    info, t = tx_with(base_tx([other_unparsed]), "D" * 87)
    check("K2 H2 other unparsed SPL ix -> yellow UNPARSED, never green", info["badge"] == "🟡" and "UNPARSED INSTRUCTION" in t and "🟢" not in t, t[:200])
    check_clean("K2 H2 unparsed yellow", t)

    # ---------------- H3 ----------------
    def partial_acc_rpc(method, params, **kw):
        if method == "getAccountInfo":
            return (None, "HTTP 429 (rate limited)")
        if method == "getBalance":
            return ({"value": 3_000_000_000}, None)
        if method == "getTokenAccountsByOwner":
            return ({"value": []}, None)
        if method == "getSignaturesForAddress":
            return ([], None)
        return (None, "unknown")

    _clear_cache()
    with mock.patch.object(ST, "rpc2", side_effect=partial_acc_rpc):
        t, info = P9A.wrapped_full(MINT_CCAT)
        check("K2 H3 getAccountInfo 429 -> partial_rpc True", info is not None and info["partial_rpc"] is True and info["acc_ok"] is False)
        check("K2 H3 getAccountInfo 429 -> never Grade A / green", info is not None and info["grade"] != "A" and "🟢" not in t, t[:200])
        check("K2 H3 getAccountInfo 429 -> not cached", f"p9a_wrapped:{MINT_CCAT}" not in ST._cache_load())
        check("K2 H3 account-type error recorded", info is not None and any("account type" in e for e in info["rpc_errors"]))

    def bad_value_rpc(method, params, **kw):
        if method == "getTokenAccountsByOwner" and params[1]["programId"] == P9A.TOKEN_CLASSIC:
            return ({"value": None}, None)
        return partial_acc_rpc(method, params, **kw) if method != "getAccountInfo" else ({"value": None}, None)

    _clear_cache()
    with mock.patch.object(ST, "rpc2", side_effect=bad_value_rpc):
        t, info = P9A.wrapped_full(VALID_WALLET)
        check("K2 H3 SPL value not a list -> partial, never A", info is not None and info["partial_rpc"] and info["grade"] != "A")

    # ---------------- H4 ----------------
    check("K2 H4 uiAmount null falls back to uiAmountString", P9A._parse_ui_amount({"uiAmount": None, "uiAmountString": "123.45", "amount": "1", "decimals": 6}) == 123.45)
    check("K2 H4 uiAmount null + no string falls back to raw amount", abs(P9A._parse_ui_amount({"uiAmount": None, "amount": "2500000", "decimals": 6}) - 2.5) < 1e-9)
    check("K2 H4 normal uiAmount still works", P9A._parse_ui_amount({"uiAmount": 7.0}) == 7.0)

    def null_amt_wallet(method, params, **kw):
        if method == "getAccountInfo":
            return ({"value": None}, None)
        if method == "getBalance":
            return ({"value": 1_000_000_000}, None)
        if method == "getTokenAccountsByOwner":
            if params[1]["programId"] == P9A.TOKEN_CLASSIC:
                return ({"value": [{"account": {"lamports": 2039280, "data": {"parsed": {"info": {"mint": MINT_CCAT, "tokenAmount": {"uiAmount": None, "uiAmountString": "42000", "amount": "42000000000", "decimals": 6}}}}}}]}, None)
            return ({"value": []}, None)
        if method == "getSignaturesForAddress":
            return ([], None)
        return (None, "unknown")

    _clear_cache()
    with mock.patch.object(ST, "rpc2", side_effect=null_amt_wallet):
        t, info = P9A.wrapped_full(VALID_WALLET)
        check("K2 H4 /wrapped counts uiAmount:null token as active", info is not None and info["active_tokens"] == 1 and info["empty_accounts"] == 0, str(info and (info.get("active_tokens"), info.get("empty_accounts"))))

    null_tx = base_tx([])
    null_tx["meta"]["preTokenBalances"] = [{"owner": VALID_WALLET, "mint": MINT_CCAT, "uiTokenAmount": {"uiAmount": None, "uiAmountString": "10", "amount": "10000000", "decimals": 6}}]
    null_tx["meta"]["postTokenBalances"] = [{"owner": VALID_WALLET, "mint": MINT_CCAT, "uiTokenAmount": {"uiAmount": None, "uiAmountString": "35", "amount": "35000000", "decimals": 6}}]
    info, t = tx_with(null_tx, "E" * 87)
    check("K2 H4 /tx sees token move when uiAmount is null", any(abs(m["delta"] - 25) < 1e-9 for m in info["tok_moves"]), str(info["tok_moves"]))

    # ---------------- M1 ----------------
    fsrc = open(os.path.join(HERE, "features.py"), encoding="utf-8").read()
    check("K2 M1 /wrapped in Contract Scans outside-topic redirect tuple", ('"report", "wrapped") and _outside_scans' in fsrc or '"report", "wrapped", "evm") and _outside_scans' in fsrc or '"report", "wrapped", "evm", "presign", "drain") and _outside_scans' in fsrc or '"report", "wrapped", "evm", "presign", "drain", "admincheck", "scamcheck", "sendcheck", "sweeper", "approvals") and _outside_scans' in fsrc or '"report", "wrapped", "evm", "presign", "drain", "admincheck", "scamcheck", "sendcheck", "sweeper", "approvals", "nftcheck") and _outside_scans' in fsrc or '"report", "wrapped", "evm", "presign", "drain", "admincheck", "scamcheck", "sendcheck", "sweeper", "approvals", "nftcheck", "meet") and _outside_scans' in fsrc or '"report", "wrapped", "evm", "presign", "drain", "admincheck", "scamcheck", "sendcheck", "sweeper", "approvals", "nftcheck", "meet", "repocheck", "locks", "hlwallet", "copytrap", "polycheck") and _outside_scans' in fsrc or '"hlwallet", "copytrap", "polycheck", "airdrop", "bridge") and _outside_scans' in fsrc))
    check("K2 M1 /wrapped in arg[:400] truncation tuple", '"report", "wrapped"): arg = arg[:400]' in fsrc)
    wsrc = open(os.path.join(HERE, "watch_bot.py"), encoding="utf-8").read()
    i_handler = wsrc.find('if cmd in ("wrapped", "walletstory", "tx",')
    seg = wsrc[i_handler:i_handler + 480]   # Phase 11B/11C: tuple grew by presign/drain
    check("K2 M1 DM 20s cooldown lives in wrapped/tx handler", i_handler > 0 and '20 if cmd in ("wrapped", "tx") else 5' in seg)
    i_wr = wsrc.find('if cmd == "weeklyreport":')
    check("K2 M1 weeklyreport DM cooldown back to 5s", '20 if cmd in ("wrapped", "tx")' not in wsrc[i_wr:i_handler])

    # ---------------- M2 ----------------
    check("K2 M2 valid_pubkey rejects base58-looking non-32-byte", not ST.valid_pubkey("z" * 44))
    t, p = P9A.wrapped_full("z" * 44)
    check("K2 M2 /wrapped rejects non-32-byte address", p is None and "valid public Solana wallet" in t, t[:160])

    def pool_rpc(method, params, **kw):
        if method == "getAccountInfo":
            return ({"value": {"owner": "675kPX9MHTjS2zt1qfr1NYHuzeLXfQM9H24wFSUt1Mp8", "executable": False, "data": ["", "base64"]}}, None)
        return (None, "should not be needed")

    _clear_cache()
    with mock.patch.object(ST, "rpc2", side_effect=pool_rpc):
        t, p = P9A.wrapped_full(VALID_WALLET)
        check("K2 M2 program/pool/PDA-owned account rejected", p is None and "pool / PDA" in t and "🟢" not in t, t[:200])
        check_clean("K2 M2 pool reject", t)

    def system_wallet_rpc(method, params, **kw):
        if method == "getAccountInfo":
            return ({"value": {"owner": P9A.SYSTEM_PROGRAM, "executable": False}}, None)
        return null_amt_wallet(method, params, **kw)

    _clear_cache()
    with mock.patch.object(ST, "rpc2", side_effect=system_wallet_rpc):
        t, p = P9A.wrapped_full(VALID_WALLET)
        check("K2 M2 System-owned wallet still accepted", p is not None and p["ok"] is True)

    # ---------------- M3 ----------------
    for bad in ({}, {"meta": None, "transaction": {}}, {"meta": {}}):
        _clear_cache()
        with mock.patch.object(ST, "rpc2", return_value=(bad, None)):
            info = P9A.tx_info("F" * 87)
            t = P9A.format_tx_report(info)
        check(f"K2 M3 malformed tx {bad!r} -> not ok, yellow, not cached", info["ok"] is False and "🟡" in t and "🟢" not in t and "p9a_tx:" + "F" * 87 not in ST._cache_load(), t[:160])

    # ---------------- M4 ----------------
    swap_close = base_tx([], inner=[{"parsed": {"type": "closeAccount", "info": {}}}])
    swap_close["transaction"]["message"]["accountKeys"].append({"pubkey": "JUP6LkbZbjS1jKKwapdHNy74zcZ3tLUZoi5QNyVTaV4", "signer": False})
    swap_close["meta"]["preBalances"] = [1_000_000_000, 0]
    swap_close["meta"]["postBalances"] = [1_499_995_000, 0]
    swap_close["meta"]["preTokenBalances"] = [{"owner": VALID_WALLET, "mint": MINT_CCAT, "uiTokenAmount": {"uiAmount": 100.0}}]
    swap_close["meta"]["postTokenBalances"] = [{"owner": VALID_WALLET, "mint": MINT_CCAT, "uiTokenAmount": {"uiAmount": 0.0}}]
    info, t = tx_with(swap_close, "G" * 87)
    check("K2 M4 WSOL unwrap swap detected", bool(info["swap_summary"]), t[:200])
    check("K2 M4 rent estimate is closure rent, not swap proceeds", info["closures"] == 1 and abs(info["rent_reclaimed_sol"] - P9A.DEFAULT_ATA_RENT_SOL) < 1e-6, str(info["rent_reclaimed_sol"]))

    # ---------------- M5 ----------------
    y2025 = 1766000000   # Dec 2025 PT
    y2026 = 1780000000   # 2026
    from datetime import datetime as _dt
    check("K2 M5 fixtures are 2025 and 2026", _dt.fromtimestamp(y2025, P9A.PT_TZ).year == 2025 and _dt.fromtimestamp(y2026, P9A.PT_TZ).year == 2026)

    def mixed_year_wallet(method, params, **kw):
        if method == "getSignaturesForAddress":
            return ([{"signature": "a" * 88, "err": None, "blockTime": y2026}] * 3 + [{"signature": "b" * 88, "err": None, "blockTime": y2025}] * 2, None)
        return system_wallet_rpc(method, params, **kw)

    _clear_cache()
    with mock.patch.object(ST, "rpc2", side_effect=mixed_year_wallet):
        t, info = P9A.wrapped_full(VALID_WALLET)
        check("K2 M5 tx_2026_count counts only 2026 txs", info is not None and info["tx_count"] == 5 and info["tx_2026_count"] == 3, str(info and (info.get("tx_count"), info.get("tx_2026_count"))))
        check("K2 M5 report shows 2026 count honestly", "2026 txs (in last 5 checked): 3" in t, t[:400])

    # ---------------- L1 ----------------
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (1200, 675))
    d = ImageDraw.Draw(img)
    f = C9A._font(17)
    long_reason = "Found 2 active token approvals, and some RPC checks were rate-limited so this snapshot is partial and should be rechecked later today"
    lines = C9A._wrap_lines(d, long_reason, f, 420, max_lines=2)
    check("K2 L1 wrap returns <= 2 lines", len(lines) <= 2)
    check("K2 L1 line 2 keeps more than one word", len(lines) == 2 and len(lines[1].split()) > 1, str(lines))
    check("K2 L1 lines fit width", all(d.textlength(ln, font=f) <= 420 for ln in lines), str(lines))

    # ---------------- L2 ----------------
    failed_appr = base_tx([{"parsed": {"type": "approve", "info": {"delegate": DELEGATE_ADDR, "source": VALID_WALLET}}}], succeeded=False)
    info, t = tx_with(failed_appr, "H" * 87)
    check("K2 L2 failed tx approval says attempted/not granted", "attempted (failed on-chain — not granted)" in t and "granted!" not in t, t[:300])
    check_clean("K2 L2", t)

    # ---------------- L3 ----------------
    check("K2 L3 URL with >88 char sig rejected (no silent truncation)", P9A.extract_tx_signature("https://solscan.io/tx/" + "5" * 95) is None)
    check("K2 L3 raw 89-char string rejected", P9A.extract_tx_signature("5" * 89) is None)
    short64 = _b58encode(b"\x05" * 63)
    check("K2 L3 base58 decoding to != 64 bytes rejected", P9A.extract_tx_signature(short64) is None or len(ST.b58decode(short64)) == 64)
    check("K2 L3 valid sig still extracted from URL", P9A.extract_tx_signature(f"https://solscan.io/tx/{VALID_SIG}?cluster=mainnet") == VALID_SIG)
    check("K2 L3 valid sig followed by text extracted", P9A.extract_tx_signature(VALID_SIG + " please") == VALID_SIG)

    # ---------------- L4 ----------------
    ma = _find_mini_app_dir()
    # K2 [M-1]: skip cleanly when the external mini-app is not present (e.g. standalone release zip).
    if ma is None:
        print("SKIP  K2 L4 mini-app checks: telegram_mini_app not present (external repo, not bundled)")
    else:
        html = open(os.path.join(ma, "index.html"), encoding="utf-8").read()
        check("K2 L4 CSP meta present", 'http-equiv="Content-Security-Policy"' in html and "default-src 'none'" in html)
        top = html[html.find('<header class="topbar">'):html.find("</header>")]
        check("K2 L4 compact Open in Browser button in topbar", 'id="open-external"' in top and "btn-compact" in top)
        check("K2 L4 only one open-external element", html.count('id="open-external"') == 1)
        docs = open(os.path.join(ma, "README.md"), encoding="utf-8").read() + open(os.path.join(ma, "bot_wiring_guide.md"), encoding="utf-8").read()
        check("K2 L4 docs cover separate origin / allow-same-origin", "separate origin" in docs.lower() and "allow-same-origin" in docs)

if __name__ == "__main__":
    main()
