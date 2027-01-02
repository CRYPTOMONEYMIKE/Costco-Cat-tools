import { useEffect, useMemo, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { CopyableId } from './components/CopyableId.tsx'
import { VerdictCard } from './components/VerdictCard.tsx'
import { EXAMPLE_CASES, EXAMPLE_VALIDATORS, LIVE_TRY_STAKE, LIVE_TRY_WALLET } from './lib/examples.ts'
import { formatSol, formatUnixTimestamp, formatUsd, lamportsToSol } from './lib/format.ts'
import { FIND_STAKE_STEPS, FIX_STEPS } from './lib/guides.ts'
import { checkStakeAccount, checkValidator } from './lib/lookup.ts'
import { isAbortError } from './lib/rpc.ts'
import { detectSecretInput } from './lib/secretGuard.ts'
import { preflightLookupInput } from './lib/preflight.ts'
import type { CheckReport, LookupMode, OtherAccountReport, StakeReport, ValidatorSnapshot } from './lib/types.ts'

function StatusPill({ label, tone }: { label: string; tone: 'good' | 'warn' | 'bad' | 'muted' }) {
  const colors = {
    good: 'bg-[rgba(61,214,140,0.15)] text-[var(--good)]',
    warn: 'bg-[rgba(245,185,66,0.15)] text-[var(--warn)]',
    bad: 'bg-[rgba(255,107,122,0.15)] text-[var(--bad)]',
    muted: 'bg-[rgba(154,166,187,0.12)] text-[var(--muted)]',
  }
  return (
    <span className={`inline-flex w-fit rounded-full px-3 py-1 text-xs font-semibold ${colors[tone]}`}>
      {label}
    </span>
  )
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="rounded-xl border border-[var(--line)] bg-[var(--panel-2)] p-3">
      <div className="text-xs uppercase tracking-[0.14em] text-[var(--muted)]">{label}</div>
      <div className="mt-2 text-sm leading-6">{children}</div>
    </div>
  )
}

