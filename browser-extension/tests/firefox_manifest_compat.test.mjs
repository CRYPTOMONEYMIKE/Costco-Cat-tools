// Firefox-specific replacement for the one Chrome-only manifest assertion
// ("background is a module service worker..."), which expects Chrome's service_worker key.
// v1.1.0: standalone. Works in two layouts without any ./helpers.mjs import:
//   * inside the store kit:   node --test tests/firefox_manifest_compat.test.mjs   (uses ../firefox_build)
//   * copied into tests/ of an extracted Firefox package (uses the package root)
//   * or point at any package: FF_EXT_DIR=/path/to/dir node --test tests/firefox_manifest_compat.test.mjs
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
function findRoot() {
  if (process.env.FF_EXT_DIR) return path.resolve(process.env.FF_EXT_DIR);
  const parent = path.resolve(HERE, "..");
  if (fs.existsSync(path.join(parent, "manifest.json"))) return parent; // extracted package
  if (fs.existsSync(path.join(parent, "firefox_build", "manifest.json"))) return path.join(parent, "firefox_build"); // store kit
  throw new Error("Could not find a Firefox manifest.json; set FF_EXT_DIR");
}
const ROOT = findRoot();
const read = (rel) => fs.readFileSync(path.join(ROOT, rel));
const manifest = JSON.parse(read("manifest.json").toString("utf8"));

test("firefox background is a classic script, gecko settings present, popup and referenced files exist", () => {
  assert.deepEqual(manifest.background.scripts, ["background/firefox_background.js"]);
  assert.equal(manifest.background.service_worker, undefined, "service_worker key stops the background on Firefox 109-120");
  assert.ok(fs.existsSync(path.join(ROOT, manifest.background.scripts[0])));
  const src = read(manifest.background.scripts[0]).toString("utf8");
  assert.equal(/^\s*(import|export)\s/m.test(src), false, "classic script must not use import/export");
  assert.match(src, /globalThis\.chrome = browser/);
  assert.equal(manifest.browser_specific_settings.gecko.id, "safety-guard@costcocat.com");
  assert.equal(manifest.browser_specific_settings.gecko.strict_min_version, "109.0");
  assert.deepEqual(manifest.browser_specific_settings.gecko.data_collection_permissions, { required: ["none"] });
  assert.ok(fs.existsSync(path.join(ROOT, manifest.action.default_popup)));
  for (const size of ["16", "48", "128"]) {
    assert.ok(fs.existsSync(path.join(ROOT, manifest.icons[size])), "icon " + size);
    assert.ok(fs.existsSync(path.join(ROOT, manifest.action.default_icon[size])), "action icon " + size);
  }
  for (const f of ["popup/popup.js", "popup/popup.css", "lib/checker.js", "data/phishing_hashes.bin", "data/path_hashes.bin", "data/rules.json"]) {
    assert.ok(fs.existsSync(path.join(ROOT, f)), f);
  }
});

test("firefox v1.1.0: version 1.1.0, permissions exactly tabs + activeTab, Paste to Check files shipped", () => {
  assert.equal(manifest.manifest_version, 3);
  assert.equal(manifest.version, "1.1.0");
  assert.deepEqual([...manifest.permissions].sort(), ["activeTab", "tabs"]);
  for (const k of ["host_permissions", "optional_permissions", "optional_host_permissions", "content_scripts", "web_accessible_resources"]) {
    assert.equal(manifest[k], undefined, "manifest must not declare " + k);
  }
  for (const f of ["lib/paste_checker.js", "lib/bip39_words.js"]) assert.ok(fs.existsSync(path.join(ROOT, f)), f);
  assert.match(read("popup/popup.html").toString("utf8"), /id="paste-input"/);
});
