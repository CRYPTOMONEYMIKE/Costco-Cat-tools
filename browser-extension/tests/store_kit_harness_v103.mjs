// Runs the background of an extracted store package (chrome|firefox) through the mocked-API harness
// logic for the v1.0.3 Phase 11A lookalike cases and prints badge text per URL.
// Usage: node store_kit_harness_v103.mjs <extension dir> <chrome|firefox>
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { pathToFileURL, fileURLToPath } from "node:url";
const [dir, mode] = process.argv.slice(2);
const manifest = JSON.parse(fs.readFileSync(path.join(dir, "manifest.json"), "utf8"));
const badges = {};
const L = { activated: [], updated: [], message: [] };
const ev = (k) => ({ addListener: (f) => (L[k] ||= []).push(f) });
const URLS = {
  1: "https://pumps.fan/",
  2: "https://pumpp.fun/",
  3: "https://hyper1iquid.xyz/",
  4: "https://phant0m.app/",
  5: "https://pump.fan/",
  6: "https://pumpdotfun.com/",
  7: "https://pumps.vercel.app/",
  8: "https://pump.fun/",
  9: "https://app.hyperliquid.xyz/",
  10: "https://phantom.app/",
  11: "https://jup.ag/",
  12: "https://pumpkin.com/",
  13: "https://waterpump.org/",
  14: "https://phantomjs.org/",
  15: "https://jupiter.com/",
  16: "https://script.google.com/macros/s/x",
  17: "https://colab.research.google.com/",
};
const api = {
  runtime: { getURL: (p) => pathToFileURL(path.join(dir, p)).href, onInstalled: ev("installed"), onStartup: ev("startup"), onMessage: ev("message") },
  action: {
    setBadgeText: async ({ tabId, text }) => { badges[tabId] = { ...(badges[tabId] || {}), text }; },
    setBadgeBackgroundColor: async ({ tabId, color }) => { badges[tabId] = { ...(badges[tabId] || {}), color }; },
    setBadgeTextColor: async () => {},
  },
  tabs: { get: async (id) => ({ id, url: URLS[id] }), query: async () => [], onActivated: ev("activated"), onUpdated: ev("updated") },
  windows: { WINDOW_ID_NONE: -1, onFocusChanged: ev("focus") },
};
const fileFetch = async (u) => { const f = u instanceof URL ? u : new URL(String(u)); if (f.protocol !== "file:") throw new Error("network blocked"); return new Response(fs.readFileSync(fileURLToPath(f))); };
if (mode === "firefox") {
  const ctx = { console, URL, TextEncoder, TextDecoder, crypto: globalThis.crypto, setTimeout, clearTimeout, Promise, Response, DataView, ArrayBuffer, fetch: fileFetch, browser: api };
  const cb = {};
  for (const ns of ["runtime", "action", "tabs", "windows"]) {
    cb[ns] = {};
    for (const [k, v] of Object.entries(api[ns])) cb[ns][k] = typeof v === "function" && !v.addListener ? (...a) => { v(...a); return undefined; } : v;
  }
  ctx.chrome = cb; ctx.globalThis = ctx;
  vm.createContext(ctx);
  const bg = manifest.background.scripts[0];
  vm.runInContext(fs.readFileSync(path.join(dir, bg), "utf8"), ctx, { filename: bg });
} else {
  globalThis.chrome = api; globalThis.fetch = fileFetch;
  await import(pathToFileURL(path.join(dir, manifest.background.service_worker)).href);
}
await new Promise((r) => setTimeout(r, 300));
for (const id of Object.keys(URLS).map(Number)) for (const f of L.updated) f(id, { status: "complete", url: URLS[id] }, { id, url: URLS[id] });
await new Promise((r) => setTimeout(r, 1200));
const out = {};
for (const [id, u] of Object.entries(URLS)) out[u] = badges[id] ? badges[id].text : null;
console.log(JSON.stringify(out));
process.exit(0);
