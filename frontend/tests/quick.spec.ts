import { expect, test } from '@playwright/test'
import { actions, offline } from './stand'

// Счётчики стенда общие для всех спецификаций. Выделяем долю на семь ручных прогонов.
test.beforeAll(async ({ request }) => {
  const response = await request.put('/api/live/quota', {
    headers: { 'X-EditScout': 'live' },
    data: { manual: 35, topic: 30, auto: 25, reserve: 10 },
  })
  expect(response.ok()).toBeTruthy()
})

for (const [width, height] of [
  [1920, 1080],
  [1440, 900],
  [1366, 768],
  [1024, 768],
  [768, 1024],
  [390, 844],
  [360, 800],
]) {
  test('Быстрый отбор · ' + width, async ({ page, request }) => {
    await page.setViewportSize({ width, height })
    const issues = await offline(page)
    const { button, nav, fit } = actions(page)
    const requests: string[] = []
    page.on('request', (r) => {
      if (r.url().endsWith('/live/search')) requests.push(r.method())
    })
    await page.goto('/#youtube')
    await page.getByLabel('API-ключ', { exact: true }).fill('stand-pass')
    await button('Сохранить').click()
    await button('Заменить ключ').waitFor()
    await nav('search').click()
    await page.getByLabel('Запрос YouTube').fill('Мой бизнес')
    await button('Найти на YouTube').click()
    await button('Быстрый отбор').click()
    const current = page.locator('.quick-nav strong')
    await expect(current).toContainText('1 из 3')
    await fit()
    await button('Горячие клавиши').click()
    await expect(page.getByText('A / Ф')).toBeVisible()
    await page.keyboard.press('Escape')
    await expect(page.getByText('A / Ф')).toHaveCount(0)
    await button('Открыть плеер').click()
    await expect(page.getByText(/Плеер готов/)).toBeVisible()
    await page.locator('.quick .modal-top h2').first().click()
    await page.keyboard.press('Space')
    await expect(page.getByText(/Воспроизводится/)).toBeVisible()
    await page.keyboard.press('Space')
    await expect(page.getByText(/Пауза · Пробел/)).toBeVisible()
    await fit()
    await page.screenshot({ path: '../.runtime/tests/quick-' + width + '.png' })
    await page.getByLabel('Переходить дальше').check()
    const note = page.getByRole('textbox', { name: 'Заметка', exact: true })
    await note.fill('Вступление')
    await note.press('a')
    await note.press('ArrowLeft')
    await expect(current).toContainText('1 из 3')
    await button('Подходит').click()
    await expect(current).toContainText('2 из 3')
    await expect(page.locator('iframe')).toHaveCount(0)
    await expect(page.getByText(/Встраивание недоступно/)).toBeVisible()
    await page.locator('.quick .modal-top h2').first().click()
    await page.keyboard.press('z')
    await expect(current).toContainText('1 из 3')
    await expect(note).toHaveValue('Вступлениеa')
    await expect(button('Подходит')).toHaveAttribute('aria-pressed', 'false')
    await page.keyboard.press('f')
    await expect(button('В избранном')).toBeVisible()
    await page.keyboard.press('b')
    await expect(button('В базе')).toBeVisible()
    await page.keyboard.press('s')
    await expect(current).toContainText('2 из 3')
    await page.reload()
    await expect(current).toContainText('2 из 3')
    await page.locator('.quick .modal-top h2').first().click()
    await page.keyboard.press('ArrowLeft')
    await expect(current).toContainText('1 из 3')
    await expect(button('Проверить позже')).toHaveAttribute('aria-pressed', 'true')
    await page.keyboard.press('ArrowRight')
    await expect(current).toContainText('2 из 3')
    await page.keyboard.press('d')
    await page.keyboard.press('d')
    await expect(current).toContainText('3 из 3')
    await expect(button('Не подходит')).toHaveAttribute('aria-pressed', 'false')
    await page.keyboard.press('Escape')
    await expect(current).toHaveCount(0)
    await nav('favorites').click()
    await button('Быстрый отбор').click()
    await expect(current).toContainText('1 из 1')
    await expect(note).toHaveValue('Вступлениеa')
    await button('Закрыть').click()
    expect(requests).toEqual(['POST'])
    expect(issues).toEqual([])
    await request.delete('/api/live/data', { headers: { 'X-EditScout': 'live' } })
    await request.delete('/api/live/connection', { headers: { 'X-EditScout': 'live' } })
  })
}
