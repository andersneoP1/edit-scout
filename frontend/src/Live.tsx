import { useEffect, useState } from 'react'
import { Unplug } from 'lucide-react'
import { api } from './api'
import { Sidebar, pages, route } from './Sidebar'
import type { Page } from './types'

export function Live({ switchMode }: { switchMode: () => void }) {
  const [page, go] = useState<Page>(route)
  const [collapsed, fold] = useState(() => localStorage.getItem('collapsed') === 'true')
  const [version, set] = useState('')
  useEffect(() => {
    const change = () => go(route())
    window.addEventListener('hashchange', change)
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
        <header className="heading">
          <h1>{pages[page]}</h1>
          <button className="btn" onClick={switchMode}>
            Live Mode
          </button>
        </header>
        <div className="page">
          <div className="empty">
            <Unplug />
            <h2>Подключите YouTube API</h2>
            <p>В Live Mode демоданные не используются.</p>
            <button className="btn" onClick={switchMode}>
              Вернуться в Demo Mode
            </button>
          </div>
        </div>
      </main>
    </div>
  )
}
