#!/usr/bin/env python3
"""Guided /tools buttons for the newer Costco Cat tools (Dec 29 2026, v2 after Kepler #2 review).

One small router so each new tool needs no extra bot.py hooks:
- /tools shows one button per public tool (no extra menu text).
- Tapping it opens a private chat (t.me/<bot>?start=<key>); the bot asks for the one thing it needs and the member's next
  message is answered by that tool. The pending prompt lives in dm_waiting.py, shared with Bag Watch, so the most recent
  prompt always gets the next message. /cancel drops it.
- /<command> <input> also works in the group and in DM.
Tool modules in TOOL_MODULES provide: KEY, COMMANDS, MENU_BUTTON, mode(), is_on(), prompt_text(), run(B, msg, rest, private),
redact_for_log(text) (None when the text isn't theirs), optional ACCEPTS_FILES.
"""
import importlib
import re
import sys
import time

import dm_waiting

SD_DIR = "/workspace/tools/same-dev"
if SD_DIR not in sys.path:
    sys.path.insert(0, SD_DIR)

BOT_USERNAME = "CostcopussycatCCAT_bot"
TOOL_MODULES = ("wallet_age_tg", "ape_check_tg", "import_list_tg", "holder_rank_tg", "hack_radar_tg", "freeze_check_tg", "kol_side_wallets_tg", "delist_board_tg", "defi_health_tg", "real_yield_tg", "is_it_down_tg", "after_sale_tg", "btc_quantum_tg", "stablecoin_supply_tg", "fear_greed_tg", "btc_fees_tg", "chain_activity_tg", "btc_etf_flows_tg", "eth_etf_flows_tg", "cooling_off_tg", "sol_etf_flows_tg", "market_overview_tg", "hype_etf_flows_tg", "zcash_etf_flows_tg", "wallet_health_tg", "mining_pools_tg", "btc_mempool_tg", "chain_tvl_tg", "stable_chains_tg", "tvl_trend_tg", "scam_message_tg", "position_size_tg", "before_send_tg", "coin_value_tg", "price_change_tg", "deposit_check_tg", "average_buy_tg", "profit_loss_tg", "buy_amount_tg", "lost_deposit_tg", "approval_help_tg", "slippage_check_tg", "remote_access_tg", "sim_swap_tg", "clipboard_swap_tg", "fake_app_tg", "romance_scam_tg", "task_scam_tg", "qr_scam_tg", "crypto_academy_tg", "token_scanner_tg", "my_holdings_tg", "buy_journal_tg", "address_book_tg", "price_targets_tg", "my_coins_tg", "portfolio_mix_tg", "dca_plan_tg", "rebalance_tg", "savings_goal_tg", "coin_convert_tg", "sell_journal_tg", "trade_plan_tg", "coin_compare_tg", "coin_notes_tg", "realized_gain_tg", "holder_tracker_tg", "copycat_rug_radar_tg", "scam_report_desk_tg", "onboarding_wizard_tg", "tx_explainer_tg", "wallet_pnl_tg", "first_buy_tg", "route_check_tg", "stress_test_tg", "security_checkup_tg", "momentum_board_tg", "daily_streak_tg", "peer_value_tg", "platform_check_tg", "caption_contest_tg", "token_page_trainer_tg", "rewards_check_tg", "crypto_tax_basics_tg")   # zcash_etf_flows_tg: Dec 30 2026 Zcash ETF Flows   # hype_etf_flows_tg: Dec 30 2026 Hyperliquid ETF Flows   # market_overview_tg: Dec 30 2026 Crypto Market Overview   # sol_etf_flows_tg: Dec 30 2026 Solana ETF Flows   # cooling_off_tg: Dec 30 2026 Cooling-Off Check   # eth_etf_flows_tg: Dec 30 2026 Ethereum ETF Flows   # btc_etf_flows_tg: Dec 29 2026 Bitcoin ETF Flows   # chain_activity_tg: Dec 29 2026 Chain Activity Board   # btc_fees_tg: Dec 29 2026 Bitcoin Fees & Difficulty   # fear_greed_tg: Dec 29 2026 Crypto Fear & Greed   # stablecoin_supply_tg: Dec 29 2026 Stablecoin Supply Watch   # btc_quantum_tg: Dec 29 2026 Bitcoin Public Key Exposure   # after_sale_tg: Dec 29 2026 After-the-Sale Check   # is_it_down_tg: Dec 29 2026 Is It Down   # real_yield_tg: Dec 29 2026 Real Yield Check   # defi_health_tg: Dec 29 2026 DeFi Protocol Health   # hack_radar_tg: Dec 29 2026 Hacks Radar   # holder_rank_tg: Dec 29 2026 Holder Rank Flex Card
WAIT_SECONDS = 600
RETRY_IMPORT_SECONDS = 60
# P7-L3: commands of each guided module, so a command whose module failed to load can still be recognised.
KNOWN_COMMANDS = {
    "crypto_tax_basics_tg": ("cryptotax", "taxbasics"),   # Dec 30 2026: Crypto Tax Basics
    "rewards_check_tg": ("rewards", "costrewards", "rewardscheck", "rewardsline"),   # Dec 30 2026: $COST Rewards Check
    "token_page_trainer_tg": ("tokenpage", "pagetrainer"),   # Dec 30 2026: Token Page Trainer
    "caption_contest_tg": ("caption", "captions", "catcaptions", "captionboard", "captionprompt", "captionreview"),   # Dec 30 2026: Cat Caption Contest
    "platform_check_tg": ("platformcheck", "legitcheck"),   # Dec 30 2026: Is This Platform Legit?
    "peer_value_tg": ("peervalue", "fairvalue"),   # Dec 30 2026: Peer Value Check
    "daily_streak_tg": ("streak", "dailycat", "streakboard"),   # Dec 30 2026: Daily Cat Streak
    "momentum_board_tg": ("momentum", "hotboard"),   # Dec 30 2026: Solana Momentum Board + $CCAT Pool Pulse
    "security_checkup_tg": ("checkup", "securitycheckup"),   # Dec 30 2026: Security Checkup
    "stress_test_tg": ("stresstest", "whatif"),   # Dec 30 2026: Portfolio Stress Test
    "route_check_tg": ("routecheck", "swaproute"),   # Dec 30 2026: Safe Swap Route Checker
    "first_buy_tg": ("firstbuy", "buyccat"),   # Dec 30 2026: Safe First Buy of $CCAT
    "wallet_pnl_tg": ("walletpnl", "walletprofit"),   # Dec 30 2026: Wallet Profit & Loss Tracker
    "tx_explainer_tg": ("explaintx", "txexplain"),   # Dec 30 2026: Transaction Explainer
    "onboarding_wizard_tg": ("newhere", "onboard"),   # Dec 30 2026: New Member Onboarding Wizard
    "scam_report_desk_tg": ("scamdesk", "reportscam", "isitscam", "scamqueue"),   # Dec 30 2026: Scam Report Desk
    "holder_tracker_tg": ("holders", "bigbuys", "holdertracker"),   # Dec 30 2026: $CCAT Holder & Big-Buy Tracker (admins only)
    "copycat_rug_radar_tg": ("radar", "rugradar"),   # Dec 30 2026: Copycat & Rug Radar (admins only)
    "token_scanner_tg": ("safescan", "tokenscan"),   # Dec 30 2026: Token Safety Scanner
    "wallet_age_tg": ("walletage", "whofunded"), "ape_check_tg": ("apecheck",), "import_list_tg": ("importlist", "cielo"),
    "holder_rank_tg": ("holderrank", "myrank"), "hack_radar_tg": ("hackradar", "hacks"),
    "freeze_check_tg": ("freeze", "freezecheck"), "kol_side_wallets_tg": ("sidewallets", "kolwallets", "sidewallets_all"),
    "delist_board_tg": ("delistboard", "delistings"), "defi_health_tg": ("protocolhealth", "defihealth"),
    "real_yield_tg": ("realyield",),
    "is_it_down_tg": ("isitdown",),
    "after_sale_tg": ("aftersale",),
    "btc_quantum_tg": ("btcquantum",),
    "stablecoin_supply_tg": ("stablesupply",),
    "fear_greed_tg": ("feargreed",),
    "btc_fees_tg": ("btcfees",),
    "chain_activity_tg": ("chainactivity",),
    "btc_etf_flows_tg": ("etfflows",),
    "eth_etf_flows_tg": ("etheflows",),
    "cooling_off_tg": ("coolingoff",),
    "sol_etf_flows_tg": ("soleflows",),
    "market_overview_tg": ("marketoverview",),
    "hype_etf_flows_tg": ("hypflows",),
    "wallet_health_tg": ("walletcheck",),
    "zcash_etf_flows_tg": ("zecflows",),
    "mining_pools_tg": ("miningpools",),
    "btc_mempool_tg": ("btcmempool",),
    "chain_tvl_tg": ("chaintvl",),
    "stable_chains_tg": ("stablechains",),
    "tvl_trend_tg": ("tvltrend",),
    "scam_message_tg": ("scammsg",),
    "position_size_tg": ("positionsize",),
    "before_send_tg": ("beforesend",),
    "coin_value_tg": ("coinvalue",),
    "price_change_tg": ("pricechange",),
    "deposit_check_tg": ("depositcheck",),
    "average_buy_tg": ("averagebuy",),
    "profit_loss_tg": ("profitloss",),
    "buy_amount_tg": ("buyamount",),
    "lost_deposit_tg": ("lostdeposit",),
    "approval_help_tg": ("approvalhelp",),
    "slippage_check_tg": ("slippagecalc",),
    "remote_access_tg": ("remoteaccess",),
    "sim_swap_tg": ("simswap",),
    "clipboard_swap_tg": ("clipboard",),
    "fake_app_tg": ("fakeapp",),
    "romance_scam_tg": ("romancescam",),
    "task_scam_tg": ("taskscam",),
    "qr_scam_tg": ("qrscam",),
    "my_holdings_tg": ("myholdings",),
    "buy_journal_tg": ("buyjournal",),
    "address_book_tg": ("addressbook",),
    "price_targets_tg": ("pricetarget",),
    "my_coins_tg": ("mycoins",),
    "portfolio_mix_tg": ("portfoliomix",),
    "dca_plan_tg": ("dcaplan",),
    "rebalance_tg": ("rebalance",),
    "savings_goal_tg": ("savingsgoal",),
    "coin_convert_tg": ("coinconvert",),
    "sell_journal_tg": ("selljournal",),
    "trade_plan_tg": ("tradeplan",),
    "coin_compare_tg": ("coincompare",),
    "coin_notes_tg": ("coinnotes",),
    "realized_gain_tg": ("realizedgain",),
    "crypto_academy_tg": ("cryptoacademy", "safetycourse"),
}
_mods = {}
_failed = {}
_CMD_RE = re.compile(r"^/([a-zA-Z_]+)(?:@(\w+))?(?![A-Za-z0-9_])(.*)$", re.S)


