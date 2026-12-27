import { useState } from 'react'
import {
  Check,
  RotateCcw,
  SlidersHorizontal,
  Weight,
  LayoutGrid,
  Unplug,
  Search,
  TriangleAlert,
} from 'lucide-react'
import { Fields, tags } from './Filters'
import { factors, sortNames, validate } from './format'
import { Modal, Select, type Update } from './ui'
import type { Workspace, Settings, Weights, View, Sort } from './types'
import './settings.css'
import { LocalAI } from './LocalAI'

export function Preferences({
  switchMode,
  data,
  save,
  update,
}: {
  switchMode: () => void
  data: Workspace
  save: (settings?: Settings) => Promise<boolean>
  update: Update
}) {
  const [draft, change] = useState(data.settings)
  const [panel, open] = useState<'filters' | 'reset'>()
  const [form, edit] = useState(draft.filters)
  const [busy, wait] = useState(false)
  const values = Object.values(draft.weights)
  const total = values.reduce((a, b) => a + b, 0)
  const valid = total === 100 && values.every((v) => Number.isInteger(v) && v >= 0 && v <= 100)
  const excluded = data.people.filter((p) => p.state.excluded)
  const f = draft.filters
  async function commit(settings?: Settings) {
    if (busy) return
    wait(true)
    if (await save(settings)) {
      change(settings || data.defaults)
      open(undefined)
    }
    wait(false)
  }
  return (
    <>
      <div className="preferences">
        <div className="column">
          <section className="panel">
            <h2>
              <Search />
              Поиск по умолчанию
            </h2>
            <p>Параметры первой подборки при открытии приложения.</p>
            <div className="fields">
              <label>
                Платформы
                <Select
                  label="Платформы"
                  value={f.platform || ''}
                  options={{ '': 'Обе платформы', Instagram: 'Instagram', YouTube: 'YouTube' }}
                  onChange={(v) =>
                    change({ ...draft, filters: { ...f, platform: (v as typeof f.platform) || null } })
                  }
                />
              </label>
              <label>
                Количество результатов
                <input
                  min={1}
                  max={150}
                  type="number"
                  value={f.limit || ''}
                  onChange={(e) => change({ ...draft, filters: { ...f, limit: +e.target.value } })}
                />
              </label>
              {!f.platform && (
                <label className="ratio">
                  <span>Instagram {f.instagram}%</span>
                  <span>YouTube {100 - f.instagram}%</span>
                  <input
                    type="range"
                    aria-label="Доля Instagram"
                    value={f.instagram}
                    onChange={(e) => change({ ...draft, filters: { ...f, instagram: +e.target.value } })}
                  />
                </label>
              )}
            </div>
            <div className="chips">
              {tags(f, true)
                .filter(
                  (t) =>
                    !t.text.startsWith('Лимит') &&
                    !t.text.includes('YouTube ') &&
                    !['Instagram', 'YouTube'].includes(t.text),
                )
                .map((t, i) => (
                  <span key={i}>{t.text}</span>
                ))}
            </div>
            {validate(f) && (
              <p className="error" role="alert">
                {validate(f)}
              </p>
            )}
            <button
              className="btn"
              onClick={() => {
                edit(f)
                open('filters')
              }}
            >
              <SlidersHorizontal />
              Изменить фильтры
            </button>
          </section>
          <section className="panel">
            <h2>
              <LayoutGrid />
              Отображение
            </h2>
            <div className="fields">
              <label>
                Вид результатов
                <Select
                  label="Вид результатов"
                  value={draft.view}
                  options={{ cards: 'Карточки', table: 'Таблица' }}
                  onChange={(v) => change({ ...draft, view: v as View })}
                />
              </label>
              <label>
                Сортировка
                <Select
                  label="Сортировка по умолчанию"
                  value={draft.sort}
                  options={sortNames}
                  onChange={(v) => change({ ...draft, sort: v as Sort })}
                />
              </label>
            </div>
          </section>
        </div>
        <div className="column">
          <section className="panel">
            <h2>
              <Weight />
              Веса оценки
            </h2>
            <p>
              Измените вклад каждого критерия в общий балл соответствия. Сумма должна быть равна 100%.
            </p>
            {(Object.keys(factors) as (keyof Weights)[]).map((k) => (
              <label className="weight" key={k}>
                {factors[k]}
                <input
                  type="number"
                  value={draft.weights[k] || ''}
                  placeholder="0"
                  aria-label={factors[k]}
                  min={0}
                  max={100}
                  onChange={(e) =>
                    change({ ...draft, weights: { ...draft.weights, [k]: +e.target.value } })
                  }
                />
                %
              </label>
            ))}
            <div className="flex justify-between items-center mt-4">
              <strong className={valid ? 'high' : 'error'} aria-live="polite">
                Сумма весов {total}%
              </strong>
              <button
                className="link"
                onClick={() => change({ ...draft, weights: data.defaults.weights })}
              >
                Вернуть исходные
              </button>
            </div>
          </section>
          <section className="panel">
            <h2>
              <Unplug />
              Интеграции
            </h2>
            <dl className="facts">
              {['Instagram', 'YouTube', 'Ollama'].map((service) => (
                <div key={service}>
                  <dt>{service}</dt>
                  <dd>
                    {service === 'YouTube' ? (
                      <button className="link" onClick={switchMode}>
                        Настроить в Live
                      </button>
                    ) : service === 'Ollama' ? (
                      <button
                        className="link"
                        onClick={() => document.getElementById('local-ai')?.focus()}
                      >
                        К настройкам ИИ
                      </button>
                    ) : (
                      'Не подключён'
                    )}
                  </dd>
                </div>
              ))}
            </dl>
            <button className="btn mt-3" onClick={switchMode}>
              Перейти в Live Mode
            </button>
          </section>
        </div>
      </div>
      <div className="pref-save">
        <p>Новые параметры применятся к текущей выдаче.</p>
        <button
          className="btn primary"
          disabled={busy || !valid || !!validate(f)}
          onClick={() => commit(draft)}
        >
          <Check />
          Сохранить настройки
        </button>
      </div>
      <LocalAI />
      <section className="panel reset">
        <div>
          <h3>EditScout v{data.version} · Demo Mode</h3>
          <p>
            Локальная база · {data.people.length} вымышленных авторов · Исключено {excluded.length}
          </p>
        </div>
        {!!excluded.length && (
          <button
            className="btn"
            onClick={() =>
              update(
                excluded.map((p) => p.creator.id),
                { excluded: false },
                'Исключённые авторы вернутся при следующем поиске',
              )
            }
          >
            Вернуть исключённых
          </button>
        )}
        <button className="btn danger" onClick={() => open('reset')}>
          <RotateCcw />
          Сбросить демоданные
        </button>
      </section>
      {panel === 'filters' && (
        <Modal title="Параметры по умолчанию" side close={() => open(undefined)}>
          <Fields
            filters={form}
            choices={data.choices}
            change={(patch) => edit({ ...form, ...patch })}
          />
          <div className="sticky-foot">
            <p role="alert" className="error">
              {validate(form)}
            </p>
            <div className="foot">
              <button className="btn" onClick={() => edit(data.defaults.filters)}>
                Сбросить
              </button>
              <button
                className="btn primary"
                disabled={!!validate(form)}
                onClick={() => {
                  change({ ...draft, filters: form })
                  open(undefined)
                }}
              >
                Применить
              </button>
            </div>
          </div>
        </Modal>
      )}
      {panel === 'reset' && (
        <Modal title="Сбросить демоданные?" close={() => open(undefined)}>
          <p>
            Все заметки, отобранные авторы, статусы, избранное, пресеты и история будут удалены.
            Настройки вернутся к исходным значениям. Отменить сброс нельзя.
          </p>
          <div className="foot">
            <button className="btn" onClick={() => open(undefined)}>
              Отмена
            </button>
            <button className="btn destructive" disabled={busy} onClick={() => commit()}>
              <TriangleAlert />
              Сбросить всё
            </button>
          </div>
        </Modal>
      )}
    </>
  )
}
