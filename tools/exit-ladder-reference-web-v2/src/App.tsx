import { useEffect, useMemo, useRef, useState } from 'react'
import { downloadTradePlanPng } from './lib/exportCard'
import { compactUsd, mult, pct, price, tokens, usd } from './lib/format'
import { lookupSolanaToken, lookupSolPriceUsd, quoteBuySlippage } from './lib/market'
import { planTrade, sellPctToRecoverCash } from './lib/math'
import {
  applyTokenSnapshot,
  displayTargetMcap,
  nextRungId,
  shouldApplyFetchedSolPrice,
  syncRungTargetMcaps,
} from './lib/planState'
import {
  cloneRungs,
  defaultInputs,
  LADDER_PRESETS,
  SCENARIOS,
  scenarioById,
} from './lib/scenarios'
import type { LadderPresetId, LadderRungInput, RiskMode, TradeInputs } from './lib/types'
import './App.css'

interface LookupState {
  status: 'idle' | 'loading' | 'ready' | 'error'
  message: string
  liquidityUsd: number | null
  volume24hUsd: number | null
  decimals: number | null
  quoteMessage: string
}

const emptyLookup: LookupState = {
  status: 'idle',
  message: 'Paste a Solana mint to fill symbol, price, liquidity, and 24h volume.',
  liquidityUsd: null,
  volume24hUsd: null,
  decimals: null,
  quoteMessage: '',
}

