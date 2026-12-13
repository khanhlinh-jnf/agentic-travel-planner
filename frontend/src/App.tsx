import { useEffect, useState } from 'react'
import { Compass, MapPin, ShieldCheck } from 'lucide-react'
import { Header } from './components/Header'
import { Dialog, ErrorBoundary } from './components/ui'
import { Discover } from './pages/Discover'
import { Workspace } from './pages/Workspace'
import { MyTrips } from './pages/MyTrips'
import { usePlanner } from './lib/usePlanner'
import { useBackend } from './lib/useBackend'

function Application() {
  const backend = useBackend()
  const planner = usePlanner(backend.status === 'ready')
  const [route, setRoute] = useState(window.location.hash.slice(1) || '/')
  const [about, setAbout] = useState(false)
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
        : 'discover'
  const thread = route.startsWith('/trip/') ? route.split('/')[2] : null
  useEffect(() => {
    if (thread && !planner.busy) void planner.loadTrip(thread)
  }, [thread, planner.busy, planner.loadTrip])
  useEffect(() => {
    document.title =
      page === 'workspace'
        ? `${planner.result?.state.trip_request?.destination || 'Chuyến đi'} · Agentic Travel`
        : page === 'trips'
          ? 'Chuyến đi của tôi · Agentic Travel'
          : 'Agentic Travel — Lên kế hoạch cho chuyến đi của bạn'
  }, [page, planner.result?.state.trip_request?.destination])
  return (
    <>
      <Header page={page} busy={planner.busy} onAbout={() => setAbout(true)} />
      {backend.status !== 'ready' && backend.slow && (
        <div className="backend-status" role="status">
          <p>
            {backend.status === 'offline'
              ? 'Chưa kết nối được với trợ lý. Bạn vẫn có thể xem các chuyến đi đã lưu.'
              : 'Đang kết nối với trợ lý. Máy chủ miễn phí có thể cần khoảng một phút để khởi động.'}
          </p>
          {backend.status === 'offline' && <button onClick={backend.retry}>Kết nối lại</button>}
        </div>
      )}
      {page === 'workspace' ? (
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
          onStart={(message) => void planner.start(message)}
          capabilities={capabilities}
          connecting={backend.status !== 'ready'}
        />
      )}
      {about && (
        <Dialog title="Một trợ lý, cùng bạn lên kế hoạch" onClose={() => setAbout(false)}>
          <div className="about-content">
            <p>
              Agentic Travel kết hợp AI với công cụ tìm kiếm chuyến bay, khách sạn và địa điểm để
              tạo một kế hoạch bạn có thể xem, chỉnh sửa và duyệt.
            </p>
            <div>
              <Compass size={20} />
              <p>
                <strong>Bạn luôn quyết định</strong>Trợ lý chỉ đề xuất. Khi chỉnh sửa, yêu cầu được
                gửi lại cho các agent liên quan.
              </p>
            </div>
            <div>
              <MapPin size={20} />
              <p>
                <strong>Nguồn dữ liệu được ghi rõ</strong>Dữ liệu live có thể chuyển sang mô phỏng
                khi nhà cung cấp không khả dụng. Giá là ước tính tại thời điểm tra cứu.
              </p>
            </div>
            <div>
              <ShieldCheck size={20} />
              <p>
                <strong>Duyệt kế hoạch không đặt chỗ</strong>Ứng dụng không thanh toán, giữ vé hoặc
                đặt phòng. Quyền truy cập chuyến đi gắn với trình duyệt này, chưa có đồng bộ tài
                khoản.
              </p>
            </div>
            {capabilities && (
              <p className="capabilities-note">
                Chế độ hiện tại:{' '}
                {capabilities.llm_mode === 'mock'
                  ? 'LLM mô phỏng · không gọi model'
                  : capabilities.llm_mode === 'unconfigured'
                    ? 'Chưa cấu hình API key cho model'
                    : `${capabilities.llm_provider === 'gemini' ? 'Gemini' : 'OpenAI'} · ${capabilities.llm_model}`}{' '}
                ·{' '}
                {capabilities.travel_data_mode === 'mock'
                  ? 'dữ liệu du lịch mô phỏng'
                  : 'tìm kiếm live có dự phòng'}
                .{' '}
                {capabilities.trip_persistence === 'postgres'
                  ? 'Kế hoạch và trạng thái chỉnh sửa được lưu trên máy chủ; quyền truy cập gắn với trình duyệt này.'
                  : 'Trạng thái chỉnh sửa của backend nằm trong RAM.'}
              </p>
            )}
            <a href="/photo-credits.html" target="_blank" rel="noreferrer" className="text-link">
              Nguồn ảnh điểm đến
            </a>
          </div>
        </Dialog>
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