def _log(B, action, **kw):
    try:
        B.log(action, **kw)
    except Exception:  # noqa: BLE001
        sys.stderr.write("guided_tools: %s\n" % action)


def tools():
    now = time.monotonic()
    out = []
    for name in TOOL_MODULES:
        if name in _mods:
            out.append(_mods[name])
            continue
        if now - _failed.get(name, -1e9) < RETRY_IMPORT_SECONDS:
            continue
        try:
            _mods[name] = importlib.import_module(name)
            out.append(_mods[name])
        except Exception as e:  # noqa: BLE001 - one broken tool must never stop the others or the bot
            _failed[name] = now
            sys.stderr.write("guided_tools: %s failed to load: %s\n" % (name, type(e).__name__))
    return out


def _mode(t):
    """'off' | 'admins' | 'public'. Anything else (a typo in config) counts as off."""
    try:
        m = str(t.mode()).lower()
    except Exception:  # noqa: BLE001
        return "off"
    return m if m in ("admins", "public") else "off"


def _public(t):
    return _mode(t) == "public"


def _allowed(t, B, msg):
    m = _mode(t)
    if m == "public":
        return True
    if m == "admins":
        try:
            return bool(B.is_privileged(msg))
        except Exception:  # noqa: BLE001
            return False
    return False


