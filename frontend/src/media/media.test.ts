import { describe, expect, it, vi } from 'vitest'
import { clock, fileProblem, parseClock, problem, value, viewPath } from './format'
import { transfer, remember, sourceFor, forget } from './staging'
import type { Options } from './types'

const options: Options = {
  depth: 'speech',
  profile: 'balanced',
  start: 0,
  end: null,
  short_min: 20,
  short_max: 90,
}
describe('Локальное видео', () => {
  it('различает неизвестное значение, ноль и неполные секунды', () => {
    expect(value(null)).toBe('—')
    expect(value(0)).toBe('0')
    expect(clock(3604.089, true)).toBe('01:00:04.089')
    expect(clock(59.9999, true)).toBe('01:00')
    expect(clock(0.48, true)).toBe('00:00.48')
    expect(parseClock('02:13,05')).toBe(133.05)
    expect(parseClock('65')).toBe(65)
    expect(parseClock('01:00:15.3')).toBe(3615.3)
    for (const raw of ['', '1:72', '15:', 'abc', '-1', '0:0:0:1', '1e2'])
      expect(parseClock(raw)).toBeNaN()
  })
  it('проверяет отрезок по всем выбранным файлам и диапазон Shorts', () => {
    expect(problem(options, [0.48, 30])).toBe('')
    expect(problem({ ...options, end: 18 }, [30, 12])).toContain('границ')
    expect(problem({ ...options, start: 20, end: 20 }, [30])).toContain('начало')
    expect(problem({ ...options, start: NaN }, [30])).not.toBe('')
    expect(problem({ ...options, short_min: 100 }, [30])).toContain('Shorts')
    expect(fileProblem({ name: 'Ролик.МР4', size: 2 })).not.toBe('')
    expect(fileProblem({ name: 'x.MOV', size: 2 })).toBe('')
    expect(fileProblem({ name: 'x.mkv', size: 0 })).toContain('пуст')
  })
  it('принимает только внутренние идентификаторы отчётов', () => {
    expect(viewPath('#analysis/report/' + 'f'.repeat(32)).tab).toBe('report')
    expect(viewPath('#analysis/report/../../settings').tab).toBe('new')
    expect(viewPath('#analysis/history').tab).toBe('history')
  })
  it('отправляет сам File, без пути в URL или копирования в буфер', async () => {
    let sent: File | undefined
    const headers: Record<string, string> = {}
    const file = new File(['synthetic'], 'Проба 1.mp4')
    const read = vi.spyOn(file, 'arrayBuffer')
    class Upload {
      status = 201
      upload = { onprogress: vi.fn() }
      onload = () => {}
      onloadend = () => {}
      response = { token: 'token' }
      open(method: string, path: string) {
        expect([method, path]).toEqual(['POST', '/api/local/media/uploads'])
      }
      setRequestHeader(name: string, text: string) {
        headers[name] = text
      }
      send(input: File) {
        sent = input
        this.upload.onprogress({ loaded: input.size })
        this.onload()
        this.onloadend()
      }
    }
    vi.stubGlobal('XMLHttpRequest', Upload)
    try {
      let count = 0
      const controller = new AbortController()
      await transfer(file, controller.signal, (n) => (count = n))
      expect(read).not.toHaveBeenCalled()
      expect(sent).toBe(file)
      expect(count).toBe(file.size)
      expect(headers['X-EditScout']).toBe('local')
      expect(decodeURIComponent(headers['X-File-Name'])).toBe(file.name)
      controller.abort()
      await expect(transfer(file, controller.signal)).rejects.toThrow('отменена')
      remember('original', file)
      expect(sourceFor('original')).toBe(file)
      expect(sourceFor('other')).toBeUndefined()
      forget('original')
      expect(sourceFor('original')).toBeUndefined()
    } finally {
      vi.unstubAllGlobals()
    }
  })
})
