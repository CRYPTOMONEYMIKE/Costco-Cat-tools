import { useEffect, useMemo, useRef, useState } from 'react';
import { CatMark } from './components/CatMark';
import { DEMO_SCENARIOS } from './lib/demos';
import { convertUsd, formatMoney, formatPct, formatTokenAmount, shortMint } from './lib/format';
import { inspectMintInput, inspectWalletInput } from './lib/secretGuard';
import { fetchSolPrices } from './lib/prices';
import { checkRoundTrip, formatRoundTripMessage } from './lib/roundTrip';
import { isAbortError } from './lib/http';
import { scanWallet } from './lib/scan';
import { buildVerdictModel, canvasToPngBlob, drawVerdictCard, verdictDownloadName } from './lib/verdictCard';
import { WALLET_READ_ERROR } from './constants';
import type { Currency, Holding, RoundTripResult, ScanResult, SolPrices } from './types';

type Mode = 'wallet' | 'roundtrip';

function money(amount: number | null, currency: Currency, result: ScanResult | null): string {
  if (amount == null || !result) return '—';
  return formatMoney(convertUsd(amount, currency, result.solPrices.usd, result.solPrices.cad), currency);
}

function labelClass(label: Holding['label']): string {
  if (label === 'Cash') return 'pill cash';
  if (label === 'Easy Exit') return 'pill easy';
  if (label === 'Costly Exit') return 'pill costly';
  if (label === 'Trapped') return 'pill trapped';
  return 'pill muted';
}

