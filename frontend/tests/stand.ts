import { expect, type Page } from '@playwright/test'
const colors = ['#eda85d', '#91cdc3', '#bd9bec', '#e29281']
const captions = [
  ['Кофейня', 'во дворе'],
  ['Как выбрать', 'зерно'],
  ['Первый', 'бизнес'],
  ['Планировка', 'кофейни'],
]
function graphic(i: number, avatar: boolean) {
  const color = colors[i]
  const drawing = [
    '<path d="M5 32H85V59Q85 94 45 94T5 59Z" fill="#fff5e1"/><path d="M85 40C121 30 117 76 85 70M30 20Q20 10 31 0M59 20Q49 10 60 0" fill="none" stroke="#fff5e1" stroke-width="7"/><ellipse cx="45" cy="35" rx="33" ry="5" fill="#583522"/>',
    '<g transform="rotate(34 50 50)"><ellipse cx="50" cy="50" rx="34" ry="53" fill="#533027"/><path d="M50 0C77 36 15 62 50 102" stroke="#f4d0a8" stroke-width="5" fill="none"/></g>',
    '<path d="M0 34L50 5L100 34V95H0Z" fill="#fff1ce"/><path d="M16 32H84" stroke="#563978" stroke-width="5"/><path d="M16 53H38V95H16ZM55 53H85V76H55Z" fill="#49305f"/>',
    '<path d="M0 0H100V100H0ZM60 0V45H100M0 60H40V100" stroke="#fff1ce" fill="none" stroke-width="5"/>',
  ][i]
  const content = avatar
    ? '<g transform="translate(24 22) scale(.54)">' + drawing + '</g>'
    : '<path d="M0 0H440L306 360H0Z" fill="#17252a"/><circle cx="548" cy="180" r="126" fill="#ffffff" opacity=".18"/><g transform="translate(462,100) scale(1.55)">' +
      drawing +
      '</g><g fill="#fff8f0" font-family="Arial" font-weight="700"><text x="34" y="65" font-size="19" letter-spacing="3">ТЕСТ  /  0' +
      (i + 1) +
      '</text><text x="34" y="189" font-size="50">' +
      captions[i][0] +
      '</text><text x="34" y="244" font-size="50">' +
      captions[i][1] +
      '</text></g>'
  return (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ' +
    (avatar ? '100 100' : '700 360') +
    '"><rect width="100%" height="100%" fill="' +
    color +
    '"/>' +
    content +
    '</svg>'
  )
}
export async function offline(page: Page) {
  const issues: string[] = []
  page.on('pageerror', (e) => issues.push(e.name))
  page.on('console', (e) => {
    if (e.type() === 'error') issues.push(e.text().slice(0, 80))
  })
  page.on('response', (r) => {
    if (r.status() >= 400) issues.push(String(r.status()))
  })
  await page.route('**/*', (route) => {
    const url = new URL(route.request().url())
    if (url.origin === 'http://127.0.0.1:18867') return route.continue()
    if (
      url.origin === 'http://player.localhost:18867' &&
      ['/yt-player.html', '/yt-player.js'].includes(url.pathname)
    )
      return route.continue()
    if (url.href === 'https://www.youtube.com/iframe_api')
      return route.fulfill({
        contentType: 'application/javascript',
        body: `window.YT={Player:class {
        constructor(_, {events}) {
          let state=0
          const set = data => {state=data;events.onStateChange({data})}
          events.onReady({target:{playVideo:()=>set(1),pauseVideo:()=>set(2),getPlayerState:()=>state}})
        }
      }};window.onYouTubeIframeAPIReady()`,
      })
    if (url.host === 'stand.ytimg.com')
      return route.fulfill({
        contentType: 'image/svg+xml',
        body: graphic(Number(url.pathname.slice(-1)), url.pathname.includes('portrait')),
      })
    if (url.host === 'www.youtube-nocookie.com' && url.pathname.startsWith('/embed/standclip'))
      return route.fulfill({
        contentType: 'text/html; charset=utf-8',
        body: '<body style="margin:0;color:#fff;background:#101018;font:15px Arial;display:grid;place-content:center;text-align:center;gap:10px"><strong>Тестовый плеер</strong>Видеопоток отключён</body>',
      })
    issues.push('unexpected host')
    return route.abort()
  })
  return issues
}
export function actions(page: Page) {
  const button = (name: string) => page.getByRole('button', { name, exact: true })
  const nav = (name: string) => page.locator('nav a[href="#' + name + '"]')
  const fit = async () => {
    await expect
      .poll(() => page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth))
      .toBeLessThanOrEqual(1)
    if (await page.locator('dialog[open]').count())
      await expect
        .poll(() =>
          page
            .locator('dialog[open]')
            .last()
            .evaluate((e) => e.scrollWidth - e.clientWidth),
        )
        .toBeLessThanOrEqual(1)
  }
  return { button, nav, fit }
}
