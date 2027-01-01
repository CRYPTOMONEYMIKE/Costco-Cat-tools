#!/usr/bin/env python3
"""Offline checks for the Dec 23 2026 free web tools menu (/tools, /xray, /audit, /rent, /size, /feemeter, /academy).
Telegram API mocked, DRY_RUN forced, state redirected to a temp dir. Nothing is posted."""
import os, sys, time, tempfile
os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bot
tmp = tempfile.mkdtemp(prefix="free_tools_test_")
for k in ("LOG_PATH", "STATE_PATH", "MOD_PATH", "QUEUE_PATH", "RECENT_PATH", "LOCK_PATH", "LADDER_PATH"):
    if hasattr(bot, k):
        setattr(bot, k, os.path.join(tmp, os.path.basename(getattr(bot, k))))
import features as F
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
bot.admin_ids = lambda: set()

mid = [100]
def gmsg(text, uid, thread=None):
    mid[0] += 1
    m = {"message_id": mid[0], "date": int(time.time()), "chat": {"id": bot.CHAT_ID, "type": "supergroup"},
         "from": {"id": uid, "first_name": "Tester", "is_bot": False}, "text": text}
    if thread:
        m["message_thread_id"] = thread; m["is_topic_message"] = True
    return m

fails = []
def chk(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"  {detail}"))
    if not cond:
        fails.append(name)

