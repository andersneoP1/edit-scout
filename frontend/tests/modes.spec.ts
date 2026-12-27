import { test, expect } from '@playwright/test'
test('Переключение в пустой Live не переносит демопрофили', async ({ page }) => {
  await page.goto('/')
  await page.locator('.creator').first().waitFor()
  await page.getByTitle(/Demo Mode/).click()
  await expect(page.getByText('Подключите YouTube API', { exact: true }).first()).toBeVisible()
  await expect(page.locator('.creator')).toHaveCount(0)
  await page.locator('nav a[href="#settings"]').click()
  await page.getByRole('button', { name: 'Вернуться в Demo Mode' }).first().click()
  await page.locator('.preferences').waitFor()
  await page.getByRole('button', { name: 'Перейти в Live Mode' }).click()
  await expect(page.locator('.creator')).toHaveCount(0)
})
