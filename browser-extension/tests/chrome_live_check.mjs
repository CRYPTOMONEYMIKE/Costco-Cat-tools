// Loads the extracted Chrome store package as an unpacked extension in real Chrome (Playwright)
// and opens the popup page. NOTE: headless Chrome does not apply the "tabs" permission to other
// tabs, so the popup's "This tab" shows the popup's own chrome-extension:// URL (Not checked).
// Verdict logic is covered by the 45 unit tests and tests/background_harness.mjs.
import { chromium } from "/workspace/costco_cat_tools/store_kit_tools/node_modules/playwright/index.mjs";
import fs from "node:fs";
const dir = process.argv[2];
const ctx = await chromium.launchPersistentContext(fs.mkdtempSync("/tmp/pwchrome_"), {
  headless: false, executablePath: "/usr/bin/google-chrome",
  args: ["--disable-features=DisableLoadExtensionCommandLineSwitch", `--disable-extensions-except=${dir}`, `--load-extension=${dir}`, ],
});
let [sw] = ctx.serviceWorkers();
if (!sw) sw = await ctx.waitForEvent("serviceworker", { timeout: 15000 });
const id = new URL(sw.url()).host;
const page = await ctx.newPage();
const errors = [];
page.on("pageerror", (e) => errors.push(String(e)));
page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
await page.goto(`chrome-extension://${id}/popup/popup.html`);
await page.waitForTimeout(1500);
const out = { extensionId: id, title: await page.title(), dbInfo: await page.textContent("#db-info"), current: await page.textContent("#current-badge"), errors };
// manual check box uses the real background
await page.fill("#manual-input", "0-chain.com");
await page.click("button[type=submit]");
await page.waitForTimeout(800);
out.manualScam = await page.textContent("#manual-badge");
await page.fill("#manual-input", "example.com");
await page.click("button[type=submit]");
await page.waitForTimeout(800);
out.manualNotListed = await page.textContent("#manual-badge");
console.log(JSON.stringify(out));
await ctx.close();
