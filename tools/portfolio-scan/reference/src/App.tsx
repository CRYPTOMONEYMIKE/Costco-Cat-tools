import { useEffect, useMemo, useRef, useState } from "react";
import { isSolanaPublicKey } from "./lib/base58";
import { exportLivesCard } from "./lib/card";
import { DEMO_PRESETS, scanDemoPreset } from "./lib/presets";
import { scanLiveWallet } from "./lib/scan";
import { formatPct, formatUsd } from "./lib/score";
import { inspectSecretInput, guardIncomingText, isPartialPublicAddress } from "./lib/stopGuard";
import { readLastWallet, writeLastWallet } from "./lib/storage";
import { buildPlainTextSummary, copyText } from "./lib/summaryText";
import type { PortfolioScanResult, RiskBucket, ScoredToken } from "./lib/types";

type SortKey = "value" | "risk" | "lp" | "symbol";
type FilterKey = "all" | RiskBucket;

const RISK_ORDER: Record<RiskBucket, number> = { high: 0, caution: 1, safe: 2 };

function shortMint(mint: string): string {
  return `${mint.slice(0, 4)}…${mint.slice(-4)}`;
}

function bucketLabel(bucket: RiskBucket): string {
  if (bucket === "safe") return "Safe / Established";
  if (bucket === "caution") return "Caution";
  return "High-Risk / Rugged / Dead";
}

