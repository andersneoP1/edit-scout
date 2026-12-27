import { useState } from 'react'
import {
  Bookmark,
  SlidersHorizontal,
  Trash2,
  Plus,
  RotateCcw,
  X,
  Users,
  ChevronDown,
  ArrowRight,
} from 'lucide-react'
import { Select, IconButton, Modal } from './ui'
import { number, day, validate } from './format'
import type { Choices, Filters, Platform, Preset } from './types'
import { api } from './api'
import './filters.css'

export function options(list: string[], label: string) {
  return { '': label, ...Object.fromEntries(list.map((item) => [item, item])) }
}
const flags = {
  subtitles: 'Субтитры',
  inserts: 'Видеовставки',
  shorts: 'Короткие нарезки',
  product: 'Свой продукт',
  contact: 'Публичная связь',
}
function range(min: number | null, max: number | null) {
  if (min !== null && max !== null) return number(min) + ' – ' + number(max)
  return min !== null ? 'От ' + number(min) : max !== null ? 'До ' + number(max) : 'Без ограничений'
}

type Tag = { text: string; reset: Partial<Filters> }
export function tags(f: Filters, full = false) {
  const result: Tag[] = []
  const add = (text: string, reset: Partial<Filters> = {}) => result.push({ text, reset })
  if (full) {
    if (f.query) add('«' + f.query + '»')
    if (f.platform) add(f.platform)
    if (f.topic) add(f.topic)
    if (f.editing) add('Монтаж · ' + f.editing.toLowerCase() + ' качество')
    add('Подписчики · ' + range(f.min_followers, f.max_followers))
  }
  if (!f.platform && (full || f.instagram !== 60))
    add('Instagram ' + f.instagram + '% · YouTube ' + (100 - f.instagram) + '%', { instagram: 60 })
  if (f.min_views !== null || f.max_views !== null)
    add('Просмотры · ' + range(f.min_views, f.max_views), { min_views: null, max_views: null })
  if (f.language) add(f.language, { language: null })
  if (f.days) add('За ' + f.days + ' дн.', { days: null })
  if (f.since) add('С ' + day(f.since, true), { since: null })
  if (f.monthly) add('От ' + f.monthly + ' публ. в месяц', { monthly: null })
  if (f.format) add(f.format, { format: null })
  if (f.filming) add('Съёмка · ' + f.filming.toLowerCase() + ' качество', { filming: null })
  for (const k of Object.keys(flags) as (keyof typeof flags)[])
    if (f[k] !== null) add(flags[k] + ' · ' + (f[k] ? 'есть' : 'нет'), { [k]: null })
  if (f.min_score) add('От ' + f.min_score + ' баллов', { min_score: 0 })
  if (full || f.limit !== 30) add('Лимит · ' + f.limit, { limit: 30 })
  if (f.unseen) add('Только новые', { unseen: false })
  return result
}
type FormProps = { filters: Filters; choices: Choices; change: (patch: Partial<Filters>) => void }
export function Fields({ filters: f, choices, change }: FormProps) {
  const simple = (
    key: 'language' | 'topic' | 'format' | 'editing' | 'filming',
    title: string,
    list: string[],
  ) => (
    <label>
      {title}
      <Select
        label={title}
        value={f[key] || ''}
        options={options(list, 'Любой вариант')}
        onChange={(v) => change({ [key]: v || null })}
      />
    </label>
  )
  function limits(
    title: string,
    min: 'min_followers' | 'min_views',
    max: 'max_followers' | 'max_views',
  ) {
    return (
      <fieldset>
        <legend>{title}</legend>
        <div className="range">
          <input
            aria-label={title + ' от'}
            inputMode="numeric"
            type="number"
            min={0}
            placeholder="От"
            value={f[min] ?? ''}
            onChange={(e) => change({ [min]: e.target.value === '' ? null : +e.target.value })}
          />
          <span>–</span>
          <input
            aria-label={title + ' до'}
            type="number"
            min={0}
            inputMode="numeric"
            placeholder="До"
            value={f[max] ?? ''}
            onChange={(e) => change({ [max]: e.target.value === '' ? null : +e.target.value })}
          />
          <IconButton
            label={title + ' без ограничений'}
            onClick={() => change({ [min]: null, [max]: null })}
          >
            <X />
          </IconButton>
        </div>
      </fieldset>
    )
  }
  return (
    <div className="fields">
      <h3>Аудитория</h3>
      <label>
        Платформы
        <Select
          label="Платформы"
          value={f.platform || ''}
          options={options(['Instagram', 'YouTube'], 'Обе платформы')}
          onChange={(v) => change({ platform: (v as Platform) || null })}
        />
      </label>
      {!f.platform && (
        <label className="ratio">
          <span>Instagram {f.instagram}%</span>
          <span>YouTube {100 - f.instagram}%</span>
          <input
            aria-label="Доля Instagram"
            type="range"
            min="0"
            max="100"
            step="1"
            value={f.instagram}
            onChange={(e) => change({ instagram: +e.target.value })}
          />
        </label>
      )}
      {limits('Подписчики', 'min_followers', 'max_followers')}
      {limits('Просмотры', 'min_views', 'max_views')}
      {simple('language', 'Язык', choices.language)}
      {simple('topic', 'Тематика', choices.topic)}
      <h3>Публикации</h3>
      <label>
        Последний выпуск
        <Select
          label="Последний выпуск"
          value={f.since ? 'since' : String(f.days || '')}
          options={{
            '': 'За всё время',
            '1': 'За сутки',
            '7': 'За 7 дней',
            '14': 'За 14 дней',
            '30': 'За 30 дней',
            '90': 'За 90 дней',
            since: 'С даты…',
          }}
          onChange={(v) =>
            change({
              days: v && v !== 'since' ? +v : null,
              since: v === 'since' ? new Date().toLocaleDateString('sv-SE') : null,
            })
          }
        />
      </label>
      {f.since && (
        <label>
          Начиная с
          <input
            type="date"
            value={f.since}
            onChange={(e) => change({ since: e.target.value || null })}
          />
        </label>
      )}
      <label>
        Публикаций в месяц от
        <input
          type="number"
          min={1}
          max={100}
          placeholder="Любое число"
          value={f.monthly ?? ''}
          onChange={(e) => change({ monthly: e.target.value ? +e.target.value : null })}
        />
      </label>
      {simple('format', 'Формат', choices.format)}
      {simple('editing', 'Качество монтажа', choices.quality)}
      {simple('filming', 'Качество съёмки', choices.quality)}
      {(Object.keys(flags) as (keyof typeof flags)[]).map((k) => (
        <label key={k}>
          {flags[k]}
          <Select
            label={flags[k]}
            options={{ '': 'Неважно', yes: 'Есть', no: 'Нет' }}
            value={f[k] === null ? '' : f[k] ? 'yes' : 'no'}
            onChange={(v) => change({ [k]: v ? v === 'yes' : null })}
          />
        </label>
      ))}
      <h3>Выдача</h3>
      <label>
        Соответствие от 0 до 100
        <input
          type="number"
          min="0"
          max="100"
          value={f.min_score}
          onChange={(e) => change({ min_score: +e.target.value })}
        />
      </label>
      <label>
        Результатов от 1 до 150
        <input
          type="number"
          min="1"
          max="150"
          value={f.limit || ''}
          onChange={(e) => change({ limit: +e.target.value })}
        />
      </label>
      <label className="tick">
        <input
          className="checkbox"
          type="checkbox"
          checked={f.unseen}
          onChange={(e) => change({ unseen: e.target.checked })}
        />
        Исключить просмотренных
      </label>
    </div>
  )
}
export function Advanced({
  filters,
  choices,
  change,
  defaults,
  run,
}: FormProps & { defaults: Filters; run: (f: Filters) => void }) {
  const [draft, edit] = useState<Filters>()
  const items = tags(filters)
  return (
    <>
      <button type="button" className="btn all-filters" onClick={() => edit(filters)}>
        <SlidersHorizontal />
        Все фильтры{items.length > 0 && <b>{items.length}</b>}
      </button>
      {items.length > 0 && (
        <div className="chips">
          {items.map((t) => (
            <button type="button" key={t.text} title="Снять фильтр" onClick={() => change(t.reset)}>
              {t.text}
              <X />
            </button>
          ))}
        </div>
      )}
      {draft && (
        <Modal title="Все фильтры" close={() => edit(undefined)} side>
          <Fields filters={draft} choices={choices} change={(patch) => edit({ ...draft, ...patch })} />
          <div className="sticky-foot">
            {validate(draft) && (
              <p role="alert" className="error">
                {validate(draft)}
              </p>
            )}
            <div className="foot">
              <IconButton
                label="Сбросить параметры"
                onClick={() => edit({ ...defaults, query: draft.query })}
              >
                <RotateCcw />
              </IconButton>
              <button
                className="btn"
                type="button"
                disabled={!!validate(draft)}
                onClick={() => {
                  change(draft)
                  edit(undefined)
                }}
              >
                Применить
              </button>
              <button
                className="btn primary"
                type="button"
                disabled={!!validate(draft)}
                onClick={() => {
                  run(draft)
                  edit(undefined)
                }}
              >
                Найти
                <ArrowRight />
              </button>
            </div>
          </div>
        </Modal>
      )}
    </>
  )
}
const buckets = [
  ['', 'Без ограничений', null, null],
  ['default', '1 000 – 100 000', 1000, 100000],
  ['medium', '10 000 – 50 000', 10000, 50000],
  ['large', 'От 50 000', 50000, null],
] as const
export function Followers({ filters: f, change }: Omit<FormProps, 'choices'>) {
  const selected = buckets.find((b) => b[2] === f.min_followers && b[3] === f.max_followers)
  const list: Record<string, string> = Object.fromEntries(buckets.map((b) => [b[0], b[1]]))
  if (!selected) list.custom = range(f.min_followers, f.max_followers)
  return (
    <Select
      label="Подписчики"
      value={selected?.[0] ?? 'custom'}
      options={list}
      onChange={(key) => {
        const b = buckets.find((b) => b[0] === key)
        if (b) change({ min_followers: b[2], max_followers: b[3] })
      }}
      icon={<Users />}
    />
  )
}

