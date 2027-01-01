// Reference outputs from the Link X-Ray web TypeScript for parity checks.
// Usage: tsx parity_ref.mjs cases.json
import { readFileSync } from "node:fs";
import { analyzeUrl } from "../../link-xray-reference-web/app/src/lib/analyze.ts";
import { defangUrl, refangUrl } from "../../link-xray-reference-web/app/src/lib/defang.ts";
import { detectHomoglyphs, foldHomoglyphs } from "../../link-xray-reference-web/app/src/lib/homoglyph.ts";
import { parseLink, isIpLiteral, splitHost } from "../../link-xray-reference-web/app/src/lib/parse-url.ts";
import { hostnameToUnicode } from "../../link-xray-reference-web/app/src/lib/punycode.ts";
import { detectSecret } from "../../link-xray-reference-web/app/src/lib/secret-guard.ts";
import { assertPublicAddresses, assertSafeHttpUrl, hostnameLooksPrivate, isBlockedIp } from "../../link-xray-reference-web/app/src/lib/ssrf.ts";
import { levenshtein } from "../../link-xray-reference-web/app/src/lib/levenshtein.ts";

const input = JSON.parse(readFileSync(process.argv[2], "utf8"));
const plain = (x) => JSON.parse(JSON.stringify(x === undefined ? null : x));
function strip(report) {
  const r = plain(report);
  delete r.scannedAt;
  return r;
}
const out = {};
out.reports = input.reports.map((c) => strip(analyzeUrl(c.url, c.backend)));
out.defang = input.defang.map((s) => [defangUrl(s), refangUrl(s)]);
out.parse = input.parse.map((s) => plain(parseLink(s)));
out.split = input.split.map((s) => plain(splitHost(s)));
out.ip = input.ip.map((s) => isIpLiteral(s));
out.fold = input.fold.map((s) => foldHomoglyphs(s));
out.glyphs = input.glyphs.map((g) => plain(detectHomoglyphs(g[0], g[1])));
out.puny = input.puny.map((s) => hostnameToUnicode(s));
out.secrets = input.secrets.map((s) => plain(detectSecret(s)));
out.blockedIp = input.blockedIp.map((s) => isBlockedIp(s));
out.privateHost = input.privateHost.map((s) => hostnameLooksPrivate(s));
out.safeUrl = input.safeUrl.map((s) => {
  const r = assertSafeHttpUrl(s);
  return r.ok ? { ok: true } : { ok: false, reason: r.reason };
});
out.publicAddrs = input.publicAddrs.map((a) => plain(assertPublicAddresses(a)));
out.lev = input.lev.map((p) => levenshtein(p[0], p[1]));
out.demos = [].map((d) => ({ id: d.id, url: d.url, grade: analyzeUrl(d.url).grade }));
process.stdout.write(JSON.stringify(out));
