import { expect, it } from 'vitest'
import { stage, inProgress, percent, type Job } from './jobs'
const job: Job = {
  id: '1',
  kind: 'queries',
  profile: 'eco',
  created: '',
  started: null,
  ended: null,
  status: 'running',
  stage: 'Фразы',
  completed: null,
  total: null,
  error: null,
  duration_ms: null,
  notices: [],
  report_id: null,
}
it('Показывает счётчик только при известном объёме работы', () => {
  expect(stage(job)).toBe('Фразы')
  expect(stage({ ...job, completed: 0, total: 10 })).toBe('Фразы · 0 из 10')
  expect(inProgress({ ...job, status: 'pending' })).toBe(true)
  expect(inProgress({ ...job, status: 'interrupted' })).toBe(false)
  expect(stage({ ...job, status: 'cancelled' })).toBe('Отменено')
  expect(percent(null)).toBe('—')
  expect(percent(0)).toBe('0 %')
})
