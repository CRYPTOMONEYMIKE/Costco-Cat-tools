import { useMemo, useState, type ChangeEvent, type ClipboardEvent } from "react";
import { DEMOS } from "./lib/demos";
import { detectInput, PLACEHOLDER, type ToolId } from "./lib/detect";
import { detectSecret, STOP_MESSAGE } from "./lib/secrets";
import { exportSafetyCardPng } from "./lib/card";
import { splicePaste } from "./lib/paste";
import { runQuickCheck, summarizeCheck, type QuickCheckResult } from "./lib/quickcheck";
import { CHECKLIST, TOOLS } from "./lib/tools";

function verdictClass(verdict: QuickCheckResult["verdict"]): string {
  if (verdict === "STOP") return "verdict stop";
  if (verdict === "CAUTION") return "verdict caution";
  return "verdict info";
}

export default function App() {
  const [value, setValue] = useState("");
  const [stopped, setStopped] = useState(false);
  const [demoId, setDemoId] = useState<string | null>(null);
  const [activeTool, setActiveTool] = useState<ToolId>("xray");
  const [copyState, setCopyState] = useState<"idle" | "copied" | "failed">("idle");
  const [exportError, setExportError] = useState("");

  const detected = useMemo(() => detectInput(value), [value]);
  const result = useMemo(
    () => (value.trim() ? runQuickCheck(value, Boolean(demoId)) : null),
    [value, demoId],
  );

  function resetShareState() {
    setCopyState("idle");
    setExportError("");
  }

  function applySafeInput(next: string, nextDemo: string | null) {
    resetShareState();
    if (detectSecret(next)) {
      setValue("");
      setDemoId(null);
      setStopped(true);
      return;
    }
    setStopped(false);
    setValue(next);
    setDemoId(nextDemo);
    const route = detectInput(next).tool;
    if (route) setActiveTool(route);
  }

  function onPaste(event: ClipboardEvent<HTMLInputElement>) {
    const pasted = event.clipboardData.getData("text");
    const next = splicePaste(
      value,
      pasted,
      event.currentTarget.selectionStart,
      event.currentTarget.selectionEnd,
    );
    if (detectSecret(pasted) || detectSecret(next)) {
      event.preventDefault();
      setValue("");
      setDemoId(null);
      setStopped(true);
      resetShareState();
    }
  }

  function onChange(event: ChangeEvent<HTMLInputElement>) {
    applySafeInput(event.target.value, null);
  }

  async function copySummary() {
    if (!result) return;
    try {
      await navigator.clipboard.writeText(summarizeCheck(result));
      setCopyState("copied");
    } catch {
      setCopyState("failed");
    }
  }

  async function downloadCard() {
    if (!result) return;
    setExportError("");
    try {
      const blob = await exportSafetyCardPng(result);
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = "costco-cat-safety-hub-card.png";
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch {
      setExportError("Could not export the PNG card in this browser.");
    }
  }

  return (
    <div className="page">
      <header className="hero">
        <div className="hero-top">
          <p className="eyebrow">Read-only community portal</p>
          <span className="pill gold">NFA · Research aid only</span>
        </div>
        <h1>Costco Cat Safety Hub</h1>
        <p className="lede">
          One bookmarkable place to route a Solana CA, 0x wallet, ticker, or suspicious crypto URL
          into the right safety check. No wallet connect. No seed phrases. URL inspection stays in
          this browser.
        </p>
        <label className="sr-only" htmlFor="smart-input">
          Universal safety input
        </label>
        <div className="smart-wrap">
          <input
            id="smart-input"
            className="smart-input"
            type="text"
            autoComplete="off"
            autoCorrect="off"
            spellCheck={false}
            placeholder={PLACEHOLDER}
            value={value}
            onPaste={onPaste}
            onChange={onChange}
          />
          <button
            type="button"
            className="ghost"
            onClick={() => {
              setValue("");
              setDemoId(null);
              setStopped(false);
              resetShareState();
            }}
          >
            Clear
          </button>
        </div>
        <p className="detect-line">
          Detected: <strong>{detected.label}</strong>
          {detected.tool ? ` → ${TOOLS.find((tool) => tool.id === detected.tool)?.name}` : ""}
        </p>
        <div className="demo-row">
          {DEMOS.map((demo) => (
            <button
              key={demo.id}
              type="button"
              className="pill-btn"
              onClick={() => applySafeInput(demo.value, demo.id)}
            >
              {demo.label}
            </button>
          ))}
        </div>
      </header>

      {stopped ? (
        <div className="stop-banner" role="alert">
          <strong>STOP</strong>
          <p>{STOP_MESSAGE}</p>
        </div>
      ) : null}

      {result ? (
        <section className="panel result-panel" aria-live="polite">
          <div className="result-head">
            <div>
              <p className="eyebrow">Built-in instant local quick-check</p>
              <h2>Safety breakdown</h2>
            </div>
            <div className="badge-row">
              {result.fictionalDemo ? <span className="pill warn">FICTIONAL DEMO</span> : null}
              <span className="pill">{result.detected.label}</span>
              <span className="pill">{result.checkedAt}</span>
            </div>
          </div>
          <p className={verdictClass(result.verdict)}>{result.verdict}</p>
          <p className="kid">{result.kidSummary}</p>
          <p className="route-line">
            Routed to <strong>{result.routeLabel}</strong>
          </p>
          <p className="mono">{result.displayValue}</p>
          <div className="finding-list">
            {result.bullets.map((bullet, index) => (
              <div className="finding" key={`bullet-${index}-${bullet}`}>
                <span className="pill tiny">Check</span>
                <p>{bullet}</p>
              </div>
            ))}
          </div>
          <details className="tech">
            <summary>Technical details</summary>
            <div className="finding-list">
              {result.technical.map((line, index) => (
                <div className="finding" key={`tech-${index}-${line}`}>
                  <span className="pill tiny">Local</span>
                  <p>{line}</p>
                </div>
              ))}
            </div>
          </details>
          <div className="actions">
            <button type="button" className="primary" onClick={downloadCard}>
              Export 1200×675 PNG card
            </button>
            <button type="button" className="ghost" onClick={copySummary}>
              {copyState === "copied" ? "Summary copied" : "Copy summary"}
            </button>
          </div>
          {copyState === "failed" ? <p className="muted">Clipboard copy was blocked by the browser.</p> : null}
          {exportError ? <p className="muted">{exportError}</p> : null}
          <p className="muted">NFA · Research aid only</p>
        </section>
      ) : null}

      <section className="panel">
        <div className="section-head">
          <h2>5-tool launchpad</h2>
          <p>Pick the check that matches what you pasted. Live tools open in a new tab.</p>
        </div>
        <div className="tool-grid">
          {TOOLS.map((tool) => (
            <article className="tool-card" key={tool.id}>
              <div className="badge-row">
                <span className="pill">{tool.badge}</span>
                <span className={tool.status === "Live" ? "pill ok" : "pill"}>{tool.status}</span>
              </div>
              <h3>{tool.name}</h3>
              <p className="best">{tool.bestFor}</p>
              <p>{tool.blurb}</p>
              <div className="actions">
                <button type="button" className="primary" onClick={() => setActiveTool(tool.id)}>
                  Open in hub
                </button>
                {tool.href ? (
                  <a className="ghost link-btn" href={tool.href} target="_blank" rel="noopener noreferrer">
                    Launch live tool
                  </a>
                ) : null}
              </div>
            </article>
          ))}
        </div>
      </section>

      <section className="panel">
        <div className="tabs" role="tablist" aria-label="Safety tools">
          {TOOLS.map((tool) => (
            <button
              key={tool.id}
              id={`tab-${tool.id}`}
              type="button"
              role="tab"
              aria-selected={activeTool === tool.id}
              aria-controls={`panel-${tool.id}`}
              tabIndex={activeTool === tool.id ? 0 : -1}
              className={activeTool === tool.id ? "tab active" : "tab"}
              onClick={() => setActiveTool(tool.id)}
            >
              {tool.name}
            </button>
          ))}
        </div>
        <ToolPanel id={activeTool} result={result} />
      </section>

      <section className="panel">
        <h2>30-Second Crypto Safety Checklist</h2>
        <div className="finding-list">
          {CHECKLIST.map((item, index) => (
            <div className="finding" key={item.title}>
              <span className="pill gold">{index + 1}</span>
              <div>
                <strong>{item.title}</strong>
                <p>{item.detail}</p>
              </div>
            </div>
          ))}
        </div>
      </section>

      <section className="panel">
        <h2>Costco Cat community</h2>
        <p>
          Official site:{" "}
          <a href="https://www.costcocat.com" target="_blank" rel="noopener noreferrer">
            https://www.costcocat.com
          </a>
        </p>
        <p>
          Official Solana contract, copied from the official site:{" "}
          <span className="mono">EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH</span>
        </p>
        <p className="muted">
          Community chat and guides live on the official Costco Cat channels linked from that site.
          Type the address yourself. Do not trust a contract sent in a DM.
        </p>
      </section>

      <footer className="footer">
        <p>NFA · Research aid only. Always do your own research.</p>
        <p>Not affiliated with Costco Wholesale.</p>
        <p>100% read-only. This hub never asks for a wallet connection, seed phrase, or private key.</p>
      </footer>
    </div>
  );
}

function ToolPanel({ id, result }: { id: ToolId; result: QuickCheckResult | null }) {
  const tool = TOOLS.find((item) => item.id === id) ?? TOOLS[0]!;
  return (
    <div className="tool-panel" role="tabpanel" id={`panel-${id}`} aria-labelledby={`tab-${id}`}>
      <h2>{tool.name}</h2>
      <p>{tool.blurb}</p>
      {id === "rug-check" ? (
        <p>
          Paste a Solana mint in the hero bar, then launch the live 15-second scorecard for mint
          authority, freeze authority, liquidity, and holder flags.
        </p>
      ) : null}
      {id === "copycat" ? (
        <p>
          Paste a $TICKER or Solana CA. The hub reminds you that names collide, then you compare the
          full contract with the official source.
        </p>
      ) : null}
      {id === "wallet" ? (
        <p>
          Paste a public Solana or 0x address. Review leftover token delegates and unlimited
          approvals in a wallet app you already trust. This page never connects.
        </p>
      ) : null}
      {id === "xray" ? (
        <p>
          URL checks are local-only: punycode, homoglyphs, typosquats, @ tricks, shorteners, and
          claim-page wording. The hub does not visit the site.
        </p>
      ) : null}
      {id === "academy" ? (
        <p>
          Practice the same habits in the live academy: slow down, verify the contract, and never
          type secret words into a helper.
        </p>
      ) : null}
      {result && result.tool === id ? (
        <p className="route-line">Current hero input is routed here: {result.displayValue}</p>
      ) : null}
      {tool.href ? (
        <a className="primary link-btn" href={tool.href} target="_blank" rel="noopener noreferrer">
          Launch {tool.name}
        </a>
      ) : (
        <p className="muted">This tool runs inside the hub with local checks only.</p>
      )}
    </div>
  );
}
