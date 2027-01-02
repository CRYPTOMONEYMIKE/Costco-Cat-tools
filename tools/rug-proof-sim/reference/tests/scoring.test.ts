import { describe, expect, it } from "vitest";
import { MISSIONS } from "../src/data/missions";
import {
  firstTryMissedIds,
  isCorrectChoice,
  missedMissionIds,
  nextStreak,
  progressLabel,
  rankForScore,
  recoveredCount,
  scoreFromAnswers,
} from "../src/lib/scoring";
import type { MissionAnswer } from "../src/types";

function answer(missionId: number, correct: boolean, firstTry = true): MissionAnswer {
  return { missionId, choiceId: `${missionId}x`, correct, firstTry };
}

describe("mission scoring", () => {
  it("awards one point for each first-try correct mission", () => {
    const answers = [
      answer(1, true),
      answer(2, false),
      answer(3, true),
      answer(2, true, false),
    ];
    expect(scoreFromAnswers(answers)).toBe(2);
  });

  it("does not let a later drill change the first-try score", () => {
    const answers = [answer(1, false), answer(1, true, false)];
    expect(scoreFromAnswers(answers)).toBe(0);
    expect(recoveredCount(answers)).toBe(1);
  });

  it("scores a perfect first-try run as 10", () => {
    const answers = MISSIONS.map((mission) => answer(mission.id, true));
    expect(scoreFromAnswers(answers)).toBe(10);
  });

  it("identifies the correct choice on every mission", () => {
    for (const mission of MISSIONS) {
      const correct = mission.choices.find((choice) => choice.correct);
      expect(correct).toBeTruthy();
      expect(isCorrectChoice(mission, correct!.id)).toBe(true);
      const wrong = mission.choices.find((choice) => !choice.correct);
      expect(isCorrectChoice(mission, wrong!.id)).toBe(false);
    }
  });

  it("lists currently missed missions after drills", () => {
    const answers = [answer(1, true), answer(2, false), answer(2, true, false)];
    expect(missedMissionIds(MISSIONS, answers)).toEqual([3, 4, 5, 6, 7, 8, 9, 10]);
    expect(firstTryMissedIds(answers)).toEqual([2]);
  });
});

describe("rank calculation", () => {
  it("maps score bands to the three rank tiers", () => {
    expect(rankForScore(10)).toBe("Rug-Proof Legend");
    expect(rankForScore(9)).toBe("Rug-Proof Legend");
    expect(rankForScore(8)).toBe("Sharp Scout");
    expect(rankForScore(6)).toBe("Sharp Scout");
    expect(rankForScore(5)).toBe("Needs More Drills");
    expect(rankForScore(0)).toBe("Needs More Drills");
  });

  it("clamps invalid scores before ranking", () => {
    expect(rankForScore(-4)).toBe("Needs More Drills");
    expect(rankForScore(99)).toBe("Rug-Proof Legend");
    expect(rankForScore(Number.NaN)).toBe("Needs More Drills");
  });
});

describe("streak and progress", () => {
  it("increments a streak on a correct answer and resets on a miss", () => {
    expect(nextStreak(0, true)).toBe(1);
    expect(nextStreak(3, true)).toBe(4);
    expect(nextStreak(4, false)).toBe(0);
  });

  it("labels mission progress", () => {
    expect(progressLabel(1)).toBe("Mission 1 of 10");
    expect(progressLabel(10)).toBe("Mission 10 of 10");
  });
});
