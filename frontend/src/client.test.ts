import { describe, it, expect } from 'vitest'
import { readStream } from './api'
import { ranked, validate, quality } from './format'
import type { Person, Filters } from './types'

function chunks(text: string) {
  const bytes = new TextEncoder().encode(text)
  return new ReadableStream<Uint8Array>({
    start(c) {
      for (const byte of bytes) c.enqueue(new Uint8Array([byte]))
      c.close()
    },
  })
}
describe('Поиск', () => {
  it('собирает поток из частей', async () => {
    const stages: number[] = []
    const result = await readStream(chunks('{"stage":0}\n{"stage":1}\n{"ids":["а"]}\n'), (p) =>
      stages.push(p.stage),
    )
    expect(stages).toEqual([0, 1])
    expect(result.ids).toEqual(['а'])
  })
  it('сообщает о прерывании', async () => {
    await expect(readStream(chunks(''), () => {})).rejects.toThrow('прервано')
    await expect(readStream(chunks('{"error":"Сбой"}\n'), () => {})).rejects.toThrow('Сбой')
  })
  it('проверяет границы', () => {
    const f = {
      min_followers: null,
      max_followers: null,
      min_views: 0,
      max_views: 0,
      limit: 1,
      monthly: null,
      min_score: 0,
    } as Filters
    expect(validate(f)).toBe('')
    for (const diff of [
      { min_views: 3 },
      { monthly: -2 },
      { min_score: 101 },
      { limit: 151 },
      { limit: 0 },
      { min_followers: 100, max_followers: 50 },
    ]) {
      expect(validate({ ...f, ...diff })).toBeTruthy()
    }
  })
  it('различает уровни монтажа', () =>
    expect([39, 40, 69, 70].map(quality)).toEqual(['Низкое', 'Среднее', 'Среднее', 'Высокое']))
})
it('сортирует выдачу без изменения исходных данных', () => {
  const p = (n: number) =>
    ({
      creator: { followers: n, views: n, last: '2026-01-0' + n, name: n === 1 ? 'А' : 'Б' },
      match: { score: n },
      analysis: { editing: n },
    }) as Person
  const people = [p(1), p(2)]
  for (const s of ['score', 'recent', 'followers', 'views'] as const)
    expect(ranked(people, s)[0]).toBe(people[1])
  for (const s of ['name', 'editing'] as const) expect(ranked(people, s)[0]).toBe(people[0])
  expect(people[0].match.score).toBe(1)
})
