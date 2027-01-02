#!/usr/bin/env python3
"""/streak Daily Cat Streak for the Costco Cat ($CCAT) group bot (Dec 30 2026).

A daily trivia check-in that gives members a reason to come back every day:
- Every day (midnight to midnight Pacific time) there are 3 trivia questions, the same 3 for everyone, picked from a
  96-question bank (Costco Cat facts, wallet safety, Solana basics, crypto words, a little Costco fun). Each answer
  shows the right one with a one-line explanation, so it teaches as it plays.
- Finishing the day's questions is the check-in: the streak goes up by 1. Miss a day and it restarts, unless a
  streak freeze covers it. A freeze is earned every 7 days in a row (hold at most 2).
- Points: 10 per right answer + 5 for finishing + a streak bonus (1 per streak day, up to 10). Weekly board resets
  every Monday (Pacific). Badges at 3, 7, 14, 30, 60 and 100 days.
- Privacy: progress is saved per Telegram user id ONLY (no names, no usernames) in data/daily_streak.json. The board
  never shows names: everyone appears as a random cat nickname (re-rollable), and anyone can hide from the board or
  delete their streak. Nothing about a member is ever posted in the group except that nickname on the board.
- In the group: /streak (and the /tools button) only reply with one button to the private chat (per-user AND
  per-chat group-wide cooldown, so a raid can't flood the group);
  /streakboard posts the top 5 nicknames, rate-limited per user AND for the whole group, so it can't spam.
- A seed phrase or private key typed after a command is deleted and never echoed (dm_secret_guard + bip39_ratio via
  guided_tools._secret). Points only: no money, no crypto prizes, no wallets. Offline: no network calls.
Hooks into guided_tools.py (KEY, COMMANDS, MENU_BUTTON, mode(), run(), RUN_ON_OPEN) plus CALLBACK_PREFIX/on_callback.
"""
import json
import logging
import os
import random
import re
import secrets
import sys
import tempfile
import threading
import time
from datetime import date, datetime, timedelta, timezone

try:
    import fcntl
except ImportError:  # pragma: no cover - non-POSIX
    fcntl = None
try:
    from zoneinfo import ZoneInfo
    TZ = ZoneInfo("America/Vancouver")
except Exception:  # noqa: BLE001 - fall back to built-in Pacific rules that still follow daylight time
    TZ = None
    logging.getLogger(__name__).warning("daily streak: zoneinfo unavailable, using the built-in Pacific time rules")

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = "streak"
COMMANDS = ("streak", "dailycat", "streakboard")
CALLBACK_PREFIX = "dcs:"
CFG_PATH = os.path.join(HERE, "config.json")
STATE_PATH = os.path.join(HERE, "data", "daily_streak.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 20, "group_cooldown_seconds": 20,
            "board_group_cooldown_seconds": 600, "board_user_cooldown_seconds": 120}
COOLDOWN_LIMITS = (0.0, 86400.0)
PRUNE_AFTER_SECONDS = 180 * 86400   # rows not touched in 180+ days are dropped
CORRUPT_KEEP_SECONDS = 30 * 86400   # .corrupt-<time> copies are deleted after 30 days
LOCK_IDLE_SECONDS = 600             # idle per-user locks are dropped when the table grows past 5,000
MOD_EXEMPT = False
RUN_ON_OPEN = True
BOT_USERNAME = "CostcopussycatCCAT_bot"
ICON = "\U0001F525"
NAME = "Daily Cat Streak"
MENU_BUTTON = {"text": ICON + " Daily Cat Streak", "callback_data": KEY + ":open"}
FOOTER = "Just for fun: points only, no money or crypto prizes. NFA, DYOR. Not affiliated with Costco Wholesale."
PER_DAY = 3
PTS_CORRECT = 10
PTS_FINISH = 5
STREAK_BONUS_CAP = 10
FREEZE_EVERY = 7
FREEZE_MAX = 2
WEEKS_KEPT = 4
GROUP_BOARD_SIZE = 5
DM_BOARD_SIZE = 10
TAP_GAP_SECONDS = 0.6
BADGES = ((3, "\U0001F43E", "Kitten"), (7, "\U0001F6D2", "Cart Pusher"), (14, "\U0001F32D", "Hot Dog Combo"),
          (30, "\U0001F357", "Rotisserie Regular"), (60, "\U0001F4E6", "Bulk Buyer"), (100, "\U0001F451", "Executive Member"))
NICK_ADJ = ("Sleepy", "Brave", "Fluffy", "Sneaky", "Lucky", "Zoomy", "Chonky", "Clever", "Cozy", "Speedy", "Grumpy",
            "Happy", "Bold", "Calm", "Sassy", "Witty", "Jolly", "Swift", "Snuggly", "Mighty")
NICK_NOUN = ("Samples", "Rotisserie", "Hot Dog", "Bulk", "Cart", "Receipt", "Membership", "Checkout", "Pallet",
             "Muffin", "Churro", "Pizza", "Aisle", "Freezer", "Coupon", "Gas Bar")

_CB_RE = re.compile(r"^dcs:(home|play|next|board|how|nick|hide|show|reset|resetyes|a:([0-2]):([0-3]):([0-9a-f]{6}))$")
_lock = threading.RLock()
_user_locks = {}
_last_tap = {}
_group_last = {}
_board_last = {}        # chat id -> monotonic time of the last group /streakboard post
_group_chat_last = {}   # chat id -> monotonic time of the last group /streak reply
_user_lock_used = {}    # uid -> monotonic time the per-user lock was last handed out

