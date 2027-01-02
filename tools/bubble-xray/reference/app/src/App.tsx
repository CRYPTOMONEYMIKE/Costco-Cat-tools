import { useEffect, useMemo, useRef, useState } from "react";
import BubbleMap from "./components/BubbleMap";
import { formatNumber, formatPct, formatUsd, shortenAddress, solscanAccountUrl, solscanTokenUrl, utcStamp } from "./lib/format";
import { extractMint, mintValidationError } from "./lib/mint";
import { buildDemoScan, PRESETS, type Preset } from "./lib/presets";
import { scanLiveMint } from "./lib/scan";
import { detectSecret, guardIncomingText, STOP_MESSAGES } from "./lib/stopGuard";
import { readLastMint, writeLastMint } from "./lib/storage";
import { buildPlainSummary, copyText } from "./lib/summary";
import type { HolderNode, ScanResult } from "./lib/types";
import { buildTechnicalNotes, buildVerdict, HONEST_LIMIT } from "./lib/verdict";
import { downloadXrayPng } from "./lib/exportCard";

function roleLabel(node: HolderNode): string {
  if (node.role === "infra") return node.label?.name || "Pool / locker / exchange";
  if (node.role === "cluster") return `Linked cluster ${(node.clusterIndex ?? 0) + 1}`;
  return "Regular top holder";
}

