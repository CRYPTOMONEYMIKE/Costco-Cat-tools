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

test("manifest is Manifest V3 with required fields", () => {
  assert.equal(manifest.manifest_version, 3);
  assert.ok(manifest.name && manifest.version && manifest.description);
  assert.match(manifest.version, /^\d+(\.\d+){0,3}$/);
});

test("permissions are exactly tabs and activeTab", () => {
  assert.deepEqual([...manifest.permissions].sort(), ["activeTab", "tabs"]);
  for (const k of ["optional_permissions", "host_permissions", "optional_host_permissions", "content_scripts", "web_accessible_resources", "externally_connectable", "declarative_net_request", "content_security_policy"]) {
    assert.equal(manifest[k], undefined, "manifest must not declare " + k);
  }
});

test("no broad host access anywhere in the manifest", () => {
  const text = JSON.stringify(manifest);
  assert.equal(text.includes("<all_urls>"), false);
  assert.equal(/"\*:\/\/\*\//.test(text), false);
  assert.equal(text.includes("scripting"), false);
});

test("background is a module service worker and popup is declared; referenced files exist", () => {
  assert.equal(manifest.background.type, "module");
  assert.ok(fs.existsSync(path.join(ROOT, manifest.background.service_worker)));
  assert.ok(fs.existsSync(path.join(ROOT, manifest.action.default_popup)));
  for (const size of ["16", "48", "128"]) {
    assert.ok(fs.existsSync(path.join(ROOT, manifest.icons[size])), "icon " + size);
    assert.ok(fs.existsSync(path.join(ROOT, manifest.action.default_icon[size])), "action icon " + size);
  }
  for (const f of ["popup/popup.js", "popup/popup.css", "lib/checker.js", "data/phishing_hashes.bin", "data/path_hashes.bin", "data/rules.json"]) {
    assert.ok(fs.existsSync(path.join(ROOT, f)), f);
  }
});

test("popup references its own script and stylesheet, and uses no inline script", () => {
  const html = read("popup/popup.html").toString("utf8");
  assert.match(html, /<script type="module" src="popup\.js"><\/script>/);
  assert.match(html, /href="popup\.css"/);
  assert.equal(/<script(?![^>]*\ssrc=)/i.test(html), false, "inline script found");
  assert.equal(/\son[a-z]+\s*=/i.test(html), false, "inline event handler found");
});

test("popup shows the official $CCAT contract address and costcocat.com link", () => {
  const html = read("popup/popup.html").toString("utf8");
  assert.ok(html.includes("EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH"));
  assert.match(html, /href="https:\/\/costcocat\.com"/);
  assert.match(html, /id="manual-input"/);
  const rules = JSON.parse(read("data/rules.json").toString("utf8"));
  assert.equal(rules.metadata.officialCcatMint, "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH");
});

test("extension code contains no injection, wallet hook, or remote network calls", () => {
  const sep = path.sep;
  const codeFiles = walk(ROOT).filter((f) => /\.(js|html)$/.test(f) && !f.includes(sep + "tests" + sep) && !f.includes(sep + "scripts" + sep));
  assert.ok(codeFiles.length >= 4);
  const banned = [
    /chrome\.scripting/, /executeScript/, /insertCSS/, /content_scripts/,
    /window\.ethereum/, /signTransaction/, /signAllTransactions/,
    /\beval\s*\(/, /new Function\s*\(/, /XMLHttpRequest/, /WebSocket/, /importScripts\s*\(\s*["']https?:/,
    /document\.cookie/, /chrome\.cookies/, /chrome\.webRequest/, /chrome\.storage/,
  ];
  for (const f of codeFiles) {
    const src = fs.readFileSync(f, "utf8");
    for (const re of banned) assert.equal(re.test(src), false, path.relative(ROOT, f) + " matches " + re);
    // fetch is only allowed for bundled extension resources
    for (const m of src.matchAll(/fetch\w*\s*\(\s*([^,)]+)/g)) {
      assert.equal(/["'\x60]https?:/i.test(m[1]), false, path.relative(ROOT, f) + " fetches remote URL " + m[1]);
    }
  }
});

test("content/ directory (page injection) is absent or empty", () => {
  const c = path.join(ROOT, "content");
  if (fs.existsSync(c)) assert.equal(fs.readdirSync(c).length, 0);
});

test("background updates the badge on tab switch and navigation", () => {
  const src = read("background/service_worker.js").toString("utf8");
  assert.match(src, /chrome\.tabs\.onActivated/);
  assert.match(src, /chrome\.tabs\.onUpdated/);
  assert.match(src, /chrome\.action\.setBadgeText/);
  assert.match(src, /chrome\.action\.setBadgeBackgroundColor/);
});

test("popup labels NOT_LISTED as 'NOT LISTED' in a neutral style and never calls unknown sites SAFE", () => {
  const js = read("popup/popup.js").toString("utf8");
  const html = read("popup/popup.html").toString("utf8");
  const css = read("popup/popup.css").toString("utf8");
  assert.match(js, /NOT_LISTED:\s*"NOT LISTED"/);
  assert.match(css, /\.pill-not_listed\s*\{\s*background:\s*var\(--nl\)/);
  assert.match(css, /--nl:\s*#64748b/i);
  assert.equal(/SAFE<\/b>\s*=\s*not on the list/.test(html), false, "badge key still says SAFE = not on the list");
  assert.match(html, /NOT LISTED/);
});
