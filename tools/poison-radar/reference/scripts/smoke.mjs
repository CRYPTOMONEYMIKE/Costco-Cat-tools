import { chromium } from "playwright";
import { mkdirSync } from "node:fs";
import { resolve } from "node:path";

const base = process.env.SMOKE_URL || "http://127.0.0.1:3000";
const outDir = process.env.SMOKE_OUT || "/opt/cursor/artifacts";
mkdirSync(outDir, { recursive: true });

const browser = await chromium.launch({
  executablePath: "/usr/bin/google-chrome",
  headless: true,
  args: ["--no-sandbox", "--disable-gpu"],
});

const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
page.setDefaultTimeout(20_000);

await page.goto(base, { waitUntil: "networkidle" });
await page.getByRole("heading", { name: "Poison Radar" }).waitFor();
await page.getByText("100% Read-Only • Never Connects Your Wallet", { exact: true }).waitFor();

await page.getByRole("button", { name: "Poisoned Active Wallet" }).click();
await page.getByText("HIGH RISK").waitFor();
await page.getByText(/Found 3 spoofed lookalike addresses/i).waitFor();
await page.screenshot({ path: resolve(outDir, "poisoned_demo_desktop.png"), fullPage: true });

await page.getByRole("button", { name: "Dust-Spammed Wallet" }).click();
await page.getByText("CAUTION").waitFor();

await page.getByRole("button", { name: "Clean Wallet" }).click();
await page.getByText("CLEAN", { exact: true }).waitFor();

await page.getByRole("button", { name: "Try a Solana spoof example" }).click();
await page.getByText("SPOOF ALERT — MATCHING ENDS, DIFFERENT MIDDLE!").waitFor();

await page.locator("#expected-input").fill("0x742d35Cc6634C0532925a3b844Bc9e7595f0bEb0");
await page.locator("#pasted-input").fill("0x742d35Cc6634C0532925a3b844Bc9e7595f0bEb0");
await page.getByText("EXACT MATCH — SAFE TO SEND").waitFor();

const seed =
  "abandon ability able about above absent absorb abstract absurd abuse access accident";
await page.locator("#wallet-input").fill(seed);
const walletValue = await page.locator("#wallet-input").inputValue();
if (walletValue !== "") {
  throw new Error("Secret seed phrase was not cleared from the wallet input");
}
await page.getByText(/looks like a secret/i).waitFor();

await page.getByRole("button", { name: "Poisoned Active Wallet" }).click();
const downloadPromise = page.waitForEvent("download");
await page.getByRole("button", { name: "Download verdict PNG" }).click();
const download = await downloadPromise;
const pngPath = resolve(outDir, "poison_radar_verdict.png");
await download.saveAs(pngPath);

const mobile = await browser.newPage({ viewport: { width: 390, height: 844 } });
await mobile.goto(base, { waitUntil: "networkidle" });
await mobile.getByRole("button", { name: "Poisoned Active Wallet" }).click();
await mobile.getByText("HIGH RISK").waitFor();
const overflow = await mobile.evaluate(() => {
  return document.documentElement.scrollWidth > document.documentElement.clientWidth + 1;
});
if (overflow) {
  throw new Error("Mobile layout overflows horizontally at 390px");
}
await mobile.screenshot({ path: resolve(outDir, "poisoned_demo_mobile_390.png"), fullPage: true });

await browser.close();
console.log("smoke ok", { pngPath });
