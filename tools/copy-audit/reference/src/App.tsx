import { useEffect, useMemo, useRef, useState } from 'react'
import { PnlChart } from './components/PnlChart'
import { COPY_DELAYS, delaySecondsFor, simulateCopyReplay } from './lib/copyReplay'
import { collectTrapFlags } from './lib/detectors'
import { formatBestShare, buildVerdict, windowLabel } from './lib/verdict'
import { formatHold, formatPct, formatUsd, formatUsdSigned, formatWinRate, shortAddress } from './lib/format'
import { buildAudit } from './lib/pnl'
import { loadPreset, PRESETS } from './lib/presets'
import { exportReportPng } from './lib/reportCard'
import { scanWallet, ScanError } from './lib/solanaScan'
import { detectSecretMaterial } from './lib/stopGuard'
import { readPrefs, writePrefs } from './lib/storage'
import { buildPlainSummary, copyText } from './lib/summary'
import type { AuditWindow, CopyDelayId, SecretHit, WalletAudit } from './lib/types'

const WINDOWS: AuditWindow[] = ['7d', '30d', '90d', 'all']

export default function App() {
  const prefs = readPrefs()
  const [address, setAddress] = useState('')
  const [auditData, setAuditData] = useState<WalletAudit>(() => loadPreset('exit-trap'))
  const [windowId, setWindowId] = useState<AuditWindow>(prefs?.window ?? 'all')
  const [delayId, setDelayId] = useState<CopyDelayId>(prefs?.delayId ?? '2b')
  const [buySize, setBuySize] = useState(200)
  const [feePct, setFeePct] = useState(1.5)
  const [status, setStatus] = useState('Educational preset loaded. Paste a public wallet or pick another preset.')
  const [error, setError] = useState<string | null>(null)
  const [scanning, setScanning] = useState(false)
  const [stopHit, setStopHit] = useState<SecretHit | null>(null)
  const [detailsOpen, setDetailsOpen] = useState(false)
  const [copyNote, setCopyNote] = useState<string | null>(null)
  const scanSeqRef = useRef(0)
  const abortRef = useRef<AbortController | null>(null)
  const inputRef = useRef<HTMLInputElement | null>(null)

  const nowSec = Math.floor(auditData.meta.scannedAt / 1000)
  const audit = useMemo(() => {
    const windowedFlags = collectTrapFlags(
      auditData.trades.filter((trade) => {
        if (windowId === 'all') return true
        const days = windowId === '7d' ? 7 : windowId === '30d' ? 30 : 90
        return trade.sellTime >= nowSec - days * 86400
      }),
    )
    return buildAudit(auditData.trades, windowId, nowSec, windowedFlags)
  }, [auditData, windowId, nowSec])

  const sim = useMemo(
    () => simulateCopyReplay(audit.trades.filter((trade) => trade.basisKnown), delaySecondsFor(delayId), buySize, feePct),
    [audit.trades, delayId, buySize, feePct],
  )
  const verdict = useMemo(() => buildVerdict(audit, sim, auditData.meta), [audit, sim, auditData.meta])

  useEffect(() => {
    writePrefs({ window: windowId, delayId })
  }, [windowId, delayId])

  useEffect(() => {
    return () => {
      abortRef.current?.abort()
    }
  }, [])

  function bumpScan(): number {
    scanSeqRef.current += 1
    abortRef.current?.abort()
    abortRef.current = new AbortController()
    return scanSeqRef.current
  }

  function applyPreset(id: string) {
    bumpScan()
    setScanning(false)
    setError(null)
    setStopHit(null)
    const next = loadPreset(id)
    setAuditData(next)
    setStatus(`${next.meta.label} loaded. This is an educational reconstruction, not a live wallet.`)
  }

  function blockSecret(raw: string): boolean {
    const hit = detectSecretMaterial(raw)
    if (!hit) return false
    setAddress('')
    setStopHit(hit)
    setError(null)
    bumpScan()
    setScanning(false)
    return true
  }

  async function runLiveScan(raw: string) {
    if (blockSecret(raw)) return
    const seq = bumpScan()
    const controller = abortRef.current
    if (!controller) return
    setScanning(true)
    setError(null)
    setStatus('Starting live scan…')
    try {
      const result = await scanWallet(raw, controller.signal, (message) => {
        if (seq === scanSeqRef.current) setStatus(message)
      })
      if (seq !== scanSeqRef.current) return
      setAuditData(result)
      setStatus(result.meta.windowNote)
    } catch (err) {
      if (seq !== scanSeqRef.current) return
      if (err instanceof ScanError && err.code === 'aborted') return
      const message = err instanceof Error ? err.message : 'Scan failed.'
      setError(message)
      setStatus('Scan stopped. You can retry or open a preset.')
    } finally {
      if (seq === scanSeqRef.current) setScanning(false)
    }
  }

  const delayIndex = Math.max(
    0,
    COPY_DELAYS.findIndex((item) => item.id === delayId),
  )

  return (
    <div className="page">
      <header className="hero">
        <p className="eyebrow">Read-only · no wallet connect · public data only</p>
        <h1>Costco Cat Copy-Trader Wallet Audit</h1>
        <p className="tagline">Would YOU have made money copying this wallet?</p>
      </header>

      {stopHit ? (
        <div className="stop-banner" role="alert">
          <p>{stopHit.message}</p>
          <button type="button" onClick={() => setStopHit(null)}>
            Dismiss
          </button>
        </div>
      ) : null}

      <section className="card" aria-labelledby="scan-heading">
        <h2 id="scan-heading">Scan a public wallet</h2>
        <form
          className="scan-form"
          onSubmit={(event) => {
            event.preventDefault()
            void runLiveScan(address)
          }}
        >
          <label htmlFor="wallet-input">Public Solana address</label>
          <input
            id="wallet-input"
            ref={inputRef}
            value={address}
            autoComplete="off"
            autoCorrect="off"
            spellCheck={false}
            inputMode="text"
            placeholder="Paste a public address only"
            onPaste={(event) => {
              const text = event.clipboardData.getData('text')
              if (detectSecretMaterial(text)) {
                event.preventDefault()
                event.stopPropagation()
                setAddress('')
                setStopHit(detectSecretMaterial(text))
                bumpScan()
                setScanning(false)
              }
            }}
            onChange={(event) => {
              const next = event.target.value
              if (blockSecret(next)) return
              setAddress(next)
            }}
          />
          <button type="submit" disabled={scanning}>
            {scanning ? 'Scanning…' : 'Audit wallet'}
          </button>
        </form>
        <p className="status" aria-live="polite">
          {status}
        </p>
        {error ? (
          <p className="error" role="alert">
            {error}
          </p>
        ) : null}
        <div className="preset-grid">
          {PRESETS.map((preset) => (
            <button
              key={preset.id}
              type="button"
              className={auditData.meta.label === preset.name ? 'preset active' : 'preset'}
              onClick={() => applyPreset(preset.id)}
            >
              <strong>{preset.name}</strong>
              <span>{preset.blurb}</span>
            </button>
          ))}
        </div>
      </section>

      <section className="verdict card" aria-labelledby="verdict-heading">
        <p className="eyebrow">Plain-English verdict</p>
        <h2 id="verdict-heading">{verdict.headline}</h2>
        <p>{verdict.detail}</p>
        <button type="button" className="linkish" onClick={() => setDetailsOpen((open) => !open)} aria-expanded={detailsOpen}>
          {detailsOpen ? 'Hide technical details' : 'Show technical details'}
        </button>
        {detailsOpen ? (
          <dl className="details">
            <div>
              <dt>Source</dt>
              <dd>
                {auditData.meta.label} · {shortAddress(auditData.meta.address)}
              </dd>
            </div>
            <div>
              <dt>History</dt>
              <dd>{auditData.meta.windowNote}</dd>
            </div>
            <div>
              <dt>Events / closed trades</dt>
              <dd>
                {auditData.meta.eventCount} events · {audit.trades.length} closed in {windowLabel(audit.window)}
              </dd>
            </div>
            <div>
              <dt>Adjusted PnL excluding unbought inventory</dt>
              <dd>{formatUsdSigned(audit.adjustedPnlUsd)}</dd>
            </div>
          </dl>
        ) : null}
      </section>

      <section className="card" aria-labelledby="stats-heading">
        <div className="section-head">
          <h2 id="stats-heading">Audit breakdown</h2>
          <div className="window-toggle" role="group" aria-label="PnL window">
            {WINDOWS.map((item) => (
              <button
                key={item}
                type="button"
                className={windowId === item ? 'chip active' : 'chip'}
                onClick={() => setWindowId(item)}
              >
                {item === 'all' ? 'All recent' : item}
              </button>
            ))}
          </div>
        </div>
        {auditData.meta.partialHistory ? <p className="note">Recent window / partial history</p> : null}
        <div className="stats">
          <article>
            <h3>Realized PnL</h3>
            <p>{formatUsdSigned(audit.headlinePnlUsd)}</p>
          </article>
          <article>
            <h3>Win rate</h3>
            <p>
              {formatWinRate(audit.winRate.winRate)}
              <small>
                {audit.winRate.wins}/{audit.winRate.closedCount} closed
              </small>
            </p>
          </article>
          <article>
            <h3>Without best trade</h3>
            <p>{formatUsdSigned(audit.stripOut.pnlWithoutBestUsd)}</p>
          </article>
          <article>
            <h3>Best-trade share</h3>
            <p className="small-stat">{formatBestShare(audit)}</p>
          </article>
        </div>
      </section>

      <section className="card" aria-labelledby="flags-heading">
        <h2 id="flags-heading">Trap flags</h2>
        {audit.flags.length === 0 ? (
          <p>No transfer-dump, first-block, or microcap-exit flags in this window.</p>
        ) : (
          <ul className="flags">
            {audit.flags.map((flag) => (
              <li key={flag.id} className={flag.severity}>
                <strong>{flag.title}</strong>
                <span>{flag.detail}</span>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="card" aria-labelledby="sim-heading">
        <h2 id="sim-heading">Copy-delay replay</h2>
        <p className="note">Both lines use your buy size so the only difference is timing, fees, and slippage.</p>
        <div className="controls">
          <label htmlFor="delay-slider">
            Copy delay: {COPY_DELAYS[delayIndex]?.label}
            <input
              id="delay-slider"
              type="range"
              min={0}
              max={COPY_DELAYS.length - 1}
              step={1}
              value={delayIndex}
              onChange={(event) => {
                const next = COPY_DELAYS[Number(event.target.value)]
                if (next) setDelayId(next.id)
              }}
            />
          </label>
          <label htmlFor="size-slider">
            Your buy size: {formatUsd(buySize)}
            <input
              id="size-slider"
              type="range"
              min={25}
              max={2000}
              step={25}
              value={buySize}
              onChange={(event) => setBuySize(Number(event.target.value))}
            />
          </label>
          <label htmlFor="fee-slider">
            Fees + slippage: {feePct.toFixed(1)}%
            <input
              id="fee-slider"
              type="range"
              min={0}
              max={8}
              step={0.1}
              value={feePct}
              onChange={(event) => setFeePct(Number(event.target.value))}
            />
          </label>
        </div>
        <PnlChart leader={sim.leaderCurve} copier={sim.copierCurve} />
        <div className="legend">
          <span className="leader-swatch">Leader timing</span>
          <span className="copier-swatch">Your delayed copy</span>
        </div>
        <div className="stats">
          <article>
            <h3>Leader replay PnL</h3>
            <p>{formatUsdSigned(sim.leaderPnlUsd)}</p>
          </article>
          <article>
            <h3>Your copy PnL</h3>
            <p>{formatUsdSigned(sim.copierPnlUsd)}</p>
          </article>
          <article>
            <h3>Median copied trade</h3>
            <p>{formatPct(sim.medianCopierReturnPct)}</p>
          </article>
        </div>
      </section>

      <section className="card" aria-labelledby="trades-heading">
        <h2 id="trades-heading">Closed trades in this window</h2>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Token</th>
                <th>Hold</th>
                <th>PnL</th>
                <th>Bought?</th>
              </tr>
            </thead>
            <tbody>
              {audit.trades.length === 0 ? (
                <tr>
                  <td colSpan={4}>No closed trades in this window.</td>
                </tr>
              ) : (
                audit.trades.map((trade) => (
                  <tr key={trade.id}>
                    <td>{trade.symbol}</td>
                    <td>{formatHold(trade.holdSeconds)}</td>
                    <td>{trade.basisKnown ? formatUsdSigned(trade.pnlUsd) : 'Unknown'}</td>
                    <td>{!trade.basisKnown ? 'Buy not in window' : trade.transferredIn ? 'No — transferred in' : 'Yes'}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>

      <section className="card actions">
        <button
          type="button"
          onClick={() => {
            void exportReportPng(auditData.meta, audit, sim, verdict.headline).catch((err: unknown) => {
              setError(err instanceof Error ? err.message : 'PNG export failed.')
            })
          }}
        >
          Download 1200×675 report card
        </button>
        <button
          type="button"
          className="secondary"
          onClick={() => {
            const text = buildPlainSummary(auditData.meta, audit, sim, verdict.headline)
            void copyText(text).then((ok) => setCopyNote(ok ? 'Summary copied.' : 'Could not copy. Select the text from a download instead.'))
          }}
        >
          Copy plain-text summary
        </button>
        {copyNote ? <p className="status">{copyNote}</p> : null}
      </section>

      <footer>
        <p>NFA · Research aid only. Not affiliated with Costco Wholesale.</p>
        <p>Never paste a seed phrase or private key. Public addresses only.</p>
      </footer>
    </div>
  )
}
