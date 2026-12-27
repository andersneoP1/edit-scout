import { expect, test } from '@playwright/test'
import { actions, offline } from './stand'

test('Девять пресетов, правка, сохранение и оценка без запуска поиска', async ({ page }) => {
  const issues = await offline(page)
  const { button, fit } = actions(page)
  const searches: string[] = []
  page.on('request', (r) => {
    if (r.url().endsWith('/live/search')) searches.push(r.url())
  })
  await page.goto('/#live')
  await button('По тематике').click()
  await button('Выбрать тематики').click()
  const picker = page.getByLabel('Готовые пресеты')
  await expect(picker.locator('option')).toHaveCount(10)
  await picker.selectOption({ label: 'Длинные разговорные ролики' })
  await page.locator('summary').filter({ hasText: 'Параметры поиска' }).click()
  await expect(page.getByLabel('Длительность', { exact: true })).toHaveValue('long')
  await picker.selectOption({ label: 'Предприниматели' })
  await expect(page.getByText(/Поиск · 3 из/)).toBeVisible()
  await page.getByRole('button', { name: /Изменить Как мы с сестрой/ }).click()
  await page.getByLabel('Изменить запрос').fill('Как я открыл пекарню за месяц')
  await button('Заменить').click()
  await page.getByLabel('Название набора').fill('Первая пекарня')
  await button('Сохранить набор').click()
  await expect(page.getByText('Набор сохранён')).toBeVisible()
  for (const width of [1440, 768, 360]) {
    await page.setViewportSize({ width, height: width === 768 ? 1024 : 800 })
    await page.locator('dialog .live-form').evaluate((e) => (e.scrollTop = 0))
    await fit()
    await page.screenshot({ path: '../.runtime/tests/presets-' + width + '.png' })
  }
  await button('Применить подборку · 3').click()
  await page.reload()
  await button('По тематике').click()
  await button('Выбрать тематики').click()
  await button('Первая пекарня · 3').click()
  await expect(page.getByText('Как я открыл пекарню за месяц', { exact: false }).first()).toBeVisible()
  await button('Удалить набор Первая пекарня').click()
  await expect(button('Первая пекарня · 3')).toHaveCount(0)
  expect(searches).toEqual([])
  expect(issues).toEqual([])
})
