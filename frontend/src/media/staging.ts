import { useSyncExternalStore } from 'react'
import { api } from '../api'
import { jobChange } from '../jobs'
import { localError } from '../localData'
import { base, fileProblem } from './format'
import type { Upload, Summary, Attempt, Options } from './types'

export type Staged = {
  key: number
  file: File
  phase: 'waiting' | 'checking' | 'ready' | 'starting' | 'submitted' | 'error'
  loaded: number
  upload?: Upload
  job?: string
  error?: string
  duplicate?: Summary
}
const watchers = new Set<() => void>()
let sequence = 0
let items: Staged[] = []
const reading = new Map<number, AbortController>()
const sources = new Map<string, File>()
let batch = Promise.resolve()
const current = () => items
function subscribe(watcher: () => void) {
  watchers.add(watcher)
  return () => {
    watchers.delete(watcher)
  }
}
export const useStaging = () => useSyncExternalStore(subscribe, current)
function publish(next: Staged[]) {
  items = next
  watchers.forEach((f) => f())
}
function patch(key: number, change: Partial<Staged>) {
  publish(items.map((x) => (x.key === key ? { ...x, ...change } : x)))
}
export function remember(digest: string, file: File) {
  sources.delete(digest)
  sources.set(digest, file)
  if (sources.size > 12) sources.delete(sources.keys().next().value!)
}
export const sourceFor = (digest: string) => sources.get(digest)
export const forget = (digest: string) => sources.delete(digest)

export function transfer(file: File, signal: AbortSignal, progress?: (bytes: number) => void) {
  return new Promise<Upload>((resolve, reject) => {
    const issue = fileProblem(file)
    if (issue) return reject(Error(issue))
    if (signal.aborted) return reject(Error('Передача отменена.'))
    const request = new XMLHttpRequest()
    const abort = () => request.abort()
    request.open('POST', '/api/' + base + 'uploads')
    request.setRequestHeader('Content-Type', 'application/octet-stream')
    request.setRequestHeader('X-EditScout', 'local')
    request.setRequestHeader('X-File-Name', encodeURIComponent(file.name))
    request.responseType = 'json'
    request.upload.onprogress = (e) => progress?.(e.loaded)
    request.onerror = () => reject(Error('Передача прервалась. Проверьте соединение с EditScout.'))
    request.onabort = () => reject(Error('Передача отменена.'))
    request.onload = () => {
      if (request.status === 201 && request.response?.token) resolve(request.response as Upload)
      else reject(Error(request.response?.detail || 'Не удалось прочитать видео.'))
    }
    signal.addEventListener('abort', abort, { once: true })
    request.onloadend = () => signal.removeEventListener('abort', abort)
    request.send(file)
  })
}
export const release = (token: string) => api(base + 'uploads/' + token, 'DELETE')

async function check(key: number) {
  const entry = items.find((x) => x.key === key)
  if (!entry) return
  const controller = new AbortController()
  reading.set(key, controller)
  patch(key, { phase: 'checking', loaded: 0, error: undefined })
  try {
    const upload = await transfer(entry.file, controller.signal, (loaded) => patch(key, { loaded }))
    if (!items.some((x) => x.key === key)) {
      await release(upload.token)
      return
    }
    const same = items.some(
      (x) => x.key !== key && x.phase === 'ready' && x.upload?.digest === upload.digest,
    )
    if (same) {
      await release(upload.token)
      throw Error('Этот файл уже выбран. Содержимое совпадает.')
    }
    remember(upload.digest, entry.file)
    patch(key, { phase: 'ready', upload, loaded: entry.file.size })
  } catch (e) {
    if (!controller.signal.aborted) patch(key, { phase: 'error', error: localError(e) })
  } finally {
    reading.delete(key)
  }
}
export function enqueue(files: File[]) {
  if (items.length + files.length > 12)
    throw Error('Можно выбрать до 12 файлов. Уберите обработанные записи из списка.')
  if (!files.length) throw Error('Перетащите файлы с компьютера. Ссылки не поддерживаются.')
  const added: Staged[] = files.map((file) => ({ key: ++sequence, file, phase: 'waiting', loaded: 0 }))
  publish([...items, ...added])
  for (const entry of added) batch = batch.then(() => check(entry.key))
  return added[0].key
}
export async function remove(key: number) {
  const entry = items.find((x) => x.key === key)
  if (!entry || entry.phase === 'starting') return
  reading.get(key)?.abort()
  if (entry.upload && entry.phase === 'ready') await release(entry.upload.token)
  publish(items.filter((x) => x.key !== key))
  if (entry.upload && !items.some((x) => x.upload?.digest === entry.upload?.digest))
    forget(entry.upload.digest)
}
export async function retry(key: number) {
  const prev = items.find((x) => x.key === key)
  if (!prev) return
  await remove(key)
  return enqueue([prev.file])
}
export async function submit(key: number, options: Options, repeat = false) {
  const entry = items.find((x) => x.key === key)
  if (!entry || !entry.upload || entry.phase !== 'ready') return
  const token = entry.upload.token
  patch(key, { phase: 'starting', duplicate: undefined, error: undefined })
  try {
    const res = await api<Attempt>(base + 'uploads/' + token + '/jobs', 'POST', { options, repeat })
    if (res.job) {
      patch(key, { phase: 'submitted', job: res.job.id })
      jobChange()
    } else patch(key, { phase: 'ready', duplicate: res.duplicate })
  } catch (e) {
    const error = localError(e)
    const expired =
      Date.now() / 1000 >= entry.upload.expires || error.includes('недоступен. Выберите исходник')
    patch(key, { phase: expired ? 'error' : 'ready', error })
  }
}
if (typeof window !== 'undefined')
  window.addEventListener('pagehide', (e) => {
    if (e.persisted) return
    for (const item of items) {
      if (item.phase === 'ready' && item.upload) {
        void fetch('/api/' + base + 'uploads/' + item.upload.token, {
          method: 'DELETE',
          keepalive: true,
          headers: { 'X-EditScout': 'local' },
        }).catch(() => {})
      }
    }
    for (const request of reading.values()) request.abort()
  })
