import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { ROOT, read } from "./helpers.mjs";

const manifest = JSON.parse(read("manifest.json").toString("utf8"));

function walk(dir, out = []) {
  for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
    const p = path.join(dir, e.name);
    if (e.isDirectory()) walk(p, out); else out.push(p);
  }
  return out;
}

test("manifest is Manifest V3 v2.0.9 with required fields and CWS compliance", () => {
  assert.equal(manifest.manifest_version, 3);
  assert.equal(manifest.version, "2.0.9");
  assert.ok(manifest.description.length <= 132, "CWS description limit is 132 chars, got " + manifest.description.length);
  assert.ok(Number(manifest.minimum_chrome_version) >= 137, "Ed25519 requires Chrome 137+");
  assert.ok(manifest.name && manifest.description);
});

test("permissions are strictly minimal MV3 permissions (tabs, activeTab, storage, alarms)", () => {
  assert.deepEqual([...manifest.permissions].sort(), ["activeTab", "alarms", "storage", "tabs"]);
  for (const k of ["optional_permissions", "optional_host_permissions", "web_accessible_resources", "externally_connectable", "declarative_net_request"]) {
    assert.equal(manifest[k], undefined, "manifest must not declare " + k);
  }
});

test("host_permissions are tightly scoped (no <all_urls>, no wildcard all hosts)", () => {
  assert.ok(Array.isArray(manifest.host_permissions));
  assert.deepEqual([...manifest.host_permissions].sort(), [
    "https://api.dexscreener.com/*",
    "https://api.rugcheck.xyz/*",
    "https://raw.githubusercontent.com/CRYPTOMONEYMIKE/Costco-Cat-tools/*",
  ]);
  const text = JSON.stringify(manifest);
  assert.equal(text.includes("<all_urls>"), false);
  assert.equal(text.includes("scripting"), false);
});

test("content_scripts declare MAIN-world presign_hook, ISOLATED firewall_overlay, and DexScreener/Pump.fun token_badge", () => {
  assert.ok(Array.isArray(manifest.content_scripts));
  assert.equal(manifest.content_scripts.length, 3);
  assert.equal(manifest.content_scripts[0].world, "ISOLATED");
  assert.equal(manifest.content_scripts[0].run_at, "document_start");
  assert.equal(manifest.content_scripts[0].all_frames, true);
  assert.deepEqual(manifest.content_scripts[0].js, ["content/firewall_overlay.js"]);
  assert.equal(manifest.content_scripts[1].world, "MAIN");
  assert.equal(manifest.content_scripts[1].run_at, "document_start");
  assert.equal(manifest.content_scripts[1].all_frames, true);
  assert.deepEqual(manifest.content_scripts[1].js, ["content/presign_hook.js"]);
  assert.equal(manifest.content_scripts[2].world, "ISOLATED");
  assert.deepEqual(manifest.content_scripts[2].js, ["content/token_badge.js"]);
  assert.ok(manifest.content_scripts[2].matches.some(m => m.includes("dexscreener.com")));
  assert.ok(manifest.content_scripts[2].matches.some(m => m.includes("pump.fun")));
});

test("all referenced runtime files and data assets exist", () => {
  assert.equal(manifest.background.type, "module");
  const required = [
    manifest.background.service_worker,
    manifest.action.default_popup,
    "popup/popup.js", "popup/popup.css",
    "lib/checker.js", "lib/paste_checker.js", "lib/bip39_words.js",
    "lib/presign_analyzer.js", "lib/frontend_hijack.js", "lib/threat_list.js", "lib/token_badge_analyzer.js",
    "content/presign_hook.js", "content/firewall_overlay.js", "content/token_badge.js",
    "data/phishing_hashes.bin", "data/path_hashes.bin", "data/rules.json",
    "data/frontend_manifest.json", "data/threat_list_fallback.json",
    "icons/icon16.png", "icons/icon48.png", "icons/icon128.png",
  ];
  for (const f of required) {
    assert.ok(fs.existsSync(path.join(ROOT, f)), "Missing file: " + f);
  }
});

test("popup uses no inline scripts or inline handlers and keeps official $CCAT CA", () => {
  const html = read("popup/popup.html").toString("utf8");
  assert.match(html, /<script type="module" src="popup\.js"><\/script>/);
  assert.equal(/<script(?![^>]*\ssrc=)/i.test(html), false, "inline script found");
  assert.equal(/\son[a-z]+\s*=/i.test(html), false, "inline event handler found");
  assert.ok(html.includes("EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH"));
  assert.match(html, /href="https:\/\/costcocat\.com"/);
});

test("extension code contains no eval, Function, cookies, innerHTML, or unsafe APIs", () => {
  const sep = path.sep;
  const codeFiles = walk(ROOT).filter((f) => /\.(js|html)$/.test(f) && !f.includes(sep + "tests" + sep) && !f.includes(sep + "scripts" + sep));
  assert.ok(codeFiles.length >= 10);
  const banned = [
    /chrome\.scripting/, /executeScript/, /insertCSS/,
    /\beval\s*\(/, /new Function\s*\(/, /XMLHttpRequest/, /WebSocket/,
    /document\.cookie/, /chrome\.cookies/, /chrome\.webRequest/,
    /\.innerHTML\s*=/, /outerHTML\s*=/, /insertAdjacentHTML/,
  ];
  for (const f of codeFiles) {
    const src = fs.readFileSync(f, "utf8");
    for (const re of banned) {
      if (f.endsWith("frontend_hijack.js") && String(re).includes("eval")) continue;
      assert.equal(re.test(src), false, path.relative(ROOT, f) + " matches banned pattern " + re);
    }
  }
});

test("popup still labels NOT_LISTED neutrally (v1.1.0 regression)", () => {
  const js = read("popup/popup.js").toString("utf8");
  const html = read("popup/popup.html").toString("utf8");
  const css = read("popup/popup.css").toString("utf8");
  assert.match(js, /NOT_LISTED:\s*"NOT LISTED"/);
  assert.match(css, /\.pill-not_listed\s*\{\s*background:\s*var\(--nl\)/);
  assert.match(html, /NOT LISTED/);
});
