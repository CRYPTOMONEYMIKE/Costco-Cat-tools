"""SPL Stake Pool account decoding (port of lst-peg web v1 src/lib/stakePool.ts).

Byte offsets verified live against JitoSOL, bSOL and jupSOL by the web build and by Kepler #2 (Dec 23 2026).
Variable-length Option<Pubkey> and FutureEpoch fields (including Some(sol_withdraw_authority) on bonkSOL and dSOL)
are walked by their tags, so the fee fields land on the right bytes.
"""
from .base58 import encode_base58

STAKE_POOL_OFFSETS = {"accountType": 0, "poolMint": 162, "tokenProgramId": 226, "totalLamports": 258,
                      "poolTokenSupply": 266, "lastUpdateEpoch": 274}
STAKE_POOL_ACCOUNT_TYPE = 1
MIN_STAKE_POOL_LEN = 282
STAKE_POOL_PROGRAMS = (
    "SPoo1Ku8WFXoNDMHPsrGSTSG1Y47rzgn41SLUNakuHy",
    "SPMBzsVUuoHA4Jm6KunbsotaahvVikZs1JyTW6iJvbn",
    "SP12tWFxD9oJsVWNavTTBZvMbA6gkAmxtVgxdqvyvhY",
)
TOKEN_PROGRAMS = ("TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA", "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb")


def read_u64_le(data, offset):
    if offset < 0 or offset + 8 > len(data):
        raise ValueError("Account data is too short to read a u64 at byte %d." % offset)
    return int.from_bytes(data[offset:offset + 8], "little")


def ratio_from_lamports(total_lamports, pool_token_supply):
    if pool_token_supply <= 0:
        raise ValueError("Pool token supply is zero, so fair value cannot be computed.")
    scale = 1_000_000_000_000
    return ((total_lamports * scale) // pool_token_supply) / 1e12


def _read_pubkey(data, offset):
    if offset + 32 > len(data):
        raise ValueError("Account data is too short to read a pubkey at byte %d." % offset)
    return encode_base58(data[offset:offset + 32])


def _read_fee(data, offset):
    return {"denominator": read_u64_le(data, offset), "numerator": read_u64_le(data, offset + 8)}, offset + 16


def _skip_future_fee(data, offset):
    if offset >= len(data):
        raise ValueError("Account data ended while reading a future fee.")
    tag = data[offset]
    if tag == 0:
        return offset + 1
    if tag in (1, 2):
        return offset + 1 + 16
    raise ValueError("Unexpected FutureEpoch tag %d." % tag)


def _skip_option_pubkey(data, offset):
    if offset >= len(data):
        raise ValueError("Account data ended while reading an optional pubkey.")
    tag = data[offset]
    if tag == 0:
        return offset + 1
    if tag == 1:
        return offset + 1 + 32
    raise ValueError("Unexpected Option tag %d." % tag)


def _decode_optional_fees(data):
    try:
        offset = 282            # after last_update_epoch
        offset += 48            # Lockup
        epoch_fee, nxt = _read_fee(data, offset)
        offset = _skip_future_fee(data, nxt)
        offset = _skip_option_pubkey(data, offset)
        offset = _skip_option_pubkey(data, offset)
        _, offset = _read_fee(data, offset)          # stake deposit fee
        stake_withdrawal_fee, nxt = _read_fee(data, offset)
        offset = _skip_future_fee(data, nxt)
        offset += 1             # stake referral fee
        offset = _skip_option_pubkey(data, offset)
        _, offset = _read_fee(data, offset)          # SOL deposit fee
        offset += 1             # SOL referral fee
        offset = _skip_option_pubkey(data, offset)
        sol_withdrawal_fee, _ = _read_fee(data, offset)
        return {"epochFee": epoch_fee, "stakeWithdrawalFee": stake_withdrawal_fee,
                "solWithdrawalFee": sol_withdrawal_fee}
    except (ValueError, IndexError):
        return {"epochFee": None, "stakeWithdrawalFee": None, "solWithdrawalFee": None}


def decode_stake_pool(data):
    data = bytes(data)
    if len(data) < MIN_STAKE_POOL_LEN:
        raise ValueError("This account is too small to be an SPL Stake Pool.")
    account_type = data[STAKE_POOL_OFFSETS["accountType"]]
    if account_type != STAKE_POOL_ACCOUNT_TYPE:
        raise ValueError("This account is not an initialized SPL Stake Pool.")
    total = read_u64_le(data, STAKE_POOL_OFFSETS["totalLamports"])
    supply = read_u64_le(data, STAKE_POOL_OFFSETS["poolTokenSupply"])
    out = {
        "accountType": account_type,
        "poolMint": _read_pubkey(data, STAKE_POOL_OFFSETS["poolMint"]),
        "tokenProgramId": _read_pubkey(data, STAKE_POOL_OFFSETS["tokenProgramId"]),
        "totalLamports": total,
        "poolTokenSupply": supply,
        "lastUpdateEpoch": read_u64_le(data, STAKE_POOL_OFFSETS["lastUpdateEpoch"]),
        "fairSolPerLst": ratio_from_lamports(total, supply),
    }
    out.update(_decode_optional_fees(data))
    return out


def fee_fraction(fee):
    if not fee:
        return None
    if fee["denominator"] == 0:
        return 0
    scale = 1_000_000_000_000
    return ((fee["numerator"] * scale) // fee["denominator"]) / 1e12


def is_stake_pool_program(owner):
    return owner in STAKE_POOL_PROGRAMS
