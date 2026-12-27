import { expect, it } from 'vitest'
import { ranked, number, quality, day } from './format'
import type { Person } from './types'

it('оставляет неизвестные значения в конце при сортировке', () => {
  const blank = {
    analysis: { editing: null },
    creator: { followers: null, last: null },
    match: { score: null },
  } as Person
  const known = {
    analysis: { editing: 0 },
    creator: { followers: 0, last: '2025-03-01' },
    match: { score: 0 },
  } as Person
  for (const key of ['editing', 'followers', 'recent', 'score'] as const)
    expect(ranked([blank, known], key)).toEqual([known, blank])
  expect(number(null)).toBe('—')
  expect(day(null)).toBe('—')
  expect(quality(null)).toBe('Неизвестно')
  expect(quality(0)).toBe('Низкое')
})