# ---------- question bank: q, o = 4 options, a = index of the right one, e = one-line why ----------
QUESTIONS = (
    {"q": "How many $CCAT tokens exist in total?", "o": ["1,000,000,000", "21,000,000", "100,000,000,000", "Unlimited"], "a": 0,
     "e": "1 billion. Mint authority is disabled, so no more can ever be made."},
    {"q": "Which blockchain is Costco Cat ($CCAT) on?", "o": ["Ethereum", "Solana", "Bitcoin", "BNB Chain"], "a": 1,
     "e": "$CCAT is a Solana token."},
    {"q": "$CCAT's mint authority is disabled. What does that mean?", "o": ["Admins can print more", "Nobody can ever create new $CCAT", "The price can't go down", "You can't sell"], "a": 1,
     "e": "With mint authority disabled the supply is fixed forever. Anyone can check it on a Solana explorer."},
    {"q": "$CCAT's freeze authority is also disabled. So...", "o": ["No wallet's $CCAT can be frozen", "Tokens are locked forever", "Trading is paused", "Only admins can trade"], "a": 0,
     "e": "Freeze authority off means nobody can freeze your tokens in your wallet."},
    {"q": "Where should you get the official $CCAT contract address?", "o": ["A DM from \"support\"", "The first CCAT in a search", "costcocat.com and this group's pinned posts", "A random reply on X"], "a": 2,
     "e": "Copycat CCAT tokens exist. Only trust the official site and the group's pins."},
    {"q": "What do eligible $CCAT holders earn automatically?", "o": ["Free Costco memberships", "$COST rewards", "Cash dividends", "Nothing, ever"], "a": 1,
     "e": "Top holders earn $COST rewards from the 2% tax and trading fees. They depend on trading, so they're not guaranteed."},
    {"q": "About how much $CCAT do you need to hold to qualify for $COST rewards?", "o": ["1 token", "500", "50,000 (0.005% of supply)", "10,000,000"], "a": 2,
     "e": "At least 50,000 $CCAT and in the top 2,000 wallets. The creator wallet is excluded."},
    {"q": "Which launchpad did $CCAT launch on?", "o": ["pump.fun", "EmberCurve (Ember)", "Binance Launchpad", "Coinbase"], "a": 1,
     "e": "Costco Cat launched on the EmberCurve (Ember) launchpad."},
    {"q": "Will a real Costco Cat admin ever DM you first?", "o": ["Yes, for support", "Only big holders", "No, never", "Only on weekends"], "a": 2,
     "e": "Admins never DM first. A \"support\" DM is a scam, every time."},
    {"q": "Is Costco Cat part of Costco Wholesale?", "o": ["Yes, it's official", "No, it's a community meme coin", "Only in Canada", "It's Costco's stock"], "a": 1,
     "e": "Costco Cat is a community meme coin, not affiliated with Costco Wholesale."},
    {"q": "$CCAT's main pool is priced in which token?", "o": ["USDC", "BTC", "COST", "DOGE"], "a": 2,
     "e": "The pool trades against COST, so buying with SOL goes SOL to COST to $CCAT."},
    {"q": "Who should you share your seed phrase with?", "o": ["Group admins", "Wallet support", "Nobody, ever", "A close friend"], "a": 2,
     "e": "Whoever has your seed phrase owns your wallet. Nobody legit will ever ask for it."},
    {"q": "A wallet seed phrase is usually how many words?", "o": ["4", "12 or 24", "6", "100"], "a": 1,
     "e": "Most wallets use 12 or 24 words. Write them on paper and keep them offline."},
    {"q": "Which one is safe to share?", "o": ["Your seed phrase", "Your private key", "Your public wallet address", "Your wallet password"], "a": 2,
     "e": "Your public address (the Receive button) is fine to share. Keys and phrases never are."},
    {"q": "A DM from \"wallet support\" says to validate your wallet on a website. This is...", "o": ["Normal maintenance", "A scam", "Required once a year", "An airdrop"], "a": 1,
     "e": "Real wallets never ask you to validate or sync on a website. Block and report."},
    {"q": "A random token shows up in your wallet with a link to \"claim\" it. Best move?", "o": ["Click fast before it ends", "Ignore it and don't open the link", "Sell it right away", "Send it back"], "a": 1,
     "e": "Surprise tokens with claim links are bait for wallet drainers."},
    {"q": "Scammers send tiny transfers from lookalike addresses. What are they hoping for?", "o": ["You copy their fake address from your history", "You get rewards", "Your wallet gets faster", "You pay less fees"], "a": 0,
     "e": "That's address poisoning. Always copy addresses from the real source, never from your history."},
    {"q": "Before you send crypto, how much of the address should you check?", "o": ["Just the first 4 characters", "Just the last 4", "The whole address", "None, wallets check for you"], "a": 2,
     "e": "Lookalike addresses often match the start and end. Check the whole thing."},
    {"q": "Which 2FA is safest for your exchange account?", "o": ["Text message (SMS)", "Email codes", "An authenticator app or security key", "No 2FA"], "a": 2,
     "e": "SMS can be stolen with a SIM swap. Use an authenticator app or a security key."},
    {"q": "A site wants you to sign an unlimited token approval to get an airdrop. The risk?", "o": ["It's harmless", "It can let a drainer move your tokens", "It always gives free tokens", "It speeds up your wallet"], "a": 1,
     "e": "Unlimited approvals and unknown signatures are how drainers empty wallets."},
    {"q": "Someone says \"send me 1 SOL and I'll send 2 back\". What is it?", "o": ["A giveaway scam", "A real promo", "Staking", "An airdrop"], "a": 0,
     "e": "Nobody doubles your crypto. Anything you send is gone."},
    {"q": "What does a hardware wallet do?", "o": ["Makes coins go up", "Keeps your keys offline", "Mines Bitcoin", "Works as an exchange"], "a": 1,
     "e": "It keeps your private keys on a device that never goes online."},
    {"q": "Which coin pays transaction fees on Solana?", "o": ["ETH", "SOL", "COST", "USDT"], "a": 1,
     "e": "SOL is Solana's native coin and pays the network fees."},
    {"q": "Which of these is a Solana block explorer?", "o": ["Solscan", "MetaMask", "Bitcoin Core", "Excel"], "a": 0,
     "e": "Solscan lets anyone look up Solana wallets, tokens and transactions."},
    {"q": "What are tokens on Solana called?", "o": ["ERC-20", "BRC-20", "SPL tokens", "TRC-20"], "a": 2,
     "e": "SPL is Solana's token standard. ERC-20 is Ethereum's."},
    {"q": "What do Solana wallet addresses look like?", "o": ["They start with 0x", "Letters and numbers in Base58", "Only numbers", "Emojis"], "a": 1,
     "e": "Solana uses Base58. Addresses starting with 0x are Ethereum-style."},
    {"q": "Phantom and Solflare are...", "o": ["Exchanges", "Coins", "Solana wallet apps", "Blockchains"], "a": 2,
     "e": "Both are popular Solana wallets. Only download them from the official site or app store."},
    {"q": "A swap that goes through two pools (SOL to COST to $CCAT) is called a...", "o": ["Rug pull", "Multi-hop route", "Fork", "Airdrop"], "a": 1,
     "e": "A multi-hop route. Each hop has its own price and fee."},
    {"q": "What is the smallest unit of SOL called?", "o": ["Satoshi", "Gwei", "Lamport", "Wei"], "a": 2,
     "e": "1 SOL = 1,000,000,000 lamports."},
    {"q": "What is Bitcoin's maximum supply?", "o": ["21 million", "100 million", "1 billion", "No limit"], "a": 0,
     "e": "Bitcoin is capped at 21 million coins."},
    {"q": "What is the smallest unit of Bitcoin called?", "o": ["Lamport", "Satoshi", "Gwei", "Bit"], "a": 1,
     "e": "1 BTC = 100,000,000 satoshis (sats)."},
    {"q": "About how often does the Bitcoin halving happen?", "o": ["Every year", "Every 4 years", "Every 10 years", "Every month"], "a": 1,
     "e": "Every 210,000 blocks, which is roughly every 4 years."},
    {"q": "In what year was Bitcoin's first block mined?", "o": ["2001", "2009", "2013", "2017"], "a": 1,
     "e": "The genesis block was mined in January 2009."},
    {"q": "Who created Bitcoin?", "o": ["Vitalik Buterin", "Satoshi Nakamoto (a pseudonym)", "Elon Musk", "Satoshi Costco"], "a": 1,
     "e": "Satoshi Nakamoto is a pseudonym. The real identity is still unknown."},
    {"q": "Market cap is...", "o": ["Price x circulating supply", "How much the devs hold", "The daily volume", "The price of 1 token"], "a": 0,
     "e": "Market cap = price times circulating supply. A cheap price doesn't mean a small market cap."},
    {"q": "What does FDV stand for?", "o": ["Fast Deposit Value", "Fully Diluted Valuation", "Final Dev Vote", "Fee Discount Voucher"], "a": 1,
     "e": "Fully Diluted Valuation: price times the maximum supply."},
    {"q": "What is slippage in a swap?", "o": ["A fee to the devs", "The gap between the price you expect and the price you get", "A type of scam coin", "How fast a trade is"], "a": 1,
     "e": "Thin liquidity or big trades mean more slippage. Set a sensible max."},
    {"q": "What does DYOR mean?", "o": ["Do Your Own Research", "Don't Yell Or Rage", "Double Your Order Rate", "Deposit Your Own Rewards"], "a": 0,
     "e": "Check things yourself before you buy anything."},
    {"q": "What does NFA mean?", "o": ["New Fast Airdrop", "Not Financial Advice", "No Fees Applied", "Next Floor Ahead"], "a": 1,
     "e": "Not Financial Advice: posts are opinions, not instructions."},
    {"q": "What is a rug pull?", "o": ["A big price pump", "Devs pull the liquidity or dump and disappear", "A wallet upgrade", "A carpet NFT"], "a": 1,
     "e": "Locked or burned liquidity and a public team lower that risk, but always DYOR."},
    {"q": "What is a honeypot token?", "o": ["You can buy it but can't sell it", "It pays honey rewards", "It's always safe", "It has no supply"], "a": 0,
     "e": "Honeypot code blocks selling. A safety scan before buying helps catch it."},
    {"q": "What is a liquidity pool?", "o": ["A bank account", "Tokens locked in a pool so people can swap", "A mining farm", "A group chat"], "a": 1,
     "e": "Pools let you swap without an order book. More liquidity usually means less slippage."},
    {"q": "Where does the word \"HODL\" come from?", "o": ["A 2013 forum typo of \"hold\"", "A Bitcoin command", "A bank term", "A Costco aisle"], "a": 0,
     "e": "A famous 2013 Bitcoin forum post misspelled \"hold\" and it stuck."},
    {"q": "A stablecoin like USDC is designed to stay near...", "o": ["$0", "$1", "$100", "The price of Bitcoin"], "a": 1,
     "e": "Stablecoins aim to stay near $1 US. Even they can slip in rare cases."},
    {"q": "In crypto, a \"whale\" is...", "o": ["A wallet holding a large amount", "A scam bot", "A new coin", "A slow transaction"], "a": 0,
     "e": "Whales can move prices with big buys or sells."},
    {"q": "On Ethereum, transaction fees (gas) are paid in...", "o": ["SOL", "BTC", "ETH", "USDC"], "a": 2,
     "e": "Gas is paid in ETH. On Solana, fees are paid in SOL."},
    {"q": "Costco's famous hot dog and soda combo has cost how much in the US since 1985?", "o": ["$0.99", "$1.50", "$2.99", "$4.99"], "a": 1,
     "e": "$1.50, the same price for decades. A legend, like a good streak."},
    {"q": "Costco's US rotisserie chicken is famous for costing...", "o": ["$4.99", "$9.99", "$14.99", "$1.50"], "a": 0,
     "e": "$4.99 in the US for years. Prices differ by country."},
    # Dec 30 2026 (Kepler #2 review, Medium 2): 48 more questions so the bank covers 32 days before any question repeats.
    {"q": "Someone online offers to \"recover\" your lost crypto for an upfront fee. This is...", "o": ["A normal recovery service", "A recovery scam", "Required by the blockchain", "A tax refund"], "a": 1,
     "e": "Recovery scams target people who already lost money. Nobody can reverse blockchain transactions."},
    {"q": "Where is the safest place to keep your seed phrase?", "o": ["A photo on your phone", "A notes app in the cloud", "Written on paper or metal, stored offline", "An email to yourself"], "a": 2,
     "e": "Anything online or on a phone can be hacked. Keep it offline and private."},
    {"q": "A stranger asks to install remote-access software so they can \"help\" with your wallet. You should...", "o": ["Install it", "Say no and end the chat", "Share your screen only", "Give them your password instead"], "a": 1,
     "e": "Remote-access apps let scammers control your device and open your wallet."},
    {"q": "Your phone suddenly loses all signal and stops receiving texts. What could this be a sign of?", "o": ["A SIM swap attack", "A software update", "Low battery", "Good news"], "a": 0,
     "e": "In a SIM swap, scammers move your number to their SIM to grab SMS codes. Call your carrier."},
    {"q": "What should you do before downloading a crypto wallet app?", "o": ["Pick the one with the most ads", "Use a link from a DM", "Get it from the official website or official app store listing", "Download any file named wallet"], "a": 2,
     "e": "Fake wallet apps steal seed phrases. Check the developer name and the official site."},
    {"q": "A pop-up says your wallet needs an \"update\" and asks for your seed phrase. What is it?", "o": ["A real update", "A phishing scam", "A network upgrade", "A tax form"], "a": 1,
     "e": "Real wallet updates never ask for your seed phrase."},
    {"q": "Why is keeping a large amount of crypto on an exchange riskier than a wallet you control?", "o": ["Exchanges charge more fees", "If the exchange is hacked or freezes withdrawals, you can't move it", "Exchanges are slower", "It isn't riskier"], "a": 1,
     "e": "\"Not your keys, not your coins.\" On an exchange, the exchange controls the keys."},
    {"q": "What does \"not your keys, not your coins\" mean?", "o": ["You need two keys", "Whoever controls the private keys controls the coins", "Keys are optional", "Coins have no keys"], "a": 1,
     "e": "If someone else holds your keys, like an exchange or a scammer, they control your crypto."},
    {"q": "A website asks you to connect your wallet and then \"sign\" a message you don't understand. Best move?", "o": ["Sign it quickly", "Don't sign what you don't understand", "Sign twice to be safe", "Share your seed phrase instead"], "a": 1,
     "e": "Some signatures give permission to move your tokens. Only sign what you understand."},
    {"q": "What is a token approval?", "o": ["A price alert", "Permission for a smart contract to spend your tokens", "A tax receipt", "A wallet password"], "a": 1,
     "e": "Approvals let apps like swap sites move tokens. Revoke ones you no longer use."},
    {"q": "Why should you be careful with old token approvals?", "o": ["They slow down your phone", "A malicious or hacked contract with an approval can still move your tokens", "They expire into fees", "They change your address"], "a": 1,
     "e": "Leftover approvals are a common way drainers empty wallets later."},
    {"q": "A giveaway post says \"send crypto to verify your wallet\". What is it?", "o": ["A real giveaway", "A scam", "A wallet update", "An exchange rule"], "a": 1,
     "e": "Real giveaways never ask you to send crypto first."},
    {"q": "Scammers often copy a famous person's account to promote a fake giveaway. Best check?", "o": ["The profile picture", "The real handle and whether it's a reply from a random account", "The number of emojis", "How fast they reply"], "a": 1,
     "e": "Look at the exact handle. Impersonators often reply under real posts."},
    {"q": "What is phishing?", "o": ["A type of mining", "Tricking people into giving up passwords, keys or seed phrases", "A price chart pattern", "A staking reward"], "a": 1,
     "e": "Phishing uses fake sites, emails and messages that look real."},
    {"q": "Which link is most likely a phishing site?", "o": ["The official site you typed yourself", "A link in a surprise DM with a misspelled domain", "A bookmark you saved", "The group's pinned official link"], "a": 1,
     "e": "Misspelled lookalike domains are a classic phishing trick."},
    {"q": "Why is it risky to keep a screenshot of your seed phrase?", "o": ["It uses storage", "Photos can sync to the cloud or be stolen by malware", "Screenshots fade", "It isn't risky"], "a": 1,
     "e": "Cloud photo backups and malware can expose screenshots."},
    {"q": "What should you do if you think your seed phrase was exposed?", "o": ["Wait and see", "Move your funds to a new wallet with a new seed phrase right away", "Change your email password only", "Post it to ask for help"], "a": 1,
     "e": "Once a seed phrase is exposed, the only safe fix is a fresh wallet with a new phrase."},
    {"q": "What is a decentralized exchange (DEX)?", "o": ["A bank branch", "A platform where people swap tokens directly from their own wallets", "A crypto ATM", "A mining pool"], "a": 1,
     "e": "On a DEX you trade from your own wallet using smart contracts or pools."},
    {"q": "What is a centralized exchange (CEX)?", "o": ["A company that holds accounts and funds for its users", "A wallet with no company behind it", "A blockchain", "A type of token"], "a": 0,
     "e": "A CEX is run by a company that holds your funds, so you trust that company."},
    {"q": "What does \"gas\" mean on Ethereum?", "o": ["Fuel for mining rigs", "The fee paid to process a transaction", "A token burn", "A wallet brand"], "a": 1,
     "e": "Gas is the fee for computation on Ethereum, paid in ETH."},
    {"q": "About how long does a new Bitcoin block take on average?", "o": ["1 second", "10 minutes", "1 hour", "1 day"], "a": 1,
     "e": "Bitcoin targets about 10 minutes per block."},
    {"q": "What does a blockchain explorer let you do?", "o": ["Edit past transactions", "Look up public transactions, blocks and addresses", "Recover lost seed phrases", "Change token prices"], "a": 1,
     "e": "Explorers show public blockchain data. They can't change anything."},
    {"q": "Can a confirmed crypto transaction usually be reversed?", "o": ["Yes, within 24 hours", "No, confirmed transactions are final", "Yes, by calling support", "Only on weekends"], "a": 1,
     "e": "Blockchain transactions are final. Always double-check before sending."},
    {"q": "What is an NFT?", "o": ["A non-fungible token, a unique digital item on a blockchain", "A new fee type", "A stablecoin", "A type of wallet"], "a": 0,
     "e": "NFTs are unique tokens, unlike coins where each unit is the same."},
    {"q": "What is an airdrop in crypto?", "o": ["Tokens dropped from a plane", "Tokens sent or offered to many wallets, sometimes for free", "A network outage", "A price crash"], "a": 1,
     "e": "Real airdrops never ask for your seed phrase or an upfront payment."},
    {"q": "What does FOMO stand for?", "o": ["Fear Of Missing Out", "Free Offer Money Only", "Fast Order Market Open", "Funds On My Own"], "a": 0,
     "e": "FOMO is the urge to buy because others are, which often leads to bad entries."},
    {"q": "What does FUD stand for?", "o": ["Funds Under Dispute", "Fear, Uncertainty and Doubt", "Fast Upward Dump", "Free USD"], "a": 1,
     "e": "FUD is negative talk that spreads fear, sometimes to push prices down."},
    {"q": "What does ATH mean on a price chart?", "o": ["All-Time High", "Average Trade Hour", "After The Halving", "Auto Trade Hold"], "a": 0,
     "e": "ATH is the highest price an asset has ever reached."},
    {"q": "What is a bear market?", "o": ["A market where prices are falling for a long time", "A market for animal tokens", "A market that is closed", "A market with no fees"], "a": 0,
     "e": "A bear market is a long decline. A bull market is a long rise."},
    {"q": "What is dollar-cost averaging (DCA)?", "o": ["Buying all at once", "Investing a fixed amount on a regular schedule", "Selling everything", "Borrowing to buy"], "a": 1,
     "e": "DCA spreads buys over time so you don't rely on picking one perfect moment."},
    {"q": "What is a memecoin?", "o": ["A coin backed by gold", "A crypto token based on a joke, meme or internet culture", "A government currency", "A type of stablecoin"], "a": 1,
     "e": "Memecoins like $CCAT are driven by community and culture, and prices can swing a lot."},
    {"q": "What is a bridge in crypto?", "o": ["A tool that moves tokens between different blockchains", "A price chart", "A wallet password", "A type of exchange fee"], "a": 0,
     "e": "Bridges connect chains. They have been hacked before, so use well-known ones carefully."},
    {"q": "What is staking?", "o": ["Locking or delegating coins to help run a network, often for rewards", "Selling coins quickly", "Printing new coins", "Hiding coins"], "a": 0,
     "e": "Staking supports proof-of-stake networks. Rewards vary and aren't guaranteed."},
    {"q": "What kind of consensus does Solana use?", "o": ["Proof of work only", "Proof of stake, with proof of history for timing", "No consensus", "Voting by email"], "a": 1,
     "e": "Solana uses proof of stake plus proof of history, a way to order events in time."},
    {"q": "What is a validator?", "o": ["A node that checks transactions and helps add blocks", "A tax auditor", "A wallet password", "A price oracle only"], "a": 0,
     "e": "Validators verify transactions and keep the network running."},
    {"q": "What is a block in a blockchain?", "o": ["A batch of transactions recorded together", "A banned account", "A wallet type", "A price limit"], "a": 0,
     "e": "Blocks group transactions and link to the block before them, forming the chain."},
    {"q": "Why is it useful that blockchains are public?", "o": ["Anyone can check transactions and supplies", "Anyone can edit them", "Passwords are shown", "Fees are zero"], "a": 0,
     "e": "Public records let anyone verify things like token supply and mint authority."},
    {"q": "What does a token's \"circulating supply\" mean?", "o": ["The tokens currently available and held by the public", "The tokens burned", "The tokens in one wallet", "The daily volume"], "a": 0,
     "e": "Circulating supply is used with price to work out market cap."},
    {"q": "What is a token burn?", "o": ["Sending tokens to an unusable address so they leave circulation", "Losing a password", "A price increase", "A wallet update"], "a": 0,
     "e": "Burned tokens can't be spent again, which reduces supply."},
    {"q": "What is liquidity in a trading pool?", "o": ["How much is available to trade against", "The token's age", "The number of holders", "The website speed"], "a": 0,
     "e": "Low liquidity means bigger price moves and more slippage when you trade."},
    {"q": "What is a limit order?", "o": ["An order to trade only at a set price or better", "An order with no price", "A ban on trading", "A fee cap"], "a": 0,
     "e": "Limit orders wait for your price. Market orders fill right away at the current price."},
    {"q": "What is the main risk of using high leverage?", "o": ["Lower fees", "Small price moves can wipe out your position (liquidation)", "Slower trades", "No risk"], "a": 1,
     "e": "Leverage magnifies gains and losses. A small move against you can liquidate the position."},
    {"q": "What does a cold wallet mean?", "o": ["A wallet kept offline", "A wallet in a fridge", "An exchange account", "A frozen wallet"], "a": 0,
     "e": "Cold wallets keep keys offline, away from online attackers."},
    {"q": "What is a hot wallet?", "o": ["A wallet connected to the internet", "A wallet that earns heat", "A paper wallet", "A hardware device kept offline"], "a": 0,
     "e": "Hot wallets are convenient but more exposed, so keep only what you need in them."},
    {"q": "Which is a good password habit for crypto accounts?", "o": ["Reuse one password everywhere", "Use a unique, strong password for each account", "Use your birthday", "Share passwords with friends"], "a": 1,
     "e": "If one site leaks a reused password, attackers try it everywhere."},
    {"q": "A caller says they're from your bank or exchange and asks for your login code. You should...", "o": ["Read them the code", "Hang up and contact the company through its official app or site", "Give them your password", "Send crypto to verify"], "a": 1,
     "e": "Real companies don't call to ask for your codes. Hang up and use official channels."},
    {"q": "What is Costco's store brand called?", "o": ["Kirkland Signature", "Member's Mark", "Great Value", "President's Choice"], "a": 0,
     "e": "Kirkland Signature is Costco's own brand."},
    {"q": "Which of these is a well-known Costco food court item besides the hot dog combo?", "o": ["Rotisserie chicken", "Sushi burrito", "Lobster thermidor", "Escargot"], "a": 0,
     "e": "Costco's rotisserie chicken is a famous staple, sold whole and in food court items."},
)


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            top = json.load(f)
        section = top.get("daily_streak") if isinstance(top, dict) else None
        if isinstance(section, dict):
            c.update(section)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("daily streak config read failed: %s\n" % type(e).__name__)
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
    return ICON + " " + NAME + ": tap /streak to play today's 3 questions."