export default function App() {
  const [mode, setMode] = useState<Mode>('wallet');
  const [currency, setCurrency] = useState<Currency>('USD');
  const [walletInput, setWalletInput] = useState('');
  const [mintInput, setMintInput] = useState('');
  const [amountInput, setAmountInput] = useState('$100');
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState('');
  const [error, setError] = useState('');
  const [secretWarning, setSecretWarning] = useState('');
  const [result, setResult] = useState<ScanResult | null>(null);
  const [roundTrip, setRoundTrip] = useState<RoundTripResult | null>(null);
  const [junkOpen, setJunkOpen] = useState(false);
  const [livePrices, setLivePrices] = useState<SolPrices | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const scanSeqRef = useRef(0);
  const rtSeqRef = useRef(0);
  const scanAbortRef = useRef<AbortController | null>(null);
  const rtAbortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    let cancelled = false;
    fetchSolPrices()
      .then((prices) => {
        if (!cancelled) setLivePrices(prices);
      })
      .catch(() => {
        if (!cancelled) setLivePrices(null);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const activePrices = result?.solPrices ?? livePrices;
  const cadReady = activePrices?.cad != null;
  const displayCurrency: Currency = currency === 'CAD' && cadReady ? 'CAD' : 'USD';

  const verdict = useMemo(() => (result ? buildVerdictModel(result, displayCurrency) : null), [result, displayCurrency]);

  function resetMessages() {
    setError('');
    setSecretWarning('');
  }

  function loadDemo(id: string) {
    const demo = DEMO_SCENARIOS.find((item) => item.id === id);
    if (!demo) return;
    scanSeqRef.current += 1;
    scanAbortRef.current?.abort();
    scanAbortRef.current = null;
    resetMessages();
    setBusy(false);
    setRoundTrip(null);
    setResult(demo.build());
    setProgress('');
    setJunkOpen(false);
  }

  async function onScan() {
    resetMessages();
    const guarded = inspectWalletInput(walletInput);
    if (!guarded.ok) {
      if (guarded.kind === 'secret') setSecretWarning(guarded.message);
      else setError(guarded.message);
      return;
    }

    scanSeqRef.current += 1;
    const seq = scanSeqRef.current;
    scanAbortRef.current?.abort();
    const controller = new AbortController();
    scanAbortRef.current = controller;

    setBusy(true);
    setResult(null);
    setProgress('Starting read-only scan…');
    try {
      const scanned = await scanWallet(guarded.address, {
        signal: controller.signal,
        onProgress: (item) => {
          if (seq !== scanSeqRef.current) return;
          if (item.current && item.total) setProgress(`${item.stage} (${item.current}/${item.total})`);
          else setProgress(item.stage);
        },
      });
      if (seq !== scanSeqRef.current) return;
      setResult(scanned);
      setProgress('');
    } catch (err) {
      if (seq !== scanSeqRef.current || isAbortError(err) || controller.signal.aborted) return;
      const message = err instanceof Error ? err.message : WALLET_READ_ERROR;
      if (err instanceof Error && err.name === 'SecretInputError') setSecretWarning(message);
      else setError(message || WALLET_READ_ERROR);
      setResult(null);
    } finally {
      if (seq === scanSeqRef.current) setBusy(false);
    }
  }

  async function onRoundTrip() {
    resetMessages();
    const guarded = inspectMintInput(mintInput);
    if (!guarded.ok) {
      if (guarded.kind === 'secret') setSecretWarning(guarded.message);
      else setError(guarded.message);
      return;
    }

    rtSeqRef.current += 1;
    const seq = rtSeqRef.current;
    rtAbortRef.current?.abort();
    const controller = new AbortController();
    rtAbortRef.current = controller;

    setBusy(true);
    setRoundTrip(null);
    setProgress('Fetching live buy and sell quotes…');
    try {
      const multiplier =
        displayCurrency === 'CAD' && activePrices?.cad && activePrices.usd
          ? activePrices.cad / activePrices.usd
          : undefined;
      const checked = await checkRoundTrip(guarded.address, amountInput, {
        currencyUsdMultiplier: multiplier,
        currency: displayCurrency,
        signal: controller.signal,
      });
      if (seq !== rtSeqRef.current) return;
      setRoundTrip(checked);
      setProgress('');
    } catch (err) {
      if (seq !== rtSeqRef.current || isAbortError(err) || controller.signal.aborted) return;
      const message = err instanceof Error ? err.message : 'Could not check that coin right now, try again';
      if (err instanceof Error && err.name === 'SecretInputError') setSecretWarning(message);
      else setError(message);
    } finally {
      if (seq === rtSeqRef.current) setBusy(false);
    }
  }

  async function downloadVerdict() {
    if (!result || !verdict) return;
    const canvas = canvasRef.current ?? document.createElement('canvas');
    canvasRef.current = canvas;
    drawVerdictCard(canvas, verdict);
    const blob = await canvasToPngBlob(canvas);
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = verdictDownloadName(result.wallet);
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  function roundTripMoney(amountUsd: number | null): string {
    if (amountUsd == null) return '—';
    if (!activePrices) return formatMoney(amountUsd, 'USD');
    return formatMoney(convertUsd(amountUsd, displayCurrency, activePrices.usd, activePrices.cad), displayCurrency);
  }

  function roundTripTakeaway(trip: RoundTripResult): string {
    if (trip.sellUsd == null || !activePrices) return trip.message;
    return formatRoundTripMessage(trip.spendUsd, trip.sellUsd, displayCurrency, activePrices.usd, activePrices.cad);
  }

  return (
    <div className="page">
      <header className="hero-head">
        <div className="brand-row">
          <CatMark />
          <div>
            <p className="eyebrow">Costco Cat</p>
            <h1>Honest Bags</h1>
          </div>
        </div>
        <p className="lede">
          My wallet says $X on paper — how much can I really walk away with if I sell? Paste a public
          address. We look, we never touch your keys, and we never connect a wallet.
        </p>
        <div className="toolbar">
          <div className="tabs" role="tablist" aria-label="App mode">
            <button
              type="button"
              role="tab"
              aria-selected={mode === 'wallet'}
              className={mode === 'wallet' ? 'tab active' : 'tab'}
              onClick={() => setMode('wallet')}
              data-testid="mode-wallet"
            >
              Wallet Scan
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={mode === 'roundtrip'}
              className={mode === 'roundtrip' ? 'tab active' : 'tab'}
              onClick={() => setMode('roundtrip')}
              data-testid="mode-roundtrip"
            >
              Round-Trip Check
            </button>
          </div>
          <div className="currency-toggle" role="group" aria-label="Display currency">
            <button
              type="button"
              className={displayCurrency === 'USD' ? 'chip active' : 'chip'}
              onClick={() => setCurrency('USD')}
            >
              USD
            </button>
            <button
              type="button"
              className={displayCurrency === 'CAD' ? 'chip active' : 'chip'}
              onClick={() => setCurrency('CAD')}
              disabled={!cadReady}
            >
              CAD
            </button>
          </div>
        </div>
      </header>

      {secretWarning ? (
        <div className="banner danger" role="alert" data-testid="secret-warning">
          {secretWarning}
        </div>
      ) : null}
      {error ? (
        <div className="banner warn" role="alert" data-testid="error-banner">
          {error}
        </div>
      ) : null}
      {progress ? (
        <div className="banner info" data-testid="progress-banner">
          {progress}
        </div>
      ) : null}

      {mode === 'wallet' ? (
        <section className="card">
          <h2>Scan a public wallet</h2>
          <p className="help">
            Paste a wallet address or a Solscan wallet link. This is read-only. Never paste a seed
            phrase or private key.
          </p>
          <label className="field">
            <span>Public wallet address</span>
            <input
              data-testid="wallet-input"
              value={walletInput}
              onChange={(event) => setWalletInput(event.target.value)}
              placeholder="Wallet address or https://solscan.io/account/…"
              autoComplete="off"
              spellCheck={false}
            />
          </label>
          <button type="button" className="primary" onClick={() => void onScan()} disabled={busy} data-testid="scan-button">
            {busy ? 'Scanning…' : 'Scan wallet'}
          </button>

          <div className="demo-block">
            <h3>Try a sample bag</h3>
            <p className="help">One click, no wallet needed. These are offline teaching examples.</p>
            <div className="demo-grid">
              {DEMO_SCENARIOS.map((demo) => (
                <button
                  key={demo.id}
                  type="button"
                  className="demo-card"
                  onClick={() => loadDemo(demo.id)}
                  data-testid={`demo-${demo.id}`}
                >
                  <strong>{demo.title}</strong>
                  <span>{demo.blurb}</span>
                </button>
              ))}
            </div>
          </div>
        </section>
      ) : (
        <section className="card">
          <h2>If I buy $X right now, can I sell it back?</h2>
          <p className="help">
            Paste a token contract address and a dollar amount. We ask Jupiter for a live buy quote,
            then a live sell quote for that exact bag.
          </p>
          <label className="field">
            <span>Token contract address</span>
            <input
              data-testid="mint-input"
              value={mintInput}
              onChange={(event) => setMintInput(event.target.value)}
              placeholder="Token CA"
              autoComplete="off"
              spellCheck={false}
            />
          </label>
          <label className="field">
            <span>Dollar amount</span>
            <input
              data-testid="amount-input"
              value={amountInput}
              onChange={(event) => setAmountInput(event.target.value)}
              placeholder="$100 or $1,000"
              autoComplete="off"
            />
          </label>
          <button
            type="button"
            className="primary"
            onClick={() => void onRoundTrip()}
            disabled={busy}
            data-testid="roundtrip-button"
          >
            {busy ? 'Checking…' : 'Check round trip'}
          </button>
        </section>
      )}

      {mode === 'wallet' && result ? (
        <section className="results" data-testid="scan-results">
          {result.demoTitle ? (
            <p className="demo-flag" data-testid="demo-flag">
              Sample scenario: {result.demoTitle}
            </p>
          ) : null}

          <div className="compare" data-testid="hero-compare">
            <article className="stat paper">
              <p>Paper Value</p>
              <strong data-testid="hero-paper">{money(result.summary.paperUsd, displayCurrency, result)}</strong>
              <span>What the screen says you hold</span>
            </article>
            <article className="stat exit">
              <p>Real Exit Value</p>
              <strong data-testid="hero-exit">
                {result.summary.incomplete
                  ? 'Incomplete'
                  : money(result.summary.exitUsd, displayCurrency, result)}
              </strong>
              <span>What a live sell quote says you can walk away with</span>
            </article>
          </div>

          <div className="gap-row">
            <div>
              <p>Gap</p>
              <strong data-testid="hero-gap">
                {result.summary.incomplete || result.summary.gapUsd == null
                  ? '—'
                  : `${money(result.summary.gapUsd, displayCurrency, result)} (${result.summary.gapPct?.toFixed(1)}%)`}
              </strong>
            </div>
            <button type="button" className="secondary" onClick={() => void downloadVerdict()} data-testid="download-verdict">
              Download Verdict Card
            </button>
          </div>

          {result.summary.incomplete ? (
            <div className="banner warn" data-testid="incomplete-banner">
              Some quotes failed or were skipped. A failed quote is not $0. Retry the scan in a moment.
            </div>
          ) : null}

          {result.summary.top40Capped ? (
            <div className="banner info" data-testid="top40-note">
              Showing top 40 holdings. Smaller priced bags stay in the list, but the walk-away total
              waits until they can be quoted.
            </div>
          ) : null}

          <p className="takeaway" data-testid="takeaway">
            {result.summary.takeaway}
          </p>

          {currency === 'CAD' && !cadReady ? (
            <p className="help">CAD price is unavailable right now, so totals stay in USD.</p>
          ) : null}

          <div className="holdings">
            <h2>Bags</h2>
            {result.holdings.length === 0 ? (
              <p className="help">This wallet looks empty after a successful read.</p>
            ) : (
              result.holdings.map((holding) => (
                <HoldingCard
                  key={`${holding.tokenProgram}:${holding.mint}`}
                  holding={holding}
                  currency={displayCurrency}
                  result={result}
                />
              ))
            )}
          </div>

          <details
            className="junk"
            open={junkOpen}
            onToggle={(event) => setJunkOpen((event.target as HTMLDetailsElement).open)}
            data-testid="junk-bucket"
          >
            <summary>Junk / unpriced dust ({result.junk.length})</summary>
            <p className="help">
              Unpriced coins and bags under $0.50 stay here so they never clutter or distort the totals.
            </p>
            {result.junk.length === 0 ? (
              <p className="help">No dust in this scan.</p>
            ) : (
              result.junk.map((holding) => (
                <HoldingCard
                  key={`junk:${holding.tokenProgram}:${holding.mint}`}
                  holding={holding}
                  currency={displayCurrency}
                  result={result}
                />
              ))
            )}
          </details>
        </section>
      ) : null}

      {mode === 'roundtrip' && roundTrip ? (
        <section className="card" data-testid="roundtrip-results">
          <h2>Round-trip result</h2>
          <p className="takeaway">{roundTripTakeaway(roundTrip)}</p>
          <div className="compare">
            <article className="stat paper">
              <p>You spend</p>
              <strong>{roundTripMoney(roundTrip.spendUsd)}</strong>
            </article>
            <article className="stat exit">
              <p>You could sell back for</p>
              <strong>{roundTripMoney(roundTrip.sellUsd)}</strong>
            </article>
          </div>
          <p className="gap-line">
            Round-trip loss:{' '}
            {roundTrip.lossUsd == null || roundTrip.lossPct == null
              ? '— (quote did not finish)'
              : `${roundTripMoney(roundTrip.lossUsd)} (${roundTrip.lossPct.toFixed(1)}%)`}
          </p>
          <details className="tech">
            <summary>Technical Details</summary>
            <ul>
              <li>Mint: {roundTrip.mint}</li>
              <li>Buy state: {roundTrip.buyState}</li>
              <li>Sell state: {roundTrip.sellState}</li>
              <li>Buy raw SOL: {roundTrip.buySolLamports}</li>
              <li>Token raw amount: {roundTrip.tokenRaw}</li>
              <li>Sell raw SOL: {roundTrip.sellSolLamports ?? '—'}</li>
              <li>Buy impact: {roundTrip.buyImpactPct == null ? '—' : `${roundTrip.buyImpactPct.toFixed(2)}%`}</li>
              <li>Sell impact: {roundTrip.sellImpactPct == null ? '—' : `${roundTrip.sellImpactPct.toFixed(2)}%`}</li>
              <li>Buy route: {roundTrip.buyRoute.join(' → ') || '—'}</li>
              <li>Sell route: {roundTrip.sellRoute.join(' → ') || '—'}</li>
            </ul>
          </details>
        </section>
      ) : null}

      <footer className="footer">
        <p>
          Read-only Solana checker from{' '}
          <a href="https://costcocat.com" target="_blank" rel="noopener noreferrer">
            Costco Cat
          </a>
          . Not financial advice. Always keep seed phrases and private keys offline.
        </p>
      </footer>
      <canvas ref={canvasRef} className="hidden-canvas" width={1200} height={630} />
    </div>
  );
}

function HoldingCard({
  holding,
  currency,
  result,
}: {
  holding: Holding;
  currency: Currency;
  result: ScanResult;
}) {
  return (
    <article className="holding">
      <div className="holding-top">
        <div>
          <h3>
            {holding.symbol} <span>{holding.name}</span>
          </h3>
          <p className="mint">{shortMint(holding.mint)}</p>
        </div>
        <span className={labelClass(holding.label)}>{holding.label}</span>
      </div>
      <div className="holding-nums">
        <div>
          <p>Amount</p>
          <strong>{formatTokenAmount(holding.uiAmount)}</strong>
        </div>
        <div>
          <p>Paper</p>
          <strong>{money(holding.paperUsd, currency, result)}</strong>
        </div>
        <div>
          <p>Real exit</p>
          <strong>
            {holding.quoteState === 'failed'
              ? 'Retry'
              : holding.quoteState === 'no_route'
                ? formatMoney(0, currency)
                : money(holding.exitUsd, currency, result)}
          </strong>
        </div>
        <div>
          <p>Impact</p>
          <strong>{holding.priceImpactPct == null ? '—' : formatPct(holding.priceImpactPct, 1).replace('+', '')}</strong>
        </div>
      </div>
      {holding.quoteState === 'no_route' ? <p className="help">No sell route found (HTTP 400)</p> : null}
      {holding.quoteState === 'failed' ? (
        <p className="help">Quote failed or rate-limited (retry). This is not a $0 exit.</p>
      ) : null}
      <details className="tech">
        <summary>Technical Details</summary>
        <ul>
          <li>Mint: {holding.mint}</li>
          <li>Token program: {holding.tokenProgram === 'native' ? 'native SOL' : holding.tokenProgram}</li>
          <li>Raw amount: {holding.amountRaw}</li>
          <li>Decimals: {holding.decimals}</li>
          <li>Quote state: {holding.quoteState}</li>
          <li>Route: {holding.routeLabels.join(' → ') || '—'}</li>
          <li>Price impact: {holding.priceImpactPct == null ? '—' : `${holding.priceImpactPct.toFixed(4)}%`}</li>
        </ul>
      </details>
    </article>
  );
}
