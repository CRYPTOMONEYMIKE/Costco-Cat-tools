import { useEffect, useMemo, useRef, useState, type RefObject } from "react";
import { MISSIONS } from "./data/missions";
import { downloadBlob, drawCertificate, exportCertificatePng } from "./lib/certificate";
import { clampHandleInput, sanitizeHandle } from "./lib/sanitize";
import { shuffleMissionChoices } from "./lib/shuffle";
import {
  firstTryMissedIds,
  missedMissionIds,
  nextStreak,
  progressLabel,
  rankForScore,
  recoveredCount,
  scoreFromAnswers,
} from "./lib/scoring";
import { formatCompletionDate, formatShareText } from "./lib/share";
import type { Mission, MissionAnswer, MissionChoice } from "./types";
import { CERT_HEIGHT, CERT_WIDTH, DEFAULT_HANDLE, HANDLE_MAX_LENGTH, MISSION_COUNT } from "./types";

type Screen = "welcome" | "mission" | "feedback" | "results";

type SessionState = {
  screen: Screen;
  queue: number[];
  queueIndex: number;
  answers: MissionAnswer[];
  selectedChoiceId: string | null;
  streak: number;
  drillMode: boolean;
  runMissions: Mission[];
};

const INITIAL_STATE: SessionState = {
  screen: "welcome",
  queue: MISSIONS.map((mission) => mission.id),
  queueIndex: 0,
  answers: [],
  selectedChoiceId: null,
  streak: 0,
  drillMode: false,
  runMissions: MISSIONS,
};

function currentMission(state: SessionState): Mission | undefined {
  const id = state.queue[state.queueIndex];
  return id ? state.runMissions.find((mission) => mission.id === id) : undefined;
}

function firstTryAlreadyRecorded(answers: MissionAnswer[], missionId: number): boolean {
  return answers.some((answer) => answer.missionId === missionId && answer.firstTry);
}

export default function App() {
  const [state, setState] = useState<SessionState>(INITIAL_STATE);
  const [handleInput, setHandleInput] = useState(DEFAULT_HANDLE);
  const [copyStatus, setCopyStatus] = useState("");
  const [exportStatus, setExportStatus] = useState("");
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  const mission = currentMission(state);
  const selectedChoice = mission?.choices.find((choice) => choice.id === state.selectedChoiceId) ?? null;
  const score = scoreFromAnswers(state.answers);
  const rank = rankForScore(score);
  const handle = sanitizeHandle(handleInput);
  const completedOn = useMemo(() => formatCompletionDate(new Date()), [state.screen]);
  const missed = missedMissionIds(MISSIONS, state.answers);
  const firstMisses = firstTryMissedIds(state.answers);
  const recovered = recoveredCount(state.answers);

  const certificate = useMemo(
    () => ({
      handle,
      score,
      total: MISSION_COUNT,
      rank,
      completedOn,
    }),
    [handle, score, rank, completedOn],
  );

  useEffect(() => {
    if (state.screen !== "results") return;
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    drawCertificate(ctx, certificate);
  }, [state.screen, certificate]);

  function startRun() {
    setState({
      ...INITIAL_STATE,
      screen: "mission",
      runMissions: shuffleMissionChoices(MISSIONS),
    });
    setCopyStatus("");
    setExportStatus("");
  }

  function choose(choice: MissionChoice) {
    if (!mission || state.screen !== "mission") return;
    const firstTry = !state.drillMode && !firstTryAlreadyRecorded(state.answers, mission.id);
    const answer: MissionAnswer = {
      missionId: mission.id,
      choiceId: choice.id,
      correct: choice.correct,
      firstTry,
    };
    const streak = firstTry ? nextStreak(state.streak, choice.correct) : state.streak;
    setState({
      ...state,
      screen: "feedback",
      selectedChoiceId: choice.id,
      answers: [...state.answers, answer],
      streak,
    });
  }

  function continueAfterFeedback() {
    const nextIndex = state.queueIndex + 1;
    if (nextIndex >= state.queue.length) {
      setState({ ...state, screen: "results", selectedChoiceId: null });
      return;
    }
    setState({
      ...state,
      screen: "mission",
      queueIndex: nextIndex,
      selectedChoiceId: null,
    });
  }

  function retryMissed() {
    const ids = missedMissionIds(MISSIONS, state.answers);
    if (ids.length === 0) return;
    setState({
      ...state,
      screen: "mission",
      queue: ids,
      queueIndex: 0,
      selectedChoiceId: null,
      drillMode: true,
      runMissions: shuffleMissionChoices(state.runMissions),
    });
  }

  async function copyShare() {
    const text = formatShareText({ handle, score, total: MISSION_COUNT, rank });
    try {
      await navigator.clipboard.writeText(text);
      setCopyStatus("Share text copied.");
    } catch {
      setCopyStatus(text);
    }
  }

  async function exportPng() {
    try {
      const blob = await exportCertificatePng(certificate);
      downloadBlob(blob, "costco-cat-rug-proof-certificate.png");
      setExportStatus("PNG badge downloaded.");
    } catch {
      setExportStatus("PNG export is unavailable in this browser.");
    }
  }

  return (
    <div className="app-shell">
      <header className="hero">
        <p className="hero-kicker">Costco Cat Safety Tools</p>
        <h1>Rug-Proof Simulator</h1>
        <p className="hero-copy">
          Ten fictional scam-survival missions. No wallet. No live tokens. Instant feedback after every choice.
        </p>
        <div className="badge-row">
          <span className="badge badge-sim">FICTIONAL SIMULATION</span>
          <span className="badge badge-nfa">NFA · Research aid only</span>
        </div>
      </header>

      <main className="main">
        {state.screen !== "welcome" && state.screen !== "results" && mission ? (
          <Hud
            missionNumber={mission.id}
            score={score}
            streak={state.streak}
            drillMode={state.drillMode}
            queueIndex={state.queueIndex}
            queueLength={state.queue.length}
          />
        ) : null}

        {state.screen === "welcome" ? <Welcome onStart={startRun} /> : null}

        {state.screen === "mission" && mission ? (
          <MissionView mission={mission} onChoose={choose} drillMode={state.drillMode} />
        ) : null}

        {state.screen === "feedback" && mission && selectedChoice ? (
          <FeedbackView
            mission={mission}
            choice={selectedChoice}
            onContinue={continueAfterFeedback}
            last={state.queueIndex >= state.queue.length - 1}
          />
        ) : null}

        {state.screen === "results" ? (
          <ResultsView
            score={score}
            rank={rank}
            recovered={recovered}
            firstMisses={firstMisses}
            missed={missed}
            handleInput={handleInput}
            handle={handle}
            copyStatus={copyStatus}
            exportStatus={exportStatus}
            canvasRef={canvasRef}
            onHandleChange={setHandleInput}
            onCopy={copyShare}
            onExport={exportPng}
            onRetry={retryMissed}
            onRestart={startRun}
          />
        ) : null}
      </main>

      <footer className="footer">
        <p>
          <a href="https://costcocat.com" target="_blank" rel="noopener noreferrer">costcocat.com</a>
          {" · "}
          <a href="https://rug-check.apps.grok.bot" target="_blank" rel="noopener noreferrer">Rug-Check</a>
          {" · "}
          <a href="https://scam-academy.apps.grok.bot" target="_blank" rel="noopener noreferrer">Scam Survival Academy</a>
        </p>
        <p>NFA · Research aid only. Educational simulation with fictional tokens and sites.</p>
        <p>Not affiliated with Costco Wholesale.</p>
      </footer>
    </div>
  );
}

