import { useId } from 'react'
import type { Creator, Platform } from './types'

export function NetworkIcon({ platform }: { platform: Platform }) {
  const id = useId()
  return platform === 'YouTube' ? (
    <svg viewBox="0 0 24 24" className="network" aria-label={platform} role="img">
      <rect width="23" height="16.5" x=".5" y="3.75" rx="5" fill="#ff3447" />
      <path fill="white" d="M10 8v8l6.6-4z" />
    </svg>
  ) : (
    <svg viewBox="0 0 24 24" className="network" aria-label={platform} role="img">
      <defs>
        <radialGradient id={id} cx="10%" cy="100%" r="119%">
          <stop stopColor="#ffd040" />
          <stop offset=".34" stopColor="#ff6a2d" />
          <stop offset=".65" stopColor="#f52778" />
          <stop offset=".9" stopColor="#a137cc" />
          <stop offset="1" stopColor="#754dea" />
        </radialGradient>
      </defs>
      <rect x="1" y="1" width="22" height="22" rx="6.5" fill={'url(#' + id + ')'} />
      <g stroke="white" fill="none" strokeWidth="1.8">
        <rect x="5" y="5" width="14" height="14" rx="4.4" />
        <circle cx="12" cy="12" r="3.3" />
      </g>
      <circle fill="white" cx="16.5" cy="7.6" r="1.1" />
    </svg>
  )
}

const palettes = [
  ['#fac6aa', '#ee9477', '#4a2727', '#344863'],
  ['#b4c6ed', '#6f8ebd', '#232133', '#1f283c'],
  ['#e4bcde', '#9e76ad', '#6a3929', '#68314b'],
  ['#b0dbce', '#699f9b', '#302326', '#253e40'],
  ['#efd1a3', '#d99b6c', '#372326', '#ede2c5'],
  ['#9ecde5', '#5d91ac', '#a55a32', '#344061'],
  ['#d2c6f4', '#937dc5', '#382833', '#674e9a'],
  ['#eff0bd', '#a9b979', '#683921', '#3d545c'],
  ['#f7c5bf', '#bd8587', '#77301f', '#ffe6cd'],
  ['#e2dae2', '#9990b5', '#282834', '#2b2b3e'],
  ['#ffcfab', '#cf9670', '#ce874c', '#76373b'],
  ['#b4cbe1', '#7aa2c6', '#46332d', '#ce7247'],
]
const cuts = [
  'M27 44C17 17 34 4 52 9C70 5 83 20 73 46L67 32L64 25Q51 33 37 27L32 37L31 47Z',
  'M27 45Q17 29 27 19L23 18Q36 -2 58 9Q76 7 76 31L71 45L65 22Q47 32 35 27L30 44Z',
  'M27 45L21 31Q17 22 25 21Q19 12 33 12Q32 3 44 7Q49 0 58 9Q70 5 71 16Q81 17 77 28L72 46L68 31Q59 34 56 25Q49 32 44 26Q41 33 32 31L31 45Z',
  'M27 42Q19 17 33 16C41 4 63 6 69 17Q79 20 73 43L68 31L62 23Q47 40 34 34L31 46Z',
]
const fringes = [
  'M22 60C11 30 23 4 48 7C70 0 88 27 76 62L70 67Q72 39 57 23Q48 36 31 37L27 67Z',
  'M25 61Q10 15 41 9Q58 2 71 17Q86 31 75 64Q73 39 65 34Q45 33 39 21Q27 33 25 61Z',
  'M24 59C13 33 21 10 40 10C62 -1 86 24 75 57L68 36L37 34L34 26L31 37Z',
  'M25 54Q11 6 49 9Q84 6 74 53L69 35Q59 34 50 20Q41 34 31 35Z',
]

