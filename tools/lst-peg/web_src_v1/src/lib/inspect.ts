import { isLikelySolanaAddress } from "./base58";
import {
  CURATED_LSTS,
  findCuratedByAddress,
  findCuratedByMint,
  SOL_MINT,
  type CuratedLst,
} from "./catalog";
import { feeFraction, decodeStakePool, isStakePoolProgram, type StakePoolDecoded } from "./stakePool";
import { decodeMarinadeState, MARINADE_PROGRAM, MARINADE_STATE } from "./marinade";
import { getAccount, getEpoch, getJupiterPrices, getMultipleAccounts } from "./network";
import { inspectSecretInput } from "./secretGuard";
import { computeSpread, marketOnlyVerdict, verdictFromSpread, type SpreadMath, type Verdict } from "./verdict";

export type TokenCheck = {
  symbol: string;
  name: string;
  mint: string;
  kind: CuratedLst["kind"] | "custom-spl";
  poolAddress: string | null;
  marinadeState: string | null;
  notes: string;
  marketSolPerLst: number | null;
  lstUsd: number | null;
  solUsd: number | null;
  fairSolPerLst: number | null;
  totalLamports: string | null;
  poolTokenSupply: string | null;
  lastUpdateEpoch: string | null;
  marinadePriceRaw: string | null;
  msolSupply: string | null;
  currentEpoch: number | null;
  spread: SpreadMath | null;
  verdict: Verdict;
  withdrawalFeeFraction: number | null;
  withdrawalFeeLabel: string;
  checkedAtUtc: string;
  sourceAccount: string | null;
};

function utcNow(): string {
  return new Date().toISOString().replace(/\.\d{3}Z$/, "Z");
}

function marketRatio(lstUsd: number | undefined, solUsd: number | undefined): number | null {
  if (!lstUsd || !solUsd) return null;
  return lstUsd / solUsd;
}

function feeLabel(decoded: StakePoolDecoded | null): { fraction: number | null; label: string } {
  if (!decoded) {
    return { fraction: null, label: "Pool withdrawal fees may apply." };
  }
  const solFee = feeFraction(decoded.solWithdrawalFee);
  const stakeFee = feeFraction(decoded.stakeWithdrawalFee);
  if (solFee === null && stakeFee === null) {
    return { fraction: null, label: "Pool withdrawal fees may apply." };
  }
  const chosen = solFee ?? stakeFee ?? 0;
  const solText = solFee === null ? "not decoded" : `${(solFee * 100).toFixed(3)}%`;
  const stakeText = stakeFee === null ? "not decoded" : `${(stakeFee * 100).toFixed(3)}%`;
  return {
    fraction: chosen,
    label: `SOL withdrawal fee ${solText}; stake withdrawal fee ${stakeText}.`,
  };
}

function buildCheck(args: {
  curated?: CuratedLst;
  symbol: string;
  name: string;
  mint: string;
  kind: TokenCheck["kind"];
  notes: string;
  poolAddress: string | null;
  marinadeState: string | null;
  prices: Record<string, { usdPrice: number }>;
  fairSolPerLst: number | null;
  decoded: StakePoolDecoded | null;
  marinadeSupply?: bigint;
  marinadePriceRaw?: bigint;
  currentEpoch: number | null;
  checkedAtUtc: string;
}): TokenCheck {
  const lstUsd = args.prices[args.mint]?.usdPrice ?? null;
  const solUsd = args.prices[SOL_MINT]?.usdPrice ?? null;
  const marketSolPerLst = marketRatio(lstUsd ?? undefined, solUsd ?? undefined);
  const fees = feeLabel(args.decoded);
  let spread: SpreadMath | null = null;
  let verdict: Verdict;
  if (args.fairSolPerLst && marketSolPerLst) {
    spread = computeSpread(marketSolPerLst, args.fairSolPerLst);
    verdict = verdictFromSpread(spread.spreadPct);
  } else if (args.kind === "market-only") {
    verdict = marketOnlyVerdict();
  } else {
    verdict = {
      kind: "market-only",
      badge: "Needs More Data",
      headline: "Fair value or market price is missing for this token right now.",
      kidExplain: "We could not finish the comparison. Try refresh in a moment.",
    };
  }

  return {
    symbol: args.symbol,
    name: args.name,
    mint: args.mint,
    kind: args.kind,
    poolAddress: args.poolAddress,
    marinadeState: args.marinadeState,
    notes: args.notes,
    marketSolPerLst,
    lstUsd,
    solUsd,
    fairSolPerLst: args.fairSolPerLst,
    totalLamports: args.decoded ? args.decoded.totalLamports.toString() : null,
    poolTokenSupply: args.decoded ? args.decoded.poolTokenSupply.toString() : null,
    lastUpdateEpoch: args.decoded ? args.decoded.lastUpdateEpoch.toString() : null,
    marinadePriceRaw: args.marinadePriceRaw ? args.marinadePriceRaw.toString() : null,
    msolSupply: args.marinadeSupply ? args.marinadeSupply.toString() : null,
    currentEpoch: args.currentEpoch,
    spread,
    verdict,
    withdrawalFeeFraction: args.kind === "marinade" ? null : fees.fraction,
    withdrawalFeeLabel:
      args.kind === "marinade"
        ? "Marinade delayed unstake uses a ticket. Instant liquid unstake can charge a separate pool fee."
        : fees.label,
    checkedAtUtc: args.checkedAtUtc,
    sourceAccount: args.poolAddress ?? args.marinadeState,
  };
}

