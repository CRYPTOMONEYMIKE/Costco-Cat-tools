"use client";

import { useMemo, useRef, useState } from "react";
import { isSolanaAddress, normalizeAddressInput, shortenAddress } from "@/lib/addresses";
import { compareAddresses } from "@/lib/diff";
import { DEMO_WALLETS, PASTE_FIXTURES, scanDemoWallet } from "@/lib/demos";
import { scanWalletLive } from "@/lib/rpc";
import { inspectSecretInput } from "@/lib/secretGuard";
import type { AddressDiffResult, CharDiffCell, ScanReport } from "@/lib/types";
import { downloadVerdictPng, renderVerdictCard } from "@/lib/verdictCard";

function CatMark() {
  return (
    <svg className="cat-mark" viewBox="0 0 64 64" aria-hidden="true">
      <rect width="64" height="64" rx="16" fill="#1a2230" />
      <path d="M14 28 L20 12 L28 24 Z" fill="#c5ccd6" />
      <path d="M50 28 L44 12 L36 24 Z" fill="#c5ccd6" />
      <circle cx="32" cy="34" r="16" fill="#d7dde6" />
      <circle cx="26" cy="33" r="2.2" fill="#1b2430" />
      <circle cx="38" cy="33" r="2.2" fill="#1b2430" />
      <path d="M32 37 l-2 3 h4 z" fill="#e31837" />
      <path d="M22 42 q10 6 20 0" stroke="#1b2430" strokeWidth="1.6" fill="none" />
      <rect x="18" y="46" width="28" height="6" rx="3" fill="#e31837" />
    </svg>
  );
}

function AddressCells({ cells }: { cells: CharDiffCell[] }) {
  return (
    <div className="addr-line" aria-hidden="false">
      {cells.map((cell, index) => (
        <span key={`${cell.char}-${index}`} className={`ch ${cell.kind}`}>
          {cell.char}
        </span>
      ))}
    </div>
  );
}

function verdictClass(verdict: ScanReport["verdict"] | AddressDiffResult["verdict"]) {
  if (verdict === "HIGH RISK" || verdict.startsWith("SPOOF")) return "high";
  if (verdict === "CAUTION" || verdict === "DIFFERENT ADDRESS") return "caution";
  if (verdict === "CLEAN" || verdict.startsWith("EXACT")) return "clean";
  return "";
}

function useGuardedField(initial = "") {
  const [value, setValue] = useState(initial);
  const [warning, setWarning] = useState("");

  function apply(next: string) {
    const result = inspectSecretInput(next);
    if (result.blocked) {
      setValue("");
      setWarning(result.message);
      return false;
    }
    setWarning("");
    setValue(next);
    return true;
  }

  return { value, setValue, warning, setWarning, apply };
}

