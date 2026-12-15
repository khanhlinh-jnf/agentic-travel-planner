import { Component, useEffect, useRef } from 'react'
import type { ButtonHTMLAttributes, HTMLAttributes, ReactNode } from 'react'
import { ArrowUpRight, Compass, X } from 'lucide-react'

export function Button({
  variant = 'primary',
  className = '',
  children,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: 'primary' | 'secondary' | 'ghost' | 'danger'
}) {
  return (
    <button className={`button button--${variant} ${className}`} {...props}>
      {children}
    </button>
  )
}
export function IconButton({
  label,
  children,
  className = '',
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { label: string }) {
  return (
    <button className={`icon-button ${className}`} aria-label={label} title={label} {...props}>
      {children}
    </button>
  )
}
export function Brand({ compact = false }: { compact?: boolean }) {
  return (
    <span className="brand">
      <span className="brand-mark">
        <Compass size={23} strokeWidth={1.4} aria-hidden="true" />
      </span>
      <span>
        agentic<span className="brand-light"> travel</span>
        {!compact && <span className="brand-period">.</span>}
      </span>
    </span>
  )
}
export function EmptyState({
  icon,
  title,
  children,
  action,
}: {
  icon: ReactNode
  title: string
  children: ReactNode
  action?: ReactNode
}) {
  return (
    <div className="empty-state">
      <span className="empty-icon">{icon}</span>
      <h2>{title}</h2>
      <p>{children}</p>
      {action}
    </div>
  )
}
export function Alert({
  children,
  kind = 'error',
  ...props
}: HTMLAttributes<HTMLDivElement> & { kind?: 'error' | 'info' | 'success' }) {
  return (
    <div className={`alert alert--${kind}`} role={kind === 'error' ? 'alert' : 'status'} {...props}>
      {children}
    </div>
  )
}
export function Source({ source, kind }: { source?: string | null; kind?: 'hotel' }) {
  return (
    <span className={`source ${source === 'mock' ? 'source--demo' : ''}`}>
      {source === 'mock'
        ? 'Dữ liệu mô phỏng'
        : source === 'serpapi'
          ? kind === 'hotel'
            ? 'Google Hotels · SerpApi'
            : 'Google · SerpApi'
          : source === 'booking'
            ? 'Booking MCP'
            : source === 'michelin'
              ? 'MICHELIN Guide'
              : source || 'Chưa có nguồn'}
    </span>
  )
}
export function ExternalLink({ href, children }: { href: string; children: ReactNode }) {
  return (
    <a className="text-link" href={href} target="_blank" rel="noopener noreferrer">
      {children}
      <ArrowUpRight size={14} aria-hidden="true" />
    </a>
  )
}
export function Dialog({
  title,
  children,
  onClose,
  wide = false,
}: {
  title: string
  children: ReactNode
  onClose: () => void
  wide?: boolean
}) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const dialog = ref.current
    if (dialog && !dialog.open) dialog.showModal()
  }, [])
  return (
    <dialog
      ref={ref}
      className={`dialog ${wide ? 'dialog--wide' : ''}`}
      aria-labelledby="dialog-title"
      onClose={onClose}
      onClick={(event) => {
        if (event.target === event.currentTarget) {
          const box = event.currentTarget.getBoundingClientRect()
          if (
            event.clientX < box.left ||
            event.clientX > box.right ||
            event.clientY < box.top ||
            event.clientY > box.bottom
          )
            onClose()
        }
      }}
    >
      <div className="dialog-head">
        <h2 id="dialog-title">{title}</h2>
        <IconButton label="Đóng cửa sổ" onClick={onClose}>
          <X size={20} />
        </IconButton>
      </div>
      {children}
    </dialog>
  )
}
export class ErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false }
  static getDerivedStateFromError() {
    return { failed: true }
  }
  render() {
    if (this.state.failed)
      return (
        <main className="boundary">
          <Brand />
          <EmptyState
            icon={<Compass />}
            title="Giao diện cần tải lại"
            action={<Button onClick={() => window.location.reload()}>Tải lại trang</Button>}
          >
            Bản lưu chuyến đi vẫn ở trình duyệt. Hãy tải lại để tiếp tục.
          </EmptyState>
        </main>
      )
    return this.props.children
  }
}
