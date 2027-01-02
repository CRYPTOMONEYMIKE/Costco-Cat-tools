#!/usr/bin/env python3
"""Costco Cat ($CCAT) Telegram group bot. Plain long polling, no AI calls.
Token is read only from env TELEGRAM_BOT_TOKEN and is never printed or logged.

Moderation (non-admins only):
  instant ban : scams, poaching (other groups / invites), shilling other projects, channel forwards
  1 warning   : disrespect, non-allowlisted links -> 2nd strike within 30 days = ban
  ladders     : (separate from strikes, rolling 30 days, ladder.json)
                bare wallet address: soft notice -> stronger notice -> ban
                begging for money/tokens: firm warning -> ban
  queue       : questions and possible FUD -> queue.jsonl (answered by the assistant via tg.py)
"""
import errno, json, os, re, sys, time, signal, fcntl, html, threading, unicodedata
from contextlib import contextmanager
from urllib.parse import urlparse
import requests
import features
try:
    import free_tools_menu       # Dec 23 2026: /tools free web tools menu + shortcuts; a failure here must never stop the bot
except Exception:
    free_tools_menu = None
try:
    import receipts_ledger_tg    # Dec 24 2026: /ledger /receipts /leaderboard Receipts Ledger (config "receipts_ledger" mode); a failure here must never stop the bot
except Exception:
    receipts_ledger_tg = None
try:
    import fake_bot_detector_tg  # Dec 25 2026: /botcheck /scambot Fake AI Trading-Bot Detector (config "fake_bot_detector" mode); a failure here must never stop the bot
except Exception:
    fake_bot_detector_tg = None
try:
    import sol_name_check_tg     # Dec 25 2026: /solname /namecheck .SOL Name Check (config "sol_name_check" mode); a failure here must never stop the bot
except Exception:
    sol_name_check_tg = None
try:
    import stable_peg_tg         # Dec 25 2026: /peg /stablepeg Stablecoin Peg Check (config "stable_peg" mode); a failure here must never stop the bot
except Exception:
    stable_peg_tg = None
try:
    import lend_health_tg        # Dec 25 2026: /lendhealth /liquidation Lend Health Check (config "lend_health" mode); a failure here must never stop the bot
except Exception:
    lend_health_tg = None
try:
    import ask_costco_cat_tg     # Dec 25 2026: /ask /askccat Ask Costco Cat (config "ask_costco_cat" mode); a failure here must never stop the bot
except Exception:
    ask_costco_cat_tg = None
try:
    import agent_shield_tg       # Dec 25 2026: /shield /agentshield Agent Shield API Phase 3 (config "agent_shield" mode); a failure here must never stop the bot
except Exception:
    agent_shield_tg = None
try:
    import stock_check_tg        # Dec 25 2026: /stock /stockcheck Tokenized Stock Check (config "stock_check" mode); a failure here must never stop the bot
except Exception:
    stock_check_tg = None
try:
    import honest_bags_tg        # Dec 25 2026: /bags /honestbags /realvalue Honest Bags (config "honest_bags" mode); a failure here must never stop the bot
except Exception:
    honest_bags_tg = None
try:
    import program_guard_tg      # Dec 25 2026: /program /programguard /pguard Program Guard (config "program_guard" mode); a failure here must never stop the bot
except Exception:
    program_guard_tg = None
try:
    import lst_peg_tg            # Dec 25 2026: /lst /lstpeg LST Peg Check (config "lst_peg" mode); a failure here must never stop the bot
except Exception:
    lst_peg_tg = None
try:
    import stake_check_tg        # Dec 25 2026: /stake /stakecheck Stake Check (config "stake_check" mode); a failure here must never stop the bot
except Exception:
    stake_check_tg = None
try:
    import volume_xray_tg        # Dec 25 2026: /vol /volxray /wash Volume X-Ray (config "volume_xray" mode); a failure here must never stop the bot
except Exception:
    volume_xray_tg = None
try:
    import fee_trail_tg          # Dec 25 2026: /feetrail /feetrace Fee Trail (config "fee_trail" mode); a failure here must never stop the bot
except Exception:
    fee_trail_tg = None
try:
    import exit_ladder_tg        # Dec 25 2026: /exitladder /ladder Exit Ladder (config "exit_ladder" mode); a failure here must never stop the bot
except Exception:
    exit_ladder_tg = None
try:
    import nonce_guard_tg        # Dec 25 2026: /nonceguard Nonce Guard (config "nonce_guard" mode); a failure here must never stop the bot
except Exception:
    nonce_guard_tg = None
try:
    import unlock_watch_tg       # Dec 25 2026: /unlockwatch /unlocks Unlock Watch (config "unlock_watch" mode); a failure here must never stop the bot
except Exception:
    unlock_watch_tg = None
try:
    import sandwich_check_tg     # Dec 25 2026: /sandwichcheck /mevcheck Sandwich Check (config "sandwich_check" mode); a failure here must never stop the bot
except Exception:
    sandwich_check_tg = None
try:
    import fee_meter_tg          # Dec 25 2026: /feemeter Fee Meter in chat (config "fee_meter" mode); a failure here must never stop the bot
except Exception:
    fee_meter_tg = None
try:
    import launch_radar_tg       # Dec 25 2026: /launchradar /firstradar Launch Radar (config "launch_radar" mode); a failure here must never stop the bot
except Exception:
    launch_radar_tg = None
try:
    import copy_audit_tg       # Dec 25 2026: /copyaudit /whaleaudit Copy-Trader Wallet Audit (config "copy_audit" mode); a failure here must never stop the bot
except Exception:
    copy_audit_tg = None
try:
    import safety_hub_tg  # Dec 25 2026: /safetyhub /safetycheck Safety Hub (config "safety_hub" mode); a failure here must never stop the bot
except Exception:
    safety_hub_tg = None
try:
    import pool_cash_tg  # Dec 26 2026: /poolcash /cashinside Pool Cash Check (config "pool_cash" mode); a failure here must never stop the bot
except Exception:
    pool_cash_tg = None
try:
    import personal_alerts_tg  # Dec 30 2026: /alerts Personal Alerts (DM opt-in alerts; config "personal_alerts" mode); a failure here must never stop the bot
except Exception:
    personal_alerts_tg = None
try:
    import bag_watch_tg  # Dec 29 2026: /bagwatch Bag Watch holder perk (DM public wallet, private rug-sign alerts; config "bag_watch" mode); a failure here must never stop the bot
except Exception:
    bag_watch_tg = None
try:
    import guided_tools  # Dec 29 2026: guided /tools buttons (Wallet Age & Funder Check and newer tools); a failure here must never stop the bot
except Exception:
    guided_tools = None
try:
    import phishing_screenshot_tg  # Dec 28 2026: Phishing Screenshot Checker (DM photo auto-check, group reply /scamcheck or /sc, caption /scamcheck; config "phishing_screenshot" mode); a failure here must never stop the bot
except Exception:
    phishing_screenshot_tg = None
try:
    import spl_drain_tg  # Dec 27 2026: /detox /spldetox SPL Approval & Drain Checker (config "spl_drain" mode); a failure here must never stop the bot
except Exception:
    spl_drain_tg = None
try:
    import big_buyers_tg  # Dec 26 2026: /bigbuyers /buyercheck Big Buyers Check (config "big_buyers" mode); a failure here must never stop the bot
except Exception:
    big_buyers_tg = None
try:
    import supply_gap_tg  # Dec 31 2026: /supplygap /notcirculating Supply Gap Check (config "supply_gap" mode); a failure here must never stop the bot
except Exception:
    supply_gap_tg = None
try:
    import coin_age_tg  # Dec 26 2026: /coinage /howold Coin Age Check (config "coin_age" mode); a failure here must never stop the bot
except Exception:
    coin_age_tg = None
try:
    import quick_flip_tg  # Dec 26 2026: /quickflip /flipcheck Quick-Flip Check (config "quick_flip" mode); a failure here must never stop the bot
except Exception:
    quick_flip_tg = None
try:
    import sold_gone_tg  # Dec 26 2026: /soldgone /exitedsellers Sold-and-Gone Check (config "sold_gone" mode); a failure here must never stop the bot
except Exception:
    sold_gone_tg = None
try:
    import social_match_tg  # Dec 26 2026: /socialmatch /linkmatch Social Links Match Check (config "social_match" mode); a failure here must never stop the bot
except Exception:
    social_match_tg = None
try:
    import from_peak_tg  # Dec 26 2026: /frompeak /peakcheck From-the-Peak Check (config "from_peak" mode); a failure here must never stop the bot
except Exception:
    from_peak_tg = None
try:
    import what_address_tg  # Dec 26 2026: /whataddress /addresstype What Is This Address? (config "what_address" mode); a failure here must never stop the bot
except Exception:
    what_address_tg = None
try:
    import paired_with_tg  # Dec 26 2026: /pairedwith /quotepair Paired-With Check (config "paired_with" mode); a failure here must never stop the bot
except Exception:
    paired_with_tg = None
try:
    import handed_out_tg  # Dec 26 2026: /handedout /devside Handed-Out Supply Check (config "handed_out" mode); a failure here must never stop the bot
except Exception:
    handed_out_tg = None
try:
    import holder_breadth_tg  # Dec 26 2026: /holderbreadth /dustholders Holder Breadth Check (config "holder_breadth" mode); a failure here must never stop the bot
except Exception:
    holder_breadth_tg = None
try:
    import meta_check_tg  # Dec 26 2026: /metacheck /namechange Name & Logo Change Check (config "meta_check" mode); a failure here must never stop the bot
except Exception:
    meta_check_tg = None
try:
    import dev_cashout_tg  # Dec 26 2026: /devcashout /devcash Dev Cash-Out Trace (config "dev_cashout" mode); a failure here must never stop the bot
except Exception:
    dev_cashout_tg = None
try:
    import lp_owners_tg  # Dec 26 2026: /lpowners /wholp LP Owner Check (config "lp_owners" mode); a failure here must never stop the bot
except Exception:
    lp_owners_tg = None
try:
    import gift_check_tg  # Dec 26 2026: /giftcheck /boughtor Bought or Gifted Check (config "gift_check" mode); a failure here must never stop the bot
except Exception:
    gift_check_tg = None
try:
    import pair_check_tg  # Dec 26 2026: /paircheck /sidepools Real Pool / Side-Pool Check (config "pair_check" mode); a failure here must never stop the bot
except Exception:
    pair_check_tg = None
try:
    import sell_pressure_tg  # Dec 26 2026: /sellpressure /bigsells Sell Pressure Check (config "sell_pressure" mode); a failure here must never stop the bot
except Exception:
    sell_pressure_tg = None
try:
    import grad_check_tg  # Dec 25 2026: /gradcheck /aftergrad Graduation Health Check (config "grad_check" mode); a failure here must never stop the bot
except Exception:
    grad_check_tg = None
try:
    import lp_watch_tg  # Dec 25 2026: /lpwatch /pooldrain Liquidity Drain Watch (config "lp_watch" mode); a failure here must never stop the bot
except Exception:
    lp_watch_tg = None
try:
    import hijack_check_tg  # Dec 25 2026: /hijackcheck /tokentakeover Token-Account Hijack Check (config "hijack_check" mode); a failure here must never stop the bot
except Exception:
    hijack_check_tg = None
try:
    import sweeper_check_tg  # Dec 25 2026: /sweepcheck /solsweep Sweeper-Bot Detector (config "sweeper_check" mode); a failure here must never stop the bot
except Exception:
    sweeper_check_tg = None
try:
    import entry_map_tg  # Dec 25 2026: /entrymap /holderentry Holder Entry Map (config "entry_map" mode); a failure here must never stop the bot
except Exception:
    entry_map_tg = None
try:
    import pnl_helper_tg  # Dec 25 2026: /taxpnl /costbasis Year-End PnL Helper (config "pnl_helper" mode); a failure here must never stop the bot
except Exception:
    pnl_helper_tg = None
try:
    import same_dev_tg  # Dec 25 2026: /samedev /devbag Same-Dev Bag Check (config "same_dev" mode); a failure here must never stop the bot
except Exception:
    same_dev_tg = None
try:
    import excess_rent_tg  # Dec 25 2026: /excessrent /rentexcess Excess Rent Finder (config "excess_rent" mode); a failure here must never stop the bot
except Exception:
    excess_rent_tg = None
try:
    import red_flag_wall_tg  # Dec 25 2026: /redflagwall /flagwall Red Flag Wall (config "red_flag_wall" mode); a failure here must never stop the bot
except Exception:
    red_flag_wall_tg = None
try:
    import group_scam_guard_tg  # Dec 30 2026: Group Scam Guard (config "group_scam_guard" mode; alerts admins by DM, never auto-bans); a failure here must never stop the bot
except Exception:
    group_scam_guard_tg = None
try:
    import rug_proof_sim_tg  # Dec 25 2026: /rugsim /rugproof Rug-Proof Simulator (config "rug_proof_sim" mode); a failure here must never stop the bot
except Exception:
    rug_proof_sim_tg = None
try:
    import tokenomics_lab_tg  # Dec 25 2026: /tokenomics /fdvlab Tokenomics Lab (config "tokenomics_lab" mode); a failure here must never stop the bot
except Exception:
    tokenomics_lab_tg = None
try:
    import poison_radar_tg  # Dec 25 2026: /poisonradar /addrcheck Poison Radar (config "poison_radar" mode); a failure here must never stop the bot
except Exception:
    poison_radar_tg = None
try:
    import rug_check_scorecard_tg  # Dec 25 2026: /rugscore /ruggrade Rug-Check Scorecard (config "rug_check_scorecard" mode); a failure here must never stop the bot
except Exception:
    rug_check_scorecard_tg = None
try:
    import bubble_xray_tg        # Dec 25 2026: /bubblexray /bubbles Holder Bubble Map & Bundle X-Ray (config "bubble_xray" mode); a failure here must never stop the bot
except Exception:
    bubble_xray_tg = None
try:
    import copycat_radar_tg      # Dec 25 2026: /copycat /copycatradar Copycat & Serial-Rugger Radar (config "copycat_radar" mode); a failure here must never stop the bot
except Exception:
    copycat_radar_tg = None
try:
    import link_xray_tg          # Dec 25 2026: /linkxray /checklink Link X-Ray (config "link_xray" mode); a failure here must never stop the bot
except Exception:
    link_xray_tg = None
try:
    import portfolio_scan_tg     # Dec 25 2026: /portscan /rugscan Portfolio Rug-Exposure Scan (config "portfolio_scan" mode); a failure here must never stop the bot
except Exception:
    portfolio_scan_tg = None
try:
    import rent_reclaim_tg       # Dec 25 2026: /rentreclaim /reclaim Rent Reclaim (config "rent_reclaim" mode); a failure here must never stop the bot
except Exception:
    rent_reclaim_tg = None
try:
    import crypto_first_aid_tg   # Dec 25 2026: /firstaid /hacked Crypto First-Aid (config "crypto_first_aid" mode); a failure here must never stop the bot
except Exception:
    crypto_first_aid_tg = None
try:
    import sign_decoder_tg       # Dec 25 2026: /signdecoder /decode Sign Decoder (config "sign_decoder" mode); a failure here must never stop the bot
except Exception:
    sign_decoder_tg = None
try:
    import wallet_radar_tg       # Dec 25 2026: /walletradar /delegates Wallet Radar (config "wallet_radar" mode); a failure here must never stop the bot
except Exception:
    wallet_radar_tg = None
try:
    import xcheck                # Dec 24 2026: /xcheck @handle X CA Receipt Vault (config "xcheck" mode off by default); a failure here must never stop the bot
except Exception:
    xcheck = None
import class_mode
import caller_lookup
try:
    from predict_bot import hook as predict_hook   # points-only prediction game; inert while predict_bot/config.json mode is "off"
except Exception:
    predict_hook = None
try:
    import referral              # 'Bring a Cat' referral links (off unless referral_config.json mode is on); a failure here must never stop the bot
except Exception:
    referral = None
try:
    import coin_facts            # /mycoin fact sheet (disabled by config until approved); a failure here must never stop the bot
except Exception:
    coin_facts = None
try:
    import phase9a_tools as _p9a_secrets   # Phase 9A K2 fix H1: redact seed phrases / private keys before recent.jsonl
except Exception:
    _p9a_secrets = None
try:
    import watch_bot             # #7 Costco Cat Watch Bot (Phase 3, Dec 19 2026): private DM watch alerts; a failure here must never stop the bot
except Exception:
    watch_bot = None
try:
    import importlib.util as _ilu
    _score_spec = _ilu.spec_from_file_location("score_request_queue", "/workspace/scoring/request_queue.py")
    score_queue = _ilu.module_from_spec(_score_spec)
    _score_spec.loader.exec_module(score_queue)
except Exception:
    score_queue = None

HERE = os.path.dirname(os.path.abspath(__file__))
CFG_PATH = os.path.join(HERE, "config.json")
STATE_PATH = os.path.join(HERE, "state.json")          # bot-only: offset, cooldowns, last welcome
MOD_PATH = os.path.join(HERE, "mod_state.json")        # shared with tg.py: strikes, pending deletes, handled
LOCK_PATH = os.path.join(HERE, ".data.lock")
LOG_PATH = os.path.join(HERE, "actions.log")
QUEUE_PATH = os.path.join(HERE, "queue.jsonl")
RECENT_PATH = os.path.join(HERE, "recent.jsonl")
LADDER_PATH = os.path.join(HERE, "ladder.json")        # wallet-address + begging offense counts (not strikes)
TOPICS_PATH = os.path.join(HERE, "topics.json")        # learned forum topics: thread_id -> name, role -> thread_id

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
CFG = json.load(open(CFG_PATH))
_env_dry = os.environ.get("DRY_RUN")
DRY_RUN = CFG.get("dry_run", True) if _env_dry in (None, "") else _env_dry.strip().lower() not in ("0", "false", "no", "off")
CHAT_ID = int(CFG["chat_id"])
CA = CFG["contract_address"]
TXT = CFG["text"]
BOT_USER = CFG["bot_username"].lower()
I = re.I
SCAM_RE = [re.compile(p, I) for p in CFG["scam_patterns"]]
POACH_RE = [re.compile(p, I) for p in CFG["poaching_patterns"]]
DISRESPECT_RE = [re.compile(p, I) for p in CFG["disrespect_patterns"]]
FUD_RE = [re.compile(p, I) for p in CFG["fud_patterns"]]
SHILL_BUY_RE = re.compile(CFG["shill_buy_pattern"], I)
FAKE_CA_CTX = re.compile(CFG["fake_ca_context"], I)
DRAINER_KW = re.compile(CFG["drainer_url_keywords"], I)
TICKER_OK = {t.upper() for t in CFG["ticker_ok"]}
SOL_ADDR = re.compile(r"(?<![1-9A-HJ-NP-Za-km-z])[1-9A-HJ-NP-Za-km-z]{32,44}(?![1-9A-HJ-NP-Za-km-z])")
EVM_ADDR = re.compile(r"(?i)\b0x[0-9a-f]{40}\b")
TLDS = "com|net|org|io|xyz|app|fun|me|gg|co|finance|site|online|top|live|link|ly|so|ag|cc|info|pro|vip|club|dev|ai|to|ru|cn|tk|ml|ga|cf|gq|claims?|money|exchange|dog|biz|us|uk|ca|in|tv|ws|sh|lol|wtf|cash|network|tech|space|store|shop|world|bot|trade|meme|group"
# L2 (btc quantum review): a dotted run is only tried from its start, not again from every label inside it,
# so long strings like "a.a.a..." stay linear. (?<![a-z0-9_-]) keeps the old \b start rule; (?<!\.) stops
# restarts right after a dot.
URL_RE = re.compile(r"(?i)(?:(?<![a-z0-9_])(https?://\S+)|(?<![a-z0-9_-])(?<![a-z0-9-]\.)((?:[a-z0-9-]+\.)+(?:" + TLDS + r")\b(?:/[^\s<>\"')\]]*)?))")
INVITE_RE = re.compile(r"(?i)(t\.me|telegram\.me|telegram\.dog)/(\+|joinchat/)|tg://join|discord\.gg/|chat\.whatsapp\.com/")
FILE_EXT = re.compile(r"(?i)^[\w-]+\.(png|jpe?g|gif|mp4|pdf|txt|webp|mov)$")
SESSION = requests.Session()
RUNNING = True
class_mode.B = sys.modules[__name__]
features.B = sys.modules[__name__]           # bind this module (works whether run as __main__ or imported as bot)
CMD_SHAPE = re.compile(r"(?i)^/(check|scan|paper|mycoin|score|ascore|dev|twins|wallet|bundle|watch|unwatch|watchlist|watchwallet|unwatchwallet|watchset|watchdigest|fund|map|poison|caller|exit|fresh|launchcheck|hype|socials|trackrecord|early|walletstory|tx|pegs|funding|fees|sandwich|report|link|evm)(?:@\w+)?(?:\s+\S+){0,6}\s*$|^/(?:presign|drain|admincheck|scamcheck|sendcheck|sweeper|approvals|nftcheck|meet|repocheck|locks|hlwallet|copytrap|polycheck|airdrop|bridge|nonce|nonces|noncecheck)(?:@\w+)?(?:\s|$)")   # Phase 16: /nonce + aliases   # dev/twins added Dec 18 2026 (Phase 1 tools); wallet/bundle added Dec 18 2026 (Phase 2)   # /check X, /paper buy X 50, /score X, /ascore X

# ---------- forum topics (Telegram Topics) ----------
# Everything here is inert until a contract_scans topic id is known (config "topics" or learned in topics.json),
# so the non-forum group keeps today's behavior.
CTX = threading.local()                       # CTX.active/CTX.thread: the topic of the message being handled
TOPIC_ROLES = ["red_flags", "second_look", "possible_mooner", "caller_receipts", "contract_scans", "crypto_class", "scam_watch", "announcements", "news", "content"]
TOPIC_MATCH = {"red_flags": r"^\W*red flags?\W*$", "second_look": r"^\W*worth a second look\W*$", "possible_mooner": r"^\W*possible mooner\W*$", "caller_receipts": r"caller receipts?", "contract_scans": r"\bscan", "crypto_class": r"class|lesson|learn|school", "scam_watch": r"scam|red ?flag|safety|alert",
               "announcements": r"announce|official|update", "news": r"news", "content": r"content|media|video|meme|raid"}
SEND_METHODS = {"sendMessage", "sendPoll", "sendPhoto", "sendMediaGroup", "sendVideo", "sendDocument", "sendAnimation"}
ROUTES = [("content:redflag", "red_flags"), ("content:second_look", "second_look"), ("content:possible_mooner", "possible_mooner"), ("content:callerreceipt", "caller_receipts"), ("class:", "crypto_class"), ("news_post", "news"), ("content:scamwatch", "scam_watch"), ("content:recap", "news"),
          ("content:whale", "news"), ("content:launchwatch", "news"), ("content:", "content")]
SERVICE_KEYS = ("forum_topic_created", "forum_topic_edited", "forum_topic_closed", "forum_topic_reopened",
                "general_forum_topic_hidden", "general_forum_topic_unhidden", "write_access_allowed")
