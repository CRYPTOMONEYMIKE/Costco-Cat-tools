"""Strict same-block sandwich detector (port of approved sandwich-check web v2 src/lib/sandwichDetector.ts).

Keeps the v2 fixes: partial-coverage headlines/summaries mention found sandwiches AND unchecked blocks, sell-side
wording when the victim sold, and the distinct no_swaps status.
"""
from .constants import UNCHECKED_MESSAGE
from .jsnum import to_fixed
from .loss_estimate import estimate_mev_loss
from .parse_block import extract_swap_legs, linked_attacker, same_pool

CLOSE_RATIO_MIN = 0.5
CLOSE_RATIO_MAX = 1.2


def closed_position(front, back):
    if front["tokenAmount"] <= 0:
        return False
    ratio = back["tokenAmount"] / front["tokenAmount"]
    return CLOSE_RATIO_MIN <= ratio <= CLOSE_RATIO_MAX


def directional_pair(front, victim, back):
    return (front["direction"] == victim["direction"] and back["direction"] != front["direction"]
            and front["tokenMint"] == victim["tokenMint"] and back["tokenMint"] == victim["tokenMint"])


def reject_noise(leg, victim_mint):
    if leg["isArbitrage"]:
        return "arbitrage round-trip on two pools"
    if leg["isQuoteOnlyRoute"] and leg["tokenMint"] != victim_mint:
        return "unrelated quote-only routing"
    if leg["tokenMint"] != victim_mint:
        return "different token mint"
    return None


def _check(status, message, slot, sig, index, hit):
    return {"status": status, "message": message, "slot": slot, "victimSignature": sig, "victimIndex": index,
            "hit": hit}


def find_sandwich_in_block(block, victim_signature, sol_usd_price=None):
    if not block["complete"]:
        return _check("unchecked", UNCHECKED_MESSAGE, block["slot"], victim_signature, None, None)
    victim_tx = next((tx for tx in block["transactions"] if tx["signature"] == victim_signature), None)
    if not victim_tx:
        return _check("unchecked", UNCHECKED_MESSAGE, block["slot"], victim_signature, None, None)

    victim_legs = [leg for leg in extract_swap_legs(victim_tx, victim_tx["feePayer"])
                   if not leg["isQuoteOnlyRoute"] or leg["tokenMint"] != leg["quoteMint"]]
    victim_leg = next((leg for leg in victim_legs if not leg["isArbitrage"]), None)
    if victim_leg is None and victim_legs:
        victim_leg = victim_legs[0]
    if not victim_leg:
        return _check("not_a_swap",
                      "This transaction does not look like a token swap, so there is no sandwich to check.",
                      block["slot"], victim_signature, victim_tx["index"], None)

    legs_by_index = {}
    for tx in block["transactions"]:
        legs = [leg for leg in extract_swap_legs(tx) if reject_noise(leg, victim_leg["tokenMint"]) is None]
        if legs:
            legs_by_index[tx["index"]] = legs

    fronts, backs = [], []
    for index, legs in legs_by_index.items():
        for leg in legs:
            if leg["trader"] == victim_leg["trader"]:
                continue
            if not same_pool(leg, victim_leg):
                continue
            if index < victim_tx["index"] and leg["direction"] == victim_leg["direction"]:
                fronts.append(leg)
            if index > victim_tx["index"] and leg["direction"] != victim_leg["direction"]:
                backs.append(leg)

    best = None
    for front in fronts:
        for back in backs:
            if not (front["index"] < victim_tx["index"] < back["index"]):
                continue
            if not linked_attacker(front, back):
                continue
            if not directional_pair(front, victim_leg, back):
                continue
            if not same_pool(front, back) or not same_pool(front, victim_leg):
                continue
            if not closed_position(front, back):
                continue
            profit_sol = front["netSol"] + back["netSol"]
            profit_usdc = front["netUsdc"] + back["netUsdc"]
            if not (profit_sol > 0.000001 or profit_usdc > 0.01):
                continue
            estimate = estimate_mev_loss(profit_sol if profit_sol > 0 else 0, sol_usd_price)
            est_usd = estimate["estimatedUsd"]
            if est_usd is None and profit_usdc > 0 and profit_sol <= 0:
                est_usd = profit_usdc
            hit = {
                "slot": block["slot"],
                "poolAddress": victim_leg["poolHint"],
                "tokenMint": victim_leg["tokenMint"],
                "attacker": front["trader"],
                "frontRunIndex": front["index"],
                "victimIndex": victim_tx["index"],
                "backRunIndex": back["index"],
                "frontRunSignature": front["signature"],
                "victimSignature": victim_tx["signature"],
                "backRunSignature": back["signature"],
                "estimatedLossSol": estimate["estimatedSol"],
                "estimatedLossUsd": est_usd,
                "botProfitSol": profit_sol if profit_sol > 0 else 0,
                "victimDirection": victim_leg["direction"],
                "heuristics": [
                    "Same block slot %s" % _num(block["slot"]),
                    "Index order %s < %s < %s" % (_num(front["index"]), _num(victim_tx["index"]), _num(back["index"])),
                    "Same token mint %s" % victim_leg["tokenMint"],
                    "Shared pool vaults with victim swap",
                    ("Same attacker %s sold before and bought back after" % front["trader"])
                    if victim_leg["direction"] == "sell"
                    else ("Same attacker %s bought before and sold after" % front["trader"]),
                    "Back-run closed %s%% of the front-run size" % to_fixed(
                        (back["tokenAmount"] / front["tokenAmount"]) * 100, 1),
                    ("Attacker net SOL across both legs is positive (%s SOL)" % to_fixed(profit_sol, 6))
                    if profit_sol > 0
                    else ("Attacker net USDC across both legs is positive (%s USDC)" % to_fixed(profit_usdc, 2)),
                    "Arbitrage round-trips and quote-only routes were excluded",
                ],
            }
            if not best or hit["backRunIndex"] - hit["frontRunIndex"] < best["backRunIndex"] - best["frontRunIndex"]:
                best = hit

    if best:
        message = ("A sandwich bot sold right before this swap and bought back right after it in the same block."
                   if victim_leg["direction"] == "sell"
                   else "A sandwich bot bought right before this swap and sold right after it in the same block.")
        return _check("sandwiched", message, block["slot"], victim_signature, victim_tx["index"], best)
    return _check("clean", "No same-block sandwich matched this swap.", block["slot"], victim_signature,
                  victim_tx["index"], None)


