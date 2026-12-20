// Renders the REAL popup (popup.html/js/css from chrome_build) in headless Chrome with a tiny
// chrome.* stub that answers popup messages using the real lib/checker.js logic and bundled data.
// Output: source_popup_previews/popup_full_{scam,safe,notlisted}.png at 2x device scale.
import fs from "node:fs";
import path from "node:path";
import { spawnSync } from "node:child_process";
import { fileURLToPath, pathToFileURL } from "node:url";

const KIT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const EXT = path.join(KIT, "chrome_build");
const OUT = path.join(KIT, "source_popup_previews");
const C = await import(pathToFileURL(path.join(EXT, "lib/checker.js")).href);
const db = await C.loadDatabase((p) => pathToFileURL(path.join(EXT, p)).href, async (u) => {
  const buf = fs.readFileSync(fileURLToPath(u));
  return { arrayBuffer: async () => buf.buffer.slice(buf.byteOffset, buf.byteOffset + buf.byteLength), json: async () => JSON.parse(buf.toString("utf8")) };
});
const CASES = { scam: "https://0-chain.com/", safe: "https://costcocat.com/", notlisted: "https://example.com/" };
const tmp = fs.mkdtempSync("/tmp/ccat_popup_");
for (const [name, url] of Object.entries(CASES)) {
  const result = await C.checkTarget(url, db);
  console.log(name, url, JSON.stringify(result));
  let html = fs.readFileSync(path.join(EXT, "popup/popup.html"), "utf8");
  const stub = '<base href="' + pathToFileURL(path.join(EXT, "popup")).href + '/">\n<script>\n' +
    'window.chrome = { runtime: { lastError: null,\n' +
    '  getURL: (p) => ' + JSON.stringify(pathToFileURL(EXT).href + "/") + ' + p,\n' +
    '  sendMessage: (msg, cb) => setTimeout(() => cb(msg && msg.type === "checkActiveTab"\n' +
    '    ? { ok: true, result: ' + JSON.stringify(result) + ', tabUrl: ' + JSON.stringify(url) + ' }\n' +
    '    : { ok: false, error: "not used" }), 0) } };\n<\/script>';
  html = html.replace("<head>", "<head>" + stub);
  const f = path.join(tmp, name + ".html");
  fs.writeFileSync(f, html);
  const png = path.join(OUT, "popup_full_" + name + ".png");
  const r = spawnSync("google-chrome", ["--headless=new", "--no-sandbox", "--disable-gpu", "--hide-scrollbars",
    "--allow-file-access-from-files", "--force-device-scale-factor=2", "--window-size=340,640",
    "--virtual-time-budget=3000", "--screenshot=" + png, pathToFileURL(f).href], { encoding: "utf8" });
  if (!fs.existsSync(png)) { console.error(r.stderr); process.exit(1); }
}
