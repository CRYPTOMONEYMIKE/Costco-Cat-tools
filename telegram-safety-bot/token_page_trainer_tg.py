#!/usr/bin/env python3
"""/tokenpage (alias /pagetrainer) Token Page Trainer for the Costco Cat ($CCAT) group bot (Dec 30 2026).

Beginners open DexScreener, Solscan or a Phantom swap screen and see a wall of numbers. This trainer teaches them to
read those screens, one annotated mockup at a time, in a private chat with the bot:
- Module 1 "DEX chart page" (DexScreener / GeckoTerminal / Birdeye): pair vs token address, price in USD vs the quote
  token, liquidity, market cap vs FDV, the 5M/1H/6H/24H tabs, buys / sells / makers, pool age, paid boosts and badges.
- Module 2 "Solscan token page": the mint address, supply and decimals, mint and freeze authority, Token-2022
  extensions, the holders tab (pool vaults, burn, team wallets) and metadata update authority.
- Module 3 "Phantom swap screen": You pay / You receive, checking which token it really is, price impact vs slippage,
  minimum received, fees, and the warnings Phantom shows before you confirm.
- Module 4 "Practice on the live $CCAT pool": an annotated card filled with live $CCAT numbers (reuses the Safe First
  Buy market data: GeckoTerminal, EmberCurve and Jupiter, cached; falls back to a clearly labelled example), then a
  "spot the official contract address" drill against lookalike addresses.
Every step ends with a one-tap A/B/C check with instant feedback; each module ends with a score and a badge line.

Stateless and private: the module, step and running score travel only in the member's own button data; nothing is
saved and logs hold only module names and scores. In a group, /tokenpage replies with one button that opens the private
chat (per-user and per-chat cooldown, the button deletes itself). No network calls except module 4's cached market read.
Seed phrases and private keys pasted after the command are refused (bip39_ratio.pasted_secret = dm_secret_guard +
BIP39 ratio, then guided_tools._secret), deleted when possible and never echoed or logged.
Moderation: never exempts anything from moderation (mod_input_ok is always False).
Config: config.json -> "token_page_trainer": {"mode": "off|admins|public", "group_user_cooldown_seconds": 60,
"group_chat_cooldown_seconds": 60, "group_delete_seconds": 120, "live": true}. Edit live, no restart.
"""
import datetime
import hashlib
import json
import math
import os
import re
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = "tokenpage"
COMMANDS = ("tokenpage", "pagetrainer")
CALLBACK_PREFIX = "tpage:"
CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "group_user_cooldown_seconds": 60, "group_chat_cooldown_seconds": 60,
            "group_delete_seconds": 120, "live": True}
MOD_EXEMPT = False
RUN_ON_OPEN = True
BOT_USERNAME = "CostcopussycatCCAT_bot"
ICON = "\U0001F9ED"
NAME = "Token Page Trainer"
MENU_BUTTON = {"text": ICON + " Token Page Trainer", "callback_data": KEY + ":open"}
FOOTER = "Education only. NFA, DYOR. Not affiliated with Costco Wholesale. Screens change; the ideas don't."
TAP_GAP_SECONDS = 0.6
LETTERS = "ABC"
B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
SUPPLY = 1_000_000_000   # $CCAT total supply, mint and freeze authority none (checked on-chain, see onboarding_wizard_tg)
FALLBACK_CA = "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH"
VERIFIED_CA = FALLBACK_CA       # M2: the supply / authority claims were checked on-chain for this mint only
MARKET_DEADLINE_SECONDS = 4.0   # M5: overall time limit for the live market read
STALE_SECONDS = 600.0           # M7: market data older than this is labelled stale
NEGATIVE_CACHE_SECONDS = 20.0   # M7: a cached total outage is retried after this
C = ["\u2460", "\u2461", "\u2462", "\u2463", "\u2464", "\u2465", "\u2466", "\u2467"]   # circled 1..8

