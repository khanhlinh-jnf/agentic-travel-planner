import type { ProgressEvent, TripResponse } from './types'
import { browserId } from './storage'
import type { Capabilities } from './types'

const BASE = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '')

/** Probe only GETs during cold starts; a trip mutation is never automatically replayed. */
export async function waitForBackend(signal: AbortSignal): Promise<Capabilities> {
  const deadline = Date.now() + 120_000
  while (!signal.aborted && Date.now() < deadline) {
    try {
      return await request<Capabilities>(
        '/api/capabilities',
        undefined,
        AbortSignal.any([signal, AbortSignal.timeout(12_000)]),
      )
    } catch {
      if (signal.aborted) break
      await new Promise<void>((resolve) => {
        const timer = window.setTimeout(done, 3000)
        function done() {
          clearTimeout(timer)
          signal.removeEventListener('abort', done)
          resolve()
        }
        signal.addEventListener('abort', done, { once: true })
      })
    }
  }
  throw new ApiError(
    signal.aborted ? 'Đã dừng kết nối.' : 'Máy chủ chưa sẵn sàng. Hãy thử lại sau.',
  )
}

export class ApiError extends Error {
  constructor(
    message: string,
    public status = 0,
  ) {
    super(message)
    this.name = 'ApiError'
  }
}

async function check(response: Response): Promise<Response> {
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    const detail = typeof body?.detail === 'string' ? body.detail : null
    throw new ApiError(detail || `Yêu cầu chưa hoàn tất (${response.status}).`, response.status)
  }
  return response
}

export async function request<T>(
  path: string,
  payload?: unknown,
  signal?: AbortSignal,
  method?: 'DELETE',
): Promise<T> {
  try {
    const response = await fetch(BASE + path, {
      method: method || (payload === undefined ? 'GET' : 'POST'),
      headers: {
        'X-Visitor-ID': browserId(),
        ...(payload === undefined ? {} : { 'Content-Type': 'application/json' }),
      },
      body: payload === undefined ? undefined : JSON.stringify(payload),
      signal: signal || AbortSignal.timeout(30_000),
    })
    return (await check(response)).json()
  } catch (error) {
    if (error instanceof ApiError) throw error
    throw new ApiError('Không kết nối được với trợ lý. Hãy kiểm tra backend và thử kết nối lại.')
  }
}

/** Parse actual POST SSE events, including UTF-8 and event boundaries split across chunks. */
export async function streamTrip(
  path: string,
  payload: unknown,
  onProgress: (event: ProgressEvent) => void,
  signal: AbortSignal,
): Promise<TripResponse> {
  const response = await check(
    await fetch(BASE + path, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Accept: 'text/event-stream',
        'X-Visitor-ID': browserId(),
      },
      body: JSON.stringify(payload),
      signal,
    }),
  )
  if (!response.body) throw new ApiError('Kết nối chưa trả dữ liệu. Hãy kiểm tra lại chuyến đi.')
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  let result: TripResponse | undefined
  function consume(frame: string) {
    const data = frame
      .split(/\r?\n/)
      .filter((line) => line.startsWith('data:'))
      .map((line) => line.slice(5).trimStart())
      .join('\n')
    if (!data) return
    const event = JSON.parse(data)
    if (event.type === 'progress') onProgress(event.data)
    if (event.type === 'result') result = event.data
    if (event.type === 'error')
      throw new ApiError(event.data.message || 'Trợ lý chưa hoàn tất yêu cầu.')
  }
  try {
    while (true) {
      const { value, done } = await reader.read()
      buffer += decoder.decode(value, { stream: !done })
      const frames = buffer.split(/\r?\n\r?\n/)
      buffer = frames.pop() || ''
      frames.forEach(consume)
      if (done) {
        if (buffer.trim()) consume(buffer)
        break
      }
    }
  } finally {
    await reader.cancel().catch(() => undefined)
    reader.releaseLock()
  }
  if (!result)
    throw new ApiError(
      'Kết nối đã ngắt trước khi nhận kết quả. Kiểm tra trạng thái trước khi gửi lại.',
    )
  return result
}

export function safeUrl(url: string | null | undefined): string | undefined {
  if (!url) return undefined
  try {
    const parsed = new URL(url)
    return ['http:', 'https:'].includes(parsed.protocol) ? parsed.href : undefined
  } catch {
    return undefined
  }
}
