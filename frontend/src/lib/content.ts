export const destinations = [
  {
    name: 'Đà Nẵng',
    label: 'Biển xanh, phố nhỏ',
    country: 'Việt Nam',
    image: '/images/da-nang.webp',
    kind: 'biển và ẩm thực',
    days: 4,
    budget: 20,
  },
  {
    name: 'Phú Quốc',
    label: 'Một chút nắng, một chút thảnh thơi',
    country: 'Việt Nam',
    image: '/images/phu-quoc.webp',
    kind: 'biển và nghỉ dưỡng',
    days: 4,
    budget: 25,
  },
  {
    name: 'Tokyo',
    label: 'Những góc phố đầy bất ngờ',
    country: 'Nhật Bản',
    image: '/images/tokyo.webp',
    kind: 'văn hóa và ẩm thực',
    days: 5,
    budget: 60,
  },
]

export function isoLocal(date: Date) {
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`
}
export function futureDate(days = 30) {
  const date = new Date()
  date.setDate(date.getDate() + days)
  return isoLocal(date)
}
export function suggestion(destination: (typeof destinations)[number]) {
  return `Tôi muốn đi từ TP.HCM đến ${destination.name} từ ${futureDate()} đến ${futureDate(30 + destination.days - 1)}, 2 người, ngân sách ${destination.budget} triệu VND, thích ${destination.kind}.`
}
export function destinationImage(name?: string | null) {
  const normalized = (name || '').toLocaleLowerCase('vi')
  if (/tokyo|nhật|nrt/.test(normalized)) return '/images/tokyo.webp'
  if (/phú quốc|phu quoc|pqc/.test(normalized)) return '/images/phu-quoc.webp'
  if (/đà nẵng|da nang|dad/.test(normalized)) return '/images/da-nang.webp'
  return null
}
export const money = (value: number) =>
  new Intl.NumberFormat('vi-VN', {
    style: 'currency',
    currency: 'VND',
    maximumFractionDigits: 0,
  }).format(value)
export function shortDate(value?: string | null, year = false) {
  if (!value) return 'Chưa chọn ngày'
  const date = new Date(value.length === 10 ? `${value}T12:00:00` : value)
  return Number.isNaN(date.getTime())
    ? value
    : new Intl.DateTimeFormat('vi-VN', {
        day: '2-digit',
        month: '2-digit',
        ...(year ? { year: 'numeric' } : {}),
      }).format(date)
}
export const timeLabels = {
  morning: 'Buổi sáng',
  afternoon: 'Buổi chiều',
  evening: 'Buổi tối',
  flexible: 'Linh hoạt',
}
export const taskLabels: Record<string, string> = {
  load_memory: 'Đọc sở thích của bạn',
  parse_request: 'Hiểu yêu cầu chuyến đi',
  validate_request: 'Kiểm tra thông tin',
  clarify: 'Chờ bạn bổ sung',
  swarm_entry: 'Chuẩn bị tìm kiếm',
  flight_agent: 'Tìm chuyến bay',
  hotel_agent: 'Tìm nơi lưu trú',
  place_agent: 'Tìm địa điểm',
  planner_agent: 'Lên lịch trình & ngân sách',
  review: 'Chờ bạn duyệt kế hoạch',
  revision_entry: 'Hiểu yêu cầu chỉnh sửa',
  save: 'Lưu sở thích',
  fail: 'Cần kiểm tra lại',
}
