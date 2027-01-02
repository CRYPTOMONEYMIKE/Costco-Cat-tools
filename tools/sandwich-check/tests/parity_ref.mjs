// Emit JSON results from the approved sandwich-check web v2 TypeScript (compiled to tests/refjs) for parity checks
// against the Python port. Usage: node parity_ref.mjs < cases.json
import { readFileSync } from "node:fs";
const R = "./refjs/";
const D = await import(R + "sandwichDetector.mjs");
const P = await import(R + "parseBlock.mjs");
const L = await import(R + "lossEstimate.mjs");
const F = await import(R + "reportFormat.mjs");
const S = await import(R + "scan.mjs");
const G = await import(R + "secretGuard.mjs");
const V = await import(R + "validation.mjs");
const FX = await import(R + "fixtures.mjs");
const DM = await import(R + "demos.mjs");
const B58 = await import(R + "base58.mjs");
const cases = JSON.parse(readFileSync(0, "utf8"));
const out = {};

const fixtures = {
  sandwich: FX.makeSandwichBlock, clean: FX.makeCleanBlock, arb: FX.makeArbNoiseBlock,
  ooo: FX.makeOutOfOrderBlock, sell: FX.makeSellSandwichBlock, incomplete: FX.makeIncompleteBlock,
};
out.fixtures = {};
for (const [k, fn] of Object.entries(fixtures)) out.fixtures[k] = fn();

out.detect = cases.detect.map((c) => {
  const block = c.block ?? fixtures[c.fixture]();
  return D.findSandwichInBlock(block, c.sig, c.solUsd);
});
out.victim = cases.victim.map((c) => D.checkVictimAgainstBlock({
  block: c.block === null ? null : (c.block ?? fixtures[c.fixture]()), slot: c.slot, victimSignature: c.sig,
  fetchFailed: c.fetchFailed, solUsdPrice: c.solUsd }));
out.blockHits = cases.blockHits.map((c) => D.findSandwichesInBlock(c.block ?? fixtures[c.fixture](), c.mint ?? undefined, c.solUsd));
out.legs = cases.legs.map((c) => P.extractSwapLegs(c.tx, c.trader ?? undefined));
out.parseTx = cases.parseTx.map((c) => P.parseRpcTransaction(c.raw, c.index));
out.parseBlock = cases.parseBlock.map((c) => P.parseRpcBlock(c.slot, c.block));
out.overall = cases.overall.map((sts) => D.overallWalletStatus(sts.map((s) => ({ status: s }))));
out.headline = cases.headline.map((c) => D.coverageHeadline(c[0], c[1]));
out.summary = cases.summary.map((c) => D.coverageSummary(c[0], c[1], c[2]));
out.estimate = cases.estimate.map((c) => L.estimateMevLoss({ botProfitSol: c[0], solUsdPrice: c[1] }));
out.sol = cases.sol.map((x) => L.formatSol(x));
out.usd = cases.usd.map((x) => L.formatUsd(x));
out.hero = cases.hero.map((h) => L.formatHeroLoss(h));
out.row = cases.row.map((c) => F.formatCheckRow(c));
out.secret = cases.secret.map((s) => G.inspectSecretInput(s));
out.validate = cases.validate.map((c) => V.validatePublicInput(c[0], c[1]));
out.b58 = cases.b58.map((s) => { const d = B58.decodeBase58(s); return d === null ? null : Array.from(d); });
out.poolFilter = cases.poolFilter.map((c) => S.poolScanTokenFilter(c[0], c[1]) ?? null);
out.demos = ["sandwich", "clean", "partial"].map((id) => DM.runDemo(id));

// Live-scan parity with a mocked fetch: routes[url-or-method] -> list of responses consumed in order.
function mockFetch(routes, log) {
  return async (input, init) => {
    const url = String(input);
    let key = url;
    let body = null;
    if (init && init.body) { body = JSON.parse(init.body); key = body.method; }
    log.push(body ? body.method + ":" + JSON.stringify(body.params[0]).slice(0, 90) : url);
    if (body && body.method === "getTransaction" && routes.__tx) {
      const s = body.params[0];
      if ((routes.__fail || []).includes(s)) return new Response("{}", { status: 503 });
      const tx = routes.__tx[s];
      return new Response(JSON.stringify({ jsonrpc: "2.0", id: 1, result: tx ?? null }), { status: 200 });
    }
    if (body && body.method === "getBlock" && routes.__blocks) {
      const b = routes.__blocks[String(body.params[0])];
      if (!b) return new Response("{}", { status: 404 });
      return new Response(JSON.stringify({ jsonrpc: "2.0", id: 1, result: b }), { status: 200 });
    }
    const q = routes[key];
    if (!q || q.length === 0) return new Response("{}", { status: 404, headers: { "Content-Type": "application/json" } });
    const r = q.length > 1 ? q.shift() : q[0];
    if (r.throw) throw new TypeError("network down");
    return new Response(JSON.stringify(r.body ?? {}), { status: r.status ?? 200, headers: { "Content-Type": "application/json" } });
  };
}
out.scans = [];
for (const c of cases.scans) {
  const log = [];
  globalThis.fetch = mockFetch(JSON.parse(JSON.stringify(c.routes)), log);
  let rep;
  try {
    rep = c.mode === "wallet" ? await S.scanWallet(c.value) : c.mode === "transaction" ? await S.scanTransaction(c.value)
      : await S.scanPool(c.value);
  } catch (e) {
    rep = { error: String(e && e.message) };
  }
  out.scans.push({ report: rep, calls: log.length });
}
process.stdout.write(JSON.stringify(out));
