import type { Entry, Filters, Progress } from './types'

async function request(path: string, method: string, body?: unknown, signal?: AbortSignal) {
  const response = await fetch('/api/' + path, {
    method,
    headers: {
      'Content-Type': 'application/json',
      'X-EditScout': path.startsWith('live/') ? 'live' : path.startsWith('local/') ? 'local' : 'demo',
    },
    body: JSON.stringify(body),
    signal,
  })
  if (!response.ok) {
    const error = await response.json().catch(() => ({}))
    throw new Error(
      typeof error.detail === 'string'
        ? error.detail
        : 'Не удалось выполнить запрос. Проверьте параметры.',
    )
  }
  return response
}

export async function api<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  return (await request(path, method, body)).json()
}

export async function search(
  filters: Filters,
  simulate_error: boolean,
  signal: AbortSignal,
  update: (p: Progress) => void,
) {
  const response = await request('search', 'POST', { filters, simulate_error }, signal)
  if (!response.body) throw new Error('Сервер не вернул результаты')
  return readStream(response.body, update)
}

type End = { ids: string[]; history: Entry }
export async function readStream(
  stream: ReadableStream<Uint8Array>,
  update: (p: Progress) => void,
): Promise<End> {
  const reader = stream.getReader()
  const decoder = new TextDecoder()
  let remaining = ''
  let result: End | undefined
  try {
    while (true) {
      const { value, done } = await reader.read()
      if (done) break
      const lines = (remaining + decoder.decode(value, { stream: true })).split('\n')
      remaining = lines.pop()!
      for (const line of lines) {
        const row: Progress | End | { error: string } = JSON.parse(line)
        if ('error' in row) throw new Error(row.error)
        if ('stage' in row) update(row)
        else result = row
      }
    }
  } finally {
    reader.releaseLock()
  }
  if (!result) throw new Error('Соединение прервано')
  return result
}

export async function download(ids: string[]) {
  const response = await request('export', 'POST', { ids })
  const url = URL.createObjectURL(await response.blob())
  const a = document.createElement('a')
  a.href = url
  a.download = 'editscout.csv'
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 10000)
}