uid = [800000]
for cmd in ["/tools", "/xray", "/audit", "/rent", "/size", "/feemeter", "/academy", "/academy@CostcopussycatCCAT_bot",
            "/tools@CostcopussycatCCAT_bot", "/fees", "/help"]:
    uid[0] += 1
    SENT.clear()
    bot.process(bot.load_state(), {"message": gmsg(cmd, uid[0])})
    s = [c for c in SENT if c["method"] == "sendMessage"]
    last = s[-1]["params"] if s else {}
    txt = last.get("text", "")
    kb = (last.get("reply_markup") or {}).get("inline_keyboard", [])
    urls = [b.get("url") for row in kb for b in row]
    if cmd.startswith("/tools"):
        chk(f"{cmd} replies with free tools menu", "FREE COSTCO CAT TOOLS" in txt, txt[:200])
        cats = [b.get("callback_data") for row in kb for b in row]
        chk(f"{cmd} shows categories, not 70+ buttons", 3 <= len(cats) <= 8 and all(str(c).startswith("tools:cat:") for c in cats), cats)
        # Dec 29 2026: every tool is reachable through a category tap (message edited in place) + Back
        urls, allb = [], []
        for ci, c in enumerate(cats):
            SENT.clear()
            bot.process(bot.load_state(), {"update_id": 1, "callback_query": {"id": "q", "data": c, "from": {"id": uid[0] * 100 + ci},
                                           "message": {"message_id": 77, "chat": {"id": bot.CHAT_ID, "type": "supergroup"}}}})
            ed = [x for x in SENT if x["method"] == "editMessageReplyMarkup"]
            ck = ed[-1]["params"]["reply_markup"]["inline_keyboard"] if ed else []
            btns = [b for row in ck for b in row]
            chk(f"{cmd} {c} has tools + Back", len(btns) >= 2 and btns[-1].get("callback_data") == "tools:home", btns[-1:] if btns else ed)
            allb += btns[:-1]
            urls += [b.get("url") for b in btns if b.get("url")]
        import free_tools_menu as _F
        flat = [b for row in _F.menu_buttons()["inline_keyboard"] for b in row]
        # DH-L4: while DeFi Protocol Health is admins-only its button is hidden in the shared group menu
        import defi_health_tg as _DH
        if _DH.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "protocolhealth:open"]
        # Real Yield Check (Dec 29 2026): same rule, hidden in the shared group menu while admins-only
        import real_yield_tg as _RY
        if _RY.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "realyield:open"]
        # Is It Down (Dec 29 2026): same rule, hidden in the shared group menu while admins-only
        import is_it_down_tg as _IID
        if _IID.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "isitdown:open"]
        # After-the-Sale Check (Dec 29 2026): same rule, hidden in the shared group menu while admins-only
        import after_sale_tg as _AS
        if _AS.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "aftersale:open"]
        # Bitcoin Public Key Exposure (Dec 29 2026): same rule, hidden in the shared group menu while admins-only
        import btc_quantum_tg as _BQ
        if _BQ.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "btcquantum:open"]
        # Stablecoin Supply Watch (Dec 29 2026): same rule, hidden in the shared group menu while admins-only
        import stablecoin_supply_tg as _SS
        if _SS.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "stablesupply:open"]
        # Stablecoin Supply Watch is public now, but keep the same rule if it is ever admins-only again.
        # Crypto Fear & Greed (Dec 29 2026): hidden in the shared group menu while admins-only
        import fear_greed_tg as _FG
        if _FG.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "feargreed:open"]
        # Bitcoin Fees & Difficulty (Dec 29 2026): hidden in the shared group menu while admins-only
        import btc_fees_tg as _BF
        if _BF.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "btcfees:open"]
        # Chain Activity Board (Dec 29 2026): hidden in the shared group menu while admins-only
        import chain_activity_tg as _CA
        if _CA.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "chainactivity:open"]
        # Bitcoin ETF Flows (Dec 29 2026): hidden in the shared group menu while admins-only
        import btc_etf_flows_tg as _EF
        if _EF.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "etfflows:open"]
        # Ethereum ETF Flows (Dec 30 2026): hidden in the shared group menu while admins-only
        import eth_etf_flows_tg as _EE
        if _EE.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "etheflows:open"]
        # Cooling-Off Check (Dec 30 2026): hidden in the shared group menu while admins-only
        import cooling_off_tg as _CO
        if _CO.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "coolingoff:open"]
        # Solana ETF Flows (Dec 30 2026): hidden in the shared group menu while admins-only
        import sol_etf_flows_tg as _SE
        if _SE.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "soleflows:open"]
        # Crypto Market Overview (Dec 30 2026): hidden in the shared group menu while admins-only
        import market_overview_tg as _MO
        if _MO.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "marketoverview:open"]
        # Hyperliquid ETF Flows (Dec 30 2026): hidden in the shared group menu while admins-only
        import hype_etf_flows_tg as _HE
        if _HE.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "hypflows:open"]
        # Zcash ETF Flows (Dec 30 2026): hidden in the shared group menu while admins-only
        import zcash_etf_flows_tg as _ZE
        if _ZE.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "zecflows:open"]
        # Personal Alerts (Dec 30 2026): hidden in the shared group menu while admins-only
        import personal_alerts_tg as _PA
        if _PA.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "alerts:open"]
        # Wallet Health Check (Dec 30 2026): hidden in the shared group menu while admins-only
        import wallet_health_tg as _WH
        if _WH.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "walletcheck:open"]
        # Bitcoin Mining Pools (Dec 30 2026): hidden in the shared group menu while admins-only
        import mining_pools_tg as _MP
        if _MP.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "miningpools:open"]
        # Bitcoin Mempool Backlog (Dec 30 2026): hidden in the shared group menu while admins-only
        import btc_mempool_tg as _BM
        if _BM.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "btcmempool:open"]
        # Chain TVL Board (Dec 30 2026): hidden in the shared group menu while admins-only
        import chain_tvl_tg as _CT
        if _CT.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "chaintvl:open"]
        # Stablecoin Chains (Dec 30 2026): hidden in the shared group menu while admins-only
        import stable_chains_tg as _SC
        if _SC.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "stablechains:open"]
        # DeFi TVL Trend (Dec 30 2026): hidden in the shared group menu while admins-only
        import tvl_trend_tg as _TT
        if _TT.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "tvltrend:open"]
        # Scam Message Check (Dec 30 2026): hidden in the shared group menu while admins-only
        import scam_message_tg as _SM
        if _SM.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "scammsg:open"]
        # Position Size Check (Dec 30 2026): hidden in the shared group menu while admins-only
        import position_size_tg as _PS
        if _PS.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "positionsize:open"]
        # Before You Send Check (Dec 30 2026): hidden in the shared group menu while admins-only
        import before_send_tg as _BS
        if _BS.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "beforesend:open"]
        # Coin Value Check (Dec 30 2026): hidden in the shared group menu while admins-only
        import coin_value_tg as _CV
        if _CV.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "coinvalue:open"]
        # Price Change Check (Dec 30 2026): hidden in the shared group menu while admins-only
        import price_change_tg as _PC
        if _PC.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "pricechange:open"]
        # Deposit Network Check (Dec 30 2026): hidden in the shared group menu while admins-only
        import deposit_check_tg as _DC
        if _DC.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "depositcheck:open"]
        # Average Buy Price (Dec 30 2026): hidden in the shared group menu while admins-only
        import average_buy_tg as _AB
        if _AB.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "averagebuy:open"]
        # Profit or Loss Check (Dec 30 2026): hidden in the shared group menu while admins-only
        import profit_loss_tg as _PL
        if _PL.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "profitloss:open"]
        # Buy Amount Check (Dec 30 2026): hidden in the shared group menu while admins-only
        import buy_amount_tg as _BA
        if _BA.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "buyamount:open"]
        # Lost Deposit Help (Dec 30 2026): hidden in the shared group menu while admins-only
        import lost_deposit_tg as _LD
        if _LD.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "lostdeposit:open"]
        # Approval Basics (Dec 30 2026): hidden in the shared group menu while admins-only
        import approval_help_tg as _AH
        if _AH.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "approvalhelp:open"]
        # Slippage Check (Dec 30 2026): hidden in the shared group menu while admins-only
        import slippage_check_tg as _SL
        if _SL.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "slippagecalc:open"]
        # Remote Access Warning (Dec 30 2026): hidden in the shared group menu while admins-only
        import remote_access_tg as _RA
        if _RA.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "remoteaccess:open"]
        # SIM Swap Warning (Dec 30 2026): hidden in the shared group menu while admins-only
        import sim_swap_tg as _SS
        if _SS.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "simswap:open"]
        # Clipboard Swap Warning (Dec 30 2026): hidden in the shared group menu while admins-only
        import clipboard_swap_tg as _CS
        if _CS.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "clipboard:open"]
        # Fake Wallet App Warning (Dec 30 2026): hidden in the shared group menu while admins-only
        import fake_app_tg as _FA
        if _FA.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "fakeapp:open"]
        # Romance Scam Warning (Dec 30 2026): hidden in the shared group menu while admins-only
        import romance_scam_tg as _RS
        if _RS.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "romancescam:open"]
        # Task Scam Warning (Dec 30 2026): hidden in the shared group menu while admins-only
        import task_scam_tg as _TS
        if _TS.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "taskscam:open"]
        # My Holdings (Dec 30 2026): hidden in the shared group menu while admins-only
        # Buy Journal (Dec 30 2026): hidden in the shared group menu while admins-only
        # Address Book (Dec 30 2026): hidden in the shared group menu while admins-only
        # Price Targets (Dec 30 2026): hidden in the shared group menu while admins-only
        # My Coins (Dec 30 2026): hidden in the shared group menu while admins-only
        # Portfolio Mix (Dec 30 2026): hidden in the shared group menu while admins-only
        # DCA Planner (Dec 30 2026): hidden in the shared group menu while admins-only
        # Rebalance Check (Dec 30 2026): hidden in the shared group menu while admins-only
        # Savings Goal (Dec 30 2026): hidden in the shared group menu while admins-only
        # Coin Converter (Dec 30 2026): hidden in the shared group menu while admins-only
        # Sell Journal (Dec 30 2026): hidden in the shared group menu while admins-only
        # Trade Plan (Dec 30 2026): hidden in the shared group menu while admins-only
        # Coin Compare (Dec 30 2026): hidden in the shared group menu while admins-only
        # Coin Notes (Dec 30 2026): hidden in the shared group menu while admins-only
        # Realized Gain (Dec 30 2026): hidden in the shared group menu while admins-only
        import realized_gain_tg as _RG
        if _RG.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "realizedgain:open"]
        import coin_notes_tg as _CN
        if _CN.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "coinnotes:open"]
        import coin_compare_tg as _CP
        if _CP.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "coincompare:open"]
        import trade_plan_tg as _TP
        if _TP.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "tradeplan:open"]
        import sell_journal_tg as _SJ
        if _SJ.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "selljournal:open"]
        import coin_convert_tg as _CC
        if _CC.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "coinconvert:open"]
        import savings_goal_tg as _SG
        if _SG.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "savingsgoal:open"]
        import rebalance_tg as _RB
        if _RB.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "rebalance:open"]
        import dca_plan_tg as _DP
        if _DP.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "dcaplan:open"]
        import portfolio_mix_tg as _PM
        if _PM.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "portfoliomix:open"]
        import my_coins_tg as _MC
        if _MC.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "mycoins:open"]
        import price_targets_tg as _PT
        if _PT.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "pricetarget:open"]
        import address_book_tg as _AB
        if _AB.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "addressbook:open"]
        import buy_journal_tg as _BJ
        if _BJ.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "buyjournal:open"]
        import my_holdings_tg as _MH
        if _MH.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "myholdings:open"]
        # QR Code Scam Warning (Dec 30 2026): hidden in the shared group menu while admins-only
        import qr_scam_tg as _QS
        if _QS.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "qrscam:open"]
        # Token Safety Scanner (Dec 30 2026): hidden in the shared group menu while admins-only
        import token_scanner_tg as _TSC
        if _TSC.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "safescan:open"]
        # Wallet Profit & Loss Tracker (Dec 30 2026): hidden in the shared group menu while admins-only
        import wallet_pnl_tg as _WPNL
        if _WPNL.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "walletpnl:open"]
        # New Member Onboarding Wizard (Dec 30 2026): hidden in the shared group menu while admins-only
        import onboarding_wizard_tg as _ONB
        if _ONB.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "newhere:open"]
        # Security Checkup (Dec 30 2026): hidden in the shared group menu while admins-only
        import security_checkup_tg as _SCU
        if _SCU.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "checkup:open"]
        # Daily Cat Streak (Dec 30 2026): hidden in the shared group menu while admins-only
        import daily_streak_tg as _DCS
        if _DCS.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "streak:open"]
        # Is This Platform Legit? (Dec 30 2026): hidden in the shared group menu while admins-only
        import platform_check_tg as _PLC
        if _PLC.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "platformcheck:open"]
        # Cat Caption Contest (Dec 30 2026): hidden in the shared group menu while admins-only
        import caption_contest_tg as _CAP
        if _CAP.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "captions:open"]
        # Token Page Trainer (Dec 30 2026): hidden in the shared group menu while admins-only
        import token_page_trainer_tg as _TPT
        if _TPT.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "tokenpage:open"]
        # $COST Rewards Check (Dec 30 2026): hidden in the shared group menu while admins-only
        import rewards_check_tg as _RWD
        if _RWD.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "rewards:open"]
        # Crypto Tax Basics (Dec 30 2026): hidden in the shared group menu while admins-only
        import crypto_tax_basics_tg as _CTB
        if _CTB.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "cryptotax:open"]
        # Crypto Safety Academy (Dec 30 2026): hidden in the shared group menu while admins-only
        import crypto_academy_tg as _CA
        if _CA.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "cryptoacademy:open"]
        # Copycat & Rug Radar (Dec 30 2026): always admins-only, hidden in the shared group menu
        flat = [b for b in flat if b.get("callback_data") != "radar:open"]
        # $CCAT Holder & Big-Buy Tracker (KEP-607b, Dec 30 2026): shown to everyone in the shared group menu
        # Scam Report Desk (Dec 30 2026): hidden in the shared group menu while admins-only
        import scam_report_desk_tg as _SRD
        if _SRD.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "scamdesk:open"]
        import tx_explainer_tg as _TXE
        if _TXE.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "explaintx:open"]
        # Safe First Buy of $CCAT (Dec 30 2026): hidden in the shared group menu while admins-only
        import first_buy_tg as _FB
        if _FB.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "firstbuy:open"]
        # Safe Swap Route Checker (Dec 30 2026): hidden in the shared group menu while admins-only
        import route_check_tg as _RC
        if _RC.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "routecheck:open"]
        # Portfolio Stress Test (Dec 30 2026): hidden in the shared group menu while admins-only
        import stress_test_tg as _ST
        if _ST.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "stresstest:open"]
        # Peer Value Check (Dec 30 2026): hidden in the shared group menu while admins-only
        import peer_value_tg as _PV
        if _PV.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "peervalue:open"]
        # Solana Momentum Board (Dec 30 2026): hidden in the shared group menu while admins-only
        import momentum_board_tg as _MB
        if _MB.mode() == "admins":
            flat = [b for b in flat if b.get("callback_data") != "momentum:open"]
        chk(f"{cmd} every tool reachable in a category", sorted(map(str, flat), key=str) == sorted(map(str, allb), key=str), (len(flat), len(allb)))
        chk(f"{cmd} has 6 tool buttons", len(urls) == 6 and all(u.startswith("https://") and u.endswith(".apps.grok.bot") for u in urls), urls)
        SENT.clear()
        bot.process(bot.load_state(), {"update_id": 2, "callback_query": {"id": "q", "data": "tools:home", "from": {"id": uid[0] + 9000},
                                       "message": {"message_id": 77, "chat": {"id": bot.CHAT_ID, "type": "supergroup"}}}})
        ed = [x for x in SENT if x["method"] == "editMessageReplyMarkup"]
        chk(f"{cmd} Back shows the categories again", bool(ed) and ed[-1]["params"]["reply_markup"]["inline_keyboard"] == kb)
        SENT.clear()   # a second tap within 0.7 s by the same member is answered but does not edit again (spam guard)
        for _ in range(2):
            bot.process(bot.load_state(), {"update_id": 3, "callback_query": {"id": "q", "data": "tools:cat:coin", "from": {"id": 4242},
                                           "message": {"message_id": 77, "chat": {"id": bot.CHAT_ID, "type": "supergroup"}}}})
        chk(f"{cmd} fast double tap edits once", sum(1 for x in SENT if x["method"] == "editMessageReplyMarkup") == 1)
        import free_tools_menu as _F2
        _F2._taps.clear()
        chk(f"{cmd} keeps bot command names", all(k in txt for k in ("/scan", "/watchwallet", "/watchset", "/watchdigest", "/watch <CA>", "/bundle")))
        chk(f"{cmd} lists all 6 tools incl. academy", all(k in txt for k in ("/xray", "/audit", "/rent", "/size", "/feemeter", "6. \U0001F393 Scam Survival Academy (/academy)")) and "https://scam-academy.apps.grok.bot" in urls, (txt[:400], urls))
        chk(f"{cmd} ends with disclaimer", "Educational tools only. Not financial advice. Not affiliated with Costco." in txt)
    elif cmd == "/fees":
        chk("/fees is NOT hijacked by the fee-meter shortcut", "Swap Fee Comparator" not in txt and not urls, txt[:200])
    elif cmd == "/help":
        chk("/help unchanged (no buttons, bot commands)", "/watch <CA>" in txt and not urls)
    else:
        chk(f"{cmd} replies with one tool button", len(urls) == 1, (txt[:200], urls))
        if cmd.startswith("/academy"):
            chk(f"{cmd} opens Scam Survival Academy", urls == ["https://scam-academy.apps.grok.bot"] and "Scam Survival Academy" in txt and "Practice spotting" in txt, (txt[:300], urls))
    chk(f"{cmd} got a reply", bool(s))
    chk(f"{cmd} reply under 4096 chars", len(txt) <= 4096, len(txt))
    bad = [w for w in ("doxxed", "doxed", "zero minimum") if w in txt.lower()]
    chk(f"{cmd} no banned wording", not bad, bad)

print("\nRESULT:", "ALL PASS" if not fails else f"{len(fails)} FAILED: {fails}")
sys.exit(1 if fails else 0)
