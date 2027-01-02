import { describe, expect, it } from "vitest";
import { MISSIONS } from "../src/data/missions";
import { normalizeCertificateData } from "../src/lib/certificate";
import { MISSION_COUNT } from "../src/types";

const FORBIDDEN = [/\$CCAT\b/i, /\bCCAT\b/i, /costco cat/i];

describe("mission catalog", () => {
  it("ships exactly 10 labeled fictional missions", () => {
    expect(MISSIONS).toHaveLength(MISSION_COUNT);
    expect(MISSIONS.map((mission) => mission.id)).toEqual([1, 2, 3, 4, 5, 6, 7, 8, 9, 10]);
  });

  it("gives every mission 3 or 4 choices and exactly one safe answer", () => {
    for (const mission of MISSIONS) {
      expect(mission.choices.length).toBeGreaterThanOrEqual(3);
      expect(mission.choices.length).toBeLessThanOrEqual(4);
      expect(mission.choices.filter((choice) => choice.correct)).toHaveLength(1);
      expect(mission.proRule.length).toBeGreaterThan(20);
      expect(mission.card.facts.length).toBeGreaterThanOrEqual(3);
    }
  });

  it("never uses Costco Cat or $CCAT as a scam or rug example", () => {
    const blob = JSON.stringify(MISSIONS);
    for (const pattern of FORBIDDEN) {
      expect(blob).not.toMatch(pattern);
    }
  });

  it("uses .example hosts in the lookalike-domain mission", () => {
    const mission = MISSIONS.find((item) => item.id === 8);
    const blob = JSON.stringify(mission);
    expect(blob).toContain("bulkswap.example");
    expect(blob).toContain("bu1kswap.example");
    expect(blob).not.toContain("bulkswap.app");
    expect(blob).not.toContain("bu1kswap.app");
    expect(mission?.prompt).toMatch(/bulkswap\.example/);
  });
});

describe("certificate data", () => {
  it("sanitizes the handle before it reaches the badge", () => {
    const data = normalizeCertificateData({
      handle: "<script>x</script>Legend",
      score: 10,
      total: 10,
      rank: "Rug-Proof Legend",
      completedOn: "December 23, 2026",
    });
    expect(data.handle).toBe("xLegend");
    expect(data.score).toBe(10);
  });
});
