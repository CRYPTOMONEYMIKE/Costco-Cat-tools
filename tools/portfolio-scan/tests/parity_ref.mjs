// Reference outputs from the Portfolio Rug-Exposure Scan v3 web TypeScript (reference/src/lib) for parity checks.
import { readFileSync } from "node:fs";
const L = "/workspace/tools/portfolio-scan/reference/src/lib/";
const B = await import(L + "base58.ts");
const DUST = await import(L + "dust.ts");
const DEX = await import(L + "dexscreener.ts");
const RUG = await import(L + "rugcheck.ts");
const RISK = await import(L + "risk.ts");
const SCORE = await import(L + "score.ts");
const PRE = await import(L + "presets.ts");
const SUM = await import(L + "summaryText.ts");
const RPC = await import(L + "rpc.ts");
const ML = await import(L + "marketLoad.ts");
const SCAN = await import(L + "scan.ts");
const SG = await import(L + "stopGuard.ts");

const input = JSON.parse(readFileSync(process.argv[2], "utf8"));
const out = {};
const plain = (x) => JSON.parse(JSON.stringify(x === undefined ? null : x));
const STAMP = "2026-12-25T20:00:00.000Z";

const mkErr = (e) => {
  if (e.kind === "429") return new RPC.ScanHttpError("rate", 429);
  if (e.kind === "typeerror") return new TypeError("fetch failed");
  return new RPC.ScanHttpError("fail", e.status ?? 500);
};
function lookupFrom(script) {
  const calls = [];
  let i = 0;
  const fn = async (mints) => {
    calls.push([...mints]);
    const step = script[Math.min(i, script.length - 1)];
    i += 1;
    if (step && step.error) throw mkErr(step.error);
    return step ? step.payload : [];
  };
  return { fn, calls };
}

out.pubkeys = input.pubkeys.map((s) => [B.isSolanaPublicKey(s), B.isBase58(s), (() => { const d = B.decodeBase58(s); return d ? d.length : null; })()]);
out.dust = input.dust.map((c) => plain(DUST.filterDustAndCap(c.holdings, c.max ?? 28)));
out.isdust = input.isdust.map((h) => [DUST.isDustHolding(h), DUST.isSpamLike(h), DUST.isZeroBalance(h.amount), DUST.holdingValueUsd(h.amount, h.priceUsd)]);
out.dexbatch = input.dexbatch.map((c) => plain([...DEX.mapDexScreenerBatch(c.mints, c.payload).entries()]));
out.dexsingle = input.dexsingle.map((c) => plain(DEX.mapDexScreenerSingle(c.mint, c.payload)));
out.chunks = input.chunks.map((m) => DEX.chunkMints(m));
out.rug = input.rug.map((c) => plain(RUG.mapRugcheckReport(c.mint, c.report)));
out.risk = input.risk.map((c) => plain(RISK.classifyHolding({ holding: c.holding, market: c.market, rug: c.rug })));
out.score = input.score.map((tokens) => {
  const exposure = SCORE.computeExposure(tokens);
  const lives = SCORE.computeLivesLeft(tokens, exposure);
  const grade = SCORE.gradeFromLives(lives, exposure);
  return plain({ exposure, lives, grade, var: SCORE.valueAtRiskPct(exposure), priorities: SCORE.buildPriorities(tokens),
    summary: SCORE.buildKidSummary(lives, grade, exposure, tokens), top: SCORE.topRiskFlags(tokens) });
});
out.fmt = input.fmt.map((v) => [SCORE.formatUsd(v), SCORE.formatPct(v ?? 0)]);
out.demos = PRE.DEMO_PRESETS.map((p) => { const r = PRE.scanDemoPreset(p.id, STAMP); return { result: plain(r), text: SUM.buildPlainTextSummary(r) }; });
out.amounts = input.amounts.map((a) => RPC.tokenAmountToUi(a));
out.stamps = input.stamps.map((s) => SUM.formatUtcStamp(s));
out.secrets = input.secrets.map((s) => plain(SG.inspectSecretInput(s)));
out.partial = input.pubkeys.map((s) => SG.isPartialPublicAddress(s));

out.retry = [];
for (const c of input.retry) {
  const markets = new Map(Object.entries(c.markets));
  const lk = lookupFrom(c.script);
  const res = await ML.retryUnresolvedMarkets(c.mints, markets, lk.fn);
  out.retry.push({ res, markets: plain([...markets.entries()]), calls: lk.calls, unpriced: ML.countUnpricedKept(c.mints.map((m) => ({ mint: m })), markets) });
}
out.initial = [];
for (const c of input.initial) {
  const lk = lookupFrom(c.script);
  const res = await ML.loadInitialMarkets(c.mints, lk.fn);
  out.initial.push({ markets: plain([...res.markets.entries()]), rateLimited: res.rateLimited, calls: lk.calls });
}
out.select = input.select.map((c) => ML.selectRetryMints(c.holdings, new Map(Object.entries(c.markets)), c.max ?? 28));

// Full live scans with mocked fetch (proxy paths return 404 so the web app falls back to the public APIs).
out.scans = [];
for (const c of input.scans) {
  const calls = [];
  const realFetch = globalThis.fetch;
  globalThis.fetch = async (url, init) => {
    const u = String(url);
    if (u.startsWith("/api/")) return new Response("{}", { status: 404 });
    const resp = (status, body) => new Response(JSON.stringify(body ?? {}), { status, headers: { "content-type": "application/json" } });
    if (init && init.method === "POST") {
      const body = JSON.parse(init.body);
      calls.push(["RPC", body.method]);
      const r = c.rpc[body.method + (body.method === "getTokenAccountsByOwner" ? "|" + body.params[1].programId : "")];
      if (!r) return resp(500, {});
      if (r.error) return resp(r.status ?? 500, {});
      return resp(200, { jsonrpc: "2.0", id: 1, result: r.result });
    }
    if (u.startsWith("https://api.dexscreener.com/")) {
      const mints = decodeURIComponent(u.split("/").pop()).split(",");
      calls.push(["DEX", mints.join(",")]);
      if (c.dexError) return resp(c.dexError, {});
      const pairs = (c.pairs ?? []).filter((p) => mints.includes(p.baseToken?.address) || mints.includes(p.quoteToken?.address));
      if (c.dexOmitMissing && mints.length > 1) {
        // batch omits mints listed in c.omitFromBatch
        return resp(200, pairs.filter((p) => !(c.omitFromBatch ?? []).includes(p.baseToken?.address)));
      }
      if (c.dexEmptySingle && mints.length === 1 && (c.emptySingle ?? []).includes(mints[0])) return resp(200, []);
      return resp(200, pairs);
    }
    if (u.startsWith("https://api.rugcheck.xyz/")) {
      const mint = decodeURIComponent(u.split("/")[5]);
      calls.push(["RUG", mint]);
      const r = (c.rug ?? {})[mint];
      if (r === undefined || r === null) return resp(404, {});
      return resp(200, r);
    }
    return resp(500, {});
  };
  try {
    const r = await SCAN.scanLiveWallet(c.wallet, new AbortController().signal);
    r.scannedAt = STAMP;
    out.scans.push({ ok: true, result: plain(r), text: SUM.buildPlainTextSummary(r), calls });
  } catch (e) {
    out.scans.push({ ok: false, error: String(e && e.message || e), calls });
  } finally {
    globalThis.fetch = realFetch;
  }
}
process.stdout.write(JSON.stringify(out));
