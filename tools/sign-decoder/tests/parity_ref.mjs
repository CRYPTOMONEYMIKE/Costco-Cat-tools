// Reference outputs from the Sign Decoder web TypeScript (reference/src/lib) for parity checks.
import { readFileSync, writeFileSync } from "node:fs";
const L = "/workspace/tools/sign-decoder/reference/src/lib/";
const { decodeTransactionBytes } = await import(L + "decodeTx.ts");
const { classifyUserInput } = await import(L + "input.ts");
const { inspectSecretInput } = await import(L + "secretGuard.ts");
const { analyzeRawBytes, analyzeRpcTransaction } = await import(L + "analyze.ts");
const { computeSolChanges, computeTokenChanges } = await import(L + "balances.ts");
const { loadScenario, SCENARIOS } = await import(L + "scenarios.ts");
const { encodeLegacyTransaction, encodeV0Transaction, encodeV1Transaction, fakePubkey } = await import(L + "encodeTx.ts");
const enc = await import(L + "encodeTx.ts");

const big = (v) => (typeof v === "bigint" ? v.toString() : v);
const norm = (x) => JSON.parse(JSON.stringify(x, (k, v) => big(v)));

const input = JSON.parse(readFileSync(process.argv[2], "utf8"));
const out = { decode: [], classify: [], secret: [], analyze: [], rpc: [], balances: [], scenarios: [], encode: [] };

for (const hex of input.decode) {
  const bytes = Uint8Array.from(Buffer.from(hex, "hex"));
  try {
    const d = decodeTransactionBytes(bytes);
    out.decode.push(norm({ ok: true, version: d.version, header: d.header, staticAccountKeys: d.staticAccountKeys,
      accounts: d.accounts, recentBlockhash: d.recentBlockhash, instructions: d.instructions.map((ix) => ({
        programIdIndex: ix.programIdIndex, accountIndexes: ix.accountIndexes, data: Buffer.from(ix.data).toString("hex") })),
      addressTableLookups: d.addressTableLookups, v1Config: d.v1Config, feePayer: d.feePayer,
      signatures: d.signatures.map((s) => Buffer.from(s).toString("hex")) }));
  } catch (e) {
    out.decode.push({ ok: false, error: String(e.message || e) });
  }
}
for (const s of input.classify) {
  const c = classifyUserInput(s);
  out.classify.push({ type: c.type, encoding: c.encoding ?? null, signature: c.signature ?? null,
    bytes: c.bytes ? Buffer.from(c.bytes).toString("hex") : null });
}
for (const s of input.secret) {
  const r = inspectSecretInput(s);
  out.secret.push(r.blocked ? r.kind : null);
}
const summarize = (a) => norm({ verdict: a.verdict, verdictTitle: a.verdictTitle, kidSummary: a.kidSummary,
  technicalSummary: a.technicalSummary, flags: a.flags, versionLabel: a.versionLabel, feePayer: a.feePayer,
  instructions: a.instructions.map((ix) => ({ index: ix.index, inner: ix.inner, parentIndex: ix.parentIndex ?? null,
    programId: ix.programId, programName: ix.programName, accounts: ix.accounts, kind: ix.kind, title: ix.title,
    explanation: ix.explanation, risk: ix.risk, fields: ix.fields, dataBase58: ix.dataBase58 })),
  solChanges: a.solChanges ?? null, tokenChanges: a.tokenChanges ?? null });
for (const hex of input.analyze) {
  try { out.analyze.push(summarize(analyzeRawBytes(Uint8Array.from(Buffer.from(hex, "hex"))))); }
  catch (e) { out.analyze.push({ error: String(e.message || e) }); }
}
for (const r of input.rpc) {
  try { out.rpc.push(summarize(analyzeRpcTransaction(r.signature, r.result))); }
  catch (e) { out.rpc.push({ error: String(e.message || e) }); }
}
for (const b of input.balances) {
  out.balances.push(norm({ sol: computeSolChanges(b.keys, b.pre, b.post),
    tok: computeTokenChanges(b.keys, b.preTok, b.postTok) }));
}
for (const s of SCENARIOS) {
  const r = loadScenario(s.id);
  out.scenarios.push({ id: s.id, base64: r.base64, analysis: summarize(r.analysis) });
}
for (const e of input.encode) {
  const ixs = e.instructions.map((ix) => ({ programId: ix.programId, accounts: ix.accounts,
    data: Uint8Array.from(Buffer.from(ix.data, "hex")) }));
  let bytes;
  if (e.kind === "legacy") bytes = encodeLegacyTransaction({ feePayer: e.feePayer, recentBlockhash: e.blockhash, instructions: ixs });
  else if (e.kind === "v0") bytes = encodeV0Transaction({ feePayer: e.feePayer, recentBlockhash: e.blockhash, instructions: ixs,
    lookups: e.lookups, loadedWritable: e.loadedWritable, loadedReadonly: e.loadedReadonly });
  else bytes = encodeV1Transaction({ feePayer: e.feePayer, recentBlockhash: e.blockhash, instructions: ixs, config: e.config ? { ...e.config, priorityFeeLamports: e.config.priorityFeeLamports != null ? BigInt(e.config.priorityFeeLamports) : undefined } : undefined });
  out.encode.push(Buffer.from(bytes).toString("hex"));
}
out.fake = input.fake.map((n) => fakePubkey(n));
writeFileSync(process.argv[3], JSON.stringify(out));
