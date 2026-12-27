import { test, expect } from '@playwright/test'
import { actions, offline } from './stand'
import { mkdir } from 'node:fs/promises'
import path from 'node:path'

// Только отдельный запуск с собственной пустой базой tests.stand.
if (process.env.EDITSCOUT_CAPTURE === 'v0.2.0') {
  test('Снимки и видео синтетического стенда', async ({ browser, baseURL }) => {
    test.setTimeout(100000)
    expect(baseURL).toBe('http://127.0.0.1:18867')
    const output = path.resolve('..', 'docs', 'screenshots', 'v0.2.0')
    await mkdir(output, { recursive: true })
    for (const mobile of [false, true]) {
      const size = mobile ? { width: 390, height: 844 } : { width: 1440, height: 900 }
      const context = await browser.newContext({
        baseURL,
        locale: 'ru-RU',
        viewport: size,
        hasTouch: mobile,
        isMobile: mobile,
        deviceScaleFactor: 2,
        recordVideo: { dir: '../.runtime/captures', size },
      })
      const page = await context.newPage()
      const issues = await offline(page)
      const { button, nav, fit } = actions(page)
      const video = page.video()!
      const pause = (ms = 1200) => page.waitForTimeout(ms)
      async function snap(name: string, ms = 1250) {
        await page.mouse.move(1, 1)
        await pause(ms)
        await fit()
        await expect(page.locator('body')).toHaveCSS('visibility', 'visible')
        expect(await page.evaluate(() => getComputedStyle(document.body, '::after').content)).toContain(
          'Синтетические данные',
        )
        await page.screenshot({ path: path.join(output, name + '.png') })
      }
      try {
        await page.goto(mobile ? '/#live' : '/')
        await page.evaluate(() => document.fonts.ready)
        expect(await page.evaluate(() => getComputedStyle(document.body, '::after').content)).toContain(
          'Тестовый стенд',
        )
        if (!mobile) {
          await page.locator('.creator').first().waitFor()
          await snap('01-demo')
          await page.getByTitle(/Demo Mode/).click()
          await page.getByText('Подключите YouTube API', { exact: true }).waitFor()
          await snap('02-live')
          await page.getByRole('link', { name: 'Настроить YouTube' }).click()
          await page.getByLabel('API-ключ', { exact: true }).waitFor()
          await snap('03-settings')
          await page
            .getByLabel('API-ключ', { exact: true })
            .pressSequentially('stand-pass', { delay: 90 })
          await button('Проверить подключение').click()
          await page.getByText(/Проверка пройдена/).waitFor()
          await snap('04-check')
          await button('Сохранить').click()
          await button('Заменить ключ').waitFor()
          await snap('05-quota')
          await nav('search').click()
          await page
            .getByLabel('Запрос YouTube')
            .pressSequentially('Как я открыл кофейню', { delay: 75 })
          await pause(700)
          await button('Найти на YouTube').click()
        } else {
          await nav('history').click()
          await page
            .locator('.note-row')
            .last()
            .getByRole('button', { name: 'Результаты', exact: true })
            .click()
        }
        await expect(page.locator('.yt-card')).toHaveCount(3)
        if (mobile) {
          await snap('12-mobile')
          await page
            .locator('.yt-card')
            .first()
            .evaluate((e) => e.scrollIntoView({ block: 'center', behavior: 'smooth' }))
          await snap('13-mobile-card')
        } else await snap('06-search', 1850)
        await button(mobile ? 'Моя проверка' : 'Проверить ролик')
          .first()
          .click()
        await pause(800)
        await button('Открыть плеер').click()
        await page.frameLocator('iframe').getByText('Тестовый плеер').waitFor()
        await snap(mobile ? '14-mobile-player' : '07-player')
        if (!mobile) {
          await page.getByLabel('Качество монтажа').selectOption({ label: 'Среднее' })
          await page.getByLabel('Качество съёмки').selectOption({ label: 'Высокое' })
          await page.getByLabel('Формат', { exact: true }).selectOption({ label: 'Говорящая голова' })
          await page.getByLabel('Моё решение').selectOption({ label: 'Проверить позже' })
          await pause(650)
          await page.getByLabel('Длинные паузы').check()
          await page
            .getByLabel('Заметка')
            .pressSequentially('Пересмотреть вступление и отметить паузы.', { delay: 35 })
        } else await page.getByLabel('Заметка').focus()
        await snap(mobile ? '15-mobile-review' : '08-review')
        await button('Сохранить и далее').click()
        await page.getByText(/Встраивание недоступно/).waitFor()
        await pause()
        await button('Закрыть').click()
        await button('По тематике').click()
        await button('Выбрать тематики').click()
        await button('Предпринимательство').click()
        await button('Бизнес').click()
        await snap(mobile ? '16-mobile-topics' : '09-topics')
        await button('Применить подборку · 3').click()
        if (!mobile) {
          await pause(700)
          await button('Найти на YouTube').click()
          await expect(page.locator('.yt-group')).toHaveCount(3)
          await snap('10-by-topic')
        }
        await button('Автопоиск').click()
        await pause(900)
        await button('Настроить').click()
        await snap(mobile ? '17-mobile-schedule' : '11-schedule', 1700)
        await button('Закрыть').click()
        await nav('history').click()
        await pause(1150)
        if (!mobile) {
          // Показываем повторное открытие из кэша без нового запроса.
          await page
            .locator('.note-row')
            .last()
            .getByRole('button', { name: 'Результаты', exact: true })
            .click()
          await expect(page.locator('.yt-group')).toHaveCount(1)
        }
        expect(issues).toEqual([])
      } finally {
        await context.close()
      }
      const filename = mobile ? 'mobile.webm' : 'editscout-v0.2.0.webm'
      await video.saveAs(path.join(output, filename))
    }
  })
}