def deep_link(key):
    return "https://t.me/%s?start=%s" % (BOT_USERNAME, key)


def menu_rows():
    return [[dict(t.MENU_BUTTON)] for t in tools() if _public(t)]


def _by_cmd(cmd):
    for t in tools():
        if cmd in t.COMMANDS and _mode(t) != "off":
            return t
    return None


def _by_key(key):
    for t in tools():
        if key == t.KEY:
            return t
    return None


def handles(cmd):
    return _by_cmd(cmd) is not None


# Explorer links accepted as a tool's single input: exact host -> allowed path prefixes, followed by ONE address.
EXPLORERS = {
    "solscan.io": (("account",), ("token",)),
    "explorer.solana.com": (("address",),),
    "solana.fm": (("address",),),
    "dexscreener.com": (("solana",),),
    "birdeye.so": (("token",),),
    "pump.fun": (("coin",),),
    "gmgn.ai": (("sol", "token"), ("sol", "address")),
}
_QUERY_OK = ("", "cluster=mainnet", "cluster=mainnet-beta", "chain=solana")


_B58_RE = re.compile(r"[1-9A-HJ-NP-Za-km-z]{32,44}")   # raw ASCII Base58 only (review #7)
_ARG_RE = re.compile(r"[ \t]+(\S+)[ \t]*")               # whitespace, then exactly one token


def _is_address(tok):
    if not isinstance(tok, str) or not _B58_RE.fullmatch(tok):
        return False
    try:
        from samedev.addresses import is_solana_address
        return bool(is_solana_address(tok))
    except Exception:  # noqa: BLE001
        return False


def _explorer_res():
    out = []
    q = "|".join(re.escape(x) for x in _QUERY_OK if x)
    for host, prefixes in EXPLORERS.items():
        for pre in prefixes:
            out.append(re.compile(r"https://(?:www\.)?%s/%s/([1-9A-HJ-NP-Za-km-z]{32,44})/?(?:\?(?:%s))?" % (
                re.escape(host), "/".join(re.escape(p) for p in pre), q)))
    return out


