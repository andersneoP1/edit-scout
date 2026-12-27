import { test, expect } from '@playwright/test'
test('Маска, проверка, замена и отключение YouTube в изолированном хранилище', async ({ page }) => {
  const errors: string[] = []
  page.on('pageerror', (e) => errors.push(e.name))
  page.on('request', (r) => {
    if (!r.url().startsWith('http://127.0.0.1:18867/') || r.url().includes('stand-pass'))
      errors.push('network')
  })
  await page.goto('/#youtube')
  const input = page.getByLabel('API-ключ', { exact: true })
  const button = (name: string) => page.getByRole('button', { name, exact: true })
  await expect(input).toHaveAttribute('type', 'password')
  await expect(button('Сохранить')).toBeDisabled()
  await input.fill('stand-pass')
  await button('Проверить подключение').click()
  await expect(page.getByText(/Проверка пройдена/)).toBeVisible()
  await button('Сохранить').click()
  await expect(input).toHaveCount(0)
  await page.reload()
  await button('Заменить ключ').click()
  await expect(page.getByLabel('Новый API-ключ')).toHaveValue('')
  await page.getByLabel('Новый API-ключ').fill('rejected')
  await button('Сохранить').click()
  await expect(page.getByText('Неверный ключ')).toBeVisible()
  await button('Отмена').click()
  await button('Проверить подключение').click()
  await expect(page.getByText(/Поисковая квота не проверялась/)).toBeVisible()
  expect(
    await page.evaluate(() =>
      [document.body.innerHTML, JSON.stringify(localStorage), JSON.stringify(sessionStorage)].some((s) =>
        s.includes('stand-pass'),
      ),
    ),
  ).toBe(false)
  await page.getByLabel('Бюджет · Ручной').fill('22')
  await expect(button('Сохранить бюджет')).toBeDisabled()
  await page.getByLabel('Бюджет · Резерв').fill('8')
  await button('Сохранить бюджет').click()
  await expect(page.getByText('Распределение сохранено')).toBeVisible()
  await button('Отключить').click()
  await page.getByRole('dialog').getByRole('button', { name: 'Отключить', exact: true }).click()
  await expect(input).toHaveValue('')
  expect(errors).toEqual([])
})
