import { useState } from 'react'
import {
  Settings2,
  Plus,
  Trash2,
  SlidersHorizontal,
  ScanSearch,
  Clock3,
  Pause,
  Play,
  ChevronDown,
  ListFilter,
  Search,
  Power,
  Pencil,
} from 'lucide-react'
import { QueryEditor, QueryPending, useQueryDraft } from './QueryEditor'
import { sources } from './queryDraft'
import { starterPresets } from './searchPresets'
import { IconButton, Modal, Select } from './ui'
import { modes, messages, when, type Mode } from './Connection'
import {
  defaults,
  queryKey,
  cachedSearch,
  type Preset,
  suggest,
  validateOptions,
  type Options,
  type Desk,
  type Plan,
  type Phrase,
  type Spec,
  type Mutate,
} from './liveData'

export const ordering: Record<string, string> = {
  relevance: 'По релевантности',
  date: 'Сначала новые',
  viewCount: 'По просмотрам',
  rating: 'По рейтингу YouTube',
  title: 'По названию',
}
export const lengths: Record<string, string> = {
  any: 'Любая',
  short: 'Меньше 4 мин',
  medium: 'От 4 до 20 мин',
  long: 'Больше 20 мин',
}
export function Parameters({ value: o, apply }: { value: Options; apply: (o: Options) => void }) {
  const set = (patch: Partial<Options>) => apply({ ...o, ...patch })
  return (
    <>
      <div className="fields">
        <label>
          Порядок YouTube
          <Select
            label="Порядок YouTube"
            options={ordering}
            value={o.order}
            onChange={(order) => set({ order })}
          />
        </label>
        <label>
          Длительность
          <Select
            label="Длительность"
            options={lengths}
            value={o.videoDuration}
            onChange={(videoDuration) => set({ videoDuration })}
          />
        </label>
        <label>
          Опубликовано с
          <input
            type="date"
            value={o.publishedAfter || ''}
            onChange={(e) => set({ publishedAfter: e.target.value || null })}
          />
        </label>
        <label>
          До даты, не включая
          <input
            type="date"
            value={o.publishedBefore || ''}
            onChange={(e) => set({ publishedBefore: e.target.value || null })}
          />
        </label>
        <label>
          Язык релевантности
          <input
            maxLength={7}
            placeholder="ru"
            value={o.relevanceLanguage}
            onChange={(e) => set({ relevanceLanguage: e.target.value })}
          />
        </label>
        <label>
          Регион, код страны
          <input
            placeholder="Любой"
            maxLength={2}
            value={o.regionCode || ''}
            onChange={(e) => set({ regionCode: e.target.value.toUpperCase() || null })}
          />
        </label>
        <label>
          Роликов на странице
          <input
            type="number"
            min={1}
            max={50}
            value={o.maxResults || ''}
            onChange={(e) => set({ maxResults: Number(e.target.value) })}
          />
        </label>
      </div>
      <p className="live-hint">
        Даты заданы по UTC. Язык влияет на релевантность, но другие языки тоже могут встречаться. Без
        региона нет дополнительного ограничения по стране.
      </p>
      <p className="live-hint">
        YouTube не предоставляет оценки монтажа, качества съёмки и коммерческой активности. Эти фильтры
        доступны только в деморежиме.
      </p>
      {validateOptions(o) && (
        <p role="alert" className="issue">
          {validateOptions(o)}
        </p>
      )}
    </>
  )
}
function Topics({
  list,
  current,
  select,
}: {
  list: string[]
  current: string[]
  select: (value: string[]) => void
}) {
  return (
    <fieldset>
      <legend>
        Тематики · {current.length} из {list.length}
      </legend>
      <div className="topic-picks">
        <button
          type="button"
          className="link"
          onClick={() => select(current.length === list.length ? [] : list)}
        >
          {current.length === list.length ? 'Снять все' : 'Выбрать все'}
        </button>
        {list.map((t) => (
          <button
            className="btn"
            key={t}
            type="button"
            aria-pressed={current.includes(t)}
            onClick={() =>
              select(current.includes(t) ? current.filter((v) => v !== t) : [...current, t])
            }
          >
            {t}
          </button>
        ))}
      </div>
    </fieldset>
  )
}

