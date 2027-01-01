import { describe, expect, it } from "vitest";
import { parseTokenLookup, isSolanaAddress } from "../src/lib/solana-address";
import { mintInfoToCheck, parseMintAccount } from "../src/lib/mint";
import { pickBestPair, warningChips } from "../src/lib/sources/dexscreener";
import { rankChainsFromOverview } from "../src/lib/sources/chains";
import { parseStablecoins } from "../src/lib/sources/stablecoins";
import { validateInitData } from "../src/lib/telegram";
import { createHmac } from "node:crypto";
import { CCAT_MINT } from "../src/lib/constants";

describe("Solana CA validation", () => {
  it("accepts the official CCAT mint", () => {
    expect(isSolanaAddress(CCAT_MINT)).toBe(true);
    expect(parseTokenLookup(CCAT_MINT).ok).toBe(true);
  });

  it("extracts a Solana address from a DexScreener link", () => {
    const parsed = parseTokenLookup(`https://dexscreener.com/solana/${CCAT_MINT}`);
    expect(parsed.ok).toBe(true);
    if (parsed.ok) expect(parsed.address).toBe(CCAT_MINT);
  });

  it("rejects other hosts, other chains, and junk", () => {
    expect(parseTokenLookup("https://example.com/solana/" + CCAT_MINT).ok).toBe(false);
    expect(parseTokenLookup("https://dexscreener.com/ethereum/0xabc").ok).toBe(false);
    expect(parseTokenLookup("not-an-address").ok).toBe(false);
    expect(parseTokenLookup("javascript:alert(1)").ok).toBe(false);
  });
});

describe("token warnings", () => {
  it("flags low liquidity, new pairs, and fading volume", () => {
    const now = Date.parse("2026-12-30T00:00:00.000Z");
    const chips = warningChips(
      {
        pairCreatedAt: now - 2 * 60 * 60 * 1000,
        liquidity: { usd: 1200 },
        volume: { h1: 10, h24: 10 + 23 * 40 },
      },
      now,
    );
    expect(chips).toContain("Low liquidity");
    expect(chips).toContain("Very new pair");
    expect(chips).toContain("Volume fading");
  });

  it("does not flag fading volume when last hour is healthy", () => {
    const chips = warningChips({
      pairCreatedAt: Date.parse("2020-01-01T00:00:00.000Z"),
      liquidity: { usd: 50_000 },
      volume: { h1: 40, h24: 40 + 23 * 40 },
    });
    expect(chips).not.toContain("Volume fading");
  });

  it("prefers the highest-liquidity pair where the mint is the base token", () => {
    const mint = CCAT_MINT;
    const best = pickBestPair(
      [
        { baseToken: { address: mint }, liquidity: { usd: 10 }, pairAddress: "a" },
        { baseToken: { address: mint }, liquidity: { usd: 90 }, pairAddress: "b" },
        { quoteToken: { address: mint }, baseToken: { address: "other" }, liquidity: { usd: 999 }, pairAddress: "c" },
      ],
      mint,
    );
    expect(best?.pairAddress).toBe("b");
  });
});

describe("other parsers", () => {
  it("ranks chains and skips off-chain", () => {
    const ranked = rankChainsFromOverview({
      total24h: 30,
      protocols: [
        { breakdown24h: { solana: { Pump: 10 }, off_chain: { Tether: 100 } } },
        { breakdown24h: { ethereum: { Uni: 20 } } },
      ],
    });
    expect(ranked.top[0]?.chain).toBe("ethereum");
    expect(ranked.top.some((row) => row.chain === "off_chain")).toBe(false);
  });

  it("sums stablecoin supply", () => {
    const parsed = parseStablecoins({
      peggedAssets: [
        { name: "Tether", symbol: "USDT", circulating: { peggedUSD: 10 }, circulatingPrevDay: { peggedUSD: 8 } },
        { name: "USD Coin", symbol: "USDC", circulating: { peggedUSD: 5 }, circulatingPrevDay: { peggedUSD: 5 } },
      ],
    });
    expect(parsed.totalUsd).toBe(15);
    expect(parsed.changeDayUsd).toBe(2);
  });
});

describe("Solana mint fallback", () => {
  it("reads a jsonParsed mint and marks disabled authorities", () => {
    const info = parseMintAccount(CCAT_MINT, {
      value: {
        data: {
          parsed: {
            type: "mint",
            info: {
              decimals: 6,
              supply: "1000000000000000",
              mintAuthority: null,
              freezeAuthority: null,
            },
          },
        },
      },
    });
    expect(info?.supplyUi).toBe(1_000_000_000);
    expect(info?.mintAuthority).toBeNull();
    const check = mintInfoToCheck(info!);
    expect(check.source).toBe("solana");
    expect(check.symbol).toBe("CCAT");
    expect(check.mintAuthorityDisabled).toBe(true);
    expect(check.freezeAuthorityDisabled).toBe(true);
    expect(check.priceUsd).toBeNull();
  });

  it("rejects a token account that is not a mint", () => {
    expect(
      parseMintAccount(CCAT_MINT, {
        value: { data: { parsed: { type: "account", info: {} } } },
      }),
    ).toBeNull();
  });
});

describe("Telegram initData", () => {
  it("accepts a correctly signed payload and rejects a tampered one", () => {
    const token = "123456:ABC-TEST-TOKEN";
    const user = JSON.stringify({ id: 42, first_name: "Cat" });
    const authDate = String(Math.floor(Date.now() / 1000));
    const params = new URLSearchParams({ auth_date: authDate, query_id: "q", user });
    const pairs = [...params.entries()].map(([k, v]) => `${k}=${v}`).sort();
    const secret = createHmac("sha256", "WebAppData").update(token).digest();
    const hash = createHmac("sha256", secret).update(pairs.join("\n")).digest("hex");
    const initData = `${params.toString()}&hash=${hash}`;
    const ok = validateInitData(initData, token);
    expect(ok.ok).toBe(true);
    const bad = validateInitData(initData.replace("Cat", "Dog"), token);
    expect(bad.ok).toBe(false);
  });
});
