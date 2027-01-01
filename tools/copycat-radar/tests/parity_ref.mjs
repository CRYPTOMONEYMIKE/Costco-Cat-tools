// Reference outputs from the Copycat & Serial-Rugger Radar web TypeScript (reference/app/src) for parity checks.
import { readFileSync } from "node:fs";
const L = "/workspace/tools/copycat-radar/reference/app/src/lib/";
const SEC = await import(L + "secrets.ts");
const CLS = await import(L + "classify.ts");
const OFF = await import(L + "official.ts");
const AGG = await import(L + "aggregate.ts");
const GRP = await import(L + "group.ts");
const RNK = await import(L + "rank.ts");
const SIG = await import(L + "signals.ts");
const FMT = await import(L + "format.ts");
const API = await import(L + "api.ts");
const DEMO = await import(L + "demo.ts");
const SCAN = await import(L + "scan.ts");

const input = JSON.parse(readFileSync(process.argv[2], "utf8"));
const CLOCK = input.clock;
Date.now = () => CLOCK;
const out = {};
const plain = (x) => JSON.parse(JSON.stringify(x === undefined ? null : x, (k, v) => (typeof v === "number" && !Number.isFinite(v) ? "num:" + String(v) : v)));

out.secrets = input.secrets.map((s) => SEC.looksLikeSecretPaste(s));
out.classify = input.classify.map((s) => CLS.classifyQuery(s));
out.isMint = input.classify.map((s) => CLS.isSolanaMint(s));
out.normalize = input.classify.map((s) => OFF.normalizeTicker(s));
out.official = input.official.map(([raw, m]) => [OFF.isOfficialReferenceQuery(raw, m), OFF.canonicalMintForQuery(OFF.normalizeTicker(raw))]);
out.aggregate = input.aggregate.map((c) => AGG.aggregateSolanaPairs(c.pairs, { focusMint: c.focusMint ?? null, queryTicker: c.queryTicker ?? null }));
out.group = input.group.map((t) => [GRP.groupByCreator(t), GRP.serialCreatorGroups(t)]);
out.rank = input.rank.map((c) => [c.tokens.map((t) => RNK.originalityScore(t, c.now)), RNK.rankTokens(c.tokens, { queryTicker: c.queryTicker, now: c.now, preferredMint: c.preferredMint ?? null }), c.tokens.map((t) => RNK.collectWarnings(t))]);
out.format = {
  usd: input.fmt.usd.map((v) => FMT.formatUsd(v)),
  age: input.fmt.age.map(([c, n]) => FMT.formatAge(c, n)),
  short: input.fmt.short.map(([v, s]) => FMT.shortAddr(v, s)),
  ts: input.fmt.ts.map((v) => FMT.formatTimestamp(v)),
  risk: input.fmt.risk.map((v) => FMT.formatRiskScore(v)),
  html: input.fmt.html.map((v) => FMT.escapeHtml(v)),
  url: input.fmt.url.map((v) => FMT.safeHttpsUrl(v)),
};
out.rug = input.rug.map(([p, m]) => API.parseRugReport(p, m));
out.dex = input.dex.map((p) => API.parseDexPairs(p));
out.demo = [DEMO.buildSerialRuggerDemo(), DEMO.buildSerialRuggerDemo(input.now)];
out.demoShare = SIG.summarizeForShare(DEMO.buildSerialRuggerDemo(input.now));

function mockFetch(script) {
  const calls = [];
  const fn = async (url) => {
    calls.push(String(url));
    const u = String(url);
    let step = null;
    for (const s of script) {
      if (u.includes(s.match)) { step = s; break; }
    }
    if (!step) return new Response(JSON.stringify({ pairs: [] }), { status: 200 });
    if (step.error === "network") throw new TypeError("fetch failed");
    if (step.error === "abort") throw new DOMException("aborted", "AbortError");
    if (step.badJson) return new Response("not-json", { status: 200 });
    return new Response(JSON.stringify(step.body ?? null), { status: step.status ?? 200 });
  };
  return { fn, calls };
}
out.scans = [];
for (const c of input.scans) {
  const { fn, calls } = mockFetch(c.script);
  const r = await SCAN.runScan(c.query, { fetchImpl: fn, now: c.now, timeoutMs: 1000, demo: c.demo ?? null });
  out.scans.push({ result: r, calls, share: SIG.summarizeForShare(r) });
}
process.stdout.write(JSON.stringify(plain(out)));
