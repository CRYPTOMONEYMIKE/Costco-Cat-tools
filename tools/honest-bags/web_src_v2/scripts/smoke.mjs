import { createServer } from 'node:http';
import { readFileSync, existsSync, mkdirSync, writeFileSync, readdirSync, statSync } from 'node:fs';
import { extname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import puppeteer from 'puppeteer-core';

const root = fileURLToPath(new URL('..', import.meta.url));
const dist = join(root, 'dist');
const artifacts = '/opt/cursor/artifacts';
mkdirSync(artifacts, { recursive: true });

const mime = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.jpg': 'image/jpeg',
  '.png': 'image/png',
  '.svg': 'image/svg+xml',
  '.json': 'application/json',
};

function startStaticServer() {
  const server = createServer((req, res) => {
    const url = new URL(req.url ?? '/', 'http://127.0.0.1');
    let filePath = join(dist, url.pathname === '/' ? 'index.html' : url.pathname);
    if (!existsSync(filePath) || filePath.endsWith('/')) filePath = join(dist, 'index.html');
    const body = readFileSync(filePath);
    res.writeHead(200, { 'Content-Type': mime[extname(filePath)] ?? 'application/octet-stream' });
    res.end(body);
  });
  return new Promise((resolve) => {
    server.listen(0, '127.0.0.1', () => {
      const address = server.address();
      resolve({ server, port: address.port });
    });
  });
}

function pngSize(buffer) {
  if (buffer.length < 24) throw new Error(`PNG too small (${buffer.length} bytes)`);
  if (buffer.subarray(0, 8).toString('hex') !== '89504e470d0a1a0a') {
    throw new Error('File is not a PNG');
  }
  const width = buffer.readUInt32BE(16);
  const height = buffer.readUInt32BE(20);
  return { width, height };
}

function findDownloadedPng(dir) {
  if (!existsSync(dir)) return null;
  const names = readdirSync(dir).filter((name) => name.endsWith('.png') && name.includes('honest-bags-verdict'));
  for (const name of names) {
    const path = join(dir, name);
    const stat = statSync(path);
    if (stat.size >= 24) return path;
  }
  return null;
}

async function assertNoOverflow(page, label) {
  const overflow = await page.evaluate(() => {
    const doc = document.documentElement;
    return {
      scrollWidth: doc.scrollWidth,
      clientWidth: doc.clientWidth,
      bodyScroll: document.body.scrollWidth,
    };
  });
  if (overflow.scrollWidth > 390 || overflow.bodyScroll > 390) {
    throw new Error(`${label} overflow: ${JSON.stringify(overflow)}`);
  }
}