function ValidatorDetails({
  validator,
  clickableIds,
}: {
  validator: ValidatorSnapshot
  clickableIds: boolean
}) {
  const commissionTone =
    validator.commission >= 100 ? 'bad' : validator.commission > 10 ? 'warn' : 'good'
  return (
    <div className="grid gap-3 md:grid-cols-2">
      <Field label="Vote pubkey">
        <CopyableId value={validator.votePubkey} clickable={clickableIds} />
      </Field>
      <Field label="Node identity">
        <CopyableId value={validator.nodePubkey} clickable={clickableIds} />
      </Field>
      <Field label="Commission">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-lg font-semibold">{validator.commission}%</span>
          <StatusPill
            label={
              validator.commission >= 100
                ? 'Zero-Reward / 100% Commission Trap'
                : validator.commission > 10
                  ? 'Caution: above 10%'
                  : 'Commission OK'
            }
            tone={commissionTone}
          />
        </div>
      </Field>
      <Field label="Delinquent status">
        <StatusPill
          label={validator.delinquent ? 'Delinquent — earning 0 rewards' : 'Current — voting'}
          tone={validator.delinquent ? 'bad' : 'good'}
        />
      </Field>
      <Field label="Activated stake">
        {formatSol(validator.activatedStakeLamports, 2)}
        {validator.activatedStakeShare !== null
          ? ` · ${(validator.activatedStakeShare * 100).toFixed(3)}% of voted stake`
          : ''}
      </Field>
      <Field label="Last vote / root slot">
        {validator.lastVote.toLocaleString('en-US')} / {validator.rootSlot.toLocaleString('en-US')}
      </Field>
      <div className="md:col-span-2">
        <Field label="Recent epoch vote credits">
          {validator.epochCredits.length === 0 ? (
            <span>No recent epoch credits were returned.</span>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="text-[var(--muted)]">
                  <tr>
                    <th className="py-1 pr-4">Epoch</th>
                    <th className="py-1 pr-4">Credits earned</th>
                    <th className="py-1">Total credits</th>
                  </tr>
                </thead>
                <tbody>
                  {validator.epochCredits.map((row) => (
                    <tr key={row.epoch} className="border-t border-[var(--line)]">
                      <td className="py-1 pr-4">{row.epoch}</td>
                      <td className="py-1 pr-4">{row.earned}</td>
                      <td className="py-1">{row.credits}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Field>
      </div>
    </div>
  )
}

function StakeDetails({ report }: { report: StakeReport }) {
  const clickableIds = report.source === 'live'
  const stakedSol = lamportsToSol(report.stakedLamports)
  return (
    <div className="space-y-4">
      {report.source === 'example' ? (
        <p className="rounded-xl border border-[var(--gold)] bg-[rgba(240,193,75,0.08)] px-4 py-3 text-sm">
          Example / Replay Data. These IDs are synthetic teaching labels, not live accounts, and they are not
          clickable.
        </p>
      ) : null}
      <div className="grid gap-3 md:grid-cols-2">
        <Field label="Stake account">
          <CopyableId value={report.address} clickable={clickableIds} />
        </Field>
        <Field label="Stake state">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-lg font-semibold">{report.stakeState}</span>
            <StatusPill label={`Epoch ${report.currentEpoch}`} tone="muted" />
          </div>
        </Field>
        <Field label="Staked SOL">
          {formatSol(report.stakedLamports)}
          {report.solUsd !== null ? ` · about ${formatUsd(stakedSol, report.solUsd)}` : ''}
        </Field>
        <Field label="Rent-exempt reserve">
          {formatSol(report.rentExemptReserveLamports)}
          <div className="text-[var(--muted)]">Account balance {formatSol(report.accountLamports)}</div>
        </Field>
        <Field label="Staker authority">
          {report.staker ? <CopyableId value={report.staker} clickable={clickableIds} /> : 'Not set'}
        </Field>
        <Field label="Withdrawer authority">
          {report.withdrawer ? <CopyableId value={report.withdrawer} clickable={clickableIds} /> : 'Not set'}
          {report.authoritiesMatch === false ? (
            <div className="mt-2">
              <StatusPill label="Staker ≠ Withdrawer" tone="bad" />
            </div>
          ) : report.authoritiesMatch === true ? (
            <div className="mt-2">
              <StatusPill label="Staker matches Withdrawer" tone="good" />
            </div>
          ) : null}
        </Field>
        <Field label="Lockup">
          {report.lockup ? (
            <div className="space-y-1">
              <div>Epoch: {report.lockup.epoch || 'None'}</div>
              <div>Unix time: {formatUnixTimestamp(report.lockup.unixTimestamp)}</div>
              <div>
                Custodian: <CopyableId value={report.lockup.custodian} clickable={clickableIds} />
              </div>
              <StatusPill
                label={report.lockup.active ? 'Active lockup' : 'No active lockup'}
                tone={report.lockup.active ? 'warn' : 'good'}
              />
            </div>
          ) : (
            'No lockup data'
          )}
        </Field>
        <Field label="Delegated validator">
          {report.votePubkey ? (
            <CopyableId value={report.votePubkey} clickable={clickableIds} />
          ) : (
            'Not delegated'
          )}
        </Field>
      </div>
      {report.validator ? (
        <div>
          <h3 className="mb-3 text-lg font-semibold">Validator health</h3>
          <ValidatorDetails validator={report.validator} clickableIds={clickableIds} />
        </div>
      ) : report.votePubkey ? (
        <p className="text-sm text-[var(--warn)]">
          The delegated vote account was not found in the live current or delinquent lists.
        </p>
      ) : null}
    </div>
  )
}

function OtherAccountDetails({
  report,
  onCheckVoteAccount,
}: {
  report: OtherAccountReport
  onCheckVoteAccount: (address: string) => void
}) {
  return (
    <div className="rounded-2xl border border-[var(--line)] bg-[var(--panel)] p-5 text-sm leading-7">
      <p>
        You pasted <span className="mono">{report.address}</span>. That account is owned by{' '}
        <span className="mono">{report.owner}</span>.
      </p>
      {report.isVoteAccount ? (
        <>
          <p className="mt-3 text-[var(--muted)]">
            This is a validator vote account, not a stake account. Stake Account Check only inspects stake
            accounts. Switch to Validator Vote Account Check to see commission, delinquent status, and vote
            credits.
          </p>
          <button
            type="button"
            className="mt-4 rounded-full bg-[var(--gold)] px-4 py-2 text-sm font-semibold text-[#1a1404]"
            onClick={() => onCheckVoteAccount(report.address)}
          >
            Check this vote account
          </button>
        </>
      ) : (
        <p className="mt-3 text-[var(--muted)]">
          This address belongs to a different Solana program, such as a token account. It is not a native stake
          account and it is not a regular wallet. Paste a stake account address, or switch to Validator Vote
          Account Check if you meant to inspect a validator.
        </p>
      )}
    </div>
  )
}

function ReportView({
  report,
  onCheckVoteAccount,
}: {
  report: CheckReport
  onCheckVoteAccount: (address: string) => void
}) {
  return (
    <div className="space-y-5">
      <VerdictCard verdict={report.verdict} />
      {report.kind === 'stake' ? <StakeDetails report={report} /> : null}
      {report.kind === 'validator' ? (
        <div className="space-y-3">
          {report.source === 'example' ? (
            <p className="rounded-xl border border-[var(--gold)] bg-[rgba(240,193,75,0.08)] px-4 py-3 text-sm">
              Example / Replay Data. Synthetic IDs are shown as plain text.
            </p>
          ) : null}
          <p className="text-sm text-[var(--muted)]">Current epoch {report.currentEpoch}</p>
          <ValidatorDetails validator={report.validator} clickableIds={report.source === 'live'} />
        </div>
      ) : null}
      {report.kind === 'wallet' ? (
        <div className="rounded-2xl border border-[var(--line)] bg-[var(--panel)] p-5 text-sm leading-7">
          <p>
            You pasted <span className="mono">{report.address}</span>. That account is owned by{' '}
            <span className="mono">{report.owner}</span>.
          </p>
          <p className="mt-3 text-[var(--muted)]">
            A wallet address holds spendable SOL. Native staking creates a separate stake account. Use the
            Phantom, Solflare, or Solscan steps below to copy the stake account address.
          </p>
        </div>
      ) : null}
      {report.kind === 'other' ? (
        <OtherAccountDetails report={report} onCheckVoteAccount={onCheckVoteAccount} />
      ) : null}
    </div>
  )
}

export default function App() {
  const [mode, setMode] = useState<LookupMode>('stake')
  const [input, setInput] = useState('')
  const [secretWarning, setSecretWarning] = useState<string | null>(null)
  const [formError, setFormError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [report, setReport] = useState<CheckReport | null>(null)
  const abortRef = useRef<AbortController | null>(null)

  const placeholder = useMemo(
    () =>
      mode === 'stake'
        ? 'Paste a stake account address, not your wallet address'
        : 'Paste a validator vote account pubkey',
    [mode],
  )

  function cancelInFlight() {
    abortRef.current?.abort()
    abortRef.current = null
  }

  useEffect(() => {
    return () => {
      abortRef.current?.abort()
    }
  }, [])

  function rejectSecret(raw: string): boolean {
    const secret = detectSecretInput(raw)
    if (!secret) return false
    cancelInFlight()
    setInput('')
    setReport(null)
    setFormError(null)
    setLoading(false)
    setSecretWarning(secret.message)
    return true
  }

  function switchMode(next: LookupMode) {
    if (next === mode) return
    cancelInFlight()
    setMode(next)
    setLoading(false)
    setReport(null)
    setFormError(null)
  }

  async function runLookup(raw: string, nextMode: LookupMode = mode) {
    if (rejectSecret(raw)) return

    const preflight = preflightLookupInput(raw)
    if (!preflight.ok) {
      cancelInFlight()
      setLoading(false)
      setSecretWarning(null)
      setReport(null)
      setFormError(
        preflight.reason === 'empty'
          ? 'Paste an address first.'
          : 'That is not a valid Solana address. It must be base58 and decode to 32 bytes.',
      )
      return
    }

    cancelInFlight()
    const controller = new AbortController()
    abortRef.current = controller
    setSecretWarning(null)
    setFormError(null)
    setLoading(true)
    setReport(null)

    try {
      const result =
        nextMode === 'stake'
          ? await checkStakeAccount(preflight.address, { signal: controller.signal })
          : await checkValidator(preflight.address, { signal: controller.signal })
      if (controller.signal.aborted) return
      setReport(result)
    } catch (error) {
      if (controller.signal.aborted || isAbortError(error)) return
      setReport({
        kind: 'rpc-unavailable',
        verdict: {
          level: 'unavailable',
          title: "Couldn't Check (RPC Unavailable)",
          summary:
            'The public Solana servers did not answer, so this tool cannot say the stake or validator is healthy.',
          reasons: ['Try again in a minute.'],
        },
      })
    } finally {
      if (abortRef.current === controller) {
        setLoading(false)
      }
    }
  }

  function onSubmit(event: FormEvent) {
    event.preventDefault()
    void runLookup(input)
  }

  return (
    <div className="mx-auto flex min-h-screen w-full max-w-5xl flex-col px-4 py-8 sm:px-6">
      <header className="mb-8 flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-center gap-4">
          <img src="/favicon.svg" alt="" className="h-14 w-14 rounded-2xl" />
          <div>
            <p className="text-xs uppercase tracking-[0.2em] text-[var(--gold)]">Costco Cat ($CCAT) community tool</p>
            <h1 className="text-3xl font-semibold sm:text-4xl">SOL Stake & Validator Health Check</h1>
            <p className="mt-1 text-sm text-[var(--muted)]">
              Read-only public analysis. No wallet connect, ever.
            </p>
          </div>
        </div>
        <StatusPill label="No wallet connect" tone="good" />
      </header>

      <section className="mb-6 rounded-2xl border border-[var(--red)] bg-[rgba(227,24,55,0.08)] p-4">
        <h2 className="text-lg font-semibold">Secret-Input Guard</h2>
        <p className="mt-2 text-sm leading-6 text-[var(--muted)]">
          Paste only a public stake account or vote account address. If a seed phrase, 64-byte JSON keypair, or
          base58 private key is pasted, this page clears the field immediately and makes zero network calls.
        </p>
        {secretWarning ? (
          <p className="mt-3 rounded-xl bg-[rgba(227,24,55,0.16)] px-3 py-2 text-sm text-[var(--bad)]">
            {secretWarning}
          </p>
        ) : null}
      </section>

      <section className="rounded-2xl border border-[var(--line)] bg-[var(--panel)] p-5">
        <div className="mb-4 flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => switchMode('stake')}
            className={`rounded-full px-4 py-2 text-sm font-semibold ${
              mode === 'stake' ? 'bg-[var(--red)] text-white' : 'bg-[var(--panel-2)] text-[var(--muted)]'
            }`}
          >
            Stake Account Check
          </button>
          <button
            type="button"
            onClick={() => switchMode('validator')}
            className={`rounded-full px-4 py-2 text-sm font-semibold ${
              mode === 'validator' ? 'bg-[var(--red)] text-white' : 'bg-[var(--panel-2)] text-[var(--muted)]'
            }`}
          >
            Validator Vote Account Check
          </button>
        </div>

        <form onSubmit={onSubmit} className="space-y-3">
          <label className="block text-sm text-[var(--muted)]" htmlFor="lookup-input">
            {mode === 'stake' ? 'Stake account address' : 'Validator vote pubkey'}
          </label>
          <textarea
            id="lookup-input"
            value={input}
            rows={3}
            placeholder={placeholder}
            className="w-full rounded-xl border border-[var(--line)] bg-[var(--bg)] px-3 py-3 text-sm outline-none ring-[var(--gold)] focus:ring-2"
            onChange={(event) => {
              const next = event.target.value
              if (rejectSecret(next)) return
              setInput(next)
              setSecretWarning(null)
            }}
            onPaste={(event) => {
              const pasted = event.clipboardData.getData('text')
              if (rejectSecret(pasted)) {
                event.preventDefault()
              }
            }}
          />
          <div className="flex flex-wrap gap-2">
            <button
              type="submit"
              disabled={loading}
              className="rounded-full bg-[var(--gold)] px-5 py-2 text-sm font-semibold text-[#1a1404] disabled:opacity-60"
            >
              {loading ? 'Checking…' : 'Check health'}
            </button>
            {mode === 'stake' ? (
              <>
                <button
                  type="button"
                  className="rounded-full border border-[var(--line)] px-4 py-2 text-sm"
                  onClick={() => {
                    setInput(LIVE_TRY_STAKE)
                    void runLookup(LIVE_TRY_STAKE, 'stake')
                  }}
                >
                  Try a live public stake account
                </button>
                <button
                  type="button"
                  className="rounded-full border border-[var(--line)] px-4 py-2 text-sm"
                  onClick={() => {
                    setInput(LIVE_TRY_WALLET)
                    void runLookup(LIVE_TRY_WALLET, 'stake')
                  }}
                >
                  Try a wallet address by mistake
                </button>
              </>
            ) : (
              EXAMPLE_VALIDATORS.map((item) => (
                <button
                  key={item.votePubkey}
                  type="button"
                  className="rounded-full border border-[var(--line)] px-4 py-2 text-sm"
                  onClick={() => {
                    setInput(item.votePubkey)
                    void runLookup(item.votePubkey, 'validator')
                  }}
                >
                  {item.label}
                </button>
              ))
            )}
          </div>
          {formError ? <p className="text-sm text-[var(--bad)]">{formError}</p> : null}
        </form>
      </section>

      <section className="mt-6">
        <h2 className="text-xl font-semibold">Example / Demo Cases</h2>
        <p className="mt-1 text-sm text-[var(--muted)]">
          One-click replay data for learning. These are labeled Example / Replay Data and use synthetic IDs.
        </p>
        <div className="mt-4 grid gap-3 md:grid-cols-3">
          {EXAMPLE_CASES.map((example) => (
            <button
              key={example.id}
              type="button"
              className="rounded-2xl border border-[var(--line)] bg-[var(--panel)] p-4 text-left hover:border-[var(--gold)]"
              onClick={() => {
                cancelInFlight()
                setLoading(false)
                setSecretWarning(null)
                setFormError(null)
                setInput('')
                setReport(example.report)
              }}
            >
              <p className="text-xs uppercase tracking-[0.16em] text-[var(--gold)]">Example / Replay Data</p>
              <h3 className="mt-2 font-semibold">{example.title}</h3>
              <p className="mt-2 text-sm leading-6 text-[var(--muted)]">{example.blurb}</p>
            </button>
          ))}
        </div>
      </section>

      <section className="mt-6">
        {report ? (
          <ReportView
            report={report}
            onCheckVoteAccount={(address) => {
              setMode('validator')
              setInput(address)
              void runLookup(address, 'validator')
            }}
          />
        ) : null}
      </section>

      <section className="mt-8 grid gap-4 md:grid-cols-2">
        <div className="rounded-2xl border border-[var(--line)] bg-[var(--panel)] p-5">
          <h2 className="text-lg font-semibold">How to fix a bad validator</h2>
          <ol className="mt-3 space-y-3 text-sm leading-6 text-[var(--muted)]">
            {FIX_STEPS.map((step) => (
              <li key={step.title}>
                <strong className="text-[var(--text)]">{step.title}.</strong> {step.body}
              </li>
            ))}
          </ol>
        </div>
        <div className="rounded-2xl border border-[var(--line)] bg-[var(--panel)] p-5">
          <h2 className="text-lg font-semibold">How to find your stake account address</h2>
          <ul className="mt-3 space-y-3 text-sm leading-6 text-[var(--muted)]">
            {FIND_STAKE_STEPS.map((step) => (
              <li key={step.title}>
                <strong className="text-[var(--text)]">{step.title}.</strong> {step.body}
              </li>
            ))}
          </ul>
        </div>
      </section>

      <footer className="mt-10 border-t border-[var(--line)] pt-5 text-sm leading-6 text-[var(--muted)]">
        Read-only educational staking health tool — not financial advice. This page never asks you to connect a
        wallet, and it never needs your seed phrase. Costco Cat ($CCAT) community members can use it to re-check
        native SOL stakes after the first deposit.
      </footer>
    </div>
  )
}