function Bundle({
  phrases,
  topics,
  data,
  initial,
  submit,
  close,
  mutate,
}: {
  phrases: Phrase[]
  topics: string[]
  data: Desk
  initial?: Spec
  submit: (s: Spec) => void
  close: () => void
  mutate: Mutate
}) {
  const [chosen, select] = useState(initial?.topics ?? [])
  const [custom, add] = useState(initial?.queries ?? [])
  const [excluded, hide] = useState<string[]>([])
  const [text, type] = useState('')
  const [name, rename] = useState('')
  const [limit, change] = useState(initial?.queries.length ?? 3)
  const [options, update] = useState(initial?.options ?? defaults)
  const [feedback, notify] = useState('')
  const templates = starterPresets(phrases)
  const [editing, replace] = useState('')
  const draft = useQueryDraft()
  const library = draft.source === 'library'
  const queries = library ? suggest(phrases, chosen, excluded, custom, limit) : draft.review.queries
  const spec: Spec = { queries, topics: library ? chosen : draft.review.topics, mode: 'topic', options }
  const valid =
    !!queries.length &&
    !validateOptions(options) &&
    (library
      ? limit > 0 && limit <= 25 && Number.isInteger(limit) && !editing
      : !draft.pending && !draft.review.issue)
  function loadPreset(p: Preset) {
    select(p.spec.topics)
    add(p.spec.queries)
    hide([])
    change(p.spec.queries.length)
    update(p.spec.options)
    rename(p.name)
    type('')
    replace('')
    notify('Набор загружен')
  }
  function insert() {
    const q = text.trim()
    if (!queryKey(q)) return
    if (queries.some((t) => t !== editing && queryKey(t) === queryKey(q))) {
      notify('Эта фраза уже в подборке')
      return
    }
    if (editing) {
      add(queries.map((item) => (item === editing ? q : item)))
      hide([...excluded.filter((v) => v !== q), editing])
    } else {
      add([q, ...custom])
      hide(excluded.filter((v) => v !== q))
    }
    notify('')
    type('')
    replace('')
  }
  return (
    <Modal side title="Подборка запросов" close={close}>
      <div className="column live-form">
        <fieldset disabled={draft.pending}>
          <legend>Источник фраз</legend>
          <div className="topic-picks">
            {(Object.keys(sources) as (keyof typeof sources)[]).map((key) => (
              <button
                type="button"
                className="btn"
                key={key}
                aria-pressed={draft.source === key}
                onClick={() => {
                  draft.switchTo(key)
                  notify('')
                  rename('')
                }}
              >
                {sources[key]}
              </button>
            ))}
          </div>
        </fieldset>
        {library ? (
          <>
            {templates.length > 0 && (
              <div>
                <label className="field">
                  Готовые пресеты
                  <Select
                    label="Готовые пресеты"
                    value={templates.some((p) => p.name === name) ? name : ''}
                    options={{
                      '': 'Выберите подборку',
                      ...Object.fromEntries(templates.map((p) => [p.name, p.name])),
                    }}
                    onChange={(name) => {
                      const preset = templates.find((p) => p.name === name)
                      if (preset) loadPreset(preset)
                      else rename('')
                    }}
                  />
                </label>
                <p className="live-hint">
                  Измените фразы и сохраните свой набор. Запросы о первых выпусках не гарантируют возраст
                  автора или канала, размер аудитории и формат видео.
                </p>
              </div>
            )}
            {data.presets.length > 0 && (
              <details open>
                <summary>Мои наборы</summary>
                {data.presets.map((p) => (
                  <div key={p.name} className="phrase-row">
                    <button className="link" onClick={() => loadPreset(p)}>
                      {p.name} · {p.spec.queries.length}
                    </button>
                    <IconButton
                      label={'Удалить набор ' + p.name}
                      onClick={() => mutate('presets', 'DELETE', p)}
                    >
                      <Trash2 />
                    </IconButton>
                  </div>
                ))}
              </details>
            )}
            <Topics
              list={topics}
              current={chosen}
              select={(next) => {
                select(next)
                add(custom.filter((q) => !phrases.some((p) => p.text === q && !next.includes(p.topic))))
              }}
            />
            <label className="weight">
              Запросов за запуск
              <input
                type="number"
                min="1"
                max="25"
                value={limit || ''}
                onChange={(e) => change(Number(e.target.value))}
              />
            </label>
            <div className="phrase-add">
              <label className="field">
                {editing ? 'Изменить запрос' : 'Своя фраза'}
                <input
                  id="custom-phrase"
                  maxLength={200}
                  placeholder="Добавьте запрос"
                  value={text}
                  onChange={(e) => type(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') {
                      e.preventDefault()
                      insert()
                    }
                  }}
                />
              </label>
              <button className="btn" onClick={insert} disabled={!queryKey(text)}>
                {editing ? (
                  'Заменить'
                ) : (
                  <>
                    <Plus />
                    Добавить
                  </>
                )}
              </button>
            </div>
            {editing && (
              <button
                className="link"
                onClick={() => {
                  type('')
                  replace('')
                }}
              >
                Отменить правку
              </button>
            )}
            <div>
              <h3>Будут отправлены · {queries.length}</h3>
              {!queries.length && <p className="live-hint">Выберите тему или добавьте свою фразу.</p>}
              {queries.map((q) => (
                <div key={q} className="phrase-row">
                  <span className="grow">
                    {q}
                    <small>{phrases.find((p) => p.text === q)?.intent || 'своя фраза'}</small>
                  </span>
                  <IconButton
                    label={'Изменить ' + q}
                    onClick={() => {
                      replace(q)
                      type(q)
                      document.getElementById('custom-phrase')?.focus()
                    }}
                  >
                    <Pencil />
                  </IconButton>
                  <IconButton
                    label={'Исключить ' + q}
                    onClick={() => {
                      hide([...excluded, q])
                      add(custom.filter((t) => t !== q))
                      if (editing === q) {
                        replace('')
                        type('')
                      }
                    }}
                  >
                    <Trash2 />
                  </IconButton>
                </div>
              ))}
              {excluded.length > 0 && (
                <button
                  className="link mt-2"
                  onClick={() => {
                    add([...custom, ...excluded.filter((t) => !phrases.some((p) => p.text === t))])
                    hide([])
                  }}
                >
                  Вернуть исключённые · {excluded.length}
                </button>
              )}
            </div>
          </>
        ) : (
          <QueryEditor
            {...{ draft, phrases, topics, close }}
            language={(relevanceLanguage) => update({ ...options, relevanceLanguage })}
          />
        )}
        <details>
          <summary>Параметры поиска</summary>
          <Parameters value={options} apply={update} />
        </details>
        <div className="phrase-add">
          <label className="field">
            Название набора
            <input value={name} maxLength={50} onChange={(e) => rename(e.target.value)} />
          </label>
          <button
            className="btn"
            disabled={!valid || !name.trim()}
            onClick={async () =>
              notify(
                (await mutate('presets', 'PUT', { name, spec }))
                  ? 'Набор сохранён'
                  : 'Не удалось сохранить набор',
              )
            }
          >
            {data.presets.some((p) => p.name.toLowerCase() === name.trim().toLowerCase())
              ? 'Обновить набор'
              : 'Сохранить набор'}
          </button>
        </div>
        {feedback && <p role="status">{feedback}</p>}
      </div>
      <div className="foot">
        {draft.pending ? (
          <QueryPending fail={draft.fail} />
        ) : (
          <>
            <small className="live-hint grow">
              Поиск · {queries.length} из {data.quota.left.topic} доступных
              <br />
              Прочие · до {queries.length * 2} без повторов
            </small>
            <button className="btn primary" disabled={!valid} onClick={() => submit(spec)}>
              Применить подборку · {queries.length}
            </button>
          </>
        )}
      </div>
    </Modal>
  )
}

