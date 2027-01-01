import { describe, expect, it } from "vitest";
import { JUP_MINT, USDC_MINT, USDT_MINT, WRAPPED_SOL_MINT } from "../src/lib/constants";
import { chunkMints, mapDexScreenerBatch } from "../src/lib/dexscreener";
import { classifyHolding } from "../src/lib/risk";
import { mapRugcheckReport, normalizeAuthority, readLpLockedPct } from "../src/lib/rugcheck";
import { assembleScanResult } from "../src/lib/score";
import type { DexMarket, ScoredToken, TokenHoldingInput } from "../src/lib/types";

const USDC_LIVE_REPORT = {
  mint: USDC_MINT,
  tokenProgram: "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
  mintAuthority: {
    lamports: 55633622,
    owner: "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
    data: ["AgQB...", "base64"],
    executable: false,
  },
  freezeAuthority: {
    lamports: 16361680,
    owner: "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
    data: ["AgQB...", "base64"],
    executable: false,
  },
  token: {
    mintAuthority: "BJE5MMbqXjVwjAF7oxwPYXnTXDyspzZyt4vwenNw5ruG",
    freezeAuthority: "7dGbd2QZcCKcTndnHcTL8q7SMVXAkp688NTQYwrRCrar",
  },
  markets: [],
  risks: [],
  rugged: false,
  score_normalised: 1,
  totalMarketLiquidity: 22_000_000,
};

const USDT_LIVE_REPORT = {
  ...USDC_LIVE_REPORT,
  mint: USDT_MINT,
  token: {
    mintAuthority: "Q6XprfkF8RQQKoQVG33xT88H7wi8Uk1B1CC7YAs69Gi",
    freezeAuthority: "Q6XprfkF8RQQKoQVG33xT88H7wi8Uk1B1CC7YAs69Gi",
  },
};

function holding(mint: string, symbol: string, program: TokenHoldingInput["program"] = "spl"): TokenHoldingInput {
  return { mint, symbol, name: symbol, amount: 100, decimals: 6, program };
}

function market(mint: string, priceUsd: number, liquidityUsd: number): DexMarket {
  return {
    mint,
    priceUsd,
    liquidityUsd,
    pairAddress: "pair",
    dexId: "orca",
    symbol: mint.slice(0, 4),
    name: mint.slice(0, 4),
    url: null,
    resolved: true,
  };
}

function scored(partial: Partial<ScoredToken> & Pick<ScoredToken, "mint" | "bucket" | "valueUsd">): ScoredToken {
  return {
    symbol: partial.symbol ?? partial.mint,
    name: partial.name ?? partial.mint,
    amount: 1,
    decimals: 6,
    program: "spl",
    simulated: false,
    priceUsd: partial.valueUsd,
    liquidityUsd: 1_000_000,
    lpLockedPct: 100,
    flags: [],
    reasons: [],
    pairUrl: null,
    rugcheckAvailable: true,
    ...partial,
  };
}

