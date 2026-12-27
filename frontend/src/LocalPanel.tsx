import { useCallback, useEffect, useState } from 'react'
import { Cpu, Image, LoaderCircle, MessageSquareText, RefreshCw, Square } from 'lucide-react'
import { ResourcePanel } from './Resources'
import { useModelJob } from './useLocalJobs'
import { stage } from './jobs'
import { api } from './api'
import { Select } from './ui'
import {
  localError,
  memory,
  modelState,
  seconds,
  type ControlResult,
  type LocalSettings,
  type LocalStatus,
} from './localData'
import './local.css'

const capabilities: Record<string, string> = {
  completion: 'Текст',
  vision: 'Изображения',
  thinking: 'Рассуждение',
  tools: 'Инструменты',
}
type Pending = 'settings' | 'check' | 'text' | 'image'

export default function LocalPanel() {
  const operation = useModelJob()
  const [settings, set] = useState<LocalSettings>()
  const [status, report] = useState<LocalStatus>()
  const [pending, wait] = useState<Pending>()
  const [issue, fail] = useState('')
  const [result, show] = useState<ControlResult>()
  const [timeout, edit] = useState('')
  const [timing, measure] = useState<number>()
  const check = useCallback(async () => {
    const current = await api<LocalStatus>('local/check', 'POST')
    report(current)
    if (!current.selected)
      fail(
        'Выбранной модели нет среди установленных. Выберите доступную модель или установите её в Ollama.',
      )
  }, [])
  const configure = useCallback(
    async (value?: LocalSettings) => {
      wait(value ? 'settings' : 'check')
      fail('')
      report(undefined)
      show(undefined)
      try {
        const saved = await api<LocalSettings>('local/settings', value ? 'PUT' : 'GET', value)
        set(saved)
        edit(String(saved.timeout))
        if (saved.enabled) await check()
      } catch (error) {
        fail(localError(error))
      } finally {
        wait(undefined)
      }
    },
    [check],
  )
  useEffect(() => {
    void configure()
  }, [configure])

  async function run(kind: 'text' | 'image' | 'check') {
    if (pending) return
    wait(kind)
    fail('')
    const start = performance.now()
    try {
      if (kind !== 'check') {
        show(undefined)
        const answer = await operation.run<ControlResult>(kind)
        show(answer)
        measure(answer.duration_ms)
      }
      await check()
      if (kind === 'check') measure(performance.now() - start)
    } catch (error) {
      if (kind === 'check') report(undefined)
      fail(localError(error))
      measure(performance.now() - start)
    } finally {
      wait(undefined)
    }
  }
  const selected = status?.selected
  const enabled = !!settings?.enabled
  const loading = pending === 'text' || pending === 'image'
  const validTimeout =
    Number.isInteger(Number(timeout)) && Number(timeout) >= 10 && Number(timeout) <= 600
  return (
    <section id="local-ai" tabIndex={-1} className="panel local-settings" aria-label="Локальный ИИ">
      <div className="local-head">
        <h2>
          <Cpu />
          Локальный ИИ
        </h2>
        <span className={'local-status ' + (selected ? 'ready' : '')} role="status">
          {pending ? (
            <>
              <LoaderCircle className="spin" />
              {loading ? (operation.job ? stage(operation.job) : 'Ожидает…') : 'Проверка…'}
            </>
          ) : !settings ? (
            'Нет данных'
          ) : !enabled ? (
            'Выключен'
          ) : selected ? (
            'Ollama ' + status?.version + ' · ' + modelState(selected.loaded)
          ) : status ? (
            'Нет модели'
          ) : (
            'Нет соединения'
          )}
        </span>
        {settings && (
          <button
            className={'btn ' + (!enabled ? 'primary' : '')}
            disabled={!!pending}
            onClick={() => configure({ ...settings, enabled: !enabled })}
          >
            {enabled ? 'Выключить ИИ' : 'Включить ИИ'}
          </button>
        )}
      </div>
      <p>
        Ollama на этом компьютере · 127.0.0.1:11434. Данные YouTube и личные заметки не передаются
        модели.
      </p>
      {issue && (
        <p role="alert" className="issue">
          {issue}
        </p>
      )}
      {!settings && !pending && (
        <button className="btn mt-3" onClick={() => configure()}>
          Повторить подключение
        </button>
      )}
      {settings?.enabled && (
        <>
          <div className="local-grid">
            <div>
              <fieldset disabled={!!pending}>
                <label className="field">
                  Локальная модель
                  <Select
                    label="Локальная модель"
                    value={settings.model}
                    options={{
                      [settings.model]: settings.model,
                      ...Object.fromEntries((status?.models ?? []).map((m) => [m.name, m.name])),
                    }}
                    onChange={(model) => configure({ ...settings, model })}
                  />
                </label>
                <div className="fields">
                  <label>
                    Контекст, токенов
                    <Select
                      label="Контекст, токенов"
                      value={String(settings.context)}
                      options={{ '2048': '2 048', '4096': '4 096', '6144': '6 144' }}
                      onChange={(n) =>
                        configure({ ...settings, context: Number(n) as LocalSettings['context'] })
                      }
                    />
                  </label>
                  <label>
                    Таймаут, сек.
                    <input
                      type="number"
                      min={10}
                      max={600}
                      value={timeout}
                      onChange={(event) => edit(event.target.value)}
                    />
                  </label>
                </div>
                {!validTimeout && <p className="issue">Укажите от 10 до 600 секунд.</p>}
                {timeout !== String(settings.timeout) && (
                  <button
                    className="btn mt-3"
                    disabled={!validTimeout}
                    onClick={() => configure({ ...settings, timeout: Number(timeout) })}
                  >
                    Применить таймаут
                  </button>
                )}
              </fieldset>
              {selected && (
                <p>
                  {selected.capabilities
                    .map((k) => capabilities[k])
                    .filter(Boolean)
                    .join(' · ')}
                  . EditScout не даёт модели доступ к инструментам.
                </p>
              )}
            </div>
            <dl className="local-facts">
              <div>
                <dt>Модель</dt>
                <dd>
                  {[selected?.architecture, selected?.parameters, selected?.quantization]
                    .filter(Boolean)
                    .join(' · ') || '—'}
                </dd>
              </div>
              <div>
                <dt>На диске</dt>
                <dd>{memory(selected?.size)}</dd>
              </div>
              <div>
                <dt>Контекст сейчас / предел</dt>
                <dd>
                  {selected?.active_context?.toLocaleString('ru-RU') ?? '—'} /{' '}
                  {selected?.max_context?.toLocaleString('ru-RU') ?? '—'}
                </dd>
              </div>
              <div>
                <dt>Память модели</dt>
                <dd>{memory(selected?.used_bytes)}</dd>
              </div>
              <div>
                <dt>Из неё в VRAM</dt>
                <dd>{memory(selected?.vram_bytes)}</dd>
              </div>
              <div>
                <dt>Последний запрос</dt>
                <dd>{seconds(timing)}</dd>
              </div>
            </dl>
          </div>
          <div className="conn-actions">
            <button className="btn" disabled={!!pending} onClick={() => run('check')}>
              <RefreshCw />
              Проверить подключение
            </button>
            <button
              className="btn"
              disabled={!!pending || !selected?.capabilities.includes('completion')}
              onClick={() => run('text')}
            >
              <MessageSquareText />
              Тестовый запрос
            </button>
            <button
              className="btn"
              disabled={!!pending || !selected?.capabilities.includes('vision')}
              onClick={() => run('image')}
            >
              <Image />
              Проверить изображение
            </button>
            {loading && (
              <button
                className="btn danger"
                onClick={() => operation.cancel().catch((e) => fail(localError(e)))}
              >
                <Square />
                Отменить запрос
              </button>
            )}
          </div>
          {operation.job?.notices.map((note) => (
            <p key={note}>{note}</p>
          ))}
          {result && (
            <div className="local-result" role="status">
              {'advice' in result.output ? (
                <div>
                  <strong>Ответ модели</strong>
                  <p>{result.output.advice}</p>
                </div>
              ) : (
                <>
                  <img
                    width="134"
                    height="78"
                    alt="Контрольное изображение с двумя фигурами"
                    src="/api/local/control.png"
                  />
                  <div>
                    <strong>Ответ модели</strong>
                    <p>
                      Слева — {result.output.left}. Справа — {result.output.right}.
                    </p>
                  </div>
                </>
              )}
            </div>
          )}
        </>
      )}
      {settings && <ResourcePanel settings={settings} disabled={!!pending} configure={configure} />}
    </section>
  )
}
