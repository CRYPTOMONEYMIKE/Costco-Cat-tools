"""Streamflow stream decoding and schedule math (port of web v2 src/lib/streamflow.ts)."""
from .base58 import encode_base58
from .bytesutil import normalize_unix_seconds, read_pubkey, read_u64_le

STREAM_DISCRIMINATOR = bytes([172, 138, 115, 242, 121, 67, 183, 26])
STREAM_MIN_DECODE_LEN = 672

STREAMFLOW_SYSTEM_PDA_CAVEAT = (
    "Streamflow escrow_tokens authority is a System-owned PDA rather than the Contract account directly. "
    "A top-100 holder scan can miss this vault when only that PDA appears as the holder.")

OFFSET = {
    "withdrawnAmount": 17,
    "canceledAt": 25,
    "end": 33,
    "recipient": 113,
    "mint": 177,
    "escrowTokens": 209,
    "start": 409,
    "depositedAmount": 417,
    "period": 425,
    "amountPerPeriod": 433,
    "cliff": 441,
    "cliffAmount": 449,
    "cancelableBySender": 457,
    "cancelableByRecipient": 458,
    "closed": 671,
}


def decode_streamflow(data):
    if len(data) < STREAM_MIN_DECODE_LEN:
        return None
    if bytes(data[:8]) != STREAM_DISCRIMINATOR:
        return None
    o = OFFSET
    return {
        "mint": encode_base58(read_pubkey(data, o["mint"])),
        "recipient": encode_base58(read_pubkey(data, o["recipient"])),
        "escrowTokens": encode_base58(read_pubkey(data, o["escrowTokens"])),
        "withdrawnAmount": read_u64_le(data, o["withdrawnAmount"]),
        "canceledAt": normalize_unix_seconds(read_u64_le(data, o["canceledAt"])),
        "end": normalize_unix_seconds(read_u64_le(data, o["end"])),
        "start": normalize_unix_seconds(read_u64_le(data, o["start"])),
        "depositedAmount": read_u64_le(data, o["depositedAmount"]),
        "period": int(read_u64_le(data, o["period"])),
        "amountPerPeriod": read_u64_le(data, o["amountPerPeriod"]),
        "cliff": normalize_unix_seconds(read_u64_le(data, o["cliff"])),
        "cliffAmount": read_u64_le(data, o["cliffAmount"]),
        "cancelableBySender": data[o["cancelableBySender"]] != 0,
        "cancelableByRecipient": data[o["cancelableByRecipient"]] != 0,
        "closed": data[o["closed"]] != 0,
    }


def streamflow_period_origin(s):
    """Periods accrue from the later of start and cliff when the cliff is after start."""
    return s["cliff"] if s["cliff"] > s["start"] else s["start"]


def streamflow_unlocked_at(s, now_sec):
    """Nothing unlocks before the cliff. A cliff of 0 still waits for the stream start. Capped at the deposit."""
    if s["canceledAt"] > 0 or s["closed"]:
        return s["withdrawnAmount"]
    if s["cliff"] == 0 and now_sec < s["start"]:
        return 0
    if now_sec < s["cliff"]:
        return 0
    unlocked = s["cliffAmount"]
    origin = streamflow_period_origin(s)
    if s["period"] > 0 and now_sec >= origin:
        periods = (now_sec - origin) // s["period"]
        unlocked += periods * s["amountPerPeriod"]
    return s["depositedAmount"] if unlocked > s["depositedAmount"] else unlocked


def streamflow_next_unlock(s, now_sec):
    if s["canceledAt"] > 0 or s["closed"]:
        return None
    unlocked = streamflow_unlocked_at(s, now_sec)
    if unlocked >= s["depositedAmount"]:
        return None

    if s["cliff"] == 0 and now_sec < s["start"]:
        return {"timestamp": s["start"],
                "amountRaw": s["cliffAmount"] if s["cliffAmount"] > 0 else s["amountPerPeriod"],
                "kind": "stream"}

    if now_sec < s["cliff"]:
        return {"timestamp": s["cliff"],
                "amountRaw": s["cliffAmount"] if s["cliffAmount"] > 0 else s["amountPerPeriod"],
                "kind": "cliff"}

    if s["period"] <= 0 or s["amountPerPeriod"] == 0:
        if s["end"] > now_sec:
            return {"timestamp": s["end"], "amountRaw": s["depositedAmount"] - unlocked, "kind": "stream"}
        return None

    origin = streamflow_period_origin(s)
    periods_done = (now_sec - origin) // s["period"] if now_sec >= origin else 0
    next_ts = origin + (periods_done + 1) * s["period"]
    if s["end"] > 0 and next_ts > s["end"] and s["end"] > now_sec:
        return {"timestamp": s["end"], "amountRaw": s["depositedAmount"] - unlocked, "kind": "stream"}
    if next_ts <= now_sec:
        return None
    remaining = s["depositedAmount"] - unlocked
    amount = s["amountPerPeriod"] if s["amountPerPeriod"] < remaining else remaining
    return {"timestamp": next_ts, "amountRaw": amount, "kind": "stream"}


def streamflow_schedule_record(s):
    yn = lambda b: "yes" if b else "no"  # noqa: E731
    return {
        "mint": s["mint"],
        "recipient": s["recipient"],
        "escrowTokens": s["escrowTokens"],
        "start": str(s["start"]),
        "end": str(s["end"]),
        "cliff": str(s["cliff"]),
        "cliffAmount": str(s["cliffAmount"]),
        "periodSeconds": str(s["period"]),
        "amountPerPeriod": str(s["amountPerPeriod"]),
        "depositedAmount": str(s["depositedAmount"]),
        "withdrawnAmount": str(s["withdrawnAmount"]),
        "canceledAt": str(s["canceledAt"]),
        "closed": yn(s["closed"]),
        "cancelableBySender": yn(s["cancelableBySender"]),
        "cancelableByRecipient": yn(s["cancelableByRecipient"]),
    }
