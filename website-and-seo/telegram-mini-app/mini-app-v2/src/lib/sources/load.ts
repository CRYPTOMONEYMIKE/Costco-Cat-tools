import { cached } from "../cache";
import { fetchFarsideHtml } from "../farside-fetch";
import { fetchJson, fetchText, SourceError } from "../http";
import { interpretFearGreed } from "./fear-greed";
import { parseFarsideHtml } from "./etf";
import { parseStablecoins } from "./stablecoins";
import { rankChainsFromOverview } from "./chains";
import { normalizePairs, pickBestPair, summarizePair, type PairSnapshot } from "./dexscreener";
import { parseTokenLookup } from "../solana-address";
import { mintInfoToCheck, readMintInfo } from "../mint";

export async function loadFearGreed() {
  return cached("fear-greed", 5 * 60_000, async () => {
    const payload = await fetchJson<unknown>("https://api.alternative.me/fng/?limit=8");
    return interpretFearGreed(payload);
  });
}

export async function loadBitcoin() {
  return cached("bitcoin", 60_000, async () => {
    const [fees, difficulty, height] = await Promise.all([
      fetchJson<{ fastestFee?: number; halfHourFee?: number; hourFee?: number; economyFee?: number; minimumFee?: number }>(
        "https://mempool.space/api/v1/fees/recommended",
      ),
      fetchJson<{
        progressPercent?: number;
        difficultyChange?: number;
        remainingBlocks?: number;
        remainingTime?: number;
        previousRetarget?: number;
      }>("https://mempool.space/api/v1/difficulty-adjustment"),
      fetchText("https://mempool.space/api/blocks/tip/height"),
    ]);
    if (typeof fees.fastestFee !== "number" || typeof difficulty.difficultyChange !== "number") {
      throw new SourceError();
    }
    const tip = Number(height.trim());
    return {
      fees: {
        fastest: fees.fastestFee,
        halfHour: fees.halfHourFee ?? null,
        hour: fees.hourFee ?? null,
        economy: fees.economyFee ?? null,
        minimum: fees.minimumFee ?? null,
      },
      difficulty: {
        changePercent: difficulty.difficultyChange,
        progressPercent: difficulty.progressPercent ?? null,
        remainingBlocks: difficulty.remainingBlocks ?? null,
        remainingTimeMs: difficulty.remainingTime ?? null,
        previousRetarget: difficulty.previousRetarget ?? null,
      },
      height: Number.isFinite(tip) ? tip : null,
    };
  });
}

export async function loadStablecoins() {
  return cached("stablecoins", 10 * 60_000, async () => {
    const payload = await fetchJson<unknown>("https://stablecoins.llama.fi/stablecoins?includePrices=true");
    return parseStablecoins(payload);
  });
}

export async function loadChains() {
  return cached("chains", 10 * 60_000, async () => {
    const [fees, dexs] = await Promise.all([
      fetchJson<unknown>(
        "https://api.llama.fi/overview/fees?excludeTotalDataChart=true&excludeTotalDataChartBreakdown=true&dataType=dailyFees",
      ),
      fetchJson<unknown>("https://api.llama.fi/overview/dexs?excludeTotalDataChart=true&excludeTotalDataChartBreakdown=true"),
    ]);
    return {
      fees: rankChainsFromOverview(fees),
      dexs: rankChainsFromOverview(dexs),
    };
  });
}

export async function loadEtf() {
  return cached("etf", 15 * 60_000, async () => {
    const [btcHtml, ethHtml] = await Promise.all([
      fetchFarsideHtml("https://farside.co.uk/btc/"),
      fetchFarsideHtml("https://farside.co.uk/eth/"),
    ]);
    return {
      btc: parseFarsideHtml(btcHtml),
      eth: parseFarsideHtml(ethHtml),
      unit: "US$m",
      source: "Farside Investors",
    };
  });
}

async function fetchPairsForAddress(address: string): Promise<PairSnapshot[]> {
  const tokenPairs = await fetchJson<unknown>(`https://api.dexscreener.com/token-pairs/v1/solana/${address}`);
  const fromToken = normalizePairs(tokenPairs);
  if (fromToken.length) return fromToken;
  const asPair = await fetchJson<unknown>(`https://api.dexscreener.com/latest/dex/pairs/solana/${address}`);
  const pairRows = normalizePairs(asPair);
  if (pairRows.length) return pairRows;
  const asToken = await fetchJson<unknown>(`https://api.dexscreener.com/latest/dex/tokens/${address}`);
  return normalizePairs(asToken);
}

