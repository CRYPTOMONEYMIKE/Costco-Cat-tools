// Installs the Firefox store package as a temporary add-on in real Firefox 132 (Playwright build)
// through Selenium/geckodriver, opens the popup page, and uses the popup's manual check box (which
// messages the real Firefox background script) to confirm the background bundle loads and answers.
import path from "node:path";
import { Builder } from "/workspace/costco_cat_tools/store_kit_tools/node_modules/selenium-webdriver/index.js";
import firefox from "/workspace/costco_cat_tools/store_kit_tools/node_modules/selenium-webdriver/firefox.js";
const xpi = path.resolve(process.argv[2]);
const opts = new firefox.Options().setBinary("/home/box/.cache/ms-playwright/firefox-1466/firefox/firefox").addArguments("-headless").setLoggingPrefs({ browser: "ALL" });
const driver = await new Builder().forBrowser("firefox").setFirefoxOptions(opts).build();
const out = {};
try {
  await driver.get("about:blank"); out.blank = await driver.getTitle();
  out.addonId = await driver.installWebExtension(xpi);
  await driver.get(`moz-extension://${out.addonId}/popup/popup.html`);
  await driver.sleep(2500);
  out.popupTitle = await driver.getTitle();
  out.dbInfo = await driver.findElement({ css: "#db-info" }).getText();
  out.manual = {};
  for (const v of ["0-chain.com", "costcocat.com", "example.com", "costcocat-airdrop.com"]) {
    const inp = await driver.findElement({ css: "#manual-input" });
    await inp.clear(); await inp.sendKeys(v);
    await driver.findElement({ css: "button[type=submit]" }).click();
    await driver.sleep(1500);
    out.manual[v] = await driver.findElement({ css: "#manual-badge" }).getText();
  }
} catch (e) { out.error = String(e && e.message || e); }
try { out.logs = (await driver.manage().logs().get("browser")).map(e => e.message).filter(m => /extension|addon|Costco/i.test(m)).slice(0, 15); } catch (e) { out.logErr = String(e); }
console.log(JSON.stringify(out, null, 1));
await driver.quit();
