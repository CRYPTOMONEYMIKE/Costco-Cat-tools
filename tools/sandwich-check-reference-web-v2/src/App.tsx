import { useEffect, useMemo, useRef, useState } from "react";
import { runDemo, type DemoId } from "./data/demos";
import { SOLSCAN_ACCOUNT, SOLSCAN_TX, UNCHECKED_MESSAGE } from "./lib/constants";
import { formatHeroLoss, formatUsd } from "./lib/lossEstimate";
import { formatCheckRow, shouldLinkExplorer } from "./lib/reportFormat";
import { scanPool, scanTransaction, scanWallet, type ScanMode, type ScanReport } from "./lib/scan";
import { ScanSession } from "./lib/scanSession";
import { inspectSecretInput } from "./lib/secretGuard";
import type { SandwichHit, ScanProgress, VictimCheck } from "./lib/types";
import { validatePublicInput } from "./lib/validation";

const MODES: Array<{ id: ScanMode; label: string; hint: string; placeholder: string }> = [
  {
    id: "wallet",
    label: "Wallet Swap Check",
    hint: "Paste a public wallet address. The checker looks at up to 25 recent swap blocks.",
    placeholder: "Public Solana wallet address",
  },
  {
    id: "transaction",
    label: "Single Transaction Check",
    hint: "Paste one transaction signature to see its exact place in the block.",
    placeholder: "Solana transaction signature",
  },
  {
    id: "pool",
    label: "Token / Pool Block Check",
    hint: "Paste a token mint or pool address to scan recent blocks on that market.",
    placeholder: "Token mint or pool address",
  },
];

function statusTone(status: ScanReport["status"]): string {
  if (status === "sandwiched") return "border-[var(--red)] bg-[rgba(227,24,55,0.12)]";
  if (status === "clean") return "border-[var(--ok)] bg-[rgba(61,214,140,0.1)]";
  if (status === "not_a_swap" || status === "no_swaps") {
    return "border-[var(--blue)] bg-[rgba(61,141,255,0.1)]";
  }
  return "border-[var(--warn)] bg-[rgba(255,176,32,0.1)]";
}

function short(value: string): string {
  if (value.length <= 12) return value;
  return `${value.slice(0, 4)}…${value.slice(-4)}`;
}

