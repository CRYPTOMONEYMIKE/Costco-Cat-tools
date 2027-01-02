import {
  DEAD_LP_USD,
  ESTABLISHED_MINTS,
  REGULATED_STABLE_MINTS,
  THIN_LP_USD,
  TOKEN_2022_PROGRAM_ID,
  WRAPPED_SOL_MINT,
} from "./constants";
import { isToken2022Program } from "./rugcheck";
import type { DexMarket, RiskBucket, RiskFlag, RugcheckSummary, TokenHoldingInput } from "./types";

export interface ClassifyInput {
  holding: TokenHoldingInput;
  market: DexMarket | null;
  rug: RugcheckSummary | null;
}

function flag(
  id: RiskFlag["id"],
  label: string,
  severity: RiskFlag["severity"],
  detail: string,
): RiskFlag {
  return { id, label, severity, detail };
}

export function classifyHolding(input: ClassifyInput): {
  bucket: RiskBucket;
  flags: RiskFlag[];
  reasons: string[];
  liquidityUsd: number | null;
} {
  const { holding, market, rug } = input;
  const flags: RiskFlag[] = [];
  const marketUnresolved = market?.resolved === false;
  const confirmedNoMarket =
    market?.resolved === true &&
    market.liquidityUsd === null &&
    market.priceUsd === null &&
    holding.program !== "native";
  const liquidityUsd = confirmedNoMarket ? null : (market?.liquidityUsd ?? rug?.totalMarketLiquidity ?? null);
  const established = ESTABLISHED_MINTS.has(holding.mint) || holding.mint === WRAPPED_SOL_MINT;
  const regulatedStable = REGULATED_STABLE_MINTS.has(holding.mint);
  const token2022 =
    holding.program === "token2022" || isToken2022Program(rug?.tokenProgram) || rug?.tokenProgram === TOKEN_2022_PROGRAM_ID;

  if (!rug || !rug.available) {
    flags.push(
      flag(
        "rugcheckUnavailable",
        "RugCheck unavailable",
        "info",
        "RugCheck did not return a report, so authority and LP-lock checks may be incomplete.",
      ),
    );
  }

  if (marketUnresolved) {
    flags.push(
      flag(
        "unpriced",
        "Unpriced / rate-limited",
        "info",
        "DexScreener omitted this mint from the batch or the lookup failed, so liquidity was not verified.",
      ),
    );
  } else if (market && market.priceUsd === null && holding.program !== "native") {
    flags.push(
      flag(
        "priceUnavailable",
        "Price unavailable",
        "info",
        "DexScreener had no Solana pair with this mint as the base token.",
      ),
    );
  }

  if (rug?.rugged) {
    flags.push(flag("rugged", "Rugged", "high", "RugCheck marked this token as rugged."));
  }

  const dead =
    !established &&
    !marketUnresolved &&
    ((liquidityUsd !== null && liquidityUsd < DEAD_LP_USD) ||
      (liquidityUsd === null &&
        market?.resolved !== false &&
        (market?.priceUsd === null || market === null) &&
        holding.program !== "native"));
  if (dead) {
    flags.push(
      flag(
        "dead",
        "Dead / no liquidity",
        "high",
        "This coin has little or no tradable liquidity, so exiting may be impossible.",
      ),
    );
  } else if (!marketUnresolved && !established && liquidityUsd !== null && liquidityUsd < THIN_LP_USD) {
    flags.push(
      flag(
        "thinLp",
        "Thin LP",
        "caution",
        `Pool depth is about $${Math.round(liquidityUsd).toLocaleString("en-US")}, which is easy to move or drain.`,
      ),
    );
  }

  if (rug?.available && rug.mintAuthority && !regulatedStable) {
    flags.push(
      flag(
        "mintAuthority",
        "Mint authority active",
        "high",
        "Someone can still mint more tokens and dilute holders.",
      ),
    );
  }
  if (rug?.available && rug.freezeAuthority && !regulatedStable) {
    flags.push(
      flag(
        "freezeAuthority",
        "Freeze authority active",
        "high",
        "Someone can freeze token accounts and block transfers.",
      ),
    );
  }

  const unlocked =
    rug?.available &&
    rug.lpLockedPct !== null &&
    rug.lpLockedPct < 50 &&
    !established &&
    (liquidityUsd === null || liquidityUsd < 250_000);
  if (unlocked) {
    flags.push(
      flag(
        "unlockedLp",
        "LP unlocked",
        liquidityUsd !== null && liquidityUsd < THIN_LP_USD ? "high" : "caution",
        `Only ${rug!.lpLockedPct!.toFixed(1)}% of LP looks locked.`,
      ),
    );
  }
  if (rug?.risks.some((r) => /lp.*(unlock|removed|pulled)|liquidity removed/i.test(`${r.name} ${r.description}`))) {
    flags.push(flag("pulledLp", "LP pulled or unlocked", "high", "RugCheck flagged unlocked or removed liquidity."));
  }

  if (token2022) {
    flags.push(
      flag(
        "token2022",
        "Token-2022",
        "caution",
        "This mint uses the Token-2022 program, which can carry extra transfer controls.",
      ),
    );
  }
  if (rug?.transferFeeBps && rug.transferFeeBps > 0) {
    flags.push(
      flag(
        "transferFee",
        "Transfer fee",
        rug.transferFeeBps >= 500 ? "high" : "caution",
        `Token-2022 transfer fee is about ${(rug.transferFeeBps / 100).toFixed(2)}%.`,
      ),
    );
  }
  if (rug?.permanentDelegate) {
    flags.push(
      flag(
        "permanentDelegate",
        "Permanent delegate",
        "high",
        "A permanent delegate can move or burn tokens from holder accounts.",
      ),
    );
  }
  if (rug?.transferHook) {
    flags.push(
      flag(
        "transferHook",
        "Transfer hook",
        "high",
        "A transfer hook program can intercept or block token transfers.",
      ),
    );
  }

  const insider =
    (rug?.topHolderPct !== null && rug?.topHolderPct !== undefined && rug.topHolderPct >= 40) ||
    (rug?.top10Pct !== null && rug?.top10Pct !== undefined && rug.top10Pct >= 80) ||
    Boolean(rug?.risks.some((r) => /insider|top holder|holder concentration/i.test(`${r.name} ${r.description}`)));
  if (insider && !established) {
    flags.push(
      flag(
        "insiderConcentration",
        "Insider concentration",
        "high",
        "A few wallets hold a large share of supply and can dump on everyone else.",
      ),
    );
  }

  if (rug?.risks.some((r) => /mutable metadata/i.test(r.name))) {
    flags.push(
      flag(
        "mutableMetadata",
        "Mutable metadata",
        "info",
        "Token name and image can still be changed by the metadata owner.",
      ),
    );
  }

  const high = flags.some((f) => f.severity === "high");
  const caution = flags.some((f) => f.severity === "caution");
  let bucket: RiskBucket = "safe";
  if (high) bucket = "high";
  else if (caution) bucket = "caution";
  else if (!established && rug?.scoreNormalised !== null && rug?.scoreNormalised !== undefined && rug.scoreNormalised >= 40) {
    bucket = "caution";
  }

  if (established && !rug?.rugged && !flags.some((f) => f.id === "mintAuthority" || f.id === "freezeAuthority")) {
    bucket = flags.some((f) => f.severity === "high") ? "caution" : "safe";
  }

  const reasons = flags.filter((f) => f.severity !== "info").map((f) => f.label);
  if (reasons.length === 0) {
    reasons.push(established ? "Established market with no critical flags" : "No critical rug flags detected");
  }

  return { bucket, flags, reasons, liquidityUsd };
}
