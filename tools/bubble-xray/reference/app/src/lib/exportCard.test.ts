import { describe, expect, it } from "vitest";
import { wrapLines } from "./exportCard";

const measure = (value: string) => value.length;

describe("PNG verdict wrapping", () => {
  it("keeps accumulating words on the final line up to maxWidth", () => {
    const lines = wrapLines("alpha beta gamma delta epsilon zeta eta", 12, 2, measure);
    expect(lines).toHaveLength(2);
    expect(lines[0]).toBe("alpha beta");
    expect(lines[1]?.startsWith("gamma delta")).toBe(true);
    expect((lines[1] ?? "").replace("…", "").trim().split(/\s+/).length).toBeGreaterThan(1);
    expect(measure(lines[1] ?? "")).toBeLessThanOrEqual(12);
  });

  it("adds an ellipsis only when the final line cannot hold the remaining text", () => {
    const fitted = wrapLines("short line fits", 40, 2, measure);
    expect(fitted).toEqual(["short line fits"]);
    expect(fitted.join(" ")).not.toContain("…");

    const clipped = wrapLines("alpha beta gamma delta epsilon zeta eta theta", 12, 2, measure);
    expect(clipped[1]).toContain("…");
    expect(measure(clipped[1] ?? "")).toBeLessThanOrEqual(16);
  });
});
