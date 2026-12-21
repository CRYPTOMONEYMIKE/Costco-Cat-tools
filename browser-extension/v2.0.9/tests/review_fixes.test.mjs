// Regression tests for the Dec 21, 2026 code review:
// 1. Protocol-relative script URLs and <base href> must not bypass Hijack Guard.
// 2. updateTabBadge must keep a red SCAM badge while Hijack Guard status is HIJACK_SUSPECTED.
// 3. Popup must show an amber Warning for Hijack Guard status WARN, not green Clean.
import { describe, test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath, pathToFileURL } from "node:url";
import { ROOT, read } from "./helpers.mjs";
import { evaluateFrontendSnapshot, HIJACK_STATUS } from "../lib/frontend_hijack.js";

const manifest = JSON.parse(read("data/frontend_manifest.json").toString("utf8"));

function scriptSrcForSnapshotFromSource() {
  const src = read("content/firewall_overlay.js").toString("utf8");
  const m = src.match(/function scriptSrcForSnapshot\(rawAttr, resolvedSrc\) \{[\s\S]*?\n  \}/);
  assert.ok(m, "firewall_overlay.js must define scriptSrcForSnapshot");
  return vm.runInNewContext(`(${m[0]})`);
}

test("protocol-relative and base-href script URLs are not dropped before the origin check", () => {
  const scriptSrcForSnapshot = scriptSrcForSnapshotFromSource();
  // data:/blob:/javascript: stay raw even when the resolved .src is empty
  assert.equal(scriptSrcForSnapshot("data:text/javascript,alert(1)", ""), "data:text/javascript,alert(1)");
  assert.equal(scriptSrcForSnapshot("blob:https://jup.ag/uuid", ""), "blob:https://jup.ag/uuid");
  assert.equal(scriptSrcForSnapshot("javascript:alert(1)", ""), "javascript:alert(1)");
  // protocol-relative and <base href> rewrites use the browser-resolved URL
  assert.equal(scriptSrcForSnapshot("//evil.com/a.js", "https://evil.com/a.js"), "https://evil.com/a.js");
  assert.equal(scriptSrcForSnapshot("/app.js", "https://evil.com/app.js"), "https://evil.com/app.js");
  assert.equal(scriptSrcForSnapshot("", ""), "");
});

test("protocol-relative external scripts are HIJACK_SUSPECTED, same-site ones stay CLEAN", () => {
  const evil = evaluateFrontendSnapshot({
    hostname: "jup.ag",
    scripts: [{ src: "//evil.com/inject.js" }],
  }, manifest);
  assert.equal(evil.status, HIJACK_STATUS.HIJACK_SUSPECTED);
  assert.equal(evil.findings[0].kind, "UNEXPECTED_SCRIPT_ORIGIN");
  assert.equal(evil.findings[0].host, "evil.com");

  const based = evaluateFrontendSnapshot({
    hostname: "jup.ag",
    scripts: [{ src: "https://evil.com/app.js" }],
  }, manifest);
  assert.equal(based.status, HIJACK_STATUS.HIJACK_SUSPECTED);
  assert.equal(based.findings.some((f) => f.kind === "UNEXPECTED_SCRIPT_ORIGIN"), true);

  const sameSite = evaluateFrontendSnapshot({
    hostname: "jup.ag",
    scripts: [{ src: "//static.jup.ag/chunk.js" }, { src: "/assets/main.js" }],
  }, manifest);
  assert.equal(sameSite.status, HIJACK_STATUS.CLEAN, JSON.stringify(sameSite.findings));

  const dataUrl = evaluateFrontendSnapshot({
    hostname: "jup.ag",
    scripts: [{ src: "data:text/javascript,alert(1)" }],
  }, manifest);
  assert.equal(dataUrl.status, HIJACK_STATUS.HIJACK_SUSPECTED);
  assert.equal(dataUrl.findings[0].kind, "SUSPICIOUS_SCRIPT_PROTOCOL");
});