_EXPLORER_RES = _explorer_res()


_EVM_ARG_RE = re.compile(r"[ \t]+(?:(0x[0-9a-fA-F]{40})|https://(?:www\.)?(?:etherscan\.io|basescan\.org)/address/(0x[0-9a-fA-F]{40})/?(?:#[A-Za-z0-9_-]*)?)[ \t]*")   # Freeze L3: #fragment allowed, same as classify()


def evm_input_ok(rest):
    """True only for exactly one 0x address (40 hex) or one exact Etherscan / Basescan address link."""
    rest = _ascii_dots(rest)
    m = _EVM_ARG_RE.fullmatch(rest)
    return bool(m) and rest.isascii()


# P5-H1: one plain https link on an official explorer host (Etherscan / Basescan), any path. Used only right after a
# /freeze or /freezecheck command, so the tool can answer politely (e.g. "that's a transaction link") instead of the
# member being moderated for a dex/explorer link. Lookalike hosts, http, userinfo, ports and extra text do not match.
_EVM_EXPLORER_LINK_RE = re.compile(
    r"[ 	]+https://(?:www\.)?(?:etherscan\.io|basescan\.org)(?:/[A-Za-z0-9_\-./~%]*)?(?:\?[A-Za-z0-9_\-./~%=&+]*)?(?:#[A-Za-z0-9_\-]*)?[ 	]*",
    re.I)

# Other guided tools (Solana): one plain https link on an official Solana explorer host, any path (e.g. /tx/<signature>).
_SOL_EXPLORER_LINK_RE = re.compile(
    r"[ 	]+https://(?:www\.)?(?:solscan\.io|explorer\.solana\.com|solana\.fm)(?:/[A-Za-z0-9_\-./~%]*)?(?:\?[A-Za-z0-9_\-./~%=&+]*)?(?:#[A-Za-z0-9_\-]*)?[ 	]*")



# P6-M1 follow-up: browsers read U+FF0E, U+3002 and U+FF61 as dots, so an official explorer link typed with one of them
# opens the official explorer. Map only those three characters to "." before the checks below; any other non-ASCII
# character is left alone and still fails the isascii() check, so lookalikes stay moderated.
_UNICODE_DOT_MAP = {0xFF0E: ".", 0x3002: ".", 0xFF61: "."}


def _ascii_dots(rest):
    return str(rest or "").translate(_UNICODE_DOT_MAP)

def evm_explorer_link_ok(rest):
    rest = _ascii_dots(rest)
    return bool(_EVM_EXPLORER_LINK_RE.fullmatch(rest)) and rest.isascii()


def sol_explorer_link_ok(rest):
    rest = _ascii_dots(rest)
    return bool(_SOL_EXPLORER_LINK_RE.fullmatch(rest)) and rest.isascii()


def single_input_ok(rest):
    """True only for exactly one public Solana address, or one https explorer link (exact host + path) to one.
    review #7: canonical forms only: raw ASCII Base58, no userinfo / port / empty query or fragment / doubled
    slashes, at most one trailing slash, and whitespace between the command and its argument."""
    m = _ARG_RE.fullmatch(str(rest or ""))
    if not m:
        return False
    tok = m.group(1)
    if not tok.isascii():
        return False
    if _is_address(tok):
        return True
    for rx in _EXPLORER_RES:
        mm = rx.fullmatch(tok)
        if mm and _is_address(mm.group(1)):
            return True
    return False


def unloaded_command(msg):
    """P7-L3: the guided command in this plain group message if its module is currently failing to load, else None."""
    text = msg.get("text")
    if not text or not text.startswith("/"):
        return None
    # P8-L4: only a plain message with one legitimate-looking input (one address or one official explorer link).
    # Channel forwards, hidden links, buttons, captions, edits, invites and extra text keep normal penalties.
    if msg.get("edit_date") or msg.get("reply_markup") or msg.get("caption") or msg.get("sender_chat") or msg.get("is_automatic_forward"):
        return None
    if any(e.get("type") in ("text_link", "text_mention") for e in (msg.get("entities") or []) if isinstance(e, dict)):
        return None
    m = _CMD_RE.match(text.strip())
    if not m or (m.group(2) and m.group(2).lower() != BOT_USERNAME.lower()):
        return None
    rest = m.group(3) or ""
    if not (single_input_ok(rest) or sol_explorer_link_ok(rest) or evm_input_ok(rest) or evm_explorer_link_ok(rest)):
        return None
    cmd = m.group(1).lower()
    for name, cmds in KNOWN_COMMANDS.items():
        if cmd in cmds and name not in _mods:
            return cmd
    return None


