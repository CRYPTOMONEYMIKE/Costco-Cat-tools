import fixtures from "./demoFixtures.json";
import { analyzeTransfers } from "./poison";
import type { DemoWallet, ScanReport, WalletTransfer } from "./types";

function transfer(
  partial: Omit<WalletTransfer, "dust" | "rawAmount"> & {
    rawAmount?: string;
    dust?: boolean;
  },
): WalletTransfer {
  return {
    rawAmount: partial.rawAmount ?? String(partial.amount),
    dust: partial.dust ?? false,
    ...partial,
  };
}

const poisoned = fixtures.wallets.poisoned;
const dust = fixtures.wallets.dust;
const clean = fixtures.wallets.clean;

export const DEMO_WALLETS: DemoWallet[] = [
  {
    id: "poisoned",
    buttonLabel: "Poisoned Active Wallet",
    title: "Poisoned Active Wallet",
    wallet: poisoned.wallet,
    summaryHint: "HIGH RISK",
    transfers: [
      transfer({
        signature: fixtures.signatures.poisoned[0],
        counterparty: poisoned.friendDeposit,
        direction: "out",
        asset: "SOL",
        amount: 2.45,
      }),
      transfer({
        signature: fixtures.signatures.poisoned[1],
        counterparty: poisoned.friendDeposit,
        direction: "out",
        asset: "USDC",
        amount: 180,
        mint: "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
      }),
      transfer({
        signature: fixtures.signatures.poisoned[2],
        counterparty: poisoned.friendDeposit,
        direction: "in",
        asset: "SOL",
        amount: 0.35,
      }),
      transfer({
        signature: fixtures.signatures.poisoned[3],
        counterparty: poisoned.binanceDeposit,
        direction: "out",
        asset: "SOL",
        amount: 1.2,
      }),
      transfer({
        signature: fixtures.signatures.poisoned[4],
        counterparty: poisoned.binanceDeposit,
        direction: "out",
        asset: "USDC",
        amount: 95.5,
        mint: "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
      }),
      transfer({
        signature: fixtures.signatures.poisoned[5],
        counterparty: poisoned.spoofs[0],
        direction: "in",
        asset: "SOL",
        amount: 0,
      }),
      transfer({
        signature: fixtures.signatures.poisoned[6],
        counterparty: poisoned.spoofs[1],
        direction: "in",
        asset: "SOL",
        amount: 0.000001,
      }),
      transfer({
        signature: fixtures.signatures.poisoned[7],
        counterparty: poisoned.spoofs[2],
        direction: "in",
        asset: "USDC",
        amount: 0.000001,
        mint: "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
      }),
    ],
  },
  {
    id: "dust",
    buttonLabel: "Dust-Spammed Wallet",
    title: "Dust-Spammed Wallet",
    wallet: dust.wallet,
    summaryHint: "CAUTION",
    transfers: [
      transfer({
        signature: fixtures.signatures.dust[0],
        counterparty: dust.friend,
        direction: "out",
        asset: "SOL",
        amount: 1.05,
      }),
      transfer({
        signature: fixtures.signatures.dust[1],
        counterparty: dust.friend,
        direction: "in",
        asset: "USDC",
        amount: 42,
        mint: "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
      }),
      ...dust.senders.map((sender, index) =>
        transfer({
          signature: fixtures.signatures.dust[index + 2],
          counterparty: sender,
          direction: "in" as const,
          asset: "SOL" as const,
          amount: 0.000001,
        }),
      ),
    ],
  },
  {
    id: "clean",
    buttonLabel: "Clean Wallet",
    title: "Clean Wallet",
    wallet: clean.wallet,
    summaryHint: "CLEAN",
    transfers: [
      transfer({
        signature: fixtures.signatures.clean[0],
        counterparty: clean.friend,
        direction: "out",
        asset: "SOL",
        amount: 0.75,
      }),
      transfer({
        signature: fixtures.signatures.clean[1],
        counterparty: clean.friend,
        direction: "in",
        asset: "SOL",
        amount: 0.2,
      }),
      transfer({
        signature: fixtures.signatures.clean[2],
        counterparty: clean.exchange,
        direction: "out",
        asset: "USDC",
        amount: 60,
        mint: "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
      }),
      transfer({
        signature: fixtures.signatures.clean[3],
        counterparty: clean.exchange,
        direction: "in",
        asset: "SOL",
        amount: 3.1,
      }),
      transfer({
        signature: fixtures.signatures.clean[4],
        counterparty: clean.merchant,
        direction: "out",
        asset: "USDC",
        amount: 18.25,
        mint: "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
      }),
      transfer({
        signature: fixtures.signatures.clean[5],
        counterparty: clean.merchant,
        direction: "in",
        asset: "SOL",
        amount: 0.05,
      }),
    ],
  },
];

export const PASTE_FIXTURES = fixtures.paste;
export const GUARD_FIXTURES = {
  xprvPubkey: fixtures.xprvPubkey,
  yprvPubkey: fixtures.yprvPubkey,
};

export function getDemoWallet(id: DemoWallet["id"]): DemoWallet {
  const found = DEMO_WALLETS.find((wallet) => wallet.id === id);
  if (!found) throw new Error(`Unknown demo wallet: ${id}`);
  return found;
}

export function scanDemoWallet(id: DemoWallet["id"]): ScanReport {
  const demo = getDemoWallet(id);
  return analyzeTransfers(demo.wallet, demo.transfers, {
    source: "demo",
    demoId: demo.id,
    demoLabel: demo.title,
  });
}