export default function App() {
  const [mode, setMode] = useState<ScanMode>("wallet");
  const [input, setInput] = useState("");
  const [secretWarning, setSecretWarning] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState<ScanProgress | null>(null);
  const [report, setReport] = useState<ScanReport | null>(null);
  const sessionRef = useRef(new ScanSession());

  useEffect(() => {
    const session = sessionRef.current;
    return () => {
      session.cancel();
    };
  }, []);

  const activeMode = useMemo(() => MODES.find((item) => item.id === mode)!, [mode]);

  function rejectSecret(value: string): boolean {
    const secret = inspectSecretInput(value);
    if (!secret.blocked) return false;
    setInput("");
    setSecretWarning(secret.message);
    setError(null);
    setReport(null);
    return true;
  }

  function onInputChange(value: string) {
    setSecretWarning(null);
    setError(null);
    if (rejectSecret(value)) return;
    setInput(value);
  }

  function cancelScan() {
    sessionRef.current.cancel();
    setBusy(false);
    setProgress(null);
  }

  async function runLiveCheck() {
    if (rejectSecret(input)) return;
    const kind = mode === "transaction" ? "signature" : "address";
    const valid = validatePublicInput(input, kind);
    if (!valid.ok) {
      if (valid.reason === "secret") {
        setInput("");
        setSecretWarning(valid.message);
        return;
      }
      setError(valid.message);
      return;
    }

    const controller = sessionRef.current.start();
    setBusy(true);
    setError(null);
    setReport(null);
    setProgress({ phase: "Starting read-only check", current: 0, total: 1 });

    try {
      const onProgress = (next: ScanProgress) => {
        if (sessionRef.current.isCurrent(controller)) setProgress(next);
      };
      const next =
        mode === "wallet"
          ? await scanWallet(valid.value, { signal: controller.signal, onProgress })
          : mode === "transaction"
            ? await scanTransaction(valid.value, { signal: controller.signal, onProgress })
            : await scanPool(valid.value, { signal: controller.signal, onProgress });
      if (!sessionRef.current.isCurrent(controller)) return;
      setReport(next);
    } catch (err) {
      if (!sessionRef.current.isCurrent(controller) && controller.signal.aborted) {
        return;
      }
      if (controller.signal.aborted) {
        setError("Check cancelled.");
      } else {
        setError(err instanceof Error ? err.message : UNCHECKED_MESSAGE);
      }
    } finally {
      if (sessionRef.current.isCurrent(controller)) {
        setBusy(false);
        setProgress(null);
      }
    }
  }

  function loadDemo(id: DemoId) {
    cancelScan();
    setSecretWarning(null);
    setError(null);
    setInput("");
    setReport(runDemo(id));
  }

  const heroLoss = report && report.hits.length > 0 ? formatHeroLoss(report.hits) : null;
  const progressPct =
    progress && progress.total > 0 ? Math.round((progress.current / progress.total) * 100) : 8;

  return (
    <div className="mx-auto flex min-h-screen w-full max-w-5xl flex-col gap-6 px-4 py-6 sm:px-6">
      <header className="rounded-3xl border border-[var(--line)] bg-[var(--panel)] p-5 shadow-xl sm:p-7">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-center gap-4">
            <CatMark />
            <div>
              <p className="text-xs font-bold uppercase tracking-[0.22em] text-[var(--gold)]">
                Costco Cat ($CCAT) community tool
              </p>
              <h1 className="mt-1 text-3xl font-black tracking-tight sm:text-4xl">Was I Sandwiched?</h1>
              <p className="mt-2 max-w-2xl text-sm text-[var(--muted)] sm:text-base">
                A read-only Solana checker. Paste a public wallet, transaction, or pool. No wallet
                connect. No signing. Just a plain answer about sandwich bots.
              </p>
            </div>
          </div>
        </div>
        <p className="mt-4 rounded-2xl border border-[var(--line)] bg-[var(--panel-2)] px-4 py-3 text-sm text-[var(--muted)]">
          Educational read-only tool — estimated losses only, not financial advice. Costco Cat
          ($CCAT) is a community project and is not affiliated with Costco Wholesale.
        </p>
      </header>

      <section className="rounded-3xl border border-[var(--red)]/50 bg-[rgba(227,24,55,0.08)] p-4 sm:p-5">
        <h2 className="text-lg font-bold">Secret-Input Guard</h2>
        <p className="mt-1 text-sm text-[var(--muted)]">
          Never paste a seed phrase, private key, or JSON keypair. If this box sees one, it clears
          the field immediately and makes zero network calls.
        </p>
        {secretWarning ? (
          <p className="mt-3 rounded-xl bg-[var(--red)] px-3 py-2 text-sm font-semibold text-white">
            {secretWarning}
          </p>
        ) : null}
      </section>

      <section className="rounded-3xl border border-[var(--line)] bg-[var(--panel)] p-4 sm:p-6">
        <div className="grid gap-2 sm:grid-cols-3">
          {MODES.map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => {
                cancelScan();
                setMode(item.id);
                setReport(null);
                setError(null);
              }}
              className={`rounded-2xl border px-3 py-3 text-left text-sm font-bold ${
                mode === item.id
                  ? "border-[var(--blue)] bg-[rgba(61,141,255,0.16)]"
                  : "border-[var(--line)] bg-[var(--panel-2)]"
              }`}
            >
              {item.label}
            </button>
          ))}
        </div>
        <p className="mt-4 text-sm text-[var(--muted)]">{activeMode.hint}</p>
        <textarea
          value={input}
          onChange={(event) => onInputChange(event.target.value)}
          onPaste={(event) => {
            const pasted = event.clipboardData.getData("text");
            if (inspectSecretInput(pasted).blocked) {
              event.preventDefault();
              rejectSecret(pasted);
            }
          }}
          placeholder={activeMode.placeholder}
          rows={3}
          className="mt-3 w-full rounded-2xl border border-[var(--line)] bg-[#0b1220] px-4 py-3 text-sm outline-none focus:border-[var(--blue)]"
        />
        <div className="mt-3 flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => void runLiveCheck()}
            disabled={busy}
            className="rounded-full bg-[var(--red)] px-5 py-2 text-sm font-bold text-white disabled:opacity-60"
          >
            {busy ? "Checking…" : "Check now"}
          </button>
          {busy ? (
            <button
              type="button"
              onClick={cancelScan}
              className="rounded-full border border-[var(--line)] px-5 py-2 text-sm font-bold"
            >
              Cancel
            </button>
          ) : null}
        </div>
        {error ? <p className="mt-3 text-sm text-[var(--warn)]">{error}</p> : null}
        {progress ? (
          <div className="mt-4">
            <div className="mb-2 flex justify-between text-xs text-[var(--muted)]">
              <span>{progress.phase}</span>
              <span>
                {progress.current}/{progress.total}
              </span>
            </div>
            <div className="h-3 overflow-hidden rounded-full bg-[#0b1220]">
              <div
                className="h-full rounded-full bg-[var(--blue)] transition-all"
                style={{ width: `${Math.max(8, progressPct)}%` }}
              />
            </div>
          </div>
        ) : null}
      </section>

      <section className="rounded-3xl border border-[var(--line)] bg-[var(--panel)] p-4 sm:p-6">
        <h2 className="text-lg font-bold">Try an example first</h2>
        <p className="mt-1 text-sm text-[var(--muted)]">
          These buttons use Example / Verified Replay Data. They do not call the network.
        </p>
        <div className="mt-3 grid gap-2 sm:grid-cols-3">
          <button
            type="button"
            onClick={() => loadDemo("sandwich")}
            className="rounded-2xl border border-[var(--line)] bg-[var(--panel-2)] px-3 py-3 text-left text-sm"
          >
            <span className="block font-bold">Example: sandwich replay</span>
            <span className="text-[var(--muted)]">Indices 491 → 495 → 647, ~0.103 SOL</span>
          </button>
          <button
            type="button"
            onClick={() => loadDemo("clean")}
            className="rounded-2xl border border-[var(--line)] bg-[var(--panel-2)] px-3 py-3 text-left text-sm"
          >
            <span className="block font-bold">Example: clean swap</span>
            <span className="text-[var(--muted)]">A normal trade with no sandwich</span>
          </button>
          <button
            type="button"
            onClick={() => loadDemo("partial")}
            className="rounded-2xl border border-[var(--line)] bg-[var(--panel-2)] px-3 py-3 text-left text-sm"
          >
            <span className="block font-bold">Example: couldn&apos;t check</span>
            <span className="text-[var(--muted)]">Incomplete block, no fake all-clear</span>
          </button>
        </div>
      </section>

      {report ? (
        <section className={`rounded-3xl border p-5 sm:p-6 ${statusTone(report.status)}`}>
          {report.source === "demo" ? (
            <p className="mb-2 text-xs font-bold uppercase tracking-[0.18em] text-[var(--gold)]">
              Example / Verified Replay Data
            </p>
          ) : null}
          <h2 className="text-2xl font-black">{report.title}</h2>
          <p className="mt-2 text-base leading-7">{kidSummary(report)}</p>
          {heroLoss ? (
            <div className="mt-4 rounded-2xl bg-[#0b1220]/70 p-4">
              <p className="text-sm uppercase tracking-wide text-[var(--muted)]">Estimated MEV loss</p>
              <p className="mt-1 text-2xl font-black">{heroLoss.amount}</p>
              <p className="mt-1 text-sm text-[var(--muted)]">{heroLoss.detail}</p>
            </div>
          ) : null}
          <div className="mt-5">
            <h3 className="font-bold">3 ways to avoid this next time</h3>
            <ol className="mt-2 list-decimal space-y-2 pl-5 text-sm leading-6 text-[var(--muted)]">
              <li>Use tighter slippage so a bot cannot push your fill very far.</li>
              <li>Send swaps through an MEV-protected route or RPC, such as Jito or Jupiter MEV protection.</li>
              <li>Avoid thin-liquidity pools during hype spikes, when sandwich bots hunt the hardest.</li>
            </ol>
          </div>
        </section>
      ) : null}

      {report ? (
        <details className="rounded-3xl border border-[var(--line)] bg-[var(--panel)] p-4 sm:p-6">
          <summary className="cursor-pointer text-lg font-bold">Technical Forensics</summary>
          <div className="mt-4 space-y-4 overflow-x-hidden text-sm text-[var(--muted)]">
            <p>
              Scanned blocks: {report.scannedBlocks}. Mode: {report.mode}. Source: {report.source}.
            </p>
            {report.context?.poolName || report.context?.symbol ? (
              <p>
                Market context: {report.context.poolName ?? report.context.name ?? "Unknown"}{" "}
                {report.context.symbol ? `(${report.context.symbol})` : ""}
                {report.context.priceUsd != null ? ` · about ${formatUsd(report.context.priceUsd)}` : ""}
              </p>
            ) : null}
            {report.hits.map((hit) => (
              <article key={`${hit.victimSignature}-${hit.frontRunIndex}`} className="rounded-2xl bg-[var(--panel-2)] p-4">
                <p>Slot: {hit.slot}</p>
                <p>
                  Block indices: front-run {hit.frontRunIndex}, victim {hit.victimIndex}, back-run{" "}
                  {hit.backRunIndex}
                </p>
                <p>
                  Attacker:{" "}
                  <ExplorerValue
                    value={hit.attacker}
                    href={`${SOLSCAN_ACCOUNT}${hit.attacker}`}
                    demo={!shouldLinkExplorer(report.source)}
                  />
                </p>
                <p>
                  Pool:{" "}
                  <ExplorerValue
                    value={hit.poolAddress}
                    href={`${SOLSCAN_ACCOUNT}${hit.poolAddress}`}
                    demo={!shouldLinkExplorer(report.source)}
                  />
                </p>
                <p>Token mint: {hit.tokenMint}</p>
                <p>
                  Front-run:{" "}
                  <ExplorerValue
                    value={short(hit.frontRunSignature)}
                    href={`${SOLSCAN_TX}${hit.frontRunSignature}`}
                    demo={!shouldLinkExplorer(report.source)}
                  />
                </p>
                <p>
                  Victim:{" "}
                  <ExplorerValue
                    value={short(hit.victimSignature)}
                    href={`${SOLSCAN_TX}${hit.victimSignature}`}
                    demo={!shouldLinkExplorer(report.source)}
                  />
                </p>
                <p>
                  Back-run:{" "}
                  <ExplorerValue
                    value={short(hit.backRunSignature)}
                    href={`${SOLSCAN_TX}${hit.backRunSignature}`}
                    demo={!shouldLinkExplorer(report.source)}
                  />
                </p>
                <ul className="mt-2 list-disc pl-5">
                  {hit.heuristics.map((line) => (
                    <li key={line}>{line}</li>
                  ))}
                </ul>
              </article>
            ))}
            {report.checks.map((check, index) => (
              <CheckRow key={`${check.victimSignature}-${index}`} check={check} />
            ))}
          </div>
        </details>
      ) : null}

      <footer className="pb-8 text-center text-xs text-[var(--muted)]">
        Educational read-only tool — estimated losses only, not financial advice. Public RPC data can
        be delayed or rate-limited. A missing block is reported as Couldn&apos;t check.
      </footer>
    </div>
  );
}

