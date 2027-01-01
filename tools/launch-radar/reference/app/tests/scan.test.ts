import { describe, expect, it, vi } from "vitest";
import { HEALTHY_DEMO_MINT, HIGH_RISK_DEMO_MINT } from "../src/lib/demos";
import {
  asNumber,
  asSignedNumber,
  buildDexScreenerUrl,
  isAllowedDexScreenerUrl,
  NO_SOLANA_BASE_PAIR,
  pickTopPair,
  scanContract,
  snapshotFromPairs,
} from "../src/lib/dexscreener";

const USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v";

function jsonResponse(data: unknown, status = 200): Response {
  return new Response(JSON.stringify(data), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("live scan and demo handling", () => {
  it("returns fictional demo cards without calling the network", async () => {
    const fetchImpl = vi.fn();
    const healthy = await scanContract(HEALTHY_DEMO_MINT, {
      fetchImpl: fetchImpl as unknown as typeof fetch,
      now: Date.parse("2026-12-23T06:00:00.000Z"),
    });
    const high = await scanContract(HIGH_RISK_DEMO_MINT, {
      fetchImpl: fetchImpl as unknown as typeof fetch,
      now: Date.parse("2026-12-23T06:00:00.000Z"),
    });
    expect(fetchImpl).not.toHaveBeenCalled();
    expect(healthy.ok).toBe(true);
    expect(high.ok).toBe(true);
    if (healthy.ok) expect(healthy.card.source).toBe("demo");
    if (high.ok) expect(high.card.verdict).toBe("HIGH RISK");
  });

  it("refuses invalid addresses before any network call", async () => {
    const fetchImpl = vi.fn();
    const result = await scanContract("not-a-ca", {
      fetchImpl: fetchImpl as unknown as typeof fetch,
    });
    expect(fetchImpl).not.toHaveBeenCalled();
    expect(result.ok).toBe(false);
  });

  it("builds only the allowlisted DexScreener token URL", () => {
    const url = buildDexScreenerUrl(USDC);
    expect(url).toBe(`https://api.dexscreener.com/latest/dex/tokens/${USDC}`);
    expect(isAllowedDexScreenerUrl(url)).toBe(true);
    expect(isAllowedDexScreenerUrl("https://evil.example/steal")).toBe(false);
  });

  it("scores a live DexScreener payload", async () => {
    const fetchImpl = vi.fn(async (input: RequestInfo | URL) => {
      expect(String(input)).toBe(`https://api.dexscreener.com/latest/dex/tokens/${USDC}`);
      return jsonResponse({
        pairs: [
          {
            chainId: "solana",
            dexId: "raydium",
            pairAddress: "pair1",
            baseToken: { address: USDC, name: "USD Coin", symbol: "USDC" },
            quoteToken: { address: "So11111111111111111111111111111111111111112", symbol: "SOL" },
            liquidity: { usd: 2_000_000 },
            fdv: 8_000_000,
            pairCreatedAt: Date.parse("2024-01-01T00:00:00.000Z"),
            volume: { h1: 40_000, h24: 500_000 },
            txns: { h1: { buys: 80, sells: 70 }, h24: { buys: 2000, sells: 1900 } },
            priceChange: { m5: 0.2, h1: 0.4, h24: -1.1 },
          },
        ],
      });
    }) as unknown as typeof fetch;

    const result = await scanContract(USDC, {
      fetchImpl,
      now: Date.parse("2026-12-23T06:00:00.000Z"),
    });
    expect(result.ok).toBe(true);
    if (result.ok) {
      expect(result.card.symbol).toBe("USDC");
      expect(result.card.source).toBe("live");
      expect(result.card.verdict).toBe("LOW RISK SIGNALS");
    }
  });

  it("handles no-pair, rate-limit, and offline failures", async () => {
    const empty = await scanContract(USDC, {
      fetchImpl: (async () => jsonResponse({ pairs: null })) as unknown as typeof fetch,
    });
    expect(empty.ok).toBe(false);
    if (!empty.ok) expect(empty.error).toMatch(/no trading pairs/i);

    const limited = await scanContract(USDC, {
      fetchImpl: (async () => jsonResponse({ error: "slow down" }, 429)) as unknown as typeof fetch,
    });
    expect(limited.ok).toBe(false);
    if (!limited.ok) expect(limited.error).toMatch(/rate-limited/i);

    const offline = await scanContract(USDC, {
      fetchImpl: (async () => {
        throw new Error("offline");
      }) as unknown as typeof fetch,
    });
    expect(offline.ok).toBe(false);
    if (!offline.ok) expect(offline.error).toMatch(/offline/i);
  });

  it("scores only Solana pairs where the scanned mint is the base token", async () => {
    const otherMint = "So11111111111111111111111111111111111111112";
    const quoteOnly = {
      chainId: "solana",
      dexId: "raydium",
      pairAddress: "quote-pair",
      baseToken: { address: otherMint, name: "Wrapped SOL", symbol: "SOL" },
      quoteToken: { address: USDC, name: "USD Coin", symbol: "USDC" },
      liquidity: { usd: 9_000_000 },
    };
    const unrelated = {
      chainId: "solana",
      dexId: "orca",
      pairAddress: "other-pair",
      baseToken: { address: otherMint, name: "Wrapped SOL", symbol: "SOL" },
      quoteToken: { address: otherMint, symbol: "SOL" },
      liquidity: { usd: 8_000_000 },
    };
    const baseMatch = {
      chainId: "solana",
      dexId: "raydium",
      pairAddress: "base-pair",
      baseToken: { address: USDC, name: "USD Coin", symbol: "USDC" },
      quoteToken: { address: otherMint, symbol: "SOL" },
      liquidity: { usd: 2_000_000 },
      fdv: 8_000_000,
      pairCreatedAt: Date.parse("2024-01-01T00:00:00.000Z"),
      volume: { h1: 40_000, h24: 500_000 },
      txns: { h1: { buys: 80, sells: 70 }, h24: { buys: 2000, sells: 1900 } },
      priceChange: { m5: 0.2, h1: 0.4, h24: -1.1 },
    };

    expect(pickTopPair(USDC, [quoteOnly, unrelated]).pair).toBeNull();
    expect(snapshotFromPairs(USDC, [quoteOnly, unrelated], "2026-12-23T06:00:00.000Z")).toBeNull();

    const picked = pickTopPair(USDC, [quoteOnly, unrelated, baseMatch]);
    expect(picked.pair?.pairAddress).toBe("base-pair");
    expect(picked.count).toBe(1);

    const snapshot = snapshotFromPairs(
      USDC,
      [quoteOnly, unrelated, baseMatch],
      "2026-12-23T06:00:00.000Z",
    );
    expect(snapshot?.symbol).toBe("USDC");
    expect(snapshot?.pairAddress).toBe("base-pair");
    expect(snapshot?.priceChangeH24).toBe(-1.1);

    const result = await scanContract(USDC, {
      fetchImpl: (async () => jsonResponse({ pairs: [quoteOnly, unrelated] })) as unknown as typeof fetch,
    });
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.error).toBe(NO_SOLANA_BASE_PAIR);
  });

  it("rejects negative unsigned metrics while keeping signed price swings", () => {
    expect(asNumber(-1)).toBeNull();
    expect(asNumber(-0.01)).toBeNull();
    expect(asNumber(0)).toBe(0);
    expect(asNumber(12.5)).toBe(12.5);
    expect(asNumber(Number.NaN)).toBeNull();
    expect(asSignedNumber(-4.2)).toBe(-4.2);
    expect(asSignedNumber(Number.POSITIVE_INFINITY)).toBeNull();

    const snapshot = snapshotFromPairs(
      USDC,
      [
        {
          chainId: "solana",
          pairAddress: "neg-pair",
          baseToken: { address: USDC, name: "USD Coin", symbol: "USDC" },
          quoteToken: { address: "So11111111111111111111111111111111111111112", symbol: "SOL" },
          liquidity: { usd: -50_000 },
          fdv: -1,
          marketCap: -2,
          pairCreatedAt: -10,
          volume: { h1: -3, h24: -4 },
          txns: { h1: { buys: -5, sells: -6 }, h24: { buys: -7, sells: -8 } },
          priceChange: { m5: -1.5, h1: -2.5, h24: -3.5 },
        },
      ],
      "2026-12-23T06:00:00.000Z",
    );
    expect(snapshot?.liquidityUsd).toBeNull();
    expect(snapshot?.fdvUsd).toBeNull();
    expect(snapshot?.pairCreatedAt).toBeNull();
    expect(snapshot?.volumeH1).toBeNull();
    expect(snapshot?.volumeH24).toBeNull();
    expect(snapshot?.buysH1).toBeNull();
    expect(snapshot?.sellsH24).toBeNull();
    expect(snapshot?.priceChangeM5).toBe(-1.5);
    expect(snapshot?.priceChangeH24).toBe(-3.5);
  });

  it("aborts an in-flight lookup when the caller signal fires", async () => {
    const controller = new AbortController();
    const fetchImpl = vi.fn((_input: RequestInfo | URL, init?: RequestInit) => {
      return new Promise<Response>((_resolve, reject) => {
        init?.signal?.addEventListener("abort", () => {
          const error = new Error("aborted");
          error.name = "AbortError";
          reject(error);
        });
      });
    }) as unknown as typeof fetch;

    const pending = scanContract(USDC, { fetchImpl, signal: controller.signal, timeoutMs: 5_000 });
    controller.abort();
    const result = await pending;
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.error).toBe("This scan was cancelled.");
  });
});