function makeEl() {
  const el = {
    textContent: "",
    className: "",
    value: "",
    checked: true,
    disabled: false,
    style: {},
    children: [],
    firstChild: null,
    append(...nodes) { this.children.push(...nodes); },
    appendChild(n) { this.children.push(n); this.firstChild = this.children[0]; return n; },
    removeChild(n) {
      this.children = this.children.filter((c) => c !== n);
      this.firstChild = this.children[0] || null;
      return n;
    },
    addEventListener() {},
    setAttribute() {},
    getAttribute() { return null; },
  };
  el.classList = {
    add(c) { el.className = `${el.className} ${c}`.trim(); },
    remove(c) { el.className = el.className.split(/\s+/).filter((x) => x && x !== c).join(" "); },
    contains(c) { return el.className.split(/\s+/).includes(c); },
    toggle(c, force) {
      const has = this.contains(c);
      const on = force === undefined ? !has : Boolean(force);
      if (on) this.add(c); else this.remove(c);
      return on;
    },
  };
  return el;
}

function installPopupDom(hijack) {
  const els = new Map();
  globalThis.document = {
    getElementById(id) {
      if (!els.has(id)) els.set(id, makeEl());
      return els.get(id);
    },
    createElement() { return makeEl(); },
    createTextNode(text) { return { nodeType: 3, textContent: String(text) }; },
  };
  globalThis.chrome = {
    runtime: {
      lastError: null,
      getURL: (p) => (p ? pathToFileURL(path.join(ROOT, p)).href : "chrome-extension://ccat-test/"),
      sendMessage(msg, cb) {
        if (msg && msg.type === "checkActiveTab") {
          cb({
            ok: true,
            result: { verdict: "SAFE", host: "jup.ag", reason: "Allowlisted." },
            hijack,
          });
          return;
        }
        cb({ ok: true, firewallEnabled: true, blockedCount: 0, threat: null });
      },
    },
  };
  return els;
}

async function importShim(rel) {
  const src = fs.readFileSync(path.join(ROOT, rel), "utf8");
  const rewritten = src.replace(/from\s+["'](\.[^"']+)["']/g, (_m, spec) => {
    const abs = path.resolve(ROOT, path.dirname(rel), spec);
    return `from ${JSON.stringify(pathToFileURL(abs).href)}`;
  });
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "ccat-shim-"));
  const out = path.join(dir, path.basename(rel));
  fs.writeFileSync(out, `const chrome = globalThis.chrome;\nconst document = globalThis.document;\n${rewritten}`);
  return import(pathToFileURL(out).href);
}

