// Reference outputs from the Holder Bubble Map & Bundle X-Ray web TypeScript (reference/app/src) for parity checks.
import { readFileSync } from "node:fs";
const L = "/workspace/tools/bubble-xray/reference/app/src/lib/";
const SG = await import(L + "stopGuard.ts");
const MINT = await import(L + "mint.ts");
const KA = await import(L + "knownAccounts.ts");
const CL = await import(L + "clusters.ts");
const DX = await import(L + "dexscreener.ts");
const FMT = await import(L + "format.ts");
const VD = await import(L + "verdict.ts");
const SUM = await import(L + "summary.ts");
const PRE = await import(L + "presets.ts");
const SCAN = await import(L + "scan.ts");

const input = JSON.parse(readFileSync(process.argv[2], "utf8"));
const out = {};
const plain = (x) => JSON.parse(JSON.stringify(x === undefined ? null : x, (k, v) => {
  if (typeof v === "number" && !Number.isFinite(v)) return "num:" + String(v);
  if (v === undefined) return "undef";
  return v;
}));

out.secret = input.secrets.map((s) => [SG.detectSecret(s), SG.guardIncomingText(s), SG.looksLikeJsonKeypair(s)]);
out.mint = input.mints.map((s) => [MINT.isLikelyMint(s), MINT.extractMint(s), MINT.mintValidationError(s)]);
out.labels = input.labels.map(([h, r]) => [KA.labelHolder(h, r), KA.isInfrastructureLabel(KA.labelHolder(h, r))]);
out.labelAddr = input.labelAddr.map(([a, r]) => KA.labelAddress(a, r));
out.analysis = input.analysis.map(([r, g]) => CL.analyzeHolders(r, g));
out.dex = input.dex.map(([p, m]) => [DX.summarizeDexMarket(p, m), DX.matchBaseTokenPairs(p?.pairs, m).length]);
out.format = {
  pct: input.fmt.pct.map(([v, d]) => FMT.formatPct(v, d)),
  usd: input.fmt.usd.map(([v, d]) => FMT.formatUsd(v, d)),
  num: input.fmt.num.map((v) => FMT.formatNumber(v)),
  short: input.fmt.short.map(([v, s]) => FMT.shortenAddress(v, s)),
  stamp: input.fmt.stamp.map((v) => FMT.utcStamp(new Date(v))),
};
out.verdict = input.verdict.map(([r, g, o]) => {
  const a = CL.analyzeHolders(r, g);
  return [VD.buildVerdict(a, o), VD.buildTechnicalNotes(a, r, input.market)];
});
out.demo = PRE.buildDemoScan("2026-12-23T07:00:00.000Z");
out.demoSummary = SUM.buildPlainSummary(out.demo);

function mockFetch(script, calls) {
  return async (url) => {
    const u = String(url);
    calls.push(u);
    let step = null;
    for (const s of script) { if (u.includes(s.match)) { step = s; break; } }
    if (!step) return new Response(JSON.stringify(null), { status: 404 });
    if (step.error === "network") throw new TypeError("fetch failed");
    if (step.error === "abort") throw new DOMException("aborted", "AbortError");
    if (step.badJson) return new Response("not-json", { status: 200 });
    return new Response(JSON.stringify(step.body ?? null), { status: step.status ?? 200 });
  };
}
out.scans = [];
for (const c of input.scans) {
  const calls = [];
  globalThis.fetch = mockFetch(c.script, calls);
  try {
    const r = await SCAN.scanLiveMint(c.mint, new AbortController().signal);
    r.scannedAt = "FIXED";
    out.scans.push({ result: r, calls: calls.slice().sort(), summary: SUM.buildPlainSummary({ ...r, scannedAt: "2026-12-23T07:00:00.000Z" }) });
  } catch (e) {
    out.scans.push({ error: String(e && e.message), calls: calls.slice().sort() });
  }
}
process.stdout.write(JSON.stringify(plain(out)));
