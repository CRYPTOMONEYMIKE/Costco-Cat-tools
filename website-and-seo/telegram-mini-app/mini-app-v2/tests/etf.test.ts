import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { parseFarsideHtml } from "../src/lib/sources/etf";

const btc = readFileSync(new URL("./fixtures/farside-btc-table.html", import.meta.url), "utf8");
const eth = readFileSync(new URL("./fixtures/farside-eth-table.html", import.meta.url), "utf8");

describe("Farside ETF parser", () => {
  it("maps Bitcoin columns by header name", () => {
    const parsed = parseFarsideHtml(btc);
    expect(parsed.funds).toEqual(["IBIT", "FBTC", "BITB", "TBIT", "BTCO", "EZBC", "BRRR", "HODL", "BTCW", "MSBT", "GBTC", "BTC"]);
  });

  it("maps Ether columns by header name", () => {
    const parsed = parseFarsideHtml(eth);
    expect(parsed.funds).toEqual(["ETHA", "ETHB", "FETH", "ETHW", "TETH", "ETHV", "QETH", "EZET", "MSSE", "ETHE", "ETH"]);
  });

  it("skips a newest row where every fund cell is '-' even if Total is 0.0", () => {
    const parsed = parseFarsideHtml(btc);
    expect(parsed.latest?.date).toBe("29 Dec 2026");
    expect(parsed.recent.some((row) => row.date === "30 Dec 2026")).toBe(false);
    expect(parsed.latest?.funds.IBIT).toBe(-14.1);
    expect(parsed.latest?.total).toBe(-12.7);
  });

  it("skips the incomplete Ether row the same way", () => {
    const parsed = parseFarsideHtml(eth);
    expect(parsed.latest?.date).toBe("29 Dec 2026");
    expect(parsed.latest?.total).toBe(-20);
  });

  it("returns unknown when a recent row's funds do not add up to Total", () => {
    const html = `
      <table class="etf">
        <tr><th></th><th>IBIT</th><th>FBTC</th><th>BITB</th><th>Total</th></tr>
        <tr><td>28 Dec 2026</td><td>1.0</td><td>2.0</td><td>3.0</td><td>6.0</td></tr>
        <tr><td>29 Dec 2026</td><td>1.0</td><td>2.0</td><td>3.0</td><td>99.0</td></tr>
      </table>`;
    const parsed = parseFarsideHtml(html);
    expect(parsed.latest?.date).toBe("29 Dec 2026");
    expect(parsed.latest?.total).toBe("unknown");
    expect(parsed.recent[1]?.total).toBe(6);
  });

  it("still maps columns if header order changes", () => {
    const html = `
      <table class="etf">
        <tr><th></th><th>FBTC</th><th>IBIT</th><th>BITB</th><th>Total</th></tr>
        <tr><td>29 Dec 2026</td><td>5.0</td><td>(1.5)</td><td>0.0</td><td>3.5</td></tr>
      </table>`;
    const parsed = parseFarsideHtml(html);
    expect(parsed.funds).toEqual(["FBTC", "IBIT", "BITB"]);
    expect(parsed.latest?.funds.IBIT).toBe(-1.5);
    expect(parsed.latest?.funds.FBTC).toBe(5);
    expect(parsed.latest?.total).toBe(3.5);
  });
});
