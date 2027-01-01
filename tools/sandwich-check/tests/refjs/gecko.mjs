import { GECKO_BASE, RPC_TIMEOUT_MS } from "./constants.mjs";
async function geckoGet(path, signal) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), RPC_TIMEOUT_MS);
    const onAbort = () => controller.abort();
    if (signal) {
        if (signal.aborted)
            controller.abort();
        else
            signal.addEventListener("abort", onAbort, { once: true });
    }
    try {
        const response = await fetch(`${GECKO_BASE}${path}`, {
            headers: { Accept: "application/json" },
            signal: controller.signal,
        });
        if (!response.ok)
            return null;
        return (await response.json());
    }
    catch {
        return null;
    }
    finally {
        clearTimeout(timer);
        signal?.removeEventListener("abort", onAbort);
    }
}
function parseUsd(value) {
    if (!value)
        return null;
    const amount = Number(value);
    return Number.isFinite(amount) ? amount : null;
}
export async function fetchSolUsd(signal) {
    const token = await geckoGet("/tokens/So11111111111111111111111111111111111111112", signal);
    return parseUsd(token?.data?.attributes?.price_usd ?? null);
}
export async function resolvePoolOrToken(address, signal) {
    const pool = await geckoGet(`/pools/${address}`, signal);
    if (pool?.data?.attributes?.address) {
        return {
            scanAddress: pool.data.attributes.address,
            context: {
                name: pool.data.attributes.name ?? null,
                symbol: null,
                priceUsd: parseUsd(pool.data.attributes.base_token_price_usd ?? null),
                poolAddress: pool.data.attributes.address,
                poolName: pool.data.attributes.name ?? null,
            },
        };
    }
    const token = await geckoGet(`/tokens/${address}`, signal);
    const pools = await geckoGet(`/tokens/${address}/pools?page=1`, signal);
    const topPool = pools?.data?.[0]?.attributes?.address ?? null;
    return {
        scanAddress: topPool ?? address,
        context: {
            name: token?.data?.attributes?.name ?? null,
            symbol: token?.data?.attributes?.symbol ?? null,
            priceUsd: parseUsd(token?.data?.attributes?.price_usd ?? null),
            poolAddress: topPool,
            poolName: pools?.data?.[0]?.attributes?.name ?? null,
        },
    };
}
