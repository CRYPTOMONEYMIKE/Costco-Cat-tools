"""Creator-vault rent math (port of fee-trail web v2 src/lib/rent.ts). Rent is never counted as unclaimed fees."""
from .constants import ACCOUNT_STORAGE_OVERHEAD, LAMPORTS_PER_BYTE_YEAR, RENT_EXEMPTION_THRESHOLD


def rent_exempt_lamports(data_length):
    space = max(0, int(data_length))
    return (ACCOUNT_STORAGE_OVERHEAD + space) * LAMPORTS_PER_BYTE_YEAR * RENT_EXEMPTION_THRESHOLD


def unclaimed_lamports(lamports, data_length):
    return max(0, lamports - rent_exempt_lamports(data_length))