describe("B1 live RugCheck authority parsing", () => {
  it("does not treat object or system-program authorities as active", () => {
    expect(normalizeAuthority(USDC_LIVE_REPORT.mintAuthority)).toBeNull();
    expect(normalizeAuthority("11111111111111111111111111111111")).toBeNull();
    expect(normalizeAuthority(null)).toBeNull();
    const inactive = mapRugcheckReport("MintInactive", {
      mintAuthority: { lamports: 1, owner: "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA" },
      freezeAuthority: "11111111111111111111111111111111",
      token: { mintAuthority: null, freezeAuthority: null },
      risks: [],
    });
    expect(inactive.mintAuthority).toBeNull();
    expect(inactive.freezeAuthority).toBeNull();
  });

  it("does not flag regulated USDC/USDT as High-Risk and scores a clean blue-chip book 9/A", () => {
    const usdc = classifyHolding({
      holding: holding(USDC_MINT, "USDC"),
      market: market(USDC_MINT, 1, 22_000_000),
      rug: mapRugcheckReport(USDC_MINT, USDC_LIVE_REPORT),
    });
    const usdt = classifyHolding({
      holding: holding(USDT_MINT, "USDT"),
      market: market(USDT_MINT, 1, 9_000_000),
      rug: mapRugcheckReport(USDT_MINT, USDT_LIVE_REPORT),
    });
    expect(usdc.flags.some((flag) => flag.id === "mintAuthority" || flag.id === "freezeAuthority")).toBe(false);
    expect(usdt.bucket).toBe("safe");
    expect(usdc.bucket).toBe("safe");

    const result = assembleScanResult({
      source: "live",
      wallet: "CleanWallet1111111111111111111111111111111",
      presetId: null,
      presetName: null,
      tokens: [
        scored({ mint: WRAPPED_SOL_MINT, symbol: "SOL", bucket: "safe", valueUsd: 4700, program: "native" }),
        scored({ mint: USDC_MINT, symbol: "USDC", bucket: usdc.bucket, valueUsd: 2400, flags: usdc.flags }),
        scored({ mint: JUP_MINT, symbol: "JUP", bucket: "safe", valueUsd: 1300 }),
      ],
      stats: { accountsSeen: 3, scanned: 3, skippedDust: 0, skippedOverflow: 0 },
    });
    expect(result.livesLeft).toBe(9);
    expect(result.grade).toBe("A");
  });
});

describe("B2 DexScreener 30-pair batch cap", () => {
  it("chunks requests below the pair cap and does not mark omitted mints dead", () => {
    const mints = Array.from({ length: 16 }, (_, i) => `Mint${String(i).padStart(2, "0")}111111111111111111111111111`);
    expect(chunkMints(mints).every((chunk) => chunk.length <= 8)).toBe(true);

    const cappedPairs = Array.from({ length: 30 }, (_, i) => ({
      chainId: "solana",
      baseToken: { address: mints[0], symbol: "AAA" },
      priceUsd: "1.25",
      liquidity: { usd: 50_000 + i },
    }));
    const mapped = mapDexScreenerBatch(mints, { pairs: cappedPairs });
    expect(mapped.get(mints[0]!)?.priceUsd).toBe(1.25);
    expect(mapped.get(mints[5]!)?.resolved).toBe(false);
    expect(mapped.get(mints[5]!)?.liquidityUsd).toBeNull();

    const classified = classifyHolding({
      holding: holding(mints[5]!, "OMIT"),
      market: mapped.get(mints[5]!) ?? null,
      rug: mapRugcheckReport(mints[5]!, { risks: [], markets: [] }),
    });
    expect(classified.flags.some((flag) => flag.id === "dead")).toBe(false);
    expect(classified.flags.some((flag) => flag.id === "unpriced")).toBe(true);
    expect(classified.bucket).not.toBe("high");
  });
});

describe("B3 live RugCheck LP lock from markets", () => {
  it("reads markets[].lp.lpLockedPct when top-level lpLockedPct is absent", () => {
    const report = {
      mint: "MemeMint1111111111111111111111111111111",
      risks: [],
      markets: [
        {
          marketType: "raydium",
          lp: { lpLockedPct: 4.2, baseUSD: 1800, quoteUSD: 1700 },
        },
        {
          marketType: "orca",
          lp: { lpLockedPct: 100, baseUSD: 20, quoteUSD: 15 },
        },
      ],
    };
    expect(report).not.toHaveProperty("lpLockedPct");
    expect(readLpLockedPct(report)).toBe(4.2);
    const mapped = mapRugcheckReport(report.mint, report);
    expect(mapped.lpLockedPct).toBe(4.2);

    const classified = classifyHolding({
      holding: holding(report.mint, "MEME"),
      market: market(report.mint, 0.02, 3500),
      rug: mapped,
    });
    expect(classified.flags.some((flag) => flag.id === "unlockedLp")).toBe(true);
  });
});
