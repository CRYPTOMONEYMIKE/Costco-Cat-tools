import { describe, expect, it } from "vitest";
import { mapDexScreenerSingle } from "../src/lib/dexscreener";
import { dropZeroBalanceHoldings, filterDustAndCap, type PricedHolding } from "../src/lib/dust";
import { countUnpricedKept, retryUnresolvedMarkets, selectRetryMints } from "../src/lib/marketLoad";
import { classifyHolding } from "../src/lib/risk";
import { ScanHttpError } from "../src/lib/rpc";
import { mapRugcheckReport } from "../src/lib/rugcheck";
import type { DexMarket, TokenHoldingInput } from "../src/lib/types";

const DEAD_MINT = "DeadMint1111111111111111111111111111111";

function holding(mint: string, amount = 100): TokenHoldingInput {
  return { mint, symbol: "TKN", name: "Token", amount, decimals: 6, program: "spl" };
}

function priced(mint: string, valueUsd: number): PricedHolding {
  return {
    ...holding(mint),
    priceUsd: 1,
    valueUsd,
    liquidityUsd: 50_000,
  };
}

describe("R1 confirmed empty DexScreener lookups", () => {
  it("treats HTTP 200 [] as resolved and flags Dead / no liquidity", () => {
    const market = mapDexScreenerSingle(DEAD_MINT, []);
    expect(market.resolved).toBe(true);
    expect(market.priceUsd).toBeNull();
    expect(market.liquidityUsd).toBeNull();

    const classified = classifyHolding({
      holding: holding(DEAD_MINT),
      market,
      rug: mapRugcheckReport(DEAD_MINT, { risks: [], markets: [], totalMarketLiquidity: 3000 }),
    });
    expect(classified.flags.some((flag) => flag.id === "dead")).toBe(true);
    expect(classified.flags.some((flag) => flag.id === "unpriced")).toBe(false);
    expect(classified.bucket).toBe("high");
  });

  it("treats HTTP 429 as unpriced and skips Dead and thin LP", async () => {
    const markets = new Map<string, DexMarket>();
    const result = await retryUnresolvedMarkets([DEAD_MINT], markets, async () => {
      throw new ScanHttpError("A public API rate limit was reached. Wait a moment and try again.", 429);
    });
    expect(result.rateLimited).toBe(true);
    const market = markets.get(DEAD_MINT);
    expect(market?.resolved).toBe(false);

    const classified = classifyHolding({
      holding: holding(DEAD_MINT),
      market: market ?? null,
      rug: mapRugcheckReport(DEAD_MINT, { risks: [], markets: [], totalMarketLiquidity: 3000 }),
    });
    expect(classified.flags.some((flag) => flag.id === "unpriced")).toBe(true);
    expect(classified.flags.some((flag) => flag.id === "dead")).toBe(false);
    expect(classified.flags.some((flag) => flag.id === "thinLp")).toBe(false);
    expect(classified.bucket).not.toBe("high");
  });
});

describe("R2 retry cap and 429 stop", () => {
  it("drops zero balances and caps retry mints at 28", () => {
    const holdings = [
      priced("zero", 0),
      ...Array.from({ length: 40 }, (_, i) => priced(`keep-${i}`, 10 + i)),
    ];
    holdings[0]!.amount = 0;
    expect(dropZeroBalanceHoldings(holdings).some((row) => row.mint === "zero")).toBe(false);

    const markets = new Map<string, DexMarket>();
    for (const row of holdings) {
      markets.set(row.mint, {
        mint: row.mint,
        priceUsd: null,
        liquidityUsd: null,
        pairAddress: null,
        dexId: null,
        symbol: null,
        name: null,
        url: null,
        resolved: false,
      });
    }
    const retryMints = selectRetryMints(holdings, markets, 28);
    expect(retryMints).toHaveLength(28);
    expect(retryMints.includes("zero")).toBe(false);
    expect(filterDustAndCap(holdings, 28).kept).toHaveLength(28);
  });

  it("stops retrying immediately after HTTP 429", async () => {
    const mints = ["MintA", "MintB", "MintC", "MintD"];
    const markets = new Map<string, DexMarket>();
    let calls = 0;
    const result = await retryUnresolvedMarkets(mints, markets, async () => {
      calls += 1;
      throw new ScanHttpError("A public API rate limit was reached. Wait a moment and try again.", 429);
    });
    expect(result.rateLimited).toBe(true);
    expect(calls).toBe(1);
    expect(mints.every((mint) => markets.get(mint)?.resolved !== true)).toBe(true);
  });

  it("counts unpriced mints only among kept holdings", () => {
    const markets = new Map<string, DexMarket>([
      [
        "kept",
        {
          mint: "kept",
          priceUsd: null,
          liquidityUsd: null,
          pairAddress: null,
          dexId: null,
          symbol: null,
          name: null,
          url: null,
          resolved: false,
        },
      ],
      [
        "dust",
        {
          mint: "dust",
          priceUsd: null,
          liquidityUsd: null,
          pairAddress: null,
          dexId: null,
          symbol: null,
          name: null,
          url: null,
          resolved: false,
        },
      ],
    ]);
    expect(countUnpricedKept([{ mint: "kept" }], markets)).toBe(1);
  });
});
