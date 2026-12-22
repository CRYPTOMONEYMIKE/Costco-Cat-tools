import json, re
B = "https://www.costcocat.com/post/"
CA = "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH"

def runs(text):
    out = []
    pat = re.compile(r"(\*\*[^*]+\*\*|\[[^\]]+\]\([^)]+\)|`[^`]+`)")
    for part in pat.split(text):
        if not part:
            continue
        dec = []
        if part.startswith("**"):
            part = part[2:-2]; dec.append({"type": "BOLD", "fontWeightValue": 700})
        elif part.startswith("["):
            m = re.match(r"\[([^\]]+)\]\(([^)]+)\)", part)
            part = m.group(1)
            dec.append({"type": "LINK", "linkData": {"link": {"url": m.group(2), "target": "SELF" if "costcocat.com" in m.group(2) else "BLANK"}}})
        elif part.startswith("`"):
            part = part[1:-1]; dec.append({"type": "BOLD", "fontWeightValue": 700})
        out.append({"type": "TEXT", "id": "", "nodes": [], "textData": {"text": part, "decorations": dec}})
    return out

def para(t=""):
    return {"type": "PARAGRAPH", "id": "", "nodes": runs(t) if t else [], "paragraphData": {"textStyle": {"textAlignment": "AUTO"}}}

def head(t, lvl=2):
    return {"type": "HEADING", "id": "", "nodes": runs(t), "headingData": {"level": lvl, "textStyle": {"textAlignment": "AUTO"}}}

def lst(items, ordered=False):
    return {"type": "ORDERED_LIST" if ordered else "BULLETED_LIST", "id": "", "nodes": [
        {"type": "LIST_ITEM", "id": "", "nodes": [para(i)]} for i in items]}

def quote(t):
    return {"type": "BLOCKQUOTE", "id": "", "nodes": [para(t)], "blockquoteData": {"indentation": 1}}

def divider():
    return {"type": "DIVIDER", "id": "", "nodes": [], "dividerData": {"lineStyle": "SINGLE", "width": "LARGE", "alignment": "CENTER"}}

def image(mid, w, h, alt):
    return {"type": "IMAGE", "id": "", "nodes": [], "imageData": {"containerData": {"width": {"size": "CONTENT"}, "alignment": "CENTER"}, "image": {"src": {"id": mid}, "width": w, "height": h}, "altText": alt}}

IMG = ("9d1798_7328f6b4e18f4ee0938adaa5450e62a9~mv2.jpg", 1518, 854, "Costco Cat ($CCAT) mascot in sunglasses and a red safety vest on a stack of boxes in a Warehouse, surrounded by gold coins")

def render(blocks):
    nodes = [image(*IMG), para()]
    for kind, *a in blocks:
        nodes.append({"p": para, "h2": lambda t: head(t, 2), "h3": lambda t: head(t, 3), "ul": lambda i: lst(i), "ol": lambda i: lst(i, True), "q": quote, "hr": divider}[kind](*a))
        if kind != "p":
            nodes.append(para())
    return {"nodes": nodes}

TOOLS = [
    "👯 `/twins $CCAT` (or a contract address): lists every coin using the same name or ticker. The official Costco Cat is always pinned at the top 📌",
    "🧪 `/check <CA>`: the full safety scan of a coin, including hidden Token-2022 traps and a short dev summary",
    "🕵️ `/dev <CA>`: shows who made a coin and how their earlier coins did",
    "🔗 `/link <url>`: checks a website for fake lookalike pages and phishing before you connect anything",
    "👛 `/wallet <public address>`: a read-only check of a Solana wallet (SOL balance, empty token accounts, leftover approvals, spam tokens)",
    "📦 `/bundle <CA>`: shows if early wallets grabbed a big chunk of a coin at launch, and if they still hold it",
    "📬 `/watch <CA>`: Watch Bot. Get a private DM if a coin's liquidity suddenly drops, its price swings hard, or its mint or freeze authority changes. `/unwatch` and `/watchlist` manage your list",
    "🧰 `/tools`: lists all the free tools in one place",
]

SAFETY_RULES = [
    "🔒 These tools are **read-only**. They only look at public blockchain info.",
    "🚫 **Never connect your wallet** to use them. They never ask you to.",
    "🙅 **Never share your seed phrase** or private key with anyone, anywhere. Nobody from Costco Cat will ever ask for it.",
    "🐱 Real teams never DM you first.",
    "✅ A clean check is not a guarantee. Always double-check.",
]

