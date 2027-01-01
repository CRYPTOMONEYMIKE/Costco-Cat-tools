import { describe, expect, it } from "vitest";
import { formatUtc } from "./format";

describe("UTC date formatting", () => {
  it("labels unlock times in UTC", () => {
    // 2027-02-01T02:00:06Z
    const formatted = formatUtc(1_801_447_206);
    expect(formatted).toContain("UTC");
    expect(formatted).toMatch(/Feb 1, 2027/);
    expect(formatted).toMatch(/2:00/);
  });
});

