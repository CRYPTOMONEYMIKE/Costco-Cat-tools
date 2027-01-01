import { describe, expect, it } from "vitest";
import { formatUsd } from "./format";

describe("formatUsd", () => {
  it("avoids scientific notation for micro-cap prices", () => {
    const formatted = formatUsd(0.00000042, 6);
    expect(formatted).not.toMatch(/e/i);
    expect(formatted.startsWith("$0.00000042")).toBe(true);
  });

  it("keeps ordinary dollar amounts readable", () => {
    expect(formatUsd(0)).toBe("$0");
    expect(formatUsd(12.5)).toBe("$12.50");
    expect(formatUsd(2500)).toBe("$2.50K");
  });
});
