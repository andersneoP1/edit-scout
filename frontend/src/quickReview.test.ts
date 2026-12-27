import { expect, it } from 'vitest'
import { keyAction, startingIndex } from './reviewKeys'

it('Сопоставляет обе раскладки и оставляет ввод браузеру', () => {
  const event = {
    code: '',
    key: 'ф',
    altKey: false,
    ctrlKey: false,
    metaKey: false,
    repeat: false,
    isComposing: false,
    defaultPrevented: false,
  }
  expect(keyAction(event, false, false)).toBe('KeyA')
  expect(keyAction({ ...event, key: 'в' }, false, false)).toBe('KeyD')
  expect(keyAction({ ...event, key: 'А' }, false, false)).toBe('KeyF')
  expect(keyAction({ ...event, code: 'KeyB', key: 'и' }, false, false)).toBe('KeyB')
  expect(keyAction({ ...event, key: 'z', repeat: true }, false, false)).toBeUndefined()
  expect(keyAction({ ...event, key: 'z', ctrlKey: true }, false, false)).toBeUndefined()
  expect(keyAction({ ...event, key: ' ' }, false, true)).toBeUndefined()
  expect(keyAction({ ...event, key: 'ArrowLeft' }, true, false)).toBeUndefined()
})
it('Находит публикацию после перестановки закладок и различает повторы', () => {
  const list = [{ clip: 'a' }, { clip: 'b' }, { clip: 'a' }]
  const saved = { index: 2, clip: 'a', open: true, scope: 'database', expires: 1 }
  expect(startingIndex('database', list, saved)).toBe(2)
  expect(startingIndex('database', list.slice(1), saved)).toBe(1)
  expect(startingIndex('favorites', list, saved)).toBe(0)
})
