import { useMemo, useRef, useState } from "react";
import {
  COSTCO_CAT_URL,
  NONCE_SCOPE_LABEL,
  SAFETY_HUB_URL,
  SOLSCAN_ACCOUNT,
  SOLSCAN_TX,
  SYSTEM_PROGRAM_ID,
} from "./lib/constants";
import { loadDemo, type DemoId } from "./lib/demos";
import { ownerHeadline } from "./lib/ownerCheck";
import { guardWalletInput } from "./lib/secretGuard";
import { scanWallet } from "./lib/scan";
import type { ScanResult, ScanSuccess } from "./lib/types";
import { verdictSummary, verdictTitle } from "./lib/verdict";
import { downloadVerdictCard, drawVerdictCard } from "./lib/verdictCard";

function verdictClass(result: ScanResult | null): string {
  if (!result) return "";
  if (!result.ok) return "verdict verdict-error";
  if (result.verdict === "compromised") return "verdict verdict-bad";
  if (result.verdict === "caution") return "verdict verdict-warn";
  if (result.verdict === "unfunded") return "verdict verdict-unfunded";
  return "verdict verdict-safe";
}

function ResultPanel({ result }: { result: ScanResult }) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  if (!result.ok) {
    return (
      <section className="panel" aria-live="polite">
        <div className="banner banner-error" role="alert">
          {result.message}
        </div>
        <p className="muted">
          No Safe verdict is shown when the wallet could not be read.
        </p>
      </section>
    );
  }

  const success: ScanSuccess = result;

  function handleDownload() {
    const canvas = canvasRef.current;
    if (!canvas) return;
    drawVerdictCard(canvas, success);
    downloadVerdictCard(canvas, success.address);
  }

  return (
    <section className="panel" aria-live="polite">
      {success.demo ? (
        <p className="demo-note">Offline demo — no network request was made.</p>
      ) : null}

      <div className={verdictClass(success)}>
        <p className="verdict-kicker">Verdict</p>
        <h2>{verdictTitle(success.verdict)}</h2>
        <p>{verdictSummary(success)}</p>
      </div>

      <div className="card">
        <h3>Check 1 — Wallet account owner</h3>
        <p className="wrap">
          <strong>Status:</strong>{" "}
          {ownerHeadline(success.ownerStatus, success.ownerProgram)}
        </p>
        {success.ownerStatus === "unfunded" ? (
          <p>
            Unfunded / never used on-chain. This is not a compromise. Nobody has
            created this account on Solana yet.
          </p>
        ) : null}
        {success.ownerStatus === "system" ? (
          <p>
            A normal wallet is owned by the System Program (
            <code>{SYSTEM_PROGRAM_ID}</code>). This wallet still has that owner.
          </p>
        ) : null}
        {success.ownerStatus === "reassigned" ? (
          <div className="banner banner-error">
            WALLET COMPROMISED / OWNER REASSIGNED. A different program now owns
            this account. That program can control the SOL in this wallet. Never
            send SOL here again.
          </div>
        ) : null}
      </div>

      <div className="card">
        <h3>{NONCE_SCOPE_LABEL}</h3>
        <p>
          This scanner can only see durable nonce activity that already landed
          on-chain in the last 35 transactions. A signature a scammer is still
          holding offline cannot be seen by any scanner until it is broadcast.
        </p>
        <p>
          Recent nonce transactions found: <strong>{success.nonceTxCount}</strong>
          {success.demo ? "" : ` · signatures checked: ${success.signaturesChecked}`}
        </p>
        {success.historyIncomplete ? (
          <p className="flag-warn">
            Recent history was incomplete. The owner takeover is already
            confirmed, so this wallet is still treated as compromised.
          </p>
        ) : null}
        {success.nonceTransactions.length === 0 ? (
          <p>No durable nonce instructions were found in this recent window.</p>
        ) : (
          <ul className="stack-list">
            {success.nonceTransactions.map((hit) => (
              <li key={hit.signature}>
                <div>
                  Types: {hit.kinds.join(", ")}
                  {hit.firstInstructionIsAdvanceNonce
                    ? " · first instruction is advanceNonce"
                    : ""}
                </div>
                {success.demo ? (
                  <div className="mono">Demo signature: {hit.signature}</div>
                ) : (
                  <a
                    href={`${SOLSCAN_TX}${hit.signature}`}
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    View transaction on Solscan
                  </a>
                )}
              </li>
            ))}
          </ul>
        )}

        {success.nonceAccounts.length > 0 ? (
          <ul className="stack-list">
            {success.nonceAccounts.map((account) => (
              <li key={account.address}>
                <div className="mono wrap">{account.address}</div>
                <div>
                  Authority:{" "}
                  {account.authority ? (
                    <span className="mono wrap">{account.authority}</span>
                  ) : (
                    "unknown or account closed"
                  )}
                </div>
                <div>
                  Blockhash:{" "}
                  <span className="mono wrap">{account.blockhash ?? "—"}</span>
                </div>
                <div>
                  Balance:{" "}
                  {account.lamports === null
                    ? "—"
                    : `${account.lamports} lamports`}
                </div>
                {account.externalAuthority ? (
                  <p className="flag-warn">
                    External third party is the nonce authority. That is not this
                    wallet.
                  </p>
                ) : account.authorityIsWallet ? (
                  <p>The nonce authority is this wallet.</p>
                ) : null}
              </li>
            ))}
          </ul>
        ) : null}
      </div>

      {success.verdict === "compromised" || success.verdict === "caution" ? (
        <EmergencyChecklist compromised={success.verdict === "compromised"} />
      ) : null}

      <details className="card">
        <summary>Technical Details</summary>
        <dl className="tech">
          <div>
            <dt>Wallet address</dt>
            <dd className="mono wrap">{success.address}</dd>
          </div>
          <div>
            <dt>Owner program ID</dt>
            <dd className="mono wrap">
              {success.ownerProgram ?? "none (unfunded / never used on-chain)"}
            </dd>
          </div>
          <div>
            <dt>Account data bytes</dt>
            <dd className="mono wrap">
              {success.account?.dataPreview || "none"}
            </dd>
          </div>
          <div>
            <dt>Lamports</dt>
            <dd>{success.account?.lamports ?? "none"}</dd>
          </div>
          <div>
            <dt>Nonce account pubkeys</dt>
            <dd>
              {success.nonceAccounts.length === 0
                ? "none"
                : success.nonceAccounts.map((account) => account.address).join(", ")}
            </dd>
          </div>
          <div>
            <dt>Nonce authorities</dt>
            <dd>
              {success.nonceAccounts.length === 0
                ? "none"
                : success.nonceAccounts
                    .map((account) => account.authority ?? "unknown")
                    .join(", ")}
            </dd>
          </div>
          <div>
            <dt>Transaction signatures</dt>
            <dd>
              {success.nonceTransactions.length === 0
                ? "none"
                : success.nonceTransactions.map((hit) => hit.signature).join(", ")}
            </dd>
          </div>
        </dl>
        {!success.demo ? (
          <p>
            <a
              href={`${SOLSCAN_ACCOUNT}${success.address}`}
              target="_blank"
              rel="noopener noreferrer"
            >
              Open this wallet on Solscan
            </a>
          </p>
        ) : null}
      </details>

      <div className="card">
        <h3>Shareable verdict card</h3>
        <p>Download a 1200×630 PNG with the verdict, owner status, and recent nonce transaction count.</p>
        <button type="button" className="btn btn-secondary" onClick={handleDownload}>
          Download Verdict Card PNG
        </button>
        <canvas
          ref={canvasRef}
          className="hidden-canvas"
          width={1200}
          height={630}
          aria-hidden="true"
        />
      </div>
    </section>
  );
}

