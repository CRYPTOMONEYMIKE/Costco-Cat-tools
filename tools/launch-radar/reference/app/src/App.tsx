import { useMemo, useRef, useState, type ChangeEvent, type ClipboardEvent, type FormEvent } from "react";
import { FIFTEEN_SECOND_CHECKLIST } from "./lib/checklist";
import { AFFILIATION, DISCLAIMER } from "./lib/copyRules";
import { DEMO_PRESETS, type DemoId } from "./lib/demos";
import { scanContract } from "./lib/dexscreener";
import { downloadBlob, renderReceiptPng } from "./lib/exportPng";
import { formatTimestamp, shortenCa } from "./lib/format";
import { invalidateScanSession, isCurrentScan, startScanSession } from "./lib/scanSession";
import { looksLikeWalletSecret, splicePaste, STOP_MESSAGE } from "./lib/secrets";
import { buildShareSummary } from "./lib/summary";
import type { RadarCard } from "./lib/types";

type ScanState =
  | { status: "idle" }
  | { status: "loading"; label: string }
  | { status: "error"; message: string }
  | { status: "ready"; card: RadarCard };

function verdictClass(verdict: RadarCard["verdict"]): string {
  if (verdict === "LOW RISK SIGNALS") return "verdict ok";
  if (verdict === "CAUTION") return "verdict caution";
  return "verdict stop";
}

