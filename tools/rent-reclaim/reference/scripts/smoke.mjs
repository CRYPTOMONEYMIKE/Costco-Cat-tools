import { chromium } from "playwright";
import fs from "node:fs";
import path from "node:path";

const base = process.env.SMOKE_URL ?? "http://127.0.0.1:43123";
const outDir = process.env.SMOKE_OUT ?? "/tmp/rent-reclaim-smoke";
fs.mkdirSync(outDir, { recursive: true });

const browser = await chromium.launch({
  executablePath: "/usr/bin/google-chrome",
  args: ["--no-sandbox", "--disable-dev-shm-usage"],
});

const failures = [];
function check(name, ok, detail = "") {
  if (!ok) failures.push(`${name}${detail ? `: ${detail}` : ""}`);
  console.log(`${ok ? "PASS" : "FAIL"} ${name}${detail ? ` — ${detail}` : ""}`);
}

try {
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
  const pageErrors = [];
  page.on("pageerror", (error) => pageErrors.push(String(error)));
  const response = await page.goto(base, { waitUntil: "networkidle" });
  check("home status", response?.ok() ?? false, String(response?.status()));
  const csp = response?.headers()["content-security-policy"] ?? "";
  check("CSP header", csp.includes("frame-ancestors 'none'"), csp.slice(0, 80));
  check("nosniff", (response?.headers()["x-content-type-options"] ?? "") === "nosniff");
  check("frame options", (response?.headers()["x-frame-options"] ?? "") === "DENY");
  check("referrer policy", (response?.headers()["referrer-policy"] ?? "") === "no-referrer");

  const body = await page.locator("body").innerText();
  check("read-only badge", body.includes("100% Read-Only") && body.includes("Never Connects Your Wallet"));
  check("no wallet connect button", !/connect wallet/i.test(body));

  await page.getByRole("button", { name: "Active Memecoin Trader" }).click();
  await page.getByRole("status").filter({ hasText: "demo loaded" }).waitFor({ timeout: 15000 });
  const traderText = await page.locator("body").innerText();
  check("trader summary", /82 empty token accounts/.test(traderText) && /0\.1672 SOL/.test(traderText));
  check("trader pressed", (await page.getByRole("button", { name: "Active Memecoin Trader" }).getAttribute("aria-pressed")) === "true");
  await page.screenshot({ path: path.join(outDir, "desktop-trader.png"), fullPage: true });

  const downloadPromise = page.waitForEvent("download", { timeout: 10000 });
  await page.getByRole("button", { name: "Download verdict card PNG" }).click();
  const download = await downloadPromise;
  const pngPath = path.join(outDir, "verdict-card.png");
  await download.saveAs(pngPath);
  const png = fs.readFileSync(pngPath);
  check("png export", png.subarray(0, 8).equals(Buffer.from([137, 80, 78, 71, 13, 10, 26, 10])), `${png.length} bytes`);

  await page.getByRole("button", { name: "Clean Minimal Wallet" }).click();
  await page.getByText("0 empty token accounts").waitFor({ timeout: 10000 });
  check("clean demo", (await page.locator("body").innerText()).includes("Nothing to reclaim"));

  await page.getByRole("button", { name: "Frozen-Trap Wallet" }).click();
  await page.getByText("Frozen empty accounts").waitFor({ timeout: 10000 });
  const frozenText = await page.locator("body").innerText();
  check("frozen demo", /5/.test(frozenText) && /cannot be closed/i.test(frozenText));

  await page.locator("#wallet").fill("abandon ability able about above absent absorb abstract absurd abuse access accident");
  await page.getByRole("alert").filter({ hasText: "STOP" }).waitFor({ timeout: 5000 });
  check("secret cleared", (await page.locator("#wallet").inputValue()) === "");
  check("secret not echoed", !(await page.locator("body").innerText()).includes("abandon ability"));

  await page.getByRole("button", { name: "Try a fake example" }).click();
  await page.getByText("STOP. This link looks like a fake").waitFor({ timeout: 5000 });
  check("fake url stop", true);

  const proxy = await page.request.post(`${base}/api/rpc`, {
    data: { method: "sendTransaction", pubkey: "4ob5vsWSvoA8CVJX7V5TjZXT9HeHyTeBVTCgtnjVQQrS" },
  });
  check("proxy rejects sendTransaction", proxy.status() === 400);

  const proxyOk = await page.request.post(`${base}/api/rpc`, {
    data: {
      method: "getBalance",
      pubkey: "4ob5vsWSvoA8CVJX7V5TjZXT9HeHyTeBVTCgtnjVQQrS",
    },
  });
  const proxyJson = await proxyOk.json();
  check("proxy getBalance", proxyOk.ok() && typeof proxyJson?.result?.value === "number", JSON.stringify(proxyJson).slice(0, 120));

  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(base, { waitUntil: "networkidle" });
  await page.getByRole("button", { name: "Active Memecoin Trader" }).click();
  await page.getByText("82 empty token accounts").waitFor({ timeout: 15000 });
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth + 1);
  check("mobile no overflow", !overflow, `scrollWidth check`);
  await page.screenshot({ path: path.join(outDir, "mobile-trader.png"), fullPage: true });

  // Live read-only scan of a public address with token accounts.
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto(base, { waitUntil: "networkidle" });
  await page.locator("#wallet").fill("Vote111111111111111111111111111111111111111");
  await page.getByRole("button", { name: "Scan wallet" }).click();
  await page.getByRole("status").filter({ hasText: /Scan finished|could not finish/ }).waitFor({ timeout: 45000 });
  const liveStatus = await page.getByRole("status").innerText();
  check("live scan finished", liveStatus.includes("Scan finished"), liveStatus);
  await page.screenshot({ path: path.join(outDir, "desktop-live-scan.png"), fullPage: true });

  check("no page errors", pageErrors.length === 0, pageErrors.join(" | "));
} finally {
  await browser.close();
}

if (failures.length) {
  console.error(`\n${failures.length} smoke checks failed`);
  process.exit(1);
}
console.log("\nAll smoke checks passed");
