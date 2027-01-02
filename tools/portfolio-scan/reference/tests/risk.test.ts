import { describe, expect, it } from "vitest";
import { pickBestMarket, mapDexScreenerBatch } from "../src/lib/dexscreener";
import { classifyHolding } from "../src/lib/risk";
import { mapRugcheckReport, unavailableRugcheck } from "../src/lib/rugcheck";
import { TOKEN_2022_PROGRAM_ID, WRAPPED_SOL_MINT } from "../src/lib/constants";
import type { TokenHoldingInput } from "../src/lib/types";

const holding = (mint: string, program: TokenHoldingInput["program"] = "spl"): TokenHoldingInput => ({
  mint,
  symbol: "TKN",
  name: "Token",
  amount: 100,
  decimals: 6,
  program,
});

describe("DexScreener market matching", () => {
  it("matches baseToken.address case-sensitively and prefers deeper Solana LP", () => {
    const mint = "MintCaseSensitive111111111111111111111111";
    const market = pickBestMarket(mint, [
      {
        chainId: "solana",
        baseToken: { address: mint.toLowerCase(), symbol: "WRONG" },
        priceUsd: "9",
        liquidity: { usd: 999_999 },
      },
      {
        chainId: "ethereum",
        baseToken: { address: mint, symbol: "ETH" },
        priceUsd: "8",
        liquidity: { usd: 888_888 },
      },
      {
        chainId: "solana",
        dexId: "raydium",
        pairAddress: "pair-a",
        url: "https://dexscreener.com/solana/pair-a",
        baseToken: { address: mint, symbol: "GOOD", name: "Good Token" },
        priceUsd: "1.25",
        liquidity: { usd: 12_000 },
      },
      {
        chainId: "solana",
        baseToken: { address: mint, symbol: "GOOD" },
        priceUsd: "1.20",
        liquidity: { usd: 4_000 },
      },
    ]);
    expect(market.symbol).toBe("GOOD");
    expect(market.priceUsd).toBe(1.25);
    expect(market.liquidityUsd).toBe(12_000);
  });

  it("maps a batch payload onto every requested mint", () => {
    const mapped = mapDexScreenerBatch(["Aaa", "Bbb"], {
      pairs: [
        {
          chainId: "solana",
          baseToken: { address: "Aaa", symbol: "AAA" },
          priceUsd: "2",
          liquidity: { usd: 5000 },
        },
      ],
    });
    expect(mapped.get("Aaa")?.priceUsd).toBe(2);
    expect(mapped.get("Bbb")?.priceUsd).toBeNull();
    expect(mapped.get("Bbb")?.resolved).toBe(false);
  });
});

describe("RugCheck and DexScreener risk flag mapping", () => {
  it("maps mint authority, freeze authority, unlocked LP, and insider concentration", () => {
    const rug = mapRugcheckReport("Mint111", {
      mintAuthority: "AuthMint",
      freezeAuthority: "AuthFreeze",
      lpLockedPct: 4,
      rugged: false,
      topHolders: [{ pct: 55 }, { pct: 20 }, { pct: 10 }],
      risks: [{ name: "Low Liquidity", level: "warn", description: "thin book" }],
      totalMarketLiquidity: 3000,
    });
    const classified = classifyHolding({
      holding: holding("Mint111"),
      market: {
        mint: "Mint111",
        priceUsd: 0.2,
        liquidityUsd: 3000,
        pairAddress: "p",
        dexId: "raydium",
        symbol: "TKN",
        name: "Token",
        url: null,
      },
      rug,
    });
    const ids = classified.flags.map((flag) => flag.id);
    expect(ids).toEqual(expect.arrayContaining(["mintAuthority", "freezeAuthority", "unlockedLp", "thinLp", "insiderConcentration"]));
    expect(classified.bucket).toBe("high");
  });

  it("maps Token-2022 transfer fee, permanent delegate, and transfer hook", () => {
    const rug = mapRugcheckReport("T22", {
      tokenProgram: TOKEN_2022_PROGRAM_ID,
      transferFee: { feeBps: 800 },
      token_extensions: {
        permanentDelegate: { delegate: "Deleg111" },
        transferHook: { programId: "Hook111" },
      },
      lpLockedPct: 90,
      risks: [],
    });
    const classified = classifyHolding({
      holding: holding("T22", "token2022"),
      market: {
        mint: "T22",
        priceUsd: 1,
        liquidityUsd: 80_000,
        pairAddress: "p",
        dexId: "orca",
        symbol: "T22",
        name: "Token 2022",
        url: null,
      },
      rug,
    });
    const ids = classified.flags.map((flag) => flag.id);
    expect(ids).toEqual(expect.arrayContaining(["token2022", "transferFee", "permanentDelegate", "transferHook"]));
    expect(classified.bucket).toBe("high");
  });

  it("flags dead / rugged tokens and keeps established SOL safe", () => {
    const dead = classifyHolding({
      holding: holding("DeadMint"),
      market: {
        mint: "DeadMint",
        priceUsd: 0,
        liquidityUsd: 12,
        pairAddress: null,
        dexId: null,
        symbol: "DEAD",
        name: "Dead",
        url: null,
      },
      rug: mapRugcheckReport("DeadMint", { rugged: true, lpLockedPct: 0, risks: [] }),
    });
    expect(dead.flags.map((flag) => flag.id)).toEqual(expect.arrayContaining(["dead", "rugged"]));
    expect(dead.bucket).toBe("high");

    const sol = classifyHolding({
      holding: { ...holding(WRAPPED_SOL_MINT, "native"), symbol: "SOL", name: "Solana" },
      market: {
        mint: WRAPPED_SOL_MINT,
        priceUsd: 148,
        liquidityUsd: 10_000_000,
        pairAddress: "sol",
        dexId: "orca",
        symbol: "SOL",
        name: "Wrapped SOL",
        url: null,
      },
      rug: mapRugcheckReport(WRAPPED_SOL_MINT, { lpLockedPct: 0, risks: [], mintAuthority: null, freezeAuthority: null }),
    });
    expect(sol.bucket).toBe("safe");
  });

  it("emits an honest unavailable badge source when RugCheck fails", () => {
    const classified = classifyHolding({
      holding: holding("UnknownMint"),
      market: {
        mint: "UnknownMint",
        priceUsd: 1,
        liquidityUsd: 50_000,
        pairAddress: "p",
        dexId: "raydium",
        symbol: "UNK",
        name: "Unknown",
        url: null,
      },
      rug: unavailableRugcheck("UnknownMint"),
    });
    expect(classified.flags.some((flag) => flag.id === "rugcheckUnavailable")).toBe(true);
  });
});
