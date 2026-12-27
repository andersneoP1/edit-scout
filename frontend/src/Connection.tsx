import { useRef, useState } from 'react'
import {
  Check,
  ExternalLink,
  KeyRound,
  ShieldCheck,
  Unplug,
  LoaderCircle,
  Gauge,
  Replace,
  Save,
} from 'lucide-react'
import { api } from './api'
import { Modal } from './ui'
import './connection.css'

export type Mode = 'manual' | 'topic' | 'auto'
export const modes: Record<Mode, string> = { manual: 'Ручной', topic: 'По тематике', auto: 'Автопоиск' }
export type Budget = Record<Mode | 'reserve', number>
export type Quota = {
  day: string
  reset: string
  budget: Budget
  used: Record<Mode | 'other', number>
  left: Record<Mode, number>
  remaining: number
  other_left: number
  total: number
  blocked: string[]
}
export type Connection = {
  status: string
  source: 'windows' | 'environment' | null
  available: boolean
  env: boolean
}
export type Access = { connection: Connection; quota: Quota; result?: string }
export const messages: Record<string, string> = {
  missing: 'Не подключено',
  configured: 'Ключ настроен. В этом сеансе ещё не проверялся',
  cycle: 'Исчерпан лимит цикла с учётом повторов',
  connected: 'Подключено',
  testing: 'Проверка подключения',
  invalid: 'Неверный ключ',
  inactive: 'API не активирован',
  restricted: 'Доступ ограничен',
  quota: 'Квота исчерпана',
  network: 'Ошибка сети',
  rate: 'Слишком много запросов. Повторите позднее',
  storage: 'Хранилище Windows недоступно. Используйте YOUTUBE_API_KEY.',
  response: 'Неожиданный ответ YouTube',
  parameters: 'Проверьте параметры запроса',
  cancelled: 'Остановлено',
  interrupted: 'Прервано перезапуском',
  busy: 'Уже идёт поиск',
  changed: 'Решение уже изменилось. Сверьте запись перед повтором.',
  expired: 'Срок хранения данных истёк',
  not_found: 'Запись не найдена',
}
const labels = { ...modes, reserve: 'Резерв' }
export const when = (s: string) =>
  new Date(s).toLocaleString('ru-RU', { dateStyle: 'short', timeStyle: 'short' })
export function Policy({ close }: { close: () => void }) {
  return (
    <Modal title="Условия и данные" close={close}>
      <p>
        EditScout использует YouTube API Services. Используя подключение, вы принимаете{' '}
        <a href="https://www.youtube.com/t/terms" target="_blank" rel="noopener">
          условия YouTube
        </a>
        . Действует{' '}
        <a href="https://policies.google.com/privacy?hl=ru" target="_blank" rel="noopener">
          политика конфиденциальности Google
        </a>
        .
      </p>
      <p>
        При проверке и сохранении ключ передаётся локальному серверу и Google. Поиск отправляет Google
        ваши фразы и параметры. Изображения загружаются с серверов YouTube. При открытии плеера YouTube
        получает сетевые данные и может использовать файлы cookie.
      </p>
      <p>
        Ключ остаётся в диспетчере учётных данных Windows или берётся из окружения. История, коллекции и
        ваши наблюдения хранятся локально. Данные выдачи временные. Отключение удаляет сохранённый ключ и
        останавливает расписание. Переменную окружения удаляет владелец.
      </p>
      <p>
        Для удаления всех локальных записей Live сначала отключите ключ, затем остановите EditScout и
        удалите файл .runtime/editscout.live.sqlite3. Вопросы по приложению можно задать в{' '}
        <a href="https://github.com/andersneoP1/edit-scout/issues" target="_blank" rel="noopener">
          репозитории
        </a>
        . Не публикуйте секреты.
      </p>
    </Modal>
  )
}

