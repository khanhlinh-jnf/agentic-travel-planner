import { Brand } from './ui'

const sections = [
  ['discover', '/', 'Khám phá'],
  ['trips', '/trips', 'Chuyến đi của tôi'],
  ['guide', '/guide', 'Hướng dẫn'],
  ['docs', '/docs', 'Tài liệu'],
] as const

export function Header({ page, busy }: { page: string; busy: boolean }) {
  const selected = page === 'workspace' ? 'trips' : page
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
        {sections.map(([id, path, label]) => (
          <button
            key={id}
            className="nav-link"
            aria-current={selected === id ? 'page' : undefined}
            onClick={() => go(path)}
            disabled={busy}
          >
            {label}
          </button>
        ))}
      </nav>
    </header>
  )
}
