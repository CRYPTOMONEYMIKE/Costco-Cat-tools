import { UNCHECKED_MESSAGE } from "./constants.mjs";
import { estimateMevLoss } from "./lossEstimate.mjs";
import { extractSwapLegs, linkedAttacker, samePool } from "./parseBlock.mjs";
const CLOSE_RATIO_MIN = 0.5;
const CLOSE_RATIO_MAX = 1.2;
function attackerProfitSol(front, back) {
    return front.netSol + back.netSol;
}
function attackerProfitUsdc(front, back) {
    return front.netUsdc + back.netUsdc;
}
function closedPosition(front, back) {
    if (front.tokenAmount <= 0)
        return false;
    const ratio = back.tokenAmount / front.tokenAmount;
    return ratio >= CLOSE_RATIO_MIN && ratio <= CLOSE_RATIO_MAX;
}
function directionalPair(front, victim, back) {
    return (front.direction === victim.direction &&
        back.direction !== front.direction &&
        front.tokenMint === victim.tokenMint &&
        back.tokenMint === victim.tokenMint);
}
function rejectNoise(leg, victimMint) {
    if (leg.isArbitrage)
        return "arbitrage round-trip on two pools";
    if (leg.isQuoteOnlyRoute && leg.tokenMint !== victimMint) {
        return "unrelated quote-only routing";
    }
    if (leg.tokenMint !== victimMint)
        return "different token mint";
    return null;
}
export function findSandwichInBlock(block, victimSignature, solUsdPrice) {
    if (!block.complete) {
        return {
            status: "unchecked",
            message: UNCHECKED_MESSAGE,
            slot: block.slot,
            victimSignature,
            victimIndex: null,
            hit: null,
        };
    }
    const victimTx = block.transactions.find((tx) => tx.signature === victimSignature);
    if (!victimTx) {
        return {
            status: "unchecked",
            message: UNCHECKED_MESSAGE,
            slot: block.slot,
            victimSignature,
            victimIndex: null,
            hit: null,
        };
    }
    const victimLegs = extractSwapLegs(victimTx, victimTx.feePayer).filter((leg) => !leg.isQuoteOnlyRoute || leg.tokenMint !== leg.quoteMint);
    const victimLeg = victimLegs.find((leg) => !leg.isArbitrage) ?? victimLegs[0] ?? null;
    if (!victimLeg) {
        return {
            status: "not_a_swap",
            message: "This transaction does not look like a token swap, so there is no sandwich to check.",
            slot: block.slot,
            victimSignature,
            victimIndex: victimTx.index,
            hit: null,
        };
    }
    const legsByIndex = new Map();
    for (const tx of block.transactions) {
        const legs = extractSwapLegs(tx).filter((leg) => {
            const noise = rejectNoise(leg, victimLeg.tokenMint);
            return noise === null;
        });
        if (legs.length > 0)
            legsByIndex.set(tx.index, legs);
    }
    const fronts = [];
    const backs = [];
    for (const [index, legs] of legsByIndex) {
        for (const leg of legs) {
            if (leg.trader === victimLeg.trader)
                continue;
            if (!samePool(leg, victimLeg))
                continue;
            if (index < victimTx.index && leg.direction === victimLeg.direction)
                fronts.push(leg);
            if (index > victimTx.index && leg.direction !== victimLeg.direction)
                backs.push(leg);
        }
    }
    let best = null;
    for (const front of fronts) {
        for (const back of backs) {
            if (!(front.index < victimTx.index && victimTx.index < back.index))
                continue;
            if (!linkedAttacker(front, back))
                continue;
            if (!directionalPair(front, victimLeg, back))
                continue;
            if (!samePool(front, back) || !samePool(front, victimLeg))
                continue;
            if (!closedPosition(front, back))
                continue;
            const profitSol = attackerProfitSol(front, back);
            const profitUsdc = attackerProfitUsdc(front, back);
            if (!(profitSol > 0.000001 || profitUsdc > 0.01))
                continue;
            const estimate = estimateMevLoss({
                botProfitSol: profitSol > 0 ? profitSol : 0,
                solUsdPrice,
            });
            const hit = {
                slot: block.slot,
                poolAddress: victimLeg.poolHint,
                tokenMint: victimLeg.tokenMint,
                attacker: front.trader,
                frontRunIndex: front.index,
                victimIndex: victimTx.index,
                backRunIndex: back.index,
                frontRunSignature: front.signature,
                victimSignature: victimTx.signature,
                backRunSignature: back.signature,
                estimatedLossSol: estimate.estimatedSol,
                estimatedLossUsd: estimate.estimatedUsd ??
                    (profitUsdc > 0 && profitSol <= 0 ? profitUsdc : null),
                botProfitSol: profitSol > 0 ? profitSol : 0,
                victimDirection: victimLeg.direction,
                heuristics: [
                    `Same block slot ${block.slot}`,
                    `Index order ${front.index} < ${victimTx.index} < ${back.index}`,
                    `Same token mint ${victimLeg.tokenMint}`,
                    `Shared pool vaults with victim swap`,
                    victimLeg.direction === "sell"
                        ? `Same attacker ${front.trader} sold before and bought back after`
                        : `Same attacker ${front.trader} bought before and sold after`,
                    `Back-run closed ${((back.tokenAmount / front.tokenAmount) * 100).toFixed(1)}% of the front-run size`,
                    profitSol > 0
                        ? `Attacker net SOL across both legs is positive (${profitSol.toFixed(6)} SOL)`
                        : `Attacker net USDC across both legs is positive (${profitUsdc.toFixed(2)} USDC)`,
                    "Arbitrage round-trips and quote-only routes were excluded",
                ],
            };
            if (!best ||
                hit.backRunIndex - hit.frontRunIndex < best.backRunIndex - best.frontRunIndex) {
                best = hit;
            }
        }
    }
    if (best) {
        return {
            status: "sandwiched",
            message: victimLeg.direction === "sell"
                ? "A sandwich bot sold right before this swap and bought back right after it in the same block."
                : "A sandwich bot bought right before this swap and sold right after it in the same block.",
            slot: block.slot,
            victimSignature,
            victimIndex: victimTx.index,
            hit: best,
        };
    }
    return {
        status: "clean",
        message: "No same-block sandwich matched this swap.",
        slot: block.slot,
        victimSignature,
        victimIndex: victimTx.index,
        hit: null,
    };
}
export function checkVictimAgainstBlock(args) {
    if (args.fetchFailed || !args.block) {
        return {
            status: "unchecked",
            message: UNCHECKED_MESSAGE,
            slot: args.slot,
            victimSignature: args.victimSignature,
            victimIndex: null,
            hit: null,
        };
    }
    return findSandwichInBlock(args.block, args.victimSignature, args.solUsdPrice);
}
export function findSandwichesInBlock(block, tokenMint, solUsdPrice) {
    const hits = [];
    const seen = new Set();
    for (const tx of block.transactions) {
        const legs = extractSwapLegs(tx);
        if (legs.length === 0)
            continue;
        if (tokenMint && !legs.some((leg) => leg.tokenMint === tokenMint))
            continue;
        const result = findSandwichInBlock(block, tx.signature, solUsdPrice);
        if (result.hit && !seen.has(result.hit.victimSignature)) {
            seen.add(result.hit.victimSignature);
            hits.push(result.hit);
        }
    }
    return hits;
}
export function overallWalletStatus(checks) {
    if (checks.length === 0)
        return "unchecked";
    const anyHit = checks.some((check) => check.status === "sandwiched");
    const anyUnchecked = checks.some((check) => check.status === "unchecked");
    const allClean = checks.every((check) => check.status === "clean" || check.status === "not_a_swap");
    if (anyHit)
        return anyUnchecked ? "partial" : "sandwiched";
    if (anyUnchecked && !allClean)
        return checks.every((c) => c.status === "unchecked")
            ? "unchecked"
            : "partial";
    if (anyUnchecked)
        return "partial";
    return "clean";
}
export function coverageHeadline(status, hitCount) {
    if (hitCount > 0 && status === "partial") {
        return hitCount > 1
            ? "Yes — sandwiches found, and some blocks couldn't be checked"
            : "Yes — this swap was sandwiched, and some blocks couldn't be checked";
    }
    if (status === "sandwiched" || hitCount > 0) {
        return hitCount > 1 ? "Yes — sandwiches found" : "Yes — this swap was sandwiched";
    }
    if (status === "clean")
        return "No sandwich found in the blocks that were checked";
    if (status === "not_a_swap")
        return "This transaction is not a swap";
    if (status === "no_swaps")
        return "No recent swaps found";
    if (status === "partial")
        return "Some swaps could not be checked";
    return "Couldn't check";
}
export function coverageSummary(status, hitCount, total) {
    if (hitCount > 0 && status === "partial") {
        return `${hitCount} sandwich pattern(s) were found, and at least one block was missing or rate-limited. Those unchecked blocks are not an all-clear.`;
    }
    if (status === "sandwiched") {
        return `${hitCount} of ${total} checked swap(s) matched a same-block sandwich pattern.`;
    }
    if (status === "clean") {
        return `None of the ${total} recent swap(s) matched a same-block sandwich pattern.`;
    }
    if (status === "no_swaps") {
        return "This checker looked through recent public transactions and did not find a swap it could score.";
    }
    if (status === "partial") {
        return "At least one block was missing or rate-limited. Those swaps are marked Couldn't check, not Not sandwiched.";
    }
    return UNCHECKED_MESSAGE;
}
