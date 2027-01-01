"""Stake account parsing and state classification (port of stake-check web v3 src/lib/stake.ts)."""

SYSTEM_PROGRAM_ID = "11111111111111111111111111111111"
STAKE_PROGRAM_ID = "Stake11111111111111111111111111111111111111"
VOTE_PROGRAM_ID = "Vote111111111111111111111111111111111111111"
U64_MAX = 18446744073709551615
DEFAULT_RENT_RESERVE = 2_282_880


def as_bigint(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        if isinstance(value, float):
            if not value.is_integer():
                return None
            return int(value)
        return int(value)
    except (TypeError, ValueError):
        return None


def as_number(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        n = float(value)
    except (TypeError, ValueError):
        return None
    if n != n or n in (float("inf"), float("-inf")):
        return None
    return int(n) if n.is_integer() else n


def _rec(v):
    return v if isinstance(v, dict) else None


def classify_account_kind(account):
    if account is None:
        return "missing"
    if account.get("owner") == SYSTEM_PROGRAM_ID:
        return "wallet"
    if account.get("owner") == STAKE_PROGRAM_ID:
        return "stake"
    return "other"


def parse_stake_account(account):
    data = _rec(account.get("data"))
    if data is None:
        return None
    parsed = _rec(data.get("parsed"))
    if parsed is None:
        return None
    typ = parsed.get("type") if isinstance(parsed.get("type"), str) else "unknown"
    info = _rec(parsed.get("info")) or {}
    meta = _rec(info.get("meta")) or {}
    authorized = _rec(meta.get("authorized")) or {}
    lockup_raw = _rec(meta.get("lockup"))
    stake = _rec(info.get("stake"))
    delegation = _rec(stake.get("delegation")) if stake else None

    rent_raw = meta.get("rentExemptReserve")
    rent = as_bigint(rent_raw) if isinstance(rent_raw, (str, int)) and not isinstance(rent_raw, bool) else None
    if rent is None:
        rent = DEFAULT_RENT_RESERVE

    lockup = None
    if lockup_raw is not None:
        lockup = {
            "custodian": lockup_raw.get("custodian") if isinstance(lockup_raw.get("custodian"), str) else SYSTEM_PROGRAM_ID,
            "epoch": as_number(lockup_raw.get("epoch")) or 0,
            "unixTimestamp": as_number(lockup_raw.get("unixTimestamp")) or 0,
            "active": False,
        }
    return {
        "type": typ,
        "staker": authorized.get("staker") if isinstance(authorized.get("staker"), str) else None,
        "withdrawer": authorized.get("withdrawer") if isinstance(authorized.get("withdrawer"), str) else None,
        "rentExemptReserveLamports": rent,
        "lockup": lockup,
        "votePubkey": delegation.get("voter") if delegation and isinstance(delegation.get("voter"), str) else None,
        "stakedLamports": 0 if delegation is None else (as_bigint(delegation.get("stake")) or 0),
        "activationEpoch": None if delegation is None else as_bigint(delegation.get("activationEpoch")),
        "deactivationEpoch": None if delegation is None else as_bigint(delegation.get("deactivationEpoch")),
    }


def classify_stake_state(parsed, current_epoch):
    if parsed is None or parsed["type"] == "uninitialized":
        return "Uninitialized"
    if parsed["type"] == "initialized" or parsed["activationEpoch"] is None or parsed["deactivationEpoch"] is None:
        return "Inactive"
    epoch = int(current_epoch)
    if parsed["deactivationEpoch"] < epoch:
        return "Inactive"
    if parsed["deactivationEpoch"] == epoch:
        return "Deactivating"
    if parsed["deactivationEpoch"] != U64_MAX and parsed["deactivationEpoch"] > epoch:
        return "Deactivating"
    if parsed["activationEpoch"] >= epoch:
        return "Activating"
    return "Active"


def authorities_match(staker, withdrawer):
    if not staker or not withdrawer:
        return None
    return staker == withdrawer


def is_lockup_active(lockup, current_epoch, now_unix_seconds):
    if lockup is None:
        return False
    epoch_active = lockup["epoch"] > 0 and lockup["epoch"] > current_epoch
    time_active = lockup["unixTimestamp"] > 0 and lockup["unixTimestamp"] > now_unix_seconds
    return bool(epoch_active or time_active)


def with_lockup_status(lockup, current_epoch, now_unix_seconds):
    if lockup is None:
        return None
    out = dict(lockup)
    out["active"] = is_lockup_active(lockup, current_epoch, now_unix_seconds)
    return out