def defi_blocked_link(B, msg, bad):
    """DH-H1: True when a plain /protocolhealth or /defihealth message carries a drainer link, an invite link or an
    other-group link. Those blocks always apply, even when the input would otherwise be exempt."""
    text = msg.get("text") or ""
    m = _CMD_RE.match(text.strip())
    if not m or m.group(1).lower() not in KNOWN_COMMANDS.get("defi_health_tg", ()):
        return False
    try:
        if B.INVITE_RE.search(text) or any(B.INVITE_RE.search(u) for u in bad):
            return True
        for u in bad:
            host, path, _ = B.norm_url(u)
            if B.DRAINER_KW.search(host + path) or B.host_in(host, path, B.CFG["other_group_hosts"]):
                return True
    except Exception:  # noqa: BLE001 - fail closed: treat as blocked
        return True
    return False


def moderation_exempt(B, msg):
    """Skip link moderation ONLY for a plain-text group command of a tool that allows it, from a member allowed to
    use that tool, followed by exactly one address or one validated explorer link. Captions, edits, hidden links
    (text_link entities), inline buttons and anything else stay moderated."""
    text = msg.get("text")
    if not text or msg.get("edit_date") or msg.get("reply_markup") or msg.get("caption"):
        return False
    if any(e.get("type") in ("text_link", "text_mention") for e in (msg.get("entities") or []) if isinstance(e, dict)):
        return False
    m = _CMD_RE.match(text.strip())
    if not m or (m.group(2) and m.group(2).lower() != BOT_USERNAME.lower()):
        return False
    t = _by_cmd(m.group(1).lower())
    # Dec 30 2026 (batch 1 review HIGH 2): /scammsg is private-chat only. A plain group /scammsg from someone allowed
    # to use it is not moderated (which could ban them for pasted scam wording); the tool deletes that message and
    # replies only with a button to the private chat. Hidden links, captions and edits stay moderated.
    if (t is not None and getattr(t, "KEY", "") == "scammsg" and m.group(1).lower() in t.COMMANDS
            and not msg.get("sender_chat") and not msg.get("is_automatic_forward")
            # Fix check L2: a member who FORWARDS a plain /scammsg is also exempt (the tool deletes it and sends the
            # private-chat button) instead of being banned. Channel posts (sender_chat / automatic forwards),
            # hidden links, captions and edits stay moderated.
            and _allowed(t, B, msg)):
        return True
    # KEP-553 fresh review medium 2: /addressbook is private-chat only. A plain group /addressbook from someone
    # allowed to use it is not caught by address moderation (a warning or strike for the pasted wallet address);
    # the tool deletes that message and replies only with a button to the private chat. Hidden links, captions,
    # edits and channel posts stay moderated.
    if (t is not None and getattr(t, "KEY", "") == "addressbook" and m.group(1).lower() in t.COMMANDS
            and not msg.get("sender_chat") and not msg.get("is_automatic_forward")
            and _allowed(t, B, msg)):
        return True
    t = _by_cmd(m.group(1).lower())
    if t is not None and hasattr(t, "mod_input_ok"):
        # DeFi Protocol Health: one protocol name, DefiLlama protocol link, public address or explorer address link.
        # Also while admins-only, so a member trying it is not warned or banned for a normal input; the command itself
        # still answers admins only.
        return bool(t.mod_input_ok(m.group(3)))
    if t is None or not getattr(t, "MOD_EXEMPT", False) or not _allowed(t, B, msg):
        return False
    if getattr(t, "EVM_INPUT", False):   # Stablecoin Freeze Check: exactly one 0x address or Etherscan/Basescan address link
        # P5-H1: or exactly one official Etherscan/Basescan link of any kind (tx, token, ...), which the tool answers politely
        return evm_input_ok(m.group(3)) or evm_explorer_link_ok(m.group(3))
    # Same for the Solana tools: exactly one official Solana explorer link of any kind (e.g. a /tx/ link)
    return single_input_ok(m.group(3)) or sol_explorer_link_ok(m.group(3))


def _prefix_tool(data):
    """Dec 30 2026 (Crypto Safety Academy): a tool with CALLBACK_PREFIX + on_callback owns its own in-chat buttons."""
    for t in tools():
        pre = getattr(t, "CALLBACK_PREFIX", None)
        if pre and data.startswith(pre) and hasattr(t, "on_callback"):
            return t
    return None


def owns_callback(data):
    data = str(data or "")
    return any(data == t.KEY + ":open" for t in tools()) or _prefix_tool(data) is not None


def _secret(text):
    if not text:
        return False
    try:
        from samedev import secret_guard
        return bool(secret_guard.is_secret(str(text)[:20000])) or len(str(text)) > 20000
    except Exception:  # noqa: BLE001 - fail closed on long word lists / key-like blobs
        return len(str(text).split()) >= 12 or len(str(text)) >= 64