function Hud(props: {
  missionNumber: number;
  score: number;
  streak: number;
  drillMode: boolean;
  queueIndex: number;
  queueLength: number;
}) {
  const progress = props.drillMode
    ? `Drill ${props.queueIndex + 1} of ${props.queueLength}`
    : progressLabel(props.missionNumber);
  const width = props.drillMode
    ? ((props.queueIndex + 1) / props.queueLength) * 100
    : (props.missionNumber / MISSION_COUNT) * 100;

  return (
    <section className="hud" aria-label="Progress">
      <div className="hud-row">
        <strong data-testid="mission-progress">{progress}</strong>
        <span data-testid="score">Safety Score {props.score}/{MISSION_COUNT}</span>
        <span data-testid="streak">Streak {props.streak}</span>
      </div>
      <div className="progress-track" aria-hidden="true">
        <div className="progress-fill" style={{ width: `${Math.min(100, width)}%` }} />
      </div>
    </section>
  );
}

function Welcome({ onStart }: { onStart: () => void }) {
  return (
    <section className="panel">
      <h2>Start the 10-mission bootcamp</h2>
      <p>
        Each card is a labeled fictional simulation: a fake popup, approval prompt, token snapshot, chat, or URL.
        Pick the safest move. You will get a plain-English reason and a one-line Pro Rule.
      </p>
      <ol className="mission-list">
        {MISSIONS.map((mission) => (
          <li key={mission.id}>
            <span>Mission {mission.id}</span>
            {mission.title}
          </li>
        ))}
      </ol>
      <button type="button" className="btn btn-primary" data-testid="start-bootcamp" onClick={onStart}>
        Start Mission 1
      </button>
    </section>
  );
}

function MissionView(props: {
  mission: Mission;
  drillMode: boolean;
  onChoose: (choice: MissionChoice) => void;
}) {
  const { mission } = props;
  return (
    <section className="panel">
      <div className="mission-head">
        <span className="badge badge-sim">FICTIONAL SIMULATION</span>
        {props.drillMode ? <span className="badge badge-drill">RETRY DRILL</span> : null}
      </div>
      <h2>
        Mission {mission.id}: {mission.title}
      </h2>
      <p className="muted">{mission.scenario}</p>
      <ScenarioCard mission={mission} />
      <p className="prompt">{mission.prompt}</p>
      <div className="choices">
        {mission.choices.map((choice) => (
          <button
            key={choice.id}
            type="button"
            className="choice"
            data-testid={`choice-${choice.id}`}
            onClick={() => props.onChoose(choice)}
          >
            {choice.label}
          </button>
        ))}
      </div>
    </section>
  );
}

