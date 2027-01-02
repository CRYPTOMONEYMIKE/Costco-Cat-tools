import { createServer } from "node:http";
import { mkdir, readdir, readFile, rm, stat } from "node:fs/promises";
import { extname, join } from "node:path";
import { fileURLToPath } from "node:url";
import puppeteer from "puppeteer-core";

const root = join(fileURLToPath(new URL(".", import.meta.url)), "..", "dist");
const downloadDir = "/tmp/nonce-guard-downloads";
const artifactDir = "/opt/cursor/artifacts";
const mime = {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".svg": "image/svg+xml",
  ".jpg": "image/jpeg",
  ".png": "image/png",
  ".json": "application/json",
};

function startStatic() {
  const server = createServer(async (req, res) => {
    try {
      const url = new URL(req.url || "/", "http://127.0.0.1");
      const path = url.pathname === "/" ? "/index.html" : url.pathname;
      const file = join(root, path);
      const body = await readFile(file);
      res.writeHead(200, { "content-type": mime[extname(file)] || "application/octet-stream" });
      res.end(body);
    } catch {
      res.writeHead(404);
      res.end("not found");
    }
  });
  return new Promise((resolve) => {
    server.listen(0, "127.0.0.1", () => {
      const address = server.address();
      resolve({ server, port: address.port });
    });
  });
}

function assert(condition, message) {
  if (!condition) throw new Error(message);
}

async function noOverflow(page, label) {
  const overflow = await page.evaluate(() => {
    const doc = document.documentElement;
    return {
      scrollWidth: doc.scrollWidth,
      clientWidth: doc.clientWidth,
      bodyScroll: document.body.scrollWidth,
    };
  });
  assert(
    overflow.scrollWidth <= overflow.clientWidth + 1 &&
      overflow.bodyScroll <= overflow.clientWidth + 1,
    `${label} horizontal overflow at 390px: ${JSON.stringify(overflow)}`,
  );
  return overflow;
}

async function waitForDownload(timeoutMs = 8000) {
  const start = Date.now();
  while (Date.now() - start < timeoutMs) {
    const files = (await readdir(downloadDir)).filter((name) => name.endsWith(".png"));
    if (files.length > 0) {
      const file = join(downloadDir, files[0]);
      const info = await stat(file);
      if (info.size > 1000) return { file, size: info.size };
    }
    await new Promise((resolve) => setTimeout(resolve, 150));
  }
  throw new Error("Verdict Card PNG download did not appear");
}

await rm(downloadDir, { recursive: true, force: true });
await mkdir(downloadDir, { recursive: true });
await mkdir(artifactDir, { recursive: true });

const { server, port } = await startStatic();
const browser = await puppeteer.launch({
  executablePath: "/usr/bin/google-chrome",
  headless: true,
  args: ["--no-sandbox", "--disable-gpu"],
});

