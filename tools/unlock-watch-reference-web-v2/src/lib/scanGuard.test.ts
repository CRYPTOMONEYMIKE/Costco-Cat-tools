import { describe, expect, it } from "vitest";
import { shouldApplyScanProgress } from "./scanGuard";

describe("scan progress guard", () => {
  it("ignores progress from an older or aborted scan", () => {
    const first = new AbortController();
    const second = new AbortController();
    expect(shouldApplyScanProgress(second, first)).toBe(false);
    first.abort();
    expect(shouldApplyScanProgress(first, first)).toBe(false);
    expect(shouldApplyScanProgress(second, second)).toBe(true);
  });
});

