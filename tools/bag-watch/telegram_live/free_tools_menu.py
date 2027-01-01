"""Free web tools menu for the Costco Cat group (added Dec 23 2026).

/tools  -> master Free Tools menu with clickable URL buttons, followed by the existing /help
           command list (older tests and members rely on /tools showing the bot commands).
/xray /audit /rent /size /feemeter /academy -> one-tool shortcut with a button that opens that tool.

/fees is deliberately NOT a shortcut: it is the existing SOL & ETH gas / pump.fun creator fee command.
Buttons are plain URL buttons: nothing connects a wallet and the bot collects nothing.
"""

FREE_TOOLS = [
    {"key": "xray", "emoji": "\U0001F50D", "name": "Phishing Link & Airdrop X-Ray",
     "url": "https://link-xray.apps.grok.bot",
     "how": "Copy the sketchy link (don't click it), paste it in, and hit scan to see the red flags."},
    {"key": "audit", "emoji": "\U0001F510", "name": "60-Second Wallet Security Audit",
     "url": "https://ccat-wallet-audit.apps.grok.bot",
     "how": "Answer 10 quick yes/no questions to get a 0-100 safety score and what to fix first."},
    {"key": "rent", "emoji": "\U0001F9F9", "name": "Solana Rent & Dust Checker",
     "url": "https://solana-rent-checker.apps.grok.bot",
     "how": "Paste your PUBLIC wallet address to see SOL locked in empty token accounts."},
    {"key": "size", "emoji": "\U0001F4CA", "name": "Position Size Calculator",
     "url": "https://position-size-calc.apps.grok.bot",
     "how": "Type your account size, risk %, entry and stop-loss to see how much to buy."},
    {"key": "feemeter", "emoji": "\U0001F4B8", "name": "Swap Fee Comparator",
     "url": "https://fee-meter.apps.grok.bot",
     "how": "Pick your token pair and trade size to see what swaps really cost you in fees."},
    {"key": "academy", "emoji": "\U0001F393", "name": "Scam Survival Academy",
     "url": "https://scam-academy.apps.grok.bot",
     "how": "Practice spotting crypto scams and drainers on simulated screens, then see if you got it right."},
]
SHORTCUTS = {t["key"]: t for t in FREE_TOOLS}
FOOTER = "Educational tools only. Not financial advice. Not affiliated with Costco."
MAX_LEN = 4096


def handles(cmd):
    return cmd == "tools" or cmd in SHORTCUTS


def _btn(t):
    return {"text": t["emoji"] + " " + t["name"], "url": t["url"]}


XCHECK_BUTTON = {"text": "🧾 X CA History (/xcheck @handle)", "callback_data": "xcheck:how"}


def xcheck_on():
    """Show the /xcheck entry only while xcheck.mode is public (read live from config.json)."""
    try:
        import json as _json
        import os as _os
        with open(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "config.json"), encoding="utf-8") as f:
            return str((_json.load(f).get("xcheck") or {}).get("mode", "off")).lower() == "public"
    except Exception:
        return False


def ledger_on():
    """Show the Receipts Ledger entry only while receipts_ledger.mode is public (read live from config.json)."""
    try:
        import receipts_ledger_tg
        return receipts_ledger_tg.is_on()
    except Exception:
        return False


def botcheck_on():
    """Show the Bot Detector entry only while fake_bot_detector.mode is public (read live from config.json)."""
    try:
        import fake_bot_detector_tg
        return fake_bot_detector_tg.is_on()
    except Exception:
        return False


def solname_on():
    """Show the .SOL Name Check entry only while sol_name_check.mode is public (read live from config.json)."""
    try:
        import sol_name_check_tg
        return sol_name_check_tg.is_on()
    except Exception:
        return False


def peg_on():
    """Show the Stablecoin Peg entry only while stable_peg.mode is public (read live from config.json)."""
    try:
        import stable_peg_tg
        return stable_peg_tg.is_on()
    except Exception:
        return False


