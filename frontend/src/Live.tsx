import { useEffect, useState } from 'react'
import { ConnectionPanel, BudgetPanel, type Access } from './Connection'
import { Unplug } from 'lucide-react'
import { api } from './api'
import { Sidebar, pages, route } from './Sidebar'
import type { Page } from './types'

export function Live({ switchMode }: { switchMode: () => void }) {
  const [page, go] = useState<Page>(route)
  const [collapsed, fold] = useState(() => localStorage.getItem('collapsed') === 'true')
  const [version, set] = useState('')
  const [access, refresh] = useState<Access>()
  const [error, fail] = useState(false)
  useEffect(() => {
    const change = () => go(route())
    window.addEventListener('hashchange', change)
    api<Access>('live/connection')
      .then(refresh)
      .catch(() => fail(true))
    api<{ version: string }>('live/workspace')
      .then((r) => set(r.version))
      .catch(() => set(''))
    return () => window.removeEventListener('hashchange', change)
  }, [])
  useEffect(() => {
    document.title = pages[page] + ' · Live · EditScout'
  }, [page])
  return (
    <div className={'layout ' + (collapsed ? 'collapsed' : '')}>
      <Sidebar
        {...{ page, collapsed, fold, version, switchMode }}
        live
        counts={{ database: 0, favorites: 0 }}
      />
      <main>
        <header className="heading live-heading">
          <h1>{pages[page]}</h1>
          <button className="btn" onClick={switchMode}>
            Live Mode
          </button>
        </header>
        <div className="page">
          {page === 'settings' ? (
            access ? (
              <>
                <div className="flex gap-3 items-center justify-between mb-4 flex-wrap">
                  <h2>Интеграции</h2>
                  <button className="btn" onClick={switchMode}>
                    Вернуться в Demo Mode
                  </button>
                </div>
                <div className="preferences">
                  <ConnectionPanel {...{ access, refresh }} />
                  <BudgetPanel {...{ access, refresh }} />
                </div>
              </>
            ) : (
              <p>{error ? 'Нет связи с локальным сервером' : 'Загрузка…'}</p>
            )
          ) : (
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
          )}
        </div>
      </main>
    </div>
  )
}
