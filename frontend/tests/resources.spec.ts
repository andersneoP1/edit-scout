import { test, expect } from '@playwright/test'
import { actions, offline } from './stand'

test('Профиль сохраняется, адресная отмена доступна из очереди и повтор работает', async ({
  page,
  request,
}) => {
  const issues = await offline(page)
  const { button, fit } = actions(page)
  const headers = { 'X-EditScout': 'local' }
  await request.put('/api/local/settings', { headers, data: { enabled: true } })
  await page.goto('/#settings')
  const panel = page.getByRole('region', { name: 'Ресурсы и очередь' })
  await expect(button('Сбалансированный')).toHaveAttribute('aria-pressed', 'true')
  await button('Экономичный').click()
  await expect(page.getByLabel('Контекст, токенов')).toHaveValue('2048')
  await page.reload()
  await expect(button('Экономичный')).toHaveAttribute('aria-pressed', 'true')
  await button('Максимальный').click()
  await expect(page.getByLabel('Контекст, токенов')).toHaveValue('6144')
  await expect(panel).toContainText('Нет показаний NVIDIA')
  await button('Проверить изображение').click()
  await button('Отменить задание Анализ изображения').click()
  await expect(page.getByText('Запрос отменён.', { exact: true }).first()).toBeVisible()
  await expect(panel.getByText('Нет активных задач')).toBeVisible()
  await button('Проверить изображение').click()
  await expect(page.locator('.local-result')).toContainText('оранжевый квадрат')
  await panel.locator('summary').click()
  await expect(panel.getByText('Анализ изображения · Отменено').first()).toBeVisible()
  await expect(panel.getByText('Анализ изображения · Завершено').first()).toBeVisible()
  for (const width of [1440, 768, 360]) {
    await page.setViewportSize({ width, height: width === 768 ? 1024 : 844 })
    await panel.evaluate((el) => el.scrollIntoView({ block: 'center' }))
    await fit()
    expect(await panel.evaluate((el) => el.scrollWidth - el.clientWidth)).toBeLessThanOrEqual(1)
    await page.screenshot({ path: '../.runtime/tests/resources-' + width + '.png' })
  }
  await request.put('/api/local/settings', { headers, data: { enabled: false } })
  expect(issues).toEqual([])
})
