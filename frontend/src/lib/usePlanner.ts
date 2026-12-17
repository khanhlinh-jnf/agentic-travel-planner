import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError, request, streamTrip, waitForBackend } from './api'
import { browserId, readTrips, writeTrips } from './storage'
import type {
  Message,
  ProgressEvent,
  ResumePayload,
  SavedTrip,
  TripModel,
  TripResponse,
} from './types'

export function usePlanner(connected = true) {
  const [trips, setTrips] = useState(readTrips)
  const [result, setResult] = useState<TripResponse | null>(null)
  const [previous, setPrevious] = useState<TripResponse | null>(null)
  const [messages, setMessages] = useState<Message[]>([])
  const [events, setEvents] = useState<ProgressEvent[]>([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [storageError, setStorageError] = useState('')
  const [stale, setStale] = useState(false)
  const activeThread = useRef<string | null>(null)
  const running = useRef(false)
  const controller = useRef<AbortController | null>(null)
  const loadGeneration = useRef(0)
  const userId = useRef(browserId())
  const lastAttempt = useRef<{
    payload: ResumePayload | { message: string; user_id: string; llm_model?: TripModel }
    isStart: boolean
  } | null>(null)
  const [canRetry, setCanRetry] = useState(false)

  useEffect(() => () => controller.current?.abort(), [])
  useEffect(() => {
    try {
      writeTrips(trips)
    } catch {
      setStorageError('Trình duyệt không thể lưu chuyến đi. Bạn vẫn có thể tải bản kế hoạch JSON.')
    }
  }, [trips])
  useEffect(() => {
    if (!connected) return
    const abort = new AbortController()
    request<{ trips: SavedTrip[] }>('/api/trips', undefined, abort.signal)
      .then(({ trips: remote }) => {
        if (!remote.length || abort.signal.aborted) return
        setTrips((current) => {
          const merged = new Map(current.map((item) => [item.id, item]))
          for (const item of remote) merged.set(item.id, item)
          return [...merged.values()]
            .sort((a, b) => b.updated.localeCompare(a.updated))
            .slice(0, 12)
        })
      })
      .catch(() => {
        /* Keep browser snapshots available when the backend is offline. */
      })
    return () => abort.abort()
  }, [connected])

  const store = useCallback((value: TripResponse, chat: Message[]) => {
    const item: SavedTrip = {
      id: value.thread_id,
      result: value,
      messages: chat,
      updated: new Date().toISOString(),
    }
    setTrips((current) => [item, ...current.filter((trip) => trip.id !== item.id)].slice(0, 12))
  }, [])

  async function execute(
    payload: ResumePayload | { message: string; user_id: string; llm_model?: TripModel },
    isStart: boolean,
    retryThread?: string,
    retrying = false,
  ) {
    if (running.current) return
    running.current = true
    ++loadGeneration.current
    setBusy(true)
    setError('')
    setCanRetry(false)
    lastAttempt.current = { payload: structuredClone(payload), isStart }
    setEvents([])
    setStale(false)
    const before = isStart ? null : result
    if (isStart && !retrying) {
      setResult(null)
      setPrevious(null)
      activeThread.current = null
      window.location.hash = '/plan'
    } else setPrevious(result)
    const text =
      payload.message ||
      ('action' in payload && payload.action === 'approve'
        ? 'Duyệt kế hoạch với các lựa chọn hiện tại.'
        : '')
    const nextMessages: Message[] = retrying
      ? messages
      : [...(isStart ? [] : messages), { role: 'user', text }]
    setMessages(nextMessages)
    const abort = new AbortController()
    controller.current = abort
    const timeout = window.setTimeout(() => abort.abort(), 240_000)
    try {
      await waitForBackend(abort.signal)
      const path = retryThread
        ? `/api/trips/${retryThread}/retry/stream`
        : isStart
          ? '/api/trips/start/stream'
          : `/api/trips/${result!.thread_id}/resume/stream`
      const value = await streamTrip(
        path,
        retryThread ? {} : payload,
        (event) => {
          if (event.thread_id) activeThread.current = event.thread_id
          setEvents((current) => [...current, event])
        },
        abort.signal,
      )
      activeThread.current = value.thread_id
      setResult(value)
      const assistantText =
        value.interrupt?.kind === 'clarification'
          ? [value.interrupt.message, ...(value.interrupt.questions || [])].join('\n')
          : value.status === 'completed'
            ? 'Kế hoạch đã được duyệt. Bạn có thể xem lại trong Chuyến đi của tôi.'
            : value.status === 'needs_human'
              ? 'Chưa thể hoàn tất kế hoạch. Hãy xem thông tin cần kiểm tra bên dưới.'
              : value.observability.latest?.events.some(
                    (event) => event.actor === 'planner_agent' && event.status === 'fallback',
                  )
                ? 'Bước tạo lịch bằng AI gặp lỗi. Mình đã dựng lịch tham khảo từ dữ liệu đã tìm được, giữ các lựa chọn vé và chỗ ở. Hãy kiểm tra cảnh báo nguồn dữ liệu, thời gian và chi phí trước khi duyệt.'
                : before?.state.trip_plan
                  ? 'Mình đã cập nhật kế hoạch. Những ngày có thay đổi được đánh dấu trong lịch trình.'
                  : 'Kế hoạch đã sẵn sàng để bạn xem và điều chỉnh. Chọn một ngày để xem các địa điểm trên bản đồ.'
      const chat: Message[] = [...nextMessages, { role: 'assistant', text: assistantText }]
      const persistedChat = value.messages?.length ? value.messages : chat
      setMessages(persistedChat)
      store(value, persistedChat)
      window.location.hash = `/trip/${value.thread_id}`
    } catch (cause) {
      setCanRetry(true)
      setError(
        cause instanceof ApiError
          ? cause.message
          : 'Kết nối chưa hoàn tất. Kiểm tra trạng thái chuyến đi trước khi gửi lại.',
      )
      // Keep the failed request visible. Navigating to its incomplete checkpoint
      // would load it again and clear the error and conversation.
    } finally {
      clearTimeout(timeout)
      setBusy(false)
      running.current = false
    }
  }

  async function recover() {
    const id = activeThread.current || result?.thread_id
    if (!id || running.current) return
    setBusy(true)
    running.current = true
    try {
      const value = await request<TripResponse>(`/api/trips/${id}`)
      setResult(value)
      const failed =
        value.observability.latest?.status === 'error' ||
        value.observability.latest?.status === 'cancelled'
      setError(failed ? 'Lượt trước chưa hoàn tất. Bạn có thể thử lại từ bước bị gián đoạn.' : '')
      setCanRetry(failed)
      setStale(false)
      if (value.interrupt || value.status === 'completed') setCanRetry(false)
      const recoveredChat = value.messages?.length ? value.messages : messages
      setMessages(recoveredChat)
      store(value, recoveredChat)
      window.location.hash = `/trip/${id}`
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Không tìm thấy chuyến đi.')
    } finally {
      setBusy(false)
      running.current = false
    }
  }

  const loadTrip = useCallback(
    async (id: string) => {
      if (running.current || (result?.thread_id === id && !stale)) return
      const generation = ++loadGeneration.current
      const saved = readTrips().find((trip) => trip.id === id)
      activeThread.current = id
      lastAttempt.current = null
      setCanRetry(false)
      setPrevious(null)
      setEvents([])
      setError('')
      setResult(saved?.result || null)
      setMessages(saved?.messages || [])
      setStale(true)
      if (!connected) return
      try {
        const value = await request<TripResponse>(`/api/trips/${id}`)
        if (generation !== loadGeneration.current) return
        setResult(value)
        const failed =
          value.observability.latest?.status === 'error' ||
          value.observability.latest?.status === 'cancelled'
        if (failed) {
          setError('Lượt trước chưa hoàn tất. Bạn có thể thử lại từ bước bị gián đoạn.')
          setCanRetry(true)
        }
        if (value.messages?.length) setMessages(value.messages)
        setStale(false)
      } catch (cause) {
        if (generation !== loadGeneration.current) return
        setStale(true)
        setError(
          saved
            ? 'Đang xem bản lưu trên trình duyệt. Phiên backend không còn khả dụng; hãy tạo chuyến mới để tiếp tục chỉnh sửa.'
            : cause instanceof Error
              ? cause.message
              : 'Không tìm thấy chuyến đi.',
        )
      }
    },
    [result?.thread_id, stale, connected],
  )

  return {
    trips,
    result,
    previous,
    messages,
    events,
    busy,
    error,
    stale,
    storageError,
    start: (message: string, model?: TripModel) =>
      execute({ message, user_id: userId.current, llm_model: model }, true),
    resume: (payload: ResumePayload) => execute(payload, false),
    recover,
    canRetry,
    retry: () => {
      const attempt =
        lastAttempt.current ||
        (result
          ? {
              payload: { message: result.state.raw_request },
              isStart: false,
            }
          : null)
      if (!attempt || running.current) return
      return execute(attempt.payload, attempt.isStart, activeThread.current || undefined, true)
    },
    loadTrip,
    removeTrip: async (id: string) => {
      setStorageError('')
      try {
        await request(`/api/trips/${id}`, undefined, undefined, 'DELETE')
        setTrips((current) => current.filter((trip) => trip.id !== id))
        return true
      } catch (cause) {
        if (cause instanceof ApiError && cause.status === 404) {
          setTrips((current) => current.filter((trip) => trip.id !== id))
          return true
        } else setStorageError('Chưa xóa được chuyến đi trên máy chủ. Hãy thử lại khi có kết nối.')
        return false
      }
    },
    dismissError: () => setError(''),
  }
}
export type Planner = ReturnType<typeof usePlanner>
