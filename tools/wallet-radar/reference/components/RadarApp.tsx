"use client";

import { useMemo, useRef, useState } from "react";
import { canvasToPngBlob, drawHealthCard } from "@/lib/card";
import { DEMO_PRESETS, type DemoId } from "@/lib/demos";
import { detectSecretMaterial, detectWalletInput, shortenAddress } from "@/lib/detect";
import { scanPublicWallet } from "@/lib/scan";
import { buildSummary, revokePlaybook } from "@/lib/summary";
import { EVM_CHAINS, type EvmChainId, type LookupOutcome, type ScanResult } from "@/lib/types";

const SAFETY_BANNER =
  "Read-only: paste a PUBLIC wallet address only. Never enter a seed phrase or private key.";

export function RadarApp() {
  const [input, setInput] = useState("");
  const [chainId, setChainId] = useState<EvmChainId>("1");
  const [busy, setBusy] = useState(false);
  const [stopWarning, setStopWarning] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<ScanResult | null>(null);
  const [copied, setCopied] = useState(false);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  const detected = useMemo(() => detectWalletInput(input), [input]);
  const showChain = !detected.blocked && detected.kind === "evm";

  function blockSecret(value: string): boolean {
    const secret = detectSecretMaterial(value);
    if (!secret) return false;
    setInput("");
    setResult(null);
    setError(null);
    setStopWarning(secret.message);
    return true;
  }

  function onInputChange(value: string) {
    setStopWarning(null);
    setError(null);
    if (blockSecret(value)) return;
    setInput(value);
  }

  async function runLiveLookup() {
    if (blockSecret(input)) return;
    const current = detectWalletInput(input);
    if (current.blocked) {
      setStopWarning(current.message);
      setInput("");
      return;
    }
    if (current.kind === "invalid") {
      setError(current.message);
      return;
    }

    setBusy(true);
    setError(null);
    setCopied(false);
    try {
      const outcome = await lookupWithFallback(current.address, current.kind === "evm" ? chainId : undefined);
      if (!outcome.ok) {
        setResult(null);
        setError(outcome.message);
        return;
      }
      setResult(outcome.result);
    } catch {
      setResult(null);
      setError("The lookup failed. Demo wallets still work, and you can retry the live check.");
    } finally {
      setBusy(false);
    }
  }

  function loadDemo(id: DemoId) {
    const demo = DEMO_PRESETS.find((item) => item.id === id);
    if (!demo) return;
    setStopWarning(null);
    setError(null);
    setCopied(false);
    setInput(demo.address);
    if (demo.result.chainId) setChainId(demo.result.chainId);
    setResult(demo.result);
  }

  async function copySummary() {
    if (!result) return;
    await navigator.clipboard.writeText(buildSummary(result));
    setCopied(true);
  }

  async function exportPng() {
    if (!result || !canvasRef.current) return;
    drawHealthCard(canvasRef.current, result);
    const blob = await canvasToPngBlob(canvasRef.current);
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `wallet-radar-${shortenAddress(result.address).replace("…", "-")}.png`;
    link.click();
    URL.revokeObjectURL(url);
  }

  const playbook = result ? revokePlaybook(result) : null;

  return (
    <div className="page">
      <a className="skip" href="#main">
        Skip to wallet check
      </a>
      <header className="hero">
        <p className="eyebrow">Costco Cat crypto safety</p>
        <h1>Wallet Drainer & Approval Radar</h1>
        <p className="lede">
          Paste a public Solana or EVM wallet. This page only reads public data and explains, in plain English,
          whether someone else may already be allowed to move tokens.
        </p>
      </header>

      <div className="banner" role="note">
        {SAFETY_BANNER}
      </div>

      {stopWarning ? (
        <div className="stop" role="alert">
          <strong>STOP.</strong> {stopWarning.replace(/^STOP\.\s*/, "")}
        </div>
      ) : null}

      <main id="main" className="panel">
        <form
          className="lookup"
          onSubmit={(event) => {
            event.preventDefault();
            void runLiveLookup();
          }}
        >
          <label htmlFor="wallet-input">Public wallet address</label>
          <input
            id="wallet-input"
            name="wallet"
            autoComplete="off"
            autoCorrect="off"
            spellCheck={false}
            inputMode="text"
            placeholder="Solana address or 0x…"
            value={input}
            aria-describedby="wallet-help"
            onChange={(event) => onInputChange(event.target.value)}
            onPaste={(event) => {
              const pasted =
                event.clipboardData.getData("text") || event.clipboardData.getData("text/plain");
              if (detectSecretMaterial(pasted)) {
                event.preventDefault();
                blockSecret(pasted);
              }
            }}
          />
          <p id="wallet-help" className="help">
            Auto-detects Solana vs 0x EVM. Live checks send only the public address to a public lookup.
          </p>

          {showChain ? (
            <fieldset className="chains">
              <legend>EVM chain</legend>
              <div className="chain-row">
                {EVM_CHAINS.map((chain) => (
                  <label key={chain.id} className={chainId === chain.id ? "chip active" : "chip"}>
                    <input
                      type="radio"
                      name="chain"
                      value={chain.id}
                      checked={chainId === chain.id}
                      onChange={() => setChainId(chain.id)}
                    />
                    {chain.label}
                  </label>
                ))}
              </div>
            </fieldset>
          ) : null}

          <button className="primary" type="submit" disabled={busy} aria-busy={busy}>
            {busy ? "Checking public data…" : "Check wallet"}
          </button>
        </form>

        <section className="demos" aria-label="Demo wallets">
          <h2>Try a demo first</h2>
          <div className="demo-grid">
            {DEMO_PRESETS.map((demo) => (
              <button key={demo.id} type="button" className="demo" onClick={() => loadDemo(demo.id)}>
                {demo.label}
              </button>
            ))}
          </div>
        </section>

        {error ? (
          <div className="error" role="alert">
            {error}
          </div>
        ) : null}

        {result ? (
          <section className="results" aria-live="polite">
            <div className="score-row">
              <div>
                <p className="eyebrow">{result.source === "demo" ? "Demo result" : "Live result"}</p>
                <h2>
                  Grade {result.grade} · {result.score}/100
                </h2>
                <p>
                  {shortenAddress(result.address)} · {result.chainLabel}
                </p>
              </div>
              <div className={`grade grade-${result.grade}`}>{result.grade}</div>
            </div>

            <p className="status">{result.statusMessage}</p>
            <p className="plain">
              {result.findings.length === 0
                ? "No risky delegates/approvals found"
                : `${result.findings.length} finding${result.findings.length === 1 ? "" : "s"} ${
                    result.findings.length === 1 ? "needs" : "need"
                  } a closer look.`}
            </p>

            <ul className="counts">
              <li>Risky delegates / traps: {result.riskyDelegateCount}</li>
              <li>Risky approvals: {result.riskyApprovalCount}</li>
              <li>Empty reclaimable accounts: {result.emptyReclaimableCount}</li>
            </ul>

            {result.findings.length > 0 ? (
              <ol className="findings">
                {result.findings.map((finding) => (
                  <li key={finding.id} className={`finding ${finding.severity}`}>
                    <h3>{finding.title}</h3>
                    <p>{finding.plainEnglish}</p>
                    <details>
                      <summary>Technical receipts</summary>
                      <dl>
                        {finding.receipts.map((receipt) => (
                          <div key={`${finding.id}-${receipt.label}`}>
                            <dt>{receipt.label}</dt>
                            <dd>{receipt.value}</dd>
                          </div>
                        ))}
                      </dl>
                    </details>
                  </li>
                ))}
              </ol>
            ) : null}

            {result.notes.length > 0 ? (
              <ul className="notes">
                {result.notes.map((note) => (
                  <li key={note}>{note}</li>
                ))}
              </ul>
            ) : null}

            {playbook ? (
              <section className="playbook">
                <h2>{playbook.title}</h2>
                <ol>
                  {playbook.steps.map((step) => (
                    <li key={step}>{step}</li>
                  ))}
                </ol>
              </section>
            ) : null}

            <div className="actions">
              <button type="button" className="primary" onClick={() => void exportPng()}>
                Download PNG health card
              </button>
              <button type="button" className="secondary" onClick={() => void copySummary()}>
                {copied ? "Summary copied" : "Copy summary"}
              </button>
            </div>
          </section>
        ) : null}
      </main>

      <footer className="footer">
        <p>NFA · Research aid only. This is not financial advice and not a guarantee that a wallet is safe.</p>
        <p>costcocat.com · 100% read-only · no wallet connect</p>
        <p>Not affiliated with Costco Wholesale.</p>
      </footer>

      <canvas ref={canvasRef} className="hidden-canvas" width={1200} height={675} aria-hidden="true" />
    </div>
  );
}

async function lookupWithFallback(address: string, chainId?: EvmChainId): Promise<LookupOutcome> {
  try {
    const response = await fetch("/api/scan", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ address, chainId }),
    });
    const payload = (await response.json()) as LookupOutcome;
    if (payload && typeof payload === "object" && "ok" in payload) {
      if (payload.ok || response.status !== 404) return payload;
    }
  } catch {
    // Fall through to browser public lookups.
  }
  return scanPublicWallet({ address, chainId, mode: "browser" });
}
