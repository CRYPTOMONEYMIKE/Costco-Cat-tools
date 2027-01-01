"use client";

import { FormEvent, useEffect, useMemo, useRef, useState } from "react";
import { isTokenAddress, normalizeAddress, shortAddress } from "@/lib/addresses";
import { downloadBlob, renderVerdictCard } from "@/lib/exportCard";
import { formatPct, formatRatio, formatScore, formatUsd } from "@/lib/format";
import { scanLiveToken } from "@/lib/market";
import { analyzeTape } from "@/lib/score";
import { LIVE_EXAMPLES, SCENARIOS, getScenario } from "@/lib/scenarios";
import type { AnalysisResult } from "@/lib/types";

type Status = "idle" | "loading" | "ready" | "error";

export default function VolumeXrayApp() {
  const [mint, setMint] = useState("");
  const [status, setStatus] = useState<Status>("idle");
  const [error, setError] = useState("");
  const [result, setResult] = useState<AnalysisResult | null>(null);
  const [exporting, setExporting] = useState(false);
  const requestIdRef = useRef(0);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const scenario = params.get("scenario");
    const queryMint = params.get("mint");
    if (scenario && getScenario(scenario)) {
      runScenario(scenario);
      return;
    }
    if (queryMint) {
      setMint(queryMint);
      void runLive(queryMint);
    }
    return () => {
      abortRef.current?.abort();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const maxHist = useMemo(
    () => Math.max(1, ...(result?.histogram.map((bin) => bin.count) ?? [1])),
    [result],
  );

  function beginRequest(): { id: number; signal: AbortSignal } {
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    const id = ++requestIdRef.current;
    return { id, signal: controller.signal };
  }

  function runScenario(id: string) {
    const scenario = getScenario(id);
    if (!scenario) return;
    beginRequest();
    setError("");
    setStatus("ready");
    setMint("");
    const analysis = analyzeTape({
      trades: scenario.trades,
      market: scenario.market,
      source: "scenario",
      scenarioId: scenario.id,
      tokenLabel: scenario.tokenSymbol,
      tokenAddress: scenario.tokenAddress,
    });
    setResult(analysis);
    const url = new URL(window.location.href);
    url.searchParams.delete("mint");
    url.searchParams.set("scenario", id);
    window.history.replaceState({}, "", url);
  }

  async function runLive(raw: string) {
    const address = normalizeAddress(raw);
    if (!isTokenAddress(address)) {
      abortRef.current?.abort();
      requestIdRef.current += 1;
      setResult(null);
      setStatus("error");
      setError("Paste a Solana mint or an EVM token contract address.");
      return;
    }
    const { id, signal } = beginRequest();
    setStatus("loading");
    setError("");
    setResult(null);
    try {
      const live = await scanLiveToken(address, signal);
      if (id !== requestIdRef.current || signal.aborted) return;
      const analysis = analyzeTape({
        trades: live.trades,
        market: live.market,
        source: "live",
        tokenLabel: live.market.tokenSymbol,
        tokenAddress: live.market.tokenAddress,
        limitedTape: live.limitedTape,
      });
      setResult(analysis);
      setStatus("ready");
      const url = new URL(window.location.href);
      url.searchParams.delete("scenario");
      url.searchParams.set("mint", address);
      window.history.replaceState({}, "", url);
    } catch (err) {
      if (id !== requestIdRef.current || signal.aborted) return;
      setStatus("error");
      setError(err instanceof Error ? err.message : "Scan failed. Try again.");
    }
  }

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    void runLive(mint);
  }

  async function onExport() {
    if (!result) return;
    setExporting(true);
    try {
      const blob = await renderVerdictCard(result);
      downloadBlob(blob, `${result.tokenLabel.toLowerCase()}-volume-xray.png`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "PNG export failed.");
    } finally {
      setExporting(false);
    }
  }

  return (
    <div className="page">
      <header className="hero">
        <div className="brand">
          <CatMark />
          <div>
            <p className="eyebrow">Costco Cat Tools</p>
            <h1>Organic Volume &amp; Wash-Trade X-Ray</h1>
            <p className="lede">
              Paste a token contract and see whether the trading volume looks like a real crowd or a
              handful of bots painting the tape.
            </p>
          </div>
        </div>
        <p className="badge-readonly">100% Read-Only • No Wallet Needed</p>
      </header>

      <section className="panel scan-panel" aria-labelledby="scan-heading">
        <h2 id="scan-heading">Scan a token</h2>
        <form className="scan-form" onSubmit={onSubmit}>
          <label htmlFor="mint">Token contract address</label>
          <div className="scan-row">
            <input
              id="mint"
              name="mint"
              value={mint}
              onChange={(e) => setMint(e.target.value)}
              placeholder="Solana mint or 0x EVM contract"
              autoComplete="off"
              spellCheck={false}
              inputMode="text"
            />
            <button type="submit" className="btn primary" disabled={status === "loading"}>
              {status === "loading" ? "Scanning…" : "X-Ray volume"}
            </button>
          </div>
        </form>

        <div className="chip-block">
          <p className="chip-label">Live token examples</p>
          <div className="chips">
            {LIVE_EXAMPLES.map((example) => (
              <button
                key={example.id}
                type="button"
                className="chip"
                onClick={() => {
                  setMint(example.mint);
                  void runLive(example.mint);
                }}
              >
                {example.symbol} · {example.name}
              </button>
            ))}
          </div>
        </div>

        <div className="chip-block">
          <p className="chip-label">Built-in scenarios (works offline)</p>
          <div className="chips">
            {SCENARIOS.map((scenario) => (
              <button
                key={scenario.id}
                type="button"
                className="chip scenario"
                onClick={() => runScenario(scenario.id)}
              >
                {scenario.name}
              </button>
            ))}
          </div>
        </div>
        {error ? (
          <p className="error" role="alert">
            {error}
          </p>
        ) : null}
      </section>

      {status === "loading" ? (
        <p className="loading" aria-live="polite">
          Pulling the top pool and the last 300 trades…
        </p>
      ) : null}

      {result ? (
        <section className="results" aria-live="polite">
          <article className={`verdict verdict-${result.verdict}`}>
            <div>
              <p className="eyebrow">
                {result.source === "scenario" ? "Built-in scenario" : "Live scan"} · {result.tokenLabel}
              </p>
              <h2>{result.verdictLabel}</h2>
              <p className="plain">{result.plainEnglish}</p>
              <p className="tech">{result.technicalSummary}</p>
            </div>
            <div
              className="score-orb"
              aria-label={
                result.verdict === "insufficient"
                  ? "Organic score unavailable"
                  : `Organic score ${formatScore(result.organicScore)} out of 100`
              }
            >
              <span>{result.verdict === "insufficient" ? "—" : formatScore(result.organicScore)}</span>
              <small>/100</small>
            </div>
          </article>

          {result.limitedTape ? (
            <p className="limited-tape" role="status">
              Limited tape: fewer than 25 recent trades came back, so treat this X-ray as a first look.
            </p>
          ) : null}

          <div className="kpi-grid">
            <Kpi label="Organic Score" value={result.verdict === "insufficient" ? "—" : `${formatScore(result.organicScore)}/100`} />
            <Kpi label="Unique wallets / trades" value={`${result.uniqueWallets} / ${result.tradeCount}`} />
            <Kpi label="Top wallet share" value={formatPct(result.topWalletTradeShare)} />
            <Kpi label="Ping-pong pairs" value={String(result.pingPongPairs)} />
            <Kpi label="Vol / liq ratio" value={formatRatio(result.volLiqRatio)} />
          </div>

          {result.market ? (
            <section className="panel">
              <h3>Pool snapshot</h3>
              <dl className="market-grid">
                <div>
                  <dt>Token</dt>
                  <dd>
                    {result.market.tokenName} ({result.market.tokenSymbol})
                  </dd>
                </div>
                <div>
                  <dt>Chain / DEX</dt>
                  <dd>
                    {result.market.chainId} · {result.market.dexId}
                  </dd>
                </div>
                <div>
                  <dt>Top pool</dt>
                  <dd title={result.market.pairAddress}>{shortAddress(result.market.pairAddress, 6, 6)}</dd>
                </div>
                <div>
                  <dt>Liquidity</dt>
                  <dd>{formatUsd(result.market.liquidityUsd)}</dd>
                </div>
                <div>
                  <dt>Volume 5m / 1h / 6h / 24h</dt>
                  <dd>
                    {formatUsd(result.market.volume.m5)} · {formatUsd(result.market.volume.h1)} ·{" "}
                    {formatUsd(result.market.volume.h6)} · {formatUsd(result.market.volume.h24)}
                  </dd>
                </div>
                <div>
                  <dt>Buys / sells 24h</dt>
                  <dd>
                    {result.market.txns.h24.buys} / {result.market.txns.h24.sells}
                  </dd>
                </div>
              </dl>
            </section>
          ) : null}

          <section className="panel">
            <h3>Six wash-trade checks</h3>
            <div className="signal-list">
              {result.signals.map((signal) => (
                <article key={signal.id} className={`signal sev-${signal.severity}`}>
                  <header>
                    <h4>{signal.name}</h4>
                    <strong>{formatScore(signal.organicScore)}</strong>
                  </header>
                  <p className="signal-summary">{signal.summary}</p>
                  <p>{signal.detail}</p>
                </article>
              ))}
            </div>
          </section>

          <section className="panel">
            <div className="panel-head">
              <h3>Trade size distribution</h3>
              <p>Spikes of copy-paste sizes are a robot tell.</p>
            </div>
            <div className="histogram" role="img" aria-label="Trade size histogram">
              {result.histogram.length === 0 ? (
                <p>No trade sizes to chart.</p>
              ) : (
                result.histogram.map((bin) => (
                  <div key={bin.label} className={`hist-col${bin.spike ? " spike" : ""}`}>
                    <div className="hist-bar" style={{ height: `${Math.max(6, (bin.count / maxHist) * 140)}px` }} />
                    <span className="hist-count">{bin.count}</span>
                    {bin.spike ? <span className="hist-spike-label">Spike</span> : null}
                    <span className="hist-label">{bin.label}</span>
                  </div>
                ))
              )}
            </div>
          </section>

          <section className="panel">
            <h3>Top trader breakdown</h3>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Wallet</th>
                    <th>Buys</th>
                    <th>Sells</th>
                    <th>Total USD</th>
                    <th>Share of trades</th>
                    <th>Ping-pong</th>
                  </tr>
                </thead>
                <tbody>
                  {result.traders.slice(0, 15).map((row) => (
                    <tr key={row.wallet}>
                      <td title={row.wallet}>{shortAddress(row.wallet, 5, 5)}</td>
                      <td>{row.buys}</td>
                      <td>{row.sells}</td>
                      <td>{formatUsd(row.volumeUsd)}</td>
                      <td>{formatPct(row.tradeShare)}</td>
                      <td>{row.pingPong ? <span className="pill warn">Round trip</span> : "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <div className="export-row">
            <button type="button" className="btn primary" onClick={() => void onExport()} disabled={exporting}>
              {exporting ? "Drawing card…" : "Download verdict card PNG"}
            </button>
          </div>
        </section>
      ) : null}

      <footer className="footer">
        <p>
          Built for Costco Cat · <a href="https://costcocat.com">costcocat.com</a> · volume-xray.apps.grok.bot
        </p>
        <p>
          Educational tape X-ray only. Not financial advice. Not affiliated with Costco Wholesale. Always
          check the full contract address yourself.
        </p>
      </footer>
    </div>
  );
}

function Kpi({ label, value }: { label: string; value: string }) {
  return (
    <article className="kpi">
      <p>{label}</p>
      <strong>{value}</strong>
    </article>
  );
}

function CatMark() {
  return (
    <svg className="cat-mark" viewBox="0 0 64 64" aria-hidden="true">
      <path d="M14 28 L20 12 L30 26 Z" fill="#e31837" />
      <path d="M50 28 L44 12 L34 26 Z" fill="#e31837" />
      <circle cx="32" cy="36" r="18" fill="#f4a261" />
      <circle cx="25" cy="34" r="3" fill="#0b0d12" />
      <circle cx="39" cy="34" r="3" fill="#0b0d12" />
      <path d="M32 38 L29 43 L35 43 Z" fill="#e31837" />
    </svg>
  );
}
