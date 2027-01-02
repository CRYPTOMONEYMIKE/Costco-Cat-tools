import { useEffect, useRef, useState } from 'react'
import { VerdictCard } from './components/VerdictCard.tsx'
import { analyzeProgram } from './lib/analyze.ts'
import { KNOWN_PROGRAMS } from './lib/directory.ts'
import { EXAMPLE_DEMOS } from './lib/examples.ts'
import { shortenAddress } from './lib/format.ts'
import { SolanaRpcClient } from './lib/rpc.ts'
import { inspectSecretInput } from './lib/secretGuard.ts'
import type { AnalysisResult } from './lib/types.ts'

const rpc = new SolanaRpcClient()

export default function App() {
  const [input, setInput] = useState('')
  const [secretWarning, setSecretWarning] = useState<string | null>(null)
  const [status, setStatus] = useState<'idle' | 'loading'>('idle')
  const [result, setResult] = useState<AnalysisResult | null>(null)
  const abortRef = useRef<AbortController | null>(null)
  const resultRef = useRef<HTMLDivElement | null>(null)
  const warningRef = useRef<HTMLParagraphElement | null>(null)

  function cancelInFlight() {
    abortRef.current?.abort()
    abortRef.current = null
  }

  useEffect(() => {
    return () => cancelInFlight()
  }, [])

  useEffect(() => {
    if (secretWarning) {
      warningRef.current?.scrollIntoView({ behavior: 'smooth', block: 'center' })
    }
  }, [secretWarning])

  useEffect(() => {
    if (result || status === 'loading') {
      resultRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
    }
  }, [result, status])

  function rejectSecret(message: string) {
    cancelInFlight()
    setInput('')
    setSecretWarning(message)
    setResult(null)
    setStatus('idle')
  }

  function handleInputChange(value: string) {
    cancelInFlight()
    setStatus('idle')
    const secret = inspectSecretInput(value)
    if (secret.blocked) {
      rejectSecret(secret.message)
      return
    }
    setSecretWarning(null)
    setInput(value)
  }

  async function runCheck(raw: string, label: string | null) {
    const secret = inspectSecretInput(raw)
    if (secret.blocked) {
      rejectSecret(secret.message)
      return
    }

    if (!raw.trim() && secretWarning) {
      return
    }

    cancelInFlight()
    const controller = new AbortController()
    abortRef.current = controller
    setSecretWarning(null)
    setStatus('loading')
    setResult(null)

    try {
      const next = await analyzeProgram(raw, {
        rpc,
        signal: controller.signal,
        programLabel: label,
      })
      if (controller.signal.aborted) return
      if (next.verdict === 'secret-blocked') {
        rejectSecret(next.kidSummary)
        return
      }
      setResult(next)
    } catch (error) {
      if (controller.signal.aborted) return
      if (error instanceof DOMException && error.name === 'AbortError') return
      setResult({
        ok: false,
        source: 'live',
        verdict: 'rpc-unavailable',
        title: "Couldn't Check (RPC Unavailable)",
        kidSummary:
          "The public Solana servers did not answer in time, so this tool cannot say whether the program is frozen or upgradeable. Try again in a minute. A failed check is never treated as Immutable.",
        programId: raw.trim() || null,
        notes: ['The check stopped because the RPC request failed.'],
      })
    } finally {
      if (abortRef.current === controller) {
        abortRef.current = null
        setStatus('idle')
      }
    }
  }

  function showExample(id: (typeof EXAMPLE_DEMOS)[number]['id']) {
    cancelInFlight()
    setStatus('idle')
    setSecretWarning(null)
    const demo = EXAMPLE_DEMOS.find((item) => item.id === id)
    if (!demo) return
    setInput('')
    setResult(demo.result)
  }

  return (
    <div className="mx-auto flex min-h-screen w-full max-w-5xl flex-col px-4 py-6 sm:px-6">
      <header className="rounded-3xl border border-[var(--line)] bg-[var(--panel)] p-5 sm:p-7">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-center gap-3">
            <img src="/favicon.svg" alt="" className="h-12 w-12 rounded-2xl" />
            <div>
              <p className="text-xs font-semibold uppercase tracking-[0.22em] text-[var(--gold)]">
                Costco Cat ($CCAT) community tool
              </p>
              <h1 className="text-3xl font-semibold text-white sm:text-4xl">Who Can Change This App?</h1>
            </div>
          </div>
          <p className="max-w-xs text-sm text-[var(--muted)]">
            Program Guard checks whether a Solana program is frozen forever or still upgradeable.
          </p>
        </div>
        <p className="mt-4 max-w-3xl text-base leading-relaxed text-[var(--text)]">
          Every Solana DeFi app, staking protocol, or lock vault runs on an on-chain program. If that
          program is still upgradeable and one wallet holds the admin key, the code could be rewritten
          later. This is a 1-click, read-only check. No wallet connect. Ever.
        </p>
      </header>

      <section className="mt-5 rounded-2xl border border-[var(--red)] bg-[#2a1218] p-4 sm:p-5">
        <h2 className="text-lg font-semibold text-white">Secret-Input Guard</h2>
        <p className="mt-2 text-sm leading-relaxed text-[#ffd5db]">
          Never paste a seed phrase, recovery words, or private key here. This box only wants a public
          Program ID. If a secret is pasted, it is rejected on your device, the field is cleared, and
          nothing is sent to the network.
        </p>
      </section>

      <section className="mt-5 rounded-2xl border border-[var(--line)] bg-[var(--panel)] p-4 sm:p-5">
        <h2 className="text-lg font-semibold text-white">Known Solana apps</h2>
        <p className="mt-1 text-sm text-[var(--muted)]">
          Beginners rarely memorize program addresses. Tap one to check it.
        </p>
        <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {KNOWN_PROGRAMS.map((program) => (
            <button
              key={program.programId}
              type="button"
              onClick={() => {
                setInput(program.programId)
                void runCheck(program.programId, program.name)
              }}
              className="rounded-2xl border border-[var(--line)] bg-[var(--panel-2)] p-4 text-left transition hover:border-[var(--gold)]"
            >
              <p className="font-semibold text-white">{program.name}</p>
              <p className="mt-1 text-sm text-[var(--muted)]">{program.blurb}</p>
              <p className="mono mt-2 text-xs text-[var(--gold)]">{shortenAddress(program.programId, 6)}</p>
            </button>
          ))}
        </div>
      </section>

      <section className="mt-5 rounded-2xl border border-[var(--line)] bg-[var(--panel)] p-4 sm:p-5">
        <h2 className="text-lg font-semibold text-white">Paste any Program ID</h2>
        <form
          className="mt-3 flex flex-col gap-3 sm:flex-row"
          onSubmit={(event) => {
            event.preventDefault()
            void runCheck(input, null)
          }}
        >
          <input
            value={input}
            onChange={(event) => handleInputChange(event.target.value)}
            onPaste={(event) => {
              const pasted = event.clipboardData.getData('text')
              const secret = inspectSecretInput(pasted)
              if (secret.blocked) {
                event.preventDefault()
                rejectSecret(secret.message)
              }
            }}
            placeholder="Public Program ID only"
            autoComplete="off"
            spellCheck={false}
            className="mono w-full rounded-xl border border-[var(--line)] bg-[#0f131c] px-4 py-3 text-sm text-white outline-none ring-[var(--gold)] focus:ring-2"
          />
          <button
            type="submit"
            disabled={status === 'loading'}
            className="rounded-xl bg-[var(--red)] px-5 py-3 font-semibold text-white disabled:opacity-60"
          >
            {status === 'loading' ? 'Checking…' : 'Check program'}
          </button>
        </form>
        <p className="mt-2 text-xs text-[var(--muted)]">
          Addresses are validated as 32-byte base58 public keys before any Solana RPC call.
        </p>
        {secretWarning ? (
          <p
            ref={warningRef}
            className="mt-3 rounded-xl bg-[#3b1720] px-3 py-2 text-sm text-white"
            role="alert"
          >
            {secretWarning}
          </p>
        ) : null}
      </section>

      <div className="mt-5" ref={resultRef}>
        {status === 'loading' ? (
          <p className="rounded-2xl border border-[var(--line)] bg-[var(--panel)] p-5 text-[var(--muted)]">
            Asking public Solana RPC… this stays read-only.
          </p>
        ) : null}
        {result ? <VerdictCard result={result} /> : null}
      </div>

      <section className="mt-5 rounded-2xl border border-dashed border-[var(--gold)] bg-[var(--panel)] p-4 sm:p-5">
        <h2 className="text-lg font-semibold text-white">Example / Replay Data</h2>
        <p className="mt-1 text-sm text-[var(--muted)]">
          These three demos are labeled practice results. They use synthetic IDs, stay on this page, and
          do not call Solana.
        </p>
        <div className="mt-4 grid gap-3 md:grid-cols-3">
          {EXAMPLE_DEMOS.map((demo) => (
            <button
              key={demo.id}
              type="button"
              onClick={() => showExample(demo.id)}
              className="rounded-2xl border border-[var(--line)] bg-[var(--panel-2)] p-4 text-left hover:border-[var(--gold)]"
            >
              <p className="text-xs font-semibold uppercase tracking-wide text-[var(--gold)]">
                Example / Replay Data
              </p>
              <p className="mt-2 font-semibold text-white">{demo.label}</p>
              <p className="mono mt-2 break-all text-xs text-[var(--muted)]">{demo.result.programId}</p>
            </button>
          ))}
        </div>
      </section>

      <footer className="mt-8 mb-4 space-y-2 text-sm text-[var(--muted)]">
        <p>
          Read-only educational program safety tool — not financial advice. Costco Cat ($CCAT) is a
          community meme coin and is not affiliated with Costco Wholesale.
        </p>
        <p>
          Live checks use public Solana RPC. Example cards are replay data for learning. Always verify
          important programs on an explorer too.
        </p>
      </footer>
    </div>
  )
}

