import { SPL_TOKEN_PROGRAM, STANDARD_ATA_LAMPORTS, TOKEN_2022_PROGRAM } from "./constants";
import { DEMO_KEYS } from "./demo-keys";
import { buildRentReport, type RentReport, type TokenAccountInput } from "./rent";

export type DemoId = "trader" | "clean" | "frozen";

export interface DemoWallet {
  id: DemoId;
  name: string;
  blurb: string;
  address: string;
  solBalanceLamports: number;
  accounts: TokenAccountInput[];
  priceByMint: Record<string, number>;
}

const MINTS = {
  sampleA: "pYTgqppLWYruHUfDiV7JRC8VL8KMLVoYeRtJCCDJSHk",
  sampleB: "7TfXMj8vzkUvXfCquwbChL9iB8ZT1Vz7BczV5YYREvnh",
  sampleC: "6yS4gcNnhoYoBm4WxDrEDFHgvFhoHGi3syAh95Z5xdk4",
  sampleD: "FcfsFFM1TkSu8ZmBjmFNsiw4ZUTRvksFimy4T1Au6upn",
  frozenA: "Ey1LbL4PSiecyhHRwLLEUk8jeA1u65q43RpazgwFcKbn",
  frozenB: "FMaveTTNNeWKzrUk3RJqkpbwXkNNoeA4Unzq1FytqZzB",
  frozenC: "GG9QJs68xD41Zw2yX5Nm2R1syu8wCYXPmf1Ttm97iRWS",
  frozenD: "5PxnbjmDJy6e9LwSQAgDAJYTy8Sg3VDRFmFdchRn3bLy",
  frozenE: "AT2QNVSNLYFMRzsjB1hZJsKQuqinw4z3NfQEszLqD8ph",
  dustA: "2dPRNE3WJUN7x2cZv3YLHoCQr61hsbaGbRPhCVaWCh57",
  dustB: "4HDBWeKCYKjkFwDRz8cC5HSALXsU2keguNpgeP2yXeNA",
};

function account(
  pubkey: string,
  programId: string,
  mint: string,
  amount: string,
  extras: Partial<TokenAccountInput> = {},
): TokenAccountInput {
  return {
    pubkey,
    programId,
    mint,
    amount,
    decimals: extras.decimals ?? 6,
    uiAmount: extras.uiAmount ?? (amount === "0" ? 0 : Number(amount) / 1_000_000),
    state: extras.state ?? "initialized",
    lamports: extras.lamports ?? STANDARD_ATA_LAMPORTS,
    isNative: extras.isNative ?? false,
  };
}

function traderAccounts(): TokenAccountInput[] {
  const accounts: TokenAccountInput[] = [];
  for (let i = 0; i < 64; i++) {
    accounts.push(account(DEMO_KEYS["trader-spl"][i], SPL_TOKEN_PROGRAM, MINTS.sampleA, "0"));
  }
  for (let i = 0; i < 18; i++) {
    accounts.push(account(DEMO_KEYS["trader-t22"][i], TOKEN_2022_PROGRAM, MINTS.sampleB, "0"));
  }
  accounts.push(
    account(DEMO_KEYS.dust[0], SPL_TOKEN_PROGRAM, MINTS.dustA, "1200", { uiAmount: 0.0012 }),
    account(DEMO_KEYS.dust[1], TOKEN_2022_PROGRAM, MINTS.dustB, "400", { uiAmount: 0.0004 }),
    account(DEMO_KEYS.held[0], SPL_TOKEN_PROGRAM, MINTS.sampleC, "250000000", { uiAmount: 250 }),
    account(DEMO_KEYS.held[1], SPL_TOKEN_PROGRAM, MINTS.sampleD, "80000000", { uiAmount: 80 }),
  );
  return accounts;
}

function cleanAccounts(): TokenAccountInput[] {
  return [
    account(DEMO_KEYS.clean[0], SPL_TOKEN_PROGRAM, MINTS.sampleC, "150000000", { uiAmount: 150 }),
    account(DEMO_KEYS.clean[1], TOKEN_2022_PROGRAM, MINTS.sampleD, "42000000", { uiAmount: 42 }),
  ];
}

function frozenAccounts(): TokenAccountInput[] {
  const accounts: TokenAccountInput[] = [];
  // 8 empty SPL: 3 frozen, 5 closeable
  for (let i = 0; i < 8; i++) {
    accounts.push(
      account(DEMO_KEYS["frozen-spl"][i], SPL_TOKEN_PROGRAM, i < 3 ? MINTS.frozenA : MINTS.sampleA, "0", {
        state: i < 3 ? "frozen" : "initialized",
      }),
    );
  }
  // 4 empty Token-2022: 2 frozen, 2 closeable
  for (let i = 0; i < 4; i++) {
    accounts.push(
      account(DEMO_KEYS["frozen-t22"][i], TOKEN_2022_PROGRAM, i < 2 ? MINTS.frozenB : MINTS.sampleB, "0", {
        state: i < 2 ? "frozen" : "initialized",
      }),
    );
  }
  accounts.push(
    account(DEMO_KEYS.dust[2], SPL_TOKEN_PROGRAM, MINTS.dustA, "900", { uiAmount: 0.0009 }),
  );
  return accounts;
}

export const DEMO_WALLETS: Record<DemoId, DemoWallet> = {
  trader: {
    id: "trader",
    name: "Active Memecoin Trader",
    blurb: "64 empty SPL accounts and 18 empty Token-2022 accounts, about 0.167 SOL locked in rent.",
    address: "4ob5vsWSvoA8CVJX7V5TjZXT9HeHyTeBVTCgtnjVQQrS",
    solBalanceLamports: 1_420_000_000,
    accounts: traderAccounts(),
    priceByMint: {
      [MINTS.dustA]: 0.02,
      [MINTS.dustB]: 0.01,
      [MINTS.sampleC]: 0.04,
      [MINTS.sampleD]: 0.08,
    },
  },
  clean: {
    id: "clean",
    name: "Clean Minimal Wallet",
    blurb: "0 empty accounts. Nothing to reclaim.",
    address: "Hvd3A47vNxV8c1bPaR3iwbaviQyXg2A71hoTqRq5qFV3",
    solBalanceLamports: 860_000_000,
    accounts: cleanAccounts(),
    priceByMint: {
      [MINTS.sampleC]: 0.04,
      [MINTS.sampleD]: 0.08,
    },
  },
  frozen: {
    id: "frozen",
    name: "Frozen-Trap Wallet",
    blurb: "12 empty accounts, 5 of them frozen by scam mints. Frozen accounts cannot be closed.",
    address: "EV7gjd3N4xNGZwhgZshWg88owoN6mT5UHh38NRMFqrVg",
    solBalanceLamports: 310_000_000,
    accounts: frozenAccounts(),
    priceByMint: {
      [MINTS.dustA]: 0.02,
    },
  },
};

export function demoReport(id: DemoId, solUsd: number): RentReport {
  const demo = DEMO_WALLETS[id];
  return buildRentReport(demo.accounts, solUsd, demo.priceByMint);
}

export const DEMO_ORDER: DemoId[] = ["trader", "clean", "frozen"];