def _delete(B, msg, why):
    try:
        if getattr(B, "DRY_RUN", False):
            _log(B, "WOULD_deleteMessage", why=why, message_id=msg.get("message_id"))
            return
        res = B.act("deleteMessage", why, chat_id=(msg.get("chat") or {}).get("id"), message_id=int(msg.get("message_id")))
        if not (res and res.get("ok")):
            _log(B, "guided_delete_failed", why=why)
    except Exception:  # noqa: BLE001
        _log(B, "guided_delete_failed", why=why)


SECRET_TEXT = ("\U0001F6D1 STOP. That looks like a seed phrase or private key. I deleted it if I could. Never share it with "  # noqa: S105  # nosec B105 - user warning text, not a password
               "anyone, not even a bot. If you pasted it anywhere online, move your funds to a new wallet.")


def on_menu_callback(B, cb):
    """Button tap: open the private chat with /start <key> (which asks for the input). Fallback: post a one-tap link
    in the same chat the button was in."""
    data = str(cb.get("data") or "")
    pt = _prefix_tool(data) if not any(data == x.KEY + ":open" for x in tools()) else None
    if pt is not None:   # the tool checks its own mode and answers the tap
        return pt.on_callback(B, cb)
    t = next((x for x in tools() if data == x.KEY + ":open"), None)
    if t is not None and getattr(t, "KEY", "") == "holdertrack" and hasattr(t, "on_menu_open") and _mode(t) != "off":
        return t.on_menu_open(B, cb)   # KEP-607b: everyone can tap it; the tracker decides board vs unlock prompt
    if t is None or not _allowed(t, B, {"from": cb.get("from") or {}}):
        try:
            B.act("answerCallbackQuery", "guided_menu_off", callback_query_id=cb.get("id"), text="This tool is off right now.")
        except Exception:  # noqa: BLE001
            sys.stderr.write("guided_tools: could not answer tap\n")
        return True
    link = deep_link(t.KEY)
    answered = False
    try:
        res = B.act("answerCallbackQuery", "guided_menu_open:" + t.KEY, callback_query_id=cb.get("id"), url=link)
        answered = bool(res and res.get("ok"))
    except Exception:  # noqa: BLE001
        answered = False
    if not answered:
        try:
            B.act("answerCallbackQuery", "guided_menu_ack:" + t.KEY, callback_query_id=cb.get("id"),
                  text="Tap the link to open it in a private chat")
        except Exception:  # noqa: BLE001
            sys.stderr.write("guided_tools: could not answer tap\n")
        msg = cb.get("message") or {}
        chat_id = (msg.get("chat") or {}).get("id")
        markup = {"inline_keyboard": [[{"text": t.MENU_BUTTON["text"], "url": link}]]}
        B.send("Tap below to open it in a private chat with me. Never share your seed phrase.",
               "command:/%s:menu" % t.COMMANDS[0], reply_to=msg.get("message_id"),
               thread=B.msg_thread(msg) if msg else None, chat_id=chat_id, reply_markup=markup)
    return True


def _holder_guest_ok(t, B, msg, rest, private):
    """KEP-607 (Dec 30 2026): verified $CCAT holders may reach the admins-only Holder & Big-Buy Tracker; in a private
    chat a non-admin may also send /holders <public wallet> to verify. The tracker itself checks and answers."""
    if getattr(t, "KEY", "") != "holdertrack" or not hasattr(t, "guest_allowed"):
        return False
    try:
        return bool(t.guest_allowed(B, msg, rest, private))
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("guided_tools: holder tracker guest check failed: %s\n" % type(e).__name__)
        return False


def on_command(B, st, msg, cmd, rest):
    """Group command. Returns False when the tool is off or admins-only for a non-admin (the bot treats it as unknown)."""
    t = _by_cmd(cmd)
    if t is None or not (_allowed(t, B, msg) or _holder_guest_ok(t, B, msg, rest, False)):
        # DH-M3: a non-admin pasting a secret after /protocolhealth or /defihealth (admins-only) still gets it deleted.
        # Same for /realyield (Real Yield Check, Dec 29 2026).
        if (t is not None and getattr(t, "KEY", "") in ("cryptotax", "rewards", "tokenpage", "captions", "platformcheck", "streak", "holdertrack", "checkup", "protocolhealth", "walletpnl", "firstbuy", "stresstest", "routecheck", "radar", "explaintx", "newhere", "scamdesk", "safescan", "realyield", "isitdown", "aftersale", "btcquantum", "stablesupply", "feargreed", "btcfees", "chainactivity", "etfflows", "etheflows", "coolingoff", "soleflows", "marketoverview", "hypflows", "zecflows", "walletcheck", "miningpools", "btcmempool", "chaintvl", "stablechains", "tvltrend", "scammsg", "positionsize", "beforesend", "coinvalue", "pricechange", "depositcheck", "averagebuy", "profitloss", "buyamount", "lostdeposit", "approvalhelp", "slippagecalc", "remoteaccess", "simswap", "clipboard", "fakeapp", "romancescam", "taskscam", "qrscam", "cryptoacademy", "myholdings", "buyjournal", "addressbook", "pricetarget", "mycoins", "portfoliomix", "dcaplan", "rebalance", "savingsgoal", "coinconvert", "selljournal", "tradeplan", "coincompare", "coinnotes", "realizedgain") and rest and _mode(t) in ("admins", "public")
                and hasattr(t, "_pasted_secret") and t._pasted_secret(rest)):
            return t.run_secret_refusal(B, msg, False) if hasattr(t, "run_secret_refusal") else False
        return False
    return t.run(B, msg, rest, False)


