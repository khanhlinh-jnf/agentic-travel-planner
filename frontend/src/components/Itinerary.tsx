import {
  ArrowDown,
  BedDouble,
  ArrowUp,
  ArrowUpRight,
  Check,
  Clock3,
  List,
  MapPin,
  Pencil,
  RefreshCw,
  Star,
  Sun,
  Sunrise,
  Sunset,
} from 'lucide-react'
import { useState } from 'react'
import { TripTracker } from './TripTracker'
import { activityMap, activityPeriod, trackerDays } from '../lib/tracker'
import type { Budget, Hotel, Plan } from '../lib/types'
import { money, shortDate } from '../lib/content'
import { safeUrl } from '../lib/api'
import { Button, Dialog, ExternalLink, IconButton, Source } from './ui'
import { ProviderPhoto } from './ProviderPhoto'

export function Itinerary({
  plan,
  budget,
  previous,
  day,
  onDayChange,
  selectedPlace,
  onPlaceSelect,
  onRevise,
  readonly,
  hotelsByNight,
  onChangeHotel,
}: {
  plan: Plan
  budget: Budget
  previous?: Plan
  day: number
  onDayChange: (day: number) => void
  selectedPlace: string | null
  onPlaceSelect: (name: string) => void
  onRevise: (instruction: string) => void
  readonly: boolean
  hotelsByNight?: Hotel[]
  onChangeHotel: () => void
}) {
  const [edit, setEdit] = useState<{ title: string; day: number; activity?: number } | null>(null)
  const [instruction, setInstruction] = useState('')
  const [sheet, setSheet] = useState(false)
  const current = plan.itinerary.find((item) => item.day === day) || plan.itinerary[0]
  const previousDay = previous?.itinerary.find((item) => item.day === current?.day)
  const changed = !!previousDay && JSON.stringify(previousDay) !== JSON.stringify(current)
  function hotelForDate(date: string) {
    const start = plan.itinerary[0]?.date
    const index = Math.round((Date.parse(date) - Date.parse(start)) / 86400000)
    return (
      hotelsByNight?.[Math.min(index, hotelsByNight.length - 1)] ||
      plan.hotel_stays.find((stay) => stay.check_in_date <= date && date < stay.check_out_date)
        ?.hotel ||
      plan.recommended_hotel
    )
  }
  const dayHotel = current ? hotelForDate(current.date) : plan.recommended_hotel
  function hotelText(text: string, date: string) {
    const selected = hotelForDate(date).name
    return [plan.recommended_hotel, ...plan.alternative_hotels].reduce(
      (value, hotel) => value.replaceAll(hotel.name, selected),
      text,
    )
  }
  const lastDay = current?.date === plan.itinerary.at(-1)?.date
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
            <div className="day-title">
              <div className="day-heading-tools">
                <span className="eyebrow">
                  NGÀY {current.day} · {shortDate(current.date, true)}
                </span>
                <Button className="tracker-open" onClick={() => setSheet(true)}>
                  <List size={15} aria-hidden="true" /> Xem dạng bảng
                </Button>
              </div>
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
          <div className="day-accommodation">
            <ProviderPhoto src={dayHotel.image_url} alt={dayHotel.name} />
            <div>
              <span>
                <BedDouble size={15} aria-hidden="true" />
                {lastDay ? 'Trả phòng hôm nay' : 'Lưu trú đêm nay'}
              </span>
              <strong>{dayHotel.name}</strong>
              <small>
                {dayHotel.area || dayHotel.destination} · {money(dayHotel.nightly_price)}/đêm
              </small>
              <button className="text-link" onClick={onChangeHotel}>
                Đổi khách sạn tại Di chuyển & ở <ArrowUpRight size={13} aria-hidden="true" />
              </button>
            </div>
          </div>
          <div className="day-timeline">
            {current.activities.map((activity, index) => {
              const Icon = icons[activity.time_of_day]
              const placeUrl = activityMap(activity, dayHotel.destination)
              const evidence = plan.places.find((place) => place.name === activity.place_name)
              const photo = safeUrl(activity.image_url) || safeUrl(evidence?.image_url)
              const rating = activity.rating ?? evidence?.rating
              const reviews = activity.review_count ?? evidence?.review_count
              return (
                <article
                  className={`activity-card ${activity.place_name ? 'activity-card--visit' : 'activity-card--transfer'} ${activity.place_name && selectedPlace === activity.place_name ? 'is-selected' : ''}`}
                  key={`${day}-${index}`}
                  id={`activity-${day}-${index}`}
                  data-period={activity.time_of_day}
                >
                  <div className="timeline-point">
                    <span>{String(index + 1).padStart(2, '0')}</span>
                  </div>
                  <div className={`activity-card-main ${photo ? 'has-photo' : ''}`}>
                    {photo && (
                      <div className="activity-media">
                        <ProviderPhoto src={photo} alt={activity.place_name || activity.title} />
                        {activity.place_name && (
                          <button
                            className="photo-map-link"
                            onClick={() => onPlaceSelect(activity.place_name!)}
                            aria-label={`Xem ${activity.place_name} trên bản đồ`}
                          >
                            <MapPin size={13} aria-hidden="true" />
                            Bản đồ
                            <ArrowUpRight size={13} aria-hidden="true" />
                          </button>
                        )}
                      </div>
                    )}
                    <div className="activity-content">
                      <div className="activity-meta">
                        <span>
                          <Icon size={13} aria-hidden="true" />
                          {activityPeriod(activity)}
                        </span>
                        {activity.needs_verification && (
                          <span className="verify-note">Cần xác minh</span>
                        )}
                      </div>
                      <h4>{hotelText(activity.title, current.date)}</h4>
                      <p>{hotelText(activity.description, current.date)}</p>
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
                      {rating != null && (
                        <div className="activity-rating">
                          <Star size={13} aria-hidden="true" />
                          <strong>{rating.toFixed(1)}</strong>
                          <span>/ 5</span>
                          {reviews != null && (
                            <span>· {reviews.toLocaleString('vi-VN')} đánh giá</span>
                          )}
                        </div>
                      )}
                      <div className="activity-card-footer">
                        <span className="activity-cost">
                          <small>
                            {activity.estimated_cost_per_person
                              ? 'Chi phí ước tính'
                              : 'Chi phí hoạt động'}
                          </small>
                          <strong>
                            {activity.estimated_cost_per_person
                              ? `${money(activity.estimated_cost_per_person)}/người`
                              : 'Chưa tính phí riêng'}
                          </strong>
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
                      {(activity.place_source || evidence?.source) && (
                        <div className="activity-source">
                          <Source source={activity.place_source || evidence?.source} />
                          {evidence?.guide_url?.startsWith('https://guide.michelin.com/') && (
                            <ExternalLink href={evidence.guide_url}>Xem nguồn</ExternalLink>
                          )}
                          {placeUrl && <ExternalLink href={placeUrl}>Google Maps</ExternalLink>}
                        </div>
                      )}
                    </div>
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
              /người · ăn uống & hoạt động
            </span>
          </div>
        </div>
      )}
      <div className="itinerary-bottom">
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
        <TripTracker
          days={trackerDays(plan, hotelForDate, hotelText)}
          budget={budget}
          onClose={() => setSheet(false)}
        />
      )}
    </div>
  )
}
