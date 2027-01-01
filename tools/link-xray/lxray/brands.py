"""Brand and keyword lists, ported from the Link X-Ray web app src/lib/brands.ts.

EXTRA_BRANDS are Telegram additions requested for the chat tool (Tensor, DexScreener, Birdeye, Solscan,
CoinGecko, Kraken, Discord, Telegram, X, Costco Cat). They are OFF during parity checks so the port can be
compared byte-for-byte with the web app, and ON for the Telegram command."""

BRANDS = [
    {"name": "Phantom", "tokens": ["phantom"], "officialHosts": ["phantom.app", "phantom.com"]},
    {"name": "Jupiter", "tokens": ["jupiter", "jup"], "officialHosts": ["jup.ag", "jupiter.ag", "jup.live"]},
    {"name": "Raydium", "tokens": ["raydium"], "officialHosts": ["raydium.io"]},
    {"name": "MetaMask", "tokens": ["metamask"], "officialHosts": ["metamask.io"]},
    {"name": "Uniswap", "tokens": ["uniswap"], "officialHosts": ["uniswap.org", "app.uniswap.org"]},
    {"name": "OpenSea", "tokens": ["opensea"], "officialHosts": ["opensea.io"]},
    {"name": "Pump.fun", "tokens": ["pumpfun", "pump.fun"], "officialHosts": ["pump.fun"]},
    {"name": "Ledger", "tokens": ["ledger"], "officialHosts": ["ledger.com"]},
    {"name": "Trezor", "tokens": ["trezor"], "officialHosts": ["trezor.io"]},
    {"name": "Coinbase", "tokens": ["coinbase"], "officialHosts": ["coinbase.com", "wallet.coinbase.com"]},
    {"name": "Binance", "tokens": ["binance"], "officialHosts": ["binance.com"]},
    {"name": "Solflare", "tokens": ["solflare"], "officialHosts": ["solflare.com"]},
    {"name": "Backpack", "tokens": ["backpack"], "officialHosts": ["backpack.app", "backpack.exchange"]},
    {"name": "Blur", "tokens": ["blur"], "officialHosts": ["blur.io"]},
    {"name": "Magic Eden", "tokens": ["magiceden", "magic-eden"], "officialHosts": ["magiceden.io"]},
    {"name": "Solana", "tokens": ["solana"], "officialHosts": ["solana.com"]},
    {"name": "Ethereum", "tokens": ["ethereum"], "officialHosts": ["ethereum.org"]},
]

EXTRA_BRANDS = [
    {"name": "Tensor", "tokens": ["tensor"], "officialHosts": ["tensor.trade", "tensorhq.io"]},
    {"name": "DexScreener", "tokens": ["dexscreener"], "officialHosts": ["dexscreener.com"]},
    {"name": "Birdeye", "tokens": ["birdeye"], "officialHosts": ["birdeye.so"]},
    {"name": "Solscan", "tokens": ["solscan"], "officialHosts": ["solscan.io"]},
    {"name": "CoinGecko", "tokens": ["coingecko"], "officialHosts": ["coingecko.com"]},
    {"name": "Kraken", "tokens": ["kraken"], "officialHosts": ["kraken.com"]},
    {"name": "Discord", "tokens": ["discord"], "officialHosts": ["discord.com", "discord.gg", "discordapp.com"]},
    {"name": "Telegram", "tokens": ["telegram"], "officialHosts": ["telegram.org", "t.me", "telegram.me"]},
    {"name": "X", "tokens": ["twitter"], "officialHosts": ["x.com", "twitter.com"]},
    {"name": "Costco Cat", "tokens": ["costcocat"], "officialHosts": ["costcocat.com"]},
]

USE_EXTRA_BRANDS = True

SUSPICIOUS_TLDS = {
    "xyz", "top", "click", "buzz", "tk", "ml", "ga", "cf", "gq", "icu", "vip", "site",
}

URL_SHORTENERS = {
    "bit.ly", "tinyurl.com", "t.co", "cutt.ly", "rb.gy",
}

DRAINER_KEYWORDS = [
    "airdrop", "claim", "verify", "sync", "rectify", "connect-wallet", "connectwallet",
    "verify-wallet", "verifywallet", "wallet-connect", "walletconnect", "bonus", "reward",
    "giveaway", "free-mint", "freemint", "urgent", "unlock",
]

MULTI_PART_TLDS = {
    "co.uk", "org.uk", "ac.uk", "com.au", "net.au", "co.jp", "com.br", "co.nz",
}


def active_brands():
    return BRANDS + EXTRA_BRANDS if USE_EXTRA_BRANDS else list(BRANDS)


def host_matches_official(hostname, official):
    host = hostname.lower()
    if host.endswith("."):
        host = host[:-1]
    target = official.lower()
    return host == target or host.endswith("." + target)


def find_official_brand(hostname):
    for brand in active_brands():
        if any(host_matches_official(hostname, h) for h in brand["officialHosts"]):
            return brand
    return None
