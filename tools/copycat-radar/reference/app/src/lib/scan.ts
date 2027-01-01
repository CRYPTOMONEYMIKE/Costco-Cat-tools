import type { DexPair, RankedToken, ScanDeps, ScanResult, TokenSnapshot } from "../types";
import { aggregateSolanaPairs } from "./aggregate";
import { ApiError, fetchDexSearch, fetchDexToken, fetchRugReport } from "./api";
import { classifyQuery } from "./classify";
import { SECRET_STOP_MESSAGE } from "./secrets";
import { buildSerialRuggerDemo } from "./demo";
import { groupByCreator } from "./group";
import {
  canonicalMintForQuery,
  isOfficialReferenceQuery,
  normalizeTicker,
  OFFICIAL_CCAT_MINT,
} from "./official";
import { pickClones, pickOriginal, rankTokens } from "./rank";
import { buildVerdict, collectSpoofWarnings, computeGap } from "./signals";

const RUGCHECK_LIMIT = 6;

function emptyResult(queryRaw: string, now: number, errors: string[]): ScanResult {
  const query = classifyQuery(queryRaw);
  return {
    ok: false,
    fictional: false,
    query,
    officialReference: isOfficialReferenceQuery(queryRaw, query.kind === "mint" ? query.normalized : null),
    officialMint: isOfficialReferenceQuery(queryRaw, query.kind === "mint" ? query.normalized : null)
      ? OFFICIAL_CCAT_MINT
      : null,
    verdict: errors.length ? "error" : "empty",
    headline: errors.length ? "Scan could not finish" : "Nothing to scan yet",
    plainEnglish: errors[0] ?? "Paste a Solana contract address or a ticker, then tap Scan.",
    cloneCount: 0,
    tokens: [],
    original: null,
    clones: [],
    creatorGroups: [],
    gap: null,
    spoofWarnings: [],
    notices: [],
    errors,
    scannedAt: now,
    sources: { dexscreener: errors.length ? "failed" : "skipped", rugcheck: "skipped" },
  };
}

function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return "Something went wrong while reading public data.";
}

async function loadRug(
  tokens: TokenSnapshot[],
  deps: Required<Pick<ScanDeps, "fetchImpl" | "timeoutMs">> & { signal?: AbortSignal },
): Promise<{ tokens: TokenSnapshot[]; status: ScanResult["sources"]["rugcheck"]; notices: string[] }> {
  const notices: string[] = [];
  const targets = tokens.slice(0, RUGCHECK_LIMIT);
  if (targets.length === 0) {
    return { tokens, status: "skipped", notices };
  }

  let ok = 0;
  let failed = 0;
  const updated = await Promise.all(
    tokens.map(async (token, index) => {
      if (index >= RUGCHECK_LIMIT) {
        return { ...token, rugError: "Skipped to stay within public rate limits." };
      }
      try {
        const rug = await fetchRugReport(token.mint, {
          fetchImpl: deps.fetchImpl,
          timeoutMs: deps.timeoutMs,
          signal: deps.signal,
        });
        ok += 1;
        return {
          ...token,
          rug,
          rugError: null,
          name: token.name || rug.name || token.name,
          symbol: token.symbol || rug.symbol || token.symbol,
        };
      } catch (error) {
        failed += 1;
        return { ...token, rug: null, rugError: errorMessage(error) };
      }
    }),
  );

  if (failed && ok) {
    notices.push("Some RugCheck reports were unavailable. Ranking still uses DexScreener liquidity, volume, and age.");
    return { tokens: updated, status: "partial", notices };
  }
  if (failed && !ok) {
    notices.push("RugCheck is unavailable right now. You can still compare liquidity, volume, age, and lookalike tickers.");
    return { tokens: updated, status: "failed", notices };
  }
  return { tokens: updated, status: "ok", notices };
}

