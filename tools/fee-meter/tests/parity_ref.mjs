// Emit JSON results from the approved Fee Meter web v2 TypeScript for parity checks against the Python port.
// Usage: node --experimental-strip-types parity_ref.mjs <web_v2_src_dir> < cases.json
import { readFileSync } from "node:fs";
const dir = process.argv[2];
const FE = await import(dir + "/fees.js");
const FO = await import(dir + "/format.js");
const H = await import(dir + "/headline.js");
const P = await import(dir + "/presets.js");
const S = await import(dir + "/solPrice.js");
const cases = JSON.parse(readFileSync(0, "utf8"));
const out = { compare: [], format: [], sol: [], presets: [] };
const special = (x) => (x === "NaN" ? NaN : x === "Infinity" ? Infinity : x === "-Infinity" ? -Infinity : x);
for (const c of cases.compare) {
  const inputs = JSON.parse(JSON.stringify(c.inputs), (k, v) => (typeof v === "string" && ["NaN", "Infinity", "-Infinity"].includes(v) ? special(v) : v));
  const cmp = FE.compareVenues(inputs);
  const current = FE.venueById(cmp, c.venueId);
  const target = FE.recommendedSwitchVenue(cmp, c.venueId);
  const sav = FE.savingsVsCheapestAnnualUsd(current.annualBurnUsd, target.annualBurnUsd);
  const headline = H.buildHeadline({ tradeSizeUsd: inputs.tradeSizeUsd, frequencyMode: inputs.frequencyMode,
    tradesPerPeriod: inputs.tradesPerPeriod, current: { ...current, savingsVsCheapestAnnualUsd: sav }, cheapest: target });
  const labels = {};
  for (const v of cmp.venues) labels[v.id] = FO.formatBreakEvenLabel(v.roundTripRate, v.breakEvenGainRate);
  out.compare.push({ comparison: cmp, current, target, sav, headline, labels,
    currentLabel: FO.formatBreakEvenLabel(current.roundTripRate, current.breakEvenGainRate) });
}
for (const f of cases.format) {
  const v = special(f.v);
  out.format.push({ usd: FO.formatUsd(v), usd3: FO.formatUsd(v, 3), pct: FO.formatPct(v), pct1: FO.formatPct(v, 1),
    pctPts: FO.formatPctPoints(v), sol: FO.formatSol(v), draft: FO.formatInputDraft(v), be: FO.formatBreakEvenLabel(v, FE.breakEvenGainRate(v)) });
}
for (const s of cases.sol) out.sol.push(S.pickSolPriceUsd(s));
for (const p of P.PRESETS) out.presets.push({ preset: p, inputs: P.inputsFromPreset(p, 59.06) });
out.defaultCustom = P.DEFAULT_CUSTOM;
process.stdout.write(JSON.stringify(out));
