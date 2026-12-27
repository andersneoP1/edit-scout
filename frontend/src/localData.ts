export type Profile = 'eco' | 'balanced' | 'maximum'
export type LocalSettings = {
  profile: Profile
  enabled: boolean
  model: string
  context: 2048 | 4096 | 6144
  timeout: number
}
export type ModelInfo = {
  name: string
  digest: string
  size: number
  capabilities: string[]
  architecture: string | null
  parameters: string | null
  quantization: string | null
  max_context: number | null
  active_context: number | null
  loaded: boolean | null
  used_bytes: number | null
  vram_bytes: number | null
}
export type LocalStatus = { version: string; models: ModelInfo[]; selected: ModelInfo | null }
export type ControlResult = {
  output: { advice: string } | { left: string; right: string }
  duration_ms: number
  tokens: number | null
  load_ms: number | null
}
export function localError(error: unknown) {
  return error instanceof Error && !(error instanceof TypeError)
    ? error.message
    : 'Сервер EditScout недоступен.'
}
export function memory(bytes: number | null | undefined) {
  return bytes == null
    ? '—'
    : (bytes / 1024 ** 3).toLocaleString('ru-RU', { maximumFractionDigits: 2 }) + ' ГиБ'
}
export function seconds(ms: number | null | undefined) {
  return ms == null ? '—' : (ms / 1000).toLocaleString('ru-RU', { maximumFractionDigits: 2 }) + ' с'
}
export function modelState(loaded: boolean | null | undefined) {
  return loaded == null ? 'Загрузка неизвестна' : loaded ? 'Загружена' : 'Не загружена'
}
