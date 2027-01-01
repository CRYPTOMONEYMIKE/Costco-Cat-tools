import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { analyzeMint, type AnalyzeProgress } from "./lib/analyze";
import { DISCLAIMER, SECRET_WARNING } from "./lib/constants";
import { JUP_MINT as LIVE_JUP, noLocksReplay, upcomingCliffReplay } from "./lib/examples";
import {
  formatExactAmount,
  formatPercent,
  formatTokenAmount,
  formatUtc,
  rawToUi,
  solscanAccountUrl,
} from "./lib/format";
import { shouldApplyScanProgress } from "./lib/scanGuard";
import { inspectSecretInput } from "./lib/secretGuard";
import type { AnalysisResult, VaultFinding } from "./lib/types";
import { buildVerdict } from "./lib/verdict";

function CatMark() {
  return (
    <svg className="mark" viewBox="0 0 64 64" aria-hidden="true">
      <rect width="64" height="64" rx="16" fill="#141e33" />
      <circle cx="32" cy="35" r="15" fill="#e8b84a" />
      <path d="M18 25 L24 12 L30 26 Z" fill="#e8b84a" />
      <path d="M34 26 L40 12 L46 25 Z" fill="#e8b84a" />
      <circle cx="26.5" cy="35" r="2.2" fill="#0b1220" />
      <circle cx="37.5" cy="35" r="2.2" fill="#0b1220" />
      <path
        d="M28 42 Q32 46 36 42"
        fill="none"
        stroke="#0b1220"
        strokeWidth="2"
        strokeLinecap="round"
      />
    </svg>
  );
}

function programLabel(vault: VaultFinding): string {
  return vault.program === "jupiter-lock" ? "Jupiter Lock" : "Streamflow";
}

