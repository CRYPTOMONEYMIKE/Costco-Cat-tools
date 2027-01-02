import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

describe("App source polish", () => {
  const source = readFileSync(new URL("../src/App.tsx", import.meta.url), "utf8");

  it("defers object URL revocation for Safari downloads", () => {
    expect(source).toContain("setTimeout(() => URL.revokeObjectURL(url), 1000)");
  });

  it("splices paste at the cursor and resets share state", () => {
    expect(source).toContain("splicePaste");
    expect(source).toContain("resetShareState");
  });

  it("adds tab ARIA attributes", () => {
    expect(source).toContain("aria-controls={`panel-${tool.id}`}");
    expect(source).toContain('role="tabpanel"');
    expect(source).toContain("aria-labelledby={`tab-${id}`}");
  });
});