def ask_on():
    """Show the Ask Costco Cat entry only while ask_costco_cat.mode is public (read live from config.json)."""
    try:
        import ask_costco_cat_tg
        return ask_costco_cat_tg.is_on()
    except Exception:
        return False


def lendhealth_on():
    """Show the Lend Health entry only while lend_health.mode is public (read live from config.json)."""
    try:
        import lend_health_tg
        return lend_health_tg.is_on()
    except Exception:
        return False


def shield_on():
    """Show the Agent Shield entry only while agent_shield.mode is public (read live from config.json)."""
    try:
        import agent_shield_tg
        return agent_shield_tg.is_on()
    except Exception:
        return False


def stock_on():
    """Show the Tokenized Stock Check entry only while stock_check.mode is public (read live from config.json)."""
    try:
        import stock_check_tg
        return stock_check_tg.is_on()
    except Exception:
        return False


def bags_on():
    """Show the Honest Bags entry only while honest_bags.mode is public (read live from config.json)."""
    try:
        import honest_bags_tg
        return honest_bags_tg.is_on()
    except Exception:
        return False


def pguard_on():
    """Show the Program Guard entry only while program_guard.mode is public (read live from config.json)."""
    try:
        import program_guard_tg
        return program_guard_tg.is_on()
    except Exception:
        return False


def lstpeg_on():
    """Show the LST Peg Check entry only while lst_peg.mode is public (read live from config.json)."""
    try:
        import lst_peg_tg
        return lst_peg_tg.is_on()
    except Exception:
        return False


def stakecheck_on():
    """Show the Stake Check entry only while stake_check.mode is public (read live from config.json)."""
    try:
        import stake_check_tg
        return stake_check_tg.is_on()
    except Exception:
        return False


def volxray_on():
    """Show the Volume X-Ray entry only while volume_xray.mode is public (read live from config.json)."""
    try:
        import volume_xray_tg
        return volume_xray_tg.is_on()
    except Exception:
        return False


def feetrail_on():
    """Show the Fee Trail entry only while fee_trail.mode is public (read live from config.json)."""
    try:
        import fee_trail_tg
        return fee_trail_tg.is_on()
    except Exception:
        return False


def exitladder_on():
    """Show the Exit Ladder entry only while exit_ladder.mode is public (read live from config.json)."""
    try:
        import exit_ladder_tg
        return exit_ladder_tg.is_on()
    except Exception:
        return False


def nonceguard_on():
    """Show the Nonce Guard entry only while nonce_guard.mode is public (read live from config.json)."""
    try:
        import nonce_guard_tg
        return nonce_guard_tg.is_on()
    except Exception:
        return False


def unlockwatch_on():
    """Show the Unlock Watch entry only while unlock_watch.mode is public (read live from config.json)."""
    try:
        import unlock_watch_tg
        return unlock_watch_tg.is_on()
    except Exception:
        return False


def sandwichcheck_on():
    """Show the Sandwich Check entry only while sandwich_check.mode is public (read live from config.json)."""
    try:
        import sandwich_check_tg
        return sandwich_check_tg.is_on()
    except Exception:
        return False


def feemeter_chat_on():
    """Show the in-chat Fee Meter entry only while fee_meter.mode is public (read live from config.json)."""
    try:
        import fee_meter_tg
        return fee_meter_tg.is_on()
    except Exception:
        return False


def walletradar_on():
    """Show the Wallet Radar entry only while wallet_radar.mode is public (read live from config.json)."""
    try:
        import wallet_radar_tg
        return wallet_radar_tg.is_on()
    except Exception:
        return False


def signdecoder_on():
    """Show the Sign Decoder entry only while sign_decoder.mode is public (read live from config.json)."""
    try:
        import sign_decoder_tg
        return sign_decoder_tg.is_on()
    except Exception:
        return False


def firstaid_on():
    """Show the Crypto First-Aid entry only while crypto_first_aid.mode is public (read live from config.json)."""
    try:
        import crypto_first_aid_tg
        return crypto_first_aid_tg.is_on()
    except Exception:
        return False


def rentreclaim_on():
    """Show the Rent Reclaim entry only while rent_reclaim.mode is public (read live from config.json)."""
    try:
        import rent_reclaim_tg
        return rent_reclaim_tg.is_on()
    except Exception:
        return False


