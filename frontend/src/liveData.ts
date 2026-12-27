import type { Access, Mode } from './Connection'

export type Options = {
  order: string
  publishedAfter: string | null
  publishedBefore: string | null
  relevanceLanguage: string
  regionCode: string | null
  maxResults: number
  videoDuration: string
}
export const defaults: Options = {
  order: 'relevance',
  publishedAfter: null,
  publishedBefore: null,
  relevanceLanguage: 'ru',
  regionCode: null,
  maxResults: 10,
  videoDuration: 'any',
}
export type Spec = { mode: Mode; topics: string[]; queries: string[]; options: Options }
export type Plan = {
  use_ai?: boolean
  enabled: boolean
  paused: boolean
  topics: string[]
  days: number[]
  start: string
  end: string
  interval: number
  limit: number
  count: number
  options: Options
}
export type Schedule = {
  notice?: string | null
  plan: Plan
  next_run: string | null
  reason: string | null
}
export type Entry = {
  id: string
  spec: Spec
  started: string
  error: string | null
  status: string
  spent: { search: number; other: number }
  page: boolean
  completed: number
}
export type Phrase = { id: string; topic: string; text: string; intent: string; active: boolean }
export type Preset = { name: string; spec: Spec }
export type Video = {
  clip: string
  author: string | null
  name: string | null
  handle: string | null
  channel: string | null
  avatar: string | null
  hidden: boolean | null
  subscribers: string | null
  title: string
  video: string
  published: string | null
  views: string | null
  description: string | null
  duration: string | null
  thumbnail: string | null
  embed: boolean | null
  madeForKids?: boolean | null
  available: boolean
}
export type Group = { query: string; items: Video[]; next: boolean }
export type Observation = {
  editing: string | null
  filming: string | null
  format: string | null
  observations: string[]
  decision: string | null
  note: string
}
export type Review = { updated: string; values: Observation }
export type Mark = { saved: boolean; favorite: boolean; item: Video }
export type Desk = Access & {
  version: string
  history: Entry[]
  schedule: Schedule
  active: string | null
  cached: string[]
  presets: Preset[]
  reviews: Record<string, Review>
  choices: Record<string, string[]>
  collections: Record<string, Mark>
  viewed: string[]
}
export type Mutate = (path: string, method: string, body?: unknown, notice?: string) => Promise<boolean>
export function validateOptions(o: Options) {
  if (o.publishedAfter && o.publishedBefore && o.publishedAfter >= o.publishedBefore)
    return 'Дата начала должна быть раньше даты окончания'
  if (!/^(?:[a-z]{2}|zh-(?:Hans|Hant))$/.test(o.relevanceLanguage))
    return 'Укажите код языка, например ru'
  if (o.regionCode && !/^[A-Z]{2}$/.test(o.regionCode)) return 'Укажите две буквы кода региона'
  if (!Number.isInteger(o.maxResults) || o.maxResults < 1 || o.maxResults > 50)
    return 'На странице может быть от 1 до 50 роликов'
  return ''
}
export function queryKey(text: string) {
  return text
    .normalize('NFKC')
    .toLowerCase()
    .replaceAll('ё', 'е')
    .replace(/[\s.,!?…:;]+/g, ' ')
    .trim()
}
export function canEmbed(v: Pick<Video, 'embed' | 'madeForKids'>) {
  return v.embed === true && v.madeForKids === false
}
export function cachedSearch(desk: Pick<Desk, 'history' | 'cached'>, spec: Spec) {
  const keys = spec.queries.map(queryKey)
  return desk.history.find(
    (h) =>
      h.status === 'done' &&
      !h.page &&
      desk.cached.includes(h.id) &&
      h.spec.queries.length === keys.length &&
      h.spec.queries.every((q, i) => queryKey(q) === keys[i]) &&
      (Object.keys(defaults) as (keyof Options)[]).every((k) => spec.options[k] === h.spec.options[k]),
  )
}
export function suggest(
  phrases: Phrase[],
  topics: string[],
  excluded: string[],
  custom: string[],
  limit: number,
) {
  const available = phrases
    .filter((p) => topics.includes(p.topic) && !excluded.includes(p.text))
    .map((p) => p.text)
  const distinct = new Map<string, string>()
  for (const text of [...custom, ...available]) {
    const key = queryKey(text)
    if (key && !distinct.has(key)) distinct.set(key, text.trim())
  }
  return [...distinct.values()].slice(0, limit)
}
export function duration(value: string | null) {
  if (!value) return '—'
  const parts = /^P(?:(\d+)D)?T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?$/.exec(value)
  if (!parts) return value
  const h = Number(parts[1] || 0) * 24 + Number(parts[2] || 0)
  return (
    (h ? h + ':' : '') +
    (parts[3] || '0').padStart(h ? 2 : 1, '0') +
    ':' +
    (parts[4] || '0').padStart(2, '0')
  )
}