export default function App() {
  const [input, setInput] = useState("");
  const [stopped, setStopped] = useState(false);
  const [scan, setScan] = useState<ScanState>({ status: "idle" });
  const [copyState, setCopyState] = useState<"idle" | "copied" | "failed">("idle");
  const [exportError, setExportError] = useState("");
  const [busyExport, setBusyExport] = useState(false);
  const stoppedRef = useRef(false);
  const swallowUntilRef = useRef(0);
  const scanSeqRef = useRef(0);
  const abortRef = useRef<AbortController | null>(null);

  const card = scan.status === "ready" ? scan.card : null;
  const summary = useMemo(() => (card ? buildShareSummary(card) : ""), [card]);

  function resetShareState() {
    setCopyState("idle");
    setExportError("");
  }

  function triggerStop() {
    invalidateScanSession({ seq: scanSeqRef, abort: abortRef });
    stoppedRef.current = true;
    swallowUntilRef.current = performance.now() + 400;
    setInput("");
    setStopped(true);
    setScan({ status: "idle" });
    resetShareState();
  }

  function applySafeInput(next: string) {
    if (looksLikeWalletSecret(next)) {
      triggerStop();
      return;
    }
    stoppedRef.current = false;
    setStopped(false);
    setInput(next);
  }

  function onPaste(event: ClipboardEvent<HTMLInputElement>) {
    const pasted = event.clipboardData.getData("text");
    const next = splicePaste(
      input,
      pasted,
      event.currentTarget.selectionStart,
      event.currentTarget.selectionEnd,
    );
    if (looksLikeWalletSecret(pasted) || looksLikeWalletSecret(next)) {
      event.preventDefault();
      triggerStop();
    }
  }

  function onChange(event: ChangeEvent<HTMLInputElement>) {
    const next = event.target.value;
    if (performance.now() < swallowUntilRef.current) {
      setInput("");
      return;
    }
    if (stoppedRef.current && looksLikeWalletSecret(next)) {
      triggerStop();
      return;
    }
    applySafeInput(next);
  }

  async function runScan(raw: string, label: string) {
    if (looksLikeWalletSecret(raw)) {
      triggerStop();
      return;
    }
    const { seq, signal } = startScanSession({ seq: scanSeqRef, abort: abortRef });
    resetShareState();
    setStopped(false);
    setScan({ status: "loading", label });
    const result = await scanContract(raw, { signal });
    if (!isCurrentScan(seq, { seq: scanSeqRef, abort: abortRef })) return;
    if (!result.ok) {
      if (result.stopped) {
        triggerStop();
        return;
      }
      if (result.error === "This scan was cancelled.") return;
      setScan({ status: "error", message: result.error });
      return;
    }
    setScan({ status: "ready", card: result.card });
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    await runScan(input, "Scanning live public market data…");
  }

  async function onDemo(id: DemoId) {
    const preset = DEMO_PRESETS.find((item) => item.id === id);
    if (!preset) return;
    setInput(preset.mint);
    await runScan(preset.mint, `Loading ${preset.label}…`);
  }

  async function onCopy() {
    if (!summary) return;
    try {
      await navigator.clipboard.writeText(summary);
      setCopyState("copied");
    } catch {
      setCopyState("failed");
    }
  }

  async function onExport() {
    if (!card) return;
    setBusyExport(true);
    setExportError("");
    try {
      const blob = await renderReceiptPng(card);
      const slug = card.symbol.toLowerCase().replace(/[^a-z0-9]+/g, "") || "token";
      downloadBlob(blob, `costco-cat-launch-radar-${slug}.png`);
    } catch (error) {
      setExportError(error instanceof Error ? error.message : "PNG export failed.");
    } finally {
      setBusyExport(false);
    }
  }

  return (
    <div className="page">
      <header className="hero">
        <div className="hero-top">
          <p className="eyebrow">Costco Cat · Read-only Solana launch radar</p>
          <span className="pill gold">{DISCLAIMER}</span>
        </div>
        <h1>Live Launch &amp; First-5-Minutes Rug Radar</h1>
        <p className="lede">
          Paste a Solana contract address and read a transparent Safety Score from public market
          data. No wallet connect. No seed phrase. No signing.
        </p>
        <p className="disclaimer" role="note">
          {DISCLAIMER}
        </p>
      </header>

      <main>
        <section className="panel" aria-labelledby="scan-heading">
          <h2 id="scan-heading">Scan a contract</h2>
          <form className="scan-form" onSubmit={(event) => void onSubmit(event)}>
            <label htmlFor="ca-input">Solana contract address</label>
            <div className="scan-row">
              <input
                id="ca-input"
                name="ca"
                value={input}
                onChange={onChange}
                onPaste={onPaste}
                placeholder="Paste a 32–44 character Solana CA"
                autoComplete="off"
                autoCorrect="off"
                spellCheck={false}
                inputMode="text"
                aria-describedby="ca-help"
              />
              <button type="submit" className="primary" disabled={scan.status === "loading"}>
                {scan.status === "loading" ? "Scanning…" : "Scan Live"}
              </button>
            </div>
            <p id="ca-help" className="help">
              Live scans call DexScreener from this browser only after the address passes a base58
              check. Never paste a seed phrase or private key.
            </p>
          </form>

          <div className="demo-grid" role="group" aria-label="Fictional demo presets">
            {DEMO_PRESETS.map((preset) => (
              <button
                key={preset.id}
                type="button"
                className="demo"
                onClick={() => void onDemo(preset.id)}
                disabled={scan.status === "loading"}
              >
                <strong>{preset.label}</strong>
                <span>{preset.hint}</span>
              </button>
            ))}
          </div>
        </section>

        {stopped ? (
          <div className="stop-banner" role="alert">
            <strong>STOP</strong>
            <p>{STOP_MESSAGE}</p>
          </div>
        ) : null}

        {scan.status === "loading" ? (
          <p className="status" role="status" aria-live="polite">
            {scan.label}
          </p>
        ) : null}

        {scan.status === "error" ? (
          <section className="panel error" role="alert">
            <h2>Could not finish that scan</h2>
            <p>{scan.message}</p>
          </section>
        ) : null}

        {card ? (
          <section className="panel scorecard" aria-labelledby="result-heading">
            <div className="score-head">
              <div>
                <p className="eyebrow">
                  {card.source === "demo" ? card.demoLabel : "Live public scan"}
                </p>
                <h2 id="result-heading">
                  {card.name} <span>${card.symbol}</span>
                </h2>
                <p className="mint-line">
                  CA <code>{shortenCa(card.mint, 6)}</code>
                </p>
              </div>
              <div
                className={`grade grade-${card.verdict === "LOW RISK SIGNALS" ? "ok" : card.verdict === "CAUTION" ? "warn" : "stop"}`}
                aria-label={`Safety Score ${card.score} out of 100, ${card.verdict}`}
              >
                <strong>{card.score}</strong>
                <span>/100</span>
              </div>
            </div>

            {card.source === "demo" ? <span className="pill warn">FICTIONAL DEMO</span> : null}
            <p className={verdictClass(card.verdict)}>{card.verdict}</p>
            <p className="takeaway">{card.takeaway}</p>
            <p className="disclaimer">{DISCLAIMER}</p>

            {card.notes.length > 0 ? (
              <ul className="notes">
                {card.notes.map((note) => (
                  <li key={note}>{note}</li>
                ))}
              </ul>
            ) : null}

            <ol className="checks">
              {card.checks.map((check) => (
                <li key={check.id} className={`check check-${check.status}`}>
                  <div className="check-top">
                    <h3>{check.title}</h3>
                    <span>
                      {check.score}/{check.max} · {check.metric}
                    </span>
                  </div>
                  <p>{check.plain}</p>
                  <p className="why">
                    <strong>Why this matters:</strong> {check.why}
                  </p>
                </li>
              ))}
            </ol>

            <div className="checklist">
              <h3>15-Second Checklist</h3>
              <ol>
                {FIFTEEN_SECOND_CHECKLIST.map((item) => (
                  <li key={item}>{item}</li>
                ))}
              </ol>
            </div>

            <p className="stamp">
              Scanned {formatTimestamp(card.fetchedAt)} · costcocat.com
            </p>

            <div className="actions">
              <button type="button" className="primary" onClick={() => void onCopy()}>
                {copyState === "copied" ? "Summary copied" : "Copy X / Telegram Summary"}
              </button>
              <button type="button" onClick={() => void onExport()} disabled={busyExport}>
                {busyExport ? "Rendering…" : "Export 1200×675 PNG Receipt Card"}
              </button>
            </div>
            {copyState === "failed" ? (
              <p className="help">Clipboard access failed. Copy the summary from the box below.</p>
            ) : null}
            {exportError ? <p className="help">{exportError}</p> : null}
            <label className="sr-only" htmlFor="share-summary">
              Share summary
            </label>
            <textarea id="share-summary" readOnly value={summary} rows={10} />
          </section>
        ) : null}
      </main>

      <footer className="footer">
        <nav className="footer-links" aria-label="Related Costco Cat tools">
          <a href="https://costcocat.com" target="_blank" rel="noopener noreferrer">
            costcocat.com
          </a>
          <a href="https://safety-hub.apps.grok.bot" target="_blank" rel="noopener noreferrer">
            Safety Hub
          </a>
          <a href="https://rug-check.apps.grok.bot" target="_blank" rel="noopener noreferrer">
            Rug-Check
          </a>
          <a href="https://red-flag-wall.apps.grok.bot" target="_blank" rel="noopener noreferrer">
            Red-Flag Wall
          </a>
        </nav>
        <p>{DISCLAIMER}. This radar reads public market data only and never asks for wallet access.</p>
        <p>{AFFILIATION}</p>
      </footer>
    </div>
  );
}
