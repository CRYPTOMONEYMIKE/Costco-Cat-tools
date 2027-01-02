import { describe, expect, it } from "vitest";
import { loadScenario, SCENARIOS } from "../src/lib/scenarios";

describe("built-in scenario verdicts", () => {
  it("ships four scenarios", () => {
    expect(SCENARIOS).toHaveLength(4);
  });

  it("marks the fake airdrop claim as STOP", () => {
    const { analysis } = loadScenario("fake-airdrop");
    expect(analysis.verdict).toBe("stop");
    expect(analysis.instructions.some((ix) => ix.kind === "memo")).toBe(true);
    expect(analysis.instructions.some((ix) => ix.kind === "system.transfer")).toBe(true);
    expect(analysis.instructions.some((ix) => ix.kind === "token.setAuthority")).toBe(true);
    expect(analysis.kidSummary.toLowerCase()).toContain("do not sign");
  });

  it("marks Assign + AuthorizeNonce as STOP", () => {
    const { analysis } = loadScenario("wallet-takeover");
    expect(analysis.verdict).toBe("stop");
    expect(analysis.flags.some((flag) => flag.id.startsWith("assign"))).toBe(true);
    expect(analysis.flags.some((flag) => flag.id.startsWith("nonce"))).toBe(true);
  });

  it("marks unlimited ApproveChecked as CAUTION", () => {
    const { analysis } = loadScenario("unlimited-delegate");
    expect(analysis.verdict).toBe("caution");
    expect(analysis.instructions[0].fields.unlimited).toBe("yes");
  });

  it("marks the clean Jupiter swap as LOOKS STANDARD", () => {
    const { analysis } = loadScenario("clean-jupiter");
    expect(analysis.verdict).toBe("standard");
    expect(analysis.instructions.some((ix) => ix.kind === "jupiter.swap")).toBe(true);
    expect(analysis.verdictTitle).toContain("LOOKS STANDARD");
  });
});