def portscan_on():
    """Show the Portfolio Rug-Exposure Scan entry only while portfolio_scan.mode is public (read live from config.json)."""
    try:
        import portfolio_scan_tg
        return portfolio_scan_tg.is_on()
    except Exception:
        return False


def linkxray_on():
    """Show the Link X-Ray entry only while link_xray.mode is public (read live from config.json)."""
    try:
        import link_xray_tg
        return link_xray_tg.is_on()
    except Exception:
        return False


def copycat_on():
    """Show the Copycat Radar entry only while copycat_radar.mode is public (read live from config.json)."""
    try:
        import copycat_radar_tg
        return copycat_radar_tg.is_on()
    except Exception:
        return False


def bubblexray_on():
    """Show the Bubble X-Ray entry only while bubble_xray.mode is public (read live from config.json)."""
    try:
        import bubble_xray_tg
        return bubble_xray_tg.is_on()
    except Exception:
        return False


def launchradar_on():
    """Show the Launch Radar entry only while launch_radar.mode is public (read live from config.json)."""
    try:
        import launch_radar_tg
        return launch_radar_tg.is_on()
    except Exception:
        return False


def copyaudit_on():
    """Show the Copy-Trader Wallet Audit entry only while copy_audit.mode is public (read live from config.json)."""
    try:
        import copy_audit_tg
        return copy_audit_tg.is_on()
    except Exception:
        return False


def rugscore_on():
    """Show the Rug-Check Scorecard entry only while rug_check_scorecard.mode is public (read live from config.json)."""
    try:
        import rug_check_scorecard_tg
        return rug_check_scorecard_tg.is_on()
    except Exception:
        return False


def safetyhub_on():
    """Show the Safety Hub entry only while safety_hub.mode is public (read live from config.json)."""
    try:
        import safety_hub_tg
        return safety_hub_tg.is_on()
    except Exception:
        return False


def poisonradar_on():
    """Show the Poison Radar entry only while poison_radar.mode is public (read live from config.json)."""
    try:
        import poison_radar_tg
        return poison_radar_tg.is_on()
    except Exception:
        return False


def tokenomics_on():
    """Show the Tokenomics Lab entry only while tokenomics_lab.mode is public (read live from config.json)."""
    try:
        import tokenomics_lab_tg
        return tokenomics_lab_tg.is_on()
    except Exception:
        return False


def rugsim_on():
    """Show the Rug-Proof Simulator entry only while rug_proof_sim.mode is public (read live from config.json)."""
    try:
        import rug_proof_sim_tg
        return rug_proof_sim_tg.is_on()
    except Exception:
        return False


def rfw_on():
    """Show the Red Flag Wall entry only while red_flag_wall.mode is public (read live from config.json)."""
    try:
        import red_flag_wall_tg
        return red_flag_wall_tg.is_on()
    except Exception:
        return False


def poolcash_on():
    """Show the Pool Cash Check entry only while pool_cash.mode is public (read live from config.json)."""
    try:
        import pool_cash_tg
        return pool_cash_tg.is_on()
    except Exception:
        return False


def bagwatch_on():
    """Show the Bag Watch button only while bag_watch.mode is public (read live from config.json)."""
    try:
        import bag_watch_tg
        return bag_watch_tg.is_on()
    except Exception:
        return False


def screenshot_check_on():
    """Show the Phishing Screenshot Checker entry only while phishing_screenshot.mode is public (read live from config.json)."""
    try:
        import phishing_screenshot_tg
        return phishing_screenshot_tg.is_on()
    except Exception:
        return False


def detox_on():
    """Show the SPL Approval & Drain Checker entry only while spl_drain.mode is public (read live from config.json)."""
    try:
        import spl_drain_tg
        return spl_drain_tg.is_on()
    except Exception:
        return False


def bigbuyers_on():
    """Show the Big Buyers Check entry only while big_buyers.mode is public (read live from config.json)."""
    try:
        import big_buyers_tg
        return big_buyers_tg.is_on()
    except Exception:
        return False