function EmergencyChecklist({ compromised }: { compromised: boolean }) {
  return (
    <div className="card">
      <h3>What to do if flagged</h3>
      <ol className="steps">
        {compromised ? (
          <li>Never send more SOL or tokens to this wallet. The owner is no longer the System Program.</li>
        ) : (
          <li>Stop signing prompts from this wallet until you know why nonce activity appeared.</li>
        )}
        <li>Move remaining assets to a wallet created from a brand-new seed phrase. Do not reuse the old phrase.</li>
        <li>Do not type the old seed phrase into any “recovery” page, bot, or form.</li>
        <li>
          Read the Costco Cat Crypto First-Aid / Safety Hub:{" "}
          <a href={SAFETY_HUB_URL} target="_blank" rel="noopener noreferrer">
            Stay Safe guide
          </a>
          .
        </li>
      </ol>
    </div>
  );
}

export default function App() {
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState("");
  const [guardMessage, setGuardMessage] = useState<string | null>(null);
  const [guardKind, setGuardKind] = useState<string | null>(null);
  const [result, setResult] = useState<ScanResult | null>(null);
  const scanSeqRef = useRef(0);
  const abortRef = useRef<AbortController | null>(null);

  const liveSecret = useMemo(() => {
    if (!input.trim()) return null;
    const guarded = guardWalletInput(input);
    if (!guarded.ok && guarded.kind !== "invalid") return guarded;
    return null;
  }, [input]);

  function beginNewScan(): { seq: number; signal: AbortSignal } {
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    scanSeqRef.current += 1;
    return { seq: scanSeqRef.current, signal: controller.signal };
  }

  async function runCheck() {
    const { seq, signal } = beginNewScan();
    setResult(null);
    const guarded = guardWalletInput(input);
    if (!guarded.ok) {
      if (scanSeqRef.current !== seq) return;
      setGuardKind(guarded.kind);
      setGuardMessage(guarded.message);
      setBusy(false);
      setProgress("");
      return;
    }
    if (scanSeqRef.current !== seq) return;
    setGuardKind(null);
    setGuardMessage(null);
    setBusy(true);
    setProgress("Starting read-only check…");
    try {
      const scan = await scanWallet(
        guarded.address,
        undefined,
        (message) => {
          if (scanSeqRef.current === seq) setProgress(message);
        },
        signal,
      );
      if (scanSeqRef.current !== seq) return;
      setResult(scan);
      setBusy(false);
      setProgress("");
    } catch {
      if (scanSeqRef.current !== seq) return;
      setResult({
        ok: false,
        demo: false,
        address: guarded.address,
        verdict: "error",
        message: "Couldn't read this wallet right now, try again",
      });
      setBusy(false);
      setProgress("");
    }
  }

  function runDemo(id: DemoId) {
    abortRef.current?.abort();
    abortRef.current = null;
    scanSeqRef.current += 1;
    setGuardKind(null);
    setGuardMessage(null);
    setBusy(false);
    setProgress("");
    setResult(loadDemo(id));
  }

  const warning = liveSecret?.message ?? guardMessage;
  const warningKind = liveSecret?.kind ?? guardKind;
  const isSecretWarning =
    warningKind === "seed" ||
    warningKind === "private-key" ||
    warningKind === "json-bytes";

  return (
    <div className="page">
      <header className="hero">
        <p className="eyebrow">Read-only · no wallet connect</p>
        <h1>Costco Cat Nonce Guard</h1>
        <p className="lede">
          Check a public Solana wallet for durable nonce traps and System Program
          takeovers. Paste a public address only. This page never asks for a seed
          phrase.
        </p>
      </header>

      <section className="panel">
        <label className="label" htmlFor="wallet-input">
          Public wallet address or Solscan wallet URL
        </label>
        <textarea
          id="wallet-input"
          className="input"
          rows={3}
          value={input}
          onChange={(event) => {
            setInput(event.target.value);
            setGuardMessage(null);
            setGuardKind(null);
          }}
          placeholder="Paste a public address or https://solscan.io/account/…"
          autoComplete="off"
          spellCheck={false}
        />
        {warning ? (
          <div
            className={isSecretWarning ? "banner banner-error" : "banner banner-warn"}
            role="alert"
            data-testid="guard-warning"
          >
            {warning}
          </div>
        ) : null}
        <button
          type="button"
          className="btn"
          onClick={() => {
            void runCheck();
          }}
          disabled={busy}
        >
          {busy ? "Checking…" : "Check wallet"}
        </button>
        {progress ? <p className="muted">{progress}</p> : null}
      </section>

      <section className="panel">
        <h2>Try a demo without a wallet</h2>
        <p className="muted">These three examples run offline. They do not touch the network.</p>
        <div className="demo-row">
          <button type="button" className="btn btn-secondary" onClick={() => runDemo("clean")}>
            Clean Normal Wallet
          </button>
          <button type="button" className="btn btn-secondary" onClick={() => runDemo("takeover")}>
            Wallet-Takeover Victim
          </button>
          <button type="button" className="btn btn-secondary" onClick={() => runDemo("nonce")}>
            Suspicious Durable-Nonce Activity
          </button>
        </div>
      </section>

      {result ? <ResultPanel result={result} /> : null}

      <section className="panel lesson">
        <h2>Sign now, drain later</h2>
        <p>
          A normal Solana signature is like a check that expires in about 60–90
          seconds. If nobody uses it quickly, it dies.
        </p>
        <p>
          A <strong>durable nonce</strong> is a special saved stamp. It lets a
          signature stay usable for days or weeks. A scammer can trick you into
          signing now, wait, and drain the wallet later. In a worse takeover,
          they can reassign who owns the wallet, so someone else’s program
          controls the SOL.
        </p>
        <p>
          That is why this page checks two things: who owns the wallet account,
          and whether recent history shows nonce instructions such as
          advanceNonce, initializeNonce, or authorizeNonce.
        </p>
      </section>

      {result?.ok &&
      (result.verdict === "compromised" || result.verdict === "caution") ? null : (
        <EmergencyChecklist compromised={false} />
      )}

      <footer className="footer">
        <p>
          Costco Cat Nonce Guard is a free read-only helper. It is not a wallet
          and it cannot move funds.
        </p>
        <p>
          <a href={COSTCO_CAT_URL} target="_blank" rel="noopener noreferrer">
            costcocat.com
          </a>
        </p>
      </footer>
    </div>
  );
}