def redact_for_log(text):
    s = str(text or "").strip()
    m = re.match(r"(?i)^/(streak|dailycat|streakboard)(?:@\w+)?(?![A-Za-z0-9_])(.*)$", s, re.S)
    if m and m.group(2).strip():
        return "/" + m.group(1).lower() + " [input not logged]"
    return None


def mod_input_ok(rest):
    return False


def deep_link():
    return "https://t.me/%s?start=%s" % (BOT_USERNAME, KEY)


# ---------- time (Pacific days, Monday-start weeks) ----------
def _now():
    return time.time()


# Nov 1 2026 02:00 PDT = 09:00 UTC: British Columbia moved to permanent UTC-7 (no more fall-back).
_BC_PERMANENT_UTC7 = datetime(2026, 11, 1, 9)


def _nth_sunday(year, month, nth):
    first = date(year, month, 1)
    return first + timedelta(days=(6 - first.weekday()) % 7 + 7 * (nth - 1))


def _pacific_fallback(ts):
    """Pacific wall clock without zoneinfo: PST (UTC-8), PDT (UTC-7) from the 2nd Sunday of March to the 1st of November."""
    utc = datetime.fromtimestamp(ts, timezone.utc).replace(tzinfo=None)
    if utc >= _BC_PERMANENT_UTC7:   # BC stays on UTC-7 all year from Nov 1 2026 (tzdata 2026b)
        return utc - timedelta(hours=7)
    start = datetime.combine(_nth_sunday(utc.year, 3, 2), datetime.min.time()) + timedelta(hours=10)   # 02:00 PST
    end = datetime.combine(_nth_sunday(utc.year, 11, 1), datetime.min.time()) + timedelta(hours=9)     # 02:00 PDT
    return utc - timedelta(hours=7 if start <= utc < end else 8)