export async function loadTokenCheck(raw: string) {
  const parsed = parseTokenLookup(raw);
  if (!parsed.ok) {
    return { ok: false as const, error: parsed.error, status: 400 };
  }
  const cacheKey = `token:${parsed.address}`;
  let pairs: PairSnapshot[] | null = null;
  try {
    pairs = await cached(cacheKey, 30_000, async () => fetchPairsForAddress(parsed.address));
  } catch {
    pairs = null;
  }
  if (pairs?.length) {
    const mintGuess =
      pairs.find((pair) => pair.baseToken?.address === parsed.address)?.baseToken?.address ||
      pairs.find((pair) => pair.quoteToken?.address === parsed.address)?.quoteToken?.address ||
      pairs[0]?.baseToken?.address ||
      parsed.address;
    const best = pickBestPair(pairs, mintGuess) ?? pairs[0]!;
    const mint = best.baseToken?.address === parsed.address || best.quoteToken?.address === parsed.address
      ? parsed.address
      : mintGuess;
    const check = summarizePair(best, mint);
    // FULLAUDIT 04|0: tradable tokens get the mint / freeze authority check too; unknown is a warning, never green
    try {
      const info = await readMintInfo(mint);
      if (info) {
        check.decimals = info.decimals;
        check.supplyUi = info.supplyUi;
        check.mintAuthorityDisabled = info.mintAuthority === null;
        check.freezeAuthorityDisabled = info.freezeAuthority === null;
        if (info.mintAuthority) check.warnings.push("Mint authority on");
        if (info.freezeAuthority) check.warnings.push("Freeze authority on");
      } else {
        check.warnings.push("Mint/freeze check unavailable");
      }
    } catch {
      check.warnings.push("Mint/freeze check unavailable");
    }
    if (check.warnings.length) {
      check.plain = `${check.symbol} has warning signs. Read the chips before you trust the chart.`;
    }
    return { ok: true as const, check };
  }
  const mint = await readMintInfo(parsed.address);
  if (!mint) {
    return {
      ok: false as const,
      error: "No DexScreener pair and no Solana mint account for that address.",
      status: 404,
    };
  }
  return { ok: true as const, check: mintInfoToCheck(mint) };
}

type StatusItem = {
  id: string;
  name: string;
  kind: "statuspage" | "ping";
  url: string;
};

const STATUS_SOURCES: StatusItem[] = [
  { id: "solana", name: "Solana", kind: "statuspage", url: "https://status.solana.com/api/v2/status.json" },
  { id: "coinbase", name: "Coinbase", kind: "statuspage", url: "https://status.coinbase.com/api/v2/status.json" },
  { id: "kraken", name: "Kraken", kind: "statuspage", url: "https://status.kraken.com/api/v2/status.json" },
  { id: "gemini", name: "Gemini", kind: "statuspage", url: "https://status.gemini.com/api/v2/status.json" },
  { id: "bitstamp", name: "Bitstamp", kind: "statuspage", url: "https://status.bitstamp.net/api/v2/status.json" },
  { id: "binance", name: "Binance", kind: "ping", url: "https://data-api.binance.vision/api/v3/ping" },
  { id: "okx", name: "OKX", kind: "ping", url: "https://www.okx.com/api/v5/public/time" },
  { id: "phantom", name: "Phantom", kind: "ping", url: "https://phantom.app" },
  { id: "jupiter", name: "Jupiter", kind: "ping", url: "https://jup.ag" },
];

export async function loadStatus() {
  return cached("status", 60_000, async () => {
    const { fetchAllowed } = await import("../http");
    const results = await Promise.all(
      STATUS_SOURCES.map(async (source) => {
        try {
          const response = await fetchAllowed(source.url, { timeoutMs: 8000 });
          if (source.kind === "statuspage") {
            if (!response.ok) {
              return { id: source.id, name: source.name, state: "unknown" as const, detail: "Source unavailable" };
            }
            const body = (await response.json()) as { status?: { indicator?: string; description?: string } };
            const indicator = body.status?.indicator ?? "unknown";
            const description = body.status?.description ?? "No description";
            const state = indicator === "none" ? "up" : indicator === "unknown" ? "unknown" : "degraded";
            return { id: source.id, name: source.name, state, detail: description };
          }
          if (response.status === 429 || response.status === 403) {
            return {
              id: source.id,
              name: source.name,
              state: "unknown" as const,
              detail: "Source unavailable",
            };
          }
          const state = response.ok ? "up" : "down";
          return {
            id: source.id,
            name: source.name,
            state,
            detail: response.ok ? "Public endpoint answered" : `HTTP ${response.status}`,
          };
        } catch {
          return { id: source.id, name: source.name, state: "unknown" as const, detail: "Source unavailable" };
        }
      }),
    );
    return { services: results };
  });
}