export async function loadDashboard(): Promise<TokenCheck[]> {
  const checkedAtUtc = utcNow();
  const poolAddresses = CURATED_LSTS.filter((item) => item.pool).map((item) => item.pool!);
  const mints = [SOL_MINT, ...CURATED_LSTS.map((item) => item.mint)];
  const [accounts, marinadeAccount, prices, currentEpoch] = await Promise.all([
    getMultipleAccounts(poolAddresses),
    getAccount(MARINADE_STATE),
    getJupiterPrices(mints),
    getEpoch(),
  ]);

  const poolByAddress = new Map(poolAddresses.map((address, i) => [address, accounts[i] ?? null]));
  const marinade =
    marinadeAccount && marinadeAccount.owner === MARINADE_PROGRAM
      ? decodeMarinadeState(marinadeAccount.data)
      : null;

  return CURATED_LSTS.map((item) => {
    if (item.kind === "spl-stake-pool" && item.pool) {
      const account = poolByAddress.get(item.pool);
      if (!account) {
        return buildCheck({
          curated: item,
          symbol: item.symbol,
          name: item.name,
          mint: item.mint,
          kind: item.kind,
          notes: item.notes,
          poolAddress: item.pool,
          marinadeState: null,
          prices,
          fairSolPerLst: null,
          decoded: null,
          currentEpoch,
          checkedAtUtc,
        });
      }
      const decoded = decodeStakePool(account.data);
      if (decoded.poolMint !== item.mint) {
        throw new Error(`${item.symbol} pool mint no longer matches the curated mint.`);
      }
      return buildCheck({
        curated: item,
        symbol: item.symbol,
        name: item.name,
        mint: item.mint,
        kind: item.kind,
        notes: item.notes,
        poolAddress: item.pool,
        marinadeState: null,
        prices,
        fairSolPerLst: decoded.fairSolPerLst,
        decoded,
        currentEpoch,
        checkedAtUtc,
      });
    }

    if (item.kind === "marinade") {
      return buildCheck({
        curated: item,
        symbol: item.symbol,
        name: item.name,
        mint: item.mint,
        kind: item.kind,
        notes: item.notes,
        poolAddress: null,
        marinadeState: item.marinadeState ?? MARINADE_STATE,
        prices,
        fairSolPerLst: marinade?.fairSolPerLst ?? null,
        decoded: null,
        marinadeSupply: marinade?.msolSupply,
        marinadePriceRaw: marinade?.msolPriceRaw,
        currentEpoch,
        checkedAtUtc,
      });
    }

    return buildCheck({
      curated: item,
      symbol: item.symbol,
      name: item.name,
      mint: item.mint,
      kind: item.kind,
      notes: item.notes,
      poolAddress: null,
      marinadeState: null,
      prices,
      fairSolPerLst: null,
      decoded: null,
      currentEpoch,
      checkedAtUtc,
    });
  });
}

export async function inspectCustomAddress(rawInput: string): Promise<TokenCheck> {
  const guard = inspectSecretInput(rawInput);
  if (guard.blocked) {
    throw new Error(guard.reason);
  }

  const address = rawInput.trim();
  if (!isLikelySolanaAddress(address)) {
    throw new Error("Paste a public Solana mint or SPL Stake Pool address. Do not paste secret words or keys.");
  }

  const checkedAtUtc = utcNow();
  const curated = findCuratedByAddress(address);
  const currentEpoch = await getEpoch();

  if (curated) {
    const dashboard = await loadDashboard();
    const match = dashboard.find((row) => row.mint === curated.mint);
    if (!match) throw new Error("Could not load that curated token.");
    return match;
  }

  const account = await getAccount(address);
  if (!account) {
    throw new Error("No account was found at that address.");
  }

  if (isStakePoolProgram(account.owner) || account.data.length >= 282) {
    try {
      const decoded = decodeStakePool(account.data);
      const prices = await getJupiterPrices([SOL_MINT, decoded.poolMint]);
      const known = findCuratedByMint(decoded.poolMint);
      return buildCheck({
        symbol: known?.symbol ?? "Custom LST",
        name: known?.name ?? "Custom SPL Stake Pool token",
        mint: decoded.poolMint,
        kind: known?.kind ?? "custom-spl",
        notes: known?.notes ?? "Decoded live from the pasted stake pool account.",
        poolAddress: address,
        marinadeState: null,
        prices,
        fairSolPerLst: decoded.fairSolPerLst,
        decoded,
        currentEpoch,
        checkedAtUtc,
      });
    } catch (error) {
      if (isStakePoolProgram(account.owner)) throw error;
    }
  }

  if (account.owner === "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA" && account.data.length === 82) {
    const prices = await getJupiterPrices([SOL_MINT, address]);
    return buildCheck({
      symbol: "Custom mint",
      name: "Unknown mint",
      mint: address,
      kind: "market-only",
      notes:
        "This mint is not in the curated list, and the public RPC cannot scan every stake pool. Paste the SPL Stake Pool address to compute fair value. Market price is shown when Jupiter has it.",
      poolAddress: null,
      marinadeState: null,
      prices,
      fairSolPerLst: null,
      decoded: null,
      currentEpoch,
      checkedAtUtc,
    });
  }

  throw new Error("That address is not a curated LST, an SPL Stake Pool, or a token mint this page can read.");
}