function ScenarioCard({ mission }: { mission: Mission }) {
  const { card } = mission;
  return (
    <article className={`scenario kind-${card.kind}`} data-testid="scenario-card">
      <p className="scenario-eyebrow">{card.eyebrow}</p>
      <h3>{card.title}</h3>
      <p>{card.body}</p>
      <dl className="facts">
        {card.facts.map((fact) => (
          <div key={fact.label} className={`fact tone-${fact.tone ?? "neutral"}`}>
            <dt>{fact.label}</dt>
            <dd>{fact.value}</dd>
          </div>
        ))}
      </dl>
      {card.footnote ? <p className="footnote">{card.footnote}</p> : null}
    </article>
  );
}

function FeedbackView(props: {
  mission: Mission;
  choice: MissionChoice;
  last: boolean;
  onContinue: () => void;
}) {
  const safe = props.choice.correct;
  return (
    <section className={`panel feedback ${safe ? "is-safe" : "is-danger"}`} aria-live="polite">
      <p className="feedback-kicker">{safe ? "Safe choice" : "Dangerous choice"}</p>
      <h2>{safe ? "That move holds." : "That move gets wallets drained."}</h2>
      <p data-testid="feedback-text">{props.choice.feedback}</p>
      <p className="pro-rule">
        <strong>Pro Rule:</strong> {props.mission.proRule}
      </p>
      <button type="button" className="btn btn-primary" data-testid="continue" onClick={props.onContinue}>
        {props.last ? "See results" : "Next mission"}
      </button>
    </section>
  );
}

function ResultsView(props: {
  score: number;
  rank: string;
  recovered: number;
  firstMisses: number[];
  missed: number[];
  handleInput: string;
  handle: string;
  copyStatus: string;
  exportStatus: string;
  canvasRef: RefObject<HTMLCanvasElement | null>;
  onHandleChange: (value: string) => void;
  onCopy: () => void;
  onExport: () => void;
  onRetry: () => void;
  onRestart: () => void;
}) {
  return (
    <section className="panel results">
      <span className="badge badge-sim">FICTIONAL SIMULATION</span>
      <h2>Bootcamp complete</h2>
      <p className="results-score" data-testid="final-score">
        First-try Safety Score: {props.score}/{MISSION_COUNT}
      </p>
      <p className="results-rank" data-testid="final-rank">
        Rank: {props.rank}
      </p>
      {props.recovered > 0 ? (
        <p className="muted">Drill recoveries: {props.recovered}. Rank stays tied to the first-try score.</p>
      ) : null}

      <label className="handle-label" htmlFor="handle">
        Display name / handle
      </label>
      <input
        id="handle"
        data-testid="handle-input"
        type="text"
        maxLength={HANDLE_MAX_LENGTH}
        value={props.handleInput}
        onChange={(event) => props.onHandleChange(clampHandleInput(event.target.value))}
        onBlur={() => props.onHandleChange(sanitizeHandle(props.handleInput))}
        autoComplete="off"
        spellCheck={false}
      />
      <p className="muted">Shown on the badge as {props.handle}. Max {HANDLE_MAX_LENGTH} characters.</p>

      <div className="cert-frame">
        <canvas
          ref={props.canvasRef}
          width={CERT_WIDTH}
          height={CERT_HEIGHT}
          data-testid="certificate-canvas"
          aria-label="Costco Cat Certified Rug-Proof certificate preview"
        />
      </div>

      <div className="actions">
        <button type="button" className="btn btn-primary" data-testid="export-png" onClick={props.onExport}>
          Export 1200×675 PNG Badge
        </button>
        <button type="button" className="btn btn-secondary" data-testid="copy-share" onClick={props.onCopy}>
          Copy X / Telegram Flex
        </button>
      </div>
      {props.exportStatus ? <p className="status">{props.exportStatus}</p> : null}
      {props.copyStatus ? <p className="status" data-testid="copy-status">{props.copyStatus}</p> : null}

      <div className="actions">
        {props.missed.length > 0 ? (
          <button type="button" className="btn btn-secondary" data-testid="retry-missed" onClick={props.onRetry}>
            Retry missed missions
          </button>
        ) : null}
        {props.firstMisses.length > 0 && props.missed.length === 0 ? (
          <p className="muted">Every miss was recovered in drills.</p>
        ) : null}
        <button type="button" className="btn btn-ghost" data-testid="restart" onClick={props.onRestart}>
          Restart bootcamp
        </button>
      </div>
    </section>
  );
}