export default function App() {
  const [mint, setMint] = useState("");
  const [warning, setWarning] = useState<string | null>(null);
  const [result, setResult] = useState<AnalysisResult | null>(null);
  const [progress, setProgress] = useState<AnalyzeProgress | null>(null);
  const [busy, setBusy] = useState(false);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    return () => {
      abortRef.current?.abort();
    };
  }, []);

  const verdict = useMemo(
    () => (result ? buildVerdict(result) : null),
    [result],
  );

  function rejectSecret(value: string): boolean {
    const hit = inspectSecretInput(value);
    if (!hit.secret) return false;
    abortRef.current?.abort();
    setMint("");
    setWarning(hit.message ?? SECRET_WARNING);
    setResult({
      status: "blocked",
      message: hit.message ?? SECRET_WARNING,
    });
    setBusy(false);
    setProgress(null);
    return true;
  }

  async function runLiveSearch(nextMint: string) {
    if (rejectSecret(nextMint)) return;

    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setWarning(null);
    setBusy(true);
    setResult(null);
    setProgress({ label: "Starting a read-only check", done: 0, total: 1 });

    try {
      const analysis = await analyzeMint(nextMint, {
        signal: controller.signal,
        onProgress: (nextProgress) => {
          if (!shouldApplyScanProgress(abortRef.current, controller)) return;
          setProgress(nextProgress);
        },
      });
      if (controller.signal.aborted) return;
      if (analysis.status === "blocked") {
        setMint("");
        setWarning(analysis.message);
      }
      setResult(analysis);
    } catch (error) {
      if (controller.signal.aborted) return;
      const message =
        error instanceof Error ? error.message : "The check was interrupted.";
      setResult({
        status: "unavailable",
        mint: nextMint.trim(),
        replay: false,
        reason: message,
      });
    } finally {
      if (abortRef.current === controller) {
        setBusy(false);
      }
    }
  }

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    void runLiveSearch(mint);
  }

  function cancelSearch() {
    abortRef.current?.abort();
    setBusy(false);
    setProgress(null);
  }

  function showReplay(next: AnalysisResult) {
    abortRef.current?.abort();
    setBusy(false);
    setProgress(null);
    setWarning(null);
    setMint("");
    setResult(next);
  }

  const success = result?.status === "success" ? result : null;
  const percent =
    progress && progress.total > 0
      ? Math.round((progress.done / progress.total) * 100)
      : 0;

  return (
    <div className="page">
      <header className="hero">
        <CatMark />
        <div>
          <p className="eyebrow">Costco Cat ($CCAT) community tool</p>
          <h1>Unlock Watch</h1>
          <p className="lede">
            When do the team’s tokens unlock? Paste a Solana token mint to look
            for Jupiter Lock and Streamflow vaults among the top 100 holders.
            No wallet connect. Read-only public data.
          </p>
        </div>
      </header>

      <section className="guard" aria-live="polite">
        <strong>Secret-Input Guard.</strong> Never paste a seed phrase, private
        key, or keypair file. If this box sees 12–24 words, a 64-byte JSON key,
        or a base58 private key, it clears the field immediately and makes no
        network request.
      </section>

      <section className="panel">
        <form onSubmit={onSubmit}>
          <label className="field-label" htmlFor="mint">
            Token mint address
          </label>
          <div className="row">
            <input
              id="mint"
              className="mint"
              value={mint}
              autoComplete="off"
              spellCheck={false}
              placeholder="Paste a mint address, never a secret"
              onChange={(event) => {
                const value = event.target.value;
                if (rejectSecret(value)) return;
                setMint(value);
                setWarning(null);
              }}
              onPaste={(event) => {
                const text = event.clipboardData.getData("text");
                if (inspectSecretInput(text).secret) {
                  event.preventDefault();
                  rejectSecret(text);
                }
              }}
            />
            <button className="primary" type="submit" disabled={busy}>
              Check unlocks
            </button>
            {busy ? (
              <button className="ghost" type="button" onClick={cancelSearch}>
                Cancel
              </button>
            ) : null}
          </div>
          <p className="hint">
            The mint is checked locally first. A lookup starts only after the
            address is a valid 32-byte Solana public key.
          </p>
          {warning && result?.status !== "blocked" ? (
            <p className="warning">{warning}</p>
          ) : null}
        </form>

        <div className="examples">
          <button
            className="example"
            type="button"
            onClick={() => {
              setMint(LIVE_JUP);
              void runLiveSearch(LIVE_JUP);
            }}
          >
            <small>Live check</small>
            JUP mint
            <span className="hint"> Known to have live Jupiter Lock vaults</span>
          </button>
          <button
            className="example"
            type="button"
            onClick={() => showReplay(upcomingCliffReplay())}
          >
            <small>Example / Replay Data</small>
            Upcoming cliff unlock
            <span className="hint"> Synthetic IDs, not clickable</span>
          </button>
          <button
            className="example"
            type="button"
            onClick={() => showReplay(noLocksReplay())}
          >
            <small>Example / Replay Data</small>
            No locks found in top 100
            <span className="hint"> Shows the honest empty result</span>
          </button>
        </div>

        {busy && progress ? (
          <div className="progress-wrap" aria-live="polite">
            <div className="row" style={{ justifyContent: "space-between" }}>
              <span>{progress.label}</span>
              <span>
                {progress.done}/{progress.total}
              </span>
            </div>
            <div className="progress-track">
              <div className="progress-bar" style={{ width: `${percent}%` }} />
            </div>
          </div>
        ) : null}
      </section>

      {verdict ? (
        <section className={`card verdict ${verdict.tone}`}>
          {success?.replay ? (
            <span className="badge replay">{success.replayLabel}</span>
          ) : success ? (
            <span className="badge">Live public data</span>
          ) : null}
          <h2>{verdict.headline}</h2>
          {verdict.paragraphs.map((paragraph) => (
            <p key={paragraph}>{paragraph}</p>
          ))}
        </section>
      ) : null}

      {success && success.vaults.length > 0 ? (
        <section className="card" style={{ marginTop: 16 }}>
          <h2>Unlock timeline</h2>
          <p className="fine">
            Dates are shown in UTC. Each card is one vault still holding tokens
            among the top holders.
          </p>
          <div className="timeline">
            {success.vaults.map((vault) => {
              const nextAmount =
                vault.nextUnlock && vault.decoded
                  ? rawToUi(vault.nextUnlock.amountRaw, success.coverage.decimals)
                  : null;
              const claimableNow =
                vault.claimableNowRaw !== null
                  ? rawToUi(vault.claimableNowRaw, success.coverage.decimals)
                  : null;
              return (
                <article className="event" key={vault.address}>
                  <div className="rail" />
                  <div className="card event-card">
                    <span
                      className={`badge ${vault.program === "streamflow" ? "stream" : ""}`}
                    >
                      {programLabel(vault)}
                    </span>
                    {vault.synthetic ? (
                      <span className="badge replay"> Example / Replay Data</span>
                    ) : null}
                    <h3>
                      {vault.nextUnlock
                        ? formatUtc(vault.nextUnlock.timestamp)
                        : "No future unlock left on this schedule"}
                    </h3>
                    <div className="meta">
                      {nextAmount !== null ? (
                        <span>
                          Next amount: {formatTokenAmount(nextAmount)} (
                          {formatExactAmount(nextAmount)})
                        </span>
                      ) : (
                        <span>
                          {claimableNow !== null && claimableNow > 0
                            ? `Already claimable: ${formatTokenAmount(claimableNow)} (${formatExactAmount(claimableNow)})`
                            : "No upcoming amount decoded"}
                        </span>
                      )}
                      <span>
                        Vault balance: {formatExactAmount(vault.balanceUi)} (
                        {formatPercent(vault.balanceUi, success.coverage.supplyUi)}{" "}
                        of supply)
                      </span>
                      <span>Holder rank #{vault.holderRank}</span>
                    </div>
                    <p className="fine">{vault.scheduleNote}</p>
                    {vault.upcomingEvents.length > 1 ? (
                      <ul className="fine">
                        {vault.upcomingEvents.map((event) => (
                          <li key={`${vault.address}-${event.timestamp}-${event.kind}`}>
                            {formatUtc(event.timestamp)} ·{" "}
                            {formatTokenAmount(
                              rawToUi(event.amountRaw, success.coverage.decimals),
                            )}{" "}
                            ({event.kind})
                          </li>
                        ))}
                      </ul>
                    ) : null}
                    {vault.forensicCaveat ? (
                      <p className="fine">{vault.forensicCaveat}</p>
                    ) : null}
                    {vault.synthetic ? (
                      <p className="plain-id">{vault.address}</p>
                    ) : (
                      <p>
                        <a
                          href={solscanAccountUrl(vault.address)}
                          target="_blank"
                          rel="noreferrer"
                        >
                          View vault on Solscan
                        </a>
                      </p>
                    )}
                  </div>
                </article>
              );
            })}
          </div>
        </section>
      ) : null}

      {success ? (
        <details className="card forensics">
          <summary>Technical forensics</summary>
          <p className="fine">
            Top-100 coverage: checked {success.coverage.holdersChecked} of{" "}
            {success.coverage.holdersReturned} holders. Holders with no on-chain
            account data (such as empty PDAs or closed accounts):{" "}
            {success.coverage.accountsMissing}. Program-owned holders seen:{" "}
            {success.coverage.programOwnedHolders}. Decimals:{" "}
            {success.coverage.decimals}. Supply:{" "}
            {formatExactAmount(success.coverage.supplyUi)}.
          </p>
          <p className="mono">Mint: {success.mint}</p>
          <p className="fine">Holders source: {success.coverage.holdersSource}</p>
          <p className="fine">Supply source: {success.coverage.supplySource}</p>
          <p className="fine">
            Jupiter Lock program: LocpQgucEQHbqNABEYvBvwoxCPsSbG91A1QaQhQQqjn
          </p>
          <p className="fine">
            Streamflow program: strmRqUCoQUgGUan5YhzUZa6KqdzwX5L6FpUxfmKg5m
          </p>
          <p className="fine">
            Streamflow caveat: if a stream’s escrow_tokens authority is a
            System-owned PDA rather than the Contract account directly, the
            holder list may show that PDA instead of the stream contract. This
            check notes that case when it can read the escrow account.
          </p>
          {success.vaults.map((vault) => (
            <div className="vault-tech" key={`tech-${vault.address}`}>
              <strong>{programLabel(vault)}</strong>
              <p className="mono">Vault: {vault.address}</p>
              <p className="mono">Program: {vault.programId}</p>
              <p className="fine">
                Decoded: {vault.decoded ? "yes" : "no"}. Cancelable:{" "}
                {vault.cancelable === null
                  ? "unknown"
                  : vault.cancelable
                    ? "yes"
                    : "no"}
                . Cancelled: {vault.cancelled ? "yes" : "no"}.
              </p>
              {vault.recipient ? (
                <p className="mono">Recipient: {vault.recipient}</p>
              ) : null}
              {vault.escrowTokens ? (
                <p className="mono">Escrow tokens: {vault.escrowTokens}</p>
              ) : null}
              {vault.forensicCaveat ? (
                <p className="fine">{vault.forensicCaveat}</p>
              ) : null}
              {vault.rawSchedule ? (
                <pre className="mono">
                  {JSON.stringify(vault.rawSchedule, null, 2)}
                </pre>
              ) : (
                <p className="fine">{vault.scheduleNote}</p>
              )}
            </div>
          ))}
        </details>
      ) : null}

      <footer className="disclaimer">{DISCLAIMER}</footer>
    </div>
  );
}

