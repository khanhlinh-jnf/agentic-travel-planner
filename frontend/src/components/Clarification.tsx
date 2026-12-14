import type { ReactNode } from 'react'
import {
  AlertCircle,
  CalendarDays,
  CalendarRange,
  Check,
  Compass,
  MapPin,
  PenLine,
  Users,
  Wallet,
} from 'lucide-react'
import { exampleDate, money, shortDate } from '../lib/content'
import type { TripResponse } from '../lib/types'

type Field =
  | 'origin'
  | 'destination'
  | 'departure_date'
  | 'return_date_or_duration'
  | 'travelers'
  | 'total_budget'

const FIELDS: Record<Field, { label: string; hint: string; example: string; icon: ReactNode }> = {
  origin: {
    label: 'Điểm khởi hành',
    hint: 'Thành phố bạn bay đi',
    example: 'từ TP.HCM',
    icon: <MapPin size={15} aria-hidden="true" />,
  },
  destination: {
    label: 'Điểm đến',
    hint: 'Nơi bạn muốn tới',
    example: 'đi Đà Nẵng',
    icon: <Compass size={15} aria-hidden="true" />,
  },
  departure_date: {
    label: 'Ngày khởi hành',
    hint: 'Ghi đủ ngày/tháng/năm',
    example: `ngày ${exampleDate()}`,
    icon: <CalendarDays size={15} aria-hidden="true" />,
  },
  return_date_or_duration: {
    label: 'Ngày về hoặc số ngày',
    hint: 'Ví dụ: 4 ngày 3 đêm',
    example: '4 ngày 3 đêm',
    icon: <CalendarRange size={15} aria-hidden="true" />,
  },
  travelers: {
    label: 'Số người đi',
    hint: 'Tính cả bạn',
    example: '2 người',
    icon: <Users size={15} aria-hidden="true" />,
  },
  total_budget: {
    label: 'Ngân sách tổng',
    hint: 'Bằng VND, cho cả nhóm',
    example: 'ngân sách 20 triệu',
    icon: <Wallet size={15} aria-hidden="true" />,
  },
}

/** Fields the backend reported missing, or inferred from the question text for older snapshots. */
function missingFields(result: TripResponse): Field[] {
  const reported = (result.state.missing_fields || []).filter(
    (field): field is Field => field in FIELDS,
  )
  if (reported.length || result.state.missing_fields) return reported
  const text = (result.interrupt?.questions || []).join(' ').toLowerCase()
  return (Object.keys(FIELDS) as Field[]).filter(
    (field) =>
      ({
        origin: text.includes('khởi hành từ'),
        destination: text.includes('muốn đi đâu'),
        departure_date: text.includes('khởi hành ngày') || text.includes('ngày khởi hành'),
        return_date_or_duration: text.includes('bao nhiêu ngày'),
        travelers: text.includes('bao nhiêu người'),
        total_budget: text.includes('ngân sách tổng'),
      })[field],
  )
}

/** Short labels for everything still blocking the search, for summaries outside the chat. */
export function missingLabels(result: TripResponse): string[] {
  return [
    ...missingFields(result).map((field) => FIELDS[field].label),
    ...(result.state.validation_errors?.length ? ['Ngày cần sửa'] : []),
  ]
}

function understood(result: TripResponse): string[] {
  const trip = result.state.trip_request
  if (!trip) return []
  return [
    trip.destination && `Đi ${trip.destination}`,
    trip.origin && `Từ ${trip.origin}`,
    trip.departure_date && `Khởi hành ${shortDate(trip.departure_date, true)}`,
    trip.duration_days && `${trip.duration_days} ngày`,
    trip.travelers && `${trip.travelers} người`,
    trip.total_budget && money(trip.total_budget),
  ].filter((item): item is string => !!item)
}

export function ClarificationCard({
  result,
  onUseExample,
}: {
  result: TripResponse
  onUseExample?: (text: string) => void
}) {
  const fields = missingFields(result)
  const errors = result.state.validation_errors || []
  const known = understood(result)
  const dateProblem = errors.some((error) => /ngày/i.test(error))
  const exampleFields: Field[] =
    dateProblem && !fields.includes('departure_date') ? [...fields, 'departure_date'] : fields
  const example = exampleFields.map((field) => FIELDS[field].example).join(', ')
  const count = fields.length + errors.length
  return (
    <div className="clarify-card" role="group" aria-labelledby="clarify-title">
      <div className="clarify-heading">
        <span className="clarify-badge" aria-hidden="true">
          {count}
        </span>
        <div>
          <h3 id="clarify-title">Còn thiếu {count} thông tin</h3>
          <p>Trả lời chung trong một tin nhắn là được.</p>
        </div>
      </div>
      {known.length > 0 && (
        <div className="clarify-known">
          <span>Đã hiểu</span>
          <ul>
            {known.map((item) => (
              <li key={item}>
                <Check size={12} aria-hidden="true" /> {item}
              </li>
            ))}
          </ul>
        </div>
      )}
      <ul className="clarify-list">
        {fields.map((field) => (
          <li key={field}>
            <span className="clarify-icon">{FIELDS[field].icon}</span>
            <span>
              <strong>{FIELDS[field].label}</strong>
              <small>{FIELDS[field].hint}</small>
            </span>
          </li>
        ))}
        {errors.map((error) => (
          <li key={error} className="clarify-error">
            <span className="clarify-icon">
              <AlertCircle size={15} aria-hidden="true" />
            </span>
            <span>
              <strong>Cần sửa</strong>
              <small>{error}</small>
            </span>
          </li>
        ))}
      </ul>
      {example && onUseExample && (
        <button type="button" className="clarify-example" onClick={() => onUseExample(example)}>
          <PenLine size={14} aria-hidden="true" />
          <span>
            Điền câu mẫu: <em>“{example}”</em>
          </span>
        </button>
      )}
    </div>
  )
}
