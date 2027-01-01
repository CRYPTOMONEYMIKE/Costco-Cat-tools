import { useEffect, useMemo, useRef, useState } from "react";
import { analyzeRawBytes, analyzeRpcTransaction } from "./lib/analyze";
import { formatSol, formatTokenAmount } from "./lib/explain";
import { classifyUserInput } from "./lib/input";
import { fetchTransaction, simulateRawTransaction } from "./lib/rpc";
import { loadScenario, SCENARIOS } from "./lib/scenarios";
import { SECRET_WARNING } from "./lib/secretGuard";
import type { AnalysisResult, SimulationResult } from "./lib/types";
import { downloadVerdictCard } from "./lib/verdictCard";

function verdictClass(verdict: AnalysisResult["verdict"]): string {
  if (verdict === "stop") return "verdict stop";
  if (verdict === "caution") return "verdict caution";
  return "verdict standard";
}

export default function App() {
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [secretWarning, setSecretWarning] = useState<string | null>(null);
  const [analysis, setAnalysis] = useState<AnalysisResult | null>(null);
  const [rawBase64, setRawBase64] = useState<string | null>(null);
  const [simulation, setSimulation] = useState<SimulationResult | null>(null);
  const [openRaw, setOpenRaw] = useState<Record<string, boolean>>({});
  const resultRef = useRef<HTMLElement | null>(null);

  const signers = useMemo(
    () => analysis?.accounts.filter((account) => account.signer) ?? [],
    [analysis],
  );
  const writables = useMemo(
    () => analysis?.accounts.filter((account) => account.writable) ?? [],
    [analysis],
  );

  useEffect(() => {
    if (analysis || secretWarning || error) {
      resultRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }, [analysis, secretWarning, error]);

  function resetMessages() {
    setError(null);
    setSecretWarning(null);
    setSimulation(null);
  }

  async function decodeCurrent(text: string) {
    resetMessages();
    const classified = classifyUserInput(text);
    if (classified.type === "empty") {
      setAnalysis(null);
      setRawBase64(null);
      return;
    }
    if (classified.type === "secret") {
      setInput("");
      setAnalysis(null);
      setRawBase64(null);
      setSecretWarning(classified.warning);
      return;
    }
    if (classified.type === "error") {
      setAnalysis(null);
      setRawBase64(null);
      setError(classified.message);
      return;
    }
    if (classified.type === "raw") {
      const next = analyzeRawBytes(classified.bytes);
      setAnalysis(next);
      setRawBase64(next.rawBase64 ?? null);
      return;
    }

    setBusy(true);
    try {
      const tx = await fetchTransaction(classified.signature);
      if (!tx) {
        setAnalysis(null);
        setRawBase64(null);
        setError("No confirmed transaction was found for that signature.");
        return;
      }
      setAnalysis(analyzeRpcTransaction(classified.signature, tx));
      setRawBase64(null);
    } catch (err) {
      setAnalysis(null);
      setError(err instanceof Error ? err.message : "Could not fetch that signature.");
    } finally {
      setBusy(false);
    }
  }

  function onScenario(id: string) {
    resetMessages();
    const loaded = loadScenario(id);
    setInput(loaded.base64);
    setAnalysis(loaded.analysis);
    setRawBase64(loaded.base64);
  }

  async function onSimulate() {
    if (!rawBase64) return;
    setBusy(true);
    setError(null);
    try {
      setSimulation(await simulateRawTransaction(rawBase64));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Simulation failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="page">
      <header className="hero">
        <div className="brand">
          <div className="mark" aria-hidden="true">
            CC
          </div>
          <div>
            <p className="eyebrow">Costco Cat safety tool</p>
            <h1>Before-You-Sign Decoder</h1>
          </div>
        </div>
        <p className="badge">100% Read-Only • Never Connects Your Wallet</p>
        <p className="lede">
          Paste a raw Solana transaction, a transaction signature, or open a trap
          scenario. This page explains what the transaction would do in plain
          English before anyone signs.
        </p>
      </header>

      <section className="panel">
        <label htmlFor="tx-input">Transaction, signature, or scenario payload</label>
        <textarea
          id="tx-input"
          value={input}
          spellCheck={false}
          autoComplete="off"
          autoCorrect="off"
          placeholder="Paste base64 or base58 raw transaction, or a Solana signature"
          onChange={(event) => setInput(event.target.value)}
        />
        <div className="actions">
          <button type="button" className="primary" onClick={() => decodeCurrent(input)} disabled={busy}>
            {busy ? "Working…" : "Decode safely"}
          </button>
          <button
            type="button"
            onClick={() => {
              setInput("");
              setAnalysis(null);
              setRawBase64(null);
              resetMessages();
            }}
          >
            Clear
          </button>
        </div>
        <p className="hint">
          Never paste a seed phrase or private key. Decoding a raw transaction
          stays in this browser. Signature lookup and optional simulation only
          send the public transaction or signature to a Solana RPC.
        </p>
      </section>

      <section className="panel">
        <h2>Try a realistic scenario</h2>
        <div className="scenario-grid">
          {SCENARIOS.map((scenario) => (
            <button
              key={scenario.id}
              type="button"
              className="scenario"
              onClick={() => onScenario(scenario.id)}
            >
              <strong>{scenario.title}</strong>
              <span>{scenario.blurb}</span>
            </button>
          ))}
        </div>
      </section>

      {secretWarning && (
        <section className="secret" role="alert" ref={resultRef}>
          <h2>{SECRET_WARNING}</h2>
          <p>
            The paste was cleared. Nothing was sent over the network, and nothing
            was saved in the URL or local storage.
          </p>
        </section>
      )}

      {error && (
        <section className="error" role="alert" ref={secretWarning ? undefined : resultRef}>
          {error}
        </section>
      )}

      {analysis && (
        <>
          <section className={verdictClass(analysis.verdict)} ref={resultRef}>
            <p className="verdict-kicker">{analysis.versionLabel}</p>
            <h2>{analysis.verdictTitle}</h2>
            <p className="kid">{analysis.kidSummary}</p>
            <p className="tech">{analysis.technicalSummary}</p>
            {analysis.scenarioTitle && <p className="tech">Scenario: {analysis.scenarioTitle}</p>}
          </section>

          <section className="panel">
            <div className="row-between">
              <h2>Red flags</h2>
              <button type="button" onClick={() => downloadVerdictCard(analysis)}>
                Download verdict card PNG
              </button>
            </div>
            {analysis.flags.length === 0 ? (
              <p>No takeover, delegate, close-account, or extreme-fee flags were decoded.</p>
            ) : (
              <ul className="flags">
                {analysis.flags.map((flag) => (
                  <li key={flag.id} className={flag.severity}>
                    <strong>{flag.title}</strong>
                    <span>{flag.detail}</span>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="panel meta-grid">
            <div>
              <h3>Fee payer</h3>
              <code>{analysis.feePayer}</code>
            </div>
            <div>
              <h3>Signers ({signers.length})</h3>
              {signers.map((account) => (
                <code key={account.pubkey}>{account.pubkey}</code>
              ))}
            </div>
            <div>
              <h3>Writable accounts ({writables.length})</h3>
              {writables.map((account) => (
                <code key={`${account.pubkey}-${account.source}`}>{account.pubkey}</code>
              ))}
            </div>
            <div>
              <h3>Format</h3>
              <p>{analysis.versionLabel}</p>
              {analysis.usesAddressLookupTables && (
                <p className="warn-text">Uses Address Lookup Tables. Some accounts are loaded from a lookup table.</p>
              )}
              {analysis.v1Config && (
                <p>
                  v1 config: CU limit {analysis.v1Config.computeUnitLimit ?? "unset"}, priority fee{" "}
                  {analysis.v1Config.priorityFeeLamports?.toString() ?? "0"} lamports
                </p>
              )}
              {analysis.signature && (
                <p>
                  Signature lookup slot {analysis.slot}.{" "}
                  {analysis.success === false ? "This transaction failed on-chain." : "Confirmed result loaded."}
                </p>
              )}
            </div>
          </section>

          {(analysis.solChanges?.length || analysis.tokenChanges?.length) && (
            <section className="panel">
              <h2>Balance changes</h2>
              {analysis.solChanges && analysis.solChanges.length > 0 && (
                <table>
                  <thead>
                    <tr>
                      <th>Account</th>
                      <th>SOL change</th>
                    </tr>
                  </thead>
                  <tbody>
                    {analysis.solChanges.map((change) => (
                      <tr key={change.account}>
                        <td>
                          <code>{change.account}</code>
                        </td>
                        <td className={change.deltaLamports < 0n ? "neg" : "pos"}>
                          {formatSol(change.deltaLamports)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
              {analysis.tokenChanges && analysis.tokenChanges.length > 0 && (
                <table>
                  <thead>
                    <tr>
                      <th>Token account</th>
                      <th>Mint</th>
                      <th>Change</th>
                    </tr>
                  </thead>
                  <tbody>
                    {analysis.tokenChanges.map((change) => (
                      <tr key={`${change.account}-${change.mint}`}>
                        <td>
                          <code>{change.account}</code>
                        </td>
                        <td>
                          <code>{change.symbol ?? change.mint}</code>
                        </td>
                        <td className={change.deltaAmount < 0n ? "neg" : "pos"}>
                          {formatTokenAmount(change.deltaAmount, change.decimals, change.symbol)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </section>
          )}

          <section className="panel">
            <h2>Instructions</h2>
            <ol className="ix-list">
              {analysis.instructions.map((ix) => {
                const key = `${ix.inner ? "in" : "top"}-${ix.parentIndex ?? "x"}-${ix.index}-${ix.programId}`;
                return (
                  <li key={key} className={ix.risk ?? "none"}>
                    <div className="row-between">
                      <strong>
                        {ix.inner ? `Inner ${ix.parentIndex}.${ix.index}` : `#${ix.index + 1}`} · {ix.title}
                      </strong>
                      <span>{ix.programName}</span>
                    </div>
                    <p>{ix.explanation}</p>
                    <p className="muted">
                      Program <code>{ix.programId}</code>
                    </p>
                    <button
                      type="button"
                      className="linkish"
                      onClick={() => setOpenRaw((prev) => ({ ...prev, [key]: !prev[key] }))}
                    >
                      {openRaw[key] ? "Hide raw data" : "Show raw data"}
                    </button>
                    {openRaw[key] && (
                      <pre>
                        {JSON.stringify(
                          {
                            accounts: ix.accounts,
                            dataBase58: ix.dataBase58,
                            fields: ix.fields,
                          },
                          null,
                          2,
                        )}
                      </pre>
                    )}
                  </li>
                );
              })}
            </ol>
          </section>

          {rawBase64 && (
            <section className="panel">
              <h2>Simulate Balance Changes (Read-Only)</h2>
              <p>
                Simulation is read-only. It never signs or broadcasts a
                transaction. The unsigned or raw bytes are sent to a public RPC
                so you can preview logs, compute units, and success or failure.
              </p>
              <button type="button" className="primary" onClick={onSimulate} disabled={busy}>
                Simulate Balance Changes (Read-Only)
              </button>
              {simulation && (
                <div className="sim">
                  <p>
                    Result: {simulation.ok ? "simulated success" : "simulated error"} · compute units{" "}
                    {simulation.unitsConsumed ?? "unknown"}
                  </p>
                  {simulation.err != null && (
                    <p className="warn-text">
                      {JSON.stringify(simulation.err).includes("InvalidAccountForFee")
                        ? "This demo scenario uses practice accounts that are not on mainnet, so the network cannot simulate fees. Paste a real unsigned transaction to preview live logs and compute units."
                        : "The network simulated this transaction and returned an error. Nothing was signed or sent."}
                    </p>
                  )}
                  {simulation.err != null && <pre>{JSON.stringify(simulation.err, null, 2)}</pre>}
                  <pre>{simulation.logs.join("\n") || "No logs returned."}</pre>
                </div>
              )}
            </section>
          )}
        </>
      )}

      <footer>
        <p>
          Costco Cat Before-You-Sign is an educational decoder. It is not a
          wallet, and it cannot guarantee a transaction is safe. Always verify
          amounts and addresses yourself.
        </p>
        <p>
          <a href="https://costcocat.com">costcocat.com</a> · sign-decoder.apps.grok.bot · Not
          affiliated with Costco Wholesale.
        </p>
      </footer>
    </div>
  );
}