export default function App() {
  const [inputs, setInputs] = useState<TradeInputs>(() => defaultInputs())
  const [lookup, setLookup] = useState<LookupState>(emptyLookup)
  const [exportMessage, setExportMessage] = useState('')
  const [dropPreview, setDropPreview] = useState(50)
  const solPriceEdited = useRef(false)
  const lookupRequest = useRef(0)
  const quoteRequest = useRef(0)
  const rungSequence = useRef(0)
  const lookupAbort = useRef<AbortController | null>(null)
  const quoteAbort = useRef<AbortController | null>(null)

  const plan = useMemo(() => planTrade(inputs), [inputs])
  const recoverAt2x = useMemo(
    () => sellPctToRecoverCash(inputs, plan.position, 2),
    [inputs, plan.position],
  )

  useEffect(() => {
    const controller = new AbortController()
    lookupSolPriceUsd(controller.signal).then((priceUsd) => {
      if (!shouldApplyFetchedSolPrice(solPriceEdited.current, priceUsd) || priceUsd === null) return
      setInputs((current) => ({
        ...current,
        fees: { ...current.fees, solPriceUsd: priceUsd },
      }))
    }).catch(() => undefined)
    return () => {
      controller.abort()
      lookupAbort.current?.abort()
      quoteAbort.current?.abort()
    }
  }, [])

  function patch(partial: Partial<TradeInputs>) {
    setInputs((current) => ({ ...current, ...partial }))
  }

  function patchFees(partial: Partial<TradeInputs['fees']>) {
    setInputs((current) => ({ ...current, fees: { ...current.fees, ...partial } }))
  }

  function applyScenario(id: 'micro' | 'swing' | 'fomo') {
    const scenario = scenarioById(id)
    setInputs({
      ...scenario.inputs,
      fees: { ...scenario.inputs.fees, solPriceUsd: inputs.fees.solPriceUsd },
      rungs: syncRungTargetMcaps(cloneRungs(scenario.inputs.rungs), scenario.inputs.entryMcapUsd),
    })
    setLookup(emptyLookup)
    setExportMessage('')
  }

  function applyLadder(preset: LadderPresetId) {
    if (preset === 'custom') {
      patch({ ladderPreset: 'custom' })
      return
    }
    patch({
      ladderPreset: preset,
      rungs: syncRungTargetMcaps(cloneRungs(LADDER_PRESETS[preset].rungs), inputs.entryMcapUsd),
    })
  }

  function updateRung(id: string, partial: Partial<LadderRungInput>) {
    setInputs((current) => ({
      ...current,
      ladderPreset: 'custom',
      rungs: current.rungs.map((item) => {
        if (item.id !== id) return item
        const next = { ...item, ...partial }
        if (partial.targetMcap !== undefined && current.entryMcapUsd && current.entryMcapUsd > 0) {
          next.targetMode = 'mcap'
          next.multiplier = partial.targetMcap / current.entryMcapUsd
        }
        if (partial.multiplier !== undefined) {
          next.targetMode = 'multiplier'
          if (current.entryMcapUsd && current.entryMcapUsd > 0) {
            next.targetMcap = current.entryMcapUsd * partial.multiplier
          }
        }
        return next
      }),
    }))
  }

  function addRung() {
    rungSequence.current += 1
    const id = nextRungId(rungSequence.current)
    setInputs((current) => ({
      ...current,
      ladderPreset: 'custom',
      rungs: [
        ...current.rungs,
        {
          id,
          label: `Rung ${rungSequence.current}`,
          targetMode: 'multiplier',
          multiplier: 2,
          targetMcap: current.entryMcapUsd ? current.entryMcapUsd * 2 : 0,
          sellPct: 10,
        },
      ],
    }))
  }

  function removeRung(id: string) {
    setInputs((current) => ({
      ...current,
      ladderPreset: 'custom',
      rungs: current.rungs.filter((item) => item.id !== id),
    }))
  }

  async function onLookup() {
    const requestId = lookupRequest.current + 1
    lookupRequest.current = requestId
    lookupAbort.current?.abort()
    const controller = new AbortController()
    lookupAbort.current = controller
    setLookup({ ...emptyLookup, status: 'loading', message: 'Looking up that mint on DexScreener…' })
    try {
      const snapshot = await lookupSolanaToken(inputs.mint, controller.signal)
      if (requestId !== lookupRequest.current) return
      setInputs((current) => applyTokenSnapshot(current, snapshot))
      setLookup({
        status: 'ready',
        message: `${snapshot.name} (${snapshot.symbol}) loaded from the deepest Solana pair.`,
        liquidityUsd: snapshot.liquidityUsd,
        volume24hUsd: snapshot.volume24hUsd,
        decimals: snapshot.decimals,
        quoteMessage: '',
      })
    } catch (error) {
      if (requestId !== lookupRequest.current || controller.signal.aborted) return
      setLookup({
        ...emptyLookup,
        status: 'error',
        message: error instanceof Error ? error.message : 'Lookup failed.',
      })
    }
  }

  async function onQuote() {
    if (!inputs.mint.trim()) {
      setLookup((current) => ({ ...current, quoteMessage: 'Paste a mint before asking Jupiter for a size-specific quote.' }))
      return
    }
    const requestId = quoteRequest.current + 1
    quoteRequest.current = requestId
    quoteAbort.current?.abort()
    const controller = new AbortController()
    quoteAbort.current = controller
    setLookup((current) => ({ ...current, quoteMessage: 'Asking Jupiter for price impact at this position size…' }))
    try {
      const quote = await quoteBuySlippage(
        inputs.mint.trim(),
        plan.position.positionUsd,
        inputs.fees.solPriceUsd,
        controller.signal,
      )
      if (requestId !== quoteRequest.current) return
      patchFees({ slippagePct: Number(quote.priceImpactPct.toFixed(2)) })
      setLookup((current) => ({
        ...current,
        quoteMessage: `Jupiter price impact for ${usd(plan.position.positionUsd)} is ${pct(quote.priceImpactPct, 2)} via ${quote.routeLabels.join(' → ') || 'the best route'}. Slippage input updated to that estimate.`,
      }))
    } catch (error) {
      if (requestId !== quoteRequest.current || controller.signal.aborted) return
      setLookup((current) => ({
        ...current,
        quoteMessage: error instanceof Error ? error.message : 'Jupiter quote failed.',
      }))
    }
  }

  async function onExport() {
    try {
      await downloadTradePlanPng(plan)
      setExportMessage('Trade-plan PNG downloaded.')
    } catch (error) {
      setExportMessage(error instanceof Error ? error.message : 'PNG export failed.')
    }
  }


  return (
    <div className="page">
      <a className="skip" href="#planner">Skip to planner</a>
      <header className="hero">
        <div className="brand">
          <CatMark />
          <div>
            <p className="eyebrow">Costco Cat planner</p>
            <h1>Exit Ladder</h1>
            <p className="lede">
              Position sizing, take-profit ladders, and rug-survival math for memecoin trades — planned before you buy.
            </p>
          </div>
        </div>
        <p className="badge" role="status">100% Read-Only • Runs Offline • No Wallet Needed</p>
      </header>

      <section className="scenarios" aria-label="Built-in scenarios">
        <h2>Try a scenario</h2>
        <div className="scenario-grid">
          {SCENARIOS.map((scenario) => (
            <button
              key={scenario.id}
              type="button"
              className="scenario"
              data-scenario={scenario.id}
              onClick={() => applyScenario(scenario.id)}
            >
              <strong>{scenario.name}</strong>
              <span>{scenario.blurb}</span>
            </button>
          ))}
        </div>
      </section>

      <section className={`summary ${plan.position.warningLevel}`} aria-live="polite" id="planner">
        <p className="kicker">Plain-English plan</p>
        <h2>{plan.headline}</h2>
        <p>{plan.subhead}</p>
        <div className={`warning ${plan.position.warningLevel}`} data-warning={plan.position.warningLevel}>
          <strong>{plan.position.warningTitle}</strong>
          <span>{plan.position.warningDetail}</span>
        </div>
      </section>

      <div className="layout">
        <section className="panel" aria-labelledby="inputs-title">
          <h2 id="inputs-title">Position sizing & rug survival</h2>
          <div className="grid-2">
            <NumberField label="Total bankroll ($)" value={inputs.bankrollUsd} onChange={(bankrollUsd) => patch({ bankrollUsd })} />
            <label className="field">
              <span>Risk input</span>
              <select
                value={inputs.riskMode}
                onChange={(event) => patch({ riskMode: event.target.value as RiskMode })}
              >
                <option value="percent">Risk per trade (%)</option>
                <option value="maxLoss">Max loss ($)</option>
              </select>
            </label>
            {inputs.riskMode === 'percent' ? (
              <NumberField
                label="Risk per trade (%)"
                value={inputs.riskPct}
                onChange={(riskPct) => patch({ riskPct, maxLossUsd: inputs.bankrollUsd * riskPct / 100 })}
              />
            ) : (
              <NumberField
                label="Max loss ($)"
                value={inputs.maxLossUsd}
                onChange={(maxLossUsd) => patch({
                  maxLossUsd,
                  riskPct: inputs.bankrollUsd > 0 ? (maxLossUsd / inputs.bankrollUsd) * 100 : 0,
                })}
              />
            )}
            <label className="field check">
              <input
                type="checkbox"
                checked={inputs.stopMode === 'rugZero'}
                onChange={(event) => patch({
                  stopMode: event.target.checked ? 'rugZero' : 'percent',
                  stopLossPct: event.target.checked ? 100 : inputs.stopLossPct === 100 ? 25 : inputs.stopLossPct,
                })}
              />
              <span>100% Rug-Zero mode (stops may not fill)</span>
            </label>
            <NumberField
              label="Stop-loss (%)"
              value={inputs.stopMode === 'rugZero' ? 100 : inputs.stopLossPct}
              disabled={inputs.stopMode === 'rugZero'}
              onChange={(stopLossPct) => patch({ stopLossPct, stopMode: 'percent' })}
            />
            <NumberField
              label="Entry price ($)"
              value={inputs.entryPriceUsd ?? 0}
              step="any"
              onChange={(entryPriceUsd) => patch({ entryPriceUsd: entryPriceUsd > 0 ? entryPriceUsd : null })}
            />
            <NumberField
              label="Entry market cap ($)"
              value={inputs.entryMcapUsd ?? 0}
              onChange={(entryMcapUsd) => {
                const nextMcap = entryMcapUsd > 0 ? entryMcapUsd : null
                setInputs((current) => ({
                  ...current,
                  entryMcapUsd: nextMcap,
                  rungs: syncRungTargetMcaps(current.rungs, nextMcap),
                }))
              }}
            />
          </div>

          <div className="lookup">
            <label className="field grow">
              <span>Live token lookup — Solana mint</span>
              <input
                value={inputs.mint}
                onChange={(event) => patch({ mint: event.target.value })}
                placeholder="Paste a Solana mint address"
                autoComplete="off"
                spellCheck={false}
                data-mint-input
              />
            </label>
            <button type="button" onClick={onLookup} data-lookup>Look up</button>
            <button type="button" className="secondary" onClick={onQuote} data-quote>Jupiter slippage</button>
          </div>
          <p className={`hint ${lookup.status}`} data-lookup-status role="status" aria-live="polite">{lookup.message}</p>
          {lookup.status === 'ready' && (
            <dl className="mini-stats">
              <div><dt>Symbol</dt><dd>{inputs.tokenSymbol}</dd></div>
              <div><dt>Price</dt><dd>{price(inputs.entryPriceUsd)}</dd></div>
              <div><dt>Liquidity</dt><dd>{compactUsd(lookup.liquidityUsd)}</dd></div>
              <div><dt>24h volume</dt><dd>{compactUsd(lookup.volume24hUsd)}</dd></div>
            </dl>
          )}
          {lookup.quoteMessage && <p className="hint" data-quote-status role="status" aria-live="polite">{lookup.quoteMessage}</p>}

          <h3>Fee & slippage drag</h3>
          <div className="grid-2">
            <NumberField label="Priority fee / Jito tip (SOL)" value={inputs.fees.priorityFeeSol} step="any" onChange={(priorityFeeSol) => patchFees({ priorityFeeSol })} />
            <NumberField
              label="SOL price ($)"
              value={inputs.fees.solPriceUsd}
              step="any"
              onChange={(solPriceUsd) => {
                solPriceEdited.current = true
                patchFees({ solPriceUsd })
              }}
            />
            <NumberField label="Trading bot fee (%)" value={inputs.fees.botFeePct} step="any" onChange={(botFeePct) => patchFees({ botFeePct })} />
            <NumberField label="Estimated DEX slippage (%)" value={inputs.fees.slippagePct} step="any" onChange={(slippagePct) => patchFees({ slippagePct })} />
          </div>
          <p className="hint">Bot fee examples: 1% is a common Axiom, Photon, BullX, or Trojan setting. Round-trip drag assumes you buy and later sell the same bag.</p>
        </section>

        <section className="panel" aria-labelledby="size-title">
          <h2 id="size-title">Sized trade</h2>
          <dl className="stat-grid">
            <Stat label="Risk budget" value={usd(plan.position.riskBudgetUsd)} />
            <Stat label="Position size" value={usd(plan.position.positionUsd)} />
            <Stat label="Cash outlay" value={usd(plan.position.cashOutlayUsd)} />
            <Stat label="Max loss" value={usd(plan.position.maxLossUsd)} />
            <Stat label="Bankroll used" value={pct(plan.position.positionPctOfBankroll)} />
            <Stat label="Tokens bought" value={tokens(plan.position.tokensBought)} />
            <Stat label="Round-trip fee drag" value={usd(plan.fees.roundTripDragUsd)} />
            <Stat label="Drag vs position" value={pct(plan.fees.roundTripDragPctOfPosition)} />
          </dl>
          <ul className="notes">
            {plan.position.notes.map((note) => <li key={note}>{note}</li>)}
            <li>
              If you bought and immediately sold the whole bag, fees and slippage would leave about {usd(plan.fees.immediateSellNetUsd)} of the {usd(plan.fees.cashOutlayUsd)} cash outlay.
            </li>
          </ul>
        </section>
      </div>

      <section className="panel" aria-labelledby="ladder-title">
        <div className="section-head">
          <div>
            <h2 id="ladder-title">Take-profit ladder</h2>
            <p className="hint">Sell percents are shares of the original bag and must not exceed 100%.</p>
          </div>
          <button type="button" className="secondary" onClick={addRung}>Add rung</button>
        </div>
        <div className="preset-row" role="group" aria-label="Ladder presets">
          {(Object.keys(LADDER_PRESETS) as Array<Exclude<LadderPresetId, 'custom'>>).map((id) => (
            <button
              key={id}
              type="button"
              className={inputs.ladderPreset === id ? 'chip active' : 'chip'}
              aria-pressed={inputs.ladderPreset === id}
              onClick={() => applyLadder(id)}
            >
              {LADDER_PRESETS[id].name}
            </button>
          ))}
          <button
            type="button"
            className={inputs.ladderPreset === 'custom' ? 'chip active' : 'chip'}
            aria-pressed={inputs.ladderPreset === 'custom'}
            onClick={() => applyLadder('custom')}
          >
            Custom
          </button>
        </div>
        <p className="hint">
          {inputs.ladderPreset !== 'custom' ? LADDER_PRESETS[inputs.ladderPreset].blurb : 'Edit any rung. Target market cap updates the multiplier when entry market cap is set.'}
        </p>

        <div className="rung-editor">
          {inputs.rungs.map((item) => (
            <div className="rung-row" key={item.id}>
              <label className="field">
                <span>Label</span>
                <input value={item.label} onChange={(event) => updateRung(item.id, { label: event.target.value })} />
              </label>
              <NumberField label="Target multiplier" value={item.multiplier} step="any" onChange={(multiplier) => updateRung(item.id, { multiplier })} />
              <NumberField label="Target market cap ($)" value={displayTargetMcap(item, inputs.entryMcapUsd)} onChange={(targetMcap) => updateRung(item.id, { targetMcap })} />
              <NumberField label="% of bag to sell" value={item.sellPct} onChange={(sellPct) => updateRung(item.id, { sellPct })} />
              <button type="button" className="ghost" onClick={() => removeRung(item.id)} aria-label={`Remove ${item.label}`}>Remove</button>
            </div>
          ))}
        </div>

        {!plan.ladder.valid && (
          <div className="warning red" role="alert" data-ladder-error>
            <strong>Ladder needs a fix</strong>
            <span>{plan.ladder.errors.join(' ')}</span>
          </div>
        )}

        {plan.ladder.valid && (
          <>
            <p className="house" data-house-money>
              {plan.ladder.houseMoneyMultiplier
                ? `House money: principal is fully back after the ${mult(plan.ladder.houseMoneyMultiplier)} rung, with fees already deducted.`
                : 'House money is not reached by this ladder after fees. The leftover moonbag would still need to be sold.'}
              {recoverAt2x !== null && recoverAt2x <= 100
                ? ` To get cash back at 2x after fees, sell about ${pct(recoverAt2x)} of the bag.`
                : recoverAt2x !== null
                  ? ' Even selling the whole bag at 2x would not fully repay the cash outlay after fees.'
                  : ''}
            </p>
            <div className="table-wrap desktop-only">
              <table className="ladder-table">
                <thead>
                  <tr>
                    <th>Rung</th>
                    <th>Target</th>
                    <th>Price / mcap</th>
                    <th>Sell</th>
                    <th>Tokens</th>
                    <th>Gross</th>
                    <th>Fees</th>
                    <th>Net</th>
                    <th>Profit</th>
                    <th>Cash back</th>
                    <th>Moonbag left</th>
                  </tr>
                </thead>
                <tbody>
                  {plan.ladder.rungs.map((item) => (
                    <tr key={item.id} className={item.isHouseMoney ? 'house-row' : undefined} data-house-row={item.isHouseMoney ? 'yes' : 'no'}>
                      <td>{item.label}{item.isHouseMoney ? ' · House money' : item.isClassicInitialOut ? ' · Initial out' : ''}</td>
                      <td>{mult(item.multiplier)}</td>
                      <td>{price(item.targetPriceUsd)} / {compactUsd(item.targetMcapUsd)}</td>
                      <td>{pct(item.sellPct, 0)}</td>
                      <td>{tokens(item.tokensSold)}</td>
                      <td>{usd(item.grossProceedsUsd)}</td>
                      <td>{usd(item.feesAndSlippageUsd)}</td>
                      <td>{usd(item.netProceedsUsd)}</td>
                      <td>{usd(item.netProfitUsd)}</td>
                      <td>{usd(item.cumulativeNetUsd)}</td>
                      <td>{pct(item.remainingPct, 0)} · {compactUsd(item.moonbagMidValueUsd)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="rung-cards mobile-only">
              {plan.ladder.rungs.map((item) => (
                <article key={item.id} className={item.isHouseMoney ? 'rung-card house-row' : 'rung-card'}>
                  <header>
                    <strong>{item.label}</strong>
                    <span>{mult(item.multiplier)} · sell {pct(item.sellPct, 0)}</span>
                  </header>
                  {item.isHouseMoney && <p className="house">House money — principal is back</p>}
                  <dl>
                    <div><dt>Target</dt><dd>{price(item.targetPriceUsd)} · {compactUsd(item.targetMcapUsd)}</dd></div>
                    <div><dt>Net proceeds</dt><dd>{usd(item.netProceedsUsd)}</dd></div>
                    <div><dt>Fees</dt><dd>{usd(item.feesAndSlippageUsd)}</dd></div>
                    <div><dt>Cash back</dt><dd>{usd(item.cumulativeNetUsd)}</dd></div>
                    <div><dt>Moonbag left</dt><dd>{pct(item.remainingPct, 0)} · {compactUsd(item.moonbagMidValueUsd)}</dd></div>
                  </dl>
                </article>
              ))}
            </div>
            <p className="hint">Moonbag kept: {pct(plan.ladder.moonbagPct, 0)} of the original bag. Allocated sells: {pct(plan.ladder.allocatedPct, 0)}.</p>
          </>
        )}
      </section>

      <section className="panel" aria-labelledby="survival-title">
        <h2 id="survival-title">Drawdown recovery & ruin math</h2>
        <p className="lede-small">A 50% drop needs a 100% gain just to break even; an 80% drop needs a 400% gain; a 90% drop needs a 900% gain.</p>
        <label className="field slider">
          <span>Preview a drawdown: {dropPreview}%</span>
          <input
            type="range"
            min={10}
            max={95}
            step={5}
            value={dropPreview}
            onChange={(event) => setDropPreview(Number(event.target.value))}
          />
        </label>
        <div className="bars" aria-hidden="true">
          <div className="bar">
            <span>Capital left</span>
            <div className="track"><FillBar className="fill remain" widthPct={100 - dropPreview} /></div>
            <strong>{pct(100 - dropPreview, 0)}</strong>
          </div>
          <div className="bar">
            <span>Gain needed to recover</span>
            <div className="track"><FillBar className="fill recover" widthPct={Math.min(100, ((dropPreview / (100 - dropPreview)) * 100) / 9)} /></div>
            <strong>{pct((dropPreview / (100 - dropPreview)) * 100, 0)}</strong>
          </div>
        </div>

        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Drop</th>
                <th>Capital left</th>
                <th>Gain to break even</th>
              </tr>
            </thead>
            <tbody>
              {plan.drawdowns.map((row) => (
                <tr key={row.dropPct} className={row.dropPct === dropPreview ? 'house-row' : undefined}>
                  <td>{pct(row.dropPct, 0)}</td>
                  <td>{pct(row.remainingPct, 0)}</td>
                  <td>{pct(row.gainToRecoverPct, 0)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <h3>Consecutive-rug survival meter</h3>
        <p className="hint">
          Each full rug loses the current cash outlay of {usd(plan.survival.lossPerFullRugUsd)}, because a 100% wipe does not give the stop a chance to fill.
          One rug leaves {usd(plan.survival.bankrollAfterOneRugUsd)} ({pct(plan.survival.bankrollAfterOneRugPct)} of the bankroll).
        </p>
        <div className="meter-grid" data-survival>
          <Meter label="Before bankroll drops 25%" value={plan.survival.rugsBeforeDrop25} />
          <Meter label="Before bankroll drops 50%" value={plan.survival.rugsBeforeDrop50} />
          <Meter label="Before bankroll drops 75%" value={plan.survival.rugsBeforeDrop75} />
        </div>
      </section>

      <section className="panel export-panel">
        <div>
          <h2>Printable trade-plan card</h2>
          <p className="hint">Downloads a dark-mode PNG with position size, max loss, ladder rungs, fee drag, and the house-money target.</p>
          {exportMessage && <p className="hint" data-export-status>{exportMessage}</p>}
        </div>
        <button type="button" onClick={onExport} data-export>Download PNG</button>
      </section>

      <footer>
        <p>costcocat.com · exit-ladder.apps.grok.bot</p>
        <p>Planning calculator only. Not financial advice. Costco Cat is not affiliated with Costco Wholesale.</p>
      </footer>
    </div>
  )
}

function NumberField({
  label,
  value,
  onChange,
  disabled,
  step,
}: {
  label: string
  value: number
  onChange: (value: number) => void
  disabled?: boolean
  step?: string
}) {
  return (
    <label className="field">
      <span>{label}</span>
      <input
        type="number"
        inputMode="decimal"
        step={step ?? 'any'}
        value={Number.isFinite(value) ? value : 0}
        disabled={disabled}
        onChange={(event) => onChange(event.target.value === '' ? 0 : Number(event.target.value))}
      />
    </label>
  )
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt>{label}</dt>
      <dd>{value}</dd>
    </div>
  )
}

function FillBar({ className, widthPct }: { className: string; widthPct: number }) {
  const width = Math.max(0, Math.min(100, widthPct))
  return (
    <div
      className={className}
      ref={(element) => {
        if (element) element.style.width = `${width}%`
      }}
    />
  )
}

function Meter({ label, value }: { label: string; value: number }) {
  const width = Number.isFinite(value) ? Math.min(100, value * 8) : 100
  return (
    <div className="meter">
      <span>{label}</span>
      <strong>{Number.isFinite(value) ? value : '∞'}</strong>
      <div className="track"><FillBar className="fill survive" widthPct={width} /></div>
    </div>
  )
}

function CatMark() {
  return (
    <svg className="cat" viewBox="0 0 64 64" aria-hidden="true">
      <path d="M14 28 L20 12 L28 24 Z" fill="#e31837" />
      <path d="M50 28 L44 12 L36 24 Z" fill="#e31837" />
      <circle cx="32" cy="36" r="16" fill="#f4efe6" />
      <circle cx="26" cy="34" r="2.4" fill="#0c1016" />
      <circle cx="38" cy="34" r="2.4" fill="#0c1016" />
      <path d="M32 38 L29.5 41.5 H34.5 Z" fill="#e31837" />
    </svg>
  )
}
