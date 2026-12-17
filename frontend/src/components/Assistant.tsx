import { useEffect, useRef, useState } from 'react'
import { ArrowUp, Check, Compass, MessageCircle, PanelLeftClose, Sparkles } from 'lucide-react'
import { modelNames } from '../lib/types'
import type { Planner } from '../lib/usePlanner'
import { AgentActivity } from './AgentActivity'
import { ClarificationCard } from './Clarification'
import { exampleDate } from '../lib/content'
import { Alert, IconButton } from './ui'

export function Assistant({
  planner,
  draft,
  onDraftChange,
  onClose,
  selections,
}: {
  planner: Planner
  draft: string
  onDraftChange: (text: string) => void
  onClose: () => void
  selections?: { selected_flight_id: string; hotel_selection_ids: string[] }
}) {
  const { result, messages, events, busy, stale } = planner
  const textarea = useRef<HTMLTextAreaElement>(null)
  const end = useRef<HTMLDivElement>(null)
  const scrollArea = useRef<HTMLDivElement>(null)
  const followProgress = useRef(true)
  const [validation, setValidation] = useState('')
  const pending = result?.interrupt?.kind
  const canReply = !busy && !stale && !!pending
  const clarifying = pending === 'clarification' && !busy
  const lastAssistant = messages.map((message) => message.role).lastIndexOf('assistant')
  // Show the checklist on the assistant's latest question, or on its own if that message is absent.
  const inlineCard = clarifying && lastAssistant >= 0 && lastAssistant === messages.length - 1
  useEffect(() => {
    if (draft) textarea.current?.focus()
  }, [draft])
  useEffect(() => {
    // A new checklist should be read from its heading, not from the bottom of the chat.
    const card = end.current?.parentElement?.querySelector('.clarify-card')
    const target = clarifying ? card?.closest('.message') : end.current
    target?.scrollIntoView({ block: clarifying ? 'start' : 'nearest', behavior: 'smooth' })
  }, [messages.length, clarifying])
  useEffect(() => {
    if (!busy || !followProgress.current) return
    const frame = requestAnimationFrame(() => {
      const area = scrollArea.current
      if (area) area.scrollTop = area.scrollHeight
    })
    return () => cancelAnimationFrame(frame)
  }, [busy, events.length])
  function send() {
    if (!draft.trim()) {
      setValidation('Viết thông tin bổ sung hoặc điều bạn muốn thay đổi.')
      textarea.current?.focus()
      return
    }
    void planner.resume({
      ...(pending === 'plan_review' ? { action: 'revise' as const, ...selections } : {}),
      message: draft.trim(),
    })
    onDraftChange('')
    setValidation('')
  }
  return (
    <section className="assistant-panel" aria-label="Trò chuyện với trợ lý">
      <div className="panel-heading">
        <div>
          <Compass size={18} aria-hidden="true" />
          <h2>Trợ lý hành trình</h2>
        </div>
        <IconButton label="Thu gọn trợ lý" onClick={onClose}>
          <PanelLeftClose size={17} />
        </IconButton>
      </div>
      <div
        className="assistant-scroll"
        ref={scrollArea}
        onScroll={() => {
          const area = scrollArea.current
          if (area)
            followProgress.current = area.scrollHeight - area.scrollTop - area.clientHeight < 80
        }}
      >
        <div className="assistant-intro">
          <span className="assistant-avatar">
            <Compass size={21} strokeWidth={1.4} />
          </span>
          <p>
            {result?.state.llm_model ? 'Trợ lý cho chuyến đi' : 'Một chuyến đi,'}
            <br />
            <strong>
              {result?.state.llm_model ? modelNames[result.state.llm_model] : 'theo cách của bạn.'}
            </strong>
          </p>
        </div>
        <div className="conversation" aria-label="Lịch sử trò chuyện">
          {messages.map((message, index) => (
            <div className={`message message--${message.role}`} key={`${index}-${message.role}`}>
              <span className="message-role">
                {message.role === 'user' ? 'Bạn' : 'Agentic Travel'}
              </span>
              {inlineCard && result && index === lastAssistant ? (
                <>
                  <p>{result.interrupt?.message}</p>
                  <ClarificationCard
                    result={result}
                    onUseExample={canReply ? (text) => onDraftChange(text) : undefined}
                  />
                </>
              ) : (
                <p>{message.text}</p>
              )}
            </div>
          ))}
          {clarifying && !inlineCard && result && (
            <div className="message message--assistant">
              <span className="message-role">Agentic Travel</span>
              <p>{result.interrupt?.message}</p>
              <ClarificationCard
                result={result}
                onUseExample={canReply ? (text) => onDraftChange(text) : undefined}
              />
            </div>
          )}
        </div>
        <AgentActivity
          events={events.length ? events : result?.observability.latest?.events || []}
          busy={busy}
          latest={result?.observability.latest}
        />
        {result?.status === 'needs_human' && (
          <Alert>
            <strong>Chuyến đi cần kiểm tra lại</strong>
            {result.state.errors?.map((error, index) => (
              <p key={index}>{error}</p>
            ))}
          </Alert>
        )}
        {result?.status === 'completed' && (
          <div className="approval-success">
            <Check size={17} />
            <p>
              Kế hoạch đã được duyệt.<span>Đã lưu bản kế hoạch trong trình duyệt này.</span>
            </p>
          </div>
        )}
        <div ref={end} />
      </div>
      <div className="assistant-input-area">
        {canReply && pending === 'plan_review' && (
          <div className="refine-suggestions">
            <button onClick={() => onDraftChange('Đổi khách sạn rẻ hơn, giữ nguyên chuyến bay.')}>
              Chỗ ở tiết kiệm hơn
            </button>
            <button
              onClick={() =>
                onDraftChange('Giữ nguyên chuyến bay và khách sạn, chỉnh lịch trình thư thả hơn.')
              }
            >
              Đi chậm một chút
            </button>
          </div>
        )}
        <form
          className={`assistant-composer${clarifying && canReply ? ' is-needed' : ''}`}
          onSubmit={(event) => {
            event.preventDefault()
            send()
          }}
        >
          <label htmlFor="assistant-reply">
            {pending === 'clarification' ? 'Bổ sung thông tin chuyến đi' : 'Điều chỉnh cùng trợ lý'}
          </label>
          <textarea
            ref={textarea}
            id="assistant-reply"
            value={draft}
            onChange={(event) => {
              onDraftChange(event.target.value)
              setValidation('')
            }}
            disabled={!canReply}
            placeholder={
              busy
                ? 'Trợ lý đang xử lý yêu cầu…'
                : stale
                  ? 'Bản lưu chỉ đọc'
                  : result?.status === 'completed'
                    ? 'Kế hoạch đã được duyệt'
                    : pending === 'clarification'
                      ? `Ví dụ: từ TP.HCM, ngày ${exampleDate()}, 2 người, ngân sách 20 triệu`
                      : 'Bạn muốn thay đổi điều gì?'
            }
            maxLength={3500}
            rows={3}
            aria-describedby={validation ? 'reply-error' : undefined}
            onKeyDown={(event) => {
              if (
                event.key === 'Enter' &&
                !event.shiftKey &&
                !event.nativeEvent.isComposing &&
                canReply
              ) {
                event.preventDefault()
                send()
              }
            }}
          />
          <div>
            <span>
              <Sparkles size={12} aria-hidden="true" /> Chỉ cập nhật phần cần thay đổi
            </span>
            <IconButton
              type="submit"
              label="Gửi yêu cầu cho trợ lý"
              disabled={!canReply || !draft.trim()}
            >
              <ArrowUp size={18} />
            </IconButton>
          </div>
        </form>
        {validation && (
          <p className="field-error" id="reply-error">
            {validation}
          </p>
        )}
        <p className="assistant-footnote">
          <MessageCircle size={11} aria-hidden="true" /> AI có thể nhầm. Hãy kiểm tra trước khi đặt
          chỗ.
        </p>
      </div>
    </section>
  )
}
