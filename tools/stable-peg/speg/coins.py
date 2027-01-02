"""Known stablecoins on Solana (canonical mint addresses).

Only these mints are treated as "the real" coin for a ticker. Any other Solana token that uses the same
ticker is listed as a copy / lookalike so beginners can tell them apart.
peg: the currency the coin tries to track ("USD" or "EUR").
kind: "stable" (meant to stay at 1.00) or "yield" (meant to grow above 1.00 over time, so not a $1 coin).
llama: DefiLlama stablecoin id used for the cross-check price (None = no DefiLlama entry).
"""

COINS = [
    {"symbol": "USDC", "name": "USD Coin (Circle)", "mint": "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
     "peg": "USD", "kind": "stable", "llama": "2", "major": True},
    {"symbol": "USDT", "name": "Tether USD", "mint": "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB",
     "peg": "USD", "kind": "stable", "llama": "1", "major": True},
    {"symbol": "PYUSD", "name": "PayPal USD", "mint": "2b1kV6DkPAnxd5ixfnxCpjxmKwqjjaYmCZfHsFu24GXo",
     "peg": "USD", "kind": "stable", "llama": "120", "major": True},
    {"symbol": "USDS", "name": "Sky Dollar (USDS)", "mint": "USDSwr9ApdHk5bvJKMjzff41FfuX8bSxdKcR81vTwcA",
     "peg": "USD", "kind": "stable", "llama": "209", "major": True},
    {"symbol": "USDG", "name": "Global Dollar", "mint": "2u1tszSeqZ3qBWF3uNGPFc8TzMk2tdiwknnRMWGWjGWH",
     "peg": "USD", "kind": "stable", "llama": "286", "major": True},
    {"symbol": "USD1", "name": "World Liberty Financial USD", "mint": "USD1ttGY1N17NEEHLmELoaybftRBUSErhqYiQzvEmuB",
     "peg": "USD", "kind": "stable", "llama": "262", "major": True},
    {"symbol": "USDe", "name": "Ethena USDe", "mint": "DEkqHyPN7GMRJ5cArtQFAWefqbZb33Hyf6s5iCwjEonT",
     "peg": "USD", "kind": "stable", "llama": "146", "major": True},
    {"symbol": "FDUSD", "name": "First Digital USD", "mint": "9zNQRsGLjNKwCUU5Gq5LR8beUCPzQMVMqKAi3SSZh54u",
     "peg": "USD", "kind": "stable", "llama": "119", "major": False},
    {"symbol": "USDH", "name": "Hubble USDH", "mint": "USDH1SM1ojwWUga67PGrgFWUHibbjqMvuMaDkRJTgkX",
     "peg": "USD", "kind": "stable", "llama": "65", "major": False},
    {"symbol": "EURC", "name": "Euro Coin (Circle)", "mint": "HzwqbKZw8HxMN6bF2yFZNrht3c2iXXzpKcFu7uBEDKtr",
     "peg": "EUR", "kind": "stable", "llama": "50", "major": False},
    {"symbol": "USDY", "name": "Ondo US Dollar Yield", "mint": "A1KLoBrKBde8Ty9qtNQUtq3C2ortoC3u7twggz7sEto6",
     "peg": "USD", "kind": "yield", "llama": None, "major": False},
]

BY_MINT = {c["mint"]: c for c in COINS}
BY_SYMBOL = {}
for _c in COINS:
    BY_SYMBOL.setdefault(_c["symbol"].upper(), _c)

ALIASES = {
    "USD COIN": "USDC", "CIRCLE": "USDC", "TETHER": "USDT", "PAYPAL": "PYUSD", "PAYPAL USD": "PYUSD",
    "SKY": "USDS", "GLOBAL DOLLAR": "USDG", "ETHENA": "USDE", "FIRST DIGITAL": "FDUSD", "HUBBLE": "USDH",
    "EURO COIN": "EURC", "EURO": "EURC", "ONDO": "USDY",
}
