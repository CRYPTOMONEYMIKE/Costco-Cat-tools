"""Curated Solana LST list (port of lst-peg web v1 src/lib/catalog.ts, verified live by Kepler #2 on Dec 23 2026)."""

SOL_MINT = "So11111111111111111111111111111111111111112"
JUPITER_PRICE_URL = "https://lite-api.jup.ag/price/v3"
SOLANA_RPC_URL = "https://solana-rpc.publicnode.com"

CURATED_LSTS = [
    {"symbol": "JitoSOL", "name": "Jito Staked SOL",
     "mint": "J1toso1uCk3RLmjorhTtrVwY9HJ7X8V9yYac6Y7kGCPn",
     "pool": "Jito4APyf642JPZPx3hGc6WWJ8zPKtRbRs4P815Awbb",
     "kind": "spl-stake-pool", "notes": "Canonical SPL Stake Pool, verified live."},
    {"symbol": "bSOL", "name": "BlazeStake Staked SOL",
     "mint": "bSo13r4TkiE4KumL71LsHTPpL2euBYLFx6h9HP3piy1",
     "pool": "stk9ApL5HeVAwPLr3TLhDXdZS8ptVu7zp6ov8HFDuMi",
     "kind": "spl-stake-pool", "notes": "Canonical SPL Stake Pool, verified live."},
    {"symbol": "jupSOL", "name": "Jupiter Staked SOL",
     "mint": "jupSoLaHXQiZZTSfEWMTRRgpnyFm8f6sZdosWBjx93v",
     "pool": "8VpRhuxa7sUUepdY3kQiTmX9rS5vx4WgaXiAnXq4KCtr",
     "kind": "spl-stake-pool", "notes": "Sanctum-compatible SPL Stake Pool layout, verified live."},
    {"symbol": "bonkSOL", "name": "Bonk Staked SOL",
     "mint": "BonK1YhkXEGLZzwtcvRTip3gAL9nCeQD7ppZBLXhtTs",
     "pool": "ArAQfbzsdotoKB5jJcZa3ajQrrPcWr2YQoDAEAiFxJAC",
     "kind": "spl-stake-pool", "notes": "Sanctum SPL Stake Pool layout, verified live."},
    {"symbol": "dSOL", "name": "Drift Staked SOL",
     "mint": "Dso1bDeDjCQxTrWHqUUi63oBvV7Mdm6WaobLbQ7gnPQ",
     "pool": "9mhGNSPArRMHpLDMSmxAvuoizBqtBGqYdT8WGuqgxNdn",
     "kind": "spl-stake-pool", "notes": "Sanctum SPL Stake Pool layout, verified live."},
    {"symbol": "bbSOL", "name": "Bybit Staked SOL",
     "mint": "Bybit2vBJGhPF52GBdNaQfUJ6ZpThSgHBobjWZpLPb4B",
     "pool": "2aMLkB5p5gVvCwKkdSo5eZAL1WwhZbxezQr1wxiynRhq",
     "kind": "spl-stake-pool",
     "notes": "Mint confirmed from the live pool account, not from older third-party lists."},
    {"symbol": "hSOL", "name": "Helius Staked SOL",
     "mint": "he1iusmfkpAdwvxLNGV8Y1iSbj4rUy6yMhEA3fotn9A",
     "pool": "3wK2g8ZdzAH8FJ7PKr2RcvGh7V9VYson5hrVsJM5Lmws",
     "kind": "spl-stake-pool", "notes": "Sanctum SPL Stake Pool layout, verified live."},
    {"symbol": "mSOL", "name": "Marinade Staked SOL",
     "mint": "mSoLzYCxHdYgdzU16g5QSh3i5K3z3KZK7ytfqcJm7So",
     "marinadeState": "8szGkuLTAux9XMgZ2vtY39jVSowEcpBfFfD8hXSEqdGC",
     "kind": "marinade", "notes": "Fair value uses Marinade's live-verified msol_price field."},
    {"symbol": "INF", "name": "Sanctum Infinity",
     "mint": "5oVNBeEEQvYi1cX3ir8Dx5n1P7pdxydbGF2X4TxVusJm",
     "kind": "market-only",
     "notes": "INF is a basket token, not an SPL Stake Pool, so this check shows market price only."},
]


def find_curated_by_address(address):
    for item in CURATED_LSTS:
        if address in (item["mint"], item.get("pool"), item.get("marinadeState")):
            return item
    return None


def find_curated_by_mint(mint):
    for item in CURATED_LSTS:
        if item["mint"] == mint:
            return item
    return None


def find_curated_by_symbol(text):
    key = "".join(ch for ch in (text or "").lower() if ch.isalnum())
    if not key:
        return None
    for item in CURATED_LSTS:
        names = {item["symbol"].lower(), "".join(ch for ch in item["name"].lower() if ch.isalnum())}
        if key in names or key == item["symbol"].lower().replace("sol", "") + "sol" and key == item["symbol"].lower():
            return item
    extra = {"jito": "JitoSOL", "blaze": "bSOL", "blazestake": "bSOL", "jupiter": "jupSOL", "bonk": "bonkSOL",
             "drift": "dSOL", "bybit": "bbSOL", "helius": "hSOL", "marinade": "mSOL", "sanctum": "INF",
             "infinity": "INF", "inf": "INF"}
    sym = extra.get(key)
    if sym:
        for item in CURATED_LSTS:
            if item["symbol"] == sym:
                return item
    return None
