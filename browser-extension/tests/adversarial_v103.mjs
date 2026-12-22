// v1.0.3 adversarial suite: Phase 11A lookalike upgrade + Kepler #2 polish. Verdicts + Python/JS parity.
// Usage: node tests/adversarial_v103.mjs <extracted package dir>
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { pathToFileURL } from "node:url";

const dir = process.argv[2];
const C = await import(pathToFileURL(path.join(dir, "lib/checker.js")).href);
const db = {
  phishing: C.makeIndex(fs.readFileSync(path.join(dir, "data/phishing_hashes.bin"))),
  paths: C.makeIndex(fs.readFileSync(path.join(dir, "data/path_hashes.bin"))),
  rules: JSON.parse(fs.readFileSync(path.join(dir, "data/rules.json"))),
};
let pass = 0, fail = 0;
const fails = [];
const ok = (name, cond, detail = "") => { if (cond) pass++; else { fail++; fails.push(name + (detail ? "  [" + detail + "]" : "")); } };
const verdict = async (s) => (await C.checkTarget(s, db)).verdict;
const u = (s) => JSON.parse('"' + s + '"');
const puny = (label) => new URL("http://" + label).hostname;

const flaggedRaw = [
  "pumps.fan", "pumpp.fun", "pump-fun.io", "pumpfun-claim.com", "hyper1iquid.xyz", "phant0m.app",
  "metamask-verify.com", "phantom-wallet-verify.com",
  "https://pumps.fan/claim", "PUMPS.FAN", "www.pumps.fan", "pumps.fan.", "pump.fan", "puump.fun", "pumps.fun",
  "pumpfun.com", "pumpdotfun.com", "pump-fun-claim.com", "pumpclaim.com", "pumpfun.xyz", "pumpfun.evil.com",
  "pump.fun.evil.com", "pumpfun-airdrop.xyz", "hyperliquid-airdrop.xyz", "hyperlquid.xyz", "hyperliquid.xyz.evil.com",
  "phantom-login.com", "phantomwallet.com", "jup-ag.xyz", "jupag.io", "solflare-wallet.com", "ledger-live-restore.com",
  "coinbase-login.com", "metamask.io.evil.com", "costcocat-airdrop.com", "costcocats.com", "unisvvap.org",
  "binance-verify.com", "opensea-claim.io", "metmask.com", "metacask.com", "opensea.ru",
  "pumps.vercel.app", "pumpp.github.io", "phantom-wallet.netlify.app", "hyper1iquid.web.app",
  "p\\u03c5mps.fan", "ph\\u0430ntom-verify.com", "\\u0440hantom.app", "s\\u03bflflare.com", "p\\u03c5mp.fun",
  "\\uff50\\uff55\\uff4d\\uff50\\uff53\\u3002fan",
];
const flagged = flaggedRaw.map(u);
for (const lab of ["p\\u03c5mp", "p\\u03c5mps", "ph\\u0430ntom"]) {
  const l = u(lab);
  flagged.push(puny(l) + (lab.includes("mps") ? ".fan" : lab.startsWith("ph") ? ".app" : ".fun"));
}
const safe = ["pump.fun", "app.hyperliquid.xyz", "hyperliquid.xyz", "phantom.app", "phantom.com", "jup.ag", "costcocat.com",
  "metamask.io", "solflare.com", "ledger.com", "google.com"];
const benign = ["pumpkin.com", "waterpump.org", "phantomjs.org", "jupiter.com", "example.com", "tenor.com", "orca-sound.org",
  "bitdrift.io", "tremorhub.com", "pumpkins.net", "heatpump.org", "driftwood.com"];
const shared = ["script.google.com", "https://script.google.com/macros/s/abc/exec", "colab.research.google.com",
  "https://colab.research.google.com/drive/xyz", "sites.google.com", "docs.google.com", "drive.google.com"];

let falseSafe = 0;
for (const s of flagged) {
  const v = await verdict(s);
  if (v === "SAFE") falseSafe++;
  ok("flagged " + s, v === "WARN" || v === "SCAM", v);
}
for (const s of safe) { const v = await verdict(s); ok("safe " + s, v === "SAFE", v); }
for (const s of benign) { const v = await verdict(s); ok("benign not flagged " + s, v === "NOT_LISTED" || v === "SCAM", v); }
for (const s of shared) { const v = await verdict(s); ok("shared host NOT_LISTED " + s, v === "NOT_LISTED", v); }

ok("rules: script.google.com shared", db.rules.sharedHostingRoots.includes("script.google.com"));
ok("rules: colab.research.google.com shared", db.rules.sharedHostingRoots.includes("colab.research.google.com"));
ok("manifest version 1.0.3", JSON.parse(fs.readFileSync(path.join(dir, "manifest.json"))).version === "1.0.3");
ok("skeleton hyper1iquid == hyperliquid", C.skeletonV2("hyper1iquid") === C.skeletonV2("hyperliquid"));
ok("skeleton metarnask == metamask", C.skeletonV2("metarnask") === C.skeletonV2("metamask"));
ok("skeleton unisvvap == uniswap", C.skeletonV2("unisvvap") === C.skeletonV2("uniswap"));

// Python / JS parity
const PY = "/workspace/costco_cat_tools/phase11a_lookalike";
if (fs.existsSync(path.join(PY, "lookalike_v2.py"))) {
  const all = [...flagged, ...safe, ...benign, ...shared, "pumpp.fun.", "WWW.PUMPP.FUN", "pump.fun/board"];
  const code = "import sys,json\nsys.path.insert(0, sys.argv[1])\nimport lookalike_v2 as L\nout={}\nfor s in json.load(sys.stdin):\n r=L.lookalike_v2(s)\n out[s]=None if (not r or r.get('bad')) else [r['level'], bool(r.get('benign'))]\nprint(json.dumps(out))";
  const py = JSON.parse(execFileSync("python3", ["-c", code, PY], { input: JSON.stringify(all), env: { ...process.env, PYTHONDONTWRITEBYTECODE: "1" } }).toString());
  const mism = [];
  for (const s of all) {
    const p = C.parseTarget(s);
    if (!p || !p.host || !py[s]) continue;
    const j = C.lookalikeV2(p.host, db.rules);
    const jl = j.official ? "official" : j.lookalike ? "high" : "none";
    if (py[s][0] !== jl) mism.push(s + " py=" + py[s][0] + " js=" + jl);
  }
  ok("parity Python vs JS on " + all.length + " inputs", mism.length === 0, mism.slice(0, 8).join(" | "));
}
ok("zero false SAFE", falseSafe === 0, String(falseSafe));
for (const f of fails) console.log("FAIL " + f);
console.log("ADVERSARIAL v1.0.3 " + path.basename(dir) + ": " + pass + "/" + (pass + fail) + " passed; false SAFE = " + falseSafe);
process.exit(fail ? 1 : 0);