describe("popup and badge regressions", { concurrency: false }, () => {
test("popup shows amber Warning for Hijack Guard WARN and does not call it Clean", async () => {
  const els = installPopupDom({ watched: true, status: "WARN", siteName: "Jupiter" });
  await importShim("popup/popup.js");
  await new Promise((r) => setTimeout(r, 20));
  const hs = els.get("hijack-status");
  assert.ok(hs, "hijack-status element");
  assert.match(hs.textContent, /Warning/);
  assert.equal(hs.textContent.includes("Clean"), false);
  assert.equal(hs.style.color, "#b7791f");
  assert.equal(hs.className.includes("hidden"), false);
});

test("popup still shows red for HIJACK_SUSPECTED and green Clean otherwise", async () => {
  const red = installPopupDom({ watched: true, status: "HIJACK_SUSPECTED", siteName: "Jupiter" });
  await importShim("popup/popup.js");
  await new Promise((r) => setTimeout(r, 20));
  assert.match(red.get("hijack-status").textContent, /Hijack Alert/);
  assert.equal(red.get("hijack-status").style.color, "#d93025");

  const clean = installPopupDom({ watched: true, status: "CLEAN", siteName: "Jupiter" });
  await importShim("popup/popup.js");
  await new Promise((r) => setTimeout(r, 20));
  assert.match(clean.get("hijack-status").textContent, /Clean/);
  assert.equal(clean.get("hijack-status").style.color, "#1e8e3e");
});

function fileResponse(fp) {
  const buf = fs.readFileSync(fp);
  return {
    ok: true,
    status: 200,
    json: async () => JSON.parse(buf.toString("utf8")),
    arrayBuffer: async () => {
      const u8 = new Uint8Array(buf.byteLength);
      u8.set(buf);
      return u8.buffer;
    },
  };
}

test("updateTabBadge keeps SCAM while Hijack Guard is HIJACK_SUSPECTED", async () => {
  const badges = [];
  const listeners = { updated: [], activated: [], focus: [], messages: [] };
  const active = { id: 7, url: "https://costcocat.com/" };
  globalThis.fetch = async (url) => {
    const u = String(url);
    if (u.startsWith("file:")) return fileResponse(fileURLToPath(u));
    throw new Error("unexpected network fetch " + u);
  };
  globalThis.chrome = {
    runtime: {
      id: "ccat-test",
      getURL: (p) => (p ? pathToFileURL(path.join(ROOT, p)).href : "chrome-extension://ccat-test/"),
      onInstalled: { addListener() {} },
      onStartup: { addListener() {} },
      onMessage: { addListener(fn) { listeners.messages.push(fn); } },
    },
    action: {
      async setBadgeText(o) { badges.push({ tabId: o.tabId, text: o.text }); },
      async setBadgeBackgroundColor() {},
      async setBadgeTextColor() {},
    },
    tabs: {
      onActivated: { addListener(fn) { listeners.activated.push(fn); } },
      onUpdated: { addListener(fn) { listeners.updated.push(fn); } },
      onRemoved: { addListener() {} },
      async get(id) { return { ...active, id }; },
      async query() { return [{ ...active }]; },
    },
    windows: {
      WINDOW_ID_NONE: -1,
      onFocusChanged: { addListener(fn) { listeners.focus.push(fn); } },
    },
    alarms: { onAlarm: { addListener() {} }, create() {} },
    storage: { local: { async get() { return {}; }, async set() {} } },
  };

  const sw = await importShim("background/service_worker.js");

  function send(msg, sender) {
    return new Promise((resolve) => {
      const ret = listeners.messages[0](msg, sender, resolve);
      if (ret !== true) resolve(undefined);
    });
  }
  function hitsFor(tabId) {
    return badges.filter((b) => b.tabId === tabId);
  }
  async function untilNext(tabId, text, prevCount) {
    for (let i = 0; i < 80; i++) {
      const hits = hitsFor(tabId);
      if (hits.length > prevCount) {
        assert.equal(hits[hits.length - 1].text, text);
        return;
      }
      await new Promise((r) => setTimeout(r, 15));
    }
    assert.fail("timed out waiting for badge " + text + " after " + prevCount + " writes, last=" + (hitsFor(tabId).at(-1) || {}).text);
  }

  const safe = await sw.updateTabBadge(7, "https://costcocat.com/");
  assert.equal(safe.verdict, "SAFE");
  assert.equal(hitsFor(7).at(-1).text, "SAFE");

  const hijack = await send(
    { type: "checkFrontendHijack", snapshot: { hostname: "jup.ag", scripts: [{ src: "//evil.com/inject.js" }] } },
    { id: "ccat-test", tab: { id: 7 }, frameId: 0, url: "https://jup.ag/" },
  );
  assert.equal(hijack.ok, true);
  assert.equal(hijack.result.status, "HIJACK_SUSPECTED");
  assert.equal(hitsFor(7).at(-1).text, "SCAM");

  const kept = await sw.updateTabBadge(7, "https://costcocat.com/");
  assert.equal(kept.verdict, "SCAM");
  assert.match(kept.reason, /hijacked front-end/i);
  assert.equal(hitsFor(7).at(-1).text, "SCAM");

  let n = hitsFor(7).length;
  listeners.updated[0](7, { status: "complete" }, { id: 7, url: "https://costcocat.com/" });
  await untilNext(7, "SCAM", n);

  n = hitsFor(7).length;
  listeners.activated[0]({ tabId: 7 });
  await untilNext(7, "SCAM", n);

  n = hitsFor(7).length;
  listeners.focus[0](1);
  await untilNext(7, "SCAM", n);

  const popup = await send(
    { type: "checkActiveTab" },
    { id: "ccat-test", url: "chrome-extension://ccat-test/popup/popup.html" },
  );
  assert.equal(popup.ok, true);
  assert.equal(popup.result.verdict, "SCAM");
  assert.equal(popup.hijack.status, "HIJACK_SUSPECTED");

  n = hitsFor(7).length;
  listeners.updated[0](7, { url: "https://costcocat.com/" }, { id: 7, url: "https://costcocat.com/" });
  await untilNext(7, "SAFE", n);
  const afterNav = await sw.updateTabBadge(7, "https://costcocat.com/");
  assert.equal(afterNav.verdict, "SAFE");
});
});
