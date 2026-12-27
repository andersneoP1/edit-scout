import { useState } from 'react'
import {
  Star,
  Plus,
  Check,
  Ellipsis,
  Eye,
  EyeOff,
  Trash2,
  ListFilter,
  LayoutGrid,
  List,
  Clock3,
  ArrowDownWideNarrow,
  SearchX,
  Lightbulb,
  Download,
  X,
  CheckCheck,
  Database,
  Tag,
  BriefcaseBusiness,
  HeartPulse,
  Brain,
  Dumbbell,
  House,
  Scale,
  Car,
  GraduationCap,
  ChartNoAxesCombined,
  CodeXml,
  Megaphone,
} from 'lucide-react'
import { Avatar } from './Portrait'
import { day, number, quality, sortNames } from './format'
import { IconButton, Modal, Score, Select, type Update } from './ui'
import type { Page, Person, Sort, Status, View } from './types'

type Props = {
  people: Person[]
  page: Page
  view: View
  sort: Sort
  onSort: (s: Sort) => void
  onView: (v: View) => void
  update: Update
  open: (p: Person) => void
  exportRows: (ids: string[]) => void
  statuses: Status[]
  visible: number
  show: (n: number) => void
  reset: () => void
}
const themes: Record<string, typeof Tag> = {
  Бизнес: BriefcaseBusiness,
  Психология: Brain,
  Фитнес: Dumbbell,
  Недвижимость: House,
  Юриспруденция: Scale,
  Автомобили: Car,
  Образование: GraduationCap,
  Финансы: ChartNoAxesCombined,
  IT: CodeXml,
  Маркетинг: Megaphone,
  Медицина: HeartPulse,
}

function Editing({ n }: { n: number | null }) {
  if (n === null) return <span className="editing">Неизвестно</span>
  return (
    <span className={'editing ' + (n < 40 ? 'low' : n < 70 ? 'mid' : 'high')} title={n + ' из 100'}>
      <span className="bars">
        <i />
        <i />
        <i />
      </span>
      {quality(n)}
    </span>
  )
}

function activity(s: string | null) {
  if (!s) return 'Нет даты'
  const today = new Date()
  today.setHours(0, 0, 0, 0)
  const days = Math.round((today.getTime() - new Date(s + 'T00:00').getTime()) / 86400000)
  return days === 0 ? 'Сегодня' : days === 1 ? 'Вчера' : days < 8 ? days + ' дн. назад' : day(s)
}

export function Favorite({ p, update }: { p: Person; update: Update }) {
  const active = p.state.favorite
  return (
    <IconButton
      label={active ? 'Убрать из избранного' : 'В избранное'}
      className={'fav ' + (active ? 'chosen' : '')}
      onClick={() =>
        update(
          [p.creator.id],
          { favorite: !active },
          active ? 'Убрано из избранного' : 'Добавлено в избранное',
        )
      }
    >
      <Star fill={active ? 'currentColor' : 'none'} />
    </IconButton>
  )
}

