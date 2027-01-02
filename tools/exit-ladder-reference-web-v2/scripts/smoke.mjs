import { mkdir, writeFile } from 'node:fs/promises'
import { chromium } from 'playwright'

const base = process.env.SMOKE_URL ?? 'http://127.0.0.1:4173'
const outDir = process.env.SMOKE_OUT ?? '/tmp/exit-ladder-smoke'
await mkdir(outDir, { recursive: true })

const browser = await chromium.launch()
const page = await browser.newPage({ viewport: { width: 1280, height: 900 } })
const failures = []

function check(name, ok, detail = '') {
  if (!ok) failures.push(`${name}${detail ? `: ${detail}` : ''}`)
  console.log(`${ok ? 'PASS' : 'FAIL'} ${name}${detail ? ` — ${detail}` : ''}`)
}

await page.goto(base, { waitUntil: 'networkidle' })
await page.getByRole('heading', { name: 'Exit Ladder' }).waitFor()

const badge = await page.locator('.badge').innerText()
check('read-only badge', badge.includes('100% Read-Only') && badge.includes('No Wallet Needed'), badge)

const headline = await page.locator('.summary h2').innerText()
check('plain-english headline', /Risking/.test(headline) && /bankroll/.test(headline), headline)

await page.locator('[data-scenario="micro"]').click()
const microHeadline = await page.locator('.summary h2').innerText()
check('micro scenario loads', microHeadline.includes('$2,000') || microHeadline.includes('$2000'), microHeadline)
const microMcap = await page.getByLabel('Entry market cap ($)').inputValue()
check('micro mcap', microMcap === '150000', microMcap)

await page.locator('[data-scenario="swing"]').click()
const stop = await page.getByLabel('Stop-loss (%)').inputValue()
check('swing stop', stop === '25', stop)
const swingRows = await page.locator('table tbody tr').count()
check('swing ladder renders', swingRows >= 3, String(swingRows))

await page.locator('[data-scenario="fomo"]').click()
const warning = await page.locator('[data-warning]').getAttribute('data-warning')
const warningText = await page.locator('[data-warning]').innerText()
check('fomo warning is red', warning === 'red' && /Over-sized/.test(warningText), `${warning} ${warningText}`)
const survival = await page.locator('[data-survival]').innerText()
check('fomo survival shows zero rugs before 25% drop', /Before bankroll drops 25%\s*0/.test(survival.replace(/\n/g, ' ')), survival)

await page.locator('[data-scenario="micro"]').click()
await page.getByRole('button', { name: 'Add rung' }).click()
const sellInputs = page.getByLabel('% of bag to sell')
const count = await sellInputs.count()
await sellInputs.nth(count - 1).fill('40')
await page.locator('[data-ladder-error]').waitFor()
const ladderError = await page.locator('[data-ladder-error]').innerText()
check('ladder rejects over 100%', /must not exceed 100%/.test(ladderError), ladderError)

await page.goto(base, { waitUntil: 'networkidle' })
await page.locator('[data-scenario="micro"]').click()
await page.screenshot({ path: `${outDir}/desktop.png`, fullPage: true })

await page.setViewportSize({ width: 390, height: 844 })
await page.screenshot({ path: `${outDir}/mobile.png`, fullPage: true })
const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
check('mobile layout has no page-level horizontal overflow', overflow <= 1, `overflow ${overflow}px`)
const mobileCards = await page.locator('.rung-card').count()
check('mobile ladder cards render', mobileCards >= 3, String(mobileCards))

await page.setViewportSize({ width: 1280, height: 900 })
const downloadPromise = page.waitForEvent('download')
await page.locator('[data-export]').click()
const download = await downloadPromise
const pngPath = `${outDir}/trade-plan.png`
await download.saveAs(pngPath)
const exportStatus = await page.locator('[data-export-status]').innerText()
check('png export', exportStatus.includes('downloaded') && download.suggestedFilename().endsWith('.png'), download.suggestedFilename())

await page.locator('[data-mint-input]').fill('DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263')
await page.locator('[data-lookup]').click()
await page.locator('[data-lookup-status]').filter({ hasText: /loaded|failed|no Solana|Paste/ }).waitFor({ timeout: 15000 })
const lookupStatus = await page.locator('[data-lookup-status]').innerText()
check('live token lookup', /loaded/i.test(lookupStatus), lookupStatus)

await browser.close()

await writeFile(`${outDir}/result.json`, JSON.stringify({ failures }, null, 2))
if (failures.length) {
  console.error(failures.join('\n'))
  process.exit(1)
}
console.log('smoke ok')
