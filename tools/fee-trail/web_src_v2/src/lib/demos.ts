import { encodeBase58 } from "./base58";
import type { FeeReport } from "./scan";
import { bondingCurvePda, creatorVaultPda, sharingConfigPda } from "./pda";
import { rentExemptLamports } from "./rent";

function demoKey(fill: number): string {
  return encodeBase58(Uint8Array.from({ length: 32 }, () => fill));
}

const DEMO_SOL_PRICE = 148.25;
const DEMO_VAULT_RENT = rentExemptLamports(0);

function demoMint(fill: number): string {
  return demoKey(fill);
}

function withPdas(
  mint: string,
  creator: string,
): Pick<
  FeeReport,
  | "bondingCurvePda"
  | "bondingCurveBump"
  | "creatorVaultPda"
  | "creatorVaultBump"
  | "sharingConfigPda"
  | "sharingConfigBump"
> {
  const curve = bondingCurvePda(mint);
  const vault = creatorVaultPda(creator);
  const sharing = sharingConfigPda(mint);
  return {
    bondingCurvePda: curve.address,
    bondingCurveBump: curve.bump,
    creatorVaultPda: vault.address,
    creatorVaultBump: vault.bump,
    sharingConfigPda: sharing.address,
    sharingConfigBump: sharing.bump,
  };
}

function emptyFlags(): FeeReport["flags"] {
  return {
    isMayhemMode: false,
    isCashbackCoin: false,
    isHolderReward: false,
    canEditCreatorFee: false,
    creatorFeeBps: "0",
    quoteMint: null,
  };
}

export type DemoId = "single" | "sharing-open" | "sharing-locked";

export const DEMO_BUTTONS: { id: DemoId; label: string; hint: string }[] = [
  {
    id: "single",
    label: "Single-creator coin",
    hint: "One wallet gets 100%, with unclaimed SOL in the vault",
  },
  {
    id: "sharing-open",
    label: "Fee-sharing coin",
    hint: "60/40 split, and the admin can still change it",
  },
  {
    id: "sharing-locked",
    label: "Locked community split",
    hint: "Admin revoked, so the split cannot be changed",
  },
];

export function buildDemoReport(id: DemoId): FeeReport {
  if (id === "single") {
    const mint = demoMint(21);
    const creator = demoKey(42);
    const unclaimedLamports = 1_284_000_000;
    return {
      demo: true,
      demoId: id,
      mint,
      tokenName: "Trail Sample",
      tokenSymbol: "TRAIL",
      priceUsd: 0.00042,
      solPriceUsd: DEMO_SOL_PRICE,
      ...withPdas(mint, creator),
      accountByteLength: 166,
      layout: "v166",
      complete: false,
      creator,
      sharingConfigByteLength: null,
      feeMode: "single",
      recipients: [{ address: creator, shareBps: 10_000 }],
      admin: null,
      adminRevoked: null,
      sharingStatus: null,
      vaultLamports: unclaimedLamports + DEMO_VAULT_RENT,
      vaultRentLamports: DEMO_VAULT_RENT,

      unclaimedLamports,
      unclaimedSol: unclaimedLamports / 1_000_000_000,
      unclaimedUsd: (unclaimedLamports / 1_000_000_000) * DEMO_SOL_PRICE,
      curveCreatorFeeLamports: 0,
      flags: emptyFlags(),
      curve: null,
    };
  }

  if (id === "sharing-open") {
    const mint = demoMint(22);
    const sharingCreator = sharingConfigPda(mint).address;
    const walletA = demoKey(51);
    const walletB = demoKey(52);
    const admin = demoKey(53);
    const unclaimedLamports = 420_000_000;
    return {
      demo: true,
      demoId: id,
      mint,
      tokenName: "Split Sample",
      tokenSymbol: "SPLIT",
      priceUsd: 0.0011,
      solPriceUsd: DEMO_SOL_PRICE,
      ...withPdas(mint, sharingCreator),
      accountByteLength: 206,
      layout: "v206",
      complete: true,
      creator: sharingCreator,
      sharingConfigByteLength: 1024,
      feeMode: "sharing",
      recipients: [
        { address: walletA, shareBps: 6000 },
        { address: walletB, shareBps: 4000 },
      ],
      admin,
      adminRevoked: false,
      sharingStatus: "active",
      vaultLamports: unclaimedLamports + DEMO_VAULT_RENT,
      vaultRentLamports: DEMO_VAULT_RENT,

      unclaimedLamports,
      unclaimedSol: unclaimedLamports / 1_000_000_000,
      unclaimedUsd: (unclaimedLamports / 1_000_000_000) * DEMO_SOL_PRICE,
      curveCreatorFeeLamports: 0,
      flags: emptyFlags(),
      curve: null,
    };
  }

  const mint = demoMint(23);
  const sharingCreator = sharingConfigPda(mint).address;
  const walletA = demoKey(61);
  const walletB = demoKey(62);
  const walletC = demoKey(63);
  const unclaimedLamports = 75_000_000;
  return {
    demo: true,
    demoId: id,
    mint,
    tokenName: "Commons Sample",
    tokenSymbol: "COMMONS",
    priceUsd: 0.0008,
    solPriceUsd: DEMO_SOL_PRICE,
    ...withPdas(mint, sharingCreator),
    accountByteLength: 206,
    layout: "v206",
    complete: true,
    creator: sharingCreator,
    sharingConfigByteLength: 1024,
    feeMode: "sharing",
    recipients: [
      { address: walletA, shareBps: 5000 },
      { address: walletB, shareBps: 3000 },
      { address: walletC, shareBps: 2000 },
    ],
    admin: demoKey(64),
    adminRevoked: true,
    sharingStatus: "active",
    vaultLamports: unclaimedLamports + DEMO_VAULT_RENT,
    vaultRentLamports: DEMO_VAULT_RENT,
    unclaimedLamports,
    unclaimedSol: unclaimedLamports / 1_000_000_000,
    unclaimedUsd: (unclaimedLamports / 1_000_000_000) * DEMO_SOL_PRICE,
    curveCreatorFeeLamports: 0,
    flags: emptyFlags(),
    curve: null,
  };
}