export function Results({
  people,
  page,
  view,
  sort,
  onSort,
  onView,
  update,
  open,
  exportRows,
  statuses,
  reset,
  visible,
  show,
}: Props) {
  const [selected, select] = useState<string[]>([])
  const [menu, setMenu] = useState<string>()
  const [remove, confirm] = useState<string[]>()
  const db = page === 'database'
  const current = people.find((p) => p.creator.id === menu)
  const ids = people.map((p) => p.creator.id)
  const chosen = ids.filter((id) => selected.includes(id))
  const all = chosen.length === ids.length && !!ids.length
  const actions = async (fn: Promise<boolean>) => {
    if (await fn) select([])
  }
  function check(p: Person) {
    const id = p.creator.id
    const active = chosen.includes(id)
    return (
      <input
        className="checkbox"
        type="checkbox"
        aria-label={'Выбрать ' + p.creator.name}
        checked={active}
        onChange={() => select(active ? chosen.filter((x) => x !== id) : [...chosen, id])}
      />
    )
  }
  function identity(p: Person) {
    const c = p.creator
    return (
      <button className="identity" onClick={() => open(p)} aria-label={'Открыть профиль ' + c.name}>
        <Avatar c={c} />
        <span className="min-w-0">
          <strong>{c.name}</strong>
          <small>{c.username ? '@' + c.username : '—'}</small>
        </span>
      </button>
    )
  }
  function controls(p: Person) {
    const id = p.creator.id
    return (
      <>
        {db ? (
          <Select
            label={'Статус ' + p.creator.name}
            options={Object.fromEntries(statuses.map((s) => [s, s]))}
            value={p.state.status}
            onChange={(s) => update([id], { status: s as Status }, 'Статус обновлён')}
          />
        ) : (
          <button
            className={'btn save ' + (p.state.saved ? 'added' : '')}
            disabled={p.state.saved}
            onClick={() => update([id], { saved: true }, 'Автор добавлен в базу')}
          >
            {p.state.saved ? <Check /> : <Plus />}
            {p.state.saved ? 'В базе' : 'В базу'}
          </button>
        )}
        <Favorite p={p} update={update} />
        <IconButton label={'Действия · ' + p.creator.name} onClick={() => setMenu(id)}>
          <Ellipsis />
        </IconButton>
      </>
    )
  }
  function card(p: Person) {
    const c = p.creator
    const Topic = themes[c.topic ?? ''] || Tag
    return (
      <article
        className={'creator ' + (chosen.includes(c.id) ? 'selected' : '')}
        key={c.id}
        onClick={(e) => {
          if (!(e.target as HTMLElement).closest('button, input, select, label, .select')) open(p)
        }}
      >
        <div className="flex justify-between gap-2 items-center">
          {identity(p)}
          <Score person={p} />
        </div>
        <div className="details">
          <span>
            <Topic />
            {c.topic ?? 'Без темы'}
          </span>
          <i />
          <span title={'Последняя публикация · ' + day(c.last, true)}>
            <Clock3 />
            {activity(c.last)}
          </span>
          {p.state.viewed && <Eye aria-label="Просмотрен" />}
        </div>
        <dl className="metrics">
          <div>
            <dt>Подписчики</dt>
            <dd>{number(c.followers)}</dd>
          </div>
          <div title="Среднее по трём публикациям">
            <dt>Просмотры</dt>
            <dd>{number(c.views)}</dd>
          </div>
          <div>
            <dt>Монтаж</dt>
            <dd>
              <Editing n={p.analysis.editing} />
            </dd>
          </div>
        </dl>
        <p className="reason">
          <Lightbulb />
          {db && p.state.note ? <span>{p.state.note}</span> : p.match.reason}
        </p>
        <footer>
          {check(p)}
          {controls(p)}
        </footer>
      </article>
    )
  }
  return (
    <>
      <div className="toolbar">
        <div className="flex items-center gap-3">
          <h2>{page === 'search' ? 'Результаты' : db ? 'В базе' : 'В избранном'}</h2>
          <span className="count">{people.length}</span>
        </div>
        <div className="tools">
          {!!people.length && (
            <label className="select-all">
              <input
                type="checkbox"
                className="checkbox"
                checked={all}
                onChange={() => select(all ? [] : ids)}
              />
              Выбрать все
            </label>
          )}
          <Select
            label="Сортировка"
            value={sort}
            options={sortNames}
            onChange={(s) => onSort(s as Sort)}
            icon={<ArrowDownWideNarrow />}
          />
          <span className="seg view">
            <IconButton label="Карточки" active={view === 'cards'} onClick={() => onView('cards')}>
              <LayoutGrid />
            </IconButton>
            <IconButton label="Таблица" active={view === 'table'} onClick={() => onView('table')}>
              <List />
            </IconButton>
          </span>
        </div>
      </div>
      {chosen.length > 0 && (
        <div className="multi">
          <strong>Выбрано {chosen.length}</strong>
          {db ? (
            <>
              <Select
                label="Массовый статус"
                value=""
                options={{ '': 'Изменить статус', ...Object.fromEntries(statuses.map((s) => [s, s])) }}
                onChange={(s) => {
                  if (s) actions(update(chosen, { status: s as Status }, 'Статусы обновлены'))
                }}
              />
              <button className="btn" onClick={() => exportRows(chosen)}>
                <Download />
                CSV
              </button>
              <button className="btn danger" onClick={() => confirm(chosen)}>
                <Trash2 />
                Удалить
              </button>
            </>
          ) : (
            <button
              className="btn primary"
              onClick={() => actions(update(chosen, { saved: true }, 'Выбранные авторы в базе'))}
            >
              <Plus />
              Добавить в базу
            </button>
          )}
          <button
            className="btn"
            onClick={() =>
              actions(update(chosen, { favorite: page !== 'favorites' }, 'Избранное обновлено'))
            }
          >
            <Star />
            {page === 'favorites' ? 'Убрать из избранного' : 'В избранное'}
          </button>
          <IconButton label="Снять выделение" onClick={() => select([])}>
            <X />
          </IconButton>
        </div>
      )}
      {!people.length ? (
        <section className="empty">
          {db ? <Database /> : page === 'favorites' ? <Star /> : <SearchX />}
          <h2>
            {page === 'search'
              ? 'Никого не нашли'
              : db
                ? 'В базе пока нет таких авторов'
                : 'Здесь пока нет авторов'}
          </h2>
          <p>
            {page === 'search'
              ? 'Измените запрос или расширьте диапазоны.'
              : db
                ? 'Проверьте фильтры или добавьте авторов из поиска.'
                : 'Нажмите на звезду в карточке автора.'}
          </p>
          <button className="btn" onClick={reset}>
            {page === 'search' ? 'Сбросить и найти' : 'Перейти к поиску'}
          </button>
        </section>
      ) : view === 'cards' ? (
        <div className="cards">{people.slice(0, visible).map(card)}</div>
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th />
                <th>Автор</th>
                <th>Тематика</th>
                <th>Подписчики</th>
                <th>Просмотры</th>
                <th>Монтаж</th>
                <th>Балл</th>
                <th>Активность</th>
                <th>Действия</th>
              </tr>
            </thead>
            <tbody>
              {people.slice(0, visible).map((p) => (
                <tr key={p.creator.id} className={chosen.includes(p.creator.id) ? 'selected' : ''}>
                  <td>{check(p)}</td>
                  <td>{identity(p)}</td>
                  <td>{p.creator.topic}</td>
                  <td>{number(p.creator.followers)}</td>
                  <td>{number(p.creator.views)}</td>
                  <td>
                    <Editing n={p.analysis.editing} />
                  </td>
                  <td>
                    <Score person={p} />
                  </td>
                  <td>{day(p.creator.last)}</td>
                  <td>
                    <div className="flex gap-1 items-center">{controls(p)}</div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {people.length > visible && (
        <button className="btn more" onClick={() => show(visible + 24)}>
          <ListFilter />
          Показать ещё {Math.min(24, people.length - visible)}
        </button>
      )}
      {current && (
        <Modal title={current.creator.name} close={() => setMenu(undefined)}>
          <div className="action-list">
            <button
              onClick={() => {
                open(current)
                setMenu(undefined)
              }}
            >
              <Eye />
              Открыть профиль
            </button>
            <button
              onClick={() => {
                update([current.creator.id], { viewed: true }, 'Отмечено как просмотренное')
                setMenu(undefined)
              }}
            >
              <CheckCheck />
              Отметить просмотренным
            </button>
            {page === 'search' && (
              <button
                onClick={() => {
                  const ids = [current.creator.id]
                  update(ids, { excluded: true }, 'Автор исключён из поиска', () =>
                    update(ids, { excluded: false }, 'Автор возвращён'),
                  )
                  setMenu(undefined)
                }}
              >
                <EyeOff />
                Исключить из выдачи
              </button>
            )}
            {current.state.saved && (
              <button
                className="danger"
                onClick={() => {
                  confirm([current.creator.id])
                  setMenu(undefined)
                }}
              >
                <Trash2 />
                Удалить из базы
              </button>
            )}
          </div>
        </Modal>
      )}
      {remove && (
        <Modal title="Удалить из базы?" close={() => confirm(undefined)}>
          <p>Выбрано авторов — {remove.length}. Заметки и отметки в избранном сохранятся.</p>
          <div className="foot">
            <button className="btn" onClick={() => confirm(undefined)}>
              Отмена
            </button>
            <button
              className="btn destructive"
              onClick={() => {
                actions(update(remove, { saved: false }, 'Удалено из базы'))
                confirm(undefined)
              }}
            >
              Удалить
            </button>
          </div>
        </Modal>
      )}
    </>
  )
}
