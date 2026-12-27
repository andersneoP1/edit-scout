import { test as base, expect, type Page } from '@playwright/test'
import { readFile } from 'node:fs/promises'

const test = base.extend<{ workspace: void }>({
  workspace: [
    async ({ page, baseURL, request }, use) => {
      const errors: string[] = []
      page.on('request', (r) => {
        if (new URL(r.url()).origin !== baseURL) errors.push('Внешний запрос ' + r.url())
      })
      page.on('pageerror', (e) => errors.push(e.message))
      page.on('console', (m) => {
        if (m.type() === 'error') errors.push(m.text())
      })
      const reset = await request.post('/api/reset', {
        headers: { 'X-EditScout': 'demo' },
        data: { confirm: true },
      })
      expect(reset.ok()).toBeTruthy()
      await page.goto('/')
      await expect(page.locator('.count')).toHaveText('30')
      await use()
      expect(errors).toEqual([])
    },
    { auto: true },
  ],
})

const btn = (page: Page, name: string) => page.getByRole('button', { name, exact: true }).first()
async function visit(page: Page, hash: string) {
  const link = page.locator('nav a[href="#' + hash + '"]')
  await link.click()
  await expect(link).toHaveAttribute('aria-current', 'page')
}
async function layout(page: Page) {
  await page.evaluate(() => document.fonts.ready)
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth - innerWidth),
  ).toBeLessThanOrEqual(0)
  expect(await page.evaluate(() => document.fonts.check('14px "Inter Variable"', 'Привет'))).toBe(true)
  expect(
    await page
      .locator('img')
      .evaluateAll((images) =>
        images.every((i) => i instanceof HTMLImageElement && i.complete && i.naturalWidth > 0),
      ),
  ).toBeTruthy()
  const spills = await page
    .locator('nav a,.creator,.modal-inner,.metrics,.heading,.preferences,.toolbar,.filter-row,.multi')
    .evaluateAll((nodes) =>
      nodes.filter((e) => e.scrollWidth > e.clientWidth + 2).map((e) => e.className),
    )
  expect(spills).toEqual([])
}

test('Запуск, остановка, ошибка, повтор, пустое состояние и история', async ({ page, request }) => {
  await btn(page, 'Найти блогеров').click()
  await expect(page.locator('.progress')).toBeVisible()
  const duplicate = await request.post('/api/search', {
    headers: { 'X-EditScout': 'demo' },
    data: { filters: {} },
  })
  expect(duplicate.status()).toBe(409)
  await btn(page, 'Остановить').click()
  await expect(page.locator('.issue')).toContainText('остановлен')
  await btn(page, 'Как работает деморежим').click()
  await btn(page, 'Проверить ошибку поиска').click()
  await expect(page.locator('.issue')).toContainText('ошибка')
  await visit(page, 'history')
  await expect(page.locator('.empty')).toBeVisible()
  await visit(page, 'search')
  await page.getByLabel('Запрос').fill('zzzбезсовпадений')
  await btn(page, 'Повторить').click()
  await expect(page.locator('.count')).toHaveText('0')
  await btn(page, 'Сбросить и найти').click()
  await expect(page.locator('.count')).toHaveText('30')
  await visit(page, 'history')
  await expect(page.locator('.log section')).toHaveCount(2)
  await btn(page, 'Повторить').click()
  await expect(page.locator('.progress')).toBeVisible()
  await expect(page.locator('.progress')).toBeHidden()
  await visit(page, 'history')
  await expect(page.locator('.log section')).toHaveCount(3)
  await page.locator('.log .icon').first().click()
  await expect(page.locator('.log section')).toHaveCount(2)
})

