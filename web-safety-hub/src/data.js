// Costco Cat Web Safety Hub — offline reference data (no network, no external URLs).
"use strict";

// Brand -> official registrable domains (host equals or is a subdomain of one of these).
const OFFICIAL_BRANDS = {
  "Zoom": ["zoom.us", "zoom.com", "zoomgov.com"],
  "Microsoft Teams": ["teams.microsoft.com", "teams.live.com", "teams.microsoft.us"],
  "Google Meet": ["meet.google.com"],
  "Calendly": ["calendly.com"],
  "Webex": ["webex.com"],
  "Discord": ["discord.com", "discord.gg", "discordapp.com"],
  "Telegram": ["t.me", "telegram.org", "telegram.me"],
  "Phantom": ["phantom.app", "phantom.com"],
  "Jupiter": ["jup.ag"],
  "Uniswap": ["uniswap.org"],
  "Costco Cat": ["costcocat.com"],
  "MetaMask": ["metamask.io"],
  "Ledger": ["ledger.com"],
  "OpenSea": ["opensea.io"],
  "Magic Eden": ["magiceden.io"],
  "Raydium": ["raydium.io"],
  "Pump.fun": ["pump.fun"],
  "Hyperliquid": ["hyperliquid.xyz"],
  "Polymarket": ["polymarket.com"],
  "Solflare": ["solflare.com"],
  "Aave": ["aave.com"],
  "Lido": ["lido.fi"],
  "Solana": ["solana.com"],
  "Ethereum": ["ethereum.org"]
};

// Keyword (letters/digits only) -> brand. Short keywords need word boundaries.
const BRAND_KEYWORDS = {
  zoom: "Zoom", msteams: "Microsoft Teams", microsoftteams: "Microsoft Teams", teams: "Microsoft Teams",
  googlemeet: "Google Meet", gmeet: "Google Meet", calendly: "Calendly", webex: "Webex",
  discord: "Discord", telegram: "Telegram", phantom: "Phantom", jupiter: "Jupiter", jupuary: "Jupiter",
  uniswap: "Uniswap", costcocat: "Costco Cat", metamask: "MetaMask", ledger: "Ledger", opensea: "OpenSea",
  magiceden: "Magic Eden", raydium: "Raydium", pumpfun: "Pump.fun", hyperliquid: "Hyperliquid",
  polymarket: "Polymarket", solflare: "Solflare",
  wormhole: "Wormhole", acrossbridge: "Across", portalbridge: "Wormhole", debridge: "deBridge", stargate: "Stargate / LayerZero",
  layerzero: "Stargate / LayerZero", mayan: "Mayan", superbridge: "Base Bridge", arbitrum: "Arbitrum Bridge",
  optimism: "Optimism Bridge"
};
const SHORT_KEYWORDS = { meet: "Google Meet", jup: "Jupiter" };

const OFFICIAL_BRIDGES = {
  "Wormhole": ["portalbridge.com", "wormhole.com"],
  "Across": ["across.to"],
  "deBridge": ["debridge.finance"],
  "Stargate / LayerZero": ["stargate.finance", "layerzero.network"],
  "Relay": ["relay.link"],
  "Mayan": ["mayan.finance"],
  "Jupiter Bridge": ["jup.ag"],
  "Base Bridge": ["bridge.base.org", "superbridge.app"],
  "Arbitrum Bridge": ["bridge.arbitrum.io"],
  "Optimism Bridge": ["app.optimism.io", "superbridge.app"],
  "Hop": ["hop.exchange"],
  "Circle CCTP": ["circle.com"]
};

// Shared-hosting / user-content roots: anyone can host a page there, so a subdomain is NOT the brand.
const SHARED_HOSTING = ["sites.google.com", "docs.google.com", "drive.google.com",
  "storage.googleapis.com", "github.io", "web.app", "firebaseapp.com", "vercel.app", "netlify.app",
  "pages.dev", "workers.dev", "glitch.me", "repl.co", "wixsite.com", "weebly.com", "blogspot.com",
  "000webhostapp.com", "ipfs.io", "cloudfront.net", "amazonaws.com", "azurewebsites.net", "herokuapp.com",
  "onrender.com", "surge.sh", "notion.site", "framer.app", "webflow.io", "translate.goog"];

