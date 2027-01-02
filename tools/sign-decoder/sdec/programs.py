"""Known Solana program ids and mints (port of web lib/programs.ts)."""

SYSTEM_PROGRAM = "11111111111111111111111111111111"
TOKEN_PROGRAM = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"  # noqa: S105  # nosec B105 - public program id / warning text, not a secret
TOKEN_2022_PROGRAM = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"  # noqa: S105  # nosec B105 - public program id / warning text, not a secret
ATA_PROGRAM = "ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL"
COMPUTE_BUDGET_PROGRAM = "ComputeBudget111111111111111111111111111111"
MEMO_PROGRAM = "MemoSq4gqABAXKb96qnH8TysNcWxMyWCqXgDLGmfcHr"
MEMO_PROGRAM_V1 = "Memo1UhkJRfHyvLMcVucJwxXeuD728EqVDDwQDxFMNo"
JUPITER_V6_PROGRAM = "JUP6LkbZbjS1jKKwapdHNy74zcZ3tLUZoi5QNyVTaV4"
RAYDIUM_AMM_PROGRAM = "675kPX9MHTjS2zt1qfr1NYHuzeLXfQM9H24wFSUt1Mp8"
RAYDIUM_CLMM_PROGRAM = "CAMMCzo5YL8w4VFF8KVHrK22GGUsp5VTaW7grrKgrWqK"
RAYDIUM_CPMM_PROGRAM = "CPMMoo8L3F4NbTegBCKVNunggL7H1ZpdTHKxQB5qKP1C"
PUMPFUN_PROGRAM = "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P"
METAPLEX_PROGRAM = "metaqbxxUerdq28cj1RbAWkYQm3ybzjb6a8bt518x1s"
STAKE_PROGRAM = "Stake11111111111111111111111111111111111111"
VOTE_PROGRAM = "Vote111111111111111111111111111111111111111"
ADDRESS_LOOKUP_PROGRAM = "AddressLookupTab1e1111111111111111111111111"

PROGRAM_NAMES = {
    SYSTEM_PROGRAM: "System Program",
    TOKEN_PROGRAM: "SPL Token",
    TOKEN_2022_PROGRAM: "Token-2022",
    ATA_PROGRAM: "Associated Token Account",
    COMPUTE_BUDGET_PROGRAM: "Compute Budget",
    MEMO_PROGRAM: "Memo",
    MEMO_PROGRAM_V1: "Memo",
    JUPITER_V6_PROGRAM: "Jupiter v6",
    RAYDIUM_AMM_PROGRAM: "Raydium AMM",
    RAYDIUM_CLMM_PROGRAM: "Raydium CLMM",
    RAYDIUM_CPMM_PROGRAM: "Raydium CPMM",
    PUMPFUN_PROGRAM: "Pump.fun",
    METAPLEX_PROGRAM: "Metaplex Token Metadata",
    STAKE_PROGRAM: "Stake Program",
    VOTE_PROGRAM: "Vote Program",
    ADDRESS_LOOKUP_PROGRAM: "Address Lookup Table",
}


def program_name(program_id):
    return PROGRAM_NAMES.get(program_id, "Unknown program")


KNOWN_MINTS = {
    "So11111111111111111111111111111111111111112": {"symbol": "wSOL", "decimals": 9},
    "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v": {"symbol": "USDC", "decimals": 6},
    "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB": {"symbol": "USDT", "decimals": 6},
    "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263": {"symbol": "BONK", "decimals": 5},
}
