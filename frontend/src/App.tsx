import { useEffect, useState } from 'react'
import { Guide } from './pages/Guide'
import { Documentation } from './pages/Documentation'
import { Header } from './components/Header'
import { ErrorBoundary } from './components/ui'
import { Discover } from './pages/Discover'
import { Workspace } from './pages/Workspace'
import { MyTrips } from './pages/MyTrips'
import { usePlanner } from './lib/usePlanner'
import { useBackend } from './lib/useBackend'

function Application() {
  const backend = useBackend()
  const planner = usePlanner(backend.status === 'ready')
  const [route, setRoute] = useState(window.location.hash.slice(1) || '/')
  const { capabilities } = backend
  useEffect(() => {
    function changed() {
      setRoute(window.location.hash.slice(1) || '/')
      window.scrollTo(0, 0)
    }
    window.addEventListener('hashchange', changed)
    return () => window.removeEventListener('hashchange', changed)
  }, [])
  const page =
    route.startsWith('/trip/') || route === '/plan'
      ? 'workspace'
      : route === '/trips'
        ? 'trips'
        : route === '/guide'
          ? 'guide'
          : route === '/docs'
            ? 'docs'
            : 'discover'
  const thread = route.startsWith('/trip/') ? route.split('/')[2] : null
  useEffect(() => {
    if (thread && !planner.busy) void planner.loadTrip(thread)
  }, [thread, planner.busy, planner.loadTrip])
  useEffect(() => {
    document.title = 'Agentic Travel by Khánh Linh'
  }, [])
  return (
    <>
      <Header page={page} busy={planner.busy} />
      {page !== 'guide' && page !== 'docs' && backend.status !== 'ready' && backend.slow && (
        <div className="backend-status" role="status">
          <p>
            {backend.status === 'offline'
              ? 'Chưa kết nối được với trợ lý. Bạn vẫn có thể xem các chuyến đi đã lưu.'
              : 'Đang kết nối với trợ lý. Máy chủ miễn phí có thể cần khoảng một phút để khởi động.'}
          </p>
          {backend.status === 'offline' && <button onClick={backend.retry}>Kết nối lại</button>}
        </div>
      )}
      {page === 'guide' ? (
        <Guide />
      ) : page === 'docs' ? (
        <Documentation capabilities={capabilities} status={backend.status} />
      ) : page === 'workspace' ? (
        <Workspace planner={planner} />
      ) : page === 'trips' ? (
        <MyTrips
          trips={planner.trips}
          onRemove={planner.removeTrip}
          durable={capabilities?.trip_persistence === 'postgres'}
          error={planner.storageError}
        />
      ) : (
        <Discover
          key={route}
          demo={route === '/demo'}
          onStart={(message, model) => void planner.start(message, model)}
          capabilities={capabilities}
          connecting={backend.status !== 'ready'}
        />
      )}
    </>
  )
}
export function App() {
  return (
    <ErrorBoundary>
      <Application />
    </ErrorBoundary>
  )
}
