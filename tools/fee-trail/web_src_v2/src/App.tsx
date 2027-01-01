import { useEffect, useRef, useState } from "react";
import { DEMO_BUTTONS, buildDemoReport } from "./lib/demos";
import type { DemoId } from "./lib/demos";
import { bpsToPercent, formatSol, formatUsd, shortenAddress } from "./lib/format";
import { guardUserInput } from "./lib/secretGuard";
import { scanUserInput } from "./lib/scan";
import type { FeeReport, ScanOutcome } from "./lib/scan";
import { SOLSCAN_ACCOUNT, SOLSCAN_TOKEN } from "./lib/constants";
import { formatCurveWaiting, isSolQuoted, verdictHeadline } from "./lib/verdict";
import { downloadVerdictCard } from "./lib/verdictCard";

type ViewState =
  | { kind: "idle" }
  | { kind: "loading" }
  | { kind: "secret"; message: string }
  | { kind: "invalid"; message: string }
  | { kind: "not_pump"; message: string; mint: string }
  | { kind: "rpc_error"; message: string }
  | { kind: "ok"; report: FeeReport };

function SolscanLink({ address, kind }: { address: string; kind: "account" | "token" }) {
  const href = `${kind === "token" ? SOLSCAN_TOKEN : SOLSCAN_ACCOUNT}${address}`;
  return (
    <a href={href} target="_blank" rel="noopener noreferrer">
      {shortenAddress(address, 6)}
    </a>
  );
}

function flagText(value: boolean | null): string {
  if (value === null) return "not in this layout";
  return value ? "yes" : "no";
}

