// Кадры для испытаний. Ни изображений, ни шрифтов с внешних адресов.
import { createRequire } from 'node:module'
import { readFile } from 'node:fs/promises'
import { join } from 'node:path'
const { chromium } = createRequire(
  new URL('../frontend/package.json', import.meta.url),
)('playwright')
const folder = process.argv[2]
const slides = JSON.parse(await readFile(join(folder, 'cards.json'), 'utf8'))
const browser = await chromium.launch()
const cream = '#FFF2D9',
  ink = '#182F2E',
  red = '#CF492B',
  blue = '#294EB0',
  tea = '#B8DBAD',
  sun = '#FFC23E'
const palettes = [
  [ink, cream, sun, red],
  [cream, ink, red, sun],
  [blue, cream, tea, ink],
  [sun, ink, cream, blue],
]
const icons = [
  '<path d="M315 170h48a67 67 0 1 1 0 134h-49" stroke="currentColor" stroke-width="31" fill="none"/><path d="M65 135H340V263Q340 366 207 366Q65 366 65 254Z" fill="currentColor"/><ellipse cx="202" cy="141" rx="119" ry="22" fill="var(--pop)"/><path d="M144 84c-35-24 35-34 0-60M207 84c-35-24 35-34 0-60M267 84c-35-24 35-34 0-60" fill="none" stroke="currentColor" stroke-width="14" stroke-linecap="round"/><rect x="33" y="385" width="339" height="22" rx="11" fill="currentColor"/>',
  '<rect x="65" y="114" width="340" height="295" rx="13" fill="currentColor"/><path d="M79 40h307l65 130H20Z" fill="var(--pop)"/><path d="M136 40l-30 130h76L198 40h64l15 130h75L321 40Z" fill="currentColor"/><path fill="var(--pop)" d="M103 219h120v91H103zm169 0h91v190h-91Z"/><circle cx="293" cy="311" r="8" fill="currentColor"/>',
  '<g transform="rotate(-11 230 240)"><rect x="44" y="41" width="365" height="346" rx="24" fill="currentColor"/><path d="M100 145H351M100 205h97M100 264h83M100 319h73" stroke="var(--pop)" stroke-width="21"/><path d="M232 256l40 45 75-98" stroke="var(--pop)" stroke-linecap="round" stroke-linejoin="round" stroke-width="30" fill="none"/></g>',
  '<circle cx="226" cy="214" r="182" fill="currentColor"/><circle cx="226" cy="214" r="156" fill="var(--pop)"/><path d="M226 97v114l77 59" stroke="currentColor" stroke-linecap="round" stroke-width="28" fill="none"/><circle cx="226" cy="214" r="21" fill="currentColor"/>',
  '<g fill="currentColor"><rect x="43" y="260" width="80" height="143" rx="9"/><rect x="176" y="175" width="80" height="228" rx="9"/><rect x="312" y="88" width="80" height="315" rx="9"/></g><path d="M60 192L220 40m-75 0h75v75" stroke="var(--pop)" stroke-width="32" fill="none" stroke-linecap="round" stroke-linejoin="round"/>',
  '<path d="M56 81H302a60 60 0 0 1 60 60v109a60 60 0 0 1-60 60h-96l-90 80v-80H56A46 46 0 0 1 10 264V127A46 46 0 0 1 56 81Z" fill="currentColor"/><circle cx="276" cy="238" r="140" fill="var(--pop)"/><path d="M220 227l44 47 81-90" stroke="currentColor" stroke-width="25" fill="none" stroke-linecap="round" stroke-linejoin="round"/>',
]
try {
  const page = await browser.newPage()
  await page.route('**/*', (r) => r.abort())
  for (const [i, slide] of slides.entries()) {
    const portrait = slide.portrait
    const w = portrait ? 720 : 1280,
      h = portrait ? 1280 : 720
    await page.setViewportSize({ width: w, height: h })
    const [bg, fg, accent, pop] = palettes[slide.color]
    const html = `<!doctype html><html lang="ru"><meta charset=utf-8>
    <style>*{box-sizing:border-box}body{margin:0;background:${bg};color:${fg};font:500 24px Arial,sans-serif;overflow:hidden;--pop:${pop}}
    main{height:100vh;padding:${portrait ? 54 : 68}px;display:flex;flex-direction:column}
    header,footer{display:flex;align-items:center;justify-content:space-between;letter-spacing:3px;font-weight:bold}
    header{border-bottom:2px solid;padding-bottom:24px}footer{font-size:21px;letter-spacing:2px}
    section{display:flex;flex:1;align-items:center;justify-content:space-between;flex-direction:${portrait ? 'column-reverse' : 'row'};${portrait ? 'padding:54px 0 200px;' : slide.caption ? 'padding-bottom:92px;' : ''}}
    .number{font-size:28px;margin-bottom:20px;font-weight:bold}
    h1{margin:0;font-weight:800;font-size:${portrait ? 77 : 84}px;line-height:.99;letter-spacing:-3px;width:610px}
    svg{display:block;width:${portrait ? 447 : slide.caption ? 405 : 472}px;color:${slide.color === 3 ? ink : accent}}
    .caption{position:fixed;bottom:${portrait ? 120 : 108}px;left:50%;transform:translateX(-50%);background:#101919;color:white;font-size:${portrait ? 28 : 34}px;border-radius:10px;padding:13px 25px;text-align:center;min-width:${portrait ? 570 : 790}px}
    .mark{width:58px;border:5px solid;display:inline-block;vertical-align:middle;margin-right:14px}</style>
    <main><header><span>СВОЁ ДЕЛО</span><span>ВЫПУСК 01</span></header>
    <section><div><div class=number>ГЛАВА ${String(slide.chapter).padStart(2, '0')}</div><h1>${slide.title}</h1></div>
    <svg viewBox="0 0 460 440" xmlns="http://www.w3.org/2000/svg">${icons[slide.icon]}</svg></section>
    <footer><span><i class="mark"></i>КОФЕЙНЯ</span><span>ТЕСТОВЫЙ РОЛИК</span></footer>
    ${slide.caption ? '<div class="caption">' + slide.caption + '</div>' : ''}</main></html>`
    await page.setContent(html)
    if (
      await page.evaluate(() => {
        const caption = document
          .querySelector('.caption')
          ?.getBoundingClientRect()
        if (!caption) return false
        return ['svg', 'h1'].some(
          (tag) =>
            document.querySelector(tag).getBoundingClientRect().bottom >
            caption.top - 4,
        )
      })
    )
      throw Error('Подпись пересекает содержимое кадра ' + i)
    if (
      await page.evaluate(
        () =>
          document.documentElement.scrollWidth > innerWidth ||
          document.documentElement.scrollHeight > innerHeight,
      )
    )
      throw Error('Кадр не помещается ' + i)
    await page.screenshot({ path: join(folder, 'card-' + i + '.png') })
  }
} finally {
  await browser.close()
}