# Each step: title, mock (screen mockup lines with circled callouts), notes (one per callout), q, opts (3), ans, why.
MODULES = {
    "dex": {"icon": "\U0001F4C8", "title": "Read a DEX chart page", "sub": "DexScreener, GeckoTerminal, Birdeye",
            "steps": [
        {"t": "The header: which pair is this?",
         "mock": ["\u2460 MEOW / SOL  \u00B7  Raydium  \u00B7  Solana",
                  "\u2461 Pair: 8xQ3...Lp9v      \u2462 Token (CA): Mw7r...pump"],
         "notes": ["The pair name: the coin (MEOW) priced in the coin it trades against (SOL, USDC, COST...). Anyone can "
                   "name a coin MEOW, so the name proves nothing.",
                   "The PAIR address is the pool, not the coin. Never paste it into a wallet to buy.",
                   "The TOKEN address (contract address / CA / mint) is the coin itself. This is the one you compare "
                   "with the official CA."],
         "q": "You want to check you have the real coin. Which address do you compare with the official CA?",
         "opts": ["The pair address", "The token address (CA / mint)", "The DEX name"], "ans": 1,
         "why": "The token address is the coin. The pair address is just one pool where it trades, and a coin can have many pools."},
        {"t": "Price: USD vs the quote token",
         "mock": ["\u2460 PRICE USD  $0.0004213", "\u2461 PRICE  0.000002 SOL"],
         "notes": ["The price in dollars, worked out from the pool.",
                   "The same price in the quote token. If SOL drops 10%, a coin priced in SOL drops in dollars too, even "
                   "if nobody sold it."],
         "q": "MEOW is flat in SOL today, but SOL fell 8%. What happened to MEOW's dollar price?",
         "opts": ["It stayed the same", "It went up 8%", "It fell about 8%"], "ans": 2,
         "why": "Price in USD = price in SOL x SOL's dollar price. When the quote coin moves, the dollar price moves with it."},
        {"t": "Liquidity: how much is in the pool",
         "mock": ["\u2460 LIQUIDITY  $42K", "\u2461 Pooled MEOW  50M    Pooled SOL  105"],
         "notes": ["The dollar value of both sides of the pool. This is what buyers and sellers actually trade against.",
                   "What's inside. Thin pools mean big price moves (price impact) on small trades, and the price can be "
                   "pushed around easily."],
         "q": "A coin shows a $5M market cap but only $8K liquidity. What does that mean for you?",
         "opts": ["Selling even a few hundred dollars will move the price a lot", "It's very safe to trade",
                  "Liquidity doesn't matter, only market cap"], "ans": 0,
         "why": "Market cap is a paper number. Liquidity is the real money you can sell into. Tiny liquidity = big price impact and easy manipulation."},
        {"t": "Market cap vs FDV",
         "mock": ["\u2460 MKT CAP  $420K", "\u2461 FDV  $4.2M"],
         "notes": ["Market cap = price x the coins that exist and can trade now (circulating).",
                   "FDV (fully diluted value) is usually price x the total supply, or price x the maximum supply, "
                   "depending on the site. A big gap between market cap and FDV can mean more coins may reach the "
                   "market later."],
         "q": "Market cap $420K, FDV $4.2M. What's the risk?",
         "opts": ["None, FDV is just a bigger number", "About 90% of the supply isn't trading yet and could be sold later",
                  "The coin will go up 10x"], "ans": 1,
         "why": "FDV 10x the market cap means 9 of every 10 coins are still locked, unminted or held back. Unlocks add sellers. See /tokenomics."},
        {"t": "The time tabs and price change",
         "mock": ["\u2460 5M +1.2%   1H -4.8%   6H +38%   24H +212%"],
         "notes": ["Each tab is the change over that window. All the numbers below (volume, buys, sells) switch with "
                   "the tab you pick."],
         "q": "24H shows +212%, 1H shows -4.8%. What's the best reading?",
         "opts": ["It's still pumping hard right now", "It pumped earlier today and is cooling off in the last hour",
                  "The numbers are broken"], "ans": 1,
         "why": "Read the short windows to see what's happening now. A big 24H number can be old news; buying after it is how people buy the top."},
        {"t": "Transactions, buys, sells and makers",
         "mock": ["\u2460 TXNS 1,240   BUYS 1,150   SELLS 90", "\u2461 VOLUME $310K", "\u2462 MAKERS 41   BUYERS 33   SELLERS 9"],
         "notes": ["Trade counts. Lots of buys with almost no sells can mean people CAN'T sell (a honeypot: a coin you can buy but can't sell).",
                   "Dollar volume traded. Volume far above liquidity can be bots trading with themselves.",
                   "Makers = unique wallets. 1,240 trades from only 41 wallets can mean bots, not a crowd."],
         "q": "1,150 buys, 90 sells, only 41 makers. What should you think?",
         "opts": ["Huge demand, buy now", "Possible bots or a sell block: check /safescan before anything",
                  "Normal for any coin"], "ans": 1,
         "why": "Few wallets making many trades plus almost no sells are classic signs of wash trading or a honeypot. Run /safescan or /rugscore."},
        {"t": "Age, boosts and paid badges",
         "mock": ["\u2460 Pair created  3h ago", "\u2461 \U0001F680 x500 Boosts      \u2462 \u2714 DEX Paid",
                  "\u2463 Website \u00B7 X \u00B7 Telegram"],
         "notes": ["A few hours old = no track record. Most brand-new coins go to zero.",
                   "Boosts are ADS: someone paid to push the coin up the trending list.",
                   "'DEX Paid' only means someone paid for the profile page (logo, links). It's not a safety check.",
                   "Links are typed in by whoever paid. Check they match the project's real X account; scammers copy them."],
         "q": "A 3-hour-old coin has 500 boosts and 'DEX Paid'. What does that prove?",
         "opts": ["It's been audited", "The team is known to be trustworthy", "Only that someone paid for ads and a profile"], "ans": 2,
         "why": "Boosts and badges are bought. They tell you about marketing money, not safety. Many rugs are heavily boosted."},
    ]},
    "solscan": {"icon": "\U0001F50D", "title": "Read a Solscan token page", "sub": "Solscan, Solana Explorer, SolanaFM",
                "steps": [
        {"t": "The token address and name",
         "mock": ["\u2460 Token: MEOW (Meow Coin)", "\u2461 Mw7rK2...J8pump   [copy]"],
         "notes": ["Name and symbol are just labels the creator typed. Copycats use the exact same ones.",
                   "The mint (token) address is the coin's real identity. Search Solscan by address, never by name."],
         "q": "Solscan search for 'MEOW' shows 14 tokens. Which one is real?",
         "opts": ["The first result", "The one whose address matches the official CA from the project",
                  "The one with the nicest logo"], "ans": 1,
         "why": "Names and logos are copied all the time. Only the address from an official source (for $CCAT: /ca) identifies the coin."},
        {"t": "Supply and decimals",
         "mock": ["\u2460 Current supply  1,000,000,000", "\u2461 Decimals  6"],
         "notes": ["How many coins exist right now. Compare with what the project claims.",
                   "How many decimal places one coin splits into. Wallets use it to show balances; you rarely need it."],
         "q": "The project says 'fixed 1B supply' but Solscan shows 3.4B. What's going on?",
         "opts": ["More coins were minted than promised: big red flag", "Solscan rounds numbers", "Decimals changed"],
         "ans": 0,
         "why": "Extra supply means someone could mint more coins and sell them into the pool. Check the mint authority next."},
        {"t": "Mint authority and freeze authority",
         "mock": ["\u2460 Mint Authority    (none)", "\u2461 Freeze Authority  (none)"],
         "notes": ["If an address is shown here, that wallet can create new coins whenever it wants. '(none)' / "
                   "'disabled' means nobody can. An authority can be a program or a multisig, not only one person's wallet.",
                   "If an address is shown here, that wallet can freeze your coins so you can't sell or send them. Both "
                   "set to none does not switch off Token-2022 extensions (next step), so check those too."],
         "q": "Freeze Authority shows a wallet address. What can that wallet do?",
         "opts": ["Nothing important", "Freeze your tokens so you can't sell or move them", "Only change the logo"],
         "ans": 1,
         "why": "An active freeze authority is how many honeypots work: buys go through, then your tokens get frozen. $CCAT has both authorities set to none."},
        {"t": "Token program and extensions",
         "mock": ["\u2460 Program  Token-2022", "\u2461 Extensions: TransferFeeConfig 10% \u00B7 PermanentDelegate",
                  "\u2462 Other extensions can be listed too"],
         "notes": ["Regular coins use the Token program. Token-2022 adds optional 'extensions'. Some are harmless, but "
                   "several give someone control over your tokens, so read the whole list.",
                   "Transfer fee = a cut taken on every move or sell. Its fee authority can change the fee, up to a set "
                   "maximum, and the new fee starts after a delay. Permanent delegate = set on the mint itself, so a "
                   "holder can't remove it; it can move or burn ANYONE's tokens, any time. Some legitimate regulated "
                   "tokens use one too, not only scams.",
                   "Transfer hook = another program runs on every transfer and can block a sale. Default account state = "
                   "new holder accounts can start frozen, and a pause authority can stop all transfers. "
                   "Non-transferable = tokens can't be moved. Mint close authority = can close the mint only when its "
                   "supply is zero, after which that address could be reused."],
         "q": "Which extension lets someone take tokens out of your wallet without asking?",
         "opts": ["Metadata", "Permanent delegate", "Decimals"], "ans": 1,
         "why": "A permanent delegate can move or burn tokens from every holder. Treat it as a rug button. /walletradar and /safescan flag it."},
        {"t": "The Holders tab",
         "mock": ["Rank  Owner                    %", "\u2460 1   Raydium Authority V4    38%",
                  "\u2461 2   7Gx9...fK2 (wallet)     22%", "\u2462 3   1nc1nerator (burn)      5%"],
         "notes": ["Pool vaults (Raydium, Meteora, Orca, pump.fun...) hold the coins in the pool. That's normal and is "
                   "not a whale.",
                   "A regular wallet holding a big chunk can dump on everyone. Check if several top wallets were funded "
                   "by the same source (/bubblexray).",
                   "Burned or not? A real Burn instruction destroys tokens and lowers the supply on Solscan. Tokens sent to "
                   "an incinerator address (1nc1nerator...) are only practically unusable and normally still count in "
                   "the supply, and that is safe only if nobody controls that address. Check which one happened. $CCAT's "
                   "on-chain supply is still exactly 1 billion."],
         "q": "Holder #2 is a normal wallet with 22% of supply. Why does that matter?",
         "opts": ["It doesn't", "One wallet can sell 22% of the supply into the pool and crash the price",
                  "It means the coin is popular"], "ans": 1,
         "why": "Concentrated holders are the biggest dump risk. Skip pools and burn addresses, then add up the top real wallets."},
        {"t": "Metadata and update authority",
         "mock": ["\u2460 Update Authority  9Pq...c3X", "\u2461 Mutable  Yes"],
         "notes": ["The wallet that can change the coin's name, symbol, logo and links.",
                   "Mutable = Yes means it can still be changed. Scammers sometimes rename a coin to impersonate a big "
                   "one after people buy. Metadata changes can't mint or move your tokens."],
         "q": "Mutable metadata means the creator can...",
         "opts": ["Change the name, logo and links later", "Mint more coins", "See your wallet balance"], "ans": 0,
         "why": "Metadata controls labels only, not supply. It's lower risk than mint or freeze authority, but a renamed coin can fool people."},
    ]},
    "swap": {"icon": "\U0001F45B", "title": "Read a Phantom swap screen", "sub": "Phantom, Solflare, Jupiter",
             "steps": [
        {"t": "You pay / You receive",
         "mock": ["\u2460 You pay      1.0 SOL      ($182.40)", "\u2461 You receive  431,020 MEOW ($176.90)"],
         "notes": ["What leaves your wallet.",
                   "An ESTIMATE of what arrives. The dollar value is lower than what you pay because of fees and price "
                   "impact; a big gap is a warning."],
         "q": "You pay $182, the screen says you receive $120 worth. What's the likely reason?",
         "opts": ["A bonus", "High price impact from a thin pool (and fees): you lose about a third instantly",
                  "Phantom is broken"], "ans": 1,
         "why": "The gap between pay and receive is what the trade costs you. Lower the amount or skip thin pools."},
        {"t": "Is it the right token?",
         "mock": ["\u2460 MEOW  \u26A0 Unverified", "\u2461 Tap the token > see its address: Mw7r...pump"],
         "notes": ["Wallets warn about unknown tokens. Unverified doesn't mean it is safe, and a copycat or impersonating "
                   "listing can sometimes look verified, so always compare the address.",
                   "Tap the token in the swap screen to see its mint address, and compare the WHOLE address with the "
                   "official one (for $CCAT: /ca or /firstbuy)."],
         "q": "Before swapping into a new coin, what do you check?",
         "opts": ["That the logo looks right", "That the token's address matches the official CA",
                  "That the name is spelled right"], "ans": 1,
         "why": "Logos and names are copied. The address is the only thing a copycat can't fake."},
        {"t": "Price impact vs slippage tolerance",
         "mock": ["\u2460 Price impact  4.8%", "\u2461 Slippage  Auto (max 3%)"],
         "notes": ["Price impact = how much YOUR trade moves the pool price. It depends on your size vs liquidity.",
                   "Slippage tolerance = the most you'll accept the price moving against you before your trade lands. "
                   "Too high and bots can 'sandwich' you (buy just before you and sell just after)."],
         "q": "Price impact shows 25%. What's the safest move?",
         "opts": ["Raise slippage to 30% so it goes through", "Trade a much smaller amount or skip it",
                  "Confirm quickly before it changes"], "ans": 1,
         "why": "25% impact means you instantly lose about a quarter. Raising slippage only makes sandwich bots' job easier. See /slippagecalc and /sandwichcheck."},
        {"t": "Minimum received",
         "mock": ["\u2460 Minimum received  418,089 MEOW"],
         "notes": ["The least you'll get after slippage. If the price moves more than that, the swap fails instead of "
                   "filling worse. That protects you. A failed swap can still cost a small network fee."],
         "q": "Your swap failed with 'slippage exceeded'. Did you lose your SOL?",
         "opts": ["Yes, it's gone", "No, the swap didn't happen; you only paid a tiny network fee",
                  "Only half of it"], "ans": 1,
         "why": "A slippage failure means the trade was cancelled to protect you. Try again with a smaller size, not with huge slippage."},
        {"t": "Fees",
         "mock": ["\u2460 Base network fee  ~0.000005 SOL", "\u2461 Priority fee  0.0001 SOL",
                  "\u2462 Phantom fee  0.85%", "\u2463 Pool trading fee  built into the quote"],
         "notes": ["Solana's base fee: 0.000005 SOL per signature. The total network fee is the base fee plus any "
                   "priority fee, and Phantom may show them as one number.",
                   "An extra payment to validators to land faster when the network is busy. Phantom can also list a "
                   "separate optional tip.",
                   "The wallet's own swap fee, built into the quote. Phantom charges 0.85% on most swaps; some Solana "
                   "swaps have no Phantom fee.",
                   "The pool's own fee on each trade. Buying a token for the first time can also need a small "
                   "token-account deposit. If a swap fails after its transaction landed, the base and priority fees can "
                   "still be charged."],
         "q": "A pop-up says 'network fee 2.5 SOL' for a simple swap. What do you do?",
         "opts": ["Pay it, the network is busy", "Reject it: that's not a normal Solana fee, something is wrong",
                  "Pay half"], "ans": 1,
         "why": "Normal Solana fees are fractions of a cent to a few cents. A huge 'fee' usually means a fake site or a malicious transaction."},
        {"t": "The final confirm screen",
         "mock": ["\u2460 \u26A0 This transaction may be malicious", "\u2461 Balance changes:  -1 SOL  -ALL MEOW  -ALL USDC",
                  "\u2462 [Cancel]   [Confirm]"],
         "notes": ["Wallets simulate the transaction and warn about known drainers. Never ignore a red warning.",
                   "Read what leaves your wallet. A swap should only remove what you typed in 'You pay', plus the network "
                   "fee and any small deposit for a new token account.",
                   "No warning doesn't prove a transaction is safe. When in doubt, Cancel. Cancelling is free."],
         "q": "A 'claim' site's confirm screen shows -ALL of three tokens. What is it?",
         "opts": ["A normal claim", "A drainer: cancel and disconnect the site", "A gas refund"], "ans": 1,
         "why": "Anything that sends out tokens you didn't choose is a drain. Cancel, then check /walletcheck. If you signed, open /firstaid."},
    ]},
}