def today(ts=None):
    ts = _now() if ts is None else ts
    if TZ is not None:
        return datetime.fromtimestamp(ts, TZ).date()
    return _pacific_fallback(ts).date()


def day_str(d=None):
    return (d or today()).isoformat()


def _parse_day(s):
    try:
        return date.fromisoformat(str(s))
    except (TypeError, ValueError):
        return None


def week_key(d=None):
    y, w, _ = (d or today()).isocalendar()
    return "%d-W%02d" % (y, w)


# ---------- daily questions ----------
_CYCLE_PERMS = {}


def _cycle_perm(cycle, size):
    """A fresh shuffle of the whole bank for each cycle, so the next pass isn't in the same order or the same trios."""
    key = (cycle, size)
    perm = _CYCLE_PERMS.get(key)
    if perm is None:
        perm = list(range(size))
        random.Random("ccat-daily-streak-bank-v2:%d:%d" % (cycle, size)).shuffle(perm)  # noqa: S311  # nosec B311
        if len(_CYCLE_PERMS) > 64:
            _CYCLE_PERMS.clear()
        _CYCLE_PERMS[key] = perm
    return perm


def day_questions(d=None):
    """The same PER_DAY bank indexes for everyone on a given Pacific day. Each question shows up once per cycle of
    len/PER_DAY days, and every cycle uses a new shuffle (seeded with the cycle number), so the same 3-question set
    doesn't come back in the same order each cycle."""
    n = (d or today()).toordinal()
    size = len(QUESTIONS)
    cycle_len = max(1, size // PER_DAY)
    perm = _cycle_perm(n // cycle_len, size)
    start = (n % cycle_len) * PER_DAY
    return [perm[(start + k) % size] for k in range(PER_DAY)]


def option_order(salt, qi):
    order = list(range(4))
    random.Random("%s:%s" % (salt, qi)).shuffle(order)  # noqa: S311  # nosec B311 - answer button order only
    return order


# ---------- storage ----------
def _empty():
    return {"version": 1, "users": {}}


def _backup_path():
    return STATE_PATH + ".bak"


def _read_state(path):
    """Parse a state file. Raises FileNotFoundError, OSError (temporary read problems), or ValueError (bad content)."""
    with open(path, encoding="utf-8") as f:
        raw = f.read()
    try:
        d = json.loads(raw)
    except json.JSONDecodeError as e:
        raise ValueError("bad json: %s" % e) from e
    if isinstance(d, dict) and isinstance(d.get("users"), dict):
        return d
    raise ValueError("bad shape")


def _load_backup():
    try:
        return _read_state(_backup_path())
    except (OSError, ValueError):
        return None


def _restore_from_backup(reason):
    """The live file is unreadable or gone. Use the last good backup if there is one, else start empty."""
    bak = _load_backup()
    if bak is not None:
        sys.stderr.write("daily streak: state file %s, restored from backup\n" % reason)
        try:
            _write_json(STATE_PATH, bak)
        except OSError:
            pass
        return bak
    sys.stderr.write("daily streak: state file %s, no backup, starting empty\n" % reason)
    return _empty()


def _load():
    """Never turns a temporary read error into an empty state: OSError (PermissionError, I/O error...) is raised, so
    the tap shows "Something went wrong" and nothing is saved. Only real corruption (bad JSON or bad shape) moves the
    file aside, and then the last good backup is used if there is one."""
    try:
        return _read_state(STATE_PATH)
    except FileNotFoundError:
        if os.path.exists(_backup_path()):
            return _restore_from_backup("missing")
        return _empty()
    except ValueError as e:  # corrupt content (JSONDecodeError and UnicodeDecodeError are ValueErrors)
        bad = STATE_PATH + ".corrupt-%d" % int(time.time())
        try:
            os.replace(STATE_PATH, bad)
            os.chmod(bad, 0o600)
        except OSError:
            pass
        return _restore_from_backup("corrupt (%s)" % type(e).__name__)


def _write_json(path, d):
    """Atomic write: temp file in the same folder, fsync, chmod 600, rename."""
    folder = os.path.dirname(path)
    os.makedirs(folder, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".daily_streak_", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(d, f, separators=(",", ":"))
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _save(d):
    # Keep the previous good copy as a backup before replacing it (only if it still reads cleanly).
    try:
        prev = _read_state(STATE_PATH)
    except (OSError, ValueError):
        prev = None
    if prev is not None:
        try:
            _write_json(_backup_path(), prev)
        except OSError as e:
            sys.stderr.write("daily streak: backup write failed (%s)\n" % type(e).__name__)
    _write_json(STATE_PATH, d)
    _prune_corrupt_copies()


def _side_files():
    folder = os.path.dirname(STATE_PATH)
    base = os.path.basename(STATE_PATH)
    try:
        names = os.listdir(folder)
    except OSError:
        return []
    return [os.path.join(folder, n) for n in names if n.startswith(base + ".corrupt-")]


def _prune_corrupt_copies(now=None):
    """Delete .corrupt-<time> copies (they hold user ids) older than 30 days."""
    now = time.time() if now is None else now
    n = 0
    for path in _side_files():
        try:
            stamp = int(path.rsplit(".corrupt-", 1)[1])
        except (IndexError, ValueError):
            try:
                stamp = int(os.path.getmtime(path))
            except OSError:
                continue
        if now - stamp > CORRUPT_KEEP_SECONDS:
            try:
                os.unlink(path)
                n += 1
            except OSError:
                pass
    return n


def _forget_in_side_files(key):
    """After "Delete my streak", also remove that user id from the backup and any readable corrupt copies."""
    for path in [_backup_path()] + _side_files():
        try:
            d = _read_state(path)
        except (OSError, ValueError):
            continue
        if key in d["users"]:
            d["users"].pop(key, None)
            try:
                _write_json(path, d)
            except OSError:
                pass


class _FileLock:
    def __enter__(self):
        os.makedirs(os.path.dirname(STATE_PATH), exist_ok=True)
        self.f = open(STATE_PATH + ".lock", "a")  # noqa: SIM115
        if fcntl is not None:
            fcntl.flock(self.f, fcntl.LOCK_EX)
        return self

    def __exit__(self, *a):
        try:
            if fcntl is not None:
                fcntl.flock(self.f, fcntl.LOCK_UN)
        finally:
            self.f.close()


def _prune(d, now=None):
    now = int(_now()) if now is None else now
    users = d.get("users") or {}
    old = [k for k, u in users.items()
           if not isinstance(u, dict) or not isinstance(u.get("updated"), int) or now - u["updated"] > PRUNE_AFTER_SECONDS]
    for k in old:
        users.pop(k, None)
    return len(old)




def _nick_taken(users, uid_key, nick):
    name = nickname({"nick": nick})
    return any(k != uid_key and isinstance(v, dict) and nickname(v) == name for k, v in users.items())


def _fresh_nick(users, uid_key, avoid=None):
    """A random nickname no other saved member is using (falls back to any random one if all are taken)."""
    for _ in range(200):
        n = secrets.randbelow(10 ** 9)
        if (avoid is None or nickname({"nick": n}) != nickname({"nick": avoid})) and not _nick_taken(users, uid_key, n):
            return n
    return secrets.randbelow(10 ** 9)


def _new_user():
    now = int(_now())
    return {"streak": 0, "best": 0, "last_day": None, "days": 0, "freezes": 0, "week": {}, "total": 0, "badges": [],
            "today": None, "nick": secrets.randbelow(10 ** 9), "hidden": False, "started": now, "updated": now}


def _int(v, lo, hi, default):
    return max(lo, min(hi, v)) if isinstance(v, int) and not isinstance(v, bool) else default


def _clean_user(u):
    """Repair a stored row so a hand-edited or old file can never crash a screen."""
    base = _new_user()
    if not isinstance(u, dict):
        return base
    out = dict(base)
    for k in ("streak", "best", "days", "total"):
        out[k] = _int(u.get(k), 0, 10 ** 7, 0)
    out["freezes"] = _int(u.get("freezes"), 0, FREEZE_MAX, 0)
    out["nick"] = _int(u.get("nick"), 0, 10 ** 9, base["nick"])
    out["hidden"] = bool(u.get("hidden"))
    out["last_day"] = u.get("last_day") if _parse_day(u.get("last_day")) else None
    wk = u.get("week") if isinstance(u.get("week"), dict) else {}
    out["week"] = {str(k): _int(v, 0, 10 ** 7, 0) for k, v in wk.items() if re.match(r"^\d{4}-W\d{2}$", str(k))}
    names = {b[2] for b in BADGES}
    out["badges"] = [b for b in (u.get("badges") or []) if b in names] if isinstance(u.get("badges"), list) else []
    t = u.get("today")
    if (isinstance(t, dict) and _parse_day(t.get("day")) and isinstance(t.get("ans"), list)
            and len(t["ans"]) <= PER_DAY and all(isinstance(a, int) and 0 <= a < 4 for a in t["ans"])
            and isinstance(t.get("aid"), str) and re.match(r"^[0-9a-f]{6}$", t["aid"])
            and isinstance(t.get("salt"), int)):
        out["today"] = {"day": t["day"], "ans": list(t["ans"]), "aid": t["aid"], "salt": t["salt"],
                        "right": _int(t.get("right"), 0, PER_DAY, 0), "done": bool(t.get("done")),
                        "earned": _int(t.get("earned"), 0, 10 ** 4, 0), "note": str(t.get("note") or "")[:300]}
    for k in ("started", "updated"):
        out[k] = _int(u.get(k), 0, 10 ** 11, base[k])
    return out


def get_user(uid):
    with _lock, _FileLock():
        return _clean_user(_load()["users"].get(str(int(uid))))


def update_user(uid, fn):
    """Load, change with fn(u), save, all under the file lock. Returns what fn returns."""
    with _lock, _FileLock():
        d = _load()
        key = str(int(uid))
        is_new = key not in d["users"]
        u = _clean_user(d["users"].get(key))
        before = u["nick"]
        res = fn(u)
        if is_new or u["nick"] != before:
            if _nick_taken(d["users"], key, u["nick"]):
                u["nick"] = _fresh_nick(d["users"], key, avoid=before if u["nick"] != before else None)
        u["updated"] = int(_now())
        d["users"][key] = u
        _prune(d)
        _save(d)
        return res


def delete_user(uid):
    with _lock, _FileLock():
        d = _load()
        key = str(int(uid))
        had = d["users"].pop(key, None) is not None
        _prune(d)
        _save(d)
        _forget_in_side_files(key)
        # the backup written by _save is the pre-delete copy, so scrub it again after that write
        _forget_in_side_files(key)
        return had


def all_users():
    with _lock, _FileLock():
        return {k: _clean_user(v) for k, v in _load()["users"].items()}


# ---------- game rules ----------
def nickname(u):
    n = int(u.get("nick") or 0)
    a = NICK_ADJ[n % len(NICK_ADJ)]
    b = NICK_NOUN[(n // len(NICK_ADJ)) % len(NICK_NOUN)]
    return "%s %s Cat #%02d" % (a, b, (n // (len(NICK_ADJ) * len(NICK_NOUN))) % 100)


def live_streak(u, d=None):
    """The streak as it stands today: kept if the last check-in was today or yesterday, or if freezes cover the gap."""
    d = d or today()
    last = _parse_day(u.get("last_day"))
    if last is None:
        return 0
    gap = (d - last).days
    if gap <= 1:
        return u.get("streak", 0)
    return u.get("streak", 0) if gap - 1 <= u.get("freezes", 0) else 0


def complete_day(u, d, right):
    """Check in for day d with that many right answers. Returns (points, notes list). Idempotent per day."""
    ds = day_str(d)
    if u.get("last_day") == ds:
        return 0, []
    notes = []
    last = _parse_day(u.get("last_day"))
    if last is None or last > d:
        u["streak"] = 1
    else:
        gap = (d - last).days
        if gap == 1:
            u["streak"] += 1
        else:
            missed = gap - 1
            if 0 < missed <= u["freezes"]:
                u["freezes"] -= missed
                u["streak"] += 1
                notes.append("\u2744\uFE0F %d streak freeze%s used to cover %d missed day%s." % (
                    missed, "" if missed == 1 else "s", missed, "" if missed == 1 else "s"))
            else:
                if u["streak"] > 1:
                    notes.append("Your old %d-day streak ended. New streak starts today!" % u["streak"])
                u["streak"] = 1
    u["last_day"] = ds
    u["days"] += 1
    u["best"] = max(u["best"], u["streak"])
    if u["streak"] % FREEZE_EVERY == 0 and u["freezes"] < FREEZE_MAX:
        u["freezes"] += 1
        notes.append("\u2744\uFE0F %d days in a row: you earned a streak freeze (%d/%d)." % (u["streak"], u["freezes"], FREEZE_MAX))
    for need, icon, name in BADGES:
        if u["streak"] >= need and name not in u["badges"]:
            u["badges"].append(name)
            notes.append("%s New badge: %s (%d-day streak)" % (icon, name, need))
    pts = right * PTS_CORRECT + PTS_FINISH + min(u["streak"], STREAK_BONUS_CAP)
    wk = week_key(d)
    u["week"][wk] = u["week"].get(wk, 0) + pts
    u["week"] = {k: u["week"][k] for k in sorted(u["week"])[-WEEKS_KEPT:]}
    u["total"] += pts
    return pts, notes


def board_rows(users, wk=None):
    wk = wk or week_key()
    d = today()
    rows = [(k, u, u["week"].get(wk, 0)) for k, u in users.items() if u["week"].get(wk, 0) > 0]
    rows.sort(key=lambda r: r[0])
    rows.sort(key=lambda r: r[1].get("last_day") or "", reverse=True)   # ties: whoever played most recently first
    rows.sort(key=lambda r: (-r[2], -live_streak(r[1], d)))
    return rows


def board_text(limit, uid=None, group=False):
    users = all_users()
    rows = board_rows(users)
    shown = [r for r in rows if not r[1].get("hidden")]
    d = today()
    medals = ["\U0001F947", "\U0001F948", "\U0001F949"]
    lines = ["\U0001F3C6 Daily Cat Streak: this week's top cats", "(resets Monday, Pacific time)", ""]
    if not shown:
        lines.append("Nobody's on the board yet this week. Be the first!")
    for i, (_k, u, pts) in enumerate(shown[:limit]):
        tag = medals[i] if i < 3 else "%d." % (i + 1)
        lines.append("%s %s: %d pts \u00B7 %s %d" % (tag, nickname(u), pts, ICON, live_streak(u, d)))
    if uid is not None and not group:
        me = users.get(str(int(uid)))
        me_key = str(int(uid))
        on_board = any(r[0] == me_key for r in rows)
        lines.append("")
        if me is None or not on_board:
            lines.append("You're not on this week's board yet. Play today's questions to join!")
        elif me.get("hidden"):
            pts = next(r[2] for r in rows if r[0] == me_key)
            lines.append("You: %s, %d pts (hidden from the board)" % (nickname(me), pts))
        else:
            pos = next(i for i, r in enumerate(shown) if r[0] == me_key)
            lines.append("You: %s, #%d of %d, %d pts" % (nickname(me), pos + 1, len(shown), shown[pos][2]))
    lines += ["", "Names are random cat nicknames, never real names.", FOOTER]
    return "\n".join(lines)


# ---------- screens ----------
def _btn(text, data):
    return {"text": text, "callback_data": CALLBACK_PREFIX + data}


def _badge_line(u):
    got = [b for b in BADGES if b[2] in u["badges"]]
    if not got:
        return "Badges: none yet (first one at 3 days)"
    return "Badges: " + " ".join("%s %s" % (i, n) for _need, i, n in got)


def _next_badge(streak):
    for need, icon, name in BADGES:
        if streak < need:
            return "%d more day%s to %s %s" % (need - streak, "" if need - streak == 1 else "s", icon, name)
    return "You have every badge. Legend!"


def home_screen(u):
    d = today()
    s = live_streak(u, d)
    t = u.get("today") if (u.get("today") or {}).get("day") == day_str(d) else None
    flames = (" " + ICON * min(s, 5)) if s else ""
    lines = [ICON + " " + NAME, "",
             "Streak: %d day%s%s \u00B7 Best: %d" % (s, "" if s == 1 else "s", flames, u["best"]),
             "\u2744\uFE0F Freezes: %d/%d \u00B7 \u2B50 This week: %d pts \u00B7 All time: %d" % (
                 u["freezes"], FREEZE_MAX, u["week"].get(week_key(d), 0), u["total"]),
             _badge_line(u), "Next: " + _next_badge(s), ""]
    if u.get("last_day") == day_str(d):
        lines.append("\u2705 Done for today! Come back tomorrow to keep it going (new questions at midnight Pacific).")
        play = [_btn("\u2705 Today's done", "home")]
    elif t and t["ans"]:
        lines.append("You're %d of %d into today's questions." % (len(t["ans"]), PER_DAY))
        play = [_btn("\u25B6\uFE0F Keep going", "play")]
    else:
        if u.get("last_day") and s == 0 and u["streak"] > 1:
            lines.append("Your %d-day streak ended, but a new one starts with today's questions." % u["streak"])
        lines.append("Today's %d trivia questions are waiting. Answer them all to check in." % PER_DAY)
        play = [_btn("\u25B6\uFE0F Play today's trivia", "play")]
    lines += ["", FOOTER]
    kb = [play, [_btn("\U0001F3C6 Weekly board", "board"), _btn("\u2753 How it works", "how")],
          [_btn("\U0001F3AD My board name", "nick")]]
    return "\n".join(lines), {"inline_keyboard": kb}


def how_screen():
    lines = ["\u2753 How Daily Cat Streak works", "",
             "\u2022 Every day there are %d new trivia questions, the same for everyone. Answer all of them to check in." % PER_DAY,
             "\u2022 Each day you check in, your streak goes up by 1. Miss a day and it starts over.",
             "\u2022 \u2744\uFE0F Every %d days in a row you earn a streak freeze (hold up to %d). It covers a missed day automatically." % (FREEZE_EVERY, FREEZE_MAX),
             "\u2022 \u2B50 Points: %d per right answer, %d for finishing, plus 1 per streak day (up to %d)." % (PTS_CORRECT, PTS_FINISH, STREAK_BONUS_CAP),
             "\u2022 \U0001F3C6 The weekly board resets every Monday. You show up as a random cat nickname, never your real name.",
             "\u2022 Badges: " + ", ".join("%s %s (%d)" % (i, n, need) for need, i, n in BADGES), "",
             "Days run midnight to midnight Pacific time. Nobody here will ever ask for your seed phrase.", "", FOOTER]
    return "\n".join(lines), {"inline_keyboard": [[_btn("\u2B05\uFE0F Back", "home")]]}


def nick_screen(u):
    lines = ["\U0001F3AD Your board name", "", "On the weekly board you show up as:", "  " + nickname(u), "",
             "It's random, so nobody can tell who you are. Tap New nickname to roll another one.", "",
             "Board: " + ("hidden (your points still count, just not shown)" if u.get("hidden") else "shown")]
    vis = _btn("\U0001F440 Show me on the board", "show") if u.get("hidden") else _btn("\U0001F648 Hide me from the board", "hide")
    kb = [[_btn("\U0001F3B2 New nickname", "nick")], [vis], [_btn("\U0001F5D1\uFE0F Delete my streak", "reset")],
          [_btn("\u2B05\uFE0F Back", "home")]]
    return "\n".join(lines), {"inline_keyboard": kb}


def question_screen(u, qi):
    t = u["today"]
    q = QUESTIONS[day_questions(_parse_day(t["day"]))[qi]]
    order = option_order(t["salt"], qi)
    letters = "ABCD"
    lines = ["%s Question %d of %d" % (ICON, qi + 1, PER_DAY), "", q["q"], ""]
    lines += ["%s) %s" % (letters[i], q["o"][order[i]]) for i in range(4)]
    kb = [[_btn(letters[i], "a:%d:%d:%s" % (qi, i, t["aid"])) for i in range(4)], [_btn("\u2B05\uFE0F Back", "home")]]
    return "\n".join(lines), {"inline_keyboard": kb}


def feedback_screen(u, qi):
    t = u["today"]
    q = QUESTIONS[day_questions(_parse_day(t["day"]))[qi]]
    picked = t["ans"][qi]
    ok = picked == q["a"]
    lines = ["%s Question %d of %d" % (ICON, qi + 1, PER_DAY), "", q["q"], "",
             ("\u2705 Right! " if ok else "\u274C Not quite. ") + "Answer: " + q["o"][q["a"]], q["e"]]
    if t.get("done"):
        lines += ["", "\U0001F389 Checked in for today! %d of %d right, +%d pts." % (t["right"], PER_DAY, t["earned"]),
                  "%s Streak: %d" % (ICON, u["streak"])]
        if t.get("note"):
            lines += [t["note"]]
        lines += ["", "See you tomorrow. New questions at midnight Pacific."]
        kb = [[_btn("\U0001F3E0 My streak", "home"), _btn("\U0001F3C6 Weekly board", "board")]]
    else:
        kb = [[_btn("Next \u27A1\uFE0F", "next")]]
    return "\n".join(lines), {"inline_keyboard": kb}


# ---------- Telegram plumbing ----------
def _answer_cb(B, cb, text=None):
    try:
        p = {"callback_query_id": cb.get("id")}
        if text:
            p["text"] = text
        B.act("answerCallbackQuery", "streak_tap", **p)
    except Exception:  # noqa: BLE001
        sys.stderr.write("daily streak: could not answer tap\n")


_EDIT_GONE = ("message to edit not found", "message can't be edited", "message can\u2019t be edited",
              "message_id_invalid", "message to be edited not found", "message identifier is not specified")


def _show(B, cb, text, markup, why):
    """Edit the screen in place; only send a new message if the old one is gone (never stack duplicates on a 429)."""
    msg = cb.get("message") or {}
    chat_id = (msg.get("chat") or {}).get("id")
    mid = msg.get("message_id")
    if chat_id is not None and mid is not None:
        try:
            res = B.act("editMessageText", why, chat_id=chat_id, message_id=int(mid), text=text, reply_markup=markup,
                        link_preview_options={"is_disabled": True})
        except Exception as e:  # noqa: BLE001
            sys.stderr.write("daily streak: edit failed (%s), no new message sent\n" % type(e).__name__)
            return None
        if not isinstance(res, dict) or not res:
            B.log("streak_edit_failed", error="empty response")
            return res
        desc = str(res.get("description") or "").lower()
        if res.get("ok") or "not modified" in desc:
            return res
        if not any(g in desc for g in _EDIT_GONE):
            B.log("streak_edit_failed", error=desc[:80])
            return res
    uid = (cb.get("from") or {}).get("id")
    return B.send(text, why, chat_id=chat_id if chat_id is not None else uid, reply_markup=markup)


def _cooldown(cfg_key, default):
    try:
        v = float(cfg().get(cfg_key, default))
    except (TypeError, ValueError):
        v = float(default)
    return max(COOLDOWN_LIMITS[0], min(v, COOLDOWN_LIMITS[1]))


def _hit(store, k, secs):
    """True if this key was let through less than secs seconds ago (then the caller posts nothing)."""
    if secs <= 0 or k is None:
        return False
    now = time.monotonic()
    with _lock:
        last = store.get(k)
        if last is not None and now - last < secs:
            return True
        if len(store) > 5000:
            for old in [x for x, t in store.items() if now - t >= secs]:
                store.pop(old, None)
        store[k] = now
    return False


def _recent(store, k, secs, now):
    last = store.get(k)
    return secs > 0 and last is not None and now - last < secs


def _trim(store, secs, now):
    if len(store) > 5000:
        for old in [x for x, t in store.items() if now - t >= max(secs, 1.0)]:
            store.pop(old, None)


def _two_level_hit(user_store, user_key, user_secs, chat_store, chat_id, chat_secs):
    """Per-user AND per-chat limit. Stamps are only set when the reply is allowed, so a user blocked by the chat-wide
    limit isn't also put on their own cooldown."""
    now = time.monotonic()
    with _lock:
        if user_key[1] is not None and _recent(user_store, user_key, user_secs, now):
            return True
        if _recent(chat_store, chat_id, chat_secs, now):
            return True
        if user_key[1] is not None and user_secs > 0:
            _trim(user_store, user_secs, now)
            user_store[user_key] = now
        if chat_secs > 0:
            _trim(chat_store, chat_secs, now)
            chat_store[chat_id] = now
    return False


def group_cooldown_hit(uid, chat_id=None):
    """Group /streak reply: per-user limit AND a chat-wide limit (default 20 s), so a raid can't flood the group."""
    return _two_level_hit(_group_last, ("btn", uid), _cooldown("user_cooldown_seconds", 20),
                          _group_chat_last, chat_id, _cooldown("group_cooldown_seconds", 20))


def board_cooldown_hit(uid, chat_id=None):
    """Group /streakboard: a per-user AND a per-chat whole-group limit, so the board can't be spammed."""
    return _two_level_hit(_group_last, ("board", uid), _cooldown("board_user_cooldown_seconds", 120),
                          _board_last, chat_id, _cooldown("board_group_cooldown_seconds", 600))


def _user_lock(uid):
    with _lock:
        now = time.monotonic()
        lk = _user_locks.get(uid)
        if lk is None:
            if len(_user_locks) > 5000:
                # drop only idle, unheld locks, so no thread ever ends up with a different lock for the same user
                for k in [k for k, t in _user_lock_used.items() if now - t > LOCK_IDLE_SECONDS]:
                    old = _user_locks.get(k)
                    if old is not None and not old.locked():
                        _user_locks.pop(k, None)
                        _user_lock_used.pop(k, None)
            lk = _user_locks[uid] = threading.Lock()
        _user_lock_used[uid] = now
        return lk


def _too_fast(uid, data):
    now = time.monotonic()
    with _lock:
        last = _last_tap.get(uid)
        _last_tap[uid] = (data, now)
        if len(_last_tap) > 5000:
            _last_tap.clear()
    return bool(last and last[0] == data and now - last[1] < TAP_GAP_SECONDS)


def _secret(rest):
    s = str(rest or "").strip()
    if not s:
        return False
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(s) or dm_secret_guard._bip39_fallback(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("daily streak secret check failed: %s\n" % type(e).__name__)
    try:
        import guided_tools
        return bool(guided_tools._secret(s))
    except Exception:  # noqa: BLE001
        return len(s.split()) >= 12 or len(s) >= 64


_pasted_secret = _secret


def run_secret_refusal(B, msg, private):
    try:
        import guided_base as GB
        GB.delete(B, msg, private, "streak_secret_paste")
        GB.send(B, msg, "\U0001F6D1 STOP. That looks like a seed phrase or private key. I deleted it if I could. Never "
                "share it with anyone, not even a bot. Daily Cat Streak never needs anything typed, just tap the buttons.",
                private, "streak_secret_warning")
    except Exception as e:  # noqa: BLE001
        B.log("streak_error", error=type(e).__name__)
    B.log("streak_secret_refused", private=private)
    return True


def _cmd_of(msg):
    m = re.match(r"^\s*/([A-Za-z_]+)", str(msg.get("text") or msg.get("caption") or ""))
    return m.group(1).lower() if m else ""


# ---------- entry points ----------
def run(B, msg, rest, private):
    """/streak, /dailycat, /streakboard, /start streak or the menu button."""
    frm = msg.get("from") or {}
    if not allowed(B, frm):
        return False
    if rest and _secret(rest):
        return run_secret_refusal(B, msg, private)
    cmd = _cmd_of(msg)
    uid = frm.get("id")
    if not private:
        import guided_base as GB
        markup = {"inline_keyboard": [[{"text": ICON + " Play Daily Cat Streak", "url": deep_link()}]]}
        chat_id = (msg.get("chat") or {}).get("id")
        if cmd == "streakboard":
            if board_cooldown_hit(uid, chat_id):
                B.log("streak_board_cooldown")
                return True
            try:
                GB.send(B, msg, board_text(GROUP_BOARD_SIZE, group=True), False, "command:/streakboard:group", markup=markup)
            except Exception as e:  # noqa: BLE001
                B.log("streak_error", error=type(e).__name__)
            return True
        if group_cooldown_hit(uid, chat_id):
            B.log("streak_group_cooldown")
            return True
        try:
            GB.send(B, msg, ICON + " Tap below to play today's 3 Costco Cat trivia questions in a private chat with me "
                    "and keep your streak going.", False, "command:/streak:group", markup=markup)
        except Exception as e:  # noqa: BLE001
            B.log("streak_error", error=type(e).__name__)
        return True
    if not uid:
        return False
    chat_id = (msg.get("chat") or {}).get("id") or uid
    if cmd == "streakboard":
        B.send(board_text(DM_BOARD_SIZE, uid=uid), "private:/streakboard", chat_id=chat_id,
               reply_markup={"inline_keyboard": [[_btn("\U0001F3E0 My streak", "home")]]})
        return True
    with _user_lock(uid):
        text, kb = home_screen(get_user(uid))
    B.send(text, "private:/streak", chat_id=chat_id, reply_markup=kb)
    B.log("streak_open")
    return True


def on_callback(B, cb):
    data = str(cb.get("data") or "")
    frm = cb.get("from") or {}
    uid = frm.get("id")
    m = _CB_RE.match(data)
    if not m or not uid:
        _answer_cb(B, cb, "That button has expired. Type /streak.")
        return True
    if not allowed(B, frm):
        _answer_cb(B, cb, "Daily Cat Streak is switched off right now.")
        return True
    msg = cb.get("message") or {}
    if (msg.get("chat") or {}).get("type") != "private":
        try:
            B.act("answerCallbackQuery", "streak_open_private", callback_query_id=cb.get("id"), url=deep_link())
        except Exception:  # noqa: BLE001
            sys.stderr.write("daily streak: could not answer tap\n")
        return True
    if _too_fast(uid, data):
        _answer_cb(B, cb)
        return True
    with _user_lock(uid):
        try:
            return _handle(B, cb, m, uid)
        except Exception as e:  # noqa: BLE001
            B.log("streak_error", error=type(e).__name__)
            _answer_cb(B, cb, "Something went wrong. Please try /streak again.")
            return True


def _start_or_resume(u):
    """Make sure today's round exists. Returns the question index to show, or None when today is already done."""
    ds = day_str()
    if u.get("last_day") == ds:
        return None
    t = u.get("today")
    if not t or t.get("day") != ds:
        u["today"] = {"day": ds, "ans": [], "aid": secrets.token_hex(3), "salt": secrets.randbelow(10 ** 9),
                      "right": 0, "done": False, "earned": 0, "note": ""}
    return len(u["today"]["ans"]) if len(u["today"]["ans"]) < PER_DAY else None


def _answer(u, qi, pos, aid):
    t = u.get("today")
    if not t or t.get("day") != day_str() or t.get("aid") != aid:
        return "stale"
    if qi != len(t["ans"]):
        return "old"
    q = QUESTIONS[day_questions(_parse_day(t["day"]))[qi]]
    picked = option_order(t["salt"], qi)[pos]
    t["ans"].append(picked)
    if picked == q["a"]:
        t["right"] += 1
    if len(t["ans"]) >= PER_DAY:
        pts, notes = complete_day(u, _parse_day(t["day"]), t["right"])
        t["done"], t["earned"], t["note"] = True, pts, "\n".join(notes)[:300]
    return "ok"


def _handle(B, cb, m, uid):
    what = m.group(1)
    if what in ("home", "how", "board"):
        _answer_cb(B, cb)
        if what == "home":
            text, kb = home_screen(get_user(uid))
        elif what == "how":
            text, kb = how_screen()
        else:
            text, kb = board_text(DM_BOARD_SIZE, uid=uid), {"inline_keyboard": [[_btn("\u2B05\uFE0F Back", "home")]]}
        _show(B, cb, text, kb, "streak:" + what)
        return True
    if what in ("nick", "hide", "show"):
        def _set(u):
            if what == "nick":
                u["nick"] = secrets.randbelow(10 ** 9)
            else:
                u["hidden"] = what == "hide"
            return u
        u = update_user(uid, _set)
        _answer_cb(B, cb, {"nick": "New nickname: " + nickname(u), "hide": "Hidden from the board",
                           "show": "You're on the board again"}[what])
        text, kb = nick_screen(u)
        _show(B, cb, text, kb, "streak:" + what)
        return True
    if what == "reset":
        _answer_cb(B, cb)
        _show(B, cb, "\U0001F5D1\uFE0F Delete your whole Daily Cat Streak? Your streak, points, badges and freezes are "
              "removed for good.", {"inline_keyboard": [[_btn("Yes, delete it", "resetyes"), _btn("No, keep it", "home")]]},
              "streak:reset")
        return True
    if what == "resetyes":
        delete_user(uid)
        _answer_cb(B, cb, "Deleted")
        text, kb = home_screen(_clean_user(None))
        _show(B, cb, "\u2705 Your streak was deleted.\n\n" + text, kb, "streak:deleted")
        return True
    if what in ("play", "next"):
        qi, u = update_user(uid, lambda u: (_start_or_resume(u), u))
        if qi is None:
            _answer_cb(B, cb, "You're done for today. Come back tomorrow!")
            text, kb = home_screen(u)
            _show(B, cb, text, kb, "streak:done")
            return True
        _answer_cb(B, cb)
        text, kb = question_screen(u, qi)
        _show(B, cb, text, kb, "streak:q")
        return True
    qi, pos, aid = int(m.group(2)), int(m.group(3)), m.group(4)   # answer: a:<qi>:<shown position>:<aid>
    res, u = update_user(uid, lambda u: (_answer(u, qi, pos, aid), u))
    if res == "stale":
        _answer_cb(B, cb, "That question is from another day. Tap Play for today's.")
        text, kb = home_screen(u)
        _show(B, cb, text, kb, "streak:stale")
        return True
    if res == "old":
        _answer_cb(B, cb, "You already answered that one.")
        return True
    ok = u["today"]["ans"][qi] == QUESTIONS[day_questions(_parse_day(u["today"]["day"]))[qi]]["a"]
    _answer_cb(B, cb, "\u2705 Right!" if ok else "\u274C Not quite")
    text, kb = feedback_screen(u, qi)
    _show(B, cb, text, kb, "streak:feedback")
    if u["today"].get("done"):
        B.log("streak_checkin", streak=u["streak"])
    return True
