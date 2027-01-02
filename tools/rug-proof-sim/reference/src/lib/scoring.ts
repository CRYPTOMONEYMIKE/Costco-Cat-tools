import type { Mission, MissionAnswer, RankTier } from "../types";
import { MISSION_COUNT } from "../types";

export function isCorrectChoice(mission: Mission, choiceId: string): boolean {
  const choice = mission.choices.find((item) => item.id === choiceId);
  return Boolean(choice?.correct);
}

export function scoreFromAnswers(answers: readonly MissionAnswer[]): number {
  const firstTryByMission = new Map<number, boolean>();

  for (const answer of answers) {
    if (!firstTryByMission.has(answer.missionId)) {
      firstTryByMission.set(answer.missionId, answer.correct && answer.firstTry);
    }
  }

  let score = 0;
  for (const correct of firstTryByMission.values()) {
    if (correct) score += 1;
  }
  return score;
}

export function recoveredCount(answers: readonly MissionAnswer[]): number {
  const firstTry = new Map<number, boolean>();
  const latest = new Map<number, boolean>();

  for (const answer of answers) {
    if (!firstTry.has(answer.missionId)) {
      firstTry.set(answer.missionId, answer.correct && answer.firstTry);
    }
    latest.set(answer.missionId, answer.correct);
  }

  let recovered = 0;
  for (const [missionId, first] of firstTry.entries()) {
    if (!first && latest.get(missionId)) recovered += 1;
  }
  return recovered;
}

export function rankForScore(score: number, total: number = MISSION_COUNT): RankTier {
  const safeScore = Number.isFinite(score) ? Math.max(0, Math.min(total, Math.floor(score))) : 0;
  if (safeScore >= 9) return "Rug-Proof Legend";
  if (safeScore >= 6) return "Sharp Scout";
  return "Needs More Drills";
}

export function nextStreak(currentStreak: number, correct: boolean): number {
  if (!correct) return 0;
  return Math.max(0, currentStreak) + 1;
}

export function missedMissionIds(
  missions: readonly Mission[],
  answers: readonly MissionAnswer[],
): number[] {
  const latest = new Map<number, boolean>();
  for (const answer of answers) {
    latest.set(answer.missionId, answer.correct);
  }
  return missions.filter((mission) => latest.get(mission.id) !== true).map((mission) => mission.id);
}

export function firstTryMissedIds(answers: readonly MissionAnswer[]): number[] {
  const seen = new Set<number>();
  const missed: number[] = [];
  for (const answer of answers) {
    if (seen.has(answer.missionId)) continue;
    seen.add(answer.missionId);
    if (!(answer.correct && answer.firstTry)) missed.push(answer.missionId);
  }
  return missed;
}

export function progressLabel(current: number, total: number = MISSION_COUNT): string {
  const safeCurrent = Math.max(1, Math.min(total, Math.floor(current)));
  return `Mission ${safeCurrent} of ${total}`;
}
