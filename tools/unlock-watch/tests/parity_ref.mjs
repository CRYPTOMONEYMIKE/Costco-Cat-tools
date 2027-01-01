// Emit JSON results from the approved unlock-watch web v2 TypeScript for parity checks against the Python port.
// Usage: node --experimental-strip-types parity_ref.mjs <reference src/lib dir> < cases.json
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";
const dir = process.argv[2];
const load = (f) => import(pathToFileURL(dir + "/" + f.replace(/\.ts$/, ".mjs")).href);
const J = await load("jupiterLock.ts");
const S = await load("streamflow.ts");
const V = await load("verdict.ts");
const F = await load("format.ts");
const G = await load("secretGuard.ts");
const cases = JSON.parse(readFileSync(0, "utf8"));
const big = (o) => JSON.parse(JSON.stringify(o, (_k, v) => (typeof v === "bigint" ? v.toString() : v)));
const out = {};
out.jup = cases.jup.map((c) => {
  const s = { ...c.s, cliffUnlockAmount: BigInt(c.s.cliffUnlockAmount), amountPerPeriod: BigInt(c.s.amountPerPeriod),
    numberOfPeriod: BigInt(c.s.numberOfPeriod), totalClaimedAmount: BigInt(c.s.totalClaimedAmount),
    totalLocked: BigInt(c.s.totalLocked) };
  return big({ unlocked: J.jupiterUnlockedAt(s, c.now), next: J.jupiterNextUnlock(s, c.now),
    upcoming: J.jupiterUpcomingEvents(s, c.now), periods: J.jupiterPeriodsElapsed(s, c.now).toString() });
});
out.sf = cases.sf.map((c) => {
  const s = { ...c.s, cliffAmount: BigInt(c.s.cliffAmount), amountPerPeriod: BigInt(c.s.amountPerPeriod),
    depositedAmount: BigInt(c.s.depositedAmount), withdrawnAmount: BigInt(c.s.withdrawnAmount) };
  return big({ unlocked: S.streamflowUnlockedAt(s, c.now), next: S.streamflowNextUnlock(s, c.now) });
});
out.decodeJup = cases.decodeJup.map((hex) => big(J.decodeJupiterLock(Uint8Array.from(Buffer.from(hex, "hex")))));
out.decodeSf = cases.decodeSf.map((hex) => big(S.decodeStreamflow(Uint8Array.from(Buffer.from(hex, "hex")))));
out.wave = cases.wave.map((c) => big(V.buildVerdict({ status: "success", mint: "m", replay: false, replayLabel: null,
  checkedAt: 0, vaults: c.vaults.map((v) => ({ ...v, nextUnlock: v.nextUnlock ? { ...v.nextUnlock, amountRaw: BigInt(v.nextUnlock.amountRaw) } : null,
    stillTimeLockedRaw: v.stillTimeLockedRaw === null ? null : BigInt(v.stillTimeLockedRaw),
    claimableNowRaw: v.claimableNowRaw === null ? null : BigInt(v.claimableNowRaw) })), coverage: c.coverage })));
out.fmt = cases.fmt.map((x) => [F.formatTokenAmount(x), F.formatExactAmount(x), F.formatPercent(x, 1234567.89), F.formatUtc(Math.abs(x) % 250000000000)]);
out.guard = cases.guard.map((t) => G.inspectSecretInput(t).secret);
console.log(JSON.stringify(out));
