export type ExitInputs = {
  amount: number;
  marketSolPerLst: number;
  fairSolPerLst: number;
  solUsd: number;
  withdrawalFeeFraction: number | null;
};

export type ExitComparison = {
  amount: number;
  sellSol: number;
  sellUsd: number;
  fairSolGross: number;
  unstakeSol: number;
  unstakeUsd: number;
  sellMinusFairSol: number;
  sellMinusFairUsd: number;
  feeApplied: boolean;
  feeFraction: number;
  takeaway: string;
};

export function compareSellVsUnstake(input: ExitInputs): ExitComparison {
  const { amount, marketSolPerLst, fairSolPerLst, solUsd } = input;
  if (!(amount > 0) || !Number.isFinite(amount)) {
    throw new Error("Enter how many tokens you hold as a number greater than zero.");
  }
  const feeFraction = input.withdrawalFeeFraction ?? 0;
  const feeApplied = input.withdrawalFeeFraction !== null;
  const sellSol = amount * marketSolPerLst;
  const fairSolGross = amount * fairSolPerLst;
  const unstakeSol = fairSolGross * (1 - feeFraction);
  const sellMinusFairSol = sellSol - fairSolGross;
  const spreadPct = ((marketSolPerLst - fairSolPerLst) / fairSolPerLst) * 100;

  let takeaway: string;
  if (spreadPct < -1.5) {
    takeaway =
      "Instant swap is faster, but it sells into the discount. If you can wait about 2–3 days, unstaking aims at the on-chain value instead of locking in the depeg.";
  } else if (spreadPct < -0.5) {
    takeaway =
      "Selling now is convenient and only a little below fair value. Waiting to unstake is usually better if you do not need the SOL today.";
  } else if (spreadPct <= 0.5) {
    takeaway =
      "Sell now and unstake are close. Instant swap makes sense if you need SOL today. Unstaking is fine if you can wait one epoch.";
  } else {
    takeaway =
      "The market is paying a premium. An instant swap can capture that extra SOL. Unstaking would give you the plain redeemable value after the wait.";
  }

  return {
    amount,
    sellSol,
    sellUsd: sellSol * solUsd,
    fairSolGross,
    unstakeSol,
    unstakeUsd: unstakeSol * solUsd,
    sellMinusFairSol,
    sellMinusFairUsd: sellMinusFairSol * solUsd,
    feeApplied,
    feeFraction,
    takeaway,
  };
}


