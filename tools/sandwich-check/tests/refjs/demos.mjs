import { estimateMevLoss } from "./lossEstimate.mjs";
import { checkVictimAgainstBlock, findSandwichInBlock, } from "./sandwichDetector.mjs";
import { makeCleanBlock, makeIncompleteBlock, makeSandwichBlock, SIG_CLEAN, SIG_VICTIM, } from "./fixtures.mjs";
export function runDemo(id) {
    if (id === "sandwich") {
        const block = makeSandwichBlock();
        const check = findSandwichInBlock(block, SIG_VICTIM, 150);
        const estimate = estimateMevLoss({
            botProfitSol: check.hit?.botProfitSol ?? 0.103,
            solUsdPrice: 150,
        });
        if (check.hit) {
            check.hit.estimatedLossSol = estimate.estimatedSol;
            check.hit.estimatedLossUsd = estimate.estimatedUsd;
        }
        return {
            mode: "transaction",
            status: check.status,
            title: "Yes — this swap was sandwiched",
            summary: "Example replay: a bot bought at index 491, the victim swapped at index 495, and the same bot sold at index 647. Estimated bot profit is about 0.103 SOL.",
            checks: [check],
            hits: check.hit ? [check.hit] : [],
            context: {
                name: "Example Token",
                symbol: "DEMO",
                priceUsd: 0.01,
                poolAddress: check.hit?.poolAddress ?? null,
                poolName: "Example pool",
            },
            scannedBlocks: 1,
            source: "demo",
        };
    }
    if (id === "clean") {
        const block = makeCleanBlock();
        const check = findSandwichInBlock(block, SIG_CLEAN, 150);
        return {
            mode: "transaction",
            status: check.status,
            title: "No sandwich found in the blocks that were checked",
            summary: "Example replay: a normal swap with other nearby trades, but no bot bought before and sold after the same wallet in this block.",
            checks: [check],
            hits: [],
            context: {
                name: "Example Token",
                symbol: "DEMO",
                priceUsd: 0.01,
                poolAddress: null,
                poolName: "Example pool",
            },
            scannedBlocks: 1,
            source: "demo",
        };
    }
    const block = makeIncompleteBlock();
    const check = checkVictimAgainstBlock({
        block,
        slot: block.slot,
        victimSignature: SIG_VICTIM,
        fetchFailed: false,
    });
    return {
        mode: "transaction",
        status: "unchecked",
        title: "Couldn't check",
        summary: "Example replay: the block data was incomplete, so the checker refuses to say Not sandwiched.",
        checks: [check],
        hits: [],
        context: null,
        scannedBlocks: 0,
        source: "demo",
    };
}
