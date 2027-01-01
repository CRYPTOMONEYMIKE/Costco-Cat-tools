"""Jupiter Lock vesting escrow decoding and schedule math (port of web v2 src/lib/jupiterLock.ts)."""
from .base58 import encode_base58
from .bytesutil import normalize_unix_seconds, read_pubkey, read_u64_le

VESTING_ESCROW_DISCRIMINATOR = bytes([244, 119, 183, 4, 73, 116, 135, 195])
VESTING_ESCROW_LEN = 296

OFFSET = {
    "recipient": 8,
    "tokenMint": 40,
    "creator": 72,
    "cancelMode": 138,
    "cliffTime": 144,
    "frequency": 152,
    "cliffUnlockAmount": 160,
    "amountPerPeriod": 168,
    "numberOfPeriod": 176,
    "totalClaimedAmount": 184,
    "vestingStartTime": 192,
    "cancelledAt": 200,
}


def decode_jupiter_lock(data):
    if len(data) < VESTING_ESCROW_LEN:
        return None
    if bytes(data[:8]) != VESTING_ESCROW_DISCRIMINATOR:
        return None
    cliff_unlock_amount = read_u64_le(data, OFFSET["cliffUnlockAmount"])
    amount_per_period = read_u64_le(data, OFFSET["amountPerPeriod"])
    number_of_period = read_u64_le(data, OFFSET["numberOfPeriod"])
    cancel_mode = data[OFFSET["cancelMode"]]
    return {
        "recipient": encode_base58(read_pubkey(data, OFFSET["recipient"])),
        "tokenMint": encode_base58(read_pubkey(data, OFFSET["tokenMint"])),
        "creator": encode_base58(read_pubkey(data, OFFSET["creator"])),
        "cancelMode": cancel_mode,
        "cancelable": cancel_mode != 0,
        "cliffTime": normalize_unix_seconds(read_u64_le(data, OFFSET["cliffTime"])),
        "frequency": int(read_u64_le(data, OFFSET["frequency"])),
        "cliffUnlockAmount": cliff_unlock_amount,
        "amountPerPeriod": amount_per_period,
        "numberOfPeriod": number_of_period,
        "totalClaimedAmount": read_u64_le(data, OFFSET["totalClaimedAmount"]),
        "vestingStartTime": normalize_unix_seconds(read_u64_le(data, OFFSET["vestingStartTime"])),
        "cancelledAt": normalize_unix_seconds(read_u64_le(data, OFFSET["cancelledAt"])),
        "totalLocked": cliff_unlock_amount + amount_per_period * number_of_period,
    }


def jupiter_periods_elapsed(s, now_sec):
    if now_sec < s["cliffTime"]:
        return 0
    if s["numberOfPeriod"] == 0:
        return 0
    if s["frequency"] <= 0:
        return s["numberOfPeriod"]
    elapsed = (now_sec - s["cliffTime"]) // s["frequency"]
    return s["numberOfPeriod"] if elapsed > s["numberOfPeriod"] else elapsed


def jupiter_unlocked_at(s, now_sec):
    """Tokens the schedule has released so far. Claimed tokens are a separate counter."""
    if s["cancelledAt"] > 0:
        return s["totalClaimedAmount"]
    if now_sec < s["cliffTime"]:
        return 0
    periods = jupiter_periods_elapsed(s, now_sec)
    unlocked = s["cliffUnlockAmount"] + periods * s["amountPerPeriod"]
    return s["totalLocked"] if unlocked > s["totalLocked"] else unlocked


def jupiter_next_unlock(s, now_sec):
    if s["cancelledAt"] > 0:
        return None

    if now_sec < s["cliffTime"]:
        if s["cliffUnlockAmount"] > 0:
            return {"timestamp": s["cliffTime"], "amountRaw": s["cliffUnlockAmount"], "kind": "cliff"}
        if s["numberOfPeriod"] > 0 and s["amountPerPeriod"] > 0:
            # A zero frequency cannot space later periods. The remaining period amount is treated as
            # unlocking at the cliff instead of adding frequency seconds to the timestamp.
            if s["frequency"] <= 0:
                period_total = s["amountPerPeriod"] * s["numberOfPeriod"]
                amount = s["totalLocked"] if s["cliffUnlockAmount"] + period_total > s["totalLocked"] else period_total
                return {"timestamp": s["cliffTime"], "amountRaw": amount, "kind": "period"}
            return {"timestamp": s["cliffTime"] + s["frequency"], "amountRaw": s["amountPerPeriod"], "kind": "period"}
        return None

    periods = jupiter_periods_elapsed(s, now_sec)
    if periods >= s["numberOfPeriod"] or s["amountPerPeriod"] == 0:
        return None
    if s["frequency"] <= 0:
        return None
    return {
        "timestamp": s["cliffTime"] + (periods + 1) * s["frequency"],
        "amountRaw": s["amountPerPeriod"],
        "kind": "period",
    }


def jupiter_upcoming_events(s, now_sec, limit=8):
    events = []
    if s["cancelledAt"] > 0:
        return events
    if now_sec < s["cliffTime"] and s["cliffUnlockAmount"] > 0:
        events.append({"timestamp": s["cliffTime"], "amountRaw": s["cliffUnlockAmount"], "kind": "cliff"})
    periods_done = 0 if now_sec < s["cliffTime"] else jupiter_periods_elapsed(s, now_sec)
    remaining = s["numberOfPeriod"] - periods_done
    max_periods = limit if remaining > limit else remaining
    if s["amountPerPeriod"] > 0 and s["frequency"] > 0:
        i = 1
        while i <= max_periods:
            period_index = periods_done + i
            timestamp = s["cliffTime"] + period_index * s["frequency"]
            if timestamp > now_sec:
                events.append({"timestamp": timestamp, "amountRaw": s["amountPerPeriod"], "kind": "period"})
            i += 1
    return events[:limit]


def jupiter_schedule_record(s):
    return {
        "recipient": s["recipient"],
        "tokenMint": s["tokenMint"],
        "creator": s["creator"],
        "cancelMode": str(s["cancelMode"]),
        "cancelable": "yes" if s["cancelable"] else "no",
        "cliffTime": str(s["cliffTime"]),
        "frequencySeconds": str(s["frequency"]),
        "cliffUnlockAmount": str(s["cliffUnlockAmount"]),
        "amountPerPeriod": str(s["amountPerPeriod"]),
        "numberOfPeriod": str(s["numberOfPeriod"]),
        "totalClaimedAmount": str(s["totalClaimedAmount"]),
        "vestingStartTime": str(s["vestingStartTime"]),
        "cancelledAt": str(s["cancelledAt"]),
        "totalLocked": str(s["totalLocked"]),
    }
