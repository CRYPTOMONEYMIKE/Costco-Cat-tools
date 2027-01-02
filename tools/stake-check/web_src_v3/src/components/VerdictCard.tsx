import type { Verdict } from '../lib/types.ts'

const STYLES: Record<Verdict['level'], string> = {
  healthy: 'border-[var(--good)] bg-[rgba(61,214,140,0.08)]',
  caution: 'border-[var(--warn)] bg-[rgba(245,185,66,0.08)]',
  action: 'border-[var(--bad)] bg-[rgba(255,107,122,0.1)]',
  unavailable: 'border-[var(--muted)] bg-[rgba(154,166,187,0.08)]',
}

export function VerdictCard({ verdict }: { verdict: Verdict }) {
  return (
    <section className={`rounded-2xl border p-5 ${STYLES[verdict.level]}`}>
      <p className="text-xs uppercase tracking-[0.18em] text-[var(--muted)]">Plain-English verdict</p>
      <h2 className="mt-2 text-3xl font-semibold">{verdict.title}</h2>
      <p className="mt-3 text-base leading-7 text-[var(--text)]">{verdict.summary}</p>
      {verdict.reasons.length > 0 ? (
        <ul className="mt-4 space-y-2 text-sm leading-6 text-[var(--muted)]">
          {verdict.reasons.map((reason) => (
            <li key={reason}>• {reason}</li>
          ))}
        </ul>
      ) : null}
    </section>
  )
}