function kidSummary(report: ScanReport): string {
  if (report.hits.length > 0) {
    const story = sandwichStory(report.hits);
    if (report.status === "partial") {
      return `${story} Some blocks were missing or rate-limited, so this is not a full scan. The loss number below is an estimate.`;
    }
    return `${story} The loss number below is an estimate.`;
  }
  if (report.status === "clean") {
    return "In the blocks this tool could read, it did not see a bot trade the same token on both sides of the swap on the same pool.";
  }
  if (report.status === "not_a_swap") {
    return "This transaction does not look like a token swap, so there is no sandwich pattern to score.";
  }
  if (report.status === "no_swaps") {
    return "No recent swaps turned up in the public history this checker could read.";
  }
  if (report.status === "partial") {
    return "Some blocks were missing or rate-limited. Those parts are marked Couldn't check. This is not a full all-clear.";
  }
  return "The checker could not read enough public data to answer. That is different from saying the swap was safe.";
}

function sandwichStory(hits: SandwichHit[]): string {
  const directions = new Set(hits.map((hit) => hit.victimDirection));
  if (directions.size === 1 && directions.has("sell")) {
    return "A bot likely sold the same token right before a swap, waited for the sell, then bought back.";
  }
  if (directions.size === 1 && directions.has("buy")) {
    return "A bot likely jumped in front of a swap, bought the same token first, waited for the swap, then sold. That can make the fill worse.";
  }
  return "A bot likely traded the same token on both sides of a swap in the same block.";
}

function CheckRow({ check }: { check: VictimCheck }) {
  return <p>{formatCheckRow(check)}</p>;
}

function ExplorerValue({
  value,
  href,
  demo,
}: {
  value: string;
  href: string;
  demo: boolean;
}) {
  if (demo) return <span>{value}</span>;
  return (
    <a href={href} target="_blank" rel="noreferrer">
      {value}
    </a>
  );
}

function CatMark() {
  return (
    <svg viewBox="0 0 72 72" className="h-16 w-16 shrink-0" aria-hidden="true">
      <rect width="72" height="72" rx="18" fill="#162036" />
      <path d="M18 30 L24 12 L34 28 Z" fill="#e39a3c" />
      <path d="M38 28 L48 12 L54 30 Z" fill="#e39a3c" />
      <circle cx="36" cy="38" r="18" fill="#e39a3c" />
      <ellipse cx="28" cy="36" rx="4" ry="5" fill="#111" />
      <ellipse cx="44" cy="36" rx="4" ry="5" fill="#111" />
      <path d="M33 44 Q36 47 39 44" stroke="#7a3b12" strokeWidth="2" fill="none" />
      <rect x="22" y="50" width="28" height="12" rx="3" fill="#e31837" />
    </svg>
  );
}