export function App() {
  const [wallet, setWallet] = useState("");
  const [stopMessage, setStopMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<PortfolioScanResult | null>(null);
  const [filter, setFilter] = useState<FilterKey>("all");
  const [sortKey, setSortKey] = useState<SortKey>("risk");
  const [query, setQuery] = useState("");
  const [copyStatus, setCopyStatus] = useState("");
  const scanSeqRef = useRef(0);
  const abortRef = useRef<AbortController | null>(null);
  const stopHoldRef = useRef(false);
  const stopMessageRef = useRef<string | null>(null);
  const stopDrainUntilRef = useRef(0);

  useEffect(() => {
    const last = readLastWallet();
    if (last && isSolanaPublicKey(last)) setWallet(last);
    return () => {
      abortRef.current?.abort();
    };
  }, []);

  const visibleTokens = useMemo(() => {
    if (!result) return [];
    const q = query.trim().toLowerCase();
    const rows = result.tokens.filter((token) => {
      if (filter !== "all" && token.bucket !== filter) return false;
      if (!q) return true;
      return `${token.symbol} ${token.name} ${token.mint}`.toLowerCase().includes(q);
    });
    rows.sort((a, b) => {
      if (sortKey === "symbol") return a.symbol.localeCompare(b.symbol);
      if (sortKey === "lp") return (b.liquidityUsd ?? -1) - (a.liquidityUsd ?? -1);
      if (sortKey === "value") return (b.valueUsd ?? -1) - (a.valueUsd ?? -1);
      return RISK_ORDER[a.bucket] - RISK_ORDER[b.bucket] || (b.valueUsd ?? 0) - (a.valueUsd ?? 0);
    });
    return rows;
  }, [result, filter, sortKey, query]);

  function beginScan(): { seq: number; signal: AbortSignal } {
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    const seq = ++scanSeqRef.current;
    setBusy(true);
    setError(null);
    setCopyStatus("");
    return { seq, signal: controller.signal };
  }

  function finishIfCurrent(seq: number): boolean {
    return seq === scanSeqRef.current;
  }

  async function runLiveScan(address: string) {
    const trimmed = address.trim();
    const secret = inspectSecretInput(trimmed);
    if (secret.blocked) {
      setWallet("");
      setStopMessage(secret.message);
      return;
    }
    if (!isSolanaPublicKey(trimmed)) {
      setError("Paste a public Solana wallet address (32–44 base58 characters).");
      return;
    }
    const { seq, signal } = beginScan();
    try {
      const next = await scanLiveWallet(trimmed, signal);
      if (!finishIfCurrent(seq)) return;
      setResult(next);
      writeLastWallet(trimmed);
    } catch (err) {
      if (signal.aborted || !finishIfCurrent(seq)) return;
      const message = err instanceof Error ? err.message : "Scan failed.";
      setError(message);
    } finally {
      if (finishIfCurrent(seq)) setBusy(false);
    }
  }

  function runDemo(presetId: string) {
    const { seq } = beginScan();
    try {
      const next = scanDemoPreset(presetId);
      if (!finishIfCurrent(seq)) return;
      setResult(next);
      setFilter("all");
      setQuery("");
    } catch (err) {
      if (!finishIfCurrent(seq)) return;
      setError(err instanceof Error ? err.message : "Demo scan failed.");
    } finally {
      if (finishIfCurrent(seq)) setBusy(false);
    }
  }

  function applyStop(message: string) {
    abortRef.current?.abort();
    scanSeqRef.current += 1;
    stopHoldRef.current = true;
    stopMessageRef.current = message;
    stopDrainUntilRef.current = Date.now() + 1000;
    setBusy(false);
    setWallet("");
    setStopMessage(message);
  }

  function releaseStopHold() {
    stopHoldRef.current = false;
    stopMessageRef.current = null;
    setStopMessage(null);
  }

  function onPaste(event: React.ClipboardEvent<HTMLInputElement>) {
    const incoming = event.clipboardData.getData("text") ?? "";
    if (isSolanaPublicKey(incoming.trim())) {
      releaseStopHold();
      return;
    }
    const match = guardIncomingText(stopHoldRef.current ? "" : wallet, incoming);
    if (match.blocked) {
      event.preventDefault();
      applyStop(match.message);
    }
  }

  function onInput(event: React.FormEvent<HTMLInputElement>) {
    const value = event.currentTarget.value;
    if (stopHoldRef.current) {
      if (isSolanaPublicKey(value.trim())) {
        releaseStopHold();
        setWallet(value.trim());
        return;
      }
      if (Date.now() < stopDrainUntilRef.current) {
        event.preventDefault();
        setWallet("");
        return;
      }
      if (isPartialPublicAddress(value) && !inspectSecretInput(value).blocked) {
        setWallet(value);
        return;
      }
      event.preventDefault();
      setWallet("");
      return;
    }
    const match = inspectSecretInput(value);
    if (match.blocked) {
      event.preventDefault();
      applyStop(match.message);
      return;
    }
    setWallet(value);
  }

  async function onCopy() {
    if (!result) return;
    const ok = await copyText(buildPlainTextSummary(result));
    setCopyStatus(ok ? "Summary copied to the clipboard." : "Copy failed. Select the summary text and copy it manually.");
  }

  async function onExport() {
    if (!result) return;
    try {
      await exportLivesCard(result);
      setCopyStatus("Lives Left PNG card downloaded.");
    } catch {
      setCopyStatus("PNG export failed in this browser.");
    }
  }

  return (
    <div className="page">
      <a className="skip" href="#scan-panel">
        Skip to scanner
      </a>
      <header className="hero">
        <div className="brand-row">
          <CatMark />
          <div>
            <p className="eyebrow">Read-only · no wallet connect</p>
            <h1>Costco Cat Portfolio Rug-Exposure Scan</h1>
          </div>
        </div>
        <p className="lede">
          Paste any public Solana wallet, or open a demo bag, and scan every held token at once. See
          rugged, dead, thin-LP, and Token-2022 / authority / insider flags, plus a Wallet Health
          Grade and a shareable Lives Left card.
        </p>
      </header>

      <main>
        <section className="panel" id="scan-panel" aria-labelledby="scan-heading">
          <h2 id="scan-heading">Scan a public wallet</h2>
          <form
            className="scan-form"
            onSubmit={(event) => {
              event.preventDefault();
              void runLiveScan(wallet);
            }}
          >
            <label htmlFor="wallet-input">Public Solana address</label>
            <div className="scan-row">
              <input
                id="wallet-input"
                name="wallet"
                autoComplete="off"
                autoCorrect="off"
                spellCheck={false}
                inputMode="text"
                placeholder="Paste a public address, never a seed or private key"
                value={wallet}
                onPaste={onPaste}
                onChange={onInput}
                aria-describedby="wallet-help"
              />
              <button type="submit" className="primary" disabled={busy}>
                {busy ? "Scanning…" : "Scan wallet"}
              </button>
            </div>
            <p id="wallet-help" className="help">
              100% read-only. This app never asks you to connect a wallet. Seed phrases and private
              keys are blocked before they can land in the field. Live scans send only the public
              address to this app&apos;s proxy, which queries Solana RPC, DexScreener, and RugCheck.
              If the proxy is unavailable, the browser may contact those public APIs directly.
            </p>
          </form>

          {stopMessage ? (
            <div className="stop-banner" role="alert">
              <p>{stopMessage}</p>
              <button
                type="button"
                onClick={() => {
                  stopHoldRef.current = false;
                  stopMessageRef.current = null;
                  setStopMessage(null);
                }}
              >
                Dismiss
              </button>
            </div>
          ) : null}

          {error ? (
            <p className="error" role="alert">
              {error}
            </p>
          ) : null}

          <div className="presets" role="group" aria-label="Demo portfolios">
            {DEMO_PRESETS.map((preset) => (
              <button
                key={preset.id}
                type="button"
                className={result?.presetId === preset.id ? "preset active" : "preset"}
                onClick={() => runDemo(preset.id)}
              >
                <strong>{preset.name}</strong>
                <span>{preset.blurb}</span>
              </button>
            ))}
          </div>
        </section>

        {result ? <Results result={result} tokens={visibleTokens} filter={filter} sortKey={sortKey} query={query} onFilter={setFilter} onSort={setSortKey} onQuery={setQuery} onCopy={() => void onCopy()} onExport={() => void onExport()} copyStatus={copyStatus} /> : (
          <section className="panel empty">
            <h2>Ready when you are</h2>
            <p>
              Try <strong>Degen Trench Survivor</strong> for a mixed bag, <strong>Clean Blue-Chip Portfolio</strong> for a Grade A baseline, or paste a public wallet to run a live scan.
            </p>
          </section>
        )}
      </main>

      <footer className="site-footer">
        <p>NFA · Research aid only. Not affiliated with Costco Wholesale.</p>
        <p>
          Prices from DexScreener. Risk flags from RugCheck when available. Live scans prefer the
          built-in read-only proxy so the wallet address is not sent from the browser unless that
          proxy is unavailable.
        </p>
      </footer>
    </div>
  );
}

function Results(props: {
  result: PortfolioScanResult;
  tokens: ScoredToken[];
  filter: FilterKey;
  sortKey: SortKey;
  query: string;
  onFilter: (value: FilterKey) => void;
  onSort: (value: SortKey) => void;
  onQuery: (value: string) => void;
  onCopy: () => void;
  onExport: () => void;
  copyStatus: string;
}) {
  const { result } = props;
  return (
    <>
      <section className="panel summary-panel" aria-labelledby="summary-heading">
        <div className="grade-row">
          <div className={`grade-badge grade-${result.grade}`} aria-label={`Wallet Health Grade ${result.grade}`}>
            {result.grade}
          </div>
          <div>
            <h2 id="summary-heading">Wallet Health Grade {result.grade}</h2>
            <p className="lives" aria-live="polite">
              {result.livesLeft} / 9 Lives Left
            </p>
          </div>
        </div>
        <LivesMeter lives={result.livesLeft} />
        <p className="kid-summary">{result.summary}</p>
        <p className="scan-meta">
          Scanned {result.stats.scanned} token{result.stats.scanned === 1 ? "" : "s"}
          {" · "}
          skipped {result.stats.skippedDust} as dust/spam
          {result.stats.skippedOverflow > 0 ? ` · ${result.stats.skippedOverflow} extra holdings over the scan cap` : ""}
          {result.source === "demo" ? " · Simulated demo data" : ""}
        </p>
        {result.notes.map((note) => (
          <p key={note} className="help">
            {note}
          </p>
        ))}
        <ExposureBar result={result} />
        <div className="share-row">
          <button type="button" className="primary" onClick={props.onExport}>
            Download Lives Left PNG
          </button>
          <button type="button" onClick={props.onCopy}>
            Copy plain-text summary
          </button>
        </div>
        <p className="help" aria-live="polite">
          {props.copyStatus}
        </p>
      </section>

      <section className="panel" aria-labelledby="priority-heading">
        <h2 id="priority-heading">What to Check First</h2>
        {result.priorities.length === 0 ? (
          <p>No urgent flags in this scanned set. Still confirm large positions on a public explorer.</p>
        ) : (
          <ol className="priority-list">
            {result.priorities.map((item) => (
              <li key={`${item.rank}-${item.title}`}>
                <strong>{item.title}</strong>
                <span>{item.detail}</span>
              </li>
            ))}
          </ol>
        )}
      </section>

      <section className="panel" aria-labelledby="table-heading">
        <h2 id="table-heading">Token exposure</h2>
        <div className="table-tools">
          <label>
            Filter
            <select value={props.filter} onChange={(event) => props.onFilter(event.target.value as FilterKey)}>
              <option value="all">All buckets</option>
              <option value="safe">Safe / Established</option>
              <option value="caution">Caution</option>
              <option value="high">High-Risk / Rugged / Dead</option>
            </select>
          </label>
          <label>
            Sort
            <select value={props.sortKey} onChange={(event) => props.onSort(event.target.value as SortKey)}>
              <option value="risk">Risk first</option>
              <option value="value">USD value</option>
              <option value="lp">LP depth</option>
              <option value="symbol">Symbol</option>
            </select>
          </label>
          <label>
            Search
            <input
              value={props.query}
              onChange={(event) => props.onQuery(event.target.value)}
              placeholder="Symbol or mint"
            />
          </label>
        </div>

        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Token</th>
                <th>Risk</th>
                <th>USD value</th>
                <th>LP depth</th>
                <th>Reasons</th>
              </tr>
            </thead>
            <tbody>
              {props.tokens.map((token) => (
                <tr key={token.mint}>
                  <td data-label="Token">
                    <strong>{token.symbol}</strong>
                    <span className="muted">{token.name}</span>
                    {token.simulated ? (
                      <span className="badge simulated">Simulated</span>
                    ) : (
                      <a
                        href={`https://solscan.io/token/${token.mint}`}
                        target="_blank"
                        rel="noreferrer noopener"
                      >
                        {shortMint(token.mint)}
                      </a>
                    )}
                  </td>
                  <td data-label="Risk">
                    <span className={`badge ${token.bucket}`}>{bucketLabel(token.bucket)}</span>
                    {!token.rugcheckAvailable ? <span className="badge unavailable">RugCheck unavailable</span> : null}
                  </td>
                  <td data-label="USD value">{formatUsd(token.valueUsd)}</td>
                  <td data-label="LP depth">{formatUsd(token.liquidityUsd)}</td>
                  <td data-label="Reasons">
                    <div className="reason-tags">
                      {token.reasons.map((reason) => (
                        <span key={reason} className="tag">
                          {reason}
                        </span>
                      ))}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {props.tokens.length === 0 ? <p className="help">No tokens match this filter.</p> : null}
        </div>
      </section>
    </>
  );
}

function LivesMeter({ lives }: { lives: number }) {
  return (
    <div className="lives-meter" role="img" aria-label={`${lives} of 9 lives left`}>
      {Array.from({ length: 9 }, (_, index) => (
        <span key={index} className={index < lives ? "life on" : "life off"} />
      ))}
    </div>
  );
}

function ExposureBar({ result }: { result: PortfolioScanResult }) {
  const { exposure } = result;
  return (
    <div className="exposure">
      <div className="exposure-labels">
        <span>Safe {formatPct(exposure.safePct)}</span>
        <span>Caution {formatPct(exposure.cautionPct)}</span>
        <span>High-risk {formatPct(exposure.highPct)}</span>
      </div>
      <svg className="bar" viewBox="0 0 100 8" preserveAspectRatio="none" role="img" aria-label="Portfolio exposure breakdown">
        <rect className="seg safe" x="0" y="0" width={exposure.safePct} height="8" />
        <rect className="seg caution" x={exposure.safePct} y="0" width={exposure.cautionPct} height="8" />
        <rect className="seg high" x={exposure.safePct + exposure.cautionPct} y="0" width={exposure.highPct} height="8" />
      </svg>
      <p className="help">
        {formatUsd(exposure.totalUsd)} scanned value · {formatPct(result.valueAtRiskPct)} value at risk
      </p>
    </div>
  );
}

function CatMark() {
  return (
    <svg className="cat-mark" viewBox="0 0 64 64" aria-hidden="true">
      <circle cx="32" cy="34" r="22" fill="#f4efe4" />
      <path d="M14 24 L20 8 L28 22 Z" fill="#f4efe4" />
      <path d="M50 24 L44 8 L36 22 Z" fill="#f4efe4" />
      <circle cx="24" cy="34" r="3" fill="#0b1f3a" />
      <circle cx="40" cy="34" r="3" fill="#0b1f3a" />
      <path d="M32 38 L29 43 H35 Z" fill="#e31837" />
      <path d="M22 46 Q32 52 42 46" stroke="#0b1f3a" strokeWidth="2" fill="none" />
    </svg>
  );
}
