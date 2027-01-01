import { describe, expect, it } from "vitest";
import { UNCHECKED_MESSAGE } from "../src/lib/constants";
import { estimateMevLoss } from "../src/lib/lossEstimate";
import {
  checkVictimAgainstBlock,
  findSandwichInBlock,
} from "../src/lib/sandwichDetector";
import {
  makeArbNoiseBlock,
  makeCleanBlock,
  makeIncompleteBlock,
  makeOutOfOrderBlock,
  makeSandwichBlock,
  SIG_CLEAN,
  SIG_VICTIM,
} from "../src/data/fixtures";

describe("strict sandwich detector", () => {
  it("flags a same-block sandwich using transaction indices, not timestamps", () => {
    const result = findSandwichInBlock(makeSandwichBlock(), SIG_VICTIM, 150);
    expect(result.status).toBe("sandwiched");
    expect(result.hit).not.toBeNull();
    expect(result.hit?.frontRunIndex).toBe(491);
    expect(result.hit?.victimIndex).toBe(495);
    expect(result.hit?.backRunIndex).toBe(647);
    expect(result.hit!.frontRunIndex < result.hit!.victimIndex).toBe(true);
    expect(result.hit!.victimIndex < result.hit!.backRunIndex).toBe(true);
    expect(result.hit?.botProfitSol).toBeGreaterThan(0.1);
    expect(result.hit?.botProfitSol).toBeLessThan(0.11);
  });

  it("does not flag a clean swap", () => {
    const result = findSandwichInBlock(makeCleanBlock(), SIG_CLEAN, 150);
    expect(result.status).toBe("clean");
    expect(result.hit).toBeNull();
  });

  it("rejects arbitrage bots and unrelated USDC routing", () => {
    const result = findSandwichInBlock(makeArbNoiseBlock(), SIG_VICTIM, 150);
    expect(result.status).toBe("clean");
    expect(result.hit).toBeNull();
  });

  it("rejects out-of-order legs that do not wrap the victim", () => {
    const result = findSandwichInBlock(makeOutOfOrderBlock(), SIG_VICTIM, 150);
    expect(result.status).toBe("clean");
    expect(result.hit).toBeNull();
  });

  it("returns couldn't check when the block is missing or incomplete", () => {
    const missing = checkVictimAgainstBlock({
      block: null,
      slot: 1,
      victimSignature: SIG_VICTIM,
      fetchFailed: true,
    });
    expect(missing.status).toBe("unchecked");
    expect(missing.message).toBe(UNCHECKED_MESSAGE);

    const incomplete = findSandwichInBlock(makeIncompleteBlock(), SIG_VICTIM);
    expect(incomplete.status).toBe("unchecked");
    expect(incomplete.message).toBe(UNCHECKED_MESSAGE);
  });

  it("labels loss math as an estimate", () => {
    const estimate = estimateMevLoss({ botProfitSol: 0.103, solUsdPrice: 150 });
    expect(estimate.label).toBe("Estimated MEV loss");
    expect(estimate.estimatedSol).toBeCloseTo(0.103, 6);
    expect(estimate.estimatedUsd).toBeCloseTo(15.45, 6);
    expect(estimate.note.toLowerCase()).toContain("estimate");
  });
});

