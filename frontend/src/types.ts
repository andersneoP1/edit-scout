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
export type EvidenceStatus =
  | 'not_analyzed'
  | 'queued'
  | 'analyzing'
  | 'completed'
  | 'insufficient_data'
  | 'failed'
  | 'manual_review'
export type PublicationAnalysis = {
  origin: 'demo' | 'manual' | 'local_analysis' | null
  status: EvidenceStatus
  editing: number | null
  filming: number | null
  confidence: number | null
  completeness: number | null
  metrics: Record<string, number | null>
  user_rating: string | null
}
export type Creator = {
  id: string
  name: string
  platform: Platform
  username: string | null
  avatar: number | null
  female: boolean | null
  topic: string | null
  bio: string | null
  followers: number | null
  views: number | null
  last: string | null
  monthly: number | null
  format: string | null
  language: string | null
  product: string | null
  contact: string | null
  posts: {
    title: string
    seconds: number | null
    views: number | null
    published: string | null
    analysis: PublicationAnalysis
  }[]
  filming: number | null
  subtitles: boolean | null
  inserts: boolean | null
  shorts: boolean | null
  metrics: Record<string, number | null>
  availability: Record<string, 'known' | 'absent' | 'unknown' | 'not_analyzed' | 'unavailable' | 'error'>
}
export type Person = {
  creator: Creator
  state: State
  analysis: {
    editing: number | null
    confidence: number | null
    status: EvidenceStatus
    completeness: number | null
    strengths: string[]
    weaknesses: string[]
    services: string[]
    verify: string[]
  }
  match: { score: number | null; priority: string; factors: Partial<Weights>; reason: string }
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
