import type { Mission, MissionChoice } from "../types";

export type Rng = () => number;

export function createSeededRng(seed: number): Rng {
  let state = seed >>> 0;
  return () => {
    state += 0x6d2b79f5;
    let next = Math.imul(state ^ (state >>> 15), 1 | state);
    next ^= next + Math.imul(next ^ (next >>> 7), 61 | next);
    return ((next ^ (next >>> 14)) >>> 0) / 4294967296;
  };
}

export function shuffleChoices<T>(items: readonly T[], rng: Rng = Math.random): T[] {
  const next = [...items];
  for (let index = next.length - 1; index > 0; index -= 1) {
    const swapWith = Math.floor(rng() * (index + 1));
    const current = next[index];
    next[index] = next[swapWith] as T;
    next[swapWith] = current as T;
  }
  return next;
}

export function placeCorrectChoice(choices: readonly MissionChoice[], slot: number): MissionChoice[] {
  const correctIndex = choices.findIndex((choice) => choice.correct);
  if (correctIndex < 0) return [...choices];
  const next = [...choices];
  const [correct] = next.splice(correctIndex, 1);
  const target = Math.max(0, Math.min(slot, next.length));
  next.splice(target, 0, correct as MissionChoice);
  return next;
}

export function withDefaultCorrectSlots(
  missions: readonly Mission[],
  slots: readonly number[],
): Mission[] {
  return missions.map((mission, index) => ({
    ...mission,
    choices: placeCorrectChoice(mission.choices, slots[index] ?? 0),
  }));
}

export function shuffleMissionChoices(
  missions: readonly Mission[],
  rng: Rng = Math.random,
): Mission[] {
  return missions.map((mission) => ({
    ...mission,
    choices: shuffleChoices(mission.choices, rng),
  }));
}

export function correctChoiceIndex(mission: Mission): number {
  return mission.choices.findIndex((choice) => choice.correct);
}
