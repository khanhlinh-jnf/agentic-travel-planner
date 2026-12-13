import { ArrowUpRight, Plus } from 'lucide-react'
import { Brand, Button } from './ui'

export function Header({
  page,
  busy,
  onAbout,
}: {
  page: string
  busy: boolean
  onAbout: () => void
}) {
  function go(path: string) {
    if (!busy) window.location.hash = path
  }
  return (
    <header className="site-header">
      <a
        className="skip-link"
        href="#main-content"
        onClick={(event) => {
          event.preventDefault()
          document.getElementById('main-content')?.focus()
        }}
      >
        Đến nội dung chính
      </a>
      <button
        className="brand-link"
        aria-label="Agentic Travel — Trang chủ"
        onClick={() => go('/')}
        disabled={busy}
      >
        <Brand />
      </button>
      <nav className="top-nav" aria-label="Điều hướng chính">
        <button
          className={page === 'discover' ? 'nav-link is-current' : 'nav-link'}
          aria-current={page === 'discover' ? 'page' : undefined}
          onClick={() => go('/')}
          disabled={busy}
        >
          Khám phá
        </button>
        <button
          className={page === 'trips' ? 'nav-link is-current' : 'nav-link'}
          aria-current={page === 'trips' ? 'page' : undefined}
          onClick={() => go('/trips')}
          disabled={busy}
        >
          Chuyến đi của tôi
        </button>
      </nav>
      <div className="header-actions">
        <button className="about-link" onClick={onAbout}>
          Cách hoạt động <ArrowUpRight size={14} aria-hidden="true" />
        </button>
        <Button
          variant="secondary"
          className="new-trip"
          aria-label="Chuyến đi mới"
          onClick={() => go('/')}
          disabled={busy}
        >
          <Plus size={16} aria-hidden="true" />
          <span>Chuyến đi mới</span>
        </Button>
      </div>
    </header>
  )
}
