import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { LoaderCircle, RefreshCw, Sparkles, Square, Trash2 } from 'lucide-react'
import { useModelJob } from './useLocalJobs'
import { stage } from './jobs'
import { api } from './api'
import { type Phrase } from './liveData'
import { localError, seconds, type LocalSettings } from './localData'
import {
  criteriaError,
  initialCriteria,
  libraryPart,
  reviewDraft,
  suggestionRow,
  words,
  type Criteria,
  type Preview,
  type Row,
  type Source,
} from './queryDraft'
import { IconButton, Select } from './ui'
import './queries.css'

function useSuggestions() {
  const operation = useModelJob()
  const [criteria, set] = useState(initialCriteria)
  const [rows, preview] = useState<Row[]>([])
  const [pending, wait] = useState(false)
  const [message, notify] = useState('')
  const [excluded, remember] = useState<string[]>([])
  const [issue, fail] = useState('')
  const review = reviewDraft(rows, excluded)
  return {
    operation,
    criteria,
    set,
    rows,
    preview,
    pending,
    wait,
    message,
    notify,
    issue,
    fail,
    review,
    remember,
  }
}

export function useQueryDraft() {
  const [source, switchTo] = useState<Source>('library')
  const generated = useSuggestions()
  const combined = useSuggestions()
  return { source, switchTo, ...(source === 'mixed' ? combined : generated) }
}

export function QueryPending({ draft }: { draft: ReturnType<typeof useQueryDraft> }) {
  const { operation, fail } = draft
  return (
    <div className="conn-actions">
      <span role="status">
        <LoaderCircle className="spin" /> {operation.job ? stage(operation.job) : 'Подбираю фразы…'}
      </span>
      <button
        className="btn"
        onClick={() => void operation.cancel().catch((error) => fail(localError(error)))}
      >
        <Square />
        Отменить
      </button>
    </div>
  )
}

