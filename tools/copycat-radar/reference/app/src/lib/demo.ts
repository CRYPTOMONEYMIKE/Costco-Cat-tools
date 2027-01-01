import type { RankedToken, ScanResult, TokenSnapshot } from "../types";
import { classifyQuery } from "./classify";
import { groupByCreator } from "./group";
import { buildVerdict, collectSpoofWarnings, computeGap } from "./signals";

const NOW = Date.UTC(2026, 11, 23);

function snap(partial: TokenSnapshot): TokenSnapshot {
  return partial;
}

/** Fictional serial-rugger demo. These mints and wallets are made up for teaching. */
export function buildSerialRuggerDemo(now = NOW): ScanResult {
  const creator = "RugDemoCreator111111111111111111111111111";
  const tokens: TokenSnapshot[] = [
    snap({
      mint: "FakeCatDemoMint111111111111111111111111111",
      symbol: "FAKECAT",
      name: "Fake Cat",
      liquidityUsd: 1800,
      volume24h: 420,
      pairCreatedAt: now - 2 * 86_400_000,
      pairCount: 1,
      hasSocials: false,
      hasWebsite: false,
      dexUrl: null,
      rugError: null,
      rug: {
        mint: "FakeCatDemoMint111111111111111111111111111",
        creator,
        score: 8200,
        scoreNormalised: 78,
        risks: [
          { name: "Freeze Authority still enabled", level: "danger", description: "Tokens can be frozen", score: 4000 },
          { name: "Low Liquidity", level: "danger", description: "Tiny pool", score: 2000 },
        ],
        mintAuthorityActive: true,
        freezeAuthorityActive: true,
        mutableMetadata: true,
        jupVerified: false,
        name: "Fake Cat",
        symbol: "FAKECAT",
        totalMarketLiquidity: 1800,
        copycatFlag: false,
        insiderFlag: true,
        dangerFlag: true,
      },
    }),
    snap({
      mint: "FakeCatDemoMint222222222222222222222222222",
      symbol: "FAKECAT2",
      name: "Fake Cat 2",
      liquidityUsd: 640,
      volume24h: 55,
      pairCreatedAt: now - 6 * 3_600_000,
      pairCount: 1,
      hasSocials: false,
      hasWebsite: false,
      dexUrl: null,
      rugError: null,
      rug: {
        mint: "FakeCatDemoMint222222222222222222222222222",
        creator,
        score: 9100,
        scoreNormalised: 84,
        risks: [
          { name: "Mint Authority still enabled", level: "danger", description: "Supply can grow", score: 3500 },
          { name: "Low Liquidity", level: "danger", description: "Tiny pool", score: 2000 },
        ],
        mintAuthorityActive: true,
        freezeAuthorityActive: true,
        mutableMetadata: true,
        jupVerified: false,
        name: "Fake Cat 2",
        symbol: "FAKECAT2",
        totalMarketLiquidity: 640,
        copycatFlag: true,
        insiderFlag: true,
        dangerFlag: true,
      },
    }),
    snap({
      mint: "FakeCatDemoMint333333333333333333333333333",
      symbol: "FAKECAT",
      name: "Fake Cat",
      liquidityUsd: 210,
      volume24h: 12,
      pairCreatedAt: now - 90 * 60_000,
      pairCount: 1,
      hasSocials: false,
      hasWebsite: false,
      dexUrl: null,
      rugError: null,
      rug: {
        mint: "FakeCatDemoMint333333333333333333333333333",
        creator,
        score: 9600,
        scoreNormalised: 88,
        risks: [{ name: "Copycat token", level: "warn", description: "Reused ticker", score: 500 }],
        mintAuthorityActive: true,
        freezeAuthorityActive: false,
        mutableMetadata: true,
        jupVerified: false,
        name: "Fake Cat",
        symbol: "FAKECAT",
        totalMarketLiquidity: 210,
        copycatFlag: true,
        insiderFlag: false,
        dangerFlag: true,
      },
    }),
  ];

  const ranked: RankedToken[] = tokens.map((token, index) => ({
    ...token,
    score: 10 - index,
    role: index === 0 ? "original" : "clone",
    warnings: [
      "Missing socials",
      "Tiny liquidity pool",
      ...(token.rug?.freezeAuthorityActive ? ["Freeze authority still on"] : []),
      ...(token.rug?.mintAuthorityActive ? ["Mint authority still on"] : []),
      ...(token.rug?.copycatFlag ? ["RugCheck copycat flag"] : []),
    ],
  }));

  const original = ranked[0];
  const clones = ranked.slice(1);
  const creatorGroups = groupByCreator(ranked);
  const verdict = buildVerdict({
    officialReference: false,
    original,
    clones,
    serialCount: creatorGroups.filter((group) => group.serial).length,
    queryDisplay: "$FAKECAT",
  });

  return {
    ok: true,
    fictional: true,
    query: classifyQuery("$FAKECAT"),
    officialReference: false,
    officialMint: null,
    verdict: "warning",
    headline: "Fictional demo: serial-rugger chain",
    plainEnglish:
      "This is a made-up teaching demo, not a live token. $FAKECAT, $FAKECAT2, and a second $FAKECAT mint share one creator wallet. Same maker, tiny pools, missing socials, and freeze or mint switches still on. That is the serial-rugger pattern: launch, drain, repeat with a new ticker.",
    cloneCount: clones.length,
    tokens: ranked,
    original,
    clones,
    creatorGroups,
    gap: computeGap(original, clones, now),
    spoofWarnings: collectSpoofWarnings(original, clones),
    notices: [
      "Fictional demo data only. These addresses are not real Solana tokens.",
      verdict.plainEnglish,
    ],
    errors: [],
    scannedAt: now,
    sources: { dexscreener: "skipped", rugcheck: "skipped" },
  };
}

export const DEMO_PRESETS = {
  bonk: { id: "bonk", label: "Live Ticker Clone Scan (BONK)", query: "BONK" },
  serial: { id: "serial", label: "Serial-Rugger Chain (Fictional Demo — e.g. $FAKECAT / $FAKECAT2 sharing a creator address)", query: "FAKECAT" },
  usdc: { id: "usdc", label: "Clean Original Token (Live USDC)", query: "USDC" },
} as const;
