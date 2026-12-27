import { queryKey, type Phrase } from './liveData'

export type Idea = { text: string; topic: string; intent: string; reason: string }
export type Preview = { items: Idea[]; rejected: number; duration_ms: number; model: string }
export type Row = Idea & { selected: boolean; original: string; library: boolean }
export type Source = 'library' | 'ai' | 'mixed'
export const sources = {
  library: 'Локальная библиотека',
  ai: 'Генерация через ИИ',
  mixed: 'Комбинированный режим',
}
export const initialCriteria = {
  topic: 'Предпринимательство',
  description: '',
  language: 'ru',
  count: 5,
  format: 'Разговорное видео',
  intent: 'Личный опыт',
  diversity: 'medium',
  exclude: '',
  keywords: '',
}
export type Criteria = typeof initialCriteria
export function words(s: string) {
  return s
    .split(/[,;\n]/)
    .map((t) => t.trim())
    .filter(Boolean)
}
function key(s: string) {
  return queryKey(s)
    .replace(/[^\p{L}\p{N}]+/gu, ' ')
    .trim()
}
function forbidden(s: string, exclude: string[]) {
  return exclude.some((term) => (' ' + key(s) + ' ').includes(' ' + key(term) + ' '))
}
export function criteriaError(c: Criteria, mixed: boolean) {
  if (!key(c.topic) || !c.intent.trim() || !c.format.trim()) return 'Укажите тему, формат и намерение.'
  const lists = [words(c.exclude), words(c.keywords)]
  if (
    lists.some((list) => list.length > 15) ||
    lists.flat().some((word) => word.length > 50 || !key(word)) ||
    lists.flat().join('').length > 500
  )
    return 'До 15 слов или фраз через запятую в каждом списке. До 50 знаков в пункте и 500 в сумме.'
  const min = mixed ? 2 : 1
  if (!Number.isInteger(c.count) || c.count < min || c.count > 25)
    return 'Количество фраз от ' + min + ' до 25.'
}
export function libraryPart(phrases: Phrase[], criteria: Criteria): Idea[] {
  return phrases
    .filter((p) => p.active && p.topic === criteria.topic && !forbidden(p.text, words(criteria.exclude)))
    .slice(0, Math.floor(criteria.count / 2))
    .map(({ text, topic, intent }) => ({ text, topic, intent, reason: 'Фраза из локальной библиотеки' }))
}
export function suggestionRow(idea: Idea, library = false): Row {
  return { ...idea, original: idea.text, selected: true, library }
}
export function reviewDraft(rows: Row[], exclude: string[]) {
  const chosen = rows.filter((row) => row.selected)
  const queries = chosen.map((row) => row.text.trim())
  const keys = queries.map(key)
  const topics = [...new Set(chosen.map((r) => r.topic))]
  let issue = ''
  if (keys.some((k) => !k)) issue = 'Заполните пустые фразы или снимите с них выбор.'
  else if (new Set(keys).size !== keys.length) issue = 'Исправьте повторы среди выбранных фраз.'
  else if (queries.some((q) => forbidden(q, exclude)))
    issue = 'В подборке есть исключённые слова. Исправьте фразы или снимите выбор.'
  return { queries, topics, issue }
}
