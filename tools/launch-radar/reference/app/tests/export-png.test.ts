import { describe, expect, it } from "vitest";
import { REVOKE_OBJECT_URL_DELAY_MS } from "../src/lib/exportPng";
import { formatReceiptTimestamp } from "../src/lib/format";

describe("PNG receipt timestamp and download cleanup", () => {
  it("formats the receipt stamp as Scanned YYYY-MM-DD HH:MM UTC", () => {
    expect(formatReceiptTimestamp("2026-12-23T06:00:00.000Z")).toBe(
      "Scanned 2026-12-23 06:00 UTC",
    );
    expect(formatReceiptTimestamp("2026-01-02T23:09:59.000Z")).toBe(
      "Scanned 2026-01-02 23:09 UTC",
    );
    expect(formatReceiptTimestamp("not-a-date")).toBe("Scanned unknown UTC");
  });

  it("defers blob URL revocation by 5000ms for Safari and iOS", () => {
    expect(REVOKE_OBJECT_URL_DELAY_MS).toBe(5000);
  });
});
