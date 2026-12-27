import { useState } from 'react'
import {
  Star,
  Bookmark,
  ExternalLink,
  Play,
  Eye,
  ArrowRight,
  UserRound,
  Trash2,
  NotebookPen,
} from 'lucide-react'
import { IconButton, Modal, Select } from './ui'
import { canEmbed, duration, type Video, type Desk, type Mutate, type Observation } from './liveData'
import { when } from './Connection'
const format = (n: string | null) => (n === null ? '—' : BigInt(n).toLocaleString('ru-RU'))
const link = (item: Video) => 'https://www.youtube.com/watch?v=' + item.video
export function Channel({ item: v }: { item: Video }) {
  return (
    <div className="identity">
      <span className="avatar">
        {v.avatar ? <img className="portrait" src={v.avatar} loading="lazy" alt="" /> : <UserRound />}
      </span>
      <span className="grow min-w-0">
        <strong title={v.name || undefined}>{v.name || 'Канал недоступен'}</strong>
        {v.channel ? (
          <a
            className="yt-channel"
            title="Открыть канал на YouTube"
            target="_blank"
            rel="noopener"
            href={'https://www.youtube.com/channel/' + v.channel}
          >
            {v.handle || v.channel}
          </a>
        ) : (
          <small>Нет идентификатора</small>
        )}
        <small>Подписчики · {v.hidden ? 'скрыты' : format(v.subscribers)}</small>
      </span>
    </div>
  )
}
export function Details({ item: v }: { item: Video }) {
  return (
    <>
      <a className="yt-title" target="_blank" rel="noopener" href={link(v)}>
        {v.title}
      </a>
      <div className="yt-stats">
        <span>
          {v.published ? new Date(v.published).toLocaleDateString('ru-RU') : 'Дата неизвестна'}
        </span>
        <span>Просмотры · {format(v.views)}</span>
        <span>{duration(v.duration)}</span>
      </div>
      {!v.available && (
        <p className="live-hint">Данные видео недоступны. Показана информация из поиска.</p>
      )}
    </>
  )
}
type Props = { data: Desk; mutate: Mutate }
function Actions({ item: v, data, mutate }: { item: Video } & Props) {
  if (!v.author) return null
  const { saved = false, favorite = false } = data.collections[v.author] || {}
  return (
    <div className="flex items-center gap-1">
      <IconButton
        label={saved ? 'Убрать из базы' : 'Сохранить автора'}
        active={saved}
        onClick={() =>
          mutate(
            'collection/' + v.clip,
            'PUT',
            { saved: !saved, favorite },
            saved ? 'Автор убран из базы' : 'Автор сохранён',
          )
        }
      >
        <Bookmark fill={saved ? 'currentColor' : 'none'} />
      </IconButton>
      <IconButton
        label={favorite ? 'Убрать из избранного' : 'В избранное'}
        active={favorite}
        onClick={() =>
          mutate(
            'collection/' + v.clip,
            'PUT',
            { saved, favorite: !favorite },
            favorite ? 'Удалено из избранного' : 'Добавлено в избранное',
          )
        }
      >
        <Star fill={favorite ? 'currentColor' : 'none'} />
      </IconButton>
    </div>
  )
}
export function Cards({
  items,
  data,
  mutate,
  open,
}: Props & { items: Video[]; open: (i: number) => void }) {
  const [visible, more] = useState(12)
  return (
    <>
      <div className="cards">
        {items.slice(0, visible).map((v, i) => (
          <article className="creator yt-card" key={v.clip + '-' + i}>
            <Channel item={v} />
            <a
              className="yt-cover"
              target="_blank"
              rel="noopener"
              href={link(v)}
              aria-label={'Открыть видео на YouTube · ' + v.title}
            >
              {v.thumbnail ? <img loading="lazy" src={v.thumbnail} alt="" /> : 'Обложка недоступна'}
            </a>
            <Details item={v} />
            <div className="yt-source">
              <a href={link(v)} target="_blank" rel="noopener">
                YouTube <ExternalLink />
              </a>
              {data.viewed.includes(v.clip) && <Eye aria-label="Просмотрено" />}
            </div>
            <footer>
              <button className="link" onClick={() => open(i)}>
                <NotebookPen />
                {data.reviews[v.clip] ? 'Моя проверка' : 'Проверить ролик'}
              </button>
              <Actions {...{ item: v, data, mutate }} />
            </footer>
          </article>
        ))}
      </div>
      {items.length > visible && (
        <button className="btn mt-4" onClick={() => more(visible + 12)}>
          Показать ещё из этой страницы
        </button>
      )}
    </>
  )
}
const fields = {
  editing: 'Качество монтажа',
  filming: 'Качество съёмки',
  format: 'Формат',
  decision: 'Моё решение',
}
export function Profile({
  item: v,
  clip,
  data,
  mutate,
  close,
  next,
}: Props & { clip: string; item?: Video; close: () => void; next?: () => void }) {
  const [playing, play] = useState(false)
  const [draft, edit] = useState<Observation>(
    data.reviews[clip]?.values || {
      editing: null,
      filming: null,
      format: null,
      observations: [],
      decision: null,
      note: '',
    },
  )
  const [busy, wait] = useState(false)
  const [feedback, notify] = useState('')
  const [confirm, ask] = useState(false)
  const patch = (change: Partial<Observation>) => {
    edit({ ...draft, ...change })
    notify('')
  }
  async function save(move = false) {
    wait(true)
    const ok = await mutate('review/' + clip, 'PUT', draft)
    wait(false)
    if (ok && move && next) next()
    else notify(ok ? 'Проверка сохранена' : 'Не удалось сохранить проверку')
  }
  return (
    <Modal side title={v ? 'Профиль автора' : 'Личная запись'} close={close}>
      <div className="yt-review">
        {v && (
          <>
            <div className="flex items-center justify-between gap-2 mb-4">
              <Channel item={v} />
              <Actions {...{ item: v, data, mutate }} />
            </div>
            {playing ? (
              <iframe
                className="yt-player"
                title="Плеер YouTube"
                src={'https://www.youtube-nocookie.com/embed/' + v.video}
                allow="encrypted-media; picture-in-picture; fullscreen"
                referrerPolicy="strict-origin-when-cross-origin"
                allowFullScreen
              />
            ) : (
              v.thumbnail && <img className="yt-poster" src={v.thumbnail} alt="Обложка видео" />
            )}
            <Details item={v} />
            <div className="conn-actions">
              {canEmbed(v) && !playing && (
                <button className="btn" onClick={() => play(true)}>
                  <Play />
                  Открыть плеер
                </button>
              )}
              <a target="_blank" rel="noopener" className="btn" href={link(v)}>
                Открыть на YouTube <ExternalLink />
              </a>
            </div>
            {(!canEmbed(v) || playing) && (
              <p className="live-hint">
                {playing
                  ? 'Если плеер не загрузился, откройте видео на YouTube.'
                  : v.embed && v.madeForKids !== false
                    ? 'EditScout открывает детские видео и ролики с неизвестной возрастной маркировкой только на YouTube.'
                    : 'Встраивание недоступно. Используйте ссылку на видео.'}
              </p>
            )}
            <details>
              <summary>Описание на YouTube</summary>
              <p className="yt-description">{v.description || 'Описание отсутствует'}</p>
            </details>
          </>
        )}
        <h3>Ручная проверка</h3>
        <p className="live-hint">
          Ваши личные наблюдения. Хранятся локально и не влияют на выдачу YouTube.
        </p>
        <div className="fields mt-4">
          {(Object.keys(fields) as (keyof typeof fields)[]).map((k) => (
            <label key={k}>
              {fields[k]}
              <Select
                label={fields[k]}
                value={draft[k] || ''}
                options={{
                  '': k === 'decision' ? 'Не выбрано' : 'Не проверено',
                  ...Object.fromEntries(data.choices[k].map((o) => [o, o])),
                }}
                onChange={(value) => patch({ [k]: value || null })}
              />
            </label>
          ))}
        </div>
        <fieldset className="yt-observations">
          <legend>Личные наблюдения</legend>
          {data.choices.observations.map((o) => (
            <label key={o}>
              <input
                className="checkbox"
                type="checkbox"
                checked={draft.observations.includes(o)}
                onChange={(e) =>
                  patch({
                    observations: e.target.checked
                      ? [...draft.observations, o]
                      : draft.observations.filter((t) => t !== o),
                  })
                }
              />
              {o}
            </label>
          ))}
        </fieldset>
        <label className="field">
          Заметка
          <textarea
            onFocus={(e) => e.currentTarget.scrollIntoView({ block: 'nearest' })}
            maxLength={4000}
            placeholder="Что стоит запомнить о публикации"
            value={draft.note}
            onChange={(e) => patch({ note: e.target.value })}
          />
        </label>
        {feedback && (
          <p role="status" className="mt-2">
            {feedback}
          </p>
        )}
        {data.reviews[clip] && (
          <button className="link mt-3" onClick={() => ask(true)}>
            <Trash2 /> Удалить проверку
          </button>
        )}
      </div>
      <div className="foot yt-foot">
        <button className={'btn ' + (!next ? 'primary' : '')} disabled={busy} onClick={() => save()}>
          Сохранить
        </button>
        {next && (
          <button className="btn primary" disabled={busy} onClick={() => save(true)}>
            Сохранить и далее <ArrowRight />
          </button>
        )}
      </div>
      {confirm && (
        <Modal title="Удалить личную проверку?" close={() => ask(false)}>
          <p>Заметку и оценки этой публикации восстановить не получится.</p>
          <div className="foot">
            <button className="btn" onClick={() => ask(false)}>
              Отмена
            </button>
            <button
              className="btn destructive"
              onClick={async () => {
                if (await mutate('review/' + clip, 'DELETE')) close()
              }}
            >
              Удалить
            </button>
          </div>
        </Modal>
      )}
    </Modal>
  )
}
export function Notes({ data, open }: { data: Desk; open: (clip: string) => void }) {
  return (
    <div className="column">
      {Object.entries(data.reviews).map(([clip, r]) => (
        <div className="panel note-row" key={clip}>
          <h3>
            {r.values.decision || 'Моя проверка'} · {when(r.updated)}
          </h3>
          <p className="live-hint">
            Монтаж · {r.values.editing || 'Не проверено'} / Съёмка · {r.values.filming || 'Не проверено'}
          </p>
          <p className="yt-description">{r.values.note || r.values.observations.join(', ')}</p>
          <button className="link mt-3" onClick={() => open(clip)}>
            Открыть запись
          </button>
        </div>
      ))}
      {!Object.keys(data.reviews).length && (
        <p className="live-hint">Здесь появятся ваши решения и заметки после ручной проверки.</p>
      )}
    </div>
  )
}
