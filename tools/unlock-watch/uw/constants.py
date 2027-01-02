"""Constants from unlock-watch web v2 src/lib/constants.ts."""

JUPITER_HOLDERS_URL = "https://datapi.jup.ag/v1/holders"
PRIMARY_RPC_URL = "https://solana-rpc.publicnode.com"
FALLBACK_RPC_URL = "https://solana.api.pocket.network"

JUPITER_LOCK_PROGRAM_ID = "LocpQgucEQHbqNABEYvBvwoxCPsSbG91A1QaQhQQqjn"
STREAMFLOW_PROGRAM_ID = "strmRqUCoQUgGUan5YhzUZa6KqdzwX5L6FpUxfmKg5m"

TOKEN_PROGRAM_ID = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"  # noqa: S105  # nosec B105 - public program id / warning text, not a secret
TOKEN_2022_PROGRAM_ID = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"  # noqa: S105  # nosec B105 - public program id / warning text, not a secret
SYSTEM_PROGRAM_ID = "11111111111111111111111111111111"

GET_MULTIPLE_ACCOUNTS_LIMIT = 10
TOP_HOLDER_LIMIT = 100

JUP_MINT = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"

NO_VAULTS_HEADLINE = "No on-chain lock vaults found among the top 100 holders"
UNAVAILABLE_HEADLINE = "Couldn't check (RPC / API unavailable)"

SECRET_WARNING = ("That looks like a secret, so Unlock Watch made no network request. Never paste a seed phrase or "  # noqa: S105  # nosec B105 - public program id / warning text, not a secret
                  "private key into any website or bot.")

DISCLAIMER = ("Read-only educational unlock & vesting tool - checks top 100 holders only; not financial advice. "
              "Not affiliated with Costco Wholesale.")
