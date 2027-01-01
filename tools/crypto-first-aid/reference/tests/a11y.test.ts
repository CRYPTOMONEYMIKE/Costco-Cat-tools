import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { checklistAriaLabel } from "../src/a11y";
import { allTriagePlans } from "../src/triage";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");

describe("checklist accessible names", () => {
  it("gives every step a unique aria-label", () => {
    for (const plan of allTriagePlans()) {
      const labels = plan.steps.map((step, index) => checklistAriaLabel(index, step.title));
      expect(new Set(labels).size).toBe(labels.length);
      for (const [index, label] of labels.entries()) {
        expect(label).toBe(`Mark step ${index + 1} done: ${plan.steps[index]?.title}`);
      }
    }
  });

  it("wires those labels and the synchronous paste guard in the UI source", () => {
    const main = readFileSync(join(ROOT, "src/main.ts"), "utf8");
    const html = readFileSync(join(ROOT, "index.html"), "utf8");
    expect(main).toContain("checklistAriaLabel(index, step.title)");
    expect(main).toContain('clipboardData?.getData("text")');
    expect(main).toContain("event.preventDefault()");
    expect(main).toContain('role = "radio"');
    expect(html).toContain('role="radiogroup"');
    expect(html).not.toContain('maxlength="88"');
    expect(html).not.toContain('maxlength="90"');
  });
});
