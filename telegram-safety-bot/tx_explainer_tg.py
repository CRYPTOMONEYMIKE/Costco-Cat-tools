#!/usr/bin/env python3
"""/explaintx (alias /txexplain) Transaction Explainer for the Costco Cat group (Dec 30 2026).

A beginner pastes ONE Solana transaction signature or EVM tx hash (Ethereum, Base, BNB Chain), or a Solscan, SolanaFM,
Solana Explorer, Etherscan, Basescan or BscScan tx link. The bot explains in plain English what happened:
who sent what to whom, swaps (in / out token and amount), token approvals (unlimited ones called out), NFT transfers,
account / authority changes (SetAuthority, close account, assign, nonce authority), the fee, and whether it failed.

Drainer patterns get clear warnings plus next safety steps (revoke approvals with /detox and /approvalhelp revoke, move
funds to a new wallet, /firstaid):
  - unlimited approvals to unknown spenders (worse when the spender is a plain wallet, not an app contract)
  - setApprovalForAll to an unknown operator
  - Solana SetAuthority (account owner / close authority) on token accounts, system Assign of a wallet, nonce authority
  - many tokens leaving one wallet in one tx, tokens moved by a delegate / third party (transferFrom)
  - transfers to a brand-new address right after an approval
  - durable nonce use (AdvanceNonce first), linking our durable nonce scam guide

Free sources only, every one checked with curl on Dec 30 2026: Solana public RPC (api.mainnet-beta.solana.com, fallback
solana-rpc.publicnode.com, getTransaction jsonParsed), EVM publicnode RPCs with drpc / 1rpc / official fallbacks,
4byte.directory for unknown method names, Jupiter lite token API for Solana token symbols. No Helius, no paid keys.

Secret safety: a Solana signature and a Solana private key have the same shape (64 bytes Base58), and an EVM tx hash and
a private key have the same shape (0x + 64 hex). So:
  - Solana: a 64-byte value whose last 32 bytes are the ed25519 public key of its first 32 bytes IS a keypair -> refused
    and deleted. Anything else of that shape cannot be a Solana key.
  - EVM: bare 64 hex (no 0x) is refused and deleted. A raw 0x hash is looked up; if it is not found as a transaction on
    any chain (or the lookup fails), the message is deleted to be safe. Explorer links are not treated as keys.
  - seed phrases / anything else secret-shaped -> refused and deleted (shared guards).
dm_secret_guard lets ONLY these validated tx inputs through, only for /explaintx or a pending /explaintx prompt.
Private chat only (Dec 30 2026 v2): in a group the bot answers ONLY with an open-private-chat button and never looks
anything up, and it deletes right away any group message holding a raw 64-hex string or 0x hash (bare, or inside a link),
because that is also what a private key looks like. Seed phrases / keypairs in the group are deleted with the STOP warning.
Config: config.json -> "tx_explainer": {"mode": "off|admins|public", "user_cooldown_seconds": 20, "cache_seconds": 600}.
"""
import hashlib
import json
import math
import os
import re
import sys
import threading
import time
import unicodedata
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

import dm_waiting
import guided_base as GB

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = "explaintx"
SECTION = "tx_explainer"
CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 20, "cache_seconds": 600}
LIMITS = {"user_cooldown_seconds": (0.0, 3600.0), "cache_seconds": (30.0, 86400.0)}
MOD_EXEMPT = False   # group moderation uses mod_input_ok() below
RUN_ON_OPEN = False
COMMANDS = ("explaintx", "txexplain")
MENU_BUTTON = {"text": "\U0001F9FE Transaction Explainer", "callback_data": "explaintx:open"}
ICON = "\U0001F9FE"
NFA = "Read-only explainer. NFA \u00B7 DYOR \U0001F431\U0001F6E1\uFE0F"
MAX_TEXT = 3900
DEADLINE = 25.0
RPC_TIMEOUT = 10.0
SYNC = False
JOBS = GB.Jobs(max_running=2, max_waiting=4)
COOL = GB.Cooldown()
LOG_CMD_RE = GB.cmd_re(COMMANDS)
CLOCK = time.time
NONCE_GUIDE = "https://www.costcocat.com/post/what-is-a-durable-nonce-scam-on-solana-costco-cat"

SOL_RPCS = ("https://api.mainnet-beta.solana.com", "https://solana-rpc.publicnode.com")
CHAINS = {
    "ethereum": {"name": "Ethereum", "native": "ETH", "explorer": "https://etherscan.io/tx/",
                 "rpcs": ("https://ethereum-rpc.publicnode.com", "https://eth.drpc.org", "https://1rpc.io/eth")},
    "base": {"name": "Base", "native": "ETH", "explorer": "https://basescan.org/tx/",
             "rpcs": ("https://base-rpc.publicnode.com", "https://mainnet.base.org", "https://1rpc.io/base")},
    "bsc": {"name": "BNB Chain", "native": "BNB", "explorer": "https://bscscan.com/tx/",
            "rpcs": ("https://bsc-rpc.publicnode.com", "https://bsc-dataseed.bnbchain.org", "https://1rpc.io/bnb")},
}
CHAIN_ORDER = ("ethereum", "base", "bsc")
HOST_CHAIN = {"etherscan.io": "ethereum", "basescan.org": "base", "bscscan.com": "bsc"}
CHAIN_WORDS = {"eth": "ethereum", "ethereum": "ethereum", "mainnet": "ethereum", "base": "base", "bsc": "bsc",
               "bnb": "bsc", "binance": "bsc"}
FOURBYTE = "https://www.4byte.directory/api/v1/signatures/?hex_signature="
JUP_SEARCH = "https://lite-api.jup.ag/tokens/v2/search?query="

RPC_IMPL = None   # tests: (url, payload_dict, timeout) -> parsed JSON dict (raise for network errors)
GET_IMPL = None   # tests: (url, timeout) -> (status, parsed JSON or None)
UA = {"User-Agent": "CostcoCatBot/tx-explainer (+https://costcocat.com)", "Accept": "application/json",
      "Content-Type": "application/json"}

# ---------------- labels ----------------
SOL_PROGRAMS = {
    "11111111111111111111111111111111": "System Program",
    "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA": "Token Program",
    "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb": "Token-2022 Program",
    "ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL": "Token Account Program",
    "ComputeBudget111111111111111111111111111111": "Compute Budget",
    "MemoSq4gqABAXKb96qnH8TysNcWxMyWCqXgDLGmfcHr": "Memo",
    "Memo1UhkJRfHyvLMcVucJwxXeuD728EqVDDwQDxFMNo": "Memo",
    "JUP6LkbZbjS1jKKwapdHNy74zcZ3tLUZoi5QNyVTaV4": "Jupiter",
    "jupoNjAxXgZ4rjzxzPMP4oxduvQsQtZzyknqvzYNrNu": "Jupiter Limit Order",
    "675kPX9MHTjS2zt1qfr1NYHuzeLXfQM9H24wFSUt1Mp8": "Raydium",
    "CAMMCzo5YL8w4VFF8KVHrK22GGUsp5VTaW7grrKgrWqK": "Raydium CLMM",
    "CPMMoo8L3F4NbTegBCKVNunggL7H1ZpdTHKxQB5qKP1C": "Raydium CPMM",
    "LanMV9sAd7wArD4vJFi2qDdfnVhFxYSUg6eADduJ3uj": "Raydium LaunchLab",
    "whirLbMiicVdio4qvUfM5KAg6Ct8VwpYzGff3uctyCc": "Orca",
    "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P": "pump.fun",
    "pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA": "PumpSwap",
    "LBUZKhRxPF3XUpBCjp4YzTKgLccjZhTSDM9YuVaPwxo": "Meteora DLMM",
    "Eo7WjKq67rjJQSZxS6z3YkapzY3eMj6Xy8X5EQVn5UaB": "Meteora Pools",
    "cpamdpZCGKUy5JxQXB4dcpGPiikHawvSWAd6mEn1sGG": "Meteora DAMM v2",
    "dbcij3LWUppWqq96dh6gJWwBifmcGfLSB5D4DuSMaqN": "Meteora Bonding Curve",
    "TSWAPaqyCSx2KABk68Shruf4rp7CxcNi8hAsbdwmHbN": "Tensor",
    "M2mx93ekt1fmXSVkTrUL9xVFHkmME8HTUi5Cyc5aF7K": "Magic Eden",
    "BGUMAp9Gq7iTEuizy4pqaxsTyUCBK68MDfK752saRPUY": "Bubblegum (compressed NFTs)",
    "metaqbxxUerdq28cj1RbAWkYQm3ybzjb6a8bt518x1s": "Metaplex Metadata",
    "CoREENxT6tW1HoK8ypY1SxRMZTcVPm7R94rH4PZNhX7d": "Metaplex Core",
    "dPro1D5wPHhMkNjotyL6wV6u3RZ9ZUrbBPkmsnQEjt4": "DEX router",
    "PhoeNiXZ8ByJGLkxNfZRnkUfjvmuYqLR89jjFHGqdXY": "Phoenix",
    "Stake11111111111111111111111111111111111111": "Stake Program",
}
DEX_PROGRAMS = {"Jupiter", "Raydium", "Raydium CLMM", "Raydium CPMM", "Raydium LaunchLab", "Orca", "pump.fun", "PumpSwap",
                "Meteora DLMM", "Meteora Pools", "Meteora DAMM v2", "Meteora Bonding Curve", "Phoenix", "DEX router",
                "Jupiter Limit Order"}
SOL_MINTS = {
    "So11111111111111111111111111111111111111112": ("SOL", 9),
    "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v": ("USDC", 6),
    "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB": ("USDT", 6),
    "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263": ("BONK", 5),
    "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN": ("JUP", 6),
    "EKpQGSJtjMFqKZ9KQanSqYXRcF8fBopzLHYxdM65zcjm": ("WIF", 6),
}
WSOL = "So11111111111111111111111111111111111111112"
U64_MAX = 18446744073709551615

KNOWN_SPENDERS = {   # lower-case EVM address -> app name (common routers / marketplaces)
    "0x000000000022d473030f116ddee9f6b43ac78ba3": "Uniswap Permit2",
    "0x3fc91a3afd70395cd496c647d5a6cc9d4b2b7fad": "Uniswap Universal Router",
    "0x66a9893cc07d91d95644aedd05d03f95e1dba8af": "Uniswap Universal Router",
    "0xef1c6e67703c7bd7107eed8303fbe6ec2554bf6b": "Uniswap Universal Router (old)",
    "0x7a250d5630b4cf539739df2c5dacb4c659f2488d": "Uniswap V2 Router",
    "0xe592427a0aece92de3edee1f18e0157c05861564": "Uniswap V3 Router",
    "0x68b3465833fb72a70ecdf485e0e4c7bd8665fc45": "Uniswap SwapRouter02",
    "0x1111111254eeb25477b68fb85ed929f73a960582": "1inch Router v5",
    "0x111111125421ca6dc452d289314280a0f8842a65": "1inch Router v6",
    "0xdef1c0ded9bec7f1a1670819833240f027b25eff": "0x Exchange Proxy",
    "0x0000000000001ff3684f28c67538d4d072c22734": "0x AllowanceHolder",
    "0xc92e8bdf79f0507f65a392b0ab4667716bfe0110": "CoW Swap Vault Relayer",
    "0x1e0049783f008a0085193e00003d00cd54003c71": "OpenSea Seaport Conduit",
    "0x00000000000000adc04c56bf30ac9d3c0aaf14dc": "OpenSea Seaport 1.5",
    "0x0000000000000068f116a894984e2db1123eb395": "OpenSea Seaport 1.6",
    "0x00000000000111abe46ff893f3b2fdf1f759a8a8": "Blur Execution Delegate",
    "0x881d40237659c251811cec9c364ef91dc08d300c": "MetaMask Swaps",
    "0x13f4ea83d0bd40e75c8222255bc855a974568dd4": "PancakeSwap Smart Router",
    "0x10ed43c718714eb63d5aa57b78b54704e256024e": "PancakeSwap V2 Router",
    "0xcf77a3ba9a5ca399b7c97c74d54e5b1beb874e43": "Aerodrome Router",
    "0x6131b5fae19ea4f9d964eac0408e4408b66337b5": "KyberSwap Router",
    "0xdef171fe48cf0115b1d80b88dc8eab59176fee57": "ParaSwap v5",
    "0x6a000f20005980200259b80c5102003040001068": "ParaSwap v6",
    "0x1231deb6f5749ef6ce6943a275a1d3e7486f4eae": "LI.FI",
    "0xcf5540fffcdc3d510b18bfca6d2b9987b0772559": "Odos Router",
    "0x000000000004444c5dc75cb358380d2e3de08a90": "Uniswap v4 PoolManager",
    # issue 15: more well-known routers / marketplaces
    "0xd9e1ce17f2641f24ae83637ab66a2cca9c378b9f": "SushiSwap Router",
    "0xba12222222228d8ba445958a75a0704d566bf2c8": "Balancer Vault",
    "0x11111112542d85b3ef69ae05771c2dccff4faa26": "1inch Router v3",
    "0x1111111254fb6c44bac0bed2854e76f90643097d": "1inch Router v4",
    "0xdef1abe32c034e558cdd535791643c58a13acc10": "0x Exchange Proxy (old)",
    "0x6352a56caadc4f1e25cd6c75970fa768a3304e64": "OpenSea Wyvern proxy",
    "0x74312363e45dcaba76c59ec49a7aa8a65a67eed3": "X2Y2",
    "0x59728544b08ab483533076417fbbb2fd0b17ce3a": "LooksRare Exchange",
    "0x39da41747a83aee658334415666f3ef92dd0d541": "Blur Blend",
    "0xb2ecfe4e4d61f8790bbb9de2d1259b9e2410cea5": "Blur Pool",
    "0x3a23f943181408eac424116af7b7790c94cb97a5": "Socket Gateway",
    "0x2626664c2603336e57b271c5c0b26f421741e481": "Uniswap SwapRouter02 (Base)",
    "0x6ff5693b99212da76ad316178a184ab56d299b43": "Uniswap Universal Router (Base)",
    "0x327df1e6de05895d2ab08513aadd9313fe505d86": "BaseSwap Router",
    "0x4752ba5dbc23f44d87826276bf6fd6b1c372ad24": "Uniswap V2 Router (Base)",
    "0x1b02da8cb0d097eb8d57a175b88c7d8b47997506": "SushiSwap Router (multi-chain)",
    "0x1a0a18ac4becddbd6389559687d1a73d8927e416": "PancakeSwap Universal Router",
}
EVM_TOKENS = {   # (chain, lower address) -> (symbol, decimals)
    ("ethereum", "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"): ("USDC", 6),
    ("ethereum", "0xdac17f958d2ee523a2206206994597c13d831ec7"): ("USDT", 6),
    ("ethereum", "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"): ("WETH", 18),
    ("ethereum", "0x6b175474e89094c44da98b954eedeac495271d0f"): ("DAI", 18),
    ("base", "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913"): ("USDC", 6),
    ("base", "0x4200000000000000000000000000000000000006"): ("WETH", 18),
    ("bsc", "0x55d398326f99059ff775485246999027b3197955"): ("USDT", 18),
    ("bsc", "0xbb4cdb9cbd36b01bd1cbaef60af814a3f6f0ee75"): ("WBNB", 18),
    ("bsc", "0x8ac76a51cc950d9822d68b83fe1ad97b32cd580d"): ("USDC", 18),
}
METHODS = {
    "0x095ea7b3": "approve", "0xa22cb465": "setApprovalForAll", "0xa9059cbb": "transfer",
    "0x23b872dd": "transferFrom", "0x42842e0e": "safeTransferFrom", "0xb88d4fde": "safeTransferFrom",
    "0xf242432a": "safeTransferFrom (ERC-1155)", "0x2eb2c2d6": "safeBatchTransferFrom", "0x39509351": "increaseAllowance",
    "0xd505accf": "permit", "0x2b67b570": "Permit2 permit", "0x87517c45": "Permit2 approve",
    "0x3593564c": "execute (Uniswap)", "0x24856bc3": "execute (Uniswap)", "0x7ff36ab5": "swapExactETHForTokens",
    "0x38ed1739": "swapExactTokensForTokens", "0x18cbafe5": "swapExactTokensForETH",
    "0xb6f9de95": "swapExactETHForTokens", "0x791ac947": "swapExactTokensForETH", "0x5c11d795": "swapExactTokensForTokens",
    "0x414bf389": "exactInputSingle", "0x04e45aaf": "exactInputSingle", "0xc04b8d59": "exactInput",
    "0xb858183f": "exactInput", "0x5ae401dc": "multicall", "0xac9650d8": "multicall", "0x12aa3caf": "swap (1inch)",
    "0x07ed2379": "swap (1inch)", "0x2213bc0b": "exec (0x)", "0x5f575529": "swap (MetaMask)", "0xd0e30db0": "deposit (wrap)",
    "0x2e1a7d4d": "withdraw (unwrap)", "0x1249c58b": "mint", "0xa0712d68": "mint", "0xfb0f3ee1": "fulfillBasicOrder",
    "0x87201b41": "fulfillAvailableAdvancedOrders", "0xe7acab24": "fulfillAdvancedOrder", "0x6a761202": "execTransaction (Safe)",
    "0x1fad948c": "handleOps (smart wallet)", "0xb6b55f25": "deposit", "0x3ccfd60b": "withdraw", "0x4e71d92d": "claim",
}
SWAP_METHODS = {"execute (Uniswap)", "swapExactETHForTokens", "swapExactTokensForTokens", "swapExactTokensForETH",
                "exactInputSingle", "exactInput", "swap (1inch)", "exec (0x)", "swap (MetaMask)", "multicall"}
