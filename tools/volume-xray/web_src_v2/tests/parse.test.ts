import { describe, expect, it } from "vitest";
import { isPoolAddress, isTokenAddress } from "@/lib/addresses";
import {
  extractDexPairs,
  mergeMarketPayloads,
  parseGeckoTrades,
  parseJsonSafe,
  parseMarketSnapshot,
} from "@/lib/parse";

const mint = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN";

describe("address guards", () => {
  it("accepts Solana and EVM token addresses", () => {
    expect(isTokenAddress(mint)).toBe(true);
    expect(isTokenAddress("0x6982508145454ce325ddbe47a25d4ec3d2311933")).toBe(true);
    expect(isTokenAddress("not-an-address")).toBe(false);
  });

  it("rejects pool values that could escape a URL path", () => {
    expect(isPoolAddress("C8Gr6AUuq9hEdSYJzoEpNcdjpojPZwqG5MtQbeouNNwg")).toBe(true);
    expect(isPoolAddress("../etc/passwd")).toBe(false);
    expect(isPoolAddress("https://evil.example")).toBe(false);
  });
});

describe("DexScreener parsing", () => {
  it("reads a tokens/v1 array and picks the top liquidity pool", () => {
    const payload = [
      {
        chainId: "solana",
        dexId: "orca",
        pairAddress: "LowLiqPool1111111111111111111111111111111",
        baseToken: { address: mint, name: "Jupiter", symbol: "JUP" },
        quoteToken: { address: "So11111111111111111111111111111111111111112", symbol: "SOL" },
        priceUsd: "0.19",
        liquidity: { usd: 1000 },
        volume: { m5: 1, h1: 2, h6: 3, h24: 4 },
        txns: { m5: { buys: 1, sells: 1 }, h1: { buys: 1, sells: 1 }, h6: { buys: 1, sells: 1 }, h24: { buys: 1, sells: 1 } },
      },
      {
        chainId: "solana",
        dexId: "meteora",
        pairAddress: "HighLiqPool111111111111111111111111111111",
        baseToken: { address: mint, name: "Jupiter", symbol: "JUP" },
        quoteToken: { address: "So11111111111111111111111111111111111111112", symbol: "SOL" },
        priceUsd: "0.19",
        liquidity: { usd: 900000 },
        volume: { m5: 10, h1: 20, h6: 30, h24: 40 },
        txns: { m5: { buys: 2, sells: 1 }, h1: { buys: 3, sells: 2 }, h6: { buys: 4, sells: 3 }, h24: { buys: 5, sells: 4 } },
      },
    ];
    const snap = parseMarketSnapshot(payload, mint);
    expect(snap?.pairAddress).toBe("HighLiqPool111111111111111111111111111111");
    expect(snap?.tokenSymbol).toBe("JUP");
    expect(snap?.liquidityUsd).toBe(900000);
    expect(snap?.volume.h24).toBe(40);
  });

  it("reads the latest/dex/tokens fallback shape", () => {
    const payload = {
      pairs: [
        {
          chainId: "solana",
          dexId: "raydium",
          pairAddress: "Pair1111111111111111111111111111111111111",
          baseToken: { address: mint, name: "Jupiter", symbol: "JUP" },
          quoteToken: { address: "So11111111111111111111111111111111111111112" },
          liquidity: { usd: 12345 },
          volume: { h24: 99 },
          txns: { h24: { buys: 7, sells: 6 } },
        },
      ],
    };
    expect(extractDexPairs(payload)).toHaveLength(1);
    expect(parseMarketSnapshot(payload, mint)?.liquidityUsd).toBe(12345);
  });

  it("returns null for malformed API responses", () => {
    expect(parseMarketSnapshot(null, mint)).toBeNull();
    expect(parseMarketSnapshot({ nope: true }, mint)).toBeNull();
    expect(parseMarketSnapshot("bad", mint)).toBeNull();
    expect(parseJsonSafe("{not json")).toBeNull();
    expect(mergeMarketPayloads([null, { pairs: "nope" }], mint)).toBeNull();
  });
});

describe("GeckoTerminal trade parsing", () => {
  it("reads trader wallet, side, USD volume, and timestamp", () => {
    const payload = {
      data: [
        {
          attributes: {
            tx_from_address: "8RVV6hSSx92DRChA1npMefBj4oFsVUJ27gg3V8ifr6W2",
            kind: "buy",
            volume_in_usd: "112.94",
            block_timestamp: "2026-12-23T07:54:11Z",
            tx_hash: "abc",
          },
        },
      ],
    };
    const trades = parseGeckoTrades(payload);
    expect(trades).toHaveLength(1);
    expect(trades[0].wallet).toBe("8RVV6hSSx92DRChA1npMefBj4oFsVUJ27gg3V8ifr6W2");
    expect(trades[0].side).toBe("buy");
    expect(trades[0].volumeUsd).toBeCloseTo(112.94);
    expect(trades[0].timestamp).toBe(Date.parse("2026-12-23T07:54:11Z"));
  });

  it("skips malformed trades and never throws", () => {
    expect(parseGeckoTrades(null)).toEqual([]);
    expect(parseGeckoTrades({ data: [{ attributes: { kind: "buy" } }] })).toEqual([]);
    expect(parseGeckoTrades({ data: "nope" })).toEqual([]);
    expect(
      parseGeckoTrades({
        data: [
          { attributes: { tx_from_address: "A", kind: "swap", volume_in_usd: 1, block_timestamp: "2026-01-01T00:00:00Z" } },
        ],
      }),
    ).toEqual([]);
  });
});
