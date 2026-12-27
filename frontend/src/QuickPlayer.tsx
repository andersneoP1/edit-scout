import { useEffect, useRef, useState, type RefObject } from 'react'
import { ExternalLink, Play } from 'lucide-react'
import { canEmbed, type Video } from './liveData'

const bridge = 'http://player.localhost' + (location.port ? ':' + location.port : '')
const messages = {
  ready: 'Плеер готов · Пробел для воспроизведения',
  playing: 'Воспроизводится · Пробел для паузы',
  paused: 'Пауза · Пробел для продолжения',
  blocked: 'Браузер ограничил управление. Нажмите кнопку в плеере.',
  error: 'Плеер сообщил об ошибке. Откройте ролик на YouTube.',
  unavailable: 'Управление с клавиатуры недоступно. Используйте плеер или ссылку.',
}
type PlayerState = keyof typeof messages

export function QuickPlayer({
  item,
  control,
}: {
  item: Video
  control: RefObject<(() => void) | null>
}) {
  const allowed = canEmbed(item)
  const frame = useRef<HTMLIFrameElement>(null)
  const [opened, setOpened] = useState(false)
  const [state, setState] = useState<PlayerState>()
  useEffect(() => {
    if (!allowed) return
    control.current = () => {
      if (!opened) setOpened(true)
      else frame.current?.contentWindow?.postMessage('editscout:toggle', bridge)
    }
    const receive = (event: MessageEvent) => {
      if (
        event.origin !== bridge ||
        event.source !== frame.current?.contentWindow ||
        typeof event.data !== 'string'
      )
        return
      const next = event.data.replace(/^editscout:/, '')
      if (Object.hasOwn(messages, next)) setState(next as PlayerState)
    }
    window.addEventListener('message', receive)
    const timer = opened
      ? window.setTimeout(() => setState((old) => old ?? 'unavailable'), 12000)
      : undefined
    return () => {
      control.current = null
      window.clearTimeout(timer)
      window.removeEventListener('message', receive)
    }
  }, [control, allowed, opened])
  return (
    <>
      {opened && allowed ? (
        <iframe
          className="quick-frame"
          title="Плеер YouTube"
          ref={frame}
          src={bridge + '/yt-player.html#' + item.video + '/' + location.hostname}
          allow="autoplay; encrypted-media; picture-in-picture; fullscreen"
          referrerPolicy="strict-origin-when-cross-origin"
          allowFullScreen
        />
      ) : (
        item.thumbnail && <img className="quick-frame" src={item.thumbnail} alt="Обложка YouTube" />
      )}
      <div className="conn-actions">
        {allowed && !opened && (
          <button className="btn" onClick={() => setOpened(true)}>
            <Play />
            Открыть плеер
          </button>
        )}
        <a
          className="btn"
          target="_blank"
          rel="noopener"
          href={'https://www.youtube.com/watch?v=' + item.video}
        >
          Открыть на YouTube <ExternalLink />
        </a>
      </div>
      <p className="live-hint" role="status">
        {allowed
          ? opened
            ? state
              ? messages[state]
              : 'Загрузка плеера YouTube…'
            : 'Плеер подключится после открытия.'
          : 'Встраивание недоступно или не подтверждена маркировка аудитории. Откройте ролик на YouTube.'}
      </p>
    </>
  )
}