T_TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
T_APPROVAL = "0x8c5be1e5ebec7d5bd14f71427d1e84f3dd0314c0f7b2291e5b200ac8c7c3b925"
T_APPROVAL_ALL = "0x17307eab39ab6107e8899845ad3d59bd9653f200f220920489ca2b5937696c31"
T_1155_SINGLE = "0xc3d58168c5ae7397731d063d5bbf3d657854427343f4c083240f7aacaa2d0f62"
T_1155_BATCH = "0x4a39dc06d4c0dbc64b70af90fd698a233a518aa5d07e595d983b8c0526c8f7fb"
T_WETH_WITHDRAW = "0x7fcf532c15f0a6db0bd6d0e038bea71d30d808c7d98cb3bf7268a95bf5081b65"
UNLIMITED_EVM = 2 ** 128   # legacy threshold, kept for reference
MAX_UINT256 = 2 ** 256 - 1
MAX_UINT160 = 2 ** 160 - 1
PERMIT2 = "0x000000000022d473030f116ddee9f6b43ac78ba3"
T_P2_APPROVAL = "0xda9fa7c1b00402c17d0161b249b1ab8bbec047c5a52207b9c112deffd817036b"
T_P2_PERMIT = "0xc6a377bfc4eb120024a8ac08eef205be16b817020812c73223e81d1bdb9708ec"
T_P2_LOCKDOWN = "0x89b1add15eff56b3dfe299ad94e01f2b52fbcb80ae1a3baea6ae8c04cb2b98a4"
T_WETH_DEPOSIT = "0xe1fffcc4923d04b559f4d29a8bfc6cda04eb5b0d3c460751c2402c5c5cc9109c"
WRAPPED_NATIVE = {   # issue 23: wrapped-native contracts per chain
    "ethereum": {"0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"},
    "base": {"0x4200000000000000000000000000000000000006"},
    "bsc": {"0xbb4cdb9cbd36b01bd1cbaef60af814a3f6f0ee75"},
}
# issue 2: permit-style selectors
SEL_PERMIT_2612 = "0xd505accf"
SEL_PERMIT_DAI = "0x8fcbaf0c"
SEL_P2_APPROVE = "0x87517c45"
SEL_P2_PERMIT = "0x2b67b570"
SEL_P2_PERMIT_BATCH = "0x2a2d80d1"
# v4 M1: SignatureTransfer selectors, verified against Uniswap/permit2 src/interfaces/ISignatureTransfer.sol
SEL_P2_SIG_TRANSFER = "0x30f28b7a"          # permitTransferFrom(PermitTransferFrom,SignatureTransferDetails,address,bytes)
SEL_P2_SIG_TRANSFER_BATCH = "0xedd9444b"    # permitTransferFrom(PermitBatchTransferFrom,SignatureTransferDetails[],address,bytes)
SEL_P2_WITNESS = "0x137c29fe"               # permitWitnessTransferFrom(...,bytes32,string,bytes) single
SEL_P2_WITNESS_BATCH = "0xfe8ec1a7"         # permitWitnessTransferFrom(...,bytes32,string,bytes) batch
# AllowanceTransfer.transferFrom (IAllowanceTransfer.sol): moves tokens under an allowance the owner gave earlier
SEL_P2_TRANSFER = "0x36c78516"              # transferFrom(address,address,uint160,address)
SEL_P2_TRANSFER_BATCH = "0x0d58b1db"        # transferFrom(AllowanceTransferDetails[])
SEL_P2_SIG_SINGLE = (SEL_P2_SIG_TRANSFER, SEL_P2_WITNESS)
SEL_P2_SIG_BATCH = (SEL_P2_SIG_TRANSFER_BATCH, SEL_P2_WITNESS_BATCH)
MAX_APPROVAL_DETAIL = 6
MAX_SPENDER_CHECKS = 8


# ---------------- config ----------------
def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            top = json.load(f)
        section = top.get(SECTION) if isinstance(top, dict) else None
        if isinstance(section, dict):
            c.update(section)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("tx_explainer config read failed: %s\n" % type(e).__name__)
    for key, (lo, hi) in LIMITS.items():
        v = c.get(key)
        ok = isinstance(v, (int, float)) and not isinstance(v, bool)
        try:
            ok = ok and math.isfinite(v)
        except OverflowError:
            ok = False
        c[key] = DEFAULTS[key] if not ok else min(hi, max(lo, float(v)))
    return c


def mode():
    return str(cfg().get("mode", "off")).lower()


def is_on():
    return mode() == "public"


def handles(cmd):
    return cmd in COMMANDS and mode() in ("admins", "public")


def allowed_user(B, msg):
    """Used by dm_secret_guard: is this sender allowed to use the tool right now? Fails closed."""
    try:
        m = mode()
        if m == "public":
            return True
        return m == "admins" and B is not None and bool(B.is_privileged(msg))
    except Exception:  # noqa: BLE001
        return False


def prompt_text():
    return (ICON + " Transaction Explainer\n\n"
            "Send ONE transaction to explain:\n"
            "\u2022 a Solana signature, or a Solscan / SolanaFM / Solana Explorer tx link\n"
            "\u2022 an Etherscan / Basescan / BscScan transaction link (best for Ethereum, Base, BNB Chain)\n\n"
            "I'll tell you in plain English who sent what to whom, swaps, approvals, NFT moves, account changes, the fee "
            "and whether it failed, and I'll warn you if it looks like a wallet drain.\n\n"
            "\U0001F6D1 Never send your seed phrase or private key. A transaction link is public and safe to share.\n"
            "For Ethereum, Base and BNB Chain, paste the explorer link, not the bare 0x hash: a bare 0x hash looks exactly "
            "like a private key, so I delete it without looking it up.")


# ---------------- formatting ----------------
def short(a, n=4):
    a = str(a or "")
    return a if len(a) <= 2 * n + 1 else "%s\u2026%s" % (a[:n], a[-n:])


