#!/usr/bin/env python3
"""Unit tests for Phase 8 Wave 8C Costco Cat tools:
1. /walletstory <wallet> + 1200x675 PNG card
2. /tx <signature> plain-English Solana transaction decoder
3. /pegs stablecoin peg health monitor
4. /funding [symbol] perp funding & overcrowded-trade radar
5. /fees live Solana + Ethereum gas / priority fee check
6. /sandwich <tx or wallet> Solana MEV / sandwich attack detector
7. Community Weekly Safety Report (CLI + admin-only /weeklyreport DM preview + 1200x675 PNG card)
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import bot
import community_weekly as CW
import features
import phase8c_cards as C8C
import phase8c_tools as P8C
import safety_tools as ST
import watch_bot as WB

PASS = 0
FAIL = 0
BANNED_RE = re.compile(r"\b(scam\w*|rug|rugs|rugged|rugpull\w*|fraud\w*|paid shill\w*|avoid\w*)\b", re.I)

VALID_WALLET = "9xQeWvG816bUx9EPjHmaT23yvVM2ZWbrrpZb9PusVFin"
VALID_SIG = "5VERv8NMvzbJMEkV8xnrLkEaWRtSz9CosKDYjCJjBRnbJLgp8uirBgmQpjKhoR4tjF3ZpRzrFmBV6UjKdiSZkQUW"
CCAT_CA = "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH"


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
    else:
        FAIL += 1
        print(f"FAIL: {name}  {detail}")


def check_clean(name, text):
    m = BANNED_RE.search(text or "")
    check(f"{name}: no banned words", m is None, f"matched: {m.group(0) if m else ''}")
    check(f"{name}: <= 4096 chars", len(text or "") <= 4096, f"len={len(text or '')}")


def _fake_resp(data, status=200):
    r = mock.MagicMock()
    r.status_code = status
    r.json.return_value = data
    return r


def _clear_cache():
    if os.path.exists(ST.CACHE_PATH):
        os.remove(ST.CACHE_PATH)


def run_tests():
    tmp_cache_dir = tempfile.TemporaryDirectory()
    orig_cache_path = ST.CACHE_PATH
    ST.CACHE_PATH = os.path.join(tmp_cache_dir.name, "tool_cache.json")
    now_ts = int(time.time())

    try:
        # ============================================================
        # 1. /walletstory
        # ============================================================
        r_bad, p_bad = P8C.walletstory_full("not-a-wallet")
        check("walletstory invalid input returns usage", "/walletstory <public wallet>" in r_bad and p_bad is None)
        check_clean("walletstory invalid", r_bad)

        r_seed, p_seed = P8C.walletstory_full("seed phrase " + "word " * 12)
        check("walletstory seed phrase warning", "NEVER paste a seed phrase" in r_seed and p_seed is None)
        check_clean("walletstory seed", r_seed)

        # Zero-coverage / RPC failure must NOT be cached and must NOT return green
        _clear_cache()
        with mock.patch.object(ST, "rpc2", return_value=(None, "timeout")):
            info_fail = P8C.walletstory_info(VALID_WALLET)
            check("walletstory RPC fail -> ok:False", info_fail["ok"] is False)
            check("walletstory RPC fail not cached", f"walletstory:{VALID_WALLET}" not in ST._cache_load())
            rep_fail = P8C.format_walletstory_report(info_fail)
            check("walletstory RPC fail no green badge", "🟢" not in rep_fail)
            check_clean("walletstory RPC fail", rep_fail)

        # Happy path mocked RPC
        _clear_cache()
        fake_sigs = [
            {"signature": f"sig{i}", "slot": 300000000 + i, "blockTime": now_ts - (i * 86400), "err": None if i % 6 else {"InstructionError": [0, "Custom"]}}
            for i in range(40)
        ]

        def fake_ws_rpc(method, params, *args, **kwargs):
            if method == "getBalance":
                return {"value": int(12.5 * 1e9)}, None
            if method == "getTokenAccountsByOwner":
                prog = params[1].get("programId") if len(params) > 1 and isinstance(params[1], dict) else ""
                if prog.startswith("Tokenkeg"):
                    return {"value": [
                        {"account": {"data": {"parsed": {"info": {"mint": CCAT_CA, "tokenAmount": {"uiAmount": 50000}}}}}},
                        {"account": {"data": {"parsed": {"info": {"mint": "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v", "tokenAmount": {"uiAmount": 1200}}}}}},
                        {"account": {"data": {"parsed": {"info": {"mint": "EmptyMint1111111111111111111111111111111111", "tokenAmount": {"uiAmount": 0}}}}}},
                    ]}, None
                return {"value": []}, None
            if method == "getSignaturesForAddress":
                return fake_sigs, None
            if method == "getTransaction":
                return {
                    "meta": {"err": None, "postTokenBalances": [{"mint": CCAT_CA}]},
                    "transaction": {"message": {"accountKeys": [{"pubkey": "JUP6LkbZbjS1jKKwapdHNy74zcZ3tLUZoi5QNyVTaV4"}]}},
                }, None
            return None, "unknown"

        with mock.patch.object(ST, "rpc2", side_effect=fake_ws_rpc):
            ws_txt, ws_info = P8C.walletstory_full(VALID_WALLET)
            check("walletstory happy path ok", ws_info is not None and ws_info["ok"] is True)
            check("walletstory SOL balance parsed", abs(ws_info["sol_balance"] - 12.5) < 0.01)
            check("walletstory held token count", ws_info["held_tokens"] == 2 and ws_info["empty_accounts"] == 1)
            check("walletstory archetype present", bool(ws_info["archetype"]))
            check("walletstory PT timestamp", "PT" in ws_txt)
            check("walletstory has technical section", "Technical Details" in ws_txt or "Technical" in ws_txt)
            check("walletstory cached when ok", f"walletstory:{VALID_WALLET}" in ST._cache_load())
            check_clean("walletstory happy", ws_txt)

            with tempfile.TemporaryDirectory() as td:
                out_png = os.path.join(td, "ws.png")
                C8C.render_walletstory_card(ws_info, out_png)
                check("walletstory PNG created", os.path.exists(out_png) and os.path.getsize(out_png) > 10000)
                from PIL import Image
                with Image.open(out_png) as im:
                    check("walletstory PNG dimensions 1200x675", im.size == (1200, 675), f"got {im.size}")

        # ============================================================
        # 2. /tx
        # ============================================================
        r_tx_bad = P8C.tx_reply("bad-sig")
        check("tx invalid input usage", "/tx" in r_tx_bad)
        check_clean("tx invalid", r_tx_bad)

        check("tx extracts sig from Solscan URL", P8C._extract_sig(f"https://solscan.io/tx/{VALID_SIG}?cluster=mainnet") == VALID_SIG)

        _clear_cache()
        with mock.patch.object(ST, "rpc2", return_value=(None, "timeout")):
            t_fail = P8C.tx_info(VALID_SIG)
            check("tx RPC fail ok:False", t_fail["ok"] is False)
            check("tx RPC fail not cached", f"tx:{VALID_SIG}" not in ST._cache_load())
            tf_txt = P8C.format_tx_report(t_fail)
            check("tx RPC fail no false green", "🟢" not in tf_txt)
            check_clean("tx fail", tf_txt)

        _clear_cache()
        fake_tx = {
            "slot": 310000123,
            "blockTime": now_ts - 60,
            "meta": {
                "err": None,
                "fee": 15000,
                "preBalances": [10_000_000_000, 5_000_000_000],
                "postBalances": [8_999_985_000, 6_000_000_000],
                "preTokenBalances": [
                    {"owner": VALID_WALLET, "mint": "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v", "uiTokenAmount": {"uiAmount": 500.0}},
                ],
                "postTokenBalances": [
                    {"owner": VALID_WALLET, "mint": "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v", "uiTokenAmount": {"uiAmount": 350.0}},
                    {"owner": VALID_WALLET, "mint": CCAT_CA, "uiTokenAmount": {"uiAmount": 12345.0}},
                ],
                "logMessages": ["Program JUP6LkbZbjS1jKKwapdHNy74zcZ3tLUZoi5QNyVTaV4 invoke [1]"],
            },
            "transaction": {
                "message": {
                    "accountKeys": [
                        {"pubkey": VALID_WALLET, "signer": True},
                        {"pubkey": "JUP6LkbZbjS1jKKwapdHNy74zcZ3tLUZoi5QNyVTaV4", "signer": False},
                    ],
                    "instructions": [
                        {"programId": "JUP6LkbZbjS1jKKwapdHNy74zcZ3tLUZoi5QNyVTaV4", "parsed": None},
                    ],
                }
            },
        }
        with mock.patch.object(ST, "rpc2", return_value=(fake_tx, None)):
            tx_txt = P8C.tx_reply(f"https://solscan.io/tx/{VALID_SIG}")
            check("tx happy path identifies Swap", "Swap" in tx_txt or "swap" in tx_txt)
            check("tx happy path names Jupiter", "Jupiter" in tx_txt)
            check("tx happy path PT timestamp", "PT" in tx_txt)
            check("tx happy path technical section", "Technical" in tx_txt)
            check_clean("tx happy", tx_txt)

        # SetAuthority warning detection
        _clear_cache()
        fake_auth_tx = json.loads(json.dumps(fake_tx))
        fake_auth_tx["transaction"]["message"]["instructions"] = [
            {"programId": "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA", "parsed": {"type": "setAuthority"}}
        ]
        with mock.patch.object(ST, "rpc2", return_value=(fake_auth_tx, None)):
            auth_txt = P8C.tx_reply(VALID_SIG)
            check("tx detects authority change warning", "authority" in auth_txt.lower() or "⚠️" in auth_txt)
            check_clean("tx auth", auth_txt)

        # ============================================================
        # 3. /pegs
        # ============================================================
        _clear_cache()
        with mock.patch.object(P8C.requests, "get", side_effect=RuntimeError("offline")):
            p_fail = P8C.pegs_info()
            check("pegs fetch fail -> ok:False", p_fail["ok"] is False)
            check("pegs fetch fail not cached", "pegs:v1" not in ST._cache_load())
            pf_txt = P8C.format_pegs_report(p_fail)
            check("pegs fetch fail no false green", "🟢" not in pf_txt)
            check_clean("pegs fail", pf_txt)

        _clear_cache()
        fake_llama = {
            "peggedAssets": [
                {"symbol": "USDT", "name": "Tether", "price": 1.0001, "circulating": {"peggedUSD": 140_000_000_000}},
                {"symbol": "USDC", "name": "USD Coin", "price": 0.9999, "circulating": {"peggedUSD": 60_000_000_000}},
                {"symbol": "PYUSD", "name": "PayPal USD", "price": 0.9995, "circulating": {"peggedUSD": 900_000_000}},
                {"symbol": "FDUSD", "name": "First Digital USD", "price": 0.9850, "circulating": {"peggedUSD": 1_500_000_000}},
            ]
        }
        with mock.patch.object(P8C.requests, "get", return_value=_fake_resp(fake_llama)):
            pegs_txt = P8C.pegs_reply()
            check("pegs detects FDUSD de-peg alert", "FDUSD" in pegs_txt and ("🔴" in pegs_txt or "De-peg" in pegs_txt or "off-peg" in pegs_txt.lower()))
            check("pegs shows USDC & USDT", "USDC" in pegs_txt and "USDT" in pegs_txt)
            check("pegs PT timestamp", "PT" in pegs_txt)
            check("pegs technical section", "Technical" in pegs_txt)
            check_clean("pegs happy", pegs_txt)

        # ============================================================
        # 4. /funding
        # ============================================================
        _clear_cache()
        with mock.patch.object(P8C.requests, "post", side_effect=RuntimeError("offline")):
            f_fail = P8C.funding_info()
            check("funding fetch fail -> ok:False", f_fail["ok"] is False)
            check("funding fetch fail not cached", "funding:hl:v1" not in ST._cache_load())
            ff_txt = P8C.format_funding_report(f_fail, "BTC")
            check("funding fetch fail no false green", "🟢" not in ff_txt)
            check_clean("funding fail", ff_txt)

        _clear_cache()
        fake_hl = [
            {"universe": [{"name": "BTC"}, {"name": "ETH"}, {"name": "SOL"}, {"name": "DOGE"}]},
            [
                {"funding": "0.0000125", "openInterest": "10000", "markPx": "95000", "dayNtlVlm": "5000000000"},
                {"funding": "0.0000200", "openInterest": "50000", "markPx": "3500", "dayNtlVlm": "2000000000"},
                {"funding": "0.0001500", "openInterest": "1000000", "markPx": "210", "dayNtlVlm": "1500000000"},
                {"funding": "-0.0001800", "openInterest": "50000000", "markPx": "0.35", "dayNtlVlm": "900000000"},
            ],
        ]
        with mock.patch.object(P8C.requests, "post", return_value=_fake_resp(fake_hl)):
            f_over = P8C.funding_reply("")
            check("funding overview has BTC/ETH/SOL", "BTC" in f_over and "ETH" in f_over and "SOL" in f_over)
            check("funding overview PT timestamp", "PT" in f_over)
            check_clean("funding overview", f_over)

            f_sol = P8C.funding_reply("SOL")
            check("funding single symbol SOL", "SOL" in f_sol and ("long" in f_sol.lower() or "crowded" in f_sol.lower()))
            check_clean("funding SOL", f_sol)

            f_missing = P8C.funding_reply("ZZZNOTREAL")
            check("funding unknown symbol handled", "ZZZNOTREAL" in f_missing or "couldn't find" in f_missing.lower() or "not found" in f_missing.lower())
            check_clean("funding missing", f_missing)

        # ============================================================
        # 5. /fees
        # ============================================================
        _clear_cache()
        with mock.patch.object(ST, "rpc2", return_value=(None, "timeout")), mock.patch.object(P8C.requests, "post", side_effect=RuntimeError("offline")):
            fe_fail = P8C.fees_info()
            check("fees both fail -> ok:False", fe_fail["ok"] is False)
            check("fees fail not cached", "fees:v1" not in ST._cache_load())
            fef_txt = P8C.format_fees_report(fe_fail)
            check("fees fail no false green", "🟢" not in fef_txt)
            check_clean("fees fail", fef_txt)

        _clear_cache()
        fake_sol_fees = [{"prioritizationFee": 0}, {"prioritizationFee": 5000}, {"prioritizationFee": 10000}, {"prioritizationFee": 25000}]
        fake_eth_rpc = {"jsonrpc": "2.0", "id": 1, "result": hex(int(18 * 1e9))}
        with mock.patch.object(ST, "rpc2", return_value=(fake_sol_fees, None)), mock.patch.object(P8C.requests, "post", return_value=_fake_resp(fake_eth_rpc)):
            fees_txt = P8C.fees_reply()
            check("fees shows Solana and Ethereum", "Solana" in fees_txt and "Ethereum" in fees_txt)
            check("fees computes 18 Gwei", "18.0" in fees_txt)
            check("fees PT timestamp", "PT" in fees_txt)
            check("fees technical section", "Technical" in fees_txt)
            check_clean("fees happy", fees_txt)

        # ============================================================
        # 6. /sandwich
        # ============================================================
        r_sw_bad = P8C.sandwich_reply("nope")
        check("sandwich invalid input usage", "/sandwich" in r_sw_bad)
        check_clean("sandwich invalid", r_sw_bad)

        _clear_cache()
        with mock.patch.object(ST, "rpc2", return_value=(None, "timeout")):
            sw_fail = P8C.sandwich_info(VALID_SIG)
            check("sandwich RPC fail ok:False", sw_fail["ok"] is False)
            check("sandwich RPC fail not cached", f"sandwich:tx:{VALID_SIG}" not in ST._cache_load())
            swf_txt = P8C.format_sandwich_report(sw_fail)
            check("sandwich RPC fail no false green", "🟢" not in swf_txt)
            check_clean("sandwich fail", swf_txt)

        # Mock a classic sandwich block: [attacker front-run, victim tx, attacker back-run]
        _clear_cache()
        ATTACKER = "7xKXtg2CW87d97TXJSDpbD5jBkheTqA83TZRuJosgAsU"
        VICTIM = VALID_WALLET
        RAY = "675kPX9MHTjS2zt1qfr1NYHuzeLXfQM9H24wFSUt1Mp8"
        fake_block = {
            "transactions": [
                {"meta": {"postTokenBalances": [{"mint": CCAT_CA}]}, "transaction": {"signatures": ["frontSig1"], "message": {"accountKeys": [ATTACKER, RAY, CCAT_CA]}}},
                {"meta": {"postTokenBalances": [{"mint": CCAT_CA}]}, "transaction": {"signatures": [VALID_SIG], "message": {"accountKeys": [VICTIM, RAY, CCAT_CA]}}},
                {"meta": {"postTokenBalances": [{"mint": CCAT_CA}]}, "transaction": {"signatures": ["backSig1"], "message": {"accountKeys": [ATTACKER, RAY, CCAT_CA]}}},
            ]
        }
        fake_victim_tx = {
            "slot": 310000555,
            "blockTime": now_ts - 30,
            "meta": {"err": None, "fee": 5000, "postTokenBalances": [{"mint": CCAT_CA}], "logMessages": [f"Program {RAY} invoke [1]"]},
            "transaction": {"message": {"accountKeys": [VICTIM, RAY, CCAT_CA], "instructions": []}},
        }

        def fake_sw_rpc(method, params, *args, **kwargs):
            if method == "getTransaction":
                return fake_victim_tx, None
            if method == "getBlock":
                return fake_block, None
            if method == "getSignaturesForAddress":
                return [{"signature": VALID_SIG, "slot": 310000555, "err": None}], None
            return None, "unknown"

        with mock.patch.object(ST, "rpc2", side_effect=fake_sw_rpc):
            sw_txt = P8C.sandwich_reply(VALID_SIG)
            check("sandwich detects classic front+back bracket", "sandwich" in sw_txt.lower() and ("🔴" in sw_txt or "🟠" in sw_txt or "Likely" in sw_txt))
            check("sandwich PT timestamp", "PT" in sw_txt)
            check_clean("sandwich detected", sw_txt)

            sw_wal_txt = P8C.sandwich_reply(VICTIM)
            check("sandwich wallet mode scans and reports", "sandwich" in sw_wal_txt.lower())
            check_clean("sandwich wallet", sw_wal_txt)

        # Zero-inspected wallet mode must NEVER return green
        _clear_cache()
        with mock.patch.object(ST, "rpc2", side_effect=lambda m, p, *a, **k: ([], None) if m == "getSignaturesForAddress" else (None, "err")):
            sw_zero = P8C.sandwich_info(VICTIM)
            check("sandwich 0 txs -> ok:False", sw_zero["ok"] is False)
            swz_txt = P8C.format_sandwich_report(sw_zero)
            check("sandwich 0 txs no false green", "🟢" not in swz_txt)
            check_clean("sandwich zero", swz_txt)

        # ============================================================
        # 7. Community Weekly Safety Report + CLI + 1200x675 PNG card
        # ============================================================
        with tempfile.TemporaryDirectory() as td:
            fake_log = os.path.join(td, "actions.log")
            now_iso = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())
            with open(fake_log, "w", encoding="utf-8") as f:
                f.write(json.dumps({"ts": now_iso, "event": "send", "why": "command:/scan"}) + "\n")
                f.write(json.dumps({"ts": now_iso, "event": "send", "why": "command:/check"}) + "\n")
                f.write(json.dumps({"ts": now_iso, "event": "send", "why": "private:/pegs"}) + "\n")
                f.write(json.dumps({"ts": now_iso, "action": "delete", "why": "spam_link"}) + "\n")

            wr_sum = CW.build_weekly_summary(days=7, log_path=fake_log)
            check("weekly summary counts commands", wr_sum["total_cmds"] == 3)
            check("weekly summary counts mod saves", wr_sum["mod_saves"] == 1)
            wr_txt = CW.format_weekly_report(wr_sum)
            check("weekly report marks admin preview", "Admin" in wr_txt or "Preview" in wr_txt)
            check("weekly report PT timestamp", "PT" in wr_txt)
            check("weekly report technical section", "Details" in wr_txt or "Track Record" in wr_txt or "Technical" in wr_txt)
            check_clean("weekly report", wr_txt)

            wr_png = os.path.join(td, "weekly.png")
            C8C.render_community_weekly_card(wr_sum, wr_png)
            check("weekly PNG created", os.path.exists(wr_png) and os.path.getsize(wr_png) > 10000)
            from PIL import Image
            with Image.open(wr_png) as im:
                check("weekly PNG dimensions 1200x675", im.size == (1200, 675), f"got {im.size}")

            cli_png = os.path.join(td, "cli_weekly.png")
            cp = subprocess.run(
                [sys.executable, os.path.join(HERE, "community_weekly.py"), "--days", "7", "--png", cli_png],
                cwd=HERE, capture_output=True, text=True, timeout=30
            )
            check("community_weekly CLI exits 0", cp.returncode == 0, cp.stderr[-300:])
            check("community_weekly CLI renders PNG", os.path.exists(cli_png) and os.path.getsize(cli_png) > 10000)

        # ============================================================
        # 8. Wiring checks (bot.py, features.py, watch_bot.py, config.json)
        # ============================================================
        for cmd in ("walletstory", "tx", "pegs", "funding", "fees", "sandwich"):
            check(f"CMD_SHAPE matches /{cmd}", bool(bot.CMD_SHAPE.match(f"/{cmd}")))
            check(f"features.NET_CMDS has {cmd}", cmd in features.NET_CMDS)
            check(f"features.TOOL_CMDS has {cmd}", cmd in features.TOOL_CMDS)

        # /weeklyreport must NOT be in public CMD_SHAPE or TOOL_CMDS
        check("weeklyreport NOT in public CMD_SHAPE", not bool(bot.CMD_SHAPE.match("/weeklyreport")))
        check("weeklyreport NOT in public TOOL_CMDS", "weeklyreport" not in features.TOOL_CMDS)

        # Admin-only DM gating for /weeklyreport
        sent = []
        fake_bot = mock.MagicMock()
        fake_bot.DRY_RUN = True
        fake_bot.admin_ids.return_value = {999}
        fake_bot.send.side_effect = lambda txt, why, **kw: sent.append((why, txt))
        fake_bot.send_photos.side_effect = lambda paths, why, caption="", **kw: (sent.append((why, caption)), {"ok": True})[1]
        fake_bot.redact.side_effect = lambda s: s

        with mock.patch.object(WB, "mark_dm"), mock.patch.object(WB, "_rate_ok", return_value=True):
            sent.clear()
            WB.handle_private(fake_bot, {"chat": {"id": 123, "type": "private"}, "from": {"id": 123}, "text": "/weeklyreport"})
            check("weeklyreport denies non-admin", any("denied" in w for w, _ in sent))

            sent.clear()
            WB.handle_private(fake_bot, {"chat": {"id": 999, "type": "private"}, "from": {"id": 999}, "text": "/weeklyreport 7"})
            check("weeklyreport allows admin", any("private:/weeklyreport" in w for w, _ in sent))
            check("weeklyreport card caption <= 1024", all(len(t) <= 1024 for w, t in sent if w.endswith(":card")))

        with open(os.path.join(HERE, "config.json"), encoding="utf-8") as f:
            cfg = json.load(f)
        for cmd in ("/walletstory", "/tx", "/pegs", "/funding", "/fees", "/sandwich"):
            check(f"config.json help mentions {cmd}", cmd in cfg["text"]["help"])
            check(f"config.json scan_redirect mentions {cmd}", cmd in cfg["text"]["scan_redirect"])

    finally:
        ST.CACHE_PATH = orig_cache_path
        tmp_cache_dir.cleanup()

    print(f"\nSUMMARY: {PASS}/{PASS + FAIL} passed, FAILS: {FAIL}")
    sys.exit(1 if FAIL else 0)


if __name__ == "__main__":
    run_tests()
