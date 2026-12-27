import type { Filters, Person, Sort, Weights } from './types'
export const sortNames: Record<Sort, string> = {
  score: 'По соответствию',
  followers: 'Больше подписчиков',
  views: 'Больше просмотров',
  recent: 'Сначала свежие',
  editing: 'Слабый монтаж',
  name: 'По имени',
}
export const factors: Record<keyof Weights, string> = {
  potential: 'Улучшение монтажа',
  format: 'Разговорный формат',
  frequency: 'Регулярность',
  shorts: 'Короткие нарезки',
  product: 'Свой продукт',
  contact: 'Открытая связь',
}
export const stages = [
  'Подготовка параметров',
  'Поиск авторов',
  'Фильтрация',
  'Проверка формата контента',
  'Демонстрационный анализ монтажа',
  'Удаление дубликатов',
  'Формирование результатов',
]
export const number = (n: number | null) => (n === null ? '—' : n.toLocaleString('ru-RU'))
export function day(s: string | null, year = false) {
  if (!s) return '—'
  return new Date(s + 'T12:00')
    .toLocaleDateString('ru-RU', { day: 'numeric', month: 'short', year: year ? 'numeric' : undefined })
    .replace(' г.', '')
}
export function quality(n: number | null) {
  if (n === null) return 'Неизвестно'
  return n >= 70 ? 'Высокое' : n >= 40 ? 'Среднее' : 'Низкое'
}
export function ranked(people: Person[], sort: Sort) {
  function value(x: Person) {
    if (sort === 'score') return x.match.score
    if (sort === 'editing') return x.analysis.editing
    if (sort === 'recent') return x.creator.last
    return x.creator[sort]
  }
  return [...people].sort((a, b) => {
    const x = value(a),
      y = value(b)
    if (x === null || y === null) return Number(x === null) - Number(y === null)
    if (typeof x === 'string')
      return sort === 'name' ? x.localeCompare(String(y), 'ru') : String(y).localeCompare(x)
    return (x - Number(y)) * (sort === 'editing' ? 1 : -1)
  })
}
export function validate(f: Filters) {
  for (const [a, b, label] of [
    [f.min_followers, f.max_followers, 'подписчиков'],
    [f.min_views, f.max_views, 'просмотров'],
  ] as const) {
    if (a !== null && b !== null && a > b) return 'Минимум ' + label + ' больше максимума'
    if ([a, b].some((n) => n !== null && (!Number.isInteger(n) || n < 0 || n > 1e10)))
      return 'Укажите целое число ' + label + ' от 0 до 10 млрд'
  }
  if (!Number.isInteger(f.limit) || f.limit < 1 || f.limit > 150)
    return 'Укажите от 1 до 150 результатов'
  if (f.monthly !== null && (!Number.isInteger(f.monthly) || f.monthly < 1 || f.monthly > 100))
    return 'Укажите от 1 до 100 публикаций в месяц'
  if (!Number.isInteger(f.min_score) || f.min_score < 0 || f.min_score > 100)
    return 'Соответствие должно быть от 0 до 100'
  return ''
}
