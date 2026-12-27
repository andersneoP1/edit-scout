import { useState } from 'react'
import { Check, Plus, NotebookPen, ListChecks, Image, Clapperboard, Lightbulb } from 'lucide-react'
import { Avatar, Portrait } from './Portrait'
import { Favorite } from './Results'
import { Modal, Score, Select, type Update } from './ui'
import { number, day, factors, quality } from './format'
import type { Person, Creator, Weights, Status } from './types'
import './profile.css'

function Thumbnail({ c, index }: { c: Creator; index: number }) {
  const post = c.posts[index]
  return (
    <span className={'thumb variant-' + index}>
      <span>
        ВЫПУСК 0{3 - index}
        <b>{['Разбор', 'Мнение', 'В фокусе'][index]}</b>
      </span>
      <Portrait c={c} />
      <time>
        {post.seconds === null
          ? '—'
          : Math.floor(post.seconds / 60) + ':' + String(post.seconds % 60).padStart(2, '0')}
      </time>
    </span>
  )
}
function Points({ title, points, empty }: { title: string; points: string[]; empty?: string }) {
  return (
    <section>
      <h3>{title}</h3>
      {points.length === 0 ? (
        <p>{empty}</p>
      ) : (
        <ul>
          {points.map((t) => (
            <li key={t}>{t}</li>
          ))}
        </ul>
      )}
    </section>
  )
}
function Overview({ p }: { p: Person }) {
  const { creator: c, analysis: a, match: m } = p
  const [preview, show] = useState<number>()
  return (
    <>
      <p>{c.bio}</p>
      <dl className="numbers">
        <div>
          <dt>Подписчики</dt>
          <dd>{number(c.followers)}</dd>
        </div>
        <div>
          <dt>Просмотры</dt>
          <dd>{number(c.views)}</dd>
        </div>
        <div>
          <dt>В месяц</dt>
          <dd>{c.monthly === null ? '—' : c.monthly + ' публ.'}</dd>
        </div>
      </dl>
      <div className="rationale">
        <Lightbulb />
        <div>
          <h3>
            {m.priority} · {m.score === null ? '—' : m.score + ' из 100'}
          </h3>
          <p>
            {m.reason}{' '}
            {c.format === 'Говорящая голова'
              ? 'Разговорный формат подходит для монтажа по тезисам.'
              : c.monthly !== null && c.monthly >= 5
                ? 'Новых выпусков хватает для месячного пакета.'
                : 'Проверьте объём материала за месяц.'}
          </p>
        </div>
      </div>
      <section>
        <h3>
          <Image />
          Примеры публикаций
        </h3>
        {!c.posts.length && <p>Публикации недоступны</p>}
        <div className="posts">
          {c.posts.map((post, i) => (
            <button key={post.title} onClick={() => show(i)}>
              <Thumbnail c={c} index={i} />
              <strong>{post.title}</strong>
              <small>
                {number(post.views)} просм. · {day(post.published)}
              </small>
            </button>
          ))}
        </div>
        <small>Синтетические обложки. Видеозаписей в демо нет.</small>
      </section>
      <dl className="facts">
        {Object.entries({
          Язык: c.language,
          Формат: c.format,
          'Последний выпуск': day(c.last, true),
          'Свой продукт':
            c.product ?? (c.availability.product === 'absent' ? 'Не указан' : 'Неизвестно'),
          'Демо-контакт':
            c.contact ?? (c.availability.contact === 'absent' ? 'Нет открытого контакта' : 'Неизвестно'),
          'Короткие нарезки': c.shorts === null ? 'Неизвестно' : c.shorts ? 'Есть' : 'Нет',
          Субтитры: c.subtitles === null ? 'Неизвестно' : c.subtitles ? 'Есть' : 'Нет',
          Видеовставки: c.inserts === null ? 'Неизвестно' : c.inserts ? 'Есть' : 'Нет',
        }).map(([k, v]) => (
          <div key={k}>
            <dt>{k}</dt>
            <dd>{v ?? 'Неизвестно'}</dd>
          </div>
        ))}
      </dl>
      <Points
        title="Что можно предложить"
        points={a.services}
        empty="Сначала уточните, какие задачи автор хочет делегировать."
      />
      <Points title="Проверить вручную" points={a.verify} />
      <p>Наличие продукта не подтверждает платёжеспособность.</p>
      {preview !== undefined && (
        <Modal title={c.posts[preview].title} close={() => show(undefined)}>
          <Thumbnail c={c} index={preview} />
          <dl className="facts">
            {Object.entries({
              Монтаж: c.posts[preview].analysis.editing,
              Съёмка: c.posts[preview].analysis.filming,
              Полнота: c.posts[preview].analysis.completeness,
              Уверенность: c.posts[preview].analysis.confidence,
            }).map(([key, v]) => (
              <div key={key}>
                <dt>{key} · демо</dt>
                <dd>{v === null ? 'Неизвестно' : v + '/100'}</dd>
              </div>
            ))}
          </dl>
          <p>
            Демообложка · {number(c.posts[preview].views)} просмотров ·{' '}
            {day(c.posts[preview].published, true)}
          </p>
        </Modal>
      )}
    </>
  )
}