test('Параметры поиска, валидация и пресеты', async ({ page }) => {
  await btn(page, 'Все фильтры').click()
  await page.getByLabel('Подписчики от').fill('200000')
  await expect(btn(page, 'Применить')).toBeDisabled()
  await page.getByLabel('Подписчики от').fill('1000')
  await page.getByLabel('Субтитры', { exact: true }).selectOption('no')
  await page.getByLabel('Результатов от 1 до 150').fill('10')
  await page.getByLabel('Доля Instagram').fill('70')
  await btn(page, 'Применить').click()
  await btn(page, 'Пресеты').click()
  await page.getByPlaceholder('Название пресета').fill('Без субтитров')
  await btn(page, 'Сохранить пресет').click()
  await expect(page.locator('.preset-item')).toHaveCount(1)
  await page.keyboard.press('Escape')
  await btn(page, 'Сбросить').click()
  await page.reload()
  await btn(page, 'Пресеты').click()
  await page.locator('.preset-item button').first().click()
  await btn(page, 'Найти блогеров').click()
  await expect(page.locator('.count')).toHaveText('10')
  await expect(page.locator('.creator .badge [aria-label=Instagram]')).toHaveCount(7)
  await btn(page, 'Пресеты').click()
  await btn(page, 'Удалить пресет Без субтитров').click()
  await expect(page.locator('.preset-item')).toHaveCount(0)
})

test('Профиль, анализ, заметка, избранное, статусы и CSV', async ({ page }) => {
  const first = page.locator('.identity').first()
  const name = await first.locator('strong').innerText()
  await first.click()
  await expect(page.locator('.posts button')).toHaveCount(3)
  await page.locator('.posts button').first().click()
  await expect(page.locator('dialog dialog')).toBeVisible()
  await page.keyboard.press('Escape')
  await btn(page, 'Анализ монтажа').click()
  await expect(page.locator('.signals>div')).toHaveCount(14)
  await btn(page, 'Заметки').click()
  await page.locator('textarea').fill('Демо: проверить паузы')
  await page.keyboard.press('Escape')
  await btn(page, 'Сохранить').click()
  await expect(page.locator('dialog')).toHaveCount(0)
  await first.click()
  await page.locator('.profile-actions .primary').click()
  await expect(page.locator('.profile-actions .added')).toBeVisible()
  await page.locator('.profile-actions .fav').click()
  await expect(page.locator('.profile-actions .chosen')).toBeVisible()
  await page.keyboard.press('Escape')
  await page.reload()
  await visit(page, 'favorites')
  await expect(page.locator('.creator')).toHaveCount(1)
  await visit(page, 'database')
  await expect(page.locator('.creator')).toHaveCount(1)
  await page.locator('.creator select').selectOption('Подходит')
  await expect(page.locator('.creator select')).toHaveValue('Подходит')
  await page.getByLabel('Поиск по списку').fill('паузы')
  await expect(page.locator('.creator')).toContainText(name)
  await first.click()
  await btn(page, 'Заметки').click()
  await expect(page.locator('textarea')).toHaveValue('Демо: проверить паузы')
  await page.keyboard.press('Escape')
  const wait = page.waitForEvent('download')
  await btn(page, 'Экспорт CSV').click()
  const file = await wait
  const csv = await readFile(await file.path(), 'utf8')
  expect(csv).toContain(name)
  expect(csv).toContain('Подходит')
  expect(csv).toContain('проверить паузы')
  await page.locator('.creator footer button').last().click()
  await btn(page, 'Удалить из базы').click()
  await btn(page, 'Отмена').click()
  await expect(page.locator('.creator')).toHaveCount(1)
  await page.locator('.creator footer button').last().click()
  await btn(page, 'Удалить из базы').click()
  await btn(page, 'Удалить').click()
  await expect(page.locator('.creator')).toHaveCount(0)
  await visit(page, 'favorites')
  await expect(page.locator('.creator')).toHaveCount(1)
})

