import { useState } from 'react'
import {
  ArrowRight,
  CalendarDays,
  Check,
  Compass,
  MapPin,
  Plus,
  Search,
  Trash2,
  Users,
} from 'lucide-react'
import type { SavedTrip } from '../lib/types'
import { destinationImage, money, shortDate } from '../lib/content'
import { Alert, Button, Dialog, EmptyState, IconButton } from '../components/ui'

export function MyTrips({
  trips,
  onRemove,
  durable = false,
  error = '',
}: {
  trips: SavedTrip[]
  onRemove: (id: string) => Promise<boolean>
  durable?: boolean
  error?: string
}) {
  const [filter, setFilter] = useState('all')
  const [search, setSearch] = useState('')
  const [removeId, setRemoveId] = useState<string | null>(null)
  const [deleting, setDeleting] = useState(false)
  const visible = trips.filter(
    (trip) =>
      (filter === 'all' ||
        (filter === 'approved'
          ? trip.result.status === 'completed'
          : trip.result.status !== 'completed')) &&
      (trip.result.state.trip_request?.destination || trip.result.state.raw_request)
        .toLocaleLowerCase('vi')
        .includes(search.toLocaleLowerCase('vi')),
  )
  return (
    <main id="main-content" tabIndex={-1} className="my-trips-page">
      <div className="trips-page-heading">
        <div>
          <span className="eyebrow">NHỮNG HÀNH TRÌNH CỦA BẠN</span>
          <h1>
            Mỗi chuyến đi,
            <br />
            <em>một câu chuyện.</em>
          </h1>
          <p>
            Kế hoạch đã tạo, những nơi đang muốn đến.
            <br />
            {durable
              ? 'Kế hoạch được lưu trên máy chủ, dành cho trình duyệt này.'
              : 'Tất cả được lưu trên trình duyệt này.'}
          </p>
        </div>
        <Button
          onClick={() => {
            window.location.hash = '/'
          }}
        >
          <Plus size={16} />
          Lên kế hoạch mới
        </Button>
      </div>
      {error && !removeId && <Alert>{error}</Alert>}
      <div className="trips-toolbar">
        <div className="filter-buttons" aria-label="Lọc chuyến đi">
          {[
            { id: 'all', label: 'Tất cả' },
            { id: 'draft', label: 'Đang lên kế hoạch' },
            { id: 'approved', label: 'Đã duyệt' },
          ].map((item) => (
            <button
              key={item.id}
              aria-pressed={filter === item.id}
              onClick={() => setFilter(item.id)}
            >
              {item.label}
              {item.id === 'all' && <span>{trips.length}</span>}
            </button>
          ))}
        </div>
        <label className="trip-search">
          <Search size={16} aria-hidden="true" />
          <span className="sr-only">Tìm chuyến đi theo điểm đến</span>
          <input
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Tìm một điểm đến…"
            type="search"
          />
        </label>
      </div>
      {visible.length ? (
        <div className="saved-trips-grid">
          {visible.map((saved) => {
            const { result } = saved
            const trip = result.state.trip_request
            const plan = result.state.trip_plan
            const image = destinationImage(trip?.destination)
            return (
              <article className="saved-trip-card" key={saved.id}>
                <button
                  className={`saved-trip-photo ${!image ? 'saved-trip-photo--plain' : ''}`}
                  onClick={() => {
                    window.location.hash = `/trip/${saved.id}`
                  }}
                  aria-label={`Mở chuyến đi ${trip?.destination || 'đang lên kế hoạch'}`}
                >
                  {image ? (
                    <img
                      src={image}
                      alt={`Cảnh quan ${trip?.destination}`}
                      loading="lazy"
                      width="800"
                      height="500"
                    />
                  ) : (
                    <Compass size={45} strokeWidth={1} />
                  )}
                  <span className="trip-card-state">
                    {result.status === 'completed' ? (
                      <>
                        <Check size={12} />
                        Đã duyệt
                      </>
                    ) : result.status === 'needs_human' ? (
                      'Cần kiểm tra'
                    ) : (
                      'Bản nháp'
                    )}
                  </span>
                </button>
                <div className="saved-trip-content">
                  <div className="saved-trip-title">
                    <h2>{trip?.destination || 'Chuyến đi mới'}</h2>
                    <IconButton
                      label={`Xóa bản lưu ${trip?.destination || 'chuyến đi'}`}
                      onClick={() => setRemoveId(saved.id)}
                    >
                      <Trash2 size={16} />
                    </IconButton>
                  </div>
                  <p className="saved-trip-origin">
                    <MapPin size={13} />
                    Từ {trip?.origin || 'chưa chọn nơi khởi hành'}
                  </p>
                  <div className="saved-trip-facts">
                    <span>
                      <CalendarDays size={14} />
                      {shortDate(trip?.departure_date)}
                      {trip?.return_date ? ` — ${shortDate(trip.return_date)}` : ''}
                    </span>
                    {trip?.travelers && (
                      <span>
                        <Users size={14} />
                        {trip.travelers} người
                      </span>
                    )}
                  </div>
                  <div className="saved-trip-footer">
                    <span>
                      {plan ? (
                        <>
                          <small>Dự kiến</small>
                          <strong>{money(plan.budget.estimated_total)}</strong>
                        </>
                      ) : (
                        <small>Chờ bổ sung thông tin</small>
                      )}
                    </span>
                    <button
                      className="text-link"
                      onClick={() => {
                        window.location.hash = `/trip/${saved.id}`
                      }}
                    >
                      Xem kế hoạch <ArrowRight size={16} />
                    </button>
                  </div>
                </div>
              </article>
            )
          })}
        </div>
      ) : (
        <EmptyState
          icon={<Compass size={32} strokeWidth={1.2} />}
          title={trips.length ? 'Chưa thấy chuyến đi này' : 'Hành trình đầu tiên đang chờ'}
          action={
            <Button
              variant="secondary"
              onClick={() => {
                if (trips.length) {
                  setSearch('')
                  setFilter('all')
                } else window.location.hash = '/'
              }}
            >
              {trips.length ? 'Xem tất cả chuyến đi' : 'Lên kế hoạch đầu tiên'}
            </Button>
          }
        >
          {trips.length
            ? 'Thử một tên điểm đến khác hoặc bỏ bộ lọc.'
            : 'Bắt đầu từ một nơi bạn muốn đến. Trợ lý sẽ cùng bạn lên kế hoạch.'}
        </EmptyState>
      )}
      <p className="local-storage-note">
        {durable
          ? 'Hiển thị 12 chuyến gần nhất. Kế hoạch được lưu trên máy chủ. Xóa dữ liệu trình duyệt sẽ mất mã truy cập; chưa có tài khoản để khôi phục trên thiết bị khác.'
          : 'Tối đa 12 chuyến gần nhất được lưu trong trình duyệt này. Xóa dữ liệu trình duyệt sẽ xóa các bản lưu. Phiên chỉnh sửa phụ thuộc backend đang chạy.'}
      </p>
      {removeId && (
        <Dialog title="Xóa bản lưu chuyến đi?" onClose={() => setRemoveId(null)}>
          {error && <Alert>{error}</Alert>}
          <p>
            Kế hoạch sẽ được xóa trên máy chủ và khỏi trình duyệt này. Thao tác này không hủy vé
            hoặc đặt phòng.
          </p>
          <div className="dialog-actions">
            <Button variant="ghost" onClick={() => setRemoveId(null)}>
              Giữ lại
            </Button>
            <Button
              variant="danger"
              disabled={deleting}
              onClick={async () => {
                setDeleting(true)
                const removed = await onRemove(removeId)
                if (removed) setRemoveId(null)
                setDeleting(false)
              }}
            >
              {deleting ? 'Đang xóa…' : 'Xóa bản lưu'}
            </Button>
          </div>
        </Dialog>
      )}
    </main>
  )
}
