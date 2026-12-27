import { defaults, type Options, type Phrase, type Preset } from './liveData'

type Recipe = [string, string[], Partial<Options>?]
const recipes: Recipe[] = [
  ['Предприниматели', ['t1-21', 't2-21', 't1-22']],
  ['Экспертные каналы', ['t15-1', 't10-23', 't9-23']],
  ['Недвижимость', ['t3-21', 't3-22', 't3-23']],
  ['Психологи', ['t4-21', 't4-22', 't4-24']],
  ['Молодые авторы', ['t15-21', 't15-23', 't15-24'], { order: 'date' }],
  ['Длинные разговорные ролики', ['t2-24', 't1-17', 't4-16'], { videoDuration: 'long' }],
  ['Интервью и подкасты', ['t1-16', 't7-16', 't8-18']],
  ['Новые публикации', ['t15-1', 't1-21', 't3-21'], { order: 'date' }],
  ['Авторы образовательного контента', ['t8-22', 't8-23', 't8-24']],
]

export function starterPresets(library: Phrase[]): Preset[] {
  const byId = new Map(library.filter((p) => p.active).map((p) => [p.id, p]))
  return recipes.flatMap(([name, ids, options]) => {
    const rows = ids.map((id) => byId.get(id)).filter((row): row is Phrase => !!row)
    if (!rows.length) return []
    return [
      {
        name,
        spec: {
          mode: 'topic' as const,
          topics: [...new Set(rows.map((row) => row.topic))],
          queries: rows.map((row) => row.text),
          options: { ...defaults, ...options },
        },
      },
    ]
  })
}
