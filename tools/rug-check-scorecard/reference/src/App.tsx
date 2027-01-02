import { useMemo, useState } from 'react'
import { SECRET_STOP_MESSAGE, shortenMint, USDC_MINT, validateMintInput } from './lib/base58'
import { DEMO_PRESETS, type DemoId } from './lib/demos'
import { downloadBlob, renderScorecardPng, type PngFormat } from './lib/exportPng'
import { formatTimestamp } from './lib/format'
import { lookupToken } from './lib/lookup'
import { buildShareSummary, DISCLAIMER } from './lib/summary'
import type { Scorecard } from './lib/types'

type ScanState =
  | { status: 'idle' }
  | { status: 'loading'; label: string }
  | { status: 'error'; message: string; notes: string[] }
  | { status: 'ready'; card: Scorecard }

function statusLabel(status: Scorecard['checks'][number]['status']): string {
  if (status === 'pass') return 'Looks OK'
  if (status === 'warn') return 'Caution'
  if (status === 'fail') return 'Risk'
  return 'Unknown'
}

export default function App() {
  const [input, setInput] = useState('')
  const [scan, setScan] = useState<ScanState>({ status: 'idle' })
  const [copyState, setCopyState] = useState<'idle' | 'copied' | 'failed'>('idle')
  const [exportError, setExportError] = useState('')
  const [busyExport, setBusyExport] = useState<PngFormat | null>(null)

  const card = scan.status === 'ready' ? scan.card : null
  const summary = useMemo(() => (card ? buildShareSummary(card) : ''), [card])

  async function runScan(raw: string, label: string) {
    const validated = validateMintInput(raw)
    if (!validated.ok) {
      if (validated.error === SECRET_STOP_MESSAGE) setInput('')
      setScan({ status: 'error', message: validated.error, notes: [] })
      return
    }
    setCopyState('idle')
    setExportError('')
    setScan({ status: 'loading', label })
    const result = await lookupToken(validated.mint)
    if (!result.ok) {
      setScan({ status: 'error', message: result.error, notes: result.notes })
      return
    }
    setScan({ status: 'ready', card: result.card })
  }

  async function onDemo(id: DemoId) {
    const preset = DEMO_PRESETS.find((item) => item.id === id)
    if (!preset) return
    setInput(preset.mint)
    await runScan(preset.mint, preset.live ? 'Looking up live USDC data…' : `Loading ${preset.label}…`)
  }

  async function onCopy() {
    if (!summary) return
    try {
      await navigator.clipboard.writeText(summary)
      setCopyState('copied')
    } catch {
      setCopyState('failed')
    }
  }

  async function onExport(format: PngFormat) {
    if (!card) return
    setBusyExport(format)
    setExportError('')
    try {
      const blob = await renderScorecardPng(card, format)
      const slug = card.symbol.toLowerCase().replace(/[^a-z0-9]+/g, '') || 'token'
      downloadBlob(blob, `costco-cat-rug-check-${slug}-${format}.png`)
    } catch (error) {
      setExportError(error instanceof Error ? error.message : 'PNG export failed.')
    } finally {
      setBusyExport(null)
    }
  }

  return (
    <div className="page">
      <header className="hero">
        <p className="eyebrow">Costco Cat · Read-only Solana safety</p>
        <h1>15-Second Rug-Check Scorecard</h1>
        <p className="lede">
          Paste a token mint, get a plain-English safety grade, and download a shareable receipt.
          No wallet connect. No seed phrase. No signing.
        </p>
        <p className="disclaimer" role="note">
          {DISCLAIMER}
        </p>
      </header>

      <main>
        <section className="panel" aria-labelledby="scan-heading">
          <h2 id="scan-heading">Scan a token</h2>
          <form
            className="scan-form"
            onSubmit={(event) => {
              event.preventDefault()
              void runScan(input, 'Checking public data…')
            }}
          >
            <label htmlFor="mint-input">Solana mint / contract address</label>
            <div className="scan-row">
              <input
                id="mint-input"
                name="mint"
                value={input}
                onChange={(event) => setInput(event.target.value)}
                placeholder="Paste a mint address or RugCheck / DexScreener link"
                autoComplete="off"
                spellCheck={false}
                inputMode="text"
                aria-describedby="mint-help"
              />
              <button type="submit" className="primary" disabled={scan.status === 'loading'}>
                {scan.status === 'loading' ? 'Scanning…' : 'Scan'}
              </button>
            </div>
            <p id="mint-help" className="help">
              We only read public data. Links are parsed locally and never fetched. Never paste a seed phrase
              or private key. Example live mint: {shortenMint(USDC_MINT, 4)}
            </p>
          </form>

          <div className="demo-grid" role="group" aria-label="Demo presets">
            {DEMO_PRESETS.map((preset) => (
              <button
                key={preset.id}
                type="button"
                className="demo"
                onClick={() => void onDemo(preset.id)}
                disabled={scan.status === 'loading'}
              >
                <strong>{preset.label}</strong>
                <span>{preset.hint}</span>
              </button>
            ))}
          </div>
        </section>

        {scan.status === 'loading' && (
          <p className="status" role="status" aria-live="polite">
            {scan.label}
          </p>
        )}

        {scan.status === 'error' && (
          <section className="panel error" role="alert">
            <h2>Could not finish that scan</h2>
            <p>{scan.message}</p>
            {scan.notes.length > 0 && (
              <ul>
                {scan.notes.map((note) => (
                  <li key={note}>{note}</li>
                ))}
              </ul>
            )}
          </section>
        )}

        {card && (
          <section className="panel scorecard" aria-labelledby="result-heading">
            <div className="score-head">
              <div>
                <p className="eyebrow">{card.demoLabel ?? (card.source === 'partial' ? 'Partial public scan' : 'Live public scan')}</p>
                <h2 id="result-heading">
                  {card.name} <span>${card.symbol}</span>
                </h2>
                <p className="mint-line">
                  CA <code>{shortenMint(card.mint, 6)}</code>
                </p>
              </div>
              <div className={`grade grade-${card.grade}`} aria-label={`Grade ${card.grade}, score ${card.score} out of 100`}>
                <strong>{card.grade}</strong>
                <span>{card.score}/100</span>
              </div>
            </div>

            <p className="takeaway">{card.takeaway}</p>
            <p className="disclaimer">{DISCLAIMER}</p>

            {card.notes.length > 0 && (
              <ul className="notes">
                {card.notes.map((note) => (
                  <li key={note}>{note}</li>
                ))}
              </ul>
            )}

            <ol className="checks">
              {card.checks.map((check) => (
                <li key={check.id} className={`check check-${check.status}`}>
                  <div className="check-top">
                    <h3>{check.title}</h3>
                    <span>
                      {check.score}/20 · {statusLabel(check.status)}
                    </span>
                  </div>
                  <p>{check.plain}</p>
                  <details>
                    <summary>Technical details</summary>
                    <ul>
                      {check.technical.map((line) => (
                        <li key={line}>{line}</li>
                      ))}
                    </ul>
                  </details>
                </li>
              ))}
            </ol>

            <p className="stamp">Scanned {formatTimestamp(card.fetchedAt)} · costcocat.com</p>

            <div className="actions">
              <button type="button" className="primary" onClick={() => void onExport('x')} disabled={busyExport !== null}>
                {busyExport === 'x' ? 'Rendering…' : 'Download X PNG'}
              </button>
              <button type="button" onClick={() => void onExport('telegram')} disabled={busyExport !== null}>
                {busyExport === 'telegram' ? 'Rendering…' : 'Download Telegram PNG'}
              </button>
              <button type="button" onClick={() => void onCopy()}>
                {copyState === 'copied' ? 'Copied summary' : 'Copy X / Telegram summary'}
              </button>
            </div>
            {copyState === 'failed' && <p className="help">Clipboard access failed. Copy the summary from the box below.</p>}
            {exportError && <p className="help">{exportError}</p>}
            <label className="sr-only" htmlFor="share-summary">
              Share summary
            </label>
            <textarea id="share-summary" readOnly value={summary} rows={8} />
          </section>
        )}
      </main>

      <footer>
        <p>
          Costco Cat scorecards are a research aid for learning how public token checks work. They are not
          financial advice, not a guarantee, and never a request for wallet access.
        </p>
        <p>Not affiliated with Costco Wholesale.</p>
      </footer>
    </div>
  )
}
