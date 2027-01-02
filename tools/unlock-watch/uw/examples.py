"""Offline example / replay data (port of web v2 src/lib/examples.ts)."""
import calendar
import time

from .constants import JUP_MINT

EXAMPLE_CLIFF = calendar.timegm((2027, 3, 15, 16, 0, 0))
EXAMPLE_PERIOD = calendar.timegm((2027, 4, 15, 16, 0, 0))


def _vault(program, **kw):
    v = {"escrowTokens": None, "forensicCaveat": None}
    v.update(kw)
    v["program"] = program
    v.setdefault("programId", "EXAMPLE-JUPITER-LOCK-PROGRAM" if program == "jupiter-lock"
                 else "EXAMPLE-STREAMFLOW-PROGRAM")
    v["synthetic"] = True
    return v


def upcoming_cliff_replay():
    cliff_amount = 80_000_000 * 1_000_000
    period_amount = 10_000_000 * 1_000_000
    return {
        "status": "success",
        "mint": "EXAMPLE-MINT-NOT-A-REAL-ADDRESS",
        "replay": True,
        "replayLabel": "Example / Replay Data",
        "checkedAt": int(time.time()),
        "coverage": {
            "holdersReturned": 100, "holdersChecked": 100, "accountsMissing": 0, "programOwnedHolders": 2,
            "supplyRaw": "1000000000000000", "supplyUi": 1_000_000_000, "decimals": 6,
            "supplySource": "Example / Replay Data", "holdersSource": "Example / Replay Data",
        },
        "vaults": [
            _vault("jupiter-lock",
                   address="EXAMPLE-CLIFF-VAULT-NOT-REAL", holderRank=3, balanceUi=120_000_000, decoded=True,
                   scheduleNote="Example replay of a Jupiter Lock cliff. These IDs are labels, not on-chain addresses.",
                   recipient="EXAMPLE-TEAM-RECIPIENT", cancelable=False, cancelled=False,
                   totalLockedRaw=cliff_amount + period_amount * 4, claimedRaw=0,
                   stillTimeLockedRaw=cliff_amount + period_amount * 4, claimableNowRaw=0,
                   nextUnlock={"timestamp": EXAMPLE_CLIFF, "amountRaw": cliff_amount, "kind": "cliff"},
                   upcomingEvents=[
                       {"timestamp": EXAMPLE_CLIFF, "amountRaw": cliff_amount, "kind": "cliff"},
                       {"timestamp": EXAMPLE_PERIOD, "amountRaw": period_amount, "kind": "period"},
                   ],
                   rawSchedule={
                       "cliffTime": str(EXAMPLE_CLIFF), "frequencySeconds": str(30 * 24 * 60 * 60),
                       "cliffUnlockAmount": str(cliff_amount), "amountPerPeriod": str(period_amount),
                       "numberOfPeriod": "4", "totalClaimedAmount": "0", "cancelable": "no",
                   }),
            _vault("streamflow",
                   address="EXAMPLE-STREAM-VAULT-NOT-REAL", holderRank=8, balanceUi=25_000_000, decoded=True,
                   scheduleNote="Example replay of a Streamflow vest. These IDs are labels, not on-chain addresses.",
                   recipient="EXAMPLE-INVESTOR-RECIPIENT", cancelable=True, cancelled=False,
                   totalLockedRaw=25_000_000 * 1_000_000, claimedRaw=0,
                   stillTimeLockedRaw=25_000_000 * 1_000_000, claimableNowRaw=0,
                   nextUnlock={"timestamp": EXAMPLE_PERIOD, "amountRaw": 5_000_000 * 1_000_000, "kind": "stream"},
                   upcomingEvents=[{"timestamp": EXAMPLE_PERIOD, "amountRaw": 5_000_000 * 1_000_000,
                                    "kind": "stream"}],
                   rawSchedule={
                       "cliff": str(EXAMPLE_PERIOD), "cliffAmount": str(5_000_000 * 1_000_000),
                       "depositedAmount": str(25_000_000 * 1_000_000), "withdrawnAmount": "0",
                   }),
        ],
    }


def no_locks_replay():
    return {
        "status": "success",
        "mint": "EXAMPLE-CLEAR-MINT-NOT-REAL",
        "replay": True,
        "replayLabel": "Example / Replay Data",
        "checkedAt": int(time.time()),
        "coverage": {
            "holdersReturned": 100, "holdersChecked": 100, "accountsMissing": 0, "programOwnedHolders": 4,
            "supplyRaw": "500000000000000", "supplyUi": 500_000_000, "decimals": 6,
            "supplySource": "Example / Replay Data", "holdersSource": "Example / Replay Data",
        },
        "vaults": [],
    }


DEMOS = {"cliff": upcoming_cliff_replay, "locks": upcoming_cliff_replay, "upcoming": upcoming_cliff_replay,
         "clear": no_locks_replay, "none": no_locks_replay, "nolocks": no_locks_replay}
LIVE_EXAMPLE_MINT = JUP_MINT
