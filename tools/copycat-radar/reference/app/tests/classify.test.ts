import { describe, expect, it } from "vitest";
import { classifyQuery, isSolanaMint } from "../src/lib/classify";
import { looksLikeSecretPaste } from "../src/lib/secrets";

describe("search classification", () => {
  it("treats blank input as empty", () => {
    expect(classifyQuery("   ").kind).toBe("empty");
  });

  it("classifies a Solana mint paste", () => {
    const mint = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263";
    const result = classifyQuery(`  ${mint}  `);
    expect(result.kind).toBe("mint");
    expect(result.normalized).toBe(mint);
    expect(isSolanaMint(mint)).toBe(true);
  });

  it("classifies tickers and strips the dollar sign", () => {
    expect(classifyQuery("$BONK")).toMatchObject({ kind: "ticker", normalized: "BONK", display: "$BONK" });
    expect(classifyQuery("usdc")).toMatchObject({ kind: "ticker", normalized: "USDC" });
    expect(classifyQuery("Fake Cat")).toMatchObject({ kind: "ticker", normalized: "FAKE CAT" });
  });

  it("does not treat short tickers as mints", () => {
    expect(classifyQuery("BONK").kind).toBe("ticker");
    expect(isSolanaMint("BONK")).toBe(false);
  });

  it("rejects mint-shaped strings that use invalid base58 characters", () => {
    expect(isSolanaMint("DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB26O")).toBe(false);
    expect(classifyQuery("DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB26O").kind).toBe("invalid");
    expect(classifyQuery("DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB26I").kind).toBe("invalid");
    expect(classifyQuery("DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB26l").kind).toBe("invalid");
    expect(classifyQuery("DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB260").kind).toBe("invalid");
  });

  it("stops seed phrases and private keys without keeping the paste", () => {
    const phrase = "abandon ability able about above absent absorb abstract absurd abuse access accident";
    const blocked = classifyQuery(phrase);
    expect(blocked.kind).toBe("blocked");
    expect(blocked.raw).toBe("");
    expect(blocked.normalized).toBe("");
    expect(looksLikeSecretPaste(phrase)).toBe(true);
    expect(classifyQuery("5HueCGU8rMjxEXxiPuD5BDku4MkFqeZyd4dZ1jvhTVqvbTLvyTJ").kind).toBe("blocked");
    expect(classifyQuery("private key 123").kind).toBe("blocked");
  });
});
