import {
  ArrowDown,
  ArrowUp,
  ArrowUpRight,
  Check,
  Clock3,
  List,
  MapPin,
  Pencil,
  RefreshCw,
  Sun,
  Sunrise,
  Sunset,
} from 'lucide-react'
import { useState } from 'react'
import type { Plan } from '../lib/types'
import { money, shortDate, timeLabels } from '../lib/content'
import { safeUrl } from '../lib/api'
import { Button, Dialog, ExternalLink, IconButton, Source } from './ui'

export function Itinerary({
  plan,
  previous,
  day,
  onDayChange,
  selectedPlace,
  onPlaceSelect,
  onRevise,
  readonly,
}: {
  plan: Plan
  previous?: Plan
  day: number
  onDayChange: (day: number) => void
  selectedPlace: string | null
  onPlaceSelect: (name: string) => void
  onRevise: (instruction: string) => void
  readonly: boolean
}) {
  const [edit, setEdit] = useState<{ title: string; day: number; activity?: number } | null>(null)
  const [instruction, setInstruction] = useState('')
  const [sheet, setSheet] = useState(false)
  const current = plan.itinerary.find((item) => item.day === day) || plan.itinerary[0]
  const previousDay = previous?.itinerary.find((item) => item.day === current?.day)
  const changed = !!previousDay && JSON.stringify(previousDay) !== JSON.stringify(current)
  const icons = { morning: Sunrise, afternoon: Sun, evening: Sunset, flexible: Clock3 }
  function editDay(activity?: number) {
    setEdit({
      title:
        activity != null ? `Chỉnh hoạt động ${activity + 1} · Ngày ${day}` : `Chỉnh ngày ${day}`,
      day,
      activity,
    })
    setInstruction('')
  }
  function reorder(index: number, direction: -1 | 1) {
    const other = current.activities[index + direction]
    if (other)
      onRevise(
        `Trong ngày ${day}, đổi thứ tự "${current.activities[index].title}" và "${other.title}". Giữ nguyên chuyến bay, khách sạn và các ngày còn lại.`,
      )
  }
  return (
    <div className="itinerary-view">
      <div className="day-selector" role="tablist" aria-label="Ngày trong lịch trình">
        {plan.itinerary.map((item) => (
          <button
            role="tab"
            id={`day-tab-${item.day}`}
            aria-controls="day-panel"
            aria-selected={item.day === day}
            tabIndex={item.day === day ? 0 : -1}
            key={item.day}
            className={item.day === day ? 'is-active' : ''}
            onClick={() => onDayChange(item.day)}
            onKeyDown={(event) => {
              if (event.key === 'ArrowRight' || event.key === 'ArrowLeft') {
                event.preventDefault()
                const index = plan.itinerary.findIndex((value) => value.day === day)
                const next =
                  plan.itinerary[
                    (index + (event.key === 'ArrowRight' ? 1 : -1) + plan.itinerary.length) %
                      plan.itinerary.length
                  ]
                onDayChange(next.day)
                document.getElementById(`day-tab-${next.day}`)?.focus()
              }
            }}
          >
            <span>Ngày {item.day}</span>
            <small>{shortDate(item.date)}</small>
            {previous?.itinerary.find(
              (old) => old.day === item.day && JSON.stringify(old) !== JSON.stringify(item),
            ) && <span className="day-change-dot" aria-label="Có thay đổi" />}
          </button>
        ))}
      </div>
      {current && (
        <div role="tabpanel" id="day-panel" aria-labelledby={`day-tab-${current.day}`}>
          <div className="day-header">
            <div>
              <span className="eyebrow">
                NGÀY {current.day} · {shortDate(current.date, true)}
              </span>
              <h3>{current.title}</h3>
            </div>
            <IconButton
              label={`Chỉnh ngày ${current.day}`}
              onClick={() => editDay()}
              disabled={readonly}
            >
              <Pencil size={16} />
            </IconButton>
          </div>
          {changed && (
            <div className="change-notice">
              <RefreshCw size={14} aria-hidden="true" />
              Ngày này đã thay đổi sau yêu cầu vừa rồi.
            </div>
          )}
          <div className="day-timeline">
            {current.activities.map((activity, index) => {
              const Icon = icons[activity.time_of_day]
              const placeUrl = safeUrl(activity.maps_url)
              return (
                <article
                  className={`activity-card ${activity.place_name && selectedPlace === activity.place_name ? 'is-selected' : ''}`}
                  key={`${day}-${index}`}
                  id={`activity-${day}-${index}`}
                >
                  <div className="timeline-point">
                    <span>{String(index + 1).padStart(2, '0')}</span>
                  </div>
                  <div className="activity-card-main">
                    <div className="activity-meta">
                      <span>
                        <Icon size={13} aria-hidden="true" />
                        {timeLabels[activity.time_of_day]}
                      </span>
                      {activity.needs_verification && (
                        <span className="verify-note">Cần xác minh</span>
                      )}
                    </div>
                    <h4>{activity.title}</h4>
                    {safeUrl(activity.image_url) && (
                      <img
                        className="activity-photo"
                        src={safeUrl(activity.image_url)}
                        alt={activity.place_name || activity.title}
                        loading="lazy"
                        onError={(event) => {
                          event.currentTarget.hidden = true
                        }}
                      />
                    )}
                    <p>{activity.description}</p>
                    {activity.place_name && (
                      <button
                        className="activity-place"
                        onClick={() => onPlaceSelect(activity.place_name!)}
                      >
                        <MapPin size={14} aria-hidden="true" />
                        <span>{activity.place_name}</span>
                        <ArrowUpRight size={13} aria-hidden="true" />
                      </button>
                    )}
                    {activity.address && <p className="activity-address">{activity.address}</p>}
                    <div className="activity-card-footer">
                      <span className="activity-cost">
                        {activity.estimated_cost_per_person
                          ? `${money(activity.estimated_cost_per_person)}/người`
                          : 'Chưa tính phí riêng'}
                      </span>
                      <div className="activity-tools">
                        <IconButton
                          label={`Đưa hoạt động ${index + 1} lên trước`}
                          disabled={readonly || index === 0}
                          onClick={() => reorder(index, -1)}
                        >
                          <ArrowUp size={13} />
                        </IconButton>
                        <IconButton
                          label={`Đưa hoạt động ${index + 1} xuống sau`}
                          disabled={readonly || index === current.activities.length - 1}
                          onClick={() => reorder(index, 1)}
                        >
                          <ArrowDown size={13} />
                        </IconButton>
                        <IconButton
                          label={`Chỉnh hoạt động ${index + 1}`}
                          disabled={readonly}
                          onClick={() => editDay(index)}
                        >
                          <Pencil size={13} />
                        </IconButton>
                      </div>
                    </div>
                    {activity.place_source && (
                      <div className="activity-source">
                        <Source source={activity.place_source} />
                        {placeUrl && <ExternalLink href={placeUrl}>Xem địa điểm</ExternalLink>}
                      </div>
                    )}
                  </div>
                </article>
              )
            })}
          </div>
          <div className="day-summary">
            <span>
              <Check size={15} aria-hidden="true" />
              {current.activities.length} hoạt động
            </span>
            <span>
              {money(
                current.activities.reduce(
                  (sum, activity) => sum + activity.estimated_cost_per_person,
                  0,
                ),
              )}
              /người · phí hoạt động
            </span>
          </div>
        </div>
      )}
      <div className="itinerary-bottom">
        <Button variant="secondary" onClick={() => setSheet(true)}>
          <List size={15} aria-hidden="true" />
          Xem dạng bảng
        </Button>
        <button
          className="text-link"
          onClick={() =>
            onRevise(`Giữ nguyên chuyến bay và khách sạn. Làm lịch trình ngày ${day} thư thả hơn.`)
          }
          disabled={readonly}
        >
          Điều chỉnh ngày này <ArrowUpRight size={14} />
        </button>
      </div>
      {edit && (
        <Dialog title={edit.title} onClose={() => setEdit(null)}>
          <p className="dialog-description">
            Trợ lý sẽ nhận yêu cầu chỉnh phần này. Kết quả chỉ cập nhật khi có phản hồi từ backend.
          </p>
          <form
            onSubmit={(event) => {
              event.preventDefault()
              onRevise(
                `Ngày ${edit.day}${edit.activity != null ? `, hoạt động "${current.activities[edit.activity].title}"` : ''}: ${instruction.trim()}. Giữ nguyên chuyến bay, khách sạn và các ngày không liên quan.`,
              )
              setEdit(null)
            }}
          >
            <label className="field">
              Bạn muốn thay đổi gì?
              <textarea
                value={instruction}
                onChange={(event) => setInstruction(event.target.value)}
                required
                minLength={3}
                maxLength={2000}
                rows={5}
                placeholder="Ví dụ: dành thêm thời gian ở biển, bớt một điểm tham quan…"
              />
            </label>
            <div className="dialog-actions">
              <Button variant="ghost" type="button" onClick={() => setEdit(null)}>
                Hủy
              </Button>
              <Button type="submit" disabled={instruction.trim().length < 3}>
                Gửi yêu cầu chỉnh sửa
              </Button>
            </div>
          </form>
        </Dialog>
      )}
      {sheet && (
        <Dialog title="Lịch trình toàn chuyến" onClose={() => setSheet(false)} wide>
          <div className="table-scroll">
            <table>
              <caption className="sr-only">Lịch trình theo ngày và buổi</caption>
              <thead>
                <tr>
                  <th scope="col">Ngày</th>
                  <th scope="col">Buổi</th>
                  <th scope="col">Hoạt động</th>
                  <th scope="col">Phí/người</th>
                </tr>
              </thead>
              <tbody>
                {plan.itinerary.flatMap((item) =>
                  item.activities.map((activity, index) => (
                    <tr key={`${item.day}-${index}`}>
                      <td>{shortDate(item.date)}</td>
                      <td>{timeLabels[activity.time_of_day]}</td>
                      <td>
                        <strong>{activity.title}</strong>
                        <small>{activity.place_name || activity.description}</small>
                      </td>
                      <td>{money(activity.estimated_cost_per_person)}</td>
                    </tr>
                  )),
                )}
              </tbody>
            </table>
          </div>
        </Dialog>
      )}
    </div>
  )
}
