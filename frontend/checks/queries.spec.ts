import { test, expect } from '@playwright/test'
import { actions, offline } from '../tests/stand'

test('Фразы Qwen с настоящим локальным провайдером', async ({ page, request }) => {
  const issues = await offline(page)
  const { button, fit } = actions(page)
  await request.put('/api/local/settings', {
    headers: { 'X-EditScout': 'local' },
    data: { enabled: true },
  })
  await page.goto('/#live')
  await button('По тематике').click()
  await button('Выбрать тематики').click()
  await button('Генерация через ИИ').click()
  await page
    .getByLabel('Дополнительное описание')
    .fill('Предприниматели рассказывают о своём первом небольшом бизнесе')
  await page.getByLabel('Количество фраз').fill('4')
  await button('Сгенерировать фразы').click()
  await expect(page.locator('.ai-idea')).toHaveCount(4, { timeout: 140000 })
  await expect(page.getByLabel('Фраза 1', { exact: true })).toHaveValue(/[а-я]{3,}/i)
  await fit()
  await page.screenshot({ path: '../.runtime/tests/queries-real.png' })
  expect(issues).toEqual([])
})
