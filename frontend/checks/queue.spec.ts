import { test, expect } from '@playwright/test'
import { actions, offline } from '../tests/stand'
import type { Job, Resources } from '../src/jobs'

test('Очередь с реальной Qwen и двумя разными заданиями', async ({ page, request }) => {
  const issues = await offline(page)
  const { button, fit } = actions(page)
  const headers = { 'X-EditScout': 'local' }
  await request.put('/api/local/settings', { headers, data: { enabled: true } })
  const started = await request.post('/api/local/jobs/queries', {
    headers,
    data: { topic: 'Фитнес', count: 15 },
  })
  expect(started.status()).toBe(202)
  const active: Job = await started.json()
  const next = await request.post('/api/local/jobs/text', { headers })
  expect(next.status()).toBe(202)
  const waiting: Job = await next.json()
  await page.goto('/#settings')
  const panel = page.getByRole('region', { name: 'Ресурсы и очередь' })
  await expect(panel.getByText('Очередь · 2')).toBeVisible()
  await fit()
  // Дождёмся следующего обновления панели после окончания четырёхсекундного кэша.
  await page.waitForResponse((r) => r.url().endsWith('/api/local/resources') && r.status() === 200)
  await expect(panel.getByText(/Генерация фраз · \d+ из 15/)).toBeVisible()
  const health: number[] = []
  for (let i = 0; i < 7; i++) {
    const t = performance.now()
    const answer = await request.get('/api/health')
    expect(answer.ok()).toBe(true)
    health.push(performance.now() - t)
  }
  const stats: Resources = await (await request.get('/api/local/resources')).json()
  console.log('health_ms', health.sort((a, b) => a - b).map(Math.round), 'system', stats.system)
  await panel.screenshot({ path: '../.runtime/tests/queue-real.png' })
  await button('Отменить задание Тест текста').click()
  await expect(panel.getByText('Очередь · 1')).toBeVisible()
  const stopped = await request.get('/api/local/jobs/' + waiting.id)
  expect((await stopped.json()).job.status).toBe('cancelled')
  await button('Отменить задание Генерация фраз').click()
  await expect(panel.getByText('Нет активных задач')).toBeVisible()
  expect((await (await request.get('/api/local/jobs/' + active.id)).json()).job.status).toBe('cancelled')
  await button('Тестовый запрос').click()
  await expect(page.locator('.local-result')).toContainText(/[а-я]{3,}/i, { timeout: 130000 })
  expect(issues).toEqual([])
})