def _bag_watch(B=None):
    bw = getattr(B, "bag_watch_tg", None) if B is not None else None
    if bw is not None:
        return bw
    try:
        import bag_watch_tg
        return bag_watch_tg
    except Exception:  # noqa: BLE001 - Bag Watch not installed
        return None


def end_prompts(B, uid):
    """review #1/#4/#6: the ONE place a DM prompt ends or is replaced. Clears the guided prompt and Bag Watch's saved
    prompt (memory + database, so it also works after a restart). Returns (had_a_prompt, cleared_ok)."""
    had = dm_waiting.current(uid) is not None
    dm_waiting.clear(uid)
    try:   # A2 (Personal Alerts review, Dec 30 2026): a newer prompt or /cancel also ends an alerts "Add a coin" prompt
        import personal_alerts_tg
        if personal_alerts_tg.clear_add_prompt(uid):
            had = True
    except Exception:  # noqa: BLE001 - Personal Alerts not installed
        pass
    bw = _bag_watch(B)
    if bw is None or not hasattr(bw, "clear_awaiting"):
        return had, True
    try:
        st = bw.user_state(uid) if hasattr(bw, "user_state") else None
        if st and (st.get("awaiting_until") or 0) > bw.CLOCK():
            had = True
        bw.clear_awaiting(uid)
        return had, True
    except Exception as e:  # noqa: BLE001
        _log(B, "guided_bagwatch_clear_failed", error=type(e).__name__)
        return had, False


def _prompt(B, msg, t, uid, why):
    chat_id = (msg.get("chat") or {}).get("id")
    _had, ok = end_prompts(B, uid)   # a newer prompt replaces Bag Watch's saved one
    if not ok:   # review #6: never leave two tools waiting for the same reply
        B.send("\u26A0\uFE0F Something went wrong opening that tool. Please try again in a minute.", why + ":error", chat_id=chat_id)
        return
    dm_waiting.set_waiting(uid, t.KEY, WAIT_SECONDS)
    if hasattr(t, "note_prompt"):   # KOL L1
        try:
            t.note_prompt(uid, why)
        except Exception as e:  # noqa: BLE001
            _log(B, "guided_note_prompt_failed", error=type(e).__name__)
    B.send(t.prompt_text() + "\n\n(/cancel to stop)", why, chat_id=chat_id)


def _run(B, msg, t, rest, uid):
    """Run a tool for this DM request; a consumed prompt can be restored only during this call (review #5/#11/#12)."""
    try:
        return t.run(B, msg, rest, True)
    finally:
        dm_waiting.end_take(uid)