ANSWER_ORDER = (2, 0, 1, 1, 2, 0, 0, 2, 1, 2, 1, 0, 1, 0, 2, 0, 1, 2, 2, 0)


def _spread(modules):
    """Move the right answer to a position from a fixed, shuffled-looking order (L9: not the predictable A, B, C,
    A, B, C cycle), while keeping A, B and C each used about equally often."""
    for mod in modules.values():
        for k, st in enumerate(mod["steps"]):
            opts, ans = list(st["opts"]), st["ans"]
            right = opts[ans]
            others = [o for j, o in enumerate(opts) if j != ans]
            want = ANSWER_ORDER[k % len(ANSWER_ORDER)]
            others.insert(want, right)
            st["opts"], st["ans"] = others, want
    return modules


_spread(MODULES)
ORDER = ("dex", "solscan", "swap", "live")
LIVE_STEPS = 2

_DAY = r"(?::([0-9a-z]{1,4}))?"   # L4: UTC day code carried by the copycat drill buttons
_CB_RE = re.compile(r"tpage:(home|m:(dex|solscan|swap|live)|s:(dex|solscan|swap|live):([0-9]):([0-9])" + _DAY
                    + r"|a:(dex|solscan|swap|live):([0-9]):([0-2]):([0-9])" + _DAY
                    + r"|d:(dex|solscan|swap|live):([0-9])|v:live:1:([0-9]):([0-9a-z]{1,4}))", re.ASCII)



