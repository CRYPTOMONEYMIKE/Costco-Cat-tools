// Loads a background script (Chrome module service worker OR Firefox classic bundle) with mocked
// extension APIs, simulates tab events, and prints the badge text/colour set for each URL as JSON.
// Usage: node background_harness.mjs <extension dir> <chrome|firefox>
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { pathToFileURL, fileURLToPath } from "node:url";

const [dir, mode] = process.argv.slice(2);
const manifest = JSON.parse(fs.readFileSync(path.join(dir, "manifest.json"), "utf8"));
const badges = {};
const listeners = { activated: [], updated: [], message: [], installed: [], startup: [], focus: [] };
const ev = (k) => ({ addListener: (f) => listeners[k].push(f) });
const URLS = {
  1: "https://0-chain.com/", 2: "https://costcocat.com/", 3: "https://example.com/",
  4: "https://www.amazon.com/", 5: "chrome://extensions/",
};
const promiseApi = {
  runtime: {
    getURL: (p) => pathToFileURL(path.join(dir, p)).href,
    onInstalled: ev("installed"), onStartup: ev("startup"), onMessage: ev("message"),
  },
  action: {
    setBadgeText: async ({ tabId, text }) => { badges[tabId] = { ...(badges[tabId] || {}), text }; },
    setBadgeBackgroundColor: async ({ tabId, color }) => { badges[tabId] = { ...(badges[tabId] || {}), color }; },
    setBadgeTextColor: async () => {},
  },
  tabs: {
    get: async (id) => ({ id, url: URLS[id] }),
    query: async () => [{ id: 2, url: URLS[2] }],
    onActivated: ev("activated"), onUpdated: ev("updated"),
  },
  windows: { WINDOW_ID_NONE: -1, onFocusChanged: ev("focus") },
};
// Firefox's `chrome` alias is callback-style: async methods return undefined unless a callback is given.
function callbackOnly(ns) {
  const out = {};
  for (const [k, v] of Object.entries(ns)) {
    if (typeof v === "function") out[k] = (...a) => { v(...a.filter((x) => typeof x !== "function")); return undefined; };
    else if (v && typeof v === "object" && typeof v.addListener !== "function") out[k] = callbackOnly(v);
    else out[k] = v;
  }
  return out;
}
const ctx = { console, fetch, URL, TextEncoder, TextDecoder, crypto: globalThis.crypto, setTimeout, clearTimeout, Promise };
if (mode === "firefox") {
  ctx.browser = promiseApi;
  ctx.chrome = callbackOnly(promiseApi);
  for (const k of ["onInstalled", "onStartup", "onMessage"]) ctx.chrome.runtime[k] = promiseApi.runtime[k];
  ctx.chrome.tabs.onActivated = promiseApi.tabs.onActivated; ctx.chrome.tabs.onUpdated = promiseApi.tabs.onUpdated;
  ctx.chrome.windows = promiseApi.windows;
} else {
  ctx.chrome = promiseApi;
}
ctx.crypto = globalThis.crypto;
ctx.globalThis = ctx;
ctx.Response = Response; ctx.DataView = DataView; ctx.ArrayBuffer = ArrayBuffer;
ctx.fetch = async (u) => { const f = u instanceof URL ? u : new URL(String(u)); if (f.protocol !== "file:") throw new Error("network blocked in harness: " + u); const b = fs.readFileSync(fileURLToPath(f)); return new Response(b); };
globalThis.fetch = ctx.fetch;
vm.createContext(ctx);
if (mode === "firefox") {
  const bg = manifest.background.scripts[0];
  vm.runInContext(fs.readFileSync(path.join(dir, bg), "utf8"), ctx, { filename: bg });
} else {
  await import(pathToFileURL(path.join(dir, manifest.background.service_worker)).href.replace("file://", "file://") + "?x=" + Math.random()).catch(async () => {});
}
// Chrome module path: run in this process with globals set (module imports need real ESM).
if (mode !== "firefox") {
  globalThis.chrome = promiseApi;
  await import(pathToFileURL(path.join(dir, manifest.background.service_worker)).href + "?r=" + Math.random());
}
const L = mode === "firefox" ? listeners : null;
const ls = mode === "firefox" ? listeners : globalThis.__never;
await new Promise((r) => setTimeout(r, 300));
const upd = listeners.updated;
for (const id of Object.keys(URLS).map(Number)) {
  for (const f of upd) f(id, { status: "complete", url: URLS[id] }, { id, url: URLS[id] });
}
for (const f of listeners.activated) f({ tabId: 3 });
await new Promise((r) => setTimeout(r, 800));
// popup message path
const msgResp = await new Promise((resolve) => {
  const ret = listeners.message[0]({ type: "checkInput", value: "costcocat.com" }, {}, resolve);
  if (ret !== true) resolve({ error: "message listener did not return true" });
});
console.log(JSON.stringify({ badges, msgResp, listenerCounts: Object.fromEntries(Object.entries(listeners).map(([k, v]) => [k, v.length])) }));
process.exit(0);