function AutoForm({
  initial,
  topics,
  save,
  close,
}: {
  initial: Plan
  topics: string[]
  save: (plan: Plan) => Promise<boolean>
  close: () => void
}) {
  const [p, change] = useState(initial)
  const [error, fail] = useState(false)
  const set = (patch: Partial<Plan>) => change({ ...p, ...patch })
  const valid =
    p.days.length &&
    p.topics.length &&
    p.start &&
    p.end &&
    Number.isInteger(p.count) &&
    Number.isInteger(p.interval) &&
    Number.isInteger(p.limit) &&
    p.limit >= p.count &&
    p.count >= 1 &&
    p.count <= 25 &&
    p.limit <= 100 &&
    p.interval >= 1 &&
    p.interval <= 1440 &&
    !validateOptions(p.options)
  return (
    <Modal side title="Настройки автопоиска" close={close}>
      <div className="column live-form">
        <Topics list={topics} current={p.topics} select={(topics) => set({ topics })} />
        <div>
          <label className="schedule-ai">
            <input
              type="checkbox"
              checked={p.use_ai ?? false}
              onChange={(e) => set({ use_ai: e.target.checked })}
            />
            Подбирать запросы через локальный ИИ
          </label>
          {p.use_ai && (
            <p className="live-hint">
              По одной теме за цикл. Язык фраз русский или английский при выборе en. Если ИИ недоступен,
              используем русскую библиотеку и сообщим об этом в автопоиске. Сохранение не включает
              выключенное расписание.
            </p>
          )}
        </div>
        <fieldset>
          <legend>Рабочие дни</legend>
          <div className="topic-picks">
            {['Пн', 'Вт', 'Ср', 'Чт', 'Пт', 'Сб', 'Вс'].map((day, i) => (
              <button
                className="btn"
                key={day}
                aria-pressed={p.days.includes(i)}
                onClick={() =>
                  set({ days: p.days.includes(i) ? p.days.filter((d) => d !== i) : [...p.days, i] })
                }
              >
                {day}
              </button>
            ))}
          </div>
        </fieldset>
        <div className="fields">
          <label>
            Начало
            <input type="time" value={p.start} onChange={(e) => set({ start: e.target.value })} />
          </label>
          <label>
            Окончание
            <input type="time" value={p.end} onChange={(e) => set({ end: e.target.value })} />
          </label>
          <label>
            Интервал, мин
            <input
              type="number"
              min={1}
              max={1440}
              value={p.interval || ''}
              onChange={(e) => set({ interval: Number(e.target.value) })}
            />
          </label>
          <label>
            Запросов за цикл
            <input
              type="number"
              min={1}
              max={25}
              value={p.count || ''}
              onChange={(e) => set({ count: Number(e.target.value) })}
            />
          </label>
          <label>
            Лимит за сутки
            <input
              type="number"
              min={1}
              max={100}
              value={p.limit || ''}
              onChange={(e) => set({ limit: Number(e.target.value) })}
            />
          </label>
        </div>
        <p className="live-hint">
          Местное время компьютера. Одинаковое начало и окончание означают весь день. Лимит учитывает
          повторы и ограничен бюджетом автопоиска.
        </p>
        <details>
          <summary>Параметры YouTube</summary>
          <Parameters value={p.options} apply={(options) => set({ options })} />
        </details>
        {!valid && (
          <p className="issue">
            Проверьте выбор тем, дней и лимиты. За цикл можно отправить 1–25 фраз в пределах суточного
            лимита.
          </p>
        )}
        {error && (
          <p role="alert">Не удалось сохранить расписание. Проверьте подключение и настройки.</p>
        )}
      </div>
      <div className="foot">
        <button
          className="btn primary"
          disabled={!valid}
          onClick={async () => {
            if (await save(p)) close()
            else fail(true)
          }}
        >
          Сохранить расписание
        </button>
      </div>
    </Modal>
  )
}

