import { expect, it } from 'vitest'
import {
  criteriaError,
  initialCriteria,
  libraryPart,
  reviewDraft,
  suggestionRow,
  words,
} from './queryDraft'

it('Исключения и границы комбинированного режима', () => {
  expect(words('  зал,дом;  лето ')).toEqual(['зал', 'дом', 'лето'])
  expect(criteriaError({ ...initialCriteria, count: 1 }, true)).toBeTruthy()
  expect(criteriaError({ ...initialCriteria, count: 1 }, false)).toBeUndefined()
  expect(criteriaError({ ...initialCriteria, count: 10.1 }, false)).toBeTruthy()
  expect(criteriaError({ ...initialCriteria, keywords: 'а,'.repeat(16) }, false)).toBeTruthy()
  const row = {
    id: 'x',
    topic: initialCriteria.topic,
    active: true,
    text: 'Как вести своё дело',
    intent: 'Опыт',
  }
  expect(libraryPart([row], { ...initialCriteria, exclude: 'СВОЕ, курс' })).toHaveLength(0)
  expect(libraryPart([row, { ...row, active: false }], initialCriteria)).toHaveLength(1)
})

it('Правки в предпросмотре проверяются только для выбранных строк', () => {
  const first = suggestionRow({ topic: 'Бизнес', text: 'Моё дело', intent: 'Опыт', reason: 'Пример' })
  const other = { ...first, text: 'мое, дело!' }
  expect(reviewDraft([first, other], []).issue).toContain('повторы')
  expect(reviewDraft([first], ['дело']).issue).toContain('исключённые')
  expect(reviewDraft([first, { ...other, selected: false }], [])).toEqual({
    topics: ['Бизнес'],
    queries: ['Моё дело'],
    issue: '',
  })
})
