import { test, expect } from '@playwright/test'
import { actions, offline } from './stand'

if (process.env.EDITSCOUT_BENCH === 'review') {
  test('Время открытия выдачи и смены кандидата', async ({ page }) => {
    const issues = await offline(page)
    const { button, nav } = actions(page)
    await page.goto('/#youtube')
    await page.getByLabel('API-ключ', { exact: true }).fill('stand-pass')
    await button('Сохранить').click()
    await button('Заменить ключ').waitFor()
    await nav('search').click()
    const open = async () => {
      await page.getByLabel('Запрос YouTube').fill('Моя мастерская')
      const start = performance.now()
      await button('Найти на YouTube').click()
      await page.locator('.yt-card').first().waitFor()
      console.log('list_ms', Math.round(performance.now() - start))
    }
    await open()
    await button('Быстрый отбор').click()
    await page.locator('.quick-nav strong').waitFor()
    const samples: number[] = []
    for (let i = 0; i < 21; i++) {
      const start = performance.now()
      await page.keyboard.press(i % 2 ? 'ArrowLeft' : 'ArrowRight')
      await page.waitForFunction(
        (n) => document.querySelector('.quick-nav strong')?.textContent?.startsWith(n),
        i % 2 ? '1 из' : '2 из',
      )
      samples.push(Math.round(performance.now() - start))
    }
    console.log('candidate_ms median', samples.sort((a, b) => a - b)[10], 'max', samples[20])
    expect(issues).toEqual([])
  })
}
