import { createServer } from "node:http";
import { readFileSync, existsSync, mkdirSync, readdirSync, rmSync, statSync } from "node:fs";
import { extname, join } from "node:path";
import puppeteer from "puppeteer-core";

const root = new URL("../dist", import.meta.url).pathname;
const downloadDir = "/tmp/fee-trail-downloads";
rmSync(downloadDir, { recursive: true, force: true });
mkdirSync(downloadDir, { recursive: true });

const mime = {
  ".html": "text/html",
  ".js": "text/javascript",
  ".css": "text/css",
  ".jpg": "image/jpeg",
  ".png": "image/png",
  ".svg": "image/svg+xml",
};

const server = createServer((req, res) => {
  const url = new URL(req.url ?? "/", "http://127.0.0.1");
  let filePath = join(root, url.pathname === "/" ? "index.html" : url.pathname);
  if (!filePath.startsWith(root) || !existsSync(filePath) || statSync(filePath).isDirectory()) {
    filePath = join(root, "index.html");
  }
  res.writeHead(200, { "content-type": mime[extname(filePath)] ?? "application/octet-stream" });
  res.end(readFileSync(filePath));
});

await new Promise((resolve) => server.listen(4177, "127.0.0.1", resolve));

const browser = await puppeteer.launch({
  executablePath: "/usr/local/bin/google-chrome",
  headless: true,
  args: ["--no-sandbox", "--disable-gpu"],
});

const failures = [];
function check(name, ok, detail = "") {
  if (!ok) failures.push(`${name}${detail ? `: ${detail}` : ""}`);
  console.log(`${ok ? "PASS" : "FAIL"} ${name}${detail ? ` — ${detail}` : ""}`);
}

try {
  const page = await browser.newPage();
  await page.setViewport({ width: 390, height: 844, deviceScaleFactor: 1 });
  const client = await page.createCDPSession();
  await client.send("Page.setDownloadBehavior", {
    behavior: "allow",
    downloadPath: downloadDir,
  });

  await page.goto("http://127.0.0.1:4177/", { waitUntil: "networkidle0" });

  const overflow = await page.evaluate(() => {
    const doc = document.documentElement;
    return {
      scrollWidth: doc.scrollWidth,
      clientWidth: doc.clientWidth,
      bodyScroll: document.body.scrollWidth,
    };
  });
  check(
    "390px layout has zero horizontal overflow",
    overflow.scrollWidth <= 390 && overflow.bodyScroll <= 390,
    JSON.stringify(overflow),
  );

  await page.click('[data-testid="demo-single"]');
  await page.waitForSelector('[data-testid="result-card"]');
  const single = await page.$eval('[data-testid="verdict-headline"]', (el) => el.textContent ?? "");
  const vault = await page.$eval('[data-testid="vault-balance"]', (el) => el.textContent ?? "");
  check("single-creator demo", single.includes("one wallet"), single);
  check("single-creator vault", vault.includes("1.284 SOL"), vault);

  await page.click('[data-testid="demo-sharing-open"]');
  await page.waitForSelector('[data-testid="admin-open"]');
  const openHeadline = await page.$eval('[data-testid="verdict-headline"]', (el) => el.textContent ?? "");
  const openWarn = await page.$eval('[data-testid="admin-open"]', (el) => el.textContent ?? "");
  const openText = await page.$eval('[data-testid="result-card"]', (el) => el.textContent ?? "");
  check("fee-sharing demo headline", openHeadline.includes("can still change"), openHeadline);
  check("fee-sharing amber warning", /still change/i.test(openWarn), openWarn);
  check("fee-sharing 60/40", openText.includes("60%") && openText.includes("40%"));

  await page.click('[data-testid="demo-sharing-locked"]');
  await page.waitForSelector('[data-testid="admin-locked"]');
  const locked = await page.$eval('[data-testid="admin-locked"]', (el) => el.textContent ?? "");
  check("locked split admin revoked", /revoked/i.test(locked) && /locked/i.test(locked), locked);

  const afterDemoOverflow = await page.evaluate(() => document.documentElement.scrollWidth);
  check("390px overflow after demos", afterDemoOverflow <= 390, String(afterDemoOverflow));

  await page.click('[data-testid="coin-input"]', { clickCount: 3 });
  await page.type(
    '[data-testid="coin-input"]',
    "abandon ability able about above absent absorb abstract absurd abuse access accident",
  );
  await page.waitForSelector('[data-testid="secret-warning"]');
  const secret = await page.$eval('[data-testid="secret-warning"]', (el) => el.textContent ?? "");
  const secretColor = await page.$eval('[data-testid="secret-warning"]', (el) => getComputedStyle(el).borderColor);
  check("secret guard warning", /secret key or seed phrase/i.test(secret), secret);
  check("secret guard is visibly warned", secretColor.length > 0, secretColor);

  await page.click('[data-testid="demo-single"]');
  await page.waitForSelector('[data-testid="download-card"]');
  const before = new Set(readdirSync(downloadDir));
  await page.click('[data-testid="download-card"]');
  const started = Date.now();
  let downloaded = null;
  while (Date.now() - started < 8000) {
    const files = readdirSync(downloadDir).filter((name) => name.endsWith(".png") && !before.has(name));
    if (files[0]) {
      downloaded = join(downloadDir, files[0]);
      break;
    }
    await new Promise((resolve) => setTimeout(resolve, 150));
  }
  check("verdict card PNG downloaded", Boolean(downloaded), downloaded ?? "no file");
  if (downloaded) {
    const bytes = readFileSync(downloaded);
    const isPng = bytes[0] === 0x89 && bytes[1] === 0x50 && bytes[2] === 0x4e && bytes[3] === 0x47;
    const width = bytes.readUInt32BE(16);
    const height = bytes.readUInt32BE(20);
    check("verdict card is PNG 1200x630", isPng && width === 1200 && height === 630, `${width}x${height}`);
  }
} finally {
  await browser.close();
  server.close();
}

if (failures.length) {
  console.error(failures.join("\n"));
  process.exit(1);
}
console.log("smoke ok");