def _bot_module():
    m = sys.modules.get("bot")
    if m is not None and hasattr(m, "log"):
        return m
    m = sys.modules.get("__main__")
    if m is not None and hasattr(m, "log") and hasattr(m, "process") and hasattr(m, "CHAT_ID"):
        return m
    return None


_lock = threading.RLock()
_last_tap = {}
_group_user_hits = {}
_group_chat_hits = {}
_shown_market = {}   # M5: the market snapshot shown on each user's live card, reused for that answer's feedback
SHOWN_TTL = 1800.0
MARKET_IMPL = None   # tests: () -> market dict (or raise)


# ---------- config ----------
def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            top = json.load(f)
        section = top.get("token_page_trainer") if isinstance(top, dict) else None
        if isinstance(section, dict):
            c.update(section)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("token_page_trainer config read failed: %s\n" % type(e).__name__)
    for k in ("group_user_cooldown_seconds", "group_chat_cooldown_seconds", "group_delete_seconds"):
        v = c.get(k, DEFAULTS[k])
        try:
            v = float(v) if not isinstance(v, bool) else float("nan")
        except (TypeError, ValueError, OverflowError):
            v = float("nan")
        if not math.isfinite(v):   # L6: NaN / inf fall back to the default instead of disabling cooldowns
            v = float(DEFAULTS[k])
        c[k] = min(3600.0, max(0.0, v))
    live = c.get("live", True)
    if isinstance(live, str):      # L6: only a real boolean (or the strings "true"/"false") counts
        live = {"true": True, "false": False}.get(live.strip().lower(), False)
    c["live"] = live if isinstance(live, bool) else False
    return c


def mode():
    m = str(cfg().get("mode", "off")).lower()
    return m if m in ("off", "admins", "public") else "off"


def is_on():
    return mode() == "public"


def handles(cmd):
    return cmd in COMMANDS and mode() in ("admins", "public")


def allowed(B, frm):
    m = mode()
    if m == "public":
        return True
    if m == "admins":
        try:
            return bool(B.is_privileged({"from": frm or {}}))
        except Exception:  # noqa: BLE001
            return False
    return False


def prompt_text():
    return ICON + " " + NAME + ": tap /tokenpage to start."


def redact_for_log(text):
    s = str(text or "").strip()
    m = re.match(r"(?i)^/(tokenpage|pagetrainer)(?:@\w+)?(?![A-Za-z0-9_])(.*)$", s, re.S)
    if m and m.group(2).strip():
        return "/" + m.group(1).lower() + " [input not logged]"
    return None


def mod_input_ok(rest):
    return False


# ---------- live $CCAT data ----------
def official_ca():
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            ca = str(json.load(f).get("contract_address") or "")
        if re.fullmatch(r"[1-9A-HJ-NP-Za-km-z]{32,44}", ca):
            return ca
    except Exception:  # noqa: BLE001
        sys.stderr.write("token_page_trainer: contract_address unreadable\n")
    return FALLBACK_CA


def _num(x):
    """M6: finite float from an int/float/numeric string, else None. Booleans are not numbers here."""
    if x is None or isinstance(x, bool):
        return None
    if isinstance(x, str):
        x = x.strip()
        if not x or len(x) > 40:
            return None
    elif not isinstance(x, (int, float)):
        return None
    try:
        v = float(x)
    except (TypeError, ValueError, OverflowError):
        return None
    return v if math.isfinite(v) else None


def normalize_market(mk):
    """M6: a clean copy of a market dict, or None when the price is missing or invalid (then the example card shows)."""
    if not isinstance(mk, dict):
        return None
    price = _num(mk.get("price_usd"))
    if price is None or price <= 0:
        return None
    out = dict(mk)
    out["price_usd"] = price
    liq = _num(mk.get("liquidity_usd"))
    out["liquidity_usd"] = liq if liq is not None and liq >= 0 else None
    chg = _num(mk.get("price_change_h24"))
    out["price_change_h24"] = chg if chg is not None and abs(chg) < 1e6 else None
    fee = _num(mk.get("fee_pct"))
    out["fee_pct"] = fee if fee is not None and 0 <= fee <= 100 else None
    q = mk.get("quote_symbol")
    q = re.sub(r"[^A-Za-z0-9$.\-]", "", str(q))[:12] if isinstance(q, str) else ""
    out["quote_symbol"] = q or None
    out["paused"] = mk.get("paused") if isinstance(mk.get("paused"), bool) else None
    src = mk.get("sources")
    out["sources"] = [re.sub(r"[^A-Za-z0-9 .\-]", "", str(x))[:24] for x in src[:4]] if isinstance(src, (list, tuple)) else []
    return out


def _raw_market():
    """Call the shared cached reader. Returns (dict or None, fetched_at epoch or None)."""
    if MARKET_IMPL is not None:
        mk = MARKET_IMPL()
        t = mk.get("fetched_at") if isinstance(mk, dict) else None
        return mk, _num(t)
    import first_buy_tg
    mk = first_buy_tg.market()
    t = _num(getattr(first_buy_tg, "_CACHE", {}).get("t"))
    # M7: don't sit on a cached total outage for the full cache period
    if (not isinstance(mk, dict) or _num(mk.get("price_usd")) in (None, 0)) and t and \
            first_buy_tg.CLOCK() - t > NEGATIVE_CACHE_SECONDS:
        mk = first_buy_tg.market(refresh=True)
        t = _num(first_buy_tg._CACHE.get("t"))
    return mk, t


def market_info():
    """(clean market dict or None, status). status: live | stale | off | unavailable.
    M5: the read runs in a helper thread with an overall deadline, so a slow provider can't block the bot."""
    if not cfg()["live"]:
        return None, "off"
    box = {}

    def work():
        try:
            box["r"] = _raw_market()
        except Exception as e:  # noqa: BLE001
            box["e"] = e
    th = threading.Thread(target=work, daemon=True, name="tokenpage_market")
    th.start()
    th.join(MARKET_DEADLINE_SECONDS)
    if th.is_alive():
        sys.stderr.write("token_page_trainer: market read timed out\n")
        return None, "unavailable"
    if "e" in box:
        sys.stderr.write("token_page_trainer: market read failed: %s\n" % type(box["e"]).__name__)
        return None, "unavailable"
    mk, t = box.get("r", (None, None))
    mk = normalize_market(mk)
    if mk is None:
        return None, "unavailable"
    age = max(0.0, time.time() - t) if t else None
    mk["_age"] = age
    if age is not None and age > STALE_SECONDS:
        return mk, "stale"
    return mk, "live"


def market():
    """Live $CCAT market dict (Safe First Buy's cached reader), cleaned, or None."""
    return market_info()[0]


def _usd(x):
    if x is None:
        return "?"
    x = float(x)
    if x >= 1e6:
        return "$%.2fM" % (x / 1e6)
    if x >= 1e3:
        return "$%.1fK" % (x / 1e3)
    if x >= 1:
        return "$%.2f" % x
    return "$%.8f" % x if x < 0.0001 else "$%.6f" % x