export function App() {
  const [input, setInput] = useState("");
  const [view, setView] = useState<ViewState>({ kind: "idle" });
  const [cardBusy, setCardBusy] = useState(false);
  const [cardError, setCardError] = useState<string | null>(null);
  const scanSeqRef = useRef(0);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    return () => {
      abortRef.current?.abort();
    };
  }, []);

  function beginTurn(): { seq: number; signal: AbortSignal } {
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    const seq = scanSeqRef.current + 1;
    scanSeqRef.current = seq;
    return { seq, signal: controller.signal };
  }

  function applyOutcome(seq: number, outcome: ScanOutcome) {
    if (seq !== scanSeqRef.current) return;
    if (outcome.status === "ok") {
      setView({ kind: "ok", report: outcome.report });
      return;
    }
    if (outcome.status === "not_pump") {
      setView({ kind: "not_pump", message: outcome.message, mint: outcome.mint });
      return;
    }
    setView({ kind: outcome.status, message: outcome.message });
  }

  async function onScan() {
    const guarded = guardUserInput(input);
    if (!guarded.ok) {
      abortRef.current?.abort();
      scanSeqRef.current += 1;
      setView({ kind: guarded.kind, message: guarded.message });
      return;
    }

    const { seq, signal } = beginTurn();
    setView({ kind: "loading" });
    try {
      const outcome = await scanUserInput(input, signal);
      applyOutcome(seq, outcome);
    } catch {
      if (seq !== scanSeqRef.current) return;
      if (signal.aborted) return;
      setView({
        kind: "rpc_error",
        message: "Couldn't read this coin right now, try again",
      });
    }
  }

  function onDemo(id: DemoId) {
    abortRef.current?.abort();
    scanSeqRef.current += 1;
    setView({ kind: "ok", report: buildDemoReport(id) });
  }

  async function onDownload(report: FeeReport) {
    setCardBusy(true);
    setCardError(null);
    try {
      await downloadVerdictCard(report);
    } catch {
      setCardError("Could not make the verdict card PNG. Try again.");
    } finally {
      setCardBusy(false);
    }
  }

  const liveWarning =
    input.trim().length > 0 ? guardUserInput(input) : null;

  return (
    <div className="page">
      <header className="hero">
        <p className="eyebrow">Costco Cat · read-only</p>
        <h1>Fee Trail</h1>
        <p className="lede">
          Who gets paid the creator fees on this Pump.fun coin?
        </p>
      </header>

      <section className="lesson" aria-labelledby="lesson-title">
        <h2 id="lesson-title">A short lesson</h2>
        <p>
          On Pump.fun, every buy and sell can pay a small creator fee. That fee
          is how a coin maker can get paid from trading without selling their
          own tokens into the market.
        </p>
        <p>
          The fee does not always go to one person. Some coins send 100% to a
          single wallet. Other coins use a fee-sharing split, so two or more
          wallets each get a percent.
        </p>
        <p>
          If a post says “creator fees go to charity” or names a person, check
          the chain. This page reads the coin’s public accounts and shows the
          wallets that are actually set to receive those fees.
        </p>
        <p>
          “Admin revoked” means the split is locked. Nobody can change who gets
          paid. If the admin is still active, the split can still be changed,
          even after people have already traded.
        </p>
      </section>

      <section className="panel" aria-labelledby="scan-title">
        <h2 id="scan-title">Check a coin</h2>
        <p className="hint">
          Paste a mint address, or a Pump.fun, DexScreener, or Solscan token
          link. No wallet connect. Fee Trail never asks for a seed phrase.
        </p>
        <label className="sr-only" htmlFor="coin-input">
          Coin address or link
        </label>
        <textarea
          id="coin-input"
          data-testid="coin-input"
          value={input}
          onChange={(event) => setInput(event.target.value)}
          placeholder="Paste a Pump.fun mint or token link"
          rows={3}
          spellCheck={false}
          autoCapitalize="off"
          autoCorrect="off"
        />
        {liveWarning && !liveWarning.ok && liveWarning.kind === "secret" ? (
          <p className="warn-secret" role="alert" data-testid="secret-warning">
            {liveWarning.message}
          </p>
        ) : null}
        <button
          type="button"
          className="primary"
          data-testid="scan-button"
          onClick={() => void onScan()}
        >
          Read creator fees
        </button>
      </section>

      <section className="panel" aria-labelledby="demo-title">
        <h2 id="demo-title">Try a demo without a coin address</h2>
        <p className="hint">
          These three examples are offline samples. They do not touch the
          network.
        </p>
        <div className="demo-grid">
          {DEMO_BUTTONS.map((demo) => (
            <button
              key={demo.id}
              type="button"
              className="demo"
              data-testid={`demo-${demo.id}`}
              onClick={() => onDemo(demo.id)}
            >
              <strong>{demo.label}</strong>
              <span>{demo.hint}</span>
            </button>
          ))}
        </div>
      </section>

      {view.kind === "loading" ? (
        <section className="panel" data-testid="scan-status">
          <p>Reading the coin’s public accounts…</p>
        </section>
      ) : null}

      {view.kind === "secret" ? (
        <section className="panel" data-testid="scan-status">
          <p className="warn-secret" role="alert">
            {view.message}
          </p>
        </section>
      ) : null}

      {view.kind === "invalid" || view.kind === "not_pump" || view.kind === "rpc_error" ? (
        <section className="panel" data-testid="scan-status">
          <p className="warn-plain" role="status">
            {view.message}
          </p>
        </section>
      ) : null}

      {view.kind === "ok" ? (
        <ResultCard
          report={view.report}
          cardBusy={cardBusy}
          cardError={cardError}
          onDownload={() => void onDownload(view.report)}
        />
      ) : null}

      <footer className="footer">
        <p>
          Costco Cat Fee Trail is a read-only helper. It is not financial
          advice. Not affiliated with Costco Wholesale.
        </p>
        <p>
          <a
            href="https://costcocat.com"
            target="_blank"
            rel="noopener noreferrer"
          >
            costcocat.com
          </a>
        </p>
      </footer>
    </div>
  );
}

