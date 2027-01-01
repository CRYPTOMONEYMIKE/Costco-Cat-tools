import { mkdirSync, writeFileSync } from 'node:fs'
import puppeteer from 'puppeteer-core'

const BASE = 'http://127.0.0.1:4173/'
const OUT = '/tmp/copy-audit-verify'
mkdirSync(OUT, { recursive: true })

const browser = await puppeteer.launch({
  executablePath: '/usr/local/bin/google-chrome',
  headless: true,
  args: ['--no-sandbox', '--disable-gpu', '--window-size=1440,1100'],
})

const failures = []
function check(name, ok, detail = '') {
  if (!ok) failures.push(`${name}${detail ? `: ${detail}` : ''}`)
  console.log(`${ok ? 'PASS' : 'FAIL'} ${name}${detail ? ` — ${detail}` : ''}`)
}

async function openPage(width, height) {
  const page = await browser.newPage()
  const consoleErrors = []
  page.on('pageerror', (err) => consoleErrors.push(String(err)))
  page.on('console', (msg) => {
    if (msg.type() === 'error') consoleErrors.push(msg.text())
  })
  await page.setViewport({ width, height, deviceScaleFactor: 1 })
  await page.goto(BASE, { waitUntil: 'networkidle0' })
  return { page, consoleErrors }
}

async function waitForPng(dir, timeoutMs) {
  const { readdirSync } = await import('node:fs')
  const start = Date.now()
  while (Date.now() - start < timeoutMs) {
    const hit = readdirSync(dir).find((name) => name.endsWith('.png') && name.startsWith('copy-audit-'))
    if (hit) return `${dir}/${hit}`
    await new Promise((r) => setTimeout(r, 150))
  }
  return null
}

async function overflow(page) {
  return page.evaluate(() => {
    const doc = document.documentElement
    return {
      scrollWidth: doc.scrollWidth,
      clientWidth: doc.clientWidth,
      bodyScroll: document.body.scrollWidth,
    }
  })
}

async function pasteText(page, text) {
  await page.focus('#wallet-input')
  await page.evaluate((value) => {
    const input = document.querySelector('#wallet-input')
    const data = new DataTransfer()
    data.setData('text/plain', value)
    input.dispatchEvent(new ClipboardEvent('paste', { clipboardData: data, bubbles: true, cancelable: true }))
  }, text)
}

try {
  for (const width of [320, 1440]) {
    const { page, consoleErrors } = await openPage(width, width === 320 ? 900 : 1100)
    const title = await page.title()
    check(`${width}px title`, title.includes('Copy-Trader Wallet Audit'), title)

    const metrics = await overflow(page)
    check(
      `${width}px no horizontal overflow`,
      metrics.scrollWidth <= metrics.clientWidth + 1 && metrics.bodyScroll <= metrics.clientWidth + 1,
      JSON.stringify(metrics),
    )

    const verdict = await page.$eval('#verdict-heading', (el) => el.textContent || '')
    check(`${width}px default trap verdict`, /win rate|late lost money|exit/i.test(verdict), verdict)

    await page.evaluate(() => {
      const buttons = [...document.querySelectorAll('button.preset')]
      const lottery = buttons.find((btn) => (btn.textContent || '').includes('Lottery'))
      lottery?.click()
    })
    await page.waitForFunction(() => (document.querySelector('#verdict-heading')?.textContent || '').includes('180'))
    const lotteryVerdict = await page.$eval('#verdict-heading', (el) => el.textContent || '')
    check(`${width}px lottery preset`, /180/.test(lotteryVerdict) && /one trade/i.test(lotteryVerdict), lotteryVerdict)

    await page.focus('#delay-slider')
    await page.keyboard.press('End')
    await page.waitForFunction(() => (document.querySelector('label[for="delay-slider"]')?.textContent || '').includes('15 seconds'))
    const delayLabel = await page.$eval('label[for="delay-slider"]', (el) => el.textContent || '')
    check(`${width}px delay slider`, /15 seconds/.test(delayLabel), delayLabel)

    await pasteText(page, 'abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about')
    await page.waitForSelector('.stop-banner')
    const stopText = await page.$eval('.stop-banner', (el) => el.textContent || '')
    const inputValue = await page.$eval('#wallet-input', (el) => el.value)
    check(`${width}px STOP guard seed`, /STOP/.test(stopText) && inputValue === '', `${stopText} / "${inputValue}"`)
    await page.click('.stop-banner button')
    const dismissed = await page.$('.stop-banner')
    check(`${width}px STOP dismiss`, dismissed === null)

    await page.screenshot({ path: `${OUT}/audit-${width}.png`, fullPage: true })
    check(`${width}px console clean`, consoleErrors.length === 0, consoleErrors.join(' | '))
    await page.close()
  }

  const { page, consoleErrors } = await openPage(1440, 1100)
  const client = await page.createCDPSession()
  await client.send('Page.setDownloadBehavior', { behavior: 'allow', downloadPath: OUT })
  await page.evaluate(() => {
    const btn = [...document.querySelectorAll('button')].find((el) => (el.textContent || '').includes('report card'))
    btn?.click()
  })
  const downloaded = await waitForPng(OUT, 4000)
  check('PNG export downloaded', Boolean(downloaded), downloaded || 'no png')
  if (downloaded) {
    const { readFileSync } = await import('node:fs')
    const buf = readFileSync(downloaded)
    const widthPx = buf.readUInt32BE(16)
    const heightPx = buf.readUInt32BE(20)
    check('PNG export is 1200x675', widthPx === 1200 && heightPx === 675, `${widthPx}x${heightPx}`)
  }
  check('PNG export console clean', consoleErrors.length === 0, consoleErrors.join(' | '))

  await page.screenshot({ path: `${OUT}/audit-desktop-lottery.png`, fullPage: true })
  await page.close()
} finally {
  await browser.close()
}

writeFileSync(`${OUT}/result.json`, JSON.stringify({ failures }, null, 2))
if (failures.length) {
  console.error(`\n${failures.length} failure(s)`)
  process.exit(1)
}
console.log('\nAll UI checks passed')
