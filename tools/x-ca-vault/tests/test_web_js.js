// Node tests for web/app.js CA extraction, handle parsing, secret guard and grading.
const assert = require("assert");
const app = require("../web/app.js");
const BONK = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263";
const PUMP = "7GCihgDB8fe6KNjn2MYtkzZcRjQy3t9GHdC8uHYmW2hr";
let n = 0;
function t(name, fn) { fn(); n++; console.log("PASS " + name); }

t("solana + evm + links", () => {
  const got = app.extractCas("CA " + BONK + " https://pump.fun/coin/" + PUMP + " https://dexscreener.com/base/0x6982508145454Ce325dDbE47a25d4ec3d2311933");
  assert.deepEqual(got.map(g => g.ca).sort(), [BONK, PUMP, "0x6982508145454ce325ddbe47a25d4ec3d2311933"].sort());
  assert.equal(got.find(g => g.ca.startsWith("0x")).chain, "base");
});
t("dedupe", () => assert.equal(app.extractCas(BONK + " https://pump.fun/" + BONK).length, 1));
t("ignore words", () => assert.deepEqual(app.extractCas("CongratulationsEveryonexxxxxxxxxxxxxxxxxx 0x123"), []));
t("handles", () => {
  assert.equal(app.normalizeHandle("@Some_One"), "Some_One");
  assert.equal(app.normalizeHandle("https://twitter.com/Some_One"), "Some_One");
  assert.equal(app.normalizeHandle("nope nope"), null);
});
t("secret guard", () => {
  assert.equal(app.looksLikeSecret(Array(12).fill("abandon").join(" ")), true);
  assert.equal(app.looksLikeSecret("[" + Array(64).fill(1).join(",") + "]"), true);
  assert.equal(app.looksLikeSecret("just a post about " + BONK), false);
});
t("grading", () => {
  const p = (m, l) => [{ chainId: "solana", baseToken: { address: PUMP, symbol: "X" }, marketCap: m, liquidity: { usd: l } }];
  assert.equal(app.gradeToken(PUMP, "solana", p(2e6, 5e4), { risks: [] }).verdict, "alive");
  assert.equal(app.gradeToken(PUMP, "solana", p(8000, 2000), {}).verdict, "dead");
  assert.equal(app.gradeToken(PUMP, "solana", p(3000, 50), {}).verdict, "rugged");
  assert.equal(app.gradeToken(PUMP, "solana", [], null, "timeout").verdict, "unknown");
});
console.log("RESULT: ALL PASS (" + n + ")");