const RISKY_TLDS = new Set(["xyz", "top", "click", "site", "online", "live", "vip", "icu", "buzz", "win",
  "cfd", "sbs", "shop", "club", "info", "pro", "pw", "tk", "ml", "ga", "cf", "gq", "work", "support",
  "cc", "lol", "rest", "bond", "cyou", "monster", "quest"]);

const SHORTENERS = new Set(["bit.ly", "tinyurl.com", "t.co", "rb.gy", "cutt.ly", "shorturl.at", "is.gd",
  "rebrand.ly", "ow.ly", "buff.ly", "tiny.cc", "soo.gd", "short.io", "lnkd.in", "s.id"]);

const BAIT_WORDS = ["claim", "airdrop", "eligibility", "eligible", "rewards", "reward", "season", "allocation",
  "verify", "checker", "drop", "bonus", "refund", "migrate", "snapshot", "redeem", "mint", "unlock", "gift"];

const DRAIN_PRIMARY_TYPES = {
  permit: "ERC-20 gasless Permit: lets a spender move your tokens WITHOUT an on-chain approval transaction.",
  permitsingle: "Permit2 PermitSingle: grants a spender gasless permission to transfer your tokens.",
  permitbatch: "Permit2 PermitBatch: lets a spender sweep MULTIPLE tokens in one signature.",
  permittransferfrom: "Permit2 PermitTransferFrom: immediately authorizes pulling tokens out of your wallet.",
  permitwitnesstransferfrom: "Permit2 Witness Transfer: immediately authorizes pulling tokens out of your wallet.",
  permitbatchtransferfrom: "Permit2 Batch Transfer: sweeps MULTIPLE tokens out of your wallet at once.",
  ordercomponents: "Seaport NFT order: commonly abused by drainers to take your NFTs for 0 ETH.",
  bulkorder: "Seaport BulkOrder: can list ALL your NFTs for free in a single signature.",
  order: "Marketplace order signature: can sell your NFTs or tokens for almost nothing.",
  listing: "NFT listing signature: can list your NFTs at a drainer price.",
  setapprovalforall: "SetApprovalForAll: gives an operator full control over an entire NFT collection.",
  delegation: "Delegation: can hand control of spending or voting to another address.",
  safetx: "Safe / multisig transaction: check carefully for delegatecall.",
  metatransaction: "Meta-transaction: runs arbitrary actions on your behalf.",
  forwardrequest: "Forward request: runs arbitrary calls on your behalf."
};