FOOTER = "Costco Cat ($CCAT) is a community meme coin and is **not affiliated with Costco Wholesale**. Not financial advice. DYOR. 🐾"

which = [
 ("p", "Lots of coins on Solana call themselves **CCAT**. Most of them are not Costco Cat. 😅 This page shows you the one real contract address and a free way to check any CCAT coin before you buy. 🐱"),
 ("h2", "✅ The ONLY official Costco Cat ($CCAT) contract address is:"),
 ("p", "**" + CA + "**"),
 ("ul", [
   "📌 Copy it from this page or from `/ca` in the Costco Cat Telegram group.",
   "🚫 Never copy a contract address from a DM, a reply, or a random post.",
   "🔍 Check it letter by letter. Copycats change just one or two characters.",
 ]),
 ("h2", "👯 Found a coin called CCAT?"),
 ("ol", [
   "Open the Costco Cat Telegram group: [t.me/costcopussycat](https://t.me/costcopussycat)",
   "Go to the 🔎 **Contract Scans** topic.",
   "Type `/twins $CCAT` (or paste the contract address after `/twins`).",
   "The official Costco Cat is always pinned at the top 📌. Every other CCAT coin is listed under it and marked **NOT official**.",
 ]),
 ("h2", "🕵️ Want to know who made a coin?"),
 ("p", "Type `/dev` followed by the contract address in 🔎 Contract Scans. It shows who created the coin and how their earlier coins did."),
 ("h2", "🔗 Got a link and not sure it's safe?"),
 ("p", "Type `/link` followed by the link, in any topic. It checks for fake lookalike websites and phishing before you connect a wallet."),
 ("h2", "🧰 More free tools in our Telegram bot"),
 ("p", "All of these run in **@CostcopussycatCCAT_bot** inside the Costco Cat Telegram group (use 🔎 Contract Scans unless noted). Watch Bot works best in a private chat with the bot. 🤖"),
 ("ul", TOOLS),
 ("h2", "🛡️ Simple safety rules"),
 ("ul", SAFETY_RULES),
 ("p", FOOTER),
 ("hr",),
 ("h2", "🔧 Technical details (for people who want more)"),
 ("h3", "Official token facts"),
 ("ul", [
   "**Name:** Costco Pussy Cat",
   "**Ticker:** CCAT",
   "**Chain:** Solana",
   "**Official contract address:** " + CA,
   "**Token program:** Classic SPL Token (not Token-2022)",
   "**Launchpad:** Meteora / EmberCurve bonding curve",
   "**Created:** 2026-09-21",
   "**Official chart:** [embercurve.fun/t/" + CA + "](https://embercurve.fun/t/" + CA + ")",
 ]),
 ("h3", "Why search engines can't be trusted to show the real one"),
 ("p", "On Dec 18, 2026 we searched \"CCAT\" on Jupiter (20 results), DexScreener (30 pairs) and GeckoTerminal (20 pools). None of the three searches returned the official Costco Cat. By the evening, combining all three sources found 27 other coins using the CCAT ticker or a \"Costco Cat\" style name. That's why our checker always pins the official contract address itself instead of trusting search ranking."),
 ("h3", "How /twins builds the list"),
 ("ol", [
   "Works out what you searched: a ticker, a name, or a contract address (a contract address is looked up to get its ticker and name).",
   "Searches Jupiter (lite-api.jup.ag/tokens/v2/search), DexScreener (latest/dex/search) and GeckoTerminal (search/pools) and merges the results by contract address.",
   "Keeps coins whose ticker matches exactly, or whose name matches.",
   "Sorts them oldest first, with age, liquidity, full contract address, and warning flags (tiny liquidity, under 1 day old).",
   "For any CCAT / $CCAT / \"Costco Cat\" search, or a search for the official contract address or any CCAT lookalike's contract address, puts the official Costco Cat contract address at the very top with the \"OFFICIAL Costco Cat\" badge.",
 ]),
 ("h3", "Related guides"),
 ("ul", [
   "[Which CCAT Is Costco Cat? How to Verify the Real Contract](" + B + "which-ccat-is-costco-cat-verify-contract)",
   "[Mint and Freeze Authority Check: Costco Cat ($CCAT)](" + B + "mint-freeze-authority-check-costco-cat-ccat)",
   "[What Is a Wallet Drainer? Costco Cat ($CCAT) Safety](" + B + "what-is-a-wallet-drainer-costco-cat)",
   "[How to Check a Website Before Connecting: Costco Cat ($CCAT)](" + B + "how-to-check-a-website-before-connecting-costco-cat)",
 ]),
]

