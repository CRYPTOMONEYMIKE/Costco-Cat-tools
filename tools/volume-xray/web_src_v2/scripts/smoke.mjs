import { chromium } from "playwright-core";
import fs from "node:fs";
import path from "node:path";

const base = process.env.SMOKE_URL || "http://127.0.0.1:3000";
const outDir = process.env.SMOKE_OUT || "/tmp/volume-xray-smoke";
fs.mkdirSync(outDir, { recursive: true });

const browser = await chromium.launch({
  executablePath: process.env.CHROME_PATH || "/usr/bin/google-chrome",
  headless: true,
  args: ["--no-sandbox", "--disable-gpu"],
});

const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
const failures = [];

function check(name, ok, detail = "") {
  if (!ok) failures.push(`${name}${detail ? `: ${detail}` : ""}`);
  console.log(`${ok ? "PASS" : "FAIL"} ${name}${detail ? ` — ${detail}` : ""}`);
}

try {
  await page.goto(base, { waitUntil: "networkidle", timeout: 30000 });
  const title = await page.locator("h1").innerText();
  check("home heading", /Wash-Trade X-Ray/i.test(title), title);
  check("readonly badge", await page.getByText("100% Read-Only • No Wallet Needed").isVisible());
  check("no wallet connect", !(await page.getByText(/connect wallet/i).count()));

  await page.getByRole("button", { name: "Classic Volume-Bot Wash Loop" }).click();
  await page.getByRole("heading", { name: "LIKELY WASH-TRADED" }).waitFor({ timeout: 10000 });
  const washText = await page.locator(".plain").innerText();
  check("wash plain english", /of the last 300 trades/.test(washText), washText);
  check("wash kpis", await page.getByText("Ping-pong pairs", { exact: true }).isVisible());
  await page.screenshot({ path: path.join(outDir, "scenario_wash.png"), fullPage: true });

  await page.getByRole("button", { name: "Mixed Launch Hype" }).click();
  await page.getByRole("heading", { name: "MIXED / WATCH CLOSELY" }).waitFor({ timeout: 10000 });
  await page.screenshot({ path: path.join(outDir, "scenario_mixed.png"), fullPage: true });

  await page.getByRole("button", { name: "Healthy Organic Tape" }).click();
  await page.getByRole("heading", { name: "ORGANIC VOLUME", exact: true }).waitFor({ timeout: 10000 });
  await page.screenshot({ path: path.join(outDir, "scenario_organic.png"), fullPage: true });

  const downloadPromise = page.waitForEvent("download", { timeout: 10000 });
  await page.getByRole("button", { name: "Download verdict card PNG" }).click();
  const download = await downloadPromise;
  const pngPath = path.join(outDir, "verdict_card.png");
  await download.saveAs(pngPath);
  const stat = fs.statSync(pngPath);
  check("png export", stat.size > 5000, `${stat.size} bytes`);

  await page.getByRole("button", { name: "JUP · Jupiter" }).click();
  await page.getByText("Live scan · JUP").waitFor({ timeout: 25000 });
  const liveVerdict = await page.locator(".verdict h2").innerText();
  const livePlain = await page.locator(".plain").innerText();
  const wallets = await page.getByText("Unique wallets / trades").locator("xpath=..").innerText();
  const pool = await page.getByText("Top pool").locator("xpath=..").innerText();
  check("live jup scan rendered", /JUP/.test(await page.locator(".verdict .eyebrow").innerText()) && Boolean(liveVerdict), `${liveVerdict} | ${wallets} | ${pool} | ${livePlain.slice(0, 140)}`);
  check("live JUP scores ORGANIC", liveVerdict === "ORGANIC VOLUME", liveVerdict);
  check("live pool snapshot", await page.getByRole("heading", { name: "Pool snapshot" }).isVisible());
  check("live pool is not a scenario pool", !/Scenario/i.test(pool), pool);
  await page.screenshot({ path: path.join(outDir, "live_jup.png"), fullPage: true });

  await page.getByRole("button", { name: "BONK · Bonk" }).click();
  await page.getByText(/Live scan · Bonk/i).waitFor({ timeout: 25000 });
  const bonkVerdict = await page.locator(".verdict h2").innerText();
  check("live bonk scan rendered", Boolean(bonkVerdict), bonkVerdict);
  check("live BONK scores ORGANIC", bonkVerdict === "ORGANIC VOLUME", bonkVerdict);
  await page.screenshot({ path: path.join(outDir, "live_bonk.png"), fullPage: true });

  async function scanMint(mint, label) {
    await page.locator("#mint").fill(mint);
    await page.getByRole("button", { name: "X-Ray volume" }).click();
    await page.locator(".verdict .eyebrow").filter({ hasText: label }).waitFor({ timeout: 25000 });  // literal text match (no dynamic RegExp)
    return page.locator(".verdict h2").innerText();
  }

  const wifVerdict = await scanMint("EKpQGSJtjMFqKZ9KQanSqYXRcF8fBopzLHYxdM65zcjm", "WIF");
  check("live WIF scan rendered", Boolean(wifVerdict), wifVerdict);
  const usdcVerdict = await scanMint("EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v", "USDC");
  check("live USDC scan rendered", Boolean(usdcVerdict), usdcVerdict);

  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({ path: path.join(outDir, "mobile_jup.png"), fullPage: false });
  check("mobile layout still shows verdict", await page.locator(".verdict h2").isVisible());
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1);
  check("mobile has no horizontal overflow", overflow);

  await page.setViewportSize({ width: 1280, height: 900 });
  await page.locator("#mint").fill("not-a-real-mint");
  await page.getByRole("button", { name: "X-Ray volume" }).click();
  await page.locator("p.error[role='alert']").waitFor({ timeout: 5000 });
  check("invalid address clears stale verdict", (await page.locator(".verdict").count()) === 0);
} catch (err) {
  failures.push(err instanceof Error ? err.message : String(err));
  await page.screenshot({ path: path.join(outDir, "smoke_error.png"), fullPage: true }).catch(() => {});
} finally {
  await browser.close();
}

if (failures.length) {
  console.error("SMOKE FAILURES:");
  for (const failure of failures) console.error(" -", failure);
  process.exit(1);
}
console.log("SMOKE OK");