export function SearchForms({
  data,
  show,
  phrases,
  mutate,
  run,
  pending,
}: {
  data: Desk
  show: (id: string) => void
  phrases: Phrase[]
  mutate: Mutate
  run: (s: Spec) => void
  pending: boolean
}) {
  const [mode, choose] = useState<Mode>('manual')
  const [q, type] = useState('')
  const [options, update] = useState(defaults)
  const [draft, edit] = useState(defaults)
  const [bundle, set] = useState<Spec>()
  const [modal, open] = useState('')
  const topics = [...new Set(phrases.map((p) => p.topic))]
  const close = () => open('')
  const manual = mode === 'manual'
  const spec: Spec | undefined = manual ? { mode, queries: [q.trim()], topics: [], options } : bundle
  const { schedule, connection: c, quota } = data
  const cached = mode !== 'auto' && spec?.queries[0] && cachedSearch(data, spec)
  const plan = schedule.plan
  const left = quota.left[mode]
  const amount = mode === 'auto' ? plan.count : spec?.queries.length || 0
  const ready =
    !!queryKey(spec?.queries[0] || '') &&
    !pending &&
    !!c.available &&
    !data.active &&
    left >= amount &&
    quota.other_left > 0
  const save = (plan: Plan) => mutate('schedule', 'PUT', plan)
  const state = !plan.enabled
    ? 'Выключен'
    : plan.paused
      ? 'Приостановлен'
      : !schedule.next_run
        ? 'Остановлен'
        : 'Включён'
  return (
    <section className="live-search">
      <div className="seg live-modes">
        {(Object.keys(modes) as Mode[]).map((m) => (
          <button
            key={m}
            aria-pressed={m === mode}
            className={m === mode ? 'active' : ''}
            onClick={() => choose(m)}
          >
            {modes[m]}
          </button>
        ))}
      </div>
      {mode !== 'auto' ? (
        <>
          <form
            className="live-row"
            onSubmit={(e) => {
              e.preventDefault()
              if (ready) run(spec!)
            }}
          >
            {manual ? (
              <div className="search-input">
                <Search />
                <input
                  type="search"
                  aria-label="Запрос YouTube"
                  maxLength={200}
                  placeholder="Например, как я открыл кофейню"
                  value={q}
                  onChange={(e) => type(e.target.value)}
                />
              </div>
            ) : (
              <button className="btn live-bundle" type="button" onClick={() => open('list')}>
                <ListFilter />
                <span>{bundle?.topics.join(', ') || (bundle ? 'Свои фразы' : 'Выбрать тематики')}</span>
                <ChevronDown />
              </button>
            )}
            {manual && (
              <button
                type="button"
                className="btn live-params"
                title="Параметры поиска"
                aria-label="Параметры поиска"
                onClick={() => {
                  edit(options)
                  open('params')
                }}
              >
                <SlidersHorizontal />
                <span>Параметры</span>
              </button>
            )}
            <button className="btn primary launch" disabled={!ready}>
              <ScanSearch />
              Найти на YouTube
            </button>
          </form>
          {cached && (
            <p className="live-hint">
              Есть выдача от {when(cached.started)}.{' '}
              <button className="link" onClick={() => show(cached.id)}>
                Открыть без расхода квоты
              </button>
            </p>
          )}
          {bundle && !manual && (
            <details>
              <summary>Проверить фразы · {bundle.queries.length}</summary>
              {bundle.queries.map((t) => (
                <p key={t}>{t}</p>
              ))}
            </details>
          )}
          <p className="live-hint">
            {amount && spec?.queries[0]
              ? 'План · ' +
                amount +
                ' запр. поиска и до ' +
                amount * 2 +
                ' ед. прочей квоты без повторов. '
              : 'Выберите фразы перед запуском. '}
            Доступно в режиме · {left}.{' '}
            {manual && (
              <>
                Язык · {options.relevanceLanguage}, регион · {options.regionCode || 'любой'}, до{' '}
                {options.maxResults} роликов.
              </>
            )}
          </p>
          {c.available && (left < amount || !quota.other_left) && (
            <p className="issue">
              Недостаточно локального бюджета.{' '}
              <a href="#settings" className="link">
                Проверить квоту
              </a>
            </p>
          )}
        </>
      ) : (
        <div className="auto-summary panel">
          <h3>
            <Clock3 />
            Автопоиск · {state}
          </h3>
          <p>
            Каждые {plan.interval} мин · до {amount} запросов за цикл · до {amount * 2} прочих единиц без
            повторов · до {plan.limit} поисков в сутки · тем {plan.topics.length}
          </p>
          <p>
            Доступно сегодня · {Math.max(0, Math.min(left, plan.limit - quota.used.auto))}. Следующий
            запуск · {schedule.next_run ? when(schedule.next_run) : 'не назначен'}
          </p>
          <p>
            Источник фраз ·{' '}
            {plan.use_ai ? 'локальный ИИ с резервной библиотекой' : 'локальная библиотека'}
          </p>
          {schedule.notice && (
            <p role="status" className="issue">
              {schedule.notice}
            </p>
          )}
          {schedule.reason && <p className="issue">{messages[schedule.reason]}</p>}
          <div className="conn-actions">
            <button className="btn" onClick={() => open('plan')}>
              <Settings2 />
              Настроить
            </button>
            {plan.enabled && (
              <button className="btn" onClick={() => save({ ...plan, paused: !plan.paused })}>
                {plan.paused ? (
                  <>
                    <Play />
                    Возобновить
                  </>
                ) : (
                  <>
                    <Pause />
                    Пауза
                  </>
                )}
              </button>
            )}
            <button
              className={'btn ' + (plan.enabled ? 'danger' : 'primary')}
              disabled={!plan.enabled && !c.available}
              onClick={() => save({ ...plan, enabled: !plan.enabled, paused: false })}
            >
              <Power />
              {plan.enabled ? 'Выключить' : 'Включить автопоиск'}
            </button>
          </div>
          <p className="live-hint">
            Нужен запущенный сервер EditScout. Вкладку можно закрыть. Расписание продолжает работать и в
            деморежиме. Результаты доступны в истории Live.
          </p>
        </div>
      )}
      {modal === 'params' && (
        <Modal title="Параметры поиска" close={close}>
          <Parameters value={draft} apply={edit} />
          <div className="foot">
            <button className="btn" onClick={() => edit(defaults)}>
              Сбросить
            </button>
            <button
              className="btn primary"
              disabled={!!validateOptions(draft)}
              onClick={() => {
                update(draft)
                close()
              }}
            >
              Применить
            </button>
          </div>
        </Modal>
      )}
      {modal === 'list' && (
        <Bundle
          {...{ data, phrases, topics, mutate, close }}
          initial={bundle}
          submit={(s) => {
            set(s)
            close()
          }}
        />
      )}
      {modal === 'plan' && <AutoForm {...{ topics, close, save }} initial={plan} />}
    </section>
  )
}