_topics_cache = {"mtime": None, "data": None}

def topics_load():
    try:
        _s = os.stat(TOPICS_PATH); mt = (_s.st_ino, _s.st_mtime_ns, _s.st_size)   # inode changes on each os.replace
    except OSError:
        return {"topics": {}, "roles": {}}
    if _topics_cache["mtime"] != mt:
        try:
            d = json.load(open(TOPICS_PATH))
        except Exception:
            d = {}
        d.setdefault("topics", {}); d.setdefault("roles", {})
        _topics_cache.update(mtime=mt, data=d)
    return _topics_cache["data"]

def topic_id(role):
    """Thread id for a role: config "topics" wins, else learned. None = General / not set."""
    v = (CFG.get("topics") or {}).get(role)
    if v in (None, "", 0):
        v = topics_load()["roles"].get(role)
    try:
        return int(v) if v else None
    except (TypeError, ValueError):
        return None

def forum_on():
    return topic_id("contract_scans") is not None

def msg_thread(msg):
    """Topic thread of a message, or None for General / non-forum (reply threads in normal groups are ignored)."""
    if msg.get("is_topic_message") and msg.get("message_thread_id"):
        return int(msg["message_thread_id"])
    return None

def in_scans(msg):
    t = topic_id("contract_scans")
    return t is not None and msg_thread(msg) == t

def topic_role_for(name):
    for role in TOPIC_ROLES:
        if re.search(TOPIC_MATCH[role], name or "", re.I):
            return role
    return None

def learn_topic(thread_id, name=None):
    """Record thread_id -> name; give the topic a role if its name matches loosely and the role is still free."""
    if not thread_id:
        return
    tid = str(int(thread_id))
    d0 = topics_load()
    known = d0["topics"].get(tid) or {}
    if known and (not name or known.get("name") == name):
        return
    with locked():
        try:
            d = json.load(open(TOPICS_PATH))
        except Exception:
            d = {}
        d.setdefault("topics", {}); d.setdefault("roles", {})
        t = d["topics"].setdefault(tid, {})
        if name:
            t["name"] = name[:128]
        t.setdefault("first_seen", int(time.time()))
        role = topic_role_for(name) if name else None
        if role and not d["roles"].get(role) and tid not in [str(v) for v in d["roles"].values()]:
            d["roles"][role] = int(tid)
            t["role"] = role
        tmp = TOPICS_PATH + ".tmp"
        json.dump(d, open(tmp, "w"), ensure_ascii=False, indent=1)
        os.replace(tmp, TOPICS_PATH)
    log("topic_learned", thread_id=int(tid), name=name, role=d["topics"][tid].get("role"))

def topic_link(role):
    t = topic_id(role)
    cid = str(CHAT_ID)
    if not t or not cid.startswith("-100"):
        return None
    return f"https://t.me/c/{cid[4:]}/{t}"

def route_role(why):
    for pre, role in ROUTES:
        if (why or "").startswith(pre):
            return role
    return None

def apply_thread(method, why, params):
    """Put a send into the right topic: the topic of the message being handled, else by purpose (why), else General."""
    if method not in SEND_METHODS or params.get("chat_id") != CHAT_ID:
        return params
    # Research publications may never inherit a reply context or fallback destination.
    protected_role = route_role(why)
    if protected_role in ("red_flags", "second_look", "possible_mooner", "caller_receipts"):
        target = topic_id(protected_role)
        if not target or target <= 0:
            raise ValueError("Publication blocked: missing topic id for " + protected_role)
        other_ids = {topic_id(r) for r in TOPIC_ROLES if r != protected_role}
        if target in other_ids:
            raise ValueError("Publication blocked: topic id is shared with another role")
        if "message_thread_id" in params and params["message_thread_id"] != target:
            raise ValueError("Publication blocked: incorrect explicit research topic")
        params["message_thread_id"] = target
        return params
    if "message_thread_id" in params:
        if not params["message_thread_id"]:
            params.pop("message_thread_id")      # explicit None = General
        return params
    if getattr(CTX, "active", False):
        t = CTX.thread
    else:
        role = route_role(why)
        t = topic_id(role) if role else None
    if t:
        params["message_thread_id"] = int(t)
    return params

def redact(s):
    s = str(s)
    return s.replace(TOKEN, "<TOKEN>") if TOKEN else s

def log(action, **kw):
    rec = {"ts": time.strftime("%Y-%m-%d %H:%M:%S %Z"), "dry_run": DRY_RUN, "action": action}
    rec.update(kw)
    line = redact(json.dumps(rec, ensure_ascii=False))
    with open(LOG_PATH, "a") as f:
        f.write(line + "\n")
    print(line, flush=True)

def api(method, http_timeout=15, **params):
    """Call the Bot API. Errors are returned as dicts with the token redacted.

    http_timeout may be a number (used for connect and read) or a (connect, read) tuple.
    Connect is capped at 10 s so a dead route fails fast instead of hanging the caller.
    """
    if isinstance(http_timeout, (int, float)):
        http_timeout = (min(10, http_timeout), http_timeout)
    try:
        r = SESSION.post(f"https://api.telegram.org/bot{TOKEN}/{method}", json=params, timeout=http_timeout)
        return r.json()
    except Exception as e:  # requests errors can contain the URL, so redact
        return {"ok": False, "description": redact(f"{type(e).__name__}: {e}")}

def get_updates(offset, timeout):
    """Long-poll getUpdates with a short HTTP timeout and exactly one retry.

    poll_timeout is ~10s; HTTP read timeout is poll + 5s (~15s). A single
    ReadTimeout retries immediately so a blip does not skip a cycle. Conflict
    (another getUpdates already running) is not retried.
    """
    params = {
        "offset": offset,
        "timeout": timeout,
        "allowed_updates": ["message", "edited_message", "chat_member", "poll_answer", "callback_query"],
    }
    http_timeout = timeout + 5
    res = api("getUpdates", http_timeout=http_timeout, **params)
    if res.get("ok"):
        return res
    desc = str(res.get("description") or "")
    if "Conflict" in desc:
        return res
    return api("getUpdates", http_timeout=http_timeout, **params)

def act(method, why, **params):
    """Write-type calls: in dry-run they are only logged."""
    apply_thread(method, why, params)
    if DRY_RUN:
        log("WOULD_" + method, why=why, params=_short(params))
        return {"ok": True, "dry_run": True, "result": {"message_id": None}}
    res = api(method, **params)
    if not res.get("ok") and params.get("parse_mode") and "can't parse entities" in str(res.get("description") or "").lower():
        p2 = {k: v for k, v in params.items() if k != "parse_mode"}
        res = api(method, **p2)
    log(method, why=why, params=_short(params), ok=res.get("ok"), error=None if res.get("ok") else res.get("description"))
    return res

def api_files(method, files, http_timeout=90, **params):
    """Multipart Bot API call (photo uploads). files = {field: path}."""
    data = {k: (json.dumps(v) if isinstance(v, (dict, list)) else str(v)) for k, v in params.items()}
    handles = {}
    try:
        for k, pth in files.items():
            handles[k] = (os.path.basename(pth), open(pth, "rb"))
        r = SESSION.post(f"https://api.telegram.org/bot{TOKEN}/{method}", data=data, files=handles, timeout=http_timeout)
        return r.json()
    except Exception as e:
        return {"ok": False, "description": redact(f"{type(e).__name__}: {e}")}
    finally:
        for _, fh in handles.values():
            fh.close()

def send_document(path, why, caption=None, thread=None, reply_to=None, chat_id=None):
    """Wave 8D: upload one local file as a Telegram document (e.g. the printable Deep Report HTML)."""
    if not path or not os.path.exists(path):
        return {"ok": False, "description": "missing document file"}
    if caption and len(caption) > 1024:
        caption = caption[:1024]
    target_chat = CHAT_ID if chat_id is None else chat_id
    p = {"chat_id": target_chat}
    if thread and target_chat == CHAT_ID:
        p["message_thread_id"] = int(thread)
    if reply_to:
        p["reply_parameters"] = {"message_id": int(reply_to), "allow_sending_without_reply": True}
    if target_chat == CHAT_ID:
        apply_thread("sendDocument", why, p)
    if caption:
        p["caption"] = caption
    if DRY_RUN:
        log("WOULD_sendDocument", why=why, params=_short(dict(p, files=[path])))
        return {"ok": True, "dry_run": True, "result": {"message_id": None}}
    res = api_files("sendDocument", {"document": path}, **p)
    log("sendDocument", why=why, params=_short(dict(p, files=[path])), ok=res.get("ok"), error=None if res.get("ok") else res.get("description"))
    return res

def send_photos(images, why, caption=None, thread=None, reply_to=None, chat_id=None):
    """Post 1 photo (sendPhoto) or 2-10 (sendMediaGroup). images = local paths, URLs or file_ids.
    Caption (max 1024 chars) goes on the first photo. thread: topic id; omitted = routed by why / General."""
    images = list(images)[:10]
    if not images:
        return {"ok": False, "description": "no images"}
    if caption and len(caption) > 1024:
        return {"ok": False, "description": "caption over 1024 chars"}
    missing = [i for i in images if not re.match(r"(?i)^https?://", i) and os.sep in i and not os.path.exists(i)]
    if missing:
        return {"ok": False, "description": f"missing image file(s): {missing}"}
    target_chat = CHAT_ID if chat_id is None else chat_id
    p = {"chat_id": target_chat}
    if thread and target_chat == CHAT_ID:
        p["message_thread_id"] = int(thread)
    if reply_to:
        p["reply_parameters"] = {"message_id": int(reply_to), "allow_sending_without_reply": True}
    files = {}
    def ref(i, n):
        if os.path.exists(i):
            files[f"p{n}"] = i; return f"attach://p{n}"
        return i
    if len(images) == 1:
        method = "sendPhoto"; p["photo"] = ref(images[0], 0)
        if caption: p["caption"] = caption
    else:
        method = "sendMediaGroup"
        p["media"] = [dict({"type": "photo", "media": ref(i, n)}, **({"caption": caption} if caption and n == 0 else {}))
                      for n, i in enumerate(images)]
    if target_chat == CHAT_ID:
        apply_thread(method, why, p)
    if DRY_RUN:
        log("WOULD_" + method, why=why, params=_short(dict(p, files=list(files.values()))))
        return {"ok": True, "dry_run": True, "result": {"message_id": None} if method == "sendPhoto" else [{"message_id": None}]}
    res = api_files(method, files, **p) if files else api(method, **p)
    log(method, why=why, params=_short(dict(p, files=list(files.values()))), ok=res.get("ok"), error=None if res.get("ok") else res.get("description"))
    return res

def _short(p):
    out = dict(p)
    if "text" in out:
        out["text"] = out["text"][:80] + ("…" if len(out["text"]) > 80 else "")
    if "caption" in out:
        out["caption"] = out["caption"][:80] + ("…" if len(out["caption"]) > 80 else "")
    out.pop("permissions", None)
    return out

# ---------- state ----------
def load_state():
    try:
        st = json.load(open(STATE_PATH))
    except Exception:
        st = {}
    st.setdefault("offset", 0); st.setdefault("cooldowns", {}); st.setdefault("last_welcome", None)
    st.pop("strikes", None)
    old_pd = st.pop("pending_deletes", [])
    if old_pd:
        with mod_state() as ms:
            ms["pending_deletes"] += old_pd
    return st

def save_state(st):
    tmp = STATE_PATH + ".tmp"
    json.dump(st, open(tmp, "w"))
    os.replace(tmp, STATE_PATH)

LOCK_WAIT_SECONDS = 10  # helper commands (tg.py) give up after this; the bot keeps waiting

