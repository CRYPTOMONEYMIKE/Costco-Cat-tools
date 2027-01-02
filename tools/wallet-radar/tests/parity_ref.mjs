// Generates reference outputs from the Wallet Radar web TypeScript (reference/lib) for parity checks.
import { writeFileSync } from "node:fs";
import { detectWalletInput, detectSecretMaterial } from "../reference/lib/detect.ts";
import { gradeForScore, scoreFindings, isUnlimitedAmount, applyScore } from "../reference/lib/score.ts";
import { parseTokenAccounts, parseMintAccount, findingsFromSolanaAccounts } from "../reference/lib/solanaParse.ts";
import { parseGoPlusApprovals, findingsFromEvmApprovals } from "../reference/lib/evmParse.ts";
import { scanSolanaWallet } from "../reference/lib/solanaScan.ts";
import { scanEvmWallet } from "../reference/lib/evmScan.ts";
import { DEMO_PRESETS } from "../reference/lib/demos.ts";
import { classifyLookupError } from "../reference/lib/fallback.ts";

const inputs = JSON.parse(process.argv[2] ? (await import("node:fs")).readFileSync(process.argv[2], "utf8") : "{}");
const out = {};
out.detect = inputs.detect.map((s) => ({ input: s, det: detectWalletInput(s), secret: detectSecretMaterial(s) }));
out.grades = inputs.grades.map((n) => gradeForScore(n));
out.unlimited = inputs.unlimited.map((a) => isUnlimitedAmount(a));
out.scores = inputs.scores.map((f) => scoreFindings(f));
out.demos = DEMO_PRESETS.map((d) => ({ id: d.id, result: d.result }));
out.classify = inputs.classify.map(([msg, st]) => classifyLookupError(new Error(msg), st));

out.solana = inputs.solana.map((c) => {
  const accounts = parseTokenAccounts(c.spl, c.owner).concat(c.t22 ? parseTokenAccounts(c.t22, c.owner) : []);
  const mints = new Map();
  for (const [mint, v] of Object.entries(c.mints || {})) {
    const p = parseMintAccount(mint, v);
    if (p) mints.set(mint, p);
  }
  const parsed = findingsFromSolanaAccounts(c.owner, accounts, mints);
  return { accounts, parsed, scored: applyScore({ address: c.owner, chainKind: "solana", chainLabel: "Solana",
    emptyReclaimableCount: parsed.emptyReclaimableCount, findings: parsed.findings, notes: parsed.notes,
    source: "live", provider: "fixture", status: "ok", statusMessage: "fixture" }) };
});

out.evm = inputs.evm.map((p) => {
  const approvals = parseGoPlusApprovals(p);
  return { approvals, findings: findingsFromEvmApprovals(approvals) };
});

function fakeFetch(routes) {
  return async (url, init) => {
    const body = init && init.body ? JSON.parse(init.body) : null;
    for (const r of routes) {
      if (r.url && !String(url).startsWith(r.url)) continue;
      if (r.method && (!body || body.method !== r.method)) continue;
      if (r.programId && (!body || body.params[1].programId !== r.programId)) continue;
      if (r.throw) throw new Error(r.throw);
      return new Response(JSON.stringify(r.body ?? {}), { status: r.status ?? 200, headers: { "Content-Type": "application/json" } });
    }
    return new Response("{}", { status: 500, headers: { "Content-Type": "application/json" } });
  };
}
out.scanSol = [];
for (const c of inputs.scanSol) {
  out.scanSol.push(await scanSolanaWallet(c.owner, { fetchImpl: fakeFetch(c.routes), endpoints: c.endpoints }));
}
out.scanEvm = [];
for (const c of inputs.scanEvm) {
  out.scanEvm.push(await scanEvmWallet(c.address, c.chainId, { fetchImpl: fakeFetch(c.routes) }));
}
writeFileSync(process.argv[3], JSON.stringify(out));
