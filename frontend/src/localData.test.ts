import { it, expect } from 'vitest'
import { localError, memory, modelState, seconds } from './localData'

it('Память, время и загрузка различают ноль и отсутствие наблюдения', () => {
  expect(memory(null)).toBe('—')
  expect(memory(0)).toBe('0 ГиБ')
  expect(seconds(0)).toBe('0 с')
  expect(seconds(undefined)).toBe('—')
  expect(modelState(false)).toBe('Не загружена')
  expect(modelState(null)).toBe('Загрузка неизвестна')
  expect(localError(new TypeError('internal'))).not.toContain('internal')
})