@contextmanager
def locked(timeout=None):
    """Shared data lock. timeout=None blocks (bot behaviour, unchanged); a number of
    seconds polls and raises TimeoutError so a helper never hangs on a stuck lock."""
    with open(LOCK_PATH, "a") as lf:
        if timeout is None:
            fcntl.flock(lf, fcntl.LOCK_EX)
        else:
            deadline = time.time() + timeout
            while True:
                try:
                    fcntl.flock(lf, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except OSError as e:
                    if e.errno not in (errno.EACCES, errno.EAGAIN):
                        raise
                    if time.time() >= deadline:
                        raise TimeoutError(f"data lock busy for {timeout}s") from e
                    time.sleep(0.1)
        try:
            yield
        finally:
            fcntl.flock(lf, fcntl.LOCK_UN)

@contextmanager
def mod_state():
    """Read-modify-write the shared moderation state under a file lock."""
    with locked():
        try:
            ms = json.load(open(MOD_PATH))
        except Exception:
            ms = {}
        for k, v in (("strikes", {}), ("pending_deletes", []), ("handled", []), ("bans", [])):
            ms.setdefault(k, v)
        yield ms
        ms["handled"] = ms["handled"][-5000:]
        ms["bans"] = ms["bans"][-2000:]
        tmp = MOD_PATH + ".tmp"
        json.dump(ms, open(tmp, "w"))
        os.replace(tmp, MOD_PATH)

def append_jsonl(path, rec, keep=None):
    with locked():
        with open(path, "a") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        if keep:
            lines = open(path).read().splitlines()
            if len(lines) > keep + 50:
                tmp = path + ".tmp"
                open(tmp, "w").write("\n".join(lines[-keep:]) + "\n")
                os.replace(tmp, path)

def schedule_delete(message_id, after):
    if not message_id:
        log("would_schedule_delete", after_seconds=after); return
    with mod_state() as ms:
        ms["pending_deletes"].append({"message_id": message_id, "at": time.time() + after})

# ---------- admins ----------
_admins = {"ids": set(), "at": 0}
def admin_ids():
    if time.time() - _admins["at"] > CFG["admin_cache_seconds"]:
        res = api("getChatAdministrators", chat_id=CHAT_ID)
        if res.get("ok"):
            _admins["ids"] = {m["user"]["id"] for m in res["result"]}
            _admins["at"] = time.time()
        else:
            log("admin_refresh_failed", error=res.get("description"))
    return _admins["ids"]

def is_privileged(msg):
    if msg.get("is_automatic_forward"):          # linked channel auto-forward
        return True
    sc = msg.get("sender_chat")
    if sc and sc.get("id") == CHAT_ID:           # anonymous admin
        return True
    frm = msg.get("from") or {}
    return frm.get("id") in admin_ids()

# ---------- link helpers ----------
def norm_url(u):
    u = u.strip().rstrip(".,!?;:")
    if not re.match(r"(?i)^[a-z]+://", u):
        u = "http://" + u
    # P8-L3: browsers treat a backslash as a slash in http(s) links, so https://evil.com\@costcocat.com/x is evil.com.
    if re.match(r"(?i)^https?://", u) and "\\" in u:
        u = u.replace("\\", "/")
    try:
        p = urlparse(u)
    except ValueError:
        # P8-M2: a malformed link (e.g. "https://[abc.com") is treated as an unknown host, never allowed,
        # so it cannot stop moderation of the other links in the same message.
        return "invalid.invalid", "/", u
    try:
        host = (p.hostname or "").lower()
    except ValueError:   # P8-M2: e.g. an invalid port
        return "invalid.invalid", "/", u
    # M1 (Real Yield review, Dec 29 2026): compare internationalized hosts in their ASCII (punycode) form, so an
    # exact legitimate host written in Unicode stays allowed and a lookalike becomes its own xn-- host.
    if host and not host.isascii():
        try:
            ascii_host = host.encode("idna").decode("ascii").lower()
        except Exception:  # noqa: BLE001 - keep the Unicode host; it cannot match the ASCII allowlist
            ascii_host = None
        if ascii_host is not None:
            # Fullwidth or other compatibility forms (e.g. "ｃostcocat.com") fold to plain ASCII under IDNA.
            # They are lookalikes, not the legitimate host, so they never count as allowlisted.
            folded = unicodedata.normalize("NFKC", host).lower()
            if folded.isascii() and folded == ascii_host:
                host = "lookalike.invalid"
            else:
                host = ascii_host
    if host.startswith("www.") and host != "www.costcocat.com":
        host = host[4:]
    if host.startswith("m.") or host.startswith("mobile."):
        host = host.split(".", 1)[1]
    return host, p.path or "/", u

def _path_segments(path):
    """FULLAUDIT_BM: decoded path segments (query / fragment are never part of path)."""
    from urllib.parse import unquote
    dp = path or "/"
    for _ in range(3):
        nd = unquote(dp)
        if nd == dp:
            break
        dp = nd
    return dp.replace("\\", "/").split("/")


def url_allowed(u):
    host, path, full = norm_url(u)
    hp = (host + path).lower().rstrip("/")
    segs = _path_segments(path)
    dot_segs = any(x in (".", "..") for x in segs)   # FULLAUDIT_BM M2: browsers resolve these, so no path match
    for a in CFG["allowlist"]:
        a = a.lower().rstrip("/")
        if "/" not in a:
            if host == a or host.endswith("." + a):
                return True
        elif not dot_segs and (hp == a or hp.startswith(a + "/") or hp.startswith(a + "?")):
            return True
    # FULLAUDIT_BM M1: the official CA (or a red-flag mint) must be an exact path segment, never just in the query
    last_seg = ([x for x in segs if x] or [""])[-1]   # FULLAUDIT_BM2: the token must be the LAST path segment
    enc_slash = bool(re.search(r"(?i)%(25)*(2f|5c)", path or ""))
    if host in CFG["allow_if_host_and_contains_ca"] and not dot_segs and not enc_slash and last_seg == CA:
        return True
    if host == "jup.ag" and host in CFG["allow_if_host_and_contains_ca"] and not dot_segs and not enc_slash:
        # official $CCAT buy links: /swap/SOL-<CA> style, or ?outputMint=<CA> / ?buy=<CA> (the token being BOUGHT)
        from urllib.parse import parse_qs, urlparse as _up
        if last_seg in {CA, "SOL-" + CA, "USDC-" + CA, "USDT-" + CA, CA + "-SOL", CA + "-USDC"}:
            return True
        try:
            q = parse_qs(_up(full).query)
        except ValueError:
            q = {}
        if (q.get("outputMint") or q.get("buy") or [""])[0] == CA:
            return True
    if host in ("solscan.io", "app.bubblemaps.io", "bubblemaps.io", "rugcheck.xyz") and not dot_segs \
            and not enc_slash and last_seg in set(redflag_mints()):
        return True                               # verify links from our own Red Flag Alert
    return False

def host_in(host, path, entries):
    hp = (host + path).lower()
    for e in entries:
        e = e.lower()
        if "/" in e:
            if hp.startswith(e):
                return True
        elif host == e or host.endswith("." + e):
            return True
    return False

def _decode_host_dots(u):
    """Decode %2e/%2E (and Unicode-dot encodings) only in the host part of a URL; the path is left alone.
    P8-L3: for http(s) links a backslash ends the host, as in browsers."""
    m = re.match(r"(?i)^((?:[a-z][a-z0-9+.\\-]*://)?(?:[^/?#@\\]*@)?)([^/?#\\]*)(.*)$", u)
    if not m:
        return u
    host = m.group(2)
    host = re.sub(r"(?i)%2e", ".", host)
    host = re.sub(r"(?i)%e3%80%82|%ef%bc%8e|%ef%bd%a1", ".", host)
    return m.group(1) + host + m.group(3)


_UNICODE_DOTS = "\uff0e\u3002\uff61"
_UNICODE_DOT_MAP = {ord(c): "." for c in _UNICODE_DOTS}
_SCHEME_TOKEN_RE = re.compile(r"(?i)\bhttps?://\S+")


def extract_urls(msg):
    text = msg.get("text") or msg.get("caption") or ""
    ents = (msg.get("entities") or []) + (msg.get("caption_entities") or [])
    urls = []
    b = text.encode("utf-16-le")                  # entity offsets are UTF-16
    for e in ents:
        if e["type"] == "text_link":
            urls.append(e["url"])
        elif e["type"] == "url":
            urls.append(b[e["offset"]*2:(e["offset"]+e["length"])*2].decode("utf-16-le", "ignore"))
    for m in _url_findall(text):
        if "." in m and not re.fullmatch(r"[\d.]+", m):
            urls.append(m)
    # P6-M1: browsers treat U+FF0E, U+3002 and U+FF61 as dots in a domain, but URL_RE only sees an ASCII dot.
    # Look at every explicit http(s) token; only tokens that contain one of those characters are added, with the
    # dots normalized, so ordinary messages and ASCII links are handled exactly as before.
    if any(c in text for c in _UNICODE_DOTS):
        for m in _SCHEME_TOKEN_RE.findall(text):
            if any(c in m for c in _UNICODE_DOTS):
                n = m.translate(_UNICODE_DOT_MAP).rstrip(".,!?;:")
                if "." in n and not re.fullmatch(r"[\d.]+", n):
                    urls.append(n)
    for row in (msg.get("reply_markup") or {}).get("inline_keyboard", []):
        for btn in row:
            if btn.get("url"):
                urls.append(btn["url"])
    # P7-M1: bare links with no http(s) in front, written with Unicode dots (evil．com/claim). Run URL_RE on the
    # text with only those three characters mapped to ".", and add matches that contain one of them.
    if any(c in text for c in _UNICODE_DOTS):
        for m in _url_findall(text.translate(_UNICODE_DOT_MAP)):
            if "." in m and not re.fullmatch(r"[\d.]+", m) and m not in urls:
                urls.append(m)
    # P7-M1 / P8-L2: percent-encoded dots in the host (%2e, and the encoded Unicode dots %E3%80%82, %EF%BC%8E,
    # %EF%BD%A1) are read as dots by browsers. Every http(s) token with a "%" is added once and its host decoded.
    if "%" in text:
        for m in _SCHEME_TOKEN_RE.findall(text):
            if "%" in m and m.rstrip(".,!?;:") not in urls and m not in urls:
                urls.append(m.rstrip(".,!?;:"))
        # bare percent-encoded host, e.g. evil%2ecom/claim, sub.evil%2ecom/claim, evil%2ecom:443/claim, evil%2ecom?claim=1
        # Older gap (Dec 29 2026): a non-ASCII letter right before or inside a bare encoded host (Cyrillic "с" +
        # costcocat%2ecom/claim) was dropped, leaving the allowlisted costcocat.com. Host labels now include any
        # Unicode letter or digit, and the lookbehind treats them as label characters, so the whole label is kept.
        for m in re.findall(r"(?<![^\W_]|-)(?:www\.)?(?:[^\W_]|-)+(?:(?:%2[eE]|%e3%80%82|%ef%bc%8e|%ef%bd%a1)(?:[^\W_]|-)+)+[/?:#]\S*", text, re.I):
            if m not in urls:
                urls.append(m.rstrip(".,!?;:"))
    fixed = []
    for u in urls:
        if isinstance(u, str) and "%" in u:
            u = _decode_host_dots(u)
        fixed.append(u)
    urls = fixed
    # P6-M1: a URL entity or button can also carry Unicode dots; normalize only those three characters.
    urls = [u.translate(_UNICODE_DOT_MAP) if isinstance(u, str) and any(c in u for c in _UNICODE_DOTS) else u for u in urls]
    if not text.isascii() or "%" in text:
        try:
            for u in _extra_lookalike_urls(text):
                # Decode encoded dots in the host like the earlier scans, so subdomain forms such as
                # the fully encoded Unicode-subdomain of costcocat.com follow the normal allowlist.
                if "%" in u:
                    u = _decode_host_dots(u)
                if isinstance(u, str) and any(c in u for c in _UNICODE_DOTS):
                    u = u.translate(_UNICODE_DOT_MAP)
                if u not in urls:
                    urls.append(u)
        except Exception as e:  # noqa: BLE001 - a scan failure must never stop normal moderation
            sys.stderr.write("lookalike host scan failed: %s\n" % type(e).__name__)
    return [u for u in dict.fromkeys(urls) if not FILE_EXT.match(u)]

# M1 / M2 / L1 (Real Yield review, Dec 29 2026): bare hosts whose labels contain non-ASCII letters, digits or
# combining marks, e.g. Cyrillic "\u0441" + costcocat.com/claim, including Unicode-dot and percent-encoded-dot forms.
# URL_RE only sees ASCII host characters, and its leading \b cannot start right after another Unicode letter.
_ENC_DOT = r"(?:%2[eE]|%e3%80%82|%ef%bc%8e|%ef%bd%a1)"
_MARK = "\ue000"


def _label_class(with_mark):
    return "(?:[^\\W_]|%s|-)" % _MARK if with_mark else r"(?:[^\W_]|-)"


def _mark_placeholder_copy(text):
    """Detection copy: combining marks (category M, except the invisible U+034F) become a private-use character
    that counts as a label character, so costcocat + U+0301 + .com is read as one label, not as costcocat.com."""
    if text.isascii():
        return text
    out = []
    changed = False
    for ch in text:
        if ch != "\u034f" and unicodedata.category(ch).startswith("M"):
            out.append(_MARK)
            changed = True
        else:
            out.append(ch)
    return "".join(out) if changed else text


def _strip_invisible(text):
    """Detection copy: invisible format characters (category Cf) and U+034F removed. Whitespace is kept, so separate
    words never join. A lookalike letter hidden behind an invisible character becomes visible."""
    if text.isascii():
        return text
    out = []
    changed = False
    for ch in text:
        if not ch.isspace() and (ch == "\u034f" or unicodedata.category(ch) == "Cf"):
            changed = True
            continue
        out.append(ch)
    return "".join(out) if changed else text


def _scan_unicode_hosts(text, urls):
    lbl = _label_class(_MARK in text)
    bare = re.compile(r"(?<!" + lbl + r"|\.)" + lbl + r"+(?:\." + lbl + r"+)*\.(?:" + TLDS + r")(?![^\W_])"
                      r"(?:[/:?#][^\s<>\"')\]]*)?", re.I)
    for m in bare.findall(text):
        m = m.rstrip(".,!?;:")
        host = re.split(r"[/:?#]", m, maxsplit=1)[0]
        if host.isascii() and _MARK not in host:
            continue   # plain ASCII hosts are already handled by URL_RE
        if "." in m and m not in urls:
            urls.append(m)
    enc = re.compile(r"(?<!" + lbl + r")" + lbl + r"+(?:" + _ENC_DOT + lbl + r"+)+[/?:#]\S*", re.I)
    for m in enc.findall(text):
        m = m.rstrip(".,!?;:")
        if m.isascii() and _MARK not in m:
            continue
        if m not in urls:
            urls.append(m)


_ENC_HOST_RE = re.compile(r"(?<![A-Za-z0-9-])(?:www\.)?[A-Za-z0-9-]+(?:%2e[A-Za-z0-9-]+)+[/?:#]\S*", re.I)


def bot_encoded_hosts(text):
    return _ENC_HOST_RE.findall(text) if "%" in text else []


def _host_of(m):
    m = m.strip().lower()
    if "://" in m:
        m = m.split("://", 1)[1]
    m = m.split("/", 1)[0] if m.startswith("//") else m
    host = re.split(r"[/:?#]", m, maxsplit=1)[0]
    if "@" in host:
        host = host.rsplit("@", 1)[1]
    return host.rstrip(".")


def _url_findall(text):
    """URL_RE matches as strings. URL_RE has one group per branch (explicit http(s) link, bare domain)."""
    return [a or b for a, b in URL_RE.findall(text)]


def _host_span(m):
    """(start, end) of the host inside a URL match."""
    start = 0
    low = m.lower()
    # Round 2 L3: only a scheme at the very start counts, so "://" inside a query
    # ("costcocat.com/?next=https://...") does not move the host span.
    if low.startswith("http://") or low.startswith("https://"):
        start = low.index("://") + 3
    end = len(m)
    # "&" ends the host too: "https://costcocat.com&x=1" has host costcocat.com.
    for ch in "/?#&":
        k = m.find(ch, start)
        if k != -1:
            end = min(end, k)
    at = m.rfind("@", start, end)
    if at != -1:
        start = at + 1
    return start, end


def _plain_ascii_hosts(text):
    """Exact hosts (lowercased, no path) that the text shows as plain ASCII links."""
    hosts = set()
    for m in _url_findall(text):
        hosts.add(_host_of(m))
    for m in bot_encoded_hosts(text):
        hosts.add(_host_of(m))
    return hosts


_BARE_ENC_ANY_RE = re.compile(r"(?<![^\W_]|-)(?:www\.)?(?:[^\W_]|-)+(?:(?:%2[eE]|%e3%80%82|%ef%bc%8e|%ef%bd%a1)(?:[^\W_]|-)+)+", re.I)



def _allowed_url_tail_spans(text):
    """Spans of the path/query/fragment of URLs that URL_RE recognizes and that are allowlisted."""
    spans = []
    for m in URL_RE.finditer(text):
        u = next((g for g in m.groups() if g), None)
        if not u:
            continue
        u2 = u.rstrip(".,!?;:")
        if "%" in u2:
            u2 = _decode_host_dots(u2)
        if not url_allowed(u2):
            continue
        hs, he = _host_span(u)
        spans.append((m.start() + he, m.start() + len(u)))
    return spans


def _bare_encoded_hosts(text):
    """Bare percent-encoded hosts, with or without a following path (evil%2ecom, evil%2ecom/claim).
    Only hosts whose last label is a known TLD count, so "50%2e5" or "v1%2e2" is not read as a link, and the
    following path/query is kept so path-based allowlist entries (t.me/costcopussycat) still match."""
    if "%" not in text:
        return []
    out = []
    inside = _allowed_url_tail_spans(text)
    for m in _BARE_ENC_ANY_RE.finditer(text):
        # Round 2 L2: an encoded dot inside the path, query or fragment of an allowed URL
        # ("costcocat.com/?q=file%2ecom") is not a separate host.
        if any(a <= m.start() < b for a, b in inside):
            continue
        host = m.group(0)
        dec = _decode_host_dots(host).translate(_UNICODE_DOT_MAP)
        last = dec.rsplit(".", 1)[-1].lower()
        if not re.fullmatch(r"(?:" + TLDS + r")", last):
            continue
        tail = re.match(r'[/?:#]\S*', text[m.end():])
        out.append(host + (tail.group(0) if tail else ""))
    return out


def _extra_lookalike_urls(text):
    """Extra URLs found by the lookalike scans."""
    found = []
    variants = [text]
    stripped = _strip_invisible(text)
    if stripped != text:
        variants.append(stripped)
    for v in list(variants):
        mv = _mark_placeholder_copy(v)
        if mv != v:
            variants.append(mv)
    # L1 (Is It Down review): fullwidth / math Latin hosts fold to ASCII under NFKC. Round 2 M1: compare the folded
    # host with the exact hosts the message already shows as plain ASCII, not with a substring of the whole message,
    # so "cocat.com" hidden inside "costcocat.com" or "evil.com" inside an official link's path cannot hide it.
    # Round 2 L1: the folded copy also goes through the same variant scans, so a CJK word glued to a fullwidth
    # host ("ありがとうｅｖｉｌ。ｃｏｍ") is read like its ASCII form.
    folded = []
    for v in list(variants):
        if v.isascii():
            continue
        # Map unicode dots first, so the official host written with a fullwidth dot ("costcocat．com")
        # still counts as the plain ASCII host and stays allowlisted.
        mv0 = _map_unicode_dots_for_links(v) if any(c in v for c in _UNICODE_DOTS) else v
        nv = unicodedata.normalize("NFKC", mv0)
        if nv == mv0:
            continue
        # Only compatibility letters or digits count. A dot lookalike such as the one-dot leader U+2024 is used
        # on purpose by our own tools to break dots, so punctuation folding alone is not a lookalike host.
        if not any(unicodedata.normalize("NFKC", ch) != ch and unicodedata.category(ch)[0] in "LN" for ch in mv0):
            continue
        if any(c in nv for c in _UNICODE_DOTS):
            nv = _map_unicode_dots_for_links(nv)
        # Review Dec 29 (after-sale) L2: blank out the hosts the message shows as plain ASCII, keeping length, then
        # fold again. Whatever host is left was written in compatibility characters, even if the same host also
        # appears in plain ASCII elsewhere ("ｃｏｓｔｃｏｃａｔ。ｃｏｍ costcocat.com").
        masked = list(mv0)
        for rx in (URL_RE, _ENC_HOST_RE):
            for mt in rx.finditer(mv0):
                # L1 (btc quantum review): blank only the host part, and only when the host itself is plain ASCII,
                # so an official link whose path or query has compatibility characters ("costcocat.com/①")
                # is still recognised as the official host. Compatibility characters in the host stay flagged.
                hs, he = _host_span(mt.group(0))
                if mv0[mt.start() + hs:mt.start() + he].isascii():
                    for q in range(mt.start() + hs, mt.start() + he):
                        masked[q] = " "
        masked_s = "".join(masked)
        nv2 = unicodedata.normalize("NFKC", masked_s)
        if any(c in nv2 for c in _UNICODE_DOTS):
            nv2 = _map_unicode_dots_for_links(nv2)
        hits = [m for m in _url_findall(nv2) if "." in m and not re.fullmatch(r"[\d.]+", m)]
        hits += [m for m in bot_encoded_hosts(nv2)]
        # Round 2 L3: a plain-ASCII allowlisted URL that was already readable before folding (an official URL nested
        # in an official link's query, "costcocat.com/?next=https://costcocat.com/①") is not a compatibility host.
        # Hosts that only appear after NFKC folding were written in compatibility characters and still count.
        pre = masked_s
        if any(c in pre for c in _UNICODE_DOTS):
            pre = _map_unicode_dots_for_links(pre)
        plain_ok = {}   # host -> how many plain-ASCII allowlisted occurrences were readable before folding
        for m in [m for m in _url_findall(pre) if "." in m] + bot_encoded_hosts(pre):
            m = m.rstrip(".,!?;:")
            if "%" in m:
                m = _decode_host_dots(m)
            hs, he = _host_span(m)
            m_chk = m
            if "&" in m[he:]:
                # "https://costcocat.com&x=1": "&" starts the query even without "?".
                m_chk = m[:he] + "?" + m[he + 1:] if m[he:he + 1] == "&" else m
            if m[hs:he].isascii() and url_allowed(m_chk):
                plain_ok[m[hs:he].lower()] = plain_ok.get(m[hs:he].lower(), 0) + 1
        def _span_host(h):
            a, b = _host_span(h)
            return h[a:b].lower()
        # Stablecoin review L1: ignore only as many folded hits as there were plain allowed occurrences of that
        # host, so a separate fullwidth official host beside a nested plain official URL is still moderated.
        kept = []
        budget = dict(plain_ok)
        for m in hits:
            h = _span_host(m)
            if budget.get(h, 0) > 0:
                budget[h] -= 1
                continue
            kept.append(m)
        hits = kept
        if any(_host_of(m) for m in hits) and "lookalike.invalid" not in found:
            found.append("lookalike.invalid")
        if nv not in variants and nv not in folded:
            folded.append(nv)
    variants.extend(folded)
    # Pipeline consistency (Dec 29 2026): the original text gets the same encoded-host scans as every changed
    # variant, so a bare percent-encoded host ("evil%2ecom", "evil%EF%BC%8Ecom") is read the same way with or
    # without invisible characters, "%" or non-English text around it.
    for m in _bare_encoded_hosts(text):   # keeps non-ASCII labels, unlike bot_encoded_hosts
        m = m.rstrip(".,!?;:")
        m = _decode_host_dots(m)
        if any(c in m for c in _UNICODE_DOTS):
            m = m.translate(_UNICODE_DOT_MAP)
        if not url_allowed(m) and "lookalike.invalid" not in found:
            found.append("lookalike.invalid")
            break
    for v in variants:
        if any(c in v for c in _UNICODE_DOTS):
            # L1 (round 2): "。" and "｡" are ordinary full stops in Japanese and Chinese. Map them to "."
            # only for link-like uses, so "ありがとう。me too" is not treated as a link.
            v = _map_unicode_dots_for_links(v)
        # M1 (btc quantum review): scan every changed variant with URL_RE and the encoded-host scans, whether or
        # not the variant is ASCII or contains "%", so "evil" + U+200B + "。com 50%" or "你好 evil" + U+200B +
        # "。com" cannot skip the check. Encoded dots in the host are decoded before the allowlist check.
        if v != text:
            hits = [m for m in _url_findall(v) if "." in m and not re.fullmatch(r"[\d.]+", m)]
            hits += bot_encoded_hosts(v)
            hits += _bare_encoded_hosts(v)
            for m in hits:
                m = m.rstrip(".,!?;:")
                if "%" in m:
                    m = _decode_host_dots(m)
                if isinstance(m, str) and any(c in m for c in _UNICODE_DOTS):
                    m = m.translate(_UNICODE_DOT_MAP)
                if not url_allowed(m) and "lookalike.invalid" not in found:
                    found.append("lookalike.invalid")
                    break
        if v.isascii() and "%" not in v:
            continue
        _scan_unicode_hosts(v, found)
    return found


_FULL_STOPS = "。｡"
def _is_cjk_sentence_char(ch):
    o = ord(ch)
    return (0x3040 <= o <= 0x30ff or 0x3400 <= o <= 0x4dbf or 0x4e00 <= o <= 0x9fff or 0xf900 <= o <= 0xfaff
            or 0xac00 <= o <= 0xd7af or 0x1100 <= o <= 0x11ff or 0x20000 <= o <= 0x3134f
            or 0xff66 <= o <= 0xff9f or 0x3131 <= o <= 0x318e or 0xffa0 <= o <= 0xffdc)


def _is_cjk_sentence_label(label):
    """True only when the label is entirely Han, Hiragana, Katakana or Hangul, including halfwidth katakana and
    Hangul jamo (plus ASCII digits and the CJK marks ー 々 〆), and holds at least one real CJK/Hangul
    character. Checked on the NFKC form too, so fullwidth and math letters count as Latin.
    Anything else before 。/｡ is treated as a link label (safe by default)."""
    if not label:
        return False
    has_cjk = False
    for ch in label:
        if ch in "0123456789" or ch in "ー々〆":
            continue
        if _is_cjk_sentence_char(ch):
            has_cjk = True
            continue
        return False
    if not has_cjk:
        return False
    for ch in unicodedata.normalize("NFKC", label):
        if (ch.isascii() and ch.isdigit()) or ch in "ー々〆" or _is_cjk_sentence_char(ch):
            continue
        return False
    return True


def _is_run_char(ch):
    return ch.isalnum() or ch in "-_" or ch == _MARK or ch in _UNICODE_DOTS


def _map_unicode_dots_for_links(text):
    """Map U+FF0E always. Map U+3002 / U+FF61 to "." only when a path, query or port follows the host, when a
    scheme comes right before the host, or when the label right before the dot is not a CJK sentence label.
    L3 (after-sale review): run boundaries are computed once per contiguous run, so long strings of dots are linear."""
    n = len(text)
    # run_end[i]: end of the contiguous run of label/dot characters containing i (only meaningful inside a run)
    run_end = [0] * (n + 1)
    run_start = [0] * (n + 1)
    i = 0
    while i < n:
        if _is_run_char(text[i]):
            j = i
            while j < n and _is_run_char(text[j]):
                j += 1
            for q in range(i, j):
                run_start[q] = i
                run_end[q] = j
            i = j
        else:
            i += 1
    out = list(text)
    for i, ch in enumerate(text):
        if ch == "．":
            out[i] = "."
            continue
        if ch not in _FULL_STOPS:
            continue
        # label right before the dot (label characters do not include unicode dots, same as before)
        j = i
        while j > 0 and (text[j - 1].isalnum() or text[j - 1] in "-_" or text[j - 1] == _MARK):
            j -= 1
        label = text[j:i]
        # host after the dot, then what follows the host
        k = run_end[i + 1] if i + 1 < n and _is_run_char(text[i + 1]) else i + 1
        rest = text[k:k + 1]
        after = text[k + 1:k + 2]
        # A bare "?", "#" or ":" (or one followed by a space) is sentence punctuation, not a query or port.
        # "?"/"#" is link-like when a non-space character other than repeated sentence punctuation (? !) follows.
        link_tail = rest == "/" or (rest in ("?", "#") and bool(after) and not after.isspace() and after not in "?!！？.。｡．…") \
            or (rest == ":" and after.isdigit())
        scheme_before = text[max(0, j - 3):j].endswith("://")
        if link_tail or scheme_before or not _is_cjk_sentence_label(label):
            out[i] = "."
    return "".join(out)


_rf_cache = {"at": 0, "mints": set()}
def redflag_mints():
    """Mints our own Red Flag Alert posted in the last N days (config redflag_mint_exempt_days). Members quoting
    or asking about them are not treated as shilling another contract. Cached for 5 minutes."""
    days = int(CFG.get("redflag_mint_exempt_days", 0) or 0)
    if days <= 0:
        return set()
    if time.time() - _rf_cache["at"] > 300:
        mints = set()
        d = os.path.join(HERE, "redflags")
        for i in range(days + 1):
            p = os.path.join(d, time.strftime("%Y-%m-%d", time.localtime(time.time() - i * 86400)) + ".json")
            try:
                mints |= set(json.load(open(p)).get("posted_mints") or [])
            except Exception as e:
                sys.stderr.write("posted_mints read failed: %s\n" % type(e).__name__)
        _rf_cache.update(at=time.time(), mints=mints)
    if forum_on():
        return _rf_cache["mints"]      # Topics on: a CA someone /check'ed is still a scan request (in topic) or redirect (elsewhere)
    return _rf_cache["mints"] | features.exempt_mints(days)      # + mints looked up via /check, /paper, Launch Watch

# promo context next to an address = contract shilling (instant ban); a bare address with none of this = soft notice
SHILL_CTX = re.compile(r"(?i)\b(buy|buying|bought|ape|aping|send(ing)? it|moon\w*|gem|pump\w*|launch\w*|stealth|presale|fair ?launch|"
                       r"next \w+|early|chart|lfg|ca|contract|token|coin|going to|ticker|mc|mcap|market ?cap|x\d+|\d+ ?x|\d+(\.\d+)? ?[km])\b"
                       r"|\$[a-z][a-z0-9]{1,9}\b|🚀|💎|🔥")

# in Contract Scans "ca"/"contract" are normal words; a fake CA there = relaunch/migration/official talk, or a "CCAT" contract
FAKE_CA_SCANS = re.compile(r"(?i)\b(new token|v2|relaunch|migrat\w*|real one|official|correct)\b|\b(c ?cat|costco ?(pussy ?)?cat)\b.{0,40}\b(ca|contract)\b|\b(ca|contract)\b.{0,40}\b(c ?cat|costco ?(pussy ?)?cat)\b")
# forum mode: only clear promo words next to an address count as shilling (a bare CA or "what's this CA?" is a scan request)
SHILL_STRONG = re.compile(r"(?i)\b(buy|buying|bought|ape|aping|send(ing)? it|moon\w*|gem|gems|pump(ing|s|ed)?|stealth|presale|fair ?launch|"
                          r"next (big|bonk|pepe|wif|doge|shib)|lfg|going to \d|x\d+|\d+ ?x)\b|🚀|💎|🔥")

# begging for money / tokens (clear asks only; questions about airdrops, giveaways or price are not begging)
_FUNDS = r"(sol|solana|eth|usdc|usdt|money|cash|crypto|tokens?|coins?|funds|gas|tips?|\$[a-z]{2,10}|\$\d+|\d+(\.\d+)?\s*(sol|usd|\$)?)"
BEG_RE = re.compile(r"(?i)"
    r"\bsend me (a |some |a few |a little |any |a bit of |like )?" + _FUNDS + r"\b"
    r"|\bcan (some|any)(one|body|1)( here)?( pls| please)? (send|give|lend|spare|gift|airdrop|tip|donate)( me)? (a |some |a few |a little |any |a bit of |like )?" + _FUNDS + r"\b"
    r"|\b(any|some)(one|body|1)( here)?( pls| please)? (spare|tip|airdrop|donate|gift|lend|fund) me\b"
    r"|\bneed(ing)? (some |a little |a bit of )?gas money\b"
    r"|\bi(\s|')?(really |just |badly |urgently )?need (some |a little |a bit of |a few )?(sol|money|funds|cash)\b.{0,40}\b(pls|please|anyone|someone|somebody|help|send|spare|donate|tip)\b"
    r"|\b(pls|please|plz) (donate|send me|tip me|help me with (some )?(sol|money|gas))\b"
    r"|\bdonate (to me|me|to my|some|sol|pls|please|here|\d)"
    r"|\bdonations? (welcome|appreciated|pls|please)\b"
    r"|\btip me\b|\bairdrop me\b|\bgive me (some |a few |free )?" + _FUNDS + r"\b"
    r"|\blend me (some |a little )?" + _FUNDS + r"\b"
    r"|\bspare (me )?(some|a little|a few|any|a bit of)( \w+)? (sol|money|change|tokens?|crypto|cash|usdc|usdt|gas)\b"
    r"|\bi'?m (so |very |completely |totally )?broke\b.{0,40}\b(send|help|spare|give|tip|donate|pls|please|anyone|someone)\b")
# an address plus any ask for funds = begging (but "send it" etc. stays shill context)
ADDR_BEG_RE = re.compile(r"(?i)\b(send(?! it)\b|tip|tips|donat\w*|spare|gift|fund me|help me|help a (brother|sister|cat|fren|friend)|"
                         r"anything helps|pls|please|plz|broke|gas money|for gas)\b")

def is_begging(text, addrs):
    t = text or ""
    if BEG_RE.search(t):
        return True
    # address + a softer ask counts as begging, unless it reads like promo (then the shill instant ban applies)
    return bool(addrs) and len(addrs) == 1 and bool(ADDR_BEG_RE.search(t)) and not SHILL_CTX.search(t)

def other_addresses(text):
    out = []
    rf = redflag_mints()
    for a in SOL_ADDR.findall(text):
        if a == CA or a in rf:
            continue
        if re.search(r"[A-Z]", a) and re.search(r"[a-z]", a) and re.search(r"\d", a):
            out.append(a)
    out += [a for a in EVM_ADDR.findall(text)]
    return out

# ---------- classification ----------
_CMD_HEAD_RE = re.compile(r"^\s*/[A-Za-z0-9_]+(?:@([A-Za-z0-9_]+))?")


def _exempt_verdict(msg):
    """Full code audit H1 (Jan 1 2027): a tool command used to skip ALL moderation, so "/ask claim your airdrop at
    evil.xyz t.me/+abc" stayed up. Now: captions and commands addressed to another bot get normal moderation. For a
    tool command, moderation still runs; if the pasted text has a scam phrase or drainer link, an invite or other
    poaching, or a hidden link, the tool still answers and the original message is then deleted (no strike, since
    members paste suspicious things on purpose to check them). Visible links and public addresses stay exempt."""
    text = msg.get("text") or ""
    head = _CMD_HEAD_RE.match(text)
    other_bot = bool(head and head.group(1) and head.group(1).lower() != BOT_USER)
    if not text or other_bot:
        return classify(msg, _exempt_ok=False)
    cat, reason = classify(msg, _exempt_ok=False)
    if not cat:
        return None, None
    hidden_bad = any(e.get("type") == "text_link" and not url_allowed(e.get("url") or "")
                     for e in (msg.get("entities") or []))
    if str(reason).startswith(("scam:", "poach:", "forward:")) or hidden_bad:
        return "cmd_cleanup", reason
    if cat == "warn_respect":   # audit round 2: abuse is not something members paste to check
        return cat, reason
    return None, None


def classify(msg, _exempt_ok=True):
    """Return (category, reason). category in ban | warn_link | warn_respect | None."""
    fo = msg.get("forward_origin") or {}
    if fo.get("type") == "channel" or (msg.get("forward_from_chat") or {}).get("type") == "channel":
        return "ban", "forward:from_channel"
    text = msg.get("text") or msg.get("caption") or ""
    urls = extract_urls(msg)
    bad = [u for u in urls if not url_allowed(u)]
    # /link <url> (Phase 1 link check, Dec 18 2026): members paste suspicious links on purpose, so link-based
    # moderation (warn/ban for links) is skipped and the command handler answers with the safety verdict.
    if _exempt_ok and LINK_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /botcheck and /scambot (Fake AI Trading-Bot Detector, Dec 25 2026): members paste suspicious bot pitches, links,
    # and scam code on purpose, so moderation is skipped and the command handler answers with the scam-risk score.
    if _exempt_ok and BOTCHECK_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /solname and /namecheck (.SOL Name Check, Dec 25 2026): members paste a wallet address on purpose to see its
    # primary .sol name, so address moderation is skipped and the command handler answers with the lookup.
    if _exempt_ok and SOLNAME_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /peg and /stablepeg (Stablecoin Peg Check, Dec 25 2026): members paste a token mint address on purpose to check
    # that exact token, so address moderation is skipped and the command handler answers with the peg check.
    if _exempt_ok and PEG_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /lendhealth and /liquidation (Lend Health Check, Dec 25 2026): members paste their PUBLIC wallet address on
    # purpose to see Jupiter Lend loan health, so address moderation is skipped and the command handler answers.
    if _exempt_ok and LENDHEALTH_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /ask and /askccat (Ask Costco Cat, Dec 25 2026): members paste a contract address or X link on purpose to ask
    # about saved receipts, so link/address moderation is skipped and the command handler answers from the ledger.
    if _exempt_ok and ASK_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /shield and /agentshield (Agent Shield combined safety check, Dec 25 2026): members paste a wallet, contract
    # address, link or X handle on purpose to run a safety check, so link/address moderation is skipped.
    if _exempt_ok and SHIELD_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /stock and /stockcheck (Tokenized Stock Check, Dec 25 2026): members paste a token mint address on purpose to
    # check that exact token, so address moderation is skipped and the command handler answers with the check.
    if _exempt_ok and STOCK_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /bags, /honestbags and /realvalue (Honest Bags, Dec 25 2026): members paste their PUBLIC wallet address on
    # purpose to see paper value vs real exit value, so address moderation is skipped and the command handler answers.
    if _exempt_ok and BAGS_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /program, /programguard and /pguard (Program Guard, Dec 25 2026): members paste a PUBLIC Program ID on
    # purpose to see who can change that app, so address moderation is skipped and the command handler answers.
    if _exempt_ok and PGUARD_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /lst and /lstpeg (LST Peg Check, Dec 25 2026): members paste a PUBLIC LST mint or stake pool address on
    # purpose to check its peg, so address moderation is skipped and the command handler answers.
    if _exempt_ok and LSTPEG_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /stake and /stakecheck (Stake Check, Dec 25 2026): members paste a PUBLIC wallet, stake account or validator
    # address on purpose to check staking health, so address moderation is skipped and the command handler answers.
    if _exempt_ok and STAKECHECK_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /vol, /volxray and /wash (Volume X-Ray, Dec 25 2026): members paste a PUBLIC token mint on purpose to check
    # whether its volume looks organic or wash-traded, so address moderation is skipped and the command handler answers.
    if _exempt_ok and VOLXRAY_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /feetrail and /feetrace (Fee Trail, Dec 25 2026): members paste a PUBLIC Pump.fun coin mint on purpose to see
    # who gets paid its creator fees, so address moderation is skipped and the command handler answers.
    if _exempt_ok and FEETRAIL_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /exitladder and /ladder (Exit Ladder, Dec 25 2026): an offline position-size / take-profit planner. If someone
    # pastes a secret by mistake, the command handler refuses it (and deletes it) instead of address moderation acting.
    if _exempt_ok and EXITLADDER_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /nonceguard (Nonce Guard, Dec 25 2026): members paste a PUBLIC wallet address on purpose to check for a wallet
    # takeover or durable nonce trap. If someone pastes a secret by mistake, the command handler refuses it (and
    # deletes it) instead of address moderation acting.
    if _exempt_ok and NONCEGUARD_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /unlockwatch and /unlocks (Unlock Watch, Dec 25 2026): members paste a PUBLIC token mint on purpose to see lock
    # vaults and upcoming unlocks. If someone pastes a secret by mistake, the command handler refuses it (and deletes
    # it) instead of address moderation acting.
    if _exempt_ok and UNLOCKWATCH_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /sandwichcheck and /mevcheck (Sandwich Check, Dec 25 2026): members paste a PUBLIC wallet, transaction signature,
    # mint or pool on purpose to see if a swap was sandwiched. If someone pastes a secret by mistake, the command
    # handler refuses it (and deletes it) instead of address moderation acting.
    if _exempt_ok and SANDWICHCHECK_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /feemeter (Fee Meter in chat, Dec 25 2026): a fee calculator that only needs plain numbers. If someone pastes a
    # secret by mistake, the command handler refuses it (and deletes it) instead of moderation acting.
    if _exempt_ok and fee_meter_tg is not None and FEEMETER_CMD_RE.match(text.strip()) and fee_meter_tg.mode() != "off":
        return _exempt_verdict(msg)
    # /walletradar and /delegates (Wallet Radar, Dec 25 2026): members paste a PUBLIC Solana or 0x EVM wallet on purpose
    # to check delegates and approvals. If someone pastes a secret by mistake, the command handler refuses it (and
    # deletes it) instead of address moderation acting.
    if _exempt_ok and WALLETRADAR_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /launchradar and /firstradar (Launch Radar, Dec 25 2026): members paste a PUBLIC token mint or a
    # Solscan / DexScreener link on purpose to score a launch, so address/link moderation is skipped and the
    # command handler answers with the verdict. If someone pastes a secret by mistake, the command handler refuses it
    # (and deletes it).
    if _exempt_ok and LAUNCHRADAR_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /copyaudit and /whaleaudit (Copy-Trader Wallet Audit, Dec 25 2026): members paste a PUBLIC wallet address or a
    # Solscan / explorer wallet link on purpose to audit a copy-trader wallet, so address/link moderation is skipped and the
    # command handler answers with the verdict. If someone pastes a secret by mistake, the command handler refuses it
    # (and deletes it).
    if _exempt_ok and COPYAUDIT_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /safetyhub and /safetycheck (Safety Hub, Dec 25 2026): members paste a PUBLIC address, $TICKER or link on purpose
    # to be routed to the right safety check, so address/link moderation is skipped and the command handler answers.
    # If someone pastes a secret by mistake, the command handler refuses it (and deletes it).
    if _exempt_ok and SAFETYHUB_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /poolcash and /cashinside (Pool Cash Check, Dec 26 2026): members paste a token mint, pool address, $TICKER or link
    # on purpose, so address/link moderation is skipped and the command handler answers (and refuses + deletes a secret).
    if _exempt_ok and POOL_CASH_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /detox and /spldetox (SPL Approval & Drain Checker, Dec 27 2026): members paste a PUBLIC Solana wallet or a
    # Solscan / explorer account link on purpose, so address/link moderation is skipped and the command handler answers
    # (and refuses + deletes a secret).
    if _exempt_ok and SPL_DRAIN_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /bigbuyers and /buyercheck (Big Buyers Check, Dec 26 2026): members paste a token mint, pool address,
    # $TICKER or link on purpose, so address/link moderation is skipped and the command handler answers (and refuses +
    # deletes a secret).
    if _exempt_ok and BIG_BUYERS_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /supplygap and /notcirculating (Supply Gap Check, Dec 31 2026): members paste a token mint, pool address,
    # $TICKER or link on purpose, so address/link moderation is skipped and the command handler answers (and refuses +
    # deletes a secret).
    # Dec 31 2026 fix check (Claude M1): only when the module loaded, its mode allows this sender and the argument is
    # ONE supported input (or a secret the tool deletes itself); anything else goes through normal moderation.
    _sgm = SUPPLY_GAP_CMD_RE.match(text.strip()) if _exempt_ok else None
    if _sgm and supply_gap_tg is not None and supply_gap_tg.mod_exempt(sys.modules[__name__], msg, text.strip()[_sgm.end():]):
        return _exempt_verdict(msg)
    # /coinage and /howold (Coin Age Check, Dec 26 2026): members paste a token mint, pool address,
    # $TICKER or link on purpose, so address/link moderation is skipped and the command handler answers (and refuses +
    # deletes a secret).
    if _exempt_ok and COIN_AGE_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /quickflip and /flipcheck (Quick-Flip Check, Dec 26 2026): members paste a token mint, pool address,
    # $TICKER or link on purpose, so address/link moderation is skipped and the command handler answers (and refuses +
    # deletes a secret).
    if _exempt_ok and QUICK_FLIP_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /soldgone and /exitedsellers (Sold-and-Gone Check, Dec 26 2026): members paste a token mint, pool address,
    # $TICKER or link on purpose, so address/link moderation is skipped and the command handler answers (and refuses +
    # deletes a secret).
    if _exempt_ok and SOLD_GONE_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /socialmatch and /linkmatch (Social Links Match Check, Dec 26 2026): members paste a token mint, pool address,
    # $TICKER or link on purpose, so address/link moderation is skipped and the command handler answers (and refuses +
    # deletes a secret).
    if _exempt_ok and SOCIAL_MATCH_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /frompeak and /peakcheck (From-the-Peak Check, Dec 26 2026): members paste a token mint, pool address, $TICKER or link
    # on purpose, so address/link moderation is skipped and the command handler answers (and refuses + deletes a secret).
    if _exempt_ok and FROM_PEAK_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /whataddress and /addresstype (What Is This Address?, Dec 26 2026): members paste an address, .sol name or link
    # on purpose, so address/link moderation is skipped and the command handler answers (and refuses + deletes a secret).
    if _exempt_ok and WHAT_ADDRESS_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /pairedwith and /quotepair (Paired-With Check, Dec 26 2026): members paste a token mint, pool address, $TICKER or link
    # on purpose, so address/link moderation is skipped and the command handler answers (and refuses + deletes a secret).
    if _exempt_ok and PAIRED_WITH_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /handedout and /devside (Handed-Out Supply Check, Dec 26 2026): members paste a token mint, pool address, $TICKER or link
    # on purpose, so address/link moderation is skipped and the command handler answers (and refuses + deletes a secret).
    if _exempt_ok and HANDED_OUT_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /holderbreadth and /dustholders (Holder Breadth Check, Dec 26 2026): members paste a token mint, pool address, $TICKER or link
    # on purpose, so address/link moderation is skipped and the command handler answers (and refuses + deletes a secret).
    if _exempt_ok and HOLDER_BREADTH_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /metacheck and /namechange (Name & Logo Change Check, Dec 26 2026): members paste a token mint, pool address, $TICKER or link
    # on purpose, so address/link moderation is skipped and the command handler answers (and refuses + deletes a secret).
    if _exempt_ok and META_CHECK_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /devcashout and /devcash (Dev Cash-Out Trace, Dec 26 2026): members paste a token mint, pool address, $TICKER or link
    # on purpose, so address/link moderation is skipped and the command handler answers (and refuses + deletes a secret).
    if _exempt_ok and DEV_CASHOUT_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /lpowners and /wholp (LP Owner Check, Dec 26 2026): members paste a token mint, pool address, $TICKER or link
    # on purpose, so address/link moderation is skipped and the command handler answers (and refuses + deletes a secret).
    if _exempt_ok and LP_OWNERS_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /giftcheck and /boughtor (Bought or Gifted Check, Dec 26 2026): members paste a public wallet (and maybe a mint) or link
    # on purpose, so address/link moderation is skipped and the command handler answers (and refuses + deletes a secret).
    if _exempt_ok and GIFT_CHECK_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /paircheck and /sidepools (Real Pool / Side-Pool Check, Dec 26 2026): members paste a token mint, pool address or link
    # on purpose, so address/link moderation is skipped and the command handler answers (and refuses + deletes a secret).
    if _exempt_ok and PAIR_CHECK_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /sellpressure and /bigsells (Sell Pressure Check, Dec 26 2026): members paste a token mint, pool address or link
    # on purpose, so address/link moderation is skipped and the command handler answers (and refuses + deletes a secret).
    if _exempt_ok and SELL_PRESSURE_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /gradcheck and /aftergrad (Graduation Health Check, Dec 25 2026): members paste a token mint, pool address or link
    # on purpose, so address/link moderation is skipped and the command handler answers (and refuses + deletes a secret).
    if _exempt_ok and GRAD_CHECK_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /lpwatch and /pooldrain (Liquidity Drain Watch, Dec 25 2026): members paste a token mint, pool address or link
    # on purpose, so address/link moderation is skipped and the command handler answers (and refuses + deletes a secret).
    if _exempt_ok and LP_WATCH_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /hijackcheck and /tokentakeover (Token-Account Hijack Check, Dec 25 2026): members paste a PUBLIC wallet or a link
    # on purpose, so address/link moderation is skipped and the command handler answers (and refuses + deletes a secret).
    if _exempt_ok and HIJACK_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /sweepcheck and /solsweep (Sweeper-Bot Detector, Dec 25 2026): members paste a PUBLIC wallet or a link on purpose,
    # so address/link moderation is skipped and the command handler answers (and refuses + deletes a pasted secret).
    if _exempt_ok and SWEEPER_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /entrymap and /holderentry (Holder Entry Map, Dec 25 2026): members paste a token mint or a link on purpose,
    # so address/link moderation is skipped and the command handler answers (and refuses + deletes a pasted secret).
    if _exempt_ok and ENTRYMAP_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /taxpnl and /costbasis (Year-End PnL Helper, Dec 25 2026): members paste a PUBLIC wallet or a link on purpose,
    # so address/link moderation is skipped and the command handler answers (and refuses + deletes a pasted secret).
    if _exempt_ok and TAXPNL_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /samedev and /devbag (Same-Dev Bag Check, Dec 25 2026): members paste a token mint, a link or a PUBLIC wallet on purpose,
    # so address/link moderation is skipped and the command handler answers (and refuses + deletes a pasted secret).
    if _exempt_ok and SAMEDEV_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # Guided /tools commands (/walletage, /whofunded, /apecheck, Dec 29 2026): skip link moderation ONLY for a plain-text
    # command from a member allowed to use that tool, followed by exactly one address or one validated explorer link.
    # Everything else (extra text/links, hidden links, captions, edits, buttons, admin-only tools) is moderated normally.
    if guided_tools is not None:
        try:
            if guided_tools.moderation_exempt(sys.modules[__name__], msg):
                # DH-H1: drainer and other-group blocks always apply, even to an exempt DeFi Protocol Health input.
                if not (hasattr(guided_tools, "defi_blocked_link")
                        and guided_tools.defi_blocked_link(sys.modules[__name__], msg, bad)):
                    return None, None
        except Exception as e:
            sys.stderr.write("guided_tools classify check failed: %s\n" % type(e).__name__)
    # /excessrent and /rentexcess (Excess Rent Finder, Dec 25 2026): members paste a PUBLIC wallet or a link on purpose,
    # so address/link moderation is skipped and the command handler answers (and refuses + deletes a pasted secret).
    if _exempt_ok and EXCESSRENT_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /redflagwall and /flagwall (Red Flag Wall, Dec 25 2026): members search case studies and may paste a secret or link by mistake,
    # so address/link moderation is skipped and the command handler answers (and refuses + deletes a pasted secret).
    if _exempt_ok and RFW_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /rugsim and /rugproof (Rug-Proof Simulator, Dec 25 2026): members play a practice game and may paste a secret by mistake,
    # so address/link moderation is skipped and the command handler answers (and refuses + deletes a pasted secret).
    if _exempt_ok and RUGSIM_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /tokenomics and /fdvlab (Tokenomics Lab, Dec 25 2026): members type token numbers (or paste a PUBLIC mint or link by mistake),
    # so address/link moderation is skipped and the command handler answers.
    # If someone pastes a secret by mistake, the command handler refuses it (and deletes it).
    if _exempt_ok and TOKENOMICS_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /poisonradar and /addrcheck (Poison Radar, Dec 25 2026): members paste a PUBLIC wallet address, an explorer account link or two
    # addresses to compare on purpose, so address/link moderation is skipped and the command handler answers.
    # If someone pastes a secret by mistake, the command handler refuses it (and deletes it).
    if _exempt_ok and POISONRADAR_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /rugscore and /ruggrade (Rug-Check Scorecard, Dec 25 2026): members paste a PUBLIC token mint or a
    # RugCheck / DexScreener / Solscan link on purpose to grade a token, so address/link moderation is skipped and the
    # command handler answers with the scorecard. If someone pastes a secret by mistake, the command handler refuses it
    # (and deletes it).
    if _exempt_ok and RUGSCORE_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /bubblexray and /bubbles (Holder Bubble Map & Bundle X-Ray, Dec 25 2026): members paste a PUBLIC token mint or a
    # Solscan / DexScreener link on purpose to map holder clusters, so address/link moderation is skipped and the
    # command handler answers with the verdict. If someone pastes a secret by mistake, the command handler refuses it
    # (and deletes it).
    if _exempt_ok and BUBBLEXRAY_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /copycat and /copycatradar (Copycat & Serial-Rugger Radar, Dec 25 2026): members paste a PUBLIC token mint or a
    # Solscan / DexScreener link on purpose to look for lookalike clones, so address/link moderation is skipped and the
    # command handler answers with the verdict. If someone pastes a secret by mistake, the command handler refuses it
    # (and deletes it).
    if _exempt_ok and COPYCAT_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /linkxray and /checklink (Link X-Ray, Dec 25 2026): members paste a suspicious link on purpose to see phishing
    # and fake-airdrop signs, so link-based moderation is skipped and the command handler answers with the verdict.
    # If someone pastes a secret by mistake, the command handler refuses it (and deletes it).
    if _exempt_ok and LINKXRAY_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /portscan and /rugscan (Portfolio Rug-Exposure Scan, Dec 25 2026): members paste a PUBLIC Solana wallet on purpose
    # to see how much of it sits in rugged, dead or risky coins. If someone pastes a secret by mistake, the command
    # handler refuses it (and deletes it) instead of address moderation acting.
    if _exempt_ok and PORTSCAN_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /rentreclaim and /reclaim (Rent Reclaim, Dec 25 2026): members paste a PUBLIC Solana wallet on purpose to count
    # empty token accounts and locked rent. If someone pastes a secret by mistake, the command handler refuses it
    # (and deletes it) instead of address moderation acting.
    if _exempt_ok and RENTRECLAIM_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /firstaid and /hacked (Crypto First-Aid, Dec 25 2026): an offline emergency checklist; it needs no pasted data.
    # If a panicked member pastes a secret by mistake, the command handler refuses it (and deletes it) instead of
    # moderation acting.
    if _exempt_ok and FIRSTAID_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # /signdecoder and /decode (Sign Decoder, Dec 25 2026): members paste a Solana transaction or signature on purpose
    # to see what it does before signing. If someone pastes a secret by mistake, the command handler refuses it (and
    # deletes it) instead of moderation acting.
    if _exempt_ok and SIGNDECODER_CMD_RE.match(text.strip()):
        return _exempt_verdict(msg)
    # scams
    for r in SCAM_RE:
        if r.search(text):
            return "ban", f"scam:phrase:{r.pattern}"[:120]
    cmd_shaped = bool(CMD_SHAPE.match(text.strip()))       # a bare /check or /paper command is not shilling
    # KEP-591 (Dec 30 2026): CMD_SHAPE allows up to 6 arguments, so "/check <CA> everyone buy $PEPE now 100x" was
    # exempt from the ticker-shill check. Keep the exemption for /paper buy ..., but not when a command carries a
    # buy-shill phrase for another ticker.
    cmd_shill = cmd_shaped and not re.match(r"(?i)^/paper(?:@\w+)?\b", text.strip()) and any(
        mm.group(3).upper() not in TICKER_OK for mm in SHILL_BUY_RE.finditer(text))
    addrs = [] if cmd_shaped else other_addresses(text)
    scan_topic = bool(addrs) and in_scans(msg)
    if addrs and (FAKE_CA_SCANS.search(text) if scan_topic else FAKE_CA_CTX.search(text)):
        return "ban", f"scam:fake_ca:{addrs[0][:12]}"
    for u in bad:
        host, path, _ = norm_url(u)
        if host_in(host, path, CFG["dex_launchpad_hosts"]):
            continue                              # handled as shill below
        if DRAINER_KW.search(host + path):
            return "ban", f"scam:drainer_link:{host}{path}"[:120]
    # our own members' referral links are removed politely, not banned as poaching
    if referral is not None and (referral.is_own_link(text) or any(referral.is_own_link(u) for u in urls)):
        return "ref_link", "referral_link"
    # poaching
    if INVITE_RE.search(text) or any(INVITE_RE.search(u) for u in urls):
        return "ban", "poach:invite_link"
    for u in bad:
        host, path, _ = norm_url(u)
        if host_in(host, path, CFG["other_group_hosts"]):
            return "ban", f"poach:group_link:{host}{path}"[:120]
    for r in POACH_RE:
        if r.search(text):
            return "ban", f"poach:phrase:{r.pattern}"[:120]
    # shilling
    for u in bad:
        host, path, _ = norm_url(u)
        if host_in(host, path, CFG["dex_launchpad_hosts"]):
            return "ban", f"shill:dex_link:{host}{path}"[:120]
    if not cmd_shaped and not bad and is_begging(text, addrs):
        return "beg", "beg:" + (f"with_addr:{addrs[0][:12]}" if addrs else "ask")
    if addrs and not bad and forum_on():            # Topics on: scans live in the Contract Scans topic
        if SHILL_STRONG.search(text):
            return "ban", f"shill:other_contract:{addrs[0][:12]}"
        if in_scans(msg):
            return "scan", f"scan:{addrs[0]}"
        return "offtopic_addr", f"offtopic_addr:{addrs[0]}"
    if addrs and (SHILL_CTX.search(text) or len(addrs) > 1 or bad):
        return "ban", f"shill:other_contract:{addrs[0][:12]}"
    if addrs:
        return "notice_wallet", f"wallet_addr:{addrs[0][:12]}"   # bare address: soft notice, no strike
    for m in ([] if (cmd_shaped and not cmd_shill) else SHILL_BUY_RE.finditer(text)):
        if m.group(3).upper() not in TICKER_OK:
            return "ban", f"shill:ticker:${m.group(3).upper()}"
    # disrespect
    for r in DISRESPECT_RE:
        if r.search(text):
            return "warn_respect", f"disrespect:{r.pattern}"[:120]
    # other links
    if bad:
        host, path, _ = norm_url(bad[0])
        return "warn_link", f"link:{host}{path}"[:120]
    return None, None

def queue_kind(msg):
    text = (msg.get("text") or msg.get("caption") or "").strip()
    if not text or text.startswith("/"):
        return None
    if any(r.search(text) for r in FUD_RE):
        return "possible_fud"
    low = text.lower()
    first = re.sub(r"[^a-z]", "", (low.split() or [""])[0])
    rt = msg.get("reply_to_message") or {}
    if ("?" in text or first in CFG["question_starts"] or "@" + BOT_USER in low
            or ((rt.get("from") or {}).get("username") or "").lower() == BOT_USER
            or re.search(r"\badmins?\b", low)):
        return "question"
    return None

# ---------- actions ----------
def sender(msg):
    frm = msg.get("from") or {}
    sc = msg.get("sender_chat")
    if sc:
        return {"user_id": sc["id"], "username": sc.get("username"), "first_name": sc.get("title"), "is_chat": True}
    return {"user_id": frm.get("id"), "username": frm.get("username"), "first_name": frm.get("first_name"), "is_chat": False}

def mention_html(user_id, username, first_name):
    if username:
        return "@" + html.escape(username)
    name = html.escape((first_name or "friend")[:32])
    return f'<a href="tg://user?id={int(user_id)}">{name}</a>'

def ban_user(user_id, message_id, reason, is_chat=False, who=None, snippet=None, source="bot"):
    if message_id:
        act("deleteMessage", reason, chat_id=CHAT_ID, message_id=int(message_id))
    if is_chat:
        res = act("banChatSenderChat", reason, chat_id=CHAT_ID, sender_chat_id=int(user_id))
    else:
        res = act("banChatMember", reason, chat_id=CHAT_ID, user_id=int(user_id), revoke_messages=True)
    with mod_state() as ms:
        ms["bans"].append({"user_id": user_id, "at": time.time(), "reason": reason})
        ms["strikes"].pop(str(user_id), None)
        if message_id:
            ms["handled"].append(int(message_id))
    log("BANNED", source=source, user_id=user_id, who=who, reason=reason, snippet=snippet, ok=res.get("ok"))
    return res

def warn_user(user_id, message_id, reason, username=None, first_name=None, kind="respect", is_chat=False, snippet=None, source="bot"):
    """Delete, add a strike; 2nd strike within the window = ban. Returns 'warned' or 'banned'."""
    now = time.time()
    with mod_state() as ms:
        hist = [t for t in ms["strikes"].get(str(user_id), []) if now - t < CFG["strike_window_seconds"]] + [now]
        ms["strikes"][str(user_id)] = hist
        if message_id:
            ms["handled"].append(int(message_id))
    if len(hist) >= 2:
        ban_user(user_id, message_id, f"2nd_strike:{reason}", is_chat=is_chat, who=username or first_name, snippet=snippet, source=source)
        return "banned"
    if message_id:
        act("deleteMessage", reason, chat_id=CHAT_ID, message_id=int(message_id))
    text = TXT["warn_link" if kind == "link" else "warn_respect"].replace("{mention}", mention_html(user_id, username, first_name))
    res = act("sendMessage", f"warning:{reason}", chat_id=CHAT_ID, text=text, parse_mode="HTML",
              link_preview_options={"is_disabled": True})
    schedule_delete((res.get("result") or {}).get("message_id"), CFG["warning_delete_after_seconds"])
    log("WARNED", source=source, user_id=user_id, who=username or first_name, reason=reason, snippet=snippet, strike=1)
    return "warned"

def ladder_bump(kind, user_id, message_id=None):
    """Record one offense on a ladder ('wallet' | 'beg'); return the count within the rolling window.
    Kept in ladder.json, separate from disrespect strikes (never counts toward the 2-strike ban)."""
    now = time.time(); win = CFG.get("ladder_window_seconds", 2592000)
    with locked():
        try:
            ld = json.load(open(LADDER_PATH))
        except Exception:
            ld = {}
        hist = [t for t in ld.setdefault(kind, {}).get(str(user_id), []) if now - t < win] + [now]
        ld[kind][str(user_id)] = hist
        for k in list(ld):                        # prune expired entries
            ld[k] = {u: [t for t in ts if now - t < win] for u, ts in ld[k].items() if any(now - t < win for t in ts)}
        tmp = LADDER_PATH + ".tmp"
        json.dump(ld, open(tmp, "w"))
        os.replace(tmp, LADDER_PATH)
    if message_id:
        with mod_state() as ms:
            ms["handled"].append(int(message_id))
    return len(hist)

def ladder_clear(user_id):
    with locked():
        try:
            ld = json.load(open(LADDER_PATH))
        except Exception:
            return
        for k in ld:
            ld[k].pop(str(user_id), None)
        tmp = LADDER_PATH + ".tmp"
        json.dump(ld, open(tmp, "w"))
        os.replace(tmp, LADDER_PATH)

def wallet_notice(user_id, message_id, reason, username=None, first_name=None, snippet=None, source="bot", is_chat=False):
    """Bare wallet address ladder (30 days): 1st soft notice, 2nd stronger notice (both auto-delete), 3rd ban."""
    n = ladder_bump("wallet", user_id, message_id)
    if n >= 3:
        ban_user(user_id, message_id, f"wallet_ladder_3:{reason}", is_chat=is_chat, who=username or first_name, snippet=snippet, source=source)
        ladder_clear(user_id)
        return "banned"
    if message_id:
        act("deleteMessage", reason, chat_id=CHAT_ID, message_id=int(message_id))
    text = TXT["notice_wallet" if n == 1 else "notice_wallet_2"].replace("{mention}", mention_html(user_id, username, first_name))
    res = act("sendMessage", f"notice{n}:{reason}", chat_id=CHAT_ID, text=text, parse_mode="HTML",
              link_preview_options={"is_disabled": True})
    schedule_delete((res.get("result") or {}).get("message_id"), CFG["warning_delete_after_seconds"])
    log("WALLET_NOTICE", source=source, user_id=user_id, who=username or first_name, reason=reason, snippet=snippet, level=n)
    return "noticed"

def beg_warn(user_id, message_id, reason, username=None, first_name=None, snippet=None, source="bot", is_chat=False):
    """Begging ladder (30 days): 1st delete + firm warning that stays posted, 2nd ban."""
    n = ladder_bump("beg", user_id, message_id)
    if n >= 2:
        ban_user(user_id, message_id, f"beg_ladder_2:{reason}", is_chat=is_chat, who=username or first_name, snippet=snippet, source=source)
        ladder_clear(user_id)
        return "banned"
    if message_id:
        act("deleteMessage", reason, chat_id=CHAT_ID, message_id=int(message_id))
    text = TXT["warn_beg"].replace("{mention}", mention_html(user_id, username, first_name))
    act("sendMessage", f"begwarn:{reason}", chat_id=CHAT_ID, text=text, parse_mode="HTML",
        link_preview_options={"is_disabled": True})
    log("BEG_WARNED", source=source, user_id=user_id, who=username or first_name, reason=reason, snippet=snippet, level=n)
    return "warned"

def moderate(msg):
    cat, reason = classify(msg)
    if not cat:
        return None
    if guided_tools is not None and cat in ("ban", "warn_link", "offtopic_addr"):
        try:
            _uc = guided_tools.unloaded_command(msg) if hasattr(guided_tools, "unloaded_command") else None
        except Exception as e:
            sys.stderr.write("guided_tools unloaded check failed: %s\n" % type(e).__name__)
            _uc = None
        if _uc:
            cat, reason = "tool_unavailable", "guided_tool_unloaded:" + _uc
    if cat == "cmd_cleanup":   # full audit H1: let the tool answer, then remove the risky original (no strike)
        mid = msg.get("message_id")
        if mid:
            schedule_delete(int(mid), 10)
        msg["_ccat_cmd_cleanup"] = True
        log("CMD_CLEANUP", reason=redact(str(reason))[:120])
        return None
    s = sender(msg)
    snippet = (msg.get("text") or msg.get("caption") or "")[:160]
    if cat == "scan":
        features.handle("check", reason.split(":", 1)[1], msg, auto=True)
        return "scan"
    if cat == "offtopic_addr":
        return offtopic_address(msg, reason.split(":", 1)[1], s, snippet)
    if cat == "ref_link":
        return referral.notice(sys.modules[__name__], msg)
    if cat == "notice_wallet":
        return wallet_notice(s["user_id"], msg["message_id"], reason, s["username"], s["first_name"], snippet=snippet, is_chat=s["is_chat"])
    if cat == "beg":
        return beg_warn(s["user_id"], msg["message_id"], reason, s["username"], s["first_name"], snippet=snippet, is_chat=s["is_chat"])
    if cat == "tool_unavailable":   # P7-L3: our module failed to load; delete, tell them, never ban
        if msg.get("message_id"):
            act("deleteMessage", reason, chat_id=CHAT_ID, message_id=int(msg["message_id"]))
        res = act("sendMessage", "tool_unavailable", chat_id=CHAT_ID,
                  text="\u23F8\uFE0F That tool is temporarily unavailable. Please try again later.",
                  link_preview_options={"is_disabled": True})
        schedule_delete((res.get("result") or {}).get("message_id") if isinstance(res, dict) else None,
                        CFG["warning_delete_after_seconds"])
        log("TOOL_UNAVAILABLE", user_id=s["user_id"], who=s["username"] or s["first_name"], reason=reason, snippet=snippet)
        return "removed"
    if cat == "ban":
        ban_user(s["user_id"], msg["message_id"], reason, is_chat=s["is_chat"], who=s["username"] or s["first_name"], snippet=snippet)
        return "banned"
    return warn_user(s["user_id"], msg["message_id"], reason, s["username"], s["first_name"],
                     kind="link" if cat == "warn_link" else "respect", is_chat=s["is_chat"], snippet=snippet)

_redirect_cool = {}
def scan_redirect(msg, reason, delete=True):
    """Forum mode: delete a scan/CA posted outside Contract Scans and point the member there. No strike."""
    s = sender(msg); mid = msg.get("message_id")
    if delete and mid:
        act("deleteMessage", reason, chat_id=CHAT_ID, message_id=int(mid))
        with mod_state() as ms:
            ms["handled"].append(int(mid))
    log("SCAN_REDIRECT", user_id=s["user_id"], who=s["username"] or s["first_name"], reason=reason,
        snippet=(msg.get("text") or msg.get("caption") or "")[:160])
    if time.time() - _redirect_cool.get(s["user_id"], 0) < 60:
        return "redirected"
    _redirect_cool[s["user_id"]] = time.time()
    link = topic_link("contract_scans")
    text = TXT.get("scan_redirect", "{mention}, no worries 🙏 Paste the CA in 🔎 Contract Scans{link} for an instant scan. /check &lt;CA&gt; works there too; /score &lt;CA&gt; and /ascore &lt;CA&gt; work in any topic. No strike.")
    text = text.replace("{mention}", mention_html(s["user_id"], s["username"], s["first_name"])).replace("{link}", f": {link}" if link else "")
    res = act("sendMessage", f"scan_redirect:{reason}", chat_id=CHAT_ID, text=text, parse_mode="HTML",
              link_preview_options={"is_disabled": True})
    schedule_delete((res.get("result") or {}).get("message_id"), CFG["warning_delete_after_seconds"])
    return "redirected"

def offtopic_address(msg, addr, s, snippet):
    """Forum mode, outside Contract Scans: a token CA (or anything we can't confirm is a wallet) is redirected, no strike.
    A confirmed wallet address keeps the wallet ladder."""
    kind = "unknown" if EVM_ADDR.fullmatch(addr) else features.account_kind(addr)
    if kind == "wallet":
        return wallet_notice(s["user_id"], msg["message_id"], f"wallet_addr:{addr[:12]}", s["username"], s["first_name"],
                             snippet=snippet, is_chat=s["is_chat"])
    return scan_redirect(msg, f"offtopic_ca:{kind}:{addr[:12]}")

MAX_TG_TEXT = 4096

def send(text, why, reply_to=None, thread=None, chat_id=None, reply_markup=None):
    text = str(text or "")
    if len(text) > MAX_TG_TEXT:
        suffix = "\n… (trimmed for Telegram length limit)"
        cut = text[:MAX_TG_TEXT - len(suffix)]
        if "\n" in cut:
            cut = cut.rsplit("\n", 1)[0]
        text = cut + suffix
    p = {"chat_id": int(chat_id) if chat_id is not None else CHAT_ID, "text": text, "link_preview_options": {"is_disabled": True}}
    if thread:
        p["message_thread_id"] = int(thread)
    if reply_to:
        p["reply_parameters"] = {"message_id": int(reply_to), "allow_sending_without_reply": True}
    if reply_markup is not None:
        p["reply_markup"] = reply_markup
    return act("sendMessage", why, **p)

SAFE_NAME = re.compile(r"(?i)(https?:|www\.|t\.me|\.com|\.io|@|airdrop|support)")
_NAME_DOMAIN_RE = re.compile(r"\S[.\u3002\uff0e\uff61]\S")   # FULLAUDIT_BM M3 / BM2: any dot inside a word (incl. Unicode domains)


def _unsafe_name(n):
    """FULLAUDIT_BM M3: NFKC-normalize, drop invisible characters, then refuse names with any domain-like text."""
    t = unicodedata.normalize("NFKC", n or "")
    t = "".join(ch for ch in t if unicodedata.category(ch) not in ("Cf", "Cc", "Mn"))
    return bool(SAFE_NAME.search(t) or _NAME_DOMAIN_RE.search(t))
def welcome(st, users, src_msg_id=None):
    users = [u for u in users if not u.get("is_bot")]
    if not users:
        return
    now = time.time()
    if src_msg_id and CFG.get("delete_join_service_messages"):
        act("deleteMessage", "join_service_message", chat_id=CHAT_ID, message_id=src_msg_id)
    lw = st.get("last_welcome")
    if lw and now - lw["at"] < CFG["welcome_min_gap_seconds"]:
        log("welcome_skipped_recent", users=[u.get("id") for u in users])
        return
    names = []
    for u in users[:5]:
        n = (u.get("first_name") or "").strip()[:32]
        names.append(n if n and not _unsafe_name(n) else TXT["welcome_fallback_name"])
    text = TXT["welcome"].replace("{names}", ", ".join(dict.fromkeys(names)))
    if lw and lw.get("message_id"):
        act("deleteMessage", "replace_old_welcome", chat_id=CHAT_ID, message_id=lw["message_id"])
        with mod_state() as ms:
            ms["pending_deletes"] = [p for p in ms["pending_deletes"] if p["message_id"] != lw["message_id"]]
    _wmk = None
    try:   # Dec 30 2026: "New here? Start" button, only while the onboarding wizard is public
        import onboarding_wizard_tg
        _wmk = onboarding_wizard_tg.welcome_markup()
    except Exception as e:
        log("onboarding_welcome_error", error=type(e).__name__)
    res = send(text, "welcome", reply_markup=_wmk)
    mid = (res.get("result") or {}).get("message_id")
    st["last_welcome"] = {"at": now, "message_id": mid}
    schedule_delete(mid, CFG["welcome_delete_after_seconds"])

LINK_CMD_RE = re.compile(r"(?i)^/link(?:@\w+)?(?:\s|$)")
BOTCHECK_CMD_RE = re.compile(r"(?i)^/(?:botcheck|scambot)(?:@\w+)?(?:\s|$)")
SOLNAME_CMD_RE = re.compile(r"(?i)^/(?:solname|namecheck)(?:@\w+)?(?:\s|$)")
PEG_CMD_RE = re.compile(r"(?i)^/(?:peg|stablepeg)(?:@\w+)?(?:\s|$)")
LENDHEALTH_CMD_RE = re.compile(r"(?i)^/(?:lendhealth|liquidation)(?:@\w+)?(?:\s|$)")
ASK_CMD_RE = re.compile(r"(?i)^/(?:ask|askccat)(?:@\w+)?(?:\s|$)")
STOCK_CMD_RE = re.compile(r"(?i)^/(?:stock|stockcheck)(?:@\w+)?(?:\s|$)")
BAGS_CMD_RE = re.compile(r"(?i)^/(?:bags|honestbags|realvalue)(?:@\w+)?(?:\s|$)")
PGUARD_CMD_RE = re.compile(r"(?i)^/(?:program|programguard|pguard)(?:@\w+)?(?:\s|$)")
LSTPEG_CMD_RE = re.compile(r"(?i)^/(?:lst|lstpeg)(?:@\w+)?(?:\s|$)")
STAKECHECK_CMD_RE = re.compile(r"(?i)^/(?:stake|stakecheck)(?:@\w+)?(?:\s|$)")
VOLXRAY_CMD_RE = re.compile(r"(?i)^/(?:vol|volxray|wash)(?:@\w+)?(?:\s|$)")
FEETRAIL_CMD_RE = re.compile(r"(?i)^/(?:feetrail|feetrace)(?:@\w+)?(?:\s|$)")
EXITLADDER_CMD_RE = re.compile(r"(?i)^/(?:exitladder|ladder)(?:@\w+)?(?:\s|$)")
NONCEGUARD_CMD_RE = re.compile(r"(?i)^/nonceguard(?:@\w+)?(?:\s|$)")
UNLOCKWATCH_CMD_RE = re.compile(r"(?i)^/(?:unlockwatch|unlocks)(?:@\w+)?(?:\s|$)")
SANDWICHCHECK_CMD_RE = re.compile(r"(?i)^/(?:sandwichcheck|mevcheck)(?:@\w+)?(?:\s|$)")
FEEMETER_CMD_RE = re.compile(r"(?i)^/feemeter(?:@\w+)?(?:\s|$)")
WALLETRADAR_CMD_RE = re.compile(r"(?i)^/(?:walletradar|delegates)(?:@\w+)?(?:\s|$)")
SIGNDECODER_CMD_RE = re.compile(r"(?i)^/(?:signdecoder|decode)(?:@\w+)?(?:\s|$)")
FIRSTAID_CMD_RE = re.compile(r"(?i)^/(?:firstaid|hacked)(?:@\w+)?(?:\s|$)")
RENTRECLAIM_CMD_RE = re.compile(r"(?i)^/(?:rentreclaim|reclaim)(?:@\w+)?(?:\s|$)")
PORTSCAN_CMD_RE = re.compile(r"(?i)^/(?:portscan|rugscan)(?:@\w+)?(?:\s|$)")
LINKXRAY_CMD_RE = re.compile(r"(?i)^/(?:linkxray|checklink)(?:@\w+)?(?:\s|$)")
COPYCAT_CMD_RE = re.compile(r"(?i)^/(?:copycat|copycatradar)(?:@\w+)?(?:\s|$)")
BUBBLEXRAY_CMD_RE = re.compile(r"(?i)^/(?:bubblexray|bubbles)(?:@\w+)?(?:\s|$)")
COPYAUDIT_CMD_RE = re.compile(r"(?i)^/(?:copyaudit|whaleaudit)(?:@\w+)?(?:\s|$)")
LAUNCHRADAR_CMD_RE = re.compile(r"(?i)^/(?:launchradar|firstradar)(?:@\w+)?(?:\s|$)")
RUGSCORE_CMD_RE = re.compile(r"(?i)^/(?:rugscore|ruggrade)(?:@\w+)?(?:\s|$)")
POISONRADAR_CMD_RE = re.compile(r"(?i)^/(?:poisonradar|addrcheck)(?:@\w+)?(?:\s|$)")
TOKENOMICS_CMD_RE = re.compile(r"(?i)^/(?:tokenomics|fdvlab)(?:@\w+)?(?:\s|$)")
RUGSIM_CMD_RE = re.compile(r"(?i)^/(?:rugsim|rugproof)(?:@\w+)?(?:\s|$)")
RFW_CMD_RE = re.compile(r"(?i)^/(?:redflagwall|flagwall)(?:@\w+)?(?:\s|$)")
EXCESSRENT_CMD_RE = re.compile(r"(?i)^/(?:excessrent|rentexcess)(?:@\w+)?(?:\s|$)")
SAMEDEV_CMD_RE = re.compile(r"(?i)^/(?:samedev|devbag)(?:@\w+)?(?:\s|$)")
TAXPNL_CMD_RE = re.compile(r"(?i)^/(?:taxpnl|costbasis)(?:@\w+)?(?:\s|$)")
ENTRYMAP_CMD_RE = re.compile(r"(?i)^/(?:entrymap|holderentry)(?:@\w+)?(?:\s|$)")
SWEEPER_CMD_RE = re.compile(r"(?i)^/(?:sweepcheck|solsweep)(?:@\w+)?(?:\s|$)")
HIJACK_CMD_RE = re.compile(r"(?i)^/(?:hijackcheck|tokentakeover)(?:@\w+)?(?:\s|$)")
LP_WATCH_CMD_RE = re.compile(r"(?i)^/(?:lpwatch|pooldrain)(?:@\w+)?(?:\s|$)")
GRAD_CHECK_CMD_RE = re.compile(r"(?i)^/(?:gradcheck|aftergrad)(?:@\w+)?(?:\s|$)")
SELL_PRESSURE_CMD_RE = re.compile(r"(?i)^/(?:sellpressure|bigsells)(?:@\w+)?(?:\s|$)")
PAIR_CHECK_CMD_RE = re.compile(r"(?i)^/(?:paircheck|sidepools)(?:@\w+)?(?:\s|$)")
GIFT_CHECK_CMD_RE = re.compile(r"(?i)^/(?:giftcheck|boughtor)(?:@\w+)?(?:\s|$)")
LP_OWNERS_CMD_RE = re.compile(r"(?i)^/(?:lpowners|wholp)(?:@\w+)?(?:\s|$)")
DEV_CASHOUT_CMD_RE = re.compile(r"(?i)^/(?:devcashout|devcash)(?:@\w+)?(?:\s|$)")
META_CHECK_CMD_RE = re.compile(r"(?i)^/(?:metacheck|namechange)(?:@\w+)?(?:\s|$)")
HOLDER_BREADTH_CMD_RE = re.compile(r"(?i)^/(?:holderbreadth|dustholders)(?:@\w+)?(?:\s|$)")
HANDED_OUT_CMD_RE = re.compile(r"(?i)^/(?:handedout|devside)(?:@\w+)?(?:\s|$)")
PAIRED_WITH_CMD_RE = re.compile(r"(?i)^/(?:pairedwith|quotepair)(?:@\w+)?(?:\s|$)")
WHAT_ADDRESS_CMD_RE = re.compile(r"(?i)^/(?:whataddress|addresstype)(?:@\w+)?(?:\s|$)")
FROM_PEAK_CMD_RE = re.compile(r"(?i)^/(?:frompeak|peakcheck)(?:@\w+)?(?:\s|$)")
SOCIAL_MATCH_CMD_RE = re.compile(r"(?i)^/(?:socialmatch|linkmatch)(?:@\w+)?(?:\s|$)")
SOLD_GONE_CMD_RE = re.compile(r"(?i)^/(?:soldgone|exitedsellers)(?:@\w+)?(?:\s|$)")
QUICK_FLIP_CMD_RE = re.compile(r"(?i)^/(?:quickflip|flipcheck)(?:@\w+)?(?:\s|$)")
COIN_AGE_CMD_RE = re.compile(r"(?i)^/(?:coinage|howold)(?:@\w+)?(?:\s|$)")
SUPPLY_GAP_CMD_RE = re.compile(r"(?i)^/(?:supplygap|notcirculating)(?:@\w+)?(?:\s|$)")
BIG_BUYERS_CMD_RE = re.compile(r"(?i)^/(?:bigbuyers|buyercheck)(?:@\w+)?(?:\s|$)")
SPL_DRAIN_CMD_RE = re.compile(r"(?i)^/(?:detox|spldetox)(?:@\w+)?(?:\s|$)")
POOL_CASH_CMD_RE = re.compile(r"(?i)^/(?:poolcash|cashinside)(?:@\w+)?(?:\s|$)")
SAFETYHUB_CMD_RE = re.compile(r"(?i)^/(?:safetyhub|safetycheck)(?:@\w+)?(?:\s|$)")
SHIELD_CMD_RE = re.compile(r"(?i)^/(?:shield|agentshield)(?:@\w+)?(?:\s|$)")
CMDS = {"ca": "ca", "website": "website", "socials": "socials", "nft": "nft", "rules": "rules", "start": "rules",
        "help": "help", "commands": "help", "tools": "help", "learn": "learn"}
LESSONS = CFG.get("lessons", {})
LESSON_ALIASES = CFG.get("lesson_aliases", {})

def lesson_reply(arg):
    """Return (cooldown_key, text) for /learn [topic]."""
    topic = re.sub(r"[^a-z0-9]", "", (arg or "").lower())
    if not topic:
        return "learn:menu", TXT["learn_menu"]
    topic = LESSON_ALIASES.get(topic, topic)
    if topic in LESSONS:
        return "learn:" + topic, LESSONS[topic]
    return "learn:unknown", TXT["learn_unknown"].replace("{topic}", topic[:20]) + "\n\n" + TXT["learn_menu"]

def handle_command(st, msg):
    text = (msg.get("text") or "").strip()
    m = re.match(r"^/([a-zA-Z_]+)(?:@(\w+))?\b(.*)$", text, re.S)
    if not m:
        return False
    cmd, target, rest = m.group(1).lower(), m.group(2), (m.group(3) or "").strip()
    if target and target.lower() != BOT_USER:
        return False
    if cmd in ("nonces", "noncecheck"):            # Phase 16: documented /nonce aliases
        cmd = "nonce"
    if cmd == "mycoin" and coin_facts is not None:   # "check my coin" facts (coin_facts.py): config coin_facts.mode off = ignored for everyone (returns False)
        return coin_facts.on_command(sys.modules[__name__], msg, rest)
    if cmd in ("score", "ascore") and score_queue is not None:  # queued research; off when scoring.score_enabled is false (returns False, no reply)
        try:
            handled = score_queue.on_command(sys.modules[__name__], msg, cmd, rest)
        except Exception as e:
            log("score_queue_error", error=redact(f"{type(e).__name__}: {e}"))
            try:
                send("Couldn't queue that score. Please try again shortly. Paper research, not financial advice.",
                     f"command:/{cmd}:error", reply_to=msg["message_id"])
            except Exception as e:
                sys.stderr.write("score error reply failed: %s\n" % type(e).__name__)
            return True
        if handled:
            return True
    if cmd == "feemeter" and fee_meter_tg is not None:   # Dec 25 2026: /feemeter Fee Meter in chat (False while mode is off = old web-link shortcut below)
        try:
            handled = fee_meter_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("fee_meter_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if free_tools_menu is not None and free_tools_menu.handles(cmd):   # Dec 23 2026: /tools free web tools menu + /xray /audit /rent /size /feemeter /academy
        try:
            return free_tools_menu.on_command(sys.modules[__name__], st, msg, cmd)
        except Exception as e:
            log("free_tools_menu_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
    if cmd == "xcheck" and xcheck is not None:   # Dec 24 2026: X CA Receipt Vault lookup (False while config xcheck.mode is off = unknown command)
        try:
            handled = xcheck.on_command(sys.modules[__name__], st, msg, rest)
        except Exception as e:
            log("xcheck_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if fake_bot_detector_tg is not None and fake_bot_detector_tg.handles(cmd):   # Dec 25 2026: /botcheck /scambot (False while mode is off = unknown command)
        try:
            handled = fake_bot_detector_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("fake_bot_detector_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if sol_name_check_tg is not None and sol_name_check_tg.handles(cmd):   # Dec 25 2026: /solname /namecheck (False while mode is off = unknown command)
        try:
            handled = sol_name_check_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("sol_name_check_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if stable_peg_tg is not None and stable_peg_tg.handles(cmd):   # Dec 25 2026: /peg /stablepeg (False while mode is off = unknown command)
        try:
            handled = stable_peg_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("stable_peg_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if ask_costco_cat_tg is not None and ask_costco_cat_tg.handles(cmd):   # Dec 25 2026: /ask /askccat (False while mode is off = unknown command)
        try:
            handled = ask_costco_cat_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("ask_costco_cat_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if lend_health_tg is not None and lend_health_tg.handles(cmd):   # Dec 25 2026: /lendhealth /liquidation (False while mode is off = unknown command)
        try:
            handled = lend_health_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("lend_health_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if agent_shield_tg is not None and agent_shield_tg.handles(cmd):   # Dec 25 2026: /shield /agentshield (False while mode is off = unknown command)
        try:
            handled = agent_shield_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("agent_shield_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if stock_check_tg is not None and stock_check_tg.handles(cmd):   # Dec 25 2026: /stock /stockcheck (False while mode is off = unknown command)
        try:
            handled = stock_check_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("stock_check_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if honest_bags_tg is not None and honest_bags_tg.handles(cmd):   # Dec 25 2026: /bags /honestbags /realvalue (False while mode is off = unknown command)
        try:
            handled = honest_bags_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("honest_bags_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if program_guard_tg is not None and program_guard_tg.handles(cmd):   # Dec 25 2026: /program /programguard /pguard (False while mode is off = unknown command)
        try:
            handled = program_guard_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("program_guard_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if lst_peg_tg is not None and lst_peg_tg.handles(cmd):   # Dec 25 2026: /lst /lstpeg (False while mode is off = unknown command)
        try:
            handled = lst_peg_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("lst_peg_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if stake_check_tg is not None and stake_check_tg.handles(cmd):   # Dec 25 2026: /stake /stakecheck (False while mode is off = unknown command)
        try:
            handled = stake_check_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("stake_check_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if volume_xray_tg is not None and volume_xray_tg.handles(cmd):   # Dec 25 2026: /vol /volxray /wash (False while mode is off = unknown command)
        try:
            handled = volume_xray_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("volume_xray_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if fee_trail_tg is not None and fee_trail_tg.handles(cmd):   # Dec 25 2026: /feetrail /feetrace (False while mode is off = unknown command)
        try:
            handled = fee_trail_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("fee_trail_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if exit_ladder_tg is not None and exit_ladder_tg.handles(cmd):   # Dec 25 2026: /exitladder /ladder (False while mode is off = unknown command)
        try:
            handled = exit_ladder_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("exit_ladder_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if nonce_guard_tg is not None and nonce_guard_tg.handles(cmd):   # Dec 25 2026: /nonceguard (False while mode is off = unknown command)
        try:
            handled = nonce_guard_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("nonce_guard_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if unlock_watch_tg is not None and unlock_watch_tg.handles(cmd):   # Dec 25 2026: /unlockwatch /unlocks (False while mode is off = unknown command)
        try:
            handled = unlock_watch_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("unlock_watch_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if launch_radar_tg is not None and launch_radar_tg.handles(cmd):   # Dec 25 2026: /launchradar /firstradar (False while mode is off = unknown command)
        try:
            handled = launch_radar_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("launch_radar_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if copy_audit_tg is not None and copy_audit_tg.handles(cmd):   # Dec 25 2026: /copyaudit /whaleaudit (False while mode is off = unknown command)
        try:
            handled = copy_audit_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("copy_audit_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if safety_hub_tg is not None and safety_hub_tg.handles(cmd):   # Dec 25 2026: /safetyhub /safetycheck (False while mode is off = unknown command)
        try:
            handled = safety_hub_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("safety_hub_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if pool_cash_tg is not None and pool_cash_tg.handles(cmd):   # Dec 26 2026: /poolcash /cashinside (False while mode is off = unknown command)
        try:
            handled = pool_cash_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("pool_cash_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if guided_tools is not None and guided_tools.handles(cmd):   # Dec 29 2026: guided tools (/walletage and newer)
        try:
            handled = guided_tools.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("guided_tools_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if personal_alerts_tg is not None and personal_alerts_tg.handles(cmd):   # Dec 30 2026: /alerts in the group points to the DM
        try:
            handled = personal_alerts_tg.handle_group(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("personal_alerts_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if bag_watch_tg is not None and bag_watch_tg.handles(cmd):   # Dec 29 2026: /bagwatch in the group points to the DM
        try:
            handled = bag_watch_tg.handle_group(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("bag_watch_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if spl_drain_tg is not None and spl_drain_tg.handles(cmd):   # Dec 27 2026: /detox /spldetox (False while mode is off = unknown command)
        try:
            handled = spl_drain_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("spl_drain_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if big_buyers_tg is not None and big_buyers_tg.handles(cmd):   # Dec 26 2026: /bigbuyers /buyercheck (False while mode is off = unknown command)
        try:
            handled = big_buyers_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("big_buyers_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if supply_gap_tg is not None and supply_gap_tg.handles(cmd):   # Dec 31 2026: /supplygap /notcirculating (False while mode is off = unknown command)
        try:
            handled = supply_gap_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("supply_gap_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if coin_age_tg is not None and coin_age_tg.handles(cmd):   # Dec 26 2026: /coinage /howold (False while mode is off = unknown command)
        try:
            handled = coin_age_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("coin_age_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if quick_flip_tg is not None and quick_flip_tg.handles(cmd):   # Dec 26 2026: /quickflip /flipcheck (False while mode is off = unknown command)
        try:
            handled = quick_flip_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("quick_flip_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if sold_gone_tg is not None and sold_gone_tg.handles(cmd):   # Dec 26 2026: /soldgone /exitedsellers (False while mode is off = unknown command)
        try:
            handled = sold_gone_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("sold_gone_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if social_match_tg is not None and social_match_tg.handles(cmd):   # Dec 26 2026: /socialmatch /linkmatch (False while mode is off = unknown command)
        try:
            handled = social_match_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("social_match_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if from_peak_tg is not None and from_peak_tg.handles(cmd):   # Dec 26 2026: /frompeak /peakcheck (False while mode is off = unknown command)
        try:
            handled = from_peak_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("from_peak_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if what_address_tg is not None and what_address_tg.handles(cmd):   # Dec 26 2026: /whataddress /addresstype (False while mode is off = unknown command)
        try:
            handled = what_address_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("what_address_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if paired_with_tg is not None and paired_with_tg.handles(cmd):   # Dec 26 2026: /pairedwith /quotepair (False while mode is off = unknown command)
        try:
            handled = paired_with_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("paired_with_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if handed_out_tg is not None and handed_out_tg.handles(cmd):   # Dec 26 2026: /handedout /devside (False while mode is off = unknown command)
        try:
            handled = handed_out_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("handed_out_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if holder_breadth_tg is not None and holder_breadth_tg.handles(cmd):   # Dec 26 2026: /holderbreadth /dustholders (False while mode is off = unknown command)
        try:
            handled = holder_breadth_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("holder_breadth_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if meta_check_tg is not None and meta_check_tg.handles(cmd):   # Dec 26 2026: /metacheck /namechange (False while mode is off = unknown command)
        try:
            handled = meta_check_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("meta_check_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if dev_cashout_tg is not None and dev_cashout_tg.handles(cmd):   # Dec 26 2026: /devcashout /devcash (False while mode is off = unknown command)
        try:
            handled = dev_cashout_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("dev_cashout_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if lp_owners_tg is not None and lp_owners_tg.handles(cmd):   # Dec 26 2026: /lpowners /wholp (False while mode is off = unknown command)
        try:
            handled = lp_owners_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("lp_owners_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if gift_check_tg is not None and gift_check_tg.handles(cmd):   # Dec 26 2026: /giftcheck /boughtor (False while mode is off = unknown command)
        try:
            handled = gift_check_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("gift_check_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if pair_check_tg is not None and pair_check_tg.handles(cmd):   # Dec 26 2026: /paircheck /sidepools (False while mode is off = unknown command)
        try:
            handled = pair_check_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("pair_check_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if sell_pressure_tg is not None and sell_pressure_tg.handles(cmd):   # Dec 26 2026: /sellpressure /bigsells (False while mode is off = unknown command)
        try:
            handled = sell_pressure_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("sell_pressure_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if grad_check_tg is not None and grad_check_tg.handles(cmd):   # Dec 25 2026: /gradcheck /aftergrad (False while mode is off = unknown command)
        try:
            handled = grad_check_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("grad_check_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if lp_watch_tg is not None and lp_watch_tg.handles(cmd):   # Dec 25 2026: /lpwatch /pooldrain (False while mode is off = unknown command)
        try:
            handled = lp_watch_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("lp_watch_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if hijack_check_tg is not None and hijack_check_tg.handles(cmd):   # Dec 25 2026: /hijackcheck /tokentakeover (False while mode is off = unknown command)
        try:
            handled = hijack_check_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("hijack_check_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if sweeper_check_tg is not None and sweeper_check_tg.handles(cmd):   # Dec 25 2026: /sweepcheck /solsweep (False while mode is off = unknown command)
        try:
            handled = sweeper_check_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("sweeper_check_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if entry_map_tg is not None and entry_map_tg.handles(cmd):   # Dec 25 2026: /entrymap /holderentry (False while mode is off = unknown command)
        try:
            handled = entry_map_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("entry_map_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if pnl_helper_tg is not None and pnl_helper_tg.handles(cmd):   # Dec 25 2026: /taxpnl /costbasis (False while mode is off = unknown command)
        try:
            handled = pnl_helper_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("pnl_helper_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if same_dev_tg is not None and same_dev_tg.handles(cmd):   # Dec 25 2026: /samedev /devbag (False while mode is off = unknown command)
        try:
            handled = same_dev_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("same_dev_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if excess_rent_tg is not None and excess_rent_tg.handles(cmd):   # Dec 25 2026: /excessrent /rentexcess (False while mode is off = unknown command)
        try:
            handled = excess_rent_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("excess_rent_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if red_flag_wall_tg is not None and red_flag_wall_tg.handles(cmd):   # Dec 25 2026: /redflagwall /flagwall (False while mode is off = unknown command)
        try:
            handled = red_flag_wall_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("red_flag_wall_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if rug_proof_sim_tg is not None and rug_proof_sim_tg.handles(cmd):   # Dec 25 2026: /rugsim /rugproof (False while mode is off = unknown command)
        try:
            handled = rug_proof_sim_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("rug_proof_sim_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if tokenomics_lab_tg is not None and tokenomics_lab_tg.handles(cmd):   # Dec 25 2026: /tokenomics /fdvlab (False while mode is off = unknown command)
        try:
            handled = tokenomics_lab_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("tokenomics_lab_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if poison_radar_tg is not None and poison_radar_tg.handles(cmd):   # Dec 25 2026: /poisonradar /addrcheck (False while mode is off = unknown command)
        try:
            handled = poison_radar_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("poison_radar_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if rug_check_scorecard_tg is not None and rug_check_scorecard_tg.handles(cmd):   # Dec 25 2026: /rugscore /ruggrade (False while mode is off = unknown command)
        try:
            handled = rug_check_scorecard_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("rug_check_scorecard_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if bubble_xray_tg is not None and bubble_xray_tg.handles(cmd):   # Dec 25 2026: /bubblexray /bubbles (False while mode is off = unknown command)
        try:
            handled = bubble_xray_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("bubble_xray_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if copycat_radar_tg is not None and copycat_radar_tg.handles(cmd):   # Dec 25 2026: /copycat /copycatradar (False while mode is off = unknown command)
        try:
            handled = copycat_radar_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("copycat_radar_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if link_xray_tg is not None and link_xray_tg.handles(cmd):   # Dec 25 2026: /linkxray /checklink (False while mode is off = unknown command)
        try:
            handled = link_xray_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("link_xray_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if portfolio_scan_tg is not None and portfolio_scan_tg.handles(cmd):   # Dec 25 2026: /portscan /rugscan (False while mode is off = unknown command)
        try:
            handled = portfolio_scan_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("portfolio_scan_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if rent_reclaim_tg is not None and rent_reclaim_tg.handles(cmd):   # Dec 25 2026: /rentreclaim /reclaim (False while mode is off = unknown command)
        try:
            handled = rent_reclaim_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("rent_reclaim_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if crypto_first_aid_tg is not None and crypto_first_aid_tg.handles(cmd):   # Dec 25 2026: /firstaid /hacked (False while mode is off = unknown command)
        try:
            handled = crypto_first_aid_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("crypto_first_aid_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if sign_decoder_tg is not None and sign_decoder_tg.handles(cmd):   # Dec 25 2026: /signdecoder /decode (False while mode is off = unknown command)
        try:
            handled = sign_decoder_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("sign_decoder_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if wallet_radar_tg is not None and wallet_radar_tg.handles(cmd):   # Dec 25 2026: /walletradar /delegates (False while mode is off = unknown command)
        try:
            handled = wallet_radar_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("wallet_radar_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if sandwich_check_tg is not None and sandwich_check_tg.handles(cmd):   # Dec 25 2026: /sandwichcheck /mevcheck (False while mode is off = unknown command)
        try:
            handled = sandwich_check_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("sandwich_check_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if receipts_ledger_tg is not None and receipts_ledger_tg.handles(cmd):   # Dec 24 2026: /ledger /scorecard /receipts /leaderboard (False while mode is off = unknown command)
        try:
            handled = receipts_ledger_tg.on_command(sys.modules[__name__], st, msg, cmd, rest)
        except Exception as e:
            log("receipts_ledger_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
        if handled:
            return True
    if cmd == "caller":                          # member caller lookup (caller_lookup.py): off/admins/public via config; Caller Receipts topic only
        return caller_lookup.on_command(sys.modules[__name__], msg, rest)
    if referral is not None and referral.handles(cmd):   # /mylink /myreferrals (False while mode is off = behave as unknown command)
        try:
            return referral.on_command(sys.modules[__name__], msg, cmd, rest)
        except Exception as e:
            log("referral_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
    if predict_hook is not None and predict_hook.handles(cmd):   # /predict /markets /mypoints ... (False while mode is off = behave as unknown command)
        try:
            return predict_hook.on_command(sys.modules[__name__], msg, cmd, rest)
        except Exception as e:
            log("predict_hook_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
    if class_mode.handles(cmd):
        class_mode.handle(cmd, rest, msg, privileged=is_privileged(msg))   # /lessons, /lesson <n> (rate-limited inside)
        return True
    if watch_bot is not None and watch_bot.handles(cmd):   # #7 Watch Bot commands used in the group
        try:
            return watch_bot.handle_group(sys.modules[__name__], cmd, rest, msg)
        except Exception as e:
            log("watch_bot_error", error=redact(f"{type(e).__name__}: {e}"))
            return True
    if features.handles(cmd) and not (cmd == "socials" and not rest):
        features.handle(cmd, rest, msg)          # rate limits + worker thread inside; never blocks polling
        return True
    if cmd not in CMDS:
        return False
    key = CMDS[cmd]
    if key == "learn":
        key, reply = lesson_reply(rest.split()[0] if rest else "")
        if not is_privileged(msg):
            frm = msg.get("from") or {}
            features.award(frm.get("id"), frm.get("first_name"), frm.get("username"), "learn")
    else:
        reply = TXT.get(key) or TXT["rules"]
    now = time.time()
    if now - st["cooldowns"].get(key, 0) < CFG["command_cooldown_seconds"]:
        log("command_cooldown", cmd=cmd, key=key)
        return True
    st["cooldowns"][key] = now
    send(reply, f"command:/{cmd}" + (f":{key}" if key.startswith("learn") else ""), reply_to=msg["message_id"])
    return True

def _recent_safe_text(text):
    """Phase 9A K2 fix H1: never persist seed phrases / private keys verbatim in recent.jsonl."""
    text = text or ""
    if launch_radar_tg is not None:   # Dec 25 2026: /launchradar pasted secrets are never stored verbatim
        try:
            _lr = launch_radar_tg.redact_for_log(text)
            if _lr is not None:
                text = _lr
        except Exception as e:
            sys.stderr.write("launch_radar log redaction failed: %s\n" % type(e).__name__)
    if copy_audit_tg is not None:   # Dec 25 2026: /copyaudit pasted secrets are never stored verbatim
        try:
            _ca = copy_audit_tg.redact_for_log(text)
            if _ca is not None:
                text = _ca
        except Exception as e:
            sys.stderr.write("copy_audit log redaction failed: %s\n" % type(e).__name__)
    if safety_hub_tg is not None:   # Dec 25 2026: /safetyhub pasted secrets are never stored verbatim
        try:
            _sh = safety_hub_tg.redact_for_log(text)
            if _sh is not None:
                text = _sh
        except Exception as e:
            sys.stderr.write("safety_hub log redaction failed: %s\n" % type(e).__name__)
    if pool_cash_tg is not None:   # Dec 26 2026: /poolcash pasted secrets are never stored verbatim
        try:
            _pc = pool_cash_tg.redact_for_log(text)
            if _pc is not None:
                text = _pc
        except Exception as e:
            sys.stderr.write("pool_cash log redaction failed: %s\n" % type(e).__name__)
    if guided_tools is not None:   # Dec 29 2026: guided tools pasted secrets are never stored verbatim
        try:
            _gt = guided_tools.redact_for_log(text)
            if _gt is not None:
                text = _gt
        except Exception as e:
            sys.stderr.write("guided_tools log redaction failed: %s\n" % type(e).__name__)
    if bag_watch_tg is not None:   # Dec 29 2026: /bagwatch pasted secrets are never stored verbatim
        try:
            _bw = bag_watch_tg.redact_for_log(text)
            if _bw is not None:
                text = _bw
        except Exception as e:
            sys.stderr.write("bag_watch log redaction failed: %s\n" % type(e).__name__)
    if spl_drain_tg is not None:   # Dec 27 2026: /detox pasted secrets are never stored verbatim
        try:
            _sdx = spl_drain_tg.redact_for_log(text)
            if _sdx is not None:
                text = _sdx
        except Exception as e:
            sys.stderr.write("spl_drain log redaction failed: %s\n" % type(e).__name__)
    if big_buyers_tg is not None:   # Dec 26 2026: /bigbuyers pasted secrets are never stored verbatim
        try:
            _bb = big_buyers_tg.redact_for_log(text)
            if _bb is not None:
                text = _bb
        except Exception as e:
            sys.stderr.write("big_buyers log redaction failed: %s\n" % type(e).__name__)
    if supply_gap_tg is not None:   # Dec 31 2026: /supplygap pasted secrets are never stored verbatim
        try:
            _sg = supply_gap_tg.redact_for_log(text)
            if _sg is not None:
                text = _sg
        except Exception as e:
            sys.stderr.write("supply_gap log redaction failed: %s\n" % type(e).__name__)
    if coin_age_tg is not None:   # Dec 26 2026: /coinage pasted secrets are never stored verbatim
        try:
            _ca = coin_age_tg.redact_for_log(text)
            if _ca is not None:
                text = _ca
        except Exception as e:
            sys.stderr.write("coin_age log redaction failed: %s\n" % type(e).__name__)
    if quick_flip_tg is not None:   # Dec 26 2026: /quickflip pasted secrets are never stored verbatim
        try:
            _qf = quick_flip_tg.redact_for_log(text)
            if _qf is not None:
                text = _qf
        except Exception as e:
            sys.stderr.write("quick_flip log redaction failed: %s\n" % type(e).__name__)
    if sold_gone_tg is not None:   # Dec 26 2026: /soldgone pasted secrets are never stored verbatim
        try:
            _sg = sold_gone_tg.redact_for_log(text)
            if _sg is not None:
                text = _sg
        except Exception as e:
            sys.stderr.write("sold_gone log redaction failed: %s\n" % type(e).__name__)
    if social_match_tg is not None:   # Dec 26 2026: /socialmatch pasted secrets are never stored verbatim
        try:
            _sm = social_match_tg.redact_for_log(text)
            if _sm is not None:
                text = _sm
        except Exception as e:
            sys.stderr.write("social_match log redaction failed: %s\n" % type(e).__name__)
    if from_peak_tg is not None:   # Dec 26 2026: /frompeak pasted secrets are never stored verbatim
        try:
            _fp = from_peak_tg.redact_for_log(text)
            if _fp is not None:
                text = _fp
        except Exception as e:
            sys.stderr.write("from_peak log redaction failed: %s\n" % type(e).__name__)
    if what_address_tg is not None:   # Dec 26 2026: /whataddress pasted secrets are never stored verbatim
        try:
            _wa = what_address_tg.redact_for_log(text)
            if _wa is not None:
                text = _wa
        except Exception as e:
            sys.stderr.write("what_address log redaction failed: %s\n" % type(e).__name__)
    if paired_with_tg is not None:   # Dec 26 2026: /pairedwith pasted secrets are never stored verbatim
        try:
            _pw = paired_with_tg.redact_for_log(text)
            if _pw is not None:
                text = _pw
        except Exception as e:
            sys.stderr.write("paired_with log redaction failed: %s\n" % type(e).__name__)
    if handed_out_tg is not None:   # Dec 26 2026: /handedout pasted secrets are never stored verbatim
        try:
            _ho = handed_out_tg.redact_for_log(text)
            if _ho is not None:
                text = _ho
        except Exception as e:
            sys.stderr.write("handed_out log redaction failed: %s\n" % type(e).__name__)
    if holder_breadth_tg is not None:   # Dec 26 2026: /holderbreadth pasted secrets are never stored verbatim
        try:
            _hb = holder_breadth_tg.redact_for_log(text)
            if _hb is not None:
                text = _hb
        except Exception as e:
            sys.stderr.write("holder_breadth log redaction failed: %s\n" % type(e).__name__)
    if meta_check_tg is not None:   # Dec 26 2026: /metacheck pasted secrets are never stored verbatim
        try:
            _mc = meta_check_tg.redact_for_log(text)
            if _mc is not None:
                text = _mc
        except Exception as e:
            sys.stderr.write("meta_check log redaction failed: %s\n" % type(e).__name__)
    if dev_cashout_tg is not None:   # Dec 26 2026: /devcashout pasted secrets are never stored verbatim
        try:
            _dc = dev_cashout_tg.redact_for_log(text)
            if _dc is not None:
                text = _dc
        except Exception as e:
            sys.stderr.write("dev_cashout log redaction failed: %s\n" % type(e).__name__)
    if lp_owners_tg is not None:   # Dec 26 2026: /lpowners pasted secrets are never stored verbatim
        try:
            _lo = lp_owners_tg.redact_for_log(text)
            if _lo is not None:
                text = _lo
        except Exception as e:
            sys.stderr.write("lp_owners log redaction failed: %s\n" % type(e).__name__)
    if gift_check_tg is not None:   # Dec 26 2026: /giftcheck pasted secrets are never stored verbatim
        try:
            _gc = gift_check_tg.redact_for_log(text)
            if _gc is not None:
                text = _gc
        except Exception as e:
            sys.stderr.write("gift_check log redaction failed: %s\n" % type(e).__name__)
    if pair_check_tg is not None:   # Dec 26 2026: /paircheck pasted secrets are never stored verbatim
        try:
            _pc = pair_check_tg.redact_for_log(text)
            if _pc is not None:
                text = _pc
        except Exception as e:
            sys.stderr.write("pair_check log redaction failed: %s\n" % type(e).__name__)
    if sell_pressure_tg is not None:   # Dec 26 2026: /sellpressure pasted secrets are never stored verbatim
        try:
            _sp = sell_pressure_tg.redact_for_log(text)
            if _sp is not None:
                text = _sp
        except Exception as e:
            sys.stderr.write("sell_pressure log redaction failed: %s\n" % type(e).__name__)
    if grad_check_tg is not None:   # Dec 25 2026: /gradcheck pasted secrets are never stored verbatim
        try:
            _gc = grad_check_tg.redact_for_log(text)
            if _gc is not None:
                text = _gc
        except Exception as e:
            sys.stderr.write("grad_check log redaction failed: %s\n" % type(e).__name__)
    if lp_watch_tg is not None:   # Dec 25 2026: /lpwatch pasted secrets are never stored verbatim
        try:
            _lw = lp_watch_tg.redact_for_log(text)
            if _lw is not None:
                text = _lw
        except Exception as e:
            sys.stderr.write("lp_watch log redaction failed: %s\n" % type(e).__name__)
    if hijack_check_tg is not None:   # Dec 25 2026: /hijackcheck pasted secrets are never stored verbatim
        try:
            _hc = hijack_check_tg.redact_for_log(text)
            if _hc is not None:
                text = _hc
        except Exception as e:
            sys.stderr.write("hijack_check log redaction failed: %s\n" % type(e).__name__)
    if sweeper_check_tg is not None:   # Dec 25 2026: /sweepcheck pasted secrets are never stored verbatim
        try:
            _sc = sweeper_check_tg.redact_for_log(text)
            if _sc is not None:
                text = _sc
        except Exception as e:
            sys.stderr.write("sweeper_check log redaction failed: %s\n" % type(e).__name__)
    if entry_map_tg is not None:   # Dec 25 2026: /entrymap pasted secrets are never stored verbatim
        try:
            _em = entry_map_tg.redact_for_log(text)
            if _em is not None:
                text = _em
        except Exception as e:
            sys.stderr.write("entry_map log redaction failed: %s\n" % type(e).__name__)
    if pnl_helper_tg is not None:   # Dec 25 2026: /taxpnl pasted secrets are never stored verbatim
        try:
            _ph = pnl_helper_tg.redact_for_log(text)
            if _ph is not None:
                text = _ph
        except Exception as e:
            sys.stderr.write("pnl_helper log redaction failed: %s\n" % type(e).__name__)
    if same_dev_tg is not None:   # Dec 25 2026: /samedev pasted secrets are never stored verbatim
        try:
            _sd = same_dev_tg.redact_for_log(text)
            if _sd is not None:
                text = _sd
        except Exception as e:
            sys.stderr.write("same_dev log redaction failed: %s\n" % type(e).__name__)
    if excess_rent_tg is not None:   # Dec 25 2026: /excessrent pasted secrets are never stored verbatim
        try:
            _xr = excess_rent_tg.redact_for_log(text)
            if _xr is not None:
                text = _xr
        except Exception as e:
            sys.stderr.write("excess_rent log redaction failed: %s\n" % type(e).__name__)
    if red_flag_wall_tg is not None:   # Dec 25 2026: /redflagwall pasted secrets are never stored verbatim
        try:
            _rfw = red_flag_wall_tg.redact_for_log(text)
            if _rfw is not None:
                text = _rfw
        except Exception as e:
            sys.stderr.write("red_flag_wall log redaction failed: %s\n" % type(e).__name__)
    if rug_proof_sim_tg is not None:   # Dec 25 2026: /rugsim pasted secrets are never stored verbatim
        try:
            _rps = rug_proof_sim_tg.redact_for_log(text)
            if _rps is not None:
                text = _rps
        except Exception as e:
            sys.stderr.write("rug_proof_sim log redaction failed: %s\n" % type(e).__name__)
    if tokenomics_lab_tg is not None:   # Dec 25 2026: /tokenomics pasted secrets are never stored verbatim
        try:
            _tl = tokenomics_lab_tg.redact_for_log(text)
            if _tl is not None:
                text = _tl
        except Exception as e:
            sys.stderr.write("tokenomics_lab log redaction failed: %s\n" % type(e).__name__)
    if poison_radar_tg is not None:   # Dec 25 2026: /poisonradar pasted secrets are never stored verbatim
        try:
            _pr = poison_radar_tg.redact_for_log(text)
            if _pr is not None:
                text = _pr
        except Exception as e:
            sys.stderr.write("poison_radar log redaction failed: %s\n" % type(e).__name__)
    if rug_check_scorecard_tg is not None:   # Dec 25 2026: /rugscore pasted secrets are never stored verbatim
        try:
            _rcs = rug_check_scorecard_tg.redact_for_log(text)
            if _rcs is not None:
                text = _rcs
        except Exception as e:
            sys.stderr.write("rug_check_scorecard log redaction failed: %s\n" % type(e).__name__)
    if bubble_xray_tg is not None:   # Dec 25 2026: /bubblexray pasted secrets are never stored verbatim
        try:
            _bx = bubble_xray_tg.redact_for_log(text)
            if _bx is not None:
                text = _bx
        except Exception as e:
            sys.stderr.write("bubble_xray log redaction failed: %s\n" % type(e).__name__)
    if copycat_radar_tg is not None:   # Dec 25 2026: /copycat pasted secrets are never stored verbatim
        try:
            _cc = copycat_radar_tg.redact_for_log(text)
            if _cc is not None:
                text = _cc
        except Exception as e:
            sys.stderr.write("copycat_radar log redaction failed: %s\n" % type(e).__name__)
    if link_xray_tg is not None:   # Dec 25 2026: /linkxray pasted secrets are never stored verbatim
        try:
            _lx = link_xray_tg.redact_for_log(text)
            if _lx is not None:
                text = _lx
        except Exception as e:
            sys.stderr.write("link_xray log redaction failed: %s\n" % type(e).__name__)
    if portfolio_scan_tg is not None:   # Dec 25 2026: /portscan pasted secrets are never stored verbatim
        try:
            _ps = portfolio_scan_tg.redact_for_log(text)
            if _ps is not None:
                text = _ps
        except Exception as e:
            sys.stderr.write("portfolio_scan log redaction failed: %s\n" % type(e).__name__)
    if rent_reclaim_tg is not None:   # Dec 25 2026: /rentreclaim pasted secrets are never stored verbatim
        try:
            _rr = rent_reclaim_tg.redact_for_log(text)
            if _rr is not None:
                text = _rr
        except Exception as e:
            sys.stderr.write("rent_reclaim log redaction failed: %s\n" % type(e).__name__)
    if crypto_first_aid_tg is not None:   # Dec 25 2026: /firstaid pasted secrets are never stored verbatim
        try:
            _cfa = crypto_first_aid_tg.redact_for_log(text)
            if _cfa is not None:
                text = _cfa
        except Exception as e:
            sys.stderr.write("crypto_first_aid log redaction failed: %s\n" % type(e).__name__)
    if sign_decoder_tg is not None:   # Dec 25 2026: /signdecoder pasted secrets are never stored verbatim
        try:
            _sd = sign_decoder_tg.redact_for_log(text)
            if _sd is not None:
                text = _sd
        except Exception as e:
            sys.stderr.write("sign_decoder log redaction failed: %s\n" % type(e).__name__)
    if wallet_radar_tg is not None:   # Dec 25 2026: /walletradar pasted secrets are never stored verbatim
        try:
            _wr = wallet_radar_tg.redact_for_log(text)
            if _wr is not None:
                text = _wr
        except Exception as e:
            sys.stderr.write("wallet_radar log redaction failed: %s\n" % type(e).__name__)
    if fee_meter_tg is not None:   # Dec 25 2026: /feemeter pasted secrets are never stored verbatim
        try:
            _fm = fee_meter_tg.redact_for_log(text)
            if _fm is not None:
                text = _fm
        except Exception as e:
            sys.stderr.write("fee_meter log redaction failed: %s\n" % type(e).__name__)
    if sandwich_check_tg is not None:   # Dec 25 2026: /sandwichcheck pasted secrets are never stored verbatim
        try:
            _sc = sandwich_check_tg.redact_for_log(text)
            if _sc is not None:
                text = _sc
        except Exception as e:
            sys.stderr.write("sandwich_check log redaction failed: %s\n" % type(e).__name__)
    if unlock_watch_tg is not None:   # Dec 25 2026: /unlockwatch pasted secrets are never stored verbatim
        try:
            _uw = unlock_watch_tg.redact_for_log(text)
            if _uw is not None:
                text = _uw
        except Exception as e:
            sys.stderr.write("unlock_watch log redaction failed: %s\n" % type(e).__name__)
    if nonce_guard_tg is not None:   # Dec 25 2026: /nonceguard pasted secrets are never stored verbatim
        try:
            _ng = nonce_guard_tg.redact_for_log(text)
            if _ng is not None:
                text = _ng
        except Exception as e:
            sys.stderr.write("nonce_guard log redaction failed: %s\n" % type(e).__name__)
    if _p9a_secrets is not None:
        try:
            return _p9a_secrets.redact_secrets_for_log(text)
        except Exception as e:
            sys.stderr.write("secret redaction helper failed: %s\n" % type(e).__name__)
    # Safe fallback if the helper module is unavailable
    if len(text.split()) >= 12 or re.search(r"\[\s*\d{1,3}(?:\s*,\s*\d{1,3}){31,}", text):
        return "[redacted potential secret]"
    return text

def record_recent(msg, privileged, outcome):
    s = sender(msg)
    rt = msg.get("reply_to_message") or {}
    append_jsonl(RECENT_PATH, {"message_id": msg.get("message_id"), "thread_id": msg_thread(msg), "date": msg.get("date"), "edited": bool(msg.get("edit_date")),
                               "user_id": s["user_id"], "username": s["username"], "first_name": s["first_name"],
                               "admin": privileged, "text": _recent_safe_text(msg.get("text") or msg.get("caption") or "")[:1000],
                               "reply_to_message_id": rt.get("message_id"), "outcome": outcome}, keep=CFG.get("recent_keep", 200))

def enqueue(msg, kind):
    s = sender(msg)
    rt = msg.get("reply_to_message") or {}
    raw_text = msg.get("text") or msg.get("caption") or ""
    raw_rt = (rt.get("text") or rt.get("caption")) if rt else None
    rec = {"chat_id": CHAT_ID, "message_id": msg["message_id"], "thread_id": msg_thread(msg), "user_id": s["user_id"], "username": s["username"],
           "first_name": s["first_name"], "text": _recent_safe_text(raw_text)[:2000], "date": msg.get("date"),
           "reply_to": _recent_safe_text(raw_rt)[:2000] if raw_rt else None,
           "reply_to_from": ((rt.get("from") or {}).get("username") or (rt.get("from") or {}).get("first_name")) if rt else None,
           "kind": kind, "queued_at": int(time.time())}
    append_jsonl(QUEUE_PATH, rec)
    log("queued", kind=kind, message_id=msg["message_id"], user_id=s["user_id"])

_recent_joins = {}
def process(st, upd):
    """Learn forum topics, skip topic service messages, and handle the update with replies kept in its topic."""
    msg = upd.get("message") or upd.get("edited_message")
    if not msg or (msg.get("chat") or {}).get("id") != CHAT_ID:
        return _process(st, upd)
    tid = msg_thread(msg)
    if msg.get("forum_topic_created"):
        learn_topic(tid or msg.get("message_thread_id") or msg.get("message_id"), msg["forum_topic_created"].get("name"))
    elif msg.get("forum_topic_edited") and msg["forum_topic_edited"].get("name"):
        learn_topic(tid, msg["forum_topic_edited"]["name"])
    elif tid:
        rt = msg.get("reply_to_message") or {}
        learn_topic(tid, (rt.get("forum_topic_created") or {}).get("name"))
    if any(k in msg for k in SERVICE_KEYS):
        log("topic_service_message", thread_id=tid, kind=[k for k in SERVICE_KEYS if k in msg][0])
        return
    CTX.active, CTX.thread = True, tid
    try:
        return _process(st, upd)
    finally:
        CTX.active, CTX.thread = False, None

def _process(st, upd):
    if "callback_query" in upd:
        _cb = upd["callback_query"] or {}
        if group_scam_guard_tg is not None and str(_cb.get("data") or "").startswith("gsg:"):   # Dec 30 2026: Group Scam Guard admin buttons
            try:
                group_scam_guard_tg.on_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("group_scam_guard_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if personal_alerts_tg is not None and str(_cb.get("data") or "").startswith("alerts:"):   # Dec 30 2026: Personal Alerts buttons
            try:
                personal_alerts_tg.on_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("personal_alerts_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if free_tools_menu is not None and str(_cb.get("data") or "").startswith("tools:"):   # Dec 29 2026: /tools categories + Back
            try:
                free_tools_menu.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("tools_menu_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if xcheck is not None and str(_cb.get("data") or "").startswith("xcheck:"):   # Dec 24 2026: /tools menu -> X CA History how-to
            try:
                xcheck.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("xcheck_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if fake_bot_detector_tg is not None and str(_cb.get("data") or "").startswith("botcheck:"):   # Dec 25 2026: /tools menu -> Bot Detector how-to
            try:
                fake_bot_detector_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("fake_bot_detector_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if sol_name_check_tg is not None and str(_cb.get("data") or "").startswith("solname:"):   # Dec 25 2026: /tools menu -> .SOL Name Check how-to
            try:
                sol_name_check_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("sol_name_check_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if stable_peg_tg is not None and str(_cb.get("data") or "").startswith("peg:"):   # Dec 25 2026: /tools menu -> Stablecoin Peg how-to
            try:
                stable_peg_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("stable_peg_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if ask_costco_cat_tg is not None and str(_cb.get("data") or "").startswith("askccat:"):   # Dec 25 2026: /tools menu -> Ask Costco Cat how-to
            try:
                ask_costco_cat_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("ask_costco_cat_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if lend_health_tg is not None and str(_cb.get("data") or "").startswith("lendhealth:"):   # Dec 25 2026: /tools menu -> Lend Health how-to
            try:
                lend_health_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("lend_health_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if agent_shield_tg is not None and str(_cb.get("data") or "").startswith("shield:"):   # Dec 25 2026: /tools menu -> Agent Shield how-to
            try:
                agent_shield_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("agent_shield_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if stock_check_tg is not None and str(_cb.get("data") or "").startswith("stock:"):   # Dec 25 2026: /tools menu -> Tokenized Stock Check how-to
            try:
                stock_check_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("stock_check_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if honest_bags_tg is not None and str(_cb.get("data") or "").startswith("bags:"):   # Dec 25 2026: /tools menu -> Honest Bags how-to
            try:
                honest_bags_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("honest_bags_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if program_guard_tg is not None and str(_cb.get("data") or "").startswith("pguard:"):   # Dec 25 2026: /tools menu -> Program Guard how-to
            try:
                program_guard_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("program_guard_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if lst_peg_tg is not None and str(_cb.get("data") or "").startswith("lstpeg:"):   # Dec 25 2026: /tools menu -> LST Peg how-to
            try:
                lst_peg_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("lst_peg_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if stake_check_tg is not None and str(_cb.get("data") or "").startswith("stakecheck:"):   # Dec 25 2026: /tools menu -> Stake Check how-to
            try:
                stake_check_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("stake_check_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if volume_xray_tg is not None and str(_cb.get("data") or "").startswith("volxray:"):   # Dec 25 2026: /tools menu -> Volume X-Ray how-to
            try:
                volume_xray_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("volume_xray_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if fee_trail_tg is not None and str(_cb.get("data") or "").startswith("feetrail:"):   # Dec 25 2026: /tools menu -> Fee Trail how-to
            try:
                fee_trail_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("fee_trail_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if exit_ladder_tg is not None and str(_cb.get("data") or "").startswith("exitladder:"):   # Dec 25 2026: /tools menu -> Exit Ladder how-to
            try:
                exit_ladder_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("exit_ladder_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if nonce_guard_tg is not None and str(_cb.get("data") or "").startswith("nonceguard:"):   # Dec 25 2026: /tools menu -> Nonce Guard how-to
            try:
                nonce_guard_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("nonce_guard_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if unlock_watch_tg is not None and str(_cb.get("data") or "").startswith("unlockwatch:"):   # Dec 25 2026: /tools menu -> Unlock Watch how-to
            try:
                unlock_watch_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("unlock_watch_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if launch_radar_tg is not None and str(_cb.get("data") or "").startswith("launchradar:"):   # Dec 25 2026: /tools menu -> Launch Radar how-to
            try:
                launch_radar_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("launch_radar_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if copy_audit_tg is not None and str(_cb.get("data") or "").startswith("copyaudit:"):   # Dec 25 2026: /tools menu -> Copy-Trader Wallet Audit how-to
            try:
                copy_audit_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("copy_audit_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if safety_hub_tg is not None and str(_cb.get("data") or "").startswith("safetyhub:"):   # Dec 25 2026: /tools menu -> Safety Hub how-to
            try:
                safety_hub_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("safety_hub_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if pool_cash_tg is not None and str(_cb.get("data") or "").startswith("poolcash:"):   # Dec 26 2026: /tools menu button -> Pool Cash Check
            try:
                pool_cash_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("pool_cash_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if guided_tools is not None and guided_tools.owns_callback(_cb.get("data")):   # Dec 29 2026: /tools guided tool buttons -> open DM prompt
            try:
                guided_tools.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("guided_tools_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if bag_watch_tg is not None and str(_cb.get("data") or "").startswith("bagwatch:"):   # Dec 29 2026: /tools menu button -> opens Bag Watch DM
            try:
                bag_watch_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("bag_watch_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if phishing_screenshot_tg is not None and str(_cb.get("data") or "").startswith("psc:"):   # Dec 28 2026: /tools menu button -> Phishing Screenshot Checker
            try:
                phishing_screenshot_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("phishing_screenshot_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if spl_drain_tg is not None and str(_cb.get("data") or "").startswith("detox:"):   # Dec 27 2026: /tools menu button -> SPL Approval & Drain Checker
            try:
                spl_drain_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("spl_drain_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if big_buyers_tg is not None and str(_cb.get("data") or "").startswith("bigbuyers:"):   # Dec 26 2026: /tools menu button -> Big Buyers Check
            try:
                big_buyers_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("big_buyers_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if supply_gap_tg is not None and str(_cb.get("data") or "").startswith("supplygap:"):   # Dec 31 2026: /tools menu button -> Supply Gap Check
            try:
                supply_gap_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("supply_gap_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if coin_age_tg is not None and str(_cb.get("data") or "").startswith("coinage:"):   # Dec 26 2026: /tools menu button -> Coin Age Check
            try:
                coin_age_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("coin_age_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if quick_flip_tg is not None and str(_cb.get("data") or "").startswith("quickflip:"):   # Dec 26 2026: /tools menu button -> Quick-Flip Check
            try:
                quick_flip_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("quick_flip_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if sold_gone_tg is not None and str(_cb.get("data") or "").startswith("soldgone:"):   # Dec 26 2026: /tools menu button -> Sold-and-Gone Check
            try:
                sold_gone_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("sold_gone_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if social_match_tg is not None and str(_cb.get("data") or "").startswith("socialmatch:"):   # Dec 26 2026: /tools menu button -> Social Links Match Check
            try:
                social_match_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("social_match_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if from_peak_tg is not None and str(_cb.get("data") or "").startswith("frompeak:"):   # Dec 26 2026: /tools menu button -> From-the-Peak Check
            try:
                from_peak_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("from_peak_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if what_address_tg is not None and str(_cb.get("data") or "").startswith("whataddress:"):   # Dec 26 2026: /tools menu button -> What Is This Address?
            try:
                what_address_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("what_address_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if paired_with_tg is not None and str(_cb.get("data") or "").startswith("pairedwith:"):   # Dec 26 2026: /tools menu button -> Paired-With Check
            try:
                paired_with_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("paired_with_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if handed_out_tg is not None and str(_cb.get("data") or "").startswith("handedout:"):   # Dec 26 2026: /tools menu button -> Handed-Out Supply Check
            try:
                handed_out_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("handed_out_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if holder_breadth_tg is not None and str(_cb.get("data") or "").startswith("holderbreadth:"):   # Dec 26 2026: /tools menu button -> Holder Breadth Check
            try:
                holder_breadth_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("holder_breadth_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if meta_check_tg is not None and str(_cb.get("data") or "").startswith("metacheck:"):   # Dec 26 2026: /tools menu button -> Name & Logo Change Check
            try:
                meta_check_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("meta_check_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if dev_cashout_tg is not None and str(_cb.get("data") or "").startswith("devcashout:"):   # Dec 26 2026: /tools menu button -> Dev Cash-Out Trace
            try:
                dev_cashout_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("dev_cashout_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if lp_owners_tg is not None and str(_cb.get("data") or "").startswith("lpowners:"):   # Dec 26 2026: /tools menu button -> LP Owner Check
            try:
                lp_owners_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("lp_owners_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if gift_check_tg is not None and str(_cb.get("data") or "").startswith("giftcheck:"):   # Dec 26 2026: /tools menu button -> Bought or Gifted Check
            try:
                gift_check_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("gift_check_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if pair_check_tg is not None and str(_cb.get("data") or "").startswith("paircheck:"):   # Dec 26 2026: /tools menu button -> Real Pool / Side-Pool Check
            try:
                pair_check_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("pair_check_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if sell_pressure_tg is not None and str(_cb.get("data") or "").startswith("sellpressure:"):   # Dec 26 2026: /tools menu button -> Sell Pressure Check
            try:
                sell_pressure_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("sell_pressure_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if grad_check_tg is not None and str(_cb.get("data") or "").startswith("gradcheck:"):   # Dec 25 2026: /tools menu button -> Graduation Health Check
            try:
                grad_check_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("grad_check_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if lp_watch_tg is not None and str(_cb.get("data") or "").startswith("lpwatch:"):   # Dec 25 2026: /tools menu button -> Liquidity Drain Watch
            try:
                lp_watch_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("lp_watch_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if hijack_check_tg is not None and str(_cb.get("data") or "").startswith("hijackcheck:"):   # Dec 25 2026: /tools menu button -> Token-Account Hijack Check
            try:
                hijack_check_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("hijack_check_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if sweeper_check_tg is not None and str(_cb.get("data") or "").startswith("sweepcheck:"):   # Dec 25 2026: /tools menu button -> Sweeper-Bot Detector
            try:
                sweeper_check_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("sweeper_check_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if entry_map_tg is not None and str(_cb.get("data") or "").startswith("entrymap:"):   # Dec 25 2026: /tools menu button -> Holder Entry Map
            try:
                entry_map_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("entry_map_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if pnl_helper_tg is not None and str(_cb.get("data") or "").startswith("taxpnl:"):   # Dec 25 2026: /tools menu button -> Year-End PnL Helper
            try:
                pnl_helper_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("pnl_helper_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if same_dev_tg is not None and str(_cb.get("data") or "").startswith("samedev:"):   # Dec 25 2026: /tools menu button -> Same-Dev Bag Check
            try:
                same_dev_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("same_dev_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if excess_rent_tg is not None and str(_cb.get("data") or "").startswith("excessrent:"):   # Dec 25 2026: /tools menu button -> Excess Rent Finder
            try:
                excess_rent_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("excess_rent_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if red_flag_wall_tg is not None and str(_cb.get("data") or "").startswith("rfw:"):   # Dec 25 2026: /tools menu + wall buttons -> Red Flag Wall
            try:
                red_flag_wall_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("red_flag_wall_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if rug_proof_sim_tg is not None and str(_cb.get("data") or "").startswith("rugsim:"):   # Dec 25 2026: /tools menu + game buttons -> Rug-Proof Simulator
            try:
                rug_proof_sim_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("rug_proof_sim_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if tokenomics_lab_tg is not None and str(_cb.get("data") or "").startswith("tokenomics:"):   # Dec 25 2026: /tools menu -> Tokenomics Lab how-to
            try:
                tokenomics_lab_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("tokenomics_lab_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if poison_radar_tg is not None and str(_cb.get("data") or "").startswith("poisonradar:"):   # Dec 25 2026: /tools menu -> Poison Radar how-to
            try:
                poison_radar_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("poison_radar_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if rug_check_scorecard_tg is not None and str(_cb.get("data") or "").startswith("rugscore:"):   # Dec 25 2026: /tools menu -> Rug-Check Scorecard how-to
            try:
                rug_check_scorecard_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("rug_check_scorecard_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if bubble_xray_tg is not None and str(_cb.get("data") or "").startswith("bubblexray:"):   # Dec 25 2026: /tools menu -> Bubble X-Ray how-to
            try:
                bubble_xray_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("bubble_xray_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if copycat_radar_tg is not None and str(_cb.get("data") or "").startswith("copycat:"):   # Dec 25 2026: /tools menu -> Copycat Radar how-to
            try:
                copycat_radar_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("copycat_radar_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if link_xray_tg is not None and str(_cb.get("data") or "").startswith("linkxray:"):   # Dec 25 2026: /tools menu -> Link X-Ray how-to
            try:
                link_xray_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("link_xray_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if portfolio_scan_tg is not None and str(_cb.get("data") or "").startswith("portscan:"):   # Dec 25 2026: /tools menu -> Portfolio Rug-Exposure Scan how-to
            try:
                portfolio_scan_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("portfolio_scan_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if rent_reclaim_tg is not None and str(_cb.get("data") or "").startswith("rentreclaim:"):   # Dec 25 2026: /tools menu -> Rent Reclaim how-to
            try:
                rent_reclaim_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("rent_reclaim_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if crypto_first_aid_tg is not None and str(_cb.get("data") or "").startswith("firstaid:"):   # Dec 25 2026: /tools menu + quick-pick buttons -> Crypto First-Aid
            try:
                crypto_first_aid_tg.on_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("crypto_first_aid_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if sign_decoder_tg is not None and str(_cb.get("data") or "").startswith("signdecoder:"):   # Dec 25 2026: /tools menu -> Sign Decoder how-to
            try:
                sign_decoder_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("sign_decoder_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if wallet_radar_tg is not None and str(_cb.get("data") or "").startswith("walletradar:"):   # Dec 25 2026: /tools menu -> Wallet Radar how-to
            try:
                wallet_radar_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("wallet_radar_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if fee_meter_tg is not None and str(_cb.get("data") or "").startswith("feemeter:"):   # Dec 25 2026: /tools menu -> Fee Meter how-to
            try:
                fee_meter_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("fee_meter_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if sandwich_check_tg is not None and str(_cb.get("data") or "").startswith("sandwichcheck:"):   # Dec 25 2026: /tools menu -> Sandwich Check how-to
            try:
                sandwich_check_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("sandwich_check_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if receipts_ledger_tg is not None and str(_cb.get("data") or "").startswith("ledger:"):   # Dec 24 2026: /tools menu -> Receipts Ledger how-to
            try:
                receipts_ledger_tg.on_menu_callback(sys.modules[__name__], _cb)
            except Exception as e:
                log("receipts_ledger_callback_error", error=redact(f"{type(e).__name__}: {e}"))
            return
        if watch_bot is not None:
            try:
                watch_bot.handle_callback(sys.modules[__name__], upd["callback_query"])
            except Exception as e:
                log("watch_callback_error", error=redact(f"{type(e).__name__}: {e}"))
        return
    if "poll_answer" in upd:
        features.on_poll_answer(upd["poll_answer"])   # only arrives for the bot's own non-anonymous polls
        return
    if "chat_member" in upd:
        cm = upd["chat_member"]
        if cm["chat"]["id"] != CHAT_ID:
            return
        old, new = cm["old_chat_member"]["status"], cm["new_chat_member"]["status"]
        if old in ("left", "kicked") and new in ("member", "restricted"):
            u = cm["new_chat_member"]["user"]
            if time.time() - _recent_joins.get(u["id"], 0) > 120:
                _recent_joins[u["id"]] = time.time()
                if referral is not None:
                    try: referral.on_join(sys.modules[__name__], cm)
                    except Exception as e: log("referral_error", error=redact(f"{type(e).__name__}: {e}"))
                log("new_member", via="chat_member", user_id=u["id"])
                if group_scam_guard_tg is not None:   # Dec 30 2026: impersonator check on join (alert-only)
                    try: group_scam_guard_tg.on_join(sys.modules[__name__], u)
                    except Exception as e: log("group_scam_guard_error", error=redact(f"{type(e).__name__}: {e}"))
                welcome(st, [u])
        return
    msg = upd.get("message") or upd.get("edited_message")
    if not msg:
        return
    chat = msg.get("chat", {})
    if chat.get("id") != CHAT_ID:
        if chat.get("type") == "private":
            try:   # Dec 29 2026 (review N1): ONE central secret guard first, independent of Bag Watch
                import dm_secret_guard
                if dm_secret_guard.guard(sys.modules[__name__], msg):
                    return
            except Exception as e:
                log("dm_secret_guard_error", error=redact(f"{type(e).__name__}: {e}"))
            if group_scam_guard_tg is not None and "message" in upd:   # Dec 30 2026: /guard (admins only)
                try:
                    if group_scam_guard_tg.handle_private(sys.modules[__name__], msg):
                        return
                except Exception as e:
                    log("group_scam_guard_error", error=redact(f"{type(e).__name__}: {e}"))
            if "edited_message" in upd:   # Dec 30 2026 v3 (Transaction Explainer review #5): edited DM /explaintx with a raw 0x hash / secret is deleted
                try:
                    import tx_explainer_tg as _txe
                    if _txe.dm_edit_guard(sys.modules[__name__], msg):
                        return
                except Exception as e:
                    log("tx_explainer_dm_edit_error", error=redact(f"{type(e).__name__}: {e}"))
            if bag_watch_tg is not None and "edited_message" in upd:   # Dec 29 2026 (Bag Watch review #14): an edited DM that now holds a seed phrase / private key is deleted too
                try:
                    if bag_watch_tg.guard_secret(sys.modules[__name__], msg):
                        return
                except Exception as e:
                    log("bag_watch_error", error=redact(f"{type(e).__name__}: {e}"))
            if personal_alerts_tg is not None and "message" in upd:   # Dec 30 2026: Personal Alerts DM (/alerts, /start alerts, a coin after Add a coin)
                try:
                    if personal_alerts_tg.handle_private(sys.modules[__name__], msg):
                        return
                except Exception as e:
                    log("personal_alerts_error", error=redact(f"{type(e).__name__}: {e}"))
                    return
            if guided_tools is not None and "message" in upd:   # Dec 29 2026: guided tools DM (/start <tool>, the answer to its prompt, /<tool> <input>)
                try:
                    if guided_tools.handle_private(sys.modules[__name__], msg):
                        return
                except Exception as e:
                    log("guided_tools_error", error=redact(f"{type(e).__name__}: {e}"))
                    return
            if bag_watch_tg is not None and "message" in upd:   # Dec 29 2026: Bag Watch DM: /bagwatch, /start bagwatch, pasted public address after the prompt
                try:
                    if bag_watch_tg.handle_private(sys.modules[__name__], msg):
                        return
                except Exception as e:
                    log("bag_watch_error", error=redact(f"{type(e).__name__}: {e}"))
                    return
            if phishing_screenshot_tg is not None and "message" in upd:   # Dec 28 2026: Phishing Screenshot Checker: any photo DM'd to the bot is checked
                try:
                    if phishing_screenshot_tg.handle_private(sys.modules[__name__], msg):
                        return
                except Exception as e:
                    log("phishing_screenshot_error", error=redact(f"{type(e).__name__}: {e}"))
            if watch_bot is not None and "message" in upd:   # #7 Watch Bot: /watch, /unwatch, /watchlist, /start, /help in DM
                try:
                    if watch_bot.handle_private(sys.modules[__name__], msg):
                        return
                except Exception as e:
                    log("watch_bot_error", error=redact(f"{type(e).__name__}: {e}"))
                    return
            log("private_message_ignored", user_id=(msg.get("from") or {}).get("id"))
        return
    if time.time() - msg.get("edit_date", msg.get("date", 0)) > CFG["ignore_messages_older_than_seconds"]:
        log("stale_update_skipped", message_id=msg.get("message_id"))
        return
    if msg.get("new_chat_members"):
        fresh = [u for u in msg["new_chat_members"] if time.time() - _recent_joins.get(u["id"], 0) > 120]
        for u in fresh:
            _recent_joins[u["id"]] = time.time()
        log("new_member", via="message", user_ids=[u["id"] for u in msg["new_chat_members"]])
        if group_scam_guard_tg is not None:   # Dec 30 2026: impersonator check on join (alert-only)
            for u in fresh:
                try: group_scam_guard_tg.on_join(sys.modules[__name__], u)
                except Exception as e: log("group_scam_guard_error", error=redact(f"{type(e).__name__}: {e}"))
        if fresh:
            welcome(st, fresh, msg["message_id"])
        return
    if msg.get("left_chat_member") or msg.get("pinned_message"):
        return
    priv = is_privileged(msg)
    outcome = None
    try:   # Dec 30 2026 v3 (Transaction Explainer review #5/#12): ONE /explaintx group step before every other group handler
        import tx_explainer_tg as _txe
        if _txe.group_pre(sys.modules[__name__], msg, edited="edited_message" in upd):
            record_recent(msg, priv, "command:explaintx_group")
            return
    except Exception as e:
        log("tx_explainer_group_pre_error", error=redact(f"{type(e).__name__}: {e}"))
    if group_scam_guard_tg is not None:   # Dec 30 2026: pasted seed phrase / private key in the group is deleted first
        try:
            if group_scam_guard_tg.pre_moderate(sys.modules[__name__], msg, priv):
                record_recent(msg, priv, "removed:seed_phrase")
                return
        except Exception as e:
            log("group_scam_guard_error", error=redact(f"{type(e).__name__}: {e}"))
    if not priv:
        outcome = moderate(msg)   # Dec 29 2026 (review H1): moderation runs once, BEFORE any tool handler, so "/sc" in a caption can't skip it
    if group_scam_guard_tg is not None and not priv:   # Dec 30 2026: Group Scam Guard (alert-only by default, never bans)
        try:
            if group_scam_guard_tg.post_moderate(sys.modules[__name__], msg, priv, outcome) == "auto_deleted":
                outcome = "removed:group_scam_guard"
        except Exception as e:
            log("group_scam_guard_error", error=redact(f"{type(e).__name__}: {e}"))
    if not outcome and phishing_screenshot_tg is not None:   # Dec 28 2026: Phishing Screenshot Checker (group): photo caption with /scamcheck or /sc, reply /scamcheck or /sc to a photo
        try:
            if phishing_screenshot_tg.handle_group(sys.modules[__name__], msg, edited="edited_message" in upd):
                record_recent(msg, priv, "command:screenshot_check")
                return
        except Exception as e:
            log("phishing_screenshot_error", error=redact(f"{type(e).__name__}: {e}"))
    if not outcome and "message" in upd:
        if handle_command(st, msg):
            outcome = "command"
        elif not priv:
            cls = class_mode.on_message(msg)            # Crypto Class window: vetted FAQ answers, else open question
            kind = "class_question" if cls == "open" else (None if cls else queue_kind(msg))
            if cls == "answered":
                outcome = "class:answered"
            if kind:
                enqueue(msg, kind)
                outcome = "queued:" + kind
            features.award_message(msg)
    record_recent(msg, priv, outcome)

def run_due_deletes():
    now = time.time()
    with mod_state() as ms:
        due = [p for p in ms["pending_deletes"] if p["at"] <= now]
        ms["pending_deletes"] = [p for p in ms["pending_deletes"] if p["at"] > now]
    retry = []
    for p in due:
        try:
            res = act("deleteMessage", "auto_delete_expired", chat_id=CHAT_ID, message_id=p["message_id"])
        except Exception as e:   # round 4: an exception is a failed try, not a lost delete
            res = {"ok": False, "description": type(e).__name__}
        # audit round 2 (Jan 1 2027): scam cleanups rely on this queue, so retry transient failures (max 3 tries)
        if not isinstance(res, dict):
            res = {"ok": False, "description": "no response"}
        desc = str(res.get("description") or "").lower()
        if (not res.get("ok") and int(p.get("tries", 0)) < 3
                and "not found" not in desc and "can't be deleted" not in desc):
            retry.append({"message_id": p["message_id"], "at": time.time() + 30, "tries": int(p.get("tries", 0)) + 1})
    if retry:
        with mod_state() as ms:
            ms["pending_deletes"].extend(retry)

def next_delete_in():
    with mod_state() as ms:
        ats = [p["at"] for p in ms["pending_deletes"]]
    return (min(ats) - time.time()) if ats else None

def stop(*_):
    globals()["RUNNING"] = False

def main(max_seconds=None):
    if not TOKEN:
        print("TELEGRAM_BOT_TOKEN is not set", file=sys.stderr); sys.exit(2)
    signal.signal(signal.SIGTERM, stop); signal.signal(signal.SIGINT, stop)
    me = api("getMe")
    if not me.get("ok"):
        log("startup_failed", error=me.get("description")); sys.exit(1)
    rights = api("getChatMember", chat_id=CHAT_ID, user_id=me["result"]["id"]).get("result") or {}
    log("startup", bot=me["result"].get("username"), chat_id=CHAT_ID, admins=len(admin_ids()), status=rights.get("status"),
        can_delete=rights.get("can_delete_messages"), can_ban=rights.get("can_restrict_members"), can_pin=rights.get("can_pin_messages"))
    if watch_bot is not None:
        try:
            watch_bot.start_loop(sys.modules[__name__])   # #7 background watcher (no-op in dry-run)
        except Exception as e:
            log("watch_bot_error", error=redact(f"{type(e).__name__}: {e}"))
    try:   # Dec 30 2026: Copycat & Rug Radar background sweep (admins-only /radar; no-op in dry-run; never posts)
        import copycat_rug_radar_tg
        copycat_rug_radar_tg.start_loop(sys.modules[__name__])
    except Exception as e:
        log("copycat_rug_radar_start_error", error=redact(f"{type(e).__name__}: {e}"))
    try:   # Dec 30 2026: $CCAT Holder & Big-Buy Tracker background loop (admins-only /holders; no-op in dry-run; never posts unless an admin turns group alerts on)
        import holder_tracker_tg
        holder_tracker_tg.start_loop(sys.modules[__name__])
    except Exception as e:
        log("holder_tracker_start_error", error=redact(f"{type(e).__name__}: {e}"))
    try:   # Dec 30 2026: $COST Rewards Check line alerts keep running after restarts (admins-only /rewards; no-op when off or dry-run)
        import rewards_check_tg
        rewards_check_tg.start_loop(sys.modules[__name__])
    except Exception as e:
        log("rewards_check_start_error", error=redact(f"{type(e).__name__}: {e}"))
    st = load_state()
    started = time.time()
    while RUNNING:
        if max_seconds and time.time() - started > max_seconds:
            break
        run_due_deletes()
        caller_lookup.tick(sys.modules[__name__])
        if xcheck is not None:   # Dec 24 2026: X CA Receipt Vault - feed saved scanner files + post finished live reads
            try:
                xcheck.tick(sys.modules[__name__])
            except Exception as e:
                log("xcheck_tick_error", error=redact(f"{type(e).__name__}: {e}"))
        timeout = CFG["poll_timeout"]
        nd = next_delete_in()
        if nd is not None:
            timeout = max(1, min(timeout, int(nd) + 1))
        if max_seconds:
            timeout = max(1, min(timeout, int(max_seconds - (time.time() - started)) + 1))
        res = get_updates(st["offset"], timeout)
        if not res.get("ok"):
            log("getUpdates_error", error=res.get("description"))
            time.sleep(10 if "Conflict" not in str(res.get("description")) else 30)
            continue
        for upd in res["result"]:
            st["offset"] = upd["update_id"] + 1
            try:
                process(st, upd)
            except Exception as e:
                log("process_error", update_id=upd.get("update_id"), error=redact(f"{type(e).__name__}: {e}"))
        save_state(st)
    save_state(st)
    log("shutdown")

if __name__ == "__main__":
    main(float(sys.argv[1]) if len(sys.argv) > 1 else None)
