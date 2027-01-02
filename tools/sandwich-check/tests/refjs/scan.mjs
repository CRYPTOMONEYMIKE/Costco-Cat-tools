import { MAX_SWAP_BLOCKS, SIGNATURE_FETCH_LIMIT, UNCHECKED_MESSAGE, } from "./constants.mjs";
import { fetchSolUsd, resolvePoolOrToken } from "./gecko.mjs";
import { parseRpcBlock, parseRpcTransaction, extractSwapLegs } from "./parseBlock.mjs";
import { getBlock, getSignaturesForAddress, getTransaction, mapPool, RpcError, } from "./rpc.mjs";
import { checkVictimAgainstBlock, coverageHeadline, coverageSummary, findSandwichesInBlock, overallWalletStatus, } from "./sandwichDetector.mjs";
import { inspectSecretInput } from "./secretGuard.mjs";
import { validatePublicInput } from "./validation.mjs";
function aborted(signal) {
    if (signal?.aborted)
        throw new RpcError("aborted", "Request cancelled");
}
function txToParsed(raw) {
    const parsed = parseRpcTransaction({ meta: raw.meta, transaction: raw.transaction }, raw.transactionIndex ?? 0);
    return { slot: raw.slot, parsed };
}
async function loadBlockCheck(slot, signature, solUsd, signal) {
    try {
        const block = await getBlock(slot, { signal });
        const parsed = parseRpcBlock(slot, block);
        return checkVictimAgainstBlock({
            block: parsed,
            slot,
            victimSignature: signature,
            fetchFailed: !parsed,
            solUsdPrice: solUsd,
        });
    }
    catch (error) {
        if (error instanceof RpcError && error.kind === "aborted")
            throw error;
        return checkVictimAgainstBlock({
            block: null,
            slot,
            victimSignature: signature,
            fetchFailed: true,
            solUsdPrice: solUsd,
        });
    }
}
export async function scanWallet(address, options) {
    const secret = inspectSecretInput(address);
    if (secret.blocked) {
        throw new Error(secret.message);
    }
    const valid = validatePublicInput(address, "address");
    if (!valid.ok)
        throw new Error(valid.message);
    options?.onProgress?.({ phase: "Reading recent wallet signatures", current: 0, total: 1 });
    let signatures;
    try {
        signatures = await getSignaturesForAddress(valid.value, {
            limit: SIGNATURE_FETCH_LIMIT,
            signal: options?.signal,
        });
    }
    catch (error) {
        if (error instanceof RpcError && error.kind === "aborted")
            throw error;
        return uncheckedReport("wallet", UNCHECKED_MESSAGE);
    }
    const candidates = signatures.filter((item) => item.err == null).slice(0, 40);
    let signatureFetchFailures = 0;
    const inspected = await mapPool(candidates, async (item, index) => {
        aborted(options?.signal);
        options?.onProgress?.({
            phase: "Looking for recent swaps",
            current: index + 1,
            total: candidates.length,
        });
        try {
            const tx = await getTransaction(item.signature, { signal: options?.signal });
            if (!tx) {
                signatureFetchFailures += 1;
                return null;
            }
            const { parsed } = txToParsed(tx);
            if (!parsed)
                return null;
            const legs = extractSwapLegs(parsed, valid.value);
            if (legs.length === 0)
                return null;
            return { signature: item.signature, slot: item.slot };
        }
        catch (error) {
            if (error instanceof RpcError && error.kind === "aborted")
                throw error;
            signatureFetchFailures += 1;
            return null;
        }
    }, { concurrency: 2, signal: options?.signal });
    const unique = [];
    const seenSlots = new Set();
    for (const swap of inspected) {
        if (!swap)
            continue;
        if (!seenSlots.has(swap.slot) && seenSlots.size >= MAX_SWAP_BLOCKS)
            continue;
        seenSlots.add(swap.slot);
        unique.push(swap);
        if (unique.length >= MAX_SWAP_BLOCKS)
            break;
    }
    const solUsd = await fetchSolUsd(options?.signal);
    const checks = [];
    const blockCache = new Map();
    for (let i = 0; i < unique.length; i += 1) {
        aborted(options?.signal);
        const swap = unique[i];
        options?.onProgress?.({
            phase: "Checking swap blocks for sandwiches",
            current: i + 1,
            total: unique.length,
        });
        if (!blockCache.has(swap.slot)) {
            try {
                const block = await getBlock(swap.slot, { signal: options?.signal });
                blockCache.set(swap.slot, parseRpcBlock(swap.slot, block));
            }
            catch (error) {
                if (error instanceof RpcError && error.kind === "aborted")
                    throw error;
                blockCache.set(swap.slot, null);
            }
        }
        checks.push(checkVictimAgainstBlock({
            block: blockCache.get(swap.slot) ?? null,
            slot: swap.slot,
            victimSignature: swap.signature,
            fetchFailed: !blockCache.get(swap.slot),
            solUsdPrice: solUsd,
        }));
    }
    if (unique.length === 0) {
        const failedHard = signatureFetchFailures > 0;
        const status = failedHard ? "unchecked" : "no_swaps";
        return {
            mode: "wallet",
            status,
            title: coverageHeadline(status, 0),
            summary: failedHard ? UNCHECKED_MESSAGE : coverageSummary("no_swaps", 0, 0),
            checks: [],
            hits: [],
            context: { name: null, symbol: null, priceUsd: solUsd, poolAddress: null, poolName: null },
            scannedBlocks: 0,
            source: "live",
        };
    }
    if (signatureFetchFailures > 0) {
        checks.push({
            status: "unchecked",
            message: `Some recent transactions could not be fetched. ${UNCHECKED_MESSAGE}`,
            slot: null,
            victimSignature: "",
            victimIndex: null,
            hit: null,
        });
    }
    const status = overallWalletStatus(checks);
    const hits = checks.flatMap((check) => (check.hit ? [check.hit] : []));
    return {
        mode: "wallet",
        status,
        title: coverageHeadline(status, hits.length),
        summary: coverageSummary(status, hits.length, checks.length),
        checks,
        hits,
        context: { name: null, symbol: null, priceUsd: solUsd, poolAddress: null, poolName: null },
        scannedBlocks: seenSlots.size,
        source: "live",
    };
}
export async function scanTransaction(signature, options) {
    const secret = inspectSecretInput(signature);
    if (secret.blocked)
        throw new Error(secret.message);
    const valid = validatePublicInput(signature, "signature");
    if (!valid.ok)
        throw new Error(valid.message);
    options?.onProgress?.({ phase: "Fetching the transaction", current: 1, total: 3 });
    let tx;
    try {
        tx = await getTransaction(valid.value, { signal: options?.signal });
    }
    catch (error) {
        if (error instanceof RpcError && error.kind === "aborted")
            throw error;
        return uncheckedReport("transaction", UNCHECKED_MESSAGE);
    }
    if (!tx)
        return uncheckedReport("transaction", UNCHECKED_MESSAGE);
    options?.onProgress?.({ phase: "Fetching the full block", current: 2, total: 3 });
    const solUsd = await fetchSolUsd(options?.signal);
    const check = await loadBlockCheck(tx.slot, valid.value, solUsd, options?.signal);
    options?.onProgress?.({ phase: "Scoring block order", current: 3, total: 3 });
    return {
        mode: "transaction",
        status: check.status,
        title: coverageHeadline(check.status, check.hit ? 1 : 0),
        summary: check.message,
        checks: [check],
        hits: check.hit ? [check.hit] : [],
        context: { name: null, symbol: null, priceUsd: solUsd, poolAddress: null, poolName: null },
        scannedBlocks: check.status === "unchecked" ? 0 : 1,
        source: "live",
    };
}
export async function scanPool(address, options) {
    const secret = inspectSecretInput(address);
    if (secret.blocked)
        throw new Error(secret.message);
    const valid = validatePublicInput(address, "address");
    if (!valid.ok)
        throw new Error(valid.message);
    options?.onProgress?.({ phase: "Looking up pool metadata", current: 0, total: 1 });
    const { resolved, solUsd } = await loadPoolScanInputs(valid.value, options?.signal);
    let signatures;
    try {
        signatures = await getSignaturesForAddress(resolved.scanAddress, {
            limit: 40,
            signal: options?.signal,
        });
    }
    catch (error) {
        if (error instanceof RpcError && error.kind === "aborted")
            throw error;
        return {
            ...uncheckedReport("pool", UNCHECKED_MESSAGE),
            context: resolved.context,
        };
    }
    const slots = [];
    for (const item of signatures) {
        if (!slots.includes(item.slot))
            slots.push(item.slot);
        if (slots.length >= 12)
            break;
    }
    const hits = [];
    const checks = [];
    let failed = 0;
    for (let i = 0; i < slots.length; i += 1) {
        aborted(options?.signal);
        const slot = slots[i];
        options?.onProgress?.({
            phase: "Scanning recent pool blocks",
            current: i + 1,
            total: slots.length,
        });
        try {
            const block = await getBlock(slot, { signal: options?.signal });
            const parsed = parseRpcBlock(slot, block);
            if (!parsed || !parsed.complete) {
                failed += 1;
                checks.push({
                    status: "unchecked",
                    message: UNCHECKED_MESSAGE,
                    slot,
                    victimSignature: "",
                    victimIndex: null,
                    hit: null,
                });
                continue;
            }
            const tokenMint = poolScanTokenFilter(valid.value, resolved.scanAddress);
            const blockHits = findSandwichesInBlock(parsed, tokenMint, solUsd);
            hits.push(...blockHits);
            checks.push({
                status: blockHits.length > 0 ? "sandwiched" : "clean",
                message: blockHits.length > 0
                    ? `Found ${blockHits.length} sandwich pattern(s) in slot ${slot}.`
                    : `No sandwich pattern matched in slot ${slot}.`,
                slot,
                victimSignature: blockHits[0]?.victimSignature ?? "",
                victimIndex: blockHits[0]?.victimIndex ?? null,
                hit: blockHits[0] ?? null,
            });
        }
        catch (error) {
            if (error instanceof RpcError && error.kind === "aborted")
                throw error;
            failed += 1;
            checks.push({
                status: "unchecked",
                message: UNCHECKED_MESSAGE,
                slot,
                victimSignature: "",
                victimIndex: null,
                hit: null,
            });
        }
    }
    if (slots.length === 0) {
        return {
            mode: "pool",
            status: "unchecked",
            title: "Couldn't check this pool",
            summary: UNCHECKED_MESSAGE,
            checks,
            hits,
            context: resolved.context,
            scannedBlocks: 0,
            source: "live",
        };
    }
    const status = hits.length > 0 ? (failed > 0 ? "partial" : "sandwiched") : failed > 0 ? (failed === slots.length ? "unchecked" : "partial") : "clean";
    return {
        mode: "pool",
        status,
        title: coverageHeadline(status, hits.length),
        summary: hits.length > 0
            ? coverageSummary(status, hits.length, slots.length)
            : failed > 0
                ? "Some blocks could not be checked, so this is not a clean bill of health."
                : "No same-block sandwich pattern matched in the recent blocks that were checked.",
        checks,
        hits,
        context: resolved.context,
        scannedBlocks: slots.length - failed,
        source: "live",
    };
}
function uncheckedReport(mode, message) {
    return {
        mode,
        status: "unchecked",
        title: "Couldn't check",
        summary: message,
        checks: [],
        hits: [],
        context: null,
        scannedBlocks: 0,
        source: "live",
    };
}
export async function loadPoolScanInputs(address, signal) {
    const [resolved, solUsd] = await Promise.all([
        resolvePoolOrToken(address, signal),
        fetchSolUsd(signal),
    ]);
    return { resolved, solUsd };
}
export function poolScanTokenFilter(pasted, scanAddress) {
    return scanAddress !== pasted ? pasted : undefined;
}