def _short(a):
    return a[:4] + "..." + a[-4:] if len(a) > 10 else a


def fakes(ca, n=2):
    """Lookalike strings: same first 4 and last 4 characters as the official CA, different middle (EXAMPLES ONLY).
    M1: these are only ever DISPLAYED broken up (fake_display), never as a contiguous address."""
    out = []
    k = 0
    while len(out) < n and k < 50:
        h = hashlib.sha256(("ccat-fake:%s:%d" % (ca, k)).encode()).digest()
        mid = "".join(B58[b % 58] for b in (h + h)[: len(ca) - 8])
        f = ca[:4] + mid + ca[-4:]
        if f != ca and f not in out:
            out.append(f)
        k += 1
    return out


def fake_display(f):
    """M1: break a lookalike up with spaces and put -FAKE- in the middle, so it can't be copied and used as an
    address, while keeping the first 4, last 4 and plenty of middle characters to compare."""
    mid = f[4:-4]
    half = len(mid) // 2
    parts = [mid[i:i + 4] for i in range(0, half, 4)] + ["-FAKE-"] + [mid[i:i + 4] for i in range(half, len(mid), 4)]
    return f[:4] + " " + " ".join(parts) + " " + f[-4:]


def utc_day(day=None):
    return day or datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")


def day_code(day=None):
    d = datetime.date.fromisoformat(utc_day(day))
    n, out = d.toordinal(), ""
    while n:
        n, r = divmod(n, 36)
        out = "0123456789abcdefghijklmnopqrstuvwxyz"[r] + out
    return out


def day_from_code(code):
    try:
        return datetime.date.fromordinal(int(code, 36)).isoformat()
    except (TypeError, ValueError, OverflowError):
        return None


def ca_options(ca, day=None):
    """3 options (official + 2 lookalikes) in an order that changes daily, and the index of the official one."""
    day = utc_day(day)
    opts = [ca] + fakes(ca)
    order = sorted(range(3), key=lambda i: hashlib.sha256(("%s:%s:%d" % (day, ca, i)).encode()).hexdigest())
    shown = [opts[i] for i in order]
    return shown, shown.index(ca)