def _num(v):
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def check_victim_against_block(block, slot, victim_signature, fetch_failed=False, sol_usd_price=None):
    if fetch_failed or not block:
        return _check("unchecked", UNCHECKED_MESSAGE, slot, victim_signature, None, None)
    return find_sandwich_in_block(block, victim_signature, sol_usd_price)


def find_sandwiches_in_block(block, token_mint=None, sol_usd_price=None):
    hits = []
    seen = set()
    for tx in block["transactions"]:
        legs = extract_swap_legs(tx)
        if not legs:
            continue
        if token_mint and not any(leg["tokenMint"] == token_mint for leg in legs):
            continue
        result = find_sandwich_in_block(block, tx["signature"], sol_usd_price)
        if result["hit"] and result["hit"]["victimSignature"] not in seen:
            seen.add(result["hit"]["victimSignature"])
            hits.append(result["hit"])
    return hits


def overall_wallet_status(checks):
    if not checks:
        return "unchecked"
    any_hit = any(c["status"] == "sandwiched" for c in checks)
    any_unchecked = any(c["status"] == "unchecked" for c in checks)
    all_clean = all(c["status"] in ("clean", "not_a_swap") for c in checks)
    if any_hit:
        return "partial" if any_unchecked else "sandwiched"
    if any_unchecked and not all_clean:
        return "unchecked" if all(c["status"] == "unchecked" for c in checks) else "partial"
    if any_unchecked:
        return "partial"
    return "clean"


def coverage_headline(status, hit_count):
    if hit_count > 0 and status == "partial":
        return ("Yes \u2014 sandwiches found, and some blocks couldn't be checked" if hit_count > 1
                else "Yes \u2014 this swap was sandwiched, and some blocks couldn't be checked")
    if status == "sandwiched" or hit_count > 0:
        return "Yes \u2014 sandwiches found" if hit_count > 1 else "Yes \u2014 this swap was sandwiched"
    if status == "clean":
        return "No sandwich found in the blocks that were checked"
    if status == "not_a_swap":
        return "This transaction is not a swap"
    if status == "no_swaps":
        return "No recent swaps found"
    if status == "partial":
        return "Some swaps could not be checked"
    return "Couldn't check"


def coverage_summary(status, hit_count, total):
    if hit_count > 0 and status == "partial":
        return ("%d sandwich pattern(s) were found, and at least one block was missing or rate-limited. Those "
                "unchecked blocks are not an all-clear." % hit_count)
    if status == "sandwiched":
        return "%d of %d checked swap(s) matched a same-block sandwich pattern." % (hit_count, total)
    if status == "clean":
        return "None of the %d recent swap(s) matched a same-block sandwich pattern." % total
    if status == "no_swaps":
        return "This checker looked through recent public transactions and did not find a swap it could score."
    if status == "partial":
        return ("At least one block was missing or rate-limited. Those swaps are marked Couldn't check, not Not "
                "sandwiched.")
    return UNCHECKED_MESSAGE
