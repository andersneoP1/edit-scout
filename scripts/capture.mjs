import { createRequire } from 'node:module'
import { mkdir } from 'node:fs/promises'
import { strict as assert } from 'node:assert'

const { chromium } = createRequire(new URL('../frontend/package.json', import.meta.url))('playwright')
const url = process.argv[2]
assert.equal(new URL(url).hostname, '127.0.0.1')
const output = 'docs/screenshots/'
await mkdir(output, { recursive: true })
const browser = await chromium.launch()
const desktop = { width: 1440, height: 900 }
const ctx = await browser.newContext({
  locale: 'ru-RU',
  viewport: desktop,
  deviceScaleFactor: 2,
  recordVideo: { dir: '.runtime/captures', size: desktop },
})
const page = await ctx.newPage()
page.setDefaultTimeout(6500)
const errors = []
page.on('request', (r) => {
  if (!r.url().startsWith(url)) errors.push(r.url())
})
page.on('pageerror', (e) => errors.push(e.message))
page.on('console', (m) => {
  if (m.type() === 'error') errors.push(m.text())
})
const video = page.video()
const pause = (t) => page.waitForTimeout(t)
const btn = (name) => page.getByRole('button', { name, exact: true }).first()
const nav = async (key) => {
  const link = page.locator('nav a[href="#' + key + '"]')
  await link.click()
  await page.waitForSelector('nav a[href="#' + key + '"][aria-current]')
  await page.mouse.move(0, 0)
}
async function snap(file, ms = 850) {
  await pause(ms)
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
  await page.screenshot({ path: output + file + '.png' })
  console.log('Captured', file)
}

try {
  await page.goto(url)
  await page.waitForSelector('.creator')
  await page.evaluate(() => document.fonts.ready)
  await snap('01-search')
  await page.getByLabel('Тематика', { exact: true }).selectOption('Бизнес')
  await pause(650)
  await btn('Найти блогеров').click()
  await page.waitForFunction(() => document.querySelector('.progress progress')?.value >= 4, null, {
    timeout: 5000,
  })
  await snap('02-progress', 0)
  await page.locator('.progress').waitFor({ state: 'hidden' })
  await page.mouse.move(0, 0)
  await pause(600)
  await btn('Закрыть уведомление').click()
  assert.ok((await page.locator('.creator').count()) >= 4)
  await snap('03-results')
  await page.locator('.identity').first().click()
  await page.mouse.move(0, 0)
  await snap('04-profile', 1200)
  await btn('Анализ монтажа').click()
  await pause(650)
  await page.locator('.sheet .modal-inner').evaluate((e) => e.scrollTo({ top: 150, behavior: 'smooth' }))
  await snap('05-analysis', 1000)
  await pause(450)
  await page
    .locator('.sheet .modal-inner')
    .evaluate((e) => e.scrollTo({ top: e.scrollHeight, behavior: 'smooth' }))
  await pause(1250)
  await page.locator('.sheet .modal-inner').evaluate((e) => e.scrollTo({ top: 0, behavior: 'smooth' }))
  await pause(650)
  await btn('Заметки').click()
  await page
    .locator('textarea')
    .pressSequentially('Выбрать три фрагмента для коротких роликов.', { delay: 25 })
  await btn('Сохранить заметку').click()
  await pause(450)
  await page.locator('.profile-actions .primary').click()
  await page.locator('.profile-actions .added').waitFor()
  await pause(550)
  await page.locator('.profile-actions .fav').click()
  await page.locator('.profile-actions .chosen').waitFor()
  await pause(600)
  await page.keyboard.press('Escape')
  await pause(450)
  for (const i of [1, 2, 3]) {
    await page.locator('.creator .checkbox').nth(i).check()
    await pause(230)
  }
  await btn('Добавить в базу').click()
  await page.locator('.multi').waitFor({ state: 'hidden' })
  await pause(450)
  await btn('Закрыть уведомление').click()
  await nav('database')
  await btn('Таблица').click()
  await page.locator('tbody select').first().selectOption('Подходит')
  await pause(550)
  await btn('Закрыть уведомление').click()
  await page.mouse.move(0, 0)
  await snap('06-database')
  await page.locator('tbody .fav').nth(1).click()
  await page.locator('tbody .fav').nth(2).click()
  await pause(400)
  await btn('Закрыть уведомление').click()
  await nav('favorites')
  await btn('Карточки').click()
  await page.mouse.move(0, 0)
  await snap('07-favorites')
  await nav('history')
  await snap('08-history')
  await nav('settings')
  await snap('09-settings', 1350)
  await nav('search')
  await page.evaluate(() => window.scrollTo(0, 0))
  await page.locator('.all-filters').click()
  await page.mouse.move(0, 0)
  await snap('13-filters')
  await page.keyboard.press('Escape')
  await pause(650)
  assert.deepEqual(errors, [])
  await ctx.close()
  await video.saveAs(output + 'editscout-v0.1.0.webm')
  await video.delete()
  for (const viewport of [
    { width: 390, height: 844 },
    { width: 768, height: 1024 },
  ]) {
    const phone = viewport.width === 390
    const mobile = await browser.newContext({
      locale: 'ru-RU',
      viewport,
      deviceScaleFactor: 2,
      hasTouch: true,
      isMobile: true,
      recordVideo: phone ? { dir: '.runtime/captures', size: viewport } : undefined,
    })
    const screen = await mobile.newPage()
    const recording = screen.video()
    screen.on('request', (r) => {
      if (!r.url().startsWith(url)) errors.push(r.url())
    })
    screen.on('pageerror', (e) => errors.push(e.message))
    screen.on('console', (m) => {
      if (m.type() === 'error') errors.push(m.text())
    })
    await screen.goto(url)
    await screen.waitForSelector('.creator')
    await screen.evaluate(() => document.fonts.ready)
    await screen.waitForTimeout(850)
    await screen.screenshot({ path: output + (phone ? '10-mobile' : '12-tablet') + '.png' })
    if (phone) {
      await screen.locator('.identity').first().tap()
      await screen.waitForTimeout(1150)
      await screen.getByRole('button', { name: 'Анализ монтажа' }).tap()
      await screen.waitForTimeout(850)
      await screen.screenshot({ path: output + '11-mobile-analysis.png' })
      await screen
        .locator('.sheet .modal-inner')
        .evaluate((e) => e.scrollTo({ top: 380, behavior: 'smooth' }))
      await screen.waitForTimeout(1300)
      await screen.getByRole('button', { name: 'Закрыть', exact: true }).tap()
      await screen.waitForTimeout(400)
      await screen.locator('nav a[href="#favorites"]').tap()
      await screen.waitForTimeout(1000)
      await screen.locator('nav a[href="#settings"]').tap()
      await screen.waitForTimeout(1200)
    }
    await mobile.close()
    if (recording) {
      await recording.saveAs(output + 'editscout-mobile.webm')
      await recording.delete()
    }
  }
  assert.deepEqual(errors, [])
} finally {
  await browser.close()
}
