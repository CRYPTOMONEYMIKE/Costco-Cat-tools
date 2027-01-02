import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { formatScanTimestamp } from "../lib/card";

describe("PNG card timestamp", () => {
  it("includes a timezone on the scan timestamp", () => {
    const stamp = formatScanTimestamp(new Date("2026-12-23T05:24:00.000Z"));
    assert.match(stamp, /Scanned: 2026-12-23 05:24:00 UTC[+-]\d{2}:\d{2}/);
    assert.match(stamp, /\([^)]+\)/);
  });
});
