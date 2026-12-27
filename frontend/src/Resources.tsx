import { useState } from 'react'
import { Activity, LoaderCircle, Square } from 'lucide-react'
import {
  cancelJob,
  inProgress,
  jobNames,
  percent,
  profileNames,
  stage,
  type Job,
  type Resources,
} from './jobs'
import { localError, memory, seconds, type LocalSettings, type Profile } from './localData'
import { useVisibleData } from './useLocalJobs'
import './resources.css'

const descriptions: Record<Profile, string> = {
  eco: 'Меньше нагрузка и объём выборки.',
  balanced: 'Рекомендуем для повседневной работы.',
  maximum: 'Больше подробностей и выше расход памяти.',
}
function mib(value: number | null | undefined) {
  return value == null ? '—' : value.toLocaleString('ru-RU') + ' МиБ'
}
export function QueueList({
  jobs,
  history = 4,
  onOpen,
}: {
  jobs: Job[]
  history?: number
  onOpen?: (id: string) => void
}) {
  const [pending, wait] = useState('')
  const [issue, fail] = useState('')
  const list = jobs.filter(inProgress).sort((a, b) => a.created.localeCompare(b.created))
  const done = jobs.filter((j) => !inProgress(j)).slice(0, history)
  async function cancel(key: string) {
    wait(key)
    fail('')
    try {
      await cancelJob(key)
    } catch (error) {
      fail(localError(error))
    } finally {
      wait('')
    }
  }
  function entry(job: Job) {
    return (
      <li key={job.id}>
        <div className="grow">
          <strong>
            {inProgress(job) && jobNames[job.kind] === job.stage
              ? stage(job)
              : jobNames[job.kind] + ' · ' + stage(job)}
          </strong>
          <small>
            {new Date(job.created).toLocaleTimeString('ru-RU')} · {profileNames[job.profile]}
            {job.duration_ms != null ? ' · ' + seconds(job.duration_ms) : ''}
          </small>
          {job.error && job.status !== 'cancelled' && <p className="issue">{job.error}</p>}
          {job.notices.map((note) => (
            <p key={note}>{note}</p>
          ))}
        </div>
        {job.status === 'running' && <LoaderCircle className="spin" aria-hidden />}
        {inProgress(job) && (
          <button
            className="btn"
            disabled={!!pending}
            aria-label={'Отменить задание ' + jobNames[job.kind]}
            onClick={() => void cancel(job.id)}
          >
            <Square />
            {pending === job.id ? 'Отмена…' : 'Отменить'}
          </button>
        )}
        {onOpen && job.report_id && (
          <button className="link" onClick={() => onOpen(job.report_id!)}>
            К отчёту
          </button>
        )}
      </li>
    )
  }
  return (
    <div className="local-queue">
      <h4>Очередь · {list.length}</h4>
      {list.length ? <ol>{list.map(entry)}</ol> : <p>Нет активных задач</p>}
      {issue && (
        <p className="issue" role="alert">
          {issue}
        </p>
      )}
      {done.length > 0 && (
        <details>
          <summary>Недавние задания · {done.length}</summary>
          <ol>{done.map(entry)}</ol>
        </details>
      )}
    </div>
  )
}

export function ResourcePanel({
  settings,
  disabled,
  configure,
}: {
  settings: LocalSettings
  disabled: boolean
  configure: (s: LocalSettings) => void
}) {
  const { data, error } = useVisibleData<Resources>('local/resources', 5000)
  const s = data?.system
  const gpu = s?.gpu
  const limits = data?.profiles[settings.profile]
  const last = data?.jobs.find(
    (j) => j.status === 'completed' && (j.kind === 'video' || j.kind === 'image'),
  )
  return (
    <section className="resource-panel" aria-label="Ресурсы и очередь">
      <h3>
        <Activity />
        Ресурсы и очередь
      </h3>
      {error && (
        <p role="alert" className="issue">
          {error}
        </p>
      )}
      <fieldset disabled={disabled || !data}>
        <legend>Профиль производительности</legend>
        <div className="topic-picks">
          {(Object.keys(profileNames) as Profile[]).map((profile) => (
            <button
              className="btn"
              key={profile}
              aria-pressed={settings.profile === profile}
              onClick={() => {
                if (data && profile !== settings.profile)
                  configure({ ...settings, profile, context: data.profiles[profile].context })
              }}
            >
              {profileNames[profile]}
            </button>
          ))}
        </div>
        <p>
          {descriptions[settings.profile]}{' '}
          {limits && (
            <>
              Контекст до {Math.min(settings.context, limits.context).toLocaleString('ru-RU')} токенов.
              Профиль применяется к новым заданиям.
            </>
          )}
        </p>
      </fieldset>
      <dl className="system-stats">
        <div>
          <dt>CPU</dt>
          <dd>{percent(s?.cpu)}</dd>
        </div>
        <div>
          <dt>RAM</dt>
          <dd>{s?.ram_total ? memory(s.ram_used) + ' / ' + memory(s.ram_total) : '—'}</dd>
        </div>
        <div>
          <dt>GPU</dt>
          <dd>
            {percent(gpu?.percent)}
            {gpu?.temperature != null ? ' · ' + gpu.temperature + ' °C' : ''}
          </dd>
        </div>
        <div>
          <dt>VRAM</dt>
          <dd>{gpu ? mib(gpu.used_mib) + ' / ' + mib(gpu.total_mib) : '—'}</dd>
        </div>
      </dl>
      <p>
        {gpu?.name || 'Нет показаний NVIDIA'} · Вся система · Последний анализ
        {last?.kind === 'video' ? ' видео' : last?.kind === 'image' ? ' изображения' : ''} ·{' '}
        {seconds(last?.duration_ms)}
      </p>
      {data ? <QueueList jobs={data.jobs} /> : !error && <p role="status">Измеряем загрузку…</p>}
    </section>
  )
}