def coinage_on():
    """Show the Coin Age Check entry only while coin_age.mode is public (read live from config.json)."""
    try:
        import coin_age_tg
        return coin_age_tg.is_on()
    except Exception:
        return False


def quickflip_on():
    """Show the Quick-Flip Check entry only while quick_flip.mode is public (read live from config.json)."""
    try:
        import quick_flip_tg
        return quick_flip_tg.is_on()
    except Exception:
        return False


def soldgone_on():
    """Show the Sold-and-Gone Check entry only while sold_gone.mode is public (read live from config.json)."""
    try:
        import sold_gone_tg
        return sold_gone_tg.is_on()
    except Exception:
        return False


def socialmatch_on():
    """Show the Social Links Match Check entry only while social_match.mode is public (read live from config.json)."""
    try:
        import social_match_tg
        return social_match_tg.is_on()
    except Exception:
        return False


def frompeak_on():
    """Show the From-the-Peak Check entry only while from_peak.mode is public (read live from config.json)."""
    try:
        import from_peak_tg
        return from_peak_tg.is_on()
    except Exception:
        return False


def whataddress_on():
    """Show the What Is This Address? entry only while what_address.mode is public (read live from config.json)."""
    try:
        import what_address_tg
        return what_address_tg.is_on()
    except Exception:
        return False


def pairedwith_on():
    """Show the Paired-With Check entry only while paired_with.mode is public (read live from config.json)."""
    try:
        import paired_with_tg
        return paired_with_tg.is_on()
    except Exception:
        return False


def handedout_on():
    """Show the Handed-Out Supply Check entry only while handed_out.mode is public (read live from config.json)."""
    try:
        import handed_out_tg
        return handed_out_tg.is_on()
    except Exception:
        return False


def holderbreadth_on():
    """Show the Holder Breadth Check entry only while holder_breadth.mode is public (read live from config.json)."""
    try:
        import holder_breadth_tg
        return holder_breadth_tg.is_on()
    except Exception:
        return False


def metacheck_on():
    """Show the Name & Logo Change Check entry only while meta_check.mode is public (read live from config.json)."""
    try:
        import meta_check_tg
        return meta_check_tg.is_on()
    except Exception:
        return False


def devcashout_on():
    """Show the Dev Cash-Out Trace entry only while dev_cashout.mode is public (read live from config.json)."""
    try:
        import dev_cashout_tg
        return dev_cashout_tg.is_on()
    except Exception:
        return False


def lpowners_on():
    """Show the LP Owner Check entry only while lp_owners.mode is public (read live from config.json)."""
    try:
        import lp_owners_tg
        return lp_owners_tg.is_on()
    except Exception:
        return False


def giftcheck_on():
    """Show the Bought or Gifted Check entry only while gift_check.mode is public (read live from config.json)."""
    try:
        import gift_check_tg
        return gift_check_tg.is_on()
    except Exception:
        return False


def paircheck_on():
    """Show the Real Pool / Side-Pool Check entry only while pair_check.mode is public (read live from config.json)."""
    try:
        import pair_check_tg
        return pair_check_tg.is_on()
    except Exception:
        return False


def sellpressure_on():
    """Show the Sell Pressure Check entry only while sell_pressure.mode is public (read live from config.json)."""
    try:
        import sell_pressure_tg
        return sell_pressure_tg.is_on()
    except Exception:
        return False


def gradcheck_on():
    """Show the Graduation Health Check entry only while grad_check.mode is public (read live from config.json)."""
    try:
        import grad_check_tg
        return grad_check_tg.is_on()
    except Exception:
        return False


def lpwatch_on():
    """Show the Liquidity Drain Watch entry only while lp_watch.mode is public (read live from config.json)."""
    try:
        import lp_watch_tg
        return lp_watch_tg.is_on()
    except Exception:
        return False


def hijackcheck_on():
    """Show the Token-Account Hijack Check entry only while hijack_check.mode is public (read live from config.json)."""
    try:
        import hijack_check_tg
        return hijack_check_tg.is_on()
    except Exception:
        return False


