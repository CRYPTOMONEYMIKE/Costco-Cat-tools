import { describe, expect, it } from "vitest";
import { allTriagePlans, getTriagePlan, progressLabel, progressPercent } from "../src/triage";
import { CHAINS, INCIDENTS } from "../src/types";

describe("triage matrix", () => {
  it("covers every chain and incident with 5–7 ordered steps", () => {
    const plans = allTriagePlans();
    expect(plans).toHaveLength(CHAINS.length * INCIDENTS.length);
    for (const plan of plans) {
      expect(plan.steps.length).toBeGreaterThanOrEqual(5);
      expect(plan.steps.length).toBeLessThanOrEqual(7);
      const ids = plan.steps.map((step) => step.id);
      expect(new Set(ids).size).toBe(ids.length);
      expect(plan.headline.length).toBeGreaterThan(8);
    }
  });

  it("sends EVM users to revoke.cash and Solana users to wallet connected-apps revoke", () => {
    for (const chain of ["ethereum", "base"] as const) {
      const signed = getTriagePlan(chain, "signed");
      const hrefs = signed.steps.flatMap((step) => step.links?.map((link) => link.href) ?? []);
      expect(hrefs).toContain("https://revoke.cash");
    }
    const sol = getTriagePlan("solana", "clicked");
    const text = sol.steps.map((step) => `${step.title} ${step.detail}`).join(" ");
    expect(text).toMatch(/Phantom|Solflare/);
    expect(text).toMatch(/Connected Apps|delegate/i);
  });

  it("puts rescue-first priority on an active drain and never-reuse on seed exposure", () => {
    const drain = getTriagePlan("solana", "draining");
    expect(drain.steps[1]?.title.toLowerCase()).toMatch(/brand-new wallet/);
    const seed = getTriagePlan("base", "seed");
    const blob = seed.steps.map((step) => step.detail).join(" ");
    expect(blob).toMatch(/NEVER reuse/);
    expect(blob).toMatch(/clean device/);
  });

  it("formats checklist progress", () => {
    expect(progressLabel(2, 6)).toBe("Completed 2 of 6");
    expect(progressPercent(3, 6)).toBe(50);
    expect(progressPercent(0, 0)).toBe(0);
  });
});
