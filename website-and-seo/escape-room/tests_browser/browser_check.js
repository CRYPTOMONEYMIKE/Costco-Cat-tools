// Headless Chrome walkthrough of the Escape Room (Playwright). Usage: node tests_browser/browser_check.js [baseUrl]
const { chromium } = require('/usr/local/lib/pnpm/5/.pnpm/playwright-core@1.59.1/node_modules/playwright-core');
const fs = require('fs'), path = require('path');
const BASE = process.argv[2] || 'http://localhost:8765/';
const OUT = path.join(__dirname, '..', 'samples');
(async () => {
  const browser = await chromium.launch({ executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox'] });
  const results = []; const errors = []; const external = [];
  const ok = (name, cond, info) => { results.push({ name, pass: !!cond, info: info || '' }); };
  async function run(viewport, tag, picks) {
    const ctx = await browser.newContext({ viewport, acceptDownloads: true, deviceScaleFactor: 1 });
    const page = await ctx.newPage();
    page.on('pageerror', e => errors.push(tag + ': ' + e.message));
    page.on('console', m => { if (m.type() === 'error') errors.push(tag + ' console: ' + m.text()); });
    page.on('request', r => { if (!r.url().startsWith(BASE) && !r.url().startsWith('blob:') && !r.url().startsWith('data:')) external.push(r.url()); });
    await page.goto(BASE + 'index.html');
    if (tag === 'mobile') await page.screenshot({ path: path.join(OUT, 'screenshot_mobile_start.png'), fullPage: true });
    await page.click('#start-btn');
    let score = 0;
    for (let i = 0; i < 6; i++) {
      const rooms = await page.evaluate(() => window.CCATEscapeRoom.ROOMS);
      const room = rooms[i];
      const title = await page.textContent('#room-title');
      ok(tag + ' room ' + (i + 1) + ' shown', title.includes('Room ' + (i + 1)), title);
      const n = await page.$$eval('#choices .choice', b => b.length);
      ok(tag + ' room ' + (i + 1) + ' has 3 choices', n === 3, 'n=' + n);
      let pick = picks[i];
      if (pick === 'correct') pick = room.choices.findIndex(c => c.correct);
      else if (pick === 'wrong') pick = room.choices.findIndex(c => !c.correct);
      if (room.choices[pick].correct) score++;
      if (tag === 'mobile' && i === 0) await page.screenshot({ path: path.join(OUT, 'screenshot_mobile_room1.png'), fullPage: true });
      await page.click('#choices .choice[data-choice="' + pick + '"]');
      const fbVisible = await page.isVisible('#feedback');
      const plain = await page.textContent('#feedback .plain');
      const tech = await page.textContent('#feedback details.tech p');
      const summary = await page.textContent('#feedback details.tech summary');
      ok(tag + ' room ' + (i + 1) + ' feedback shown', fbVisible && plain.length > 40 && tech.length > 40 && /Deeper Technical Breakdown/.test(summary));
      const good = await page.$eval('#feedback', e => e.classList.contains('good'));
      ok(tag + ' room ' + (i + 1) + ' feedback matches correctness', good === room.choices[pick].correct);
      const before = await page.textContent('#score-num');
      await page.click('#choices .choice[data-choice="' + ((pick + 1) % 3) + '"]', { force: true }).catch(() => {});
      const after = await page.textContent('#score-num');
      ok(tag + ' room ' + (i + 1) + ' locked after answering', before === after);
      if (tag === 'mobile' && i === 3) {
        await page.click('#feedback details.tech summary');
        await page.screenshot({ path: path.join(OUT, 'screenshot_mobile_room4_feedback.png'), fullPage: true });
      }
      await page.click('#next-btn');
    }
    ok(tag + ' end screen shown', await page.isVisible('#screen-end'));
    const fs_ = await page.textContent('#final-score');
    ok(tag + ' final score ' + score + '/6', fs_.trim() === score + ' / 6', fs_);
    const recap = await page.$$eval('#recap li', l => l.length);
    ok(tag + ' recap lists 6 rooms', recap === 6);
    const tools = await page.$$eval('#tools-list code', l => l.map(x => x.textContent));
    ok(tag + ' CTA lists 7 tools', JSON.stringify(tools) === JSON.stringify(['/check','/dev','/twins','/link','/wallet','/bundle','/watch']), tools.join(' '));
    await page.fill('#cert-name', tag === 'mobile' ? '@MobileCat' : 'A Very Long Display Name Here');
    await page.click('#make-cert-btn');
    await page.waitForSelector('#cert-canvas:not([hidden])');
    await page.waitForTimeout(300);
    const dims = await page.$eval('#cert-canvas', c => [c.width, c.height]);
    ok(tag + ' canvas certificate 1200x1500', dims[0] === 1200 && dims[1] === 1500, dims.join('x'));
    const nonblank = await page.$eval('#cert-canvas', c => { const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; let o = 0; for (let k = 0; k < d.length; k += 400) if (d[k] > 150) o++; return o; });
    ok(tag + ' canvas certificate has drawn content', nonblank > 100, 'bright samples=' + nonblank);
    const [dl] = await Promise.all([page.waitForEvent('download'), page.click('#download-btn')]);
    const p = path.join(OUT, 'browser_certificate_' + tag + '.png');
    await dl.saveAs(p);
    ok(tag + ' PNG downloaded', fs.existsSync(p) && fs.statSync(p).size > 10000, dl.suggestedFilename() + ' ' + fs.statSync(p).size + ' bytes');
    if (tag === 'mobile') await page.screenshot({ path: path.join(OUT, 'screenshot_mobile_results.png'), fullPage: true });
    else await page.screenshot({ path: path.join(OUT, 'screenshot_desktop_results.png'), fullPage: true });
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
    ok(tag + ' no horizontal overflow', !overflow);
    await page.click('#again-btn');
    ok(tag + ' play again resets to room 1 and score 0', (await page.textContent('#room-title')).includes('Room 1') && (await page.textContent('#score-num')) === '0');
    await ctx.close();
  }
  await run({ width: 390, height: 844 }, 'mobile', ['correct', 'wrong', 'correct', 'correct', 'wrong', 'correct']);
  await run({ width: 1280, height: 900 }, 'desktop', ['correct', 'correct', 'correct', 'correct', 'correct', 'correct']);
  try {
    const ctx = await browser.newContext({ acceptDownloads: true });
    const page = await ctx.newPage();
    page.on('pageerror', e => errors.push('file: ' + e.message));
    await page.goto('file://' + path.join(__dirname, '..', 'index.html'));
    await page.click('#start-btn');
    for (let i = 0; i < 6; i++) { await page.click('#choices .choice[data-choice="0"]'); await page.click('#next-btn'); }
    await page.click('#make-cert-btn');
    await page.waitForSelector('#cert-canvas:not([hidden])');
    const [dl] = await Promise.all([page.waitForEvent('download', { timeout: 8000 }), page.click('#download-btn')]);
    const p = path.join(OUT, 'browser_certificate_file_url.png');
    await dl.saveAs(p);
    ok('file:// open: PNG downloaded', fs.statSync(p).size > 10000, fs.statSync(p).size + ' bytes');
    await ctx.close();
  } catch (e) { ok('file:// open: PNG downloaded', false, e.message.split('\n')[0]); }
  ok('no JavaScript errors', errors.length === 0, errors.join(' | '));
  ok('no external network requests', external.length === 0, external.join(' | '));
  await browser.close();
  const pass = results.filter(r => r.pass).length;
  for (const r of results) console.log((r.pass ? 'PASS ' : 'FAIL ') + r.name + (r.info ? '  [' + r.info + ']' : ''));
  console.log('BROWSER RESULT: ' + pass + '/' + results.length + ' passed');
  process.exit(pass === results.length ? 0 : 1);
})().catch(e => { console.error(e); process.exit(2); });
