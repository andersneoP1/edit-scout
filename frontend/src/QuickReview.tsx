import { useEffect, useEffectEvent, useRef, useState } from 'react'
import {
  ArrowLeft,
  ArrowRight,
  Bookmark,
  Check,
  Clock3,
  Keyboard,
  ListVideo,
  Star,
  Undo2,
  X,
} from 'lucide-react'
import { Modal } from './ui'
import { Channel, Details } from './YouTubeResults'
import { QuickPlayer } from './QuickPlayer'
import {
  decisions,
  keyAction,
  position,
  remember,
  shortcuts,
  startingIndex,
  type Decision,
  type Shortcut,
} from './reviewKeys'
import type { Desk, Mutate, Video } from './liveData'
import './quick.css'

type Props = { scope: string; items: Video[]; data: Desk; mutate: Mutate }
type Undo = { index: number; previous: string | null; applied: Decision }

export function QuickLaunch({ scope, items, data, mutate }: Props) {
  const [queue, open] = useState<Video[] | null>(() => {
    const saved = position()
    return saved?.open && saved.scope === scope && items.some((i) => i.clip === saved.clip)
      ? items
      : null
  })
  return (
    <>
      <button className="btn quick-start" onClick={() => open(items)}>
        <ListVideo />
        Быстрый отбор
      </button>
      {queue && <QuickReview {...{ scope, data, mutate }} items={queue} close={() => open(null)} />}
    </>
  )
}

// Сохраняем только изменённые поля. Смена ролика ждёт подтверждения записи заметки.
function useNote(item: Video, data: Desk, mutate: Mutate) {
  const [draft, edit] = useState<string>()
  const [failed, error] = useState(false)
  const [saved, confirm] = useState(false)
  const pending = useRef<Promise<boolean> | undefined>(undefined)
  const dirty = useRef<string | undefined>(undefined)
  const clip = item.clip
  const note = draft ?? data.reviews[clip]?.values.note ?? ''
  function change(text: string) {
    dirty.current = text
    edit(text)
    confirm(false)
    error(false)
  }
  async function flush() {
    if (pending.current) await pending.current
    const text = dirty.current
    if (text === undefined) return true
    const request = mutate('review/' + clip, 'PATCH', { note: text })
    pending.current = request
    const ok = await request
    pending.current = undefined
    if (ok && dirty.current === text) {
      dirty.current = undefined
      confirm(true)
    }
    error(!ok)
    return ok
  }
  function reset() {
    edit(undefined)
    confirm(false)
    error(false)
  }
  const save = useEffectEvent(flush)
  useEffect(() => {
    if (draft === undefined) return
    const timer = window.setTimeout(() => void save(), 550)
    return () => clearTimeout(timer)
  }, [clip, draft])
  useEffect(() => {
    const finish = () => {
      if (dirty.current === undefined) return
      void fetch('/api/live/review/' + clip, {
        method: 'PATCH',
        keepalive: true,
        headers: { 'content-type': 'application/json', 'X-EditScout': 'live' },
        body: JSON.stringify({ note: dirty.current }),
      }).catch(() => {})
    }
    window.addEventListener('pagehide', finish)
    return () => {
      window.removeEventListener('pagehide', finish)
      finish()
    }
  }, [clip])
  return { note, change, flush, reset, failed, saved }
}

