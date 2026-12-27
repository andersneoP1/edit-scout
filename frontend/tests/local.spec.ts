import { test, expect } from '@playwright/test'
import { actions, offline } from './stand'

test('Настройки и проверки локальной модели без доступа к Ollama и реальным ключам', async ({
  page,
  request,
}) => {
  const issues = await offline(page)
  const { button, fit } = actions(page)
  const headers = { 'X-EditScout': 'local' }
  await request.put('/api/local/settings', { headers, data: { enabled: false } })
  await page.goto('/#settings')
  const panel = page.getByRole('region', { name: 'Локальный ИИ' })
  await button('Включить ИИ').click()
  await expect(panel.getByText(/Ollama test-local/)).toBeVisible()
  await expect(panel.getByLabel('Локальная модель')).toHaveValue('qwen3.5:9b-q4_K_M')
  await panel.getByLabel('Таймаут, сек.').fill('1')
  await expect(button('Применить таймаут')).toBeDisabled()
  await panel.getByLabel('Таймаут, сек.').fill('60')
  await button('Применить таймаут').click()
  await button('Тестовый запрос').click()
  await expect(panel.getByText(/Стенд проверяет/)).toBeVisible()
  await button('Проверить изображение').click()
  await expect(panel.getByText(/оранжевый квадрат/)).toBeVisible()
  for (const width of [1440, 768, 360]) {
    await page.setViewportSize({ width, height: width === 768 ? 1024 : 900 })
    await panel.evaluate((el) => el.scrollIntoView({ block: 'center' }))
    await fit()
    expect(await panel.evaluate((el) => el.scrollWidth - el.clientWidth)).toBeLessThanOrEqual(1)
    await page.screenshot({ path: '../.runtime/tests/ollama-' + width + '.png' })
  }
  await page.goto('/#youtube')
  await expect(panel.getByLabel('Таймаут, сек.')).toHaveValue('60')
  await panel.getByRole('button', { name: 'Проверить подключение' }).click()
  await expect(button('Проверить изображение')).toBeEnabled()
  await button('Выключить ИИ').click()
  await expect(button('Включить ИИ')).toBeVisible()
  expect(issues).toEqual([])
})
