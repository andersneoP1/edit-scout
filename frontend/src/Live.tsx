import { useCallback, useEffect, useRef, useState } from 'react'
import {
  Gauge,
  Unplug,
  History,
  LoaderCircle,
  Square,
  RotateCcw,
  Trash2,
  ArrowRight,
  Clock3,
  CircleHelp,
} from 'lucide-react'
import { ConnectionPanel, BudgetPanel, Policy, messages, modes, when, type Access } from './Connection'
import { api } from './api'
import { Sidebar, pages, route } from './Sidebar'
import { Modal, Toast, type Notice } from './ui'
import { SearchForms, ordering, lengths } from './SearchForms'
import { Cards, Profile, Notes } from './YouTubeResults'
import { QuickLaunch } from './QuickReview'
import { clearPosition, position } from './reviewKeys'
import type { Desk, Spec, Mutate, Video, Entry, Group, Phrase } from './liveData'
import './live.css'
import { LocalAI } from './LocalAI'

const states: Record<string, string> = {
  done: 'Завершён',
  running: 'Идёт поиск',
  failed: 'Ошибка',
  cancelled: 'Остановлен',
  interrupted: 'Прерван',
}
function Summary({ entry: h }: { entry: Entry }) {
  return (
    <div className="live-hint">
      {modes[h.spec.mode]} {h.page ? '· Доп. страница ' : ''}· {when(h.started)} · {states[h.status]} ·
      Фразы {h.completed}/{h.spec.queries.length} · Поиск {h.spent.search} · Прочие {h.spent.other}
      {h.error && h.status === 'failed' && (
        <p role="alert" className="issue">
          {messages[h.error] || 'Поиск прерван'}
        </p>
      )}
    </div>
  )
}
function Journal({
  data,
  show,
  run,
  mutate,
}: {
  data: Desk
  show: (id: string) => void
  run: (spec: Spec) => void
  mutate: Mutate
}) {
  const [deleteEntry, ask] = useState('')
  return (
    <div className="column">
      {!data.history.length && (
        <div className="empty">
          <History />
          <h2>Поисков ещё не было</h2>
          <a className="btn" href="#search">
            К поиску
          </a>
        </div>
      )}
      {data.history.map((h) => {
        const { spec: s } = h
        const o = s.options
        const mode = s.mode === 'auto' ? 'topic' : s.mode
        return (
          <article className="panel note-row" key={h.id}>
            <h3>{s.topics.join(', ') || s.queries[0]}</h3>
            <Summary entry={h} />
            <details>
              <summary>Запросы и параметры</summary>
              {s.queries.map((q) => (
                <p key={q}>{q}</p>
              ))}
              <p className="live-hint">
                Язык · {o.relevanceLanguage} / Регион · {o.regionCode || 'любой'} / Порядок YouTube ·{' '}
                {ordering[o.order]} / Длительность · {lengths[o.videoDuration]} / До {o.maxResults} видео
                / С {o.publishedAfter || 'начала'} до {o.publishedBefore || 'сегодня'}
              </p>
            </details>
            <div className="conn-actions">
              {data.cached.includes(h.id) ? (
                <button className="btn" onClick={() => show(h.id)}>
                  Результаты
                </button>
              ) : (
                h.completed > 0 && <span className="live-hint">Кэш удалён</span>
              )}
              <button
                disabled={!data.connection.available || !!data.active}
                className="btn"
                onClick={() => run({ ...s, mode })}
              >
                <RotateCcw />
                Повторить · {s.queries.length} запр.
              </button>
              <button
                className="btn"
                disabled={h.id === data.active}
                aria-label="Удалить запись"
                onClick={() => ask(h.id)}
              >
                <Trash2 />
              </button>
            </div>
            {(h.page || s.mode === 'auto') && (
              <p className="live-hint">Повтор с первой страницы · {modes[mode]} поиск</p>
            )}
          </article>
        )
      })}
      {deleteEntry && (
        <Modal title="Удалить задание и выдачу?" close={() => ask('')}>
          <p>Сохранённые вручную записи останутся в базе.</p>
          <div className="foot">
            <button className="btn" onClick={() => ask('')}>
              Отмена
            </button>
            <button
              className="btn destructive"
              onClick={async () => {
                await mutate('history/' + deleteEntry, 'DELETE')
                ask('')
              }}
            >
              Удалить
            </button>
          </div>
        </Modal>
      )}
    </div>
  )
}

