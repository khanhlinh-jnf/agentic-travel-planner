import { useState } from 'react'
import { BedDouble, Download, MapPin } from 'lucide-react'
import { money, shortDate } from '../lib/content'
import type { Budget } from '../lib/types'
import type { TrackerDays } from '../lib/tracker'
import { Button, Dialog, ExternalLink } from './ui'

export function TripTracker({
  days,
  budget,
  onClose,
}: {
  days: TrackerDays
  budget: Budget
  onClose: () => void
}) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(false)
  const [filter, setFilter] = useState(0)
  async function download() {
    setBusy(true)
    setError(false)
    try {
      const { exportTracker } = await import('../lib/exportTracker')
      await exportTracker(days, budget)
    } catch {
      setError(true)
    } finally {
      setBusy(false)
    }
  }
  const visible = days.filter((day) => !filter || filter === day.day)
  return (
    <Dialog title="Lịch trình toàn chuyến" wide onClose={onClose}>
      <div className="tracker-tools">
        <select
          aria-label="Lọc theo ngày"
          value={filter}
          onChange={(e) => setFilter(Number(e.target.value))}
        >
          <option value={0}>Tất cả {days.length} ngày</option>
          {days.map((day) => (
            <option key={day.day} value={day.day}>
              Ngày {day.day} · {shortDate(day.date)}
            </option>
          ))}
        </select>
        <span>File Excel có cột đánh dấu đã đi, ghi chú và theo dõi thực chi của cả nhóm.</span>
        <Button onClick={download} disabled={busy || !days.length}>
          <Download size={17} aria-hidden="true" />
          {busy ? 'Đang tạo file…' : 'Tải Excel toàn chuyến'}
        </Button>
      </div>
      {error && <p role="alert">Chưa tạo được file Excel. Kiểm tra kết nối rồi thử tải lại.</p>}
      <div
        className="tracker-list"
        key={filter}
        tabIndex={0}
        role="region"
        aria-label="Chi tiết lịch trình"
      >
        <table>
          <thead>
            <tr>
              {['Buổi', 'Hoạt động & món ăn', 'Địa điểm', 'Google Maps', 'Dự kiến/người'].map(
                (label) => (
                  <th key={label} scope="col">
                    {label}
                  </th>
                ),
              )}
            </tr>
          </thead>
          {visible.map((day) => (
            <tbody key={day.day}>
              <tr className="tracker-day">
                <th scope="rowgroup" colSpan={5}>
                  <div>
                    <strong>
                      Ngày {day.day} · {shortDate(day.date, true)}
                    </strong>
                    <span>
                      <BedDouble size={16} aria-hidden="true" />
                      {day === days.at(-1) ? 'Trả phòng' : 'Ở tại'}{' '}
                      {day.hotelMap ? (
                        <ExternalLink href={day.hotelMap}>{day.hotel.name}</ExternalLink>
                      ) : (
                        day.hotel.name
                      )}
                    </span>
                    <strong>{money(day.total)}/người</strong>
                  </div>
                </th>
              </tr>
              {!day.rows.length && (
                <tr>
                  <td colSpan={5}>Chưa có hoạt động cho ngày này.</td>
                </tr>
              )}
              {day.rows.map((row, i) => (
                <tr key={i} className="tracker-row">
                  <td>{row.period}</td>
                  <td>
                    <strong>{row.title}</strong>
                    <small>{row.description}</small>
                  </td>
                  <td>
                    {row.name && <strong>{row.name}</strong>}
                    {row.address && <small>{row.address}</small>}
                    {row.guide?.startsWith('https://guide.michelin.com/') && (
                      <ExternalLink href={row.guide}>MICHELIN Guide</ExternalLink>
                    )}
                    {row.source === 'mock' && <small>Dữ liệu mô phỏng</small>}
                  </td>
                  <td>
                    {row.map && (
                      <ExternalLink href={row.map}>
                        <MapPin size={15} aria-hidden="true" />
                        Bản đồ<span className="sr-only"> Google Maps · {row.name}</span>
                      </ExternalLink>
                    )}
                  </td>
                  <td>
                    {row.estimate ? (
                      money(row.estimate)
                    ) : (
                      <>
                        <span aria-hidden="true">—</span>
                        <span className="sr-only">Không tính riêng</span>
                      </>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          ))}
        </table>
      </div>
      <footer className="tracker-total">
        <span>Ăn uống & hoạt động {filter ? 'ngày ' + filter : 'toàn chuyến'}</span>
        <strong>{money(visible.reduce((sum, d) => sum + d.total, 0))}/người</strong>
      </footer>
    </Dialog>
  )
}
