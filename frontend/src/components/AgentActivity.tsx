import {
  Check,
  ChevronDown,
  Circle,
  CircleAlert,
  Clock3,
  LoaderCircle,
  PlugZap,
  TriangleAlert,
} from 'lucide-react'
import { taskLabels } from '../lib/content'
import { activitySteps, toolLabel } from '../lib/activity'
import type { ToolCall } from '../lib/activity'
import type { ProgressEvent, Run } from '../lib/types'
import { ExternalLink } from './ui'
import { safeUrl } from '../lib/api'

function runSummary(run: Run) {
  const seconds = run.elapsed_ms / 1000
  const time = seconds < 1 ? 'Dưới 1 giây' : `${seconds.toFixed(1)} giây`
  return `${time} · ${run.llm_calls} AI · ${run.mcp_tool_calls} MCP`
}

const statusLabels: Record<string, string> = {
  running: 'Đang thực hiện',
  success: 'Hoàn tất',
  fallback: 'Dùng dự phòng',
  error: 'Có lỗi',
  awaiting_input: 'Chờ bạn',
  skipped: 'Giữ kết quả cũ',
  queued: 'Đã chuyển bước',
}
function StatusIcon({ status }: { status: string }) {
  if (status === 'running') return <LoaderCircle size={14} className="spin" aria-hidden="true" />
  if (status === 'error') return <CircleAlert size={14} aria-hidden="true" />
  if (status === 'fallback') return <TriangleAlert size={14} aria-hidden="true" />
  if (status === 'awaiting_input') return <Clock3 size={14} aria-hidden="true" />
  if (status === 'success') return <Check size={14} aria-hidden="true" />
  return <Circle size={14} aria-hidden="true" />
}
function ToolStep({ call }: { call: ToolCall }) {
  const { action, provider } = toolLabel(call)
  const { event } = call
  return (
    <li
      className={`mcp-task task--${event.status}`}
      data-tool={event.actor}
      data-status={event.status}
    >
      <span className="mcp-task-icon">
        <StatusIcon status={event.status} />
      </span>
      <div>
        <strong>{action}</strong>
        <span className="mcp-task-provider">
          <PlugZap size={11} aria-hidden="true" />
          {provider}
        </span>
        <small>
          {statusLabels[event.status] || event.status}
          {event.duration_ms != null ? ` · ${(event.duration_ms / 1000).toFixed(1)}s` : ''}
        </small>
        {event.status === 'error' && (
          <small className="mcp-error">
            {event.detail === 'Nhà cung cấp đã hết quota tháng cho gói hiện tại.'
              ? event.detail
              : 'Không hoàn tất lượt tra cứu này.'}
          </small>
        )}
      </div>
    </li>
  )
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
  const { nodes, tools } = activitySteps(events)
  const running = [...nodes].reverse().find((item) => item.status === 'running')
  const runningTool = [...tools].reverse().find((call) => call.event.status === 'running')
  const retry = [...events].reverse().find((event) => event.kind === 'retry')
  const retrying = busy && retry && running && retry.seq > running.seq
  const orphanTools = tools.filter((call) => !nodes.some((node) => node.actor === call.parent))
  const failed =
    !busy &&
    (latest?.status === 'error' ||
      latest?.status === 'failed' ||
      nodes.some((node) => node.status === 'error') ||
      events.some((event) => event.actor === 'workflow' && event.status === 'error'))
  if (!events.length && !latest) return null
  return (
    <details className="agent-activity" open={busy || undefined}>
      <summary>
        <span className={`activity-status-icon ${busy ? 'is-running' : ''}`}>
          {busy ? (
            <LoaderCircle size={16} className="spin" />
          ) : failed ? (
            <CircleAlert size={16} />
          ) : (
            <Check size={16} />
          )}
        </span>
        <span role="status" aria-live="polite">
          <strong>
            {busy
              ? runningTool
                ? toolLabel(runningTool).action
                : running
                  ? taskLabels[running.actor]
                  : 'Đang kết nối với trợ lý'
              : failed
                ? 'Trợ lý chưa hoàn tất'
                : 'Hoạt động của trợ lý'}
          </strong>
          <small>
            {busy
              ? runningTool
                ? `Đang gọi ${toolLabel(runningTool).provider}`
                : 'Tiến trình thực từ các agent'
              : latest
                ? runSummary(latest)
                : 'Các bước vừa thực hiện'}
          </small>
          {retrying && <small>{retry.detail}</small>}
        </span>
        <ChevronDown size={15} className="activity-chevron" aria-hidden="true" />
      </summary>
      <ol className="task-list">
        {nodes.map((event) => (
          <li key={event.actor} className={`task task--${event.status}`}>
            <span>
              <StatusIcon status={event.status} />
            </span>
            <div className="task-body">
              <span>{taskLabels[event.actor]}</span>
              <small>
                {statusLabels[event.status] || event.status}
                {event.duration_ms != null ? ` · ${(event.duration_ms / 1000).toFixed(1)}s` : ''}
              </small>
              {events
                .filter((item) => item.kind === 'cache' && item.actor === event.actor)
                .map((item) => (
                  <small key={item.seq}>{item.detail}</small>
                ))}
              {tools.some((call) => call.parent === event.actor) && (
                <ol className="mcp-task-list" aria-label={`MCP · ${taskLabels[event.actor]}`}>
                  {tools
                    .filter((call) => call.parent === event.actor)
                    .map((call) => (
                      <ToolStep key={call.id} call={call} />
                    ))}
                </ol>
              )}
            </div>
          </li>
        ))}
      </ol>
      {orphanTools.length > 0 && (
        <ol className="mcp-task-list" aria-label="Các lần gọi MCP khác">
          {orphanTools.map((call) => (
            <ToolStep key={call.id} call={call} />
          ))}
        </ol>
      )}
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
