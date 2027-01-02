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
import errno, json, os, re, sys, time, signal, fcntl, html, threading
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
    import bag_watch_tg  # Dec 29 2026: /bagwatch Bag Watch holder perk (DM public wallet, private rug-sign alerts; config "bag_watch" mode); a failure here must never stop the bot
except Exception:
    bag_watch_tg = None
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
URL_RE = re.compile(r"(?i)\b((?:https?://\S+)|(?:[a-z0-9-]+\.)+(?:" + TLDS + r")\b(?:/[^\s<>\"')\]]*)?)")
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
    p = urlparse(u)
    host = (p.hostname or "").lower()
    if host.startswith("www.") and host != "www.costcocat.com":
        host = host[4:]
    if host.startswith("m.") or host.startswith("mobile."):
        host = host.split(".", 1)[1]
    return host, p.path or "/", u

def url_allowed(u):
    host, path, full = norm_url(u)
    hp = (host + path).lower().rstrip("/")
    for a in CFG["allowlist"]:
        a = a.lower().rstrip("/")
        if "/" not in a:
            if host == a or host.endswith("." + a):
                return True
        elif hp == a or hp.startswith(a + "/") or hp.startswith(a + "?"):
            return True
    if host in CFG["allow_if_host_and_contains_ca"] and CA.lower() in full.lower():
        return True
    if host in ("solscan.io", "app.bubblemaps.io", "bubblemaps.io", "rugcheck.xyz") and any(m in full for m in redflag_mints()):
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
    for m in URL_RE.findall(text):
        if "." in m and not re.fullmatch(r"[\d.]+", m):
            urls.append(m)
    for row in (msg.get("reply_markup") or {}).get("inline_keyboard", []):
        for btn in row:
            if btn.get("url"):
                urls.append(btn["url"])
    return [u for u in dict.fromkeys(urls) if not FILE_EXT.match(u)]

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
def classify(msg):
    """Return (category, reason). category in ban | warn_link | warn_respect | None."""
    fo = msg.get("forward_origin") or {}
    if fo.get("type") == "channel" or (msg.get("forward_from_chat") or {}).get("type") == "channel":
        return "ban", "forward:from_channel"
    text = msg.get("text") or msg.get("caption") or ""
    urls = extract_urls(msg)
    bad = [u for u in urls if not url_allowed(u)]
    # /link <url> (Phase 1 link check, Dec 18 2026): members paste suspicious links on purpose, so link-based
    # moderation (warn/ban for links) is skipped and the command handler answers with the safety verdict.
    if LINK_CMD_RE.match(text.strip()):
        return None, None
    # /botcheck and /scambot (Fake AI Trading-Bot Detector, Dec 25 2026): members paste suspicious bot pitches, links,
    # and scam code on purpose, so moderation is skipped and the command handler answers with the scam-risk score.
    if BOTCHECK_CMD_RE.match(text.strip()):
        return None, None
    # /solname and /namecheck (.SOL Name Check, Dec 25 2026): members paste a wallet address on purpose to see its
    # primary .sol name, so address moderation is skipped and the command handler answers with the lookup.
    if SOLNAME_CMD_RE.match(text.strip()):
        return None, None
    # /peg and /stablepeg (Stablecoin Peg Check, Dec 25 2026): members paste a token mint address on purpose to check
    # that exact token, so address moderation is skipped and the command handler answers with the peg check.
    if PEG_CMD_RE.match(text.strip()):
        return None, None
    # /lendhealth and /liquidation (Lend Health Check, Dec 25 2026): members paste their PUBLIC wallet address on
    # purpose to see Jupiter Lend loan health, so address moderation is skipped and the command handler answers.
    if LENDHEALTH_CMD_RE.match(text.strip()):
        return None, None
    # /ask and /askccat (Ask Costco Cat, Dec 25 2026): members paste a contract address or X link on purpose to ask
    # about saved receipts, so link/address moderation is skipped and the command handler answers from the ledger.
    if ASK_CMD_RE.match(text.strip()):
        return None, None
    # /shield and /agentshield (Agent Shield combined safety check, Dec 25 2026): members paste a wallet, contract
    # address, link or X handle on purpose to run a safety check, so link/address moderation is skipped.
    if SHIELD_CMD_RE.match(text.strip()):
        return None, None
    # /stock and /stockcheck (Tokenized Stock Check, Dec 25 2026): members paste a token mint address on purpose to
    # check that exact token, so address moderation is skipped and the command handler answers with the check.
    if STOCK_CMD_RE.match(text.strip()):
        return None, None
    # /bags, /honestbags and /realvalue (Honest Bags, Dec 25 2026): members paste their PUBLIC wallet address on
    # purpose to see paper value vs real exit value, so address moderation is skipped and the command handler answers.
    if BAGS_CMD_RE.match(text.strip()):
        return None, None
    # /program, /programguard and /pguard (Program Guard, Dec 25 2026): members paste a PUBLIC Program ID on
    # purpose to see who can change that app, so address moderation is skipped and the command handler answers.
    if PGUARD_CMD_RE.match(text.strip()):
        return None, None
    # /lst and /lstpeg (LST Peg Check, Dec 25 2026): members paste a PUBLIC LST mint or stake pool address on
    # purpose to check its peg, so address moderation is skipped and the command handler answers.
    if LSTPEG_CMD_RE.match(text.strip()):
        return None, None
    # /stake and /stakecheck (Stake Check, Dec 25 2026): members paste a PUBLIC wallet, stake account or validator
    # address on purpose to check staking health, so address moderation is skipped and the command handler answers.
    if STAKECHECK_CMD_RE.match(text.strip()):
        return None, None
    # /vol, /volxray and /wash (Volume X-Ray, Dec 25 2026): members paste a PUBLIC token mint on purpose to check
    # whether its volume looks organic or wash-traded, so address moderation is skipped and the command handler answers.
    if VOLXRAY_CMD_RE.match(text.strip()):
        return None, None
    # /feetrail and /feetrace (Fee Trail, Dec 25 2026): members paste a PUBLIC Pump.fun coin mint on purpose to see
    # who gets paid its creator fees, so address moderation is skipped and the command handler answers.
    if FEETRAIL_CMD_RE.match(text.strip()):
        return None, None
    # /exitladder and /ladder (Exit Ladder, Dec 25 2026): an offline position-size / take-profit planner. If someone
    # pastes a secret by mistake, the command handler refuses it (and deletes it) instead of address moderation acting.
    if EXITLADDER_CMD_RE.match(text.strip()):
        return None, None
    # /nonceguard (Nonce Guard, Dec 25 2026): members paste a PUBLIC wallet address on purpose to check for a wallet
    # takeover or durable nonce trap. If someone pastes a secret by mistake, the command handler refuses it (and
    # deletes it) instead of address moderation acting.
    if NONCEGUARD_CMD_RE.match(text.strip()):
        return None, None
    # /unlockwatch and /unlocks (Unlock Watch, Dec 25 2026): members paste a PUBLIC token mint on purpose to see lock
    # vaults and upcoming unlocks. If someone pastes a secret by mistake, the command handler refuses it (and deletes
    # it) instead of address moderation acting.
    if UNLOCKWATCH_CMD_RE.match(text.strip()):
        return None, None
    # /sandwichcheck and /mevcheck (Sandwich Check, Dec 25 2026): members paste a PUBLIC wallet, transaction signature,
    # mint or pool on purpose to see if a swap was sandwiched. If someone pastes a secret by mistake, the command
    # handler refuses it (and deletes it) instead of address moderation acting.
    if SANDWICHCHECK_CMD_RE.match(text.strip()):
        return None, None
    # /feemeter (Fee Meter in chat, Dec 25 2026): a fee calculator that only needs plain numbers. If someone pastes a
    # secret by mistake, the command handler refuses it (and deletes it) instead of moderation acting.
    if fee_meter_tg is not None and FEEMETER_CMD_RE.match(text.strip()) and fee_meter_tg.mode() != "off":
        return None, None
    # /walletradar and /delegates (Wallet Radar, Dec 25 2026): members paste a PUBLIC Solana or 0x EVM wallet on purpose
    # to check delegates and approvals. If someone pastes a secret by mistake, the command handler refuses it (and
    # deletes it) instead of address moderation acting.
    if WALLETRADAR_CMD_RE.match(text.strip()):
        return None, None
    # /launchradar and /firstradar (Launch Radar, Dec 25 2026): members paste a PUBLIC token mint or a
    # Solscan / DexScreener link on purpose to score a launch, so address/link moderation is skipped and the
    # command handler answers with the verdict. If someone pastes a secret by mistake, the command handler refuses it
    # (and deletes it).
    if LAUNCHRADAR_CMD_RE.match(text.strip()):
        return None, None
    # /copyaudit and /whaleaudit (Copy-Trader Wallet Audit, Dec 25 2026): members paste a PUBLIC wallet address or a
    # Solscan / explorer wallet link on purpose to audit a copy-trader wallet, so address/link moderation is skipped and the
    # command handler answers with the verdict. If someone pastes a secret by mistake, the command handler refuses it
    # (and deletes it).
    if COPYAUDIT_CMD_RE.match(text.strip()):
        return None, None
    # /safetyhub and /safetycheck (Safety Hub, Dec 25 2026): members paste a PUBLIC address, $TICKER or link on purpose
    # to be routed to the right safety check, so address/link moderation is skipped and the command handler answers.
    # If someone pastes a secret by mistake, the command handler refuses it (and deletes it).
    if SAFETYHUB_CMD_RE.match(text.strip()):
        return None, None
    # /poolcash and /cashinside (Pool Cash Check, Dec 26 2026): members paste a token mint, pool address, $TICKER or link
    # on purpose, so address/link moderation is skipped and the command handler answers (and refuses + deletes a secret).
    if POOL_CASH_CMD_RE.match(text.strip()):
        return None, None
    # /detox and /spldetox (SPL Approval & Drain Checker, Dec 27 2026): members paste a PUBLIC Solana wallet or a
    # Solscan / explorer account link on purpose, so address/link moderation is skipped and the command handler answers
    # (and refuses + deletes a secret).
    if SPL_DRAIN_CMD_RE.match(text.strip()):
        return None, None
    # /bigbuyers and /buyercheck (Big Buyers Check, Dec 26 2026): members paste a token mint, pool address,
    # $TICKER or link on purpose, so address/link moderation is skipped and the command handler answers (and refuses +
    # deletes a secret).
    if BIG_BUYERS_CMD_RE.match(text.strip()):
        return None, None
    # /coinage and /howold (Coin Age Check, Dec 26 2026): members paste a token mint, pool address,
    # $TICKER or link on purpose, so address/link moderation is skipped and the command handler answers (and refuses +
    # deletes a secret).
    if COIN_AGE_CMD_RE.match(text.strip()):
        return None, None
    # /quickflip and /flipcheck (Quick-Flip Check, Dec 26 2026): members paste a token mint, pool address,
    # $TICKER or link on purpose, so address/link moderation is skipped and the command handler answers (and refuses +
    # deletes a secret).
    if QUICK_FLIP_CMD_RE.match(text.strip()):
        return None, None
    # /soldgone and /exitedsellers (Sold-and-Gone Check, Dec 26 2026): members paste a token mint, pool address,
    # $TICKER or link on purpose, so address/link moderation is skipped and the command handler answers (and refuses +
    # deletes a secret).
    if SOLD_GONE_CMD_RE.match(text.strip()):
        return None, None
    # /socialmatch and /linkmatch (Social Links Match Check, Dec 26 2026): members paste a token mint, pool address,
    # $TICKER or link on purpose, so address/link moderation is skipped and the command handler answers (and refuses +
    # deletes a secret).
    if SOCIAL_MATCH_CMD_RE.match(text.strip()):
        return None, None
    # /frompeak and /peakcheck (From-the-Peak Check, Dec 26 2026): members paste a token mint, pool address, $TICKER or link
    # on purpose, so address/link moderation is skipped and the command handler answers (and refuses + deletes a secret).
    if FROM_PEAK_CMD_RE.match(text.strip()):
        return None, None
    # /whataddress and /addresstype (What Is This Address?, Dec 26 2026): members paste an address, .sol name or link
    # on purpose, so address/link moderation is skipped and the command handler answers (and refuses + deletes a secret).
    if WHAT_ADDRESS_CMD_RE.match(text.strip()):
        return None, None
    # /pairedwith and /quotepair (Paired-With Check, Dec 26 2026): members paste a token mint, pool address, $TICKER or link
    # on purpose, so address/link moderation is skipped and the command handler answers (and refuses + deletes a secret).
    if PAIRED_WITH_CMD_RE.match(text.strip()):
        return None, None
    # /handedout and /devside (Handed-Out Supply Check, Dec 26 2026): members paste a token mint, pool address, $TICKER or link
    # on purpose, so address/link moderation is skipped and the command handler answers (and refuses + deletes a secret).
    if HANDED_OUT_CMD_RE.match(text.strip()):
        return None, None
    # /holderbreadth and /dustholders (Holder Breadth Check, Dec 26 2026): members paste a token mint, pool address, $TICKER or link
    # on purpose, so address/link moderation is skipped and the command handler answers (and refuses + deletes a secret).
    if HOLDER_BREADTH_CMD_RE.match(text.strip()):
        return None, None
    # /metacheck and /namechange (Name & Logo Change Check, Dec 26 2026): members paste a token mint, pool address, $TICKER or link
    # on purpose, so address/link moderation is skipped and the command handler answers (and refuses + deletes a secret).
    if META_CHECK_CMD_RE.match(text.strip()):
        return None, None
    # /devcashout and /devcash (Dev Cash-Out Trace, Dec 26 2026): members paste a token mint, pool address, $TICKER or link
    # on purpose, so address/link moderation is skipped and the command handler answers (and refuses + deletes a secret).
    if DEV_CASHOUT_CMD_RE.match(text.strip()):
        return None, None
    # /lpowners and /wholp (LP Owner Check, Dec 26 2026): members paste a token mint, pool address, $TICKER or link
    # on purpose, so address/link moderation is skipped and the command handler answers (and refuses + deletes a secret).
    if LP_OWNERS_CMD_RE.match(text.strip()):
        return None, None
    # /giftcheck and /boughtor (Bought or Gifted Check, Dec 26 2026): members paste a public wallet (and maybe a mint) or link
    # on purpose, so address/link moderation is skipped and the command handler answers (and refuses + deletes a secret).
    if GIFT_CHECK_CMD_RE.match(text.strip()):
        return None, None
    # /paircheck and /sidepools (Real Pool / Side-Pool Check, Dec 26 2026): members paste a token mint, pool address or link
    # on purpose, so address/link moderation is skipped and the command handler answers (and refuses + deletes a secret).
    if PAIR_CHECK_CMD_RE.match(text.strip()):
        return None, None
    # /sellpressure and /bigsells (Sell Pressure Check, Dec 26 2026): members paste a token mint, pool address or link
    # on purpose, so address/link moderation is skipped and the command handler answers (and refuses + deletes a secret).
    if SELL_PRESSURE_CMD_RE.match(text.strip()):
        return None, None
    # /gradcheck and /aftergrad (Graduation Health Check, Dec 25 2026): members paste a token mint, pool address or link
    # on purpose, so address/link moderation is skipped and the command handler answers (and refuses + deletes a secret).
    if GRAD_CHECK_CMD_RE.match(text.strip()):
        return None, None
    # /lpwatch and /pooldrain (Liquidity Drain Watch, Dec 25 2026): members paste a token mint, pool address or link
    # on purpose, so address/link moderation is skipped and the command handler answers (and refuses + deletes a secret).
    if LP_WATCH_CMD_RE.match(text.strip()):
        return None, None
    # /hijackcheck and /tokentakeover (Token-Account Hijack Check, Dec 25 2026): members paste a PUBLIC wallet or a link
    # on purpose, so address/link moderation is skipped and the command handler answers (and refuses + deletes a secret).
    if HIJACK_CMD_RE.match(text.strip()):
        return None, None
    # /sweepcheck and /solsweep (Sweeper-Bot Detector, Dec 25 2026): members paste a PUBLIC wallet or a link on purpose,
    # so address/link moderation is skipped and the command handler answers (and refuses + deletes a pasted secret).
    if SWEEPER_CMD_RE.match(text.strip()):
        return None, None
    # /entrymap and /holderentry (Holder Entry Map, Dec 25 2026): members paste a token mint or a link on purpose,
    # so address/link moderation is skipped and the command handler answers (and refuses + deletes a pasted secret).
    if ENTRYMAP_CMD_RE.match(text.strip()):
        return None, None
    # /taxpnl and /costbasis (Year-End PnL Helper, Dec 25 2026): members paste a PUBLIC wallet or a link on purpose,
    # so address/link moderation is skipped and the command handler answers (and refuses + deletes a pasted secret).
    if TAXPNL_CMD_RE.match(text.strip()):
        return None, None
    # /samedev and /devbag (Same-Dev Bag Check, Dec 25 2026): members paste a token mint, a link or a PUBLIC wallet on purpose,
    # so address/link moderation is skipped and the command handler answers (and refuses + deletes a pasted secret).
    if SAMEDEV_CMD_RE.match(text.strip()):
        return None, None
    # /excessrent and /rentexcess (Excess Rent Finder, Dec 25 2026): members paste a PUBLIC wallet or a link on purpose,
    # so address/link moderation is skipped and the command handler answers (and refuses + deletes a pasted secret).
    if EXCESSRENT_CMD_RE.match(text.strip()):
        return None, None
    # /redflagwall and /flagwall (Red Flag Wall, Dec 25 2026): members search case studies and may paste a secret or link by mistake,
    # so address/link moderation is skipped and the command handler answers (and refuses + deletes a pasted secret).
    if RFW_CMD_RE.match(text.strip()):
        return None, None
    # /rugsim and /rugproof (Rug-Proof Simulator, Dec 25 2026): members play a practice game and may paste a secret by mistake,
    # so address/link moderation is skipped and the command handler answers (and refuses + deletes a pasted secret).
    if RUGSIM_CMD_RE.match(text.strip()):
        return None, None
    # /tokenomics and /fdvlab (Tokenomics Lab, Dec 25 2026): members type token numbers (or paste a PUBLIC mint or link by mistake),
    # so address/link moderation is skipped and the command handler answers.
    # If someone pastes a secret by mistake, the command handler refuses it (and deletes it).
    if TOKENOMICS_CMD_RE.match(text.strip()):
        return None, None
    # /poisonradar and /addrcheck (Poison Radar, Dec 25 2026): members paste a PUBLIC wallet address, an explorer account link or two
    # addresses to compare on purpose, so address/link moderation is skipped and the command handler answers.
    # If someone pastes a secret by mistake, the command handler refuses it (and deletes it).
    if POISONRADAR_CMD_RE.match(text.strip()):
        return None, None
    # /rugscore and /ruggrade (Rug-Check Scorecard, Dec 25 2026): members paste a PUBLIC token mint or a
    # RugCheck / DexScreener / Solscan link on purpose to grade a token, so address/link moderation is skipped and the
    # command handler answers with the scorecard. If someone pastes a secret by mistake, the command handler refuses it
    # (and deletes it).
    if RUGSCORE_CMD_RE.match(text.strip()):
        return None, None
    # /bubblexray and /bubbles (Holder Bubble Map & Bundle X-Ray, Dec 25 2026): members paste a PUBLIC token mint or a
    # Solscan / DexScreener link on purpose to map holder clusters, so address/link moderation is skipped and the
    # command handler answers with the verdict. If someone pastes a secret by mistake, the command handler refuses it
    # (and deletes it).
    if BUBBLEXRAY_CMD_RE.match(text.strip()):
        return None, None
    # /copycat and /copycatradar (Copycat & Serial-Rugger Radar, Dec 25 2026): members paste a PUBLIC token mint or a
    # Solscan / DexScreener link on purpose to look for lookalike clones, so address/link moderation is skipped and the
    # command handler answers with the verdict. If someone pastes a secret by mistake, the command handler refuses it
    # (and deletes it).
    if COPYCAT_CMD_RE.match(text.strip()):
        return None, None
    # /linkxray and /checklink (Link X-Ray, Dec 25 2026): members paste a suspicious link on purpose to see phishing
    # and fake-airdrop signs, so link-based moderation is skipped and the command handler answers with the verdict.
    # If someone pastes a secret by mistake, the command handler refuses it (and deletes it).
    if LINKXRAY_CMD_RE.match(text.strip()):
        return None, None
    # /portscan and /rugscan (Portfolio Rug-Exposure Scan, Dec 25 2026): members paste a PUBLIC Solana wallet on purpose
    # to see how much of it sits in rugged, dead or risky coins. If someone pastes a secret by mistake, the command
    # handler refuses it (and deletes it) instead of address moderation acting.
    if PORTSCAN_CMD_RE.match(text.strip()):
        return None, None
    # /rentreclaim and /reclaim (Rent Reclaim, Dec 25 2026): members paste a PUBLIC Solana wallet on purpose to count
    # empty token accounts and locked rent. If someone pastes a secret by mistake, the command handler refuses it
    # (and deletes it) instead of address moderation acting.
    if RENTRECLAIM_CMD_RE.match(text.strip()):
        return None, None
    # /firstaid and /hacked (Crypto First-Aid, Dec 25 2026): an offline emergency checklist; it needs no pasted data.
    # If a panicked member pastes a secret by mistake, the command handler refuses it (and deletes it) instead of
    # moderation acting.
    if FIRSTAID_CMD_RE.match(text.strip()):
        return None, None
    # /signdecoder and /decode (Sign Decoder, Dec 25 2026): members paste a Solana transaction or signature on purpose
    # to see what it does before signing. If someone pastes a secret by mistake, the command handler refuses it (and
    # deletes it) instead of moderation acting.
    if SIGNDECODER_CMD_RE.match(text.strip()):
        return None, None
    # scams
    for r in SCAM_RE:
        if r.search(text):
            return "ban", f"scam:phrase:{r.pattern}"[:120]
    cmd_shaped = bool(CMD_SHAPE.match(text.strip()))       # a bare /check or /paper command is not shilling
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
    for m in ([] if cmd_shaped else SHILL_BUY_RE.finditer(text)):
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
        names.append(n if n and not SAFE_NAME.search(n) else TXT["welcome_fallback_name"])
    text = TXT["welcome"].replace("{names}", ", ".join(dict.fromkeys(names)))
    if lw and lw.get("message_id"):
        act("deleteMessage", "replace_old_welcome", chat_id=CHAT_ID, message_id=lw["message_id"])
        with mod_state() as ms:
            ms["pending_deletes"] = [p for p in ms["pending_deletes"] if p["message_id"] != lw["message_id"]]
    res = send(text, "welcome")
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
                welcome(st, [u])
        return
    msg = upd.get("message") or upd.get("edited_message")
    if not msg:
        return
    chat = msg.get("chat", {})
    if chat.get("id") != CHAT_ID:
        if chat.get("type") == "private":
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
        if fresh:
            welcome(st, fresh, msg["message_id"])
        return
    if msg.get("left_chat_member") or msg.get("pinned_message"):
        return
    if phishing_screenshot_tg is not None:   # Dec 28 2026: Phishing Screenshot Checker (group): photo caption with /scamcheck or /sc, reply /scamcheck or /sc to a photo
        try:
            if phishing_screenshot_tg.handle_group(sys.modules[__name__], msg, edited="edited_message" in upd):
                record_recent(msg, is_privileged(msg), "command:screenshot_check")
                return
        except Exception as e:
            log("phishing_screenshot_error", error=redact(f"{type(e).__name__}: {e}"))
    priv = is_privileged(msg)
    outcome = None
    if not priv:
        outcome = moderate(msg)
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
    for p in due:
        act("deleteMessage", "auto_delete_expired", chat_id=CHAT_ID, message_id=p["message_id"])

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
