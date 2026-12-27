import type { Video } from './liveData'

export const decisions = ['Подходит', 'Не подходит', 'Проверить позже'] as const
export type Decision = (typeof decisions)[number]
export const shortcuts = {
  KeyA: ['A', 'Ф', decisions[0]],
  KeyD: ['D', 'В', decisions[1]],
  KeyS: ['S', 'Ы', decisions[2]],
  KeyF: ['F', 'А', 'Избранное'],
  KeyB: ['B', 'И', 'Добавить в базу'],
  KeyZ: ['Z', 'Я', 'Отменить решение'],
  ArrowLeft: ['←', '', 'Предыдущий'],
  ArrowRight: ['→', '', 'Следующий'],
  Space: ['Пробел', '', 'Плеер, воспроизведение и пауза'],
  Escape: ['Esc', '', 'Выйти из отбора'],
} as const

export type Shortcut = keyof typeof shortcuts

export function keyAction(
  e: Pick<
    KeyboardEvent,
    'code' | 'key' | 'altKey' | 'ctrlKey' | 'metaKey' | 'repeat' | 'isComposing' | 'defaultPrevented'
  >,
  editable: boolean,
  interactive: boolean,
) {
  if (e.altKey || e.ctrlKey || e.metaKey || e.repeat || e.isComposing || e.defaultPrevented || editable)
    return
  const action = (Object.keys(shortcuts) as Shortcut[]).find(
    (code) =>
      code === e.code ||
      code === e.key ||
      (code.startsWith('Key') && shortcuts[code].slice(0, 2).some((k) => k === e.key.toUpperCase())) ||
      (code === 'Space' && e.key === ' '),
  )
  if (interactive && action === 'Space') return
  return action
}

type Position = { scope: string; clip: string; index: number; open: boolean; expires: number }
const key = 'editscout.review.position'

export function position(): Position | undefined {
  try {
    const saved: Position = JSON.parse(sessionStorage.getItem(key) || 'null')
    if (
      saved &&
      typeof saved.scope === 'string' &&
      typeof saved.clip === 'string' &&
      Number.isInteger(saved.index) &&
      saved.expires > Date.now()
    )
      return saved
  } catch {
    /* Хранилище вкладки может быть недоступно. */
  }
}
export function remember(scope: string, items: Video[], index: number, open: boolean) {
  const saved = { scope, clip: items[index].clip, index, open, expires: Date.now() + 86400000 }
  sessionStorage.setItem(key, JSON.stringify(saved))
}
export function clearPosition() {
  sessionStorage.removeItem(key)
}

export function startingIndex(scope: string, items: Pick<Video, 'clip'>[], saved?: Position) {
  if (!saved || scope !== saved.scope) return 0
  if (items[saved.index]?.clip === saved.clip) return saved.index
  return Math.max(
    0,
    items.findIndex((v) => v.clip === saved.clip),
  )
}