type Focus = { clip: string; item?: Video; list?: Video[]; index: number }
export function Live({ switchMode }: { switchMode: () => void }) {
  const [page, go] = useState(route)
  const [collapsed, fold] = useState(() => localStorage.getItem('collapsed') === 'true')
  const [data, set] = useState<Desk>()
  const [phrases, library] = useState<Phrase[]>([])
  const [issue, error] = useState(false)
  const [notice, tell] = useState<Notice>()
  const [modal, open] = useState('')
  const [selection, select] = useState(() => {
    const saved = position()
    return saved?.open && saved.scope.startsWith('search/') ? saved.scope.slice(7) : ''
  })
  const [items, results] = useState<{ key: string; groups: Group[] }>()
  const [profile, focus] = useState<Focus>()
  const [notes, tab] = useState(false)
  const [pending, wait] = useState(false)
  const sequence = useRef(0)
  const load = useCallback(async () => {
    const id = ++sequence.current
    try {
      const d = await api<Desk>('live/workspace')
      if (id === sequence.current) {
        set(d)
        error(false)
      }
    } catch {
      if (id === sequence.current) error(true)
    }
  }, [])
  useEffect(() => {
    const change = () => {
      go(route())
      focus(undefined)
      open('')
      tab(false)
      window.scrollTo(0, 0)
    }
    window.addEventListener('hashchange', change)
    void load()
    api<Phrase[]>('live/queries')
      .then(library)
      .catch(() => tell({ error: true, message: 'Не удалось загрузить библиотеку фраз' }))
    return () => window.removeEventListener('hashchange', change)
  }, [load])
  useEffect(() => {
    const timer = window.setInterval(load, data?.active ? 700 : 15000)
    return () => clearInterval(timer)
  }, [load, data?.active])
  useEffect(() => {
    document.title = pages[page] + ' · Live · EditScout'
  }, [page])
  useEffect(() => {
    if (notice) {
      const timer = window.setTimeout(() => tell(undefined), 4000)
      return () => clearTimeout(timer)
    }
  }, [notice])
  const current = data?.history.find((h) => h.id === selection) || data?.history[0]
  const key = current && data?.cached.includes(current.id) ? current.id + '/' + current.completed : ''
  const groups = key && items?.key === key ? items.groups : []
  useEffect(() => {
    let fresh = true
    if (key && page === 'search')
      api<Group[]>('live/results/' + key.split('/')[0])
        .then((groups) => {
          if (fresh) results({ key, groups })
        })
        .catch(() => {
          if (fresh) tell({ error: true, message: 'Выдача недоступна. Повторите поиск.' })
        })
    return () => {
      fresh = false
    }
  }, [key, page])
  function problem(e: unknown) {
    tell({
      error: true,
      message:
        e instanceof TypeError
          ? 'Нет связи с сервером'
          : e instanceof Error
            ? messages[e.message] || e.message
            : 'Ошибка операции',
    })
  }
  const mutate: Mutate = async (path, method, body, message) => {
    try {
      await api('live/' + path, method, body)
      await load()
      if (message) tell({ message })
      return true
    } catch (e) {
      problem(e)
      return false
    }
  }
  function show(id: string) {
    select(id)
    if (page !== 'search') location.hash = 'search'
    window.scrollTo(0, 0)
  }
  async function launch(path: string, spec?: Spec) {
    if (pending) return
    wait(true)
    try {
      const job = await api<{ id: string }>('live/' + path, 'POST', spec)
      await load()
      show(job.id)
    } catch (e) {
      problem(e)
    } finally {
      wait(false)
    }
  }
  function inspect(list: Video[], index: number) {
    const item = list[index]
    focus({ item, list, clip: item.clip, index })
    if (!data?.viewed.includes(item.clip)) void mutate('viewed/' + item.clip, 'PUT')
  }
  function refresh(access: Access) {
    set((d) => d && { ...d, ...access })
    void load()
  }
  const close = () => open('')
  const marks = Object.values(data?.collections || {})
  const counts = {
    database: marks.filter((m) => m.saved).length,
    favorites: marks.filter((m) => m.favorite).length,
  }
  const active = data?.history.find((h) => h.id === data.active)
  const stored = marks.filter((m) => (page === 'database' ? m.saved : m.favorite)).map((m) => m.item)
  const run = (spec: Spec) => launch('search', spec)
  const schedule = data?.schedule.plan
  const title = page === 'search' ? 'Поиск блогеров' : pages[page]
  return (
    <div className={'layout ' + (collapsed ? 'collapsed' : '')}>
      <Sidebar {...{ page, collapsed, fold, counts, switchMode }} version={data?.version || ''} live />
      <main className="live">
        <header className="heading live-heading">
          <h1>{title}</h1>
          <button className="demo-label live-mark" onClick={switchMode} title="Включить деморежим">
            Live<span> Mode</span>
          </button>
          {data && page !== 'settings' && (
            <a
              href="#settings"
              className="btn live-quota"
              title="Локальная оценка остатка общего бюджета поиска"
            >
              <Gauge />
              <span>Осталось</span> {data.quota.remaining}/100
            </a>
          )}
          <button className="icon" aria-label="Условия YouTube" onClick={() => open('policy')}>
            <CircleHelp />
          </button>
        </header>
        <div className="page" key={page}>
          {issue && (
            <div className="issue" role="alert">
              Нет связи с сервером{' '}
              <button className="link" onClick={load}>
                Повторить
              </button>
            </div>
          )}
          {!data && !issue && <p className="live-hint">Загрузка…</p>}
          {data && (
            <>
              {active && (
                <div className="panel live-progress" role="status">
                  <LoaderCircle className="spin" />
                  <div>
                    {modes[active.spec.mode]} · {active.completed}/{active.spec.queries.length} фраз
                  </div>
                  <button className="btn" onClick={() => mutate('stop', 'POST')}>
                    <Square />
                    Остановить
                  </button>
                </div>
              )}
              {page === 'settings' ? (
                <>
                  <div className="flex gap-3 items-center justify-between mb-4 flex-wrap">
                    <h2>Интеграции</h2>
                    <button className="btn" onClick={switchMode}>
                      Вернуться в Demo Mode
                    </button>
                  </div>
                  <div className="preferences">
                    <ConnectionPanel access={data} refresh={refresh} />
                    <BudgetPanel access={data} refresh={refresh} />
                  </div>
                  <LocalAI />
                  <section className="panel reset mt-5">
                    <div>
                      <h3>Очистка данных Live</h3>
                      <p>
                        Удаляет историю, результаты, наборы, настройки расписания, коллекции и ваши
                        заметки. Ключ и бюджет сохраняются.
                      </p>
                      {(data.active || schedule?.enabled) && (
                        <p>Сначала выключите автопоиск и остановите активное задание.</p>
                      )}
                    </div>
                    <button
                      className="btn danger"
                      disabled={!!data.active || schedule?.enabled}
                      onClick={() => open('clear')}
                    >
                      Очистить данные Live
                    </button>
                  </section>
                </>
              ) : page === 'search' ? (
                <>
                  <SearchForms {...{ data, phrases, run, mutate, pending, show }} />
                  {!data.connection.available ? (
                    <div className="empty">
                      <Unplug />
                      <h2>Подключите YouTube API</h2>
                      <p>В Live Mode демоданные не используются.</p>
                      <a className="btn primary" href="#settings">
                        Настроить YouTube
                      </a>
                      <button className="btn" onClick={switchMode}>
                        Вернуться в Demo Mode
                      </button>
                    </div>
                  ) : (
                    !current &&
                    !data.active && (
                      <div className="empty">
                        <History />
                        <h2>Начните с запроса</h2>
                        <p>Здесь появятся каналы и ролики в порядке выдачи YouTube.</p>
                      </div>
                    )
                  )}
                  {data.connection.available && schedule?.enabled && (
                    <a href="#history" className="live-auto">
                      <Clock3 />
                      Автопоиск ·{' '}
                      {schedule.paused
                        ? 'Пауза'
                        : data.schedule.next_run
                          ? when(data.schedule.next_run)
                          : 'Остановлен'}{' '}
                      <ArrowRight />
                    </a>
                  )}
                  {current && (
                    <section className="live-results">
                      <div className="flex items-center justify-between gap-2 flex-wrap">
                        <Summary entry={current} />
                        {groups.some((group) => group.items.length > 0) && (
                          <QuickLaunch
                            key={current.id}
                            scope={'search/' + current.id}
                            items={groups.flatMap((g) => g.items)}
                            {...{ data, mutate }}
                          />
                        )}
                        <a href="#history" className="link">
                          Все задания <ArrowRight />
                        </a>
                      </div>
                      {!key && current.completed > 0 && (
                        <p className="live-hint">
                          Этой выдачи уже нет в кэше. Запрос можно повторить из истории.
                        </p>
                      )}
                      {groups.map((group, i) => (
                        <section className="yt-group" key={key + '-' + i}>
                          <h2>
                            <a
                              target="_blank"
                              rel="noopener"
                              href={
                                'https://www.youtube.com/results?search_query=' +
                                encodeURIComponent(group.query)
                              }
                            >
                              YouTube
                            </a>{' '}
                            · {group.query}
                          </h2>
                          {group.items.length ? (
                            <Cards
                              {...{ data, mutate }}
                              items={group.items}
                              open={(idx) => inspect(group.items, idx)}
                            />
                          ) : (
                            <p className="live-hint">По этой фразе нет результатов.</p>
                          )}
                          {group.next && (
                            <button
                              disabled={pending || !!data.active || !data.connection.available}
                              className="btn mt-4"
                              onClick={() => launch('page/' + current.id + '/' + i)}
                            >
                              Следующая страница · 1 запрос
                            </button>
                          )}
                        </section>
                      ))}
                    </section>
                  )}
                </>
              ) : page === 'history' ? (
                <Journal {...{ data, show, run, mutate }} />
              ) : (
                <>
                  {page === 'database' && (
                    <div className="seg live-modes">
                      <button className={!notes ? 'active' : ''} onClick={() => tab(false)}>
                        Авторы
                      </button>
                      <button className={notes ? 'active' : ''} onClick={() => tab(true)}>
                        Мои заметки
                      </button>
                    </div>
                  )}
                  {page === 'database' && notes ? (
                    <Notes
                      data={data}
                      open={(clip) =>
                        focus({ item: marks.find((m) => m.item.clip === clip)?.item, clip, index: 0 })
                      }
                    />
                  ) : (
                    <>
                      <p className="live-hint mb-5">
                        Ваша подборка авторов. Карточки YouTube хранятся до 28 дней с момента получения.
                        Личные проверки остаются в «Моих заметках».
                      </p>
                      {stored.length ? (
                        <>
                          <QuickLaunch key={page} scope={page} items={stored} {...{ data, mutate }} />
                          <Cards
                            items={stored}
                            {...{ data, mutate }}
                            open={(idx) => inspect(stored, idx)}
                          />
                        </>
                      ) : (
                        <div className="empty">
                          <BookmarkEmpty />
                        </div>
                      )}
                    </>
                  )}
                </>
              )}
            </>
          )}
        </div>
      </main>
      {profile && data && (
        <Profile
          key={profile.clip + '-' + profile.index}
          {...{ data, mutate, clip: profile.clip, item: profile.item }}
          close={() => focus(undefined)}
          next={
            profile.list && profile.index + 1 < profile.list.length
              ? () => inspect(profile.list!, profile.index + 1)
              : undefined
          }
        />
      )}
      {modal === 'policy' && <Policy close={close} />}
      {modal === 'clear' && (
        <Modal title="Очистить данные Live?" close={close}>
          <p>Вы потеряете личные заметки и все сохранённые записи Live. Это необратимо.</p>
          <div className="foot">
            <button className="btn" onClick={close}>
              Отмена
            </button>
            <button
              className="btn destructive"
              onClick={async () => {
                if (await mutate('data', 'DELETE', undefined, 'Данные очищены')) {
                  clearPosition()
                  close()
                  select('')
                  results(undefined)
                }
              }}
            >
              Удалить данные Live
            </button>
          </div>
        </Modal>
      )}
      {notice && <Toast notice={notice} close={() => tell(undefined)} />}
    </div>
  )
}
function BookmarkEmpty() {
  return (
    <>
      <Unplug />
      <h2>Пока нет авторов</h2>
      <a className="btn" href="#search">
        Перейти к поиску
      </a>
    </>
  )
}
