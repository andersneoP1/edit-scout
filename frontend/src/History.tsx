import { History, RefreshCcw, Trash2 } from 'lucide-react'
import { tags } from './Filters'
import { IconButton } from './ui'
import type { Entry, Filters } from './types'
import './history.css'

export function SearchLog({
  history,
  repeat,
  remove,
  go,
}: {
  history: Entry[]
  repeat: (f: Filters) => void
  remove: (id: number) => void
  go: () => void
}) {
  return history.length === 0 ? (
    <section className="empty">
      <History />
      <h2>Вы ещё не запускали поиск</h2>
      <p>Здесь можно будет повторить поиск с теми же параметрами.</p>
      <button className="btn" onClick={go}>
        Перейти к поиску
      </button>
    </section>
  ) : (
    <div className="log">
      {history.map((h) => {
        const date = new Date(h.created).toLocaleString('ru-RU', {
          day: 'numeric',
          month: 'long',
          year: 'numeric',
          hour: '2-digit',
          minute: '2-digit',
          second: '2-digit',
        })
        return (
          <section className="panel" key={h.id}>
            <div className="grow min-w-0">
              <h3>{date}</h3>
              <p>
                Найдено авторов — {h.count} ·{' '}
                {(h.duration / 1000).toLocaleString('ru-RU', { maximumFractionDigits: 2 })} с
              </p>
              <div className="chips">
                {tags(h.filters, true).map(({ text }, i) => (
                  <span key={i}>{text}</span>
                ))}
              </div>
            </div>
            <div className="flex gap-2 items-center">
              <button className="btn" onClick={() => repeat(h.filters)}>
                <RefreshCcw />
                Повторить
              </button>
              <IconButton label={'Удалить запись за ' + date} onClick={() => remove(h.id)}>
                <Trash2 />
              </IconButton>
            </div>
          </section>
        )
      })}
    </div>
  )
}