test('Массовый выбор, отсутствие дублей, исключения и сортировка', async ({ page }) => {
  await page.getByLabel('Сортировка').selectOption('followers')
  const followers = await page.locator('.metrics div:first-child dd').allTextContents()
  const amounts = followers.map((s) => Number(s.replace(/\s/g, '')))
  expect(amounts).toEqual([...amounts].sort((a, b) => b - a))
  await btn(page, 'Таблица').click()
  for (let i = 0; i < 2; i++) {
    await page.locator('tbody .checkbox').first().check()
    await page.locator('tbody .checkbox').nth(1).check()
    await btn(page, 'Добавить в базу').click()
    await expect(page.locator('.multi')).toBeHidden()
  }
  await visit(page, 'database')
  await expect(page.locator('tbody tr')).toHaveCount(2)
  await page.locator('.select-all input').check()
  await page.getByLabel('Массовый статус').selectOption('Не подходит')
  await expect(page.locator('tbody select').first()).toHaveValue('Не подходит')
  await page.getByLabel('Статус', { exact: true }).selectOption('Новый')
  await expect(page.locator('.empty')).toBeVisible()
  await visit(page, 'search')
  await btn(page, 'Карточки').click()
  await page.locator('.creator footer button').last().click()
  await btn(page, 'Исключить из выдачи').click()
  await expect(page.locator('.count')).toHaveText('29')
  await btn(page, 'Отменить').click()
  await expect(page.locator('.count')).toHaveText('30')
  await visit(page, 'database')
  await btn(page, 'Сбросить фильтры списка').click()
  await page.locator('.select-all input').check()
  await page.locator('.multi .danger').click()
  await page.locator('dialog .destructive').click()
  await expect(page.locator('.count')).toHaveText('0')
})

test('Сохранение настроек, пересчёт и подтверждение сброса', async ({ page }) => {
  const first = page.locator('.score strong').first()
  const initial = await first.innerText()
  await visit(page, 'settings')
  await page.getByLabel('Открытая связь').fill('0')
  await expect(btn(page, 'Сохранить настройки')).toBeDisabled()
  await page.getByLabel('Улучшение монтажа').fill('40')
  await page.getByLabel('Количество результатов').fill('8')
  await btn(page, 'Сохранить настройки').click()
  await expect(page.locator('.toast')).toContainText('пересчитаны')
  await visit(page, 'search')
  await page.reload()
  await expect(page.locator('.count')).toHaveText('8')
  await expect(first).not.toHaveText(initial)
  await visit(page, 'settings')
  await btn(page, 'Сбросить демоданные').click()
  await btn(page, 'Отмена').click()
  await expect(page.getByLabel('Количество результатов')).toHaveValue('8')
  await btn(page, 'Сбросить демоданные').click()
  await btn(page, 'Сбросить всё').click()
  await expect(page.getByLabel('Количество результатов')).toHaveValue('30')
})

test('Клавиатура, сокращённое движение и возврат к длинному списку', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.keyboard.press('Control+k')
  await expect(page.getByLabel('Запрос')).toBeFocused()
  await btn(page, 'Все фильтры').focus()
  await page.keyboard.press('Enter')
  await expect(page.locator('dialog')).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(btn(page, 'Все фильтры')).toBeFocused()
  await page.locator('.more').click()
  await expect(page.locator('.creator')).toHaveCount(30)
  await page.evaluate(() => scrollTo(0, document.body.scrollHeight))
  const y = await page.evaluate(() => scrollY)
  await visit(page, 'database')
  await page.goBack()
  await expect(page.locator('.creator')).toHaveCount(30)
  await expect.poll(() => page.evaluate(() => scrollY)).toBe(y)
  await page.getByTitle('Свернуть меню').click()
  await expect(page.locator('.layout')).toHaveClass(/collapsed/)
  await page.getByTitle('Развернуть меню').click()
  await layout(page)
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
  test.describe(width + '×' + height, () => {
    test.use({ viewport: { width, height }, hasTouch: width < 800 })
    test('Разделы, профиль, фильтры и таблица без переполнения страницы', async ({ page }) => {
      await layout(page)
      await btn(page, 'Все фильтры').click()
      await expect(page.locator('.fields')).toBeVisible()
      await layout(page)
      await page.keyboard.press('Escape')
      await page.locator('.identity').first().click()
      await btn(page, 'Анализ монтажа').click()
      await layout(page)
      await btn(page, 'Закрыть').click()
      await btn(page, 'Таблица').click()
      await layout(page)
      await btn(page, 'Карточки').click()
      await page.locator('.save').first().click()
      await expect(page.locator('.added').first()).toBeVisible()
      await page.locator('.fav').first().click()
      await expect(page.locator('.chosen').first()).toBeVisible()
      for (const hash of ['favorites', 'database', 'history', 'settings', 'search']) {
        await visit(page, hash)
        await layout(page)
      }
    })
  })
}
