import type { Profile } from '../localData'
import type { Job } from '../jobs'

export type Depth = 'technical' | 'speech' | 'full'
export type Format = 'json' | 'md' | 'csv' | 'txt' | 'srt'
export type Span = { start: number; end: number }
export type Options = {
  depth: Depth
  profile: Profile
  start: number
  end: number | null
  short_min: number
  short_max: number
}
export type Weights = Record<string, number>
export type Tools = {
  ffmpeg: boolean
  ffprobe: boolean
  opencv: string | null
  numpy: string | null
  whisper: string | null
  ctranslate: string | null
  models: string[]
  model: string
  enabled: boolean
  profile: Profile
  algorithm: string
  weights: Weights
}
export type MediaInfo = {
  duration: number
  width: number
  height: number
  rotation: number
  aspect: string
  orientation: 'vertical' | 'horizontal' | 'square'
  fps: number | null
  video_codec: string
  audio: boolean
  audio_codec: string | null
  sample_rate: number | null
  channels: number | null
  audio_offset: number | null
  container: string
  size: number
}
export type Upload = {
  token: string
  name: string
  digest: string
  info: MediaInfo
  expires: number
  previous: Summary[]
}
export type Summary = {
  id: string
  filename: string
  digest: string
  created: string
  algorithm: string
  options: Options
  clip: Span
  models: {
    speech_id: string | null
    vision_model: string | null
    vision_digest: string | null
    ollama: string | null
    context: number | null
    opencv: string | null
  }
  duration_ms: number
  status: 'completed' | 'partial'
  overall: number | null
  coverage: number
  confidence: number | null
  revision: number
  note: string
  weights: Weights
}
export type Attempt = { duplicate: Summary; job: null } | { duplicate: null; job: Job }
export type Category = 'pause' | 'change' | 'issue' | 'idea'
export type Certainty = 'low' | 'medium' | 'high'
export type Moment = {
  code: string
  category: Category
  start: number
  end: number | null
  title: string
  observation: string
  source: string
  certainty: Certainty
  action: string | null
}
export type Criterion = {
  code: string
  name: string
  applicable: boolean | null
  score: number | null
  source: string
  observation: string
  coverage: number
  confidence: number
  explanation: string
  recommendation: string | null
  times: number[]
}
export type Rating = {
  criteria: Criterion[]
  weights: Weights
  overall: number | null
  coverage: number
  confidence: number | null
  counted: number
  explanation: string
  strengths: string[]
  weaknesses: string[]
}
export type Short = Span & {
  duration: number
  title: string
  summary: string
  hook: string
  reason: string
  visual: string
  context: string
  quote: string
  needs_context: boolean
}
export type Word = Span & { text: string; probability: number; attached: boolean }
export type Segment = Span & {
  text: string
  words: Word[]
  language: string
  language_probability: number
  avg_logprob: number
  no_speech_probability: number
}
export type Transcript = {
  model: string
  engine: string
  device: 'cpu' | 'cuda'
  language: string | null
  language_probability: number | null
  word_probability: number | null
  partial: boolean
  segments: Segment[]
}
export type Sound = {
  duration: number
  lufs: number | null
  rms_db: number | null
  peak_db: number | null
  silent: boolean
  quiet: Span[]
  clipping: Span[]
  jumps: { time: number; from_db: number; to_db: number }[]
  envelope: (number | null)[]
  limited: boolean
}
export type Scenes = {
  method: string
  fps: number
  sampled: number
  frames: { time: number; reason: string }[]
  changes: { time: number; delta: number; abrupt: boolean }[]
  static: Span[]
  zooms: (Span & { factor: number })[]
  localized_motion: Span[]
  scenes: Span[]
  mean: number
  median: number
  longest: Span[]
  distribution: (Span & { changes: number; mean_delta: number })[]
}
export type Finding = {
  label: string
  value: string
  explanation: string
  action: string | null
  certainty: Certainty
  source: string
}
export type Frame = {
  time: number
  reason: string
  edge: number
  context: number
  duration_ms: number
  load_ms: number | null
  tokens: number | null
  findings: Record<string, Finding>
}
export type Vision = { model: string; planned: number; failed: number; frames: Frame[] }
export type Report = {
  summary: Summary
  info: MediaInfo
  timings: Record<string, number>
  notices: string[]
  scenes: Scenes | null
  audio: Sound | null
  transcript: Transcript | null
  vision: Vision | null
  assessment: { rating: Rating; events: Moment[]; shorts: Short[] }
  formats: Format[]
}
export type Collection = {
  id: string
  name: string
  note: string
  report_ids: string[]
  revision: number
  updated: string
}
export type CompareRow = {
  summary: Summary
  counted: boolean
  lufs: number | null
  rms_db: number | null
  peak_db: number | null
  jumps: number | null
  layout: string | null
  graphics: string | null
  frames: number
  scores: Record<string, number | null>
}
export type Repetition = {
  name: string
  source: string
  references: Record<string, number | null>
  recommendation: string | null
}
export type Comparison = {
  rows: CompareRow[]
  unique_files: number
  scored: number
  coverage: number | null
  loudness_range: number | null
  style: string
  strengths: Repetition[]
  issues: Repetition[]
  warnings: string[]
}
export type Seek = (time: number, until?: number) => void
