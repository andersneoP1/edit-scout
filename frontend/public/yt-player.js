// Официальный IFrame Player API загружается только здесь, после команды владельца.
;(() => {
  if (location.hostname !== 'player.localhost' || window.parent === window) return
  const [id, host] = location.hash.slice(1).split('/')
  if (!/^[\w-]{1,128}$/.test(id) || !['127.0.0.1', 'localhost'].includes(host)) return
  const origin = location.protocol + '//' + host + (location.port ? ':' + location.port : '')
  const send = (state) => window.parent.postMessage('editscout:' + state, origin)
  const frame = document.createElement('iframe')
  frame.id = 'youtube'
  frame.title = 'Видео на YouTube'
  frame.allow = 'autoplay; encrypted-media; picture-in-picture; fullscreen'
  frame.allowFullscreen = true
  frame.referrerPolicy = 'strict-origin-when-cross-origin'
  frame.src =
    'https://www.youtube-nocookie.com/embed/' +
    id +
    '?enablejsapi=1&origin=' +
    encodeURIComponent(location.origin)
  document.body.appendChild(frame)
  window.onYouTubeIframeAPIReady = () => {
    window.editScoutPlayer = new window.YT.Player(frame.id, {
      events: {
        onReady({ target }) {
          send('ready')
          window.addEventListener('message', (event) => {
            if (
              event.source !== window.parent ||
              event.origin !== origin ||
              event.data !== 'editscout:toggle'
            )
              return
            if (target.getPlayerState() === 1) target.pauseVideo()
            else target.playVideo()
          })
        },
        onStateChange({ data }) {
          if (data === 1) send('playing')
          if (data === 2 || data === 0) send('paused')
        },
        onAutoplayBlocked() {
          send('blocked')
        },
        onError() {
          send('error')
        },
      },
    })
  }
  const api = document.createElement('script')
  api.src = 'https://www.youtube.com/iframe_api'
  api.onerror = () => send('unavailable')
  document.head.appendChild(api)
})()