def handle_private(B, msg):
    """DM handler (runs before Bag Watch). Returns True if a guided tool answered."""
    if (msg.get("chat") or {}).get("type") != "private":
        return False
    frm = msg.get("from") or {}
    uid = frm.get("id") or 0
    if not uid or frm.get("is_bot"):
        return False
    text = (msg.get("text") or msg.get("caption") or "").strip()
    doc = msg.get("document")
    m = _CMD_RE.match(text) if text.startswith("/") else None
    if m:
        if m.group(2) and m.group(2).lower() != BOT_USERNAME.lower():
            return False
        cmd, rest = m.group(1).lower(), (m.group(3) or "").strip()
        dm_waiting.end_take(uid)   # a direct command never restores an older consumed prompt
        bw = _bag_watch(B)
        bw_cmds = tuple(getattr(bw, "COMMANDS", ()) or ())
        if cmd == "start":
            t = _by_key(rest) if rest else None
            if (t is not None and getattr(t, "KEY", "") == "holdertrack" and hasattr(t, "on_start")
                    and _mode(t) != "off" and not _allowed(t, B, msg)):
                end_prompts(B, uid)   # KEP-607b: deep link from the /tools button, non-admin
                return t.on_start(B, msg)
            if t is None or not _allowed(t, B, msg):
                if rest.split()[:1] != ["bagwatch"]:
                    end_prompts(B, uid)   # plain or other /start ends every pending prompt (review #4)
                else:
                    dm_waiting.clear(uid)
                return False
            if getattr(t, "RUN_ON_OPEN", False):   # Hacks Radar: the button shows the result straight away
                end_prompts(B, uid)
                _run(B, msg, t, "", uid)
                return True
            _prompt(B, msg, t, uid, "private:/start:" + t.KEY)
            return True
        if cmd == "cancel":
            bw0 = _bag_watch(B)
            setup_cancelled = False
            if bw0 is not None and hasattr(bw0, "cancel_setup"):   # Bag Watch review N1: /cancel stops a running setup
                try:
                    setup_cancelled = bool(bw0.cancel_setup(uid))
                except Exception as e:  # noqa: BLE001
                    _log(B, "guided_bagwatch_cancel_failed", error=type(e).__name__)
                    ok_setup = False
                else:
                    ok_setup = True
            else:
                ok_setup = True
            had, ok = end_prompts(B, uid)   # review #1: also Bag Watch's saved prompt, also after a restart
            ok = ok and ok_setup   # pass-2 review P2-N2: a failed setup cancel is not reported as success
            had = had or setup_cancelled   # a running setup with no open prompt still gets a reply
            if not had:
                if not ok:
                    B.send("\u26A0\uFE0F I couldn't fully cancel that. Please try /cancel again in a minute.",
                           "private:/cancel:error", chat_id=(msg.get("chat") or {}).get("id"))
                    return True
                return False
            if not ok:   # review N2: don't claim success if Bag Watch's saved prompt could not be cleared
                B.send("\u26A0\uFE0F I couldn't fully cancel that. Please try /cancel again in a minute.", "private:/cancel:error",
                       chat_id=(msg.get("chat") or {}).get("id"))
                return True
            B.send("\u2705 Cancelled. Tap a tool on /tools any time.", "private:/cancel", chat_id=(msg.get("chat") or {}).get("id"))
            return True
        if cmd in bw_cmds:
            dm_waiting.clear(uid)   # Bag Watch's own commands manage Bag Watch's prompt themselves
            return False
        end_prompts(B, uid)   # review #4: any other command ends every pending prompt
        t = _by_cmd(cmd)
        if t is None or not (_allowed(t, B, msg) or _holder_guest_ok(t, B, msg, rest, True)):
            return False
        if not rest and not (doc and getattr(t, "ACCEPTS_FILES", False)) and not getattr(t, "RUN_ON_OPEN", False):
            _prompt(B, msg, t, uid, "private:/%s" % cmd)
            return True
        _run(B, msg, t, rest, uid)
        return True
    key = dm_waiting.current(uid)
    t = _by_key(key) if key else None
    if t is None:
        return False   # not waiting, or waiting for another tool (Bag Watch)
    if msg.get("photo") or (doc and not getattr(t, "ACCEPTS_FILES", False)) or msg.get("sticker"):
        if _secret(text):
            dm_waiting.clear(uid)
            _delete(B, msg, "guided_secret_caption")
            B.send(SECRET_TEXT, "private:guided:secret", chat_id=(msg.get("chat") or {}).get("id"))
            return True
        return False   # photos and other files go to later handlers (e.g. the phishing checker); expiry unchanged
    if not _allowed(t, B, msg):
        dm_waiting.clear(uid)
        if doc:   # review #3: a file sent after the tool was switched off is not read; say so
            B.send("\u23F8\uFE0F That tool is switched off right now, so I didn't read your file. Never send a key file.",
                   "private:guided:off_file", chat_id=(msg.get("chat") or {}).get("id"))
            return True
        if _secret(text):
            _delete(B, msg, "guided_secret_tool_off")
            B.send(SECRET_TEXT, "private:guided:secret", chat_id=(msg.get("chat") or {}).get("id"))
            return True
        return False
    if not text and not doc:
        return False
    if not dm_waiting.take(uid, t.KEY):
        return False
    _run(B, msg, t, text, uid)
    return True


def redact_for_log(text):
    s = str(text or "")
    for t in tools():
        try:
            r = t.redact_for_log(s)
        except Exception as e:  # noqa: BLE001
            sys.stderr.write("guided_tools: %s redaction failed: %s\n" % (getattr(t, "KEY", "?"), type(e).__name__))
            r = None
        if r is not None and r != s:
            return r
    m = _CMD_RE.match(s.strip())
    if m and any(m.group(1).lower() in t.COMMANDS for t in tools()) and _secret(m.group(3) or ""):
        return "/" + m.group(1) + " [redacted potential secret]"
    return None