try {
  const page = await browser.newPage();
  await page.setViewport({ width: 390, height: 844, deviceScaleFactor: 2 });
  const client = await page.createCDPSession();
  await client.send("Page.setDownloadBehavior", {
    behavior: "allow",
    downloadPath: downloadDir,
  });

  await page.goto(`http://127.0.0.1:${port}/`, { waitUntil: "networkidle0" });
  const overflowHome = await noOverflow(page, "home");
  await page.screenshot({ path: join(artifactDir, "nonce_guard_home_390.png"), fullPage: true });

  await page.click("button::-p-text(Clean Normal Wallet)");
  await page.waitForSelector(".verdict-safe");
  let text = await page.evaluate(() => document.body.innerText);
  assert(text.includes("Safe: no takeover"), "clean demo missing Safe verdict");
  assert(text.includes("Offline demo"), "clean demo missing offline label");
  await noOverflow(page, "clean demo");
  await page.screenshot({ path: join(artifactDir, "nonce_guard_demo_clean_390.png"), fullPage: true });

  await page.click("button::-p-text(Wallet-Takeover Victim)");
  await page.waitForSelector(".verdict-bad");
  text = await page.evaluate(() => document.body.innerText);
  assert(text.includes("WALLET COMPROMISED / OWNER REASSIGNED"), "takeover demo missing compromised verdict");
  assert(text.includes("Never send SOL"), "takeover demo missing emergency language");
  await noOverflow(page, "takeover demo");
  await page.screenshot({ path: join(artifactDir, "nonce_guard_demo_takeover_390.png"), fullPage: true });

  await page.click("button::-p-text(Suspicious Durable-Nonce Activity)");
  await page.waitForSelector(".verdict-warn");
  text = await page.evaluate(() => document.body.innerText);
  assert(text.includes("Caution: durable nonce activity found"), "nonce demo missing Caution verdict");
  assert(
    text.includes("Nonce activity found in recent history (last 35 transactions)"),
    "nonce demo missing honest scope label",
  );
  assert(text.includes("External third party"), "nonce demo missing external authority flag");
  await noOverflow(page, "nonce demo");
  await page.screenshot({ path: join(artifactDir, "nonce_guard_demo_nonce_390.png"), fullPage: true });

  await page.click("#wallet-input", { clickCount: 3 });
  await page.type(
    "#wallet-input",
    "abandon ability able about above absent absorb abstract absurd abuse access accident",
  );
  await page.click("button::-p-text(Check wallet)");
  await page.waitForSelector("[data-testid='guard-warning']");
  const warning = await page.$eval("[data-testid='guard-warning']", (el) => el.textContent || "");
  assert(warning.toLowerCase().includes("seed phrase"), "Secret Guard warning missing");
  const blocked = await page.evaluate(() => document.body.innerText.includes("Couldn't read this wallet"));
  assert(!blocked, "seed phrase should be blocked before any RPC error");
  await noOverflow(page, "secret guard");
  await page.screenshot({ path: join(artifactDir, "nonce_guard_secret_guard_390.png"), fullPage: true });

  await page.click("button::-p-text(Clean Normal Wallet)");
  await page.waitForSelector(".verdict-safe");
  await page.click("button::-p-text(Download Verdict Card PNG)");
  const downloaded = await waitForDownload();
  const pngHeader = await readFile(downloaded.file);
  assert(pngHeader[0] === 0x89 && pngHeader[1] === 0x50, "downloaded file is not a PNG");
  const canvasInfo = await page.evaluate(() => {
    const canvas = document.querySelector("canvas");
    if (!(canvas instanceof HTMLCanvasElement)) return null;
    return { width: canvas.width, height: canvas.height };
  });
  assert(canvasInfo && canvasInfo.width === 1200 && canvasInfo.height === 630, "verdict card canvas is not 1200x630");

  // Live read-only check against a public funded wallet.
  await page.click("#wallet-input", { clickCount: 3 });
  await page.keyboard.press("Backspace");
  await page.type("#wallet-input", "9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM");
  await page.click("button::-p-text(Check wallet)");
  await page.waitForFunction(
    () => {
      const body = document.body.innerText;
      return (
        body.includes("Verdict") ||
        body.includes("Couldn't read this wallet right now, try again")
      );
    },
    { timeout: 120000 },
  );
  const liveText = await page.evaluate(() => document.body.innerText);
  const liveFailed = liveText.includes("Couldn't read this wallet right now, try again");
  assert(!liveFailed, "live wallet scan failed");
  assert(
    liveText.includes("Check 1 — Wallet account owner"),
    "live scan missing owner check",
  );
  assert(
    liveText.includes("Nonce activity found in recent history (last 35 transactions)"),
    "live scan missing honest nonce scope label",
  );
  assert(
    !liveText.includes("Offline demo"),
    "live scan should not be labeled as an offline demo",
  );
  await noOverflow(page, "live scan");
  await page.screenshot({ path: join(artifactDir, "nonce_guard_live_scan_390.png"), fullPage: true });

  console.log(
    "SMOKE_OK",
    JSON.stringify({
      overflowHome,
      download: downloaded,
      liveFailed,
    }),
  );
} finally {
  await browser.close();
  server.close();
}