export function Portrait({ c }: { c: Creator }) {
  const id = useId()
  if (c.avatar === null) return <span>{c.name.slice(0, 1)}</span>
  const f = c.female
  const n = c.avatar * 37 + Math.floor(c.avatar / 7) * 13 + 5
  const [light, dark, hair, shirt] = palettes[n % palettes.length]
  const [skin, shade] = [
    ['#ffdcbb', '#d18866'],
    ['#f7c097', '#b96950'],
    ['#efb088', '#ae5d44'],
    ['#ffe1c5', '#e79878'],
    ['#e4a17b', '#97452f'],
  ][Math.floor(n / 9) % 5]
  const style = Math.floor(n / 13) % 4
  const beard = !f && n % 3 !== 1
  const glasses = n % 5 === 1
  return (
    <svg viewBox="0 0 100 100" className="portrait" aria-hidden="true">
      <defs>
        <linearGradient id={id + 'bg'} x2=".75" y2="1">
          <stop stopColor={light} />
          <stop offset="1" stopColor={dark} />
        </linearGradient>
        <linearGradient id={id + 'skin'} x2=".9" y2=".55">
          <stop stopColor={skin} />
          <stop offset=".58" stopColor={skin} />
          <stop offset="1" stopColor={shade} />
        </linearGradient>
        <linearGradient id={id + 'hair'} x2=".15" y2="1">
          <stop stopColor={hair} />
          <stop offset="1" stopColor="#1b1421" />
        </linearGradient>
      </defs>
      <rect width="100" height="100" fill={'url(#' + id + 'bg)'} />
      <g transform={n % 2 ? 'translate(100 0)scale(-1 1)' : undefined}>
        {f && (
          <path
            fill={'url(#' + id + 'hair)'}
            d={
              style === 3
                ? 'M21 67Q11 6 50 10Q89 8 79 67L62 76H34Z'
                : 'M13 89Q20 72 19 41C17 2 56 1 66 18Q83 24 81 49Q81 73 90 90Z'
            }
          />
        )}
        <path d="M7 104Q9 82 29 79L39 74H60L71 79Q93 83 94 104" fill={shirt} />
        <path d="M59 75Q65 92 61 104H96Q90 79 67 78Z" fill="#16142a" opacity=".22" />
        <path d="M39 59V75L33 78Q49 96 66 78L60 74V59Z" fill={shade} />
        <path d="M39 65V75L34 78Q42 87 50 86L58 77Z" fill={skin} />
        <g transform={'rotate(' + ((n % 7) - 3) * 2 + ' 50 50)'}>
          <ellipse cx="28" cy="47" rx="5" ry="8" fill={shade} />
          <ellipse cx="71" cy="47" rx="5" ry="8" fill={shade} />
          <path
            d={
              f
                ? 'M28 35Q28 14 48 14Q71 12 71 37L69 53Q64 67 52 72Q47 75 41 70Q30 61 29 51Z'
                : 'M28 33Q28 15 49 15Q70 13 71 34L69 56Q68 65 55 72Q49 76 40 70L30 59Z'
            }
            fill={'url(#' + id + 'skin)'}
          />
          <path d={f ? fringes[style] : cuts[style]} fill={hair} />
          <path d="M29 22Q40 6 59 13Q45 13 29 22" opacity=".2" fill="#fff" />
          {beard && (
            <path
              d="M29 45L35 55L42 54L54 54L62 56L70 44L69 58Q56 82 39 70L30 59Z"
              fill={hair}
              opacity=".74"
            />
          )}
          {[39, 58].map((x, i) => (
            <g key={x}>
              <path
                d={'M' + (x - 6) + ' 39q6 -4 12 0'}
                fill="none"
                stroke={hair}
                strokeWidth={f ? 1.8 : 3}
                strokeLinecap="round"
              />
              <path d={'M' + (x - 4) + ' 45q4 -5 8 0q-3 3 -8 0'} fill="#fff6e9" />
              <ellipse cx={x - 0.8} cy="44.6" rx="2.15" ry="2.6" fill="#2c1d28" />
              <circle cx={x - 1} cy="44" r=".7" fill="white" />
              {f && (
                <>
                  <path
                    d={'M' + (x - 5) + ' 45q4 -5 10 -.5'}
                    stroke="#442432"
                    strokeWidth="1.45"
                    fill="none"
                  />
                  <ellipse cx={x + (i ? 3 : -3)} cy="51" rx="5" ry="2.6" fill="#d25f57" opacity=".31" />
                </>
              )}
              {glasses && (
                <circle
                  cx={x}
                  cy="45"
                  r="8.5"
                  fill="#36303d"
                  fillOpacity=".09"
                  stroke="#302633"
                  strokeWidth="1.9"
                />
              )}
            </g>
          ))}
          {glasses && <path d="M47 44h3" stroke="#302633" strokeWidth="2" />}
          <path
            d="M48 45l-3 7 5 1"
            stroke="#b26751"
            strokeWidth="1.5"
            fill="none"
            strokeLinecap="round"
          />
          <path d="M41 58Q48 61 56 57Q50 66 41 58" fill={f ? '#aa3b45' : '#783d36'} />
          <path d="M43 59Q49 60 54 58.5Q49 62 43 59" fill="#ffede0" />
          {f && (
            <>
              <circle cx="27" cy="55" r="2.5" fill="#ffd897" />
              <circle cx="72" cy="55" r="2.5" fill="#ffd897" />
            </>
          )}
        </g>
        {n % 3 === 0 && (
          <path d="M28 78L38 73L49 86L60 73L71 79L61 91L49 86L37 91Z" fill="#fff" opacity=".7" />
        )}
      </g>
    </svg>
  )
}

export function Avatar({ c }: { c: Creator }) {
  return (
    <span className="avatar">
      <Portrait c={c} />
      <span className="badge">
        <NetworkIcon platform={c.platform} />
      </span>
    </span>
  )
}