export function PoisonRadarApp() {
  const walletField = useGuardedField("");
  const expectedField = useGuardedField("");
  const pastedField = useGuardedField("");
  const [report, setReport] = useState<ScanReport | null>(null);
  const [scanError, setScanError] = useState("");
  const [scanning, setScanning] = useState(false);
  const [activeDemo, setActiveDemo] = useState<string | null>(null);
  const [exportNote, setExportNote] = useState("");
  const abortRef = useRef<AbortController | null>(null);

  const diff = useMemo(() => {
    if (!expectedField.value.trim() || !pastedField.value.trim()) return null;
    return compareAddresses(expectedField.value, pastedField.value);
  }, [expectedField.value, pastedField.value]);

  function guardPaste(
    event: React.ClipboardEvent<HTMLInputElement>,
    apply: (value: string) => boolean,
  ) {
    const text = event.clipboardData.getData("text");
    const result = inspectSecretInput(text);
    if (result.blocked) {
      event.preventDefault();
      apply(text);
    }
  }

  async function runLiveScan() {
    setScanError("");
    setExportNote("");
    const raw = walletField.value;
    const secret = inspectSecretInput(raw);
    if (secret.blocked) {
      walletField.apply(raw);
      return;
    }
    const address = normalizeAddressInput(raw);
    if (!isSolanaAddress(address)) {
      setScanError("Enter a valid public Solana wallet address. Demo wallets work offline.");
      return;
    }

    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    setScanning(true);
    setActiveDemo(null);
    try {
      const next = await scanWalletLive(address, { signal: controller.signal });
      setReport(next);
    } catch (error) {
      if (controller.signal.aborted) {
        setScanError("Scan cancelled.");
      } else {
        setScanError(error instanceof Error ? error.message : "Scan failed.");
      }
    } finally {
      setScanning(false);
    }
  }

  function runDemo(id: (typeof DEMO_WALLETS)[number]["id"]) {
    abortRef.current?.abort();
    setScanError("");
    setExportNote("");
    const demo = DEMO_WALLETS.find((item) => item.id === id);
    if (!demo) return;
    walletField.apply(demo.wallet);
    setActiveDemo(id);
    setReport(scanDemoWallet(id));
  }

  async function exportCard() {
    if (!report) return;
    try {
      const blob = await renderVerdictCard(report);
      downloadVerdictPng(blob);
      setExportNote("Verdict card downloaded as PNG.");
    } catch (error) {
      setExportNote(error instanceof Error ? error.message : "PNG export failed.");
    }
  }

  return (
    <main className="shell">
      <section className="hero">
        <div className="brand-row">
          <CatMark />
          <div>
            <p className="eyebrow">Costco Cat Safety Tool</p>
            <h1>Poison Radar</h1>
          </div>
        </div>
        <p className="lede">
          Address poisoning is a copy-paste trick. A stranger sends a tiny transfer from a
          lookalike address that starts and ends like someone you actually paid. Later, a
          wallet history list can tempt you to copy the wrong one. This checker reads public
          history and shows the fake middle characters.
        </p>
        <div className="badge-row">
          <span className="pill safe">100% Read-Only • Never Connects Your Wallet</span>
          <span className="pill">No seed phrase, ever</span>
          <span className="pill">Works offline for demos and paste checks</span>
        </div>
      </section>

      <section className="panel" aria-labelledby="summary-heading">
        <h2 id="summary-heading">Plain-English Top Summary</h2>
        <div
          className={`status ${report ? verdictClass(report.verdict) : ""}`}
          role="status"
          aria-live="polite"
        >
          {report ? (
            <>
              <div className="verdict-chip">{report.verdict}</div>
              <h2>{report.headline}</h2>
              <p className="muted">
                Wallet {shortenAddress(report.wallet, 6)} · {report.scannedCount} transfers ·{" "}
                {report.spoofPairs.length} spoofs · {report.dustPingCount} dust pings
                {report.demoLabel ? ` · ${report.demoLabel}` : ""}
              </p>
              <ul className="tech-list">
                {report.technical.map((line) => (
                  <li key={line}>{line}</li>
                ))}
              </ul>
            </>
          ) : (
            <p className="muted">
              Scan a public wallet or tap a demo. You will get a kid-simple headline first,
              then the technical details.
            </p>
          )}
        </div>
      </section>

      <section className="panel" aria-labelledby="scan-heading">
        <h2 id="scan-heading">Live Read-Only Wallet Poisoning Scanner</h2>
        <p className="help">
          Looks at the last 25–40 public transactions. Flags tiny lookalike transfers and dust
          spam. Never asks you to connect or sign.
        </p>
        <label htmlFor="wallet-input">Public Solana wallet address</label>
        <input
          id="wallet-input"
          type="text"
          autoComplete="off"
          spellCheck={false}
          placeholder="Paste a public address only"
          value={walletField.value}
          onPaste={(event) => guardPaste(event, walletField.apply)}
          onChange={(event) => walletField.apply(event.target.value)}
        />
        {walletField.warning ? (
          <div className="warning" role="status">
            {walletField.warning}
          </div>
        ) : null}
        <div className="action-row" style={{ marginTop: 12 }}>
          <button className="btn primary" type="button" onClick={runLiveScan} disabled={scanning}>
            {scanning ? "Scanning…" : "Scan wallet history"}
          </button>
          <button
            className="btn ghost"
            type="button"
            onClick={() => abortRef.current?.abort()}
            disabled={!scanning}
          >
            Cancel scan
          </button>
          <button className="btn secondary" type="button" onClick={exportCard} disabled={!report}>
            Download verdict PNG
          </button>
        </div>
        {scanError ? (
          <div className="warning" role="status">
            {scanError}
          </div>
        ) : null}
        {exportNote ? (
          <p className="muted" role="status">
            {exportNote}
          </p>
        ) : null}

        <p className="help" style={{ marginTop: 16 }}>
          Try a built-in demo wallet — no network needed:
        </p>
        <div className="demo-row">
          {DEMO_WALLETS.map((demo) => (
            <button
              key={demo.id}
              className="btn ghost"
              type="button"
              aria-pressed={activeDemo === demo.id}
              onClick={() => runDemo(demo.id)}
            >
              {demo.buttonLabel}
            </button>
          ))}
        </div>
      </section>

      {report && report.spoofPairs.length > 0 ? (
        <section className="panel" aria-labelledby="spoof-heading">
          <h2 id="spoof-heading">Side-by-Side “Spot the Spoof” Character Diff</h2>
          <p className="help">
            Amber characters match at the start or end. Bright red characters are the middle
            that does not match. That is how the trick hides.
          </p>
          {report.spoofPairs.map((pair) => {
            const compared = compareAddresses(pair.realAddress, pair.spoofAddress);
            return (
              <article className="spoof-card" key={pair.spoofAddress}>
                <h3>
                  Lookalike of {shortenAddress(pair.realAddress, 6)} ·{" "}
                  {pair.match.prefixLength} start + {pair.match.suffixLength} end match
                </h3>
                <p className="muted">Real higher-value counterparty</p>
                <AddressCells cells={compared.expectedCells} />
                <p className="muted">Spoofed dust sender — do not copy</p>
                <AddressCells cells={compared.pastedCells} />
              </article>
            );
          })}
          <div className="legend">
            <span>Amber = matching prefix/suffix</span>
            <span>Red = different middle</span>
            <span>Green = other matching characters</span>
          </div>
        </section>
      ) : null}

      {report ? (
        <section className="panel" aria-labelledby="history-heading">
          <h2 id="history-heading">Scanned transfers</h2>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Direction</th>
                  <th>Counterparty</th>
                  <th>Amount</th>
                  <th>Flag</th>
                </tr>
              </thead>
              <tbody>
                {report.transfers.map((transfer) => (
                  <tr key={`${transfer.signature}-${transfer.counterparty}-${transfer.amount}`}>
                    <td>{transfer.direction}</td>
                    <td>{shortenAddress(transfer.counterparty, 6)}</td>
                    <td>
                      {transfer.amount} {transfer.asset}
                    </td>
                    <td>{transfer.dust ? "Dust / bait" : "Real value"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ) : null}

      <section className="panel" aria-labelledby="paste-heading">
        <h2 id="paste-heading">Before You Paste Address Diff Checker</h2>
        <p className="help">
          Works 100% offline. Paste the address you meant, then the address you are about to
          send to. Solana base58 and EVM 0x addresses both work.
        </p>
        <div className="grid-2">
          <div>
            <label htmlFor="expected-input">Expected Address</label>
            <input
              id="expected-input"
              type="text"
              autoComplete="off"
              spellCheck={false}
              value={expectedField.value}
              onPaste={(event) => guardPaste(event, expectedField.apply)}
              onChange={(event) => expectedField.apply(event.target.value)}
            />
            {expectedField.warning ? (
              <div className="warning" role="status">
                {expectedField.warning}
              </div>
            ) : null}
          </div>
          <div>
            <label htmlFor="pasted-input">Pasted Address</label>
            <input
              id="pasted-input"
              type="text"
              autoComplete="off"
              spellCheck={false}
              value={pastedField.value}
              onPaste={(event) => guardPaste(event, pastedField.apply)}
              onChange={(event) => pastedField.apply(event.target.value)}
            />
            {pastedField.warning ? (
              <div className="warning" role="status">
                {pastedField.warning}
              </div>
            ) : null}
          </div>
        </div>
        <div className="action-row" style={{ marginTop: 12 }}>
          <button
            className="btn ghost"
            type="button"
            onClick={() => {
              expectedField.apply(PASTE_FIXTURES.solanaReal);
              pastedField.apply(PASTE_FIXTURES.solanaSpoof);
            }}
          >
            Try a Solana spoof example
          </button>
          <button
            className="btn ghost"
            type="button"
            onClick={() => {
              expectedField.apply(PASTE_FIXTURES.evmReal);
              pastedField.apply(PASTE_FIXTURES.evmSpoof);
            }}
          >
            Try an EVM spoof example
          </button>
        </div>
        {diff ? (
          <div className={`status ${verdictClass(diff.verdict)}`} role="status" aria-live="polite">
            <h2>{diff.verdict}</h2>
            <p className="muted">{diff.explanation}</p>
            {diff.expectedCells.length > 0 ? (
              <div className="diff-board">
                <p className="muted">Expected</p>
                <AddressCells cells={diff.expectedCells} />
                <p className="muted">Pasted</p>
                <AddressCells cells={diff.pastedCells} />
              </div>
            ) : null}
          </div>
        ) : (
          <p className="muted">Fill both boxes to see the character-by-character verdict.</p>
        )}
      </section>

      <footer className="footer">
        <p>
          Poison Radar is a Costco Cat educational safety tool. It is not affiliated with
          Costco Wholesale. Always copy destinations from the recipient, then compare every
          character. Official Costco Cat info lives at{" "}
          <a href="https://costcocat.com">costcocat.com</a>.
        </p>
        <p>100% Read-Only • Never Connects Your Wallet · poison-radar.apps.grok.bot</p>
      </footer>
    </main>
  );
}
