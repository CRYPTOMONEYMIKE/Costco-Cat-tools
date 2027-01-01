"use client";

import { useMemo, useRef, useState } from "react";
import { DEMO_PRESETS, analyzeUrl } from "@/lib/analyze";
import { downloadSafetyCard, summaryText } from "@/lib/export-card";
import { detectSecret, STOP_WARNING } from "@/lib/secret-guard";
import type { XrayReport } from "@/lib/types";

function gradeClass(grade: XrayReport["grade"]): string {
  if (grade === "A" || grade === "B") return "green";
  if (grade === "C") return "warn";
  return "red";
}

export default function XrayApp() {
  const [value, setValue] = useState("");
  const [stop, setStop] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [report, setReport] = useState<XrayReport | null>(null);
  const [copied, setCopied] = useState(false);
  const areaRef = useRef<HTMLTextAreaElement>(null);

  const canExport = Boolean(report && !report.parseError);

  const technical = useMemo(() => (report ? JSON.stringify(report.technical, null, 2) : ""), [report]);

  function triggerStop() {
    setValue("");
    if (areaRef.current) areaRef.current.value = "";
    setReport(null);
    setError("");
    setStop(true);
  }

  function onChange(next: string) {
    if (detectSecret(next)) {
      triggerStop();
      return;
    }
    setStop(false);
    setValue(next);
  }

  async function inspect(raw?: string) {
    const input = (raw ?? value).trim();
    setCopied(false);
    if (detectSecret(input)) {
      triggerStop();
      return;
    }
    if (!input) {
      setError("Paste a link first.");
      return;
    }

    setBusy(true);
    setError("");
    setStop(false);
    const local = analyzeUrl(input);
    setReport(local);

    try {
      const res = await fetch("/api/xray", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ url: input }),
      });
      const data = (await res.json()) as { report?: XrayReport; secret?: boolean; error?: string };
      if (data.secret) {
        triggerStop();
        return;
      }
      if (!res.ok) {
        setError(data.error || "Live check failed. Showing the local X-Ray.");
        return;
      }
      if (data.report) setReport(data.report);
    } catch {
      setError("Live check unavailable. Showing the local X-Ray.");
    } finally {
      setBusy(false);
    }
  }

  async function copySummary() {
    if (!report) return;
    await navigator.clipboard.writeText(summaryText(report));
    setCopied(true);
  }

  return (
    <>
      <header className="hero">
        <h1>🐱 Costco Cat Link X-Ray 🛡️</h1>
        <p>Paste a crypto link. We inspect it. We never open it.</p>
        <div className="nfa">NFA · Research aid only</div>
      </header>

      <main className="wrap">
        {stop ? (
          <div className="stop-banner" role="alert" id="secret-stop">
            <strong>STOP</strong>
            <p>{STOP_WARNING}</p>
          </div>
        ) : null}

        <section className="panel">
          <label htmlFor="url-input">Link to inspect</label>
          <p className="hint">
            This is a read-only safety checker. It does not visit the site in your browser, and it will never ask for a seed phrase.
          </p>
          <textarea
            id="url-input"
            ref={areaRef}
            value={value}
            spellCheck={false}
            autoComplete="off"
            autoCorrect="off"
            placeholder="Paste a crypto URL or domain to inspect..."
            onChange={(e) => onChange(e.target.value)}
            onPaste={(e) => {
              const pasted = e.clipboardData.getData("text");
              if (detectSecret(pasted) || detectSecret(`${value}${pasted}`)) {
                e.preventDefault();
                triggerStop();
              }
            }}
          />
          <div className="actions">
            <button className="go" type="button" onClick={() => inspect()} disabled={busy}>
              {busy ? "Scanning…" : "X-Ray this link"}
            </button>
            <button
              className="ghost"
              type="button"
              onClick={() => {
                setValue("");
                setReport(null);
                setError("");
                setStop(false);
              }}
            >
              Clear
            </button>
          </div>
          <div className="demos" aria-label="Demo presets">
            {DEMO_PRESETS.map((demo) => (
              <button
                key={demo.id}
                className="demo"
                type="button"
                data-demo={demo.id}
                onClick={() => {
                  setValue(demo.url);
                  void inspect(demo.url);
                }}
              >
                {demo.label} · {demo.gradeHint}
              </button>
            ))}
          </div>
          {error ? <p className="warn">{error}</p> : null}
        </section>

        {report ? (
          <section className={`result grade-${report.grade}`} aria-live="polite">
            <div className="scoreline">
              <div>
                <div className={`score ${gradeClass(report.grade)}`}>{report.score}</div>
                <div className="hint">Safety Score</div>
              </div>
              <div className={`grade ${gradeClass(report.grade)}`}>Grade {report.grade}</div>
            </div>
            <p className="kid">{report.kidSummary}</p>
            <p>
              <strong>{report.verdict}</strong>
            </p>
            <p className="hint">Defanged link: {report.defanged}</p>

            <h2>What to do next</h2>
            <ul className="flags">
              {report.advice.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>

            <div className="cols">
              <div>
                <h2 className="red">Red Flags</h2>
                {report.redFlags.length ? (
                  <ul className="flags">
                    {report.redFlags.map((flag) => (
                      <li key={flag.id}>
                        <strong>{flag.title}.</strong> {flag.detail}
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="hint">No red flags from this check.</p>
                )}
              </div>
              <div>
                <h2 className="green">Green Signals</h2>
                {report.greenSignals.length ? (
                  <ul className="flags">
                    {report.greenSignals.map((flag) => (
                      <li key={flag.id}>
                        <strong>{flag.title}.</strong> {flag.detail}
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="hint">No green signals yet.</p>
                )}
              </div>
            </div>

            <div className="export-row">
              <button className="go" type="button" disabled={!canExport} onClick={() => report && downloadSafetyCard(report)}>
                Download PNG card
              </button>
              <button className="ghost" type="button" disabled={!canExport} onClick={() => void copySummary()}>
                {copied ? "Copied" : "Copy Summary"}
              </button>
            </div>

            <details className="tech">
              <summary>Technical Breakdown</summary>
              <pre>{technical}</pre>
            </details>
          </section>
        ) : null}

        <footer>
          <p>NFA · Research aid only. A clean score is not a promise that a site is safe.</p>
          <p>Costco Cat will never ask for your seed phrase or private key. Not affiliated with Costco Wholesale.</p>
        </footer>
      </main>
    </>
  );
}
