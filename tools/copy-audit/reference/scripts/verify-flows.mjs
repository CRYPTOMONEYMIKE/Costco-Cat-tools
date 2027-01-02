import puppeteer from 'puppeteer-core'

const BASE = 'http://127.0.0.1:4173/'
const browser = await puppeteer.launch({
  executablePath: '/usr/local/bin/google-chrome',
  headless: true,
  args: ['--no-sandbox', '--disable-gpu'],
})

const failures = []
function check(name, ok, detail = '') {
  if (!ok) failures.push(`${name}${detail ? `: ${detail}` : ''}`)
  console.log(`${ok ? 'PASS' : 'FAIL'} ${name}${detail ? ` — ${detail}` : ''}`)
}

const page = await browser.newPage()
const consoleErrors = []
page.on('pageerror', (err) => consoleErrors.push(String(err)))
page.on('console', (msg) => {
  if (msg.type() === 'error') consoleErrors.push(msg.text())
})
await page.setViewport({ width: 390, height: 844 })
await page.goto(BASE, { waitUntil: 'networkidle0' })

async function clickPreset(label) {
  await page.evaluate((text) => {
    const btn = [...document.querySelectorAll('button.preset')].find((el) => (el.textContent || '').includes(text))
    btn?.click()
  }, label)
}

await clickPreset('Transfer Dumper')
await page.waitForFunction(() => (document.querySelector('#verdict-heading')?.textContent || '').toLowerCase().includes('never bought'))
const dumpVerdict = await page.$eval('#verdict-heading', (el) => el.textContent || '')
const dumpFlag = await page.$eval('#flags-heading', async (el) => el.parentElement?.textContent || '')
check('transfer dumper verdict', /never bought/i.test(dumpVerdict), dumpVerdict)
check('transfer dumper flag', /never bought/i.test(dumpFlag), dumpFlag.slice(0, 180))

await clickPreset('Swing Trader')
await page.waitForFunction(() => (document.querySelector('#verdict-heading')?.textContent || '').toLowerCase().includes('copyable'))
const swingVerdict = await page.$eval('#verdict-heading', (el) => el.textContent || '')
check('swing trader verdict', /copyable/i.test(swingVerdict), swingVerdict)

await page.focus('#wallet-input')
await page.evaluate(() => {
  const input = document.querySelector('#wallet-input')
  const data = new DataTransfer()
  data.setData('text/plain', 'a'.repeat(64))
  input.dispatchEvent(new ClipboardEvent('paste', { clipboardData: data, bubbles: true, cancelable: true }))
})
await page.waitForSelector('.stop-banner')
const hexStop = await page.$eval('.stop-banner', (el) => el.textContent || '')
check('STOP guard hex key', /hex private key/i.test(hexStop), hexStop)
await page.click('.stop-banner button')

await page.type('#wallet-input', '2V33FGx9H6MtSeSXwKK9WPuucHPeNnaVRt4eVXUdsfEz')
await page.click('button[type="submit"]')
await page.waitForFunction(
  () => {
    const status = document.querySelector('.status')?.textContent || ''
    const err = document.querySelector('.error')?.textContent || ''
    const scanning = [...document.querySelectorAll('button')].some((btn) => (btn.textContent || '').includes('Scanning'))
    if (scanning) return false
    return /Recent window \/ partial history|No recent|rate-limited|unavailable|no token|Scan stopped/i.test(`${status} ${err}`)
  },
  { timeout: 120000 },
)
const liveStatus = await page.evaluate(() => ({
  status: document.querySelector('.status')?.textContent || '',
  error: document.querySelector('.error')?.textContent || '',
  history: document.body.innerText.includes('Recent window') || document.body.innerText.includes('partial history'),
  live: document.body.innerText.includes('Live public scan'),
}))
check(
  'live scan completes or fails gracefully',
  Boolean(liveStatus.status || liveStatus.error),
  JSON.stringify(liveStatus),
)
check('no console errors during flows', consoleErrors.length === 0, consoleErrors.join(' | '))

await page.screenshot({ path: '/tmp/copy-audit-verify/live-or-fallback.png', fullPage: true })
await browser.close()
if (failures.length) {
  console.error(failures.join('\n'))
  process.exit(1)
}
console.log('Flow checks passed')
