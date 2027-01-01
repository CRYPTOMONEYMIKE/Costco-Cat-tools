// Reference outputs from the Crypto First-Aid web TypeScript (reference/src) for parity checks.
import { readFileSync } from "node:fs";
const L = "/workspace/tools/crypto-first-aid/reference/src/";
const S = await import(L + "secrets.ts");
const T = await import(L + "triage.ts");
const Z = await import(L + "sanitize.ts");
const R = await import(L + "report.ts");
const input = JSON.parse(readFileSync(process.argv[2], "utf8"));
const out = { secret: [], paste: [], plans: T.allTriagePlans(), progress: [], sanitize: [], report: [], logsecret: [] };
for (const c of input.secret) out.secret.push(S.detectSecret(c.text, c.field, c.chain ?? undefined)?.kind ?? null);
for (const c of input.paste) out.paste.push(S.pasteContainsSecret(c.pasted, c.current, c.field, c.chain));
for (const c of input.progress) out.progress.push([T.progressLabel(c.done, c.total), T.progressPercent(c.done, c.total)]);
for (const c of input.sanitize) out.sanitize.push({
  address: Z.sanitizeAddress(c), txHash: Z.sanitizeTxHash(c), url: Z.sanitizeUrl(c), notes: Z.sanitizeNotes(c),
  plain: Z.stripUnsafeChars(c) });
for (const c of input.report) {
  try { out.report.push({ ok: true, text: R.formatIncidentReport(c.log, c.checked) }); }
  catch (e) { out.report.push({ ok: false, error: String(e.message || e) }); }
  out.logsecret.push([R.logContainsSecret(c.log), R.sanitizeLog(c.log)]);
}
process.stdout.write(JSON.stringify(out));
