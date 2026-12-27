import { useCallback, useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { MotionConfig } from 'motion/react'
import {
  Search,
  Star,
  CircleHelp,
  PanelLeftClose,
  PanelLeftOpen,
  ScanSearch,
  X,
  LoaderCircle,
  SlidersHorizontal,
  Tag,
  Video,
  Download,
  Database,
  History,
  Settings as SettingsIcon,
  RotateCcw,
  Square,
} from 'lucide-react'
import '@fontsource-variable/inter'
import './style.css'
import { api, download, search } from './api'
import type { Filters, Workspace, State, Page, Person, Progress, Settings } from './types'
import { ranked, stages, validate } from './format'
import { IconButton, Modal, Select, Toast, type Update, type Notice } from './ui'
import { NetworkIcon } from './Portrait'
import { Advanced, Followers, Presets, options } from './Filters'
import { Preferences } from './Settings'
import { SearchLog } from './History'
import { Profile } from './Profile'
import { Results } from './Results'

const pages = {
  search: 'Поиск',
  database: 'База блогеров',
  favorites: 'Избранное',
  history: 'История поиска',
  settings: 'Настройки',
}
const nav = {
  search: Search,
  database: Database,
  favorites: Star,
  history: History,
  settings: SettingsIcon,
}
function route(): Page {
  const name = location.hash.slice(1)
  return Object.hasOwn(nav, name) ? (name as Page) : 'search'
}

function App() {
  const [workspace, set] = useState<Workspace>()
  const [error, fail] = useState(false)
  const load = useCallback(async () => {
    fail(false)
    try {
      set(await api<Workspace>('workspace'))
    } catch {
      fail(true)
    }
  }, [])
  useEffect(() => {
    void load()
  }, [load])
  if (!workspace)
    return error ? (
      <div className="empty">
        <h2>Нет связи с локальным сервером</h2>
        <button className="btn" onClick={load}>
          Повторить
        </button>
      </div>
    ) : (
      <div className="skeleton" aria-label="Загрузка">
        <i />
        <i />
        <i />
        <i />
      </div>
    )
  return <Desk initial={workspace} />
}

function Desk({ initial }: { initial: Workspace }) {
  const [data, set] = useState(initial)
  const [page, go] = useState(route)
  const [collapsed, fold] = useState(() => localStorage.getItem('collapsed') === 'true')
  const [filters, apply] = useState(data.settings.filters)
  const [ids, results] = useState(data.results)
  const [view, display] = useState(data.settings.view)
  const [sort, order] = useState(data.settings.sort)
  const [progress, report] = useState<Progress>()
  const [issue, setIssue] = useState('')
  const [profile, inspect] = useState<string>()
  const [help, explain] = useState(false)
  const [notice, tell] = useState<Notice>()
  const emptyLibrary = { dbQuery: '', dbStatus: '', dbTopic: '' }
  const [libraries, changeLibraries] = useState<Record<string, typeof emptyLibrary>>({})
  const { dbQuery, dbStatus, dbTopic } = libraries[page] || emptyLibrary
  const library = (patch: Partial<typeof emptyLibrary>) =>
    changeLibraries((d) => ({ ...d, [page]: { ...emptyLibrary, ...d[page], ...patch } }))
  const [visible, show] = useState<Record<string, number>>({})
  const [generation, bump] = useState(0)
  const controller = useRef<AbortController | null>(null)
  const input = useRef<HTMLInputElement>(null)
  const positions = useRef<Record<string, number>>({})
  const p = data.people.find((item) => item.creator.id === profile)
  const counts = {
    database: data.people.filter((x) => x.state.saved).length,
    favorites: data.people.filter((x) => x.state.favorite).length,
  }
  const navigate = (next: Page) => {
    location.hash = next
  }
  useEffect(() => {
    document.title = (page === 'search' ? 'Поиск блогеров' : pages[page]) + ' · EditScout'
    history.scrollRestoration = 'manual'
    const change = () => {
      positions.current[page] = window.scrollY
      go(route())
      inspect(undefined)
      requestAnimationFrame(() => window.scrollTo(0, positions.current[route()] || 0))
    }
    const key = (e: KeyboardEvent) => {
      if (
        (e.ctrlKey || e.metaKey) &&
        e.key.toLowerCase() === 'k' &&
        !document.querySelector('dialog[open]')
      ) {
        e.preventDefault()
        navigate('search')
        requestAnimationFrame(() => input.current?.focus())
      }
    }
    window.addEventListener('hashchange', change)
    window.addEventListener('keydown', key)
    return () => {
      window.removeEventListener('hashchange', change)
      window.removeEventListener('keydown', key)
    }
  }, [page])
  useEffect(() => {
    if (notice) {
      const t = setTimeout(() => tell(undefined), notice.undo ? 6500 : 3000)
      return () => clearTimeout(t)
    }
  }, [notice])
  function problem(e: unknown) {
    tell({
      message: e instanceof Error && !(e instanceof TypeError) ? e.message : 'Нет связи с сервером',
      error: true,
    })
  }
  const update: Update = async (ids, patch, message, undo) => {
    try {
      const next = await api<Record<string, State>>('candidates', 'PATCH', { ids, ...patch })
      set((d) => ({
        ...d,
        people: d.people.map((x) => (next[x.creator.id] ? { ...x, state: next[x.creator.id] } : x)),
      }))
      if (message) tell({ message, undo })
      return true
    } catch (e) {
      problem(e)
      return false
    }
  }
  async function run(f = filters, simulate = false) {
    if (controller.current) return
    const error = validate(f)
    if (error) {
      tell({ message: error, error: true })
      return
    }
    apply(f)
    setIssue('')
    const job = new AbortController()
    controller.current = job
    report({ stage: 0, processed: 0, total: data.people.length, found: 0 })
    try {
      const result = await search(f, simulate, job.signal, report)
      results(result.ids)
      set((d) => ({ ...d, history: [result.history, ...d.history] }))
      bump((n) => n + 1)
      show((d) => ({ ...d, search: 24 }))
      window.scrollTo(0, 0)
      tell({ message: 'Поиск завершён. Найдено авторов — ' + result.ids.length })
    } catch (e) {
      setIssue(
        job.signal.aborted
          ? 'Поиск остановлен. Предыдущие результаты сохранены.'
          : e instanceof Error && !(e instanceof TypeError)
            ? e.message
            : 'Поиск прерван. Проверьте соединение.',
      )
    } finally {
      controller.current = null
      report(undefined)
    }
  }
  function change(patch: Partial<Filters>) {
    apply({ ...filters, ...patch })
  }
  async function saveSettings(settings?: Settings) {
    try {
      if (settings) await api('settings', 'PUT', settings)
      else await api('reset', 'POST', { confirm: true })
      const fresh = await api<Workspace>('workspace')
      set(fresh)
      apply(fresh.settings.filters)
      results(fresh.results)
      order(fresh.settings.sort)
      display(fresh.settings.view)
      setIssue('')
      positions.current = {}
      show({})
      if (!settings) {
        changeLibraries({})
        fold(false)
        localStorage.removeItem('collapsed')
      }
      tell({ message: settings ? 'Настройки сохранены. Баллы пересчитаны.' : 'Демоданные сброшены' })
      return true
    } catch (e) {
      problem(e)
      return false
    }
  }
  async function removeEntry(id: number) {
    try {
      await api('history/' + id, 'DELETE')
      set((d) => ({ ...d, history: d.history.filter((h) => h.id !== id) }))
      tell({ message: 'Запись удалена' })
    } catch (e) {
      problem(e)
    }
  }
  function open(person: Person) {
    inspect(person.creator.id)
    if (!person.state.viewed) void update([person.creator.id], { viewed: true })
  }
  const filtered = data.people.filter((x) => {
    if (page === 'search') return ids.includes(x.creator.id) && !x.state.excluded
    const c = x.creator
    return (
      (page === 'favorites' ? x.state.favorite : x.state.saved) &&
      (!dbStatus || dbStatus === x.state.status) &&
      (!dbTopic || dbTopic === c.topic) &&
      [c.name, c.username ? '@' + c.username : '', c.topic, x.state.note]
        .join(' ')
        .toLowerCase()
        .includes(dbQuery.trim().toLowerCase())
    )
  })
  const list = ranked(filtered, sort)
  async function exportRows(keys: string[]) {
    try {
      await download(keys)
      tell({ message: 'CSV готов' })
    } catch (e) {
      problem(e)
    }
  }
  return (
    <div className={'layout ' + (collapsed ? 'collapsed' : '')}>
      <aside>
        <a href="#search" className="brand" aria-label="EditScout">
          <img alt="" width="32" height="32" src="/mark.svg" />
          <span>EditScout</span>
        </a>
        <nav aria-label="Основное меню">
          {(Object.keys(nav) as (keyof typeof nav)[]).map((key) => {
            const I = nav[key]
            return (
              <a
                key={key}
                aria-label={pages[key]}
                title={pages[key]}
                href={'#' + key}
                aria-current={page === key ? 'page' : undefined}
              >
                <I />
                <span className="nav-long">{pages[key]}</span>
                <span className="nav-short">
                  {key === 'database' ? 'База' : key === 'history' ? 'История' : pages[key]}
                </span>
                {(key === 'database' || key === 'favorites') && counts[key] > 0 && (
                  <small>{counts[key]}</small>
                )}
              </a>
            )
          })}
        </nav>
        <div className="aside-bottom">
          <div className="demo" title={'Demo Mode · v' + data.version}>
            <i />
            <span>Demo Mode</span>
            <small>v{data.version}</small>
          </div>
          <button
            title={collapsed ? 'Развернуть меню' : 'Свернуть меню'}
            onClick={() => {
              localStorage.setItem('collapsed', String(!collapsed))
              fold(!collapsed)
            }}
          >
            {collapsed ? <PanelLeftOpen /> : <PanelLeftClose />}
            <span>Свернуть меню</span>
          </button>
        </div>
      </aside>
      <main>
        <header className="heading">
          <h1>{page === 'search' ? 'Поиск блогеров' : pages[page]}</h1>
          {page === 'search' && <span className="demo-label">Демо</span>}
          <div className="flex gap-2 items-center">
            {page === 'search' && (
              <Presets
                filters={filters}
                presets={data.presets}
                load={(f) => {
                  apply(f)
                  tell({ message: 'Пресет загружен. Запустите поиск.' })
                }}
                save={(presets) => set((d) => ({ ...d, presets }))}
              />
            )}
            {page === 'database' && (
              <button
                className="btn export"
                aria-label="Экспорт CSV"
                disabled={!list.length}
                onClick={() => exportRows(list.map((x) => x.creator.id))}
              >
                <Download />
                <span>Экспорт </span>CSV
              </button>
            )}
            <IconButton label="Как работает деморежим" onClick={() => explain(true)}>
              <CircleHelp />
            </IconButton>
          </div>
        </header>
        <div className="page" key={page}>
          {page === 'settings' ? (
            <Preferences data={data} save={saveSettings} update={update} />
          ) : page === 'history' ? (
            <SearchLog
              history={data.history}
              remove={removeEntry}
              go={() => navigate('search')}
              repeat={(f) => {
                navigate('search')
                run(f)
              }}
            />
          ) : (
            <>
              {page === 'search' ? (
                <form
                  className="discovery"
                  onSubmit={(e) => {
                    e.preventDefault()
                    run()
                  }}
                >
                  <div className="search-row">
                    <div className="search-input">
                      <Search />
                      <input
                        aria-label="Запрос"
                        ref={input}
                        maxLength={150}
                        placeholder="Имя, никнейм или ключевые слова"
                        value={filters.query}
                        onChange={(e) => change({ query: e.target.value })}
                      />
                      {filters.query ? (
                        <IconButton label="Очистить запрос" onClick={() => change({ query: '' })}>
                          <X />
                        </IconButton>
                      ) : (
                        <kbd>Ctrl K</kbd>
                      )}
                    </div>
                    <div className="seg platforms">
                      {([null, 'Instagram', 'YouTube'] as const).map((platform) => (
                        <button
                          type="button"
                          aria-pressed={filters.platform === platform}
                          key={platform || 'all'}
                          className={filters.platform === platform ? 'active' : ''}
                          onClick={() => change({ platform })}
                        >
                          {platform && <NetworkIcon platform={platform} />}
                          {platform || 'Все'}
                        </button>
                      ))}
                    </div>
                    <button className="btn primary launch" disabled={!!progress}>
                      <ScanSearch />
                      Найти блогеров
                    </button>
                  </div>
                  <div className="filter-row">
                    <Select
                      label="Тематика"
                      value={filters.topic || ''}
                      options={options(data.choices.topic, 'Все тематики')}
                      onChange={(topic) => change({ topic: topic || null })}
                      icon={<Tag />}
                    />
                    <Followers filters={filters} change={change} />
                    <Select
                      label="Монтаж"
                      value={filters.editing || ''}
                      options={options(data.choices.quality, 'Монтаж')}
                      onChange={(editing) => change({ editing: editing || null })}
                      icon={<Video />}
                    />
                    <Advanced
                      filters={filters}
                      choices={data.choices}
                      change={change}
                      defaults={data.defaults.filters}
                      run={run}
                    />
                    <button
                      className="btn ghost"
                      aria-label="Сбросить"
                      title="Сбросить"
                      type="button"
                      onClick={() => {
                        apply(data.defaults.filters)
                        setIssue('')
                      }}
                    >
                      <RotateCcw />
                      Сбросить
                    </button>
                  </div>
                  {issue && (
                    <div role="alert" className="issue">
                      {issue}
                      <button className="link">Повторить</button>
                    </div>
                  )}
                </form>
              ) : (
                <div className="filter-row library">
                  <div className="search-input">
                    <Search />
                    <input
                      placeholder="Имя, никнейм или заметка"
                      aria-label="Поиск по списку"
                      value={dbQuery}
                      onChange={(e) => library({ dbQuery: e.target.value })}
                    />
                  </div>
                  <Select
                    label="Тематика"
                    options={options(data.choices.topic, 'Все тематики')}
                    value={dbTopic}
                    onChange={(dbTopic) => library({ dbTopic })}
                    icon={<Tag />}
                  />
                  <Select
                    label="Статус"
                    options={options(data.choices.status, 'Все статусы')}
                    value={dbStatus}
                    onChange={(dbStatus) => library({ dbStatus })}
                    icon={<SlidersHorizontal />}
                  />
                  <IconButton
                    label="Сбросить фильтры списка"
                    onClick={() => {
                      library(emptyLibrary)
                    }}
                  >
                    <RotateCcw />
                  </IconButton>
                </div>
              )}
              <Results
                key={page + generation}
                visible={visible[page] || 24}
                show={(n) => show({ ...visible, [page]: n })}
                {...{ people: list, page, view, sort, update, open, exportRows }}
                onSort={order}
                onView={display}
                statuses={data.choices.status}
                reset={() => (page === 'search' ? run(data.defaults.filters) : navigate('search'))}
              />
            </>
          )}{' '}
        </div>
      </main>
      {p && (
        <Profile
          p={p}
          weights={data.settings.weights}
          statuses={data.choices.status}
          update={update}
          close={() => inspect(undefined)}
        />
      )}
      {progress && (
        <Modal title="Демонстрационный поиск" close={() => controller.current?.abort()}>
          <div role="status" className="progress">
            <h3>
              <LoaderCircle className="spin" />
              {stages[progress.stage]}
            </h3>
            <progress max={7} value={progress.stage + 1} />
            <div className="flex justify-between">
              <span>
                Обработано {progress.processed} из {progress.total}
              </span>
              <span>Найдено {progress.found}</span>
            </div>
          </div>
          <div className="foot">
            <button className="btn" onClick={() => controller.current?.abort()}>
              <Square />
              Остановить
            </button>
          </div>
        </Modal>
      )}
      {help && (
        <Modal title="Как работает EditScout" close={() => explain(false)}>
          <p>
            В деморежиме доступны {data.people.length} вымышленных авторов. Поиск работает локально, без
            запросов к соцсетям.
          </p>
          <p>
            Число в круге показывает, насколько автору может быть полезен монтаж. От 85 баллов — высокий
            приоритет, от 70 — перспективный автор, от 50 — нужна проверка.
          </p>
          <p>«Просмотры» — среднее по трём примерам. Монтаж оценён по синтетическим признакам.</p>
          <div className="foot">
            <button
              className="btn"
              onClick={() => {
                explain(false)
                navigate('search')
                run(filters, true)
              }}
            >
              Проверить ошибку поиска
            </button>
          </div>
        </Modal>
      )}
      {notice && <Toast notice={notice} close={() => tell(undefined)} />}
    </div>
  )
}
createRoot(document.getElementById('root')!).render(
  <MotionConfig reducedMotion="user">
    <App />
  </MotionConfig>,
)