def sweepcheck_on():
    """Show the Sweeper-Bot Detector entry only while sweeper_check.mode is public (read live from config.json)."""
    try:
        import sweeper_check_tg
        return sweeper_check_tg.is_on()
    except Exception:
        return False


def entrymap_on():
    """Show the Holder Entry Map entry only while entry_map.mode is public (read live from config.json)."""
    try:
        import entry_map_tg
        return entry_map_tg.is_on()
    except Exception:
        return False


def taxpnl_on():
    """Show the Year-End PnL Helper entry only while pnl_helper.mode is public (read live from config.json)."""
    try:
        import pnl_helper_tg
        return pnl_helper_tg.is_on()
    except Exception:
        return False


def samedev_on():
    """Show the Same-Dev Bag Check entry only while same_dev.mode is public (read live from config.json)."""
    try:
        import same_dev_tg
        return same_dev_tg.is_on()
    except Exception:
        return False


def excessrent_on():
    """Show the Excess Rent Finder entry only while excess_rent.mode is public (read live from config.json)."""
    try:
        import excess_rent_tg
        return excess_rent_tg.is_on()
    except Exception:
        return False


def menu_buttons():
    by = {t["key"]: t for t in FREE_TOOLS}
    rows = [[_btn(by["xray"])], [_btn(by["audit"])],
            [_btn(by["rent"]), _btn(by["size"])], [_btn(by["feemeter"])], [_btn(by["academy"])]]
    if xcheck_on():
        rows.append([dict(XCHECK_BUTTON)])
    if ledger_on():
        import receipts_ledger_tg
        rows.append([dict(receipts_ledger_tg.MENU_BUTTON)])
    if botcheck_on():
        import fake_bot_detector_tg
        rows.append([dict(fake_bot_detector_tg.MENU_BUTTON)])
    if solname_on():
        import sol_name_check_tg
        rows.append([dict(sol_name_check_tg.MENU_BUTTON)])
    if peg_on():
        import stable_peg_tg
        rows.append([dict(stable_peg_tg.MENU_BUTTON)])
    if lendhealth_on():
        import lend_health_tg
        rows.append([dict(lend_health_tg.MENU_BUTTON)])
    if ask_on():
        import ask_costco_cat_tg
        rows.append([dict(ask_costco_cat_tg.MENU_BUTTON)])
    if shield_on():
        import agent_shield_tg
        rows.append([dict(agent_shield_tg.MENU_BUTTON)])
    if stock_on():
        import stock_check_tg
        rows.append([dict(stock_check_tg.MENU_BUTTON)])
    if bags_on():
        import honest_bags_tg
        rows.append([dict(honest_bags_tg.MENU_BUTTON)])
    if pguard_on():
        import program_guard_tg
        rows.append([dict(program_guard_tg.MENU_BUTTON)])
    if lstpeg_on():
        import lst_peg_tg
        rows.append([dict(lst_peg_tg.MENU_BUTTON)])
    if stakecheck_on():
        import stake_check_tg
        rows.append([dict(stake_check_tg.MENU_BUTTON)])
    if volxray_on():
        import volume_xray_tg
        rows.append([dict(volume_xray_tg.MENU_BUTTON)])
    if feetrail_on():
        import fee_trail_tg
        rows.append([dict(fee_trail_tg.MENU_BUTTON)])
    if exitladder_on():
        import exit_ladder_tg
        rows.append([dict(exit_ladder_tg.MENU_BUTTON)])
    if nonceguard_on():
        import nonce_guard_tg
        rows.append([dict(nonce_guard_tg.MENU_BUTTON)])
    if unlockwatch_on():
        import unlock_watch_tg
        rows.append([dict(unlock_watch_tg.MENU_BUTTON)])
    if sandwichcheck_on():
        import sandwich_check_tg
        rows.append([dict(sandwich_check_tg.MENU_BUTTON)])
    if feemeter_chat_on():
        import fee_meter_tg
        rows.append([dict(fee_meter_tg.MENU_BUTTON)])
    if walletradar_on():
        import wallet_radar_tg
        rows.append([dict(wallet_radar_tg.MENU_BUTTON)])
    if signdecoder_on():
        import sign_decoder_tg
        rows.append([dict(sign_decoder_tg.MENU_BUTTON)])
    if firstaid_on():
        import crypto_first_aid_tg
        rows.append([dict(crypto_first_aid_tg.MENU_BUTTON)])
    if rentreclaim_on():
        import rent_reclaim_tg
        rows.append([dict(rent_reclaim_tg.MENU_BUTTON)])
    if portscan_on():
        import portfolio_scan_tg
        rows.append([dict(portfolio_scan_tg.MENU_BUTTON)])
    if linkxray_on():
        import link_xray_tg
        rows.append([dict(link_xray_tg.MENU_BUTTON)])
    if copycat_on():
        import copycat_radar_tg
        rows.append([dict(copycat_radar_tg.MENU_BUTTON)])
    if bubblexray_on():
        import bubble_xray_tg
        rows.append([dict(bubble_xray_tg.MENU_BUTTON)])
    if launchradar_on():
        import launch_radar_tg
        rows.append([dict(launch_radar_tg.MENU_BUTTON)])
    if copyaudit_on():
        import copy_audit_tg
        rows.append([dict(copy_audit_tg.MENU_BUTTON)])
    if rugscore_on():
        import rug_check_scorecard_tg
        rows.append([dict(rug_check_scorecard_tg.MENU_BUTTON)])
    if safetyhub_on():
        import safety_hub_tg
        rows.append([dict(safety_hub_tg.MENU_BUTTON)])
    if poisonradar_on():
        import poison_radar_tg
        rows.append([dict(poison_radar_tg.MENU_BUTTON)])
    if tokenomics_on():
        import tokenomics_lab_tg
        rows.append([dict(tokenomics_lab_tg.MENU_BUTTON)])
    if rugsim_on():
        import rug_proof_sim_tg
        rows.append([dict(rug_proof_sim_tg.MENU_BUTTON)])
    if rfw_on():
        import red_flag_wall_tg
        rows.append([dict(red_flag_wall_tg.MENU_BUTTON)])
    if excessrent_on():
        import excess_rent_tg
        rows.append([dict(excess_rent_tg.MENU_BUTTON)])
    if samedev_on():
        import same_dev_tg
        rows.append([dict(same_dev_tg.MENU_BUTTON)])
    if taxpnl_on():
        import pnl_helper_tg
        rows.append([dict(pnl_helper_tg.MENU_BUTTON)])
    if entrymap_on():
        import entry_map_tg
        rows.append([dict(entry_map_tg.MENU_BUTTON)])
    if sweepcheck_on():
        import sweeper_check_tg
        rows.append([dict(sweeper_check_tg.MENU_BUTTON)])
    if hijackcheck_on():
        import hijack_check_tg
        rows.append([dict(hijack_check_tg.MENU_BUTTON)])
    if lpwatch_on():
        import lp_watch_tg
        rows.append([dict(lp_watch_tg.MENU_BUTTON)])
    if gradcheck_on():
        import grad_check_tg
        rows.append([dict(grad_check_tg.MENU_BUTTON)])
    if sellpressure_on():
        import sell_pressure_tg
        rows.append([dict(sell_pressure_tg.MENU_BUTTON)])
    if paircheck_on():
        import pair_check_tg
        rows.append([dict(pair_check_tg.MENU_BUTTON)])
    if giftcheck_on():
        import gift_check_tg
        rows.append([dict(gift_check_tg.MENU_BUTTON)])
    if lpowners_on():
        import lp_owners_tg
        rows.append([dict(lp_owners_tg.MENU_BUTTON)])
    if devcashout_on():
        import dev_cashout_tg
        rows.append([dict(dev_cashout_tg.MENU_BUTTON)])
    if metacheck_on():
        import meta_check_tg
        rows.append([dict(meta_check_tg.MENU_BUTTON)])
    if holderbreadth_on():
        import holder_breadth_tg
        rows.append([dict(holder_breadth_tg.MENU_BUTTON)])
    if poolcash_on():
        import pool_cash_tg
        rows.append([dict(pool_cash_tg.MENU_BUTTON)])
    if handedout_on():
        import handed_out_tg
        rows.append([dict(handed_out_tg.MENU_BUTTON)])
    if pairedwith_on():
        import paired_with_tg
        rows.append([dict(paired_with_tg.MENU_BUTTON)])
    if whataddress_on():
        import what_address_tg
        rows.append([dict(what_address_tg.MENU_BUTTON)])
    if frompeak_on():
        import from_peak_tg
        rows.append([dict(from_peak_tg.MENU_BUTTON)])
    if socialmatch_on():
        import social_match_tg
        rows.append([dict(social_match_tg.MENU_BUTTON)])
    if soldgone_on():
        import sold_gone_tg
        rows.append([dict(sold_gone_tg.MENU_BUTTON)])
    if quickflip_on():
        import quick_flip_tg
        rows.append([dict(quick_flip_tg.MENU_BUTTON)])
    if coinage_on():
        import coin_age_tg
        rows.append([dict(coin_age_tg.MENU_BUTTON)])
    if bigbuyers_on():
        import big_buyers_tg
        rows.append([dict(big_buyers_tg.MENU_BUTTON)])
    if detox_on():
        import spl_drain_tg
        rows.append([dict(spl_drain_tg.MENU_BUTTON)])
    if screenshot_check_on():
        import phishing_screenshot_tg
        rows.append([dict(phishing_screenshot_tg.MENU_BUTTON)])
    if bagwatch_on():
        import bag_watch_tg
        rows.append([dict(bag_watch_tg.MENU_BUTTON)])
    return {"inline_keyboard": rows}


