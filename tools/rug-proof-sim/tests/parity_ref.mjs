// Reference outputs from the Rug-Proof Simulator web app v2 TypeScript for parity checks.
import { readFileSync } from "node:fs";
const SRC = "/workspace/tools/rug-proof-sim/reference/src/";
const SAN = await import(SRC + "lib/sanitize.ts");
const SCO = await import(SRC + "lib/scoring.ts");
const SHU = await import(SRC + "lib/shuffle.ts");
const SHA = await import(SRC + "lib/share.ts");
const CER = await import(SRC + "lib/certificate.ts");
const MIS = await import(SRC + "data/missions.ts");
const MISSIONS = MIS.MISSIONS;

const input = JSON.parse(readFileSync(process.argv[2], "utf8"));
const dec = (v) => (v === "NaN" ? NaN : v === "Infinity" ? Infinity : v === "-Infinity" ? -Infinity
  : v === "undef" ? undefined : v);
const plain = (x) => JSON.parse(JSON.stringify(x === undefined ? "undef" : x, (k, v) => {
  if (typeof v === "number" && !Number.isFinite(v)) return "num:" + String(v);
  if (v === undefined) return "undef";
  return v;
}));
const attempt = (fn) => { try { return fn(); } catch (e) { return { thrown: String(e && e.name) }; } };
const out = {};

out.missions = [MISSIONS, MIS.DEFAULT_CORRECT_SLOTS];
out.sanitize = input.sanitize.map((v) => [attempt(() => SAN.sanitizeHandle(dec(v))),
  typeof v === "string" ? attempt(() => SAN.clampHandleInput(v)) : null]);
out.rank = input.rank.map(([s, t]) => t === null ? SCO.rankForScore(dec(s)) : SCO.rankForScore(dec(s), dec(t)));
out.streak = input.streak.map(([c, ok]) => SCO.nextStreak(dec(c), ok));
out.progress = input.progress.map(([c, t]) => t === null ? SCO.progressLabel(dec(c)) : SCO.progressLabel(dec(c), dec(t)));
out.correct = input.correct.map(([mid, cid]) => SCO.isCorrectChoice(MISSIONS.find((m) => m.id === mid) ?? { choices: [] }, cid));
out.answers = input.answers.map((ans) => [SCO.scoreFromAnswers(ans), SCO.recoveredCount(ans),
  SCO.missedMissionIds(MISSIONS, ans), SCO.firstTryMissedIds(ans)]);
out.share = input.share.map(([h, s, t, r]) => attempt(() => SHA.formatShareText({ handle: dec(h), score: dec(s),
  ...(t === null ? {} : { total: dec(t) }), ...(r === null ? {} : { rank: r }) })));
out.date = input.date.map((ms) => SHA.formatCompletionDate(new Date(ms)));
out.cert = input.cert.map((d) => attempt(() => CER.normalizeCertificateData({ ...d, score: dec(d.score), total: dec(d.total) })));
out.rng = input.rng.map((seed) => { const r = SHU.createSeededRng(seed); return Array.from({ length: 12 }, () => r()); });
out.shuffle = input.shuffle.map(([seed, items]) => SHU.shuffleChoices(items, SHU.createSeededRng(seed)));
out.missionShuffle = input.seeds.map((seed) => SHU.shuffleMissionChoices(MISSIONS, SHU.createSeededRng(seed))
  .map((m) => m.choices.map((c) => c.id)));
out.place = input.place.map(([mid, slot]) => SHU.placeCorrectChoice(MISSIONS.find((m) => m.id === mid).choices, slot)
  .map((c) => c.id));
out.slots = input.slots.map((sl) => SHU.withDefaultCorrectSlots(MISSIONS, sl).map((m) => m.choices.map((c) => c.id)));
out.correctIdx = MISSIONS.map((m) => SHU.correctChoiceIndex(m));

// Session state machine: exact copy of the transitions in src/App.tsx.
function initial() {
  return { screen: "welcome", queue: MISSIONS.map((m) => m.id), queueIndex: 0, answers: [], selectedChoiceId: null,
    streak: 0, drillMode: false, runMissions: MISSIONS };
}
function currentMission(state) {
  const id = state.queue[state.queueIndex];
  return id ? state.runMissions.find((mission) => mission.id === id) : undefined;
}
function firstTryAlreadyRecorded(answers, missionId) {
  return answers.some((answer) => answer.missionId === missionId && answer.firstTry);
}
function startRun(rng) {
  return { ...initial(), screen: "mission", runMissions: SHU.shuffleMissionChoices(MISSIONS, rng) };
}
function choose(state, choiceId) {
  const mission = currentMission(state);
  if (!mission || state.screen !== "mission") return state;
  const choice = mission.choices.find((c) => c.id === choiceId);
  if (!choice) return state;
  const firstTry = !state.drillMode && !firstTryAlreadyRecorded(state.answers, mission.id);
  const answer = { missionId: mission.id, choiceId: choice.id, correct: choice.correct, firstTry };
  const streak = firstTry ? SCO.nextStreak(state.streak, choice.correct) : state.streak;
  return { ...state, screen: "feedback", selectedChoiceId: choice.id, answers: [...state.answers, answer], streak };
}
function cont(state) {
  if (state.screen !== "feedback") return state;
  const nextIndex = state.queueIndex + 1;
  if (nextIndex >= state.queue.length) return { ...state, screen: "results", selectedChoiceId: null };
  return { ...state, screen: "mission", queueIndex: nextIndex, selectedChoiceId: null };
}
function retry(state, rng) {
  const ids = SCO.missedMissionIds(MISSIONS, state.answers);
  if (ids.length === 0 || state.screen !== "results") return state;
  return { ...state, screen: "mission", queue: ids, queueIndex: 0, selectedChoiceId: null, drillMode: true,
    runMissions: SHU.shuffleMissionChoices(state.runMissions, rng) };
}
function snap(state) {
  const m = currentMission(state);
  const score = SCO.scoreFromAnswers(state.answers);
  return { screen: state.screen, queue: state.queue, queueIndex: state.queueIndex, answers: state.answers,
    selectedChoiceId: state.selectedChoiceId, streak: state.streak, drillMode: state.drillMode,
    order: state.runMissions.map((mm) => mm.choices.map((c) => c.id)),
    current: m ? m.id : null, score, rank: SCO.rankForScore(score),
    missed: SCO.missedMissionIds(MISSIONS, state.answers), firstMisses: SCO.firstTryMissedIds(state.answers),
    recovered: SCO.recoveredCount(state.answers) };
}
out.sessions = input.sessions.map((sess) => {
  const rng = SHU.createSeededRng(sess.seed);
  let state = initial();
  const trace = [snap(state)];
  for (const [op, arg] of sess.ops) {
    if (op === "start" || op === "restart") state = startRun(rng);
    else if (op === "choose") state = choose(state, arg);
    else if (op === "pick") {
      const m = currentMission(state);
      if (m && m.choices[arg]) state = choose(state, m.choices[arg].id);
    }
    else if (op === "next") state = cont(state);
    else if (op === "retry") state = retry(state, rng);
    trace.push(snap(state));
  }
  return trace;
});
process.stdout.write(JSON.stringify(plain(out)));
