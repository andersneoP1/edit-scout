import { expect, it } from 'vitest'
import { defaults, validateOptions, duration, suggest } from './liveData'
it('Одна и та же фраза в разном регистре учитывается один раз', () => {
  expect(suggest([], [], [], ['Москва', 'МОСКВА'], 2)).toEqual(['Москва'])
})
it('Длительность сохраняет неизвестность и часы', () => {
  expect(duration(null)).toBe('—')
  expect(duration('PT1H2M3S')).toBe('1:02:03')
  expect(duration('PT35S')).toBe('0:35')
})
it('Русская релевантность без ограничения по региону и корректный период', () => {
  expect(validateOptions(defaults)).toBe('')
  expect(defaults.relevanceLanguage).toBe('ru')
  expect(defaults.regionCode).toBeNull()
  expect(
    validateOptions({ ...defaults, publishedAfter: '2025-01-01', publishedBefore: '2024-01-01' }),
  ).toBeTruthy()
})
it('Выбор тем, исключения, приоритет своих фраз и ограничение', () => {
  const list = ['один', 'два', 'три'].map((text) => ({
    text,
    topic: 'IT',
    intent: 'опыт',
    active: true,
    id: text,
  }))
  expect(suggest(list, ['IT'], ['один'], ['своя', 'два'], 2)).toEqual(['своя', 'два'])
  expect(suggest(list, [], [], [], 4)).toEqual([])
})