export async function runScan(
  queryRaw: string,
  deps: ScanDeps & { demo?: "serial" | null; signal?: AbortSignal } = {},
): Promise<ScanResult> {
  const now = deps.now ?? Date.now();
  if (deps.demo === "serial") {
    return buildSerialRuggerDemo(now);
  }

  const query = classifyQuery(queryRaw);
  if (query.kind === "blocked") {
    const blocked = emptyResult("", now, [SECRET_STOP_MESSAGE]);
    blocked.headline = "STOP";
    blocked.plainEnglish = SECRET_STOP_MESSAGE;
    return blocked;
  }
  if (query.kind === "invalid") {
    return emptyResult("", now, ["That does not look like a valid Solana mint. Check every character and try again."]);
  }
  if (query.kind === "empty") {
    return emptyResult(queryRaw, now, ["Paste a Solana mint or a ticker such as $BONK."]);
  }

  const fetchImpl = deps.fetchImpl ?? fetch;
  const timeoutMs = deps.timeoutMs ?? 12_000;
  const officialReference = isOfficialReferenceQuery(
    queryRaw,
    query.kind === "mint" ? query.normalized : null,
  );
  const notices: string[] = [];
  const errors: string[] = [];
  let dexStatus: ScanResult["sources"]["dexscreener"] = "ok";
  const pairs: DexPair[] = [];

  const preferredMint =
    query.kind === "mint" ? query.normalized : canonicalMintForQuery(query.normalized);

  try {
    if (query.kind === "mint") {
      const mintPairs = await fetchDexToken(query.normalized, { fetchImpl, timeoutMs, signal: deps.signal });
      pairs.push(...mintPairs);
      const seed = aggregateSolanaPairs(mintPairs, { focusMint: query.normalized });
      const symbol = seed[0]?.symbol;
      if (symbol) {
        try {
          const searchPairs = await fetchDexSearch(symbol, { fetchImpl, timeoutMs, signal: deps.signal });
          pairs.push(...searchPairs);
        } catch (error) {
          dexStatus = "partial";
          notices.push(`Lookalike search was incomplete: ${errorMessage(error)}`);
        }
      }
    } else {
      try {
        const searchPairs = await fetchDexSearch(query.normalized, { fetchImpl, timeoutMs, signal: deps.signal });
        pairs.push(...searchPairs);
      } catch (error) {
        dexStatus = "failed";
        errors.push(errorMessage(error));
      }
      if (preferredMint) {
        try {
          const mintPairs = await fetchDexToken(preferredMint, { fetchImpl, timeoutMs, signal: deps.signal });
          pairs.push(...mintPairs);
          if (dexStatus === "failed" && mintPairs.length) {
            dexStatus = "partial";
            errors.length = 0;
            notices.push("Ticker search failed, so this scan used the known mint lookup instead.");
          }
        } catch (error) {
          if (dexStatus !== "failed") {
            dexStatus = "partial";
            notices.push(`Known mint lookup was incomplete: ${errorMessage(error)}`);
          }
        }
      }
    }
  } catch (error) {
    dexStatus = "failed";
    errors.push(errorMessage(error));
  }

  if (officialReference && preferredMint !== OFFICIAL_CCAT_MINT) {
    try {
      const officialPairs = await fetchDexToken(OFFICIAL_CCAT_MINT, { fetchImpl, timeoutMs, signal: deps.signal });
      pairs.push(...officialPairs);
    } catch {
      notices.push("Official Costco Cat mint lookup on DexScreener was unavailable. The verified address is still shown.");
    }
  }

  if (dexStatus === "failed" && pairs.length === 0) {
    const failed = emptyResult(queryRaw, now, errors.length ? errors : ["DexScreener lookup failed."]);
    failed.officialReference = officialReference;
    failed.officialMint = officialReference ? OFFICIAL_CCAT_MINT : null;
    if (officialReference) {
      failed.ok = true;
      failed.verdict = "official";
      failed.headline = "Official Verified Reference";
      failed.plainEnglish = `Live pair data is unavailable right now. The official Costco Cat mint is still ${OFFICIAL_CCAT_MINT}. Compare that full address on costcocat.com.`;
      failed.errors = errors;
    }
    return failed;
  }

  const queryTicker =
    query.kind === "ticker"
      ? query.normalized
      : aggregateSolanaPairs(pairs, { focusMint: query.normalized })[0]?.symbol ?? "";

  let snapshots = aggregateSolanaPairs(pairs, {
    focusMint: query.kind === "mint" ? query.normalized : preferredMint,
    queryTicker: query.kind === "ticker" ? query.normalized : queryTicker,
  });

  if (query.kind === "mint" && !snapshots.some((token) => token.mint === query.normalized)) {
    snapshots = [
      {
        mint: query.normalized,
        symbol: queryTicker || "UNKNOWN",
        name: queryTicker || "Unknown token",
        liquidityUsd: 0,
        volume24h: 0,
        pairCreatedAt: null,
        pairCount: 0,
        hasSocials: false,
        hasWebsite: false,
        dexUrl: null,
        rug: null,
        rugError: null,
      },
      ...snapshots,
    ];
  }

  if (officialReference && !snapshots.some((token) => token.mint === OFFICIAL_CCAT_MINT)) {
    snapshots = [
      {
        mint: OFFICIAL_CCAT_MINT,
        symbol: "CCAT",
        name: "Costco Cat",
        liquidityUsd: 0,
        volume24h: 0,
        pairCreatedAt: null,
        pairCount: 0,
        hasSocials: true,
        hasWebsite: true,
        dexUrl: null,
        rug: null,
        rugError: null,
      },
      ...snapshots,
    ];
  }

  if (snapshots.length === 0) {
    const empty = emptyResult(queryRaw, now, []);
    empty.ok = true;
    empty.sources.dexscreener = dexStatus;
    empty.notices = notices;
    empty.plainEnglish = `No Solana pairs showed up for ${query.display}. Try the full contract address.`;
    return empty;
  }

  const rug = await loadRug(snapshots, { fetchImpl, timeoutMs, signal: deps.signal });
  notices.push(...rug.notices);

  const ranked = rankTokens(rug.tokens, {
    queryTicker: query.kind === "ticker" ? query.normalized : queryTicker,
    now,
    preferredMint: officialReference ? OFFICIAL_CCAT_MINT : preferredMint,
  });

  // Keep lookalikes relevant: if a ticker search pulled unrelated high-liquidity quote noise, drop non-matching related tokens unless they share the ticker.
  const filtered = filterRelevant(ranked, query.kind === "ticker" ? query.normalized : normalizeTicker(queryTicker), officialReference);
  const original = pickOriginal(filtered);
  const clones = pickClones(filtered);
  const creatorGroups = groupByCreator(filtered);
  const serialCount = creatorGroups.filter((group) => group.serial).length;
  const verdict = buildVerdict({
    officialReference,
    original,
    clones,
    serialCount,
    queryDisplay: query.display,
  });

  return {
    ok: true,
    fictional: false,
    query,
    officialReference,
    officialMint: officialReference ? OFFICIAL_CCAT_MINT : null,
    verdict: verdict.verdict,
    headline: verdict.headline,
    plainEnglish: verdict.plainEnglish,
    cloneCount: clones.length,
    tokens: filtered,
    original,
    clones,
    creatorGroups,
    gap: computeGap(original, clones, now),
    spoofWarnings: collectSpoofWarnings(original, clones),
    notices,
    errors,
    scannedAt: now,
    sources: { dexscreener: dexStatus, rugcheck: rug.status },
  };
}

function filterRelevant(tokens: RankedToken[], queryTicker: string, officialReference: boolean): RankedToken[] {
  if (!queryTicker && !officialReference) return tokens;
  const ticker = normalizeTicker(queryTicker);
  const kept = tokens.filter((token) => {
    if (token.role === "original" || token.role === "clone") return true;
    if (officialReference && token.mint === OFFICIAL_CCAT_MINT) return true;
    const symbol = normalizeTicker(token.symbol);
    const name = normalizeTicker(token.name);
    return symbol === ticker || name === ticker || name.includes(ticker);
  });
  return kept.length ? kept : tokens;
}