function Analysis({ p, weights }: { p: Person; weights: Weights }) {
  const { creator: c, analysis: a, match: m } = p
  return (
    <>
      <p>
        {a.editing === null
          ? 'Недостаточно данных об обработке видео.'
          : 'Демоанализ по синтетическим признакам. Видео не обрабатывалось.'}
      </p>
      <dl className="numbers">
        <div>
          <dt>Монтаж</dt>
          <dd>{a.editing === null ? '—' : a.editing + '/100'}</dd>
          <small>{quality(a.editing)}</small>
        </div>
        <div>
          <dt>Съёмка</dt>
          <dd>{c.filming === null ? '—' : c.filming + '/100'}</dd>
          <small>{quality(c.filming)}</small>
        </div>
        <div>
          <dt>Уверенность</dt>
          <dd>{a.confidence === null ? '—' : a.confidence + '%'}</dd>
          <small>По полноте данных</small>
        </div>
      </dl>
      <section>
        <h3>
          <Clapperboard />
          Качество монтажа
        </h3>
        <small>Чем выше балл, тем лучше. Отсутствующий эффект не снижает оценку.</small>
        <div className="signals">
          {Object.entries(c.metrics).map(([label, n]) => (
            <div key={label}>
              <span>{label}</span>
              <span className="bar">
                {n !== null && (
                  <i
                    style={{
                      width: n + '%',
                      background: n >= 70 ? 'var(--green)' : n < 40 ? '#ecaa74' : 'var(--violet)',
                    }}
                  />
                )}
              </span>
              <b>{n ?? '—'}</b>
            </div>
          ))}
        </div>
      </section>
      <Points
        title="Сильные стороны"
        points={a.strengths}
        empty="Оцените подачу и содержание вручную."
      />
      <Points
        title="Что мешает просмотру"
        points={a.weaknesses}
        empty="Явных недостатков в демоданных нет."
      />
      <Points
        title="Что можно улучшить"
        points={a.services}
        empty="Обсудить трудоёмкость текущего монтажа."
      />
      <section>
        <h3>
          <ListChecks />
          Соответствие · {m.score === null ? '—' : m.score + ' из 100'}
        </h3>
        <p>{m.reason} Итог учитывает пользу услуги, формат и регулярность работы.</p>
        <dl className="facts">
          {(Object.keys(factors) as (keyof Weights)[]).map((k) => (
            <div key={k}>
              <dt>{factors[k]}</dt>
              <dd>
                {m.factors[k] ?? '—'} × {weights[k]}%
              </dd>
            </div>
          ))}
        </dl>
        <p>Уверенность отражает объём доступных признаков. Её не учитываем при расчёте соответствия.</p>
      </section>
    </>
  )
}

export function Profile({
  p,
  weights,
  statuses,
  update,
  close,
}: {
  p: Person
  weights: Weights
  statuses: Status[]
  update: Update
  close: () => void
}) {
  const [tab, show] = useState('Обзор')
  const [note, edit] = useState(p.state.note)
  const [warning, warn] = useState(false)
  const [message, inform] = useState('')
  const c = p.creator
  const dirty = note !== p.state.note
  const write: Update = async (ids, patch, message) => {
    const ok = await update(ids, patch)
    inform(ok ? message || 'Сохранено' : 'Изменения не сохранены. Проверьте соединение.')
    return ok
  }
  async function save() {
    const ok = await write([c.id], { note: note.trim() }, 'Заметка сохранена')
    if (ok) edit(note.trim())
    return ok
  }
  return (
    <Modal title="Профиль автора" side close={() => (dirty ? warn(true) : close())}>
      <div className="profile">
        <div className="flex gap-3 items-center">
          <Avatar c={c} />
          <div className="grow">
            <h2>{c.name}</h2>
            <small>{c.username ? '@' + c.username : '—'}</small>
            <p>
              {c.platform} · {c.topic}
            </p>
          </div>
          <Score person={p} />
        </div>
        <div className="profile-actions">
          <button
            className={'btn ' + (p.state.saved ? 'added' : 'primary')}
            disabled={p.state.saved}
            onClick={() => write([c.id], { saved: true }, 'Автор добавлен в базу')}
          >
            {p.state.saved ? <Check /> : <Plus />}
            {p.state.saved ? 'В базе' : 'Добавить в базу'}
          </button>
          <Favorite p={p} update={write} />
          <Select
            label="Статус автора"
            value={p.state.status}
            options={Object.fromEntries(statuses.map((s) => [s, s]))}
            onChange={(v) => write([c.id], { status: v as Status }, 'Статус изменён')}
          />
        </div>
        {message && <small role="status">{message}</small>}
        <div className="tabs">
          {['Обзор', 'Анализ монтажа', 'Заметки'].map((t) => (
            <button
              key={t}
              aria-pressed={tab === t}
              onClick={() => {
                show(t)
                inform('')
              }}
            >
              {t}
              {t === 'Заметки' && dirty ? ' *' : ''}
            </button>
          ))}
        </div>
        <div className="page" key={tab}>
          {tab === 'Обзор' ? (
            <Overview p={p} />
          ) : tab === 'Анализ монтажа' ? (
            <Analysis p={p} weights={weights} />
          ) : (
            <>
              <label className="field">
                Личная заметка
                <textarea
                  value={note}
                  placeholder="Что стоит обсудить с автором?"
                  maxLength={4000}
                  onChange={(e) => {
                    edit(e.target.value)
                    inform('')
                  }}
                />
              </label>
              <div className="foot">
                <small className="mr-auto">{note.length} / 4000</small>
                <button className="btn primary" disabled={!dirty} onClick={save}>
                  <NotebookPen />
                  Сохранить заметку
                </button>
              </div>
              <p>Заметка хранится только в локальной базе. В CSV она попадёт вместе с профилем.</p>
            </>
          )}
        </div>
      </div>
      {warning && (
        <Modal title="Сохранить изменения?" close={() => warn(false)}>
          <p>У вас есть несохранённая заметка.</p>
          <div className="foot">
            <button className="btn" onClick={close}>
              Не сохранять
            </button>
            <button
              className="btn primary"
              onClick={async () => {
                if (await save()) close()
                else warn(false)
              }}
            >
              Сохранить
            </button>
          </div>
        </Modal>
      )}
    </Modal>
  )
}
