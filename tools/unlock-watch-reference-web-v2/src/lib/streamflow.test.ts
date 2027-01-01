import { describe, expect, it } from "vitest";
import {
  streamflowNextUnlock,
  streamflowUnlockedAt,
} from "./streamflow";
import type { StreamflowSchedule } from "./types";

function schedule(
  partial: Partial<StreamflowSchedule> = {},
): StreamflowSchedule {
  return {
    mint: "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN",
    recipient: "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN",
    escrowTokens: "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN",
    start: 1_000,
    end: 2_000,
    cliff: 0,
    cliffAmount: 100n,
    period: 100,
    amountPerPeriod: 50n,
    depositedAmount: 1_000n,
    withdrawnAmount: 0n,
    canceledAt: 0,
    closed: false,
    cancelableBySender: false,
    cancelableByRecipient: false,
    ...partial,
  };
}

describe("Streamflow schedule math", () => {
  it("returns 0 when cliff is 0 and now is before start", () => {
    const stream = schedule({ cliff: 0, cliffAmount: 100n, start: 1_000 });
    expect(streamflowUnlockedAt(stream, 999)).toBe(0n);
    expect(streamflowNextUnlock(stream, 999)?.timestamp).toBe(1_000);
  });

  it("counts periods from the cliff when the cliff is after start", () => {
    const stream = schedule({
      start: 1_000,
      cliff: 1_300,
      cliffAmount: 100n,
      period: 100,
      amountPerPeriod: 50n,
    });

    // At the cliff, no post-cliff period has finished yet.
    expect(streamflowUnlockedAt(stream, 1_300)).toBe(100n);
    // 150 seconds after the cliff is one whole period from the cliff, not three from start.
    expect(streamflowUnlockedAt(stream, 1_450)).toBe(150n);
    expect(streamflowNextUnlock(stream, 1_300)).toEqual({
      timestamp: 1_400,
      amountRaw: 50n,
      kind: "stream",
    });
  });

  it("still counts periods from start when the cliff is not after start", () => {
    const stream = schedule({
      start: 1_000,
      cliff: 1_000,
      cliffAmount: 0n,
      period: 100,
      amountPerPeriod: 25n,
    });
    expect(streamflowUnlockedAt(stream, 1_250)).toBe(50n);
  });
});