wallet = [
 ("p", "Is your Solana wallet healthy? 🐱 Check it for free, without connecting anything. 👛"),
 ("h2", "✅ How to use it"),
 ("ol", [
   "Open Phantom or Solflare and tap **Receive**. Copy your **public** wallet address. ([What is a public wallet address?](" + B + "what-is-a-public-wallet-address-costco-cat))",
   "In the Costco Cat Telegram group, go to the 🔎 **Contract Scans** topic and type `/wallet` followed by your public address.",
   "Read the short answer at the top. The details are under it. 📋",
 ]),
 ("q", "🔒 **Only paste a PUBLIC address.** Never type your seed phrase or private key anywhere. This check never asks to connect your wallet and never asks you to sign anything."),
 ("h2", "📋 What the check tells you"),
 ("ul", [
   "💰 **SOL balance**: how much SOL the wallet holds.",
   "🫙 **Empty token accounts**: every token you trade leaves behind a small account. When it's empty, about 0.002 SOL is still locked inside it as \"rent\". Close the empty account and that SOL comes back to you. ([What is account rent?](" + B + "what-is-account-rent-on-solana-costco-cat))",
   "🔑 **Active token approvals (delegates)**: if an approval is still on, another address is allowed to move those tokens. If you don't know who it is, turn it off (revoke) in your wallet app. ([How to revoke a token approval](" + B + "how-to-revoke-solana-token-approval-costco-cat))",
   "🧹 **Spam and dust tokens**: junk tokens people send you. Some have links or QR codes inside. Don't open them.",
 ]),
 ("h2", "⚠️ Big safety warning"),
 ("ul", [
   "🚫 **NEVER connect your main wallet to a random \"free SOL reclaim\" or \"clean your wallet\" site.**",
   "🕳️ Fake reclaim sites are wallet drainers. One approval and your SOL and tokens are gone. ([What is a wallet drainer?](" + B + "what-is-a-wallet-drainer-costco-cat))",
   "✅ Only close empty accounts **inside your own wallet app** (Phantom and Solflare have a built-in clean-up option), or with an open-source tool you already trust. ([How to close an empty token account](" + B + "how-to-close-an-empty-token-account-costco-cat))",
   "🙅 Real teams never DM you first. Nobody from Costco Cat will ever ask for your seed phrase.",
 ]),
 ("h2", "🛡️ Read-only, always"),
 ("ul", SAFETY_RULES[:3]),
 ("h2", "🧰 More free tools in our Telegram bot"),
 ("p", "The wallet check runs in **@CostcopussycatCCAT_bot**. The same bot has more free tools in 🔎 Contract Scans. 🤖"),
 ("ul", TOOLS),
 ("p", "Holding Costco Cat? The official $CCAT contract address is **" + CA + "**. 📌"),
 ("p", FOOTER),
 ("hr",),
 ("h2", "🔧 Technical details (for people who want more)"),
 ("h3", "Data sources (all free, no keys, no wallet connection)"),
 ("ul", [
   "**SOL balance:** Public Solana RPC getBalance",
   "**Address type** (wallet vs token CA vs token account vs program): Public Solana RPC getAccountInfo (jsonParsed)",
   "**Classic SPL token accounts:** Public Solana RPC getTokenAccountsByOwner with program TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA (jsonParsed)",
   "**Token-2022 accounts:** Public Solana RPC getTokenAccountsByOwner with program TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb (jsonParsed)",
   "**Spam / junk labels:** Jupiter lite-api.jup.ag/tokens/v2/search (comma-separated mint batch, up to 100 per call)",
 ]),
 ("h3", "How each number is worked out"),
 ("ul", [
   "**Empty token accounts:** token accounts whose raw amount is 0 (wrapped SOL accounts are not counted).",
   "**Locked rent:** the exact sum of the lamports on those empty accounts, not an estimate. A standard account holds about 0.00203928 SOL, but Token-2022 accounts with extensions can hold a little more, so the real lamports are used.",
   "**Active approvals:** any token account with a non-null delegate. The reply lists the token, the delegate, and the delegated amount.",
   "**Close authority warning:** if an empty account has a close authority that is not the wallet itself, the reply warns the member to leave it alone.",
   "**Likely spam / junk:** token name or symbol looks like an ad or link (URLs, \"claim\", \"reward\", \"airdrop\", \"visit\"), the account is frozen by the token's creator, the token is not listed on Jupiter, or it is unverified with under $100 of liquidity.",
   "**Dust:** a non-empty, unverified token balance under 1 token.",
   "**Address check:** base58 decode must give exactly 32 bytes. Pasting a token CA gets a friendly \"this is a token contract, use /check\" note.",
 ]),
 ("h3", "Telegram behaviour (live since Dec 18, 2026)"),
 ("ul", [
   "`/wallet <public address>` works in 🔎 Contract Scans. Used elsewhere, the bot tells the member where to use it and does not delete their message.",
   "`/wallet` with an address is treated as a command, so the pasted-address moderation rule does not fire on it. A bare wallet address posted without `/wallet` is still handled by the existing rule.",
   "20-second cooldown per person.",
 ]),
 ("h3", "Privacy"),
 ("p", "Only the public address is sent to the public Solana RPC and Jupiter. Nothing is stored about you."),
 ("h3", "Related guides"),
 ("ul", [
   "[What Is Account Rent on Solana? Costco Cat ($CCAT)](" + B + "what-is-account-rent-on-solana-costco-cat)",
   "[How to Revoke a Solana Token Approval: Costco Cat ($CCAT)](" + B + "how-to-revoke-solana-token-approval-costco-cat)",
   "[How to Avoid Unlimited Token Approvals: Costco Cat ($CCAT)](" + B + "how-to-avoid-unlimited-token-approvals-costco-cat)",
   "[What Is a Wallet Drainer? Costco Cat ($CCAT) Safety](" + B + "what-is-a-wallet-drainer-costco-cat)",
   "[How to Hide Spam Tokens in Phantom: Costco Cat ($CCAT)](" + B + "how-to-hide-spam-tokens-phantom-costco-cat)",
 ]),
]