def famt(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return "?"
    if not math.isfinite(v):
        return "?"
    a = abs(v)
    if a == 0:
        return "0"
    if a >= 1000:
        return "{:,.0f}".format(v) if a >= 100000 else "{:,.2f}".format(v)
    if a >= 1:
        return ("%.4f" % v).rstrip("0").rstrip(".")
    if a < 1e-9:
        return "<0.000000001" if v > 0 else "-<0.000000001"
    places = min(12, 5 - int(math.floor(math.log10(a))))
    return ("%.*f" % (places, v)).rstrip("0").rstrip(".")


def ptime(ts):
    """Pacific time (the group's time zone), whatever the server clock is set to."""
    try:
        from datetime import datetime
        from zoneinfo import ZoneInfo
        d = datetime.fromtimestamp(float(ts), ZoneInfo("America/Vancouver"))
        return d.strftime("%b %-d, %Y %-I:%M %p") + " PT"   # BC is on permanent Pacific time (UTC-7) per tzdata
    except Exception:  # noqa: BLE001
        return "time unknown"


# ---------------- Base58 / key checks ----------------
B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def b58decode(s):
    if not s or not isinstance(s, str) or not s.isascii():
        return None
    n = 0
    for ch in s:
        i = B58.find(ch)
        if i < 0:
            return None
        n = n * 58 + i
    body = n.to_bytes((n.bit_length() + 7) // 8, "big") if n else b""
    pad = len(s) - len(s.lstrip("1"))
    return b"\x00" * pad + body


def is_sol_keypair(raw):
    """True when 64 bytes are an ed25519 keypair (seed + its public key): a Solana private key. Fails closed."""
    if not isinstance(raw, (bytes, bytearray)) or len(raw) != 64:
        return False
    try:
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        pub = Ed25519PrivateKey.from_private_bytes(bytes(raw[:32])).public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        return pub == bytes(raw[32:])
    except Exception:  # noqa: BLE001 - can't check: treat as a key
        return True


def is_secret(text):
    s = str(text or "").strip()
    if not s:
        return False
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("tx_explainer strict secret check failed: %s\n" % type(e).__name__)
    try:
        from samedev import secret_guard
        return bool(secret_guard.is_secret(s[:20000])) or len(s) > 20000
    except Exception:  # noqa: BLE001 - fail closed
        return len(s.split()) >= 12 or len(s) >= 80


# ---------------- input ----------------
SOL_LINK = re.compile(r"^https?://(?:www\.)?(solscan\.io|solana\.fm|explorer\.solana\.com)/tx/([1-9A-HJ-NP-Za-km-z]{64,90})/?"
                      r"(?:\?([^#]{0,200}))?(?:#[A-Za-z0-9_=&%.-]{0,80})?$", re.I)
EVM_LINK = re.compile(r"^https?://(?:www\.)?(etherscan\.io|basescan\.org|bscscan\.com)/tx/(0x[0-9a-fA-F]{64})/?"
                      r"(?:\?[^#]{0,200})?(?:#[A-Za-z0-9_=&%.-]{0,80})?$", re.I)
LINK_HOSTS = ("solscan.io", "solana.fm", "explorer.solana.com", "etherscan.io", "basescan.org", "bscscan.com")
EVM_HASH = re.compile(r"^0x[0-9a-fA-F]{64}$")
BARE_HEX = re.compile(r"^[0-9a-fA-F]{64}$")
SOL_SIG = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{64,90}$")
SOL_ADDR = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")
EVM_ADDR = re.compile(r"^0x[0-9a-fA-F]{40}$")
MAINNET_CLUSTERS = {"mainnet", "mainnet-beta", "mainnet-alpha"}   # solana.fm calls mainnet "mainnet-alpha"
RAW_EVM_NOTE = ("For Ethereum, Base and BNB Chain, please paste the explorer transaction link (etherscan.io/tx/..., "
                "basescan.org/tx/... or bscscan.com/tx/...) instead of the bare 0x hash. A bare 0x hash looks exactly like "
                "a private key, so I deleted your message and did NOT send it anywhere.")


def _clean_token(tok):
    """Issue 25: drop trailing punctuation people copy with a link, and add https:// to official links without a scheme."""
    tok = tok.strip("<>[]'\"\u201c\u201d\u2018\u2019")
    tok = tok.rstrip(".,;:!?)]'\"\u2026")
    low = tok.lower()
    for h in LINK_HOSTS:
        if low.startswith(h + "/") or low.startswith("www." + h + "/"):
            tok = "https://" + tok
            break
    return tok


def _norm_link(tok):
    """Lower-case the scheme and host of a URL (paths and hashes keep their case)."""
    m = re.match(r"(?i)^(https?)://([^/?#]+)(.*)$", tok)
    if not m:
        return tok
    return m.group(1).lower() + "://" + m.group(2).lower() + m.group(3)


def _clusters(query):
    try:
        q = urllib.parse.parse_qs(query or "", keep_blank_values=True)
    except ValueError:
        return set()
    return {v.strip().lower() for v in q.get("cluster", [])}


def parse_input(rest):
    """-> dict(kind=empty|secret|raw_evm|bad|sol|evm, id, chain, raw(bool: pasted without a link), note, warn).
    v3 (issue 1): a raw 0x + 64 hex value is kind 'raw_evm': it is refused and deleted WITHOUT any network call,
    because it cannot be told apart from an EVM private key. Only explorer tx links lead to an EVM lookup."""
    t = str(rest or "").strip().translate({0xFF0E: ".", 0x3002: ".", 0xFF61: "."})
    out = {"kind": "bad", "id": None, "chain": None, "raw": True, "note": None, "warn": None}
    if not t:
        out["kind"] = "empty"
        return out
    parts = t.split()
    if len(parts) > 2:
        out["kind"] = "secret" if is_secret(t) else "bad"
        out["note"] = "Send just one transaction signature, hash or explorer link."
        return out
    tok = _norm_link(_clean_token(parts[0]))
    hint = None
    if len(parts) == 2:
        hint = CHAIN_WORDS.get(parts[1].lower().strip(".,;:!?"))
        if hint is None:
            out["kind"] = "secret" if is_secret(t) else "bad"
            out["note"] = "Send one transaction, optionally followed by a chain: eth, base or bsc."
            return out
    if not tok.isascii():
        out["note"] = "That doesn't look like a transaction. Copy it again from your wallet or the explorer."
        return out
    m = EVM_LINK.match(tok)
    if m:
        chain = HOST_CHAIN[m.group(1).lower()]
        out.update(kind="evm", id=m.group(2).lower(), chain=chain, raw=False)
        if hint and hint != chain:
            out["warn"] = ("You wrote '%s', but that link is on the %s explorer, so I checked %s." % (
                parts[1], CHAINS[chain]["name"], CHAINS[chain]["name"]))
        return out
    m = SOL_LINK.match(tok)
    if m:
        cl = _clusters(m.group(3))
        if cl and not cl <= MAINNET_CLUSTERS:
            if cl & MAINNET_CLUSTERS:
                out["note"] = "That link names both mainnet and devnet / testnet. Copy the mainnet link again."
            else:
                out["note"] = "That's a devnet / testnet link. I only explain Solana mainnet transactions."
            return out
        raw = b58decode(m.group(2))
        if raw is None or len(raw) != 64:
            out["note"] = "That Solana link's signature isn't valid. Copy the link again."
            return out
        if is_sol_keypair(raw):
            out["kind"] = "secret"
            return out
        out.update(kind="sol", id=m.group(2), chain="solana", raw=False)
        if hint and hint != "solana":
            out["warn"] = "You wrote '%s', but that is a Solana explorer link, so I checked Solana." % parts[1]
        return out
    if re.match(r"(?i)^https?://", tok):
        if re.search(r"(?i)/(?:address|account|token)/", tok):
            out["note"] = ("That's a wallet or token link, not a transaction. For a wallet try /walletcheck, "
                           "for a token try /safescan.")
        else:
            out["note"] = ("I can read Solscan, SolanaFM, Solana Explorer, Etherscan, Basescan and BscScan "
                           "transaction links. Or paste the Solana signature itself.")
        return out
    if EVM_HASH.match(tok):
        out["kind"] = "raw_evm"   # v3 issue 1: never looked up; refused and deleted locally
        out["note"] = RAW_EVM_NOTE
        return out
    if BARE_HEX.match(tok):
        out["kind"] = "secret"   # 64 hex without 0x is how private keys are exported; tx hashes are shown with 0x
        return out
    if SOL_SIG.match(tok):
        raw = b58decode(tok)
        if raw is not None and len(raw) == 64:
            if is_sol_keypair(raw):
                out["kind"] = "secret"
                return out
            out.update(kind="sol", id=tok, chain="solana", raw=True)
            return out
    if is_secret(t):
        out["kind"] = "secret"
        return out
    if EVM_ADDR.match(tok) or (SOL_ADDR.match(tok) and (len(b58decode(tok) or b"") == 32)):
        out["note"] = ("That's an address, not a transaction. For a wallet try /walletcheck, for a token try /safescan. "
                       "For a transaction, paste its signature or explorer tx link.")
        return out
    out["note"] = ("That doesn't look like a transaction. A Solana signature is 87-88 letters and numbers. For Ethereum, "
                   "Base or BNB Chain, paste the explorer transaction link (etherscan.io/tx/... etc.).")
    return out


def tx_shape_ok(text):
    """True only for one validated tx signature / explorer tx link (never a keypair, never bare hex, and since v3 never a
    raw 0x hash, which the guard refuses and deletes). For dm_secret_guard."""
    try:
        return parse_input(text)["kind"] in ("sol", "evm")
    except Exception:  # noqa: BLE001
        return False


def mod_input_ok(rest):
    """Group moderation exemption: exactly one validated tx signature / hash / tx link (an optional chain word)."""
    t = str(rest or "")
    if not t.isascii() or not re.fullmatch(r"[ \t]+\S+(?:[ \t]+\S+)?[ \t]*", t):
        return False
    return tx_shape_ok(t)


def redact_for_log(text):
    s = str(text or "")
    m = LOG_CMD_RE.match(s)
    if not m:
        return None
    rest = s[m.end():]
    if not rest.strip():
        return None
    p = parse_input(rest)
    if p["kind"] in ("sol", "evm") and not p["raw"]:
        return None
    return "/" + COMMANDS[0] + " [redacted input]"


# ---------------- HTTP ----------------
# Issue 8: one deadline per job (thread-local), shared by every RPC / HTTP call of that job.
_TL = threading.local()


def current_deadline():
    """v4 M2: the absolute job deadline (time.monotonic value) of the calling thread, or None."""
    return getattr(_TL, "deadline", None)


def _in_deadline(dl, fn, *a):
    """v4 M2: run fn in a worker thread under the job deadline captured by the thread that spawned it."""
    prev = getattr(_TL, "deadline", None)
    _TL.deadline = dl
    try:
        return fn(*a)
    finally:
        _TL.deadline = prev
MAX_RPC_BYTES = 8_000_000
MAX_GET_BYTES = 2_000_000


class DeadlineExceeded(IOError):
    pass


def set_deadline(seconds=None):
    _TL.deadline = None if seconds is None else time.monotonic() + seconds


def time_left():
    d = getattr(_TL, "deadline", None)
    return None if d is None else d - time.monotonic()


def _budget(timeout):
    """Timeout for one call: the smaller of the normal timeout and the time left in the job."""
    left = time_left()
    if left is None:
        return timeout
    if left <= 0.05:
        raise DeadlineExceeded("deadline")
    return max(0.1, min(timeout, left))


def _read_limited(r, limit):
    """Stream the body and stop at the size limit or when the job deadline passes."""
    buf = bytearray()
    try:
        for chunk in r.iter_content(chunk_size=65536):
            buf.extend(chunk)
            if len(buf) > limit:
                raise IOError("response too large")
            left = time_left()
            if left is not None and left <= 0:
                raise DeadlineExceeded("deadline")
    finally:
        r.close()
    return bytes(buf)


class Pacer:
    def __init__(self, gap, max_wait=5.0):
        self.gap, self.max_wait = gap, max_wait
        self._next = 0.0
        self._lock = threading.Lock()

    def slot(self):
        with self._lock:
            now = time.monotonic()
            start = max(now, self._next)
            wait = start - now
            left = time_left()
            if wait > self.max_wait or (left is not None and wait >= left):
                return False
            self._next = start + self.gap
        if start > now:
            time.sleep(start - now)
        return True


PACERS = {}
_PACER_LOCK = threading.Lock()


def _pacer(url):
    host = url.split("/")[2] if "://" in url else url
    with _PACER_LOCK:
        if host not in PACERS:
            PACERS[host] = Pacer(0.3 if "4byte" in host or "jup.ag" in host else 0.12)
        return PACERS[host]


def _post(url, payload, timeout):
    timeout = _budget(timeout)
    if RPC_IMPL is not None:
        return RPC_IMPL(url, payload, timeout)
    import requests
    r = requests.post(url, data=json.dumps(payload), headers=UA, timeout=timeout, stream=True)
    if r.status_code != 200:
        r.close()
        raise IOError("http %s" % r.status_code)
    return json.loads(_read_limited(r, MAX_RPC_BYTES).decode("utf-8"))


def rpc(urls, method, params, timeout=RPC_TIMEOUT, skip_null=False):
    """-> (True, result) from the first endpoint that answers properly, else (False, None).
    skip_null (issue 10): a null result is not proof that a transaction is missing (a lagging or pruned provider can
    answer null), so keep asking the other endpoints; (True, None) only when some endpoint answered null and none had it."""
    payload = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    saw_null = False
    for u in urls:
        left = time_left()
        if left is not None and left <= 0.05:
            break
        if not _pacer(u).slot():
            continue
        try:
            j = _post(u, payload, timeout)
        except Exception:  # noqa: BLE001,S112  # nosec B112 - try the next endpoint
            continue
        if isinstance(j, dict) and "result" in j and "error" not in j:
            if skip_null and j["result"] is None:
                saw_null = True
                continue
            return True, j["result"]
    return (True, None) if saw_null else (False, None)


def http_get(url, timeout=8.0):
    try:
        timeout = _budget(timeout)
    except DeadlineExceeded:
        return -1, None
    if not _pacer(url).slot():
        return -1, None
    if GET_IMPL is not None:
        try:
            return GET_IMPL(url, timeout)
        except Exception:  # noqa: BLE001
            return 0, None
    try:
        import requests
        r = requests.get(url, headers={"User-Agent": UA["User-Agent"], "Accept": "application/json"}, timeout=timeout,
                         stream=True)
        if r.status_code != 200:
            r.close()
            return r.status_code, None
        return 200, json.loads(_read_limited(r, MAX_GET_BYTES).decode("utf-8"))
    except Exception:  # noqa: BLE001
        return 0, None


# ---------------- cache ----------------
_CACHE = {}
_CACHE_LOCK = threading.Lock()
_META = {}   # token / method metadata, long-lived


def cache_get(key, ttl=None):
    ttl = float(cfg().get("cache_seconds", 600)) if ttl is None else ttl
    with _CACHE_LOCK:
        e = _CACHE.get(key)
        if e and CLOCK() - e[0] < min(ttl, e[2]):
            return e[1]
    return None


def cache_put(key, val, ttl=86400.0):
    with _CACHE_LOCK:
        _CACHE[key] = (CLOCK(), val, ttl)
        if len(_CACHE) > 400:
            for k in sorted(_CACHE, key=lambda k: _CACHE[k][0])[:200]:
                _CACHE.pop(k, None)


def cache_clear():
    with _CACHE_LOCK:
        _CACHE.clear()
        _META.clear()


def _meta_get(k):
    """Issue 9: metadata entries can carry an expiry (short for failed lookups)."""
    with _CACHE_LOCK:
        e = _META.get(k)
        if e is None:
            return None
        exp, v = e
        if exp is not None and CLOCK() >= exp:
            _META.pop(k, None)
            return None
        return v


def _meta_put(k, v, ttl=None):
    with _CACHE_LOCK:
        if len(_META) > 3000:
            _META.clear()
        _META[k] = (None if ttl is None else CLOCK() + ttl, v)


# ---------------- warnings ----------------
class Facts:
    def __init__(self, chain):
        self.chain = chain
        self.status = "ok"          # ok | failed | pending
        self.fail_reason = None
        self.when = None
        self.summary = []           # plain English sentences
        self.lines = []             # "What happened" bullets
        self.changes = []           # wallet change lines
        self.warn = []              # (level, text) level: high | med | info
        self.fee = None
        self.programs = []
        self.drain = False
        self.nonce = False
        self.link = None

    def flag(self, level, text, drain=False):
        if (level, text) not in self.warn:
            self.warn.append((level, text))
        if drain:
            self.drain = True


# ---------------- Solana ----------------
def fetch_sol(sig):
    """-> ("ok", tx) | ("pending", None) | ("unavailable", None) | ("notfound", None) | ("error", None).
    Issue 10: a null from one provider is checked against the fallback. Issue 26: a confirmed / finalized status with no
    transaction body means the details are unavailable, not that it is pending."""
    params = [sig, {"encoding": "jsonParsed", "maxSupportedTransactionVersion": 0, "commitment": "confirmed"}]
    ok, tx = rpc(SOL_RPCS, "getTransaction", params, skip_null=True)
    if ok and isinstance(tx, dict):
        return "ok", tx
    ok2, st = rpc(SOL_RPCS, "getSignatureStatuses", [[sig], {"searchTransactionHistory": True}], skip_null=False)
    if ok2 and isinstance(st, dict):
        v = (st.get("value") or [None])[0]
        if v is None:
            return ("notfound", None) if ok else ("error", None)
        status = str((v or {}).get("confirmationStatus") or "") if isinstance(v, dict) else ""
        if status in ("confirmed", "finalized"):
            for u in SOL_RPCS:   # it exists: ask each provider again for the body
                ok3, tx3 = rpc((u,), "getTransaction", [sig, {"encoding": "jsonParsed",
                                                             "maxSupportedTransactionVersion": 0,
                                                             "commitment": "confirmed"}])
                if ok3 and isinstance(tx3, dict):
                    return "ok", tx3
            return "unavailable", None
        return "pending", None
    return "error", None


def sol_symbols(mints):
    out = {}
    need = []
    for m in mints:
        if m in SOL_MINTS:
            out[m] = SOL_MINTS[m][0]
            continue
        try:
            import safety_tools
            if m == safety_tools.CA:
                out[m] = "CCAT"
                continue
        except Exception:  # noqa: BLE001,S110  # nosec B110 - no CCAT label is fine
            pass
        hit = _meta_get("sol:" + m)
        if hit:
            out[m] = hit
        else:
            need.append(m)

    def one(m):
        st, j = http_get(JUP_SEARCH + m)
        if st == 200 and isinstance(j, list):
            for row in j:
                if isinstance(row, dict) and row.get("id") == m and row.get("symbol"):
                    sym = re.sub(r"[^A-Za-z0-9$._-]", "", str(row["symbol"]))[:12] or None
                    return m, sym
        return m, None
    if need:
        dl = current_deadline()   # v4 M2: worker threads do not inherit threading.local()
        with ThreadPoolExecutor(max_workers=3) as ex:
            for m, sym in ex.map(lambda m: _in_deadline(dl, one, m), need[:6]):
                if sym:
                    _meta_put("sol:" + m, sym)
                    out[m] = sym
    for m in mints:
        out.setdefault(m, "token " + short(m))
    return out


def sol_fresh(addr, ref_time):
    """True when the address looks brand new: <=5 transactions ever and the first within 2 days of ref_time."""
    ok, sigs = rpc(SOL_RPCS, "getSignaturesForAddress", [addr, {"limit": 6}])
    if not ok or not isinstance(sigs, list):
        return None
    if len(sigs) > 5:
        return False
    times = [s.get("blockTime") for s in sigs if isinstance(s, dict) and s.get("blockTime")]
    if not times or not ref_time:
        return len(sigs) <= 2
    return min(times) >= float(ref_time) - 2 * 86400


def _ix_list(tx):
    msg = (tx.get("transaction") or {}).get("message") or {}
    top = msg.get("instructions") or []
    inner = {}
    for g in (tx.get("meta") or {}).get("innerInstructions") or []:
        inner.setdefault(g.get("index"), []).extend(g.get("instructions") or [])
    out = []
    for i, ix in enumerate(top):
        out.append((i, False, ix))
        for sub in inner.get(i, []):
            out.append((i, True, sub))
    return out


def _parsed(ix):
    p = ix.get("parsed")
    if isinstance(p, dict):
        return str(ix.get("program") or ""), str(p.get("type") or ""), p.get("info") or {}
    return str(ix.get("program") or ""), "", {}


def _delegate_check(f, inner, top_i, ixs, ix, src, dst, so, do, auth, amt, mint, sym, signers):
    """Issue 14: a token transfer whose authority is not the source owner. Program vaults (pools, escrow) pay out with a
    PDA authority that differs from the recorded owner; that is normal. Warn when a USER wallet's tokens are pulled by
    someone else: the source owner signed, or the authority is a signer that is not the owner, and the tokens did not go
    back to the owner. Inner transfers are judged against the program that made them."""
    caller = None
    if inner:
        for i, inn, top in ixs:
            if i == top_i and not inn:
                caller = str(top.get("programId") or "")
                break
    caller_name = SOL_PROGRAMS.get(caller or "")
    if so in SOL_PROGRAMS or (caller_name in DEX_PROGRAMS) or (caller in DEX_PROGRAM_IDS):
        return   # program-owned vault / DEX pool payout
    if do == so:
        return
    if so in signers or (auth in signers and auth != so):
        f.flag("high", "\U0001F6A8 %s %s was moved OUT of wallet %s by %s, using an approval (delegate), "
               "not by the owner." % (famt(amt), sym(mint or "?"), short(so), short(auth)), drain=True)
    elif inner and caller and caller not in SOL_PROGRAMS:
        f.flag("med", "\u26A0\uFE0F %s %s left token account %s (owner %s) under authority %s, moved by program %s. "
               "Normal for some apps, but check it if you didn't expect it." % (
                   famt(amt), sym(mint or "?"), short(src), short(so), short(auth), short(caller)))


DEX_PROGRAM_IDS = {'675kPX9MHTjS2zt1qfr1NYHuzeLXfQM9H24wFSUt1Mp8', '6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P', 'CAMMCzo5YL8w4VFF8KVHrK22GGUsp5VTaW7grrKgrWqK', 'CPMMoo8L3F4NbTegBCKVNunggL7H1ZpdTHKxQB5qKP1C', 'Eo7WjKq67rjJQSZxS6z3YkapzY3eMj6Xy8X5EQVn5UaB', 'JUP6LkbZbjS1jKKwapdHNy74zcZ3tLUZoi5QNyVTaV4', 'LBUZKhRxPF3XUpBCjp4YzTKgLccjZhTSDM9YuVaPwxo', 'LanMV9sAd7wArD4vJFi2qDdfnVhFxYSUg6eADduJ3uj', 'PhoeNiXZ8ByJGLkxNfZRnkUfjvmuYqLR89jjFHGqdXY', 'cpamdpZCGKUy5JxQXB4dcpGPiikHawvSWAd6mEn1sGG', 'dPro1D5wPHhMkNjotyL6wV6u3RZ9ZUrbBPkmsnQEjt4', 'dbcij3LWUppWqq96dh6gJWwBifmcGfLSB5D4DuSMaqN', 'jupoNjAxXgZ4rjzxzPMP4oxduvQsQtZzyknqvzYNrNu', 'pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA', 'whirLbMiicVdio4qvUfM5KAg6Ct8VwpYzGff3uctyCc'}


KNOWN_ASSIGN_PROGRAMS = {"Stake11111111111111111111111111111111111111", "Vote111111111111111111111111111111111111111"}


def _newly_initialized(ixs, acc, newp):
    """Issue 21: True when `acc` is allocated AND assigned in this same transaction to the Stake / Vote program or set up
    as a nonce account (initializeNonce) - a new account, not an existing wallet handed to a program."""
    allocated = assigned = init_nonce = False
    for _i, _inn, ix in ixs:
        prog, typ, info = _parsed(ix)
        if prog != "system":
            continue
        if typ in ("allocate", "allocateWithSeed") and str(info.get("account") or info.get("newAccount")) == acc:
            allocated = True
        if typ in ("assign", "assignWithSeed") and str(info.get("account")) == acc:
            assigned = True
        if typ == "initializeNonce" and str(info.get("nonceAccount")) == acc:
            init_nonce = True
        if typ in ("createAccount", "createAccountWithSeed") and str(info.get("newAccount")) == acc:
            allocated = True
    if init_nonce and assigned:
        return True
    return allocated and assigned and newp in KNOWN_ASSIGN_PROGRAMS


def analyze_sol(tx, sig, fresh_fn=None):
    fresh_fn = fresh_fn or sol_fresh
    f = Facts("solana")
    f.link = "https://solscan.io/tx/" + sig
    meta = tx.get("meta") or {}
    msg = (tx.get("transaction") or {}).get("message") or {}
    keys, signers = [], []
    for k in msg.get("accountKeys") or []:
        pk = k.get("pubkey") if isinstance(k, dict) else k
        keys.append(str(pk))
        if isinstance(k, dict) and k.get("signer"):
            signers.append(str(pk))
    payer = keys[0] if keys else "?"
    f.when = tx.get("blockTime")
    fee = int(meta.get("fee") or 0)
    f.fee = "%s SOL (paid by %s)" % (famt(fee / 1e9), short(payer))
    if meta.get("err") is not None:
        f.status = "failed"
        logs = " ".join(str(x) for x in (meta.get("logMessages") or []))[:20000].lower()
        if "slippage" in logs or "0x1771" in logs:
            f.fail_reason = "the price moved more than the slippage you allowed"
        elif "insufficient" in logs:
            f.fail_reason = "the wallet didn't have enough funds"
        else:
            f.fail_reason = "a program rejected it"
    # token balances
    acct = {}   # token account index -> (mint, owner, decimals)  (post owner wins, as before)
    side_bal = {"preTokenBalances": {}, "postTokenBalances": {}}   # issue 22: owner per side
    dec_known = set()
    for side in ("preTokenBalances", "postTokenBalances"):
        for b in meta.get(side) or []:
            try:
                idx = int(b.get("accountIndex"))
                ui = b.get("uiTokenAmount") or {}
                amt = int(ui.get("amount") or 0)
                dec = int(ui.get("decimals") or 0)
            except (TypeError, ValueError):
                continue
            mint = str(b.get("mint"))
            if ui.get("decimals") is not None:
                dec_known.add(mint)
            acct[idx] = (mint, str(b.get("owner") or "?"), dec)
            side_bal[side][idx] = (mint, str(b.get("owner") or "?"), dec, amt)
    tok_owner = {keys[i]: v[1] for i, v in acct.items() if i < len(keys)}
    tok_mint = {keys[i]: v[0] for i, v in acct.items() if i < len(keys)}
    decs = {v[0]: v[2] for v in acct.values()}
    pre_owner = {keys[i]: v[1] for i, v in side_bal["preTokenBalances"].items() if i < len(keys)}
    owner_delta = {}   # (owner, mint|"SOL") -> float
    raw_owner_delta = {}   # same, in raw units, for mints whose decimals are unknown
    for side, sign in (("preTokenBalances", -1), ("postTokenBalances", 1)):
        for _idx, (mint, owner, dec, amt) in side_bal[side].items():
            k = (owner, "SOL" if mint == WSOL else mint)
            if mint in dec_known or mint == WSOL:
                owner_delta[k] = owner_delta.get(k, 0.0) + sign * amt / (10 ** dec)
            else:
                raw_owner_delta[k] = raw_owner_delta.get(k, 0) + sign * amt
    pre, post = meta.get("preBalances") or [], meta.get("postBalances") or []
    for i, pk in enumerate(keys):
        if i in acct or i >= len(pre) or i >= len(post):
            continue
        d = int(post[i]) - int(pre[i]) + (fee if i == 0 else 0)
        if d:
            owner_delta[(pk, "SOL")] = owner_delta.get((pk, "SOL"), 0.0) + d / 1e9
    ixs = _ix_list(tx)
    progs = []
    for _i, inner, ix in ixs:
        pid = str(ix.get("programId") or "")
        if not inner and pid and pid not in progs:
            progs.append(pid)
    # owners of accounts created in this tx (initializeAccount*)
    init_owner = {}   # FULLAUDIT_TX_H 07|0: owner at creation (post balances already show a NEW owner)
    run_owner = {}    # owner as changed so far, in instruction order
    for _i, _inn, ix in ixs:
        prog, typ, info = _parsed(ix)
        if prog.startswith("spl-token") and typ.startswith("initializeAccount") and info.get("account"):
            tok_owner.setdefault(info["account"], str(info.get("owner") or "?"))
            tok_mint.setdefault(info["account"], str(info.get("mint") or ""))
            init_owner.setdefault(info["account"], str(info.get("owner") or ""))
    mints = sorted({m for (_o, m) in owner_delta if m != "SOL"} | {m for m in tok_mint.values() if m})
    for _i, _inn, ix in ixs:
        prog, typ, info = _parsed(ix)
        if prog.startswith("spl-token") and info.get("mint"):
            mints.append(str(info["mint"]))
    syms = sol_symbols(sorted(set(mints)))

    def sym(m):
        return "SOL" if m in ("SOL", WSOL) else syms.get(m, "token " + short(m))

    def name(a):
        return SOL_PROGRAMS.get(a) or short(a)
    plumbing = {"ComputeBudget111111111111111111111111111111", "11111111111111111111111111111111",
                "ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL", "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
                "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"}
    f.programs = [SOL_PROGRAMS.get(p, "program " + short(p)) for p in progs if p not in plumbing] or \
        [SOL_PROGRAMS.get(p, "program " + short(p)) for p in progs if p != "ComputeBudget111111111111111111111111111111"]
    dex = [p for p in f.programs if p in DEX_PROGRAMS]
    # instructions
    transfers = {}
    raw_mints = set()   # v4 Low 5: mints transferred with unknown decimals (amounts are raw units)
    approvals_here = False
    first_top = True
    for top_i, inner, ix in ixs:
        prog, typ, info = _parsed(ix)
        if not inner and top_i == 0 and prog == "system" and typ == "advanceNonce":
            f.nonce = True
        if not inner and first_top and str(ix.get("programId") or "").startswith("ComputeBudget"):
            continue
        if not inner:
            first_top = False
        if prog == "system":
            if typ in ("transfer", "transferWithSeed"):
                src, dst = str(info.get("source") or "?"), str(info.get("destination") or "?")
                if tok_owner.get(dst) == src:
                    continue   # wrapping SOL into the sender's own wSOL account
                k = (src, dst, "SOL")
                transfers[k] = transfers.get(k, 0.0) + int(info.get("lamports") or 0) / 1e9
            elif typ == "advanceNonce":
                if not f.nonce:   # issue 20: only a FIRST AdvanceNonce makes a durable-nonce transaction
                    f.lines.append("Advanced a nonce account %s later in the transaction (not a durable-nonce use)"
                                   % short(info.get("nonceAccount")))
            elif typ == "authorizeNonce":
                f.flag("high", "\u26A0\uFE0F The durable nonce account %s was handed to a NEW authority %s. Whoever holds "
                       "it can send pre-signed transactions from that nonce later." % (
                           short(info.get("nonceAccount")), short(info.get("newAuthorized"))), drain=True)
                f.lines.append("Changed nonce authority of %s to %s" % (short(info.get("nonceAccount")), short(info.get("newAuthorized"))))
            elif typ in ("initializeNonce",):
                f.lines.append("Created a durable nonce account %s (authority %s)" % (short(info.get("nonceAccount")), short(info.get("nonceAuthority"))))
                if str(info.get("nonceAuthority")) not in signers:
                    f.flag("high", "\u26A0\uFE0F A durable nonce account was set up with an authority that didn't sign this "
                           "transaction (%s). That lets someone else hold pre-signed transactions." % short(info.get("nonceAuthority")), drain=True)
            elif typ in ("assign", "assignWithSeed"):
                acc, newp = str(info.get("account") or ""), str(info.get("owner") or "")
                f.lines.append("Account %s was assigned to program %s" % (short(acc), name(newp)))
                if acc in signers and newp != "11111111111111111111111111111111" and _newly_initialized(ixs, acc, newp):                         # issue 21: a new account created in this tx (Allocate + Assign) for Stake / nonce use
                        pass
                elif acc in signers and newp != "11111111111111111111111111111111":
                    f.flag("high", "\U0001F6A8 Wallet %s was ASSIGNED to program %s. That hands control of the wallet to "
                           "that program, a known drainer trick." % (short(acc), name(newp)), drain=True)
        elif prog.startswith("spl-token"):
            if typ in ("transfer", "transferChecked", "transferCheckedWithFee"):   # issue 22: Token-2022 fee transfers
                src, dst = str(info.get("source") or "?"), str(info.get("destination") or "?")
                mint = str(info.get("mint") or tok_mint.get(src) or tok_mint.get(dst) or "")
                raw_note = ""
                if "tokenAmount" in info:
                    try:
                        amt = float((info.get("tokenAmount") or {}).get("uiAmountString") or 0)
                    except (TypeError, ValueError):
                        amt = 0.0
                else:
                    if mint in dec_known or mint == WSOL:
                        amt = int(info.get("amount") or 0) / (10 ** decs.get(mint, 0))
                    else:   # issue 22: decimals unknown -> say these are raw units
                        amt = float(int(info.get("amount") or 0))
                        raw_note = " (raw units, decimals unknown)"
                so, do = tok_owner.get(src, src), tok_owner.get(dst, dst)
                auth = str(info.get("authority") or info.get("multisigAuthority") or "")
                if auth and auth != so and so != src:
                    _delegate_check(f, inner, top_i, ixs, ix, src, dst, so, do, auth, amt, mint, sym, signers)
                if raw_note and so != do:   # v4 Low 5: label the Sent / summary line itself instead of a duplicate line
                    raw_mints.add(mint or "?")
                if so == do:
                    continue
                k = (so, do, mint or "?")
                transfers[k] = transfers.get(k, 0.0) + amt
            elif typ in ("approve", "approveChecked"):
                approvals_here = True
                src = str(info.get("source") or "")
                mint = str(info.get("mint") or tok_mint.get(src) or "")
                owner = str(info.get("owner") or tok_owner.get(src) or "?")
                if "tokenAmount" in info:
                    raw = int((info.get("tokenAmount") or {}).get("amount") or 0)
                    dec = int((info.get("tokenAmount") or {}).get("decimals") or 0)
                else:
                    raw = int(info.get("amount") or 0)
                    dec = decs.get(mint, 0)
                unlimited = raw >= 2 ** 63
                amt_t = "UNLIMITED" if unlimited else famt(raw / (10 ** dec))
                f.lines.append("Approval: %s let %s spend %s %s" % (short(owner), short(info.get("delegate")), amt_t, sym(mint or "?")))
                if unlimited:
                    f.flag("high", "\U0001F6A8 UNLIMITED approval: %s can move ALL of wallet %s's %s at any time, without asking "
                           "again." % (short(info.get("delegate")), short(owner), sym(mint or "?")), drain=True)
                else:
                    f.flag("med", "\u26A0\uFE0F Token approval (delegate) given to %s. On Solana, normal apps rarely need one. "
                           "Revoke it if you don't know why it's there." % short(info.get("delegate")))
            elif typ == "revoke":
                f.lines.append("Revoked the approval on token account %s \u2705" % short(info.get("source")))
            elif typ == "setAuthority":
                acc = str(info.get("account") or info.get("mint") or "?")
                at = str(info.get("authorityType") or "?")
                new = info.get("newAuthority")
                new_t = short(new) if new else "nobody (removed)"
                f.lines.append("Authority change: %s on %s \u2192 %s" % (at, short(acc), new_t))
                cur_owner = run_owner.get(acc) or pre_owner.get(acc) or init_owner.get(acc) or None
                if at == "accountOwner" and new:
                    run_owner[acc] = str(new)
                if at in ("accountOwner", "closeAccount") and new and cur_owner and str(new) == cur_owner:
                    # issue 21: authority set back to the current owner is harmless
                    f.flag("info", "\u2139\uFE0F The %s of token account %s was set (back) to its own owner %s. Harmless." % (
                        "owner" if at == "accountOwner" else "close authority", short(acc), short(cur_owner)))
                elif at == "accountOwner":
                    f.flag("high", "\U0001F6A8 OWNERSHIP CHANGE: token account %s (%s) now has a new owner: %s. Whoever that is "
                           "can take everything in it. This is a common drainer trick." % (
                               short(acc), sym(tok_mint.get(acc, "?")), new_t), drain=True)
                elif at == "closeAccount":
                    # issue 21: a close authority can close the account and take its SOL deposit, not move the tokens
                    f.flag("high" if new else "info", ("\u26A0\uFE0F CLOSE AUTHORITY CHANGE: token account %s (%s) now has a new "
                           "close authority: %s. It can close the account and take its small SOL deposit (and any tokens left "
                           "in it when closed). It cannot normally move the tokens by itself." % (
                               short(acc), sym(tok_mint.get(acc, "?")), new_t)) if new else
                           "\u2139\uFE0F The close authority of token account %s was removed." % short(acc), drain=bool(new))
                elif at in ("mintTokens", "freezeAccount"):
                    f.flag("info", "\u2139\uFE0F The %s authority of token %s was %s." % (
                        "mint" if at == "mintTokens" else "freeze", sym(acc),
                        "removed (renounced)" if not new else "moved to " + short(new)))
            elif typ == "closeAccount":
                acc, dst, own = str(info.get("account") or ""), str(info.get("destination") or ""), str(info.get("owner") or "")
                if dst and own and dst != own and dst not in signers:
                    f.lines.append("Closed token account %s and sent its SOL deposit to %s" % (short(acc), short(dst)))
                    f.flag("med", "\u26A0\uFE0F A token account was closed and its SOL deposit went to someone else (%s)." % short(dst))
                elif tok_mint.get(acc) != WSOL and acc in tok_owner and acc not in [keys[i] for i in acct if acct[i][0] == WSOL]:
                    f.lines.append("Closed empty token account %s (its small SOL deposit came back)" % short(acc))
            elif typ in ("burn", "burnChecked"):
                mint = str(info.get("mint") or tok_mint.get(str(info.get("account"))) or "?")
                ta = info.get("tokenAmount") or {}
                amt = ta.get("uiAmountString") if ta else None
                f.lines.append("Burned %s %s" % (famt(amt) if amt else "some", sym(mint)))
            elif typ in ("mintTo", "mintToChecked"):
                mint = str(info.get("mint") or "?")
                f.lines.append("Minted new %s" % sym(mint))
    if "Bubblegum (compressed NFTs)" in f.programs or "Metaplex Core" in f.programs:
        f.lines.append("Includes a compressed / Core NFT action (details not decoded here)")
    # wallet changes per owner
    by_owner = {}
    for (o, m), d in owner_delta.items():
        if abs(d) < 1e-9:
            continue
        by_owner.setdefault(o, {})[m] = d
    ordered = [o for o in signers if o in by_owner] + sorted(
        [o for o in by_owner if o not in signers], key=lambda o: -len(by_owner[o]))
    for o in ordered[:5]:
        parts = []
        for m, d in sorted(by_owner[o].items(), key=lambda kv: (kv[0] != "SOL", kv[0])):
            nft = m != "SOL" and decs.get(m) == 0 and abs(d) == 1
            parts.append("%s%s %s%s" % ("+" if d > 0 else "", famt(d), sym(m), " (NFT)" if nft else ""))
        tag = " (signer)" if o in signers else (" (" + SOL_PROGRAMS[o] + ")" if o in SOL_PROGRAMS else "")
        f.changes.append("%s%s: %s" % (short(o), tag, ", ".join(parts[:6])))
    for (o, m), d in sorted(raw_owner_delta.items()):   # issue 22: decimals unknown -> raw units, labelled
        if d:
            f.changes.append("%s: %s%s %s (raw units, decimals unknown)" % (short(o), "+" if d > 0 else "", d, sym(m)))
    # issue 22: ownership moved without an amount change (SetAuthority accountOwner)
    for i, (mint, _post_o, _dec) in acct.items():
        pre = side_bal["preTokenBalances"].get(i)
        post = side_bal["postTokenBalances"].get(i)
        if pre and post and pre[1] != post[1] and i < len(keys):
            f.changes.append("Token account %s (%s): owner changed from %s to %s" % (
                short(keys[i]), sym(mint), short(pre[1]), short(post[1])))
    # signer summary / swap
    me = payer
    if not by_owner.get(payer) and len(signers) > 1:   # issue 22: a separate fee payer sponsored the transaction
        for sg in signers:
            if sg != payer and by_owner.get(sg):
                me = sg
                break
    mine = by_owner.get(me, {})
    negs = {m: d for m, d in mine.items() if d < 0}
    poss = {m: d for m, d in mine.items() if d > 0}
    if len(negs) > 1 and "SOL" in negs and negs["SOL"] > -0.0025:
        negs.pop("SOL")
    if len(poss) > 1 and "SOL" in poss and poss["SOL"] < 0.0025:
        poss.pop("SOL")
    if "SOL" in negs and negs["SOL"] > -0.0025 and poss and not dex:
        negs.pop("SOL")
    swap = bool(negs) and bool(poss) and f.status == "ok"
    if swap:
        outs = ", ".join("%s %s" % (famt(-d), sym(m)) for m, d in negs.items())
        ins = ", ".join("%s %s" % (famt(d), sym(m)) for m, d in poss.items())
        via = (" using " + dex[0]) if dex else ""
        f.summary.append("Wallet %s swapped %s for %s%s." % (short(me), outs, ins, via))
        f.lines.insert(0, "Swap: OUT %s \u2192 IN %s%s" % (outs, ins, via))
        for (src, dst, m), amt in sorted(transfers.items(), key=lambda kv: -1 if kv[0][2] == "SOL" else 0)[:8]:
            if amt > 0:   # FULLAUDIT_TX_H 07|1: show the transfers behind a swap too
                f.lines.append("Sent %s %s from %s to %s" % (famt(amt), sym(m), short(src), short(dst)))
    else:
        tl = sorted(transfers.items(), key=lambda kv: -1 if kv[0][2] == "SOL" else 0)
        for (src, dst, m), amt in tl[:8]:
            if amt <= 0:
                continue
            nft = m not in ("SOL", "?") and decs.get(m) == 0 and amt == 1
            what = ("NFT " + sym(m)) if nft else "%s %s" % (famt(amt), sym(m))
            if m in raw_mints:
                what += " (raw units, decimals unknown)"
            f.lines.append("Sent %s from %s to %s" % (what, short(src), short(dst)))
        if len(tl) > 8:
            f.lines.append("\u2026and %d more transfers" % (len(tl) - 8))
        if f.status == "ok":
            sent = [(k, v) for k, v in transfers.items() if v > 0]
            if len(sent) == 1:
                (src, dst, m), amt = sent[0]
                nft = m not in ("SOL", "?") and decs.get(m) == 0 and amt == 1
                what1 = ("an NFT (" + sym(m) + ")") if nft else "%s %s" % (famt(amt), sym(m))
                if m in raw_mints:
                    what1 += " (raw units, decimals unknown)"
                f.summary.append("Wallet %s sent %s to %s." % (short(src), what1, short(dst)))
            elif sent:
                f.summary.append("This transaction moved %d different amounts between wallets (listed below)." % len(sent))
            elif f.lines:
                f.summary.append("This transaction changed accounts or permissions (no simple send). Details below.")
            else:
                f.summary.append("Wallet %s used %s. No tokens changed hands that I can see." % (
                    short(me), ", ".join(f.programs[:3]) or "a program"))
    # many tokens leaving one wallet
    for o, ch in by_owner.items():
        if o in SOL_PROGRAMS:
            continue
        out_assets = [m for m, d in ch.items() if d < 0 and not (m == "SOL" and d > -0.01)]
        in_assets = [m for m, d in ch.items() if d > 0 and not (m == "SOL" and d < 0.01)]
        if len(out_assets) >= 3 and not in_assets:
            f.flag("high", "\U0001F6A8 %d different tokens left wallet %s in ONE transaction and nothing came back. That's "
                   "what a wallet drain (sweep) looks like." % (len(out_assets), short(o)), drain=True)
        elif len(out_assets) >= 3:   # FULLAUDIT_TX_H 07|1: a dust token sent back must not hide a sweep
            f.flag("high", "\U0001F6A8 %d different tokens left wallet %s in ONE transaction. Something came back, but a "
                   "normal swap almost never sends 3+ different tokens at once. If you didn't mean to trade all of them, "
                   "this is what a disguised wallet drain looks like." % (len(out_assets), short(o)), drain=True)
    if f.nonce:
        f.flag("high", "\u26A0\uFE0F This transaction used a DURABLE NONCE. It may have been signed long before it was sent. "
               "Scammers use this to get you to sign now and drain you later. If you didn't set this up on purpose, read: "
               + NONCE_GUIDE, drain=False)
    # fresh recipients when it looks like a drain or follows an approval
    if f.drain or approvals_here:
        recips = []
        for (_src, dst, _m), amt in transfers.items():
            if dst not in recips and dst not in signers and dst not in SOL_PROGRAMS and amt > 0:
                recips.append(dst)
        for r_ in recips[:3]:
            fr = fresh_fn(r_, f.when)
            if fr:
                f.flag("high", "\U0001F6A8 Funds went to a BRAND-NEW wallet (%s) with almost no history%s. Drainers use "
                       "fresh wallets." % (short(r_), ", right after an approval" if approvals_here else ""), drain=True)
    if f.status == "failed":
        _mark_failed_attempts(f)
    return f


def _mark_failed_attempts(f):
    """Issue 13: a failed transaction changed nothing. Describe actions as ATTEMPTED and drop the current-danger tone."""
    out = []
    for lvl, t in f.warn:
        t2 = t.replace("\U0001F6A8 ", "").replace("\u26A0\uFE0F ", "")
        out.append(("info" if lvl in ("high", "med") else lvl,
                    "\u2139\uFE0F ATTEMPTED (the transaction FAILED, so this did NOT happen): " + t2))
    f.warn = out
    f.drain = False
    f.lines = [("Attempted: " + x) if not x.startswith("Attempted") else x for x in f.lines]


# ---------------- EVM ----------------
def _h2i(x):
    try:
        return int(str(x), 16)
    except (TypeError, ValueError):
        return 0


def _addr(word):
    w = str(word or "")
    return ("0x" + w[-40:]).lower() if len(w) >= 40 else ""


def _words(data):
    d = str(data or "")[2:] if str(data or "").startswith("0x") else str(data or "")
    return [d[i:i + 64] for i in range(0, len(d) - len(d) % 64, 64)]


def _p2_signature_moves(sel, args):
    """v4 M1: decode Permit2 SignatureTransfer calldata -> [(token, owner, recipient, amount)].
    Single: head = permit.permitted.token, .amount, permit.nonce, permit.deadline, transferDetails.to,
            transferDetails.requestedAmount, owner, sig offset  (witness adds witness / string offset).
    Batch:  head = offset(permit), offset(transferDetails[]), owner, sig offset  (witness adds witness / string offset).
            permit = offset(permitted[]), nonce, deadline; permitted[i] = (token, amount);
            transferDetails[i] = (to, requestedAmount)."""
    out = []
    try:
        if sel in SEL_P2_SIG_SINGLE:
            if len(args) >= 7:
                out.append((_addr(args[0]), _addr(args[6]), _addr(args[4]), _h2i(args[5])))
        elif sel in SEL_P2_SIG_BATCH and len(args) >= 4:
            owner = _addr(args[2])
            p = _h2i(args[0]) // 32
            d = _h2i(args[1]) // 32
            pa = p + _h2i(args[p]) // 32
            n_tok = _h2i(args[pa])
            da = d   # the offset points straight at the array length
            n_det = _h2i(args[da])
            for i in range(min(n_tok, n_det, 20)):
                token = _addr(args[pa + 1 + 2 * i])
                rcpt = _addr(args[da + 1 + 2 * i])
                amount = _h2i(args[da + 2 + 2 * i])
                out.append((token, owner, rcpt, amount))
    except (IndexError, ValueError):
        pass
    return out


def _p2_allowance_moves(sel, args):
    """v4 M1: decode Permit2 AllowanceTransfer.transferFrom calldata -> [(token, from, to, amount)].
    Single: from, to, amount, token. Batch: offset(details[]); details[i] = (from, to, amount, token)."""
    out = []
    try:
        if sel == SEL_P2_TRANSFER and len(args) >= 4:
            out.append((_addr(args[3]), _addr(args[0]), _addr(args[1]), _h2i(args[2])))
        elif sel == SEL_P2_TRANSFER_BATCH and args:
            a = _h2i(args[0]) // 32
            n = _h2i(args[a])
            for i in range(min(n, 20)):
                j = a + 1 + 4 * i
                out.append((_addr(args[j + 3]), _addr(args[j]), _addr(args[j + 1]), _h2i(args[j + 2])))
    except (IndexError, ValueError):
        pass
    return out


def fetch_evm_on(chain, h):
    """Issue 1: only a validated 66-character hash (0x + 64 hex) taken from an explorer link is ever sent.
    Issue 10: a null answer is re-checked on the fallback providers before it counts as 'not found'."""
    if not isinstance(h, str) or len(h) != 66 or not EVM_HASH.match(h):
        raise ValueError("refusing to send a value that is not a 66-character tx hash")
    urls = CHAINS[chain]["rpcs"]
    ok, tx = rpc(urls, "eth_getTransactionByHash", [h], skip_null=True)
    if not ok:
        return "error", None
    if not isinstance(tx, dict):
        return "notfound", None
    if not tx.get("blockNumber"):
        return "pending", {"tx": tx}
    ok, rc = rpc(urls, "eth_getTransactionReceipt", [h], skip_null=True)
    if not ok or not isinstance(rc, dict):
        return ("pending", {"tx": tx}) if ok else ("error", None)
    okb, blk = rpc(urls, "eth_getBlockByNumber", [tx.get("blockNumber"), False])
    ts = _h2i(blk.get("timestamp")) if okb and isinstance(blk, dict) else None
    return "ok", {"tx": tx, "rc": rc, "ts": ts}


def fetch_evm(h, chain=None):
    """-> (status, chain, data). Tries the given chain, else Ethereum, Base and BNB Chain together."""
    chains = [chain] if chain else list(CHAIN_ORDER)
    if len(chains) == 1:   # v4 M2: no worker thread needed, so the caller's deadline applies directly
        c = chains[0]
        res = [(c,) + fetch_evm_on(c, h)]
    else:
        dl = current_deadline()   # v4 M2: pass the job deadline into each worker thread

        def one(c):
            return (c,) + _in_deadline(dl, fetch_evm_on, c, h)
        with ThreadPoolExecutor(max_workers=len(chains)) as ex:
            res = list(ex.map(one, chains))
    for want in ("ok", "pending"):
        for c, st, data in res:
            if st == want:
                return st, c, data
    if any(st == "error" for _c, st, _d in res):
        return "error", None, None
    return "notfound", None, None


def _decode_string(hexdata):
    d = str(hexdata or "")[2:]
    try:
        if len(d) >= 128:
            ln = int(d[64:128], 16)
            if 0 < ln <= 64:
                return bytes.fromhex(d[128:128 + ln * 2]).decode("utf-8", "ignore")
        if len(d) == 64:
            return bytes.fromhex(d).rstrip(b"\x00").decode("utf-8", "ignore")
    except (ValueError, UnicodeDecodeError):
        return None
    return None


META_FAIL_TTL = 120.0        # a failed decimals lookup is retried after 2 minutes
META_NODEC_TTL = 6 * 3600.0  # a contract that answers without decimals() (e.g. an NFT) is remembered for 6 hours


def evm_token(chain, addr):
    k = (chain, addr.lower())
    if k in EVM_TOKENS:
        return EVM_TOKENS[k]
    hit = _meta_get("evm:%s:%s" % k)
    if hit:
        return hit
    urls = CHAINS[chain]["rpcs"]
    ok1, s = rpc(urls, "eth_call", [{"to": addr, "data": "0x95d89b41"}, "latest"], timeout=6.0)
    ok2, d = rpc(urls, "eth_call", [{"to": addr, "data": "0x313ce567"}, "latest"], timeout=6.0)
    sym = _decode_string(s) if ok1 and s and s != "0x" else None
    sym = re.sub(r"[^A-Za-z0-9$._-]", "", sym or "")[:12] or ("token " + short(addr, 5))
    dec = _h2i(d) if ok2 and d and d != "0x" else None
    if dec is not None and dec > 36:
        dec = None
    val = (sym, dec)
    if dec is not None:
        _meta_put("evm:%s:%s" % k, val)                      # complete: keep
    elif ok2:
        _meta_put("evm:%s:%s" % k, val, ttl=META_NODEC_TTL)  # answered, but no decimals(): NFT-like
    elif ok1:
        _meta_put("evm:%s:%s" % k, val, ttl=META_FAIL_TTL)   # decimals lookup failed: retry soon
    return val


def evm_is_contract(chain, addr):
    ok, code = rpc(CHAINS[chain]["rpcs"], "eth_getCode", [addr, "latest"], timeout=6.0)
    if not ok:
        return None
    if isinstance(code, str) and code.lower().startswith("0xef0100"):
        return False   # FULLAUDIT_TX_H 07|2: EIP-7702 delegated wallet = still a person's wallet, not an app contract
    return bool(code) and code not in ("0x", "0x0")


def evm_fresh(chain, addr):
    """True when the address has never sent a transaction and has no code (brand-new wallet)."""
    ok, n = rpc(CHAINS[chain]["rpcs"], "eth_getTransactionCount", [addr, "latest"], timeout=6.0)
    if not ok:
        return None
    if _h2i(n) > 0:
        return False
    c = evm_is_contract(chain, addr)
    return c is False


def method_name(selector):
    if selector in METHODS:
        return METHODS[selector], "known"
    hit = _meta_get("4b:" + selector)
    if hit:
        return hit, "4byte"
    st, j = http_get(FOURBYTE + selector)
    if st == 200 and isinstance(j, dict) and j.get("results"):
        rows = sorted((r for r in j["results"] if isinstance(r, dict) and r.get("text_signature")), key=lambda r: r.get("id") or 0)
        if rows:
            nm = re.sub(r"[^A-Za-z0-9_(),\[\]]", "", str(rows[0]["text_signature"]))[:60]
            _meta_put("4b:" + selector, nm)
            return nm, "4byte"
    return None, None


def _batch_items(w):
    """ERC-1155 TransferBatch data: two dynamic arrays (ids, values). -> list of (id, value) or None."""
    try:
        o1, o2 = _h2i(w[0]) // 32, _h2i(w[1]) // 32
        n = _h2i(w[o1])
        if n > 200 or _h2i(w[o2]) != n:
            return None
        return tuple((_h2i(w[o1 + 1 + i]), _h2i(w[o2 + 1 + i])) for i in range(n))
    except (IndexError, TypeError):
        return None


def analyze_evm(chain, data, token_fn=None, contract_fn=None, fresh_fn=None):
    token_fn = token_fn or evm_token
    contract_fn = contract_fn or evm_is_contract
    fresh_fn = fresh_fn or evm_fresh
    C = CHAINS[chain]
    tx, rc = data["tx"], data.get("rc") or {}
    h = str(tx.get("hash") or "").lower()
    f = Facts(chain)
    f.link = C["explorer"] + h
    f.when = data.get("ts")
    sender = str(tx.get("from") or "").lower()
    to = str(tx.get("to") or "").lower() if tx.get("to") else ""
    inp = str(tx.get("input") or "0x")
    sel = inp[:10] if len(inp) >= 10 else "0x"
    value = _h2i(tx.get("value")) / 1e18
    gas = _h2i(rc.get("gasUsed")) * _h2i(rc.get("effectiveGasPrice") or tx.get("gasPrice"))
    gas += _h2i(rc.get("l1Fee")) if rc.get("l1Fee") else 0
    f.fee = "%s %s (paid by %s)" % (famt(gas / 1e18), C["native"], short(sender, 6))
    if _h2i(rc.get("status")) != 1:
        f.status = "failed"
        f.fail_reason = "the contract rejected it (for example slippage, not enough balance, or an expired quote)"
    auths = tx.get("authorizationList") or []
    if str(tx.get("type") or "").lower() in ("0x4", "4") or auths:   # FULLAUDIT_TX_H 07|2: EIP-7702 wallet delegation
        delegates = []
        for au in auths if isinstance(auths, list) else []:
            da = str((au or {}).get("address") or "").lower() if isinstance(au, dict) else ""
            if da:
                delegates.append(da)
        real = [x for x in delegates if x.strip("0x") and int(x, 16) != 0] if delegates else []
        if real or not delegates:
            f.flag("high", "\U0001F6A8 WALLET DELEGATION (EIP-7702): this transaction hands control of a wallet to contract "
                   "code%s. Whoever controls that code can move EVERYTHING in the delegating wallet. Only OK if you "
                   "upgraded to a smart wallet on purpose, inside a wallet app you trust." % (
                       (" at " + ", ".join(short(x, 6) for x in real[:3])) if real else ""), drain=True)
        else:
            f.flag("info", "\u2139\uFE0F This transaction removed an EIP-7702 wallet delegation (set back to a plain wallet).")
    mname, msrc = (None, None)
    if sel != "0x":
        mname, msrc = method_name(sel)
    label_to = KNOWN_SPENDERS.get(to)
    tokcache = {}

    def tok(a):
        if a not in tokcache:
            tokcache[a] = token_fn(chain, a) if len(tokcache) < 10 else ("token " + short(a, 5), None)
        return tokcache[a]

    def amt(a, raw):
        sym, dec = tok(a)
        return ("%s %s" % (famt(raw / (10 ** dec)), sym)) if dec is not None else ("%s (raw units) %s" % (raw, sym))

    def who(a):
        return KNOWN_SPENDERS.get(a) or short(a, 6)
    # logs
    transfers, approvals, approval_all, deltas = [], [], [], {}
    p2_grants = []        # issue 2: (token, owner, spender, amount, via)
    wraps = []            # issue 23: ("wrap"|"unwrap", who, amount)
    weth_out = 0
    wrapped = WRAPPED_NATIVE.get(chain, set())
    logs = rc.get("logs") or [] if f.status == "ok" else []
    for lg in logs:
        tp = [str(t).lower() for t in (lg.get("topics") or [])]
        if not tp:
            continue
        a = str(lg.get("address") or "").lower()
        w = _words(lg.get("data"))
        if tp[0] == T_TRANSFER and len(tp) == 3 and w:
            fr, too, raw = _addr(tp[1]), _addr(tp[2]), _h2i(w[0])
            transfers.append(("erc20", a, fr, too, raw))
            deltas[(fr, a)] = deltas.get((fr, a), 0) - raw
            deltas[(too, a)] = deltas.get((too, a), 0) + raw
        elif tp[0] == T_TRANSFER and len(tp) == 4:
            transfers.append(("nft", a, _addr(tp[1]), _addr(tp[2]), _h2i(tp[3])))
        elif tp[0] == T_1155_SINGLE and len(tp) == 4 and len(w) >= 2:
            transfers.append(("1155", a, _addr(tp[2]), _addr(tp[3]), (_h2i(w[0]), _h2i(w[1]))))
        elif tp[0] == T_1155_BATCH and len(tp) == 4:
            transfers.append(("1155b", a, _addr(tp[2]), _addr(tp[3]), _batch_items(w)))
        elif a == PERMIT2 and tp[0] in (T_P2_APPROVAL, T_P2_PERMIT) and len(tp) == 4 and w:
            # issue 2: Permit2 Approval / Permit(owner, token, spender, amount, expiration[, nonce])
            p2_grants.append(("0x" + tp[2][-40:], _addr(tp[1]), _addr(tp[3]), _h2i(w[0]),
                              "Permit2 permit" if tp[0] == T_P2_PERMIT else "Permit2 approval"))
        elif a == PERMIT2 and tp[0] == T_P2_LOCKDOWN and len(tp) == 4:
            f.lines.append("Permit2: %s removed %s's permission to spend %s \u2705" % (
                short(_addr(tp[1]), 6), short(_addr(tp[3]), 6), tok(_addr(tp[2]))[0]))
        elif tp[0] == T_APPROVAL and len(tp) == 3 and w:
            approvals.append((a, _addr(tp[1]), _addr(tp[2]), _h2i(w[0])))
        elif tp[0] == T_APPROVAL and len(tp) == 4:
            approvals.append((a, _addr(tp[1]), _addr(tp[2]), None))
        elif tp[0] == T_APPROVAL_ALL and len(tp) == 3 and w:
            approval_all.append((a, _addr(tp[1]), _addr(tp[2]), _h2i(w[0]) != 0))
        elif tp[0] == T_WETH_WITHDRAW and len(tp) >= 2 and w and a in wrapped:
            weth_out += _h2i(w[0])
            wraps.append(("unwrap", _addr(tp[1]), _h2i(w[0])))
        elif tp[0] == T_WETH_DEPOSIT and len(tp) >= 2 and w and a in wrapped:
            wraps.append(("wrap", _addr(tp[1]), _h2i(w[0])))
    # decode the call itself when no event shows it (failed txs, odd tokens)
    args = _words("0x" + inp[10:]) if len(inp) > 10 else []
    if f.status == "failed" and mname in ("approve", "increaseAllowance") and len(args) >= 2:
        approvals.append((to, sender, _addr(args[0]), _h2i(args[1])))
    if f.status == "failed" and mname == "setApprovalForAll" and len(args) >= 2:
        approval_all.append((to, sender, _addr(args[0]), _h2i(args[1]) != 0))
    if not approvals and mname in ("approve", "increaseAllowance") and len(args) >= 2 and f.status == "ok":
        approvals.append((to, sender, _addr(args[0]), _h2i(args[1])))
    if not approval_all and mname == "setApprovalForAll" and len(args) >= 2 and f.status == "ok":
        approval_all.append((to, sender, _addr(args[0]), _h2i(args[1]) != 0))
    # issue 2: Permit2 / permit calldata (covers failed txs and missing events)
    p2_moves = []      # v4 M1: decoded Permit2 SignatureTransfer moves (token, owner, recipient, amount)
    p2_sig = False     # v4 M1: the call is a Permit2 SignatureTransfer (even if calldata could not be decoded)
    p2_allow = []      # v4 M1: decoded Permit2 AllowanceTransfer.transferFrom moves (token, from, to, amount)
    if to == PERMIT2:
        if sel == SEL_P2_APPROVE and len(args) >= 3 and not p2_grants:
            p2_grants.append((_addr(args[0]), sender, _addr(args[1]), _h2i(args[2]), "Permit2 approval"))
        elif sel == SEL_P2_PERMIT and len(args) >= 6 and not p2_grants:
            # permit(owner, ((token, amount, expiration, nonce), spender, sigDeadline), signature)
            p2_grants.append((_addr(args[1]), _addr(args[0]), _addr(args[5]), _h2i(args[2]), "Permit2 permit"))
        elif sel == SEL_P2_PERMIT_BATCH and len(args) >= 3 and not p2_grants:
            try:
                off = _h2i(args[1]) // 32
                spender = _addr(args[off + 1])
                n = _h2i(args[off + 3])
                base = off + 4
                for i in range(min(n, 20)):
                    j = base + 4 * i
                    p2_grants.append((_addr(args[j]), _addr(args[0]), spender, _h2i(args[j + 1]), "Permit2 permit"))
            except (IndexError, ValueError):
                pass
        elif sel in SEL_P2_SIG_SINGLE or sel in SEL_P2_SIG_BATCH:
            p2_sig = True
            p2_moves = _p2_signature_moves(sel, args)
        elif sel in (SEL_P2_TRANSFER, SEL_P2_TRANSFER_BATCH):
            p2_allow = _p2_allowance_moves(sel, args)
    permit_calls = []
    if sel == SEL_PERMIT_2612 and len(args) >= 3 and to != PERMIT2:
        permit_calls.append((to, _addr(args[0]), _addr(args[1]), _h2i(args[2]), "permit"))
    elif sel == SEL_PERMIT_DAI and len(args) >= 5:
        allowed = _h2i(args[4]) != 0
        permit_calls.append((to, _addr(args[0]), _addr(args[1]), MAX_UINT256 if allowed else 0, "DAI-style permit"))
    if permit_calls and approvals:
        # v4 Low 4: a successful permit already emitted its ERC-20 Approval event; don't report it twice
        permit_calls = [pc for pc in permit_calls
                        if not any(a == pc[0] and o == pc[1] and sp == pc[2] for (a, o, sp, _raw) in approvals)]
    token_call = mname in ("approve", "increaseAllowance", "transfer", "transferFrom", "safeTransferFrom", "setApprovalForAll",
                           "safeTransferFrom (ERC-1155)", "safeBatchTransferFrom", "permit") or bool(permit_calls)
    to_label = (tok(to)[0] + " token contract") if (token_call and to) else who(to)
    f.programs = [("%s on %s" % (mname, to_label)) if mname else ("contract " + to_label) if to and sel != "0x" else "plain transfer"]
    if mname and msrc == "4byte":
        f.programs[0] += " (method name guessed from 4byte.directory)"
    # approvals (issue 7: evaluate EVERY approval; only the detail lines are limited)
    checks = {"n": 0}

    def is_contract_capped(addr):
        if checks["n"] >= MAX_SPENDER_CHECKS:
            return None
        checks["n"] += 1
        return contract_fn(chain, addr)

    def unlimited_amount(a, raw, p2=False):
        """Issue 15: unlimited = a standard maximum (uint256 / uint160 max, or >= 2^255), not merely >= 2^128."""
        if raw is None:
            return False
        if raw >= 2 ** 255 or raw == MAX_UINT160:
            return True
        return False

    evaluated = []   # (danger rank, detail line or None)
    nft_single_approvals = []
    for (a, owner, spender, raw) in approvals:
        sym = tok(a)[0]
        known = KNOWN_SPENDERS.get(spender)
        if raw is None:
            nft_single_approvals.append((a, owner, spender))
            evaluated.append((1, "NFT approval: %s let %s move one NFT of %s" % (short(owner, 6), who(spender), sym)))
            if not known:
                is_c = is_contract_capped(spender)
                f.flag("high" if is_c is False else "med", "\u26A0\uFE0F NFT approval to %s (%s): it can move that NFT. "
                       "Make sure it's the app you meant to use." % ("a PLAIN WALLET" if is_c is False else
                                                                     "an address I don't recognise", short(spender, 6)),
                       drain=is_c is False)
            continue
        if raw == 0:
            evaluated.append((0, "Revoked: %s removed %s's permission to spend %s \u2705" % (short(owner, 6), who(spender), sym)))
            continue
        unlimited = unlimited_amount(a, raw)
        evaluated.append((3 if (unlimited and not known) else 1,
                          "Approval: %s let %s spend %s %s" % (short(owner, 6), who(spender),
                                                             "UNLIMITED" if unlimited else amt(a, raw).rsplit(" ", 1)[0], sym)))
        if known:
            if unlimited:
                f.flag("info", "\u2139\uFE0F Unlimited %s approval to %s, a well-known app. Normal if you meant to trade "
                       "there, but you can revoke it later." % (sym, known))
            continue
        is_c = is_contract_capped(spender)
        if unlimited:
            extra = (" The spender is a PLAIN WALLET, not an app contract. That's how drainers work." if is_c is False else "")
            f.flag("high", "\U0001F6A8 UNLIMITED approval to an UNKNOWN spender (%s): it can take ALL your %s at any time "
                   "without asking again.%s" % (short(spender, 6), sym, extra), drain=True)
        elif is_c is False:
            f.flag("high", "\U0001F6A8 Approval to a PLAIN WALLET (%s), not an app contract. Real apps don't ask for that."
                   % short(spender, 6), drain=True)
        else:
            f.flag("med", "\u26A0\uFE0F Approval to a contract I don't recognise (%s). Make sure it's the app you meant to use."
                   % short(spender, 6))
    for (a, owner, op, on) in approval_all:
        sym = tok(a)[0]
        if not on:
            evaluated.append((0, "Revoked: %s removed %s's permission over all %s NFTs \u2705" % (short(owner, 6), who(op), sym)))
            continue
        known = KNOWN_SPENDERS.get(op)
        evaluated.append((1 if known else 3, "setApprovalForAll: %s let %s move EVERY %s NFT it owns" % (
            short(owner, 6), who(op), sym)))
        if known:
            f.flag("info", "\u2139\uFE0F Approval for ALL %s NFTs to %s, a well-known marketplace. Normal for listing; "
                   "revoke it if you stop using it." % (sym, known))
        else:
            is_c = is_contract_capped(op)
            f.flag("high", "\U0001F6A8 setApprovalForAll to an UNKNOWN operator (%s): it can take EVERY NFT in the %s "
                   "collection from this wallet, now and later.%s" % (
                       short(op, 6), sym, " It's a plain wallet, not a marketplace contract." if is_c is False else ""), drain=True)
    # issue 2: Permit2 grants and permit signatures
    for (token, owner, spender, amount, via) in p2_grants:
        sym = tok(token)[0]
        if amount == 0:
            evaluated.append((0, "Permit2: %s removed %s's permission to spend %s \u2705" % (
                short(owner, 6), who(spender), sym)))
            continue
        unlimited = amount >= MAX_UINT160 or amount >= 2 ** 159
        known = KNOWN_SPENDERS.get(spender)
        evaluated.append((1 if known and not unlimited else 3, "%s: %s let %s spend %s %s through Permit2" % (
            via, short(owner, 6), who(spender), "UNLIMITED" if unlimited else amt(token, amount).rsplit(" ", 1)[0], sym)))
        if known:
            if unlimited:
                f.flag("info", "\u2139\uFE0F Unlimited %s permission to %s through Permit2, a well-known app. Revoke it later "
                       "if you stop using it." % (sym, known))
            continue
        is_c = is_contract_capped(spender)
        f.flag("high", "\U0001F6A8 PERMIT2 GRANT to an UNKNOWN spender (%s): through Permit2 it can take %s of your %s%s. "
               "Drainers use Permit2 signatures and approvals. Revoke it on revoke.cash (Permit2 tab) if you didn't mean it." % (
                   short(spender, 6), "ALL" if unlimited else amt(token, amount), sym,
                   ". The spender is a PLAIN WALLET, not an app contract" if is_c is False else ""), drain=True)
    for (token, owner, spender, amount, via) in permit_calls:
        sym = tok(token)[0]
        if amount == 0:
            evaluated.append((0, "%s: %s removed %s's permission to spend %s \u2705" % (via, short(owner, 6), who(spender), sym)))
            continue
        unlimited = unlimited_amount(token, amount) or amount == MAX_UINT256
        known = KNOWN_SPENDERS.get(spender)
        evaluated.append((1 if known else 3, "%s: %s let %s spend %s %s (signature approval)" % (
            via, short(owner, 6), who(spender), "UNLIMITED" if unlimited else amt(token, amount).rsplit(" ", 1)[0], sym)))
        if known:
            continue
        is_c = is_contract_capped(spender)
        if unlimited or is_c is False:
            f.flag("high", "\U0001F6A8 %s signature approval to an UNKNOWN spender (%s): it can take %s of your %s. "
                   "Drainers collect these 'gasless' signatures.%s" % (
                       via, short(spender, 6), "ALL" if unlimited else "the approved amount", sym,
                       " The spender is a PLAIN WALLET." if is_c is False else ""), drain=True)
        else:
            f.flag("med", "\u26A0\uFE0F %s signature approval to a contract I don't recognise (%s)." % (via, short(spender, 6)))
    if p2_sig:
        witness = sel in (SEL_P2_WITNESS, SEL_P2_WITNESS_BATCH)
        batch = sel in SEL_P2_SIG_BATCH
        f.lines.append("Permit2 signature transfer%s%s: tokens were moved with a signed Permit2 permission (submitted by %s)"
                       % (" (batch)" if batch else "", " with witness" if witness else "", short(sender, 6)))
        flagged = set()
        for (token, owner_, rcpt, amount) in p2_moves:
            sym = tok(token)[0]
            f.lines.append("Permit2 signature transfer: %s of %s from %s to %s" % (
                amt(token, amount), sym, short(owner_, 6), who(rcpt)))
            if owner_ == sender or (owner_, rcpt) in flagged:
                continue
            flagged.add((owner_, rcpt))
            if rcpt in KNOWN_SPENDERS:
                f.flag("info", "\u2139\uFE0F %s used a Permit2 signature from %s to move %s to %s, a well-known app. "
                       "Normal when that wallet signed a swap or sale." % (short(sender, 6), short(owner_, 6), sym,
                                                                        KNOWN_SPENDERS[rcpt]))
            else:
                f.flag("high", "\U0001F6A8 PERMIT2 SIGNATURE TRANSFER: %s submitted a Permit2 signature from %s and moved "
                       "%s of %s to %s. Drainers use signed Permit2 permissions (\'gasless\' signatures) to pull tokens "
                       "out of a wallet. If %s did not mean to send these tokens, move the rest to a new wallet now." % (
                           short(sender, 6), short(owner_, 6), amt(token, amount), sym, short(rcpt, 6), short(owner_, 6)),
                       drain=True)
        if not p2_moves:
            f.flag("med", "\u26A0\uFE0F A Permit2 signature transfer was submitted by %s. Drainers use signed Permit2 "
                   "permissions, so check whose tokens moved and where they went." % short(sender, 6))
    if p2_allow or (to == PERMIT2 and sel in (SEL_P2_TRANSFER, SEL_P2_TRANSFER_BATCH)):
        f.lines.append("Permit2 allowance transfer: tokens were moved using a Permit2 allowance given earlier")
        for (token, frm, rcpt, amount) in p2_allow:
            f.lines.append("Permit2 allowance transfer: %s of %s from %s to %s" % (
                amt(token, amount), tok(token)[0], short(frm, 6), who(rcpt)))
    shown = sorted(evaluated, key=lambda e: -e[0])
    for _rank, line in shown[:MAX_APPROVAL_DETAIL]:
        f.lines.append(line)
    if len(shown) > MAX_APPROVAL_DETAIL:
        f.lines.append("\u2026and %d more approvals (all were checked for warnings)" % (len(shown) - MAX_APPROVAL_DETAIL))
    if mname in ("permit", "Permit2 permit") and to and to != PERMIT2 and not permit_calls and not KNOWN_SPENDERS.get(to) \
            and f.status == "ok":
        f.flag("med", "\u26A0\uFE0F A permit (signature approval) was submitted. Drainers collect these 'gasless' signatures, "
               "so check who the spender is.")
    # transfers
    agg = {}
    nft_lines = []
    for kind, a, fr, too, raw in transfers:
        if kind == "erc20":
            agg[(fr, too, a)] = agg.get((fr, too, a), 0) + raw
        elif kind == "1155":   # issue 23: show the quantity
            tid, qty = raw
            nft_lines.append("NFT (ERC-1155): %s x %s of %s #%s moved from %s to %s" % (
                qty, "item" if qty == 1 else "items", tok(a)[0], tid if tid < 10 ** 12 else short(str(tid), 4), who(fr), who(too)))
        elif kind == "1155b":
            if raw:
                items = ", ".join("#%s x %s" % (i if i < 10 ** 12 else short(str(i), 4), q) for i, q in raw[:6])
                nft_lines.append("NFT batch (ERC-1155): %d item type(s) of %s (%s%s) moved from %s to %s" % (
                    len(raw), tok(a)[0], items, ", ..." if len(raw) > 6 else "", who(fr), who(too)))
            else:
                nft_lines.append("NFT batch (ERC-1155): %s moved from %s to %s" % (tok(a)[0], who(fr), who(too)))
        else:
            nft_lines.append("NFT: %s #%s moved from %s to %s" % (tok(a)[0], raw if raw is not None and raw < 10 ** 12
                                                                    else short(str(raw), 4), who(fr), who(too)))
    for kind_w, who_w, amt_w in wraps:   # issue 23
        if kind_w == "wrap":
            f.lines.append("Wrapped %s %s into W%s for %s" % (famt(amt_w / 1e18), C["native"], C["native"], short(who_w, 6)))
        else:
            f.lines.append("Unwrapped %s W%s into %s for %s" % (famt(amt_w / 1e18), C["native"], C["native"], short(who_w, 6)))
    native_line = None
    if value > 0:
        native_line = "Sent %s %s from %s to %s" % (famt(value), C["native"], short(sender, 6), who(to))
    # sender net
    mine = {a: d for (o, a), d in deltas.items() if o == sender and d}
    negs = {a: d for a, d in mine.items() if d < 0}
    poss = {a: d for a, d in mine.items() if d > 0}
    native_out = value if value > 0 else 0
    native_in = weth_out / 1e18 if weth_out and not poss else 0
    wrap_only = bool(wraps) and not negs and not poss
    # issue 24: a swap is decided from the sender's net asset changes, independent of approval events
    swap = f.status == "ok" and bool((negs or native_out) and (poss or native_in)) and not wrap_only
    if swap:
        outs = [amt(a, -d) for a, d in negs.items()] + (["%s %s" % (famt(native_out), C["native"])] if native_out else [])
        ins = [amt(a, d) for a, d in poss.items()] + (["about %s %s" % (famt(native_in), C["native"])] if native_in else [])
        via = (" using " + label_to) if label_to else (" using contract " + short(to, 6) if to else "")
        f.summary.append("Wallet %s swapped %s for %s%s." % (short(sender, 6), ", ".join(outs), ", ".join(ins), via))
        f.lines.insert(0, "Swap: OUT %s \u2192 IN %s%s" % (", ".join(outs), ", ".join(ins), via))
    else:
        if native_line:
            f.lines.append(native_line)
        for (fr, too, a), raw in list(agg.items())[:8]:
            f.lines.append("Sent %s from %s to %s" % (amt(a, raw), who(fr), who(too)))
        if len(agg) > 8:
            f.lines.append("\u2026and %d more token transfers" % (len(agg) - 8))
    f.lines.extend(nft_lines[:6])
    if len(nft_lines) > 6:
        f.lines.append("\u2026and %d more NFT moves" % (len(nft_lines) - 6))
    if f.status == "ok" and not f.summary:
        if wrap_only:
            k_w, who_w, amt_w = wraps[0]
            f.summary.append("Wallet %s %s %s %s." % (short(who_w, 6), "wrapped" if k_w == "wrap" else "unwrapped",
                                                   famt(amt_w / 1e18), C["native"]))
        elif p2_grants and any(g[3] for g in p2_grants):
            g = [g for g in p2_grants if g[3]][0]
            f.summary.append("Wallet %s gave %s permission to spend %s through Permit2." % (
                short(g[1], 6), who(g[2]), tok(g[0])[0]))
        elif permit_calls and any(g[3] for g in permit_calls):
            g = [g for g in permit_calls if g[3]][0]
            f.summary.append("A %s signature approval let %s spend wallet %s's %s." % (
                g[4], who(g[2]), short(g[1], 6), tok(g[0])[0]))
        elif approval_all and approval_all[0][3]:
            f.summary.append("Wallet %s gave %s permission to move ALL of its %s NFTs." % (
                short(sender, 6), who(approval_all[0][2]), tok(approval_all[0][0])[0]))
        elif nft_single_approvals and not [x for x in approvals if x[3] is not None]:
            a_, o_, sp_ = nft_single_approvals[0]   # issue 23
            f.summary.append("Wallet %s approved %s to move one NFT of %s." % (short(o_, 6), who(sp_), tok(a_)[0]))
        elif approvals and any(x[3] for x in approvals):
            a, _o, sp, raw = [x for x in approvals if x[3]][0]
            f.summary.append("Wallet %s gave %s permission to spend %s %s." % (
                short(sender, 6), who(sp), "UNLIMITED" if raw >= 2 ** 255 else amt(a, raw).rsplit(" ", 1)[0], tok(a)[0]))
        elif approvals or approval_all:
            f.summary.append("Wallet %s removed (revoked) an approval. ✅" % short(sender, 6))
        elif sel == "0x" and value > 0:
            f.summary.append("Wallet %s sent %s %s to %s." % (short(sender, 6), famt(value), C["native"], who(to)))
        elif mname in SWAP_METHODS and negs and not poss and len(negs) <= 2:   # FULLAUDIT_TX_H 07|1
            outs = ", ".join(amt(a, -d) for a, d in negs.items())
            f.summary.append("Wallet %s swapped %s using %s. What came back was most likely %s, paid as an internal "
                             "transfer that public data doesn't show (check the explorer link)." % (
                                 short(sender, 6), outs, label_to or ("contract " + short(to, 6)), C["native"]))
            f.lines.insert(0, "Swap: OUT %s \u2192 IN probably %s (internal transfer)" % (outs, C["native"]))
        elif len(agg) == 1 and not nft_lines:
            (fr, too, a), raw = list(agg.items())[0]
            f.summary.append("%s sent %s to %s." % ("Wallet " + short(fr, 6), amt(a, raw), who(too)))
        elif nft_lines and not agg:
            f.summary.append("%d NFT move(s) in this transaction (listed below)." % len(nft_lines))
        elif agg or nft_lines:
            f.summary.append("This transaction moved tokens between several wallets (listed below).")
        else:
            f.summary.append("Wallet %s called %s on %s. No tokens moved that I can see." % (
                short(sender, 6), mname or "a function", who(to)))
    # wallet changes
    owners = {}
    for (o, a), d in deltas.items():
        if d:
            owners.setdefault(o, {})[a] = d
    order = ([sender] if sender in owners or value else []) + \
        ([to] if to and to != sender and value and sel == "0x" else []) + \
        sorted([o for o in owners if o != sender and not (o == to and value and sel == "0x")],
               key=lambda o: -len(owners[o]))
    for o in order[:4]:
        parts = []
        if o == sender and value:
            parts.append("-%s %s" % (famt(value), C["native"]))
        if o == to and value and sel == "0x" and o != sender:   # issue 23: recipient of a plain native transfer
            parts.append("+%s %s" % (famt(value), C["native"]))
        for a, d in list(owners.get(o, {}).items())[:5]:
            parts.append(("+" if d > 0 else "-") + amt(a, abs(d)))
        if parts:
            f.changes.append("%s%s: %s" % (who(o), " (sender)" if o == sender else "", ", ".join(parts)))
    # drainer patterns
    out_by = {}
    for kind, a, fr, _too, raw in transfers:
        out_by.setdefault(fr, set()).add((kind, a, raw if kind != "erc20" else None))
    in_by = {t[3] for t in transfers}
    nft_purchase = value > 0 and any(t[0] != "erc20" for t in transfers)   # issue 15: paid in native coin
    nft_count = {}
    for kind, a, fr, _too, raw in transfers:
        if kind != "erc20":
            nft_count[fr] = nft_count.get(fr, 0) + 1
    for o, assets in out_by.items():
        if o in KNOWN_SPENDERS or o == "0x0000000000000000000000000000000000000000":
            continue
        if nft_purchase and o != sender and all(k != "erc20" for (k, _a, _r) in assets) \
                and KNOWN_SPENDERS.get(to) \
                and value >= 0.001 * max(1, nft_count.get(o, 1)):   # FULLAUDIT_R6: only a KNOWN marketplace sale is exempt   # FULLAUDIT_TX_H 07|1: a 1-wei "payment" is not a purchase
            continue   # seller handing over NFTs that were paid for with ETH / BNB
        if len(assets) >= 3 and o not in in_by and not (o == sender and swap):
            f.flag("high", "\U0001F6A8 %d different tokens / NFTs left wallet %s in ONE transaction and nothing came back. "
                   "That's what a wallet drain (sweep) looks like." % (len(assets), short(o, 6)), drain=True)
        elif len({a for (oo, a), dd in deltas.items() if oo == o and dd < 0} |
                 {(k, a, r_) for (k, a, r_) in assets if k != "erc20"}) >= 3 \
                and contract_fn(chain, o) is not True:   # FULLAUDIT_TX_H 07|1 + R6: NET losses of a wallet (not pass-through contracts)
            f.flag("high", "\U0001F6A8 %d different tokens / NFTs left wallet %s in ONE transaction. Something came back, "
                   "but a normal swap almost never sends 3+ different assets at once. If you didn't mean to trade all of "
                   "them, this is what a disguised wallet drain looks like." % (len(assets), short(o, 6)), drain=True)
        elif o not in KNOWN_SPENDERS and o != "0x0000000000000000000000000000000000000000" \
                and len({a for (oo, a), dd in deltas.items() if oo == o and dd < 0}) >= 3:   # FULLAUDIT_R8
            # FULLAUDIT_R7: a smart-contract wallet (Safe / 4337) can be swept too; lower-confidence caution
            f.flag("med", "\u26A0\uFE0F Contract %s lost 3+ different tokens in this transaction. If %s is YOUR smart "
                   "wallet (Safe, account-abstraction wallet) and you didn't mean to move all of them, treat this as a "
                   "possible drain." % (short(o, 6), short(o, 6)))
    victims = [fr for (kind, a, fr, too, raw) in transfers
               if fr not in (sender, to, "0x0000000000000000000000000000000000000000") and kind == "erc20"]   # FULLAUDIT_TX_H 07|1: incoming dust no longer hides a pull
    checked = 0
    lookups = 0
    pulled = set()
    # FULLAUDIT_R6: dedupe, net losers first, confirmed contracts (pools / routers) don't use up the 2 wallet checks
    victims = sorted(dict.fromkeys(victims),
                     key=lambda v_: 0 if any(oo == v_ and dd < 0 for (oo, _a), dd in deltas.items()) else 1)
    for v in victims:
        if v in pulled or checked >= 2 or lookups >= 6:
            continue
        if (KNOWN_SPENDERS.get(to) or KNOWN_SPENDERS.get(sender)) and mname in ("transferFrom", "safeTransferFrom"):
            continue   # issue 15: known marketplace / router flow
        lookups += 1
        v_is_c = contract_fn(chain, v)
        if v_is_c is True:
            continue
        checked += 1
        if v_is_c is False:
            pulled.add(v)
            f.flag("high", "\U0001F6A8 Tokens were PULLED out of wallet %s by someone else (%s) using an earlier approval. "
                   "Wallet %s didn't send this transaction." % (short(v, 6), short(sender, 6), short(v, 6)), drain=True)
    if mname in ("transferFrom", "safeTransferFrom") and len(args) >= 2 and _addr(args[0]) != sender and f.status == "ok":
        if _addr(args[0]) not in pulled and (KNOWN_SPENDERS.get(to) or KNOWN_SPENDERS.get(sender)):
            # issue 15: a known marketplace / router moving an approved asset is a normal sale or fill
            f.flag("info", "\u2139\uFE0F %s moved an approved asset out of %s. Normal for a marketplace sale or app you "
                   "approved." % (KNOWN_SPENDERS.get(to) or KNOWN_SPENDERS.get(sender), short(_addr(args[0]), 6)))
        elif _addr(args[0]) not in pulled:
            f.flag("high", "\U0001F6A8 This used transferFrom: %s moved assets OUT of %s using an approval." % (
                short(sender, 6), short(_addr(args[0]), 6)), drain=True)
    risky_approval = f.drain and bool(approvals or p2_grants or permit_calls)
    if f.drain:   # issue 15: only when something already looks like a drain, not for every approval
        rec = []
        for _kind, _a, fr, too, _raw in transfers:
            if (fr in pulled or fr == sender or risky_approval) and too not in rec and too != sender and too not in KNOWN_SPENDERS \
                    and too != "0x0000000000000000000000000000000000000000":
                rec.append(too)
        for r_ in rec[:3]:
            if fresh_fn(chain, r_):
                f.flag("high", "\U0001F6A8 Assets went to a BRAND-NEW wallet (%s) that has never sent a transaction%s. "
                       "Drainers use fresh wallets." % (short(r_, 6), ", right after an approval" if approvals else ""), drain=True)
    if f.status == "failed":
        _mark_failed_attempts(f)
    return f


# ---------------- report ----------------
LEVEL_ORDER = {"high": 0, "med": 1, "info": 2}


def next_steps(f):
    if f.chain == "solana":
        steps = ["1\uFE0F\u20E3 Don't sign anything else from that site or DM. Disconnect it in your wallet.",
                 "2\uFE0F\u20E3 Check and revoke token approvals: /detox <your wallet> (and /approvalhelp revoke for how).",
                 "3\uFE0F\u20E3 If an owner / authority change, assign or drain happened, or you typed your seed phrase anywhere: "
                 "make a BRAND-NEW wallet (new seed phrase) and move what's left there now.",
                 "4\uFE0F\u20E3 Full emergency checklist: /firstaid"]
    else:
        steps = ["1\uFE0F\u20E3 Don't sign anything else from that site or DM. Disconnect it in your wallet.",
                 "2\uFE0F\u20E3 Revoke the approval: open revoke.cash yourself (type it, don't click links) or the explorer's "
                 "token approval checker, connect, and revoke the spender above. /approvalhelp revoke explains how.",
                 "3\uFE0F\u20E3 If tokens were already taken or your key / seed phrase may be exposed: make a BRAND-NEW "
                 "wallet and move what's left there now.",
                 "4\uFE0F\u20E3 Full emergency checklist: /firstaid"]
    return steps


def build_report(f, cached=False):
    chain_name = "Solana" if f.chain == "solana" else CHAINS[f.chain]["name"]
    head = ["%s Transaction Explainer \u00B7 %s" % (ICON, chain_name)]
    when = ptime(f.when) if f.when else "time unknown"
    if f.status == "failed":
        head.append("\u274C FAILED (%s). Nothing in it happened, except the network fee was paid. Likely reason: %s."
                    % (when, f.fail_reason or "unknown"))
    else:
        head.append("\u2705 Succeeded \u00B7 %s" % when)
    head.append("")
    head.append("In plain English:")
    head.extend(f.summary or ["Nothing changed hands that I can see."])
    warn = []
    ws = sorted(f.warn, key=lambda w: LEVEL_ORDER.get(w[0], 3))
    if ws:
        highs = [w for w in ws if w[0] == "high"]
        warn.append("")
        warn.append("\U0001F6A8 WARNINGS" if highs else "\u26A0\uFE0F Heads-up")
        warn.extend("\u2022 " + t for _l, t in ws)
    det = []
    if f.lines:
        det.append("")
        det.append("What happened:")
        det.extend("\u2022 " + x for x in f.lines)
    chg = []
    if f.changes:
        chg.append("")
        chg.append("Balance changes:")
        chg.extend("\u2022 " + x for x in f.changes)
    foot = [""]
    foot.append("\u26FD Fee: %s" % (f.fee or "unknown"))
    if f.programs:
        foot.append("\U0001F9E9 Used: %s" % ", ".join(f.programs[:5]))
    safe = []
    if f.drain:
        safe.append("")
        safe.append("\U0001F6DF This looks like it could be a DRAIN. What to do now:")
        safe.extend(next_steps(f))
    tail = [""]
    if f.link:
        tail.append("\U0001F50D Check it yourself: " + f.link)
    if cached:
        tail.append("(saved result from the last few minutes)")
    tail.append(NFA)
    return fit(head, warn, det, chg, foot, safe, tail)


def fit(head, warn, det, chg, foot, safe, tail, limit=MAX_TEXT):
    def join():
        return "\n".join(head + warn + safe + det + chg + foot + tail)
    text = join()
    while len(text) > limit and len(chg) > 3:
        chg = chg[:-1]
        text = join()
    while len(text) > limit and len(det) > 4:
        det = det[:-2] + ["\u2022 \u2026(more on the explorer link)"]
        text = join()
    while len(text) > limit and len(warn) > 3:
        warn = warn[:-1]
        text = join()
    if len(text) > limit:
        head = [h[:600] for h in head[:8]]
        text = join()
    if len(text) > limit:
        text = text[:limit - 1] + "\u2026"
    return text


# ---------------- pipeline ----------------
def explain(p):
    """-> (text, outcome) outcome: ok | pending | notfound | error. Never raises."""
    kind, tid = p["kind"], p["id"]
    try:   # full audit Jan 1 2027: pause switch while a safety fix is in progress
        import fullaudit_pause as _FAP
        if _FAP.paused("tx_explainer"):
            return ICON + " The Transaction Explainer is paused for a safety fix and will be back soon.", "error"
    except ImportError:
        pass
    # issue 1: cache keys are digests, never the raw pasted value
    ck = "txe:" + hashlib.sha256(("%s:%s:%s" % (kind, p.get("chain") or "", tid)).encode("utf-8")).hexdigest()[:32]
    set_deadline(DEADLINE)
    try:
        return _explain_body(p, kind, tid, ck)
    finally:
        set_deadline(None)   # v4 M2: never leak the deadline to the next job on this thread


def _explain_body(p, kind, tid, ck):
        hit = cache_get(ck)
        if hit is not None:
            if hit[1] == "ok":
                return build_report(hit[0], cached=True), "ok"
            return hit[0], hit[1]
        start = time.monotonic()
        try:
            if kind == "sol":
                st, tx = fetch_sol(tid)
                if st == "ok":
                    f = analyze_sol(tx, tid)
                    cache_put(ck, (f, "ok"))
                    return build_report(f), "ok"
                where = "Solana"
            else:
                st, chain, data = fetch_evm(tid, p.get("chain"))
                if st == "ok":
                    f = analyze_evm(chain, data)
                    cache_put(ck, (f, "ok"))
                    return build_report(f), "ok"
                if st == "pending":
                    txt = (ICON + " That transaction is still PENDING on %s (not in a block yet). Nothing is final. Try again "
                           "in a minute. If it stays stuck for a long time your wallet may let you speed it up or cancel it."
                           % CHAINS[chain]["name"])
                    cache_put(ck, (txt, "pending"), ttl=20)
                    return txt, "pending"
                where = CHAINS[p["chain"]]["name"] if p.get("chain") else "Ethereum, Base or BNB Chain"
        except Exception as e:  # noqa: BLE001
            sys.stderr.write("tx_explainer error: %s\n" % type(e).__name__)
            set_deadline(None)
            return ICON + " I couldn't finish reading that transaction right now. Please try again in a minute.", "error"
        if time.monotonic() - start > DEADLINE and st not in ("ok",):
            st = "error" if st != "notfound" else st
        set_deadline(None)
        if st == "unavailable":
            return (ICON + " That Solana transaction exists and is confirmed, but the public data sources didn't return its "
                    "details right now. Please try again in a minute, or open it on Solscan."), "error"
        if st == "pending":
            txt = (ICON + " That Solana transaction was seen but isn't confirmed yet. Try again in a few seconds. If it never "
                   "confirms, it expired and nothing happened.")
            cache_put(ck, (txt, "pending"), ttl=15)
            return txt, "pending"
        if st == "notfound":
            txt = (ICON + " I couldn't find that transaction on %s. Check you copied all of it (and the right chain). Very new "
                   "transactions can take a few seconds to show up. Solana transactions that never landed also don't exist "
                   "on-chain." % where)
            cache_put(ck, (txt, "notfound"), ttl=30)
            return txt, "notfound"
        return (ICON + " The public %s data sources aren't answering right now. Please try again in a minute. Nothing was "
                "checked." % where), "error"


# ---------------- Telegram ----------------
SECRET_TEXT = ("\U0001F6D1 STOP. That looks like a seed phrase or private key. I deleted it if I could. Never share it "  # noqa: S105  # nosec B105 - warning text
               "with anyone, not even a bot. If you pasted it anywhere online, move your funds to a new wallet now. "
               "This explainer only needs a PUBLIC transaction signature or explorer link.")
DELETE_FAILED_TEXT = ("\u26A0\uFE0F I could NOT remove that message. Please delete it yourself now. If it was a private key or "
                      "seed phrase, move your funds to a new wallet.")


HEX64_RE = re.compile(r"(?<![0-9a-fA-F])(?:0[xX])?[0-9a-fA-F]{64}(?![0-9a-fA-F])")
INVISIBLE_RE = re.compile("[\u200b-\u200f\u2060-\u2064\ufeff\u00ad\u180e\u202a-\u202e\u2066-\u2069]")
BOT_USERNAME = "CostcopussycatCCAT_bot"
GROUP_TEXT = ICON + " The Transaction Explainer works in a private chat with me. Tap below and paste your transaction there."
GROUP_HEX_TEXT = ("\U0001F6E1\uFE0F I removed that message to be safe: a transaction hash looks exactly like a private key "
                  "(64 characters). Please send transactions to me in a private chat instead. Never post a private key.")
GROUP_HEX_FAILED = ("\u26A0\uFE0F I could NOT remove that message, and it contains a 64-character value that could be a private "
                    "key. Please delete it yourself now. If it was a private key, move your funds to a new wallet.")
GROUP_SCOPE = ("v3: covers /explaintx and /txexplain commands (and their @botname forms) in group text and captions, new or "
               "edited, from anyone including admins. Other group messages are handled by the group secret guard.")


def normalize_scan(text):
    """Issue 11: a copy with invisible characters removed, percent-encoding decoded and NFKC applied."""
    t = str(text or "")
    for _ in range(2):
        t = urllib.parse.unquote(t)
    t = INVISIBLE_RE.sub("", t)
    t = unicodedata.normalize("NFKC", t)
    return INVISIBLE_RE.sub("", t)


def has_hex64(text):
    """A raw 64-hex string or 0x hash anywhere in the text (bare or inside a link), also percent-encoded / hidden."""
    t = str(text or "")
    return bool(HEX64_RE.search(t) or HEX64_RE.search(normalize_scan(t)))


def message_strings(msg, rest=None):
    """Issue 11: text, caption, hidden text_link URLs in entities / caption_entities, inline button URLs."""
    out = [str(msg.get("text") or ""), str(msg.get("caption") or "")]
    if rest:
        out.append(str(rest))
    for key in ("entities", "caption_entities"):
        for e in msg.get(key) or []:
            if isinstance(e, dict) and e.get("url"):
                out.append(str(e["url"]))
    rm = msg.get("reply_markup") or {}
    for row in (rm.get("inline_keyboard") or []) if isinstance(rm, dict) else []:
        for b in row or []:
            if isinstance(b, dict) and b.get("url"):
                out.append(str(b["url"]))
    return out


def message_has_hex64(msg, rest=None):
    return any(has_hex64(x) for x in message_strings(msg, rest))


def group_markup():
    return {"inline_keyboard": [[{"text": ICON + " Open private chat",
                                  "url": "https://t.me/%s?start=%s" % (BOT_USERNAME, KEY)}]]}


def _full_text(msg, rest):
    return " ".join(message_strings(msg, rest))


def _delete(B, msg, private, why):
    """Issue 6: True only when the deletion is confirmed (or simulated in DRY_RUN)."""
    try:
        res = GB.delete(B, msg, private, why)
    except Exception:  # noqa: BLE001
        return False
    if res is None:   # an older shared helper that returns nothing: only a dry run counts as done
        return bool(getattr(B, "DRY_RUN", False))
    return bool(res)


def _alert_admins(B, msg, why):
    """Issue 6: tell admins privately that a possibly secret message could not be deleted. Never posts in the group."""
    try:
        ids = B.admin_ids() if hasattr(B, "admin_ids") else []
        chat = (msg.get("chat") or {})
        for aid in list(ids)[:10]:
            B.act("sendMessage", "tx_explainer_delete_failed_admin", chat_id=int(aid),
                  text="\u26A0\uFE0F Transaction Explainer: I could not delete a message (%s) in chat %s, message %s. "
                       "It may contain a private key. Please check and delete it." % (why, chat.get("id"), msg.get("message_id")))
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("tx_explainer admin alert failed: %s\n" % type(e).__name__)


def _delete_or_warn(B, msg, private, why):
    ok = _delete(B, msg, private, why)
    if not ok:
        B.log("tx_explainer_delete_failed", why=why, private=private)
        if not private:
            _alert_admins(B, msg, why)
    return ok


def _pasted_secret(rest):
    """For the guided router (group commands): a secret, a raw 0x hash, OR any 64-hex string must be deleted, even for
    members who can't use the tool."""
    try:
        return has_hex64(rest) or parse_input(rest)["kind"] in ("secret", "raw_evm")
    except Exception:  # noqa: BLE001
        return True


def _is_secret_rest(rest):
    try:
        return parse_input(rest)["kind"] == "secret" if rest else False
    except Exception:  # noqa: BLE001
        return True


def run_secret_refusal(B, msg, private):
    rest = str(msg.get("text") or msg.get("caption") or "")
    body = GB.cmd_re(COMMANDS).sub("", rest, count=1)
    try:
        kind = parse_input(body)["kind"]
    except Exception:  # noqa: BLE001
        kind = "secret"
    secret = kind == "secret"
    if not private and (message_has_hex64(msg, body) or kind == "raw_evm") and not secret:
        ok = _delete_or_warn(B, msg, False, "tx_explainer_group_hex")
        B.log("tx_explainer_group_hex_deleted" if ok else "tx_explainer_group_hex_delete_failed")
        GB.send(B, msg, GROUP_HEX_TEXT if ok else GROUP_HEX_FAILED, False, "tx_explainer_group_hex", reply=False,
                markup=group_markup())   # issue 18
        return True
    ok = _delete_or_warn(B, msg, private, "tx_explainer_secret_paste")
    B.log("tx_explainer_secret_refused", private=private)
    text = SECRET_TEXT if ok else SECRET_TEXT + "\n\n" + DELETE_FAILED_TEXT
    if kind == "raw_evm" and private:
        text = (ICON + " " + RAW_EVM_NOTE) if ok else (ICON + " " + RAW_EVM_NOTE + "\n\n" + DELETE_FAILED_TEXT)
    GB.send(B, msg, text, private, "tx_explainer_secret_warning", reply=False,
            markup=None if private else group_markup())   # issue 18
    return True


def _refuse_raw_evm(B, msg, private):
    """Issue 1: a raw 0x hash is deleted and refused locally. No network call is ever made for it."""
    ok = _delete_or_warn(B, msg, private, "tx_explainer_raw_0x")
    B.log("tx_explainer_raw_0x_refused", private=private, deleted=ok)
    text = ICON + " " + RAW_EVM_NOTE
    if not ok:
        text += "\n\n" + DELETE_FAILED_TEXT
    GB.send(B, msg, text, private, "tx_explainer_raw_0x", reply=False, markup=None if private else group_markup())
    return True


def run_group(B, msg, rest):
    """Group use: never look anything up. Delete secrets / 64-hex at once, then point to the private chat."""
    uid = (msg.get("from") or {}).get("id")
    body = rest if rest is not None else ""
    if _is_secret_rest(body):
        ok = _delete_or_warn(B, msg, False, "tx_explainer_secret_paste")
        B.log("tx_explainer_secret_refused", private=False)
        GB.send(B, msg, SECRET_TEXT if ok else SECRET_TEXT + "\n\n" + DELETE_FAILED_TEXT, False,
                "tx_explainer_secret_warning", reply=False, markup=group_markup())
        return True
    if message_has_hex64(msg, body):
        ok = _delete_or_warn(B, msg, False, "tx_explainer_group_hex")
        B.log("tx_explainer_group_hex_deleted" if ok else "tx_explainer_group_hex_delete_failed")
        GB.send(B, msg, GROUP_HEX_TEXT if ok else GROUP_HEX_FAILED, False, "tx_explainer_group_hex", reply=False,
                markup=group_markup())
        return True
    if COOL.hit("g:%s" % uid, 10):
        return True
    GB.send(B, msg, GROUP_TEXT, False, "tx_explainer_group_private_only", markup=group_markup())
    return True


def _work(B, msg, p, private):
    try:
        text, outcome = explain(p)
    except Exception as e:  # noqa: BLE001
        B.log("tx_explainer_error", error=type(e).__name__)
        text, outcome = ICON + " I couldn't finish that right now. Please try again in a minute.", "error"
    if p.get("warn"):
        text = "\u2139\uFE0F " + p["warn"] + "\n\n" + text
    B.log("tx_explainer_done", kind=p["kind"], outcome=outcome, private=private)
    GB.send(B, msg, text, private, "command:/explaintx")


def run(B, msg, rest, private):
    m = mode()
    if m not in ("admins", "public") or (m == "admins" and not B.is_privileged(msg)):
        if not private and m in ("admins", "public"):
            return run_group(B, msg, rest)   # issue 12: same private-chat behaviour for everyone in the group
        return False
    if not private:
        return run_group(B, msg, rest)
    uid = (msg.get("from") or {}).get("id")
    p = parse_input(rest)
    if p["kind"] == "secret":
        return run_secret_refusal(B, msg, private)
    if p["kind"] == "raw_evm":
        return _refuse_raw_evm(B, msg, private)   # issues 1 and 4: deleted right away, before cooldown / queue checks
    if p["kind"] == "empty":
        GB.send(B, msg, prompt_text(), private, "command:/explaintx")
        return True
    if p["kind"] == "bad":
        if private:
            dm_waiting.restore(uid, KEY)
        if not COOL.hit("bad:%s" % uid, 5):
            GB.send(B, msg, ICON + " " + (p["note"] or "That doesn't look like a transaction."), private, "command:/explaintx")
        return True
    if COOL.hit("u:%s" % uid, float(cfg().get("user_cooldown_seconds", 20))) and not B.is_privileged(msg):
        if private:
            dm_waiting.restore(uid, KEY, 600)
        if not COOL.hit("c:%s" % uid, 10):
            GB.send(B, msg, "\u23F3 One transaction at a time, please. Try again in a few seconds.", private, "tx_explainer_cooldown")
        return True
    if not JOBS.try_start(_work, (B, msg, p, private), sync=SYNC):
        if private:
            dm_waiting.restore(uid, KEY)
        GB.send(B, msg, ICON + " The explainer is busy right now. Please try again in a minute.", private, "tx_explainer_busy")
    return True


GROUP_CMD_RE = re.compile(r"(?i)^\s*/(?:explaintx|txexplain)(?:@(\w+))?(?![A-Za-z0-9_])(.*)$", re.S)


def group_command(msg):
    """-> rest if the group message / caption is an /explaintx or /txexplain command for this bot, else None."""
    t = msg.get("text") or msg.get("caption") or ""
    m = GROUP_CMD_RE.match(str(t))
    if not m:
        return None
    if m.group(1) and m.group(1).lower() != BOT_USERNAME.lower():
        return None
    return (m.group(2) or "").strip()


def group_pre(B, msg, edited=False):
    """Issue 12: ONE group pre-moderation step, called by bot.process() BEFORE the group secret guard and moderation,
    for /explaintx and /txexplain (both aliases, @botname forms, text and captions, everyone including admins).
    - keypairs, seed phrases, bare 64-hex and 0x hashes (also hidden / encoded) are deleted;
    - public Solana signatures and explorer links get the private-chat button, the same for everyone;
    - nothing is ever looked up from the group.
    Edited commands (issue 5) get only the safety deletion. Returns True when handled."""
    try:
        if (msg.get("chat") or {}).get("id") != getattr(B, "CHAT_ID", None):
            return False
        rest = group_command(msg)
        if rest is None or mode() not in ("admins", "public"):
            return False
        if edited:
            secret_edit = _is_secret_rest(rest)
            if secret_edit or message_has_hex64(msg, rest):
                ok = _delete_or_warn(B, msg, False, "tx_explainer_edited_group")
                B.log("tx_explainer_edited_group_deleted" if ok else "tx_explainer_delete_failed")
                if secret_edit:   # v4 Low 3: a seed phrase / keypair gets the secret warning, not the 64-hex text
                    gtext = SECRET_TEXT if ok else SECRET_TEXT + "\n\n" + DELETE_FAILED_TEXT
                else:
                    gtext = GROUP_HEX_TEXT if ok else GROUP_HEX_FAILED
                GB.send(B, msg, gtext, False, "tx_explainer_group_hex", reply=False,
                        markup=group_markup())
            # Dec 30 2026 fresh review HIGH: an edited /explaintx is never "handled" here, so the group secret guard
            # and moderation (links, scam phrases, invites) still run on the edit.
            return False
        # Dec 30 2026 fresh review HIGH: only a bare command, one validated tx input, a secret or a 64-hex string
        # counts as handled. Anything else ("/explaintx <scam link or text>") falls through to normal moderation.
        if rest and not tx_shape_ok(rest) and not _is_secret_rest(rest) and not message_has_hex64(msg, rest):
            return False
        return run_group(B, msg, rest)
    except Exception as e:  # noqa: BLE001 - never break the dispatcher; fall through to the normal guards
        sys.stderr.write("tx_explainer group_pre failed: %s\n" % type(e).__name__)
        return False


def dm_edit_guard(B, msg):
    """Issue 5: an EDITED private message is never processed by the explainer, so it gets no secret-guard exception.
    If an edited message is an /explaintx input (or pending-prompt reply) holding a raw 0x hash or secret, delete it.
    Returns True when it deleted something."""
    try:
        if (msg.get("chat") or {}).get("type") != "private":
            return False
        t = str(msg.get("text") or msg.get("caption") or "").strip()
        if not t:
            return False
        m = GB.cmd_re(COMMANDS).match(t)
        if m:
            body = t[m.end():].strip()
        elif not t.startswith("/"):
            try:
                uid = (msg.get("from") or {}).get("id")
                if dm_waiting.current(uid) != KEY:
                    return False
            except Exception:  # noqa: BLE001
                return False
            body = t
        else:
            return False
        kind = parse_input(body)["kind"]
        if kind in ("raw_evm", "secret") or (kind not in ("sol", "evm") and has_hex64(body)):
            ok = _delete_or_warn(B, msg, True, "tx_explainer_edited_dm")
            B.log("tx_explainer_edited_dm_deleted", deleted=ok)
            if kind == "secret":   # v4 Low 3: edited seed phrase / Solana keypair -> secret warning
                dtext = SECRET_TEXT if ok else SECRET_TEXT + "\n\n" + DELETE_FAILED_TEXT
            else:
                dtext = (ICON + " " + RAW_EVM_NOTE) if ok else DELETE_FAILED_TEXT
            GB.send(B, msg, dtext, True, "tx_explainer_raw_0x", reply=False)
            return True
        return False
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("tx_explainer dm_edit_guard failed: %s\n" % type(e).__name__)
        return False
