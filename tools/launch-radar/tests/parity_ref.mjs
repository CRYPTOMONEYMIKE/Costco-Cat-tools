// Reference outputs from the Launch Radar web TypeScript v2 (reference/app/src) for parity checks.
import { readFileSync } from "node:fs";
const L = "/workspace/tools/launch-radar/reference/app/src/lib/";
const B58 = await import(L + "base58.ts");
const SEC = await import(L + "secrets.ts");
const VAL = await import(L + "validate.ts");
const FMT = await import(L + "format.ts");
const SC = await import(L + "scoring.ts");
const DEMO = await import(L + "demos.ts");
const SUM = await import(L + "summary.ts");
const DX = await import(L + "dexscreener.ts");

const input = JSON.parse(readFileSync(process.argv[2], "utf8"));
const out = {};
const plain = (x) => JSON.parse(JSON.stringify(x === undefined ? null : x, (k, v) => {
  if (typeof v === "number" && !Number.isFinite(v)) return "num:" + String(v);
  if (v === undefined) return "undef";
  return v;
}));
const dec = (s) => { const d = B58.decodeBase58(s); return d === null ? null : Array.from(d); };

out.b58 = input.b58.map((s) => [dec(s), B58.isValidSolanaCa(s), B58.isWifPrivateKey(s), B58.isSolanaSecretKey(s),
  B58.CA_REGEX.test(s)]);
out.secret = input.secrets.map((s) => SEC.looksLikeWalletSecret(s));
out.validate = input.validate.map((s) => VAL.validateScanInput(s));
out.format = {
  usd: input.fmt.usd.map((v) => FMT.formatUsd(v)),
  pct: input.fmt.pct.map(([v, d]) => (d === null ? FMT.formatPct(v) : FMT.formatPct(v, d))),
  ratio: input.fmt.ratio.map(([v, d]) => (d === null ? FMT.formatRatio(v) : FMT.formatRatio(v, d))),
  age: input.fmt.age.map(([c, n]) => FMT.formatAge(c, n)),
  stamp: input.fmt.stamp.map((v) => FMT.formatTimestamp(v)),
  receipt: input.fmt.receipt.map((v) => FMT.formatReceiptTimestamp(v)),
  short: input.fmt.short.map(([v, s]) => (s === null ? FMT.shortenCa(v) : FMT.shortenCa(v, s))),
  clip: input.fmt.clip.map(([v, m]) => (m === null ? FMT.clipText(v) : FMT.clipText(v, m))),
};
out.snapshots = input.snapshots.map(([snap, now]) => {
  const card = SC.scoreSnapshot(snap, now);
  return { card, metrics: SC.topMetrics(card), summary: SUM.buildShareSummary(card) };
});
out.verdicts = input.verdicts.map((s) => SC.verdictFromScore(s));
out.demos = input.demoNow.map((now) => ["healthy", "thin", "high"].map((id) => {
  const c = DEMO.demoCard(id, now);
  return { card: c, summary: SUM.buildShareSummary(c) };
}));
out.demoMint = input.demoMint.map(([m, now]) => DEMO.demoCardForMint(m, now));
out.pick = input.pick.map(([m, pairs]) => DX.pickTopPair(m, pairs));
out.snapFrom = input.snapFrom.map(([m, pairs, f]) => DX.snapshotFromPairs(m, pairs, f));
out.urls = input.urls.map((m) => { try { const u = DX.buildDexScreenerUrl(m); return [u, DX.isAllowedDexScreenerUrl(u)]; } catch (e) { return ["ERR", false]; } });
out.allowed = input.allowed.map((u) => DX.isAllowedDexScreenerUrl(u));
out.numbers = input.numbers.map((v) => [DX.asNumber(v), DX.asSignedNumber(v)]);

function mockFetch(step, calls) {
  return async (url, init) => {
    calls.push(String(url));
    if (step.error === "network") throw new TypeError("fetch failed");
    if (step.error === "abort") throw new DOMException("aborted", "AbortError");
    if (step.badJson) return new Response("not-json", { status: 200 });
    return new Response(JSON.stringify(step.body ?? null), { status: step.status ?? 200 });
  };
}
out.scans = [];
for (const c of input.scans) {
  const calls = [];
  const r = await DX.scanContract(c.raw, { now: c.now, fetchImpl: mockFetch(c.step, calls) });
  out.scans.push({ result: r, calls, summary: r.ok ? SUM.buildShareSummary(r.card) : null });
}
process.stdout.write(JSON.stringify(plain(out)));
