import { Check, ChevronDown, Circle, CircleAlert, Clock3, LoaderCircle } from 'lucide-react'
import { taskLabels } from '../lib/content'
import type { ProgressEvent, Run } from '../lib/types'
import { ExternalLink } from './ui'
import { safeUrl } from '../lib/api'

function runSummary(run: Run) {
  const seconds = run.elapsed_ms / 1000
  const time = seconds < 1 ? 'Dưới 1 giây' : `${seconds.toFixed(1)} giây`
  return `${time} · ${run.llm_calls ? `${run.llm_calls} lượt gọi AI` : 'không gọi model AI'}`
}

export function AgentActivity({
  events,
  busy,
  latest,
}: {
  events: ProgressEvent[]
  busy: boolean
  latest?: Run | null
}) {
  const nodes = new Map<string, ProgressEvent>()
  for (const event of events)
    if (event.kind === 'node' && taskLabels[event.actor]) nodes.set(event.actor, event)
  const running = [...nodes.values()].reverse().find((item) => item.status === 'running')
  const statusLabels: Record<string, string> = {
    running: 'Đang thực hiện',
    success: 'Hoàn tất',
    fallback: 'Dùng dự phòng',
    error: 'Có lỗi',
    awaiting_input: 'Chờ bạn',
    skipped: 'Giữ kết quả cũ',
  }
  if (!events.length && !latest) return null
  return (
    <details className="agent-activity" open={busy || undefined}>
      <summary>
        <span className={`activity-status-icon ${busy ? 'is-running' : ''}`}>
          {busy ? <LoaderCircle size={16} className="spin" /> : <Check size={16} />}
        </span>
        <span>
          <strong>
            {busy
              ? running
                ? taskLabels[running.actor]
                : 'Đang kết nối với trợ lý'
              : 'Hoạt động của trợ lý'}
          </strong>
          <small>
            {busy
              ? 'Tiến trình thực từ các agent'
              : latest
                ? runSummary(latest)
                : 'Các bước vừa thực hiện'}
          </small>
        </span>
        <ChevronDown size={15} className="activity-chevron" aria-hidden="true" />
      </summary>
      <ol className="task-list">
        {[...nodes.values()].map((event) => (
          <li key={event.actor} className={`task task--${event.status}`}>
            <span>
              {event.status === 'running' ? (
                <LoaderCircle size={14} className="spin" />
              ) : event.status === 'error' ? (
                <CircleAlert size={14} />
              ) : event.status === 'awaiting_input' ? (
                <Clock3 size={14} />
              ) : event.status === 'success' || event.status === 'fallback' ? (
                <Check size={14} />
              ) : (
                <Circle size={14} />
              )}
            </span>
            <span>
              {taskLabels[event.actor]}
              <small>
                {statusLabels[event.status] || event.status}
                {event.duration_ms != null ? ` · ${(event.duration_ms / 1000).toFixed(1)}s` : ''}
              </small>
            </span>
          </li>
        ))}
      </ol>
      {latest && !busy && (
        <div className="run-metrics">
          <div>
            <span>Token LLM</span>
            <strong>{(latest.input_tokens + latest.output_tokens).toLocaleString('vi-VN')}</strong>
          </div>
          <div>
            <span>Phí LLM ước tính</span>
            <strong>
              {latest.cost_usd == null ? 'Chưa xác định' : `$${latest.cost_usd.toFixed(5)}`}
            </strong>
          </div>
          <div>
            <span>Lượt gọi công cụ</span>
            <strong>{latest.mcp_tool_calls}</strong>
          </div>
          <p>Chi phí vận hành AI, chưa gồm tìm kiếm và hosting; tách biệt ngân sách du lịch.</p>
          {latest.usage_incomplete && <p>Một số lượt gọi thiếu thông tin token.</p>}
          {safeUrl(latest.trace_url) && (
            <ExternalLink href={safeUrl(latest.trace_url)!}>Xem trace Langfuse</ExternalLink>
          )}
        </div>
      )}
    </details>
  )
}
