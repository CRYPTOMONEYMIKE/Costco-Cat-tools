// Firefox-specific replacement for the one Chrome-only manifest assertion
// ("background is a module service worker..."), which expects Chrome's service_worker key.
// Run from an extracted Firefox package with this file copied into tests/.
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { ROOT, read } from "./helpers.mjs";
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
