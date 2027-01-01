import { describe, expect, it } from "vitest";
import { formatShareText } from "../src/lib/share";

describe("share text formatting", () => {
  it("builds a clean X / Telegram summary", () => {
    const text = formatShareText({
      handle: "Dock Scout",
      score: 9,
      total: 10,
    });

    expect(text).toBe(
      [
        "Costco Cat Certified Rug-Proof",
        "Scout: Dock Scout",
        "Score: 9/10",
        "Rank: Rug-Proof Legend",
        "EDUCATIONAL SIMULATION",
        "NFA · Research aid only",
        "costcocat.com",
      ].join("\n"),
    );
  });

  it("sanitizes the handle and derives the rank from the score", () => {
    const text = formatShareText({
      handle: "<b>Hi</b>",
      score: 4,
    });
    expect(text).toContain("Scout: Hi");
    expect(text).toContain("Rank: Needs More Drills");
    expect(text).not.toContain("<b>");
  });

  it("uses the default handle when the input is blank", () => {
    const text = formatShareText({ handle: "   ", score: 7 });
    expect(text).toContain("Scout: Costco Cat Scout");
    expect(text).toContain("Rank: Sharp Scout");
  });
});
