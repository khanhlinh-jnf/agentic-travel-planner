import type { ReactNode } from 'react'
import { ArrowRight, ArrowUp } from 'lucide-react'
import '../styles/handbook.css'

function jump(id: string) {
  const target = document.getElementById(id)
  target?.focus({ preventScroll: true })
  target?.scrollIntoView({ block: 'start' })
}

export function Handbook({
  label,
  title,
  intro,
  chapters,
  action,
  children,
}: {
  label: string
  title: string
  intro: string
  chapters: readonly string[]
  action: { href: string; label: string }
  children: ReactNode
}) {
  return (
    <main className="handbook" id="main-content" tabIndex={-1}>
      <div className="book-intro">
        <div>
          <div className="eyebrow">
            <span className="tiny-line" />
            {label}
          </div>
          <h1>{title}</h1>
          <p>{intro}</p>
        </div>
        <a className="button button--primary" href={action.href}>
          {action.label}
          <ArrowRight size={17} aria-hidden="true" />
        </a>
      </div>
      <nav className="book-index" aria-label="Mục lục">
        {chapters.map((chapter, i) => (
          <button key={chapter} onClick={() => jump('chapter-' + i)}>
            <span>{String(i + 1).padStart(2, '0')}</span>
            {chapter}
          </button>
        ))}
      </nav>
      {children}
      <footer>
        <a className="text-link" href={action.href}>
          {action.label} <ArrowRight size={16} />
        </a>
        <button className="text-link" onClick={() => jump('main-content')}>
          Về đầu trang <ArrowUp size={15} />
        </button>
      </footer>
    </main>
  )
}

export function Chapter({
  index,
  title,
  children,
}: {
  index: number
  title: string
  children: ReactNode
}) {
  return (
    <section className="book-chapter" aria-labelledby={'chapter-' + index}>
      <h2 tabIndex={-1} id={'chapter-' + index}>
        <span>{index + 1}</span>
        {title}
      </h2>
      {children}
    </section>
  )
}
