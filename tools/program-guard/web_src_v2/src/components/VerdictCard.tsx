import { formatLocal, formatUtc } from '../lib/format.ts'
import type { AnalysisResult } from '../lib/types.ts'
import { AddressText } from './AddressText.tsx'

type VerdictCardProps = {
  result: AnalysisResult
}

function toneFor(result: AnalysisResult): string {
  if (!result.ok) {
    if (result.verdict === 'rpc-unavailable') return 'border-[var(--muted)]'
    return 'border-[var(--amber)]'
  }
  if (result.verdict === 'immutable') return 'border-[var(--green)]'
  if (result.verdict === 'upgradeable-program') return 'border-[var(--blue)]'
  if (result.verdict === 'upgradeable-wallet') return 'border-[var(--amber)]'
  return 'border-[var(--line)]'
}

export function VerdictCard({ result }: VerdictCardProps) {
  const example = result.source === 'example'
  const clickable = result.ok && result.source === 'live'
  const showForensics = result.ok || result.verdict === 'rpc-unavailable'

  return (
    <section className={`rounded-2xl border bg-[var(--panel)] p-5 shadow-lg ${toneFor(result)}`}>
      {example ? (
        <p className="mb-3 inline-flex rounded-full bg-[var(--panel-2)] px-3 py-1 text-xs font-semibold uppercase tracking-wide text-[var(--gold)]">
          Example / Replay Data
        </p>
      ) : null}
      <p className="text-xs uppercase tracking-[0.2em] text-[var(--muted)]">Plain-English verdict</p>
      <h2 className="mt-2 text-2xl font-semibold text-white">{result.title}</h2>
      <p className="mt-3 text-base leading-relaxed text-[var(--text)]">{result.kidSummary}</p>

      {result.ok && result.programLabel ? (
        <p className="mt-3 text-sm text-[var(--muted)]">Checked: {result.programLabel}</p>
      ) : null}

      {showForensics ? (
        <details className="mt-5 rounded-xl border border-[var(--line)] bg-[var(--panel-2)] p-4">
          <summary className="cursor-pointer text-sm font-semibold text-[var(--gold)]">
            Technical Forensics
          </summary>
          <dl className="mt-4 grid gap-3 text-sm">
            <div>
              <dt className="text-[var(--muted)]">Program ID</dt>
              <dd>
                <AddressText value={result.programId} clickable={clickable} />
              </dd>
            </div>
            {result.ok ? (
              <>
                <div>
                  <dt className="text-[var(--muted)]">ProgramData account</dt>
                  <dd>
                    <AddressText value={result.programData} clickable={clickable} />
                  </dd>
                </div>
                <div>
                  <dt className="text-[var(--muted)]">BPF Loader</dt>
                  <dd>
                    <AddressText value={result.bpfLoader} clickable={clickable} />
                  </dd>
                </div>
                <div>
                  <dt className="text-[var(--muted)]">Upgrade Authority address</dt>
                  <dd>
                    <AddressText value={result.upgradeAuthority} clickable={clickable} />
                  </dd>
                </div>
                <div>
                  <dt className="text-[var(--muted)]">Authority Owner program</dt>
                  <dd>
                    <AddressText value={result.authority?.ownerProgram ?? null} clickable={clickable} />
                  </dd>
                </div>
                <div>
                  <dt className="text-[var(--muted)]">Last Upgraded Slot</dt>
                  <dd className="mono text-[var(--text)]">
                    {result.lastUpgradedSlot ?? 'Not available'}
                  </dd>
                </div>
                <div>
                  <dt className="text-[var(--muted)]">Last upgraded time</dt>
                  <dd className="text-[var(--text)]">
                    {result.lastUpgradedUnix
                      ? `${formatUtc(result.lastUpgradedUnix)} · ${formatLocal(result.lastUpgradedUnix)} local`
                      : result.lastUpgradedSlot
                        ? 'Public RPC nodes no longer store the clock time for this older slot. The slot number is still exact.'
                        : 'Time unavailable for this slot'}
                  </dd>
                </div>
              </>
            ) : null}
          </dl>
          {result.notes.length > 0 ? (
            <ul className="mt-4 list-disc space-y-1 pl-5 text-xs text-[var(--muted)]">
              {result.notes.map((note) => (
                <li key={note}>{note}</li>
              ))}
            </ul>
          ) : null}
        </details>
      ) : result.notes.length > 0 ? (
        <ul className="mt-4 list-disc space-y-1 pl-5 text-xs text-[var(--muted)]">
          {result.notes.map((note) => (
            <li key={note}>{note}</li>
          ))}
        </ul>
      ) : null}
    </section>
  )
}

