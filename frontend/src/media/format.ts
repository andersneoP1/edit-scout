import type { Options, Depth, Span, Category, Certainty, Format, Summary } from './types'

export const base = 'local/media/'
export const accept = '.mov,.mp4,.webm,.mkv'
export const types: Record<Depth, string> = {
  technical: 'Технический',
  speech: 'С речью',
  full: 'Полный',
}
export const categories: Record<Category, string> = {
  pause: 'Паузы',
  change: 'Изменения',
  issue: 'Проверить',
  idea: 'Идеи',
}
export const certainty: Record<Certainty, string> = { low: 'низкая', medium: 'средняя', high: 'высокая' }
export const formats: Record<Format, string> = {
  json: 'Весь отчёт · JSON',
  md: 'Отчёт · Markdown',
  csv: 'Таймкоды · CSV',
  txt: 'Расшифровка · TXT',
  srt: 'Субтитры · SRT',
}
export const orientation = {
  horizontal: 'Горизонтальное',
  vertical: 'Вертикальное',
  square: 'Квадратное',
}
export const value = (n: number | null | undefined, units = '') =>
  n == null ? '—' : n.toLocaleString('ru-RU', { maximumFractionDigits: 3 }) + units
export const size = (n: number) =>
  n < 1024 ** 2
    ? value(n / 1024, ' КиБ')
    : n < 1024 ** 3
      ? value(n / 1024 ** 2, ' МиБ')
      : value(n / 1024 ** 3, ' ГиБ')
export const created = (s: Summary) =>
  new Date(s.created).toLocaleString('ru-RU', { dateStyle: 'short', timeStyle: 'short' })
export const status = (s: Summary) => (s.status === 'completed' ? 'Завершён' : 'Частичный')
export const reportUrl = (key: string) => '#analysis/report/' + key

function pair(n: number) {
  return String(n).padStart(2, '0')
}
export function clock(t: number, precise = false) {
  const ms = Math.max(0, Math.round(t * 1000))
  const total = Math.floor(ms / 1000)
  const hours = Math.floor(total / 3600)
  const fraction =
    precise && ms % 1000
      ? '.' +
        String(ms % 1000)
          .padStart(3, '0')
          .replace(/0+$/, '')
      : ''
  return (
    (hours ? pair(hours) + ':' : '') +
    pair(Math.floor(total / 60) % 60) +
    ':' +
    pair(total % 60) +
    fraction
  )
}
export const range = (s: Span, exact = false) => clock(s.start, exact) + '–' + clock(s.end, exact)
export function parseClock(raw: string) {
  const parts = raw.trim().replace(',', '.').split(':')
  if (
    parts.length > 3 ||
    parts.some(
      (s, i) =>
        !(i === parts.length - 1 ? /^\d+(\.\d{1,4})?$/ : /^\d+$/).test(s) || (i > 0 && Number(s) >= 60),
    )
  )
    return NaN
  return parts.reduce((acc, text) => acc * 60 + Number(text), 0)
}
export function problem(options: Options, durations: number[]) {
  const { start, end, short_min: min, short_max: max, depth } = options
  if (!Number.isFinite(start) || start < 0 || (end != null && (!Number.isFinite(end) || end <= start)))
    return 'Проверьте начало и конец отрезка. Введите секунды или время в формате ЧЧ:ММ:СС.'
  if (
    durations.some((d) => start >= d || (end ?? d) > d + 0.0005 || (end ?? d) - start < Math.min(0.1, d))
  )
    return 'Отрезок выходит за границы файла или слишком короткий. Проверьте каждое видео.'
  if (
    depth !== 'technical' &&
    (!Number.isInteger(min) || !Number.isInteger(max) || min < 5 || max > 180 || min > max)
  )
    return 'Укажите длительность Shorts от 5 до 180 секунд. Минимум не может превышать максимум.'
  return ''
}
export function fileProblem(file: Pick<File, 'name' | 'size'>) {
  if (!file.size) return 'Файл пуст.'
  return /\.(mov|mp4|mkv|webm)$/i.test(file.name) ? '' : 'Выберите MP4, MOV, MKV или WebM.'
}
export function viewPath(hash: string) {
  const tail = hash.split('/')
  const id = tail[2]
  if (tail[0] === '#analysis' && tail[1] === 'report' && /^[a-f0-9]{32}$/.test(id))
    return { tab: 'report' as const, id }
  const tab = tail[1]
  return {
    tab: tab === 'history' || tab === 'sets' || tab === 'compare' ? tab : ('new' as const),
    id: '',
  }
}
