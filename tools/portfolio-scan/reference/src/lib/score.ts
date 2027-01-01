import type {
  ExposureBreakdown,
  HealthGrade,
  PortfolioScanResult,
  PriorityItem,
  ScanSource,
  ScanStats,
  ScoredToken,
} from "./types";

function usd(token: ScoredToken): number {
  return token.valueUsd !== null && Number.isFinite(token.valueUsd) ? Math.max(0, token.valueUsd) : 0;
}

export function computeExposure(tokens: ScoredToken[]): ExposureBreakdown {
  let safeUsd = 0;
  let cautionUsd = 0;
  let highUsd = 0;
  for (const token of tokens) {
    const value = usd(token);
    if (token.bucket === "safe") safeUsd += value;
    else if (token.bucket === "caution") cautionUsd += value;
    else highUsd += value;
  }
  const totalUsd = safeUsd + cautionUsd + highUsd;
  const pct = (part: number) => (totalUsd > 0 ? (part / totalUsd) * 100 : 0);
  return {
    safePct: pct(safeUsd),
    cautionPct: pct(cautionUsd),
    highPct: pct(highUsd),
    safeUsd,
    cautionUsd,
    highUsd,
    totalUsd,
  };
}

export function computeLivesLeft(tokens: ScoredToken[], exposure = computeExposure(tokens)): number {
  let lives = 9;
  const high = tokens.filter((t) => t.bucket === "high");
  const caution = tokens.filter((t) => t.bucket === "caution");
  lives -= Math.min(3, high.length);
  if (caution.length >= 1) lives -= 1;
  if (caution.length >= 3) lives -= 1;
  if (exposure.highPct >= 25) lives -= 1;
  if (exposure.highPct >= 60) lives -= 1;

  const has = (id: ScoredToken["flags"][number]["id"]) => tokens.some((t) => t.flags.some((f) => f.id === id));
  if (has("mintAuthority") || has("freezeAuthority")) lives -= 1;
  if (has("permanentDelegate") || has("transferHook") || has("transferFee")) lives -= 1;
  if (has("rugged") || has("dead")) lives -= 1;

  return Math.max(0, Math.min(9, lives));
}

export function gradeFromLives(lives: number, exposure: ExposureBreakdown): HealthGrade {
  if (lives >= 9 && exposure.highPct < 1 && exposure.cautionPct < 15) return "A";
  if (lives >= 8) return "B";
  if (lives >= 7) return "B";
  if (lives >= 5) return "C";
  if (lives >= 3) return "D";
  return "F";
}

export function valueAtRiskPct(exposure: ExposureBreakdown): number {
  return exposure.highPct + exposure.cautionPct * 0.35;
}

