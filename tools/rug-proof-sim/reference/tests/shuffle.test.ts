import { describe, expect, it } from "vitest";
import { DEFAULT_CORRECT_SLOTS, MISSIONS } from "../src/data/missions";
import {
  correctChoiceIndex,
  createSeededRng,
  placeCorrectChoice,
  shuffleChoices,
  shuffleMissionChoices,
} from "../src/lib/shuffle";

describe("default correct slots", () => {
  it("varies the catalog correct answer across positions 1 through 4", () => {
    const slots = MISSIONS.map((mission) => correctChoiceIndex(mission));
    expect(slots).toEqual([...DEFAULT_CORRECT_SLOTS]);
    expect(new Set(slots)).toEqual(new Set([0, 1, 2, 3]));
    expect(slots.every((slot) => slot === 0)).toBe(false);
  });

  it("places a correct choice into the requested slot", () => {
    const placed = placeCorrectChoice(MISSIONS[0].choices, 3);
    expect(placed[3]?.correct).toBe(true);
    expect(placed.filter((choice) => choice.correct)).toHaveLength(1);
  });
});

describe("choice shuffling", () => {
  it("keeps the same choices and exactly one correct answer", () => {
    const shuffled = shuffleMissionChoices(MISSIONS, createSeededRng(42));
    for (const [index, mission] of shuffled.entries()) {
      const originalIds = MISSIONS[index].choices.map((choice) => choice.id).sort();
      const shuffledIds = mission.choices.map((choice) => choice.id).sort();
      expect(shuffledIds).toEqual(originalIds);
      expect(mission.choices.filter((choice) => choice.correct)).toHaveLength(1);
    }
  });

  it("is deterministic for a seed and can move the correct answer off slot 1", () => {
    const first = shuffleMissionChoices(MISSIONS, createSeededRng(7)).map(correctChoiceIndex);
    const second = shuffleMissionChoices(MISSIONS, createSeededRng(7)).map(correctChoiceIndex);
    expect(first).toEqual(second);
    expect(first.some((slot) => slot !== 0)).toBe(true);
  });

  it("does not leave every mission with the correct answer first across several seeds", () => {
    const firstSlots = new Set<number>();
    for (let seed = 1; seed <= 24; seed += 1) {
      const shuffled = shuffleMissionChoices(MISSIONS, createSeededRng(seed));
      for (const mission of shuffled) {
        firstSlots.add(correctChoiceIndex(mission));
      }
    }
    expect(firstSlots.has(0)).toBe(true);
    expect(firstSlots.size).toBeGreaterThan(1);
  });

  it("shuffles a plain list without dropping items", () => {
    const shuffled = shuffleChoices(["a", "b", "c", "d"], createSeededRng(99));
    expect(shuffled.slice().sort()).toEqual(["a", "b", "c", "d"]);
  });
});