function ResultCard({
  report,
  cardBusy,
  cardError,
  onDownload,
}: {
  report: FeeReport;
  cardBusy: boolean;
  cardError: string | null;
  onDownload: () => void;
}) {
  const usd = formatUsd(report.unclaimedUsd);
  return (
    <section className="panel result" data-testid="result-card">
      {report.demo ? (
        <p className="demo-badge" data-testid="demo-badge">
          Offline demo — not a live coin
        </p>
      ) : null}
      <p className="eyebrow">
        {report.tokenName ?? "Pump.fun coin"}
        {report.tokenSymbol ? ` · $${report.tokenSymbol}` : ""}
      </p>
      <h2 data-testid="verdict-headline">{verdictHeadline(report)}</h2>
      <p className="mint-line">
        Mint: <SolscanLink address={report.mint} kind="token" />
      </p>
      <p>
        Curve status:{" "}
        {report.complete
          ? "Graduated — the bonding curve is complete"
          : "Still on the bonding curve"}
      </p>

      {report.feeMode === "unknown-creator" ? (
        <p>
          This bonding-curve account is an older layout and does not store a
          creator address, so Fee Trail cannot say who gets paid.
        </p>
      ) : null}

      {report.feeMode === "single" ? (
        <div>
          <p>Creator fees go 100% to this wallet:</p>
          <p className="wallet">
            <SolscanLink address={report.recipients[0]!.address} kind="account" />
          </p>
          <p className="full-address">{report.recipients[0]!.address}</p>
        </div>
      ) : null}

      {report.feeMode === "holder-rewards" && report.creator ? (
        <div>
          <p>
            This coin is marked as a holder-rewards coin. Creator fees go to
            this holder-rewards address, not a personal wallet:
          </p>
          <p className="wallet">
            <SolscanLink address={report.creator} kind="account" />
          </p>
        </div>
      ) : null}

      {report.feeMode === "sharing" ? (
        <div>
          <p>Fee-sharing split:</p>
          <ul className="split-list">
            {report.recipients.map((recipient, index) => (
              <li key={`${recipient.address}-${index}`}>
                <strong>{bpsToPercent(recipient.shareBps)}</strong>
                <span>
                  <SolscanLink address={recipient.address} kind="account" />
                </span>
                <span className="full-address">{recipient.address}</span>
              </li>
            ))}
          </ul>
          {report.adminRevoked ? (
            <p className="warn-locked" data-testid="admin-locked">
              Admin revoked. This split is locked and cannot be changed.
            </p>
          ) : (
            <p className="warn-amber" data-testid="admin-open">
              Admin is not revoked. The admin can still change this split.
            </p>
          )}
          {report.sharingStatus === "paused" ? (
            <p className="warn-amber">
              This sharing config is paused, so fee distribution is on hold.
            </p>
          ) : null}
        </div>
      ) : null}

      {report.unclaimedLamports !== null ? (
        <div className="vault" data-testid="vault-balance">
          <h3>Unclaimed creator vault</h3>
          <p>
            {formatSol(report.unclaimedLamports)}
            {usd ? ` · ${usd}` : " · USD price unavailable"}
          </p>
          <p className="hint">
            Rent kept in the vault is left out, so a few thousandths of a SOL
            of rent is not counted as unclaimed fees.
          </p>
          {!isSolQuoted(report) ? (
            <p className="hint">
              This coin is not paired with SOL, so creator fees may be held in
              the quote token rather than as vault SOL.
            </p>
          ) : null}
          {formatCurveWaiting(report) ? (
            <p data-testid="curve-held-fees">
              Also waiting on the bonding curve, not yet swept into the vault:{" "}
              {formatCurveWaiting(report)}
            </p>
          ) : null}
        </div>
      ) : null}

      <button
        type="button"
        className="primary"
        data-testid="download-card"
        onClick={onDownload}
        disabled={cardBusy}
      >
        {cardBusy ? "Making card…" : "Download verdict card PNG"}
      </button>
      {cardError ? (
        <p className="warn-plain" role="alert">
          {cardError}
        </p>
      ) : null}

      <details className="tech">
        <summary>Technical details</summary>
        <dl>
          <div>
            <dt>Bonding-curve PDA</dt>
            <dd>
              <SolscanLink address={report.bondingCurvePda} kind="account" />
              <span className="full-address">{report.bondingCurvePda}</span>
            </dd>
          </div>
          <div>
            <dt>Creator-vault PDA</dt>
            <dd>
              {report.creatorVaultPda ? (
                <>
                  <SolscanLink address={report.creatorVaultPda} kind="account" />
                  <span className="full-address">{report.creatorVaultPda}</span>
                </>
              ) : (
                "Not available on this older layout"
              )}
            </dd>
          </div>
          <div>
            <dt>Sharing-config PDA</dt>
            <dd>
              <SolscanLink address={report.sharingConfigPda} kind="account" />
              <span className="full-address">{report.sharingConfigPda}</span>
            </dd>
          </div>
          {report.feeMode === "sharing" && report.admin ? (
            <div>
              <dt>Sharing admin</dt>
              <dd>
                <SolscanLink address={report.admin} kind="account" />
                <span className="full-address">{report.admin}</span>
              </dd>
            </div>
          ) : null}
          <div>
            <dt>Account byte length</dt>
            <dd>{report.accountByteLength}</dd>
          </div>
          <div>
            <dt>Layout</dt>
            <dd>{report.layout}</dd>
          </div>
          <div>
            <dt>Graduated</dt>
            <dd>{report.complete ? "yes" : "no"}</dd>
          </div>
          <div>
            <dt>Mayhem mode</dt>
            <dd>{flagText(report.flags.isMayhemMode)}</dd>
          </div>
          <div>
            <dt>Cashback coin</dt>
            <dd>{flagText(report.flags.isCashbackCoin)}</dd>
          </div>
          <div>
            <dt>Holder rewards</dt>
            <dd>{flagText(report.flags.isHolderReward)}</dd>
          </div>
        </dl>
      </details>
    </section>
  );
}
