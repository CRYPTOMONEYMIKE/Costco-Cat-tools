import fs from "node:fs";
const port = 9361;
const ver = await (await fetch("http://127.0.0.1:" + port + "/json/version")).json();
const ws = new WebSocket(ver.webSocketDebuggerUrl);
await new Promise((r) => ws.addEventListener("open", r));
let id = 0; const pending = new Map(); const events = [];
ws.addEventListener("message", (m) => { const d = JSON.parse(m.data); if (d.id && pending.has(d.id)) { pending.get(d.id)(d); pending.delete(d.id); } else events.push(d); });
const send = (method, params = {}, sessionId) => new Promise((r) => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params, sessionId })); setTimeout(() => { if (pending.has(i)) { pending.delete(i); r({ error: "timeout " + method }); } }, 15000); });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const extDir = process.argv[2]; const tag = process.argv[3] || "src";
const loaded = await send("Extensions.loadUnpacked", { path: extDir });
const extId = loaded.result && loaded.result.id;
console.log("loadUnpacked:", JSON.stringify(loaded.result || loaded.error));
await sleep(1500);
const attach = async (t) => (await send("Target.attachToTarget", { targetId: t, flatten: true })).result.sessionId;
async function evaluate(s, expr) { const r = await send("Runtime.evaluate", { expression: expr, awaitPromise: true, returnByValue: true }, s); return r.result && r.result.result ? r.result.result.value ?? r.result.result.description : JSON.stringify(r); }
let targets = (await send("Target.getTargets")).result.targetInfos;
const sw = targets.find((t) => t.type === "service_worker" && t.url.includes(extId));
if (!sw) { console.log("NO SERVICE WORKER"); process.exit(1); }
const sws = await attach(sw.targetId);
await send("Runtime.enable", {}, sws);
const t = await send("Target.createTarget", { url: "about:blank" });
const tabTarget = t.result.targetId;
const ps = await attach(tabTarget);
async function go(url) {
  await send("Target.activateTarget", { targetId: tabTarget });
  await send("Page.navigate", { url }, ps);
  await sleep(5000);
  await send("Target.activateTarget", { targetId: tabTarget });
  await sleep(800);
}
async function badge() {
  return evaluate(sws, "(async () => { const [tab] = await chrome.tabs.query({active:true,lastFocusedWindow:true}); const text = await chrome.action.getBadgeText({tabId: tab.id}); const col = await chrome.action.getBadgeBackgroundColor({tabId: tab.id}); return JSON.stringify({tabUrl: tab.url, badge: text, color: '#' + col.slice(0,3).map(c=>c.toString(16).padStart(2,'0')).join('')}); })()");
}
async function popupShot(name) {
  await send("Target.activateTarget", { targetId: tabTarget });
  const pp = await send("Target.createTarget", { url: "chrome-extension://" + extId + "/popup/popup.html", background: true });
  await sleep(2500);
  const pps = await attach(pp.result.targetId);
  const info = await evaluate(pps, "JSON.stringify({domain: document.getElementById('current-domain').textContent, badge: document.getElementById('current-badge').textContent, cls: document.getElementById('current-badge').className, card: document.getElementById('current').className, bg: getComputedStyle(document.getElementById('current-badge')).backgroundColor, reason: document.getElementById('current-reason').textContent})");
  const sh = await send("Page.captureScreenshot", { format: "png" }, pps);
  if (sh.result) fs.writeFileSync("/tmp/sk_live_popup_" + tag + "_" + name + ".png", Buffer.from(sh.result.data, "base64"));
  let manual = "";
  if (name === "notlisted") {
    manual = await evaluate(pps, "(async () => { const out = {}; for (const v of ['costcocat-airdrop.com', '0-chain.com', 'google.com']) { document.getElementById('manual-input').value = v; document.getElementById('manual-form').requestSubmit(); await new Promise(r=>setTimeout(r,1200)); out[v] = document.getElementById('manual-badge').textContent + ' [' + document.getElementById('manual-badge').className + ']'; } return JSON.stringify(out); })()");
  }
  await send("Target.closeTarget", { targetId: pp.result.targetId });
  return info + (manual ? " manual:" + manual : "");
}
const cases = [["https://example.com/", "notlisted"], ["https://www.amazon.com/", null], ["https://vercel.app/", null], ["http://0-chain.com/", "scam"], ["https://login.0-chain.com/", null], ["https://costcocat.com/", "safe"], ["https://www.google.com/", null], ["https://costcocat-airdrop.com/", "warn"], ["chrome://version/", "na"]];
for (const [u, name] of cases) {
  await go(u);
  const b = await badge();
  console.log(u.padEnd(32), b);
  if (name) console.log("   popup:", await popupShot(name));
}
console.log("manual via SW checker:", await evaluate(sws, "(async () => { const m = await import(chrome.runtime.getURL('lib/checker.js')); const db = await m.loadDatabase((p)=>chrome.runtime.getURL(p)); const out = {}; for (const s of ['example.com', 'costcocat.com', 'phantom.app', 'vercel.app', '0-chain.com.', 'sites.google.com/99cryptowallet.com/exoduswalletextension', 'costcocat-airdrop.com']) { const r = await m.checkTarget(s, db); out[s] = r.verdict; } return JSON.stringify(out); })()"));
const errs = events.filter((e) => e.method === "Runtime.exceptionThrown");
console.log("exceptions:", JSON.stringify(errs).slice(0, 1500));
ws.close(); process.exit(0);