def _age_text(age):
    if age is None:
        return ""
    if age < 60:
        return " Updated just now."
    m = int(age // 60)
    return " Updated %d min ago." % m


def live_step(i, mk=None, day=None, status=None):
    """Build the live module's step i (same shape as a MODULES step)."""
    ca = official_ca()
    verified = ca == VERIFIED_CA
    if i == 0:
        mk = normalize_market(mk) if mk is not None else None
        if status is None:
            status = "live" if mk is not None else "unavailable"
        if mk is None:
            status = "off" if status == "off" else "unavailable"
        live = mk is not None
        price = mk["price_usd"] if live else 0.000035
        liq = mk.get("liquidity_usd") if live else 8200.0
        quote = (mk.get("quote_symbol") if live else "COST")
        chg = mk.get("price_change_h24") if live else 3.1
        fee = mk.get("fee_pct") if live else None
        paused = mk.get("paused") if live else None
        mcap = price * SUPPLY
        srcs = " / ".join(mk.get("sources") or []) if live else ""
        srcs = srcs or "GeckoTerminal / EmberCurve / Jupiter"
        if status == "live":
            head = "LIVE (%s, cached).%s" % (srcs, _age_text(mk.get("_age")))
        elif status == "stale":
            head = "STALE live data (%s, cached).%s Treat these numbers as old." % (srcs, _age_text(mk.get("_age")))
        elif status == "off":
            head = "EXAMPLE numbers (live data is turned off for this trainer):"
        else:
            head = "EXAMPLE numbers (live data unavailable right now):"
        q_label = quote or "?"
        dex = "Meteora" if quote == "COST" else ("DEX pool" if quote else "pool")
        mock = [head,
                "\u2460 CCAT / %s  \u00B7  %s  \u00B7  Solana" % (q_label, dex),
                "\u2461 Token (CA): %s" % _short(ca),
                "\u2462 PRICE USD  %s    24H %s" % (_usd(price), ("%+.1f%%" % chg) if chg is not None else "?"),
                "\u2463 LIQUIDITY  %s" % _usd(liq),
                "\u2464 EST. MARKET VALUE  %s%s" % (_usd(mcap), "  (1,000,000,000 total supply, mint + freeze "
                                                     "authority: none)" if verified else "")]
        notes_fee_line = "\u2465 Pool fee  %s" % ("%.2f%%" % fee if fee is not None else "?")
        mock.append(notes_fee_line)
        if paused is True:
            mock.append("\u23F8\uFE0F This market is marked as PAUSED right now.")
        if not quote:
            n1 = "The quote coin (what CCAT trades against in this pool) is unknown right now. Check it on the pool page."
        elif quote.upper() == "SOL":
            n1 = "The pool trades CCAT directly against SOL, so buying with SOL is one swap."
        else:
            n1 = ("The pool trades CCAT against %s, not SOL. To buy with SOL you swap SOL > %s > CCAT "
                  "(/routecheck shows both steps)." % (quote, quote))
        notes = [n1,
                 "The official CA. Compare it in full with /ca before buying.",
                 "Dollar price, worked out from the quote coin's price, so it moves when the quote coin moves too."
                 if not quote else "Dollar price, worked out from %s's price, so it moves when %s moves too." % (quote, quote),
                 "What you can really sell into. Bigger trades vs this number = more price impact.",
                 ("Estimated market value = price x 1,000,000,000 total supply. Nobody can mint more (checked Dec 30, "
                  "2026). Market cap matches FDV (fully diluted value) only when every coin is circulating, and coins "
                  "that are locked or sent to an unusable address still count in the total supply.") if verified else
                 "Estimated market value = price x total supply. Supply and authority details are only shown for the "
                 "verified $CCAT mint.",
                 "Charged on each trade and built into the quote." if fee is not None else
                 "The pool fee isn't known right now. It is charged on each trade and built into the quote."]
        if not quote:
            q = "A pool is 'CCAT / (quote coin)'. If the quote coin isn't SOL, what happens when you buy with SOL?"
            opts = ["You can only buy with the quote coin",
                    "Your SOL is swapped to the quote coin first, then the quote coin to CCAT (two steps)",
                    "Nothing: every pool is priced in SOL"]
            why = ("The quote coin is what the pool trades against. When it isn't SOL, wallets and Jupiter route SOL "
                   "through it for you; /routecheck shows the real route and costs.")
        elif quote.upper() == "SOL":
            q = "This pool is 'CCAT / SOL'. What does that mean when you buy with SOL?"
            opts = ["Your SOL goes straight into CCAT in one swap", "Your SOL is swapped to COST first",
                    "You can't buy CCAT with SOL"]
            why = "The quote coin is what the pool trades against. Here it is SOL, so buying with SOL is a single swap."
        else:
            q = "This pool is 'CCAT / %s'. What does that mean when you buy with SOL?" % quote
            opts = ["You can only buy with %s" % quote,
                    "Your SOL is swapped to %s first, then %s to CCAT (two steps)" % (quote, quote),
                    "CCAT is priced in SOL"]
            why = ("The quote coin is what the pool trades against. Wallets and Jupiter route SOL through %s for you; "
                   "/routecheck shows the real route and costs." % quote)
        return {"t": "The live $CCAT pool, annotated", "mock": mock, "notes": notes, "q": q, "opts": opts, "ans": 1,
                "why": why, "quote": quote}
    day = utc_day(day)
    shown, right = ca_options(ca, day)
    lines = ["Three 'Costco Cat (CCAT)' tokens. Same name, same logo, same first and last 4 characters:"]
    for k, a in enumerate(shown):
        if a == ca:
            lines.append("%s %s" % (C[k], a))
        else:
            lines.append("%s FAKE - do not use: %s" % (C[k], fake_display(a)))
    return {"t": "Spot the official contract address",
            "mock": lines,
            "notes": ["Two are FAKE lookalikes made up for this drill, each marked FAKE - do not use and broken up so "
                      "nobody can copy it as an address. Address-poisoning scams match the start and end on purpose, "
                      "because that's all most people check."],
            "plain_notes": True,
            "q": "Which one is the official $CCAT mint? Tap 'Show the official CA' below to compare, or check "
                 "costcocat.com.",
            "opts": ["Address %s" % C[k] for k in range(3)], "ans": right,
            "why": "The official CA is %s. Always compare the MIDDLE too, or paste the whole address into a checker such "
                   "as /safescan." % ca,
            "day": day}


def steps_of(mod):
    return LIVE_STEPS if mod == "live" else len(MODULES[mod]["steps"])


def get_step(mod, i, mk=None, day=None, status=None):
    return live_step(i, mk, day, status) if mod == "live" else MODULES[mod]["steps"][i]


# ---------- screens ----------
def deep_link():
    return "https://t.me/%s?start=%s" % (BOT_USERNAME, KEY)


def _btn(text, data):
    return {"text": text, "callback_data": CALLBACK_PREFIX + data}


def _meta(mod):
    if mod == "live":
        return "\U0001F431", "Practice on the live $CCAT pool", "real numbers + a copycat drill"
    m = MODULES[mod]
    return m["icon"], m["title"], m["sub"]


def home_screen():
    lines = [ICON + " " + NAME, "",
             "DexScreener, Solscan and the swap screen look like a wall of numbers. Learn what each one means and "
             "which ones warn you about scams, with annotated examples and a quick check after each step.", ""]
    rows = []
    for n, mod in enumerate(ORDER, 1):
        icon, title, sub = _meta(mod)
        lines.append("%d. %s %s (%d steps): %s" % (n, icon, title, steps_of(mod), sub))
        rows.append([_btn("%s %d. %s" % (icon, n, title), "m:" + mod)])
    lines += ["", "\U0001F512 Nothing is saved. You never need to type anything here.", "", FOOTER]
    return "\n".join(lines), {"inline_keyboard": rows}


def module_screen(mod):
    icon, title, sub = _meta(mod)
    lines = [icon + " " + title, sub, ""]
    if mod == "live":
        lines.append("1. The live $CCAT pool, annotated")
        lines.append("2. Spot the official contract address")
    else:
        lines += ["%d. %s" % (k, s["t"]) for k, s in enumerate(MODULES[mod]["steps"], 1)]
    lines += ["", "About %d minutes. Each step ends with a one-tap check." % max(2, steps_of(mod))]
    rows = [[_btn("\u25B6\uFE0F Start", "s:%s:0:0" % mod)], [_btn("\U0001F3E0 All modules", "home")]]
    return "\n".join(lines), {"inline_keyboard": rows}


def step_screen(mod, i, score, mk=None, day=None, status=None):
    st = get_step(mod, i, mk, day, status)
    icon, title, _sub = _meta(mod)
    lines = ["%s %s \u00B7 Step %d of %d" % (icon, title, i + 1, steps_of(mod)), st["t"], "",
             "\U0001F5A5\uFE0F What you see:"]
    lines += ["   " + ln for ln in st["mock"]]
    lines += ["", "\U0001F4D6 What it means:"]
    numbered = any(C[0] in ln for ln in st["mock"]) and not st.get("plain_notes")
    for k, note in enumerate(st["notes"]):
        lines.append("%s %s" % (C[k] if numbered else "\u2022", note))
    lines += ["", "\u2753 Quick check: " + st["q"]]
    lines += ["%s) %s" % (LETTERS[k], o) for k, o in enumerate(st["opts"])]
    drill = mod == "live" and i == 1
    dc = ":" + day_code(st["day"]) if drill else ""
    rows = [[_btn(LETTERS[k], "a:%s:%d:%d:%d%s" % (mod, i, k, score, dc)) for k in range(3)]]
    if drill:
        rows.append([_btn("\U0001F50E Show the official CA", "v:live:1:%d:%s" % (score, day_code(st["day"])))])
    nav = []
    if i > 0:
        nav.append(_btn("\u2B05\uFE0F Back", "s:%s:%d:%d" % (mod, i - 1, min(score, i - 1))))
    nav.append(_btn("\U0001F3E0 Modules", "home"))
    rows.append(nav)
    return "\n".join(lines), {"inline_keyboard": rows}


def feedback_screen(mod, i, pick, score, mk=None, day=None, status=None):
    """score = score before this answer. Returns (text, markup, new_score)."""
    st = get_step(mod, i, mk, day, status)
    right = pick == st["ans"]
    new = min(i + 1, score + (1 if right else 0))
    lines = [("\u2705 Correct!" if right else "\u274C Not quite. The answer is %s) %s"
              % (LETTERS[st["ans"]], st["opts"][st["ans"]])), "", st["why"], "",
             "Score so far: %d/%d" % (new, i + 1)]
    if i + 1 < steps_of(mod):
        nd = ":" + day_code() if (mod == "live" and i + 1 == 1) else ""
        rows = [[_btn("Next step \u27A1\uFE0F", "s:%s:%d:%d%s" % (mod, i + 1, new, nd))]]
    else:
        rows = [[_btn("\U0001F3C1 Finish", "d:%s:%d" % (mod, new))]]
    rd = ":" + day_code(st["day"]) if st.get("day") else ""
    rows.append([_btn("\U0001F501 Try this step again", "s:%s:%d:%d%s" % (mod, i, score, rd))])
    return "\n".join(lines), {"inline_keyboard": rows}, new


def done_screen(mod, score):
    icon, title, _sub = _meta(mod)
    n = steps_of(mod)
    score = max(0, min(n, score))
    pct = 100.0 * score / n
    badge = ("\U0001F3C5 Token Page Pro" if pct >= 99 else "\U0001F948 Sharp eyes" if pct >= 70
             else "\U0001F4DA Keep practising")
    lines = [icon + " " + title + ": done!", "", "Practice score: %d/%d  %s" % (score, n, badge), "",
             "(Practice only: 'Try this step again' lets you answer after seeing the feedback.)"]
    nxt = ORDER[(ORDER.index(mod) + 1) % len(ORDER)]
    lines += ["Use it for real: /safescan or /rugscore read a token page for you, /routecheck explains a swap, and "
              "/explain <word> defines any term.", "", FOOTER]
    rows = []
    if score < n:
        rows.append([_btn("\U0001F501 Redo this module", "s:%s:0:0" % mod)])
    if nxt != ORDER[0]:
        rows.append([_btn("\u27A1\uFE0F Next: %s" % _meta(nxt)[1], "m:" + nxt)])
    rows.append([_btn("\U0001F3E0 All modules", "home")])
    return "\n".join(lines), {"inline_keyboard": rows}


# ---------- Telegram helpers ----------
def _answer_cb(B, cb, text=None):
    try:
        p = {"callback_query_id": cb.get("id")}
        if text:
            p["text"] = text
        B.act("answerCallbackQuery", "tokenpage_tap", **p)
    except Exception:  # noqa: BLE001
        sys.stderr.write("token_page_trainer: could not answer tap\n")


def _edit_problem(res):
    """Classify a failed editMessageText result: gone | rate | other."""
    d = str((res or {}).get("description") or "").lower()
    code = (res or {}).get("error_code")
    if code == 429 or "too many requests" in d:
        return "rate"
    if any(x in d for x in ("message to edit not found", "message not found", "message can't be edited",
                            "message_id_invalid", "message identifier is not specified", "chat not found")):
        return "gone"
    return "other"


def _send_new(B, chat_id, uid, text, markup, why):
    try:
        res = B.send(text, why, chat_id=chat_id if chat_id is not None else uid, reply_markup=markup)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("token_page_trainer: send failed: %s\n" % type(e).__name__)
        return None
    if not (res and res.get("ok")):
        sys.stderr.write("token_page_trainer: send not ok (%s)\n" % why)
    return res


def _show(B, cb, text, markup, why):
    """L7: send a new message only when the old one is gone or can't be edited. On HTTP 429 wait retry_after (max 3 s)
    and retry the edit once; never pile a second message on top of a rate limit or an unclear failure."""
    msg = cb.get("message") or {}
    chat_id = (msg.get("chat") or {}).get("id")
    mid = msg.get("message_id")
    uid = (cb.get("from") or {}).get("id")
    if chat_id is None or mid is None:
        return _send_new(B, chat_id, uid, text, markup, why)
    for attempt in (1, 2):
        try:
            res = B.act("editMessageText", why, chat_id=chat_id, message_id=int(mid), text=text, reply_markup=markup,
                        link_preview_options={"is_disabled": True})
        except Exception as e:  # noqa: BLE001
            sys.stderr.write("token_page_trainer: edit raised %s\n" % type(e).__name__)
            return None
        if res and (res.get("ok") or "not modified" in str(res.get("description") or "").lower()):
            return res
        kind = _edit_problem(res)
        if kind == "gone":
            return _send_new(B, chat_id, uid, text, markup, why)
        if kind == "rate" and attempt == 1:
            ra = _num(((res or {}).get("parameters") or {}).get("retry_after")) or 1.0
            time.sleep(min(3.0, max(0.0, ra)))
            continue
        sys.stderr.write("token_page_trainer: edit failed (%s), no new message sent\n" % kind)
        return res
    return res


def _trim(d, cap=5000):
    if len(d) > cap:
        for k in sorted(d, key=lambda x: d[x][1] if isinstance(d[x], tuple) else d[x])[:cap // 2]:
            d.pop(k, None)


def _too_fast(uid, data):
    """L6: drop a repeated identical tap within TAP_GAP_SECONDS, and also any tap or DM start from the same user
    within TAP_GAP_SECONDS (alternating buttons included)."""
    now = time.monotonic()
    with _lock:
        last = _last_tap.get(uid)
        _last_tap[uid] = (data, now)
        _trim(_last_tap)
    return bool(last and now - last[1] < TAP_GAP_SECONDS)


def _secret(rest):
    """True when the text looks like a seed phrase / private key. M8: if any detector fails, fall back
    conservatively (3+ words or 32+ characters counts as suspicious)."""
    s = str(rest or "").strip()
    if not s:
        return False
    failed = False
    try:
        import bip39_ratio
        if bip39_ratio.pasted_secret(s, "token_page_trainer"):
            return True
    except Exception as e:  # noqa: BLE001
        failed = True
        sys.stderr.write("token_page_trainer secret check failed: %s\n" % type(e).__name__)
        try:
            import dm_secret_guard
            if dm_secret_guard._strict_secret(s):
                return True
        except Exception:  # noqa: BLE001
            return True   # fail closed
    try:
        import guided_tools
        if guided_tools._secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        failed = True
        sys.stderr.write("token_page_trainer second secret check failed: %s\n" % type(e).__name__)
    if failed and (len(s.split()) >= 3 or len(s) >= 32):
        return True
    return False


_pasted_secret = _secret


STOP_TEXT = ("\U0001F6D1 STOP. That looks like a seed phrase or private key. Never share it with anyone, not even "
                  "a bot. The trainer never needs anything typed, just tap the buttons. If you pasted it anywhere "
                  "online, treat it as stolen and move your funds to a new wallet.")
EXTRA_INPUT = ("\U0001F9ED The Token Page Trainer doesn't need anything typed, just tap the buttons. "
               "I didn't use what you typed after the command.")


def run_secret_refusal(B, msg, private, secret=True):
    """M8: try to delete the pasted text, then ALWAYS send the warning, even if deletion failed or raised."""
    deleted = False
    try:
        import guided_base as GB
        deleted = GB.delete(B, msg, private, "tokenpage_secret_paste") is not False
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("token_page_trainer: secret delete failed: %s\n" % type(e).__name__)
    text = STOP_TEXT if secret else EXTRA_INPUT
    if secret:
        text += " I deleted your message." if deleted else " I couldn't delete your message, so please delete it yourself."
    try:
        import guided_base as GB
        GB.send(B, msg, text, private, "tokenpage_secret_warning" if secret else "tokenpage_extra_input")
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("token_page_trainer: warning send failed: %s\n" % type(e).__name__)
        try:
            chat_id = (msg.get("chat") or {}).get("id") if private else getattr(B, "CHAT_ID", None)
            B.send(text, "tokenpage_secret_warning", chat_id=chat_id)
        except Exception as e2:  # noqa: BLE001
            sys.stderr.write("token_page_trainer: warning fallback send failed: %s\n" % type(e2).__name__)
    B.log("tokenpage_secret_refused" if secret else "tokenpage_extra_input", private=private)
    return True


def group_cooldown_hit(chat_id, uid, now=None):
    c = cfg()
    now = time.monotonic() if now is None else now
    with _lock:
        lu = _group_user_hits.get((chat_id, uid))
        lc = _group_chat_hits.get(chat_id)
        if lu is not None and now - lu < c["group_user_cooldown_seconds"]:
            return True
        if lc is not None and now - lc < c["group_chat_cooldown_seconds"]:
            return True
        _group_user_hits[(chat_id, uid)] = now
        _group_chat_hits[chat_id] = now
        _trim(_group_user_hits)
        _trim(_group_chat_hits)
    return False


def _schedule_group_delete(B, chat_id, message_id, seconds):
    """L8: prefer the bot's persistent delete queue (survives restarts; it only covers the main group). Otherwise use a
    timer, and check the deleteMessage result."""
    if not seconds or chat_id is None or not message_id:
        return None
    b = _bot_module()
    if b is not None and hasattr(b, "schedule_delete") and str(chat_id) == str(getattr(b, "CHAT_ID", None)):
        try:
            b.schedule_delete(int(message_id), float(seconds))
            return "pending_deletes"
        except Exception:  # noqa: BLE001
            sys.stderr.write("token_page_trainer: could not queue group button delete, using timer\n")

    def _del():
        try:
            res = B.act("deleteMessage", "tokenpage_group_button_expired", chat_id=chat_id, message_id=int(message_id))
            if not (res and res.get("ok")):
                sys.stderr.write("token_page_trainer: group button delete not confirmed\n")
        except Exception:  # noqa: BLE001
            sys.stderr.write("token_page_trainer: could not delete group button\n")
    t = threading.Timer(float(seconds), _del)
    t.daemon = True
    t.start()
    return t


# ---------- entry points ----------
def run(B, msg, rest, private):
    frm = msg.get("from") or {}
    if not allowed(B, frm):
        return False
    rest_s = str(rest or "").strip()
    if rest_s:
        # M8: this tool needs no typed input, so every argument is refused and never echoed or logged
        return run_secret_refusal(B, msg, private, secret=_secret(rest_s))
    if not private:
        chat_id = (msg.get("chat") or {}).get("id")
        if chat_id is None:
            chat_id = getattr(B, "CHAT_ID", None) or "group"
        if group_cooldown_hit(chat_id, frm.get("id")):
            B.log("tokenpage_group_cooldown")
            return True
        markup = {"inline_keyboard": [[{"text": ICON + " Open the Token Page Trainer", "url": deep_link()}]]}
        try:
            import guided_base as GB
            res = GB.send(B, msg, ICON + " The " + NAME + " runs in a private chat with me, so the group stays tidy. "
                          "Learn to read DexScreener, Solscan and the swap screen in a few minutes.", False,
                          "command:/tokenpage:group", markup=markup)
            mid = ((res or {}).get("result") or {}).get("message_id") if isinstance(res, dict) else None
            _schedule_group_delete(B, chat_id if chat_id != "group" else None, mid, cfg()["group_delete_seconds"])
        except Exception as e:  # noqa: BLE001
            B.log("tokenpage_error", error=type(e).__name__)
        return True
    uid = frm.get("id")
    if not uid:
        return False
    if _too_fast(uid, "start"):
        B.log("tokenpage_dm_cooldown")
        return True
    text, kb = home_screen()
    B.send(text, "private:/tokenpage", chat_id=(msg.get("chat") or {}).get("id") or uid, reply_markup=kb)
    return True


def on_callback(B, cb):
    data = str(cb.get("data") or "")
    frm = cb.get("from") or {}
    uid = frm.get("id")
    m = _CB_RE.fullmatch(data)
    if not m or not uid:
        _answer_cb(B, cb, "That button has expired. Type /tokenpage.")
        return True
    if not allowed(B, frm):
        _answer_cb(B, cb, "The trainer is switched off right now.")
        return True
    msg = cb.get("message") or {}
    if (msg.get("chat") or {}).get("type") != "private":
        try:
            B.act("answerCallbackQuery", "tokenpage_open_private", callback_query_id=cb.get("id"), url=deep_link())
        except Exception:  # noqa: BLE001
            sys.stderr.write("token_page_trainer: could not answer tap\n")
        return True
    if _too_fast(uid, data):
        _answer_cb(B, cb)   # L6: rejected taps are dropped quietly
        return True
    try:
        return _handle(B, cb, m)
    except Exception as e:  # noqa: BLE001
        B.log("tokenpage_error", error=type(e).__name__)
        _answer_cb(B, cb, "Something went wrong. Please try /tokenpage again.")
        return True


def _expired(B, cb):
    _answer_cb(B, cb, "That button has expired. Type /tokenpage.")
    return True


def _remember_market(uid, mk, status):
    with _lock:
        _shown_market[uid] = (mk, status, time.monotonic())
        _trim(_shown_market)


def _recall_market(uid):
    with _lock:
        v = _shown_market.get(uid)
    if v and time.monotonic() - v[2] < SHOWN_TTL:
        return v[0], v[1]
    return None, ("off" if not cfg()["live"] else "unavailable")


def _drill_day(code):
    """L4: the UTC day encoded in the drill button, so an answer after 00:00 UTC is graded on the order shown."""
    if not code:
        return None
    return day_from_code(code)


def _handle(B, cb, m):
    act = m.group(1)
    uid = (cb.get("from") or {}).get("id")
    if act == "home":
        _answer_cb(B, cb)
        text, kb = home_screen()
        _show(B, cb, text, kb, "tokenpage:home")
        return True
    if act.startswith("m:"):
        _answer_cb(B, cb)
        text, kb = module_screen(m.group(2))
        _show(B, cb, text, kb, "tokenpage:module")
        return True
    if act.startswith("s:"):
        mod, i, score = m.group(3), int(m.group(4)), int(m.group(5))
        if i >= steps_of(mod) or score > i:
            return _expired(B, cb)
        day = _drill_day(m.group(6))
        if m.group(6) and day is None:
            return _expired(B, cb)
        _answer_cb(B, cb)   # M5: acknowledge before any market read
        mk, status = (None, None)
        if mod == "live" and i == 0:
            mk, status = market_info()
            _remember_market(uid, mk, status)
        text, kb = step_screen(mod, i, score, mk, day, status)
        _show(B, cb, text, kb, "tokenpage:step")
        return True
    if act.startswith("a:"):
        mod, i, pick, score = m.group(7), int(m.group(8)), int(m.group(9)), int(m.group(10))
        if i >= steps_of(mod) or score > i:
            return _expired(B, cb)
        day = _drill_day(m.group(11))
        if m.group(11) and day is None:
            return _expired(B, cb)
        _answer_cb(B, cb)   # M5: acknowledge first
        mk, status = (None, None)
        if mod == "live" and i == 0:
            mk, status = _recall_market(uid)   # M5: grade against the card that was shown, no refetch
        text, kb, new = feedback_screen(mod, i, pick, score, mk, day, status)
        _answer_cb(B, cb, "\u2705" if new > score else "\u274C")
        _show(B, cb, text, kb, "tokenpage:feedback")
        return True
    if act.startswith("v:"):
        score = int(m.group(14))
        day = _drill_day(m.group(15))
        if score > 1 or day is None:
            return _expired(B, cb)
        _answer_cb(B, cb)
        ca = official_ca()
        text = ("\U0001F50E The official $CCAT contract address (mint):\n\n%s\n\nCompare the WHOLE address, including "
                "the middle, with the one you are about to use. The two FAKE lookalikes in the drill are broken up and "
                "marked, so never use them." % ca)
        kb = {"inline_keyboard": [[_btn("\u2B05\uFE0F Back to the drill", "s:live:1:%d:%s" % (score, m.group(15)))],
                                  [_btn("\U0001F3E0 Modules", "home")]]}
        _show(B, cb, text, kb, "tokenpage:reveal")
        return True
    if act.startswith("d:"):
        mod, score = m.group(12), int(m.group(13))
        if score > steps_of(mod):
            return _expired(B, cb)
        _answer_cb(B, cb)
        B.log("tokenpage_module_done", module=mod, score=score, steps=steps_of(mod))
        text, kb = done_screen(mod, score)
        _show(B, cb, text, kb, "tokenpage:done")
        return True
    _answer_cb(B, cb)
    return True


on_menu_callback = on_callback