export function ConnectionPanel({ access, refresh }: { access: Access; refresh: (a: Access) => void }) {
  const { connection: c, quota } = access
  const [action, act] = useState('')
  const [editing, setEditing] = useState(false)
  const [ready, setReady] = useState(false)
  const [feedback, notify] = useState('')
  const [modal, open] = useState('')
  const field = useRef<HTMLInputElement>(null)
  const active = editing || !c.available
  const busy = !!action
  const clear = () => {
    if (field.current) field.current.value = ''
    setReady(false)
    setEditing(false)
  }
  async function request(task: 'test' | 'save' | 'disconnect', env = false) {
    if (busy) return
    const remove = task === 'disconnect'
    act(task)
    notify('')
    try {
      const data = await api<Access>(
        remove ? 'live/connection' : 'live/connection/' + task,
        remove ? 'DELETE' : 'POST',
        remove
          ? undefined
          : env
            ? { use_env: true }
            : active
              ? { key: field.current?.value.trim() }
              : {},
      )
      refresh(data)
      const success = data.result === 'connected'
      if (remove && data.result === 'missing') {
        notify('Подключение отключено.')
        clear()
      } else if (success && task === 'save') {
        clear()
        notify('Ключ проверен. Подключение сохранено.')
      } else if (success) {
        notify(
          active
            ? 'Проверка пройдена. Нажмите «Сохранить» для подключения.'
            : 'Подключено. Поисковая квота не проверялась.',
        )
      } else notify(messages[data.result || 'response'] || 'Ошибка проверки')
    } catch {
      notify('Нет связи с локальным сервером')
    } finally {
      act('')
      open('')
    }
  }
  return (
    <section className="panel connection">
      <h2>
        <KeyRound />
        YouTube Data API v3
      </h2>
      <div className={'connection-state ' + (c.available ? 'enabled' : '')} role="status">
        {busy ? <LoaderCircle className="spin" /> : c.available ? <ShieldCheck /> : <Unplug />}
        {busy ? (action === 'disconnect' ? 'Отключение' : messages.testing) : messages[c.status]}
      </div>
      {c.available && (
        <small>
          Источник ключа ·{' '}
          {c.source === 'windows' ? 'Windows Credential Manager' : 'переменная окружения'}
        </small>
      )}
      {active && (
        <label className="field mt-4">
          {editing ? 'Новый API-ключ' : 'API-ключ'}
          <input
            type="password"
            ref={field}
            autoComplete="off"
            autoCapitalize="off"
            spellCheck={false}
            maxLength={256}
            readOnly={busy}
            placeholder="Введите ключ Google Cloud"
            onChange={(e) => {
              setReady(!!e.target.value.trim())
              notify('')
            }}
          />
        </label>
      )}
      <div className="conn-actions">
        <button className="btn" disabled={busy || (active && !ready)} onClick={() => request('test')}>
          <ShieldCheck />
          Проверить подключение
        </button>
        {active ? (
          <button className="btn primary" disabled={busy || !ready} onClick={() => request('save')}>
            <Save />
            Сохранить
          </button>
        ) : (
          <button
            className="btn"
            disabled={busy}
            onClick={() => {
              setEditing(true)
              notify('')
            }}
          >
            <Replace />
            Заменить ключ
          </button>
        )}
        {editing && (
          <button
            className="btn"
            disabled={busy}
            onClick={() => {
              clear()
              notify('')
            }}
          >
            Отмена
          </button>
        )}
        {c.available && !editing && (
          <button className="btn danger" disabled={busy} onClick={() => open('disconnect')}>
            <Unplug />
            Отключить
          </button>
        )}
        {c.env && !c.available && (
          <button className="btn" disabled={busy} onClick={() => request('save', true)}>
            Подключить из окружения
          </button>
        )}
      </div>
      {feedback && (
        <p className="feedback" role="status">
          {feedback}
        </p>
      )}
      <p>
        В{' '}
        <a href="https://console.cloud.google.com/apis/credentials" target="_blank" rel="noopener">
          Google Cloud Console <ExternalLink />
        </a>{' '}
        включите YouTube Data API v3 и создайте ключ только для этого API. Введите ключ в поле выше.
      </p>
      <p>
        Проверка и сохранение расходуют по одной единице обычной квоты за попытку. Остаток поиска Google
        не проверяется. В Windows ключ сохраняется в диспетчере учётных данных.
      </p>
      <button className="link mt-3" onClick={() => open('policy')}>
        Условия YouTube и конфиденциальность
      </button>
      {modal === 'policy' && <Policy close={() => open('')} />}
      {modal === 'disconnect' && (
        <Modal title="Отключить YouTube?" close={() => open('')}>
          <p>
            Сохранённый ключ будет удалён, автопоиск выключен. Переменную окружения, если она есть,
            EditScout перестанет использовать. Личные заметки сохранятся.
          </p>
          <div className="foot">
            <button className="btn" onClick={() => open('')}>
              Отмена
            </button>
            <button className="btn destructive" disabled={busy} onClick={() => request('disconnect')}>
              Отключить
            </button>
          </div>
        </Modal>
      )}
      <p>Поиск · осталось до {quota.remaining} из 100 вызовов по локальной оценке</p>
    </section>
  )
}

