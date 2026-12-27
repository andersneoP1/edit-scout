import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from './api'
import { cancelJob, inProgress, requestJob, type Job } from './jobs'
import { localError } from './localData'

export function useModelJob() {
  const [job, show] = useState<Job>()
  const controller = useRef<AbortController | null>(null)
  useEffect(() => () => controller.current?.abort(), [])
  async function run<T>(kind: Exclude<Job['kind'], 'video'>, body?: unknown) {
    const current = new AbortController()
    controller.current = current
    show(undefined)
    try {
      return await requestJob<T>(kind, show, body, current.signal)
    } finally {
      controller.current = null
    }
  }
  async function cancel() {
    if (job && inProgress(job)) await cancelJob(job.id)
    else controller.current?.abort()
  }
  return { job, run, cancel }
}

export function useVisibleData<T>(path: string, interval: number) {
  const [data, show] = useState<T>()
  const [error, fail] = useState('')
  const revision = useRef(0)
  const invalidate = useCallback(() => {
    revision.current++
  }, [])
  const refresh = useCallback(async () => {
    if (document.hidden) return
    const value = ++revision.current
    try {
      const result = await api<T>(path)
      if (revision.current === value) {
        show(result)
        fail('')
      }
    } catch (error) {
      if (revision.current === value) fail(localError(error))
    }
  }, [path])
  useEffect(() => {
    void refresh()
    const timer = window.setInterval(refresh, interval)
    document.addEventListener('visibilitychange', refresh)
    window.addEventListener('local-job', refresh)
    return () => {
      invalidate()
      clearInterval(timer)
      document.removeEventListener('visibilitychange', refresh)
      window.removeEventListener('local-job', refresh)
    }
  }, [refresh, interval, invalidate])
  return { data, error, refresh }
}
