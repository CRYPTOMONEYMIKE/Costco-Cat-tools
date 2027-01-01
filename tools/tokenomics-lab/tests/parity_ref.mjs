// Reference outputs from the Tokenomics Lab web TypeScript (reference/src/lib) for parity checks.
import { readFileSync } from "node:fs";
const L = "/workspace/tools/tokenomics-lab/reference/src/lib/";
const MATH = await import(L + "math.ts");
const FMT = await import(L + "format.ts");
const PRE = await import(L + "presets.ts");
const SUM = await import(L + "summary.ts");
const EXP = await import(L + "exportCard.ts");

const input = JSON.parse(readFileSync(process.argv[2], "utf8"));
const dec = (v) => (v === "NaN" ? NaN : v === "Infinity" ? Infinity : v === "-Infinity" ? -Infinity : v);
const inputs = (o) => {
  const r = {};
  for (const k of Object.keys(o)) r[k] = dec(o[k]);
  return r;
};
const plain = (x) => JSON.parse(JSON.stringify(x === undefined ? null : x, (k, v) => {
  if (typeof v === "number" && !Number.isFinite(v)) return "num:" + String(v);
  if (v === undefined) return "undef";
  return v;
}));
const attempt = (fn) => { try { return fn(); } catch (e) { return { thrown: String(e && e.name) }; } };
const out = {};

out.fmt = input.fmt.map(([v, d]) => { const x = dec(v); return attempt(() => [
  d === null ? FMT.formatUsd(x) : FMT.formatUsd(x, d), FMT.formatUsdExact(x), FMT.formatPrice(x), FMT.formatTokens(x),
  d === null ? FMT.formatPct(x) : FMT.formatPct(x, d), d === null ? FMT.formatRatio(x) : FMT.formatRatio(x, d)]); });
out.parse = input.parse.map((s) => attempt(() => FMT.parseNumber(s)));
out.stamp = input.stamp.map(([y, mo, d, h, mi]) => { const dt = new Date(Date.UTC(y, mo, d, h, mi)); return [FMT.utcDateStamp(dt), FMT.utcStamp(dt)]; });
out.inputs = input.inputs.map((o) => { const r = inputs(o); return attempt(() => [MATH.draftInputs(r), MATH.sanitizeInputs(r), MATH.clampCirculatingToTotal(r)]); });
out.clamp = input.clamp.map(([v, a, b]) => MATH.clamp(dec(v), dec(a), dec(b)));
out.mc = input.mc.map(([c, p]) => [MATH.marketCapFromPrice(dec(c), dec(p)), MATH.priceFromMarketCap(dec(c), dec(p))]);
out.val = input.inputs.map((o) => attempt(() => MATH.computeValuation(inputs(o))));
out.pool = input.inputs.map((o) => attempt(() => MATH.poolFromInputs(inputs(o))));
out.sell = input.sell.map(([o, t]) => attempt(() => MATH.sellTokens(MATH.poolFromInputs(inputs(o)), dec(t))));
out.sellusd = input.sell.map(([o, t]) => attempt(() => MATH.sellUsdNotional(MATH.poolFromInputs(inputs(o)), dec(t))));
out.unlock = input.unlock.map(([o, m]) => attempt(() => m === null ? MATH.unlockTimeline(inputs(o)) : MATH.unlockTimeline(inputs(o), dec(m))));
out.curve = input.curve.map(([o, m, s]) => attempt(() => { const p = MATH.poolFromInputs(inputs(o)); return s === null ? MATH.slippageCurve(p, dec(m)) : MATH.slippageCurve(p, dec(m), dec(s)); }));
out.analyze = input.inputs.map((o) => attempt(() => MATH.analyze(inputs(o))));
out.summary = input.inputs.map((o, i) => attempt(() => { const a = MATH.analyze(inputs(o)); const p = PRESETS_AT(i);
  return [SUM.floatSentence(a), SUM.kidSummary(a, p.name), SUM.technicalLines(a), SUM.plainTextSummary(a, p, "Simulated 2026-12-25 00:00 UTC"), SUM.RISK_LABEL[a.riskLevel]]; }));
function PRESETS_AT(i) { return PRE.PRESETS[i % PRE.PRESETS.length]; }
out.presets = [PRE.PRESETS, PRE.CUSTOM_DEFAULTS, ["healthy-fair-launch", "low-float-unlock", "thin-lp-microcap", "bundled-insider", "custom", "nope", ""].map((id) => PRE.getPreset(id))];
out.wrap = input.wrap.map(([t, w, m]) => EXP.wrapLines(t, w, (v) => v.length, m === null ? undefined : m));
out.consts = [MATH.WHALE_CIRCULATING_FRACTION, MATH.INSIDER_TOTAL_FRACTION, MATH.UNLOCK_MONTHS, EXP.REVOKE_DELAY_MS];
process.stdout.write(JSON.stringify(plain(out)));