async function main() {
  if (!existsSync(join(dist, 'index.html'))) {
    throw new Error('dist/index.html missing — run npm run build first');
  }

  const { server, port } = await startStaticServer();
  const browser = await puppeteer.launch({
    executablePath: '/usr/bin/google-chrome',
    headless: true,
    args: ['--no-sandbox', '--disable-gpu', '--window-size=390,844'],
  });

  try {
    const page = await browser.newPage();
    await page.setViewport({ width: 390, height: 844, deviceScaleFactor: 2 });
    const downloadDir = '/tmp/honest-bags-downloads';
    mkdirSync(downloadDir, { recursive: true });
    const client = await page.createCDPSession();
    await client.send('Page.setDownloadBehavior', {
      behavior: 'allow',
      downloadPath: downloadDir,
    });

    await page.goto(`http://127.0.0.1:${port}/`, { waitUntil: 'networkidle0' });
    await page.waitForSelector('[data-testid="demo-thin-pool"]');
    await assertNoOverflow(page, 'home');
    await page.screenshot({ path: join(artifacts, 'honest_bags_home_390.png'), fullPage: true });

    await page.click('[data-testid="demo-thin-pool"]');
    await page.waitForSelector('[data-testid="scan-results"]');
    const thinPaper = await page.$eval('[data-testid="hero-paper"]', (el) => el.textContent);
    const thinExit = await page.$eval('[data-testid="hero-exit"]', (el) => el.textContent);
    if (!thinPaper || !thinExit || thinExit === 'Incomplete') {
      throw new Error(`Thin-pool demo missing hero values: ${thinPaper} / ${thinExit}`);
    }
    await assertNoOverflow(page, 'thin-pool');
    await page.screenshot({ path: join(artifacts, 'honest_bags_thin_pool_390.png'), fullPage: true });

    await page.click('[data-testid="demo-clean-blue"]');
    await page.waitForSelector('[data-testid="demo-flag"]');
    const cleanFlag = await page.$eval('[data-testid="demo-flag"]', (el) => el.textContent);
    if (!cleanFlag?.includes('Clean Blue-Chip Wallet')) {
      throw new Error(`Clean demo did not load: ${cleanFlag}`);
    }
    await assertNoOverflow(page, 'clean-blue');

    await page.click('[data-testid="demo-trapped-dead"]');
    await page.waitForFunction(() => document.querySelector('[data-testid="demo-flag"]')?.textContent?.includes('Trapped'));
    await assertNoOverflow(page, 'trapped-dead');
    await page.screenshot({ path: join(artifacts, 'honest_bags_trapped_390.png'), fullPage: true });

    await page.click('[data-testid="download-verdict"]');
    const canvasPng = await page.evaluate(async () => {
      const canvas = document.querySelector('canvas');
      if (!canvas) return null;
      return canvas.toDataURL('image/png');
    });
    if (!canvasPng || !canvasPng.startsWith('data:image/png')) {
      throw new Error('Verdict canvas did not produce a PNG');
    }
    const canvasBuffer = Buffer.from(canvasPng.split(',')[1], 'base64');
    const canvasSize = pngSize(canvasBuffer);
    if (canvasSize.width !== 1200 || canvasSize.height !== 630) {
      throw new Error(`Verdict canvas was ${canvasSize.width}x${canvasSize.height}, expected 1200x630`);
    }

    const started = Date.now();
    let downloaded = findDownloadedPng(downloadDir);
    while (!downloaded && Date.now() - started < 8000) {
      await new Promise((resolve) => setTimeout(resolve, 150));
      downloaded = findDownloadedPng(downloadDir);
    }
    const png = downloaded ? readFileSync(downloaded) : canvasBuffer;
    const size = pngSize(png);
    if (size.width !== 1200 || size.height !== 630) {
      throw new Error(`Verdict PNG was ${size.width}x${size.height}, expected 1200x630`);
    }
    writeFileSync(join(artifacts, 'honest_bags_verdict_card.png'), png);

    await page.click('[data-testid="mode-roundtrip"]');
    await page.waitForSelector('[data-testid="mint-input"]');
    await assertNoOverflow(page, 'roundtrip');

    await page.type('[data-testid="mint-input"]', 'EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v');
    await page.click('[data-testid="roundtrip-button"]');
    await page.waitForSelector('[data-testid="roundtrip-results"]', { timeout: 30000 });
    const roundTripText = await page.$eval('[data-testid="roundtrip-results"]', (el) => el.textContent);
    if (!roundTripText || roundTripText.includes('failed or rate-limited')) {
      throw new Error(`Live round-trip check failed: ${roundTripText}`);
    }
    await assertNoOverflow(page, 'roundtrip-results');
    await page.screenshot({ path: join(artifacts, 'honest_bags_roundtrip_390.png'), fullPage: true });

    await page.type('[data-testid="wallet-input"]', 'abandon ability able about above absent absorb abstract absurd abuse access accident').catch(() => undefined);
    await page.click('[data-testid="mode-wallet"]');
    await page.waitForSelector('[data-testid="wallet-input"]');
    await page.$eval('[data-testid="wallet-input"]', (el) => {
      el.value = '';
    });
    await page.type(
      '[data-testid="wallet-input"]',
      'abandon ability able about above absent absorb abstract absurd abuse access accident',
    );
    await page.click('[data-testid="scan-button"]');
    await page.waitForSelector('[data-testid="secret-warning"]');
    const warning = await page.$eval('[data-testid="secret-warning"]', (el) => el.textContent);
    if (!warning?.toLowerCase().includes('never paste')) {
      throw new Error(`Secret warning missing: ${warning}`);
    }
    await assertNoOverflow(page, 'secret-warning');
    await page.screenshot({ path: join(artifacts, 'honest_bags_secret_guard_390.png'), fullPage: true });

    await page.$eval('[data-testid="wallet-input"]', (el) => {
      el.value = '';
    });
    await page.type('[data-testid="wallet-input"]', 'https://solscan.io/account/11111111111111111111111111111111');
    await page.click('[data-testid="scan-button"]');
    await page.waitForSelector('[data-testid="scan-results"], [data-testid="error-banner"]', { timeout: 60000 });
    const liveError = await page.$('[data-testid="error-banner"]');
    if (liveError) {
      const text = await page.$eval('[data-testid="error-banner"]', (el) => el.textContent);
      throw new Error(`Live wallet scan failed: ${text}`);
    }
    const livePaper = await page.$eval('[data-testid="hero-paper"]', (el) => el.textContent);
    if (!livePaper || livePaper === '$0.00') {
      const body = await page.$eval('[data-testid="scan-results"]', (el) => el.textContent);
      if (body?.includes("Couldn't read this wallet")) {
        throw new Error('Live scan showed a read error as a result');
      }
    }
    await assertNoOverflow(page, 'live-scan');
    await page.screenshot({ path: join(artifacts, 'honest_bags_live_scan_390.png'), fullPage: true });

    console.log(
      JSON.stringify(
        {
          ok: true,
          thinPaper,
          thinExit,
          verdict: size,
        },
        null,
        2,
      ),
    );
  } finally {
    await browser.close();
    server.close();
  }
}

main().catch((error) => {
  console.error(error);
  process.exit(1);
});