def menu_text(help_text=None):
    lines = ["\U0001F431\U0001F6E1\uFE0F FREE COSTCO CAT TOOLS \U0001F447", "",
             "Tap a button below to open a free tool. No sign-up, no wallet connect, "
             "and never share your seed phrase. \U0001F48E", ""]
    for i, t in enumerate(FREE_TOOLS, 1):
        lines.append(f"{i}. {t['emoji']} {t['name']} (/{t['key']})")
        lines.append("   " + t["how"])
    lines += ["", "Shortcuts: /xray \u00B7 /audit \u00B7 /rent \u00B7 /size \u00B7 /feemeter \u00B7 /academy"]
    if xcheck_on():
        lines += ["", "🧾 X CA History: /xcheck @handle — see the contract addresses an X account posted and how those tokens turned out."]
    if ledger_on():
        lines += ["", "🧾 Receipts Ledger: /ledger handle (a caller's track record) · /receipts $TICKER (who pushed a token and how it ended) · /leaderboard (highest-risk callers)."]
    if botcheck_on():
        lines += ["", "\U0001F916 Bot Detector: /botcheck <link, GitHub, handle, or pitch> \u2014 scam risk score for a trading-bot offer (example: /botcheck guaranteed 10% daily AI bot)."]
    if solname_on():
        lines += ["", "\U0001F50E .SOL Name Check: /solname <name.sol or wallet> \u2014 see the exact wallet a .sol name pays and spot lookalike names (example: /solname bonfida.sol)."]
    if peg_on():
        lines += ["", "\U0001F4B5 Stablecoin Peg: /peg <ticker or mint> \u2014 see if a stablecoin is still worth $1 and spot copies using its ticker (example: /peg USDC; just /peg shows all)."]
    if lendhealth_on():
        lines += ["", "\U0001F3E6 Lend Health: /lendhealth <public wallet> \u2014 see how close a Jupiter Lend loan is to liquidation (example: /lendhealth HQYw7QyYPgx89KpQCPQpMqxacJbMfyyekx6hcTLsR91T)."]
    if ask_on():
        lines += ["", "\U0001F431 Ask Costco Cat: /ask <question> \u2014 ask in plain words about a saved caller or token (example: /ask is belemradio reliable?). Answers come only from the Receipts Ledger."]
    if shield_on():
        lines += ["", "\U0001F6E1\uFE0F Agent Shield: /shield <anything> \u2014 one quick safety check that picks the right tool for you (caller, token, .sol name, wallet, stablecoin, or bot pitch). Just /shield shows the Agent Shield status."]
    if stock_on():
        lines += ["", "\U0001F4C8 Tokenized Stock Check: /stock <ticker or mint> \u2014 see the real issuer mint for a tokenized stock and spot copies using its ticker (example: /stock TSLAx)."]
    if bags_on():
        lines += ["", "\U0001F392 Honest Bags: /bags <public wallet> \u2014 see a wallet's paper value vs what it could really get if sold right now, after liquidity and price impact (aliases /honestbags, /realvalue)."]
    if pguard_on():
        lines += ["", "\U0001F6E1\uFE0F Program Guard: /program <Program ID> \u2014 see if a Solana app's code is frozen forever, or who can still change it: one wallet, or a multisig / program admin (aliases /programguard, /pguard)."]
    if lstpeg_on():
        lines += ["", "\U0001F4C8 LST Peg Check: /lst [ticker or mint] \u2014 see if a staked SOL token (JitoSOL, mSOL, bSOL...) is trading at what it can redeem, and compare Sell Now vs Unstake (alias /lstpeg). Just /lst shows all."]
    if stakecheck_on():
        lines += ["", "\U0001FA7A Stake Check: /stake <wallet, stake account or validator> \u2014 check native SOL stake accounts (state, validator commission, delinquent voting, stake share, withdraw authority, lockup) or a validator's health (alias /stakecheck)."]
    if volxray_on():
        lines += ["", "\U0001F52C Volume X-Ray: /vol <token mint or ticker> \u2014 see if a token's trading volume looks real (organic) or fake (wash-traded by bots), from its last 300 trades (aliases /volxray, /wash)."]
    if feetrail_on():
        lines += ["", "\U0001F9FE Fee Trail: /feetrail <coin mint> \u2014 who gets the creator fees on a Pump.fun coin (alias /feetrace)."]
    if exitladder_on():
        lines += ["", "\U0001FA9C Exit Ladder: /exitladder <bankroll> <risk%> \u2014 plan position size + take-profit ladder (alias /ladder)."]
    if nonceguard_on():
        lines += ["", "\U0001F570\uFE0F Nonce Guard: /nonceguard <public wallet> \u2014 wallet takeover + durable nonce trap check."]
    lines += ["", FOOTER]
    text = "\n".join(lines)
    if help_text and len(text) + len(help_text) + 16 <= MAX_LEN:
        text += "\n\n\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\u2501\n\n" + help_text
    elif help_text:
        # Full /help (about 3,600 chars) does not fit under Telegram's 4,096 limit next to the menu,
        # so point to /help while still naming the bot commands /tools used to list.
        text += ("\n\nBot commands: /scan \u00B7 /check <CA> \u00B7 /bundle \u00B7 /watch <CA> \u00B7 /watchlist \u00B7 "
                 "/watchwallet \u00B7 /watchset \u00B7 /watchdigest\nFull bot command list: /help")
    return text


def shortcut_text(t):
    return (f"{t['emoji']} {t['name']}\n\n{t['how']}\n\nTap the button below to open it. "
            f"No wallet connect, and never share your seed phrase.\nType /tools to see all the free tools.\n\n{FOOTER}")


def on_command(b, st, msg, cmd):
    """Send the menu or a shortcut reply. Returns True (handled)."""
    import time
    if cmd == "tools":
        key, text, markup = "tools:menu", menu_text(b.TXT.get("help")), menu_buttons()
    else:
        t = SHORTCUTS[cmd]
        key, text, markup = "tools:" + cmd, shortcut_text(t), {"inline_keyboard": [[_btn(t)]]}
    now = time.time()
    if now - st["cooldowns"].get(key, 0) < b.CFG["command_cooldown_seconds"]:
        b.log("command_cooldown", cmd=cmd, key=key)
        return True
    st["cooldowns"][key] = now
    b.send(text, f"command:/{cmd}", reply_to=msg["message_id"], reply_markup=markup)
    return True
