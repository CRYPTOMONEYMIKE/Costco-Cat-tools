import { describe, expect, it } from "vitest";
import { detectInput, looksLikeUrl } from "../src/lib/detect";
import { DEMO_EVM_WALLET, DEMO_PHISHING_URL, DEMO_SOLANA_MINT } from "../src/lib/demos";

describe("input auto-detection", () => {
  it("detects a fictional Solana mint", () => {
    const detected = detectInput(DEMO_SOLANA_MINT);
    expect(detected.kind).toBe("solana");
    expect(detected.tool).toBe("rug-check");
  });

  it("detects a fictional EVM wallet", () => {
    const detected = detectInput(DEMO_EVM_WALLET);
    expect(detected.kind).toBe("evm");
    expect(detected.tool).toBe("wallet");
  });

  it("detects a crypto URL and a bare domain", () => {
    expect(detectInput(DEMO_PHISHING_URL).kind).toBe("url");
    expect(detectInput("claim.moonwhisker.example/airdrop").kind).toBe("url");
    expect(looksLikeUrl("https://jup.ag")).toBe(true);
  });

  it("detects $TICKER and bare ticker keywords", () => {
    expect(detectInput("$MOONPAW").kind).toBe("ticker");
    expect(detectInput("MOONPAW").tool).toBe("copycat");
    expect(detectInput("$CCAT").normalized).toBe("CCAT");
  });

  it("does not treat secrets as routable inputs", () => {
    const detected = detectInput(
      "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about",
    );
    expect(detected.kind).toBe("secret");
    expect(detected.tool).toBeNull();
  });
});