function QuickReview({ scope, items, data, mutate, close }: Props & { close: () => void }) {
  const [index, select] = useState(() => startingIndex(scope, items, position()))
  const [auto, setAuto] = useState(() => localStorage.getItem('editscout.review.auto') === 'true')
  const [undo, record] = useState<Undo>()
  const [help, hint] = useState(false)
  const [busy, wait] = useState(false)
  const [issue, fail] = useState('')
  const [feedback, notify] = useState('')
  const lock = useRef(false)
  const last = useRef({ action: '', at: 0 })
  const controls = useRef<(() => void) | null>(null)
  const body = useRef<HTMLDivElement>(null)
  const item = items[index]
  const clip = item.clip
  const note = useNote(item, data, mutate)
  const mark = item.author ? data.collections[item.author] : undefined
  const choice = data.reviews[clip]?.values.decision ?? null
  const remaining = items.length - index - 1
  const seen = data.viewed.includes(clip)
  const markViewed = useEffectEvent(() => mutate('viewed/' + clip, 'PUT'))
  useEffect(() => {
    remember(scope, items, index, true)
    if (!seen) void markViewed()
  }, [scope, items, index, seen])
  function move(next: number) {
    if (next === index || !items[next]) return
    note.reset()
    select(next)
    body.current?.scrollTo(0, 0)
  }
  async function act(action: Shortcut) {
    if (lock.current || help) return
    if (action === 'Space') {
      controls.current?.()
      return
    }
    const now = performance.now()
    if (action === last.current.action && now - last.current.at < 350) return
    last.current = { at: now, action }
    lock.current = true
    wait(true)
    fail('')
    notify('')
    try {
      if (!(await note.flush())) return
      if (action === 'Escape') {
        remember(scope, items, index, false)
        close()
        return
      }
      if (action === 'ArrowLeft' || action === 'ArrowRight') {
        move(index + (action === 'ArrowLeft' ? -1 : 1))
        return
      }
      if (action === 'KeyZ') {
        if (!undo) return
        const ok = await mutate('review/' + items[undo.index].clip, 'PATCH', {
          decision: undo.previous,
          expected_decision: undo.applied,
        })
        if (!ok) {
          fail('Не удалось отменить решение. Проверьте соединение и актуальность записи.')
          return
        }
        move(undo.index)
        record(undefined)
        notify('Последнее решение отменено')
        return
      }
      if (action === 'KeyB' || action === 'KeyF') {
        if (!item.author) return
        const favorite = action === 'KeyF' ? !mark?.favorite : !!mark?.favorite
        const saved = action === 'KeyB' ? true : !!mark?.saved
        if (!(await mutate('collection/' + clip, 'PUT', { saved, favorite })))
          fail('Не удалось сохранить отметку')
        return
      }
      const decision = shortcuts[action][2]
      if (decision !== choice) {
        if (!(await mutate('review/' + clip, 'PATCH', { decision, expected_decision: choice }))) {
          fail('Решение не сохранено. Проверьте соединение и текущую запись.')
          return
        }
        record({ index, previous: choice, applied: decision })
      }
      notify('Ролик ' + (index + 1) + ' · ' + decision)
      if (auto && remaining) move(index + 1)
    } finally {
      lock.current = false
      wait(false)
    }
  }
  const handle = useEffectEvent((event: KeyboardEvent) => {
    if (help) return
    const el = event.target instanceof HTMLElement ? event.target : undefined
    const editable = !!el?.closest(
      'input,textarea,select,[contenteditable="true"],iframe,video,[role="textbox"]',
    )
    const action = keyAction(event, editable, !!el?.closest('a,button,summary'))
    if (!action) return
    event.preventDefault()
    void act(action)
  })
  useEffect(() => {
    const key = (event: KeyboardEvent) => handle(event)
    window.addEventListener('keydown', key)
    return () => window.removeEventListener('keydown', key)
  }, [])
  return (
    <Modal title="Быстрый отбор" className="quick" close={() => void act('Escape')}>
      <div className="quick-nav">
        <button
          className="btn"
          disabled={!index || busy}
          onClick={() => act('ArrowLeft')}
          aria-label="Предыдущий кандидат"
        >
          <ArrowLeft />
        </button>
        <strong aria-live="polite">
          {index + 1} из {items.length} <span>· Осталось {remaining}</span>
        </strong>
        <button
          className="btn"
          disabled={!remaining || busy}
          onClick={() => act('ArrowRight')}
          aria-label="Следующий кандидат"
        >
          <ArrowRight />
        </button>
        <button className="btn ml-auto" onClick={() => hint(true)} aria-label="Горячие клавиши">
          <Keyboard />
          <span>Клавиши</span>
        </button>
      </div>
      <div className="quick-body" ref={body}>
        <section className="quick-video">
          <QuickPlayer key={index} item={item} control={controls} />
          <Details item={item} />
          <details>
            <summary>Описание на YouTube</summary>
            <p className="yt-description">{item.description || 'Описание отсутствует'}</p>
          </details>
        </section>
        <section className="quick-person">
          <Channel item={item} />
          <div className="conn-actions">
            <button
              className="btn"
              aria-pressed={!!mark?.favorite}
              disabled={busy || !item.author}
              onClick={() => act('KeyF')}
            >
              <Star fill={mark?.favorite ? 'currentColor' : 'none'} />
              {mark?.favorite ? 'В избранном' : 'В избранное'}
            </button>
            <button
              className="btn"
              disabled={busy || !item.author || mark?.saved}
              onClick={() => act('KeyB')}
            >
              <Bookmark fill={mark?.saved ? 'currentColor' : 'none'} />
              {mark?.saved ? 'В базе' : 'Добавить в базу'}
            </button>
          </div>
          <label className="field">
            Заметка
            <textarea
              maxLength={4000}
              rows={4}
              readOnly={busy}
              value={note.note}
              onChange={(e) => note.change(e.target.value)}
              placeholder="Что важно проверить при монтаже"
            />
          </label>
          {note.failed ? (
            <p className="issue" role="alert">
              Заметка не сохранена.{' '}
              <button className="link" onClick={() => note.flush()}>
                Повторить
              </button>
            </p>
          ) : (
            <p className="live-hint">
              {note.saved ? 'Заметка сохранена' : 'Личные записи сохраняются на этом компьютере.'}
            </p>
          )}
          <label className="quick-auto">
            <input
              className="checkbox"
              type="checkbox"
              checked={auto}
              onChange={(e) => {
                localStorage.setItem('editscout.review.auto', String(e.target.checked))
                setAuto(e.target.checked)
              }}
            />
            Переходить дальше после решения
          </label>
        </section>
      </div>
      <div className="quick-footer">
        {issue && (
          <p className="issue" role="alert">
            {issue}
          </p>
        )}
        <div className="quick-decisions">
          {(['KeyA', 'KeyD', 'KeyS'] as const).map((action, i) => {
            const Icon = [Check, X, Clock3][i]
            return (
              <button
                className="btn"
                key={action}
                aria-pressed={choice === decisions[i]}
                disabled={busy}
                onClick={() => act(action)}
              >
                <Icon />
                {decisions[i]}
                <kbd aria-hidden>{shortcuts[action][0]}</kbd>
              </button>
            )
          })}
          <button
            className="btn"
            aria-label="Отменить последнее решение"
            title="Отменить последнее решение"
            disabled={busy || !undo}
            onClick={() => act('KeyZ')}
          >
            <Undo2 />
            <span>Отменить</span>
            <kbd aria-hidden>Z</kbd>
          </button>
        </div>
        <p className="live-hint" role="status">
          {feedback || (choice ? 'Моё решение · ' + choice : 'Решение не выбрано')}
        </p>
      </div>
      {help && (
        <Modal title="Горячие клавиши" close={() => hint(false)}>
          <p>Вне полей ввода и плеера. Подходят обе раскладки.</p>
          {Object.entries(shortcuts).map(([key, [en, ru, action]]) => (
            <div className="phrase-row" key={key}>
              <span>{action}</span>
              <kbd>
                {en}
                {ru && ' / ' + ru}
              </kbd>
            </div>
          ))}
        </Modal>
      )}
    </Modal>
  )
}
