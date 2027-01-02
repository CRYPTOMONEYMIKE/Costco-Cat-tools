export type VerdictKind =
  | "healthy"
  | "slight-discount"
  | "slight-premium"
  | "depeg-warning"
  | "rich-premium"
  | "market-only";

export type SpreadMath = {
  marketSolPerLst: number;
  fairSolPerLst: number;
  spreadPct: number;
  spreadBps: number;
};

export type Verdict = {
  kind: VerdictKind;
  badge: string;
  headline: string;
  kidExplain: string;
};

export function computeSpread(marketSolPerLst: number, fairSolPerLst: number): SpreadMath {
  if (!(fairSolPerLst > 0) || !Number.isFinite(marketSolPerLst) || !Number.isFinite(fairSolPerLst)) {
    throw new Error("Need a positive fair value and a finite market price to compute spread.");
  }
  const spreadPct = ((marketSolPerLst - fairSolPerLst) / fairSolPerLst) * 100;
  return {
    marketSolPerLst,
    fairSolPerLst,
    spreadPct,
    spreadBps: spreadPct * 100,
  };
}

export function verdictFromSpread(spreadPct: number): Verdict {
  const abs = Math.abs(spreadPct);
  if (abs <= 0.5) {
    return {
      kind: "healthy",
      badge: "Healthy / Normal",
      headline: "This token is trading close to what it can redeem.",
      kidExplain:
        "Think of a gift card that is worth $10. If the store next door will buy it for about $10, everything is normal. Your staked SOL token is in that happy zone.",
    };
  }
  if (spreadPct < -1.5) {
    return {
      kind: "depeg-warning",
      badge: "Depeg Warning",
      headline: "The market price is more than 1.50% below the on-chain redeemable value.",
      kidExplain:
        "The token is on sale for less than it is really worth. If you panic-sell now, you lock in that discount. Waiting about 2–3 days to unstake can get you the full on-chain value, minus any pool fee.",
    };
  }
  if (spreadPct < -0.5) {
    return {
      kind: "slight-discount",
      badge: "Slight Discount",
      headline: "The market price is a little below fair value.",
      kidExplain:
        "Someone will buy your token today, but they want a small discount. If you can wait a couple of days, unstaking usually gets you closer to the real value.",
    };
  }
  if (spreadPct <= 1.5) {
    return {
      kind: "slight-premium",
      badge: "Slight Premium",
      headline: "The market price is a little above fair value.",
      kidExplain:
        "Buyers are paying a tiny bit extra today. That can be handy if you need SOL right now, but the extra usually is not huge.",
    };
  }
  return {
    kind: "rich-premium",
    badge: "Trading Above Fair Value",
    headline: "The market price is more than 1.50% above the on-chain redeemable value.",
    kidExplain:
      "The market is paying more than the token can redeem for. Selling now can capture that extra, but premiums can fade. Unstaking would give you the plain on-chain value after the wait.",
  };
}

export function marketOnlyVerdict(): Verdict {
  return {
    kind: "market-only",
    badge: "Market Price Only",
    headline: "This token does not use the SPL Stake Pool layout, so fair redeemable value is not computed here.",
    kidExplain:
      "We can still show what the market pays today. We cannot honestly compare that with a stake-pool redeemable value for this token.",
  };
}