export function Presets({
  presets,
  filters,
  load,
  save,
}: {
  presets: Preset[]
  filters: Filters
  load: (filters: Filters) => void
  save: (presets: Preset[]) => void
}) {
  const [open, show] = useState(false)
  const [name, type] = useState('')
  const [error, fail] = useState('')
  async function change(id?: number) {
    try {
      if (id) {
        await api('presets/' + id, 'DELETE')
        save(presets.filter((p) => p.id !== id))
      } else {
        const p = await api<Preset>('presets', 'POST', { name, filters })
        save([p, ...presets])
        type('')
      }
      fail('')
    } catch (e) {
      fail(e instanceof Error ? e.message : 'Не удалось изменить пресеты')
    }
  }
  return (
    <>
      <button
        className="btn presets"
        onClick={() => {
          fail('')
          show(true)
        }}
        aria-label="Пресеты"
      >
        <Bookmark />
        <span>Пресеты</span>
        <ChevronDown />
      </button>
      {open && (
        <Modal title="Пресеты поиска" close={() => show(false)}>
          <form
            onSubmit={(e) => {
              e.preventDefault()
              change()
            }}
          >
            <label className="field">
              Сохранить текущие параметры
              <input
                value={name}
                maxLength={50}
                onChange={(e) => type(e.target.value)}
                placeholder="Название пресета"
              />
            </label>
            <button className="btn mt-3" disabled={!name.trim()}>
              <Plus />
              Сохранить пресет
            </button>
          </form>
          {error && (
            <p className="error" role="alert">
              {error}
            </p>
          )}
          {presets.length === 0 ? (
            <p>Здесь появятся сохранённые параметры.</p>
          ) : (
            presets.map((p) => (
              <div key={p.id} className="preset-item">
                <button
                  onClick={() => {
                    load(p.filters)
                    show(false)
                  }}
                >
                  {p.name}
                  <small>
                    {tags(p.filters, true)
                      .map((t) => t.text)
                      .join(' · ')}
                  </small>
                </button>
                <IconButton label={'Удалить пресет ' + p.name} onClick={() => change(p.id)}>
                  <Trash2 />
                </IconButton>
              </div>
            ))
          )}
        </Modal>
      )}
    </>
  )
}