export function buildPriorities(tokens: ScoredToken[]): PriorityItem[] {
  const items: PriorityItem[] = [];
  const push = (token: ScoredToken, title: string, detail: string) => {
    items.push({
      rank: 0,
      title,
      detail,
      mint: token.mint,
      symbol: token.symbol,
    });
  };

  for (const token of tokens) {
    const ids = new Set(token.flags.map((f) => f.id));
    if (ids.has("permanentDelegate") || ids.has("transferHook")) {
      push(
        token,
        `${token.symbol}: Token-2022 control risk`,
        "Permanent delegate or transfer hook can block or seize transfers. Check this mint first.",
      );
    }
    if (ids.has("mintAuthority") || ids.has("freezeAuthority")) {
      push(
        token,
        `${token.symbol}: mint or freeze authority still active`,
        "An authority can mint more supply or freeze accounts. Treat this as a high-priority check.",
      );
    }
    if (ids.has("rugged") || ids.has("pulledLp") || ids.has("unlockedLp")) {
      push(
        token,
        `${token.symbol}: LP lock looks weak`,
        "Unlocked or pulled liquidity is a classic rug path. Confirm locker status before trusting the chart.",
      );
    }
    if (ids.has("dead")) {
      push(
        token,
        `${token.symbol}: dead or zero-liquidity token`,
        "There is little or no pool depth. The bag may already be unsellable.",
      );
    }
    if (ids.has("insiderConcentration")) {
      push(
        token,
        `${token.symbol}: heavy insider concentration`,
        "A few wallets control a large share of supply and can dump into thin liquidity.",
      );
    }
    if (ids.has("thinLp") && token.bucket !== "high") {
      push(
        token,
        `${token.symbol}: thin liquidity`,
        "Shallow LP means price can gap hard on a modest sell.",
      );
    }
    if (ids.has("transferFee")) {
      push(
        token,
        `${token.symbol}: Token-2022 transfer fee`,
        "Every transfer may skim a fee. Confirm the fee size before moving size.",
      );
    }
  }

  const seen = new Set<string>();
  const unique = items.filter((item) => {
    const key = `${item.mint}:${item.title}`;
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
  return unique.slice(0, 8).map((item, index) => ({ ...item, rank: index + 1 }));
}

export function buildKidSummary(
  lives: number,
  grade: HealthGrade,
  exposure: ExposureBreakdown,
  tokens: ScoredToken[],
): string {
  const high = tokens.filter((t) => t.bucket === "high").length;
  const caution = tokens.filter((t) => t.bucket === "caution").length;
  if (tokens.length === 0) {
    return "This wallet has no priced tokens left after dust filtering. There is nothing risky to score, and nothing valuable to grade either.";
  }
  if (lives >= 9 && grade === "A") {
    return `This bag looks calm. Almost all of the value sits in established coins, and the cat still has all 9 lives. Grade ${grade}.`;
  }
  if (high === 0 && caution > 0) {
    return `Most of the money looks okay, but ${caution} coin${caution === 1 ? "" : "s"} need a closer look for thin pools or warning flags. The cat has ${lives} of 9 lives left. Grade ${grade}.`;
  }
  if (exposure.highPct >= 50) {
    return `More than half of this wallet's value sits in high-risk, rugged, or dead coins. The cat only has ${lives} of 9 lives left. Grade ${grade}. Check the red flags before you do anything else.`;
  }
  return `This wallet is a mixed bag: ${high} high-risk coin${high === 1 ? "" : "s"} and ${caution} caution coin${caution === 1 ? "" : "s"}. About ${exposure.highPct.toFixed(0)}% of the value is in the danger zone. The cat has ${lives} of 9 lives left. Grade ${grade}.`;
}

export function topRiskFlags(tokens: ScoredToken[]): string[] {
  const counts = new Map<string, number>();
  for (const token of tokens) {
    for (const flag of token.flags) {
      if (flag.severity === "info") continue;
      counts.set(flag.label, (counts.get(flag.label) ?? 0) + 1);
    }
  }
  return [...counts.entries()]
    .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
    .slice(0, 3)
    .map(([label, count]) => (count > 1 ? `${label} ×${count}` : label));
}

export function assembleScanResult(input: {
  source: ScanSource;
  wallet: string | null;
  presetId: string | null;
  presetName: string | null;
  scannedAt?: string;
  tokens: ScoredToken[];
  stats: ScanStats;
  notes?: string[];
}): PortfolioScanResult {
  const exposure = computeExposure(input.tokens);
  const livesLeft = computeLivesLeft(input.tokens, exposure);
  const grade = gradeFromLives(livesLeft, exposure);
  return {
    source: input.source,
    wallet: input.wallet,
    presetId: input.presetId,
    presetName: input.presetName,
    scannedAt: input.scannedAt ?? new Date().toISOString(),
    tokens: input.tokens,
    stats: input.stats,
    exposure,
    livesLeft,
    grade,
    valueAtRiskPct: valueAtRiskPct(exposure),
    summary: buildKidSummary(livesLeft, grade, exposure, input.tokens),
    priorities: buildPriorities(input.tokens),
    topFlags: topRiskFlags(input.tokens),
    notes: input.notes ?? [],
  };
}

export function formatUsd(value: number | null): string {
  if (value === null || !Number.isFinite(value)) return "—";
  if (Math.abs(value) >= 1000) {
    return value.toLocaleString("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 });
  }
  if (Math.abs(value) >= 1) {
    return value.toLocaleString("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 2 });
  }
  return value.toLocaleString("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 4 });
}

export function formatPct(value: number): string {
  return `${value.toFixed(1)}%`;
}
