import { describe, expect, it } from "vitest";
import { checkReclaimUrl } from "../lib/phishing";

describe("fake-incinerator URL checker", () => {
  it("flags a lookalike claim domain", () => {
    const result = checkReclaimUrl("https://sol-incinerator-claim.xyz/reclaim");
    expect(result.verdict).toBe("STOP");
    expect(result.reasons.join(" ")).toMatch(/incinerator|claim-rent|\.xyz/i);
  });

  it("flags punycode hosts", () => {
    const result = checkReclaimUrl("https://xn--sl-incinerator-vzl.com");
    expect(result.verdict).toBe("STOP");
    expect(result.reasons.some((reason) => /punycode/i.test(reason))).toBe(true);
  });

  it("flags homoglyph hosts", () => {
    const result = checkReclaimUrl("https://sоl-incinerator.com");
    expect(result.verdict).toBe("STOP");
    expect(result.reasons.some((reason) => /lookalike/i.test(reason))).toBe(true);
  });

  it("flags a fake claim-rent subdomain", () => {
    const result = checkReclaimUrl("https://claim-rent.example-wallet.xyz");
    expect(result.verdict).toBe("STOP");
  });

  it("treats an official wallet site as official", () => {
    const result = checkReclaimUrl("https://phantom.app");
    expect(result.verdict).toBe("OFFICIAL");
  });

  it("treats the exact Sol Incinerator host as caution, not a lookalike", () => {
    const result = checkReclaimUrl("https://sol-incinerator.com");
    expect(result.verdict).toBe("CAUTION");
    expect(result.headline).toMatch(/sol-incinerator\.com|Sol Incinerator/i);
  });

  it("rejects javascript URLs", () => {
    const result = checkReclaimUrl("javascript:alert(1)");
    expect(result.verdict).toBe("STOP");
  });
});
