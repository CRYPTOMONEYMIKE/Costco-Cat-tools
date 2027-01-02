import { SOL_MINT, USDC_MINT } from '../constants';
import type { Holding, ScanResult, SolPrices } from '../types';
import { summarizeHoldings } from './math';
import { splitJunk } from './buckets';

const DEMO_PRICES: SolPrices = { usd: 150, cad: 210, source: 'coingecko' };

function holding(partial: Partial<Holding> & Pick<Holding, 'mint' | 'symbol' | 'name' | 'paperUsd' | 'label'>): Holding {
  const paperUsd = partial.paperUsd;
  return {
    amountRaw: partial.amountRaw ?? '1000000',
    decimals: partial.decimals ?? 6,
    uiAmount: partial.uiAmount ?? 1,
    tokenProgram: partial.tokenProgram ?? 'spl-token',
    exitUsd: partial.exitUsd ?? paperUsd,
    priceImpactPct: partial.priceImpactPct ?? 0,
    quoteState: partial.quoteState ?? (partial.label === 'Cash' ? 'cash' : 'ok'),
    routeLabels: partial.routeLabels ?? [],
    isJunk: partial.isJunk ?? false,
    quoted: partial.quoted ?? partial.label !== 'Cash',
    ...partial,
    paperUsd,
  };
}

function finish(id: string, title: string, rows: Holding[]): ScanResult {
  const { main, junk } = splitJunk(rows);
  return {
    wallet: 'demo',
    demoId: id,
    demoTitle: title,
    solLamports: rows.find((row) => row.tokenProgram === 'native')?.amountRaw ?? '0',
    holdings: main,
    junk,
    summary: summarizeHoldings(main, false),
    solPrices: DEMO_PRICES,
    scannedAt: Date.now(),
  };
}

export interface DemoScenario {
  id: string;
  title: string;
  blurb: string;
  build: () => ScanResult;
}

export const DEMO_SCENARIOS: DemoScenario[] = [
  {
    id: 'thin-pool',
    title: 'Thin-Pool Memecoin Bag',
    blurb: 'Paper looks chunky. A live sell quote shows the pool cannot take the whole bag at the sticker price.',
    build: () =>
      finish('thin-pool', 'Thin-Pool Memecoin Bag', [
        holding({
          mint: SOL_MINT,
          symbol: 'SOL',
          name: 'Solana',
          tokenProgram: 'native',
          amountRaw: '2500000000',
          decimals: 9,
          uiAmount: 2.5,
          paperUsd: 375,
          exitUsd: 375,
          label: 'Cash',
          quoteState: 'cash',
          quoted: false,
        }),
        holding({
          mint: USDC_MINT,
          symbol: 'USDC',
          name: 'USD Coin',
          uiAmount: 120,
          paperUsd: 120,
          exitUsd: 120,
          label: 'Cash',
          quoteState: 'cash',
          quoted: false,
        }),
        holding({
          mint: 'ThinPoolDemoMint1111111111111111111111111',
          symbol: 'THIN',
          name: 'Thin Pool Demo',
          uiAmount: 2_400_000,
          paperUsd: 960,
          exitUsd: 812,
          priceImpactPct: 8.4,
          label: 'Costly Exit',
          routeLabels: ['DemoPool'],
          tokenProgram: 'spl-token-2022',
        }),
        holding({
          mint: 'EasyBlueDemoMint111111111111111111111111',
          symbol: 'BLUE',
          name: 'Blue Chip Demo',
          uiAmount: 40,
          paperUsd: 210,
          exitUsd: 206.5,
          priceImpactPct: 1.6,
          label: 'Easy Exit',
          routeLabels: ['Orca', 'Raydium'],
        }),
        holding({
          mint: 'DustDemoMint111111111111111111111111111',
          symbol: 'DUST',
          name: 'Unpriced dust',
          uiAmount: 999999,
          paperUsd: 0.12,
          exitUsd: null,
          priceImpactPct: null,
          label: 'Unpriced',
          quoteState: 'skipped',
          quoted: false,
          isJunk: true,
        }),
      ]),
  },
  {
    id: 'clean-blue',
    title: 'Clean Blue-Chip Wallet',
    blurb: 'Mostly cash and easy exits. Paper and walk-away stay close together.',
    build: () =>
      finish('clean-blue', 'Clean Blue-Chip Wallet', [
        holding({
          mint: SOL_MINT,
          symbol: 'SOL',
          name: 'Solana',
          tokenProgram: 'native',
          amountRaw: '8000000000',
          decimals: 9,
          uiAmount: 8,
          paperUsd: 1200,
          exitUsd: 1200,
          label: 'Cash',
          quoteState: 'cash',
          quoted: false,
        }),
        holding({
          mint: USDC_MINT,
          symbol: 'USDC',
          name: 'USD Coin',
          uiAmount: 450,
          paperUsd: 450,
          exitUsd: 450,
          label: 'Cash',
          quoteState: 'cash',
          quoted: false,
        }),
        holding({
          mint: 'EasyBlueDemoMint111111111111111111111111',
          symbol: 'BLUE',
          name: 'Blue Chip Demo',
          uiAmount: 80,
          paperUsd: 420,
          exitUsd: 414.2,
          priceImpactPct: 1.3,
          label: 'Easy Exit',
          routeLabels: ['Orca'],
        }),
      ]),
  },
  {
    id: 'trapped-dead',
    title: 'Trapped Dead-Pool Bag',
    blurb: 'The screen still prints a paper number. A sell quote finds no real buyers.',
    build: () =>
      finish('trapped-dead', 'Trapped Dead-Pool Bag', [
        holding({
          mint: SOL_MINT,
          symbol: 'SOL',
          name: 'Solana',
          tokenProgram: 'native',
          amountRaw: '400000000',
          decimals: 9,
          uiAmount: 0.4,
          paperUsd: 60,
          exitUsd: 60,
          label: 'Cash',
          quoteState: 'cash',
          quoted: false,
        }),
        holding({
          mint: 'DeadPoolDemoMint11111111111111111111111',
          symbol: 'DEAD',
          name: 'Dead Pool Demo',
          uiAmount: 8_000_000,
          paperUsd: 740,
          exitUsd: 0,
          priceImpactPct: 100,
          label: 'Trapped',
          quoteState: 'no_route',
          routeLabels: [],
        }),
        holding({
          mint: 'CostlyDemoMint1111111111111111111111111',
          symbol: 'SLOW',
          name: 'Slow Exit Demo',
          uiAmount: 150000,
          paperUsd: 180,
          exitUsd: 92,
          priceImpactPct: 22,
          label: 'Trapped',
          routeLabels: ['TinyPool'],
        }),
        holding({
          mint: 'SpamDemoMint111111111111111111111111111',
          symbol: 'SPAM',
          name: 'Spam airdrop',
          uiAmount: 1,
          paperUsd: null,
          exitUsd: null,
          priceImpactPct: null,
          label: 'Unpriced',
          quoteState: 'skipped',
          quoted: false,
          isJunk: true,
        }),
      ]),
  },
];

export function getDemo(id: string): ScanResult | null {
  const found = DEMO_SCENARIOS.find((demo) => demo.id === id);
  return found ? found.build() : null;
}
