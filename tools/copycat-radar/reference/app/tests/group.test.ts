import { describe, expect, it } from "vitest";
import { buildSerialRuggerDemo } from "../src/lib/demo";
import { groupByCreator, serialCreatorGroups } from "../src/lib/group";
import type { TokenSnapshot } from "../src/types";

function token(mint: string, symbol: string, creator: string | null, danger = false): TokenSnapshot {
  return {
    mint,
    symbol,
    name: symbol,
    liquidityUsd: 1000,
    volume24h: 10,
    pairCreatedAt: Date.now(),
    pairCount: 1,
    hasSocials: false,
    hasWebsite: false,
    dexUrl: null,
    rugError: null,
    rug: creator
      ? {
          mint,
          creator,
          score: 10,
          scoreNormalised: 40,
          risks: [],
          mintAuthorityActive: false,
          freezeAuthorityActive: false,
          mutableMetadata: false,
          jupVerified: false,
          name: symbol,
          symbol,
          totalMarketLiquidity: 1000,
          copycatFlag: false,
          insiderFlag: danger,
          dangerFlag: danger,
        }
      : null,
  };
}

describe("serial-creator grouping", () => {
  it("groups tokens that share a creator wallet", () => {
    const groups = groupByCreator([
      token("Mint1", "FAKECAT", "CreatorA", true),
      token("Mint2", "FAKECAT2", "CreatorA", true),
      token("Mint3", "OTHER", "CreatorB"),
      token("Mint4", "NONE", null),
    ]);
    const serial = serialCreatorGroups([
      token("Mint1", "FAKECAT", "CreatorA", true),
      token("Mint2", "FAKECAT2", "CreatorA", true),
      token("Mint3", "OTHER", "CreatorB"),
    ]);
    expect(groups.find((group) => group.creator === "CreatorA")?.mints).toEqual(["Mint1", "Mint2"]);
    expect(serial).toHaveLength(1);
    expect(serial[0]?.serial).toBe(true);
    expect(serial[0]?.danger).toBe(true);
  });

  it("keeps the fictional demo on a shared creator without live lookups", () => {
    const demo = buildSerialRuggerDemo();
    expect(demo.fictional).toBe(true);
    expect(demo.cloneCount).toBeGreaterThan(0);
    expect(demo.creatorGroups.some((group) => group.serial)).toBe(true);
    expect(demo.plainEnglish.toLowerCase()).toContain("made-up");
    expect(JSON.stringify(demo)).not.toMatch(/CCAT|Costco Cat/i);
  });
});