export default function App() {
  const [mintInput, setMintInput] = useState("");
  const [status, setStatus] = useState<"idle" | "loading" | "ready" | "error">("idle");
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<ScanResult | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [stopMessage, setStopMessage] = useState<string | null>(null);
  const [copyState, setCopyState] = useState<string | null>(null);
  const [activePreset, setActivePreset] = useState<string | null>(null);
  const scanSeqRef = useRef(0);
  const abortRef = useRef<AbortController | null>(null);
  const copyTimerRef = useRef<number | null>(null);

  const selected = useMemo(
    () => result?.analysis.nodes.find((node) => node.id === selectedId) ?? null,
    [result, selectedId],
  );

  useEffect(() => {
    const last = readLastMint();
    if (last && !detectSecret(last)) setMintInput(last);
    return () => {
      scanSeqRef.current += 1;
      abortRef.current?.abort();
      abortRef.current = null;
      if (copyTimerRef.current != null) {
        window.clearTimeout(copyTimerRef.current);
        copyTimerRef.current = null;
      }
    };
  }, []);

  function flashStatus(message: string) {
    setCopyState(message);
    if (copyTimerRef.current != null) window.clearTimeout(copyTimerRef.current);
    copyTimerRef.current = window.setTimeout(() => {
      setCopyState(null);
      copyTimerRef.current = null;
    }, 2400);
  }

  function bumpScan(): number {
    scanSeqRef.current += 1;
    abortRef.current?.abort();
    abortRef.current = null;
    return scanSeqRef.current;
  }

  function triggerStop(raw: string) {
    const guard = guardIncomingText(raw);
    bumpScan();
    setMintInput("");
    setStopMessage(guard.message ?? STOP_MESSAGES.seed);
    setStatus((current) => (current === "loading" ? "idle" : current));
  }

  async function runLiveScan(mint: string, presetId: string | null) {
    const seq = bumpScan();
    const controller = new AbortController();
    abortRef.current = controller;
    setStatus("loading");
    setError(null);
    setActivePreset(presetId);
    setSelectedId(null);
    try {
      const next = await scanLiveMint(mint, controller.signal);
      if (seq !== scanSeqRef.current) return;
      setResult(next);
      setStatus("ready");
      writeLastMint(mint);
    } catch (err) {
      if (seq !== scanSeqRef.current) return;
      if (err instanceof DOMException && err.name === "AbortError") return;
      setStatus("error");
      setError(err instanceof Error ? err.message : "Scan failed.");
    }
  }

  function runDemo(presetId: string | null) {
    bumpScan();
    setActivePreset(presetId);
    setSelectedId(null);
    setError(null);
    setResult(buildDemoScan());
    setStatus("ready");
  }

  function submitScan() {
    if (stopMessage) return;
    if (detectSecret(mintInput)) {
      triggerStop(mintInput);
      return;
    }
    const problem = mintValidationError(mintInput);
    if (problem) {
      setError(problem);
      setStatus("error");
      return;
    }
    const mint = extractMint(mintInput);
    if (!mint) return;
    setMintInput(mint);
    void runLiveScan(mint, null);
  }

  function choosePreset(preset: Preset) {
    setStopMessage(null);
    setMintInput(preset.live ? preset.mint : "");
    if (preset.live) void runLiveScan(preset.mint, preset.id);
    else runDemo(preset.id);
  }

  async function onCopySummary() {
    if (!result) return;
    const ok = await copyText(buildPlainSummary(result));
    flashStatus(ok ? "Summary copied" : "Copy failed — select the text manually");
  }

  async function onExport() {
    if (!result) return;
    try {
      await downloadXrayPng(result);
    } catch {
      flashStatus("PNG export failed");
    }
  }

  const verdict = result
    ? buildVerdict(result.analysis, {
        holdersMissing: result.holdersMissing,
        graphEmpty: result.graphEmpty,
        graphFailed: result.graphFailed,
      })
    : null;

  return (
    <div className="app">
      <header className="hero">
        <p className="eyebrow">Costco Cat research aid</p>
        <h1>Holder Bubble Map &amp; Bundle X-Ray</h1>
        <p className="lede">
          Paste a Solana mint and see whether “100 holders” is actually one linked group.
          Pools and lockers stay labeled so they are not mistaken for insiders.
        </p>
      </header>

      {stopMessage ? (
        <div className="stop-banner" role="alert">
          <strong>STOP.</strong> {stopMessage}
          <button type="button" onClick={() => setStopMessage(null)}>
            Dismiss
          </button>
        </div>
      ) : null}

      <section className="panel scan-panel">
        <label htmlFor="mint-input">Solana token mint</label>
        <div className="scan-row">
          <input
            id="mint-input"
            name="mint"
            autoComplete="off"
            autoCorrect="off"
            spellCheck={false}
            inputMode="text"
            placeholder="Paste a mint address"
            value={mintInput}
            onPaste={(event) => {
              const text = event.clipboardData.getData("text");
              const combined = `${mintInput.slice(0, event.currentTarget.selectionStart ?? mintInput.length)}${text}${mintInput.slice(event.currentTarget.selectionEnd ?? mintInput.length)}`;
              if (detectSecret(text) || detectSecret(combined)) {
                event.preventDefault();
                triggerStop(detectSecret(text) ? text : combined);
              }
            }}
            onChange={(event) => {
              const value = event.target.value;
              if (detectSecret(value)) {
                triggerStop(value);
                return;
              }
              setMintInput(value);
            }}
            onKeyDown={(event) => {
              if (event.key === "Enter") submitScan();
            }}
          />
          <button type="button" className="primary" onClick={submitScan} disabled={status === "loading"}>
            {status === "loading" ? "Scanning…" : "Scan mint"}
          </button>
        </div>
        <div className="preset-row" role="group" aria-label="Sample scenarios">
          {PRESETS.map((preset) => (
            <button
              key={preset.id}
              type="button"
              className={activePreset === preset.id ? "preset active" : "preset"}
              onClick={() => choosePreset(preset)}
              title={preset.hint}
            >
              {preset.label}
            </button>
          ))}
        </div>
        <p className="hint">Live scans use free RugCheck and DexScreener endpoints in your browser. No wallet connect.</p>
      </section>

      {error ? (
        <div className="panel error-panel" role="alert">
          {error}
        </div>
      ) : null}

      {result && verdict ? (
        <>
          <section className="panel verdict-panel">
            <div className="token-head">
              <div>
                <h2>
                  {result.name} <span>{result.symbol}</span>
                </h2>
                <p className="mint-line">
                  {result.source === "demo" ? (
                    <span>{shortenAddress(result.mint, 6)}</span>
                  ) : (
                    <a href={solscanTokenUrl(result.mint)} target="_blank" rel="noreferrer">
                      {shortenAddress(result.mint, 6)}
                    </a>
                  )}
                  {result.source === "demo" ? " · offline demo" : " · live scan"}
                  {" · "}
                  {utcStamp(new Date(result.scannedAt))}
                </p>
              </div>
              <div className="action-row">
                <button type="button" onClick={() => void onCopySummary()}>
                  Copy summary
                </button>
                <button type="button" className="primary" onClick={() => void onExport()}>
                  Download X-Ray PNG
                </button>
              </div>
            </div>
            <p className="copy-state" aria-live="polite">
              {copyState ?? ""}
            </p>
            <p className="verdict">{verdict}</p>
            <p className="limit-note">{HONEST_LIMIT}</p>
            <div className="stat-grid">
              <article>
                <span>Top cluster</span>
                <strong>{formatPct(result.analysis.topClusterPct)}</strong>
              </article>
              <article>
                <span>Linked wallets</span>
                <strong>{result.analysis.linkedWalletCount}</strong>
              </article>
              <article>
                <span>Top-10 ex-LP</span>
                <strong>{formatPct(result.analysis.top10ExInfraPct)}</strong>
              </article>
              <article>
                <span>Liquidity</span>
                <strong>{result.market.liquidityUsd > 0 ? formatUsd(result.market.liquidityUsd) : "None reported"}</strong>
              </article>
              <article>
                <span>Price</span>
                <strong>{formatUsd(result.market.priceUsd, 6)}</strong>
              </article>
              <article>
                <span>24h volume</span>
                <strong>{formatUsd(result.market.volume24h)}</strong>
              </article>
            </div>
            {result.warnings.length > 0 ? (
              <ul className="warnings">
                {result.warnings.map((warning) => (
                  <li key={warning}>{warning}</li>
                ))}
              </ul>
            ) : null}
            <details className="tech">
              <summary>Technical breakdown</summary>
              <ul>
                {buildTechnicalNotes(result.analysis, result.report, result.market).map((note) => (
                  <li key={note}>{note}</li>
                ))}
                <li>Market cap: {formatUsd(result.market.marketCap)}</li>
                <li>Holders reported: {formatNumber(result.report?.totalHolders ?? null)}</li>
              </ul>
            </details>
          </section>

          <section className="panel map-panel">
            <div className="section-head">
              <h2>Bubble map</h2>
              <p>Bubble size is share of supply. Lines connect wallets that transferred with each other.</p>
            </div>
            {result.analysis.nodes.length > 0 ? (
              <BubbleMap analysis={result.analysis} selectedId={selectedId} onSelect={setSelectedId} />
            ) : (
              <p className="empty">No holder bubbles to draw for this mint.</p>
            )}
          </section>

          <section className="split">
            <article className="panel inspector">
              <h2>Wallet inspector</h2>
              {selected ? (
                <Inspector
                  node={selected}
                  priceUsd={result.market.priceUsd}
                  simulated={result.source === "demo"}
                  onCopy={async () => {
                    const ok = await copyText(selected.address);
                    flashStatus(ok ? "Address copied" : "Copy failed");
                  }}
                />
              ) : (
                <p className="empty">Tap a bubble or a table row to inspect a wallet.</p>
              )}
            </article>

            <article className="panel table-panel">
              <h2>Holders &amp; clusters</h2>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Wallet</th>
                      <th>Role</th>
                      <th>Supply</th>
                    </tr>
                  </thead>
                  <tbody>
                    {result.analysis.nodes.map((node) => (
                      <tr key={node.id}>
                        <td>
                          <button
                            type="button"
                            className={selectedId === node.id ? "row-btn active" : "row-btn"}
                            onClick={() => setSelectedId(node.id)}
                          >
                            {shortenAddress(node.address, 4)}
                          </button>
                        </td>
                        <td>{roleLabel(node)}</td>
                        <td>{formatPct(node.pct)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </article>
          </section>
        </>
      ) : (
        <section className="panel empty-panel">
          <h2>Start with a sample</h2>
          <p>
            Try Live JUP, Live USDC, or the offline simulated bundled cluster. The demo works even if a free API is busy.
          </p>
        </section>
      )}

      <footer className="footer">
        <p>NFA · Research aid only. Not affiliated with Costco Wholesale.</p>
        <p>Free public data can lag, rate-limit, or omit CEX-funded links.</p>
      </footer>
    </div>
  );
}

function Inspector({
  node,
  priceUsd,
  simulated,
  onCopy,
}: {
  node: HolderNode;
  priceUsd: number | null;
  simulated: boolean;
  onCopy: () => void;
}) {
  const usd =
    priceUsd != null && node.uiAmount != null ? priceUsd * node.uiAmount : null;
  return (
    <div className="inspector-body">
      <p className="role-pill">{roleLabel(node)}</p>
      {simulated ? <p className="sim-badge">Simulated</p> : null}
      <p className="addr-full">{node.address}</p>
      {simulated ? (
        <p className="hint">Simulated wallet. This offline preset does not link to Solscan.</p>
      ) : null}
      <div className="action-row">
        <button type="button" onClick={onCopy}>
          Copy address
        </button>
        {simulated ? null : (
          <a className="button-link" href={solscanAccountUrl(node.address)} target="_blank" rel="noreferrer">
            Open Solscan
          </a>
        )}
      </div>
      <dl>
        <div>
          <dt>Supply</dt>
          <dd>{formatPct(node.pct, 2)}</dd>
        </div>
        <div>
          <dt>Est. USD</dt>
          <dd>{formatUsd(usd)}</dd>
        </div>
        <div>
          <dt>Cluster</dt>
          <dd>{node.clusterId ? `Cluster ${(node.clusterIndex ?? 0) + 1}` : "None"}</dd>
        </div>
        <div>
          <dt>Linked wallets</dt>
          <dd>{node.linkedIds.length}</dd>
        </div>
      </dl>
      {node.linkedIds.length > 0 ? (
        <ul className="linked-list">
          {node.linkedIds.map((id) => (
            <li key={id}>{shortenAddress(id, 4)}</li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
