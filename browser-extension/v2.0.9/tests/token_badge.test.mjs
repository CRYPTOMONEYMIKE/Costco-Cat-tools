import test from "node:test";
import assert from "node:assert/strict";
import { extractTokenTarget, evaluateTokenSafety, OFFICIAL_CCAT_MINT } from "../lib/token_badge_analyzer.js";

test("extracts token CA from DexScreener and Pump.fun URLs and DOM hints", () => {
  const dsSol = extractTokenTarget("https://dexscreener.com/solana/EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH");
  assert.equal(dsSol.site, "dexscreener.com");
  assert.equal(dsSol.chain, "solana");
  assert.equal(dsSol.address, OFFICIAL_CCAT_MINT);

  const dsDom = extractTokenTarget(
    "https://dexscreener.com/solana/PairAddr11111111111111111111111111111111111",
    { tokenAddress: OFFICIAL_CCAT_MINT }
  );
  assert.equal(dsDom.address, OFFICIAL_CCAT_MINT);
  assert.equal(dsDom.isPairAddress, false);

  const pf = extractTokenTarget("https://pump.fun/coin/EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH");
  assert.equal(pf.site, "pump.fun");
  assert.equal(pf.chain, "solana");
  assert.equal(pf.address, OFFICIAL_CCAT_MINT);

  const dsEvm = extractTokenTarget("https://dexscreener.com/ethereum/0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48");
  assert.equal(dsEvm.chain, "ethereum");
  assert.equal(dsEvm.address, "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48");

  assert.equal(extractTokenTarget("https://example.com/solana/abc"), null);
});

test("evaluates official $CCAT, high-risk rug indicators, low-risk clean token, and offline fallback", () => {
  const ccat = evaluateTokenSafety({ address: OFFICIAL_CCAT_MINT, chain: "solana" });
  assert.equal(ccat.level, "VERIFIED");
  assert.equal(ccat.label, "VERIFIED $CCAT");

  const risky = evaluateTokenSafety({
    address: "Rug1111111111111111111111111111111111111111",
    chain: "solana",
    rugData: { mintAuthority: "Dev111", freezeAuthority: "Dev111", lpLockedPct: 5, top10Pct: 70 },
    dexData: { liquidity: { usd: 1200 } },
  });
  assert.equal(risky.level, "HIGH_RISK");
  assert.ok(risky.riskScore >= 50);

  const clean = evaluateTokenSafety({
    address: "Good111111111111111111111111111111111111111",
    chain: "solana",
    rugData: { mintAuthority: null, freezeAuthority: null, lpLockedPct: 98, top10Pct: 14 },
    dexData: { liquidity: { usd: 250000 } },
  });
  assert.equal(clean.level, "LOW_RISK");

  const off = evaluateTokenSafety({
    address: "Off1111111111111111111111111111111111111111",
    chain: "solana",
    offline: true,
  });
  assert.equal(off.level, "OFFLINE");
  assert.equal(off.offline, true);
});
