import type { Page } from './types'
import {
  Search,
  Star,
  History,
  Database,
  Settings as SettingsIcon,
  PanelLeftOpen,
  PanelLeftClose,
} from 'lucide-react'
export const pages = {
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
export function route(): Page {
  const name = location.hash.slice(1)
  if (name === 'youtube') return 'settings'
  return Object.hasOwn(nav, name) ? (name as Page) : 'search'
}

export function Sidebar({
  page,
  collapsed,
  fold,
  counts,
  version,
  switchMode,
  live = false,
}: {
  page: Page
  collapsed: boolean
  fold: (v: boolean) => void
  counts: { database: number; favorites: number }
  version: string
  switchMode: () => void
  live?: boolean
}) {
  const mode = live ? 'Live Mode' : 'Demo Mode'
  return (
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
        <button
          className={'demo ' + (live ? 'live' : '')}
          title={mode + ' · v' + version}
          onClick={switchMode}
          aria-label={live ? 'Включить Demo Mode' : 'Включить Live Mode'}
        >
          <i />
          <span>{mode}</span>
          <small>v{version}</small>
        </button>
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
  )
}