// Canonical token registry. EVM addresses stored lowercase; Solana mints are case-sensitive.
const CANONICAL_TOKENS = {
  USDC: [["Solana", "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v", "Circle native USDC"],
    ["Ethereum", "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48", "Circle native USDC"],
    ["Base", "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913", "Circle native USDC"],
    ["Arbitrum", "0xaf88d065e77c8cc2239327c5edb3a432268e5831", "Circle native USDC"],
    ["Optimism", "0x0b2c639c533813f4aa9d7837caf62653d097ff85", "Circle native USDC"],
    ["Polygon", "0x3c499c542cef5e3811e1192ce70d8cc03d5c3359", "Circle native USDC"]],
  USDT: [["Solana", "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB", "Tether native USDT"],
    ["Ethereum", "0xdac17f958d2ee523a2206206994597c13d831ec7", "Tether native USDT"],
    ["Arbitrum", "0xfd086bc7cd5c481dcc9c85ebe478a1c0b69fcbb9", "USDT0 / canonical"],
    ["Optimism", "0x94b008aa00579c1307b0ef2c499ad98a8ce58e58", "Canonical bridged USDT"],
    ["Polygon", "0xc2132d05d31c914a87c6611c10748aeb04b58e8f", "Canonical PoS USDT"]],
  WBTC: [["Ethereum", "0x2260fac5e5542a773aa44fbcfedf7c193bc2c599", "BitGo canonical WBTC"],
    ["Arbitrum", "0x2f2a2543b76a4166549f7aab2e75bef0aefc5b0f", "Canonical Arbitrum WBTC"],
    ["Optimism", "0x68f180fcce6836688e9084f035309e29bf0a2095", "Canonical Optimism WBTC"],
    ["Polygon", "0x1bfd67037b42cf73acf2047067bd4f2c47d9bfd6", "Canonical Polygon WBTC"]],
  WETH: [["Ethereum", "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2", "Canonical WETH9"],
    ["Base", "0x4200000000000000000000000000000000000006", "Canonical OP-Stack WETH"],
    ["Optimism", "0x4200000000000000000000000000000000000006", "Canonical OP-Stack WETH"],
    ["Arbitrum", "0x82af49447d8a07e3bd95bd0d56f35241523fbab1", "Canonical Arbitrum WETH"],
    ["Polygon", "0x7ceb23fd6bc0add59e62ac25578270cff1b9f619", "Canonical PoS WETH"]],
  cbBTC: [["Ethereum", "0xcbb7c0000ab88b473b1f5afd9ef808440eed33bf", "Coinbase Wrapped BTC"],
    ["Base", "0xcbb7c0000ab88b473b1f5afd9ef808440eed33bf", "Coinbase Wrapped BTC"],
    ["Arbitrum", "0xcbb7c0000ab88b473b1f5afd9ef808440eed33bf", "Coinbase Wrapped BTC"],
    ["Solana", "cbbtcf3aa214zXHbiAZQwf4122FBYbraNdFqgw4iMij", "Coinbase Wrapped BTC (SPL)"]],
  WSOL: [["Solana", "So11111111111111111111111111111111111111112", "Native wrapped SOL"]],
  JitoSOL: [["Solana", "J1toso1uCk3RLmjorhTtrVwY9HJ7X8V9yYac6Y7kGCPn", "Jito staked SOL"]],
  mSOL: [["Solana", "mSoLzYCxHdYgdzU16g5QSh3i5K3z3KZK7ytfqcJm7So", "Marinade staked SOL"]],
  stETH: [["Ethereum", "0xae7ab96520de3a18e5e111b5eaab095312d7fe84", "Lido staked ETH"]],
  wstETH: [["Ethereum", "0x7f39c581f595b53c5cb19bd0b3f8da6c935e2ca0", "Lido wrapped stETH"],
    ["Base", "0xc1cba3fcea344f92d9239c08c0568f6f2f0ee452", "Canonical Base wstETH"],
    ["Arbitrum", "0x5979d7b546e38e414f7e9822514be443a4800529", "Canonical Arbitrum wstETH"],
    ["Optimism", "0x1f32b1c2345538c0c6f582fcb022739c4a194eeb", "Canonical Optimism wstETH"]],
  $CCAT: [["Solana", "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH", "Official Costco Cat ($CCAT)"]]
};

// Bridged / legacy variants that are real but NOT the native issuer contract.
const BRIDGED_VARIANTS = {
  "0x2791bca1f2de4661ed88a30c99a7a9449aa84174": "USDC.e on Polygon (older bridged USDC, not native USDC)",
  "0xff970a61a04b1ca14834a43f5de4533ebddb5cc8": "USDC.e on Arbitrum (older bridged USDC, not native USDC)",
  "0x7f5c764cbc14f9669b88837ca1490cca17c31607": "USDC.e on Optimism (older bridged USDC, not native USDC)"
};

const SELECTORS = {
  "095ea7b3": "approve", "a22cb465": "setApprovalForAll", "d505accf": "permit", "39509351": "increaseAllowance",
  "23b872dd": "transferFrom", "42842e0e": "safeTransferFrom", "b88d4fde": "safeTransferFrom",
  "a9059cbb": "transfer", "2e1a7d4d": "withdraw", "ac9650d8": "multicall", "5ae401dc": "multicall",
  "1cff79cd": "execute", "174dea71": "aggregate3Value", "1f0464d1": "multicall", "252dba42": "aggregate", "82ad56cb": "aggregate3"
};