export function BudgetPanel({ access, refresh }: { access: Access; refresh: (a: Access) => void }) {
  const { quota: q } = access
  const [draft, edit] = useState(q.budget)
  const [feedback, notify] = useState('')
  const total = Object.values(draft).reduce((a, b) => a + b, 0)
  const valid = total === 100 && Object.values(draft).every((n) => n >= 0 && Number.isInteger(n))
  async function save() {
    try {
      refresh(await api<Access>('live/quota', 'PUT', draft))
      notify('Распределение сохранено')
    } catch {
      notify('Не удалось сохранить распределение')
    }
  }
  return (
    <section className="panel connection">
      <h2>
        <Gauge />
        Локальный бюджет
      </h2>
      <dl className="facts">
        <div>
          <dt>Запросы поиска</dt>
          <dd>{q.total} из 100</dd>
        </div>
        <div>
          <dt>Оценка остатка</dt>
          <dd>{q.remaining}</dd>
        </div>
        <div>
          <dt>Остальные методы</dt>
          <dd>{q.used.other} из 10 000</dd>
        </div>
        <div>
          <dt>Сброс по местному времени</dt>
          <dd>{when(q.reset)}</dd>
        </div>
      </dl>
      {q.blocked.length > 0 && (
        <p className="error">
          Google сообщил об исчерпании квоты. Категория ·{' '}
          {q.blocked.map((k) => (k === 'search' ? 'поиск' : 'другие методы')).join(', ')}.
        </p>
      )}
      <h3 className="mt-5">Распределение вызовов поиска</h3>
      {(Object.keys(labels) as (keyof Budget)[]).map((k) => (
        <label className="weight" key={k}>
          {labels[k]}
          {k !== 'reserve' && <small>потрачено {q.used[k]}</small>}
          <input
            aria-label={'Бюджет · ' + labels[k]}
            type="number"
            min="0"
            max="100"
            value={draft[k] || ''}
            placeholder="0"
            onChange={(e) => {
              notify('')
              edit({ ...draft, [k]: Number(e.target.value) })
            }}
          />
        </label>
      ))}
      <div className="conn-actions">
        <strong className={valid ? 'high' : 'error'}>Всего {total} / 100</strong>
        <button className="btn" disabled={!valid} onClick={save}>
          <Check />
          Сохранить бюджет
        </button>
      </div>
      {feedback && <p role="status">{feedback}</p>}
      <p>
        Резерв тратится только после ручного перераспределения. Накопленные расходы сохраняются. Новый
        день начинается в полночь по тихоокеанскому времени США.
      </p>
      <p>
        Здесь учтены только попытки EditScout на этом компьютере. Сверяйтесь с{' '}
        <a
          href="https://console.cloud.google.com/apis/api/youtube.googleapis.com/quotas"
          target="_blank"
          rel="noopener"
        >
          квотами Google Cloud <ExternalLink />
        </a>
        .
      </p>
    </section>
  )
}
