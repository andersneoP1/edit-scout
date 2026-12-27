import { api } from './api'
import type { LocalSettings, Profile } from './localData'

export const profileNames = { eco: 'Экономичный', balanced: 'Сбалансированный', maximum: 'Максимальный' }
export const jobNames = {
  text: 'Тест текста',
  image: 'Анализ изображения',
  queries: 'Генерация фраз',
  video: 'Анализ видео',
}
export const states = {
  pending: 'Ожидает',
  preparing: 'Подготовка',
  running: 'Выполняется',
  completed: 'Завершено',
  cancelled: 'Отменено',
  failed: 'Ошибка',
  interrupted: 'Прервано',
}
export type Job = {
  id: string
  kind: keyof typeof jobNames
  profile: Profile
  created: string
  started: string | null
  ended: string | null
  status: keyof typeof states
  stage: string
  completed: number | null
  total: number | null
  duration_ms: number | null
  error: string | null
  notices: string[]
  report_id: string | null
}
export type Limits = {
  context: LocalSettings['context']
  frames: number
  edge: number
  scene_fps: number
  speech_model: string
  threads: number
  beam: number
}
export type Resources = {
  system: {
    cpu: number | null
    ram_used: number | null
    ram_total: number | null
    rss: number | null
    gpu: {
      name: string
      total_mib: number | null
      used_mib: number | null
      free_mib: number | null
      percent: number | null
      temperature: number | null
    } | null
  }
  profile: Profile
  profiles: Record<Profile, Limits>
  jobs: Job[]
}
export const inProgress = (job: Job) => ['pending', 'running', 'preparing'].includes(job.status)
export function stage(job: Job) {
  const count =
    job.total != null && job.completed != null ? ' · ' + job.completed + ' из ' + job.total : ''
  return inProgress(job) ? job.stage + count : states[job.status]
}
export function percent(n: number | null | undefined) {
  return n == null ? '—' : n.toLocaleString('ru-RU', { maximumFractionDigits: 1 }) + ' %'
}
export const jobChange = () => window.dispatchEvent(new Event('local-job'))
export async function cancelJob(id: string) {
  await api('local/jobs/' + id + '/cancel', 'POST')
  jobChange()
}
export async function requestJob<T>(
  kind: Exclude<Job['kind'], 'video'>,
  observe: (job: Job) => void,
  body?: unknown,
  signal?: AbortSignal,
) {
  let job = await api<Job>('local/jobs/' + kind, 'POST', body)
  jobChange()
  try {
    while (!signal?.aborted) {
      observe(job)
      await new Promise((resolve) =>
        setTimeout(resolve, document.hidden ? 3000 : job.status === 'pending' ? 400 : 700),
      )
      if (signal?.aborted) break
      const current = await api<{ job: Job; result: T | null }>('local/jobs/' + job.id)
      job = current.job
      if (!inProgress(job)) {
        observe(job)
        if (job.status === 'completed' && current.result != null) return current.result
        throw Error(job.error || 'Срок хранения ответа истёк. Запустите задание ещё раз.')
      }
    }
    await cancelJob(job.id)
    throw Error('Запрос отменён.')
  } finally {
    jobChange()
  }
}
