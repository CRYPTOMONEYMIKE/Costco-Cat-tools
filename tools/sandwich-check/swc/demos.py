"""Offline examples (port of approved sandwich-check web v2 src/data/demos.ts)."""
from .detector import check_victim_against_block, find_sandwich_in_block
from .fixtures import SIG_CLEAN, SIG_VICTIM, make_clean_block, make_incomplete_block, make_sandwich_block
from .loss_estimate import estimate_mev_loss

DEMO_IDS = ("sandwich", "clean", "partial")


def _ctx(pool):
    return {"name": "Example Token", "symbol": "DEMO", "priceUsd": 0.01, "poolAddress": pool,
            "poolName": "Example pool"}


def run_demo(demo_id):
    if demo_id == "sandwich":
        block = make_sandwich_block()
        check = find_sandwich_in_block(block, SIG_VICTIM, 150)
        estimate = estimate_mev_loss(check["hit"]["botProfitSol"] if check["hit"] else 0.103, 150)
        if check["hit"]:
            check["hit"]["estimatedLossSol"] = estimate["estimatedSol"]
            check["hit"]["estimatedLossUsd"] = estimate["estimatedUsd"]
        return {"mode": "transaction", "status": check["status"], "title": "Yes \u2014 this swap was sandwiched",
                "summary": ("Example replay: a bot bought at index 491, the victim swapped at index 495, and the same "
                            "bot sold at index 647. Estimated bot profit is about 0.103 SOL."),
                "checks": [check], "hits": [check["hit"]] if check["hit"] else [],
                "context": _ctx(check["hit"]["poolAddress"] if check["hit"] else None), "scannedBlocks": 1,
                "source": "demo"}
    if demo_id == "clean":
        block = make_clean_block()
        check = find_sandwich_in_block(block, SIG_CLEAN, 150)
        return {"mode": "transaction", "status": check["status"],
                "title": "No sandwich found in the blocks that were checked",
                "summary": ("Example replay: a normal swap with other nearby trades, but no bot bought before and sold "
                            "after the same wallet in this block."),
                "checks": [check], "hits": [], "context": _ctx(None), "scannedBlocks": 1, "source": "demo"}
    block = make_incomplete_block()
    check = check_victim_against_block(block, block["slot"], SIG_VICTIM, False)
    return {"mode": "transaction", "status": "unchecked", "title": "Couldn't check",
            "summary": ("Example replay: the block data was incomplete, so the checker refuses to say Not "
                        "sandwiched."),
            "checks": [check], "hits": [], "context": None, "scannedBlocks": 0, "source": "demo"}
