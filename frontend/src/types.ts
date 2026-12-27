export type Platform = 'Instagram' | 'YouTube'
export type View = 'cards' | 'table'
export type Sort = 'score' | 'followers' | 'views' | 'recent' | 'editing' | 'name'
export type Status = 'Новый' | 'Просмотрен' | 'Подходит' | 'Не подходит'
export type Weights = Record<
  'potential' | 'format' | 'frequency' | 'shorts' | 'product' | 'contact',
  number
>
export type Filters = {
  query: string
  platform: Platform | null
  instagram: number
  min_followers: number | null
  max_followers: number | null
  min_views: number | null
  max_views: number | null
  language: string | null
  topic: string | null
  days: number | null
  since: string | null
  monthly: number | null
  format: string | null
  editing: string | null
  filming: string | null
  subtitles: boolean | null
  inserts: boolean | null
  shorts: boolean | null
  product: boolean | null
  contact: boolean | null
  min_score: number
  limit: number
  unseen: boolean
}
export type Settings = { filters: Filters; weights: Weights; view: View; sort: Sort }
export type State = {
  saved: boolean
  favorite: boolean
  excluded: boolean
  viewed: boolean
  status: Status
  note: string
}
export type Creator = {
  id: string
  name: string
  username: string
  avatar: number
  female: boolean
  platform: Platform
  topic: string
  bio: string
  followers: number
  views: number
  last: string
  monthly: number
  format: string
  language: string
  product: string | null
  contact: string | null
  posts: { title: string; seconds: number; views: number; published: string }[]
  filming: number
  subtitles: boolean
  inserts: boolean
  shorts: boolean
  metrics: Record<string, number | null>
}
export type Person = {
  creator: Creator
  state: State
  analysis: {
    editing: number
    confidence: number
    strengths: string[]
    weaknesses: string[]
    services: string[]
    verify: string[]
  }
  match: { score: number; priority: string; factors: Weights; reason: string }
}
export type Choices = {
  topic: string[]
  format: string[]
  language: string[]
  quality: string[]
  status: Status[]
}
export type Preset = { id: number; name: string; filters: Filters }
export type Entry = { id: number; created: string; filters: Filters; count: number; duration: number }
export type Workspace = {
  version: string
  settings: Settings
  defaults: Settings
  choices: Choices
  people: Person[]
  results: string[]
  presets: Preset[]
  history: Entry[]
}
export type Progress = { stage: number; total: number; processed: number; found: number }
export type Page = 'search' | 'database' | 'favorites' | 'history' | 'settings'