def seo(title, desc, kw):
    return {"tags": [
        {"type": "title", "children": title, "custom": True, "disabled": False},
        {"type": "meta", "props": {"name": "description", "content": desc}, "custom": True, "disabled": False},
    ], "settings": {"keywords": [{"term": k, "isMain": i == 0} for i, k in enumerate(kw)]}}

posts = [
  {"key": "which", "title": "Which CCAT Is Real? Official Costco Cat ($CCAT) Contract Address",
   "seoSlug": "which-ccat-is-real-costco-cat",
   "excerpt": "Lots of coins use the CCAT ticker. Here is the one official Costco Cat ($CCAT) contract address, plus a free way to check any CCAT coin before you buy.",
   "seoData": seo("Which CCAT Is Real? Official Costco Cat ($CCAT) Contract Address", "Lots of coins use the CCAT ticker. Here is the one official Costco Cat ($CCAT) contract address, plus a free way to check any CCAT coin before you buy.", ["which ccat is real", "official costco cat contract address", "ccat contract address", "costco cat copycat checker"]),
   "richContent": render(which)},
  {"key": "wallet", "title": "Solana Wallet Health Check: Free, Read-Only, No Wallet Connect",
   "seoSlug": "solana-wallet-health-check-costco-cat",
   "excerpt": "Check a public Solana wallet address for free in the Costco Cat Telegram bot: SOL balance, empty token accounts holding locked SOL, active token approvals, and spam tokens. Read-only. No wallet connect, ever.",
   "seoData": seo("Solana Wallet Health Check: Free, Read-Only, No Wallet Connect", "Check a public Solana wallet address for free: SOL balance, empty token accounts holding locked SOL, active token approvals, and spam tokens. Read-only. No wallet connect, ever.", ["solana wallet health check", "empty token accounts solana", "solana token approvals check", "costco cat wallet health check"]),
   "richContent": render(wallet)},
]
for p in posts:
    p["memberId"] = "9d1798ce-3dce-4fee-a222-b7b28bb4d9aa"
    p["media"] = {"wixMedia": {"image": {"id": IMG[0]}}, "displayed": False, "custom": True}
    p["language"] = "en"
json.dump(posts, open("posts.json", "w"), ensure_ascii=False, indent=1)
def text_of(n):
    s = n.get("textData", {}).get("text", "")
    return s + "".join(text_of(c) for c in n.get("nodes", []))
for p in posts:
    t = "\n".join(text_of(n) for n in p["richContent"]["nodes"])
    open(p["key"] + "_final.txt", "w").write(t)
    emojis = len(re.findall(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]", t))
    print(p["key"], "emojis:", emojis, "banned:", re.findall(r"(?i)scam|rug|fraud", t), "CA:", CA in t, "bot:", "@CostcopussycatCCAT_bot" in t, "backticks:", t.count("`"), "chars:", len(t))
