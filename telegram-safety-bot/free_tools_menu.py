"""Free web tools menu for the Costco Cat group (added Dec 23 2026).

/tools  -> master Free Tools menu with clickable URL buttons, followed by the existing /help
           command list (older tests and members rely on /tools showing the bot commands).
/xray /audit /rent /size /feemeter /academy -> one-tool shortcut with a button that opens that tool.

/fees is deliberately NOT a shortcut: it is the existing SOL & ETH gas / pump.fun creator fee command.
Buttons are plain URL buttons: nothing connects a wallet and the bot collects nothing.
"""
import threading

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


def supplygap_on():
    """Show the Supply Gap Check entry only while supply_gap.mode is public (read live from config.json)."""
    try:
        import supply_gap_tg
        return supply_gap_tg.is_on()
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
    if supplygap_on():
        import supply_gap_tg
        rows.append([dict(supply_gap_tg.MENU_BUTTON)])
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
    try:   # Dec 29 2026: KOL Side-Wallet Finder, admins-only button while its mode is admins
        import kol_side_wallets_tg
        if kol_side_wallets_tg.mode() == "admins":
            rows.append([dict(kol_side_wallets_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("kol side wallets menu failed: %s\n" % type(e).__name__)
    try:   # Dec 29 2026: DeFi Protocol Health, admins-only button while its mode is admins (public shows via guided tools)
        import defi_health_tg
        if defi_health_tg.mode() == "admins":
            rows.append([dict(defi_health_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("defi health menu failed: %s\n" % type(e).__name__)
    try:   # Dec 29 2026: Real Yield Check, admins-only button while its mode is admins (public shows via guided tools)
        import real_yield_tg
        if real_yield_tg.mode() == "admins":
            rows.append([dict(real_yield_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("real yield menu failed: %s\n" % type(e).__name__)
    try:   # Dec 29 2026: Is It Down, admins-only button while its mode is admins (public shows via guided tools)
        import is_it_down_tg
        if is_it_down_tg.mode() == "admins":
            rows.append([dict(is_it_down_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("is it down menu failed: %s\n" % type(e).__name__)
    try:   # Dec 29 2026: After-the-Sale Check, admins-only button while its mode is admins (public shows via guided tools)
        import after_sale_tg
        if after_sale_tg.mode() == "admins":
            rows.append([dict(after_sale_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("after sale menu failed: %s\n" % type(e).__name__)
    try:   # Dec 29 2026: Bitcoin Public Key Exposure, admins-only button while its mode is admins
        import btc_quantum_tg
        if btc_quantum_tg.mode() == "admins":
            rows.append([dict(btc_quantum_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("btc quantum menu failed: %s\n" % type(e).__name__)
    try:   # Dec 29 2026: Stablecoin Supply Watch, admins-only button while its mode is admins
        import stablecoin_supply_tg
        if stablecoin_supply_tg.mode() == "admins":
            rows.append([dict(stablecoin_supply_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("stablecoin supply menu failed: %s\n" % type(e).__name__)
    try:   # Dec 29 2026: Crypto Fear & Greed, admins-only button while its mode is admins
        import fear_greed_tg
        if fear_greed_tg.mode() == "admins":
            rows.append([dict(fear_greed_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("fear greed menu failed: %s\n" % type(e).__name__)
    try:   # Dec 29 2026: Bitcoin Fees & Difficulty, admins-only button while its mode is admins
        import btc_fees_tg
        if btc_fees_tg.mode() == "admins":
            rows.append([dict(btc_fees_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("btc fees menu failed: %s\n" % type(e).__name__)
    try:   # Dec 29 2026: Chain Activity Board, admins-only button while its mode is admins
        import chain_activity_tg
        if chain_activity_tg.mode() == "admins":
            rows.append([dict(chain_activity_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("chain activity menu failed: %s\n" % type(e).__name__)
    try:   # Dec 29 2026: Bitcoin ETF Flows, admins-only button while its mode is admins
        import btc_etf_flows_tg
        if btc_etf_flows_tg.mode() == "admins":
            rows.append([dict(btc_etf_flows_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("btc etf flows menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Ethereum ETF Flows, admins-only button while its mode is admins
        import eth_etf_flows_tg
        if eth_etf_flows_tg.mode() == "admins":
            rows.append([dict(eth_etf_flows_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("eth etf flows menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Cooling-Off Check, admins-only button while its mode is admins
        import cooling_off_tg
        if cooling_off_tg.mode() == "admins":
            rows.append([dict(cooling_off_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("cooling off menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Solana ETF Flows, admins-only button while its mode is admins
        import sol_etf_flows_tg
        if sol_etf_flows_tg.mode() == "admins":
            rows.append([dict(sol_etf_flows_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("sol etf flows menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Crypto Market Overview, admins-only button while its mode is admins
        import market_overview_tg
        if market_overview_tg.mode() == "admins":
            rows.append([dict(market_overview_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("market overview menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Hyperliquid ETF Flows, admins-only button while its mode is admins
        import hype_etf_flows_tg
        if hype_etf_flows_tg.mode() == "admins":
            rows.append([dict(hype_etf_flows_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("hyperliquid etf flows menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Zcash ETF Flows, admins-only button while its mode is admins
        import zcash_etf_flows_tg
        if zcash_etf_flows_tg.mode() == "admins":
            rows.append([dict(zcash_etf_flows_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("zcash etf flows menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Personal Alerts button (hidden from members while admins-only, see grouped())
        import personal_alerts_tg
        if personal_alerts_tg.mode() in ("admins", "public"):
            rows.append([dict(personal_alerts_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("personal alerts menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Wallet Health Check, admins-only button while its mode is admins
        import wallet_health_tg
        if wallet_health_tg.mode() == "admins":
            rows.append([dict(wallet_health_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("wallet health menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Bitcoin Mining Pools, admins-only button while its mode is admins
        import mining_pools_tg
        if mining_pools_tg.mode() == "admins":
            rows.append([dict(mining_pools_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("mining pools menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Bitcoin Mempool Backlog, admins-only button while its mode is admins
        import btc_mempool_tg
        if btc_mempool_tg.mode() == "admins":
            rows.append([dict(btc_mempool_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("bitcoin mempool menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Chain TVL Board, admins-only button while its mode is admins
        import chain_tvl_tg
        if chain_tvl_tg.mode() == "admins":
            rows.append([dict(chain_tvl_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("chain TVL menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Stablecoin Chains, admins-only button while its mode is admins
        import stable_chains_tg
        if stable_chains_tg.mode() == "admins":
            rows.append([dict(stable_chains_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("stablecoin chains menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: DeFi TVL Trend, admins-only button while its mode is admins
        import tvl_trend_tg
        if tvl_trend_tg.mode() == "admins":
            rows.append([dict(tvl_trend_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("DeFi TVL trend menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Scam Message Check, admins-only button while its mode is admins
        import scam_message_tg
        if scam_message_tg.mode() == "admins":
            rows.append([dict(scam_message_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("scam message menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Position Size Check, admins-only button while its mode is admins
        import position_size_tg
        if position_size_tg.mode() == "admins":
            rows.append([dict(position_size_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("position size menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Before You Send Check, admins-only button while its mode is admins
        import before_send_tg
        if before_send_tg.mode() == "admins":
            rows.append([dict(before_send_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("before send menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Coin Value Check, admins-only button while its mode is admins
        import coin_value_tg
        if coin_value_tg.mode() == "admins":
            rows.append([dict(coin_value_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("coin value menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Price Change Check, admins-only button while its mode is admins
        import price_change_tg
        if price_change_tg.mode() == "admins":
            rows.append([dict(price_change_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("price change menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Deposit Network Check, admins-only button while its mode is admins
        import deposit_check_tg
        if deposit_check_tg.mode() == "admins":
            rows.append([dict(deposit_check_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("deposit check menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Average Buy Price, admins-only button while its mode is admins
        import average_buy_tg
        if average_buy_tg.mode() == "admins":
            rows.append([dict(average_buy_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("average buy menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Profit or Loss Check, admins-only button while its mode is admins
        import profit_loss_tg
        if profit_loss_tg.mode() == "admins":
            rows.append([dict(profit_loss_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("profit loss menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Buy Amount Check, admins-only button while its mode is admins
        import buy_amount_tg
        if buy_amount_tg.mode() == "admins":
            rows.append([dict(buy_amount_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("buy amount menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Lost Deposit Help, admins-only button while its mode is admins
        import lost_deposit_tg
        if lost_deposit_tg.mode() == "admins":
            rows.append([dict(lost_deposit_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("lost deposit menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Approval Basics, admins-only button while its mode is admins
        import approval_help_tg
        if approval_help_tg.mode() == "admins":
            rows.append([dict(approval_help_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("approval help menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Slippage Check, admins-only button while its mode is admins
        import slippage_check_tg
        if slippage_check_tg.mode() == "admins":
            rows.append([dict(slippage_check_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("slippage check menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Remote Access Warning, admins-only button while its mode is admins
        import remote_access_tg
        if remote_access_tg.mode() == "admins":
            rows.append([dict(remote_access_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("remote access menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: SIM Swap Warning, admins-only button while its mode is admins
        import sim_swap_tg
        if sim_swap_tg.mode() == "admins":
            rows.append([dict(sim_swap_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("sim swap menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Clipboard Swap Warning, admins-only button while its mode is admins
        import clipboard_swap_tg
        if clipboard_swap_tg.mode() == "admins":
            rows.append([dict(clipboard_swap_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("clipboard swap menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Fake Wallet App Warning, admins-only button while its mode is admins
        import fake_app_tg
        if fake_app_tg.mode() == "admins":
            rows.append([dict(fake_app_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("fake app menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Romance Scam Warning, admins-only button while its mode is admins
        import romance_scam_tg
        if romance_scam_tg.mode() == "admins":
            rows.append([dict(romance_scam_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("romance scam menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Task Scam Warning, admins-only button while its mode is admins
        import task_scam_tg
        if task_scam_tg.mode() == "admins":
            rows.append([dict(task_scam_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("task scam menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: QR Code Scam Warning, admins-only button while its mode is admins
        import qr_scam_tg
        if qr_scam_tg.mode() == "admins":
            rows.append([dict(qr_scam_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("qr scam menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: My Holdings, admins-only button while its mode is admins.
        # When public, guided_tools.menu_rows() already adds it, so only add it here while admins-only (no duplicate).
        import my_holdings_tg
        if my_holdings_tg.mode() == "admins":
            rows.append([dict(my_holdings_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("my holdings menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Buy Journal, admins-only button while its mode is admins
        import buy_journal_tg
        if buy_journal_tg.mode() == "admins":
            rows.append([dict(buy_journal_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("buy journal menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Address Book, admins-only button while its mode is admins
        import address_book_tg
        if address_book_tg.mode() == "admins":
            rows.append([dict(address_book_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("address book menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Price Targets, admins-only button while its mode is admins
        import price_targets_tg
        if price_targets_tg.mode() == "admins":
            rows.append([dict(price_targets_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("price targets menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: My Coins, admins-only button while its mode is admins
        import my_coins_tg
        if my_coins_tg.mode() == "admins":
            rows.append([dict(my_coins_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("my coins menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Portfolio Mix, admins-only button while its mode is admins
        import portfolio_mix_tg
        if portfolio_mix_tg.mode() == "admins":
            rows.append([dict(portfolio_mix_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("portfolio mix menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: DCA Planner, admins-only button while its mode is admins
        import dca_plan_tg
        if dca_plan_tg.mode() == "admins":
            rows.append([dict(dca_plan_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("dca planner menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Rebalance Check, admins-only button while its mode is admins
        import rebalance_tg
        if rebalance_tg.mode() == "admins":
            rows.append([dict(rebalance_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("rebalance menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Savings Goal, admins-only button while its mode is admins
        import savings_goal_tg
        if savings_goal_tg.mode() == "admins":
            rows.append([dict(savings_goal_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("savingsgoal menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Coin Converter, admins-only button while its mode is admins
        import coin_convert_tg
        if coin_convert_tg.mode() == "admins":
            rows.append([dict(coin_convert_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("coinconvert menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Sell Journal, admins-only button while its mode is admins
        import sell_journal_tg
        if sell_journal_tg.mode() == "admins":
            rows.append([dict(sell_journal_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("selljournal menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Trade Plan, admins-only button while its mode is admins
        import trade_plan_tg
        if trade_plan_tg.mode() == "admins":
            rows.append([dict(trade_plan_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("tradeplan menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Coin Compare, admins-only button while its mode is admins
        import coin_compare_tg
        if coin_compare_tg.mode() == "admins":
            rows.append([dict(coin_compare_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("coincompare menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Coin Notes, admins-only button while its mode is admins
        import coin_notes_tg
        if coin_notes_tg.mode() == "admins":
            rows.append([dict(coin_notes_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("coinnotes menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Realized Gain, admins-only button while its mode is admins
        import realized_gain_tg
        if realized_gain_tg.mode() == "admins":
            rows.append([dict(realized_gain_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("realizedgain menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Token Safety Scanner, admins-only button while its mode is admins
        import token_scanner_tg
        if token_scanner_tg.mode() == "admins":
            rows.append([dict(token_scanner_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("token scanner menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Transaction Explainer, admins-only button while its mode is admins
        import tx_explainer_tg
        if tx_explainer_tg.mode() == "admins":
            rows.append([dict(tx_explainer_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("tx explainer menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Crypto Safety Academy, admins-only button while its mode is admins
        import crypto_academy_tg
        if crypto_academy_tg.mode() == "admins":
            rows.append([dict(crypto_academy_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("crypto academy menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Copycat & Rug Radar, admins-only button (always admins-only)
        import copycat_rug_radar_tg
        if copycat_rug_radar_tg.mode() in ("admins", "public"):   # v3: public = members too (private chat only)
            rows.append([dict(copycat_rug_radar_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("copycat rug radar menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: $CCAT Holder & Big-Buy Tracker button (KEP-607b: shown to everyone)
        import holder_tracker_tg
        if holder_tracker_tg.mode() == "admins":
            rows.append([dict(holder_tracker_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("holder tracker menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Scam Report Desk, admins-only button while its mode is admins
        import scam_report_desk_tg
        if scam_report_desk_tg.mode() == "admins":
            rows.append([dict(scam_report_desk_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("scam report desk menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: New Member Onboarding Wizard, admins-only button while its mode is admins
        import onboarding_wizard_tg
        if onboarding_wizard_tg.mode() == "admins":
            rows.append([dict(onboarding_wizard_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("onboarding wizard menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Wallet Profit & Loss Tracker, admins-only button while its mode is admins
        import wallet_pnl_tg
        if wallet_pnl_tg.mode() == "admins":
            rows.append([dict(wallet_pnl_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("wallet pnl menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Safe First Buy of $CCAT, admins-only button while its mode is admins
        import first_buy_tg
        if first_buy_tg.mode() == "admins":
            rows.append([dict(first_buy_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("first buy menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Safe Swap Route Checker, admins-only button while its mode is admins
        import route_check_tg
        if route_check_tg.mode() == "admins":
            rows.append([dict(route_check_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("route check menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Portfolio Stress Test, admins-only button while its mode is admins
        import stress_test_tg
        if stress_test_tg.mode() == "admins":
            rows.append([dict(stress_test_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("stress test menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Security Checkup, admins-only button while its mode is admins
        import security_checkup_tg
        if security_checkup_tg.mode() == "admins":
            rows.append([dict(security_checkup_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("security checkup menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Solana Momentum Board + $CCAT Pool Pulse, admins-only button while its mode is admins
        import momentum_board_tg
        if momentum_board_tg.mode() == "admins":
            rows.append([dict(momentum_board_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("momentum board menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Daily Cat Streak, admins-only button while its mode is admins
        import daily_streak_tg
        if daily_streak_tg.mode() == "admins":
            rows.append([dict(daily_streak_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("daily streak menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Peer Value Check, admins-only button while its mode is admins
        import peer_value_tg
        if peer_value_tg.mode() == "admins":
            rows.append([dict(peer_value_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("peer value menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Is This Platform Legit?, admins-only button while its mode is admins
        import platform_check_tg
        if platform_check_tg.mode() == "admins":
            rows.append([dict(platform_check_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("platform check menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Cat Caption Contest, admins-only button while its mode is admins
        import caption_contest_tg
        if caption_contest_tg.mode() == "admins":
            rows.append([dict(caption_contest_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("caption contest menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Token Page Trainer, admins-only button while its mode is admins
        import token_page_trainer_tg
        if token_page_trainer_tg.mode() == "admins":
            rows.append([dict(token_page_trainer_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("token page trainer menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: $COST Rewards Check, admins-only button while its mode is admins
        import rewards_check_tg
        if rewards_check_tg.mode() == "admins":
            rows.append([dict(rewards_check_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("rewards check menu failed: %s\n" % type(e).__name__)
    try:   # Dec 30 2026: Crypto Tax Basics, admins-only button while its mode is admins
        import crypto_tax_basics_tg
        if crypto_tax_basics_tg.mode() == "admins":
            rows.append([dict(crypto_tax_basics_tg.MENU_BUTTON)])
    except Exception as e:
        import sys
        sys.stderr.write("crypto tax basics menu failed: %s\n" % type(e).__name__)
    try:   # Dec 29 2026: guided tools, one button each (no extra menu text)
        import guided_tools
        rows += guided_tools.menu_rows()
    except Exception as e:
        import sys
        sys.stderr.write("guided_tools menu failed: %s\n" % type(e).__name__)
    return {"inline_keyboard": rows}


# Dec 29 2026: /tools shows a few categories instead of ~73 buttons. Tap a category -> its tools + a Back button
# (the same message is edited, so every tool is 2 taps away). Any button not listed below lands in "More tools",
# so a new tool is never unreachable.
CATEGORIES = [
    ("safety", "\U0001F6E1\uFE0F Scam & Link Safety",
     ("link-xray.apps", "ccat-wallet-audit.apps", "linkxray", "psc", "signdecoder", "shield", "pguard", "nonceguard",
      "hackradar", "freeze", "isitdown",
      "sweepcheck", "detox", "poisonradar", "botcheck", "solname", "xcheck", "whataddress", "firstaid", "explaintx", "safetyhub", "scamdesk", "platformcheck")),
    ("coin", "\U0001F50E Is This Coin Safe?",
     ("rugscore", "apecheck", "samedev", "lpowners", "lpwatch", "hijackcheck", "metacheck", "socialmatch", "devcashout",
      "handedout", "copycat", "radar", "tokenomics", "unlockwatch", "poolcash", "pairedwith", "paircheck", "coinage", "supplygap", "gradcheck",
      "launchradar", "delistboard")),
    ("holders", "\U0001F465 Holders & Trading Activity",
     ("holdertrack", "bubblexray", "holderbreadth", "bigbuyers", "quickflip", "soldgone", "sellpressure", "giftcheck", "volxray",
      "entrymap", "frompeak", "sandwichcheck", "feetrail")),
    ("wallet", "\U0001F45B Your Wallet & Bags",
     ("rewards", "stresstest", "sidewallets", "holderrank", "bagwatch", "walletage", "importlist", "solana-rent-checker.apps", "rentreclaim", "excessrent",
      "portscan", "bags", "walletradar", "copyaudit", "taxpnl", "ledger", "btcquantum", "walletcheck", "myholdings", "buyjournal", "addressbook", "pricetarget", "mycoins", "portfoliomix", "dcaplan", "rebalance", "savingsgoal", "coinconvert", "selljournal", "tradeplan", "coincompare", "coinnotes", "realizedgain", "walletpnl")),
    ("trade", "\U0001F4C8 Trading, Fees & Prices",
     ("routecheck", "peervalue", "momentum", "position-size-calc.apps", "fee-meter.apps", "feemeter", "exitladder", "stock", "peg", "lstpeg", "stakecheck",
      "lendhealth",
      "protocolhealth", "realyield", "aftersale", "stablesupply", "feargreed", "btcfees", "chainactivity", "etfflows", "etheflows", "coolingoff", "soleflows", "marketoverview", "hypflows", "zecflows", "miningpools", "btcmempool", "chaintvl", "stablechains", "tvltrend")),
    ("learn", "\U0001F393 Learn & Ask", ("scam-academy.apps", "askccat", "rugsim", "rfw", "cryptoacademy", "newhere", "firstbuy", "checkup", "streak", "captions", "tokenpage", "cryptotax")),
]
MORE = ("more", "\U0001F9F0 More tools")
BACK = {"text": "\u2B05\uFE0F Back to all categories", "callback_data": "tools:home"}


def _button_key(b):
    cd = b.get("callback_data")
    if cd:
        return str(cd).split(":", 1)[0]
    url = str(b.get("url") or "")
    host = url.split("://", 1)[-1].split("/", 1)[0]
    return host.rsplit(".grok.bot", 1)[0] if host.endswith(".grok.bot") else host


def _viewer_admin(uid):
    try:
        import bot
        return int(uid) in set(bot.admin_ids())
    except Exception:  # noqa: BLE001
        return False


VIEWER = threading.local()


def _hide_admins_only_defi():
    """DH-L4: while defi_health is admins-only, hide its button unless the viewer is an admin in a private chat.
    A group menu is shared by everyone, so it is hidden there too."""
    try:
        import defi_health_tg
        if defi_health_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))


def _hide_admins_only_real_yield():
    """While real_yield is admins-only, hide its button unless the viewer is an admin in a private chat.
    A group menu is shared by everyone, so it is hidden there too (same rule as DH-L4)."""
    try:
        import real_yield_tg
        if real_yield_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))


def _hide_admins_only_is_it_down():
    """While is_it_down is admins-only, hide its button unless the viewer is an admin in a private chat.
    A group menu is shared by everyone, so it is hidden there too (same rule as DH-L4)."""
    try:
        import is_it_down_tg
        if is_it_down_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))


def _hide_admins_only_after_sale():
    """While after_sale is admins-only, hide its button unless the viewer is an admin in a private chat.
    A group menu is shared by everyone, so it is hidden there too (same rule as Is It Down)."""
    try:
        import after_sale_tg
        if after_sale_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))


def _hide_admins_only_btc_quantum():
    """While btc_quantum is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import btc_quantum_tg
        if btc_quantum_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))


def _hide_admins_only_stablecoin_supply():
    """While stablecoin_supply is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import stablecoin_supply_tg
        if stablecoin_supply_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))


def _hide_admins_only_fear_greed():
    """While fear_greed is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import fear_greed_tg
        if fear_greed_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))


def _hide_admins_only_btc_fees():
    """While btc_fees is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import btc_fees_tg
        if btc_fees_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))


def _hide_admins_only_chain_activity():
    """While chain_activity is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import chain_activity_tg
        if chain_activity_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))


def _hide_admins_only_btc_etf_flows():
    """While btc_etf_flows is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import btc_etf_flows_tg
        if btc_etf_flows_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))


def _hide_admins_only_eth_etf_flows():
    """While eth_etf_flows is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import eth_etf_flows_tg
        if eth_etf_flows_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))


def _hide_admins_only_cooling_off():
    """While cooling_off is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import cooling_off_tg
        if cooling_off_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))


def _hide_admins_only_sol_etf_flows():
    """While sol_etf_flows is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import sol_etf_flows_tg
        if sol_etf_flows_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))


def _hide_admins_only_market_overview():
    """While market_overview is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import market_overview_tg
        if market_overview_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))


def _hide_admins_only_personal_alerts():
    """While personal_alerts is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import personal_alerts_tg
        if personal_alerts_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))


def _hide_admins_only_hype_etf_flows():
    """While hype_etf_flows is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import hype_etf_flows_tg
        if hype_etf_flows_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))


def _hide_admins_only_zcash_etf_flows():
    """While zcash_etf_flows is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import zcash_etf_flows_tg
        if zcash_etf_flows_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))


def _hide_admins_only_wallet_health():
    """While wallet_health is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import wallet_health_tg
        if wallet_health_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))

def _hide_admins_only_mining_pools():
    """While mining_pools is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import mining_pools_tg
        if mining_pools_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))

def _hide_admins_only_btc_mempool():
    """While btc_mempool is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import btc_mempool_tg
        if btc_mempool_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))

def _hide_admins_only_chain_tvl():
    """While chain_tvl is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import chain_tvl_tg
        if chain_tvl_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))

def _hide_admins_only_stable_chains():
    """While stable_chains is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import stable_chains_tg
        if stable_chains_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))

def _hide_admins_only_tvl_trend():
    """While tvl_trend is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import tvl_trend_tg
        if tvl_trend_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))

def _hide_admins_only_scam_message():
    """While scam_message is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import scam_message_tg
        if scam_message_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))

def _hide_admins_only_position_size():
    """While position_size is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import position_size_tg
        if position_size_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))

def _hide_admins_only_before_send():
    """While before_send is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import before_send_tg
        if before_send_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))

def _hide_admins_only_coin_value():
    """While coin_value is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import coin_value_tg
        if coin_value_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))

def _hide_admins_only_price_change():
    """While price_change is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import price_change_tg
        if price_change_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))

def _hide_admins_only_deposit_check():
    """While deposit_check is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import deposit_check_tg
        if deposit_check_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))

def _hide_admins_only_average_buy():
    """While average_buy is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import average_buy_tg
        if average_buy_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))

def _hide_admins_only_profit_loss():
    """While profit_loss is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import profit_loss_tg
        if profit_loss_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))

def _hide_admins_only_buy_amount():
    """While buy_amount is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import buy_amount_tg
        if buy_amount_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))

def _hide_admins_only_lost_deposit():
    """While lost_deposit is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import lost_deposit_tg
        if lost_deposit_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))

def _hide_admins_only_approval_help():
    """While approval_help is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import approval_help_tg
        if approval_help_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))

def _hide_admins_only_slippage_check():
    """While slippage_check is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import slippage_check_tg
        if slippage_check_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))

def _hide_admins_only_remote_access():
    """While remote_access is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import remote_access_tg
        if remote_access_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))

def _hide_admins_only_sim_swap():
    """While sim_swap is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import sim_swap_tg
        if sim_swap_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))

def _hide_admins_only_clipboard_swap():
    """While clipboard_swap is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import clipboard_swap_tg
        if clipboard_swap_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))

def _hide_admins_only_fake_app():
    """While fake_app is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import fake_app_tg
        if fake_app_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))

def _hide_admins_only_romance_scam():
    """While romance_scam is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import romance_scam_tg
        if romance_scam_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))

def _hide_admins_only_task_scam():
    """While task_scam is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import task_scam_tg
        if task_scam_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))
















def _hide_admins_only_realizedgain():
    """While realizedgain is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import realized_gain_tg
        if realized_gain_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))

def _hide_admins_only_coinnotes():
    """While coinnotes is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import coin_notes_tg
        if coin_notes_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))

def _hide_admins_only_coincompare():
    """While coincompare is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import coin_compare_tg
        if coin_compare_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))

def _hide_admins_only_tradeplan():
    """While tradeplan is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import trade_plan_tg
        if trade_plan_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))

def _hide_admins_only_selljournal():
    """While selljournal is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import sell_journal_tg
        if sell_journal_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))

def _hide_admins_only_coinconvert():
    """While coinconvert is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import coin_convert_tg
        if coin_convert_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))

def _hide_admins_only_savingsgoal():
    """While savingsgoal is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import savings_goal_tg
        if savings_goal_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))

def _hide_admins_only_rebalance():
    """While rebalance is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import rebalance_tg
        if rebalance_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))

def _hide_admins_only_dca_plan():
    """While dca_plan is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import dca_plan_tg
        if dca_plan_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))

def _hide_admins_only_portfolio_mix():
    """While portfolio_mix is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import portfolio_mix_tg
        if portfolio_mix_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))

def _hide_admins_only_my_coins():
    """While my_coins is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import my_coins_tg
        if my_coins_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))

def _hide_admins_only_price_targets():
    """While price_targets is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import price_targets_tg
        if price_targets_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))

def _hide_admins_only_address_book():
    """While address_book is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import address_book_tg
        if address_book_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))

def _hide_admins_only_buy_journal():
    """While buy_journal is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import buy_journal_tg
        if buy_journal_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))

def _hide_admins_only_my_holdings():
    """While my_holdings is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import my_holdings_tg
        if my_holdings_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))

def _hide_admins_only_qr_scam():
    """While qr_scam is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import qr_scam_tg
        if qr_scam_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))

def _hide_admins_only_holder_tracker():
    """KEP-607b (Dec 30 2026): the $CCAT Holder & Big-Buy Tracker button is shown to everyone while the tracker is
    not off. Admins and verified $CCAT holders get the board; anyone else who taps it gets a friendly prompt to
    verify in a private chat with /holders <public wallet>. Hidden only when the tracker is off."""
    try:
        import holder_tracker_tg
        return holder_tracker_tg.mode() == "off"
    except Exception:  # noqa: BLE001
        return True


def _hide_admins_only_rug_radar():
    """Hide the Copycat & Rug Radar button outside private chats. While admins-only, also hide it from non-admins.
    v3: when mode is public, members see it in their private chat with the bot."""
    try:
        import copycat_rug_radar_tg
        m = copycat_rug_radar_tg.mode()
        if m == "off":
            return True
    except Exception:  # noqa: BLE001
        return True
    v = getattr(VIEWER, "info", None)
    if not (v and v.get("private")):
        return True
    return m != "public" and not v.get("admin")


def _hide_admins_only_token_scanner():
    """While token_scanner is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import token_scanner_tg
        if token_scanner_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))

def _hide_admins_only_scam_report_desk():
    """While scam_report_desk is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import scam_report_desk_tg
        if scam_report_desk_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))

def _hide_admins_only_tx_explainer():
    """While tx_explainer is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import tx_explainer_tg
        if tx_explainer_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return True   # v3 issue 27: if the check fails, hide the admins-only button
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))


def _hide_admins_only_crypto_academy():
    """While crypto_academy is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import crypto_academy_tg
        if crypto_academy_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))


def _hide_admins_only_onboarding_wizard():
    """While the onboarding wizard is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import onboarding_wizard_tg
        if onboarding_wizard_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))


def _hide_admins_only_wallet_pnl():
    """While Wallet Profit & Loss is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import wallet_pnl_tg
        if wallet_pnl_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))


def _hide_admins_only_first_buy():
    """While Safe First Buy of $CCAT is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import first_buy_tg
        if first_buy_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))


def _hide_admins_only_route_check():
    """While the Safe Swap Route Checker is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import route_check_tg
        if route_check_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))


def _hide_admins_only_momentum():
    """While the Momentum Board is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import momentum_board_tg
        if momentum_board_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))


def _hide_admins_only_peer_value():
    """While Peer Value Check is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import peer_value_tg
        if peer_value_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))


def _hide_admins_only_stress_test():
    """While the Portfolio Stress Test is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import stress_test_tg
        if stress_test_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))


def _hide_admins_only_security_checkup():
    """While the Security Checkup is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import security_checkup_tg
        if security_checkup_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))


def _hide_admins_only_daily_streak():
    """While Daily Cat Streak is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import daily_streak_tg
        if daily_streak_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))


def _hide_admins_only_platform_check():
    """While Is This Platform Legit? is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import platform_check_tg
        if platform_check_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))


def _hide_admins_only_caption_contest():
    """While Cat Caption Contest is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import caption_contest_tg
        if caption_contest_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))


def _hide_admins_only_token_page_trainer():
    """While the Token Page Trainer is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import token_page_trainer_tg
        if token_page_trainer_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))


def _hide_admins_only_rewards_check():
    """While $COST Rewards Check is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import rewards_check_tg
        if rewards_check_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))


def _hide_admins_only_crypto_tax_basics():
    """While Crypto Tax Basics is admins-only, hide its button unless the viewer is an admin in a private chat."""
    try:
        import crypto_tax_basics_tg
        if crypto_tax_basics_tg.mode() != "admins":
            return False
    except Exception:  # noqa: BLE001
        return False
    v = getattr(VIEWER, "info", None)
    return not (v and v.get("private") and v.get("admin"))


def grouped(viewer=None):
    """[(cat_id, label, [buttons])] for the tools that are on right now. Empty categories are left out."""
    if viewer is not None:
        VIEWER.info = viewer
    flat = [b for row in menu_buttons()["inline_keyboard"] for b in row]
    if _hide_admins_only_defi():
        flat = [b for b in flat if b.get("callback_data") != "protocolhealth:open"]
    if _hide_admins_only_real_yield():
        flat = [b for b in flat if b.get("callback_data") != "realyield:open"]
    if _hide_admins_only_is_it_down():
        flat = [b for b in flat if b.get("callback_data") != "isitdown:open"]
    if _hide_admins_only_after_sale():
        flat = [b for b in flat if b.get("callback_data") != "aftersale:open"]
    if _hide_admins_only_btc_quantum():
        flat = [b for b in flat if b.get("callback_data") != "btcquantum:open"]
    if _hide_admins_only_stablecoin_supply():
        flat = [b for b in flat if b.get("callback_data") != "stablesupply:open"]
    if _hide_admins_only_fear_greed():
        flat = [b for b in flat if b.get("callback_data") != "feargreed:open"]
    if _hide_admins_only_btc_fees():
        flat = [b for b in flat if b.get("callback_data") != "btcfees:open"]
    if _hide_admins_only_chain_activity():
        flat = [b for b in flat if b.get("callback_data") != "chainactivity:open"]
    if _hide_admins_only_btc_etf_flows():
        flat = [b for b in flat if b.get("callback_data") != "etfflows:open"]
    if _hide_admins_only_eth_etf_flows():
        flat = [b for b in flat if b.get("callback_data") != "etheflows:open"]
    if _hide_admins_only_cooling_off():
        flat = [b for b in flat if b.get("callback_data") != "coolingoff:open"]
    if _hide_admins_only_sol_etf_flows():
        flat = [b for b in flat if b.get("callback_data") != "soleflows:open"]
    if _hide_admins_only_market_overview():
        flat = [b for b in flat if b.get("callback_data") != "marketoverview:open"]
    if _hide_admins_only_hype_etf_flows():
        flat = [b for b in flat if b.get("callback_data") != "hypflows:open"]
    if _hide_admins_only_zcash_etf_flows():
        flat = [b for b in flat if b.get("callback_data") != "zecflows:open"]
    if _hide_admins_only_personal_alerts():
        flat = [b for b in flat if b.get("callback_data") != "alerts:open"]
    if _hide_admins_only_wallet_health():
        flat = [b for b in flat if b.get("callback_data") != "walletcheck:open"]
    if _hide_admins_only_mining_pools():
        flat = [b for b in flat if b.get("callback_data") != "miningpools:open"]
    if _hide_admins_only_btc_mempool():
        flat = [b for b in flat if b.get("callback_data") != "btcmempool:open"]
    if _hide_admins_only_chain_tvl():
        flat = [b for b in flat if b.get("callback_data") != "chaintvl:open"]
    if _hide_admins_only_stable_chains():
        flat = [b for b in flat if b.get("callback_data") != "stablechains:open"]
    if _hide_admins_only_tvl_trend():
        flat = [b for b in flat if b.get("callback_data") != "tvltrend:open"]
    if _hide_admins_only_scam_message():
        flat = [b for b in flat if b.get("callback_data") != "scammsg:open"]
    if _hide_admins_only_position_size():
        flat = [b for b in flat if b.get("callback_data") != "positionsize:open"]
    if _hide_admins_only_before_send():
        flat = [b for b in flat if b.get("callback_data") != "beforesend:open"]
    if _hide_admins_only_coin_value():
        flat = [b for b in flat if b.get("callback_data") != "coinvalue:open"]
    if _hide_admins_only_price_change():
        flat = [b for b in flat if b.get("callback_data") != "pricechange:open"]
    if _hide_admins_only_deposit_check():
        flat = [b for b in flat if b.get("callback_data") != "depositcheck:open"]
    if _hide_admins_only_average_buy():
        flat = [b for b in flat if b.get("callback_data") != "averagebuy:open"]
    if _hide_admins_only_profit_loss():
        flat = [b for b in flat if b.get("callback_data") != "profitloss:open"]
    if _hide_admins_only_buy_amount():
        flat = [b for b in flat if b.get("callback_data") != "buyamount:open"]
    if _hide_admins_only_lost_deposit():
        flat = [b for b in flat if b.get("callback_data") != "lostdeposit:open"]
    if _hide_admins_only_approval_help():
        flat = [b for b in flat if b.get("callback_data") != "approvalhelp:open"]
    if _hide_admins_only_slippage_check():
        flat = [b for b in flat if b.get("callback_data") != "slippagecalc:open"]
    if _hide_admins_only_remote_access():
        flat = [b for b in flat if b.get("callback_data") != "remoteaccess:open"]
    if _hide_admins_only_sim_swap():
        flat = [b for b in flat if b.get("callback_data") != "simswap:open"]
    if _hide_admins_only_clipboard_swap():
        flat = [b for b in flat if b.get("callback_data") != "clipboard:open"]
    if _hide_admins_only_fake_app():
        flat = [b for b in flat if b.get("callback_data") != "fakeapp:open"]
    if _hide_admins_only_romance_scam():
        flat = [b for b in flat if b.get("callback_data") != "romancescam:open"]
    if _hide_admins_only_task_scam():
        flat = [b for b in flat if b.get("callback_data") != "taskscam:open"]
    if _hide_admins_only_qr_scam():
        flat = [b for b in flat if b.get("callback_data") != "qrscam:open"]
    if _hide_admins_only_my_holdings():
        flat = [b for b in flat if b.get("callback_data") != "myholdings:open"]
    if _hide_admins_only_buy_journal():
        flat = [b for b in flat if b.get("callback_data") != "buyjournal:open"]
    if _hide_admins_only_address_book():
        flat = [b for b in flat if b.get("callback_data") != "addressbook:open"]
    if _hide_admins_only_price_targets():
        flat = [b for b in flat if b.get("callback_data") != "pricetarget:open"]
    if _hide_admins_only_my_coins():
        flat = [b for b in flat if b.get("callback_data") != "mycoins:open"]
    if _hide_admins_only_portfolio_mix():
        flat = [b for b in flat if b.get("callback_data") != "portfoliomix:open"]
    if _hide_admins_only_dca_plan():
        flat = [b for b in flat if b.get("callback_data") != "dcaplan:open"]
    if _hide_admins_only_rebalance():
        flat = [b for b in flat if b.get("callback_data") != "rebalance:open"]
    if _hide_admins_only_savingsgoal():
        flat = [b for b in flat if b.get("callback_data") != "savingsgoal:open"]
    if _hide_admins_only_coinconvert():
        flat = [b for b in flat if b.get("callback_data") != "coinconvert:open"]
    if _hide_admins_only_selljournal():
        flat = [b for b in flat if b.get("callback_data") != "selljournal:open"]
    if _hide_admins_only_tradeplan():
        flat = [b for b in flat if b.get("callback_data") != "tradeplan:open"]
    if _hide_admins_only_coincompare():
        flat = [b for b in flat if b.get("callback_data") != "coincompare:open"]
    if _hide_admins_only_coinnotes():
        flat = [b for b in flat if b.get("callback_data") != "coinnotes:open"]
    if _hide_admins_only_realizedgain():
        flat = [b for b in flat if b.get("callback_data") != "realizedgain:open"]
    if _hide_admins_only_token_scanner():
        flat = [b for b in flat if b.get("callback_data") != "safescan:open"]
    if _hide_admins_only_tx_explainer():
        flat = [b for b in flat if b.get("callback_data") != "explaintx:open"]
    if _hide_admins_only_crypto_academy():
        flat = [b for b in flat if b.get("callback_data") != "cryptoacademy:open"]
    if _hide_admins_only_crypto_tax_basics():
        flat = [b for b in flat if b.get("callback_data") != "cryptotax:open"]
    if _hide_admins_only_rewards_check():
        flat = [b for b in flat if b.get("callback_data") != "rewards:open"]
    if _hide_admins_only_token_page_trainer():
        flat = [b for b in flat if b.get("callback_data") != "tokenpage:open"]
    if _hide_admins_only_caption_contest():
        flat = [b for b in flat if b.get("callback_data") != "captions:open"]
    if _hide_admins_only_platform_check():
        flat = [b for b in flat if b.get("callback_data") != "platformcheck:open"]
    if _hide_admins_only_daily_streak():
        flat = [b for b in flat if b.get("callback_data") != "streak:open"]
    if _hide_admins_only_security_checkup():
        flat = [b for b in flat if b.get("callback_data") != "checkup:open"]
    if _hide_admins_only_onboarding_wizard():
        flat = [b for b in flat if b.get("callback_data") != "newhere:open"]
    if _hide_admins_only_wallet_pnl():
        flat = [b for b in flat if b.get("callback_data") != "walletpnl:open"]
    if _hide_admins_only_first_buy():
        flat = [b for b in flat if b.get("callback_data") != "firstbuy:open"]
    if _hide_admins_only_route_check():
        flat = [b for b in flat if b.get("callback_data") != "routecheck:open"]
    if _hide_admins_only_stress_test():
        flat = [b for b in flat if b.get("callback_data") != "stresstest:open"]
    if _hide_admins_only_peer_value():
        flat = [b for b in flat if b.get("callback_data") != "peervalue:open"]
    if _hide_admins_only_momentum():
        flat = [b for b in flat if b.get("callback_data") != "momentum:open"]
    if _hide_admins_only_rug_radar():
        flat = [b for b in flat if b.get("callback_data") != "radar:open"]
    if _hide_admins_only_holder_tracker():
        flat = [b for b in flat if b.get("callback_data") != "holdertrack:open"]
    if _hide_admins_only_scam_report_desk():
        flat = [b for b in flat if b.get("callback_data") != "scamdesk:open"]
    where = {}
    for cid, _label, keys in CATEGORIES:
        for k in keys:
            where.setdefault(k, cid)
    out = {cid: [] for cid, _l, _k in CATEGORIES}
    out[MORE[0]] = []
    for b in flat:
        out[where.get(_button_key(b), MORE[0])].append(b)
    cats = [(cid, label, out[cid]) for cid, label, _k in CATEGORIES] + [(MORE[0], MORE[1], out[MORE[0]])]
    return [c for c in cats if c[2]]


def category_buttons():
    """The /tools main keyboard: one button per category (with how many tools it has)."""
    return {"inline_keyboard": [[{"text": "%s (%d)" % (label, len(btns)), "callback_data": "tools:cat:" + cid}]
                                for cid, label, btns in grouped()]}


def category_markup(cid):
    for c, _label, btns in grouped():
        if c == cid:
            return {"inline_keyboard": [[dict(b)] for b in btns] + [[dict(BACK)]]}
    return None


_taps = {}


def on_menu_callback(b, cb):
    """Category / Back taps on the /tools message: edit that message's buttons in place."""
    import time
    data = str(cb.get("data") or "")
    msg = cb.get("message") or {}
    uid = (cb.get("from") or {}).get("id") or 0
    VIEWER.info = {"private": (msg.get("chat") or {}).get("type") == "private",
                   "admin": _viewer_admin(uid)}
    now = time.monotonic()
    if len(_taps) > 5000:
        _taps.clear()
    fast = now - _taps.get(uid, 0) < 0.7
    _taps[uid] = now
    if data == "tools:home":
        markup, note = category_buttons(), "All categories"
    elif data.startswith("tools:cat:"):
        markup = category_markup(data[len("tools:cat:"):])
        note = "Tap a tool" if markup else "That list changed, type /tools again"
    else:
        markup, note = None, "Type /tools again"
    try:
        b.act("answerCallbackQuery", "tools_menu_ack", callback_query_id=cb.get("id"), text=note)
    except Exception as e:  # noqa: BLE001
        b.log("tools_menu_ack_error", error=type(e).__name__)
    if fast or markup is None or not msg.get("message_id") or not (msg.get("chat") or {}).get("id"):
        return True
    b.act("editMessageReplyMarkup", "tools_menu:" + data[:30], chat_id=msg["chat"]["id"],
          message_id=msg["message_id"], reply_markup=markup)
    return True


def menu_text(help_text=None):
    lines = ["\U0001F431\U0001F6E1\uFE0F FREE COSTCO CAT TOOLS \U0001F447", "",
             "Tap a category below to open its tools. No sign-up, no wallet connect, "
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
        VIEWER.info = {"private": (msg.get("chat") or {}).get("type") == "private",
                       "admin": bool(b.is_privileged(msg))}
        key, text, markup = "tools:menu", menu_text(b.TXT.get("help")), category_buttons()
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
