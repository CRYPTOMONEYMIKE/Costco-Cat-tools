import { SOL_MINT } from '../constants';
import type { Currency, RoundTripResult } from '../types';
import { inspectMintInput } from './secretGuard';
import { fetchSolPrices, fetchTokenPrices } from './prices';
import { buyQuoteRequest, fetchJupiterQuote, sellQuoteRequest } from './quotes';
import { convertUsd, formatMoney } from './format';
import { lamportsToSol, parseDollarAmount, roundTripLoss, usdToLamports } from './math';

function emptyResult(
  mint: string,
  symbol: string,
  spendUsd: number,
  message: string,
): RoundTripResult {
  return {
    mint,
    symbol,
    spendUsd,
    buySolLamports: '0',
    tokenRaw: '0',
    sellSolLamports: null,
    sellUsd: null,
    lossUsd: null,
    lossPct: null,
    buyImpactPct: null,
    sellImpactPct: null,
    buyRoute: [],
    sellRoute: [],
    buyState: 'skipped',
    sellState: 'skipped',
    message,
  };
}

export function formatRoundTripMessage(
  spendUsd: number,
  sellUsd: number,
  currency: Currency,
  solUsd: number,
  solCad: number | null,
): string {
  const spend = formatMoney(convertUsd(spendUsd, currency, solUsd, solCad), currency);
  const sell = formatMoney(convertUsd(sellUsd, currency, solUsd, solCad), currency);
  return `If you buy about ${spend} right now, selling immediately would return about ${sell}.`;
}

export async function checkRoundTrip(
  mintInput: string,
  amountInput: string,
  options: {
    fetchImpl?: typeof fetch;
    currencyUsdMultiplier?: number;
    currency?: Currency;
    signal?: AbortSignal;
  } = {},
): Promise<RoundTripResult> {
  const mintGuard = inspectMintInput(mintInput);
  if (!mintGuard.ok) {
    const error = new Error(mintGuard.message);
    error.name = mintGuard.kind === 'secret' ? 'SecretInputError' : 'InvalidAddressError';
    throw error;
  }

  const spend = parseDollarAmount(amountInput);
  if (spend == null) {
    throw new Error('Enter a dollar amount like $100 or $1,000.');
  }

  if (mintGuard.address === SOL_MINT) {
    return emptyResult(
      SOL_MINT,
      'SOL',
      spend,
      'SOL is the base cash coin on Solana. You already hold it as cash, so a round-trip swap is not needed.',
    );
  }

  const fetchImpl = options.fetchImpl ?? fetch;
  const solPrices = await fetchSolPrices(fetchImpl, options.signal);
  const spendUsd = options.currencyUsdMultiplier ? spend / options.currencyUsdMultiplier : spend;
  const buyLamports = usdToLamports(spendUsd, solPrices.usd);
  if (buyLamports === '0') {
    throw new Error('That dollar amount is too small to quote.');
  }

  const prices = await fetchTokenPrices([mintGuard.address], solPrices.usd, fetchImpl, options.signal);
  const meta = prices.get(mintGuard.address);
  const currency = options.currency ?? 'USD';

  const buy = await fetchJupiterQuote(buyQuoteRequest(mintGuard.address, buyLamports), {
    fetchImpl,
    signal: options.signal,
  });
  if (buy.state !== 'ok') {
    return {
      mint: mintGuard.address,
      symbol: meta?.symbol ?? 'TOKEN',
      spendUsd,
      buySolLamports: buyLamports,
      tokenRaw: '0',
      sellSolLamports: null,
      sellUsd: null,
      lossUsd: null,
      lossPct: null,
      buyImpactPct: null,
      sellImpactPct: null,
      buyRoute: [],
      sellRoute: [],
      buyState: buy.state,
      sellState: 'skipped',
      message:
        buy.state === 'no_route'
          ? 'No buy route found (HTTP 400). This coin may not be tradable right now.'
          : 'Quote failed or rate-limited (retry). A failed quote is not the same as $0.',
    };
  }

  const sell = await fetchJupiterQuote(sellQuoteRequest(mintGuard.address, buy.outAmount), {
    fetchImpl,
    signal: options.signal,
  });
  if (sell.state !== 'ok') {
    return {
      mint: mintGuard.address,
      symbol: meta?.symbol ?? 'TOKEN',
      spendUsd,
      buySolLamports: buyLamports,
      tokenRaw: buy.outAmount,
      sellSolLamports: null,
      sellUsd: null,
      lossUsd: null,
      lossPct: null,
      buyImpactPct: buy.priceImpactPct,
      sellImpactPct: null,
      buyRoute: buy.routeLabels,
      sellRoute: [],
      buyState: 'ok',
      sellState: sell.state,
      message:
        sell.state === 'no_route'
          ? 'You could buy this coin, but no sell route was found (HTTP 400). That is a trapped bag.'
          : 'Quote failed or rate-limited (retry). A failed quote is not the same as $0.',
    };
  }

  const sellUsd = lamportsToSol(sell.outAmount) * solPrices.usd;
  const { lossUsd, lossPct } = roundTripLoss(spendUsd, sellUsd);

  return {
    mint: mintGuard.address,
    symbol: meta?.symbol ?? 'TOKEN',
    spendUsd,
    buySolLamports: buyLamports,
    tokenRaw: buy.outAmount,
    sellSolLamports: sell.outAmount,
    sellUsd,
    lossUsd,
    lossPct,
    buyImpactPct: buy.priceImpactPct,
    sellImpactPct: sell.priceImpactPct,
    buyRoute: buy.routeLabels,
    sellRoute: sell.routeLabels,
    buyState: 'ok',
    sellState: 'ok',
    message: formatRoundTripMessage(spendUsd, sellUsd, currency, solPrices.usd, solPrices.cad),
  };
}
