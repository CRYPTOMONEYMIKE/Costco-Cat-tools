#!/usr/bin/env python3
"""Lesson content for the Costco Cat Crypto Safety Academy (/cryptoacademy), Dec 30 2026.

Sourced from the Costco Cat crypto class (class/lessons.json: lessons 1, 2, 3, 4, 6, 7, 11, 13, 15, 16, 24, 25, 30,
33, 42, 47, 48, 54) and the /learn topics, shortened for one-screen lessons. Each lesson has 3 quiz questions with
4 options; "answer" is the index of the correct option as written here (the bot shuffles option order).
"more" lists /learn topic keys from config.json "lessons" that go deeper on the same subject.
"""

LESSONS = [
    {
        "n": 1, "short": "Wallet basics", "title": "\U0001F45B Wallet basics: keys, not coins",
        "body": (
            "A crypto wallet doesn't hold coins. Your coins live on the blockchain. The wallet holds the keys that prove "
            "they're yours.\n\n"
            "\u2022 Public address: like an email address. Safe to share so people can send to you.\n"
            "\u2022 Private key: like a password. Whoever has it controls the funds.\n\n"
            "Wallet apps like Phantom or Solflare (for Solana) store your keys and let you approve transactions. That's "
            "self-custody: no bank, no reset button, and nobody can undo a mistake.\n\n"
            "On an exchange account (like Coinbase or Kraken), the exchange holds the keys for you. Handy, but you're "
            "trusting them.\n\n"
            "Keep a little SOL in your wallet. Every Solana transaction pays a small network fee in SOL."
        ),
        "try": "Open your wallet app and find your public address. It never shows your private key unless you dig into settings. That's on purpose.",
        "more": ["gas"],
        "quiz": [
            {"q": "What does your wallet app actually store?",
             "options": ["Your coins", "Your keys", "A copy of the blockchain", "Your bank details"], "answer": 1,
             "explain": "Coins live on the blockchain. The wallet stores the keys that control them."},
            {"q": "Which one is safe to share?",
             "options": ["Private key", "Seed phrase", "Public address", "Wallet password"], "answer": 2,
             "explain": "Your public address is for receiving. Never share the private key or seed phrase."},
            {"q": "What is self-custody?",
             "options": ["An exchange holds your keys", "You hold your own keys", "A bank insures your coins", "Your coins are frozen"],
             "answer": 1, "explain": "Self-custody means you control the keys, and nobody can reverse your mistakes."},
        ],
    },
    {
        "n": 2, "short": "Seed phrase", "title": "\U0001F510 Seed phrase safety",
        "body": (
            "Your seed phrase (recovery phrase) is 12 or 24 words that can rebuild your whole wallet on any device. "
            "Anyone who has it owns everything in it.\n\n"
            "Rules that never change:\n"
            "\u2022 Never type it into a website, a form, a bot or a DM. The only place it ever goes is your own wallet "
            "app, downloaded from the official source, when you restore.\n"
            "\u2022 Never screenshot it or save it in notes, email or the cloud.\n"
            "\u2022 Write it on paper (or metal) and keep it somewhere safe and private.\n"
            "\u2022 No real admin, support team or app will ever ask for it.\n\n"
            "If anyone asks for your seed phrase, it's a scam. Every time. If you think it leaked, make a new wallet "
            "right away and move your funds there."
        ),
        "try": "Check where your seed phrase is stored right now. If it's a screenshot or in a notes app, write it on paper and delete the digital copy.",
        "more": ["wallet"],
        "quiz": [
            {"q": "Who should you give your seed phrase to?",
             "options": ["Group admins", "Wallet support", "A trusted website", "Nobody, ever"], "answer": 3,
             "explain": "Nobody legit will ever ask for it. Anyone who asks is trying to steal."},
            {"q": "What's the safest way to back it up?",
             "options": ["Screenshot", "Paper, kept private", "Email it to yourself", "Cloud notes"], "answer": 1,
             "explain": "Offline on paper or metal. Digital copies can be hacked or synced."},
            {"q": "You think your seed phrase leaked. What now?",
             "options": ["Wait and see", "Change the wallet password", "New wallet, move funds now", "Post it in chat"],
             "answer": 2,
             "explain": "A password change doesn't help. The seed rebuilds the wallet anywhere, so move funds to a fresh wallet fast."},
        ],
    },
    {
        "n": 3, "short": "Hot, cold, burner", "title": "\U0001F5C2\uFE0F Hot, cold & burner wallets",
        "body": (
            "Use more than one wallet, each with a job.\n\n"
            "\u2022 Hot wallet: an app on your phone or browser, always online. Handy for daily use. Keep only what "
            "you're actively using in it.\n"
            "\u2022 Cold storage: a hardware wallet keeps keys offline and makes you confirm on the device. Best for "
            "long-term holdings.\n"
            "\u2022 Burner wallet: a throwaway wallet for new sites, mints and airdrops. If it gets drained, you lose "
            "little.\n\n"
            "Each wallet should have its own seed phrase, stored offline. Buy hardware wallets only from the maker's "
            "official store, never second-hand."
        ),
        "try": "Write down what each of your wallets is for: daily, long-term, or burner. If one wallet does all three jobs, that's your first fix.",
        "more": [],
        "quiz": [
            {"q": "Where should long-term savings go?",
             "options": ["The hot wallet you trade with", "Cold storage like a hardware wallet", "A wallet a DM set up for you", "An exchange chat"],
             "answer": 1, "explain": "Offline keys are the hardest to steal."},
            {"q": "A burner wallet is for\u2026",
             "options": ["Life savings", "Risky new sites, small amounts", "Storing seed phrases", "Taxes"], "answer": 1,
             "explain": "It limits what a bad signature can cost you."},
            {"q": "Where should you buy a hardware wallet?",
             "options": ["Second-hand marketplace", "The maker's official store", "A seller who DMs you", "Anywhere cheap"],
             "answer": 1, "explain": "Used or resold devices can be tampered with."},
        ],
    },
    {
        "n": 4, "short": "Scam DMs", "title": "\U0001F3AD Scam DMs & fake support",
        "body": (
            "One of the most common ways people lose crypto in Telegram groups: a DM right after they ask a question.\n\n"
            "How it works:\n"
            "\u2022 You post \"my swap failed?\"\n"
            "\u2022 A \"support agent\" or \"admin\" DMs you within minutes.\n"
            "\u2022 They send a link to \"fix\", \"validate\" or \"sync\" your wallet, ask for your seed phrase, or ask "
            "to remote into your device.\n\n"
            "Facts:\n"
            "\u2022 Our admins never DM first.\n"
            "\u2022 Real support never asks for your seed phrase, private key or PIN, and never tells you to move your funds.\n"
            "\u2022 Scammers copy admin names and photos. Check the @username, not the name.\n"
            "\u2022 Never give remote access to someone who contacted you.\n\n"
            "Ask questions in the open group, where everyone can help. For wallet help, use the official app or its "
            "official support page."
        ),
        "try": "Open Telegram's privacy settings and limit who can add you to groups. It cuts down on scam invites.",
        "more": ["dms"],
        "quiz": [
            {"q": "Someone DMs you offering wallet support. What is it?",
             "options": ["Probably real help", "Almost certainly a scam", "An admin checking in", "A giveaway"], "answer": 1,
             "explain": "Our admins never DM first. Unsolicited support DMs are a classic scam."},
            {"q": "Best way to check if someone is really an admin?",
             "options": ["Their display name", "Their profile photo", "Their @username vs the group's admin list", "How friendly they are"],
             "answer": 2, "explain": "Names and photos are easy to copy. The @username and the group's admin list are what count."},
            {"q": "A \"helper\" asks to remotely control your device. You\u2026",
             "options": ["Allow it", "Say no: never give remote access to someone who contacted you", "Allow it for 5 minutes", "Share your screen only"],
             "answer": 1, "explain": "Remote access lets scammers fake problems and reach your accounts and wallets."},
        ],
    },
    {
        "n": 5, "short": "Drainers & approvals", "title": "\U0001F9F2 Drainers, signing & approvals",
        "body": (
            "A drainer is a fake site that tricks you into signing something that hands over your tokens. Often you "
            "sign the permission yourself, no seed phrase needed.\n\n"
            "Common bait: \"free airdrop claim\", \"mint now\", \"migrate your tokens\", or a copy of a real site with "
            "a slightly different link.\n\n"
            "\u2022 Read every wallet pop-up before you sign. If it warns you, or shows tokens leaving that you didn't "
            "expect, reject.\n"
            "\u2022 Some signatures are approvals: a permission that lets someone else move your tokens later. It can "
            "stay active after you close the tab, and disconnecting the site doesn't remove it. Revoke the ones you don't use.\n"
            "\u2022 On Ethereum-style chains this is a token approval. On Solana it can be a delegate, and most drains "
            "happen in the transaction itself, so revoking later won't undo a Solana drain.\n"
            "\u2022 On Solana, a drainer often tries to take everything in one transaction.\n"
            "\u2022 A confirmed transaction can't be undone.\n\n"
            "Use links only from official channels, and bookmark them. If you signed something bad, move what's left "
            "to a brand-new wallet right away."
        ),
        "try": "Bookmark the official sites you use most (like costcocat.com) so you never have to search or click random links for them.",
        "more": [],
        "quiz": [
            {"q": "How does a wallet drainer usually empty a wallet?",
             "options": ["By guessing your password", "By getting you to sign a transaction or approval", "By calling your bank", "By changing your PIN"],
             "answer": 1, "explain": "Drainers trick people into signing transactions or approvals that let them move tokens."},
            {"q": "Does disconnecting a site remove an approval you gave it?",
             "options": ["Yes, always", "No, approvals can stay active until revoked", "Only on mobile", "Only for NFTs"],
             "answer": 1, "explain": "Approvals can remain after disconnecting. Revoke the ones you don't use."},
            {"q": "Your wallet preview shows tokens leaving that you didn't expect. You\u2026",
             "options": ["Approve quickly", "Reject", "Approve and check later", "Refresh and approve"], "answer": 1,
             "explain": "Reject unexpected transactions. Confirmed transactions can't be undone."},
        ],
    },
    {
        "n": 6, "short": "Look-alike addresses", "title": "\U0001F9EC Look-alike & swapped addresses",
        "body": (
            "Two tricks change where your crypto goes.\n\n"
            "\u2022 Address poisoning: a scammer sends you a tiny or zero-value transfer from an address that starts and "
            "ends like one you really use. Later you copy it from your history by mistake.\n"
            "\u2022 Clipboard hijacking: malware on your device swaps an address you copied for the scammer's when you "
            "paste.\n\n"
            "Both work because most people only check the first and last few characters.\n\n"
            "Protect yourself:\n"
            "\u2022 Don't copy addresses from your transaction history.\n"
            "\u2022 Save trusted addresses in your wallet's address book, or get them straight from the person.\n"
            "\u2022 After pasting, check the whole address against the original.\n"
            "\u2022 For big amounts, send a small test first and confirm it arrived.\n"
            "\u2022 Install apps and extensions only from official sources."
        ),
        "try": "Open your wallet's history and look for tiny or zero-value transfers from addresses you don't recognise. Don't copy any address from there.",
        "more": [],
        "quiz": [
            {"q": "Why is checking only the first and last characters risky?",
             "options": ["It isn't", "Look-alike addresses are made to match the start and end", "The middle never changes", "Wallets hide the ends"],
             "answer": 1, "explain": "Poisoned addresses copy the start and end, so a quick glance can miss the difference."},
            {"q": "Safest place to copy a trusted address from?",
             "options": ["Your transaction history", "Your address book entry, or straight from the person", "A random reply", "A stranger's screenshot"],
             "answer": 1, "explain": "Saved or directly shared addresses avoid look-alikes planted in your history."},
            {"q": "What can clipboard-hijacking malware do?",
             "options": ["Speed up your wallet", "Swap a copied address for the scammer's", "Lower your fees", "Back up your seed"],
             "answer": 1, "explain": "It watches what you copy and replaces a crypto address with one the scammer controls."},
        ],
    },
    {
        "n": 7, "short": "The CA", "title": "\U0001F50E The contract address (CA) is everything",
        "body": (
            "On Solana, each token has a unique mint address, usually called the CA (contract address). The name and "
            "ticker are NOT unique. Anyone can launch a token with the same name in minutes.\n\n"
            "That's why copycats exist: same name, same logo, different CA.\n\n"
            "Before you trade any token:\n"
            "\u2022 Get the CA from the project's official channels.\n"
            "\u2022 Match the FULL address, not just the first and last few characters.\n"
            "\u2022 Paste the CA into your swap app instead of searching by name.\n\n"
            "For Costco Cat ($CCAT), /ca shows the official contract address."
        ),
        "try": "Type /ca and compare the full address to the one in your wallet's token details, character by character.",
        "more": ["verifyca"],
        "quiz": [
            {"q": "Is a token's ticker unique?",
             "options": ["Yes, always", "No, anyone can reuse it", "Only on Solana", "Only for big coins"], "answer": 1,
             "explain": "Tickers and names can be copied. Only the CA is unique."},
            {"q": "Safest way to find a token in a swap app?",
             "options": ["Search by name", "Pick the top result", "Paste the verified CA", "Use any link from DMs"], "answer": 2,
             "explain": "Paste the CA you verified from official channels."},
            {"q": "How much of the CA should you check?",
             "options": ["First 4 characters", "Last 4 characters", "The full address", "Just the logo"], "answer": 2,
             "explain": "Scammers make look-alike addresses. Match the whole thing."},
        ],
    },
    {
        "n": 8, "short": "DEX, CEX, slippage", "title": "\U0001F3EA DEX vs CEX & slippage",
        "body": (
            "\u2022 CEX (centralized exchange): a company like Coinbase or Kraken. You sign up, verify your ID, and "
            "they hold your coins.\n"
            "\u2022 DEX (decentralized exchange): you swap straight from your own wallet through on-chain pools. No "
            "sign-up, you keep your keys. On Solana: Raydium, Orca, Meteora and more.\n\n"
            "Jupiter is an aggregator: it checks many DEX pools and routes your swap for a better price. Most new "
            "memecoins only trade on DEXs and launchpads.\n\n"
            "Two numbers to check before every swap:\n"
            "\u2022 Price impact: how much your own trade moves the price. Bigger trade or smaller pool = bigger impact.\n"
            "\u2022 Slippage tolerance: the most extra you'll accept. Too low and swaps fail when the price moves fast. "
            "Too high and you can get a bad fill, and bots can sandwich your trade."
        ),
        "try": "In your swap app, open settings and find the slippage setting. Note whether it's on auto or a fixed number.",
        "more": ["dex", "slippage"],
        "quiz": [
            {"q": "Who holds your coins on a CEX?",
             "options": ["You", "The exchange", "The blockchain", "Nobody"], "answer": 1,
             "explain": "On a centralized exchange, the company holds custody."},
            {"q": "Slippage tolerance is\u2026",
             "options": ["A fee to the dev", "The max worse fill you'll accept", "Your profit target", "The token's tax"],
             "answer": 1, "explain": "It caps how far the final price can move from your quote."},
            {"q": "Risk of a very high slippage setting?",
             "options": ["Faster swaps only", "Bad fills and bot sandwiches", "Free tokens", "None"], "answer": 1,
             "explain": "High tolerance invites worse fills and MEV bots."},
        ],
    },
    {
        "n": 9, "short": "Liquidity & mcap", "title": "\U0001F4A7 Liquidity & market cap",
        "body": (
            "Liquidity is the money sitting in a token's trading pool (for example SOL + the token). It's what you "
            "trade against.\n\n"
            "\u2022 High liquidity: bigger trades barely move the price.\n"
            "\u2022 Low liquidity: small trades swing the price hard, and selling can cost you a lot.\n\n"
            "Whoever adds liquidity gets LP tokens. If the LP is burned or locked, that liquidity can't simply be "
            "pulled out. If not, the holder can remove it, which is one classic rug.\n\n"
            "Market cap = price \u00D7 circulating supply. A low price doesn't mean cheap: a $0.0001 token with 1 "
            "trillion tokens in circulation has a $100 million market cap.\n\n"
            "A big market cap sitting on a tiny pool is fragile."
        ),
        "try": "Look up any token on a chart site and compare its liquidity number with its market cap.",
        "more": ["liquidity", "mcap"],
        "quiz": [
            {"q": "Low liquidity means\u2026",
             "options": ["Trades barely move the price", "Small trades can swing the price hard", "No fees", "Guaranteed gains"],
             "answer": 1, "explain": "A shallow pool moves a lot on small orders."},
            {"q": "Why does burned or locked LP matter?",
             "options": ["It raises the price", "The liquidity can't simply be pulled", "It pays holders", "It's required by law"],
             "answer": 1, "explain": "Unlocked LP can be removed by its holder, a classic rug."},
            {"q": "A token costs $0.0001. On its own, that tells you\u2026",
             "options": ["It's cheap and must go up", "Very little: check the market cap", "It's a stablecoin", "It has a small supply"],
             "answer": 1, "explain": "Price alone means little. Market cap = price \u00D7 supply."},
        ],
    },
    {
        "n": 10, "short": "Mint & freeze", "title": "\U0001F511 Mint & freeze authority",
        "body": (
            "Solana tokens can keep special powers:\n\n"
            "\u2022 Mint authority: can create new tokens out of thin air, diluting everyone.\n"
            "\u2022 Freeze authority: can freeze token accounts so holders can't sell or move their tokens.\n\n"
            "If these are revoked (disabled), nobody can ever use them again. For a memecoin you usually want both "
            "revoked.\n\n"
            "Token-2022 tokens can add extensions, like transfer fees or a permanent delegate that can move or burn "
            "anyone's tokens. Worth checking too.\n\n"
            "Token scanners like RugCheck show these at a glance."
        ),
        "try": "Look up any token on RugCheck or a scanner you trust and find what it says about mint and freeze authority.",
        "more": [],
        "quiz": [
            {"q": "Mint authority lets someone\u2026",
             "options": ["Freeze wallets", "Create new tokens", "Lock liquidity", "Lower fees"], "answer": 1,
             "explain": "It can print more supply and dilute holders."},
            {"q": "An active freeze authority could\u2026",
             "options": ["Stop holders from selling", "Make the price go up", "Refund fees", "Nothing"], "answer": 0,
             "explain": "Frozen accounts can't transfer or sell."},
            {"q": "For a memecoin, you usually want these\u2026",
             "options": ["Active", "Revoked", "Hidden", "Doubled"], "answer": 1,
             "explain": "Revoked means nobody can use them."},
        ],
    },
    {
        "n": 11, "short": "Rugs & pump-dumps", "title": "\U0001F6A9 Rug pulls & pump and dumps",
        "body": (
            "A rug pull is when the people behind a token take the money and leave holders with something they can't "
            "sell for much.\n\n"
            "Common types:\n"
            "\u2022 Liquidity pull: unlocked LP removed from the pool.\n"
            "\u2022 Insider dump: big hidden bags sold at once.\n"
            "\u2022 Mint abuse: new tokens printed and sold.\n"
            "\u2022 Honeypot: you can buy but can't sell.\n\n"
            "Pump and dump: a group buys early, hypes the token with \"signals\", countdowns and \"next 100x\" posts, "
            "then sells to the people who buy late.\n\n"
            "Red flags: active mint or freeze authority, unlocked LP, a few wallets holding most of the supply, a "
            "bundled launch, fake volume, countdowns and big promises.\n\n"
            "No single check proves a token is safe. Red flags tell you where to look harder."
        ),
        "try": "Find a token that spiked 10x in an hour on a chart site. Look at its chart again a day later.",
        "more": ["liqdrain", "pumpdump", "bundles"],
        "quiz": [
            {"q": "A honeypot is a token you\u2026",
             "options": ["Can't buy", "Can buy but can't sell", "Get for free", "Stake for honey"], "answer": 1,
             "explain": "Buys work, sells are blocked."},
            {"q": "Which is a classic rug setup?",
             "options": ["Burned LP", "Unlocked LP held by the dev", "Revoked mint", "Many small holders"], "answer": 1,
             "explain": "Unlocked LP can be pulled."},
            {"q": "Who usually profits in a pump and dump?",
             "options": ["Late buyers", "Organizers who bought first", "Everyone equally", "The blockchain"], "answer": 1,
             "explain": "Organizers sell to the late buyers."},
        ],
    },
    {
        "n": 12, "short": "DYOR checklist", "title": "\U0001F393 Your DYOR checklist",
        "body": (
            "Put it all together. Before any memecoin trade:\n\n"
            "1. CA: from official channels, full match.\n"
            "2. Authorities: mint and freeze revoked?\n"
            "3. Liquidity: enough for your size? LP burned or locked?\n"
            "4. Holders: how much do the top 10 own, not counting the LP pool? Any single big wallet?\n"
            "5. Bundles and snipers: linked wallets, big first-block buys?\n"
            "6. Volume: real buyers, or wash trading?\n"
            "7. Socials: a real community, or copy-paste paid hype?\n"
            "8. Your plan: how much, when you take profit, and when you're wrong.\n\n"
            "A clean checklist is not a guarantee. Only use money you can afford to lose."
        ),
        "try": "Take one token and go through all 8 steps, writing a one-line answer for each.",
        "more": ["dyor"],
        "quiz": [
            {"q": "Step 1 of the checklist is\u2026",
             "options": ["Check the chart", "Verify the full CA", "Ask in DMs", "Buy first"], "answer": 1,
             "explain": "Everything starts with the right token."},
            {"q": "What should your plan include before you buy?",
             "options": ["Nothing, just vibes", "How much, when to take profit, when you're wrong", "A screenshot of your seed", "A friend's wallet"],
             "answer": 1, "explain": "Decide size, exits and your \"I'm wrong\" point before emotions kick in."},
            {"q": "A clean checklist means\u2026",
             "options": ["Guaranteed profit", "Fewer warning signs, still risky", "Buy as much as you can", "Ignore your plan"],
             "answer": 1, "explain": "Research lowers risk, it never removes it."},
        ],
    },
]

GOLDEN_RULES = [
    "Never share your seed phrase. Nobody legit will ask for it.",
    "Admins and real support never DM first.",
    "Your wallet holds keys, not coins, and nobody can undo a mistake.",
    "Keep savings in cold storage. Use a burner for new sites.",
    "Read every wallet pop-up. Reject anything you didn't expect.",
    "Check the whole address, and never copy one from your history.",
    "The CA is a token's only real ID. Match it in full.",
    "Check price impact and keep slippage sensible.",
    "Revoked authorities and locked LP lower risk. They don't remove it.",
    "No check is a guarantee. Have a plan. NFA, DYOR.",
]