export function QueryEditor({
  draft,
  phrases,
  topics,
  close,
  language,
}: {
  draft: ReturnType<typeof useQueryDraft>
  phrases: Phrase[]
  topics: string[]
  close: () => void
  language: (value: string) => void
}) {
  const {
    criteria: c,
    set,
    rows,
    preview,
    pending,
    wait,
    message,
    notify,
    issue,
    fail,
    review,
    remember,
  } = draft
  const mixed = draft.source === 'mixed'
  const [settings, show] = useState<LocalSettings>()
  const [accessError, explain] = useState('')
  const result = useRef<HTMLHeadingElement>(null)
  const reveal = useRef(false)
  useLayoutEffect(() => {
    if (!reveal.current || pending) return
    reveal.current = false
    result.current?.focus({ preventScroll: true })
    result.current?.scrollIntoView({ block: 'start', behavior: 'instant' })
  }, [pending, rows])
  const patch = (change: Partial<Criteria>) => set({ ...c, ...change })
  const valid = criteriaError(c, mixed)
  const library = mixed && !valid ? libraryPart(phrases, c) : []
  const warning =
    valid ||
    (mixed && !library.length
      ? 'Исключения убрали все фразы библиотеки. Измените их или выберите другую тему.'
      : '')
  useEffect(() => {
    let current = true
    api<LocalSettings>('local/settings')
      .then((s) => {
        if (current) show(s)
      })
      .catch((e) => {
        if (current) explain(localError(e))
      })
    return () => {
      current = false
    }
  }, [])
  function edit(i: number, change: Partial<Row>) {
    preview(rows.map((row, j) => (i === j ? { ...row, ...change } : row)))
  }
  async function generate(index?: number) {
    if (pending || warning || !settings?.enabled) return
    wait(true)
    fail('')
    notify('')
    try {
      const count = index === undefined ? c.count - library.length : 1
      const avoid =
        index === undefined
          ? library.map((item) => item.text)
          : rows.map((row) => row.text.trim()).filter(Boolean)
      const exclude = words(c.exclude)
      const response = await draft.operation.run<Preview>('queries', {
        ...c,
        count,
        exclude,
        keywords: words(c.keywords),
        avoid,
      })
      const created = response.items.map((item) => suggestionRow(item))
      if (index === undefined) {
        preview([...created, ...library.map((item) => suggestionRow(item, true))])
        language(c.language)
      } else {
        edit(index, { ...created[0], selected: rows[index].selected })
      }
      remember(exclude)
      notify(
        (index === undefined ? 'ИИ предложил ' + created.length + ' из ' + count : 'Фраза заменена') +
          ' · ' +
          seconds(response.duration_ms) +
          (response.rejected ? ' · Отсеяно ' + response.rejected : ''),
      )
      reveal.current = index === undefined
    } catch (error) {
      fail(localError(error))
    } finally {
      wait(false)
    }
  }
  return (
    <>
      <fieldset disabled={pending} className="ai-criteria">
        <label className="field">
          Тема запроса
          {mixed ? (
            <Select
              label="Тема запроса"
              value={c.topic}
              options={Object.fromEntries(topics.map((t) => [t, t]))}
              onChange={(topic) => patch({ topic })}
            />
          ) : (
            <input
              maxLength={80}
              value={c.topic}
              onChange={(e) => patch({ topic: e.target.value })}
              list="ai-topic-list"
            />
          )}
        </label>
        <datalist id="ai-topic-list">
          {topics.map((t) => (
            <option key={t} value={t} />
          ))}
        </datalist>
        <label className="field">
          Дополнительное описание
          <textarea
            rows={3}
            maxLength={500}
            placeholder="Например, владельцы маленьких кофеен рассказывают о своём опыте"
            value={c.description}
            onChange={(e) => patch({ description: e.target.value })}
          />
        </label>
        <div className="fields">
          <label>
            Язык фраз
            <Select
              label="Язык фраз"
              value={c.language}
              options={mixed ? { ru: 'Русский' } : { ru: 'Русский', en: 'Английский' }}
              onChange={(language) => patch({ language })}
            />
          </label>
          <label>
            Количество фраз
            <input
              type="number"
              min={mixed ? 2 : 1}
              max={25}
              value={c.count || ''}
              onChange={(e) => patch({ count: Number(e.target.value) })}
            />
          </label>
          <label>
            Формат контента
            <input maxLength={70} value={c.format} onChange={(e) => patch({ format: e.target.value })} />
          </label>
          <label>
            Поисковое намерение
            <input maxLength={70} value={c.intent} onChange={(e) => patch({ intent: e.target.value })} />
          </label>
        </div>
        <label className="field">
          Разнообразие
          <Select
            label="Разнообразие"
            value={c.diversity}
            options={{ low: 'Близкие темы', medium: 'Разные ситуации', high: 'Разные направления' }}
            onChange={(diversity) => patch({ diversity })}
          />
        </label>
        <div className="fields">
          <label>
            Ключевые слова
            <input
              placeholder="Через запятую"
              maxLength={500}
              value={c.keywords}
              onChange={(e) => patch({ keywords: e.target.value })}
            />
          </label>
          <label>
            Исключаемые слова
            <input
              placeholder="Через запятую"
              maxLength={500}
              value={c.exclude}
              onChange={(e) => patch({ exclude: e.target.value })}
            />
          </label>
        </div>
        {warning && <p className="issue">{warning}</p>}
      </fieldset>
      <div className="ai-generate">
        <p className="live-hint">
          Только ваши критерии и фразы. Генерация не расходует квоту YouTube.{' '}
          {mixed && !warning
            ? 'Библиотека · ' + library.length + ', ИИ · ' + (c.count - library.length) + '.'
            : ''}
        </p>
        {draft.operation.job?.notices.map((note) => (
          <p className="live-hint" key={note}>
            {note}
          </p>
        ))}
        {accessError && <p className="issue">{accessError}</p>}
        {settings && !settings.enabled && (
          <p className="live-hint">
            Локальный ИИ выключен.{' '}
            <a className="link" href="#settings" onClick={close}>
              Открыть настройки
            </a>
          </p>
        )}
        {settings?.enabled && <span className="live-hint">{settings.model}</span>}
        {!pending && (
          <button
            className="btn"
            disabled={!!warning || !settings?.enabled}
            onClick={() => void generate()}
          >
            <Sparkles />
            {rows.length ? 'Создать заново' : 'Сгенерировать фразы'}
          </button>
        )}
        {issue && (
          <p className="issue" role="alert">
            {issue}
          </p>
        )}
      </div>
      {(rows.length > 0 || message) && (
        <section className="ai-preview">
          <h3 tabIndex={-1} ref={result}>
            Выбрано · {review.queries.length} из {rows.length}
          </h3>
          <p role="status" className="live-hint">
            {message}
          </p>
          <p className="live-hint">
            Проверьте смысл и формулировки. Можно изменить текст прямо в списке.
          </p>
          <fieldset disabled={pending}>
            {rows.map((row, i) => (
              <div className="ai-idea" key={i}>
                <div className="idea-actions">
                  <label>
                    <input
                      type="checkbox"
                      checked={row.selected}
                      onChange={() => edit(i, { selected: !row.selected })}
                      aria-label={'Выбрать фразу ' + (i + 1)}
                    />
                    {row.library ? 'Библиотека' : 'ИИ'} · {row.topic}
                  </label>
                  <IconButton
                    label={'Сгенерировать заново фразу ' + (i + 1)}
                    onClick={() => void generate(i)}
                  >
                    <RefreshCw />
                  </IconButton>
                  <IconButton
                    label={'Удалить фразу ' + (i + 1)}
                    onClick={() => preview(rows.filter((_, n) => n !== i))}
                  >
                    <Trash2 />
                  </IconButton>
                </div>
                <div className="field">
                  <textarea
                    maxLength={200}
                    rows={2}
                    aria-label={'Фраза ' + (i + 1)}
                    value={row.text}
                    onChange={(e) => edit(i, { text: e.target.value })}
                  />
                </div>
                <p className="live-hint">
                  {row.original !== row.text ? 'Изменено вручную. Исходная идея · ' : ''}
                  {row.intent} · {row.reason}
                </p>
              </div>
            ))}
          </fieldset>
          {review.issue && (
            <p className="issue" role="alert">
              {review.issue}
            </p>
          )}
        </section>
      )}
    </>
  )
}
