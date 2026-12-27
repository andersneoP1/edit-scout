import { test, expect } from '@playwright/test'
import { actions, offline } from '../tests/stand'

test('Локальная Qwen · текст и контрольное изображение', async ({ page, request }) => {
  const issues = await offline(page)
  const { button, fit } = actions(page)
  await request.put('/api/local/settings', {
    headers: { 'X-EditScout': 'local' },
    data: { enabled: false },
  })
  await page.goto('/#settings')
  await button('К настройкам ИИ').click()
  await button('Включить ИИ').click()
  const panel = page.locator('#local-ai')
  await expect(button('Тестовый запрос')).toBeEnabled({ timeout: 20000 })
  await expect(panel).not.toContainText('test-local')
  await button('Тестовый запрос').click()
  await expect(panel.locator('.local-result')).toContainText(/[а-я]{3,}/i, { timeout: 130000 })
  await button('Проверить изображение').click()
  await expect(panel.locator('.local-result')).toContainText(/син.*круг.*оранжев.*квадрат/i, {
    timeout: 130000,
  })
  await fit()
  await panel.screenshot({ path: '../.runtime/tests/qwen-real.png' })
  expect(issues).toEqual([])
})
