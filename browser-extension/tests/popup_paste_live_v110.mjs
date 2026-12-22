// v1.1.0: loads an extracted Chrome store package in real Chrome over CDP (Chrome 157 ignores
// --load-extension, so the extension is loaded with Extensions.loadUnpacked), opens the popup page and
// drives the Paste to Check box. Also records the popup's network requests (must be chrome-extension:// only).
// Start Chrome first, e.g.:
//   xvfb-run -a google-chrome --user-data-dir=$(mktemp -d) --remote-debugging-port=9361 --enable-unsafe-extension-debugging about:blank &
// Usage: node tests/popup_paste_live_v110.mjs <extracted chrome package dir> [screenshot.png] [port=9361]
import fs from "node:fs";
const dir = process.argv[2];
const shot = process.argv[3];
const port = process.argv[4] || "9361";
const ver = await (await fetch("http://127.0.0.1:" + port + "/json/version")).json();
const ws = new WebSocket(ver.webSocketDebuggerUrl);
await new Promise((r) => ws.addEventListener("open", r));
let id = 0; const pending = new Map(); const events = [];
ws.addEventListener("message", (m) => { const d = JSON.parse(m.data); if (d.id && pending.has(d.id)) { pending.get(d.id)(d); pending.delete(d.id); } else events.push(d); });
const send = (method, params = {}, sessionId) => new Promise((r) => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params, sessionId })); setTimeout(() => { if (pending.has(i)) { pending.delete(i); r({ error: "timeout " + method }); } }, 15000); });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const loaded = await send("Extensions.loadUnpacked", { path: fs.realpathSync(dir) });
const extId = loaded.result && loaded.result.id;
if (!extId) { console.log("loadUnpacked failed", JSON.stringify(loaded)); process.exit(1); }
await sleep(1200);
const pp = await send("Target.createTarget", { url: "chrome-extension://" + extId + "/popup/popup.html" });
await sleep(2000);
const s = (await send("Target.attachToTarget", { targetId: pp.result.targetId, flatten: true })).result.sessionId;
await send("Runtime.enable", {}, s);
await send("Network.enable", {}, s);
const ev = async (expr) => { const r = await send("Runtime.evaluate", { expression: expr, awaitPromise: true, returnByValue: true }, s); return r.result && r.result.result ? r.result.result.value : undefined; };
let pass = 0, fail = 0;
const ok = (n, c, d = "") => { if (c) pass++; else { fail++; console.log("FAIL " + n + " " + d); } };
ok("paste box present", (await ev("!!document.getElementById('paste-input')")) === true);
const pad = (h) => h.padStart(64, "0");
const seed = "abandon ability able about above absent absorb abstract absurd abuse access accident";
const cases = [
  [seed, "STOP", ""],
  ["0x095ea7b3" + pad("1234567890123456789012345678901234567890") + "f".repeat(64), "SCAM", "UNLIMITED"],
  ["0xa22cb465" + pad("1234567890123456789012345678901234567890") + pad("1"), "SCAM", "setApprovalForAll"],
  ["0xAbCd12345678901234567890123456789012Ef01 vs 0xAbCd99999999999999999999999999999999Ef01", "SCAM", "poison"],
  ["https://zoom-meeting-update.com/", "WARN", "zoom"],
  ["hxxps://teams-meet-update[.]com/join", "WARN", "teams"],
  ["http://0x7f000001/", "WARN", "Disguised"],
  ["https://zoom.us/j/123", "SAFE", "Zoom"],
  ["https://calendly.com/someone", "SAFE", "Calendly"],
];
async function paste(input) {
  await ev("(() => { const t = document.getElementById('paste-input'); t.value = " + JSON.stringify(input) + "; document.getElementById('paste-check').click(); return true; })()");
  await sleep(900);
  return {
    badge: String(await ev("document.getElementById('paste-badge').textContent")).trim(),
    title: String(await ev("document.getElementById('paste-title').textContent")),
    text: String(await ev("document.getElementById('paste-result').textContent")),
    left: String(await ev("document.getElementById('paste-input').value")),
    html: String(await ev("document.documentElement.outerHTML")),
  };
}
for (const [input, want, needle] of cases) {
  const r = await paste(input);
  ok("paste " + JSON.stringify(input.slice(0, 40)) + " -> " + want, r.badge.startsWith(want), r.badge + " | " + r.text.slice(0, 160));
  if (needle) ok("  mentions " + needle, r.text.toLowerCase().includes(needle.toLowerCase()), r.text.slice(0, 200));
  if (want === "STOP") {
    ok("  secret cleared from the box", r.left === "");
    ok("  secret not echoed", !r.html.toLowerCase().includes("abandon"));
  }
  console.log("  " + JSON.stringify(input.slice(0, 40)) + " => " + r.badge + " | " + r.title);
}
if (shot) {
  await paste("https://zoom-meeting-update.com/");
  await ev("(() => { document.getElementById('paste-details-box').open = true; return true; })()");
  const sh = await send("Page.captureScreenshot", { format: "png", captureBeyondViewport: true }, s);
  if (sh.result) fs.writeFileSync(shot, Buffer.from(sh.result.data, "base64"));
}
const reqs = events.filter((e) => e.method === "Network.requestWillBeSent" && e.sessionId === s).map((e) => e.params.request.url);
const remote = reqs.filter((u) => !u.startsWith("chrome-extension://") && !u.startsWith("data:"));
ok("popup made no network requests outside the extension", remote.length === 0, remote.join(" "));
const errs = events.filter((e) => e.method === "Runtime.exceptionThrown" && e.sessionId === s);
ok("no popup exceptions", errs.length === 0, JSON.stringify(errs).slice(0, 300));
console.log("POPUP PASTE LIVE v1.1.0: " + pass + "/" + (pass + fail) + " passed; popup requests: " + JSON.stringify(reqs.map((u) => u.replace(extId, "<id>"))));
await send("Target.closeTarget", { targetId: pp.result.targetId });
ws.close();
process.exit(fail ? 1 : 0);
