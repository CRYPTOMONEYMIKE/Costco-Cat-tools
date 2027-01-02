// Reference outputs from the Safety Hub web TypeScript (reference/src/lib) for parity checks.
import { readFileSync } from "node:fs";
const L = "/workspace/tools/safety-hub/reference/src/lib/";
const B58 = await import(L + "base58.ts");
const SEC = await import(L + "secrets.ts");
const DET = await import(L + "detect.ts");
const DEF = await import(L + "defang.ts");
const PUNY = await import(L + "punycode.ts");
const IP = await import(L + "ip.ts");
const URLC = await import(L + "urlcheck.ts");
const QUICK = await import(L + "quickcheck.ts");
const CARD = await import(L + "cardtext.ts");
const PASTE = await import(L + "paste.ts");
const TIME = await import(L + "time.ts");

const input = JSON.parse(readFileSync(process.argv[2], "utf8"));
const out = {};
const plain = (x) => JSON.parse(JSON.stringify(x === undefined ? null : x, (k, v) => {
  if (typeof v === "number" && !Number.isFinite(v)) return "num:" + String(v);
  if (v === undefined) return "undef";
  return v;
}));
const attempt = (fn) => { try { return fn(); } catch (e) { return { thrown: String(e && e.name) }; } };
const dec = (s) => { const d = B58.decodeBase58(s); return d === null ? null : Array.from(d); };

out.b58 = input.b58.map((s) => attempt(() => [dec(s), B58.isSolanaPubkey(s), B58.isSolanaSecretKey(s), B58.isWifPrivateKey(s)]));
out.enc = input.enc.map((arr) => attempt(() => B58.encodeBase58(new Uint8Array(arr))));
out.guard = input.guardInputs.map((s) => attempt(() => SEC.detectSecret(s)));
out.detect = input.detect.map((s) => attempt(() => DET.detectInput(s)));
out.looksUrl = input.detect.map((s) => attempt(() => DET.looksLikeUrl(s)));
out.defang = input.defang.map((s) => attempt(() => [DEF.defangUrl(s), DEF.defangForDisplay(s)]));
out.puny = input.puny.map((s) => attempt(() => [PUNY.decodePunycode(s), PUNY.decodePunycodeLabel(s)]));
out.ip = input.ip.map((s) => attempt(() => [IP.parseIpv4(s), IP.parseIpv6(s), IP.classifyIpHost(s)]));
out.url = input.urls.map((s) => attempt(() => URLC.inspectUrl(s)));
out.urlParts = input.urls.map((s) => attempt(() => [URLC.originalHostname(s), URLC.hasUserinfoAt(s), URLC.registrable(s)]));
out.lev = input.lev.map(([a, b]) => URLC.levenshtein(a, b));
out.quick = input.quick.map(([s, demo, iso]) => attempt(() => {
  const RealDate = Date;
  const fixed = new RealDate(iso).getTime();
  globalThis.Date = class extends RealDate { constructor(...a) { if (a.length === 0) super(fixed); else super(...a); } static now() { return fixed; } };
  try {
    const r = QUICK.runQuickCheck(s, demo);
    return r === null ? null : { r, summary: QUICK.summarizeCheck(r) };
  } finally { globalThis.Date = RealDate; }
}));
out.card = input.card.map(([t, m, l]) => attempt(() => [CARD.ellipsize(t, m), CARD.wrapCardLines(t, m, l)]));
out.paste = input.paste.map(([c, p, a, b]) => attempt(() => PASTE.splicePaste(c, p, a, b)));
out.time = input.time.map((iso) => attempt(() => TIME.formatUtc(new Date(iso))));
process.stdout.write(JSON.stringify(plain(out)));
