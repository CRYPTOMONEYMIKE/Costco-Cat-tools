// Reference outputs from the Rug-Check Scorecard web TypeScript (reference/src/lib) for parity checks.
import { readFileSync } from "node:fs";
// Demo snapshots stamp fetchedAt with the wall clock (new Date().toISOString()); pin it so both sides agree.
const RealDate = Date;
const FIXED = 1798239600000;
globalThis.Date = class extends RealDate {
  constructor(...args) { if (args.length === 0) super(FIXED); else super(...args); }
  static now() { return FIXED; }
};
const L = "/workspace/tools/rug-check-scorecard/reference/src/lib/";
const B58 = await import(L + "base58.ts");
const FMT = await import(L + "format.ts");
const SC = await import(L + "scoring.ts");
const DEMO = await import(L + "demos.ts");
const SUM = await import(L + "summary.ts");
const LK = await import(L + "lookup.ts");

const input = JSON.parse(readFileSync(process.argv[2], "utf8"));
const out = {};
const plain = (x) => JSON.parse(JSON.stringify(x === undefined ? null : x, (k, v) => {
  if (typeof v === "number" && !Number.isFinite(v)) return "num:" + String(v);
  if (v === undefined) return "undef";
  return v;
}));
const attempt = (fn) => { try { return fn(); } catch (e) { return { thrown: String(e && e.name) }; } };
const dec = (s) => { const d = B58.decodeBase58(s); return d === null ? null : Array.from(d); };

out.b58 = input.b58.map((s) => attempt(() => [dec(s), B58.isValidSolanaMint(s), B58.shortenMint(s), B58.shortenMint(s, 6)]));
out.secret = input.secrets.map((s) => attempt(() => B58.looksLikeWalletSecret(s)));
out.extract = input.extract.map((s) => attempt(() => B58.extractMintCandidate(s)));
out.validate = input.validate.map((s) => attempt(() => B58.validateMintInput(s)));
out.format = {
  usd: input.fmt.usd.map((v) => attempt(() => FMT.formatUsd(v))),
  pct: input.fmt.pct.map(([v, d]) => attempt(() => (d === null ? FMT.formatPct(v) : FMT.formatPct(v, d)))),
  age: input.fmt.age.map(([c, n]) => attempt(() => FMT.formatAge(c, n))),
  stamp: input.fmt.stamp.map((v) => attempt(() => FMT.formatTimestamp(v))),
  clamp: input.fmt.clamp.map(([v, a, b]) => FMT.clamp(v, a, b)),
};
out.grades = input.grades.map((s) => SC.gradeFromScore(s));
out.snapshots = input.snapshots.map(([snap, now]) => attempt(() => {
  const card = SC.scoreSnapshot(snap, now);
  return { card, major: SC.isVerifiedMajor(snap), summary: SUM.buildShareSummary(card) };
}));
out.demos = input.demoNow.map((now) => ["mid", "high"].map((id) => attempt(() => {
  const c = DEMO.demoScorecard(id, now);
  return { card: c, summary: SUM.buildShareSummary(c) };
})));
out.demoMint = input.demoMint.map(([m, now]) => DEMO.demoScorecardForMint(m, now));
out.demoSnap = [DEMO.midRiskSnapshot("2026-12-23T03:00:00.000Z"), DEMO.highRiskSnapshot("2026-12-23T03:00:00.000Z")];
out.demoFlags = input.demoMint.map(([m]) => DEMO.isDemoMint(m));
out.urls = input.urls.map((m) => attempt(() => { const u = LK.buildPublicLookupUrls(m); return [u, u.map(LK.isAllowedPublicLookupUrl)]; }));
out.allowed = input.allowed.map((u) => LK.isAllowedPublicLookupUrl(u));
out.liveSnap = input.liveSnap.map((a) => attempt(() => LK.buildLiveSnapshot(a)));

function mockFetch(steps, calls) {
  return async (url) => {
    const u = String(url);
    calls.push(u);
    const step = u.includes("/report/summary") ? steps.summary : u.includes("rugcheck") ? steps.report : steps.dex;
    if (!step || step.error === "network") throw new TypeError("fetch failed");
    if (step.error === "abort") throw new DOMException("aborted", "AbortError");
    if (step.badJson) return new Response("not-json", { status: 200 });
    return new Response(step.raw !== undefined ? step.raw : JSON.stringify(step.body ?? null), { status: step.status ?? 200 });
  };
}
out.lookups = [];
for (const c of input.lookups) {
  const calls = [];
  let r;
  try {
    r = await LK.lookupToken(c.mint, { fetchImpl: mockFetch(c.steps, calls), now: c.now });
  } catch (e) {
    r = { thrown: String(e && e.name) };
  }
  out.lookups.push({ result: r, calls, summary: r && r.ok ? SUM.buildShareSummary(r.card) : null });
}
process.stdout.write(JSON.stringify(plain(out)));
