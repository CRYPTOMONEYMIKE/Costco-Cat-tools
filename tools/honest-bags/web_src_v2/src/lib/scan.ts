import { JUNK_USD_THRESHOLD, SOL_MINT } from '../constants';
import type { Holding, ScanResult, TokenProgram } from '../types';
import { inspectWalletInput } from './secretGuard';
import { fetchSolBalance, fetchTokenAccounts, mergeTokenAccounts, WalletReadError } from './rpc';
import { fetchSolPrices, fetchTokenPrices } from './prices';
import { fetchJupiterQuote, sellQuoteRequest } from './quotes';
import {
  isCashMint,
  labelForHolding,
  paperValueUsd,
  quoteOutToUsd,
  rawToUi,
  summarizeHoldings,
} from './math';
import { selectQuoteTargets, splitJunk } from './buckets';
import { isAbortError, throwIfAborted } from './http';

export interface ScanProgress {
  stage: string;
  current?: number;
  total?: number;
}

function nativeSolHolding(lamports: string, solUsd: number): Holding {
  const uiAmount = rawToUi(lamports, 9);
  const paperUsd = paperValueUsd(uiAmount, solUsd);
  return {
    mint: SOL_MINT,
    symbol: 'SOL',
    name: 'Solana',
    amountRaw: lamports,
    decimals: 9,
    uiAmount,
    tokenProgram: 'native',
    paperUsd,
    exitUsd: paperUsd,
    priceImpactPct: 0,
    quoteState: 'cash',
    label: 'Cash',
    routeLabels: [],
    isJunk: false,
    quoted: false,
  };
}

function defaultSymbol(mint: string): string {
  return `${mint.slice(0, 4)}…`;
}

export async function scanWallet(
  rawInput: string,
  options: {
    fetchImpl?: typeof fetch;
    onProgress?: (progress: ScanProgress) => void;
    quoteMinIntervalMs?: number;
    signal?: AbortSignal;
  } = {},
): Promise<ScanResult> {
  const guarded = inspectWalletInput(rawInput);
  if (!guarded.ok) {
    const error = new Error(guarded.message);
    error.name = guarded.kind === 'secret' ? 'SecretInputError' : 'InvalidAddressError';
    throw error;
  }

  const fetchImpl = options.fetchImpl ?? fetch;
  const onProgress = options.onProgress ?? (() => undefined);
  const signal = options.signal;

  throwIfAborted(signal);
  onProgress({ stage: 'Reading SOL price' });
  const solPrices = await fetchSolPrices(fetchImpl, signal);

  throwIfAborted(signal);
  onProgress({ stage: 'Reading wallet balances' });
  let lamports: string;
  let accounts;
  try {
    [lamports, accounts] = await Promise.all([
      fetchSolBalance(guarded.address, { fetchImpl, signal }),
      fetchTokenAccounts(guarded.address, { fetchImpl, signal }),
    ]);
  } catch (error) {
    if (signal?.aborted || isAbortError(error)) throw error;
    if (error instanceof WalletReadError) throw error;
    throw new WalletReadError();
  }

  const merged = mergeTokenAccounts(accounts);
  const mints = merged.map((account) => account.mint);

  throwIfAborted(signal);
  onProgress({ stage: 'Pricing coins' });
  const prices = await fetchTokenPrices(mints, solPrices.usd, fetchImpl, signal);

  const holdings: Holding[] = [nativeSolHolding(lamports, solPrices.usd)];

  for (const account of merged) {
    const price = prices.get(account.mint);
    const uiAmount = rawToUi(account.amountRaw, account.decimals);
    const cash = isCashMint(account.mint, account.tokenProgram);
    const paperUsd = paperValueUsd(uiAmount, price?.usd ?? (cash ? (account.mint === SOL_MINT ? solPrices.usd : 1) : null));
    holdings.push({
      mint: account.mint,
      symbol: price?.symbol ?? (account.mint === SOL_MINT ? 'SOL' : defaultSymbol(account.mint)),
      name: price?.name ?? 'Unknown token',
      amountRaw: account.amountRaw,
      decimals: account.decimals,
      uiAmount,
      tokenProgram: account.tokenProgram as TokenProgram,
      paperUsd,
      exitUsd: cash ? paperUsd : null,
      priceImpactPct: cash ? 0 : null,
      quoteState: cash ? 'cash' : 'skipped',
      label: cash ? 'Cash' : paperUsd == null ? 'Unpriced' : 'Quote failed',
      routeLabels: [],
      isJunk: false,
      quoted: false,
    });
  }

  const { main, junk } = splitJunk(holdings);
  const { targets, capped } = selectQuoteTargets(main);
  const targetKeys = new Set(targets.map((holding) => `${holding.tokenProgram}:${holding.mint}`));

  for (const holding of main) {
    if (holding.label === 'Cash') continue;
    holding.quoted = targetKeys.has(`${holding.tokenProgram}:${holding.mint}`);
    if (!holding.quoted) {
      holding.quoteState = 'skipped';
      holding.label = 'Quote failed';
    }
  }

  let done = 0;
  for (const target of targets) {
    const holding = main.find((row) => row.mint === target.mint && row.tokenProgram === target.tokenProgram);
    if (!holding) continue;
    throwIfAborted(signal);
    onProgress({ stage: 'Asking Jupiter for sell quotes', current: done + 1, total: targets.length });
    const quote = await fetchJupiterQuote(sellQuoteRequest(holding.mint, holding.amountRaw), {
      fetchImpl,
      minIntervalMs: options.quoteMinIntervalMs,
      signal,
    });
    done += 1;

    if (quote.state === 'ok') {
      holding.quoteState = 'ok';
      holding.exitUsd = quoteOutToUsd(quote.outAmount, solPrices.usd);
      holding.priceImpactPct = quote.priceImpactPct;
      holding.routeLabels = quote.routeLabels;
    } else if (quote.state === 'no_route') {
      holding.quoteState = 'no_route';
      holding.exitUsd = 0;
      holding.priceImpactPct = 100;
      holding.routeLabels = [];
    } else {
      holding.quoteState = 'failed';
      holding.exitUsd = null;
      holding.priceImpactPct = null;
      holding.routeLabels = [];
    }

    holding.label = labelForHolding({
      isCash: false,
      paperUsd: holding.paperUsd,
      quoteState: holding.quoteState,
      priceImpactPct: holding.priceImpactPct,
      exitUsd: holding.exitUsd,
    });
  }

  for (const holding of junk) {
    holding.isJunk = true;
    holding.quoted = false;
    holding.quoteState = 'skipped';
    holding.exitUsd = null;
    holding.label = holding.paperUsd == null || holding.paperUsd < JUNK_USD_THRESHOLD ? 'Unpriced' : holding.label;
  }

  return {
    wallet: guarded.address,
    demoId: null,
    demoTitle: null,
    solLamports: lamports,
    holdings: main,
    junk,
    summary: summarizeHoldings(main, capped),
    solPrices,
    scannedAt: Date.now(),
  };
}
